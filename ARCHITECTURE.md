# StatLab — System Architecture & Data-Transfer Blueprint

> **Audience:** AI coding agents (cold-start / model handoff) and human contributors.
> **Goal:** Zero reverse engineering. Every module boundary, schema, data-flow pipeline, state machine, invariant, and Desktop ↔ Web mapping is specified verbatim.
> **Repo:** `https://github.com/torstens-doge-empire/StatLab` | **App ID:** `io.github.statlab.StatLab` | **Version:** `1.0.0`

---

## 1. System Topology (Dual-Stack Parity Architecture)

StatLab ships **two functionally equivalent frontends + one headless CLI** sharing a single `.statlab` JSON v1 project schema and mirrored module boundaries:

```
┌────────────────────────────────────────────────────────────────────────────┐
│  1. DESKTOP STUDIO (Linux GTK 3 + Matplotlib + NumPy/SciPy)                │
│     statlab-app / python -m statlab  ──► statlab/cli.py ──► statlab/gui.py │
│       ├─ Tab 1: Graph (Canvas + Live Inspector + Graph Elements popover)   │
│       ├─ Tab 2: Data & Results (ExcelSpreadsheetWidget + Results tables)   │
│       └─ Tab 3: Finalize (Live Canvas + Theme/Colors/Font/Opacity/Style)   │
├────────────────────────────────────────────────────────────────────────────┤
│  2. HEADLESS CLI (Scriptable / Batch / Desktop Integration)                │
│     statlab/cli.py  ──► open | tests | run | linearize | transpose | cite  │
│                         install | uninstall                                │
├────────────────────────────────────────────────────────────────────────────┤
│  3. STATIC WEB STUDIO (100% Client-Side Pure ES Modules, Zero CDN/Build)   │
│     web/index.html + web/styles.css + web/js/*.js                          │
│       ├─ Same 3 tabs: Graph | Data & Results | Finalize                    │
│       ├─ Pure-JS math/stats engine (no SciPy/NumPy)                        │
│       └─ Pure-SVG renderer + Canvas rasterizer + Pure-JS PDF writer        │
└────────────────────────────────────────────────────────────────────────────┘
```

### Runtime Dependencies
- **Desktop/CLI:** Python `>=3.10`, `numpy`, `scipy`, `matplotlib`, PyGObject (`gi` GTK 3.0, Gdk, GLib, Pango). Optional system binaries: `update-desktop-database`, `gtk-update-icon-cache`.
- **Web:** Zero external dependencies, zero bundler, zero CDN. Runs from any static HTTP server (`python3 -m http.server --directory web`).

---

## 2. File & Module Inventory (Parity Map)

| Layer | Desktop Python (`statlab/`) | Lines | Web ES Modules (`web/`) | Lines | Core Responsibility |
|---|---|---|---|---|---|
| Metadata | `statlab/__init__.py` | 7 | `web/js/citations.js` (`STATLAB_META`) | — | `__app_name__`, `__app_id__`, `__version__`, `__author__`, `__repo_url__` |
| Entrypoint | `statlab-app`, `statlab/__main__.py`, `statlab/cli.py` | 500 | `web/index.html` (`<script type="module">`) | 899 | CLI arg dispatch, GTK launch, desktop `.desktop`/icon installer |
| Data Model & IO | `statlab/data_model.py` | 1434 | `web/js/data.js` | 1144 | `Dataset`, `ColumnMeta`, `StatLabProject`, CSV/TSV/JSON/XLSX/Smart-Paste, Paste Wizard engine, `transpose()`, `extract_groups()`, `outlier_cells()`, `apply_layout()`, examples |
| Spreadsheet & Formulas | `statlab/spreadsheet.py` | 977 | `web/js/spreadsheet.js` | 1017 | Excel-style grid (`A1` refs, `SUM/AVERAGE/STDEV/MEDIAN/MIN/MAX/COUNT/SQRT/LN/LOG/ABS/POWER`), `resolve_dataset_formulas()`, undo/redo, batch row/col delete |
| Linearization | `statlab/linearize.py` | 737 | `web/js/linearize.js` | 430 | 11 axis transforms (`none, square, cube, sqrt, inv, inv_sq, inv_sqrt, ln, log10, exp, power`), 9 presets, calculus & IB half-range uncertainty propagation, unit/name derivation, `linearize_dataset()` |
| Stats Engine | `statlab/stats_engine.py` | 1892 | `web/js/stats.js` | 1668 | 26 statistical tests, assumption checks (Shapiro/Levene/Bartlett), Tukey/Games-Howell/Dunn/Holm post-hoc, CLD letters, IB max/min gradients, Markdown/CSV/LaTeX formatters |
| Test Runner | `statlab/runner.py` | 370 | `web/js/stats.js` (`executeTest`) | — | Unified `TEST_CATALOG` (26 `TestSpec`) + `execute_test()` dispatch resolving roles/trials/linearization |
| Plot Engine & Export | `statlab/plot_engine.py` | 1360 | `web/js/plot.js` | 1466 | `PlotConfig` (66 fields), 12 chart types, palettes/themes, axis padding/trendline bounds, sig brackets & CLD overlays, PNG/SVG/PDF/EPS/TIFF/WebP/Clipboard/Batch export |
| Citations | `statlab/citations.py` | 117 | `web/js/citations.js` | 118 | APA 7, MLA 9, Chicago 17, IEEE, BibTeX generator with formal author parser (`Schmole, Torsten`) |
| Main UI Controller | `statlab/gui.py` | 3493 | `web/js/app.js` + `web/styles.css` | 3845 | `StatLabWindow` (96 methods, 3 tabs, debounce/dirty-view scheduler, popovers, dialogs) |
| Wizards | `statlab/paste_wizard.py`, `statlab/wizard.py` | 892 | `web/index.html` + `web/js/app.js` | — | 2-step Paste Wizard (orientation + IV vs trial labeling) and 3-step Statistical Test Advisor |
| Tests & Assets | `tests/test_statlab.py`, `assets/statlab.svg`, `install.sh` | 978 | `web/favicon.svg` | 25 | 28 unit tests (`unittest`) + scalable icons + installer |

---

## 3. Core Data Contracts & Schemas

### 3.1 `ColumnMeta` (`statlab/data_model.py` ↔ `web/js/data.js`)
```python
@dataclass
class ColumnMeta:
    name: str
    unit: str = ""
    uncertainty: str = ""            # e.g. "0.5" or "2%"
    uncertainty_mode: str = "none"   # "none" | "fixed" | "percent"
    role: str = "auto"               # "auto" | "x" | "y" | "x_err" | "y_err" | "trial" | "group" | "series" | "ignore"
```
- `format_axis_label(style)`: `"parens"` → `"Length (m ± 0.01 m)"`; `"ib"` → `"Length / m (± 0.01 m)"`.
- Normalization: `pretty_var_name()` converts `dx`/`delta x` → `Δx`, `dy`/`delta y` → `Δy`.

### 3.2 `Dataset` (`statlab/data_model.py` ↔ `web/js/data.js`)
```python
@dataclass
class Dataset:
    name: str = "Untitled Dataset"
    columns: list[ColumnMeta]        # ordered schema
    rows: list[list[str]]            # ALWAYS string cells (may contain "=..." formulas!)
```
**Key Contract:** `self.dataset` holds **raw cells** (including `=AVERAGE(B1:D1)` formulas). Every statistical test and plot MUST operate on `resolved_dataset = resolve_dataset_formulas(self.dataset)` (cached in `StatLabWindow._resolved_cache` / `state.resolvedDs`).

### 3.3 `PlotConfig` (66 fields; `statlab/plot_engine.py` ↔ `web/js/plot.js`)
Grouped by owner surface:
- **Chart & Labels (12):** `chart_type`, `title`, `subtitle`, `x_label`, `x_unit`, `x_uncertainty`, `x_uncertainty_mode`, `y_label`, `y_unit`, `y_uncertainty`, `y_uncertainty_mode`, `axis_notation` (`"parens"|"ib"`).
- **Error Bars (4):** `x_err_source` (`"none"|"meta"|"column"`), `x_err_col`, `y_err_source` (`"none"|"sd"|"sem"|"ci95"|"half_range"|"meta"|"column"`), `y_err_col`.
- **Element Toggles (12):** `fit_type` (`"none"|"linear"|"poly2"|"poly3"|"exponential"|"power"|"logarithmic"`), `show_fit_line`, `show_error_bars` (legacy compat), `show_x_error_bars`, `show_y_error_bars`, `show_mean`, `show_kde`, `show_legend`, `show_ci_band`, `show_ib_gradients`, `show_residuals`, `show_equation_box`.
- **Linearization (5):** `linearize_x`, `linearize_y`, `linearize_x_power`, `linearize_y_power`, `unc_prop_method` (`"calculus"|"half_range"`).
- **Group Overlays (3):** `show_jitter`, `highlight_outliers`, `sig_overlay` (`"none"|"brackets_stars"|"brackets_p"|"cld"`).
- **Finalize Styling (24):** `theme`, `palette`, `font_family`, `font_size`, `bold_title`, `data_color`, `fit_color`, `error_color`, `ci_color`, `outlier_color`, `bg_color`, `data_alpha`, `line_alpha`, `ci_alpha`, `marker_size`, `line_width`, `marker_style`, `fit_linestyle`, `error_capsize`, `error_linewidth`, `show_box_frame`, `show_grid`, `grid_style`, `grid_alpha`.
- **Scales & Export (6):** `log_x`, `log_y`, `fig_width`, `fig_height`, `export_dpi`, `export_transparent`.
- **Method:** `reset_style()` / `resetPlotStyle(cfg)` resets the 24 styling + 2 log fields while preserving data, chart type, fit, error sources, linearization, and element visibility.

### 3.4 `StatResult` (`statlab/stats_engine.py` ↔ `web/js/stats.js`)
```python
@dataclass
class StatResult:
    test_id: str
    test_name: str
    alpha: float
    metrics: dict[str, str]              # KPI summary cards (3–5 key numbers)
    tables: list[ResultTable]            # title, headers, rows (all strings)
    assumptions: list[AssumptionNotice]  # passed, summary, recommended_test_id, recommended_test_name
    sig_pairs: list[SigPair]             # group_a, group_b, p_value, diff, ci_low, ci_high, significant
    cld_letters: dict[str, str]          # group_name -> "a" | "ab" | "b"
    suggested_plot: str                  # chart_type hint on explicit test switch
    plot_payload: dict[str, Any]         # specialized data: cell_groups, r_matrix/p_matrix, scores/loadings, matrix, ns/powers, ib_gradient, linearize metadata
    apa_line: str = ""
```

### 3.5 `.statlab` Project JSON v1 Schema (Cross-Platform Wire Format)
```json
{
  "version": 1,
  "dataset": { "name": "...", "columns": [ColumnMeta...], "rows": [["..."]] },
  "plot_config": { "...snake_case (Python) or camelCase (Web)..." },
  "analysis_config": { "test_id": "tukey_hsd", "x_col": "...", "y_col": "...", "group_col": "...", "alpha": 0.05 }
}
```
**Serialization Bridge:**
- Python writes `snake_case` via `PlotConfig.to_dict()`; `PlotConfig.from_dict()` accepts `snake_case` and propagates legacy `show_error_bars` to `show_x_error_bars` + `show_y_error_bars`.
- Web (`web/js/app.js` `loadUploadedFile()`) normalizes both `snake_case` and `camelCase` keys when reading `.statlab` files created by the Desktop app.

---

## 4. End-to-End Information Transfer Pipelines

### Pipeline A — Data Ingestion & Paste Wizard
```
Clipboard / File (.csv .tsv .json .xlsx .statlab)
  │
  ├─[Paste Wizard]─► parse_raw_grid(text)
  │                    ├─► detect_paste_orientation(grid)   # "columns" vs "rows" (horizontal tables)
  │                    ├─► extract_paste_items(grid, orientation, has_headers)
  │                    ├─► infer_paste_roles(names, samples) # assigns "x" vs "trial" vs "group" vs "x_err"/"y_err"
  │                    └─► build_dataset_from_paste_wizard() -> (Dataset, layout_hints)
  │
  ├─[File Open]────► load_data_file(path)  # pure-Python zipfile/XML reader for .xlsx
  │
  └─[Transpose]────► dataset.transpose()   # trims blank padding, swaps rows<->cols, resets roles to "auto"
        │
        ▼
  StatLabWindow._load_dataset() / refreshFromDataset()
    1. Invalidate formula cache (_resolved_cache = None / state.resolvedDs = null)
    2. Apply layout_hints -> update PlotConfig + combos (under _syncing = True)
    3. Rebuild spreadsheet grid + mark _dirty_views = {"diagram", "finalize"}
    4. Run active test -> _redraw_plot() (only if current tab is visible)
```

### Pipeline B — Live Spreadsheet Editing & Formula Caching
```
User types in cell (r, c)
  │
  ├─► ExcelSpreadsheetWidget / ExcelSpreadsheet mutates dataset.rows[r][c] IN-PLACE
  │     • No full DOM/GTK grid rebuild on single-cell edit
  │     • Pushes snapshot to undo stack
  │     • Invalidates formula cache (_resolved_cache = None)
  │     • Schedules debounced callback (140–180ms timer; cancels prior pending timer)
  │
  └─► Debounce fires:
        1. resolve_dataset_formulas(dataset)  # cached until next data edit
             • Fast-path: scans for leading "="; if none exist, returns dataset directly (0 copy)
             • Otherwise evaluates Excel formulas across columns/ranges
        2. Single-pass dataset.outlier_cells() updates outlier cell CSS highlight
        3. _run_selected_test() -> _redraw_plot() (deferred if user is on Data tab!)
```

### Pipeline C — Group Extraction Precedence (`extract_groups` / `extractGroups`)
Used by **all** group tests (`anova_oneway`/`tukey_hsd`, `anova_welch`, `anova_rm`, `kruskal`, `friedman`, `ttest_ind`, `ttest_welch`, `mann_whitney`, `descriptives`, `assumptions`), the Test Wizard, and `box`/`violin`/`bar` plots:

```
extract_groups(x_col, group_col, value_col, wide_cols, exclude_outliers)
  │
  ├─ 1. REPLICATE TRIALS TABLE?
  │     Condition: wide_cols is None
  │                AND len(numeric trial_cols [role=="trial"]) >= 2
  │                AND NOT (group_col & value_col where value_col has role=="y" and not in trial_cols)
  │     Label col priority: group_col -> x_col -> role=="x" -> role=="group" -> first non-trial col -> "Group N"
  │     Action: For each row, pool all numeric values across trial_cols under buckets[row_label].
  │             (e.g. Dye Conc 0, 12.5, 25, 50, 100 -> 5 groups of n=5 replicates)
  │
  ├─ 2. LONG (TIDY) FORMAT?
  │     Condition: group_col AND value_col provided
  │     Action: Bucket numeric values of value_col by trimmed string in group_col.
  │
  ├─ 3. EXPLICIT WIDE COLUMNS?
  │     Condition: wide_cols explicitly passed (e.g. CLI --cols)
  │     Action: Each named column becomes one group.
  │
  └─ 4. DEFAULT WIDE FORMAT:
        If >= 2 numeric cols have role=="group": use those;
        Else: all numeric cols excluding role in ("ignore", "x_err", "y_err").
```
*(In every branch, if `exclude_outliers=True` and `len(arr) >= 4`, IQR/Z-score outliers are stripped per group.)*

### Pipeline D — Data Linearization & Uncertainty Propagation
```
PlotConfig.linearize_x / linearize_y  (+ powers + unc_prop_method)
  │
  ├─[Auto-Linearize]─► evaluate_linearization_candidates(x, y)
  │                      Tests 9 presets + raw, ranks by linear R² (with back-transformed original R²),
  │                      writes winning (x_transform, y_transform) into PlotConfig.
  │
  ├─[Unlinearize]────► Resets PlotConfig.linearize_x = "none", linearize_y = "none"
  │                    (AND resets combo/dialog state; preserves raw Dataset untouched!)
  │
  ├─[Apply to Sheet]─► linearize_dataset(dataset, mode="append"|"replace")
  │                      Writes transformed X', Y', ΔX', ΔY' columns directly into Dataset.
  │
  └─[Live Execution]─► linearize_xy_arrays(x, y, dx, dy, x_meta, y_meta)
                         • Filters out-of-domain rows (e.g. x <= 0 for ln/log10/inv/sqrt) -> dropped_count
                         • Propagates uncertainties:
                             - "calculus":   Δf = |f'(v)| · Δv
                             - "half_range": Δf = |f(v + Δv) - f(v - Δv)| / 2
                         • Derives transformed ColumnMeta (e.g. "Period²" with unit "s²")
                         • Consumed identically by BOTH runner.py (pearson/regression/ib_gradient/linearize)
                           AND plot_engine.py / plot.js!
```

### Pipeline E — Statistical Test Execution & Overlay Handoff
```
UI (_run_selected_test / runTest) or CLI (statlab run)
  │
  ▼
execute_test(resolved_ds, test_id, x_col, y_col, group_col, factor_b_col,
             x_err_col, y_err_col, alpha, fit_type, popmean, exclude_outliers,
             linearize_preset, x_transform, y_transform, x_power, y_power, unc_prop)
  │
  ├─► XY tests (pearson, spearman, kendall, regression_fit, ib_gradient, linearize):
  │     _xy_arrays_with_trials() pools row-wise Mean ± SD when trial_cols >= 2 & no explicit Y,
  │     then applies active linearization transforms if set.
  │
  ├─► Group tests (tukey_hsd, anova_welch, anova_rm, kruskal, friedman, ttests, descriptives, assumptions):
  │     _groups() -> dataset.extract_groups(x_col=x_name, ...).
  │
  └─► Returns StatResult:
        ├─► UI Summary Strip (KPI metrics cards + assumption warning badges + 1-click alt test button)
        ├─► Data & Results Tab (formatted tables + Copy CSV / Markdown / LaTeX)
        └─► Stored as self.last_result / state.lastResult ──► passed into render_plot() / renderSVGPlot():
              • sig_pairs + cld_letters -> significance brackets (*, p) or CLD letters on box/violin/bar
              • plot_payload -> cell_groups (2-way ANOVA), r_matrix (heatmap), scores/loadings (PCA),
                                matrix (contingency), ns/powers (power curve)
```

### Pipeline F — Rendering, Axis Bounds & Lazy Multi-Tab Sync
```
Any config / style / data change
  │
  ├─► Mark _dirty_views.update(("diagram", "finalize"))
  ├─► Inspect active tab (cur_view = "diagram" | "data" | "finalize"):
  │     • If "data": STOP (no wasted Matplotlib/SVG render while typing in spreadsheet!)
  │     • If "diagram" or "finalize": render ONLY the visible canvas, discard cur_view from _dirty_views
  └─► On tab switch to "diagram" or "finalize":
        • If target tab in _dirty_views: sync controls + render immediately, then discard from _dirty_views.
```

**Axis Padding & Trendline Geometry Invariants (`plot_engine.py` & `plot.js`):**
- `_linear_trendline_x_bounds(x_min, x_max, log_x)`:
  - `span = (x_max - x_min)` (fallback `max(1.0, |x_min|*0.2)` when zero-span).
  - Right bound: `x_max + 0.14 * span` (continues into open space beyond rightmost point/error bar).
  - Left bound: snaps to `0.0` **only** if `0.06 * span <= x_min <= 2.0 * span` (so trendline hits y-axis at `x = 0` without data colliding). If `0 <= x_min < 0.06 * span` (e.g., control/treatment group at `x = 0`), sets `x_left = -0.08 * span`; if `x_min < 0`, sets `x_left = x_min - 0.08 * span`.
  - Linear trendline, 95% CI band, and IB max/min lines span the entire `[x_left, x_right]` interval.
- Non-linear scatter/line/Q-Q plots: `8%` margin on both X and Y.
- Group plots (`box`, `violin`, `bar`): X limits `[-0.6, n_groups - 0.4]`. Bar charts pad below `0` (`-0.07 * span`) and draw a subtle `y = 0` baseline whenever error bars or jitter dots reach/cross `<= 0.03 * span`.

### Pipeline G — Citations & Desktop Integration
- `statlab/citations.py` & `web/js/citations.js`: `_format_author("Schmole, Torsten")` derives style-specific author strings (`Schmole, T.`, `Schmole, Torsten.`, `T. Schmole`, `Schmole`) and generates APA 7, MLA 9, Chicago 17, IEEE, and BibTeX (with optional access date). Accessible from **Data ▾ → Cite StatLab…**, **Finalize → Cite StatLab…**, and `statlab cite`.
- `statlab/cli.py::_install_desktop()`: symlinks `~/.local/bin/statlab -> statlab-app`, installs scalable SVG to `~/.local/share/icons/hicolor/scalable/apps/io.github.statlab.StatLab.svg`, writes `~/.local/share/applications/io.github.statlab.StatLab.desktop` with `StartupWMClass=io.github.statlab.StatLab` (matching GTK `application_id` for panel pinning), and refreshes desktop/icon caches.

---

## 5. Critical UI State Invariants & Performance Guards

Breaking any of these causes crashes, infinite redraw loops, or typing lag:

1. **Startup & Signal Re-entrancy (`statlab/gui.py`):**
   - `self._ui_ready` is `False` until `_build_header()` and `_build_body()` complete. `_read_cfg_from_inspector()`, `_sync_inspector_from_cfg()`, `_sync_finalize_from_cfg()`, `_redraw_plot()`, and `_run_selected_test()` immediately return if `not self._ui_ready`.
   - `self._syncing = True` MUST wrap programmatic widget updates (`_sync_inspector_from_cfg`, `_sync_finalize_from_cfg`, `_populate_column_combos`, `_populate_chart_and_test_combos`, `_apply_layout_hints`).
   - `_make_combo(..., active_id=...)` sets `active_id` **before** `.connect("changed", cb)` so widget construction never triggers premature callbacks.
2. **GTK Canvas Size Stability (`statlab/gui.py` + `statlab/plot_engine.py`):**
   - Always call `render_plot(..., fig=target_fig, preserve_size=True)` for interactive GTK canvases so Matplotlib does not shrink the figure to `cfg.fig_width x cfg.fig_height` and corrupt Cairo/Agg stride.
   - `_sync_figure_to_canvas_size()` caches `_last_canvas_alloc` / `_last_fin_alloc` to skip redundant resize calls.
3. **Typing Smoothness / Debounce:**
   - Text entries (Title, Subtitle, Axis labels/units/uncertainties) use `_schedule_redraw()` (140–180ms `GLib.timeout_add` / `setTimeout`), never synchronous full redraws per keystroke.
   - `ExcelSpreadsheetWidget` / `ExcelSpreadsheet` updates single cells in-place and delegates events (`web/js/spreadsheet.js` O(1) delegation on `<tbody>`), avoiding full table rebuilds while typing.
4. **Graph Elements Slider Sync:**
   - **Flag Outliers** lives inside **Graph Elements ▾** on the Graph tab AND in the Data & Results toolbar; toggling either updates `plot_cfg.highlight_outliers` and synchronizes both switches under `_syncing`.
   - Small custom switches use `.statlab-mini-switch` (GTK CSS) and `.mini-switch` (Web CSS).
5. **Dual-Tab Finalize Synchronization:**
   - **Graph** tab and **Finalize** tab both mutate the single source of truth `self.plot_cfg` / `state.plotCfg`. Switching between them calls `_sync_inspector_from_cfg()` / `_sync_finalize_from_cfg()` and redraws only if the tab is in `_dirty_views`.

---

## 6. Symbol Quick-Lookup Index (Minimal-Grep Map)

| Need to change… | Desktop file + symbol | Web file + symbol |
|---|---|---|
| Add/edit statistical test | `statlab/stats_engine.py` (`run_*`) + `statlab/runner.py` (`TEST_CATALOG`, `execute_test`) | `web/js/stats.js` (`TEST_CATALOG`, `executeTest`) |
| Change group / trial pooling | `statlab/data_model.py` (`Dataset.extract_groups`) | `web/js/data.js` (`Dataset.extractGroups`) |
| Change Paste Wizard heuristics | `statlab/data_model.py` (`detect_paste_orientation`, `infer_paste_roles`, `build_dataset_from_paste_wizard`) | `web/js/data.js` (`detectPasteOrientation`, `inferPasteRoles`, `buildDatasetFromPasteWizard`) |
| Change linearization / error prop | `statlab/linearize.py` (`linearize_xy_arrays`, `propagate_uncertainty_scalar`, `evaluate_linearization_candidates`) | `web/js/linearize.js` + `web/js/stats.js` (`evaluateLinearizationCandidates`) |
| Change plot rendering / axes / overlays | `statlab/plot_engine.py` (`render_plot`, `_linear_trendline_x_bounds`, `_add_significance_overlays`) | `web/js/plot.js` (`renderSVGPlot`, `linearTrendlineXBounds`) |
| Add/modify Graph Elements toggles | `statlab/gui.py` (`_get_graph_element_specs`, `_on_graph_element_toggled`) | `web/js/app.js` (`getGraphElementSpecs`, `renderGraphElementsMenu`) |
| Add/modify Finalize tab styling | `statlab/plot_engine.py` (`PlotConfig`, `reset_style`) + `statlab/gui.py` (`_build_finalize_view`, `_sync_finalize_from_cfg`, `_apply_finalize_to_cfg`) | `web/js/plot.js` (`defaultPlotConfig`, `resetPlotStyle`) + `web/index.html` + `web/js/app.js` (`syncFinalizeFromCfg`, `applyFinalizeToCfg`) |
| Change citations / author | `statlab/__init__.py` + `statlab/citations.py` | `web/js/citations.js` |
| Change CLI flags or `.desktop` install | `statlab/cli.py` (`_build_parser`, `_install_desktop`, `main`) | N/A |
| Add regression tests | `tests/test_statlab.py` (`unittest.TestCase` subclasses) | Verified via Python DOM-ID + ES-module audit |
