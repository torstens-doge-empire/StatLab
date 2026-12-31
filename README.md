# StatLab

**Live Web Studio:** https://torstens-doge-empire.github.io/StatLab/

A visual-first native Linux desktop studio (GTK 3 + Matplotlib + SciPy), static web app, and CLI for generating **publication-grade graphs with uncertainties** and running **rigorous statistical analyses** — intuitive enough for high school lab reports and **IB Program IAs**, yet deep enough for **academic papers and dissertations**.

---

## Core Highlights

- **Visual-First Graphing & Multi-Format Export**
  - **Title & Axis Labels with Units and `±` Uncertainty:** Structured fields for Label, Unit, and `±` uncertainty in either Parentheses (`Temperature (°C ± 0.5 °C)`) or **IB Slash notation** (`Temperature / °C (± 0.5 °C)`).
  - **Independent X & Y Error Bars:** Fixed `±`, percentage `%`, custom error-bar columns, SD, SEM, 95% CI, or IB Half-Range `(max − min)/2`.
  - **IB Max/Min Gradient (Worst-Fit) Lines:** Automatically plots steepest & shallowest fit lines through error bars and reports `m ± Δm` and `b ± Δb`.
  - **Data Linearization & Uncertainty Propagation:** Transform X and/or Y (`v²`, `v³`, `√v`, `1/v`, `1/v²`, `1/√v`, `ln`, `log₁₀`, `exp`, custom `v^p`) or pick presets (Power Law, Exponential, Logarithmic, Quadratic, Pendulum `y² vs x`, Inverse/Boyle, Inverse-Square, Arrhenius, Lineweaver-Burk) or **Auto-Linearize** by highest $R^2$ — with automatic first-order or IB half-range propagation of `Δx`/`Δy` error bars and unit derivation.
  - **12 Chart Types:** Scatter + Curve Fits (Linear, Poly 2/3, Exponential, Power-Law, Log) + 95% CI Band + Residuals subplot, Box + Jitter, Violin + Jitter, Bar + Error Bars, Line, Histogram + KDE, Q-Q Normality, Tukey/Post-Hoc Mean Difference CI, Correlation Heatmap, PCA Biplot, Contingency Bar, and Power Curve.
  - **Multiple Ways to Export Images:**
    - **Copy Image to Clipboard** (`Ctrl+Shift+C`) for instant paste into Google Docs, LibreOffice Writer, Word, or Slides.
    - **Single Export** (`Ctrl+E`) to **PNG** (150 / 300 / 600 DPI, optional transparent background), **SVG**, **PDF**, **EPS**, and **TIFF**.
    - **One-Click Batch Export** (`PNG + SVG + PDF` simultaneously).
- **Comprehensive Statistics (Clean Numeric Tables, Not Forced Conclusions)**
  - **Descriptives & Lab Tools:** Mean, SD, SEM, 95% CI, Median, IQR, Half-Range, Replicate Trial Aggregator, IQR/Z-score non-destructive outlier flagging.
  - **Assumption Checks:** Shapiro-Wilk normality & Levene/Bartlett variance tests with 1-click **"Run Recommended Alternative"** buttons and a **Test Advisor** wizard.
  - **Group Comparisons:** Student's / Welch's / Paired / One-Sample t-tests, One-Way & Welch's ANOVA, **Tukey's HSD**, Games-Howell, Holm-Bonferroni, Two-Way ANOVA, Repeated-Measures ANOVA, Mann-Whitney U, Wilcoxon, Kruskal-Wallis + Dunn's, Friedman.
  - **Correlation, Regression & Multivariate:** **Pearson's r**, Spearman's ρ, Kendall's τ, Correlation Matrix, Curve Fits, Multiple Linear Regression, Binary Logistic Regression, Chi-Square / Fisher's Exact, Power & Sample Size, and PCA.
  - **Visual Overlays:** Significance brackets (`*`, `**`, `***`, or exact `p`), Compact Letter Display (`a`, `b`, `ab`), and copyable CSV / Markdown / LaTeX tables.
- **Smart Data Input & `.statlab` Projects**
  - Smart paste (`Ctrl+Shift+V`) from Excel, LibreOffice Calc, Google Sheets, CSV, TSV, or plain numbers.
  - Open `.csv`, `.tsv`, `.json`, `.xlsx` (built-in reader), and save/reopen `.statlab` project files preserving data, column uncertainties, and plot styling.

---

## Quick Start

```bash
cd /home/torsten/coding/StatLab

# Launch the GTK 3 desktop studio
./statlab-app

# Install application menu entry and ~/.local/bin/statlab
./install.sh
```

### CLI Examples

```bash
# List all 25 statistical tests
./statlab-app tests

# Run One-Way ANOVA + Tukey's HSD and export 300 DPI PNG + SVG + PDF
./statlab-app run tukey_hsd plants.csv --batch-plot results/plant_growth --sig-overlay cld

# Run IB Max/Min Gradient analysis with IB slash axis labels and export SVG
./statlab-app run ib_gradient spring.csv -x Force -y Extension \
  --x-err-col Δx --y-err-col Δy \
  --notation ib --ib-gradients --plot spring_graph.svg

# Linearize nonlinear data (auto-detect or preset), propagate uncertainties, and export CSV + plot
./statlab-app linearize pendulum.csv -x Length -y Period \
  --x-err-col Δx --y-err-col Δy \
  --preset sqrt_y2 --notation ib --ib-gradients \
  -o pendulum_linearized.csv --plot pendulum_linearized.png

# Compare candidate linearizations and print ranked R² table
./statlab-app run linearize pendulum.csv -x Length -y Period --linearize auto

# Run Pearson's correlation and print a LaTeX table
./statlab-app run pearson heights.csv -x Height -y Weight --format latex
```

---

## Web Version (Static Website Deployment)

A 100% client-side, zero-dependency web version of StatLab lives in [`web/`](web/):

- **Pure HTML / CSS / ES Modules** (`web/index.html`, `web/styles.css`, `web/js/data.js`, `web/js/stats.js`, `web/js/plot.js`, `web/js/app.js`, `web/favicon.svg`) — runs all 25 statistical tests and SVG/PNG/WebP/PDF generation entirely in the browser with full privacy.
- **Compatible `.statlab` project files** with the Linux desktop app.
- **Deploy anywhere** (GitHub Pages, Netlify, Vercel, Cloudflare Pages, or any static host) by publishing the `web/` folder.

### Preview the Web Version Locally

```bash
cd /home/torsten/coding/StatLab
python3 -m http.server 8765 --bind 127.0.0.1 --directory web
# Open http://127.0.0.1:8765/
```

---

## Running Tests

```bash
python3 -m unittest discover -s tests -v
```

---

## Documentation

- [`ARCHITECTURE.md`](ARCHITECTURE.md) — Complete system architecture, schemas, data-transfer pipelines, invariants, and symbol index (for contributors & AI handoff).
- [`PHILOSOPHY.md`](PHILOSOPHY.md) — Product & UX design philosophy (progressive disclosure, student-first workflow, scientific rigor).
- [`DEVELOPMENT.md`](DEVELOPMENT.md) — Development workflow, Desktop ↔ Web parity rules, verification gates, and release process.
- [`CHANGELOG.md`](CHANGELOG.md) — Version history and notable changes.
