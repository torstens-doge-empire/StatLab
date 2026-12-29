"""Publication-grade Matplotlib visualization and multi-format export engine for StatLab."""

from __future__ import annotations

import io
import math
import warnings
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Any

import matplotlib
import numpy as np
from matplotlib.figure import Figure
from scipy import stats

# Use crisp modern sans-serif typography with full Unicode math glyph coverage (±, −, η², χ²)
matplotlib.rcParams["font.family"] = "sans-serif"
matplotlib.rcParams["font.sans-serif"] = ["Liberation Sans", "DejaVu Sans", "Noto Sans"]
matplotlib.rcParams["axes.unicode_minus"] = True
matplotlib.rcParams["axes.edgecolor"] = "#334155"
matplotlib.rcParams["axes.linewidth"] = 1.05

from .data_model import ColumnMeta, Dataset, detect_outliers_mask
from .linearize import (
    format_linearized_equations,
    format_transformed_meta,
    linearize_xy_arrays,
)
from .stats_engine import (
    StatResult,
    compute_ib_max_min_gradients,
    fmt_num,
    fmt_p_eq,
    p_to_stars,
)

PALETTES: dict[str, list[str]] = {
    # Colorblind-safe Okabe-Ito palette
    "okabe_ito": ["#0072B2", "#E69F00", "#009E73", "#D55E00", "#CC79A7", "#56B4E9", "#F0E442", "#000000"],
    "muted_research": ["#3B6EA5", "#D95F02", "#1B9E77", "#7570B3", "#E7298A", "#66A61E", "#E6AB02", "#666666"],
    "viridis": ["#440154", "#3B528B", "#21918C", "#5EC962", "#FDE725", "#2C728E", "#472D7B", "#95D840"],
    "tab10": ["#1F77B4", "#FF7F0E", "#2CA02C", "#D62728", "#9467BD", "#8C564B", "#E377C2", "#7F7F7F"],
    "monochrome": ["#111827", "#4B5563", "#9CA3AF", "#374151", "#6B7280", "#D1D5DB", "#1F2937", "#000000"],
}

THEMES: dict[str, dict[str, str]] = {
    "publication_white": {
        "fig_bg": "#FFFFFF",
        "ax_bg": "#FFFFFF",
        "fg": "#111111",
        "grid": "#D1D5DB",
        "spine": "#111111",
        "box_bg": "#F9FAFB",
    },
    "clean_light": {
        "fig_bg": "#F8FAFC",
        "ax_bg": "#FFFFFF",
        "fg": "#1E293B",
        "grid": "#E2E8F0",
        "spine": "#64748B",
        "box_bg": "#F1F5F9",
    },
    "modern_dark": {
        "fig_bg": "#0F172A",
        "ax_bg": "#1E293B",
        "fg": "#F1F5F9",
        "grid": "#334155",
        "spine": "#94A3B8",
        "box_bg": "#0F172A",
    },
    "minimal_gray": {
        "fig_bg": "#FFFFFF",
        "ax_bg": "#F4F4F5",
        "fg": "#18181B",
        "grid": "#FFFFFF",
        "spine": "#52525B",
        "box_bg": "#FFFFFF",
    },
}

CHART_TYPES: list[tuple[str, str]] = [
    ("scatter", "Scatter / XY Plot"),
    ("line", "Line Plot"),
    ("box", "Box Plot + Points"),
    ("violin", "Violin Plot + Points"),
    ("bar", "Bar Chart + Error Bars"),
    ("histogram", "Histogram + Density"),
    ("qq", "Q-Q Normality Plot"),
    ("tukey_ci", "Post-Hoc Mean Diff CI"),
    ("heatmap", "Correlation Heatmap"),
    ("pca_biplot", "PCA Biplot"),
    ("bar_contingency", "Contingency Grouped Bar"),
    ("power_curve", "Power vs Sample Size"),
]

EXPORT_FORMATS: list[tuple[str, str]] = [
    ("png", "PNG (Raster, 150/300/600 DPI)"),
    ("svg", "SVG (Editable Vector)"),
    ("pdf", "PDF (LaTeX / Publication Vector)"),
    ("eps", "EPS (Journal Vector)"),
    ("tiff", "TIFF (High-DPI Journal Raster)"),
]

FONT_FAMILIES: list[tuple[str, str]] = [
    ("sans", "Clean Sans (Default)"),
    ("serif", "Serif (Lab Report / Times)"),
    ("mono", "Monospace (Technical)"),
    ("classic", "Classic Sans (Helvetica)"),
]

_MPL_FONT_MAP: dict[str, str] = {
    "sans": "sans-serif",
    "serif": "serif",
    "mono": "monospace",
    "classic": "DejaVu Sans",
}

MARKER_STYLES: list[tuple[str, str]] = [
    ("o", "Circle (●)"),
    ("s", "Square (■)"),
    ("^", "Triangle (▲)"),
    ("D", "Diamond (◆)"),
    ("x", "Cross (✕)"),
]

FIT_LINESTYLES: list[tuple[str, str]] = [
    ("-", "Solid (—)"),
    ("--", "Dashed (– –)"),
    (":", "Dotted (···)"),
    ("-.", "Dash-Dot (–·–)"),
]

GRID_STYLES: list[tuple[str, str]] = [
    ("--", "Dashed"),
    ("-", "Solid"),
    (":", "Dotted"),
]


@dataclass
class PlotConfig:
    chart_type: str = "scatter"
    title: str = ""
    subtitle: str = ""

    # Axis labels with units & ± uncertainty
    x_label: str = ""
    x_unit: str = ""
    x_uncertainty: str = ""
    x_uncertainty_mode: str = "fixed"  # "none", "fixed", "percent"

    y_label: str = ""
    y_unit: str = ""
    y_uncertainty: str = ""
    y_uncertainty_mode: str = "fixed"  # "none", "fixed", "percent"

    axis_notation: str = "parens"  # "parens" or "ib"

    # Independent X & Y error bars
    x_err_source: str = "none"  # "none", "meta", "column"
    x_err_col: str = ""
    y_err_source: str = "sd"  # "none", "sd", "sem", "ci95", "half_range", "meta", "column"
    y_err_col: str = ""

    # Curve fits & IB worst-fit gradient lines
    fit_type: str = "none"  # "none", "linear", "poly2", "poly3", "exponential", "power", "logarithmic"
    show_fit_line: bool = True
    show_error_bars: bool = True
    show_x_error_bars: bool = True
    show_y_error_bars: bool = True
    show_mean: bool = True
    show_kde: bool = True
    show_legend: bool = True
    show_ci_band: bool = True
    show_ib_gradients: bool = False
    show_residuals: bool = False
    show_equation_box: bool = True

    # Data linearization transforms & uncertainty propagation
    linearize_x: str = "none"
    linearize_y: str = "none"
    linearize_x_power: float = 2.0
    linearize_y_power: float = 2.0
    unc_prop_method: str = "calculus"  # "calculus" or "half_range"

    # Group visual overlays
    show_jitter: bool = True
    highlight_outliers: bool = True
    sig_overlay: str = "brackets_stars"  # "none", "brackets_stars", "brackets_p", "cld"

    # Appearance & publication styling
    theme: str = "publication_white"
    palette: str = "okabe_ito"
    font_family: str = "sans"
    font_size: int = 11
    bold_title: bool = True
    data_color: str = ""
    fit_color: str = ""
    error_color: str = ""
    ci_color: str = ""
    outlier_color: str = "#EF4444"
    bg_color: str = ""
    data_alpha: float = 0.90
    line_alpha: float = 1.0
    ci_alpha: float = 0.16
    marker_size: float = 6.0
    line_width: float = 2.0
    marker_style: str = "o"
    fit_linestyle: str = "-"
    error_capsize: float = 3.5
    error_linewidth: float = 1.1
    show_box_frame: bool = False
    show_grid: bool = True
    grid_style: str = "--"
    grid_alpha: float = 0.65
    log_x: bool = False
    log_y: bool = False
    fig_width: float = 7.2
    fig_height: float = 5.0
    export_dpi: int = 300
    export_transparent: bool = False

    def reset_style(self) -> None:
        """Reset visual styling back to clean publication defaults while keeping data & analysis settings."""
        self.theme = "publication_white"
        self.palette = "okabe_ito"
        self.font_family = "sans"
        self.font_size = 11
        self.bold_title = True
        self.data_color = ""
        self.fit_color = ""
        self.error_color = ""
        self.ci_color = ""
        self.outlier_color = "#EF4444"
        self.bg_color = ""
        self.data_alpha = 0.90
        self.line_alpha = 1.0
        self.ci_alpha = 0.16
        self.marker_size = 6.0
        self.line_width = 2.0
        self.marker_style = "o"
        self.fit_linestyle = "-"
        self.error_capsize = 3.5
        self.error_linewidth = 1.1
        self.show_box_frame = False
        self.show_grid = True
        self.grid_style = "--"
        self.grid_alpha = 0.65
        self.log_x = False
        self.log_y = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "PlotConfig":
        valid = {f.name for f in fields(cls)}
        kw = {k: v for k, v in data.items() if k in valid}
        if "show_error_bars" in data:
            kw.setdefault("show_x_error_bars", bool(data["show_error_bars"]))
            kw.setdefault("show_y_error_bars", bool(data["show_error_bars"]))
        return cls(**kw)

    def formatted_x_label(self, fallback_meta: ColumnMeta | None = None) -> str:
        meta = ColumnMeta(
            name=self.x_label.strip() or (fallback_meta.name if fallback_meta else "X"),
            unit=self.x_unit.strip() if self.x_unit.strip() else (fallback_meta.unit if fallback_meta else ""),
            uncertainty=self.x_uncertainty.strip()
            if self.x_uncertainty.strip()
            else (fallback_meta.uncertainty if fallback_meta else ""),
            uncertainty_mode=self.x_uncertainty_mode
            if self.x_uncertainty.strip()
            else (fallback_meta.uncertainty_mode if fallback_meta else "none"),
        )
        return meta.format_axis_label(style=self.axis_notation)

    def formatted_y_label(self, fallback_meta: ColumnMeta | None = None) -> str:
        meta = ColumnMeta(
            name=self.y_label.strip() or (fallback_meta.name if fallback_meta else "Y"),
            unit=self.y_unit.strip() if self.y_unit.strip() else (fallback_meta.unit if fallback_meta else ""),
            uncertainty=self.y_uncertainty.strip()
            if self.y_uncertainty.strip()
            else (fallback_meta.uncertainty if fallback_meta else ""),
            uncertainty_mode=self.y_uncertainty_mode
            if self.y_uncertainty.strip()
            else (fallback_meta.uncertainty_mode if fallback_meta else "none"),
        )
        return meta.format_axis_label(style=self.axis_notation)


def _add_top_legend(
    ax: Axes,
    th: dict[str, str],
    eff_font: float,
    *,
    max_cols: int = 3,
    min_items: int = 1,
    extra_kw: dict[str, Any] | None = None,
) -> None:
    """Attach a clean frameless legend strip above `ax` when enough labeled artists exist."""
    handles, labels = ax.get_legend_handles_labels()
    if len(handles) >= min_items:
        kw: dict[str, Any] = dict(
            loc="lower center",
            bbox_to_anchor=(0.5, 1.02),
            ncol=min(max_cols, len(handles)),
            frameon=False,
            fontsize=max(7.5, eff_font - 1.5),
            labelcolor=th["fg"],
        )
        if extra_kw:
            kw.update(extra_kw)
        ax.legend(handles, labels, **kw)


def _plot_multi_series_xy(
    ax: Axes,
    series_list: list[tuple[str, np.ndarray, np.ndarray]],
    cfg: PlotConfig,
    ctype: str,
    colors: list[str],
    th: dict[str, str],
    eff_font: float,
    x_meta_disp: ColumnMeta,
    y_label_text: str,
) -> None:
    """Render wide multi-series or long grouped XY plots with optional extended linear fits."""
    all_x: list[np.ndarray] = []
    lin_fits: list[tuple[float, float, str]] = []
    for si, (label, xs_s, ys_s) in enumerate(series_list):
        all_x.append(xs_s)
        col_c = colors[si % len(colors)]
        ax.plot(xs_s, ys_s, "-o" if ctype == "line" else "o", color=col_c, linewidth=2.0, markersize=6, alpha=0.92, label=label)
        if ctype == "scatter" and cfg.show_fit_line and cfg.fit_type == "linear" and len(xs_s) >= 3:
            lin = stats.linregress(xs_s, ys_s)
            lin_fits.append((float(lin.slope), float(lin.intercept), col_c))
    if lin_fits and all_x:
        merged_x = np.concatenate(all_x)
        xl, xr = _linear_trendline_x_bounds(float(np.min(merged_x)), float(np.max(merged_x)), cfg.log_x)
        xg = np.linspace(xl, xr, 120)
        for slp, icp, col_c in lin_fits:
            ax.plot(xg, slp * xg + icp, "--", color=col_c, linewidth=1.4, alpha=0.75)
        ax.set_xlim(xl, xr)
        ax.margins(y=0.08)
    else:
        ax.margins(x=0.08, y=0.08)
    ax.set_xlabel(cfg.formatted_x_label(x_meta_disp), fontsize=eff_font)
    ax.set_ylabel(y_label_text, fontsize=eff_font)
    if cfg.show_legend:
        _add_top_legend(ax, th, eff_font)


def _linear_trendline_x_bounds(x_min: float, x_max: float, log_x: bool = False) -> tuple[float, float]:
    """Return (x_left, x_right) so linear trendlines reach the y-axis and continue beyond data without overlapping axes."""
    if log_x:
        lo = max(1e-9, x_min * 0.82) if x_min > 0 else 1e-3
        hi = max(lo * 2.0, x_max * 1.18)
        return lo, hi
    raw_span = x_max - x_min
    span = raw_span if raw_span > 1e-9 else max(1.0, abs(x_min) * 0.2)
    pad_left = 0.08 * span
    x_right = x_max + 0.14 * span
    # Snap left axis to x=0 only when data sits comfortably clear of x=0; otherwise pad left so x=0 points never overlap the y-axis
    if x_min >= 0.06 * span and x_min <= 2.0 * span:
        x_left = 0.0
    elif 0.0 <= x_min < 0.06 * span:
        x_left = -pad_left
    else:
        x_left = x_min - pad_left
    if x_max <= 0.0 and abs(x_max) <= 2.0 * span:
        x_right = max(0.08 * span, x_right)
    return x_left, x_right


def _resolve_xy_error(
    values: np.ndarray,
    source: str,
    err_col_vals: np.ndarray | None,
    unc_str: str,
    unc_mode: str,
    fallback_meta: ColumnMeta | None,
) -> np.ndarray | None:
    n = len(values)
    if n == 0 or source == "none":
        return None
    if source == "column" and err_col_vals is not None and len(err_col_vals) >= n:
        return np.abs(err_col_vals[:n])
    if source == "meta":
        raw_str = unc_str.strip() or (fallback_meta.uncertainty if fallback_meta else "")
        mode = unc_mode if unc_str.strip() else (fallback_meta.uncertainty_mode if fallback_meta else "fixed")
        clean = raw_str.rstrip("%").strip()
        if not clean:
            return None
        try:
            num = abs(float(clean))
        except ValueError:
            return None
        if mode == "percent" or raw_str.endswith("%"):
            return np.abs(values) * (num / 100.0)
        return np.full(n, num, dtype=float)
    return None


def _group_error_bar(arr: np.ndarray, mode: str) -> float:
    n = len(arr)
    if n <= 1 or mode == "none":
        return 0.0
    sd = float(np.std(arr, ddof=1))
    if mode == "sd":
        return sd
    if mode == "sem":
        return sd / math.sqrt(n)
    if mode == "ci95":
        return float(stats.t.ppf(0.975, df=n - 1)) * (sd / math.sqrt(n))
    if mode == "half_range":
        return float((np.max(arr) - np.min(arr)) / 2.0)
    return sd


def _apply_theme(fig: Figure, ax, theme_name: str, cfg: PlotConfig) -> dict[str, str]:
    th = dict(THEMES.get(theme_name, THEMES["publication_white"]))
    bg_ov = (cfg.bg_color or "").strip()
    if bg_ov:
        th["fig_bg"] = bg_ov
        th["ax_bg"] = bg_ov
    fig.patch.set_facecolor(th["fig_bg"])
    ax.set_facecolor(th["ax_bg"])
    ax.tick_params(colors=th["fg"], labelsize=max(8, cfg.font_size - 1))
    ax.xaxis.label.set_color(th["fg"])
    ax.yaxis.label.set_color(th["fg"])
    ax.title.set_color(th["fg"])
    for side in ("bottom", "left"):
        ax.spines[side].set_color(th["spine"])
        ax.spines[side].set_linewidth(1.1)
    for side in ("top", "right"):
        ax.spines[side].set_visible(bool(cfg.show_box_frame))
        if cfg.show_box_frame:
            ax.spines[side].set_color(th["spine"])
            ax.spines[side].set_linewidth(1.0)
    if cfg.show_grid:
        ax.grid(
            True,
            linestyle=cfg.grid_style or "--",
            linewidth=0.6,
            alpha=max(0.05, min(1.0, float(cfg.grid_alpha))),
            color=th["grid"],
        )
        ax.set_axisbelow(True)
    else:
        ax.grid(False)
    return th


def _add_significance_overlays(
    ax,
    group_names: list[str],
    group_arrays: list[np.ndarray],
    stat_result: StatResult | None,
    cfg: PlotConfig,
    fg_color: str,
) -> None:
    if stat_result is None or cfg.sig_overlay == "none":
        return
    if not group_arrays:
        return

    y_maxs = [float(np.max(a)) if len(a) > 0 else 0.0 for a in group_arrays]
    y_mins = [float(np.min(a)) if len(a) > 0 else 0.0 for a in group_arrays]
    global_max = max(y_maxs)
    global_min = min(y_mins)
    span = max(1e-6, global_max - global_min)

    # Compact Letter Display (a, b, ab)
    if cfg.sig_overlay == "cld" and stat_result.cld_letters:
        for i, name in enumerate(group_names):
            letter = stat_result.cld_letters.get(name, "")
            if letter:
                ax.text(
                    i,
                    y_maxs[i] + span * 0.06,
                    letter,
                    ha="center",
                    va="bottom",
                    fontsize=cfg.font_size,
                    fontweight="bold",
                    color=fg_color,
                )
        ax.set_ylim(top=global_max + span * 0.22)
        return

    # Significance brackets (*, **, ***, or exact p-value)
    if cfg.sig_overlay in ("brackets_stars", "brackets_p") and stat_result.sig_pairs:
        idx_map = {n: i for i, n in enumerate(group_names)}
        sig_to_draw = [
            sp
            for sp in stat_result.sig_pairs
            if sp.significant and sp.group_a in idx_map and sp.group_b in idx_map
        ]
        # Draw shorter-span brackets first so they stack cleanly
        sig_to_draw.sort(key=lambda sp: abs(idx_map[sp.group_a] - idx_map[sp.group_b]))
        sig_to_draw = sig_to_draw[:6]  # Keep figure clean

        if not sig_to_draw:
            return

        base_y = global_max + span * 0.08
        step_y = span * 0.11
        tip_h = span * 0.025

        for level, sp in enumerate(sig_to_draw):
            x1, x2 = sorted([idx_map[sp.group_a], idx_map[sp.group_b]])
            y = base_y + level * step_y
            ax.plot(
                [x1, x1, x2, x2],
                [y - tip_h, y, y, y - tip_h],
                lw=1.15,
                color=fg_color,
            )
            lbl = p_to_stars(sp.p_value) if cfg.sig_overlay == "brackets_stars" else fmt_p_eq(sp.p_value)
            ax.text(
                (x1 + x2) / 2.0,
                y + span * 0.012,
                lbl,
                ha="center",
                va="bottom",
                fontsize=max(8, cfg.font_size - 1),
                fontweight="bold",
                color=fg_color,
            )

        ax.set_ylim(top=base_y + len(sig_to_draw) * step_y + span * 0.08)


def render_plot(
    dataset: Dataset,
    cfg: PlotConfig,
    *,
    x_col: str | None = None,
    y_col: str | None = None,
    group_col: str | None = None,
    selected_cols: list[str] | None = None,
    stat_result: StatResult | None = None,
    exclude_outliers: bool = False,
    fig: Figure | None = None,
    preserve_size: bool = False,
) -> Figure:
    """Render the requested chart onto a Matplotlib Figure and return it.

    Pass `preserve_size=True` when drawing onto an interactive GTK canvas so
    the figure keeps the canvas's exact allocated pixel dimensions instead of
    shrinking to `cfg.fig_width x cfg.fig_height` (which causes Cairo/Agg stride corruption).
    """
    if fig is None:
        fig = Figure(figsize=(cfg.fig_width, cfg.fig_height), dpi=110)
    else:
        cur_w, cur_h = fig.get_size_inches()
        fig.clear()
        if preserve_size:
            fig.set_size_inches(cur_w, cur_h, forward=False)
        else:
            fig.set_size_inches(cfg.fig_width, cfg.fig_height, forward=False)

    cur_w, cur_h = fig.get_size_inches()
    compact = cur_w < 5.6 or cur_h < 3.8
    eff_font = max(8, cfg.font_size - (2 if compact else 0))

    # Use constrained layout only when the figure has comfortable dimensions; use explicit margins when compact
    try:
        fig.set_layout_engine(None if compact else "constrained")
    except Exception:
        pass

    colors = PALETTES.get(cfg.palette, PALETTES["okabe_ito"])
    c_data = (cfg.data_color or "").strip() or colors[0]
    c_fit = (cfg.fit_color or "").strip() or colors[1]
    c_err = (cfg.error_color or "").strip() or c_data
    c_ci = (cfg.ci_color or "").strip() or c_fit
    c_out = (cfg.outlier_color or "").strip() or "#EF4444"
    d_alpha = max(0.05, min(1.0, float(cfg.data_alpha)))
    l_alpha = max(0.05, min(1.0, float(cfg.line_alpha)))
    ci_a = max(0.0, min(0.85, float(cfg.ci_alpha)))
    m_size = max(2.0, min(16.0, float(cfg.marker_size)))
    lw = max(0.5, min(6.0, float(cfg.line_width)))
    m_style = cfg.marker_style or "o"
    f_ls = cfg.fit_linestyle or "-"
    cap = max(0.0, min(12.0, float(cfg.error_capsize)))
    elw = max(0.4, min(4.0, float(cfg.error_linewidth)))
    matplotlib.rcParams["font.family"] = _MPL_FONT_MAP.get(cfg.font_family, "sans-serif")

    # Determine if residuals subplot is requested (only for scatter with active curve fit)
    want_residuals = (
        cfg.chart_type == "scatter"
        and cfg.show_residuals
        and cfg.show_fit_line
        and cfg.fit_type != "none"
    )
    if want_residuals:
        gs = fig.add_gridspec(2, 1, height_ratios=[3.2, 1.1])
        ax = fig.add_subplot(gs[0])
        ax_res = fig.add_subplot(gs[1], sharex=ax)
        th = _apply_theme(fig, ax, cfg.theme, cfg)
        _apply_theme(fig, ax_res, cfg.theme, cfg)
    else:
        ax = fig.add_subplot(111)
        ax_res = None
        th = _apply_theme(fig, ax, cfg.theme, cfg)

    num_cols = dataset.numeric_columns()
    role_x = dataset.columns_with_role("x")
    role_y = dataset.columns_with_role("y")
    default_x = x_col if x_col in dataset.col_names() else (role_x[0] if role_x else (num_cols[0] if len(num_cols) >= 1 else None))
    default_y = y_col if y_col in dataset.col_names() else (role_y[0] if role_y else (num_cols[1] if len(num_cols) >= 2 else default_x))

    # Extract group dict for group-based charts
    if stat_result and "cell_groups" in stat_result.plot_payload:
        groups = stat_result.plot_payload["cell_groups"]
    elif group_col and default_y and group_col in dataset.col_names() and default_y in dataset.col_names():
        groups = dataset.extract_groups(
            x_col=default_x, group_col=group_col, value_col=default_y, exclude_outliers=exclude_outliers
        )
    elif selected_cols:
        use_cols = [c for c in selected_cols if c in dataset.col_names()]
        groups = dataset.extract_groups(x_col=default_x, wide_cols=use_cols, exclude_outliers=exclude_outliers)
    else:
        groups = dataset.extract_groups(x_col=default_x, exclude_outliers=exclude_outliers)

    ctype = cfg.chart_type

    # ---- 1. Scatter / Line Plot (Single XY, Multi-Series, Live Trials, Grouped XY) ----
    if ctype in ("scatter", "line"):
        trial_cols = [c for c in dataset.columns_with_role("trial") if c != default_x and c in dataset.col_names()]
        series_cols = [c for c in dataset.columns_with_role("series") if c != default_x and c in dataset.col_names()]
        lin_active = cfg.linearize_x != "none" or cfg.linearize_y != "none"

        # Case 1A: Multi-Series Wide (1 X + multiple Y/Series columns)
        if default_x and series_cols:
            x_meta = dataset.get_meta(default_x)
            y_list = []
            if default_y and default_y != default_x and default_y not in series_cols and dataset.get_meta(default_y).role not in ("ignore", "x_err", "y_err", "group"):
                y_list.append(default_y)
            y_list.extend(series_cols)
            series_list: list[tuple[str, np.ndarray, np.ndarray]] = []
            for scol in y_list:
                paired_s = dataset.paired_numeric_columns([default_x, scol], exclude_outliers=exclude_outliers)
                xv_s = paired_s.get(default_x, np.array([]))
                yv_s = paired_s.get(scol, np.array([]))
                if lin_active and len(xv_s) > 0:
                    lxy_s = linearize_xy_arrays(
                        xv_s, yv_s,
                        x_transform=cfg.linearize_x, y_transform=cfg.linearize_y,
                        x_power=cfg.linearize_x_power, y_power=cfg.linearize_y_power,
                        x_meta=x_meta, y_meta=dataset.get_meta(scol),
                        unc_method=cfg.unc_prop_method,
                    )
                    xv_s, yv_s = lxy_s.x, lxy_s.y
                if len(xv_s) > 0:
                    order_s = np.argsort(xv_s)
                    series_list.append((scol, xv_s[order_s], yv_s[order_s]))
            if not series_list:
                ax.text(0.5, 0.5, "No complete numeric X/Series rows found", ha="center", va="center", color=th["fg"])
            else:
                x_meta_disp = format_transformed_meta(x_meta, cfg.linearize_x, power=cfg.linearize_x_power) if lin_active else x_meta
                y_meta_disp = format_transformed_meta(ColumnMeta("Value"), cfg.linearize_y, power=cfg.linearize_y_power) if lin_active else ColumnMeta("Value")
                _plot_multi_series_xy(
                    ax, series_list, cfg, ctype, colors, th, eff_font, x_meta_disp,
                    cfg.formatted_y_label(y_meta_disp) if lin_active else (cfg.y_label.strip() or "Value"),
                )

        # Case 1B: Long-Format Grouped XY (X, Y, and categorical Group/Series column)
        elif default_x and default_y and group_col and group_col in dataset.col_names() and group_col not in (default_x, default_y) and not trial_cols:
            x_meta = dataset.get_meta(default_x)
            y_meta = dataset.get_meta(default_y)
            xi, yi, gi = dataset.col_index(default_x), dataset.col_index(default_y), dataset.col_index(group_col)
            buckets_xy: dict[str, tuple[list[float], list[float]]] = {}
            from .data_model import try_parse_float as _tpf
            for row in dataset.rows:
                gval = (row[gi] if gi < len(row) else "").strip()
                xv_i = _tpf(row[xi] if xi < len(row) else "")
                yv_i = _tpf(row[yi] if yi < len(row) else "")
                if gval and xv_i is not None and yv_i is not None:
                    buckets_xy.setdefault(gval, ([], []))
                    buckets_xy[gval][0].append(xv_i)
                    buckets_xy[gval][1].append(yv_i)
            series_list = []
            for gname, (gxs, gys) in buckets_xy.items():
                xa, ya = np.array(gxs, dtype=float), np.array(gys, dtype=float)
                if lin_active and len(xa) > 0:
                    lxy_g = linearize_xy_arrays(
                        xa, ya,
                        x_transform=cfg.linearize_x, y_transform=cfg.linearize_y,
                        x_power=cfg.linearize_x_power, y_power=cfg.linearize_y_power,
                        x_meta=x_meta, y_meta=y_meta,
                        unc_method=cfg.unc_prop_method,
                    )
                    xa, ya = lxy_g.x, lxy_g.y
                if len(xa) > 0:
                    order_s = np.argsort(xa)
                    series_list.append((gname, xa[order_s], ya[order_s]))
            if not series_list:
                ax.text(0.5, 0.5, "No complete grouped X/Y rows found", ha="center", va="center", color=th["fg"])
            else:
                x_meta_disp = format_transformed_meta(x_meta, cfg.linearize_x, power=cfg.linearize_x_power) if lin_active else x_meta
                y_meta_disp = format_transformed_meta(y_meta, cfg.linearize_y, power=cfg.linearize_y_power) if lin_active else y_meta
                _plot_multi_series_xy(
                    ax, series_list, cfg, ctype, colors, th, eff_font, x_meta_disp,
                    cfg.formatted_y_label(y_meta_disp),
                )

        # Case 1C: Standard Single XY OR Live Aggregated Replicate Trials (Mean ± Error vs X)
        elif not default_x or (not default_y and not trial_cols):
            ax.text(0.5, 0.5, "Select numeric X and Y columns to plot", ha="center", va="center", color=th["fg"])
        else:
            x_meta = dataset.get_meta(default_x)
            using_trials = len(trial_cols) >= 2
            if using_trials:
                err_mode = cfg.y_err_source if cfg.y_err_source in ("none", "sd", "sem", "ci95", "half_range") else "sd"
                xv, yv, yerr_trials, raw_trials = dataset.summarize_trials_for_plot(default_x, trial_cols, err_mode=err_mode)
                y_meta = ColumnMeta(name=f"Mean ({len(trial_cols)} Trials)", unit=dataset.get_meta(trial_cols[0]).unit)
                xerr = _resolve_xy_error(
                    xv,
                    cfg.x_err_source,
                    dataset.paired_numeric_columns([default_x, cfg.x_err_col]).get(cfg.x_err_col)
                    if (cfg.x_err_source == "column" and cfg.x_err_col in dataset.col_names())
                    else None,
                    cfg.x_uncertainty,
                    cfg.x_uncertainty_mode,
                    x_meta,
                )
                yerr = yerr_trials if err_mode != "none" else None
            else:
                y_meta = dataset.get_meta(default_y)
                cols_needed = [default_x, default_y]
                if cfg.x_err_source == "column" and cfg.x_err_col in dataset.col_names():
                    cols_needed.append(cfg.x_err_col)
                if cfg.y_err_source == "column" and cfg.y_err_col in dataset.col_names():
                    cols_needed.append(cfg.y_err_col)
                paired = dataset.paired_numeric_columns(
                    list(dict.fromkeys(cols_needed)), exclude_outliers=exclude_outliers
                )
                xv = paired.get(default_x, np.array([]))
                yv = paired.get(default_y, np.array([]))
                raw_trials = []
                xerr = _resolve_xy_error(
                    xv,
                    cfg.x_err_source,
                    paired.get(cfg.x_err_col),
                    cfg.x_uncertainty,
                    cfg.x_uncertainty_mode,
                    x_meta,
                )
                yerr = _resolve_xy_error(
                    yv,
                    cfg.y_err_source,
                    paired.get(cfg.y_err_col),
                    cfg.y_uncertainty,
                    cfg.y_uncertainty_mode,
                    y_meta,
                )

            dropped_lin = 0
            if lin_active and len(xv) > 0:
                lxy = linearize_xy_arrays(
                    xv,
                    yv,
                    x_transform=cfg.linearize_x,
                    y_transform=cfg.linearize_y,
                    x_power=cfg.linearize_x_power,
                    y_power=cfg.linearize_y_power,
                    dx=xerr,
                    dy=yerr,
                    x_meta=x_meta,
                    y_meta=y_meta,
                    unc_method=cfg.unc_prop_method,
                )
                xv, yv = lxy.x, lxy.y
                xerr, yerr = lxy.dx, lxy.dy
                x_meta, y_meta = lxy.x_meta, lxy.y_meta
                dropped_lin = lxy.dropped_count
                if using_trials and raw_trials:
                    raw_trials = []  # Avoid mixing raw trial dots with transformed Y scale

            if len(xv) == 0:
                msg = (
                    "No valid in-domain points after linearization transform"
                    if lin_active
                    else "No complete numeric X/Y rows found"
                )
                ax.text(0.5, 0.5, msg, ha="center", va="center", color=th["fg"])
            else:
                order = np.argsort(xv)
                xs, ys = xv[order], yv[order]
                xerr_s = xerr[order] if xerr is not None and len(xerr) == len(xv) else None
                yerr_s = yerr[order] if yerr is not None and len(yerr) == len(xv) else None

                if using_trials and cfg.show_jitter and raw_trials:
                    for idx_r, x_val in enumerate(xv):
                        t_arr = raw_trials[idx_r]
                        ax.scatter(
                            np.full(len(t_arr), x_val), t_arr,
                            s=max(10.0, m_size * 3.2), color=c_data, alpha=max(0.12, d_alpha * 0.34), linewidths=0,
                            label="Individual Trials" if idx_r == 0 else None,
                        )

                xerr_draw = xerr_s if (cfg.show_error_bars and cfg.show_x_error_bars) else None
                yerr_draw = yerr_s if (cfg.show_error_bars and cfg.show_y_error_bars) else None

                if (not using_trials) or cfg.show_mean:
                    if ctype == "line":
                        ax.errorbar(
                            xs, ys, xerr=xerr_draw, yerr=yerr_draw,
                            fmt=f"-{m_style}", color=c_data, ecolor=c_err,
                            capsize=cap, elinewidth=elw, linewidth=lw, markersize=m_size, alpha=d_alpha,
                            label=y_meta.name,
                        )
                    else:
                        ax.errorbar(
                            xs, ys, xerr=xerr_draw, yerr=yerr_draw,
                            fmt=m_style, color=c_data, ecolor=c_err,
                            capsize=cap, elinewidth=elw, markersize=m_size, alpha=d_alpha,
                            label=y_meta.name if using_trials else ("Linearized Data" if lin_active else "Measured Data"),
                        )

                # Highlight outliers visually if enabled
                if cfg.highlight_outliers and not exclude_outliers and len(ys) >= 4:
                    out_mask = detect_outliers_mask(ys) | detect_outliers_mask(xs)
                    if np.any(out_mask):
                        ax.scatter(
                            xs[out_mask], ys[out_mask],
                            s=max(60.0, (m_size + 3.5) ** 2), facecolors="none", edgecolors=c_out, linewidths=1.8,
                            zorder=6, label="Flagged Outlier",
                        )

                annot_lines: list[str] = []
                data_x_lo = float(np.min(xs - xerr_draw)) if xerr_draw is not None else float(np.min(xs))
                data_x_hi = float(np.max(xs + xerr_draw)) if xerr_draw is not None else float(np.max(xs))
                has_linear_ext = ctype == "scatter" and (
                    (cfg.show_fit_line and cfg.fit_type == "linear" and len(xs) >= 3)
                    or (cfg.show_ib_gradients and len(xs) >= 2)
                )
                lin_x_left, lin_x_right = _linear_trendline_x_bounds(data_x_lo, data_x_hi, cfg.log_x)
                # Compute data-driven Y limits so extending a steep line never flattens the data
                y_lo_data = float(np.min(ys - yerr_draw)) if yerr_draw is not None else float(np.min(ys))
                y_hi_data = float(np.max(ys + yerr_draw)) if yerr_draw is not None else float(np.max(ys))
                if using_trials and cfg.show_jitter and raw_trials:
                    flat_t = np.concatenate(raw_trials)
                    if len(flat_t):
                        y_lo_data = min(y_lo_data, float(np.min(flat_t)))
                        y_hi_data = max(y_hi_data, float(np.max(flat_t)))
                y_span_data = max(1e-6, y_hi_data - y_lo_data)
                y_vis_lo = y_lo_data
                y_vis_hi = y_hi_data

                # Curve fit + optional 95% confidence band + residuals
                if ctype == "scatter" and cfg.show_fit_line and cfg.fit_type != "none" and len(xs) >= 3:
                    x_grid = (
                        np.linspace(lin_x_left, lin_x_right, 200)
                        if cfg.fit_type == "linear"
                        else np.linspace(float(np.min(xs)), float(np.max(xs)), 200)
                    )
                    y_hat = None
                    y_grid = None
                    try:
                        if cfg.fit_type == "linear":
                            lin = stats.linregress(xs, ys)
                            y_hat = lin.slope * xs + lin.intercept
                            y_grid = lin.slope * x_grid + lin.intercept
                            if lin_x_left <= 0.0 <= lin_x_right:
                                y_at_0 = float(lin.intercept)
                                if abs(y_at_0 - y_lo_data) <= 2.0 * y_span_data or abs(y_at_0 - y_hi_data) <= 2.0 * y_span_data:
                                    y_vis_lo = min(y_vis_lo, y_at_0)
                                    y_vis_hi = max(y_vis_hi, y_at_0)
                            r2 = float(lin.rvalue ** 2)
                            if lin_active:
                                lin_eq, orig_eq = format_linearized_equations(
                                    float(lin.slope),
                                    float(lin.intercept),
                                    cfg.linearize_x,
                                    cfg.linearize_y,
                                    x_power=cfg.linearize_x_power,
                                    y_power=cfg.linearize_y_power,
                                )
                                eq_head = f"{lin_eq}\n({orig_eq})" if orig_eq != lin_eq else lin_eq
                            else:
                                sign = "−" if lin.intercept < 0 else "+"
                                eq_head = f"y = {fmt_num(lin.slope, 4)}x {sign} {fmt_num(abs(lin.intercept), 4)}"
                            annot_lines.append(
                                f"{eq_head}\n"
                                f"r = {fmt_num(lin.rvalue, 4)}, R² = {fmt_num(r2, 4)}, {fmt_p_eq(lin.pvalue)}"
                            )
                            if dropped_lin > 0:
                                annot_lines.append(f"({dropped_lin} out-of-domain pt{'s' if dropped_lin > 1 else ''} omitted)")
                            if cfg.show_ci_band and len(xs) > 2:
                                se_y = math.sqrt(float(np.sum((ys - y_hat) ** 2)) / (len(xs) - 2))
                                sxx = float(np.sum((xs - np.mean(xs)) ** 2))
                                if sxx > 0:
                                    t_c = float(stats.t.ppf(0.975, df=len(xs) - 2))
                                    band = t_c * se_y * np.sqrt(1.0 / len(xs) + ((x_grid - np.mean(xs)) ** 2) / sxx)
                                    ax.fill_between(x_grid, y_grid - band, y_grid + band, color=c_ci, alpha=ci_a, label="95% CI Band")
                        elif cfg.fit_type in ("poly2", "poly3"):
                            deg = 2 if cfg.fit_type == "poly2" else 3
                            if len(xs) > deg:
                                c = np.polyfit(xs, ys, deg)
                                y_hat = np.polyval(c, xs)
                                y_grid = np.polyval(c, x_grid)
                                ss_res = float(np.sum((ys - y_hat) ** 2))
                                ss_tot = float(np.sum((ys - np.mean(ys)) ** 2))
                                r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else 1.0
                                annot_lines.append(f"Polynomial (deg {deg}): R² = {fmt_num(r2, 4)}")
                        elif cfg.fit_type == "exponential" and np.all(ys > 0):
                            lin = stats.linregress(xs, np.log(ys))
                            a, b = math.exp(float(lin.intercept)), float(lin.slope)
                            y_hat = a * np.exp(b * xs)
                            y_grid = a * np.exp(b * x_grid)
                            r2 = 1.0 - float(np.sum((ys - y_hat) ** 2)) / max(1e-12, float(np.sum((ys - np.mean(ys)) ** 2)))
                            annot_lines.append(f"y = {fmt_num(a, 3)}·e^({fmt_num(b, 3)}x), R² = {fmt_num(r2, 4)}")
                        elif cfg.fit_type == "power" and np.all(xs > 0) and np.all(ys > 0):
                            lin = stats.linregress(np.log(xs), np.log(ys))
                            a, b = math.exp(float(lin.intercept)), float(lin.slope)
                            y_hat = a * np.power(xs, b)
                            y_grid = a * np.power(x_grid, b)
                            r2 = 1.0 - float(np.sum((ys - y_hat) ** 2)) / max(1e-12, float(np.sum((ys - np.mean(ys)) ** 2)))
                            annot_lines.append(f"y = {fmt_num(a, 3)}·x^({fmt_num(b, 3)}), R² = {fmt_num(r2, 4)}")
                        elif cfg.fit_type == "logarithmic" and np.all(xs > 0):
                            lin = stats.linregress(np.log(xs), ys)
                            a, b = float(lin.slope), float(lin.intercept)
                            y_hat = a * np.log(xs) + b
                            y_grid = a * np.log(x_grid) + b
                            r2 = 1.0 - float(np.sum((ys - y_hat) ** 2)) / max(1e-12, float(np.sum((ys - np.mean(ys)) ** 2)))
                            annot_lines.append(f"y = {fmt_num(a, 3)}·ln(x) + {fmt_num(b, 3)}, R² = {fmt_num(r2, 4)}")

                        if y_grid is not None:
                            ax.plot(x_grid, y_grid, color=c_fit, linewidth=lw, linestyle=f_ls, alpha=l_alpha, label=f"Best Fit ({cfg.fit_type})")

                        if ax_res is not None and y_hat is not None:
                            resid = ys - y_hat
                            ax_res.axhline(0, color=th["spine"], linestyle="--", linewidth=0.9)
                            ax_res.scatter(xs, resid, color=c_data, s=max(16.0, m_size * 5.5), alpha=d_alpha)
                            ax_res.margins(y=0.14)
                            ax_res.set_ylabel("Residuals", fontsize=max(8, cfg.font_size - 1))
                            ax_res.set_xlabel(cfg.formatted_x_label(x_meta), fontsize=cfg.font_size)
                    except Exception:
                        pass

                # IB Maximum & Minimum Gradient (Worst-Fit) Lines
                if cfg.show_ib_gradients and len(xs) >= 2:
                    dx_in = xerr_draw if xerr_draw is not None else 0.0
                    dy_in = yerr_draw if yerr_draw is not None else 0.0
                    g = compute_ib_max_min_gradients(xs, ys, dx=dx_in, dy=dy_in)
                    xg = np.array([lin_x_left, lin_x_right])
                    if (not cfg.show_fit_line) or cfg.fit_type == "none":
                        ax.plot(xg, g["m_best"] * xg + g["b_best"], color=c_fit, lw=lw, linestyle=f_ls, alpha=l_alpha, label="Best-Fit Line")
                    ax.plot(xg, g["m_max"] * xg + g["b_max"], color=colors[3], lw=max(1.0, lw * 0.72), linestyle="--", alpha=l_alpha, label=f"Max Gradient ({fmt_num(g['m_max'], 3)})")
                    ax.plot(xg, g["m_min"] * xg + g["b_min"], color=colors[2], lw=max(1.0, lw * 0.72), linestyle=":", alpha=l_alpha, label=f"Min Gradient ({fmt_num(g['m_min'], 3)})")
                    if lin_x_left <= 0.0 <= lin_x_right:
                        for yb in (g["b_best"], g["b_max"], g["b_min"]):
                            if abs(yb - y_lo_data) <= 2.0 * y_span_data or abs(yb - y_hi_data) <= 2.0 * y_span_data:
                                y_vis_lo = min(y_vis_lo, yb)
                                y_vis_hi = max(y_vis_hi, yb)
                    annot_lines.append(
                        f"m = {fmt_num(g['m_best'], 3)} ± {fmt_num(g['dm'], 3)} ({fmt_num(g['pct_dm'], 1)}%)\n"
                        f"b = {fmt_num(g['b_best'], 3)} ± {fmt_num(g['db'], 3)}"
                    )

                if has_linear_ext:
                    ax.set_xlim(lin_x_left, lin_x_right)
                    if not cfg.log_y:
                        raw_vis_span = y_vis_hi - y_vis_lo
                        vis_span = raw_vis_span if raw_vis_span > 1e-9 else max(1.0, abs(y_vis_lo) * 0.2)
                        ax.set_ylim(y_vis_lo - 0.08 * vis_span, y_vis_hi + 0.10 * vis_span)
                else:
                    ax.margins(x=0.08, y=0.08)

                if cfg.show_equation_box and annot_lines:
                    # Place stats box in the cleanest empty corner (never colliding with top-strip legend)
                    slope_positive = True
                    if len(xs) >= 2:
                        slope_positive = float(ys[-1] - ys[0]) >= 0
                    box_x, box_y, ha, va = (0.03, 0.96, "left", "top") if slope_positive else (0.97, 0.96, "right", "top")
                    ax.text(
                        box_x, box_y, "\n".join(annot_lines),
                        transform=ax.transAxes, ha=ha, va=va,
                        fontsize=max(7.5, eff_font - 1.5), color=th["fg"],
                        linespacing=1.3,
                        bbox=dict(boxstyle="round,pad=0.45", facecolor=th["box_bg"], edgecolor=th["grid"], alpha=0.94),
                        zorder=8,
                    )

                if ax_res is None:
                    ax.set_xlabel(cfg.formatted_x_label(x_meta), fontsize=eff_font)
                ax.set_ylabel(cfg.formatted_y_label(y_meta), fontsize=eff_font)
                if cfg.show_legend:
                    _add_top_legend(
                        ax, th, eff_font,
                        max_cols=2 if compact else 3, min_items=2,
                        extra_kw={"handlelength": 1.9, "columnspacing": 1.0},
                    )

    # ---- 2. Box Plot / Violin Plot / Bar Chart (Group Comparisons) ----
    elif ctype in ("box", "violin", "bar"):
        if not groups:
            ax.text(0.5, 0.5, "No numeric groups available", ha="center", va="center", color=th["fg"])
        else:
            g_names = list(groups.keys())
            g_arrs = [groups[k] for k in g_names]
            positions = np.arange(len(g_names))
            rng = np.random.default_rng(42)

            if ctype == "box":
                bp = ax.boxplot(
                    g_arrs, positions=positions, widths=0.52, patch_artist=True,
                    showfliers=(not cfg.show_jitter) and cfg.highlight_outliers,
                    showmeans=cfg.show_mean,
                    meanprops=dict(marker="D", markerfacecolor=th["fg"], markeredgecolor=th["ax_bg"], markersize=5.5),
                    medianprops=dict(color=th["fg"], linewidth=1.8),
                    whiskerprops=dict(color=th["spine"], linewidth=1.2),
                    capprops=dict(color=th["spine"], linewidth=1.2),
                )
                for i, patch in enumerate(bp["boxes"]):
                    patch.set_facecolor(c_data if (cfg.data_color or "").strip() else colors[i % len(colors)])
                    patch.set_alpha(max(0.15, min(0.95, d_alpha * 0.65)))
                    patch.set_edgecolor(th["spine"])
            elif ctype == "violin":
                vp = ax.violinplot(g_arrs, positions=positions, widths=0.62, showmeans=cfg.show_mean, showmedians=True)
                for i, body in enumerate(vp["bodies"]):
                    body.set_facecolor(c_data if (cfg.data_color or "").strip() else colors[i % len(colors)])
                    body.set_edgecolor(th["spine"])
                    body.set_alpha(max(0.15, min(0.95, d_alpha * 0.65)))
                for key in ("cmeans", "cmedians", "cbars", "cmins", "cmaxes"):
                    if key in vp:
                        vp[key].set_color(th["fg"])
            else:
                means = [float(np.mean(a)) for a in g_arrs]
                err_mode = cfg.y_err_source if cfg.y_err_source in ("none", "sd", "sem", "ci95", "half_range") else "sd"
                errs = [_group_error_bar(a, err_mode) for a in g_arrs]
                bar_cols = [c_data for _ in g_names] if (cfg.data_color or "").strip() else [colors[i % len(colors)] for i in range(len(g_names))]
                ax.bar(
                    positions, means, yerr=errs if (cfg.show_error_bars and cfg.show_y_error_bars and err_mode != "none") else None,
                    width=0.58, capsize=cap + 1.0,
                    color=bar_cols,
                    alpha=d_alpha, edgecolor=th["spine"], linewidth=1.0,
                    error_kw=dict(ecolor=(cfg.error_color or "").strip() or th["fg"], lw=elw),
                )

            if cfg.show_jitter:
                for i, arr in enumerate(g_arrs):
                    jitter = rng.uniform(-0.14, 0.14, size=len(arr))
                    pt_col = c_data if (cfg.data_color or "").strip() else colors[i % len(colors)]
                    ax.scatter(
                        np.full(len(arr), i) + jitter, arr,
                        s=max(14.0, m_size * 5.2), marker=m_style, color=pt_col,
                        edgecolors=th["fg"] if m_style != "x" else pt_col, linewidths=0.6, alpha=d_alpha, zorder=4,
                    )
                    if cfg.highlight_outliers and not exclude_outliers and len(arr) >= 4:
                        om = detect_outliers_mask(arr)
                        if np.any(om):
                            ax.scatter(
                                (np.full(len(arr), i) + jitter)[om], arr[om],
                                s=85, facecolors="none", edgecolors=c_out, linewidths=1.6, zorder=5,
                            )

            ax.set_xticks(positions)
            ax.set_xticklabels(g_names, rotation=15 if len(g_names) > 4 else 0, ha="right" if len(g_names) > 4 else "center")
            ax.set_xlim(-0.6, len(g_names) - 0.4)
            if not cfg.log_y:
                if ctype == "bar":
                    all_pts = np.concatenate([a for a in g_arrs if len(a) > 0]) if any(len(a) > 0 for a in g_arrs) else np.array([0.0])
                    err_mode = cfg.y_err_source if cfg.y_err_source in ("none", "sd", "sem", "ci95", "half_range") else "sd"
                    show_bar_err = cfg.show_error_bars and cfg.show_y_error_bars and err_mode != "none"
                    bar_lows = [float(np.mean(a)) - (_group_error_bar(a, err_mode) if show_bar_err else 0.0) for a in g_arrs if len(a) > 0]
                    bar_highs = [float(np.mean(a)) + (_group_error_bar(a, err_mode) if show_bar_err else 0.0) for a in g_arrs if len(a) > 0]
                    min_vis = min(float(np.min(all_pts)), min(bar_lows) if bar_lows else 0.0)
                    max_vis = max(float(np.max(all_pts)), max(bar_highs) if bar_highs else 0.0, 0.0)
                    span_b = max(1e-6, max_vis - min(0.0, min_vis))
                    if min_vis < 0.0 or (cfg.show_jitter and float(np.min(all_pts)) <= 0.03 * span_b):
                        ax.axhline(0.0, color=th["spine"], linewidth=0.9, alpha=0.55, zorder=1)
                        ax.set_ylim(bottom=min(0.0, min_vis) - 0.07 * span_b, top=max_vis + 0.10 * span_b)
                    else:
                        ax.set_ylim(top=max_vis + 0.10 * span_b)
                else:
                    ax.margins(y=0.08)

            trial_cols_g = [c for c in dataset.columns_with_role("trial") if c in dataset.col_names() and dataset.is_numeric_column(c)]
            if len(trial_cols_g) >= 2 and not selected_cols and not (group_col and default_y and default_y in role_y and default_y not in trial_cols_g):
                iv_col = (
                    group_col if (group_col and group_col in dataset.col_names() and group_col not in trial_cols_g)
                    else (default_x if (default_x and default_x not in trial_cols_g) else (role_x[0] if role_x else None))
                )
                x_meta = dataset.get_meta(iv_col) if iv_col else ColumnMeta("Group")
                first_t = dataset.get_meta(trial_cols_g[0])
                y_meta = ColumnMeta(
                    name="Value",
                    unit=first_t.unit,
                    uncertainty=first_t.uncertainty,
                    uncertainty_mode=first_t.uncertainty_mode,
                )
            elif group_col and group_col in dataset.col_names() and default_y:
                y_meta = dataset.get_meta(default_y)
                x_meta = dataset.get_meta(group_col)
            else:
                # Wide format: columns are the groups; keep unit & ± uncertainty from first group col with neutral 'Value' name
                first_g = dataset.get_meta(g_names[0]) if g_names and g_names[0] in dataset.col_names() else None
                y_meta = ColumnMeta(
                    name="Value",
                    unit=first_g.unit if first_g else "",
                    uncertainty=first_g.uncertainty if first_g else "",
                    uncertainty_mode=first_g.uncertainty_mode if first_g else "none",
                )
                x_meta = ColumnMeta("Group")
            ax.set_xlabel(cfg.formatted_x_label(x_meta), fontsize=eff_font)
            ax.set_ylabel(cfg.formatted_y_label(y_meta), fontsize=eff_font)
            _add_significance_overlays(ax, g_names, g_arrs, stat_result, cfg, th["fg"])

    # ---- 3. Histogram + KDE ----
    elif ctype == "histogram":
        target = default_y or default_x
        if not target:
            ax.text(0.5, 0.5, "Select a numeric column for histogram", ha="center", va="center", color=th["fg"])
        else:
            arr = dataset.numeric_values(target, exclude_outliers=exclude_outliers)
            meta = dataset.get_meta(target)
            if len(arr) < 2:
                ax.text(0.5, 0.5, "Need at least 2 numeric values", ha="center", va="center", color=th["fg"])
            else:
                bins = max(5, min(30, int(math.sqrt(len(arr)) * 1.5)))
                ax.hist(arr, bins=bins, density=True, color=c_data, alpha=max(0.15, d_alpha * 0.72), edgecolor=th["spine"], label="Distribution")
                if cfg.show_kde and len(arr) >= 4 and float(np.std(arr)) > 0:
                    xs = np.linspace(float(np.min(arr)), float(np.max(arr)), 200)
                    kde = stats.gaussian_kde(arr)
                    ax.plot(xs, kde(xs), color=c_fit, lw=lw, linestyle=f_ls, alpha=l_alpha, label="KDE")
                if cfg.show_mean:
                    ax.axvline(float(np.mean(arr)), color=colors[3], linestyle="--", lw=max(1.1, lw * 0.75), alpha=l_alpha, label=f"Mean ({fmt_num(float(np.mean(arr)), 3)})")
                ax.set_xlabel(cfg.formatted_x_label(meta), fontsize=cfg.font_size)
                ax.set_ylabel(cfg.y_label.strip() or "Density", fontsize=cfg.font_size)
                if cfg.show_legend:
                    ax.legend(frameon=True, facecolor=th["box_bg"], edgecolor=th["grid"], fontsize=max(8, cfg.font_size - 1.5), labelcolor=th["fg"])

    # ---- 4. Q-Q Normality Plot ----
    elif ctype == "qq":
        target = default_y or default_x
        if not target:
            ax.text(0.5, 0.5, "Select a numeric column for Q-Q plot", ha="center", va="center", color=th["fg"])
        else:
            arr = dataset.numeric_values(target, exclude_outliers=exclude_outliers)
            if len(arr) < 3:
                ax.text(0.5, 0.5, "Need at least 3 values for Q-Q plot", ha="center", va="center", color=th["fg"])
            else:
                (osm, osr), (slope, intercept, r) = stats.probplot(arr, dist="norm")
                ax.scatter(osm, osr, color=c_data, s=max(16.0, m_size * 6.5), marker=m_style, alpha=d_alpha, label=target)
                if cfg.show_fit_line:
                    xg = np.array([float(np.min(osm)), float(np.max(osm))])
                    ax.plot(xg, slope * xg + intercept, color=c_fit if (cfg.fit_color or "").strip() else colors[3], lw=lw, linestyle=f_ls if (cfg.fit_linestyle != "-") else "--", alpha=l_alpha, label=f"Normal Line (R²={r*r:.3f})")
                ax.set_xlabel(cfg.x_label.strip() or "Theoretical Quantiles", fontsize=cfg.font_size)
                ax.set_ylabel(cfg.formatted_y_label(dataset.get_meta(target)), fontsize=cfg.font_size)
                ax.margins(x=0.08, y=0.08)
                if cfg.show_legend:
                    ax.legend(frameon=True, facecolor=th["box_bg"], edgecolor=th["grid"], fontsize=max(8, cfg.font_size - 1.5), labelcolor=th["fg"])

    # ---- 5. Tukey / Post-Hoc Mean Difference Confidence Interval Plot ----
    elif ctype == "tukey_ci":
        pairs = [sp for sp in (stat_result.sig_pairs if stat_result else []) if sp.ci_low is not None and sp.ci_high is not None]
        if not pairs:
            ax.text(0.5, 0.5, "Run Tukey's HSD or Games-Howell to plot pairwise CIs", ha="center", va="center", color=th["fg"])
        else:
            y_pos = np.arange(len(pairs))
            if cfg.show_fit_line:
                ax.axvline(0, color=th["spine"], linestyle="--", lw=1.1)
            for i, sp in enumerate(pairs):
                c = colors[3] if sp.significant else colors[0]
                ax.errorbar(
                    sp.diff, i,
                    xerr=[[sp.diff - float(sp.ci_low)], [float(sp.ci_high) - sp.diff]],
                    fmt="o", color=c, ecolor=c, capsize=4, lw=1.8, markersize=6,
                )
            ax.set_yticks(y_pos)
            ax.set_yticklabels([f"{sp.group_a} − {sp.group_b}" for sp in pairs])
            ax.set_xlabel(cfg.x_label.strip() or "Mean Difference (with 95% CI)", fontsize=cfg.font_size)

    # ---- 6. Correlation Matrix Heatmap ----
    elif ctype == "heatmap":
        payload = stat_result.plot_payload if (stat_result and "r_matrix" in stat_result.plot_payload) else None
        if payload is None and len(num_cols) >= 2:
            from .stats_engine import run_correlation_matrix

            paired = dataset.paired_numeric_columns(num_cols, exclude_outliers=exclude_outliers)
            payload = run_correlation_matrix(paired).plot_payload
        if payload is None:
            ax.text(0.5, 0.5, "Need at least 2 numeric columns for correlation heatmap", ha="center", va="center", color=th["fg"])
        else:
            names = payload["names"]
            rmat = payload["r_matrix"]
            pmat = payload["p_matrix"]
            im = ax.imshow(rmat, cmap="RdBu_r", vmin=-1.0, vmax=1.0, aspect="auto")
            cbar = fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
            cbar.ax.tick_params(colors=th["fg"])
            ax.set_xticks(np.arange(len(names)))
            ax.set_yticks(np.arange(len(names)))
            ax.set_xticklabels(names, rotation=30, ha="right")
            ax.set_yticklabels(names)
            ax.grid(False)
            for i in range(len(names)):
                for j in range(len(names)):
                    val = rmat[i, j]
                    if math.isfinite(val) and cfg.show_equation_box:
                        stars = p_to_stars(pmat[i, j]) if (i != j and cfg.sig_overlay != "none") else ""
                        txt = f"{val:.2f}\n{stars}" if stars and stars != "ns" else f"{val:.2f}"
                        txt_col = "#FFFFFF" if abs(val) > 0.55 else "#111111"
                        ax.text(j, i, txt, ha="center", va="center", color=txt_col, fontsize=max(8, cfg.font_size - 2))

    # ---- 7. PCA Biplot ----
    elif ctype == "pca_biplot":
        payload = stat_result.plot_payload if (stat_result and "scores" in stat_result.plot_payload) else None
        if payload is None and len(num_cols) >= 2:
            from .stats_engine import run_pca

            paired = dataset.paired_numeric_columns(num_cols, exclude_outliers=exclude_outliers)
            if len(next(iter(paired.values()))) >= 3:
                payload = run_pca(paired).plot_payload
        if payload is None:
            ax.text(0.5, 0.5, "Run PCA with ≥ 2 numeric columns and ≥ 3 rows", ha="center", va="center", color=th["fg"])
        else:
            scores = payload["scores"]
            loadings = payload["loadings"]
            exp = payload["explained"]
            names = payload["names"]
            ax.axhline(0, color=th["grid"], lw=0.9)
            ax.axvline(0, color=th["grid"], lw=0.9)
            ax.scatter(scores[:, 0], scores[:, 1], color=colors[0], s=48, alpha=0.85, label="Observations")
            scale = max(1e-6, float(np.max(np.abs(scores[:, :2])))) * 0.85
            if cfg.show_fit_line:
                for i, name in enumerate(names):
                    lx, ly = loadings[i, 0] * scale, loadings[i, 1] * scale
                    ax.annotate("", xy=(lx, ly), xytext=(0, 0), arrowprops=dict(arrowstyle="->", color=colors[3], lw=1.6))
                    ax.text(lx * 1.08, ly * 1.08, name, color=colors[3], fontsize=max(8, cfg.font_size - 1), fontweight="bold")
            ax.set_xlabel(cfg.x_label.strip() or f"PC1 ({exp[0] * 100:.1f}%)", fontsize=cfg.font_size)
            ax.set_ylabel(cfg.y_label.strip() or f"PC2 ({exp[1] * 100:.1f}%)", fontsize=cfg.font_size)

    # ---- 8. Contingency Grouped Bar ----
    elif ctype == "bar_contingency":
        payload = stat_result.plot_payload if (stat_result and "matrix" in stat_result.plot_payload) else None
        if payload is None:
            ax.text(0.5, 0.5, "Run Chi-Square Independence on 2 categorical columns", ha="center", va="center", color=th["fg"])
        else:
            r_labels = payload["row_labels"]
            c_labels = payload["col_labels"]
            mat = payload["matrix"]
            x = np.arange(len(r_labels))
            w = 0.72 / max(1, len(c_labels))
            for j, cl in enumerate(c_labels):
                offset = (j - (len(c_labels) - 1) / 2.0) * w
                ax.bar(x + offset, mat[:, j], width=w * 0.94, color=colors[j % len(colors)], label=cl, edgecolor=th["spine"])
            ax.set_xticks(x)
            ax.set_xticklabels(r_labels)
            ax.set_xlabel(cfg.x_label.strip() or payload["row_name"], fontsize=cfg.font_size)
            ax.set_ylabel(cfg.y_label.strip() or "Count", fontsize=cfg.font_size)
            if cfg.show_legend:
                ax.legend(title=payload["col_name"], frameon=True, facecolor=th["box_bg"], edgecolor=th["grid"], labelcolor=th["fg"])

    # ---- 9. Power Curve ----
    elif ctype == "power_curve":
        payload = stat_result.plot_payload if (stat_result and "powers" in stat_result.plot_payload) else None
        if payload is None:
            ax.text(0.5, 0.5, "Run Power & Sample Size Analysis to display curve", ha="center", va="center", color=th["fg"])
        else:
            ax.plot(payload["ns"], payload["powers"] * 100.0, color=colors[0], lw=2.2, marker="o", markersize=4.5)
            if cfg.show_fit_line:
                ax.axhline(payload["target_power"] * 100.0, color=colors[3], linestyle="--", lw=1.3, label=f"Target ({payload['target_power']*100:.0f}%)")
                ax.axvline(payload["n_req"], color=colors[2], linestyle=":", lw=1.5, label=f"Required n = {payload['n_req']}")
            ax.set_ylim(0, 105)
            ax.set_xlabel(cfg.x_label.strip() or payload["unit_label"], fontsize=cfg.font_size)
            ax.set_ylabel(cfg.y_label.strip() or "Statistical Power (%)", fontsize=cfg.font_size)
            if cfg.show_legend and cfg.show_fit_line:
                ax.legend(frameon=True, facecolor=th["box_bg"], edgecolor=th["grid"], labelcolor=th["fg"])

    # Apply log scales if safe
    if cfg.log_x and ctype in ("scatter", "line", "histogram"):
        try:
            ax.set_xscale("log")
        except ValueError:
            pass
    if cfg.log_y and ctype in ("scatter", "line", "box", "violin", "bar"):
        try:
            ax.set_yscale("log")
        except ValueError:
            pass

    # Title & subtitle (add clean headroom proportional to legend rows when top-strip legend is present)
    leg = ax.get_legend()
    if leg is not None and ctype in ("scatter", "line"):
        n_leg = len(leg.texts)
        cols_per_row = 2 if compact else 3
        n_rows = max(1, math.ceil(n_leg / cols_per_row))
        title_pad = (10 if compact else 14) + n_rows * (16 if compact else 20)
    else:
        title_pad = 10 if compact else 12
    title_str = cfg.title.strip() or dataset.name
    t_weight = "bold" if cfg.bold_title else "normal"
    if cfg.subtitle.strip():
        ax.set_title(f"{title_str}\n{cfg.subtitle.strip()}", fontsize=eff_font + 2, fontweight=t_weight, pad=title_pad)
    else:
        ax.set_title(title_str, fontsize=eff_font + 2, fontweight=t_weight, pad=title_pad)

    if compact:
        top_margin = 0.72 if (leg is not None and ctype in ("scatter", "line")) else 0.86
        fig.subplots_adjust(left=0.16, right=0.96, bottom=0.18, top=top_margin)

    return fig


def export_figure(
    fig: Figure,
    path: Path,
    *,
    fmt: str | None = None,
    dpi: int = 300,
    transparent: bool = False,
) -> Path:
    """Export figure to PNG, SVG, PDF, EPS, or TIFF."""
    target_fmt = (fmt or path.suffix.lstrip(".") or "png").lower()
    if target_fmt == "tif":
        target_fmt = "tiff"
    out_path = path if path.suffix.lower().lstrip(".") == target_fmt else path.with_suffix(f".{target_fmt}")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    facecolor = "none" if transparent else fig.get_facecolor()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        fig.savefig(
            str(out_path),
            format=target_fmt,
            dpi=dpi,
            transparent=transparent,
            facecolor=facecolor,
            bbox_inches="tight",
        )
    return out_path


def export_batch(
    fig: Figure,
    base_path: Path,
    formats: tuple[str, ...] = ("png", "svg", "pdf"),
    *,
    dpi: int = 300,
    transparent: bool = False,
) -> list[Path]:
    """Export the same figure to multiple formats in one click."""
    stem_path = base_path.with_suffix("") if base_path.suffix else base_path
    saved: list[Path] = []
    for fmt in formats:
        saved.append(export_figure(fig, stem_path.with_suffix(f".{fmt}"), fmt=fmt, dpi=dpi, transparent=transparent))
    return saved


def figure_to_png_bytes(fig: Figure, dpi: int = 200, transparent: bool = False) -> bytes:
    buf = io.BytesIO()
    facecolor = "none" if transparent else fig.get_facecolor()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        fig.savefig(buf, format="png", dpi=dpi, transparent=transparent, facecolor=facecolor, bbox_inches="tight")
    return buf.getvalue()
