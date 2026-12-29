"""Streamlined, visual-first GTK 3 Studio for StatLab.

Designed to feel calm and effortless for high school lab reports and IB IAs,
with advanced publication & statistical controls neatly tucked inside
collapsible dropdown sections.
"""

from __future__ import annotations

import signal
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk  # noqa: E402

import matplotlib  # noqa: E402

matplotlib.use("GTK3Agg")
from matplotlib.backends.backend_gtk3 import NavigationToolbar2GTK3 as NavigationToolbar  # noqa: E402
from matplotlib.backends.backend_gtk3agg import FigureCanvasGTK3Agg as FigureCanvas  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402

from . import __app_id__, __app_name__  # noqa: E402
from .citations import format_all_citations, generate_citations  # noqa: E402
from .data_model import (  # noqa: E402
    DATA_LAYOUTS,
    Dataset,
    StatLabProject,
    aggregate_replicates,
    describe_variable,
    get_example_datasets,
    load_data_file,
    pretty_var_name,
)
from .linearize import (  # noqa: E402
    AXIS_TRANSFORMS,
    LINEARIZATION_PRESETS,
    UNC_PROP_METHODS,
    detect_best_linearization,
    linearize_dataset,
    match_preset_id,
    resolve_preset_transforms,
)
from .paste_wizard import PasteWizardDialog  # noqa: E402
from .plot_engine import (  # noqa: E402
    CHART_TYPES,
    EXPORT_FORMATS,
    FIT_LINESTYLES,
    FONT_FAMILIES,
    GRID_STYLES,
    MARKER_STYLES,
    PALETTES,
    THEMES,
    PlotConfig,
    export_batch,
    export_figure,
    figure_to_png_bytes,
    render_plot,
)
from .runner import TEST_CATALOG, execute_test  # noqa: E402
from .spreadsheet import ExcelSpreadsheetWidget, resolve_dataset_formulas  # noqa: E402
from .stats_engine import StatResult  # noqa: E402
from .wizard import TestWizardDialog  # noqa: E402

STUDIO_CSS = b"""
* {
    font-family: "Noto Sans", "Inter", "Liberation Sans", sans-serif;
}

window, window.background, .background, scrolledwindow, viewport, stack, paned {
    background-color: @theme_bg_color;
    border: none;
    box-shadow: none;
}

window, .background {
    font-size: 9.8pt;
}

/* Remove GTK theme's 1px dashed undershoot/overshoot lines and paned seams */
scrolledwindow undershoot.top,
scrolledwindow undershoot.bottom,
scrolledwindow undershoot.left,
scrolledwindow undershoot.right,
scrolledwindow overshoot.top,
scrolledwindow overshoot.bottom,
scrolledwindow overshoot.left,
scrolledwindow overshoot.right {
    background: none;
    background-image: none;
    border: none;
    box-shadow: none;
}

scrolledwindow.frame,
scrolledwindow > viewport.frame {
    border: none;
}

paned > separator {
    background-color: transparent;
    background-image: none;
    min-width: 1px;
    min-height: 1px;
    border: none;
    box-shadow: none;
}

window.csd headerbar,
headerbar.titlebar,
headerbar,
.titlebar {
    padding-top: 6px;
    padding-bottom: 6px;
    border: none;
    border-image: none;
    border-bottom: 1px solid alpha(#000000, 0.22);
    box-shadow: none;
    background-image: none;
}

button {
    border-radius: 9px;
    padding: 6px 12px;
    font-weight: 600;
    transition: all 140ms ease;
}

button.suggested-action {
    border-radius: 9px;
    font-weight: 700;
}

entry, spinbutton, combobox button {
    border-radius: 8px;
    min-height: 30px;
}

treeview {
    font-family: "Noto Mono", "DejaVu Sans Mono", monospace;
    font-size: 9.2pt;
}

treeview header button {
    font-family: "Noto Sans", sans-serif;
    font-weight: 700;
    font-size: 9pt;
    border-radius: 0;
}

.statlab-card {
    border-radius: 14px;
    padding: 14px 16px;
    border: 1px solid alpha(@theme_fg_color, 0.09);
    background-color: @theme_base_color;
    box-shadow: none;
}

.statlab-canvas-card {
    border-radius: 14px;
    padding: 8px;
    border: 1px solid alpha(@theme_fg_color, 0.09);
    background-color: @theme_base_color;
    box-shadow: none;
}

.statlab-empty-card {
    border-radius: 18px;
    padding: 36px 42px;
    border: 1px solid alpha(@theme_fg_color, 0.10);
    background-color: @theme_bg_color;
    box-shadow: none;
}

.statlab-empty-stage {
    background-color: @theme_base_color;
}

.statlab-empty-title {
    font-size: 17pt;
    font-weight: 700;
}

.statlab-empty-sub {
    font-size: 10pt;
    opacity: 0.74;
}

.statlab-chip {
    border-radius: 999px;
    padding: 4px 12px;
    font-size: 8.8pt;
    font-weight: 600;
}

.statlab-expander {
    border-radius: 12px;
    padding: 7px 12px;
    border: 1px solid alpha(@theme_fg_color, 0.09);
    background-color: @theme_base_color;
}

.statlab-section {
    font-weight: 700;
    font-size: 9.6pt;
}

.statlab-card-title {
    font-weight: 700;
    font-size: 10.4pt;
    margin-bottom: 2px;
}

.statlab-muted {
    opacity: 0.68;
    font-size: 8.8pt;
}

.statlab-pill {
    border-radius: 999px;
    padding: 4px 12px;
    font-family: "Noto Mono", "DejaVu Sans Mono", monospace;
    font-weight: 600;
    font-size: 8.8pt;
    background-color: alpha(#38BDF8, 0.16);
    color: @theme_fg_color;
}

.statlab-banner-warn {
    border-radius: 10px;
    padding: 8px 12px;
    background-color: alpha(#F59E0B, 0.15);
    border: 1px solid alpha(#F59E0B, 0.42);
}

.statlab-banner-ok {
    border-radius: 10px;
    padding: 8px 12px;
    background-color: alpha(#10B981, 0.13);
    border: 1px solid alpha(#10B981, 0.38);
}

.statlab-wizard-card {
    border-radius: 12px;
    padding: 9px 12px;
}

.statlab-wizard-heading {
    font-size: 13.5pt;
    font-weight: 700;
}

.statlab-wizard-icon {
    font-size: 18pt;
}

.statlab-step-badge {
    font-size: 8.5pt;
    font-weight: 700;
    opacity: 0.65;
    letter-spacing: 1px;
}

/* -- Excel-Like Spreadsheet Grid Styling -- */
.excel-formula-bar {
    padding: 4px 6px;
    border-radius: 8px;
    background-color: @theme_bg_color;
    border: 1px solid alpha(@theme_fg_color, 0.10);
}

.excel-cell-ref {
    font-family: "Noto Mono", "DejaVu Sans Mono", monospace;
    font-weight: 700;
    font-size: 9.2pt;
    padding: 2px 8px;
    border-radius: 6px;
    background-color: alpha(#38BDF8, 0.16);
}

.excel-fx-lbl {
    font-style: italic;
    font-weight: 700;
    opacity: 0.65;
    padding: 0 4px;
}

.excel-formula-input {
    font-family: "Noto Mono", "DejaVu Sans Mono", monospace;
    font-size: 9.2pt;
    min-height: 26px;
    border: none;
    background-color: transparent;
    box-shadow: none;
}

.excel-scroll {
    border: 1px solid alpha(@theme_fg_color, 0.12);
    border-radius: 8px;
    background-color: @theme_bg_color;
}

.excel-corner,
.excel-col-letter,
.excel-row-num {
    background-color: alpha(@theme_fg_color, 0.06);
    color: alpha(@theme_fg_color, 0.68);
    font-size: 8.5pt;
    font-weight: 700;
    border-right: 1px solid alpha(@theme_fg_color, 0.10);
    border-bottom: 1px solid alpha(@theme_fg_color, 0.10);
}

.excel-header-cell {
    font-family: "Noto Sans", sans-serif;
    font-weight: 700;
    font-size: 9.2pt;
    border-radius: 0;
    min-height: 28px;
    padding: 2px 8px;
    border: none;
    border-right: 1px solid alpha(@theme_fg_color, 0.12);
    border-bottom: 2px solid alpha(#38BDF8, 0.45);
    background-color: alpha(@theme_fg_color, 0.04);
    box-shadow: none;
}

.excel-cell {
    font-family: "Noto Mono", "DejaVu Sans Mono", monospace;
    font-size: 9.2pt;
    border-radius: 0;
    min-height: 26px;
    padding: 2px 8px;
    border: none;
    border-right: 1px solid alpha(@theme_fg_color, 0.08);
    border-bottom: 1px solid alpha(@theme_fg_color, 0.08);
    background-color: @theme_base_color;
    box-shadow: none;
}

.excel-cell:focus,
.excel-header-cell:focus {
    background-color: alpha(#38BDF8, 0.10);
    box-shadow: inset 0 0 0 2px #38BDF8;
}

.excel-formula-cell {
    color: #38BDF8;
}

.excel-outlier-cell {
    background-color: alpha(#F59E0B, 0.22);
}

.excel-sel-hdr {
    background-image: none;
    background-color: rgba(56, 189, 248, 0.36);
    color: #FFFFFF;
    font-weight: 800;
}

entry.excel-sel-cell,
.excel-sel-cell {
    background-image: none;
    background-color: rgba(56, 189, 248, 0.22);
}

.excel-role-combo button,
combobox.excel-role-combo button.combo {
    background-image: none;
    min-height: 22px;
    padding: 1px 6px;
    border-radius: 0;
    font-size: 8.2pt;
    font-weight: 700;
    border: none;
    border-right: 1px solid alpha(@theme_fg_color, 0.12);
    border-bottom: 1px solid alpha(@theme_fg_color, 0.16);
}

combobox.excel-role-x button.combo, .excel-role-x button { background-image: none; background-color: rgba(59, 130, 246, 0.30); }
combobox.excel-role-y button.combo, .excel-role-y button { background-image: none; background-color: rgba(16, 185, 129, 0.30); }
combobox.excel-role-series button.combo, .excel-role-series button { background-image: none; background-color: rgba(139, 92, 246, 0.30); }
combobox.excel-role-trial button.combo, .excel-role-trial button { background-image: none; background-color: rgba(245, 158, 11, 0.32); }
combobox.excel-role-group button.combo, .excel-role-group button { background-image: none; background-color: rgba(6, 182, 212, 0.30); }
combobox.excel-role-err button.combo, .excel-role-err button { background-image: none; background-color: rgba(244, 63, 94, 0.28); }
combobox.excel-role-ignore button.combo, .excel-role-ignore button { background-image: none; opacity: 0.55; }

button.statlab-danger-btn {
    background-image: none;
    background-color: rgba(239, 68, 68, 0.28);
    border: 1px solid rgba(239, 68, 68, 0.72);
    color: #FCA5A5;
    font-weight: 700;
}
button.statlab-danger-btn:hover {
    background-color: rgba(239, 68, 68, 0.42);
}

switch.statlab-mini-switch {
    min-width: 38px;
    min-height: 20px;
    border-radius: 999px;
    padding: 2px;
    border: 1px solid alpha(@theme_fg_color, 0.25);
    background-color: alpha(@theme_fg_color, 0.14);
    background-image: none;
    box-shadow: inset 0 1px 2px rgba(0, 0, 0, 0.16);
    color: transparent;
    font-size: 0px;
    outline: none;
    transition: background-color 140ms ease, border-color 140ms ease;
}

switch.statlab-mini-switch image {
    color: transparent;
    opacity: 0;
    -gtk-icon-source: none;
    min-width: 0px;
    min-height: 0px;
    margin: 0px;
    padding: 0px;
}

switch.statlab-mini-switch:checked {
    background-color: #10B981;
    border-color: #059669;
    background-image: none;
    box-shadow: inset 0 1px 2px rgba(0, 0, 0, 0.10);
}

switch.statlab-mini-switch slider {
    min-width: 16px;
    min-height: 16px;
    margin: 0px;
    padding: 0px;
    border-radius: 999px;
    border: none;
    background-color: #FFFFFF;
    background-image: none;
    box-shadow: 0 1px 3px rgba(0, 0, 0, 0.30);
}

switch.statlab-mini-switch:disabled {
    opacity: 0.45;
}

.statlab-graph-bar {
    padding: 3px 6px 5px 6px;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.08);
}

.statlab-switch-chip {
    padding: 2px 8px;
    border-radius: 999px;
    border: 1px solid alpha(@theme_fg_color, 0.10);
    background-color: alpha(@theme_fg_color, 0.03);
}
"""


def _make_card(spacing: int = 8) -> Gtk.Box:
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=spacing)
    box.get_style_context().add_class("statlab-card")
    return box


SIMPLE_CHARTS: list[tuple[str, str]] = [
    ("scatter", "Scatter Plot (X vs Y)"),
    ("line", "Line Graph"),
    ("bar", "Bar Chart"),
    ("box", "Box Plot"),
    ("histogram", "Histogram"),
]

SIMPLE_CHART_IDS: set[str] = {c[0] for c in SIMPLE_CHARTS}

SIMPLE_TESTS: list[tuple[str, str]] = [
    ("descriptives", "Summary Stats (Mean, SD, Range)"),
    ("regression_fit", "Best-Fit Line & R²"),
    ("linearize", "Linearize Curved Data"),
    ("ib_gradient", "IB Max/Min Gradient (Worst-Fit)"),
    ("pearson", "Correlation (Pearson's r)"),
    ("ttest_ind", "Compare 2 Groups (t-Test)"),
    ("tukey_hsd", "Compare 3+ Groups (ANOVA)"),
    ("chi2_independence", "Category Counts (Chi-Square)"),
]

SIMPLE_TEST_IDS: set[str] = {t[0] for t in SIMPLE_TESTS}


def _make_expander(title: str, child: Gtk.Widget, expanded: bool = False) -> Gtk.Expander:
    exp = Gtk.Expander()
    lbl = Gtk.Label(label=title, xalign=0)
    lbl.get_style_context().add_class("statlab-section")
    exp.set_label_widget(lbl)
    exp.set_expanded(expanded)
    exp.get_style_context().add_class("statlab-expander")
    child.set_margin_top(8)
    child.set_margin_bottom(4)
    exp.add(child)
    return exp


def _hex_to_rgba(hex_str: str) -> Gdk.RGBA:
    rgba = Gdk.RGBA()
    if not rgba.parse(hex_str or "#0072B2"):
        rgba.parse("#0072B2")
    return rgba


def _rgba_to_hex(rgba: Gdk.RGBA) -> str:
    return f"#{int(round(rgba.red * 255)):02X}{int(round(rgba.green * 255)):02X}{int(round(rgba.blue * 255)):02X}"


def _make_combo(
    items: list[tuple[str, str]] | tuple[tuple[str, str], ...],
    on_changed=None,
    active_id: str | None = None,
) -> Gtk.ComboBoxText:
    combo = Gtk.ComboBoxText()
    for cid, clbl in items:
        combo.append(cid, clbl)
    if active_id is not None:
        combo.set_active_id(active_id)
    if on_changed is not None:
        combo.connect("changed", on_changed)
    return combo


def _row(label: str, widget: Gtk.Widget, label_width: int = 80, tooltip: str | None = None) -> Gtk.Box:
    box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    lbl = Gtk.Label(label=label, xalign=0)
    lbl.set_size_request(label_width, -1)
    lbl.get_style_context().add_class("statlab-muted")
    if tooltip:
        lbl.set_tooltip_text(tooltip)
        widget.set_tooltip_text(tooltip)
    box.pack_start(lbl, False, False, 0)
    box.pack_start(widget, True, True, 0)
    return box


class StatLabWindow(Gtk.ApplicationWindow):
    """Streamlined visual-first GTK 3 Studio with progressive disclosure for advanced options."""

    _css_loaded: bool = False

    def __init__(self, app: Gtk.Application, initial_file: Path | None = None) -> None:
        super().__init__(application=app, title=__app_name__)
        if not StatLabWindow._css_loaded:
            provider = Gtk.CssProvider()
            provider.load_from_data(STUDIO_CSS)
            screen = Gdk.Screen.get_default()
            if screen is not None:
                Gtk.StyleContext.add_provider_for_screen(
                    screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_USER
                )
            StatLabWindow._css_loaded = True
        self.set_default_size(1260, 800)
        self.set_size_request(920, 600)
        self.set_position(Gtk.WindowPosition.CENTER)
        self._set_icon()

        # Start cleanly with an empty workspace — never auto-load Hooke's Law!
        self.dataset: Dataset = Dataset.blank(10)
        self.plot_cfg = PlotConfig(chart_type="scatter", title="")
        self.current_test_id: str = "descriptives"
        self.last_result: StatResult | None = None
        self.current_project_path: Path | None = None
        self.exclude_outliers: bool = False
        self._advanced_mode: bool = False
        self._fin_advanced_mode: bool = False
        self._last_sig_overlay: str = "brackets_stars"
        self._syncing = False
        self._ui_ready: bool = False
        self._redraw_timer_id: int | None = None
        self._sheet_timer_id: int | None = None
        self._dirty_views: set[str] = {"diagram", "finalize"}
        self._resolved_cache: Dataset | None = None
        self._last_col_sig: tuple[tuple[str, str], ...] = ()
        self._last_canvas_alloc: tuple[int, int] = (0, 0)
        self._last_fin_alloc: tuple[int, int] = (0, 0)
        self._last_notation: str = self.plot_cfg.axis_notation

        self._syncing = True
        try:
            self._build_header()
            self._build_body()
            self._ui_ready = True
        finally:
            self._syncing = False

        if initial_file is not None and initial_file.exists():
            self._load_file(initial_file)
        else:
            self._refresh_all_from_dataset(run_default_test=False)

        self.connect("key-press-event", self._on_key_press)

    def _set_icon(self) -> None:
        svg = Path(__file__).resolve().parent.parent / "assets/statlab.svg"
        if svg.is_file():
            try:
                self.set_icon_from_file(str(svg))
            except Exception:
                pass

    # ---- Minimal, Calm HeaderBar ------------------------------------------

    def _build_header(self) -> None:
        hb = Gtk.HeaderBar()
        hb.set_show_close_button(True)
        hb.set_title(__app_name__)
        self.set_titlebar(hb)

        # Left: Consolidated "Data ▾" menu + "Test Wizard" button
        data_btn = Gtk.MenuButton(label="Data ▾")
        data_btn.set_tooltip_text("Paste data, open files, load examples, or save projects")
        data_menu = Gtk.Menu()

        for lbl, cb in (
            ("New Blank Project  (Ctrl+N)", self._on_new_blank_project),
            ("Paste Raw Data…  (Ctrl+Shift+V)", self._on_paste_data_clicked),
            ("Open File / Project…  (Ctrl+O)", self._on_open_clicked),
            ("Save Project (.statlab)…  (Ctrl+S)", self._on_save_project_clicked),
        ):
            item = Gtk.MenuItem(label=lbl)
            item.connect("activate", lambda _w, fn=cb: fn())
            data_menu.append(item)

        data_menu.append(Gtk.SeparatorMenuItem())

        # Examples submenu
        ex_parent = Gtk.MenuItem(label="Load Example Dataset")
        ex_sub = Gtk.Menu()
        for ex_name in get_example_datasets().keys():
            ei = Gtk.MenuItem(label=ex_name)
            ei.connect("activate", lambda _w, n=ex_name: self._load_example(n))
            ex_sub.append(ei)
        ex_parent.set_submenu(ex_sub)
        data_menu.append(ex_parent)

        data_menu.append(Gtk.SeparatorMenuItem())

        agg_item = Gtk.MenuItem(label="Average Repeated Trials (IB)…")
        agg_item.connect("activate", lambda *_: self._open_replicate_dialog())
        data_menu.append(agg_item)

        lin_item = Gtk.MenuItem(label="Linearize Curved Data…")
        lin_item.connect("activate", lambda *_: self._open_linearize_dialog())
        data_menu.append(lin_item)

        tr_item = Gtk.MenuItem(label="Transpose Table (Flip Rows ↔ Columns)")
        tr_item.connect("activate", lambda *_: self._on_transpose_table())
        data_menu.append(tr_item)

        cols_item = Gtk.MenuItem(label="Edit Column Units & ± Errors…")
        cols_item.connect("activate", lambda *_: self._open_column_meta_dialog())
        data_menu.append(cols_item)

        csv_item = Gtk.MenuItem(label="Export Data Table as CSV…")
        csv_item.connect("activate", lambda *_: self._on_export_csv())
        data_menu.append(csv_item)

        data_menu.append(Gtk.SeparatorMenuItem())
        cite_item = Gtk.MenuItem(label="Cite StatLab (APA / MLA / BibTeX)…")
        cite_item.connect("activate", lambda *_: self._open_cite_dialog())
        data_menu.append(cite_item)

        data_menu.show_all()
        data_btn.set_popup(data_menu)
        hb.pack_start(data_btn)

        wizard_btn = Gtk.Button(label="✦ Help Me Pick")
        wizard_btn.set_tooltip_text("3 quick questions to pick the right graph and test for your lab")
        wizard_btn.connect("clicked", lambda *_: self._open_wizard())
        hb.pack_start(wizard_btn)

        # Center: Clean 2-view StackSwitcher ("Graph" vs "Data & Results")
        self._main_stack = Gtk.Stack()
        self._main_stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self._main_stack.set_transition_duration(150)

        switcher = Gtk.StackSwitcher()
        switcher.set_stack(self._main_stack)
        hb.set_custom_title(switcher)

        # Right: Copy Graph + Save Image... (Primary Actions)
        export_btn = Gtk.Button(label="Save Image…")
        export_btn.get_style_context().add_class("suggested-action")
        export_btn.set_tooltip_text("Save high-res PNG, SVG, PDF, EPS, or TIFF (Ctrl+E)")
        export_btn.connect("clicked", lambda *_: self._open_export_dialog())
        hb.pack_end(export_btn)

        copy_btn = Gtk.Button(label="Copy Graph")
        copy_btn.set_tooltip_text("Copy graph to clipboard for Google Docs, Word, or Slides (Ctrl+Shift+C)")
        copy_btn.connect("clicked", lambda *_: self._copy_figure_to_clipboard())
        hb.pack_end(copy_btn)

    # ---- Main Body (2 Focused Views) --------------------------------------

    def _build_body(self) -> None:
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)

        self._main_stack.add_titled(self._build_diagram_view(), "diagram", "Graph")
        self._main_stack.add_titled(self._build_data_results_view(), "data", "Data & Results")
        self._main_stack.add_titled(self._build_finalize_view(), "finalize", "Finalize")
        self._main_stack.connect("notify::visible-child-name", self._on_main_view_switched)
        outer.pack_start(self._main_stack, True, True, 0)

        # Quiet bottom status bar
        status_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        status_bar.set_margin_start(14)
        status_bar.set_margin_end(14)
        status_bar.set_margin_top(4)
        status_bar.set_margin_bottom(5)
        self._status_lbl = Gtk.Label(label="Ready", xalign=0)
        self._status_lbl.get_style_context().add_class("statlab-muted")
        status_bar.pack_start(self._status_lbl, True, True, 0)
        outer.pack_end(status_bar, False, False, 0)

        self.add(outer)

    # ---- View 1: Streamlined 2-Pane Diagram Studio ------------------------

    def _build_diagram_view(self) -> Gtk.Widget:
        paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)

        # Left / Main Stage: Spacious Plot Card + Clean Summary Strip
        stage = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        stage.set_margin_top(14)
        stage.set_margin_bottom(10)
        stage.set_margin_start(14)
        stage.set_margin_end(10)

        canvas_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        canvas_card.get_style_context().add_class("statlab-canvas-card")

        self._stage_stack = Gtk.Stack()
        self._stage_stack.get_style_context().add_class("statlab-empty-stage")
        self._stage_stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self._stage_stack.set_transition_duration(140)

        # Page A: Sleek Empty-State Welcome Stage (shown when sheet has no data yet)
        self._stage_stack.add_named(self._build_empty_stage(), "empty")

        # Page B: Live Interactive Matplotlib Canvas + Graph Elements Slider Bar
        plot_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        plot_box.get_style_context().add_class("statlab-empty-stage")

        graph_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        graph_bar.get_style_context().add_class("statlab-graph-bar")

        self._graph_opts_btn = Gtk.MenuButton(label="Graph Elements ▾")
        self._graph_opts_btn.set_tooltip_text("Toggle best-fit line, error bars, mean, individual trials, 95% CI, equation placard, and more")
        self._graph_opts_popover = Gtk.Popover()
        self._graph_opts_popover.set_relative_to(self._graph_opts_btn)
        self._graph_opts_popover.set_position(Gtk.PositionType.BOTTOM)
        self._graph_opts_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self._graph_opts_box.set_margin_top(10)
        self._graph_opts_box.set_margin_bottom(10)
        self._graph_opts_box.set_margin_start(12)
        self._graph_opts_box.set_margin_end(12)
        self._graph_opts_popover.add(self._graph_opts_box)
        self._graph_opts_btn.set_popover(self._graph_opts_popover)
        self._graph_opts_btn.connect("clicked", lambda *_: self._populate_graph_elements_popover())
        graph_bar.pack_start(self._graph_opts_btn, False, False, 0)

        self._graph_opts_hint = Gtk.Label(label="", xalign=0)
        self._graph_opts_hint.get_style_context().add_class("statlab-muted")
        graph_bar.pack_start(self._graph_opts_hint, True, True, 2)

        plot_box.pack_start(graph_bar, False, False, 0)

        self.figure = Figure(figsize=(7.4, 5.2), dpi=110, layout="constrained")
        self.canvas = FigureCanvas(self.figure)
        self.canvas.set_size_request(420, 320)
        self.canvas.connect("size-allocate", self._on_canvas_size_allocate)
        self.toolbar = NavigationToolbar(self.canvas, self)
        plot_box.pack_start(self.canvas, True, True, 0)
        plot_box.pack_start(self.toolbar, False, False, 0)
        self._stage_stack.add_named(plot_box, "canvas")

        canvas_card.pack_start(self._stage_stack, True, True, 0)
        stage.pack_start(canvas_card, True, True, 0)

        # Compact 1-row Live Summary Strip beneath the graph (horizontally scrollable on small screens so canvas stays tall!)
        self._summary_strip = _make_card(spacing=6)
        top_strip = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        pills_sw = Gtk.ScrolledWindow()
        pills_sw.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
        pills_sw.set_shadow_type(Gtk.ShadowType.NONE)
        self._strip_metrics_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        pills_sw.add(self._strip_metrics_box)
        top_strip.pack_start(pills_sw, True, True, 0)

        view_tbl_btn = Gtk.Button(label="View Tables →")
        view_tbl_btn.set_relief(Gtk.ReliefStyle.NONE)
        view_tbl_btn.set_valign(Gtk.Align.CENTER)
        view_tbl_btn.connect("clicked", lambda *_: self._open_results_subtab())
        top_strip.pack_end(view_tbl_btn, False, False, 0)
        self._summary_strip.pack_start(top_strip, False, False, 0)

        # Optional assumption warning strip (hidden unless an assumption flags)
        self._strip_warn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self._strip_warn_box.get_style_context().add_class("statlab-banner-warn")
        self._strip_warn_box.set_no_show_all(True)
        self._strip_warn_lbl = Gtk.Label(label="", xalign=0)
        self._strip_warn_lbl.set_line_wrap(True)
        self._strip_warn_btn = Gtk.Button(label="Switch Test")
        self._strip_warn_box.pack_start(self._strip_warn_lbl, True, True, 0)
        self._strip_warn_box.pack_end(self._strip_warn_btn, False, False, 0)
        self._summary_strip.pack_start(self._strip_warn_box, False, False, 0)

        stage.pack_start(self._summary_strip, False, False, 0)

        # Right Sidebar: Calm Essentials + Collapsed Advanced Dropdowns
        sidebar = self._build_streamlined_sidebar()

        paned.pack1(stage, resize=True, shrink=False)
        paned.pack2(sidebar, resize=False, shrink=False)
        paned.set_position(860)
        return paned

    def _build_empty_stage(self) -> Gtk.Widget:
        wrapper = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        wrapper.get_style_context().add_class("statlab-empty-stage")
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        outer.set_halign(Gtk.Align.CENTER)
        outer.set_valign(Gtk.Align.CENTER)

        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        card.get_style_context().add_class("statlab-empty-card")
        card.set_halign(Gtk.Align.CENTER)

        svg = Path(__file__).resolve().parent.parent / "assets/statlab.svg"
        if svg.is_file():
            try:
                pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(svg), 56, 56, True)
                img = Gtk.Image.new_from_pixbuf(pb)
                card.pack_start(img, False, False, 0)
            except Exception:
                pass

        title = Gtk.Label(label="Make a Lab Graph in Seconds")
        title.get_style_context().add_class("statlab-empty-title")
        card.pack_start(title, False, False, 0)

        sub = Gtk.Label(
            label="Paste your numbers from Google Sheets or Excel, type straight into the table,\nor try one of the quick lab examples below."
        )
        sub.set_justify(Gtk.Justification.CENTER)
        sub.set_line_wrap(True)
        sub.get_style_context().add_class("statlab-empty-sub")
        card.pack_start(sub, False, False, 0)

        btn_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        btn_row.set_halign(Gtk.Align.CENTER)
        btn_row.set_margin_top(6)

        paste_btn = Gtk.Button(label="Paste Data")
        paste_btn.get_style_context().add_class("suggested-action")
        paste_btn.connect("clicked", lambda *_: self._on_paste_data_clicked())
        btn_row.pack_start(paste_btn, False, False, 0)

        sheet_btn = Gtk.Button(label="Type in Table")
        sheet_btn.connect("clicked", lambda *_: self._main_stack.set_visible_child_name("data"))
        btn_row.pack_start(sheet_btn, False, False, 0)

        open_btn = Gtk.Button(label="Open File")
        open_btn.connect("clicked", lambda *_: self._on_open_clicked())
        btn_row.pack_start(open_btn, False, False, 0)

        card.pack_start(btn_row, False, False, 0)

        sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        sep.set_margin_top(8)
        card.pack_start(sep, False, False, 0)

        sample_lbl = Gtk.Label(label="Or try a high school / IB lab example:")
        sample_lbl.get_style_context().add_class("statlab-muted")
        card.pack_start(sample_lbl, False, False, 0)

        chip_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        chip_row.set_halign(Gtk.Align.CENTER)
        for chip_lbl, ex_key in (
            ("Hooke's Law (Error Bars)", "IB Physics: Hooke's Law (X/Y Uncertainties & Worst-Fit)"),
            ("Pendulum (Linearize Curve)", "IB Physics: Pendulum Period vs Length (Linearization)"),
            ("Plant Growth (Compare Groups)", "One-Way ANOVA & Tukey's HSD: Plant Growth"),
        ):
            cb = Gtk.Button(label=chip_lbl)
            cb.get_style_context().add_class("statlab-chip")
            cb.connect("clicked", lambda _w, k=ex_key: self._load_example(k))
            chip_row.pack_start(cb, False, False, 0)
        card.pack_start(chip_row, False, False, 0)

        outer.pack_start(card, False, False, 0)
        wrapper.pack_start(outer, True, True, 0)
        return wrapper

    def _build_streamlined_sidebar(self) -> Gtk.Widget:
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_shadow_type(Gtk.ShadowType.NONE)
        scroll.set_size_request(356, -1)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.set_margin_top(14)
        box.set_margin_bottom(14)
        box.set_margin_start(6)
        box.set_margin_end(14)

        # ── CARD 1: Graph Setup (Simple by default; expands in Advanced Mode) ──
        setup_card = _make_card(spacing=8)
        s_hdr = Gtk.Label(label="1. Graph Setup", xalign=0)
        s_hdr.get_style_context().add_class("statlab-card-title")
        setup_card.pack_start(s_hdr, False, False, 0)

        self._chart_combo = Gtk.ComboBoxText()
        self._chart_combo.connect("changed", self._on_plot_control_changed)
        setup_card.pack_start(_row("Graph", self._chart_combo, 74, tooltip="Choose your graph type"), False, False, 0)

        self._x_col_combo = Gtk.ComboBoxText()
        self._y_col_combo = Gtk.ComboBoxText()
        self._x_col_combo.connect("changed", self._on_role_changed)
        self._y_col_combo.connect("changed", self._on_role_changed)
        setup_card.pack_start(_row("X Axis", self._x_col_combo, 74, tooltip="Horizontal (independent) column"), False, False, 0)
        setup_card.pack_start(_row("Y Axis", self._y_col_combo, 74, tooltip="Vertical (dependent) column"), False, False, 0)

        self._test_combo = Gtk.ComboBoxText()
        self._test_combo.set_tooltip_text("Pick what math or stats to calculate")
        self._test_combo.connect("changed", self._on_test_combo_changed)
        setup_card.pack_start(_row("Analysis", self._test_combo, 74, tooltip="Pick what math or stats to calculate"), False, False, 0)

        wiz_hint_btn = Gtk.Button(label="Not sure which test? Help me pick ›")
        wiz_hint_btn.set_relief(Gtk.ReliefStyle.NONE)
        wiz_hint_btn.connect("clicked", lambda *_: self._open_wizard())
        setup_card.pack_start(wiz_hint_btn, False, False, 0)

        box.pack_start(setup_card, False, False, 0)

        # ── CARD 2: Title, Labels & Units (Single compact row per axis!) ───
        lbl_card = _make_card(spacing=8)
        l_hdr = Gtk.Label(label="2. Title, Labels & Units", xalign=0)
        l_hdr.get_style_context().add_class("statlab-card-title")
        lbl_card.pack_start(l_hdr, False, False, 0)

        self._title_entry = Gtk.Entry()
        self._title_entry.set_placeholder_text("Graph title")
        self._title_entry.connect("changed", self._on_text_control_changed)
        lbl_card.pack_start(_row("Title", self._title_entry, 56, tooltip="Main title at top of graph"), False, False, 0)

        def _make_axis_inline(lbl_tip: str, unit_tip: str, unc_tip: str) -> tuple[Gtk.Box, Gtk.Entry, Gtk.Entry, Gtk.Entry]:
            row_b = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
            entries = []
            for ph, tip, wch, exp in (("Label", lbl_tip, 9, True), ("Unit", unit_tip, 5, False), ("± Err", unc_tip, 6, False)):
                e = Gtk.Entry()
                e.set_placeholder_text(ph)
                e.set_tooltip_text(tip)
                e.set_width_chars(wch)
                e.connect("changed", self._on_text_control_changed)
                row_b.pack_start(e, exp, True, 0)
                entries.append(e)
            return row_b, entries[0], entries[1], entries[2]

        x_inline, self._x_label_entry, self._x_unit_entry, self._x_unc_entry = _make_axis_inline(
            "Horizontal axis name (blank = column name)", "Units (e.g. s, m, °C)", "Measurement uncertainty (e.g. 0.05 or 2%)"
        )
        lbl_card.pack_start(_row("X Axis", x_inline, 56), False, False, 0)

        y_inline, self._y_label_entry, self._y_unit_entry, self._y_unc_entry = _make_axis_inline(
            "Vertical axis name (blank = column name)", "Units (e.g. cm, N, mL)", "Measurement uncertainty (e.g. 0.1 or 5%)"
        )
        lbl_card.pack_start(_row("Y Axis", y_inline, 56), False, False, 0)

        self._ib_notation_chk = Gtk.CheckButton(label="IB slash labels  (e.g. Force / N (± 0.05 N))")
        self._ib_notation_chk.set_tooltip_text("Switch between Mass (g ± 0.1 g) and IB Mass / g (± 0.1 g)")
        self._ib_notation_chk.connect("toggled", self._on_plot_control_changed)
        lbl_card.pack_start(self._ib_notation_chk, False, False, 0)

        box.pack_start(lbl_card, False, False, 0)

        # ── CARD 3: Best-Fit, Error Bars & Linearize (Everyday Lab Tools) ──
        lab_card = _make_card(spacing=8)
        lab_hdr = Gtk.Label(label="3. Best-Fit, Error Bars & Linearize", xalign=0)
        lab_hdr.get_style_context().add_class("statlab-card-title")
        lab_card.pack_start(lab_hdr, False, False, 0)

        self._fit_combo = _make_combo((
            ("none", "None"),
            ("linear", "Straight Line (y = mx + b)"),
            ("poly2", "Curved — Quadratic (x²)"),
            ("poly3", "Curved — Cubic (x³)"),
            ("exponential", "Exponential (a·e^bx)"),
            ("power", "Power Law (a·x^b)"),
            ("logarithmic", "Logarithmic (a·ln x + b)"),
        ), self._on_plot_control_changed)
        lab_card.pack_start(_row("Best-Fit", self._fit_combo, 74, tooltip="Add a straight or curved trendline"), False, False, 0)

        self._x_err_combo = _make_combo((
            ("none", "None"),
            ("meta", "From X ± Above"),
            ("column", "From Δx Column"),
        ), self._on_x_err_changed)
        lab_card.pack_start(_row("X Errors", self._x_err_combo, 74, tooltip="Horizontal error bar source"), False, False, 0)

        self._x_err_col_combo = Gtk.ComboBoxText()
        self._x_err_col_combo.connect("changed", self._on_err_col_changed)
        self._x_err_col_row = _row("Δx Col", self._x_err_col_combo, 74, tooltip="Column containing horizontal error bar values (Δx)")
        self._x_err_col_row.set_no_show_all(True)
        lab_card.pack_start(self._x_err_col_row, False, False, 0)

        self._y_err_combo = _make_combo((
            ("none", "None"),
            ("meta", "From Y ± Above"),
            ("column", "From Δy Column"),
            ("sd", "Auto Spread (SD)"),
            ("half_range", "IB Half-Range"),
            ("sem", "SEM (Group Bar)"),
            ("ci95", "95% CI (Group Bar)"),
        ), self._on_y_err_changed)
        lab_card.pack_start(_row("Y Errors", self._y_err_combo, 74, tooltip="Vertical error bar source"), False, False, 0)

        self._y_err_col_combo = Gtk.ComboBoxText()
        self._y_err_col_combo.connect("changed", self._on_err_col_changed)
        self._y_err_col_row = _row("Δy Col", self._y_err_col_combo, 74, tooltip="Column containing vertical error bar values (Δy)")
        self._y_err_col_row.set_no_show_all(True)
        lab_card.pack_start(self._y_err_col_row, False, False, 0)

        lin_quick_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._lin_preset_combo = Gtk.ComboBoxText()
        for pid, plbl, _tx, _ty, _eq in LINEARIZATION_PRESETS:
            self._lin_preset_combo.append(pid, plbl)
        self._lin_preset_combo.append("custom", "Custom X / Y Transform")
        self._lin_preset_combo.connect("changed", self._on_lin_preset_changed)
        auto_lin_btn = Gtk.Button(label="✦ Auto")
        auto_lin_btn.set_tooltip_text("Automatically find the best transform to make your curve straight")
        auto_lin_btn.connect("clicked", lambda *_: self._on_auto_linearize_clicked())
        self._reset_lin_btn = Gtk.Button(label="Raw")
        self._reset_lin_btn.set_tooltip_text("Unlinearize and return to raw X vs Y data")
        self._reset_lin_btn.set_no_show_all(True)
        self._reset_lin_btn.connect("clicked", lambda *_: self._on_unlinearize_clicked())
        lin_quick_row.pack_start(self._lin_preset_combo, True, True, 0)
        lin_quick_row.pack_start(auto_lin_btn, False, False, 0)
        lin_quick_row.pack_start(self._reset_lin_btn, False, False, 0)
        lab_card.pack_start(_row("Linearize", lin_quick_row, 74, tooltip="Straighten a curved graph"), False, False, 0)

        self._ib_grad_chk = Gtk.CheckButton(label="Show IB Max/Min Worst-Fit Lines")
        self._ib_grad_chk.set_tooltip_text("Draw steepest & shallowest lines through error bars (m ± Δm)")
        self._ib_grad_chk.connect("toggled", self._on_plot_control_changed)
        lab_card.pack_start(self._ib_grad_chk, False, False, 0)

        box.pack_start(lab_card, False, False, 0)

        # ── CLEAN SINGLE TOGGLE FOR ADVANCED OPTIONS (OFF by default) ──────
        adv_toggle_card = _make_card(spacing=4)
        adv_hdr_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        adv_lbl_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        adv_t = Gtk.Label(label="Advanced Options", xalign=0)
        adv_t.get_style_context().add_class("statlab-section")
        adv_sub = Gtk.Label(label="All 26 stats tests, custom transforms, style & log scales", xalign=0)
        adv_sub.get_style_context().add_class("statlab-muted")
        adv_sub.set_line_wrap(True)
        adv_lbl_box.pack_start(adv_t, False, False, 0)
        adv_lbl_box.pack_start(adv_sub, False, False, 0)
        self._adv_switch = Gtk.Switch()
        self._adv_switch.get_style_context().add_class("statlab-mini-switch")
        self._adv_switch.set_valign(Gtk.Align.CENTER)
        self._adv_switch.set_active(False)
        self._adv_switch.set_tooltip_text("Reveal all 26 statistical tests, custom transforms, outliers, and print styling")
        self._adv_switch.connect("notify::active", self._on_advanced_mode_toggled)
        adv_hdr_row.pack_start(adv_lbl_box, True, True, 0)
        adv_hdr_row.pack_end(self._adv_switch, False, False, 0)
        adv_toggle_card.pack_start(adv_hdr_row, False, False, 0)
        box.pack_start(adv_toggle_card, False, False, 0)

        # ── ADVANCED OPTIONS CONTAINER (Hidden until toggled ON) ───────────
        self._adv_container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self._adv_container.set_no_show_all(True)

        # Advanced 1: Custom Linearization & Uncertainty Propagation
        lin_adv = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7)
        self._lin_x_combo = Gtk.ComboBoxText()
        self._lin_y_combo = Gtk.ComboBoxText()
        for tid, tlbl, _sym in AXIS_TRANSFORMS:
            self._lin_x_combo.append(tid, tlbl)
            self._lin_y_combo.append(tid, tlbl)
        self._lin_x_combo.connect("changed", self._on_lin_axis_changed)
        self._lin_y_combo.connect("changed", self._on_lin_axis_changed)
        lin_adv.pack_start(_row("X Transform", self._lin_x_combo, tooltip="Transform horizontal X values and Δx"), False, False, 0)

        self._lin_x_pow_spin = Gtk.SpinButton.new_with_range(-10.0, 10.0, 0.5)
        self._lin_x_pow_spin.set_digits(2)
        self._lin_x_pow_spin.set_value(2.0)
        self._lin_x_pow_spin.connect("value-changed", self._on_lin_axis_changed)
        self._lin_x_pow_row = _row("X Power (p)", self._lin_x_pow_spin, tooltip="Custom exponent for x^p")
        self._lin_x_pow_row.set_no_show_all(True)
        lin_adv.pack_start(self._lin_x_pow_row, False, False, 0)

        lin_adv.pack_start(_row("Y Transform", self._lin_y_combo, tooltip="Transform vertical Y values and Δy"), False, False, 0)

        self._lin_y_pow_spin = Gtk.SpinButton.new_with_range(-10.0, 10.0, 0.5)
        self._lin_y_pow_spin.set_digits(2)
        self._lin_y_pow_spin.set_value(2.0)
        self._lin_y_pow_spin.connect("value-changed", self._on_lin_axis_changed)
        self._lin_y_pow_row = _row("Y Power (p)", self._lin_y_pow_spin, tooltip="Custom exponent for y^p")
        self._lin_y_pow_row.set_no_show_all(True)
        lin_adv.pack_start(self._lin_y_pow_row, False, False, 0)

        self._unc_prop_combo = Gtk.ComboBoxText()
        for uid, ulbl in UNC_PROP_METHODS:
            self._unc_prop_combo.append(uid, ulbl)
        self._unc_prop_combo.connect("changed", self._on_lin_axis_changed)
        lin_adv.pack_start(_row("± Method", self._unc_prop_combo, tooltip="How Δx and Δy propagate through transforms"), False, False, 0)

        sheet_lin_btn = Gtk.Button(label="Save Linearized Columns to Table…")
        sheet_lin_btn.set_tooltip_text("Add transformed X', Y', ΔX', ΔY' columns to the Data Table")
        sheet_lin_btn.connect("clicked", lambda *_: self._open_linearize_dialog())
        lin_adv.pack_start(sheet_lin_btn, False, False, 2)
        self._adv_container.pack_start(_make_expander("Custom Linearization & ± Propagation", lin_adv, expanded=False), False, False, 0)

        # Advanced 2: Fit Overlays, ± Mode & Outliers
        eb_adv = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7)

        unc_mode_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._x_unc_mode = Gtk.ComboBoxText()
        self._y_unc_mode = Gtk.ComboBoxText()
        for um in (self._x_unc_mode, self._y_unc_mode):
            um.append("fixed", "Fixed ±")
            um.append("percent", "Percent %")
            um.append("none", "Off")
            um.connect("changed", self._on_plot_control_changed)
        unc_mode_row.pack_start(Gtk.Label(label="X:"), False, False, 0)
        unc_mode_row.pack_start(self._x_unc_mode, True, True, 0)
        unc_mode_row.pack_start(Gtk.Label(label="Y:"), False, False, 0)
        unc_mode_row.pack_start(self._y_unc_mode, True, True, 0)
        eb_adv.pack_start(_row("± Mode", unc_mode_row, tooltip="Fixed value or percentage uncertainty"), False, False, 0)

        self._ci_band_chk = Gtk.CheckButton(label="Show 95% Confidence Band")
        self._resid_chk = Gtk.CheckButton(label="Show Residuals Subplot")
        self._eq_box_chk = Gtk.CheckButton(label="Show Equation / R² Box")
        self._jitter_chk = Gtk.CheckButton(label="Show Individual Points on Groups")
        self._excl_out_chk = Gtk.CheckButton(label="Exclude Flagged Outliers from Test")
        for chk in (self._ci_band_chk, self._resid_chk, self._eq_box_chk, self._jitter_chk):
            chk.connect("toggled", self._on_plot_control_changed)
            eb_adv.pack_start(chk, False, False, 0)
        self._excl_out_chk.connect("toggled", self._on_exclude_outliers_toggled)
        eb_adv.pack_start(self._excl_out_chk, False, False, 0)

        self._sig_combo = _make_combo((
            ("brackets_stars", "Brackets (*, **, ***)"),
            ("brackets_p", "Brackets (exact p)"),
            ("cld", "Compact Letters (a, b)"),
            ("none", "None"),
        ), self._on_plot_control_changed)
        eb_adv.pack_start(_row("Sig. Markers", self._sig_combo, tooltip="Statistical significance plot overlay"), False, False, 0)

        self._adv_container.pack_start(_make_expander("Overlays, ± Mode & Outliers", eb_adv, expanded=False), False, False, 0)

        # Advanced 3: Statistical Grouping, Alpha & Factors
        adv_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7)
        self._grp_col_combo = Gtk.ComboBoxText()
        self._fb_col_combo = Gtk.ComboBoxText()
        self._grp_col_combo.connect("changed", self._on_role_changed)
        self._fb_col_combo.connect("changed", self._on_role_changed)
        adv_box.pack_start(_row("Group / Fac A", self._grp_col_combo, tooltip="Primary category grouping variable"), False, False, 0)
        adv_box.pack_start(_row("Factor B", self._fb_col_combo, tooltip="Secondary two-way factor variable"), False, False, 0)

        self._alpha_combo = _make_combo(
            [(v, f"α = {v}") for v in ("0.05", "0.01", "0.001", "0.10")],
            self._on_role_changed,
            active_id="0.05",
        )
        adv_box.pack_start(_row("Alpha (α)", self._alpha_combo, tooltip="Significance cutoff (default 0.05)"), False, False, 0)

        self._popmean_spin = Gtk.SpinButton.new_with_range(-1e6, 1e6, 0.5)
        self._popmean_spin.set_digits(3)
        self._popmean_spin.set_value(0.0)
        self._popmean_spin.connect("value-changed", self._on_role_changed)
        adv_box.pack_start(_row("1-Samp μ₀", self._popmean_spin, tooltip="Benchmark mean for 1-sample test"), False, False, 0)

        re_run_btn = Gtk.Button(label="Re-Run Active Test")
        re_run_btn.connect("clicked", lambda *_: self._run_selected_test(auto_switch_plot=False))
        adv_box.pack_start(re_run_btn, False, False, 2)
        self._adv_container.pack_start(_make_expander("Grouping, Factors & Alpha (α)", adv_box, expanded=False), False, False, 0)

        # Advanced 4: Appearance & Print Style
        st_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7)
        self._subtitle_entry = Gtk.Entry()
        self._subtitle_entry.set_placeholder_text("Optional subtitle")
        self._subtitle_entry.connect("changed", self._on_text_control_changed)
        st_box.pack_start(_row("Subtitle", self._subtitle_entry, tooltip="Secondary heading under title"), False, False, 0)

        self._theme_combo = _make_combo([(tid, tid.replace("_", " ").title()) for tid in THEMES], self._on_plot_control_changed)
        st_box.pack_start(_row("Theme", self._theme_combo, tooltip="Figure background color theme"), False, False, 0)

        self._palette_combo = _make_combo([(pid, pid.replace("_", " ").title()) for pid in PALETTES], self._on_plot_control_changed)
        st_box.pack_start(_row("Palette", self._palette_combo, tooltip="Diagram color scheme palette"), False, False, 0)

        self._font_spin = Gtk.SpinButton.new_with_range(8, 20, 1)
        self._font_spin.connect("value-changed", self._on_plot_control_changed)
        st_box.pack_start(_row("Font Size", self._font_spin, tooltip="Figure text font size"), False, False, 0)

        dim_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._w_spin = Gtk.SpinButton.new_with_range(3.5, 16.0, 0.5)
        self._w_spin.set_digits(1)
        self._w_spin.connect("value-changed", self._on_plot_control_changed)
        self._h_spin = Gtk.SpinButton.new_with_range(2.5, 12.0, 0.5)
        self._h_spin.set_digits(1)
        self._h_spin.connect("value-changed", self._on_plot_control_changed)
        dim_box.pack_start(self._w_spin, True, True, 0)
        dim_box.pack_start(Gtk.Label(label="×"), False, False, 0)
        dim_box.pack_start(self._h_spin, True, True, 0)
        st_box.pack_start(_row("Size (in)", dim_box, tooltip="Export figure width and height"), False, False, 0)

        flags_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self._grid_chk = Gtk.CheckButton(label="Grid")
        self._logx_chk = Gtk.CheckButton(label="Log X")
        self._logy_chk = Gtk.CheckButton(label="Log Y")
        for c in (self._grid_chk, self._logx_chk, self._logy_chk):
            c.connect("toggled", self._on_plot_control_changed)
            flags_row.pack_start(c, False, False, 0)
        st_box.pack_start(flags_row, False, False, 0)
        self._adv_container.pack_start(_make_expander("Graph Style, Log Scales & Print Size", st_box, expanded=False), False, False, 0)

        box.pack_start(self._adv_container, False, False, 0)

        # Populate Simple Mode choices initially
        self._populate_chart_and_test_combos()

        scroll.add(box)
        return scroll

    # ---- View 2: Spacious Data Table & Results ----------------------------

    def _build_data_results_view(self) -> Gtk.Widget:
        vpaned = Gtk.Paned(orientation=Gtk.Orientation.VERTICAL)
        vpaned.set_margin_top(12)
        vpaned.set_margin_bottom(10)
        vpaned.set_margin_start(14)
        vpaned.set_margin_end(14)

        # Top Card: Clean, Calm Data Table
        data_card = _make_card(spacing=8)
        d_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        d_title = Gtk.Label(label="Data Table", xalign=0)
        d_title.get_style_context().add_class("statlab-card-title")
        d_bar.pack_start(d_title, False, False, 4)

        b_paste = Gtk.Button(label="Paste Data")
        b_paste.set_tooltip_text("Paste data from Google Sheets, Excel, or CSV")
        b_paste.connect("clicked", lambda *_: self._on_paste_data_clicked())
        d_bar.pack_start(b_paste, False, False, 0)

        b_add_r = Gtk.Button(label="+ Row")
        b_add_r.connect("clicked", lambda *_: self._on_add_row())
        d_bar.pack_start(b_add_r, False, False, 0)

        self._del_row_btn = Gtk.Button(label="− Row")
        self._del_row_btn.set_tooltip_text("Delete highlighted or active row")
        self._del_row_btn.connect("clicked", lambda *_: self._on_del_row())
        d_bar.pack_start(self._del_row_btn, False, False, 0)

        b_add_c = Gtk.Button(label="+ Col")
        b_add_c.connect("clicked", lambda *_: self._on_add_col())
        d_bar.pack_start(b_add_c, False, False, 0)

        self._del_col_btn = Gtk.Button(label="− Col")
        self._del_col_btn.set_tooltip_text("Delete highlighted or active column")
        self._del_col_btn.connect("clicked", lambda *_: self._on_del_col())
        d_bar.pack_start(self._del_col_btn, False, False, 0)

        b_undo = Gtk.Button(label="Undo")
        b_undo.set_tooltip_text("Undo last table edit (Ctrl+Z)")
        b_undo.connect("clicked", lambda *_: self._on_sheet_undo())
        d_bar.pack_start(b_undo, False, False, 0)

        b_tr = Gtk.Button(label="⇄ Transpose")
        b_tr.set_tooltip_text("Flip rows into columns and columns into rows")
        b_tr.connect("clicked", lambda *_: self._on_transpose_table())
        d_bar.pack_start(b_tr, False, False, 0)

        # Consolidated "Lab Tools ▾" menu keeps the toolbar calm & clean
        tools_btn = Gtk.MenuButton(label="Lab Tools ▾")
        tools_btn.set_tooltip_text("Units & errors, average trials, linearize curve, transpose, redo")
        tools_menu = Gtk.Menu()
        for lbl, cb in (
            ("Edit Column Units & ± Errors…", self._open_column_meta_dialog),
            ("Average Repeated Trials (IB)…", self._open_replicate_dialog),
            ("Linearize Curved Data…", self._open_linearize_dialog),
            ("Transpose Table (Rows ↔ Columns)", self._on_transpose_table),
            ("Redo Last Edit  (Ctrl+Y)", self._on_sheet_redo),
        ):
            mi = Gtk.MenuItem(label=lbl)
            mi.connect("activate", lambda _w, fn=cb: fn())
            tools_menu.append(mi)
        tools_menu.show_all()
        tools_btn.set_popup(tools_menu)
        d_bar.pack_start(tools_btn, False, False, 0)

        sheet_out_chip = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=7)
        sheet_out_chip.get_style_context().add_class("statlab-switch-chip")
        sheet_out_lbl = Gtk.Label(label="Flag Outliers")
        sheet_out_lbl.get_style_context().add_class("statlab-muted")
        self._sheet_flag_out_switch = Gtk.Switch()
        self._sheet_flag_out_switch.get_style_context().add_class("statlab-mini-switch")
        self._sheet_flag_out_switch.set_valign(Gtk.Align.CENTER)
        self._sheet_flag_out_switch.set_active(self.plot_cfg.highlight_outliers)
        self._sheet_flag_out_switch.set_tooltip_text("Toggle outlier highlighting in the Data Table and graph")
        self._sheet_flag_out_switch.connect("notify::active", self._on_flag_outliers_switch)
        sheet_out_chip.pack_start(sheet_out_lbl, False, False, 0)
        sheet_out_chip.pack_start(self._sheet_flag_out_switch, False, False, 0)
        d_bar.pack_start(sheet_out_chip, False, False, 0)

        self._sheet_adv_btn = Gtk.ToggleButton(label="Formula & Layout")
        self._sheet_adv_btn.set_tooltip_text("Show/hide Excel formula bar and column layout helper")
        self._sheet_adv_btn.connect("toggled", self._on_sheet_tools_toggled)
        d_bar.pack_start(self._sheet_adv_btn, False, False, 0)

        self._data_info_lbl = Gtk.Label(label="", xalign=1)
        self._data_info_lbl.get_style_context().add_class("statlab-muted")
        d_bar.pack_end(self._data_info_lbl, True, True, 0)
        data_card.pack_start(d_bar, False, False, 0)

        # Optional Data Structure bar (tucked away until Formula & Layout is toggled ON)
        struct_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        struct_bar.set_no_show_all(True)
        self._struct_bar = struct_bar
        s_lbl = Gtk.Label(label="Data Structure:", xalign=0)
        s_lbl.get_style_context().add_class("statlab-section")
        struct_bar.pack_start(s_lbl, False, False, 4)

        self._layout_combo = Gtk.ComboBoxText()
        for lid, llbl, _ltip in DATA_LAYOUTS:
            self._layout_combo.append(lid, llbl)
        self._layout_combo.set_active_id("auto")
        struct_bar.pack_start(self._layout_combo, False, False, 0)

        apply_layout_btn = Gtk.Button(label="Apply")
        apply_layout_btn.connect("clicked", lambda *_: self._apply_chosen_layout())
        struct_bar.pack_start(apply_layout_btn, False, False, 0)

        hint_lbl = Gtk.Label(
            label="Tip: Click row numbers or A/B/C headers to select & delete • Formulas like =AVERAGE(A1:A5) work in any cell.",
            xalign=0,
        )
        hint_lbl.get_style_context().add_class("statlab-muted")
        struct_bar.pack_start(hint_lbl, True, True, 6)
        data_card.pack_start(struct_bar, False, False, 0)

        self._spreadsheet = ExcelSpreadsheetWidget(
            dataset=self.dataset,
            on_changed=self._on_spreadsheet_changed,
            notation_getter=lambda: self.plot_cfg.axis_notation,
            on_selection_changed=self._on_sheet_selection_changed,
            flag_outliers_getter=lambda: self.plot_cfg.highlight_outliers,
        )
        data_card.pack_start(self._spreadsheet, True, True, 0)

        # Bottom Card: Clean Numeric Statistical Tables
        res_card = _make_card(spacing=8)
        r_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._res_title_lbl = Gtk.Label(label="Numeric Results", xalign=0)
        self._res_title_lbl.get_style_context().add_class("statlab-card-title")
        r_bar.pack_start(self._res_title_lbl, True, True, 0)

        for lbl, fmt in (("Copy CSV", "csv"), ("Copy Markdown", "md"), ("Copy LaTeX", "latex")):
            b = Gtk.Button(label=lbl)
            b.connect("clicked", lambda _w, f=fmt: self._copy_results(f))
            r_bar.pack_end(b, False, False, 0)
        res_card.pack_start(r_bar, False, False, 0)

        res_sw = Gtk.ScrolledWindow()
        res_sw.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        res_sw.set_shadow_type(Gtk.ShadowType.NONE)
        self._results_container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        res_sw.add(self._results_container)
        res_card.pack_start(res_sw, True, True, 0)

        vpaned.pack1(data_card, resize=True, shrink=False)
        vpaned.pack2(res_card, resize=True, shrink=False)
        vpaned.set_position(340)
        return vpaned

    def _open_results_subtab(self) -> None:
        self._main_stack.set_visible_child_name("data")

    # ---- View 3: Calm Finalize & Styling Studio ---------------------------

    def _build_finalize_view(self) -> Gtk.Widget:
        paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)

        # Left: Live Final Preview Canvas + Minimal Top Action Bar
        stage = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        stage.set_margin_top(14)
        stage.set_margin_bottom(14)
        stage.set_margin_start(14)
        stage.set_margin_end(10)

        preview_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        preview_card.get_style_context().add_class("statlab-canvas-card")

        top_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        top_bar.get_style_context().add_class("statlab-graph-bar")
        prev_lbl = Gtk.Label(label="Final Graph Preview", xalign=0)
        prev_lbl.get_style_context().add_class("statlab-section")
        top_bar.pack_start(prev_lbl, False, False, 4)

        prev_hint = Gtk.Label(label="Changes update live — ready to copy or export", xalign=0)
        prev_hint.get_style_context().add_class("statlab-muted")
        top_bar.pack_start(prev_hint, True, True, 4)

        reset_all_btn = Gtk.Button(label="Reset Style")
        reset_all_btn.set_tooltip_text("Restore default colors, font, opacity, and sizing")
        reset_all_btn.connect("clicked", lambda *_: self._on_reset_style())
        top_bar.pack_end(reset_all_btn, False, False, 0)

        cite_btn = Gtk.Button(label="Cite StatLab…")
        cite_btn.set_tooltip_text("Generate APA, MLA, Chicago, IEEE, or BibTeX citations for your lab report")
        cite_btn.connect("clicked", lambda *_: self._open_cite_dialog())
        top_bar.pack_end(cite_btn, False, False, 0)
        preview_card.pack_start(top_bar, False, False, 0)

        self._fin_stage_stack = Gtk.Stack()
        self._fin_stage_stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self._fin_stage_stack.set_transition_duration(120)

        empty_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        empty_box.set_valign(Gtk.Align.CENTER)
        empty_box.set_halign(Gtk.Align.CENTER)
        e_lbl = Gtk.Label(label="Add data on the Graph or Data & Results tab to style and finalize your graph.")
        e_lbl.get_style_context().add_class("statlab-muted")
        empty_box.pack_start(e_lbl, False, False, 0)
        go_btn = Gtk.Button(label="Go to Graph Tab")
        go_btn.set_halign(Gtk.Align.CENTER)
        go_btn.connect("clicked", lambda *_: self._main_stack.set_visible_child_name("diagram"))
        empty_box.pack_start(go_btn, False, False, 0)
        self._fin_stage_stack.add_named(empty_box, "empty")

        self._fin_figure = Figure(figsize=(7.4, 5.2), dpi=110, layout="constrained")
        self._fin_canvas = FigureCanvas(self._fin_figure)
        self._fin_canvas.set_size_request(420, 320)
        self._fin_canvas.connect("size-allocate", self._on_fin_canvas_size_allocate)
        self._fin_stage_stack.add_named(self._fin_canvas, "canvas")

        preview_card.pack_start(self._fin_stage_stack, True, True, 0)
        stage.pack_start(preview_card, True, True, 0)

        # Right: Simple-First Finalize Sidebar + Advanced Styling Toggle
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_shadow_type(Gtk.ShadowType.NONE)
        scroll.set_size_request(356, -1)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.set_margin_top(14)
        box.set_margin_bottom(14)
        box.set_margin_start(6)
        box.set_margin_end(14)

        def _make_slider(lo: float, hi: float, step: float, digits: int, cb) -> Gtk.Scale:
            sc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, lo, hi, step)
            sc.set_digits(digits)
            sc.set_value_pos(Gtk.PositionType.RIGHT)
            sc.set_hexpand(True)
            sc.connect("value-changed", cb)
            return sc

        def _make_mini_switch(cb, tip: str = "") -> Gtk.Switch:
            sw = Gtk.Switch()
            sw.get_style_context().add_class("statlab-mini-switch")
            sw.set_valign(Gtk.Align.CENTER)
            if tip:
                sw.set_tooltip_text(tip)
            sw.connect("notify::active", cb)
            return sw

        def _switch_row(lbl_txt: str, sw: Gtk.Switch, tip: str = "") -> Gtk.Box:
            r = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            lb = Gtk.Label(label=lbl_txt, xalign=0)
            lb.get_style_context().add_class("statlab-muted")
            if tip:
                r.set_tooltip_text(tip)
            r.pack_start(lb, True, True, 0)
            r.pack_end(sw, False, False, 0)
            return r

        # ── CARD 1: Theme & Element Colors ─────────────────────────────────
        c1 = _make_card(spacing=8)
        c1_hdr_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        c1_hdr = Gtk.Label(label="1. Theme & Colors", xalign=0)
        c1_hdr.get_style_context().add_class("statlab-card-title")
        c1_hdr_row.pack_start(c1_hdr, True, True, 0)
        rst_col_btn = Gtk.Button(label="Reset Colors")
        rst_col_btn.set_relief(Gtk.ReliefStyle.NONE)
        rst_col_btn.set_tooltip_text("Clear custom color overrides and use the active palette")
        rst_col_btn.connect("clicked", lambda *_: self._on_reset_custom_colors())
        c1_hdr_row.pack_end(rst_col_btn, False, False, 0)
        c1.pack_start(c1_hdr_row, False, False, 0)

        self._fin_theme_combo = _make_combo([(tid, tid.replace("_", " ").title()) for tid in THEMES], self._on_fin_control_changed)
        c1.pack_start(_row("Theme", self._fin_theme_combo, 74, tooltip="Figure background and contrast preset"), False, False, 0)

        self._fin_palette_combo = _make_combo([(pid, pid.replace("_", " ").title()) for pid in PALETTES], self._on_fin_control_changed)
        c1.pack_start(_row("Palette", self._fin_palette_combo, 74, tooltip="Overall color scheme for points, lines, and groups"), False, False, 0)

        cgrid = Gtk.Grid()
        cgrid.set_row_spacing(6)
        cgrid.set_column_spacing(10)
        cgrid.set_column_homogeneous(True)
        self._fin_data_color = Gtk.ColorButton()
        self._fin_fit_color = Gtk.ColorButton()
        self._fin_err_color = Gtk.ColorButton()
        self._fin_ci_color = Gtk.ColorButton()
        for idx, (clbl, btn, field_name, tip) in enumerate((
            ("Data", self._fin_data_color, "data_color", "Color for points, bars, or boxes"),
            ("Best-Fit", self._fin_fit_color, "fit_color", "Color for best-fit trendline or KDE"),
            ("Errors", self._fin_err_color, "error_color", "Color for error bars"),
            ("95% CI", self._fin_ci_color, "ci_color", "Color for shaded 95% confidence band"),
        )):
            btn.set_tooltip_text(tip)
            btn.connect("color-set", self._on_fin_color_set, field_name)
            cell = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            lb = Gtk.Label(label=clbl, xalign=0)
            lb.get_style_context().add_class("statlab-muted")
            cell.pack_start(lb, True, True, 0)
            cell.pack_end(btn, False, False, 0)
            cgrid.attach(cell, idx % 2, idx // 2, 1, 1)
        c1.pack_start(cgrid, False, False, 2)
        box.pack_start(c1, False, False, 0)

        # ── CARD 2: Font & Text ────────────────────────────────────────────
        c2 = _make_card(spacing=8)
        c2_hdr = Gtk.Label(label="2. Font & Text", xalign=0)
        c2_hdr.get_style_context().add_class("statlab-card-title")
        c2.pack_start(c2_hdr, False, False, 0)

        self._fin_font_combo = _make_combo(FONT_FAMILIES, self._on_fin_control_changed)
        c2.pack_start(_row("Font", self._fin_font_combo, 74, tooltip="Typeface used for titles, axes, and labels"), False, False, 0)

        self._fin_fontsize_scale = _make_slider(8, 20, 1, 0, self._on_fin_slider_changed)
        c2.pack_start(_row("Text Size", self._fin_fontsize_scale, 74, tooltip="Base font size (pt)"), False, False, 0)

        self._fin_subtitle_entry = Gtk.Entry()
        self._fin_subtitle_entry.set_placeholder_text("Optional subtitle under title")
        self._fin_subtitle_entry.connect("changed", self._on_fin_subtitle_changed)
        c2.pack_start(_row("Subtitle", self._fin_subtitle_entry, 74, tooltip="Secondary heading below main title"), False, False, 0)

        self._fin_bold_sw = _make_mini_switch(self._on_fin_switch_changed, "Bold graph title")
        self._fin_grid_sw = _make_mini_switch(self._on_fin_switch_changed, "Show background gridlines")
        c2.pack_start(_switch_row("Bold Title", self._fin_bold_sw), False, False, 0)
        c2.pack_start(_switch_row("Gridlines", self._fin_grid_sw), False, False, 0)
        box.pack_start(c2, False, False, 0)

        # ── CARD 3: Opacity & Sizing ───────────────────────────────────────
        c3 = _make_card(spacing=7)
        c3_hdr = Gtk.Label(label="3. Opacity & Sizing", xalign=0)
        c3_hdr.get_style_context().add_class("statlab-card-title")
        c3.pack_start(c3_hdr, False, False, 0)

        self._fin_data_alpha = _make_slider(15, 100, 5, 0, self._on_fin_slider_changed)
        c3.pack_start(_row("Data %", self._fin_data_alpha, 74, tooltip="Opacity of data points, bars, or boxes (%)"), False, False, 0)

        self._fin_line_alpha = _make_slider(15, 100, 5, 0, self._on_fin_slider_changed)
        c3.pack_start(_row("Line %", self._fin_line_alpha, 74, tooltip="Opacity of trendlines and lines (%)"), False, False, 0)

        self._fin_ci_alpha = _make_slider(0, 60, 2, 0, self._on_fin_slider_changed)
        c3.pack_start(_row("CI Band %", self._fin_ci_alpha, 74, tooltip="Opacity of shaded 95% confidence band (%)"), False, False, 0)

        self._fin_msize = _make_slider(2.0, 12.0, 0.5, 1, self._on_fin_slider_changed)
        c3.pack_start(_row("Point Size", self._fin_msize, 74, tooltip="Marker size for scatter and group points"), False, False, 0)

        self._fin_lw = _make_slider(0.8, 4.5, 0.2, 1, self._on_fin_slider_changed)
        c3.pack_start(_row("Line Width", self._fin_lw, 74, tooltip="Thickness of best-fit and line curves"), False, False, 0)
        box.pack_start(c3, False, False, 0)

        # ── CLEAN SINGLE TOGGLE FOR ADVANCED STYLING (OFF by default) ──────
        adv_card = _make_card(spacing=4)
        adv_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        adv_lbls = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        at = Gtk.Label(label="Advanced Styling", xalign=0)
        at.get_style_context().add_class("statlab-section")
        asub = Gtk.Label(label="Marker shapes, dash styles, frame, background & print size", xalign=0)
        asub.get_style_context().add_class("statlab-muted")
        asub.set_line_wrap(True)
        adv_lbls.pack_start(at, False, False, 0)
        adv_lbls.pack_start(asub, False, False, 0)
        self._fin_adv_switch = _make_mini_switch(self._on_fin_adv_toggled, "Reveal detailed visual & print controls")
        adv_row.pack_start(adv_lbls, True, True, 0)
        adv_row.pack_end(self._fin_adv_switch, False, False, 0)
        adv_card.pack_start(adv_row, False, False, 0)
        box.pack_start(adv_card, False, False, 0)

        # ── ADVANCED STYLING ACCORDIONS (Hidden until toggled ON) ──────────
        self._fin_adv_container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self._fin_adv_container.set_no_show_all(True)

        # Adv 1: Point, Line & Error Bar Details
        a1 = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7)
        self._fin_marker_combo = _make_combo(MARKER_STYLES, self._on_fin_control_changed)
        a1.pack_start(_row("Point Shape", self._fin_marker_combo, 86), False, False, 0)
        self._fin_ls_combo = _make_combo(FIT_LINESTYLES, self._on_fin_control_changed)
        a1.pack_start(_row("Fit Style", self._fin_ls_combo, 86), False, False, 0)
        self._fin_cap_scale = _make_slider(0.0, 10.0, 0.5, 1, self._on_fin_slider_changed)
        a1.pack_start(_row("Error Caps", self._fin_cap_scale, 86), False, False, 0)
        self._fin_err_lw_scale = _make_slider(0.5, 3.0, 0.1, 1, self._on_fin_slider_changed)
        a1.pack_start(_row("Error Width", self._fin_err_lw_scale, 86), False, False, 0)
        self._fin_out_color = Gtk.ColorButton()
        self._fin_out_color.connect("color-set", self._on_fin_color_set, "outlier_color")
        a1.pack_start(_row("Outlier Ring", self._fin_out_color, 86), False, False, 0)
        self._fin_adv_container.pack_start(_make_expander("Point, Line & Error Bar Details", a1), False, False, 0)

        # Adv 2: Frame, Grid & Background
        a2 = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7)
        self._fin_box_sw = _make_mini_switch(self._on_fin_switch_changed, "Draw top and right border lines")
        a2.pack_start(_switch_row("Full Box Frame", self._fin_box_sw), False, False, 0)
        self._fin_grid_style_combo = _make_combo(GRID_STYLES, self._on_fin_control_changed)
        a2.pack_start(_row("Grid Style", self._fin_grid_style_combo, 86), False, False, 0)
        self._fin_grid_alpha = _make_slider(10, 100, 5, 0, self._on_fin_slider_changed)
        a2.pack_start(_row("Grid Opacity", self._fin_grid_alpha, 86), False, False, 0)
        self._fin_logx_sw = _make_mini_switch(self._on_fin_switch_changed, "Logarithmic X axis")
        self._fin_logy_sw = _make_mini_switch(self._on_fin_switch_changed, "Logarithmic Y axis")
        a2.pack_start(_switch_row("Log X Scale", self._fin_logx_sw), False, False, 0)
        a2.pack_start(_switch_row("Log Y Scale", self._fin_logy_sw), False, False, 0)
        bg_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._fin_bg_color = Gtk.ColorButton()
        self._fin_bg_color.connect("color-set", self._on_fin_color_set, "bg_color")
        bg_auto_btn = Gtk.Button(label="Theme Default")
        bg_auto_btn.connect("clicked", lambda *_: self._on_clear_bg_color())
        bg_row.pack_start(self._fin_bg_color, True, True, 0)
        bg_row.pack_end(bg_auto_btn, False, False, 0)
        a2.pack_start(_row("Background", bg_row, 86), False, False, 0)
        self._fin_adv_container.pack_start(_make_expander("Frame, Grid & Background", a2), False, False, 0)

        # Adv 3: Export Size & Print Quality
        a3 = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7)
        sz_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._fin_w_spin = Gtk.SpinButton.new_with_range(3.5, 16.0, 0.5)
        self._fin_w_spin.set_digits(1)
        self._fin_w_spin.connect("value-changed", self._on_fin_control_changed)
        self._fin_h_spin = Gtk.SpinButton.new_with_range(2.5, 12.0, 0.5)
        self._fin_h_spin.set_digits(1)
        self._fin_h_spin.connect("value-changed", self._on_fin_control_changed)
        sz_row.pack_start(self._fin_w_spin, True, True, 0)
        sz_row.pack_start(Gtk.Label(label="×"), False, False, 0)
        sz_row.pack_start(self._fin_h_spin, True, True, 0)
        a3.pack_start(_row("Size (in)", sz_row, 86), False, False, 0)

        self._fin_dpi_combo = _make_combo((("150", "150 DPI (Slides)"), ("300", "300 DPI (Papers / IB)"), ("600", "600 DPI (Journal)")), self._on_fin_control_changed)
        a3.pack_start(_row("Export DPI", self._fin_dpi_combo, 86), False, False, 0)
        self._fin_trans_sw = _make_mini_switch(self._on_fin_switch_changed, "Export with transparent background")
        a3.pack_start(_switch_row("Transparent Export", self._fin_trans_sw), False, False, 0)
        self._fin_adv_container.pack_start(_make_expander("Export Size & Print Quality", a3), False, False, 0)

        box.pack_start(self._fin_adv_container, False, False, 0)
        scroll.add(box)

        paned.pack1(stage, resize=True, shrink=False)
        paned.pack2(scroll, resize=False, shrink=False)
        return paned

    def _sync_finalize_from_cfg(self) -> None:
        if not self._ui_ready:
            return
        c = self.plot_cfg
        colors = PALETTES.get(c.palette, PALETTES["okabe_ito"])
        th = THEMES.get(c.theme, THEMES["publication_white"])
        self._fin_theme_combo.set_active_id(c.theme)
        self._fin_palette_combo.set_active_id(c.palette)
        self._fin_data_color.set_rgba(_hex_to_rgba(c.data_color or colors[0]))
        self._fin_fit_color.set_rgba(_hex_to_rgba(c.fit_color or colors[1]))
        self._fin_err_color.set_rgba(_hex_to_rgba(c.error_color or c.data_color or colors[0]))
        self._fin_ci_color.set_rgba(_hex_to_rgba(c.ci_color or c.fit_color or colors[1]))
        self._fin_out_color.set_rgba(_hex_to_rgba(c.outlier_color or "#EF4444"))
        self._fin_bg_color.set_rgba(_hex_to_rgba(c.bg_color or th["fig_bg"]))
        self._fin_font_combo.set_active_id(c.font_family)
        self._fin_fontsize_scale.set_value(c.font_size)
        if self._fin_subtitle_entry.get_text() != c.subtitle:
            self._fin_subtitle_entry.set_text(c.subtitle)
        self._fin_bold_sw.set_active(c.bold_title)
        self._fin_grid_sw.set_active(c.show_grid)
        self._fin_data_alpha.set_value(round(c.data_alpha * 100))
        self._fin_line_alpha.set_value(round(c.line_alpha * 100))
        self._fin_ci_alpha.set_value(round(c.ci_alpha * 100))
        self._fin_msize.set_value(c.marker_size)
        self._fin_lw.set_value(c.line_width)
        self._fin_marker_combo.set_active_id(c.marker_style)
        self._fin_ls_combo.set_active_id(c.fit_linestyle)
        self._fin_cap_scale.set_value(c.error_capsize)
        self._fin_err_lw_scale.set_value(c.error_linewidth)
        self._fin_box_sw.set_active(c.show_box_frame)
        self._fin_grid_style_combo.set_active_id(c.grid_style)
        self._fin_grid_alpha.set_value(round(c.grid_alpha * 100))
        self._fin_logx_sw.set_active(c.log_x)
        self._fin_logy_sw.set_active(c.log_y)
        self._fin_w_spin.set_value(c.fig_width)
        self._fin_h_spin.set_value(c.fig_height)
        self._fin_dpi_combo.set_active_id(str(c.export_dpi))
        self._fin_trans_sw.set_active(c.export_transparent)

    def _apply_finalize_to_cfg(self) -> None:
        c = self.plot_cfg
        c.theme = self._fin_theme_combo.get_active_id() or "publication_white"
        c.palette = self._fin_palette_combo.get_active_id() or "okabe_ito"
        c.font_family = self._fin_font_combo.get_active_id() or "sans"
        c.font_size = int(round(self._fin_fontsize_scale.get_value()))
        c.subtitle = self._fin_subtitle_entry.get_text()
        c.bold_title = self._fin_bold_sw.get_active()
        c.show_grid = self._fin_grid_sw.get_active()
        c.data_alpha = self._fin_data_alpha.get_value() / 100.0
        c.line_alpha = self._fin_line_alpha.get_value() / 100.0
        c.ci_alpha = self._fin_ci_alpha.get_value() / 100.0
        c.marker_size = float(self._fin_msize.get_value())
        c.line_width = float(self._fin_lw.get_value())
        c.marker_style = self._fin_marker_combo.get_active_id() or "o"
        c.fit_linestyle = self._fin_ls_combo.get_active_id() or "-"
        c.error_capsize = float(self._fin_cap_scale.get_value())
        c.error_linewidth = float(self._fin_err_lw_scale.get_value())
        c.show_box_frame = self._fin_box_sw.get_active()
        c.grid_style = self._fin_grid_style_combo.get_active_id() or "--"
        c.grid_alpha = self._fin_grid_alpha.get_value() / 100.0
        c.log_x = self._fin_logx_sw.get_active()
        c.log_y = self._fin_logy_sw.get_active()
        c.fig_width = float(self._fin_w_spin.get_value())
        c.fig_height = float(self._fin_h_spin.get_value())
        c.export_dpi = int(self._fin_dpi_combo.get_active_id() or "300")
        c.export_transparent = self._fin_trans_sw.get_active()

    def _on_fin_adv_toggled(self, sw: Gtk.Switch, _pspec) -> None:
        if self._syncing:
            return
        self._fin_advanced_mode = sw.get_active()
        if self._fin_advanced_mode:
            self._fin_adv_container.show_all()
        else:
            self._fin_adv_container.hide()

    def _on_fin_color_set(self, btn: Gtk.ColorButton, field_name: str) -> None:
        if self._syncing:
            return
        setattr(self.plot_cfg, field_name, _rgba_to_hex(btn.get_rgba()))
        self._schedule_redraw(delay_ms=25)

    def _on_fin_control_changed(self, *_args) -> None:
        if self._syncing:
            return
        self._apply_finalize_to_cfg()
        self._syncing = True
        self._sync_inspector_from_cfg()
        self._syncing = False
        self._schedule_redraw(delay_ms=25)

    def _on_fin_slider_changed(self, *_args) -> None:
        if self._syncing:
            return
        self._apply_finalize_to_cfg()
        self._syncing = True
        self._font_spin.set_value(self.plot_cfg.font_size)
        self._syncing = False
        self._schedule_redraw(delay_ms=45)

    def _on_fin_switch_changed(self, *_args) -> None:
        if self._syncing:
            return
        self._apply_finalize_to_cfg()
        self._syncing = True
        self._sync_inspector_from_cfg()
        self._syncing = False
        self._schedule_redraw(delay_ms=25)

    def _on_fin_subtitle_changed(self, *_args) -> None:
        if self._syncing:
            return
        self.plot_cfg.subtitle = self._fin_subtitle_entry.get_text()
        self._syncing = True
        self._subtitle_entry.set_text(self.plot_cfg.subtitle)
        self._syncing = False
        self._schedule_redraw(delay_ms=180)

    def _on_reset_custom_colors(self) -> None:
        c = self.plot_cfg
        c.data_color = ""
        c.fit_color = ""
        c.error_color = ""
        c.ci_color = ""
        c.outlier_color = "#EF4444"
        self._syncing = True
        self._sync_finalize_from_cfg()
        self._syncing = False
        self._schedule_redraw(delay_ms=20)
        self._set_status("Reset element colors to active palette")

    def _on_clear_bg_color(self) -> None:
        self.plot_cfg.bg_color = ""
        self._syncing = True
        self._sync_finalize_from_cfg()
        self._syncing = False
        self._schedule_redraw(delay_ms=20)

    def _on_reset_style(self) -> None:
        self.plot_cfg.reset_style()
        self._syncing = True
        self._sync_inspector_from_cfg()
        self._syncing = False
        self._schedule_redraw(delay_ms=20)
        self._set_status("Restored default graph style")

    def _on_fin_canvas_size_allocate(self, _widget, alloc: Gdk.Rectangle) -> None:
        size = (alloc.width, alloc.height)
        if alloc.width < 80 or alloc.height < 80:
            return
        if abs(size[0] - self._last_fin_alloc[0]) >= 3 or abs(size[1] - self._last_fin_alloc[1]) >= 3:
            self._last_fin_alloc = size
            if self._main_stack.get_visible_child_name() == "finalize":
                self._schedule_redraw(delay_ms=60)

    # ---- Sync UI <-> Model ------------------------------------------------

    def _refresh_all_from_dataset(self, *, run_default_test: bool = False) -> None:
        self._syncing = True
        try:
            self._populate_column_combos()
            self._rebuild_data_grid()
            self._sync_inspector_from_cfg()
            self._test_combo.set_active_id(self.current_test_id)
        finally:
            self._syncing = False

        if run_default_test:
            self._run_selected_test(auto_switch_plot=False)
        else:
            self._redraw_plot()

    def _populate_column_combos(self) -> None:
        names = self.dataset.col_names()
        num_cols = self.dataset.numeric_columns()
        cat_cols = self.dataset.categorical_columns()

        def _fill(combo: Gtk.ComboBoxText, items: list[str], allow_none: bool, preferred: str | None) -> None:
            prev = combo.get_active_id()
            combo.remove_all()
            if allow_none:
                combo.append("", "(None)")
            for n in items:
                combo.append(n, pretty_var_name(n))
            target = preferred if preferred in items else (prev if prev in items else (items[0] if (items and not allow_none) else ""))
            combo.set_active_id(target)

        role_x = self.dataset.columns_with_role("x")
        role_y = self.dataset.columns_with_role("y")
        role_grp = [c for c in self.dataset.columns_with_role("group") if not self.dataset.is_numeric_column(c)]
        role_dx = self.dataset.columns_with_role("x_err")
        role_dy = self.dataset.columns_with_role("y_err")

        pref_x = role_x[0] if role_x else (num_cols[0] if num_cols else (names[0] if names else ""))
        pref_y = role_y[0] if role_y else (num_cols[1] if len(num_cols) >= 2 else (num_cols[0] if num_cols else ""))
        pref_grp = role_grp[0] if role_grp else (cat_cols[0] if self.dataset.detect_format() == "long" and cat_cols else "")
        pref_dx = role_dx[0] if role_dx else (self.plot_cfg.x_err_col if self.plot_cfg.x_err_col in names else "")
        pref_dy = role_dy[0] if role_dy else (self.plot_cfg.y_err_col if self.plot_cfg.y_err_col in names else "")

        _fill(self._x_col_combo, names, False, pref_x)
        _fill(self._y_col_combo, names, False, pref_y)
        _fill(self._grp_col_combo, names, True, pref_grp)
        _fill(self._fb_col_combo, names, True, cat_cols[1] if len(cat_cols) >= 2 else "")
        _fill(self._x_err_col_combo, names, True, pref_dx)
        _fill(self._y_err_col_combo, names, True, pref_dy)
        if role_dx:
            self.plot_cfg.x_err_col = role_dx[0]
            self.plot_cfg.x_err_source = "column"
            self._x_err_combo.set_active_id("column")
        if role_dy:
            self.plot_cfg.y_err_col = role_dy[0]
            self.plot_cfg.y_err_source = "column"
            self._y_err_combo.set_active_id("column")
        self._refresh_variable_tooltips()

    def _refresh_variable_tooltips(self) -> None:
        """Update concise 3–5 word hover blurbs on all variable dropdowns."""
        for combo, role in (
            (self._x_col_combo, "x"),
            (self._y_col_combo, "y"),
            (self._x_err_col_combo, "x_err"),
            (self._y_err_col_combo, "y_err"),
            (self._grp_col_combo, "group"),
            (self._fb_col_combo, "factor_b"),
        ):
            active = combo.get_active_id() or ""
            combo.set_tooltip_text(describe_variable(active, role))

    def _populate_chart_and_test_combos(self) -> None:
        was_sync = self._syncing
        self._syncing = True
        try:
            cur_chart = self.plot_cfg.chart_type or "scatter"
            self._chart_combo.remove_all()
            charts = CHART_TYPES if self._advanced_mode else SIMPLE_CHARTS
            seen_c = set()
            for cid, cname in charts:
                self._chart_combo.append(cid, cname)
                seen_c.add(cid)
            if cur_chart not in seen_c:
                for cid, cname in CHART_TYPES:
                    if cid == cur_chart:
                        self._chart_combo.append(cid, f"{cname} (Advanced)")
                        break
            self._chart_combo.set_active_id(cur_chart)

            cur_test = self.current_test_id or "descriptives"
            self._test_combo.remove_all()
            seen_t = set()
            if self._advanced_mode:
                for spec in TEST_CATALOG:
                    self._test_combo.append(spec.test_id, spec.name)
                    seen_t.add(spec.test_id)
            else:
                for tid, tlbl in SIMPLE_TESTS:
                    self._test_combo.append(tid, tlbl)
                    seen_t.add(tid)
                if cur_test not in seen_t:
                    for spec in TEST_CATALOG:
                        if spec.test_id == cur_test:
                            self._test_combo.append(spec.test_id, f"{spec.name} (Advanced)")
                            break
            self._test_combo.set_active_id(cur_test)
        finally:
            self._syncing = was_sync

    def _set_advanced_mode(self, enabled: bool) -> None:
        self._advanced_mode = bool(enabled)
        if self._adv_switch.get_active() != self._advanced_mode:
            self._syncing = True
            self._adv_switch.set_active(self._advanced_mode)
            self._syncing = False
        if self._advanced_mode:
            self._adv_container.show_all()
            self._update_lin_power_visibility()
        else:
            self._adv_container.hide()
        self._populate_chart_and_test_combos()

    def _on_advanced_mode_toggled(self, sw: Gtk.Switch, _pspec) -> None:
        if self._syncing:
            return
        self._set_advanced_mode(sw.get_active())
        self._set_status(
            "Advanced options unlocked (all 26 tests, custom transforms, print styles)"
            if self._advanced_mode
            else "Simple mode active — essentials only"
        )

    def _on_sheet_tools_toggled(self, btn: Gtk.ToggleButton) -> None:
        if self._syncing:
            return
        show = btn.get_active()
        if show:
            self._struct_bar.show_all()
            self._spreadsheet._fbar.show_all()
            self._spreadsheet._update_formula_bar()
        else:
            self._struct_bar.hide()
            self._spreadsheet._fbar.hide()

    def _sync_err_col_visibility(self) -> None:
        if (self._x_err_combo.get_active_id() or "none") == "column":
            self._x_err_col_row.show_all()
        else:
            self._x_err_col_row.hide()
        if (self._y_err_combo.get_active_id() or "none") == "column":
            self._y_err_col_row.show_all()
        else:
            self._y_err_col_row.hide()

    def _on_err_col_changed(self, *_args) -> None:
        if self._syncing:
            return
        self._refresh_variable_tooltips()
        self._schedule_redraw()

    def _on_x_err_changed(self, *_args) -> None:
        if self._syncing:
            return
        src = self._x_err_combo.get_active_id() or "none"
        self.plot_cfg.x_err_source = src
        if src != "none":
            self.plot_cfg.show_error_bars = True
            self.plot_cfg.show_x_error_bars = True
        self._sync_err_col_visibility()
        self._schedule_redraw()

    def _on_y_err_changed(self, *_args) -> None:
        if self._syncing:
            return
        src = self._y_err_combo.get_active_id() or "none"
        self.plot_cfg.y_err_source = src
        if src != "none":
            self.plot_cfg.show_error_bars = True
            self.plot_cfg.show_y_error_bars = True
        self._sync_err_col_visibility()
        self._schedule_redraw()

    def _sync_inspector_from_cfg(self) -> None:
        if not self._ui_ready:
            return
        c = self.plot_cfg
        self._populate_chart_and_test_combos()
        self._chart_combo.set_active_id(c.chart_type)
        self._title_entry.set_text(c.title)
        self._subtitle_entry.set_text(c.subtitle)
        self._ib_notation_chk.set_active(c.axis_notation == "ib")
        self._x_label_entry.set_text(c.x_label)
        self._x_unit_entry.set_text(c.x_unit)
        self._x_unc_entry.set_text(c.x_uncertainty)
        self._x_unc_mode.set_active_id(c.x_uncertainty_mode)
        self._y_label_entry.set_text(c.y_label)
        self._y_unit_entry.set_text(c.y_unit)
        self._y_unc_entry.set_text(c.y_uncertainty)
        self._y_unc_mode.set_active_id(c.y_uncertainty_mode)
        self._x_err_combo.set_active_id(c.x_err_source)
        self._y_err_combo.set_active_id(c.y_err_source)
        self._sync_err_col_visibility()
        self._fit_combo.set_active_id(c.fit_type)
        self._ib_grad_chk.set_active(c.show_ib_gradients)
        self._ci_band_chk.set_active(c.show_ci_band)
        self._resid_chk.set_active(c.show_residuals)
        self._eq_box_chk.set_active(c.show_equation_box)
        self._lin_x_combo.set_active_id(c.linearize_x)
        self._lin_y_combo.set_active_id(c.linearize_y)
        self._lin_preset_combo.set_active_id(match_preset_id(c.linearize_x, c.linearize_y))
        self._lin_x_pow_spin.set_value(c.linearize_x_power)
        self._lin_y_pow_spin.set_value(c.linearize_y_power)
        self._unc_prop_combo.set_active_id(c.unc_prop_method)
        self._update_lin_power_visibility()
        self._jitter_chk.set_active(c.show_jitter)
        self._sheet_flag_out_switch.set_active(c.highlight_outliers)
        if c.sig_overlay != "none":
            self._last_sig_overlay = c.sig_overlay
        self._sig_combo.set_active_id(c.sig_overlay)
        self._theme_combo.set_active_id(c.theme)
        self._palette_combo.set_active_id(c.palette)
        self._font_spin.set_value(c.font_size)
        self._w_spin.set_value(c.fig_width)
        self._h_spin.set_value(c.fig_height)
        self._grid_chk.set_active(c.show_grid)
        self._logx_chk.set_active(c.log_x)
        self._logy_chk.set_active(c.log_y)
        self._sync_finalize_from_cfg()

    def _read_cfg_from_inspector(self) -> None:
        if not self._ui_ready:
            return
        c = self.plot_cfg
        c.chart_type = self._chart_combo.get_active_id() or "scatter"
        c.title = self._title_entry.get_text()
        c.subtitle = self._subtitle_entry.get_text()
        c.axis_notation = "ib" if self._ib_notation_chk.get_active() else "parens"
        c.x_label = self._x_label_entry.get_text()
        c.x_unit = self._x_unit_entry.get_text()
        c.x_uncertainty = self._x_unc_entry.get_text()
        c.x_uncertainty_mode = self._x_unc_mode.get_active_id() or "fixed"
        c.y_label = self._y_label_entry.get_text()
        c.y_unit = self._y_unit_entry.get_text()
        c.y_uncertainty = self._y_unc_entry.get_text()
        c.y_uncertainty_mode = self._y_unc_mode.get_active_id() or "fixed"
        c.x_err_col = self._x_err_col_combo.get_active_id() or ""
        c.y_err_col = self._y_err_col_combo.get_active_id() or ""
        c.x_err_source = self._x_err_combo.get_active_id() or "none"
        c.y_err_source = self._y_err_combo.get_active_id() or "sd"
        c.fit_type = self._fit_combo.get_active_id() or "none"
        c.show_ib_gradients = self._ib_grad_chk.get_active()
        c.show_ci_band = self._ci_band_chk.get_active()
        c.show_residuals = self._resid_chk.get_active()
        c.show_equation_box = self._eq_box_chk.get_active()
        c.linearize_x = self._lin_x_combo.get_active_id() or "none"
        c.linearize_y = self._lin_y_combo.get_active_id() or "none"
        c.linearize_x_power = float(self._lin_x_pow_spin.get_value())
        c.linearize_y_power = float(self._lin_y_pow_spin.get_value())
        c.unc_prop_method = self._unc_prop_combo.get_active_id() or "calculus"
        c.show_jitter = self._jitter_chk.get_active()
        c.highlight_outliers = self._sheet_flag_out_switch.get_active()
        c.sig_overlay = self._sig_combo.get_active_id() or "none"
        c.theme = self._theme_combo.get_active_id() or "publication_white"
        c.palette = self._palette_combo.get_active_id() or "okabe_ito"
        c.font_size = int(round(self._font_spin.get_value()))
        c.fig_width = float(self._w_spin.get_value())
        c.fig_height = float(self._h_spin.get_value())
        c.show_grid = self._grid_chk.get_active()
        c.log_x = self._logx_chk.get_active()
        c.log_y = self._logy_chk.get_active()

    def _invalidate_data_cache(self) -> None:
        self._resolved_cache = None

    def _resolved_dataset(self) -> Dataset:
        if self._resolved_cache is None:
            self._resolved_cache = resolve_dataset_formulas(self.dataset)
        return self._resolved_cache

    def _update_data_info_label(self) -> None:
        resolved = self._resolved_dataset()
        fmt = resolved.detect_format().title()
        base = f"{len(self.dataset.rows)} rows × {len(self.dataset.columns)} cols  •  {fmt}"
        if self.plot_cfg.highlight_outliers:
            outliers = resolved.outlier_cells()
            base += f"  •  {len(outliers)} flagged outliers"
        self._data_info_lbl.set_label(base)

    def _rebuild_data_grid(self) -> None:
        self._invalidate_data_cache()
        self.dataset.ensure_rectangular()
        self._spreadsheet.rebuild(self.dataset)
        self._last_col_sig = tuple((c.name, c.role) for c in self.dataset.columns)
        self._update_data_info_label()

    def _on_spreadsheet_changed(self) -> None:
        self._invalidate_data_cache()
        col_sig = tuple((c.name, c.role) for c in self.dataset.columns)
        if col_sig != self._last_col_sig:
            self._last_col_sig = col_sig
            self._syncing = True
            try:
                self._populate_column_combos()
            finally:
                self._syncing = False
        if self._sheet_timer_id is not None:
            GLib.source_remove(self._sheet_timer_id)
        self._sheet_timer_id = GLib.timeout_add(140, self._flush_spreadsheet_update)

    def _flush_spreadsheet_update(self) -> bool:
        self._sheet_timer_id = None
        resolved = self._resolved_dataset()
        self._spreadsheet.refresh_outliers(resolved)
        self._update_data_info_label()
        if self.dataset.has_data():
            self._run_selected_test(auto_switch_plot=False)
        else:
            self._redraw_plot()
        return False

    def _on_main_view_switched(self, stack: Gtk.Stack, _pspec) -> None:
        if self._syncing:
            return
        cur = stack.get_visible_child_name()
        if cur == "finalize":
            self._syncing = True
            self._sync_finalize_from_cfg()
            self._syncing = False
        if cur in ("diagram", "finalize") and cur in self._dirty_views:
            self._schedule_redraw(delay_ms=10)

    def _set_flag_outliers(self, enabled: bool) -> None:
        self.plot_cfg.highlight_outliers = bool(enabled)
        self._syncing = True
        self._sheet_flag_out_switch.set_active(self.plot_cfg.highlight_outliers)
        self._syncing = False
        self._spreadsheet.refresh_outliers(self._resolved_dataset())
        self._update_data_info_label()
        self._schedule_redraw(delay_ms=25)
        self._set_status("Outlier flagging enabled" if self.plot_cfg.highlight_outliers else "Outlier flagging turned off")

    def _on_flag_outliers_switch(self, sw: Gtk.Switch, _pspec) -> None:
        if self._syncing:
            return
        self._set_flag_outliers(sw.get_active())

    def _get_graph_element_specs(self) -> list[tuple[str, str, str, bool]]:
        """Return context-aware (key, label, tooltip, is_on) slider toggles for the active graph."""
        c = self.plot_cfg
        ct = c.chart_type
        out_spec = ("highlight_outliers", "Flag Outliers", "Highlight statistical outliers (1.5×IQR) on graph & table", c.highlight_outliers)
        leg_spec = ("show_legend", "Legend", "Show legend", c.show_legend)
        grid_spec = ("show_grid", "Gridlines", "Show background gridlines", c.show_grid)

        if ct in ("scatter", "line"):
            items: list[tuple[str, str, str, bool]] = []
            if ct == "scatter":
                items.extend([
                    ("show_fit_line", "Best-Fit Line", "Show straight or curved trendline", c.show_fit_line and c.fit_type != "none"),
                    ("show_equation_box", "Equation Placard", "Show equation, R², and slope box on graph", c.show_equation_box),
                    ("show_ci_band", "95% CI Band", "Show shaded 95% confidence band around linear fit", c.show_ci_band),
                    ("show_ib_gradients", "IB Worst-Fit Lines", "Show steepest & shallowest lines through error bars", c.show_ib_gradients),
                ])
            items.extend([
                ("show_x_error_bars", "Horizontal Error Bars (X)", "Show horizontal (X) error bars", c.show_error_bars and c.show_x_error_bars and c.x_err_source != "none"),
                ("show_y_error_bars", "Vertical Error Bars (Y)", "Show vertical (Y) error bars", c.show_error_bars and c.show_y_error_bars and c.y_err_source != "none"),
                ("show_mean", "Mean Points", "Show averaged mean points for repeated trials", c.show_mean),
                ("show_jitter", "Individual Trials", "Show individual trial dots behind mean points", c.show_jitter),
            ])
            if ct == "scatter":
                items.append(("show_residuals", "Residuals Subplot", "Show fit residuals plot underneath graph", c.show_residuals))
            return items + [out_spec, leg_spec, grid_spec]

        if ct in ("box", "violin", "bar"):
            mid = (
                ("show_mean", "Mean Marker", "Show group mean diamond marker", c.show_mean)
                if ct in ("box", "violin")
                else ("show_y_error_bars", "Error Bars", "Show vertical error bars on each bar", c.show_error_bars and c.show_y_error_bars and c.y_err_source != "none")
            )
            return [
                ("show_jitter", "Individual Data Points", "Overlay raw data points on each group", c.show_jitter),
                mid,
                ("sig_markers", "Significance Markers", "Show significance brackets or a/b compact letters", c.sig_overlay != "none"),
                out_spec,
                grid_spec,
            ]

        spec_map = {
            "histogram": [("show_kde", "Density Curve (KDE)", "Show smooth density curve over histogram bars", c.show_kde), ("show_mean", "Mean Line", "Show vertical dashed line at the mean", c.show_mean), out_spec, leg_spec, grid_spec],
            "qq": [("show_fit_line", "Normal Reference Line", "Show theoretical normal diagonal line", c.show_fit_line), out_spec, leg_spec, grid_spec],
            "tukey_ci": [("show_fit_line", "Zero Reference Line", "Show vertical dashed line at zero difference", c.show_fit_line), out_spec, grid_spec],
            "heatmap": [("show_equation_box", "Cell Values (r)", "Show correlation numbers inside each tile", c.show_equation_box), ("sig_markers", "Significance Stars (*)", "Show *, **, *** stars for significant pairs", c.sig_overlay != "none"), out_spec],
            "pca_biplot": [("show_fit_line", "Variable Loading Arrows", "Show variable direction arrows on biplot", c.show_fit_line), out_spec, grid_spec],
            "bar_contingency": [leg_spec, grid_spec],
            "power_curve": [("show_fit_line", "Target & Required n Guides", "Show target power and required n guide lines", c.show_fit_line), leg_spec, grid_spec],
        }
        return spec_map.get(ct, [out_spec, grid_spec])

    def _populate_graph_elements_popover(self) -> None:
        self._read_cfg_from_inspector()
        for ch in list(self._graph_opts_box.get_children()):
            self._graph_opts_box.remove(ch)

        chart_lbl = dict(CHART_TYPES).get(self.plot_cfg.chart_type, self.plot_cfg.chart_type)
        hdr = Gtk.Label(label=f"Show on {chart_lbl}", xalign=0)
        hdr.get_style_context().add_class("statlab-card-title")
        self._graph_opts_box.pack_start(hdr, False, False, 0)
        self._graph_opts_box.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 2)

        for key, lbl, tip, active in self._get_graph_element_specs():
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
            row.set_tooltip_text(tip)
            tl = Gtk.Label(label=lbl, xalign=0)
            sw = Gtk.Switch()
            sw.get_style_context().add_class("statlab-mini-switch")
            sw.set_valign(Gtk.Align.CENTER)
            sw.set_active(bool(active))
            sw.connect("notify::active", self._on_graph_element_toggled, key)
            row.pack_start(tl, True, True, 0)
            row.pack_end(sw, False, False, 0)
            self._graph_opts_box.pack_start(row, False, False, 1)

        self._graph_opts_box.show_all()

    def _on_graph_element_toggled(self, sw: Gtk.Switch, _pspec, key: str) -> None:
        if self._syncing:
            return
        val = sw.get_active()
        c = self.plot_cfg
        if key == "highlight_outliers":
            self._set_flag_outliers(val)
            return
        if key == "show_fit_line":
            c.show_fit_line = val
            if val and c.chart_type == "scatter" and c.fit_type == "none":
                c.fit_type = "linear"
        elif key == "show_x_error_bars":
            c.show_x_error_bars = val
            if val:
                c.show_error_bars = True
                if c.x_err_source == "none":
                    if c.x_err_col:
                        c.x_err_source = "column"
                    else:
                        c.x_err_source = "meta"
                        if not c.x_uncertainty.strip():
                            self._set_status("Horizontal error bars ON — enter ± Err on X Axis or select a Δx column")
        elif key == "show_y_error_bars":
            c.show_y_error_bars = val
            if val:
                c.show_error_bars = True
                if c.y_err_source == "none":
                    if c.y_err_col:
                        c.y_err_source = "column"
                    elif c.y_uncertainty.strip():
                        c.y_err_source = "meta"
                    else:
                        c.y_err_source = "sd"
        elif key == "sig_markers":
            if val:
                c.sig_overlay = self._last_sig_overlay or "brackets_stars"
            else:
                if c.sig_overlay != "none":
                    self._last_sig_overlay = c.sig_overlay
                c.sig_overlay = "none"
        elif hasattr(c, key):
            setattr(c, key, val)

        self._syncing = True
        self._sync_inspector_from_cfg()
        self._syncing = False
        self._schedule_redraw(delay_ms=20)

    def _on_sheet_undo(self) -> None:
        if self._spreadsheet.undo():
            self._set_status("Undid last spreadsheet edit")

    def _on_sheet_redo(self) -> None:
        if self._spreadsheet.redo():
            self._set_status("Redid spreadsheet edit")

    # ---- Plotting & Statistical Execution ---------------------------------

    def _on_canvas_size_allocate(self, _widget, alloc: Gdk.Rectangle) -> None:
        size = (alloc.width, alloc.height)
        if alloc.width < 80 or alloc.height < 80:
            return
        if abs(size[0] - self._last_canvas_alloc[0]) >= 3 or abs(size[1] - self._last_canvas_alloc[1]) >= 3:
            self._last_canvas_alloc = size
            self._schedule_redraw(delay_ms=60)

    def _schedule_redraw(self, delay_ms: int = 80) -> None:
        if self._redraw_timer_id is not None:
            GLib.source_remove(self._redraw_timer_id)
        self._redraw_timer_id = GLib.timeout_add(delay_ms, self._do_scheduled_redraw)

    def _do_scheduled_redraw(self) -> bool:
        self._redraw_timer_id = None
        self._redraw_plot()
        return False

    def _sync_figure_to_canvas_size(self, fig: Figure | None = None, canvas: FigureCanvas | None = None) -> None:
        """Keep Matplotlib figure inches locked to GTK canvas pixel allocation to prevent Agg/Cairo stride bugs."""
        fig = fig or self.figure
        canvas = canvas or self.canvas
        alloc = canvas.get_allocation()
        if alloc.width >= 80 and alloc.height >= 80:
            dpi = float(fig.get_dpi() or 110.0)
            target_w = alloc.width / dpi
            target_h = alloc.height / dpi
            cur_w, cur_h = fig.get_size_inches()
            if abs(cur_w - target_w) > 0.004 or abs(cur_h - target_h) > 0.004:
                fig.set_size_inches(target_w, target_h, forward=False)

    def _build_export_figure(self) -> Figure:
        """Render a dedicated offscreen Figure at exact publication dimensions (never mutating live canvas)."""
        self._read_cfg_from_inspector()
        eval_ds = self._resolved_dataset()
        return render_plot(
            eval_ds,
            self.plot_cfg,
            x_col=self._x_col_combo.get_active_id() or None,
            y_col=self._y_col_combo.get_active_id() or None,
            group_col=self._grp_col_combo.get_active_id() or None,
            stat_result=self.last_result,
            exclude_outliers=self.exclude_outliers,
            fig=None,
            preserve_size=False,
        )

    def _update_stage_visibility(self) -> None:
        has_data = self.dataset.has_data()
        if has_data:
            self._stage_stack.set_visible_child_name("canvas")
            self._fin_stage_stack.set_visible_child_name("canvas")
            self._summary_strip.show()
            self._summary_strip.show_all()
            if not any(not n.passed for n in (self.last_result.assumptions if self.last_result else [])):
                self._strip_warn_box.hide()
        else:
            self._stage_stack.set_visible_child_name("empty")
            self._fin_stage_stack.set_visible_child_name("empty")
            self._summary_strip.hide()

    def _on_new_blank_project(self) -> None:
        self.dataset = Dataset.blank(10)
        self.plot_cfg = PlotConfig(chart_type="scatter", title="")
        self.current_test_id = "descriptives"
        self.last_result = None
        self.current_project_path = None
        self._refresh_all_from_dataset(run_default_test=False)
        self._main_stack.set_visible_child_name("diagram")
        self._set_status("Started a new blank workspace")

    def _redraw_plot(self) -> None:
        if not self._ui_ready:
            return
        self._read_cfg_from_inspector()
        if self.plot_cfg.axis_notation != self._last_notation:
            self._last_notation = self.plot_cfg.axis_notation
            self._rebuild_data_grid()
        self._dirty_views.update(("diagram", "finalize"))
        cur_view = self._main_stack.get_visible_child_name()
        if cur_view not in ("diagram", "finalize"):
            return
        self._dirty_views.discard(cur_view)
        self._update_stage_visibility()
        if not self.dataset.has_data():
            self._set_status("Ready — paste data, open a file, or enter values in Data & Tables")
            return
        target_fig = self.figure if cur_view == "diagram" else self._fin_figure
        target_canvas = self.canvas if cur_view == "diagram" else self._fin_canvas
        try:
            self._sync_figure_to_canvas_size(target_fig, target_canvas)
            eval_ds = self._resolved_dataset()
            render_plot(
                eval_ds,
                self.plot_cfg,
                x_col=self._x_col_combo.get_active_id() or None,
                y_col=self._y_col_combo.get_active_id() or None,
                group_col=self._grp_col_combo.get_active_id() or None,
                stat_result=self.last_result,
                exclude_outliers=self.exclude_outliers,
                fig=target_fig,
                preserve_size=True,
            )
            target_canvas.draw()
            target_canvas.queue_draw()
            self._set_status(f"Showing {self.plot_cfg.chart_type} diagram  •  {self.dataset.name}")
        except Exception as exc:
            self._set_status(f"Plot notice: {exc}")

    def _run_selected_test(self, *, auto_switch_plot: bool = False, auto_linearize: bool = False) -> None:
        if not self._ui_ready:
            return
        self._read_cfg_from_inspector()
        alpha = float(self._alpha_combo.get_active_id() or "0.05")
        try:
            eval_ds = self._resolved_dataset()
            if self.current_test_id == "linearize":
                if auto_linearize and self.plot_cfg.linearize_x == "none" and self.plot_cfg.linearize_y == "none":
                    lin_preset: str | None = "auto"
                elif self.plot_cfg.linearize_x == "none" and self.plot_cfg.linearize_y == "none":
                    lin_preset = "none"
                else:
                    lin_preset = None
            else:
                lin_preset = None
            res = execute_test(
                eval_ds,
                self.current_test_id,
                x_col=self._x_col_combo.get_active_id() or None,
                y_col=self._y_col_combo.get_active_id() or None,
                group_col=self._grp_col_combo.get_active_id() or None,
                factor_b_col=self._fb_col_combo.get_active_id() or None,
                x_err_col=self._x_err_col_combo.get_active_id() or None,
                y_err_col=self._y_err_col_combo.get_active_id() or None,
                alpha=alpha,
                fit_type=self.plot_cfg.fit_type if self.plot_cfg.fit_type != "none" else "linear",
                popmean=float(self._popmean_spin.get_value()),
                exclude_outliers=self.exclude_outliers,
                linearize_preset=lin_preset,
                x_transform=self.plot_cfg.linearize_x,
                y_transform=self.plot_cfg.linearize_y,
                x_power=self.plot_cfg.linearize_x_power,
                y_power=self.plot_cfg.linearize_y_power,
                unc_prop=self.plot_cfg.unc_prop_method,
            )
        except Exception as exc:
            self._show_error_in_results(str(exc))
            self._set_status(f"Analysis notice: {exc}")
            self._redraw_plot()
            return

        self.last_result = res
        self._render_results_panel(res)
        self._render_summary_strip(res)

        if auto_switch_plot:
            self._syncing = True
            self.plot_cfg.chart_type = res.suggested_plot
            if res.test_id == "ib_gradient":
                self.plot_cfg.show_ib_gradients = True
                self.plot_cfg.show_fit_line = True
                self.plot_cfg.show_ci_band = False
                self.plot_cfg.fit_type = "linear"
            elif res.test_id == "linearize":
                self.plot_cfg.fit_type = "linear"
                self.plot_cfg.show_fit_line = True
                if "x_transform" in res.plot_payload:
                    self.plot_cfg.linearize_x = str(res.plot_payload["x_transform"])
                    self.plot_cfg.linearize_y = str(res.plot_payload["y_transform"])
            elif res.test_id in ("pearson", "spearman", "kendall", "regression_fit"):
                self.plot_cfg.show_fit_line = True
                self.plot_cfg.show_equation_box = True
                if self.plot_cfg.fit_type == "none":
                    self.plot_cfg.fit_type = "linear"
            self._sync_inspector_from_cfg()
            self._syncing = False

        self._redraw_plot()

    def _render_summary_strip(self, res: StatResult) -> None:
        for ch in self._strip_metrics_box.get_children():
            self._strip_metrics_box.remove(ch)

        name_lbl = Gtk.Label(label=res.test_name)
        name_lbl.get_style_context().add_class("statlab-section")
        self._strip_metrics_box.pack_start(name_lbl, False, False, 4)

        for idx, (k, v) in enumerate(res.metrics.items()):
            if idx >= 4:
                break
            pill = Gtk.Label(label=f"{k}: {v}")
            pill.get_style_context().add_class("statlab-pill")
            self._strip_metrics_box.pack_start(pill, False, False, 0)
        self._strip_metrics_box.show_all()

        # Show clean inline warning ONLY if an assumption failed
        flagged = [n for n in res.assumptions if not n.passed and n.recommended_test_id]
        if flagged:
            notice = flagged[0]
            self._strip_warn_lbl.set_label(notice.summary)
            self._strip_warn_btn.set_label(f"Switch to {notice.recommended_test_name}")
            # Reconnect handler cleanly
            if hasattr(self, "_warn_handler_id") and self._warn_handler_id:
                self._strip_warn_btn.disconnect(self._warn_handler_id)
            self._warn_handler_id = self._strip_warn_btn.connect(
                "clicked", lambda _w, tid=notice.recommended_test_id: self._switch_to_test(tid)
            )
            self._strip_warn_box.show_all()
        else:
            self._strip_warn_box.hide()

    def _show_error_in_results(self, message: str) -> None:
        for ch in self._results_container.get_children():
            self._results_container.remove(ch)
        for ch in self._strip_metrics_box.get_children():
            self._strip_metrics_box.remove(ch)
        err_pill = Gtk.Label(label=message, xalign=0)
        err_pill.get_style_context().add_class("statlab-muted")
        self._strip_metrics_box.pack_start(err_pill, False, False, 0)
        self._strip_metrics_box.show_all()
        self._strip_warn_box.hide()

        self._res_title_lbl.set_label("Could not run test with current columns")
        lbl = Gtk.Label(label=message, xalign=0)
        lbl.set_line_wrap(True)
        self._results_container.pack_start(lbl, False, False, 4)
        self._results_container.show_all()

    def _render_results_panel(self, res: StatResult) -> None:
        for ch in self._results_container.get_children():
            self._results_container.remove(ch)

        self._res_title_lbl.set_label(res.test_name)

        if res.metrics:
            flow = Gtk.FlowBox()
            flow.set_selection_mode(Gtk.SelectionMode.NONE)
            flow.set_max_children_per_line(6)
            flow.set_column_spacing(8)
            flow.set_row_spacing(6)
            for k, v in res.metrics.items():
                pill = Gtk.Label(label=f"{k}: {v}")
                pill.get_style_context().add_class("statlab-pill")
                flow.add(pill)
            self._results_container.pack_start(flow, False, False, 0)

        for notice in res.assumptions:
            banner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            banner.get_style_context().add_class(
                "statlab-banner-ok" if notice.passed else "statlab-banner-warn"
            )
            lbl = Gtk.Label(label=notice.summary, xalign=0)
            lbl.set_line_wrap(True)
            banner.pack_start(lbl, True, True, 0)
            if not notice.passed and notice.recommended_test_id:
                alt_btn = Gtk.Button(label=f"Run {notice.recommended_test_name}")
                alt_btn.connect("clicked", lambda _w, tid=notice.recommended_test_id: self._switch_to_test(tid))
                banner.pack_end(alt_btn, False, False, 0)
            self._results_container.pack_start(banner, False, False, 0)

        for tbl in res.tables:
            t_lbl = Gtk.Label(label=tbl.title, xalign=0)
            t_lbl.get_style_context().add_class("statlab-section")
            self._results_container.pack_start(t_lbl, False, False, 0)

            store = Gtk.ListStore(*([str] * len(tbl.headers)))
            for row in tbl.rows:
                padded = list(row) + [""] * max(0, len(tbl.headers) - len(row))
                store.append(padded[: len(tbl.headers)])

            tv = Gtk.TreeView(model=store)
            tv.set_grid_lines(Gtk.TreeViewGridLines.BOTH)
            for i, h in enumerate(tbl.headers):
                col = Gtk.TreeViewColumn(h, Gtk.CellRendererText(), text=i)
                col.set_resizable(True)
                tv.append_column(col)
            self._results_container.pack_start(tv, False, False, 0)

        self._results_container.show_all()

    def _switch_to_test(self, test_id: str, plot_overrides: dict | None = None) -> None:
        self.current_test_id = test_id
        self._syncing = True
        if test_id not in SIMPLE_TEST_IDS and not self._advanced_mode:
            self._set_advanced_mode(True)
        self._populate_chart_and_test_combos()
        self._test_combo.set_active_id(test_id)
        if plot_overrides:
            for k, v in plot_overrides.items():
                if hasattr(self.plot_cfg, k):
                    setattr(self.plot_cfg, k, v)
            if self.plot_cfg.chart_type not in SIMPLE_CHART_IDS and not self._advanced_mode:
                self._set_advanced_mode(True)
            self._sync_inspector_from_cfg()
        self._syncing = False
        self._run_selected_test(
            auto_switch_plot=(plot_overrides is None),
            auto_linearize=(test_id == "linearize"),
        )

    # ---- Test Wizard Launch -----------------------------------------------

    def _open_wizard(self) -> None:
        dlg = TestWizardDialog(self, self.dataset)
        if dlg.run() == Gtk.ResponseType.OK and dlg.selection is not None:
            sel = dlg.selection
            self._switch_to_test(sel.test_id, plot_overrides=sel.plot_overrides)
            self._main_stack.set_visible_child_name("diagram")
        dlg.destroy()

    # ---- Multi-Format Image Export & Clipboard ----------------------------

    def _copy_figure_to_clipboard(self) -> None:
        try:
            export_fig = self._build_export_figure()
            png_bytes = figure_to_png_bytes(
                export_fig,
                dpi=max(150, self.plot_cfg.export_dpi),
                transparent=self.plot_cfg.export_transparent,
            )
            loader = GdkPixbuf.PixbufLoader.new_with_type("png")
            loader.write(png_bytes)
            loader.close()
            pixbuf = loader.get_pixbuf()
            clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
            clipboard.set_image(pixbuf)
            clipboard.store()
            self._set_status("Copied crisp PNG to clipboard (ready to Ctrl+V into Docs / Word / Slides)")
        except Exception as exc:
            self._set_status(f"Clipboard copy failed: {exc}")

    def _open_export_dialog(self) -> None:
        dlg = Gtk.Dialog(title="Export Publication Figure", transient_for=self, flags=0)
        dlg.add_button("Cancel", Gtk.ResponseType.CANCEL)
        dlg.add_button("Export Single…", Gtk.ResponseType.OK)
        dlg.add_button("Batch Export (PNG + SVG + PDF)…", Gtk.ResponseType.APPLY)
        dlg.set_default_size(450, 270)

        content = dlg.get_content_area()
        content.set_spacing(10)
        content.set_margin_top(14)
        content.set_margin_bottom(14)
        content.set_margin_start(16)
        content.set_margin_end(16)

        fmt_combo = Gtk.ComboBoxText()
        for fid, flbl in EXPORT_FORMATS:
            fmt_combo.append(fid, flbl)
        fmt_combo.set_active_id("png")
        content.pack_start(_row("Format", fmt_combo, 90), False, False, 0)

        dpi_combo = Gtk.ComboBoxText()
        for d, desc in (
            ("150", "150 DPI — Screen / Slides"),
            ("300", "300 DPI — Papers, Dissertations & IB IAs"),
            ("600", "600 DPI — Journal Print Quality"),
        ):
            dpi_combo.append(d, desc)
        dpi_combo.set_active_id(str(self.plot_cfg.export_dpi))
        content.pack_start(_row("Resolution", dpi_combo, 90), False, False, 0)

        trans_chk = Gtk.CheckButton(label="Transparent background (great for presentations)")
        trans_chk.set_active(self.plot_cfg.export_transparent)
        content.pack_start(trans_chk, False, False, 4)

        hint = Gtk.Label(
            label="Tip: SVG and PDF stay sharp at any zoom level in LaTeX, Word, or Google Docs.\nUse Batch Export to save PNG + SVG + PDF together in one step.",
            xalign=0,
        )
        hint.get_style_context().add_class("statlab-muted")
        hint.set_line_wrap(True)
        content.pack_start(hint, False, False, 2)

        dlg.show_all()
        resp = dlg.run()
        chosen_fmt = fmt_combo.get_active_id() or "png"
        dpi = int(dpi_combo.get_active_id() or "300")
        transparent = trans_chk.get_active()
        dlg.destroy()

        self.plot_cfg.export_dpi = dpi
        self.plot_cfg.export_transparent = transparent

        if resp not in (Gtk.ResponseType.OK, Gtk.ResponseType.APPLY):
            return

        chooser = Gtk.FileChooserDialog(
            title="Save Exported Figure",
            parent=self,
            action=Gtk.FileChooserAction.SAVE,
        )
        chooser.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Save", Gtk.ResponseType.OK)
        chooser.set_do_overwrite_confirmation(True)
        safe = "".join(c if c.isalnum() or c in "-_ " else "_" for c in (self.plot_cfg.title or self.dataset.name)).strip().replace(" ", "_") or "figure"
        chooser.set_current_name(f"{safe}.{chosen_fmt}" if resp == Gtk.ResponseType.OK else safe)

        if chooser.run() == Gtk.ResponseType.OK:
            target = Path(chooser.get_filename())
            try:
                export_fig = self._build_export_figure()
                if resp == Gtk.ResponseType.APPLY:
                    saved = export_batch(export_fig, target, ("png", "svg", "pdf"), dpi=dpi, transparent=transparent)
                    self._set_status(f"Batch exported: {', '.join(p.name for p in saved)}")
                else:
                    out = export_figure(export_fig, target, fmt=chosen_fmt, dpi=dpi, transparent=transparent)
                    self._set_status(f"Exported figure to {out}")
            except Exception as exc:
                self._set_status(f"Export failed: {exc}")
        chooser.destroy()

    # ---- File I/O, Smart Paste, Examples, Column Meta, Replicate Dialog ---

    def _on_open_clicked(self) -> None:
        chooser = Gtk.FileChooserDialog(
            title="Open Data File or .statlab Project",
            parent=self,
            action=Gtk.FileChooserAction.OPEN,
        )
        chooser.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Open", Gtk.ResponseType.OK)
        flt = Gtk.FileFilter()
        flt.set_name("Data & StatLab Files (*.csv, *.tsv, *.xlsx, *.json, *.statlab)")
        for pat in ("*.csv", "*.tsv", "*.txt", "*.xlsx", "*.json", "*.statlab"):
            flt.add_pattern(pat)
        chooser.add_filter(flt)
        if chooser.run() == Gtk.ResponseType.OK:
            self._load_file(Path(chooser.get_filename()))
        chooser.destroy()

    def _load_file(self, path: Path) -> None:
        try:
            if path.suffix.lower() == ".statlab":
                proj = StatLabProject.load(path)
                self.dataset = proj.dataset
                self.plot_cfg = PlotConfig.from_dict(proj.plot_config)
                self.current_test_id = str(proj.analysis_config.get("test_id", "descriptives"))
                self.current_project_path = path
                if self.current_test_id not in SIMPLE_TEST_IDS or self.plot_cfg.chart_type not in SIMPLE_CHART_IDS:
                    self._set_advanced_mode(True)
            else:
                self.dataset = load_data_file(path)
                self.plot_cfg.title = self.dataset.name
                self.current_project_path = None
            self.last_result = None
            self._refresh_all_from_dataset(run_default_test=True)
            self._set_status(f"Loaded {path.name}")
        except Exception as exc:
            self._set_status(f"Open failed: {exc}")

    def _on_save_project_clicked(self) -> None:
        self._read_cfg_from_inspector()
        chooser = Gtk.FileChooserDialog(
            title="Save StatLab Project (.statlab)",
            parent=self,
            action=Gtk.FileChooserAction.SAVE,
        )
        chooser.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Save", Gtk.ResponseType.OK)
        chooser.set_do_overwrite_confirmation(True)
        default_name = self.current_project_path.name if self.current_project_path else f"{self.dataset.name.replace(' ', '_')}.statlab"
        chooser.set_current_name(default_name)
        if chooser.run() == Gtk.ResponseType.OK:
            target = Path(chooser.get_filename())
            if target.suffix.lower() != ".statlab":
                target = target.with_suffix(".statlab")
            proj = StatLabProject(
                dataset=self.dataset,
                plot_config=self.plot_cfg.to_dict(),
                analysis_config={"test_id": self.current_test_id},
            )
            proj.save(target)
            self.current_project_path = target
            self._set_status(f"Saved project: {target}")
        chooser.destroy()

    def _on_paste_data_clicked(self) -> None:
        dlg = PasteWizardDialog(self)
        if dlg.run() == Gtk.ResponseType.OK and dlg.result_dataset is not None:
            self._spreadsheet._push_undo()
            self.dataset = dlg.result_dataset
            self.plot_cfg = PlotConfig(title=self.dataset.name)
            self.last_result = None
            self._apply_layout_hints(dlg.result_hints)
            self._refresh_all_from_dataset(run_default_test=True)
            self._main_stack.set_visible_child_name("diagram")
            self._set_status(
                f"Imported {len(self.dataset.rows)} rows × {len(self.dataset.columns)} columns"
            )
        dlg.destroy()

    def _on_transpose_table(self) -> None:
        if not self.dataset.has_data():
            self._set_status("Add or paste some data first to transpose the table.")
            return
        self._spreadsheet._push_undo()
        self.dataset = self.dataset.transpose()
        self.last_result = None
        self._refresh_all_from_dataset(run_default_test=True)
        self._set_status(
            f"Transposed table to {len(self.dataset.rows)} rows × {len(self.dataset.columns)} columns (Ctrl+Z to undo)"
        )

    def _apply_layout_hints(self, hints: dict) -> None:
        if "chart_type" in hints:
            self.plot_cfg.chart_type = hints["chart_type"]
        if "fit_type" in hints:
            self.plot_cfg.fit_type = hints["fit_type"]
        if "x_err_col" in hints:
            self.plot_cfg.x_err_col = hints["x_err_col"]
            self.plot_cfg.x_err_source = hints.get("x_err_source", "column")
        if "y_err_col" in hints:
            self.plot_cfg.y_err_col = hints["y_err_col"]
            self.plot_cfg.y_err_source = hints.get("y_err_source", "column")
        elif "y_err_source" in hints:
            self.plot_cfg.y_err_source = hints["y_err_source"]
        if "test_id" in hints:
            self.current_test_id = hints["test_id"]

    def _apply_chosen_layout(self) -> None:
        layout = self._layout_combo.get_active_id() or "auto"
        self._spreadsheet._push_undo()
        hints = self.dataset.apply_layout(layout)
        self._apply_layout_hints(hints)
        self._refresh_all_from_dataset(run_default_test=True)
        self._set_status(f"Applied '{layout}' column structure — check Role row or Diagram Studio")

    def _load_example(self, name: str) -> None:
        examples = get_example_datasets()
        if name not in examples:
            return
        self.dataset = examples[name]
        self.last_result = None
        self.plot_cfg = PlotConfig(title=self.dataset.name)

        if "Hooke" in name:
            self.plot_cfg.chart_type = "scatter"
            self.plot_cfg.axis_notation = "ib"
            self.plot_cfg.x_err_source = "column"
            self.plot_cfg.x_err_col = "Δx"
            self.plot_cfg.y_err_source = "column"
            self.plot_cfg.y_err_col = "Δy"
            self.plot_cfg.fit_type = "linear"
            self.plot_cfg.show_ib_gradients = True
            self.plot_cfg.show_ci_band = False
            self.current_test_id = "ib_gradient"
        elif "Pendulum" in name:
            self.plot_cfg.chart_type = "scatter"
            self.plot_cfg.axis_notation = "ib"
            self.plot_cfg.x_err_source = "column"
            self.plot_cfg.x_err_col = "Δx"
            self.plot_cfg.y_err_source = "column"
            self.plot_cfg.y_err_col = "Δy"
            self.plot_cfg.fit_type = "linear"
            self.plot_cfg.linearize_x = "none"
            self.plot_cfg.linearize_y = "square"
            self.plot_cfg.show_ib_gradients = True
            self.plot_cfg.show_ci_band = False
            self.current_test_id = "linearize"
        elif "Plant Growth" in name:
            self.plot_cfg.chart_type = "box"
            self.plot_cfg.sig_overlay = "brackets_stars"
            self.current_test_id = "tukey_hsd"
        elif "Two-Way" in name:
            self.plot_cfg.chart_type = "box"
            self.current_test_id = "anova_twoway"
            self._set_advanced_mode(True)
        elif "Paired" in name:
            self.plot_cfg.chart_type = "box"
            self.current_test_id = "ttest_paired"
            self._set_advanced_mode(True)
        elif "Environmental" in name:
            self.plot_cfg.chart_type = "heatmap"
            self.current_test_id = "corr_matrix"
            self._set_advanced_mode(True)
        elif "Chi-Square" in name:
            self.plot_cfg.chart_type = "bar_contingency"
            self.current_test_id = "chi2_independence"
        elif "Enzyme" in name:
            self.plot_cfg.chart_type = "line"
            self.plot_cfg.axis_notation = "ib"
            self.current_test_id = "descriptives"

        self._refresh_all_from_dataset(run_default_test=True)
        self._main_stack.set_visible_child_name("diagram")

    def _open_column_meta_dialog(self) -> None:
        dlg = Gtk.Dialog(title="Edit Column Names, Units & ± Uncertainties", transient_for=self, flags=0)
        dlg.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Apply", Gtk.ResponseType.OK)
        dlg.set_default_size(520, 320)

        content = dlg.get_content_area()
        sw = Gtk.ScrolledWindow()
        grid = Gtk.Grid(column_spacing=8, row_spacing=6)
        grid.set_margin_top(12)
        grid.set_margin_bottom(12)
        grid.set_margin_start(12)
        grid.set_margin_end(12)

        for ci, h in enumerate(("Column Name", "Unit", "Uncertainty (±)", "Mode")):
            lbl = Gtk.Label(label=h, xalign=0)
            lbl.get_style_context().add_class("statlab-section")
            grid.attach(lbl, ci, 0, 1, 1)

        editors = []
        for r, meta in enumerate(self.dataset.columns, start=1):
            e_name = Gtk.Entry(text=meta.name)
            e_unit = Gtk.Entry(text=meta.unit)
            e_unc = Gtk.Entry(text=meta.uncertainty)
            c_mode = Gtk.ComboBoxText()
            c_mode.append("fixed", "Fixed ±")
            c_mode.append("percent", "%")
            c_mode.append("none", "None")
            c_mode.set_active_id(meta.uncertainty_mode)
            grid.attach(e_name, 0, r, 1, 1)
            grid.attach(e_unit, 1, r, 1, 1)
            grid.attach(e_unc, 2, r, 1, 1)
            grid.attach(c_mode, 3, r, 1, 1)
            editors.append((e_name, e_unit, e_unc, c_mode))

        sw.add(grid)
        content.pack_start(sw, True, True, 0)
        dlg.show_all()

        if dlg.run() == Gtk.ResponseType.OK:
            for meta, (en, eu, eunc, cm) in zip(self.dataset.columns, editors):
                meta.name = pretty_var_name(en.get_text().strip()) or meta.name
                meta.unit = eu.get_text().strip()
                meta.uncertainty = eunc.get_text().strip()
                meta.uncertainty_mode = cm.get_active_id() or "fixed"
            self._refresh_all_from_dataset(run_default_test=False)
        dlg.destroy()

    def _open_replicate_dialog(self) -> None:
        num_cols = self.dataset.numeric_columns()
        if len(num_cols) < 2:
            self._set_status("Need an X column plus 2+ trial columns to aggregate replicates.")
            return
        dlg = Gtk.Dialog(title="Aggregate Replicate Trials (IB / Lab)", transient_for=self, flags=0)
        dlg.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Create Processed Sheet", Gtk.ResponseType.OK)
        dlg.set_default_size(400, 320)

        content = dlg.get_content_area()
        content.set_spacing(8)
        content.set_margin_top(12)
        content.set_margin_bottom(12)
        content.set_margin_start(14)
        content.set_margin_end(14)

        x_combo = Gtk.ComboBoxText()
        for c in self.dataset.col_names():
            x_combo.append(c, c)
        x_combo.set_active_id(self.dataset.col_names()[0])
        content.pack_start(_row("IV (X) Col", x_combo, 90), False, False, 0)

        inst_spin = Gtk.SpinButton.new_with_range(0.0, 1000.0, 0.01)
        inst_spin.set_digits(4)
        content.pack_start(_row("Instr. ±", inst_spin, 90), False, False, 0)

        content.pack_start(Gtk.Label(label="Trial columns to average:", xalign=0), False, False, 2)
        chks = []
        for col in num_cols[1:]:
            chk = Gtk.CheckButton(label=col)
            chk.set_active(True)
            content.pack_start(chk, False, False, 0)
            chks.append((col, chk))

        dlg.show_all()
        if dlg.run() == Gtk.ResponseType.OK:
            x_c = x_combo.get_active_id()
            t_cols = [name for name, ch in chks if ch.get_active() and name != x_c]
            if x_c and t_cols:
                self.dataset = aggregate_replicates(
                    self.dataset, x_c, t_cols, instrumental_unc=float(inst_spin.get_value())
                )
                self.plot_cfg.chart_type = "scatter"
                self.plot_cfg.y_err_source = "column"
                self.plot_cfg.y_err_col = "Combined ±"
                self.plot_cfg.title = self.dataset.name
                self._refresh_all_from_dataset(run_default_test=False)
                self._main_stack.set_visible_child_name("diagram")
                self._set_status("Aggregated trials into Mean, SD, SEM, Half-Range & Combined ±")
        dlg.destroy()

    def _update_lin_power_visibility(self) -> None:
        tx = self._lin_x_combo.get_active_id() or "none"
        ty = self._lin_y_combo.get_active_id() or "none"
        self._lin_x_pow_row.set_visible(tx == "power")
        self._lin_y_pow_row.set_visible(ty == "power")
        if hasattr(self, "_reset_lin_btn"):
            self._reset_lin_btn.set_visible(tx != "none" or ty != "none")

    def _on_unlinearize_clicked(self) -> None:
        self._syncing = True
        self.plot_cfg.linearize_x = "none"
        self.plot_cfg.linearize_y = "none"
        self._lin_x_combo.set_active_id("none")
        self._lin_y_combo.set_active_id("none")
        self._lin_preset_combo.set_active_id("none")
        self._update_lin_power_visibility()
        self._syncing = False
        self._run_selected_test(auto_switch_plot=False, auto_linearize=False)
        self._set_status("Restored raw (unlinearized) data")

    def _on_lin_preset_changed(self, combo: Gtk.ComboBoxText) -> None:
        if self._syncing:
            return
        pid = combo.get_active_id() or "none"
        if pid == "custom":
            return
        tx, ty = resolve_preset_transforms(pid)
        self._syncing = True
        self.plot_cfg.linearize_x = tx
        self.plot_cfg.linearize_y = ty
        self._lin_x_combo.set_active_id(tx)
        self._lin_y_combo.set_active_id(ty)
        self._update_lin_power_visibility()
        if (tx != "none" or ty != "none") and self._fit_combo.get_active_id() == "none":
            self._fit_combo.set_active_id("linear")
        self._syncing = False
        self._run_selected_test(auto_switch_plot=False, auto_linearize=False)
        if tx == "none" and ty == "none":
            self._set_status("Restored raw (unlinearized) data")

    def _on_lin_axis_changed(self, *_args) -> None:
        if self._syncing:
            return
        tx = self._lin_x_combo.get_active_id() or "none"
        ty = self._lin_y_combo.get_active_id() or "none"
        self._syncing = True
        self.plot_cfg.linearize_x = tx
        self.plot_cfg.linearize_y = ty
        self._lin_preset_combo.set_active_id(match_preset_id(tx, ty))
        self._update_lin_power_visibility()
        if (tx != "none" or ty != "none") and self._fit_combo.get_active_id() == "none":
            self._fit_combo.set_active_id("linear")
        self._syncing = False
        self._run_selected_test(auto_switch_plot=False, auto_linearize=False)
        if tx == "none" and ty == "none":
            self._set_status("Restored raw (unlinearized) data")

    def _on_auto_linearize_clicked(self) -> None:
        eval_ds = resolve_dataset_formulas(self.dataset)
        x_col = self._x_col_combo.get_active_id() or None
        y_col = self._y_col_combo.get_active_id() or None
        if not x_col or not y_col:
            self._set_status("Select numeric X and Y columns first to auto-linearize.")
            return
        paired = eval_ds.paired_numeric_columns([x_col, y_col], exclude_outliers=self.exclude_outliers)
        best = detect_best_linearization(paired[x_col], paired[y_col])
        if best is None:
            self._set_status("Need at least 3 paired numeric points to auto-linearize.")
            return
        self._syncing = True
        self.plot_cfg.chart_type = "scatter"
        self.plot_cfg.fit_type = "linear"
        self.plot_cfg.linearize_x = best.x_transform
        self.plot_cfg.linearize_y = best.y_transform
        self.current_test_id = "linearize"
        self._test_combo.set_active_id("linearize")
        self._sync_inspector_from_cfg()
        self._syncing = False
        self._run_selected_test(auto_switch_plot=False)
        self._set_status(f"Auto-linearized: {best.label} (R² = {best.r2_linear:.4f})")

    def _open_linearize_dialog(self) -> None:
        num_cols = self.dataset.numeric_columns()
        if len(num_cols) < 2:
            self._set_status("Need at least 2 numeric columns (X and Y) to linearize data.")
            return

        dlg = Gtk.Dialog(title="Linearize Data (Transform & Propagate Uncertainties)", transient_for=self, flags=0)
        dlg.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Apply to Sheet", Gtk.ResponseType.OK)
        dlg.set_default_size(480, 420)

        content = dlg.get_content_area()
        content.set_spacing(8)
        content.set_margin_top(12)
        content.set_margin_bottom(12)
        content.set_margin_start(14)
        content.set_margin_end(14)

        hint = Gtk.Label(
            label="Transform X and/or Y columns into linear form and propagate Δx/Δy uncertainties automatically.",
            xalign=0,
        )
        hint.set_line_wrap(True)
        hint.get_style_context().add_class("statlab-muted")
        content.pack_start(hint, False, False, 0)

        names = self.dataset.col_names()
        x_combo = Gtk.ComboBoxText()
        y_combo = Gtk.ComboBoxText()
        dx_combo = Gtk.ComboBoxText()
        dy_combo = Gtk.ComboBoxText()
        dx_combo.append("", "(From column metadata / None)")
        dy_combo.append("", "(From column metadata / None)")
        for n in names:
            x_combo.append(n, pretty_var_name(n))
            y_combo.append(n, pretty_var_name(n))
            dx_combo.append(n, pretty_var_name(n))
            dy_combo.append(n, pretty_var_name(n))

        x_combo.set_active_id(self._x_col_combo.get_active_id() or num_cols[0])
        y_combo.set_active_id(self._y_col_combo.get_active_id() or num_cols[1])
        dx_combo.set_active_id(self.plot_cfg.x_err_col if self.plot_cfg.x_err_col in names else "")
        dy_combo.set_active_id(self.plot_cfg.y_err_col if self.plot_cfg.y_err_col in names else "")

        content.pack_start(_row("X Column", x_combo, 105), False, False, 0)
        content.pack_start(_row("Y Column", y_combo, 105), False, False, 0)
        content.pack_start(_row("Δx Column", dx_combo, 105), False, False, 0)
        content.pack_start(_row("Δy Column", dy_combo, 105), False, False, 0)

        preset_combo = Gtk.ComboBoxText()
        preset_combo.append("auto", "✦ Auto-Detect Best (Highest R²)")
        for pid, plbl, _tx, _ty, _eq in LINEARIZATION_PRESETS:
            preset_combo.append(pid, plbl)
        preset_combo.append("custom", "Custom X / Y Transform")
        cur_preset = match_preset_id(self.plot_cfg.linearize_x, self.plot_cfg.linearize_y)
        preset_combo.set_active_id(cur_preset if cur_preset != "none" else "auto")
        content.pack_start(_row("Preset", preset_combo, 105), False, False, 0)

        tx_combo = Gtk.ComboBoxText()
        ty_combo = Gtk.ComboBoxText()
        for tid, tlbl, _sym in AXIS_TRANSFORMS:
            tx_combo.append(tid, tlbl)
            ty_combo.append(tid, tlbl)
        tx_combo.set_active_id(self.plot_cfg.linearize_x)
        ty_combo.set_active_id(self.plot_cfg.linearize_y)
        content.pack_start(_row("X Transform", tx_combo, 105), False, False, 0)
        content.pack_start(_row("Y Transform", ty_combo, 105), False, False, 0)

        pow_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        xp_spin = Gtk.SpinButton.new_with_range(-10.0, 10.0, 0.5)
        xp_spin.set_digits(2)
        xp_spin.set_value(self.plot_cfg.linearize_x_power)
        yp_spin = Gtk.SpinButton.new_with_range(-10.0, 10.0, 0.5)
        yp_spin.set_digits(2)
        yp_spin.set_value(self.plot_cfg.linearize_y_power)
        pow_box.pack_start(Gtk.Label(label="X^"), False, False, 0)
        pow_box.pack_start(xp_spin, True, True, 0)
        pow_box.pack_start(Gtk.Label(label="Y^"), False, False, 0)
        pow_box.pack_start(yp_spin, True, True, 0)
        content.pack_start(_row("Custom Power", pow_box, 105), False, False, 0)

        unc_combo = Gtk.ComboBoxText()
        for uid, ulbl in UNC_PROP_METHODS:
            unc_combo.append(uid, ulbl)
        unc_combo.set_active_id(self.plot_cfg.unc_prop_method)
        content.pack_start(_row("± Propagation", unc_combo, 105), False, False, 0)

        append_chk = Gtk.CheckButton(label="Keep original columns (append linearized columns on the right)")
        append_chk.set_active(True)
        content.pack_start(append_chk, False, False, 4)

        dlg_sync = [False]

        def _on_dlg_preset(_cb) -> None:
            if dlg_sync[0]:
                return
            pid = preset_combo.get_active_id() or "auto"
            if pid in ("auto", "custom"):
                return
            tx, ty = resolve_preset_transforms(pid)
            dlg_sync[0] = True
            tx_combo.set_active_id(tx)
            ty_combo.set_active_id(ty)
            dlg_sync[0] = False

        def _on_dlg_axis(_cb) -> None:
            if dlg_sync[0]:
                return
            tx = tx_combo.get_active_id() or "none"
            ty = ty_combo.get_active_id() or "none"
            dlg_sync[0] = True
            preset_combo.set_active_id(match_preset_id(tx, ty))
            dlg_sync[0] = False

        preset_combo.connect("changed", _on_dlg_preset)
        tx_combo.connect("changed", _on_dlg_axis)
        ty_combo.connect("changed", _on_dlg_axis)

        dlg.show_all()
        if dlg.run() == Gtk.ResponseType.OK:
            xc = x_combo.get_active_id()
            yc = y_combo.get_active_id()
            dxc = dx_combo.get_active_id() or None
            dyc = dy_combo.get_active_id() or None
            pid = preset_combo.get_active_id() or "auto"
            tx = tx_combo.get_active_id() or "none"
            ty = ty_combo.get_active_id() or "none"
            xp = float(xp_spin.get_value())
            yp = float(yp_spin.get_value())
            um = unc_combo.get_active_id() or "calculus"
            append_mode = append_chk.get_active()

            if xc and yc:
                eval_ds = resolve_dataset_formulas(self.dataset)
                if pid == "auto":
                    paired = eval_ds.paired_numeric_columns([xc, yc], exclude_outliers=self.exclude_outliers)
                    best = detect_best_linearization(paired[xc], paired[yc])
                    if best is not None:
                        tx, ty = best.x_transform, best.y_transform
                self._spreadsheet._push_undo()
                self.dataset = linearize_dataset(
                    eval_ds,
                    xc,
                    yc,
                    x_transform=tx,
                    y_transform=ty,
                    x_power=xp,
                    y_power=yp,
                    x_err_col=dxc,
                    y_err_col=dyc,
                    unc_method=um,
                    append_columns=append_mode,
                )
                # Data itself is now linearized in the sheet, so reset live plot transforms to identity
                self.plot_cfg.linearize_x = "none"
                self.plot_cfg.linearize_y = "none"
                self.plot_cfg.chart_type = "scatter"
                self.plot_cfg.fit_type = "linear"
                self.plot_cfg.title = self.dataset.name
                self.current_test_id = "ib_gradient" if (self.dataset.columns_with_role("x_err") or self.dataset.columns_with_role("y_err")) else "pearson"
                self._refresh_all_from_dataset(run_default_test=True)
                self._main_stack.set_visible_child_name("diagram")
                self._set_status(f"Materialized linearized columns ({tx} / {ty}) into Data Sheet")
        dlg.destroy()

    # ---- Signal Handlers --------------------------------------------------

    def _on_test_combo_changed(self, combo: Gtk.ComboBoxText) -> None:
        if self._syncing:
            return
        tid = combo.get_active_id()
        if tid:
            self.current_test_id = tid
            self._run_selected_test(auto_switch_plot=True, auto_linearize=(tid == "linearize"))

    def _on_text_control_changed(self, *_args) -> None:
        if self._syncing:
            return
        self._schedule_redraw(delay_ms=180)

    def _on_plot_control_changed(self, *args) -> None:
        if self._syncing:
            return
        if args and args[0] is self._fit_combo and (self._fit_combo.get_active_id() or "none") != "none":
            self.plot_cfg.show_fit_line = True
        self._refresh_variable_tooltips()
        self._schedule_redraw(delay_ms=25)

    def _on_role_changed(self, *_args) -> None:
        if self._syncing:
            return
        self._refresh_variable_tooltips()
        self._run_selected_test(auto_switch_plot=False)

    def _on_exclude_outliers_toggled(self, chk: Gtk.CheckButton) -> None:
        if self._syncing:
            return
        self.exclude_outliers = chk.get_active()
        self._run_selected_test(auto_switch_plot=False)

    def _on_sheet_selection_changed(self, sel_rows: set[int], sel_cols: set[int]) -> None:
        r_ctx = self._del_row_btn.get_style_context()
        c_ctx = self._del_col_btn.get_style_context()
        if sel_rows:
            self._del_row_btn.set_label(f"Delete {len(sel_rows)} Row{'s' if len(sel_rows) > 1 else ''}")
            r_ctx.add_class("statlab-danger-btn")
        else:
            self._del_row_btn.set_label("− Row")
            r_ctx.remove_class("statlab-danger-btn")
        if sel_cols:
            self._del_col_btn.set_label(f"Delete {len(sel_cols)} Col{'s' if len(sel_cols) > 1 else ''}")
            c_ctx.add_class("statlab-danger-btn")
        else:
            self._del_col_btn.set_label("− Col")
            c_ctx.remove_class("statlab-danger-btn")

    def _on_add_row(self) -> None:
        self._spreadsheet._push_undo()
        self.dataset.rows.append([""] * len(self.dataset.columns))
        self._rebuild_data_grid()

    def _on_del_row(self) -> None:
        removed = self._spreadsheet.delete_selected_rows()
        if removed:
            self._set_status(f"Deleted {removed} row{'s' if removed > 1 else ''} (Ctrl+Z to undo)")

    def _on_add_col(self) -> None:
        self._spreadsheet._push_undo()
        self.dataset.insert_column(len(self.dataset.columns))
        self._refresh_all_from_dataset(run_default_test=False)

    def _on_del_col(self) -> None:
        removed = self._spreadsheet.delete_selected_cols()
        if removed:
            self._set_status(f"Deleted {removed} column{'s' if removed > 1 else ''} (Ctrl+Z to undo)")
        else:
            self._set_status("Cannot delete the last remaining column")

    def _on_export_csv(self) -> None:
        chooser = Gtk.FileChooserDialog(
            title="Export Data Sheet as CSV",
            parent=self,
            action=Gtk.FileChooserAction.SAVE,
        )
        chooser.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Save", Gtk.ResponseType.OK)
        chooser.set_current_name(f"{self.dataset.name.replace(' ', '_')}.csv")
        if chooser.run() == Gtk.ResponseType.OK:
            Path(chooser.get_filename()).write_text(self.dataset.to_csv_string(), encoding="utf-8")
            self._set_status(f"Exported CSV: {chooser.get_filename()}")
        chooser.destroy()

    def _copy_results(self, fmt: str) -> None:
        if self.last_result is None:
            self._set_status("No results to copy yet.")
            return
        txt = (
            self.last_result.to_csv()
            if fmt == "csv"
            else (self.last_result.to_latex() if fmt == "latex" else self.last_result.to_markdown())
        )
        cb = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        cb.set_text(txt, -1)
        cb.store()
        self._set_status(f"Copied numeric tables ({fmt.upper()}) to clipboard")

    def _open_cite_dialog(self) -> None:
        dlg = Gtk.Dialog(title="Cite StatLab", transient_for=self, flags=0)
        dlg.add_button("Copy All Formats", Gtk.ResponseType.APPLY)
        dlg.add_button("Close", Gtk.ResponseType.CLOSE)
        dlg.set_default_size(640, 520)

        content = dlg.get_content_area()
        content.set_spacing(10)
        content.set_margin_top(14)
        content.set_margin_bottom(12)
        content.set_margin_start(16)
        content.set_margin_end(16)

        hdr_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        sub = Gtk.Label(label="Ready-to-paste citations for lab reports, IB IAs, and papers", xalign=0)
        sub.get_style_context().add_class("statlab-muted")
        hdr_row.pack_start(sub, True, True, 0)

        date_lbl = Gtk.Label(label="Include access date")
        date_lbl.get_style_context().add_class("statlab-muted")
        date_sw = Gtk.Switch()
        date_sw.get_style_context().add_class("statlab-mini-switch")
        date_sw.set_valign(Gtk.Align.CENTER)
        date_sw.set_active(True)
        hdr_row.pack_end(date_sw, False, False, 0)
        hdr_row.pack_end(date_lbl, False, False, 4)
        content.pack_start(hdr_row, False, False, 0)

        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sw.set_shadow_type(Gtk.ShadowType.NONE)
        list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        sw.add(list_box)
        content.pack_start(sw, True, True, 0)

        def _copy_text(txt: str, btn: Gtk.Button, orig_lbl: str, status_msg: str) -> None:
            cb = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
            cb.set_text(txt, -1)
            cb.store()
            self._set_status(status_msg)
            btn.set_label("✓ Copied")
            GLib.timeout_add(1400, lambda: (btn.set_label(orig_lbl) or False))

        def _populate_citations(*_args) -> None:
            for ch in list(list_box.get_children()):
                list_box.remove(ch)
            inc = date_sw.get_active()
            for entry in generate_citations(include_access_date=inc):
                card = _make_card(spacing=6)
                top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
                title_lbl = Gtk.Label(label=entry.style_name, xalign=0)
                title_lbl.get_style_context().add_class("statlab-section")
                top.pack_start(title_lbl, False, False, 0)

                in_pill = Gtk.Label(label=f"In-text: {entry.in_text}")
                in_pill.get_style_context().add_class("statlab-pill")
                top.pack_start(in_pill, False, False, 4)

                copy_btn = Gtk.Button(label="Copy")
                copy_btn.get_style_context().add_class("suggested-action")
                copy_btn.connect(
                    "clicked",
                    lambda _w, t=entry.reference, b=copy_btn, n=entry.style_name: _copy_text(t, b, "Copy", f"Copied {n} citation"),
                )
                top.pack_end(copy_btn, False, False, 0)

                in_btn = Gtk.Button(label="Copy In-Text")
                in_btn.connect(
                    "clicked",
                    lambda _w, t=entry.in_text, b=in_btn, n=entry.style_name: _copy_text(t, b, "Copy In-Text", f"Copied {n} in-text citation"),
                )
                top.pack_end(in_btn, False, False, 0)
                card.pack_start(top, False, False, 0)

                ref_lbl = Gtk.Label(label=entry.reference, xalign=0)
                ref_lbl.set_selectable(True)
                ref_lbl.set_line_wrap(True)
                ref_lbl.set_max_width_chars(76)
                if entry.style_id == "bibtex":
                    ref_lbl.get_style_context().add_class("excel-formula-input")
                card.pack_start(ref_lbl, False, False, 2)
                list_box.pack_start(card, False, False, 0)
            list_box.show_all()

        date_sw.connect("notify::active", _populate_citations)
        _populate_citations()
        dlg.show_all()

        while True:
            resp = dlg.run()
            if resp == Gtk.ResponseType.APPLY:
                txt = format_all_citations(include_access_date=date_sw.get_active())
                cb = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
                cb.set_text(txt, -1)
                cb.store()
                self._set_status("Copied all citation formats to clipboard")
            else:
                break
        dlg.destroy()

    def _on_key_press(self, _w, event) -> bool:
        ctrl = bool(event.state & Gdk.ModifierType.CONTROL_MASK)
        shift = bool(event.state & Gdk.ModifierType.SHIFT_MASK)
        if not ctrl:
            return False
        if event.keyval in (Gdk.KEY_n, Gdk.KEY_N):
            self._on_new_blank_project()
            return True
        if event.keyval in (Gdk.KEY_e, Gdk.KEY_E):
            self._open_export_dialog()
            return True
        if shift and event.keyval in (Gdk.KEY_c, Gdk.KEY_C):
            self._copy_figure_to_clipboard()
            return True
        if shift and event.keyval in (Gdk.KEY_v, Gdk.KEY_V):
            self._on_paste_data_clicked()
            return True
        if event.keyval in (Gdk.KEY_o, Gdk.KEY_O):
            self._on_open_clicked()
            return True
        if event.keyval in (Gdk.KEY_s, Gdk.KEY_S):
            self._on_save_project_clicked()
            return True
        if event.keyval in (Gdk.KEY_q, Gdk.KEY_Q):
            self.close()
            return True
        return False

    def _set_status(self, message: str) -> None:
        self._status_lbl.set_label(message)


class StatLabApplication(Gtk.Application):
    def __init__(self, initial_file: Path | None = None) -> None:
        super().__init__(application_id=__app_id__, flags=Gio.ApplicationFlags.FLAGS_NONE)
        self.initial_file = initial_file
        self.window: StatLabWindow | None = None

    def do_startup(self) -> None:
        Gtk.Application.do_startup(self)
        provider = Gtk.CssProvider()
        provider.load_from_data(STUDIO_CSS)
        screen = Gdk.Screen.get_default()
        if screen is not None and not StatLabWindow._css_loaded:
            Gtk.StyleContext.add_provider_for_screen(
                screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_USER
            )
            StatLabWindow._css_loaded = True

    def do_activate(self) -> None:
        if self.window is None:
            self.window = StatLabWindow(self, initial_file=self.initial_file)
        self.window.show_all()
        self.window._update_stage_visibility()
        self.window.present()


def run_gui(initial_file: Path | None = None) -> int:
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    app = StatLabApplication(initial_file=initial_file)
    return app.run(None)
