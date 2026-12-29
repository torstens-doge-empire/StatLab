# StatLab — Design Specification

## Core Vision
**StatLab** is a visual-first Linux desktop & CLI application for turning raw data into **publication-grade graphs** and **rigorous statistical analyses**.
- **Intuitive enough** for high school lab reports and **IB Program IAs** (Physics, Chemistry, Biology): structured titles & axis labels with units and `±` uncertainty, independent X & Y error bars, IB max/min gradient (worst-fit) lines, replicate/trial aggregation, and guided test recommendations.
- **Rigorous enough** for **academic papers and dissertations**: full parametric, non-parametric, multi-factor ANOVA, post-hoc, regression, categorical, power, and PCA analyses, with multi-format high-DPI image export (`PNG`, `SVG`, `PDF`, `EPS`, `TIFF`, clipboard, and batch export).
- **Numbers, not forced prose:** statistical tests output clean numeric tables, effect sizes, 95% CIs, and visual plot overlays (significance brackets, Compact Letter Display, regression/gradient annotations) so authors remain in control of their own conclusions.

## Architecture
- `statlab/data_model.py` — Smart paste parser (CSV/TSV/whitespace/Excel), wide & long/tidy format detection, pure-Python `.xlsx`/`.csv`/`.tsv`/`.json` import, editable grid model, non-destructive IQR/Z-score outlier flagging, replicate/trial aggregator, `.statlab` project persistence, built-in IB & research example datasets.
- `statlab/stats_engine.py` — Pure `numpy`/`scipy` engine covering Descriptives, Assumption Checks (Shapiro-Wilk, Levene, Bartlett), t-tests, One-Way/Welch/Two-Way/Repeated-Measures ANOVA, Tukey's HSD, Dunnett, Games-Howell, Bonferroni/Holm, Mann-Whitney, Wilcoxon, Kruskal-Wallis + Dunn's, Friedman, Pearson/Spearman/Kendall + Correlation Matrix, Linear/Curve Fits + IB Max/Min Gradients, Multiple & Logistic Regression, Chi-Square/Fisher/Proportions, Power/Sample Size, and PCA.
- `statlab/plot_engine.py` — Matplotlib publication engine with structured `Name (unit ± Δ)` and IB slash `Name / unit (± Δ)` axis formatting, X & Y error bars, IB worst-fit lines, curve fits + 95% CI bands + residuals, box/violin/bar/line/scatter/histogram/Q-Q/heatmap/PCA plots, significance brackets & CLD letters, colorblind-safe palettes, Light/Dark/Publication-White themes, and multi-format export (`PNG`, `SVG`, `PDF`, `EPS`, `TIFF`, clipboard, batch).
- `statlab/gui.py` — Visual-first 3-pane GTK 3 desktop studio with embedded interactive Matplotlib canvas, live Plot & Export Inspector, editable spreadsheet grid, Test Navigator, Assumption Advisor, and Test Chooser wizard.
- `statlab/cli.py` — Full headless CLI (`statlab plot`, `statlab stats`, `statlab open`) + desktop integration (`./install.sh`).
