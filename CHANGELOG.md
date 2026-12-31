# Changelog

All notable changes to **StatLab** are documented in this file.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and Semantic Versioning.

---

## [Unreleased]

### Added
- **Live GitHub Pages website** (`https://torstens-doge-empire.github.io/StatLab/`) deployed automatically from `web/` via `.github/workflows/pages.yml`.
- Engineering documentation suite: [`ARCHITECTURE.md`](ARCHITECTURE.md) (complete system architecture, schemas, and data-transfer pipelines), [`PHILOSOPHY.md`](PHILOSOPHY.md), [`DEVELOPMENT.md`](DEVELOPMENT.md), and [`CHANGELOG.md`](CHANGELOG.md).

### Changed
- **Citation links point directly to the live website:** Updated APA 7, MLA 9, Chicago 17, IEEE, and BibTeX citations across Desktop, Web, and CLI to reference `https://torstens-doge-empire.github.io/StatLab/`.

### Fixed
- **Replicate-trial tables in ANOVA & group comparisons** (`affac52`): `Dataset.extract_groups()` (Python) and `Dataset.extractGroups()` (Web) now pool `trial` columns row-wise by the IV/group label column (e.g., Dye Concentration `0, 12.5, 25, 50, 100` across `Trial 1..5`) instead of comparing trial columns against each other and the IV column. Fixed across `runner.py`, `plot_engine.py`, `wizard.py`, `web/js/stats.js`, `web/js/plot.js`, and `web/js/app.js`, with regression test `test_anova_and_box_plot_on_replicate_trial_rows`.
- **Axis breathing room for `x = 0` / `y = 0` treatment groups** (`e4b5d45`): Updated `_linear_trendline_x_bounds()` and `linearTrendlineXBounds()` so data points, error bars, trial dots, and outlier rings at `x = 0` (or near `0`) receive an 8% left margin instead of overlapping the y-axis spine, while the linear trendline still spans edge-to-edge through `0` and beyond the data. Added matching margins to non-linear scatter/line/Q-Q plots, group X bounds `[-0.6, n - 0.4]`, and bar-chart `y = 0` baseline padding when jitter/error bars reach zero. Added regression test `test_zero_treatment_group_does_not_overlap_axes`.

### Changed
- **Formal academic author formatting in citations** (`e23bc43`): Updated default citation author from GitHub handle to `Schmole, Torsten` with style-specific formatting (`Schmole, T.` in APA 7; `Schmole, Torsten.` in MLA 9 & Chicago 17; `T. Schmole` in IEEE; `author = {Schmole, Torsten}` in BibTeX; `(Schmole, ...)` in-text).

---

## [1.0.0] — 2026-12-29 (`c9fa90e`)

Initial public release of StatLab (`https://github.com/torstens-doge-empire/StatLab`) across Linux GTK 3 Desktop, Static Web Studio, and Headless CLI.

### Added
- **Visual-First 3-Tab Studio (Desktop GTK 3 & Pure-JS Web):**
  - **Graph Tab:** Live interactive Matplotlib / SVG canvas, plain-language student mode with progressive `Advanced Options` disclosure, contextual **Graph Elements ▾** popover with custom mini slider switches (including consolidated `Flag Outliers`), and 1-click Copy / Export / Batch Export (`PNG`, `SVG`, `PDF`, `EPS`, `TIFF`, `WebP`).
  - **Data & Results Tab:** Excel-style editable spreadsheet with formula evaluation (`=SUM`, `=AVERAGE`, `=STDEV`, `=MEDIAN`, `=SQRT`, `=LN`, `=LOG`, `=POWER`, etc.), undo/redo, batch row/column deletion, non-destructive outlier highlighting, KPI summary strip, assumption notices with 1-click recommended alternatives, and copyable CSV / Markdown / LaTeX result tables.
  - **Finalize Tab:** Dedicated styling studio with live preview for Theme & Color Palette, Font & Text sizing, Opacity & Element Sizing, `Reset Style`, and `Advanced Styling` (per-element hex colors, marker shapes, line/grid dash styles, error-bar caps, and full box frame).
- **26 Statistical Tests & 12 Chart Types:**
  - Descriptives, IB Max/Min Gradient (Worst-Fit), Assumption Checks (Shapiro-Wilk, Levene, Bartlett), Student's / Welch's / Paired / One-Sample t-tests, One-Way ANOVA + Tukey's HSD, Welch's ANOVA + Games-Howell, Two-Way ANOVA, Repeated-Measures ANOVA, Kruskal-Wallis + Dunn's, Mann-Whitney U, Wilcoxon, Friedman, Pearson / Spearman / Kendall, Curve Fits, Data Linearization & Model Comparison, Multiple & Binary Logistic Regression, Correlation Matrix Heatmap, Chi-Square / Fisher's Exact, PCA Biplot, and Power & Sample Size Calculator.
- **Data Linearization & Uncertainty Propagation:**
  - 11 axis transforms (`none`, `square`, `cube`, `sqrt`, `inv`, `inv_sq`, `inv_sqrt`, `ln`, `log10`, `exp`, custom `power`), 9 physics/chemistry/biology presets, **Auto-Linearize** ranked by $R^2$, clean **Unlinearize** back to raw data, and calculus vs. IB half-range propagation of `Δx`/`Δy` uncertainties and derived units.
- **Smart Data Input, Transpose & Paste Wizard:**
  - 2-step Paste Wizard with automatic horizontal/vertical orientation detection and IV vs. Replicate Trial column labeling, 1-click table Transpose, built-in `.xlsx`/`.csv`/`.tsv`/`.json` import, and cross-compatible `.statlab` project files.
- **Independent Horizontal & Vertical Error Bars:**
  - Separate X and Y error-bar toggles and sources (`none`, `meta` fixed/percent, custom column, SD, SEM, 95% CI, IB half-range).
- **Automatic Citation Generator:**
  - Built-in APA 7, MLA 9, Chicago 17, IEEE, and BibTeX generator with live access-date toggle and 1-click Copy / Copy In-Text / Copy All Formats buttons (Desktop, Web, and `statlab cite` CLI).
- **Linear Trendline Geometry:**
  - Linear trendlines, 95% CI bands, and IB worst-fit lines extend cleanly to the y-axis and continue beyond data points into open space.
- **Linux Desktop Integration:**
  - `./statlab-app install` / `./install.sh` installs `~/.local/bin/statlab`, scalable SVG icon, and pinnable `io.github.statlab.StatLab.desktop` launcher with matching `StartupWMClass`.

### Performance
- Deferred rendering for hidden tabs (`_dirty_views`), 140–180 ms text-input redraw debouncing, cached formula resolution with zero-copy fast path, in-place single-cell spreadsheet edits, O(1) Web spreadsheet event delegation, and single-pass `outlier_cells()` detection.

### Fixed
- Resolved GTK startup `AttributeError: 'StatLabWindow' object has no attribute '_subtitle_entry'` via `_make_combo(..., active_id=...)` pre-connection initialization, `self._syncing` construction guards, and `self._ui_ready` readiness gates.
- Resolved unlinearizing edge cases where transform state could persist after resetting to raw data.
