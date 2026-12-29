"""Excel-like interactive spreadsheet widget and safe formula evaluator for StatLab GTK 3."""

from __future__ import annotations

import math
import re
from typing import Callable

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gtk  # noqa: E402

import numpy as np  # noqa: E402

from .data_model import (  # noqa: E402
    COLUMN_ROLES,
    ColumnMeta,
    Dataset,
    describe_variable,
    pretty_var_name,
    role_tooltip,
    try_parse_float,
)

_CELL_REF_RE = re.compile(r"\b([A-Za-z]{1,2})(\d+)\b")
_FUNC_RANGE_RE = re.compile(
    r"\b(SUM|AVERAGE|AVG|MEAN|STDEV|SD|MEDIAN|MIN|MAX|COUNT)\s*\(\s*([A-Za-z]{1,2})(\d+)\s*:\s*([A-Za-z]{1,2})(\d+)\s*\)",
    re.IGNORECASE,
)
_SAFE_FORMULA_ENV = {
    "__builtins__": {},
    "abs": abs, "ABS": abs,
    "round": round, "ROUND": round,
    "sqrt": math.sqrt, "SQRT": math.sqrt,
    "ln": math.log, "LN": math.log,
    "log": math.log10, "LOG": math.log10, "LOG10": math.log10,
    "exp": math.exp, "EXP": math.exp,
    "sin": math.sin, "SIN": math.sin,
    "cos": math.cos, "COS": math.cos,
    "tan": math.tan, "TAN": math.tan,
    "pi": math.pi, "PI": math.pi,
    "pow": pow, "POW": pow,
    "min": min, "MIN": min,
    "max": max, "MAX": max,
}
_ROLE_CSS_MAP = {
    "x": "excel-role-x",
    "y": "excel-role-y",
    "series": "excel-role-series",
    "trial": "excel-role-trial",
    "group": "excel-role-group",
    "x_err": "excel-role-err",
    "y_err": "excel-role-err",
    "ignore": "excel-role-ignore",
}
_ALL_ROLE_CLASSES = tuple(dict.fromkeys(_ROLE_CSS_MAP.values()))


def _set_css_class(widget: Gtk.Widget, cls: str, active: bool) -> None:
    ctx = widget.get_style_context()
    if active:
        ctx.add_class(cls)
    else:
        ctx.remove_class(cls)


def col_index_to_letter(idx: int) -> str:
    """Convert 0-based column index to Excel letter (0->A, 25->Z, 26->AA)."""
    out = ""
    n = idx + 1
    while n > 0:
        n, rem = divmod(n - 1, 26)
        out = chr(ord("A") + rem) + out
    return out


def col_letter_to_index(letters: str) -> int:
    idx = 0
    for ch in letters.upper():
        idx = idx * 26 + (ord(ch) - ord("A") + 1)
    return max(0, idx - 1)


def evaluate_formula(
    expr: str,
    dataset: Dataset,
    _depth: int = 0,
    _memo: dict[tuple[int, int], float | None] | None = None,
) -> str:
    """Safely evaluate basic Excel-style formulas like '=SUM(A1:A5)', '=AVERAGE(B1:B5)', '=A1*2+1'."""
    if _depth > 6:
        return "#CYCLE!"
    text = expr.strip()
    if not text.startswith("="):
        return text
    body = text[1:].strip()
    if not body:
        return ""
    if _memo is None:
        _memo = {}

    rows = dataset.rows
    nrows = len(rows)
    ncols = len(dataset.columns)

    def _cell_num(ci: int, ri: int) -> float | None:
        if ri < 0 or ri >= nrows or ci < 0 or ci >= ncols:
            return None
        key = (ri, ci)
        if key in _memo:
            return _memo[key]
        raw = rows[ri][ci]
        if raw.startswith("=") or (raw and raw.lstrip().startswith("=")):
            raw = evaluate_formula(raw, dataset, _depth + 1, _memo)
        v = try_parse_float(raw)
        _memo[key] = v
        return v

    def _range_vals(c1: str, r1: str, c2: str, r2: str) -> list[float]:
        ci1, ri1 = col_letter_to_index(c1), int(r1) - 1
        ci2, ri2 = col_letter_to_index(c2), int(r2) - 1
        lo_c, hi_c = (ci1, ci2) if ci1 <= ci2 else (ci2, ci1)
        lo_r, hi_r = (ri1, ri2) if ri1 <= ri2 else (ri2, ri1)
        vals: list[float] = []
        for r in range(lo_r, hi_r + 1):
            for c in range(lo_c, hi_c + 1):
                v = _cell_num(c, r)
                if v is not None:
                    vals.append(v)
        return vals

    def _eval_range_func(match: re.Match[str]) -> str:
        fn = match.group(1).upper()
        vals = _range_vals(match.group(2), match.group(3), match.group(4), match.group(5))
        if fn == "COUNT":
            return str(len(vals))
        if not vals:
            return "0"
        if fn == "SUM":
            return repr(float(sum(vals)))
        if fn in ("AVERAGE", "AVG", "MEAN"):
            return repr(float(sum(vals) / len(vals)))
        if fn == "MIN":
            return repr(float(min(vals)))
        if fn == "MAX":
            return repr(float(max(vals)))
        arr = np.array(vals, dtype=float)
        if fn in ("STDEV", "SD"):
            return repr(float(np.std(arr, ddof=1)) if len(arr) > 1 else 0.0)
        if fn == "MEDIAN":
            return repr(float(np.median(arr)))
        return "0"

    parsed = _FUNC_RANGE_RE.sub(_eval_range_func, body)

    def _repl_cell(match: re.Match[str]) -> str:
        v = _cell_num(col_letter_to_index(match.group(1)), int(match.group(2)) - 1)
        return repr(v) if v is not None else "0.0"

    parsed = _CELL_REF_RE.sub(_repl_cell, parsed).replace("^", "**")
    if "__" in parsed:
        return "#ERR!"
    try:
        val = eval(parsed, _SAFE_FORMULA_ENV, {})  # noqa: S307
        if isinstance(val, (int, float)) and math.isfinite(val):
            return f"{val:.6g}"
        return str(val)
    except Exception:
        return "#ERR!"


def resolve_dataset_formulas(dataset: Dataset) -> Dataset:
    """Return a copy of `dataset` with any '=...' formula cells evaluated to values."""
    has_formula = any(
        cell.startswith("=") or (cell and cell.lstrip().startswith("="))
        for row in dataset.rows
        for cell in row
    )
    if not has_formula:
        return dataset
    memo: dict[tuple[int, int], float | None] = {}
    eval_rows = [
        [
            evaluate_formula(cell, dataset, 0, memo)
            if (cell.startswith("=") or (cell and cell.lstrip().startswith("=")))
            else cell
            for cell in row
        ]
        for row in dataset.rows
    ]
    return Dataset(
        name=dataset.name,
        columns=[
            ColumnMeta(c.name, c.unit, c.uncertainty, c.uncertainty_mode, c.role)
            for c in dataset.columns
        ],
        rows=eval_rows,
    )


class ExcelSpreadsheetWidget(Gtk.Box):
    """Excel-like interactive spreadsheet widget with formula bar, inline headers,
    arrow/Tab/Enter navigation, multi-cell Ctrl+V paste, Ctrl+Z undo, and live stats."""

    def __init__(
        self,
        dataset: Dataset,
        on_changed: Callable[[], None],
        notation_getter: Callable[[], str],
        on_selection_changed: Callable[[set[int], set[int]], None] | None = None,
        flag_outliers_getter: Callable[[], bool] | None = None,
    ) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.dataset = dataset
        self._on_changed = on_changed
        self._notation_getter = notation_getter
        self._on_selection_changed = on_selection_changed
        self._flag_outliers_getter = flag_outliers_getter or (lambda: True)

        self._active_row: int = 0
        self._active_col: int = 0
        self.selected_rows: set[int] = set()
        self.selected_cols: set[int] = set()
        self._anchor_row: int | None = None
        self._anchor_col: int | None = None
        self._drag_mode: str | None = None  # "row" or "col"
        self._cells: dict[tuple[int, int], Gtk.Entry] = {}
        self._header_entries: dict[int, Gtk.Entry] = {}
        self._role_combos: dict[int, Gtk.ComboBoxText] = {}
        self._col_hdr_widgets: dict[int, Gtk.EventBox] = {}
        self._row_hdr_widgets: dict[int, Gtk.EventBox] = {}
        self._syncing = False
        self._has_formulas = False
        self._undo_stack: list[dict] = []
        self._redo_stack: list[dict] = []

        # ── Formula / Active Cell Bar (Excel style: [ B4 ]  fx  [ value / formula ]) ──
        fbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        fbar.get_style_context().add_class("excel-formula-bar")
        fbar.set_no_show_all(True)
        self._fbar = fbar

        self._cell_ref_lbl = Gtk.Label(label="A1")
        self._cell_ref_lbl.set_width_chars(5)
        self._cell_ref_lbl.get_style_context().add_class("excel-cell-ref")
        fbar.pack_start(self._cell_ref_lbl, False, False, 0)

        fx_lbl = Gtk.Label(label="fx")
        fx_lbl.get_style_context().add_class("excel-fx-lbl")
        fbar.pack_start(fx_lbl, False, False, 2)

        self._formula_entry = Gtk.Entry()
        self._formula_entry.set_placeholder_text("Enter value or formula (e.g. =AVERAGE(A1:A5), =A1*2+1)")
        self._formula_entry.get_style_context().add_class("excel-formula-input")
        self._formula_entry.connect("activate", self._on_formula_commit)
        self._formula_entry.connect("changed", self._on_formula_typing)
        fbar.pack_start(self._formula_entry, True, True, 0)

        self._col_stats_lbl = Gtk.Label(label="")
        self._col_stats_lbl.get_style_context().add_class("statlab-muted")
        fbar.pack_end(self._col_stats_lbl, False, False, 6)

        self.pack_start(fbar, False, False, 0)

        # ── Scrollable Excel Grid ──
        self._sw = Gtk.ScrolledWindow()
        self._sw.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self._sw.set_shadow_type(Gtk.ShadowType.NONE)
        self._sw.get_style_context().add_class("excel-scroll")

        self._grid = Gtk.Grid()
        self._grid.set_column_spacing(0)
        self._grid.set_row_spacing(0)
        self._grid.get_style_context().add_class("excel-grid")
        self._grid.set_can_focus(True)
        self._grid.connect("key-press-event", self._on_grid_key_press)
        self._grid.connect("button-release-event", self._on_global_release)
        self._sw.add(self._grid)
        self.pack_start(self._sw, True, True, 0)

        self.rebuild(dataset)

    def _snapshot(self) -> dict:
        return self.dataset.to_dict()

    def _push_undo(self) -> None:
        self._undo_stack.append(self._snapshot())
        if len(self._undo_stack) > 40:
            self._undo_stack.pop(0)
        self._redo_stack.clear()

    def undo(self) -> bool:
        if not self._undo_stack:
            return False
        self._redo_stack.append(self._snapshot())
        prev = Dataset.from_dict(self._undo_stack.pop())
        self.dataset.columns = prev.columns
        self.dataset.rows = prev.rows
        self.rebuild(self.dataset)
        self._on_changed()
        return True

    def redo(self) -> bool:
        if not self._redo_stack:
            return False
        self._undo_stack.append(self._snapshot())
        nxt = Dataset.from_dict(self._redo_stack.pop())
        self.dataset.columns = nxt.columns
        self.dataset.rows = nxt.rows
        self.rebuild(self.dataset)
        self._on_changed()
        return True

    def rebuild(self, dataset: Dataset, focus_cell: tuple[int, int] | None = None) -> None:
        self.dataset = dataset
        self.dataset.ensure_rectangular()
        # Keep at least 8 visible rows so sheet always feels spacious like Excel
        while len(self.dataset.rows) < 8:
            self.dataset.rows.append([""] * len(self.dataset.columns))

        for child in list(self._grid.get_children()):
            self._grid.remove(child)
        self._cells.clear()
        self._header_entries.clear()
        self._role_combos.clear()
        self._col_hdr_widgets.clear()
        self._row_hdr_widgets.clear()

        ncols = len(self.dataset.columns)
        nrows = len(self.dataset.rows)
        self.selected_rows = {r for r in self.selected_rows if 0 <= r < nrows}
        self.selected_cols = {c for c in self.selected_cols if 0 <= c < ncols}
        resolved = resolve_dataset_formulas(self.dataset)
        self._has_formulas = resolved is not self.dataset
        outliers = resolved.outlier_cells() if self._flag_outliers_getter() else set()

        # Corner cell (0, 0) — click to select/deselect entire sheet
        corner_ev = Gtk.EventBox()
        corner_ev.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        corner_ev.set_size_request(50, 26)
        corner_ev.get_style_context().add_class("excel-corner")
        corner_ev.set_tooltip_text("Click to select all rows")
        corner_lbl = Gtk.Label(label="All")
        corner_ev.add(corner_lbl)
        corner_ev.connect("button-press-event", self._on_corner_press)
        self._grid.attach(corner_ev, 0, 0, 1, 1)

        # Row 0: Clickable / draggable Excel column letters (A, B, C, ...)
        for ci in range(ncols):
            ev = Gtk.EventBox()
            ev.add_events(
                Gdk.EventMask.BUTTON_PRESS_MASK
                | Gdk.EventMask.BUTTON_RELEASE_MASK
                | Gdk.EventMask.ENTER_NOTIFY_MASK
            )
            ev.set_size_request(118, 25)
            ev.get_style_context().add_class("excel-col-letter")
            ev.set_tooltip_text("Click/drag to highlight column; right-click for menu")
            lbl = Gtk.Label(label=col_index_to_letter(ci))
            ev.add(lbl)
            ev.connect("button-press-event", self._on_col_hdr_press, ci)
            ev.connect("enter-notify-event", self._on_col_hdr_enter, ci)
            ev.connect("button-release-event", self._on_global_release)
            self._grid.attach(ev, ci + 1, 0, 1, 1)
            self._col_hdr_widgets[ci] = ev

        # Row 1: Editable column names (with unit/± hint tooltip)
        hdr_tag = Gtk.Label(label="Name")
        hdr_tag.set_size_request(50, 28)
        hdr_tag.get_style_context().add_class("excel-row-num")
        self._grid.attach(hdr_tag, 0, 1, 1, 1)

        for ci, meta in enumerate(self.dataset.columns):
            he = Gtk.Entry()
            he.set_text(pretty_var_name(meta.name))
            he.set_width_chars(12)
            blurb = describe_variable(meta.name, meta.role if meta.role != "auto" else "")
            he.set_tooltip_text(f"{blurb} ({meta.format_axis_label(self._notation_getter())})")
            he.get_style_context().add_class("excel-header-cell")
            he.connect("activate", self._on_header_commit, ci)
            he.connect("focus-out-event", self._on_header_focus_out, ci)
            self._grid.attach(he, ci + 1, 1, 1, 1)
            self._header_entries[ci] = he

        # Row 2: Inline Color-Coded Column Role Selector (X, Y, Series, Trial, Group, Δx, Δy, Ignore)
        role_tag = Gtk.Label(label="Role")
        role_tag.set_size_request(50, 26)
        role_tag.get_style_context().add_class("excel-row-num")
        role_tag.set_tooltip_text("Assign Trial, Group, Series, or XY role")
        self._grid.attach(role_tag, 0, 2, 1, 1)

        self._syncing = True
        try:
            for ci, meta in enumerate(self.dataset.columns):
                rc = Gtk.ComboBoxText()
                for rid, rlbl, _rtip in COLUMN_ROLES:
                    rc.append(rid, rlbl)
                rc.set_active_id(meta.role if any(r[0] == meta.role for r in COLUMN_ROLES) else "auto")
                rc.set_tooltip_text(role_tooltip(meta.role))
                rc.get_style_context().add_class("excel-role-combo")
                self._apply_role_class(rc, meta.role)
                rc.connect("changed", self._on_col_role_changed, ci)
                self._grid.attach(rc, ci + 1, 2, 1, 1)
                self._role_combos[ci] = rc
        finally:
            self._syncing = False

        # Rows 3..nrows+2: Data rows with clickable / draggable 1-based row numbers
        for ri in range(nrows):
            self._attach_data_row(ri, ncols, resolved, outliers)

        self._grid.show_all()

        # Clamp active cell & optionally restore focus
        self._active_row = min(self._active_row, max(0, nrows - 1))
        self._active_col = min(self._active_col, max(0, ncols - 1))
        if focus_cell and focus_cell in self._cells:
            self._active_row, self._active_col = focus_cell
            self._cells[focus_cell].grab_focus()
        self._apply_selection_visuals()
        self._update_formula_bar()

    def _attach_data_row(
        self,
        ri: int,
        ncols: int,
        resolved: Dataset | None = None,
        outliers: set[tuple[int, int]] | None = None,
    ) -> list[Gtk.Widget]:
        rev = Gtk.EventBox()
        rev.add_events(
            Gdk.EventMask.BUTTON_PRESS_MASK
            | Gdk.EventMask.BUTTON_RELEASE_MASK
            | Gdk.EventMask.ENTER_NOTIFY_MASK
        )
        rev.set_size_request(50, 28)
        rev.get_style_context().add_class("excel-row-num")
        rev.set_tooltip_text("Click/drag to highlight row; right-click for menu")
        rev.add(Gtk.Label(label=str(ri + 1)))
        rev.connect("button-press-event", self._on_row_hdr_press, ri)
        rev.connect("enter-notify-event", self._on_row_hdr_enter, ri)
        rev.connect("button-release-event", self._on_global_release)
        self._grid.attach(rev, 0, ri + 3, 1, 1)
        self._row_hdr_widgets[ri] = rev
        created: list[Gtk.Widget] = [rev]

        raw_row = self.dataset.rows[ri]
        disp_row = resolved.rows[ri] if resolved is not None and ri < len(resolved.rows) else raw_row
        out_set = outliers or set()
        for ci in range(ncols):
            raw_val = raw_row[ci]
            is_form = raw_val.startswith("=") or (raw_val and raw_val.lstrip().startswith("="))
            entry = Gtk.Entry()
            entry.set_text(disp_row[ci] if is_form else raw_val)
            entry.set_width_chars(12)
            entry.get_style_context().add_class("excel-cell")
            if is_form:
                entry.get_style_context().add_class("excel-formula-cell")
                entry.set_tooltip_text(f"Formula: {raw_val}")
            if (ri, ci) in out_set:
                entry.get_style_context().add_class("excel-outlier-cell")
            entry.connect("focus-in-event", self._on_cell_focus_in, ri, ci)
            entry.connect("focus-out-event", self._on_cell_focus_out, ri, ci)
            entry.connect("key-press-event", self._on_cell_key_press, ri, ci)
            entry.connect("paste-clipboard", self._on_cell_paste, ri, ci)
            self._grid.attach(entry, ci + 1, ri + 3, 1, 1)
            self._cells[(ri, ci)] = entry
            created.append(entry)
        return created

    def refresh_outliers(self, resolved: Dataset | None = None) -> None:
        """Update outlier cell highlight CSS in-place without rebuilding widgets."""
        outliers = (
            (resolved or resolve_dataset_formulas(self.dataset)).outlier_cells()
            if self._flag_outliers_getter()
            else set()
        )
        for key, entry in self._cells.items():
            _set_css_class(entry, "excel-outlier-cell", key in outliers)

    def _apply_role_class(self, widget: Gtk.Widget, role: str) -> None:
        ctx = widget.get_style_context()
        for cls in _ALL_ROLE_CLASSES:
            ctx.remove_class(cls)
        mapped = _ROLE_CSS_MAP.get(role)
        if mapped:
            ctx.add_class(mapped)

    def _on_col_role_changed(self, combo: Gtk.ComboBoxText, ci: int) -> None:
        if self._syncing or not (0 <= ci < len(self.dataset.columns)):
            return
        new_role = combo.get_active_id() or "auto"
        meta = self.dataset.columns[ci]
        if meta.role == new_role:
            return
        self._push_undo()
        # Keep unique single-column roles clean when explicitly reassigned
        if new_role in ("x", "x_err", "y_err"):
            for idx_other, other in enumerate(self.dataset.columns):
                if idx_other != ci and other.role == new_role:
                    other.role = "auto"
                    if idx_other in self._role_combos:
                        self._syncing = True
                        self._role_combos[idx_other].set_active_id("auto")
                        self._apply_role_class(self._role_combos[idx_other], "auto")
                        self._role_combos[idx_other].set_tooltip_text(role_tooltip("auto"))
                        self._syncing = False
        meta.role = new_role
        self._apply_role_class(combo, new_role)
        combo.set_tooltip_text(role_tooltip(new_role))
        if ci in self._header_entries:
            self._header_entries[ci].set_tooltip_text(
                f"{describe_variable(meta.name, new_role if new_role != 'auto' else '')} ({meta.format_axis_label(self._notation_getter())})"
            )
        self._on_changed()

    # ---- Row & Column Header Highlighting & Context Menus ----

    def _notify_selection(self) -> None:
        if self._on_selection_changed:
            self._on_selection_changed(set(self.selected_rows), set(self.selected_cols))

    def _apply_selection_visuals(self) -> None:
        for ri, ev in self._row_hdr_widgets.items():
            sel = ri in self.selected_rows
            _set_css_class(ev, "excel-sel-hdr", sel)
            if ev.get_child() is not None:
                _set_css_class(ev.get_child(), "excel-sel-hdr", sel)
        for ci, ev in self._col_hdr_widgets.items():
            sel = ci in self.selected_cols
            _set_css_class(ev, "excel-sel-hdr", sel)
            if ev.get_child() is not None:
                _set_css_class(ev.get_child(), "excel-sel-hdr", sel)
        for (ri, ci), entry in self._cells.items():
            _set_css_class(entry, "excel-sel-cell", ri in self.selected_rows or ci in self.selected_cols)
        self._notify_selection()

    def clear_selection(self) -> None:
        if self.selected_rows or self.selected_cols:
            self.selected_rows.clear()
            self.selected_cols.clear()
            self._apply_selection_visuals()

    def _on_corner_press(self, _w, event) -> bool:
        if event.button == 1:
            if len(self.selected_rows) == len(self.dataset.rows) and len(self.selected_rows) > 0:
                self.selected_rows.clear()
                self.selected_cols.clear()
            else:
                self.selected_rows = set(range(len(self.dataset.rows)))
                self.selected_cols.clear()
            self._apply_selection_visuals()
            self._grid.grab_focus()
        return True

    def _handle_hdr_press(self, event, idx: int, kind: str) -> bool:
        is_row = kind == "row"
        sel = self.selected_rows if is_row else self.selected_cols
        other = self.selected_cols if is_row else self.selected_rows
        anchor = self._anchor_row if is_row else self._anchor_col

        if event.button == 3:
            if idx not in sel:
                other.clear()
                sel.clear()
                sel.add(idx)
                if is_row:
                    self._anchor_row = idx
                else:
                    self._anchor_col = idx
                self._apply_selection_visuals()
            (self._popup_row_menu if is_row else self._popup_col_menu)(event, idx)
            return True
        if event.button == 1:
            other.clear()
            shift = bool(event.state & Gdk.ModifierType.SHIFT_MASK)
            ctrl = bool(event.state & Gdk.ModifierType.CONTROL_MASK)
            if shift and anchor is not None:
                lo, hi = sorted((anchor, idx))
                sel.clear()
                sel.update(range(lo, hi + 1))
            elif ctrl:
                sel.symmetric_difference_update({idx})
                anchor = idx
            else:
                sel.clear()
                sel.add(idx)
                anchor = idx
                self._drag_mode = kind
            if is_row:
                self._anchor_row = anchor
                self._active_row = idx
            else:
                self._anchor_col = anchor
                self._active_col = idx
            self._apply_selection_visuals()
            self._update_formula_bar()
            self._grid.grab_focus()
            return True
        return False

    def _handle_hdr_enter(self, event, idx: int, kind: str) -> bool:
        anchor = self._anchor_row if kind == "row" else self._anchor_col
        if self._drag_mode == kind and (event.state & Gdk.ModifierType.BUTTON1_MASK) and anchor is not None:
            sel = self.selected_rows if kind == "row" else self.selected_cols
            lo, hi = sorted((anchor, idx))
            sel.clear()
            sel.update(range(lo, hi + 1))
            self._apply_selection_visuals()
        return False

    def _on_row_hdr_press(self, _w, event, ri: int) -> bool:
        return self._handle_hdr_press(event, ri, "row")

    def _on_row_hdr_enter(self, _w, event, ri: int) -> bool:
        return self._handle_hdr_enter(event, ri, "row")

    def _on_col_hdr_press(self, _w, event, ci: int) -> bool:
        return self._handle_hdr_press(event, ci, "col")

    def _on_col_hdr_enter(self, _w, event, ci: int) -> bool:
        return self._handle_hdr_enter(event, ci, "col")

    def _on_global_release(self, *_args) -> bool:
        self._drag_mode = None
        return False

    def _popup_row_menu(self, event, ri: int) -> None:
        menu = Gtk.Menu()
        count = len(self.selected_rows) or 1
        items = [
            ("Insert Row Above", lambda *_: self.insert_row_at(ri)),
            ("Insert Row Below", lambda *_: self.insert_row_at(ri + 1)),
            (f"Delete {count} Highlighted Row{'s' if count > 1 else ''}", lambda *_: self.delete_selected_rows()),
            (f"Clear {count} Row{'s' if count > 1 else ''}", lambda *_: self.clear_selected_rows()),
        ]
        for lbl, cb in items:
            mi = Gtk.MenuItem(label=lbl)
            mi.connect("activate", cb)
            menu.append(mi)
        menu.show_all()
        menu.popup_at_pointer(event)

    def _popup_col_menu(self, event, ci: int) -> None:
        menu = Gtk.Menu()
        count = len(self.selected_cols) or 1
        for lbl, cb in (
            ("Insert Column Left", lambda *_: self.insert_col_at(ci)),
            ("Insert Column Right", lambda *_: self.insert_col_at(ci + 1)),
            (f"Delete {count} Highlighted Column{'s' if count > 1 else ''}", lambda *_: self.delete_selected_cols()),
            (f"Clear {count} Column{'s' if count > 1 else ''}", lambda *_: self.clear_selected_cols()),
        ):
            mi = Gtk.MenuItem(label=lbl)
            mi.connect("activate", cb)
            menu.append(mi)
        menu.append(Gtk.SeparatorMenuItem())
        role_sub = Gtk.Menu()
        for rid, rlbl, rtip in COLUMN_ROLES:
            rmi = Gtk.MenuItem(label=f"{rlbl} — {rtip}")
            rmi.connect("activate", lambda _w, r=rid: self.set_selected_cols_role(r))
            role_sub.append(rmi)
        role_root = Gtk.MenuItem(label="Set Column Role")
        role_root.set_submenu(role_sub)
        menu.append(role_root)
        menu.show_all()
        menu.popup_at_pointer(event)

    def insert_row_at(self, idx: int) -> None:
        self._push_undo()
        self.dataset.insert_row(idx)
        self.selected_rows.clear()
        self.rebuild(self.dataset, focus_cell=(idx, self._active_col))
        self._on_changed()

    def insert_col_at(self, idx: int) -> None:
        self._push_undo()
        self.dataset.insert_column(idx)
        self.selected_cols.clear()
        self.rebuild(self.dataset, focus_cell=(self._active_row, idx))
        self._on_changed()

    def delete_selected_rows(self) -> int:
        targets = sorted(self.selected_rows) if self.selected_rows else [self._active_row]
        if not targets:
            return 0
        self._push_undo()
        removed = self.dataset.delete_rows(targets)
        self.selected_rows.clear()
        self.rebuild(self.dataset)
        self._on_changed()
        return removed

    def delete_selected_cols(self) -> int:
        targets = sorted(self.selected_cols) if self.selected_cols else [self._active_col]
        if not targets or len(self.dataset.columns) <= 1:
            return 0
        self._push_undo()
        removed = self.dataset.delete_columns(targets)
        self.selected_cols.clear()
        self.rebuild(self.dataset)
        self._on_changed()
        return removed

    def clear_selected_rows(self) -> None:
        targets = sorted(self.selected_rows) if self.selected_rows else [self._active_row]
        self._push_undo()
        for r in targets:
            if 0 <= r < len(self.dataset.rows):
                self.dataset.rows[r] = [""] * len(self.dataset.columns)
        self.rebuild(self.dataset)
        self._on_changed()

    def clear_selected_cols(self) -> None:
        targets = sorted(self.selected_cols) if self.selected_cols else [self._active_col]
        self._push_undo()
        for c in targets:
            if 0 <= c < len(self.dataset.columns):
                for row in self.dataset.rows:
                    row[c] = ""
        self.rebuild(self.dataset)
        self._on_changed()

    def set_selected_cols_role(self, role: str) -> None:
        targets = sorted(self.selected_cols) if self.selected_cols else [self._active_col]
        self._push_undo()
        for c in targets:
            if 0 <= c < len(self.dataset.columns):
                self.dataset.columns[c].role = role
        self.rebuild(self.dataset)
        self._on_changed()

    def _on_grid_key_press(self, _w, event) -> bool:
        key = event.keyval
        ctrl = bool(event.state & Gdk.ModifierType.CONTROL_MASK)
        if ctrl and key in (Gdk.KEY_z, Gdk.KEY_Z):
            self.undo()
            return True
        if ctrl and key in (Gdk.KEY_y, Gdk.KEY_Y):
            self.redo()
            return True
        if key in (Gdk.KEY_Delete, Gdk.KEY_BackSpace) or (ctrl and key in (Gdk.KEY_minus, Gdk.KEY_KP_Subtract)):
            if self.selected_rows:
                self.delete_selected_rows()
                return True
            if self.selected_cols:
                self.delete_selected_cols()
                return True
        if key == Gdk.KEY_Escape:
            self.clear_selection()
            return True
        return False

    def _update_formula_bar(self) -> None:
        if not self._fbar.get_visible():
            return
        r, c = self._active_row, self._active_col
        self._cell_ref_lbl.set_label(f"{col_index_to_letter(c)}{r + 1}")
        self._syncing = True
        try:
            raw = self.dataset.rows[r][c] if (0 <= r < len(self.dataset.rows) and 0 <= c < len(self.dataset.columns)) else ""
            self._formula_entry.set_text(raw)
        finally:
            self._syncing = False

        # Live Excel-style column summary (Count / Sum / Avg)
        if 0 <= c < len(self.dataset.columns):
            resolved = resolve_dataset_formulas(self.dataset)
            arr = resolved.numeric_values(resolved.columns[c].name)
            if len(arr) > 0:
                self._col_stats_lbl.set_label(
                    f"Col {col_index_to_letter(c)}  •  Count: {len(arr)}  •  Sum: {float(np.sum(arr)):.4g}  •  Avg: {float(np.mean(arr)):.4g}"
                )
            else:
                self._col_stats_lbl.set_label(f"Col {col_index_to_letter(c)}")

    def _commit_cell(self, ri: int, ci: int, new_text: str, *, notify: bool = True) -> None:
        if not (0 <= ri < len(self.dataset.rows) and 0 <= ci < len(self.dataset.columns)):
            return
        cleaned = new_text.strip()
        if self.dataset.rows[ri][ci] == cleaned:
            return
        self._push_undo()
        self.dataset.rows[ri][ci] = cleaned
        is_form = cleaned.startswith("=")
        if is_form:
            self._has_formulas = True
        # Refresh formula display on edited cell
        if (ri, ci) in self._cells:
            cell_w = self._cells[(ri, ci)]
            _set_css_class(cell_w, "excel-formula-cell", is_form)
            cell_w.set_tooltip_text(f"Formula: {cleaned}" if is_form else "")
            if is_form:
                self._syncing = True
                cell_w.set_text(evaluate_formula(cleaned, self.dataset))
                self._syncing = False
        # Re-evaluate other formula cells only if the sheet actually contains formulas
        if self._has_formulas:
            any_form = False
            memo: dict[tuple[int, int], float | None] = {}
            for (r2, c2), w2 in self._cells.items():
                raw2 = self.dataset.rows[r2][c2]
                if raw2.startswith("=") or (raw2 and raw2.lstrip().startswith("=")):
                    any_form = True
                    w2.set_text(evaluate_formula(raw2, self.dataset, 0, memo))
            self._has_formulas = any_form
        self._update_formula_bar()
        if notify:
            self._on_changed()

    def _on_header_commit(self, entry: Gtk.Entry, ci: int) -> None:
        self._apply_header_rename(entry, ci)

    def _on_header_focus_out(self, entry: Gtk.Entry, _event, ci: int) -> bool:
        self._apply_header_rename(entry, ci)
        return False

    def _apply_header_rename(self, entry: Gtk.Entry, ci: int) -> None:
        if 0 <= ci < len(self.dataset.columns):
            new_name = pretty_var_name(entry.get_text().strip())
            if new_name and new_name != self.dataset.columns[ci].name:
                self._push_undo()
                self.dataset.columns[ci].name = new_name
                entry.set_text(new_name)
                entry.set_tooltip_text(
                    f"{describe_variable(new_name)} ({self.dataset.columns[ci].format_axis_label(self._notation_getter())})"
                )
                self._on_changed()

    def _on_cell_focus_in(self, entry: Gtk.Entry, _event, ri: int, ci: int) -> bool:
        self._active_row, self._active_col = ri, ci
        self.clear_selection()
        raw = self.dataset.rows[ri][ci]
        # Show raw formula while editing the cell (just like Excel!)
        if raw.strip().startswith("="):
            entry.set_text(raw)
        self._update_formula_bar()
        return False

    def _on_cell_focus_out(self, entry: Gtk.Entry, _event, ri: int, ci: int) -> bool:
        self._commit_cell(ri, ci, entry.get_text())
        return False

    def _on_formula_typing(self, entry: Gtk.Entry) -> None:
        if self._syncing:
            return
        key = (self._active_row, self._active_col)
        if key in self._cells:
            self._cells[key].set_text(entry.get_text())

    def _on_formula_commit(self, entry: Gtk.Entry) -> None:
        self._commit_cell(self._active_row, self._active_col, entry.get_text())
        self._move_focus(self._active_row + 1, self._active_col)

    def _move_focus(self, target_r: int, target_c: int) -> None:
        ncols = len(self.dataset.columns)
        if target_c < 0:
            target_c = 0
        elif target_c >= ncols:
            target_c = 0
            target_r += 1
        if target_r < 0:
            target_r = 0
        if target_r >= len(self.dataset.rows):
            # Auto-append a fresh empty row in-place (no full grid rebuild!)
            new_ri = len(self.dataset.rows)
            self.dataset.rows.append([""] * ncols)
            for w in self._attach_data_row(new_ri, ncols):
                w.show_all()
            if (new_ri, target_c) in self._cells:
                self._cells[(new_ri, target_c)].grab_focus()
            return
        if (target_r, target_c) in self._cells:
            self._cells[(target_r, target_c)].grab_focus()

    def _on_cell_key_press(self, entry: Gtk.Entry, event, ri: int, ci: int) -> bool:
        key = event.keyval
        ctrl = bool(event.state & Gdk.ModifierType.CONTROL_MASK)
        shift = bool(event.state & Gdk.ModifierType.SHIFT_MASK)

        if ctrl and key in (Gdk.KEY_z, Gdk.KEY_Z):
            self.undo()
            return True
        if ctrl and key in (Gdk.KEY_y, Gdk.KEY_Y):
            self.redo()
            return True
        if ctrl and key in (Gdk.KEY_minus, Gdk.KEY_KP_Subtract):
            if self.selected_cols:
                self.delete_selected_cols()
            else:
                self.delete_selected_rows()
            return True
        if key in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            self._commit_cell(ri, ci, entry.get_text())
            self._move_focus(ri - 1 if shift else ri + 1, ci)
            return True
        if key == Gdk.KEY_Tab:
            self._commit_cell(ri, ci, entry.get_text())
            self._move_focus(ri, ci + 1)
            return True
        if key == Gdk.KEY_ISO_Left_Tab:
            self._commit_cell(ri, ci, entry.get_text())
            self._move_focus(ri, max(0, ci - 1))
            return True
        if key == Gdk.KEY_Up:
            self._commit_cell(ri, ci, entry.get_text())
            self._move_focus(max(0, ri - 1), ci)
            return True
        if key == Gdk.KEY_Down:
            self._commit_cell(ri, ci, entry.get_text())
            self._move_focus(ri + 1, ci)
            return True
        if key == Gdk.KEY_Escape:
            # Revert current cell edit
            raw = self.dataset.rows[ri][ci]
            entry.set_text(evaluate_formula(raw, self.dataset) if raw.strip().startswith("=") else raw)
            return True
        return False

    def _on_cell_paste(self, entry: Gtk.Entry, ri: int, ci: int) -> None:
        """Intercept multi-row / multi-column clipboard paste (from Excel/Sheets/CSV) right at (ri, ci)!"""
        clip = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).wait_for_text()
        if not clip:
            return
        lines = [ln for ln in clip.splitlines() if ln.strip()]
        is_block = len(lines) > 1 or "\t" in clip
        if not is_block:
            return

        # Stop single-entry default paste and paste the rectangular block directly into the sheet
        entry.stop_emission_by_name("paste-clipboard")
        self._push_undo()

        delim = "\t" if "\t" in clip else ("," if "," in lines[0] else None)
        parsed = [
            [c.strip() for c in (ln.split(delim) if delim else ln.split())]
            for ln in lines
        ]
        max_w = max(len(r) for r in parsed)

        # If pasting into an empty blank sheet at A1 and row 0 looks like headers, populate headers!
        was_blank = not self.dataset.has_data()
        start_idx = 0
        if was_blank and ri == 0 and ci == 0 and len(parsed) >= 2:
            row0_has_text = any(try_parse_float(v) is None and v for v in parsed[0])
            row1_has_num = any(try_parse_float(v) is not None for v in parsed[1])
            if row0_has_text and row1_has_num:
                from .data_model import _parse_header_meta
                self.dataset.columns = [_parse_header_meta(h or f"Col {k + 1}") for k, h in enumerate(parsed[0])]
                self.dataset.rows = []
                start_idx = 1

        # Auto-expand columns & rows if pasted block exceeds current grid bounds
        while len(self.dataset.columns) < ci + max_w:
            idx = len(self.dataset.columns) + 1
            self.dataset.columns.append(ColumnMeta(name=f"Col {idx}"))
        self.dataset.ensure_rectangular()
        data_rows = parsed[start_idx:]
        while len(self.dataset.rows) < ri + len(data_rows):
            self.dataset.rows.append([""] * len(self.dataset.columns))

        for dr, prow in enumerate(data_rows):
            for dc, val in enumerate(prow):
                self.dataset.rows[ri + dr][ci + dc] = val

        if was_blank and start_idx == 1:
            self.dataset.apply_layout("auto")

        self.rebuild(self.dataset, focus_cell=(ri, ci))
        self._on_changed()

    def active_row(self) -> int:
        return self._active_row

    def active_col(self) -> int:
        return self._active_col
