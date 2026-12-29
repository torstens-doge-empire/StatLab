"""Data model, smart clipboard/file parsing, uncertainty metadata, outliers, and .statlab projects."""

from __future__ import annotations

import csv
import io
import json
import math
import re
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import numpy as np


_DELTA_PREFIX_RE = re.compile(r"(?i)^delta[_\s-]*([a-z0-9]+)?[_\s-]*$")


def pretty_var_name(name: str) -> str:
    """Normalize variable names like 'Delta_x', 'deltay_', 'delta_T' into 'Δx', 'Δy', 'ΔT'."""
    text = str(name or "").strip()
    if not text:
        return text
    m = _DELTA_PREFIX_RE.match(text)
    if m:
        suffix = (m.group(1) or "").strip("_- ")
        return f"Δ{suffix}" if suffix else "Δ"
    # Also replace inline 'Delta_' or 'deltay_' prefixes (e.g., 'Mean_Delta_x' -> 'Mean_Δx', 'deltay_err' -> 'Δy_err')
    text = re.sub(r"(?i)\bdelta[_\s-]+([a-z0-9]+)", r"Δ\1", text)
    text = re.sub(r"(?i)\bdelta([xy])_", r"Δ\1_", text)
    return text


def describe_variable(name: str, role: str = "") -> str:
    """Return a concise 3–5 word blurb explaining what a variable or dropdown represents."""
    raw = str(name or "").strip()
    low = raw.lower().replace(" ", "").replace("-", "").replace("_", "")

    if low in ("δx", "Δx", "deltax", "dx", "xerr", "errx") or raw == "Δx":
        return "Horizontal error bars (Δx)"
    if low in ("δy", "Δy", "deltay", "dy", "yerr", "erry") or raw == "Δy":
        return "Vertical error bars (Δy)"
    if raw.startswith("Δ") or low.startswith(("δ", "delta")):
        sym = pretty_var_name(raw)
        return f"Measurement uncertainty ({sym})"
    if low.startswith("trial"):
        return "Repeated experimental trial data"
    if low in ("mean", "average", "avg") or low.startswith("mean"):
        return "Average across replicate trials"
    if low in ("sd", "stdev", "std"):
        return "Sample standard deviation"
    if low == "sem":
        return "Standard error of mean"
    if "halfrange" in low:
        return "Half of max minus min"
    if "combined" in low:
        return "Combined random and tool uncertainty"

    role_blurbs = {
        "x": "Horizontal axis independent variable",
        "y": "Vertical axis dependent variable",
        "x_err": "Horizontal error bars (Δx)",
        "y_err": "Vertical error bars (Δy)",
        "group": "Primary category grouping variable",
        "factor_b": "Secondary two-way factor variable",
        "trial": "Repeated trial averaged with error",
        "series": "Additional Y curve on XY plot",
        "ignore": "Exclude column from plots & tests",
    }
    if role in role_blurbs:
        return role_blurbs[role]
    return f"Data column: {pretty_var_name(raw)}" if raw else "Select a data column"


COLUMN_ROLES: list[tuple[str, str, str]] = [
    ("auto", "Auto", "Automatically detect column role"),
    ("x", "X", "Horizontal axis independent variable"),
    ("y", "Y", "Vertical axis dependent variable"),
    ("series", "Series", "Additional Y curve on XY plot"),
    ("trial", "Trial", "Repeated trial averaged with error"),
    ("group", "Group", "Treatment group or category label"),
    ("x_err", "Δx", "Horizontal error bars (Δx)"),
    ("y_err", "Δy", "Vertical error bars (Δy)"),
    ("ignore", "Ignore", "Exclude column from plots & tests"),
]

DATA_LAYOUTS: list[tuple[str, str, str]] = [
    ("auto", "Auto-Detect", "Infer column roles automatically"),
    ("xy", "XY + Errors", "Independent X, dependent Y, Δx/Δy"),
    ("trials", "Repeated Trials", "Shared X with replicate trials averaged"),
    ("groups", "Treatment Groups", "Compare means across treatment groups"),
    ("series", "Multi-Series XY", "Overlay multiple Y curves vs X"),
]


def role_tooltip(role: str) -> str:
    for r_id, _lbl, tip in COLUMN_ROLES:
        if r_id == role:
            return tip
    return "Set how column is plotted"


@dataclass
class ColumnMeta:
    name: str
    unit: str = ""
    uncertainty: str = ""  # e.g. "0.05", "2%", or ""
    uncertainty_mode: str = "fixed"  # "none", "fixed", "percent"
    role: str = "auto"  # "auto", "x", "y", "series", "trial", "group", "x_err", "y_err", "ignore"

    def numeric_uncertainty(self) -> float | None:
        raw = self.uncertainty.strip().rstrip("%").strip()
        if not raw:
            return None
        try:
            val = float(raw)
            return abs(val) if math.isfinite(val) else None
        except ValueError:
            return None

    def format_axis_label(self, style: str = "parens", custom_label: str = "") -> str:
        """Format axis label with units and ± uncertainty.

        Styles:
        - 'parens':  'Mass (g ± 0.01 g)' or 'Mass (g)'
        - 'ib':      'Mass / g (± 0.01 g)' or 'Mass / g'
        """
        base = pretty_var_name(custom_label.strip() or self.name.strip())
        unit = self.unit.strip()
        unc_raw = self.uncertainty.strip()

        unc_str = ""
        if unc_raw and self.uncertainty_mode != "none":
            if self.uncertainty_mode == "percent" or unc_raw.endswith("%"):
                clean = unc_raw.rstrip("%").strip()
                unc_str = f"± {clean}%"
            else:
                unc_str = f"± {unc_raw} {unit}".strip() if unit else f"± {unc_raw}"

        if style == "ib":
            if unit and unc_str:
                return f"{base} / {unit} ({unc_str})"
            if unit:
                return f"{base} / {unit}"
            if unc_str:
                return f"{base} ({unc_str})"
            return base

        # Default parentheses notation
        if unit and unc_str:
            return f"{base} ({unit}, {unc_str})" if "%" in unc_str else f"{base} ({unit} {unc_str})"
        if unit:
            return f"{base} ({unit})"
        if unc_str:
            return f"{base} ({unc_str})"
        return base


_THOUSANDS_RE = re.compile(r"[+-]?\d{1,3}(,\d{3})+(\.\d+)?")


def try_parse_float(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, int) and not isinstance(value, bool):
        return float(value)
    text = value.strip() if isinstance(value, str) else str(value).strip()
    if not text:
        return None
    try:
        f = float(text)
        return f if math.isfinite(f) else None
    except ValueError:
        if "," in text and _THOUSANDS_RE.fullmatch(text):
            try:
                f = float(text.replace(",", ""))
                return f if math.isfinite(f) else None
            except ValueError:
                return None
        return None


@dataclass
class Dataset:
    name: str = "Untitled Dataset"
    columns: list[ColumnMeta] = field(default_factory=list)
    rows: list[list[str]] = field(default_factory=list)

    def col_names(self) -> list[str]:
        return [c.name for c in self.columns]

    def col_index(self, name: str) -> int:
        for i, col in enumerate(self.columns):
            if col.name == name:
                return i
        raise KeyError(f"Column not found: {name}")

    def get_meta(self, name: str) -> ColumnMeta:
        return self.columns[self.col_index(name)]

    def raw_column(self, name: str) -> list[str]:
        idx = self.col_index(name)
        return [row[idx] if idx < len(row) else "" for row in self.rows]

    def is_numeric_column(self, name: str) -> bool:
        vals = [v.strip() for v in self.raw_column(name) if v.strip()]
        if not vals:
            return False
        parsed = sum(1 for v in vals if try_parse_float(v) is not None)
        return (parsed / len(vals)) >= 0.6

    def numeric_columns(self, *, include_ignored: bool = False) -> list[str]:
        return [
            c.name
            for c in self.columns
            if (include_ignored or c.role != "ignore") and self.is_numeric_column(c.name)
        ]

    def categorical_columns(self, *, include_ignored: bool = False) -> list[str]:
        return [
            c.name
            for c in self.columns
            if (include_ignored or c.role != "ignore") and not self.is_numeric_column(c.name)
        ]

    def columns_with_role(self, role: str) -> list[str]:
        return [c.name for c in self.columns if c.role == role]

    def delete_rows(self, indices: list[int]) -> int:
        """Delete the specified 0-based row indices (always keeping at least 1 row)."""
        valid = sorted({i for i in indices if 0 <= i < len(self.rows)}, reverse=True)
        if not valid:
            return 0
        removed = 0
        for idx in valid:
            if len(self.rows) <= 1:
                self.rows[0] = [""] * len(self.columns)
                break
            del self.rows[idx]
            removed += 1
        return removed

    def delete_columns(self, indices: list[int]) -> int:
        """Delete the specified 0-based column indices (always keeping at least 1 column)."""
        valid = sorted({i for i in indices if 0 <= i < len(self.columns)}, reverse=True)
        if not valid:
            return 0
        removed = 0
        for idx in valid:
            if len(self.columns) <= 1:
                break
            del self.columns[idx]
            for row in self.rows:
                if idx < len(row):
                    del row[idx]
            removed += 1
        self.ensure_rectangular()
        return removed

    def insert_row(self, index: int) -> None:
        idx = max(0, min(index, len(self.rows)))
        self.rows.insert(idx, [""] * len(self.columns))

    def insert_column(self, index: int, name: str = "") -> None:
        idx = max(0, min(index, len(self.columns)))
        existing = set(self.col_names())
        if not name:
            n = len(self.columns) + 1
            while f"Col {n}" in existing:
                n += 1
            name = f"Col {n}"
        self.columns.insert(idx, ColumnMeta(name=pretty_var_name(name)))
        for row in self.rows:
            if idx <= len(row):
                row.insert(idx, "")
            else:
                row.append("")
        self.ensure_rectangular()

    def summarize_trials_for_plot(
        self,
        x_col: str,
        trial_cols: list[str],
        err_mode: str = "sd",
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray, list[np.ndarray]]:
        """Compute row-wise Mean ± Error across `trial_cols` aligned to `x_col`."""
        from scipy import stats as _stats

        xi = self.col_index(x_col)
        t_idxs = [self.col_index(c) for c in trial_cols]
        xs_list: list[float] = []
        means_list: list[float] = []
        errs_list: list[float] = []
        raw_trials: list[np.ndarray] = []

        for row in self.rows:
            xv = try_parse_float(row[xi] if xi < len(row) else "")
            if xv is None:
                continue
            vals = [try_parse_float(row[ti] if ti < len(row) else "") for ti in t_idxs]
            clean = np.array([v for v in vals if v is not None], dtype=float)
            if len(clean) == 0:
                continue
            xs_list.append(xv)
            means_list.append(float(np.mean(clean)))
            raw_trials.append(clean)
            if len(clean) <= 1 or err_mode == "none":
                errs_list.append(0.0)
            elif err_mode == "half_range":
                errs_list.append(float((np.max(clean) - np.min(clean)) / 2.0))
            else:
                sd = float(np.std(clean, ddof=1))
                if err_mode == "sem":
                    errs_list.append(sd / math.sqrt(len(clean)))
                elif err_mode == "ci95":
                    errs_list.append(float(_stats.t.ppf(0.975, df=len(clean) - 1)) * sd / math.sqrt(len(clean)))
                else:
                    errs_list.append(sd)

        return (
            np.array(xs_list, dtype=float),
            np.array(means_list, dtype=float),
            np.array(errs_list, dtype=float),
            raw_trials,
        )

    def apply_layout(self, layout: str = "auto") -> dict[str, Any]:
        """Assign intuitive column roles for 'auto', 'xy', 'trials', 'groups', or 'series'
        and return suggested chart/test configuration hints."""
        self.ensure_rectangular()
        for col in self.columns:
            if col.role != "ignore":
                col.role = "auto"

        names = [c.name for c in self.columns if c.role != "ignore"]
        nums = self.numeric_columns()
        cats = self.categorical_columns()
        hints: dict[str, Any] = {}

        def _is_dx(n: str) -> bool:
            low = n.strip().lower().replace(" ", "").replace("-", "").replace("_", "")
            return low in ("δx", "Δx", "deltax", "dx", "xerr", "errx")

        def _is_dy(n: str) -> bool:
            low = n.strip().lower().replace(" ", "").replace("-", "").replace("_", "")
            return low in ("δy", "Δy", "deltay", "dy", "yerr", "erry")

        def _is_trial(n: str) -> bool:
            low = n.strip().lower()
            return bool(re.match(r"^(trial|run|rep|replicate|t)\s*[\d_#-]+$", low))

        # Always tag obvious Δx / Δy columns when appropriate
        dx_cols = [c.name for c in self.columns if c.role != "ignore" and _is_dx(c.name)]
        dy_cols = [c.name for c in self.columns if c.role != "ignore" and _is_dy(c.name)]
        core_nums = [n for n in nums if n not in dx_cols and n not in dy_cols]

        if layout == "auto":
            for n in dx_cols[:1]:
                self.get_meta(n).role = "x_err"
                hints["x_err_col"] = n
            for n in dy_cols[:1]:
                self.get_meta(n).role = "y_err"
                hints["y_err_col"] = n
            trial_like = [n for n in core_nums if _is_trial(n)]
            if len(trial_like) >= 2 and core_nums and core_nums[0] not in trial_like:
                self.get_meta(core_nums[0]).role = "x"
                for n in trial_like:
                    self.get_meta(n).role = "trial"
                hints.update({"chart_type": "scatter", "x_col": core_nums[0], "y_err_source": "sd"})
            elif self.detect_format() == "long" and cats and core_nums:
                self.get_meta(cats[0]).role = "group"
                if len(core_nums) >= 2:
                    self.get_meta(core_nums[0]).role = "x"
                    self.get_meta(core_nums[1]).role = "y"
                    hints.update({"chart_type": "scatter", "x_col": core_nums[0], "y_col": core_nums[1], "group_col": cats[0]})
                else:
                    self.get_meta(core_nums[0]).role = "y"
                    hints.update({"chart_type": "box", "y_col": core_nums[0], "group_col": cats[0]})
            elif len(core_nums) >= 2:
                self.get_meta(core_nums[0]).role = "x"
                self.get_meta(core_nums[1]).role = "y"
                hints.update({"x_col": core_nums[0], "y_col": core_nums[1]})
            return hints

        if layout == "xy":
            if core_nums:
                self.get_meta(core_nums[0]).role = "x"
                hints["x_col"] = core_nums[0]
            if len(core_nums) >= 2:
                self.get_meta(core_nums[1]).role = "y"
                hints["y_col"] = core_nums[1]
            if dx_cols:
                self.get_meta(dx_cols[0]).role = "x_err"
                hints["x_err_col"] = dx_cols[0]
                hints["x_err_source"] = "column"
            if dy_cols:
                self.get_meta(dy_cols[0]).role = "y_err"
                hints["y_err_col"] = dy_cols[0]
                hints["y_err_source"] = "column"
            hints["chart_type"] = "scatter"
            return hints

        if layout == "trials":
            x_name = core_nums[0] if core_nums else (names[0] if names else "")
            if x_name:
                self.get_meta(x_name).role = "x"
                hints["x_col"] = x_name
            for n in core_nums:
                if n != x_name:
                    self.get_meta(n).role = "trial"
            if dx_cols:
                self.get_meta(dx_cols[0]).role = "x_err"
                hints["x_err_col"] = dx_cols[0]
                hints["x_err_source"] = "column"
            hints["chart_type"] = "scatter"
            hints["y_err_source"] = "sd"
            return hints

        if layout == "groups":
            if cats and core_nums:
                self.get_meta(cats[0]).role = "group"
                self.get_meta(core_nums[0]).role = "y"
                hints.update({"group_col": cats[0], "y_col": core_nums[0], "chart_type": "box"})
                n_grp = len({v.strip() for v in self.raw_column(cats[0]) if v.strip()})
                hints["test_id"] = "ttest_ind" if n_grp == 2 else "anova_oneway"
            else:
                for n in core_nums:
                    self.get_meta(n).role = "group"
                hints.update({"group_col": "", "chart_type": "box"})
                hints["test_id"] = "ttest_ind" if len(core_nums) == 2 else "anova_oneway"
            return hints

        if layout == "series":
            if core_nums:
                self.get_meta(core_nums[0]).role = "x"
                hints["x_col"] = core_nums[0]
            if len(core_nums) >= 2:
                self.get_meta(core_nums[1]).role = "y"
                hints["y_col"] = core_nums[1]
            for n in core_nums[2:]:
                self.get_meta(n).role = "series"
            hints["chart_type"] = "line"
            return hints

        return hints

    def numeric_values(
        self,
        name: str,
        *,
        exclude_outliers: bool = False,
        outlier_method: str = "iqr",
    ) -> np.ndarray:
        """Return clean 1D float numpy array for column `name` (dropping missing/non-numeric)."""
        nums: list[float] = []
        for raw in self.raw_column(name):
            val = try_parse_float(raw)
            if val is not None:
                nums.append(val)
        arr = np.array(nums, dtype=float)
        if exclude_outliers and len(arr) >= 4:
            mask = detect_outliers_mask(arr, method=outlier_method)
            arr = arr[~mask]
        return arr

    def paired_numeric_columns(
        self,
        names: list[str],
        *,
        exclude_outliers: bool = False,
        outlier_method: str = "iqr",
    ) -> dict[str, np.ndarray]:
        """Return listwise-complete aligned float arrays for the given column names."""
        idxs = [self.col_index(n) for n in names]
        collected: dict[str, list[float]] = {n: [] for n in names}
        for row in self.rows:
            parsed: list[float | None] = [
                try_parse_float(row[i] if i < len(row) else "") for i in idxs
            ]
            if all(v is not None for v in parsed):
                for n, v in zip(names, parsed):
                    collected[n].append(float(v))  # type: ignore[arg-type]

        result = {n: np.array(vals, dtype=float) for n, vals in collected.items()}
        if exclude_outliers and names and len(result[names[0]]) >= 4:
            keep = np.ones(len(result[names[0]]), dtype=bool)
            for n in names:
                keep &= ~detect_outliers_mask(result[n], method=outlier_method)
            result = {n: arr[keep] for n, arr in result.items()}
        return result

    def detect_format(self) -> str:
        """Heuristically classify dataset as 'long' (tidy) or 'wide'."""
        cats = self.categorical_columns()
        nums = self.numeric_columns()
        if len(cats) >= 1 and len(nums) >= 1:
            # Check if first categorical column has repeated group labels
            vals = [v.strip() for v in self.raw_column(cats[0]) if v.strip()]
            unique = set(vals)
            if 2 <= len(unique) <= max(12, len(vals) // 2) and len(vals) >= len(unique) * 2:
                return "long"
        return "wide"

    def extract_groups(
        self,
        *,
        x_col: str | None = None,
        group_col: str | None = None,
        value_col: str | None = None,
        wide_cols: list[str] | None = None,
        exclude_outliers: bool = False,
        outlier_method: str = "iqr",
    ) -> dict[str, np.ndarray]:
        """Extract named numeric groups from Replicate Trials (IV + Trial cols), Long, or Wide format."""
        col_names = self.col_names()
        trial_cols = [c for c in self.columns_with_role("trial") if c in col_names and self.is_numeric_column(c)]
        role_y = [c for c in self.columns_with_role("y") if c in col_names]
        use_trials_as_groups = (
            wide_cols is None
            and len(trial_cols) >= 2
            and not (group_col and value_col and value_col in role_y and value_col not in trial_cols)
        )
        if use_trials_as_groups:
            label_col: str | None = None
            if group_col and group_col in col_names and group_col not in trial_cols:
                label_col = group_col
            elif x_col and x_col in col_names and x_col not in trial_cols:
                label_col = x_col
            else:
                role_x = [c for c in self.columns_with_role("x") if c in col_names and c not in trial_cols]
                role_g = [c for c in self.columns_with_role("group") if c in col_names and c not in trial_cols]
                other = [
                    c.name for c in self.columns
                    if c.role not in ("ignore", "trial", "x_err", "y_err") and c.name not in trial_cols
                ]
                label_col = role_x[0] if role_x else (role_g[0] if role_g else (other[0] if other else None))

            t_idxs = [self.col_index(c) for c in trial_cols]
            lbl_idx = self.col_index(label_col) if label_col else -1
            buckets: dict[str, list[float]] = {}
            for row in self.rows:
                vals: list[float] = []
                for ti in t_idxs:
                    v = try_parse_float(row[ti] if ti < len(row) else "")
                    if v is not None:
                        vals.append(v)
                if not vals:
                    continue
                lbl = (row[lbl_idx] if 0 <= lbl_idx < len(row) else "").strip()
                if not lbl:
                    lbl = f"Group {len(buckets) + 1}"
                buckets.setdefault(lbl, []).extend(vals)
            out: dict[str, np.ndarray] = {}
            for k, vals in buckets.items():
                arr = np.array(vals, dtype=float)
                if exclude_outliers and len(arr) >= 4:
                    arr = arr[~detect_outliers_mask(arr, method=outlier_method)]
                if len(arr) > 0:
                    out[k] = arr
            if out:
                return out

        if group_col and value_col:
            g_idx = self.col_index(group_col)
            v_idx = self.col_index(value_col)
            buckets = {}
            for row in self.rows:
                g = (row[g_idx] if g_idx < len(row) else "").strip()
                v = try_parse_float(row[v_idx] if v_idx < len(row) else "")
                if g and v is not None:
                    buckets.setdefault(g, []).append(v)
            out = {}
            for k, vals in buckets.items():
                arr = np.array(vals, dtype=float)
                if exclude_outliers and len(arr) >= 4:
                    arr = arr[~detect_outliers_mask(arr, method=outlier_method)]
                if len(arr) > 0:
                    out[k] = arr
            return out

        if wide_cols is not None:
            cols = wide_cols
        else:
            explicit_groups = [
                c.name for c in self.columns
                if c.role == "group" and self.is_numeric_column(c.name)
            ]
            if len(explicit_groups) >= 2:
                cols = explicit_groups
            else:
                cols = [
                    c.name for c in self.columns
                    if c.role not in ("ignore", "x_err", "y_err") and self.is_numeric_column(c.name)
                ]
        out = {}
        for col in cols:
            arr = self.numeric_values(
                col,
                exclude_outliers=exclude_outliers,
                outlier_method=outlier_method,
            )
            if len(arr) > 0:
                out[col] = arr
        return out

    def outlier_cells(self, method: str = "iqr") -> set[tuple[int, int]]:
        """Return set of (row_index, col_index) cells flagged as outliers (single pass per column)."""
        flagged: set[tuple[int, int]] = set()
        rows = self.rows
        for ci in range(len(self.columns)):
            row_indices: list[int] = []
            vals: list[float] = []
            non_empty = 0
            for ri, row in enumerate(rows):
                raw = row[ci] if ci < len(row) else ""
                if raw and raw.strip():
                    non_empty += 1
                    v = try_parse_float(raw)
                    if v is not None:
                        row_indices.append(ri)
                        vals.append(v)
            if non_empty == 0 or len(vals) < 4 or (len(vals) / non_empty) < 0.6:
                continue
            mask = detect_outliers_mask(np.array(vals, dtype=float), method=method)
            for ri, is_out in zip(row_indices, mask):
                if is_out:
                    flagged.add((ri, ci))
        return flagged

    def has_data(self) -> bool:
        """Return True if the dataset contains at least one non-empty cell."""
        return any(cell.strip() for row in self.rows for cell in row)

    @classmethod
    def blank(cls, n_rows: int = 10) -> "Dataset":
        """Create a clean empty starter sheet ready for immediate typing or pasting."""
        return cls(
            name="Untitled Dataset",
            columns=[ColumnMeta("X"), ColumnMeta("Y")],
            rows=[["", ""] for _ in range(n_rows)],
        )

    def ensure_rectangular(self) -> None:
        ncols = len(self.columns)
        for row in self.rows:
            if len(row) < ncols:
                row.extend([""] * (ncols - len(row)))
            elif len(row) > ncols:
                del row[ncols:]

    def transpose(self) -> "Dataset":
        """Return a new Dataset with rows and columns flipped (trimming trailing blank padding)."""
        self.ensure_rectangular()
        header_row = [c.format_axis_label("parens") for c in self.columns]
        # Trim trailing completely-blank rows so padding rows don't turn into blank columns
        trimmed_rows = [list(r) for r in self.rows]
        while trimmed_rows and not any(cell.strip() for cell in trimmed_rows[-1]):
            trimmed_rows.pop()

        grid = [header_row] + trimmed_rows
        if not grid or not grid[0]:
            return Dataset.blank(8)

        # Trim trailing completely-blank columns (keeping at least 1)
        ncols = len(grid[0])
        while ncols > 1 and not any(row[ncols - 1].strip() for row in grid):
            ncols -= 1
        grid = [row[:ncols] for row in grid]

        transposed = [[grid[r][c] for r in range(len(grid))] for c in range(ncols)]
        raw_headers = transposed[0]
        data_rows = transposed[1:]

        seen: dict[str, int] = {}
        new_cols: list[ColumnMeta] = []
        for idx, h in enumerate(raw_headers):
            meta = _parse_header_meta(h if h.strip() else f"Col {idx + 1}")
            base = meta.name
            if base in seen:
                seen[base] += 1
                meta.name = f"{base}_{seen[base]}"
            else:
                seen[base] = 1
            new_cols.append(meta)

        out = Dataset(name=self.name, columns=new_cols, rows=data_rows)
        out.ensure_rectangular()
        return out

    def to_csv_string(self) -> str:
        self.ensure_rectangular()
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(self.col_names())
        writer.writerows(self.rows)
        return buf.getvalue()

    def to_dict(self) -> dict[str, Any]:
        self.ensure_rectangular()
        return {
            "name": self.name,
            "columns": [asdict(c) for c in self.columns],
            "rows": self.rows,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Dataset":
        valid_fields = {"name", "unit", "uncertainty", "uncertainty_mode", "role"}
        cols = [
            ColumnMeta(**{k: v for k, v in c.items() if k in valid_fields})
            for c in data.get("columns", [])
        ]
        rows = [[str(cell) for cell in row] for row in data.get("rows", [])]
        ds = cls(name=str(data.get("name", "Untitled Dataset")), columns=cols, rows=rows)
        ds.ensure_rectangular()
        return ds


def detect_outliers_mask(arr: np.ndarray, method: str = "iqr") -> np.ndarray:
    """Return boolean mask of outliers using 1.5*IQR or |Z| > 3.0."""
    n = len(arr)
    if n < 4:
        return np.zeros(n, dtype=bool)
    if method == "zscore":
        std = float(np.std(arr, ddof=1))
        if std <= 0:
            return np.zeros(n, dtype=bool)
        z = np.abs((arr - float(np.mean(arr))) / std)
        return z > 3.0
    q1, q3 = np.percentile(arr, [25, 75])
    iqr = q3 - q1
    if iqr <= 0:
        return np.zeros(n, dtype=bool)
    return (arr < (q1 - 1.5 * iqr)) | (arr > (q3 + 1.5 * iqr))


def _parse_header_meta(raw_header: str) -> ColumnMeta:
    """Parse header like 'Mass (g ± 0.01 g)' or 'Temp / °C (± 0.5)' into ColumnMeta."""
    text = raw_header.strip()
    # Pattern 1: IB slash notation: "Name / unit (± unc)"
    m_ib = re.match(r"^(.+?)\s*/\s*([^\(\)]+?)(?:\s*\(\s*[±+/-]+\s*([^\)]+)\))?$", text)
    if m_ib:
        name = pretty_var_name(m_ib.group(1).strip())
        unit = m_ib.group(2).strip()
        unc_full = (m_ib.group(3) or "").strip()
        unc_val = unc_full.replace(unit, "").strip() if unit else unc_full
        mode = "percent" if "%" in unc_val else ("fixed" if unc_val else "none")
        return ColumnMeta(name=name, unit=unit, uncertainty=unc_val, uncertainty_mode=mode)

    # Pattern 2: Parentheses notation: "Name (unit ± unc)" or "Name (unit)"
    m_p = re.match(r"^(.+?)\s*\(([^()]+)\)$", text)
    if m_p:
        name = pretty_var_name(m_p.group(1).strip())
        inside = m_p.group(2).strip()
        if "±" in inside:
            left, right = inside.split("±", 1)
            unit = left.strip().rstrip(",").strip()
            unc_val = right.strip()
            if unit and unc_val.endswith(unit):
                unc_val = unc_val[: -len(unit)].strip()
            mode = "percent" if "%" in unc_val else "fixed"
            return ColumnMeta(name=name, unit=unit, uncertainty=unc_val, uncertainty_mode=mode)
        return ColumnMeta(name=name, unit=inside, uncertainty="", uncertainty_mode="none")

    return ColumnMeta(name=pretty_var_name(text) or "Column")


def parse_raw_text(text: str, name: str = "Pasted Data") -> Dataset:
    """Smart parser for pasted raw numbers, CSV, TSV, Excel clipboard, or Label:Value text."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not lines:
        return Dataset(name=name, columns=[ColumnMeta("X"), ColumnMeta("Y")], rows=[])

    # Check Label: Value pairs (e.g., "Control: 12.4")
    if all(":" in ln and "," not in ln and "\t" not in ln for ln in lines):
        rows = [[p.strip() for p in ln.split(":", 1)] for ln in lines]
        return Dataset(
            name=name,
            columns=[ColumnMeta("Category"), ColumnMeta("Value")],
            rows=rows,
        )

    # Single line of comma/space-separated numbers -> 1 numeric column
    if len(lines) == 1:
        tokens = [t for t in re.split(r"[\s,;]+", lines[0]) if t]
        if len(tokens) > 1 and all(try_parse_float(t) is not None for t in tokens):
            return Dataset(
                name=name,
                columns=[ColumnMeta("Value")],
                rows=[[t] for t in tokens],
            )

    # Detect delimiter: tab > semicolon > comma > whitespace
    sample = "\n".join(lines[:10])
    if "\t" in sample:
        parsed_rows = list(csv.reader(io.StringIO("\n".join(lines)), delimiter="\t"))
    elif ";" in sample and "," not in sample:
        parsed_rows = list(csv.reader(io.StringIO("\n".join(lines)), delimiter=";"))
    elif "," in sample:
        parsed_rows = list(csv.reader(io.StringIO("\n".join(lines)), delimiter=","))
    else:
        parsed_rows = [re.split(r"\s+", ln) for ln in lines]

    parsed_rows = [[cell.strip() for cell in r] for r in parsed_rows if any(c.strip() for c in r)]
    if not parsed_rows:
        return Dataset(name=name, columns=[ColumnMeta("X"), ColumnMeta("Y")], rows=[])

    max_cols = max(len(r) for r in parsed_rows)
    for r in parsed_rows:
        if len(r) < max_cols:
            r.extend([""] * (max_cols - len(r)))

    # Decide whether first row is a header: if at least one cell is non-numeric while row 2 has numbers
    first = parsed_rows[0]
    first_all_num = all(try_parse_float(c) is not None for c in first if c)
    if not first_all_num and len(parsed_rows) >= 2:
        headers = [c if c else f"Col {i + 1}" for i, c in enumerate(first)]
        data_rows = parsed_rows[1:]
    else:
        default_names = ["X", "Y"] if max_cols == 2 else [f"Col {i + 1}" for i in range(max_cols)]
        headers = default_names[:max_cols]
        data_rows = parsed_rows

    # Deduplicate header names
    seen: dict[str, int] = {}
    columns: list[ColumnMeta] = []
    for h in headers:
        meta = _parse_header_meta(h)
        base = meta.name
        if base in seen:
            seen[base] += 1
            meta.name = f"{base}_{seen[base]}"
        else:
            seen[base] = 1
        columns.append(meta)

    ds = Dataset(name=name, columns=columns, rows=data_rows)
    ds.ensure_rectangular()
    return ds


def parse_raw_grid(text: str) -> list[list[str]]:
    """Parse raw pasted CSV/TSV/whitespace/Label:Value text into a rectangular 2D string grid."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not lines:
        return []

    if all(":" in ln and "," not in ln and "\t" not in ln for ln in lines):
        return [[p.strip() for p in ln.split(":", 1)] for ln in lines]

    if len(lines) == 1:
        tokens = [t for t in re.split(r"[\s,;]+", lines[0]) if t]
        if len(tokens) > 1 and all(try_parse_float(t) is not None for t in tokens):
            return [[t] for t in tokens]

    sample = "\n".join(lines[:10])
    if "\t" in sample:
        parsed_rows = list(csv.reader(io.StringIO("\n".join(lines)), delimiter="\t"))
    elif ";" in sample and "," not in sample:
        parsed_rows = list(csv.reader(io.StringIO("\n".join(lines)), delimiter=";"))
    elif "," in sample:
        parsed_rows = list(csv.reader(io.StringIO("\n".join(lines)), delimiter=","))
    else:
        parsed_rows = [re.split(r"\s+", ln) for ln in lines]

    parsed_rows = [[cell.strip() for cell in r] for r in parsed_rows if any(c.strip() for c in r)]
    if not parsed_rows:
        return []

    max_cols = max(len(r) for r in parsed_rows)
    for r in parsed_rows:
        if len(r) < max_cols:
            r.extend([""] * (max_cols - len(r)))
    return parsed_rows


def _is_trial_label(text: str) -> bool:
    low = text.strip().lower()
    return bool(re.match(r"^(trial|run|rep|replicate|test|attempt|sample|t)\s*[\d_#-]+$", low)) or low.startswith("trial")


def _is_dx_label(text: str) -> bool:
    low = text.strip().lower().replace(" ", "").replace("-", "").replace("_", "")
    return low in ("δx", "Δx", "deltax", "dx", "xerr", "errx")


def _is_dy_label(text: str) -> bool:
    low = text.strip().lower().replace(" ", "").replace("-", "").replace("_", "")
    return low in ("δy", "Δy", "deltay", "dy", "yerr", "erry")


def detect_paste_orientation(grid: list[list[str]]) -> tuple[str, str]:
    """Guess whether items (IV & trials/variables) are in 'columns' or 'rows'.

    Returns (orientation, friendly_reason).
    """
    if not grid or len(grid) < 2 or len(grid[0]) < 2:
        return "columns", ""

    nrows = len(grid)
    row_trial_hits = sum(1 for r in grid if _is_trial_label(r[0]))
    col_trial_hits = sum(1 for c in grid[0] if _is_trial_label(c))
    if row_trial_hits >= 2 and col_trial_hits == 0:
        return "rows", "Detected trial labels down the left side — each row looks like an item or trial."

    col0_text = sum(1 for r in grid if r[0].strip() and try_parse_float(r[0]) is None)
    row0_rest = [c for c in grid[0][1:] if c.strip()]
    row0_rest_num = sum(1 for c in row0_rest if try_parse_float(c) is not None)
    if col0_text >= max(2, int(nrows * 0.6)) and len(row0_rest) >= 2 and (row0_rest_num / len(row0_rest)) >= 0.7:
        return "rows", "Left column has labels and top row has numeric values — looks like a horizontal table."

    if col_trial_hits >= 2:
        return "columns", "Detected trial labels across the top — each column looks like an item or trial."
    return "columns", ""


def extract_paste_items(
    grid: list[list[str]],
    orientation: str = "columns",
    has_headers: bool | None = None,
) -> tuple[list[str], list[list[str]], bool]:
    """Extract (item_names, item_values_per_item, resolved_has_headers) from raw grid."""
    if not grid or not grid[0]:
        return [], [], False

    nrows, ncols = len(grid), len(grid[0])

    if orientation == "rows":
        col0 = [grid[r][0] for r in range(nrows)]
        col0_all_num = all(try_parse_float(c) is not None for c in col0 if c.strip())
        use_hdr = (not col0_all_num and ncols >= 2) if has_headers is None else has_headers
        names = [
            (grid[r][0].strip() or f"Row {r + 1}") if use_hdr else f"Row {r + 1}"
            for r in range(nrows)
        ]
        vals = [grid[r][1:] if use_hdr else list(grid[r]) for r in range(nrows)]
        return names, vals, use_hdr

    # orientation == "columns"
    row0 = grid[0]
    row0_all_num = all(try_parse_float(c) is not None for c in row0 if c.strip())
    use_hdr = (not row0_all_num and nrows >= 2) if has_headers is None else has_headers
    names = [
        (grid[0][c].strip() or f"Col {c + 1}") if use_hdr else (["X", "Y"][c] if ncols == 2 else f"Col {c + 1}")
        for c in range(ncols)
    ]
    start_r = 1 if use_hdr else 0
    vals = [[grid[r][c] for r in range(start_r, nrows)] for c in range(ncols)]
    return names, vals, use_hdr


def infer_paste_roles(names: list[str], item_values: list[list[str]]) -> list[str]:
    """Auto-suggest intuitive roles ('x', 'trial', 'y', 'group', 'x_err', 'y_err', 'ignore') for paste wizard items."""
    n = len(names)
    if n == 0:
        return []

    def _is_num(vals: list[str]) -> bool:
        clean = [v.strip() for v in vals if v.strip()]
        if not clean:
            return False
        return sum(1 for v in clean if try_parse_float(v) is not None) / len(clean) >= 0.6

    roles = ["auto"] * n
    dx_idxs = [i for i, nm in enumerate(names) if _is_dx_label(nm)]
    dy_idxs = [i for i, nm in enumerate(names) if _is_dy_label(nm)]
    for i in dx_idxs[:1]:
        roles[i] = "x_err"
    for i in dy_idxs[:1]:
        roles[i] = "y_err"

    num_idxs = [i for i in range(n) if roles[i] == "auto" and _is_num(item_values[i])]
    cat_idxs = [i for i in range(n) if roles[i] == "auto" and not _is_num(item_values[i])]

    trial_idxs = [i for i in num_idxs if _is_trial_label(names[i])]
    if len(trial_idxs) >= 2:
        non_trial_nums = [i for i in num_idxs if i not in trial_idxs]
        if non_trial_nums:
            roles[non_trial_nums[0]] = "x"
        elif cat_idxs:
            roles[cat_idxs[0]] = "x"
        for ti in trial_idxs:
            roles[ti] = "trial"
        # Mark obvious pre-calculated summary columns (Mean/Average/SD) as ignore so trials aren't double-counted
        for i in num_idxs:
            low = names[i].strip().lower()
            if roles[i] == "auto" and low in ("mean", "average", "avg", "sd", "stdev", "std", "sem"):
                roles[i] = "ignore"
    elif len(num_idxs) >= 3 and not cat_idxs:
        # 3+ numeric columns with no trial keywords: check if first looks like monotonically increasing IV settings
        first_nums = [try_parse_float(v) for v in item_values[num_idxs[0]]]
        first_clean = [v for v in first_nums if v is not None]
        is_mono = len(first_clean) >= 3 and (
            all(first_clean[k] < first_clean[k + 1] for k in range(len(first_clean) - 1))
            or all(first_clean[k] > first_clean[k + 1] for k in range(len(first_clean) - 1))
        )
        if is_mono:
            roles[num_idxs[0]] = "x"
            for i in num_idxs[1:]:
                roles[i] = "trial"
        else:
            for i in num_idxs:
                roles[i] = "group"
    elif cat_idxs and num_idxs:
        roles[cat_idxs[0]] = "group"
        roles[num_idxs[0]] = "y"
        if len(num_idxs) >= 2:
            roles[num_idxs[0]] = "x"
            roles[num_idxs[1]] = "y"
    elif len(num_idxs) == 2:
        roles[num_idxs[0]] = "x"
        roles[num_idxs[1]] = "y"
    elif len(num_idxs) == 1:
        roles[num_idxs[0]] = "y"

    return [r if r != "auto" else "ignore" for r in roles]


def build_dataset_from_paste_wizard(
    grid: list[list[str]],
    *,
    orientation: str = "columns",
    roles: list[str] | None = None,
    names: list[str] | None = None,
    has_headers: bool | None = None,
    dataset_name: str = "Pasted Data",
) -> tuple[Dataset, dict[str, Any]]:
    """Build a properly oriented Dataset with explicit column roles from the Paste Wizard.

    When `orientation == 'rows'`, transposes the labeled rows into columns automatically.
    Returns `(dataset, config_hints)`.
    """
    extracted_names, item_values, _ = extract_paste_items(grid, orientation=orientation, has_headers=has_headers)
    if not extracted_names:
        return Dataset.blank(10), {}

    use_names = list(names) if (names and len(names) == len(extracted_names)) else list(extracted_names)
    use_roles = list(roles) if (roles and len(roles) == len(extracted_names)) else infer_paste_roles(use_names, item_values)

    # Deduplicate column names & parse unit / ± metadata
    seen: dict[str, int] = {}
    columns: list[ColumnMeta] = []
    trial_counter = 1
    for idx, (raw_n, role) in enumerate(zip(use_names, use_roles)):
        fallback = (
            "X" if role == "x"
            else (f"Trial {trial_counter}" if role == "trial" else f"Col {idx + 1}")
        )
        if role == "trial":
            trial_counter += 1
        meta = _parse_header_meta(raw_n.strip() or fallback)
        base = meta.name
        if base in seen:
            seen[base] += 1
            meta.name = f"{base}_{seen[base]}"
        else:
            seen[base] = 1
        meta.role = role if any(r[0] == role for r in COLUMN_ROLES) else "auto"
        columns.append(meta)

    n_rows = max((len(v) for v in item_values), default=0)
    rows = [
        [item_values[ci][ri] if ri < len(item_values[ci]) else "" for ci in range(len(columns))]
        for ri in range(n_rows)
    ]

    ds = Dataset(name=dataset_name, columns=columns, rows=rows)
    ds.ensure_rectangular()

    # Build helpful chart & test hints from the student's chosen roles
    hints: dict[str, Any] = {}
    x_cols = ds.columns_with_role("x")
    y_cols = ds.columns_with_role("y")
    trial_cols = ds.columns_with_role("trial")
    group_cols = ds.columns_with_role("group")
    series_cols = ds.columns_with_role("series")
    dx_cols = ds.columns_with_role("x_err")
    dy_cols = ds.columns_with_role("y_err")

    if x_cols:
        hints["x_col"] = x_cols[0]
    if y_cols:
        hints["y_col"] = y_cols[0]
    if dx_cols:
        hints["x_err_col"] = dx_cols[0]
        hints["x_err_source"] = "column"
    if dy_cols:
        hints["y_err_col"] = dy_cols[0]
        hints["y_err_source"] = "column"

    if x_cols and len(trial_cols) >= 2:
        hints["chart_type"] = "scatter"
        hints["y_err_source"] = hints.get("y_err_source", "sd")
        hints["fit_type"] = "linear"
        hints["test_id"] = "regression_fit"
    elif x_cols and series_cols:
        hints["chart_type"] = "line"
        hints["test_id"] = "descriptives"
    elif len(group_cols) >= 2 or (len(group_cols) == 1 and y_cols and not x_cols):
        hints["chart_type"] = "box"
        if len(group_cols) == 1:
            hints["group_col"] = group_cols[0]
            n_grp = len({v.strip() for v in ds.raw_column(group_cols[0]) if v.strip()})
            hints["test_id"] = "ttest_ind" if n_grp == 2 else "tukey_hsd"
        else:
            hints["group_col"] = ""
            hints["test_id"] = "ttest_ind" if len(group_cols) == 2 else "tukey_hsd"
    elif x_cols and y_cols:
        hints["chart_type"] = "scatter"
        hints["fit_type"] = "linear"
        hints["test_id"] = "ib_gradient" if (dx_cols or dy_cols) else "regression_fit"
    else:
        hints["chart_type"] = "box" if len(ds.numeric_columns()) >= 2 else "histogram"
        hints["test_id"] = "descriptives"

    return ds, hints


def load_data_file(path: Path) -> Dataset:
    """Import .csv, .tsv, .txt, .json, or .xlsx (pure-Python reader)."""
    suffix = path.suffix.lower()
    if suffix == ".xlsx":
        return _read_xlsx(path)
    if suffix == ".json":
        raw = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(raw, dict) and "columns" in raw and "rows" in raw:
            return Dataset.from_dict(raw)
        if isinstance(raw, list) and raw and isinstance(raw[0], dict):
            keys = list(dict.fromkeys(k for item in raw for k in item.keys()))
            cols = [_parse_header_meta(str(k)) for k in keys]
            rows = [[str(item.get(k, "")) for k in keys] for item in raw]
            return Dataset(name=path.stem, columns=cols, rows=rows)
        raise ValueError("Unsupported JSON structure for tabular data.")
    text = path.read_text(encoding="utf-8", errors="replace")
    return parse_raw_text(text, name=path.stem)


def _read_xlsx(path: Path) -> Dataset:
    """Zero-dependency pure-Python .xlsx first-sheet reader."""
    ns = {"main": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    with zipfile.ZipFile(path, "r") as zf:
        shared_strings: list[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            root_ss = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in root_ss.findall("main:si", ns):
                parts = [t.text or "" for t in si.findall(".//main:t", ns)]
                shared_strings.append("".join(parts))

        sheet_candidates = [
            n for n in zf.namelist() if re.match(r"xl/worksheets/sheet\d+\.xml$", n)
        ]
        if not sheet_candidates:
            raise ValueError("No worksheets found in .xlsx file.")
        sheet_xml = ET.fromstring(zf.read(sorted(sheet_candidates)[0]))

        def _col_ref_to_idx(ref: str) -> int:
            letters = "".join(ch for ch in ref if ch.isalpha()).upper()
            idx = 0
            for ch in letters:
                idx = idx * 26 + (ord(ch) - ord("A") + 1)
            return max(0, idx - 1)

        parsed_rows: list[list[str]] = []
        for row_el in sheet_xml.findall(".//main:sheetData/main:row", ns):
            row_map: dict[int, str] = {}
            for c_el in row_el.findall("main:c", ns):
                ref = c_el.attrib.get("r", "A1")
                ci = _col_ref_to_idx(ref)
                ctype = c_el.attrib.get("t", "")
                v_el = c_el.find("main:v", ns)
                is_el = c_el.find("main:is", ns)
                if ctype == "s" and v_el is not None and v_el.text is not None:
                    s_idx = int(v_el.text)
                    row_map[ci] = shared_strings[s_idx] if s_idx < len(shared_strings) else ""
                elif ctype == "inlineStr" and is_el is not None:
                    row_map[ci] = "".join(t.text or "" for t in is_el.findall(".//main:t", ns))
                elif v_el is not None and v_el.text is not None:
                    row_map[ci] = v_el.text
            if row_map:
                width = max(row_map.keys()) + 1
                parsed_rows.append([row_map.get(i, "") for i in range(width)])

    if not parsed_rows:
        return Dataset(name=path.stem, columns=[ColumnMeta("X"), ColumnMeta("Y")], rows=[])
    tsv = "\n".join("\t".join(r) for r in parsed_rows)
    return parse_raw_text(tsv, name=path.stem)


def aggregate_replicates(
    dataset: Dataset,
    x_col: str,
    trial_cols: list[str],
    *,
    instrumental_unc: float = 0.0,
) -> Dataset:
    """Aggregate multiple trial columns per IV condition into Mean, SD, SEM, Half-Range & Combined ±."""
    x_meta = dataset.get_meta(x_col)
    y_unit = dataset.get_meta(trial_cols[0]).unit if trial_cols else ""
    x_idx = dataset.col_index(x_col)
    t_idxs = [dataset.col_index(c) for c in trial_cols]

    out_cols = [
        ColumnMeta(
            name=x_meta.name,
            unit=x_meta.unit,
            uncertainty=x_meta.uncertainty,
            uncertainty_mode=x_meta.uncertainty_mode,
        ),
        ColumnMeta(name="Mean", unit=y_unit),
        ColumnMeta(name="SD", unit=y_unit),
        ColumnMeta(name="SEM", unit=y_unit),
        ColumnMeta(name="Half-Range", unit=y_unit),
        ColumnMeta(name="Combined ±", unit=y_unit),
        ColumnMeta(name="n"),
    ]
    out_rows: list[list[str]] = []

    for row in dataset.rows:
        x_raw = (row[x_idx] if x_idx < len(row) else "").strip()
        vals = [
            v
            for i in t_idxs
            if (v := try_parse_float(row[i] if i < len(row) else "")) is not None
        ]
        if not x_raw or not vals:
            continue
        arr = np.array(vals, dtype=float)
        n = len(arr)
        mean = float(np.mean(arr))
        sd = float(np.std(arr, ddof=1)) if n > 1 else 0.0
        sem = sd / math.sqrt(n) if n > 1 else 0.0
        half_range = float((np.max(arr) - np.min(arr)) / 2.0) if n > 1 else 0.0
        # IB/Lab rule: combine random uncertainty (half-range or SEM) with instrumental uncertainty
        combined = math.hypot(max(half_range, sem), instrumental_unc)
        out_rows.append(
            [
                x_raw,
                f"{mean:.4g}",
                f"{sd:.4g}",
                f"{sem:.4g}",
                f"{half_range:.4g}",
                f"{combined:.4g}",
                str(n),
            ]
        )

    return Dataset(name=f"{dataset.name} (Processed)", columns=out_cols, rows=out_rows)


# ---- Project Persistence (.statlab) ---------------------------------------


@dataclass
class StatLabProject:
    dataset: Dataset
    plot_config: dict[str, Any] = field(default_factory=dict)
    analysis_config: dict[str, Any] = field(default_factory=dict)
    version: int = 1

    def save(self, path: Path) -> Path:
        payload = {
            "version": self.version,
            "dataset": self.dataset.to_dict(),
            "plot_config": self.plot_config,
            "analysis_config": self.analysis_config,
        }
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        return path

    @classmethod
    def load(cls, path: Path) -> "StatLabProject":
        raw = json.loads(path.read_text(encoding="utf-8"))
        return cls(
            dataset=Dataset.from_dict(raw["dataset"]),
            plot_config=dict(raw.get("plot_config", {})),
            analysis_config=dict(raw.get("analysis_config", {})),
            version=int(raw.get("version", 1)),
        )


# ---- Built-in Example Datasets (IB IA + Research) -------------------------


def get_example_datasets() -> dict[str, Dataset]:
    return {
        "IB Physics: Hooke's Law (X/Y Uncertainties & Worst-Fit)": Dataset(
            name="Hooke's Law Spring Extension",
            columns=[
                ColumnMeta("Force", unit="N", uncertainty="0.05", uncertainty_mode="fixed"),
                ColumnMeta("Extension", unit="cm", uncertainty="0.15", uncertainty_mode="fixed"),
                ColumnMeta("Δx", unit="N"),
                ColumnMeta("Δy", unit="cm"),
            ],
            rows=[
                ["0.50", "1.9", "0.05", "0.15"],
                ["1.00", "4.1", "0.05", "0.15"],
                ["1.50", "5.9", "0.05", "0.20"],
                ["2.00", "8.2", "0.05", "0.20"],
                ["2.50", "9.8", "0.05", "0.25"],
                ["3.00", "12.1", "0.05", "0.25"],
                ["3.50", "14.0", "0.05", "0.30"],
                ["4.00", "16.3", "0.05", "0.30"],
            ],
        ),
        "IB Physics: Pendulum Period vs Length (Linearization)": Dataset(
            name="Simple Pendulum Period vs Length",
            columns=[
                ColumnMeta("Length", unit="m", uncertainty="0.005", uncertainty_mode="fixed", role="x"),
                ColumnMeta("Period", unit="s", uncertainty="0.02", uncertainty_mode="fixed", role="y"),
                ColumnMeta("Δx", unit="m", role="x_err"),
                ColumnMeta("Δy", unit="s", role="y_err"),
            ],
            rows=[
                ["0.20", "0.90", "0.005", "0.02"],
                ["0.35", "1.19", "0.005", "0.02"],
                ["0.50", "1.42", "0.005", "0.02"],
                ["0.65", "1.62", "0.005", "0.02"],
                ["0.80", "1.80", "0.005", "0.02"],
                ["0.95", "1.96", "0.005", "0.02"],
                ["1.10", "2.11", "0.005", "0.03"],
                ["1.25", "2.24", "0.005", "0.03"],
            ],
        ),
        "IB Chemistry: Enzyme Rate Trials (Replicate Aggregator)": Dataset(
            name="Catalase Reaction Rate by Temperature",
            columns=[
                ColumnMeta("Temperature", unit="°C", uncertainty="0.5", uncertainty_mode="fixed"),
                ColumnMeta("Trial 1", unit="mL/s"),
                ColumnMeta("Trial 2", unit="mL/s"),
                ColumnMeta("Trial 3", unit="mL/s"),
                ColumnMeta("Trial 4", unit="mL/s"),
                ColumnMeta("Trial 5", unit="mL/s"),
            ],
            rows=[
                ["10", "0.42", "0.45", "0.40", "0.44", "0.41"],
                ["20", "0.88", "0.91", "0.85", "0.90", "0.87"],
                ["30", "1.52", "1.48", "1.55", "1.50", "1.54"],
                ["40", "1.96", "2.02", "1.91", "1.98", "1.95"],
                ["50", "1.12", "1.05", "1.18", "1.10", "1.09"],
            ],
        ),
        "One-Way ANOVA & Tukey's HSD: Plant Growth": Dataset(
            name="Plant Dry Weight by Fertilizer",
            columns=[
                ColumnMeta("Control", unit="g", uncertainty="0.01", uncertainty_mode="fixed"),
                ColumnMeta("Treatment A", unit="g", uncertainty="0.01", uncertainty_mode="fixed"),
                ColumnMeta("Treatment B", unit="g", uncertainty="0.01", uncertainty_mode="fixed"),
                ColumnMeta("Treatment C", unit="g", uncertainty="0.01", uncertainty_mode="fixed"),
            ],
            rows=[
                ["4.17", "4.81", "6.31", "5.12"],
                ["5.58", "4.17", "5.12", "5.89"],
                ["5.18", "4.41", "5.54", "6.02"],
                ["6.11", "3.59", "5.50", "5.45"],
                ["4.50", "5.87", "5.37", "5.73"],
                ["4.61", "3.83", "5.29", "6.21"],
                ["5.17", "6.03", "4.92", "5.64"],
                ["4.53", "4.89", "6.15", "5.91"],
                ["5.33", "4.32", "5.80", "5.48"],
                ["5.14", "4.69", "5.26", "5.82"],
            ],
        ),
        "Two-Way ANOVA: Supplement & Dose": Dataset(
            name="Tooth Growth (Two-Way ANOVA)",
            columns=[
                ColumnMeta("Supplement"),
                ColumnMeta("Dose"),
                ColumnMeta("Length", unit="mm", uncertainty="0.1", uncertainty_mode="fixed"),
            ],
            rows=[
                ["OJ", "Low", "15.2"], ["OJ", "Low", "17.6"], ["OJ", "Low", "14.5"], ["OJ", "Low", "16.8"], ["OJ", "Low", "15.9"],
                ["OJ", "High", "25.5"], ["OJ", "High", "26.4"], ["OJ", "High", "24.8"], ["OJ", "High", "27.1"], ["OJ", "High", "26.0"],
                ["VC", "Low", "7.3"], ["VC", "Low", "8.2"], ["VC", "Low", "9.1"], ["VC", "Low", "7.9"], ["VC", "Low", "8.6"],
                ["VC", "High", "23.6"], ["VC", "High", "24.9"], ["VC", "High", "25.1"], ["VC", "High", "23.2"], ["VC", "High", "24.4"],
            ],
        ),
        "Paired t-test / Wilcoxon: Pre vs Post Training": Dataset(
            name="Reaction Time Before & After Training",
            columns=[
                ColumnMeta("Before", unit="ms", uncertainty="1", uncertainty_mode="fixed"),
                ColumnMeta("After", unit="ms", uncertainty="1", uncertainty_mode="fixed"),
            ],
            rows=[
                ["312", "278"], ["298", "265"], ["345", "301"], ["287", "269"],
                ["329", "288"], ["304", "272"], ["351", "310"], ["295", "260"],
                ["318", "285"], ["334", "294"], ["308", "276"], ["322", "281"],
            ],
        ),
        "Correlation Matrix & PCA: Environmental Sensors": Dataset(
            name="Watershed Water Quality Measurements",
            columns=[
                ColumnMeta("Temp", unit="°C", uncertainty="0.1", uncertainty_mode="fixed"),
                ColumnMeta("Dissolved_O2", unit="mg/L", uncertainty="0.2", uncertainty_mode="fixed"),
                ColumnMeta("pH", unit="", uncertainty="0.05", uncertainty_mode="fixed"),
                ColumnMeta("Turbidity", unit="NTU", uncertainty="0.5", uncertainty_mode="fixed"),
                ColumnMeta("Conductivity", unit="µS/cm", uncertainty="2", uncertainty_mode="fixed"),
            ],
            rows=[
                ["12.1", "10.6", "7.4", "3.2", "210"],
                ["14.5", "9.9", "7.3", "4.1", "235"],
                ["16.8", "9.3", "7.5", "5.0", "260"],
                ["18.2", "8.7", "7.2", "6.4", "295"],
                ["20.4", "8.1", "7.1", "7.9", "320"],
                ["22.0", "7.6", "7.0", "9.2", "355"],
                ["23.5", "7.2", "6.9", "11.1", "390"],
                ["19.1", "8.5", "7.2", "6.8", "305"],
                ["15.3", "9.6", "7.4", "4.5", "248"],
                ["13.0", "10.3", "7.5", "3.6", "222"],
                ["21.2", "7.8", "7.0", "8.5", "340"],
                ["17.6", "9.0", "7.3", "5.7", "278"],
            ],
        ),
        "Chi-Square Contingency: Study Method vs Outcome": Dataset(
            name="Study Method vs Exam Pass",
            columns=[
                ColumnMeta("Method"),
                ColumnMeta("Outcome"),
            ],
            rows=(
                [["Active Recall", "Pass"]] * 28
                + [["Active Recall", "Fail"]] * 6
                + [["Rereading", "Pass"]] * 15
                + [["Rereading", "Fail"]] * 19
                + [["Practice Tests", "Pass"]] * 31
                + [["Practice Tests", "Fail"]] * 5
            ),
        ),
    }
