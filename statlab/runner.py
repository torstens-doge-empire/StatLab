"""Unified test catalog and runner shared by the StatLab GUI and CLI."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from .data_model import Dataset, try_parse_float
from .linearize import linearize_xy_arrays, resolve_preset_transforms
from .stats_engine import (
    StatResult,
    run_anova_oneway,
    run_anova_rm,
    run_anova_twoway,
    run_anova_welch,
    run_assumptions,
    run_chi2_independence,
    run_correlation,
    run_correlation_matrix,
    run_curve_fit,
    run_descriptives,
    run_friedman,
    run_ib_gradient,
    run_kruskal,
    run_linearization,
    run_logistic_regression,
    run_mann_whitney,
    run_multiple_regression,
    run_pca,
    run_power_analysis,
    run_ttest_1samp,
    run_ttest_ind,
    run_ttest_paired,
    run_wilcoxon,
)


@dataclass(frozen=True)
class TestSpec:
    test_id: str
    name: str
    category: str
    description: str
    default_plot: str


TEST_CATALOG: list[TestSpec] = [
    # Lab & Descriptive
    TestSpec("descriptives", "Descriptive Statistics", "Lab & Descriptives", "Mean, SD, SEM, 95% CI, Median, IQR, Half-Range", "box"),
    TestSpec("ib_gradient", "IB Max/Min Gradient (Worst-Fit)", "Lab & Descriptives", "Best-fit + steepest & shallowest lines through X/Y error bars", "scatter"),
    TestSpec("assumptions", "Assumption Checks (Shapiro & Levene)", "Lab & Descriptives", "Normality and equal-variance checks + Q-Q plot", "qq"),
    # Group Comparisons (Parametric)
    TestSpec("tukey_hsd", "One-Way ANOVA + Tukey's HSD", "Group Comparisons", "3+ groups ANOVA with Tukey pairwise CIs & CLD letters", "box"),
    TestSpec("anova_welch", "Welch's ANOVA + Games-Howell", "Group Comparisons", "Unequal-variance ANOVA with Games-Howell post-hoc", "box"),
    TestSpec("anova_twoway", "Two-Way ANOVA (2 Factors)", "Group Comparisons", "Factor A, Factor B, and A×B interaction (Type II SS)", "box"),
    TestSpec("anova_rm", "Repeated-Measures ANOVA", "Group Comparisons", "Same subjects across 3+ conditions + Holm post-hoc", "box"),
    TestSpec("ttest_ind", "Student's Independent t-Test", "Group Comparisons", "Compare 2 independent group means (equal variance)", "box"),
    TestSpec("ttest_welch", "Welch's Independent t-Test", "Group Comparisons", "Compare 2 independent group means (unequal variance)", "box"),
    TestSpec("ttest_paired", "Paired-Samples t-Test", "Group Comparisons", "Compare 2 matched / before-after columns", "box"),
    TestSpec("ttest_1samp", "One-Sample t-Test", "Group Comparisons", "Compare 1 column against reference mean μ₀", "histogram"),
    # Non-Parametric
    TestSpec("kruskal", "Kruskal-Wallis + Dunn's Post-Hoc", "Non-Parametric", "Non-parametric 3+ group test with Dunn pairwise post-hoc", "violin"),
    TestSpec("mann_whitney", "Mann-Whitney U Test", "Non-Parametric", "Non-parametric comparison of 2 independent groups", "violin"),
    TestSpec("wilcoxon", "Wilcoxon Signed-Rank Test", "Non-Parametric", "Non-parametric paired comparison", "violin"),
    TestSpec("friedman", "Friedman Repeated-Measures", "Non-Parametric", "Non-parametric test across 3+ repeated conditions", "violin"),
    # Correlation & Regression
    TestSpec("pearson", "Pearson's Correlation (r)", "Correlation & Regression", "Linear correlation, 95% CI, R², and scatter fit", "scatter"),
    TestSpec("spearman", "Spearman's Rank Correlation (ρ)", "Correlation & Regression", "Monotonic rank correlation", "scatter"),
    TestSpec("kendall", "Kendall's Tau Correlation (τ)", "Correlation & Regression", "Concordant-pair rank correlation", "scatter"),
    TestSpec("regression_fit", "Curve Fit (Linear / Poly / Exp / Power / Log)", "Correlation & Regression", "Fit trendlines with R², RMSE, and residuals", "scatter"),
    TestSpec("linearize", "Data Linearization & Model Comparison", "Correlation & Regression", "Transform X/Y to linear form with propagated uncertainties & candidate R² ranking", "scatter"),
    TestSpec("multiple_regression", "Multiple Linear Regression", "Correlation & Regression", "Predict Y from multiple numeric X columns", "scatter"),
    TestSpec("logistic_regression", "Binary Logistic Regression", "Correlation & Regression", "Predict binary 0/1 outcome with Odds Ratios", "scatter"),
    TestSpec("corr_matrix", "Correlation Matrix Heatmap", "Correlation & Regression", "All pairwise correlations across numeric columns", "heatmap"),
    # Categorical & Multivariate
    TestSpec("chi2_independence", "Chi-Square / Fisher's Exact", "Categorical & Design", "Association between 2 categorical columns + Cramér's V", "bar_contingency"),
    TestSpec("pca", "Principal Component Analysis (PCA)", "Categorical & Design", "Variance explained, loadings, and PCA biplot", "pca_biplot"),
    TestSpec("power_analysis", "Power & Sample Size Calculator", "Categorical & Design", "Required n and power curve (t-test / ANOVA / Pearson)", "power_curve"),
]

TEST_SPEC_BY_ID: dict[str, TestSpec] = {t.test_id: t for t in TEST_CATALOG}


def execute_test(
    dataset: Dataset,
    test_id: str,
    *,
    x_col: str | None = None,
    y_col: str | None = None,
    group_col: str | None = None,
    factor_b_col: str | None = None,
    x_err_col: str | None = None,
    y_err_col: str | None = None,
    selected_cols: list[str] | None = None,
    alpha: float = 0.05,
    fit_type: str = "linear",
    popmean: float = 0.0,
    exclude_outliers: bool = False,
    power_params: dict[str, Any] | None = None,
    linearize_preset: str | None = None,
    x_transform: str = "none",
    y_transform: str = "none",
    x_power: float = 2.0,
    y_power: float = 2.0,
    unc_prop: str = "calculus",
) -> StatResult:
    """Dispatch `test_id` cleanly on `dataset`."""
    num_cols = dataset.numeric_columns()
    cat_cols = dataset.categorical_columns()
    role_x = dataset.columns_with_role("x")
    role_y = dataset.columns_with_role("y")
    trial_cols = [c for c in dataset.columns_with_role("trial") if c in dataset.col_names()]
    x_name = x_col if x_col in dataset.col_names() else (role_x[0] if role_x else (num_cols[0] if len(num_cols) >= 1 else None))
    y_name = y_col if y_col in dataset.col_names() else (role_y[0] if role_y else (num_cols[1] if len(num_cols) >= 2 else x_name))

    def _xy_arrays_with_trials(want_err: bool = False) -> tuple[str, str, np.ndarray, np.ndarray, np.ndarray | None, np.ndarray | None, Any, Any]:
        """Return (x_label, y_label, xv, yv, dx, dy, x_meta, y_meta), aggregating trial cols when present."""
        from .data_model import ColumnMeta

        use_trials = bool(x_name) and len(trial_cols) >= 2 and not role_y and (y_col is None or y_col in trial_cols)
        if use_trials and x_name:
            xv, yv, yerr_t, _ = dataset.summarize_trials_for_plot(x_name, trial_cols, err_mode="sd")
            xm = dataset.get_meta(x_name)
            ym = ColumnMeta(name=f"Mean ({len(trial_cols)} Trials)", unit=dataset.get_meta(trial_cols[0]).unit)
            dx_a = None
            if want_err:
                if x_err_col and x_err_col in dataset.col_names():
                    dx_a = dataset.paired_numeric_columns([x_name, x_err_col]).get(x_err_col)
                else:
                    dx_a = _meta_error_array(xv, x_name, None, {})
            dy_a = yerr_t if want_err else None
            return x_name, ym.name, xv, yv, dx_a, dy_a, xm, ym

        if not x_name or not y_name:
            raise ValueError("Select numeric X and Y columns.")
        cols = [x_name, y_name]
        if want_err:
            if x_err_col and x_err_col in dataset.col_names():
                cols.append(x_err_col)
            if y_err_col and y_err_col in dataset.col_names():
                cols.append(y_err_col)
        paired = dataset.paired_numeric_columns(list(dict.fromkeys(cols)), exclude_outliers=exclude_outliers)
        xv, yv = paired[x_name], paired[y_name]
        dx_a = _meta_error_array(xv, x_name, x_err_col, paired) if want_err else None
        dy_a = _meta_error_array(yv, y_name, y_err_col, paired) if want_err else None
        return x_name, y_name, xv, yv, dx_a, dy_a, dataset.get_meta(x_name), dataset.get_meta(y_name)

    def _groups() -> dict[str, np.ndarray]:
        if group_col and group_col in dataset.col_names() and y_name:
            return dataset.extract_groups(
                x_col=x_name, group_col=group_col, value_col=y_name, exclude_outliers=exclude_outliers
            )
        if selected_cols:
            cols = [c for c in selected_cols if c in dataset.col_names()]
            return dataset.extract_groups(x_col=x_name, wide_cols=cols, exclude_outliers=exclude_outliers)
        return dataset.extract_groups(x_col=x_name, exclude_outliers=exclude_outliers)

    if test_id == "descriptives":
        return run_descriptives(_groups(), alpha=alpha)

    if test_id == "assumptions":
        return run_assumptions(_groups(), alpha=alpha)

    if test_id == "ttest_1samp":
        target = y_name or x_name
        if not target:
            raise ValueError("Select a numeric column for One-Sample t-Test.")
        return run_ttest_1samp(
            target,
            dataset.numeric_values(target, exclude_outliers=exclude_outliers),
            popmean=popmean,
            alpha=alpha,
        )

    if test_id in ("ttest_ind", "ttest_welch", "mann_whitney"):
        groups = _groups()
        if len(groups) < 2:
            raise ValueError("Select at least 2 numeric groups (or a Group + Value column).")
        names = list(groups.keys())[:2]
        if test_id == "mann_whitney":
            return run_mann_whitney(names[0], groups[names[0]], names[1], groups[names[1]], alpha=alpha)
        return run_ttest_ind(
            names[0], groups[names[0]], names[1], groups[names[1]],
            equal_var=(test_id == "ttest_ind"), alpha=alpha,
        )

    if test_id in ("ttest_paired", "wilcoxon"):
        if not x_name or not y_name or x_name == y_name:
            if len(num_cols) >= 2:
                x_name, y_name = num_cols[0], num_cols[1]
            else:
                raise ValueError("Paired test requires 2 distinct numeric columns.")
        paired = dataset.paired_numeric_columns([x_name, y_name], exclude_outliers=exclude_outliers)
        if test_id == "wilcoxon":
            return run_wilcoxon(x_name, paired[x_name], y_name, paired[y_name], alpha=alpha)
        return run_ttest_paired(x_name, paired[x_name], y_name, paired[y_name], alpha=alpha)

    if test_id in ("tukey_hsd", "anova_oneway"):
        return run_anova_oneway(_groups(), alpha=alpha, posthoc="tukey")

    if test_id == "anova_welch":
        return run_anova_welch(_groups(), alpha=alpha)

    if test_id == "anova_rm":
        return run_anova_rm(_groups(), alpha=alpha)

    if test_id == "kruskal":
        return run_kruskal(_groups(), alpha=alpha)

    if test_id == "friedman":
        return run_friedman(_groups(), alpha=alpha)

    if test_id == "anova_twoway":
        fa_col = group_col if group_col in dataset.col_names() else (cat_cols[0] if len(cat_cols) >= 1 else None)
        fb_col = factor_b_col if factor_b_col in dataset.col_names() else (cat_cols[1] if len(cat_cols) >= 2 else None)
        val_col = y_name or (num_cols[0] if num_cols else None)
        if not fa_col or not fb_col or not val_col:
            raise ValueError("Two-Way ANOVA needs 2 categorical factor columns and 1 numeric value column.")
        ia, ib, iy = dataset.col_index(fa_col), dataset.col_index(fb_col), dataset.col_index(val_col)
        fa, fb, yv = [], [], []
        for row in dataset.rows:
            a = (row[ia] if ia < len(row) else "").strip()
            b = (row[ib] if ib < len(row) else "").strip()
            v = try_parse_float(row[iy] if iy < len(row) else "")
            if a and b and v is not None:
                fa.append(a)
                fb.append(b)
                yv.append(v)
        return run_anova_twoway(fa, fb, np.array(yv, dtype=float), factor_a_name=fa_col, factor_b_name=fb_col, alpha=alpha)

    def _meta_error_array(vals: np.ndarray, col_name: str, err_col: str | None, paired_map: dict[str, np.ndarray]) -> np.ndarray | None:
        if err_col and err_col in paired_map:
            return np.abs(paired_map[err_col])
        meta = dataset.get_meta(col_name)
        if meta.uncertainty_mode == "none" or not meta.uncertainty.strip():
            return None
        num = meta.numeric_uncertainty()
        if num is None:
            return None
        if meta.uncertainty_mode == "percent" or meta.uncertainty.strip().endswith("%"):
            return np.abs(vals) * (num / 100.0)
        return np.full(len(vals), num, dtype=float)

    tx_eff, ty_eff = resolve_preset_transforms(
        None if linearize_preset == "auto" else linearize_preset,
        x_transform if x_transform != "none" else None,
        y_transform if y_transform != "none" else None,
    )

    if test_id == "linearize":
        xn, yn, xv, yv, dx_arr, dy_arr, xm, ym = _xy_arrays_with_trials(want_err=True)
        auto_sel = linearize_preset == "auto" or (
            linearize_preset is None and tx_eff == "none" and ty_eff == "none"
        )
        if linearize_preset == "none":
            auto_sel = False
            tx_eff = "none"
            ty_eff = "none"
        return run_linearization(
            xn,
            xv,
            yn,
            yv,
            x_transform=tx_eff,
            y_transform=ty_eff,
            x_power=x_power,
            y_power=y_power,
            dx=dx_arr,
            dy=dy_arr,
            x_meta=xm,
            y_meta=ym,
            unc_method=unc_prop,
            auto_select=auto_sel,
            alpha=alpha,
        )

    if test_id in ("pearson", "spearman", "kendall"):
        xn_lbl, yn_lbl, xv, yv, _, _, xm, ym = _xy_arrays_with_trials(want_err=False)
        if tx_eff != "none" or ty_eff != "none":
            lxy = linearize_xy_arrays(
                xv, yv,
                x_transform=tx_eff, y_transform=ty_eff,
                x_power=x_power, y_power=y_power,
                x_meta=xm, y_meta=ym,
                unc_method=unc_prop,
            )
            xv, yv = lxy.x, lxy.y
            xn_lbl, yn_lbl = lxy.x_meta.name, lxy.y_meta.name
        return run_correlation(xn_lbl, xv, yn_lbl, yv, method=test_id, alpha=alpha)

    if test_id == "regression_fit":
        xn_lbl, yn_lbl, xv, yv, _, _, xm, ym = _xy_arrays_with_trials(want_err=False)
        if tx_eff != "none" or ty_eff != "none":
            lxy = linearize_xy_arrays(
                xv, yv,
                x_transform=tx_eff, y_transform=ty_eff,
                x_power=x_power, y_power=y_power,
                x_meta=xm, y_meta=ym,
                unc_method=unc_prop,
            )
            xv, yv = lxy.x, lxy.y
            xn_lbl, yn_lbl = lxy.x_meta.name, lxy.y_meta.name
        return run_curve_fit(xn_lbl, xv, yn_lbl, yv, fit_type=fit_type or "linear", alpha=alpha)

    if test_id == "ib_gradient":
        xn_lbl, yn_lbl, xv, yv, dx_arr, dy_arr, xm, ym = _xy_arrays_with_trials(want_err=True)
        if tx_eff != "none" or ty_eff != "none":
            lxy = linearize_xy_arrays(
                xv, yv,
                x_transform=tx_eff, y_transform=ty_eff,
                x_power=x_power, y_power=y_power,
                dx=dx_arr, dy=dy_arr,
                x_meta=xm, y_meta=ym,
                unc_method=unc_prop,
            )
            xv, yv = lxy.x, lxy.y
            dx_arr, dy_arr = lxy.dx, lxy.dy
            xn_lbl, yn_lbl = lxy.x_meta.name, lxy.y_meta.name
        dx: np.ndarray | float = dx_arr if dx_arr is not None else 0.0
        dy: np.ndarray | float = dy_arr if dy_arr is not None else 0.0
        return run_ib_gradient(xn_lbl, xv, yn_lbl, yv, dx=dx, dy=dy, alpha=alpha)

    if test_id == "corr_matrix":
        cols = [c for c in (selected_cols or num_cols) if c in dataset.col_names()]
        paired = dataset.paired_numeric_columns(cols, exclude_outliers=exclude_outliers)
        return run_correlation_matrix(paired, alpha=alpha)

    if test_id == "multiple_regression":
        if not y_name:
            raise ValueError("Select a numeric Y target column.")
        preds = [c for c in (selected_cols or num_cols) if c != y_name and c in dataset.col_names()]
        if not preds:
            raise ValueError("Multiple regression needs at least 1 numeric predictor column besides Y.")
        paired = dataset.paired_numeric_columns([y_name] + preds, exclude_outliers=exclude_outliers)
        return run_multiple_regression(y_name, paired[y_name], {p: paired[p] for p in preds}, alpha=alpha)

    if test_id == "logistic_regression":
        if not y_name:
            raise ValueError("Select a binary (0/1) numeric Y target column.")
        preds = [c for c in (selected_cols or num_cols) if c != y_name and c in dataset.col_names()]
        if not preds:
            raise ValueError("Logistic regression needs at least 1 numeric predictor column besides Y.")
        paired = dataset.paired_numeric_columns([y_name] + preds, exclude_outliers=exclude_outliers)
        return run_logistic_regression(y_name, paired[y_name], {p: paired[p] for p in preds}, alpha=alpha)

    if test_id == "chi2_independence":
        ca = group_col if group_col in dataset.col_names() else (cat_cols[0] if len(cat_cols) >= 1 else None)
        cb = factor_b_col if factor_b_col in dataset.col_names() else (cat_cols[1] if len(cat_cols) >= 2 else None)
        if not ca or not cb:
            raise ValueError("Chi-Square requires 2 categorical columns.")
        return run_chi2_independence(ca, dataset.raw_column(ca), cb, dataset.raw_column(cb), alpha=alpha)

    if test_id == "pca":
        cols = [c for c in (selected_cols or num_cols) if c in dataset.col_names()]
        paired = dataset.paired_numeric_columns(cols, exclude_outliers=exclude_outliers)
        return run_pca(paired, alpha=alpha)

    if test_id == "power_analysis":
        pp = power_params or {}
        return run_power_analysis(
            test_type=str(pp.get("test_type", "ttest_ind")),
            effect_size=float(pp.get("effect_size", 0.5)),
            alpha=alpha,
            target_power=float(pp.get("target_power", 0.80)),
            n_groups=int(pp.get("n_groups", 3)),
        )

    raise ValueError(f"Unknown test ID: {test_id}")
