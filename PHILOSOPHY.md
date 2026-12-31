# StatLab — Development & Design Philosophy

StatLab is built around one central design tension and its deliberate resolution:

> **Simple enough that a high school or IB student can paste lab data and export a publication-ready graph in under 30 seconds — yet rigorous enough for university labs and academic papers.**

---

## 1. Progressive Disclosure ("Calm by Default, Deep When Needed")

- **Never overwhelm on launch.** The default interface surfaces only the essentials a student actually needs: paste/open data, pick a plain-language graph or test (`Best Fit Line & R²`, `Compare 3+ Groups (ANOVA)`, `Linearize Data`), adjust axis labels/units/uncertainties, toggle graph elements, and polish styling on the **Finalize** tab.
- **Advanced features stay one toggle away, never hidden in obscure menus and never cluttering the default view:**
  - **Graph tab:** `Advanced Options` expands full 26-test catalog, 12 chart types, custom variable/factor overrides, significance alpha, log scales, and IB worst-fit gradient lines.
  - **Finalize tab:** `Advanced Styling` expands custom hex color overrides (data, trendline, error bars, CI band, outliers, background), marker shapes, line/grid dash styles, error-bar cap sizes, and box-frame toggles.
- **Visual toggles over jargon.** Aspect controls live in a contextual **Graph Elements ▾** menu with clean on/off slider switches tailored to the active chart type — only showing controls that actually apply to the selected graph.

---

## 2. Visual-First, Student-Mental-Model Workflow

Three clear top-level stages mirror how real lab reports are written:

1. **Graph** — See your data immediately, run tests, linearize, toggle visual elements, and copy/export.
2. **Data & Results** — Paste, transpose, edit cells with familiar Excel-style formulas (`=AVERAGE(...)`), flag outliers, and inspect clean numeric statistical tables.
3. **Finalize** — Dedicated calm styling studio for colors, fonts, opacity, sizing, and citations without muddying the analysis controls.

### Meet Real-World Lab Data Where It Is
- Students copy tables from Google Sheets, Excel, or LibreOffice in every shape imaginable — horizontal rows, vertical columns, headerless grids, headers with embedded units/uncertainties (`Length (m ± 0.01)`), or replicate-trial tables (`Dose` + `Trial 1..5`).
- StatLab adapts to the user's table instead of forcing tedious reformatting:
  - **2-step Paste Wizard** auto-detects orientation (rows vs. columns) and lets users label IV vs. Trial columns in one click.
  - **One-click Transpose** flips rows ↔ columns cleanly.
  - **Replicate Trials work everywhere** — scatter plots aggregate row-wise Mean ± SD automatically, AND ANOVA / Tukey's HSD / Box / Bar plots automatically pool replicate trials per treatment group instead of comparing trial columns against each other.

---

## 3. Non-Destructive Raw Data & Scientific Rigor

- **Raw measurements stay sacred.** Formula evaluation, outlier exclusion, and live linearization transforms operate on derived views (`resolved_dataset()`, `linearize_xy_arrays()`). Unlinearizing or turning off outlier exclusion always restores the untouched raw measurements cleanly.
- **IB & Publication Precision by Default:**
  - Structured axis metadata supporting both standard parentheses `Name (unit ± Δ)` and **IB Slash notation** `Name / unit (± Δ)`.
  - Independent horizontal (X) and vertical (Y) error-bar controls.
  - First-order calculus (`|f'(v)|·Δv`) and IB half-range (`|f(v+Δv) - f(v-Δv)| / 2`) uncertainty propagation on linearized axes.
  - Linear trendlines extend cleanly to the y-axis and continue out past the data, while axes always maintain breathing room so `x = 0` / `y = 0` treatment groups never collide with or get clipped by axis spines.
- **Honest Numbers, Not Forced Conclusions.** Statistical tests output clean numeric tables, effect sizes (`η²`, `ω²`, Cohen's `d`, Hedges' `g`, Cramér's `V`), 95% CIs, assumption checks (Shapiro-Wilk, Levene, Bartlett) with 1-click non-parametric/Welch alternatives, and visual overlays (`*`, exact `p`, CLD letters) — leaving scientific interpretation to the author.

---

## 4. Performance & Typing Smoothness

- **Typing must feel instant.** Keystrokes in spreadsheet cells, titles, and axis fields never block on full Matplotlib or DOM redraws:
  - Single-cell edits mutate in-place (no full grid rebuilds) with O(1) event delegation.
  - Text controls debounce redraws (140–180 ms).
  - Formula resolution is cached and uses a zero-copy fast path when no `=` formulas exist.
  - Hidden tabs are marked dirty (`_dirty_views`) and rendered lazily only when the user switches to them.

---

## 5. Self-Contained, Offline-First, Cross-Frontend Parity

- **Privacy & Zero Lock-In:** Both the native Linux GTK 3 app and the static Web Studio run 100% locally with zero telemetry, zero accounts, and zero external CDN dependencies.
- **Parity Across Desktop, Web, and CLI:** Features, statistical algorithms, plot geometry, and `.statlab` project files stay in sync across `statlab/` (Python) and `web/` (pure ES modules). A `.statlab` file saved on Linux opens cleanly in the browser and vice versa.
- **No Unnecessary Bloat:** Keep the codebase lean, readable, and modular—eliminate dead/redundant code rather than piling on abstractions.
