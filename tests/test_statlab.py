"""Comprehensive verification tests for StatLab statistics, plots, exports, and data model."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import matplotlib
import numpy as np
from scipy import stats

matplotlib.use("Agg")

from statlab.cli import main as cli_main
from statlab.data_model import (
    ColumnMeta,
    Dataset,
    StatLabProject,
    aggregate_replicates,
    build_dataset_from_paste_wizard,
    describe_variable,
    detect_paste_orientation,
    extract_paste_items,
    get_example_datasets,
    infer_paste_roles,
    parse_raw_grid,
    parse_raw_text,
    pretty_var_name,
)
from statlab.linearize import (
    detect_best_linearization,
    evaluate_linearization_candidates,
    format_transformed_meta,
    linearize_dataset,
    linearize_xy_arrays,
    propagate_uncertainty_scalar,
    transform_axis_values,
)
from statlab.plot_engine import (
    PlotConfig,
    export_batch,
    export_figure,
    figure_to_png_bytes,
    render_plot,
)
from statlab.runner import execute_test
from statlab.spreadsheet import col_index_to_letter, evaluate_formula, resolve_dataset_formulas
from statlab.stats_engine import (
    compute_cld,
    compute_ib_max_min_gradients,
    run_anova_oneway,
    run_anova_rm,
    run_anova_twoway,
    run_anova_welch,
    run_chi2_independence,
    run_correlation,
    run_correlation_matrix,
    run_curve_fit,
    run_friedman,
    run_kruskal,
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


class TestDataModelAndUncertaintyLabels(unittest.TestCase):
    def test_axis_label_formatting_parens_and_ib(self) -> None:
        col = ColumnMeta(name="Temperature", unit="°C", uncertainty="0.5", uncertainty_mode="fixed")
        self.assertEqual(col.format_axis_label("parens"), "Temperature (°C ± 0.5 °C)")
        self.assertEqual(col.format_axis_label("ib"), "Temperature / °C (± 0.5 °C)")

        pct = ColumnMeta(name="Voltage", unit="V", uncertainty="2", uncertainty_mode="percent")
        self.assertEqual(pct.format_axis_label("parens"), "Voltage (V, ± 2%)")
        self.assertEqual(pct.format_axis_label("ib"), "Voltage / V (± 2%)")

    def test_smart_paste_parses_headers_with_uncertainty(self) -> None:
        raw = "Mass / g (± 0.01 g)\tExtension (cm ± 0.2 cm)\n10\t2.1\n20\t4.3\n30\t6.2\n"
        ds = parse_raw_text(raw)
        self.assertEqual(len(ds.columns), 2)
        self.assertEqual(ds.columns[0].name, "Mass")
        self.assertEqual(ds.columns[0].unit, "g")
        self.assertEqual(ds.columns[0].uncertainty, "0.01")
        self.assertEqual(ds.columns[1].name, "Extension")
        self.assertEqual(ds.columns[1].unit, "cm")
        self.assertEqual(ds.columns[1].uncertainty, "0.2")
        self.assertEqual(len(ds.rows), 3)

    def test_replicate_aggregator_and_project_roundtrip(self) -> None:
        examples = get_example_datasets()
        enz = examples["IB Chemistry: Enzyme Rate Trials (Replicate Aggregator)"]
        proc = aggregate_replicates(
            enz, "Temperature", ["Trial 1", "Trial 2", "Trial 3", "Trial 4", "Trial 5"], instrumental_unc=0.02
        )
        self.assertEqual(len(proc.rows), 5)
        self.assertIn("Half-Range", proc.col_names())
        self.assertIn("Combined ±", proc.col_names())

        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "test.statlab"
            proj = StatLabProject(dataset=proc, plot_config=PlotConfig(axis_notation="ib").to_dict())
            proj.save(p)
            loaded = StatLabProject.load(p)
            self.assertEqual(loaded.dataset.col_names(), proc.col_names())
            self.assertEqual(loaded.plot_config["axis_notation"], "ib")

    def test_excel_formula_evaluation_and_resolution(self) -> None:
        self.assertEqual(col_index_to_letter(0), "A")
        self.assertEqual(col_index_to_letter(25), "Z")
        self.assertEqual(col_index_to_letter(26), "AA")
        ds = Dataset(
            name="Formula Test",
            columns=[ColumnMeta("X"), ColumnMeta("Y"), ColumnMeta("Doubled")],
            rows=[
                ["10", "2", "=A1*2+B1"],
                ["20", "4", "=A2*2+B2"],
                ["=SUM(A1:A2)", "=AVERAGE(B1:B2)", "=STDEV(A1:A2)"],
            ],
        )
        self.assertEqual(evaluate_formula("=A1*2+B1", ds), "22")
        self.assertEqual(evaluate_formula("=SUM(A1:A2)", ds), "30")
        self.assertEqual(evaluate_formula("=AVERAGE(B1:B2)", ds), "3")
        resolved = resolve_dataset_formulas(ds)
        self.assertEqual(resolved.rows[0][2], "22")
        self.assertEqual(resolved.rows[2][0], "30")
        self.assertEqual(resolved.rows[2][1], "3")

    def test_delta_symbol_normalization_and_variable_blurbs(self) -> None:
        self.assertEqual(pretty_var_name("Delta_x"), "Δx")
        self.assertEqual(pretty_var_name("deltay_"), "Δy")
        self.assertEqual(pretty_var_name("delta_T"), "ΔT")
        self.assertEqual(describe_variable("Δx", "x_err"), "Horizontal error bars (Δx)")
        self.assertEqual(describe_variable("deltay_", "y_err"), "Vertical error bars (Δy)")
        self.assertEqual(describe_variable("Force", "x"), "Horizontal axis independent variable")
        ds = parse_raw_text("Force,Extension,deltax_,deltay_\n1,2,0.1,0.2\n2,4,0.1,0.2\n")
        self.assertEqual(ds.col_names(), ["Force", "Extension", "Δx", "Δy"])


class TestStatisticalEngine(unittest.TestCase):
    def test_pearson_anova_tukey_and_cld(self) -> None:
        x = np.array([1.0, 2.0, 3.0, 4.0, 5.0, 6.0])
        y = np.array([2.1, 3.9, 6.2, 8.0, 10.1, 11.9])
        res_p = run_correlation("X", x, "Y", y, method="pearson")
        expected_r, _ = stats.pearsonr(x, y)
        self.assertAlmostEqual(res_p.plot_payload["r"], expected_r, places=6)

        g1 = np.array([4.1, 4.3, 4.0, 4.2, 4.4])
        g2 = np.array([4.2, 4.5, 4.1, 4.3, 4.4])
        g3 = np.array([8.1, 8.4, 7.9, 8.2, 8.5])
        res_a = run_anova_oneway({"A": g1, "B": g2, "C": g3}, posthoc="tukey")
        self.assertEqual(len(res_a.sig_pairs), 3)
        # C should be significantly different from A and B; A and B should share a CLD letter
        self.assertEqual(res_a.cld_letters["A"], res_a.cld_letters["B"])
        self.assertNotEqual(res_a.cld_letters["C"], res_a.cld_letters["A"])

    def test_ib_max_min_gradient(self) -> None:
        x = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
        y = np.array([2.0, 4.0, 6.0, 8.0, 10.0])
        g = compute_ib_max_min_gradients(x, y, dx=0.1, dy=0.2)
        self.assertAlmostEqual(g["m_best"], 2.0, places=6)
        self.assertGreater(g["m_max"], g["m_best"])
        self.assertLess(g["m_min"], g["m_best"])
        self.assertGreater(g["dm"], 0.0)

    def test_all_advanced_and_nonparametric_tests(self) -> None:
        examples = get_example_datasets()
        # Two-Way ANOVA
        res_2w = execute_test(examples["Two-Way ANOVA: Supplement & Dose"], "anova_twoway")
        self.assertEqual(len(res_2w.tables), 2)

        # Paired t-test & Wilcoxon
        paired_ds = examples["Paired t-test / Wilcoxon: Pre vs Post Training"]
        res_pt = execute_test(paired_ds, "ttest_paired")
        res_wx = execute_test(paired_ds, "wilcoxon")
        self.assertIn("t", res_pt.metrics)
        self.assertIn("W", res_wx.metrics)

        # Welch ANOVA, Kruskal-Wallis + Dunn, RM-ANOVA, Friedman
        pg = examples["One-Way ANOVA & Tukey's HSD: Plant Growth"]
        for tid in ("anova_welch", "kruskal", "anova_rm", "friedman", "descriptives", "assumptions"):
            r = execute_test(pg, tid)
            self.assertGreaterEqual(len(r.tables), 1)

        # Correlation matrix, PCA, Multiple Regression
        env = examples["Correlation Matrix & PCA: Environmental Sensors"]
        self.assertEqual(execute_test(env, "corr_matrix").suggested_plot, "heatmap")
        self.assertEqual(execute_test(env, "pca").suggested_plot, "pca_biplot")
        self.assertIn("R²", execute_test(env, "multiple_regression").metrics)

        # Chi-Square
        chi_ds = examples["Chi-Square Contingency: Study Method vs Outcome"]
        res_chi = execute_test(chi_ds, "chi2_independence")
        self.assertIn("Cramér's V", res_chi.metrics)

        # Logistic regression & Power analysis & Curve fits
        x_log = np.linspace(-3, 3, 20)
        y_log = np.array([0] * 10 + [1] * 10, dtype=float)
        res_log = run_logistic_regression("Pass", y_log, {"Score": x_log})
        self.assertIn("Accuracy", res_log.metrics)

        res_pw = run_power_analysis("anova", effect_size=0.4, n_groups=3)
        self.assertIn("Required n", res_pw.metrics)

        for fit in ("linear", "poly2", "exponential", "power", "logarithmic"):
            rf = run_curve_fit("X", np.array([1.0, 2.0, 3.0, 4.0, 5.0]), "Y", np.array([2.0, 5.0, 10.0, 17.0, 26.0]), fit_type=fit)
            self.assertIn("R²", rf.metrics)


class TestVisualPlotAndMultiFormatExport(unittest.TestCase):
    def test_multi_format_image_export_and_batch(self) -> None:
        examples = get_example_datasets()
        hooke = examples["IB Physics: Hooke's Law (X/Y Uncertainties & Worst-Fit)"]
        res = execute_test(hooke, "ib_gradient", x_col="Force", y_col="Extension", x_err_col="Δx", y_err_col="Δy")
        cfg = PlotConfig(
            chart_type="scatter",
            title="Hooke's Law Investigation",
            axis_notation="ib",
            x_err_source="column",
            x_err_col="Δx",
            y_err_source="column",
            y_err_col="Δy",
            fit_type="linear",
            show_ib_gradients=True,
            show_residuals=True,
        )
        fig = render_plot(hooke, cfg, x_col="Force", y_col="Extension", stat_result=res)

        png_bytes = figure_to_png_bytes(fig, dpi=150)
        self.assertTrue(png_bytes.startswith(b"\x89PNG"))

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "hooke_graph"
            saved = export_batch(fig, base, ("png", "svg", "pdf"), dpi=300)
            self.assertEqual(len(saved), 3)
            for p in saved:
                self.assertTrue(p.exists() and p.stat().st_size > 1000)

            eps_path = export_figure(fig, Path(tmp) / "hooke.eps", fmt="eps")
            self.assertTrue(eps_path.exists() and eps_path.stat().st_size > 500)

    def test_anova_tukey_box_cld_and_heatmap_plots(self) -> None:
        examples = get_example_datasets()
        pg = examples["One-Way ANOVA & Tukey's HSD: Plant Growth"]
        res = execute_test(pg, "tukey_hsd")
        for ctype in ("box", "violin", "bar", "tukey_ci", "histogram", "qq"):
            fig = render_plot(pg, PlotConfig(chart_type=ctype, sig_overlay="cld"), stat_result=res)
            self.assertGreater(len(figure_to_png_bytes(fig, dpi=100)), 500)

        env = examples["Correlation Matrix & PCA: Environmental Sensors"]
        for ctype, tid in (("heatmap", "corr_matrix"), ("pca_biplot", "pca")):
            r = execute_test(env, tid)
            fig = render_plot(env, PlotConfig(chart_type=ctype), stat_result=r)
            self.assertGreater(len(figure_to_png_bytes(fig, dpi=100)), 500)

    def test_preserve_size_keeps_fullscreen_dimensions_on_notation_switch(self) -> None:
        from matplotlib.figure import Figure

        examples = get_example_datasets()
        hooke = examples["IB Physics: Hooke's Law (X/Y Uncertainties & Worst-Fit)"]
        fig = Figure(figsize=(11.0, 7.9), dpi=110)

        for notation in ("ib", "parens", "ib"):
            cfg = PlotConfig(
                chart_type="scatter",
                title=hooke.name,
                axis_notation=notation,
                x_err_source="column",
                x_err_col="Δx",
                y_err_source="column",
                y_err_col="Δy",
                fit_type="linear",
                show_ib_gradients=True,
            )
            render_plot(hooke, cfg, x_col="Force", y_col="Extension", fig=fig, preserve_size=True)
            w, h = fig.get_size_inches()
            self.assertAlmostEqual(w, 11.0, places=3)
            self.assertAlmostEqual(h, 7.9, places=3)

    def test_row_col_batch_delete_and_data_layouts_trials_groups_series(self) -> None:
        raw = (
            "Temp (°C), Trial 1, Trial 2, Trial 3, Extra\n"
            "20, 12.0, 12.4, 11.8, 99\n"
            "30, 18.1, 17.9, 18.4, 99\n"
            "40, 24.2, 23.8, 24.6, 99\n"
            "50, 30.0, 29.5, 30.5, 99\n"
        )
        ds = parse_raw_text(raw, name="Enzyme Trials")
        self.assertEqual(len(ds.columns), 5)
        self.assertEqual(len(ds.rows), 4)

        # Delete highlighted column ("Extra") and highlighted rows (rows 1 and 3)
        self.assertEqual(ds.delete_columns([4]), 1)
        self.assertEqual(len(ds.columns), 4)
        self.assertEqual(ds.delete_rows([1, 3]), 2)
        self.assertEqual(len(ds.rows), 2)

        # Insert row/col roundtrip
        ds.insert_row(1)
        ds.rows[1] = ["30", "18.1", "17.9", "18.4"]
        self.assertEqual(len(ds.rows), 3)

        # 1) Auto-detect repeated trials & live trial-mean plot
        hints = ds.apply_layout("auto")
        self.assertEqual(ds.get_meta("Temp").role, "x")
        self.assertEqual(ds.columns_with_role("trial"), ["Trial 1", "Trial 2", "Trial 3"])
        fig_t = render_plot(ds, PlotConfig(chart_type=hints.get("chart_type", "scatter"), y_err_source="sd"))
        self.assertGreater(len(figure_to_png_bytes(fig_t, dpi=100)), 1000)

        # 2) Multi-series layout (shared X + multiple Y series)
        hints_s = ds.apply_layout("series")
        self.assertEqual(ds.get_meta("Temp").role, "x")
        self.assertEqual(ds.get_meta("Trial 1").role, "y")
        self.assertEqual(ds.columns_with_role("series"), ["Trial 2", "Trial 3"])
        fig_s = render_plot(ds, PlotConfig(chart_type=hints_s.get("chart_type", "line")))
        self.assertGreater(len(figure_to_png_bytes(fig_s, dpi=100)), 1000)

        # 3) Treatment groups layout + Ignore column
        ds.get_meta("Temp").role = "ignore"
        hints_g = ds.apply_layout("groups")
        self.assertEqual(ds.get_meta("Temp").role, "ignore")
        self.assertEqual(ds.columns_with_role("group"), ["Trial 1", "Trial 2", "Trial 3"])
        groups = ds.extract_groups()
        self.assertEqual(list(groups.keys()), ["Trial 1", "Trial 2", "Trial 3"])
        fig_g = render_plot(ds, PlotConfig(chart_type=hints_g.get("chart_type", "box")))
        self.assertGreater(len(figure_to_png_bytes(fig_g, dpi=100)), 1000)


class TestDataLinearization(unittest.TestCase):
    def test_transforms_domain_filtering_and_uncertainty_propagation(self) -> None:
        vals = np.array([-1.0, 0.0, 2.0, 4.0])
        errs = np.array([0.1, 0.1, 0.1, 0.2])

        # ln drops <= 0 and propagates Δ(ln v) = Δv / |v|
        ln_v, ln_e, mask = transform_axis_values(vals, "ln", errors=errs, unc_method="calculus")
        self.assertEqual(mask.tolist(), [False, False, True, True])
        self.assertAlmostEqual(ln_v[2], np.log(2.0), places=6)
        self.assertAlmostEqual(ln_e[2], 0.1 / 2.0, places=6)
        self.assertAlmostEqual(ln_e[3], 0.2 / 4.0, places=6)

        # IB half-range matches exact |f(v+dv) - f(v-dv)| / 2
        hr_ln = propagate_uncertainty_scalar(2.0, 0.1, "ln", method="half_range")
        self.assertAlmostEqual(hr_ln, abs(np.log(2.1) - np.log(1.9)) / 2.0, places=6)

        # Square transform: calculus and half-range both give 2|v|Δv
        self.assertAlmostEqual(propagate_uncertainty_scalar(3.0, 0.2, "square", method="calculus"), 1.2, places=6)
        self.assertAlmostEqual(propagate_uncertainty_scalar(3.0, 0.2, "square", method="half_range"), 1.2, places=6)

        # Custom power transform v^0.5
        pv, pe, pmask = transform_axis_values(np.array([4.0, 9.0]), "power", power=0.5, errors=np.array([0.4, 0.6]))
        self.assertEqual(pmask.tolist(), [True, True])
        self.assertAlmostEqual(pv[0], 2.0, places=6)
        self.assertAlmostEqual(pe[0], 0.5 * (4.0 ** -0.5) * 0.4, places=6)

        # Unit formatting
        m_sq = format_transformed_meta(ColumnMeta("Period", unit="s"), "square")
        self.assertEqual(m_sq.name, "Period²")
        self.assertEqual(m_sq.unit, "s²")
        m_inv = format_transformed_meta(ColumnMeta("Volume", unit="L"), "inv")
        self.assertEqual(m_inv.name, "1 / Volume")
        self.assertEqual(m_inv.unit, "L⁻¹")
        m_ln = format_transformed_meta(ColumnMeta("Activity", unit="Bq"), "ln")
        self.assertEqual(m_ln.name, "ln(Activity)")
        self.assertEqual(m_ln.unit, "")

    def test_auto_linearization_detects_pendulum_exponential_and_inverse(self) -> None:
        # Pendulum: T = 2*pi*sqrt(L/9.81) -> T^2 vs L (sqrt_y2) or power_loglog
        examples = get_example_datasets()
        pend = examples["IB Physics: Pendulum Period vs Length (Linearization)"]
        paired = pend.paired_numeric_columns(["Length", "Period"])
        cands = evaluate_linearization_candidates(paired["Length"], paired["Period"])
        self.assertGreaterEqual(len(cands), 5)
        self.assertGreater(cands[0].r2_linear, 0.999)

        # Exponential: y = 5 * exp(-0.4 * x) with x including 0 (so power_loglog drops x=0 or fails)
        x_exp = np.array([0.0, 1.0, 2.0, 3.0, 4.0, 5.0])
        y_exp = 5.0 * np.exp(-0.4 * x_exp)
        best_exp = detect_best_linearization(x_exp, y_exp)
        self.assertIsNotNone(best_exp)
        self.assertEqual(best_exp.preset_id, "exponential")
        self.assertAlmostEqual(best_exp.slope, -0.4, places=5)
        self.assertAlmostEqual(best_exp.r2_linear, 1.0, places=6)

        # Inverse: y = 12 / x + 3
        x_inv = np.array([1.0, 2.0, 3.0, 4.0, 6.0, 12.0])
        y_inv = 12.0 / x_inv + 3.0
        best_inv = detect_best_linearization(x_inv, y_inv)
        self.assertIsNotNone(best_inv)
        self.assertEqual(best_inv.preset_id, "inverse")
        self.assertAlmostEqual(best_inv.slope, 12.0, places=5)
        self.assertAlmostEqual(best_inv.intercept, 3.0, places=5)

    def test_linearize_dataset_replace_and_append_and_runner(self) -> None:
        examples = get_example_datasets()
        pend = examples["IB Physics: Pendulum Period vs Length (Linearization)"]

        # Materialize clean processed sheet (T^2 vs L)
        proc = linearize_dataset(
            pend, "Length", "Period",
            x_transform="none", y_transform="square",
            x_err_col="Δx", y_err_col="Δy",
            append_columns=False,
        )
        self.assertEqual(proc.col_names(), ["Length", "Period²", "Δx", "Δ(Period²)"])
        self.assertEqual(len(proc.rows), len(pend.rows))
        # Row 0: Period=0.90, Δy=0.02 -> Period²=0.81, Δ(Period²)=2*0.90*0.02=0.036
        self.assertAlmostEqual(float(proc.rows[0][1]), 0.81, places=4)
        self.assertAlmostEqual(float(proc.rows[0][3]), 0.036, places=4)

        # Append mode preserves original columns + assigns roles to new linearized columns
        appended = linearize_dataset(
            pend, "Length", "Period",
            x_transform="none", y_transform="square",
            x_err_col="Δx", y_err_col="Δy",
            append_columns=True,
        )
        self.assertEqual(len(appended.columns), 8)
        self.assertEqual(appended.columns_with_role("y"), ["Period²"])
        self.assertEqual(appended.columns_with_role("y_err"), ["Δ(Period²)"])

        # Execute 'linearize' test + linearized 'ib_gradient' via runner
        res_lin = execute_test(
            pend, "linearize",
            x_col="Length", y_col="Period",
            x_err_col="Δx", y_err_col="Δy",
            linearize_preset="sqrt_y2",
        )
        self.assertEqual(len(res_lin.tables), 3)
        self.assertAlmostEqual(res_lin.plot_payload["r2"], 0.9999, places=3)
        self.assertIn("IB Gradient (m ± Δm)", [r[0] for r in res_lin.tables[0].rows])

        # Explicitly unlinearizing ('none') must NOT auto-re-linearize back to a transformed model
        res_raw = execute_test(
            pend, "linearize",
            x_col="Length", y_col="Period",
            linearize_preset="none",
        )
        self.assertEqual(res_raw.plot_payload["x_transform"], "none")
        self.assertEqual(res_raw.plot_payload["y_transform"], "none")
        self.assertLess(res_raw.plot_payload["r2"], 0.99)

        res_ib = execute_test(
            pend, "ib_gradient",
            x_col="Length", y_col="Period",
            x_err_col="Δx", y_err_col="Δy",
            linearize_preset="sqrt_y2",
        )
        self.assertAlmostEqual(res_ib.plot_payload["ib_gradient"]["m_best"], 4.02, delta=0.1)

    def test_linearized_plot_render_project_roundtrip_and_cli(self) -> None:
        examples = get_example_datasets()
        pend = examples["IB Physics: Pendulum Period vs Length (Linearization)"]

        cfg = PlotConfig(
            chart_type="scatter",
            title="Pendulum Linearized",
            axis_notation="ib",
            x_err_source="column",
            x_err_col="Δx",
            y_err_source="column",
            y_err_col="Δy",
            fit_type="linear",
            show_ib_gradients=True,
            show_residuals=True,
            linearize_x="none",
            linearize_y="square",
            unc_prop_method="half_range",
        )
        fig = render_plot(pend, cfg, x_col="Length", y_col="Period")
        self.assertGreater(len(figure_to_png_bytes(fig, dpi=110)), 1500)

        # Verify project roundtrip preserves linearization fields and CLI subcommands work
        with tempfile.TemporaryDirectory() as tmp:
            proj_path = Path(tmp) / "pendulum.statlab"
            StatLabProject(dataset=pend, plot_config=cfg.to_dict()).save(proj_path)
            loaded = StatLabProject.load(proj_path)
            loaded_cfg = PlotConfig.from_dict(loaded.plot_config)
            self.assertEqual(loaded_cfg.linearize_y, "square")
            self.assertEqual(loaded_cfg.unc_prop_method, "half_range")

            csv_in = Path(tmp) / "pendulum.csv"
            csv_in.write_text(pend.to_csv_string(), encoding="utf-8")
            csv_out = Path(tmp) / "pendulum_lin.csv"
            plot_out = Path(tmp) / "pendulum_lin.png"

            rc1 = cli_main([
                "linearize", str(csv_in),
                "-x", "Length", "-y", "Period",
                "--x-err-col", "Δx", "--y-err-col", "Δy",
                "--preset", "sqrt_y2",
                "-o", str(csv_out),
                "--plot", str(plot_out),
                "--ib-gradients", "--notation", "ib",
            ])
            self.assertEqual(rc1, 0)
            self.assertTrue(csv_out.exists() and "Period²" in csv_out.read_text(encoding="utf-8"))
            self.assertTrue(plot_out.exists() and plot_out.stat().st_size > 1000)

            plot_run_out = Path(tmp) / "pendulum_run.svg"
            rc2 = cli_main([
                "run", "linearize", str(csv_in),
                "-x", "Length", "-y", "Period",
                "--x-err-col", "Δx", "--y-err-col", "Δy",
                "--linearize", "auto",
                "--format", "json",
                "--plot", str(plot_run_out),
            ])
            self.assertEqual(rc2, 0)
            self.assertTrue(plot_run_out.exists() and plot_run_out.stat().st_size > 1000)


class TestTransposeAndPasteWizard(unittest.TestCase):
    def test_dataset_transpose_roundtrip_and_trims_blank_padding(self) -> None:
        raw = (
            "Temp (°C), Trial 1, Trial 2, Trial 3\n"
            "10, 0.42, 0.45, 0.40\n"
            "20, 0.88, 0.91, 0.85\n"
            "30, 1.52, 1.48, 1.55\n"
        )
        ds = parse_raw_text(raw, name="Enzyme")
        # Simulate UI padding rows
        ds.rows.extend([["", "", "", ""], ["", "", "", ""]])

        tr = ds.transpose()
        self.assertEqual(tr.col_names(), ["Temp", "10", "20", "30"])
        self.assertEqual(tr.columns[0].unit, "°C")
        self.assertEqual(len(tr.rows), 3)
        self.assertEqual(tr.rows[0], ["Trial 1", "0.42", "0.88", "1.52"])

        # Double-transpose restores original structure & unit metadata
        back = tr.transpose()
        self.assertEqual(back.col_names(), ["Temp", "Trial 1", "Trial 2", "Trial 3"])
        self.assertEqual(back.columns[0].unit, "°C")
        self.assertEqual(len(back.rows), 3)
        self.assertEqual(back.rows[1], ["20", "0.88", "0.91", "0.85"])

    def test_paste_wizard_horizontal_rows_auto_detect_and_label_iv_vs_trials(self) -> None:
        horizontal = (
            "Length (m)\t0.20\t0.50\t0.80\t1.10\n"
            "Trial 1\t0.89\t1.41\t1.79\t2.10\n"
            "Trial 2\t0.91\t1.43\t1.81\t2.12\n"
            "Trial 3\t0.90\t1.42\t1.80\t2.11\n"
        )
        grid = parse_raw_grid(horizontal)
        ori, reason = detect_paste_orientation(grid)
        self.assertEqual(ori, "rows")
        self.assertTrue(len(reason) > 0)

        names, vals, has_hdr = extract_paste_items(grid, orientation="rows")
        self.assertTrue(has_hdr)
        self.assertEqual(names, ["Length (m)", "Trial 1", "Trial 2", "Trial 3"])
        roles = infer_paste_roles(names, vals)
        self.assertEqual(roles, ["x", "trial", "trial", "trial"])

        ds, hints = build_dataset_from_paste_wizard(grid, orientation="rows", roles=roles, names=names)
        self.assertEqual(ds.col_names(), ["Length", "Trial 1", "Trial 2", "Trial 3"])
        self.assertEqual(ds.columns[0].unit, "m")
        self.assertEqual(ds.columns_with_role("x"), ["Length"])
        self.assertEqual(ds.columns_with_role("trial"), ["Trial 1", "Trial 2", "Trial 3"])
        self.assertEqual(len(ds.rows), 4)
        self.assertEqual(hints["chart_type"], "scatter")

        # Verify XY stats & linearization automatically aggregate the labeled Trial columns vs X
        res_lin = execute_test(ds, "linearize", linearize_preset="sqrt_y2")
        self.assertGreater(res_lin.plot_payload["r2"], 0.999)
        self.assertIn("Mean (3 Trials)", res_lin.test_name)

        fig = render_plot(ds, PlotConfig(chart_type="scatter", fit_type="linear", linearize_y="square", y_err_source="half_range"))
        self.assertGreater(len(figure_to_png_bytes(fig, dpi=100)), 1200)

    def test_paste_wizard_headerless_and_cli_transpose(self) -> None:
        raw_nums = "10, 20, 30\n2.1, 4.0, 6.2\n1.9, 4.2, 5.9\n"
        grid = parse_raw_grid(raw_nums)
        ds, _ = build_dataset_from_paste_wizard(
            grid,
            orientation="rows",
            roles=["x", "trial", "trial"],
            names=["Voltage (V)", "Run 1", "Run 2"],
            has_headers=False,
        )
        self.assertEqual(ds.col_names(), ["Voltage", "Run 1", "Run 2"])
        self.assertEqual(ds.rows[0], ["10", "2.1", "1.9"])

        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "horiz.csv"
            dst = Path(tmp) / "vert.csv"
            src.write_text("X,1,2,3,4\nY,2.1,4.0,6.1,8.0\n", encoding="utf-8")
            rc = cli_main(["transpose", str(src), "-o", str(dst)])
            self.assertEqual(rc, 0)
            out_txt = dst.read_text(encoding="utf-8")
            self.assertIn("X,Y", out_txt)

            rc_run = cli_main(["run", "pearson", str(src), "--transpose", "--format", "json"])
            self.assertEqual(rc_run, 0)


class TestGraphElementToggles(unittest.TestCase):
    def test_plot_config_toggle_defaults_and_project_roundtrip(self) -> None:
        cfg = PlotConfig(
            chart_type="scatter",
            fit_type="linear",
            show_fit_line=False,
            show_error_bars=False,
            show_mean=False,
            show_kde=False,
            show_legend=False,
            highlight_outliers=False,
        )
        restored = PlotConfig.from_dict(cfg.to_dict())
        self.assertFalse(restored.show_fit_line)
        self.assertFalse(restored.show_error_bars)
        self.assertFalse(restored.show_mean)
        self.assertFalse(restored.show_kde)
        self.assertFalse(restored.show_legend)
        self.assertFalse(restored.highlight_outliers)

        # Save & reload via .statlab project
        ds = parse_raw_text("X,Y\n1,2\n2,4\n3,6\n4,8\n", name="Roundtrip")
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "toggles.statlab"
            StatLabProject(dataset=ds, plot_config=cfg.to_dict(), analysis_config={"test_id": "regression_fit"}).save(p)
            loaded = StatLabProject.load(p)
            cfg2 = PlotConfig.from_dict(loaded.plot_config)
            self.assertFalse(cfg2.show_fit_line)
            self.assertFalse(cfg2.show_error_bars)
            self.assertFalse(cfg2.show_mean)
            self.assertFalse(cfg2.show_kde)
            self.assertFalse(cfg2.show_legend)
            self.assertFalse(cfg2.highlight_outliers)

    def test_scatter_and_trials_element_toggles(self) -> None:
        raw = (
            "Length (m), Trial 1, Trial 2, Trial 3\n"
            "0.2, 0.90, 0.92, 0.88\n"
            "0.4, 1.27, 1.29, 1.25\n"
            "0.6, 1.55, 1.58, 1.52\n"
            "0.8, 1.79, 1.81, 1.77\n"
            "1.0, 2.01, 2.03, 1.99\n"
        )
        ds = parse_raw_text(raw, name="Trials")
        ds.apply_layout("trials")

        cfg_all_on = PlotConfig(
            chart_type="scatter",
            fit_type="linear",
            show_fit_line=True,
            show_equation_box=True,
            show_ci_band=True,
            show_ib_gradients=True,
            show_error_bars=True,
            y_err_source="sd",
            show_mean=True,
            show_jitter=True,
            show_residuals=True,
            highlight_outliers=True,
            show_legend=True,
            show_grid=True,
        )
        fig_on = render_plot(ds, cfg_all_on)
        self.assertGreater(len(figure_to_png_bytes(fig_on, dpi=90)), 1500)
        self.assertIsNotNone(fig_on.axes[0].get_legend())

        cfg_minimal = PlotConfig(
            chart_type="scatter",
            fit_type="linear",
            show_fit_line=False,
            show_equation_box=False,
            show_ci_band=False,
            show_ib_gradients=False,
            show_error_bars=False,
            y_err_source="sd",
            show_mean=False,
            show_jitter=True,
            show_residuals=False,
            highlight_outliers=False,
            show_legend=False,
            show_grid=False,
        )
        fig_off = render_plot(ds, cfg_minimal)
        self.assertGreater(len(figure_to_png_bytes(fig_off, dpi=90)), 1000)
        self.assertIsNone(fig_off.axes[0].get_legend())
        self.assertEqual(len(fig_off.axes[0].lines), 0)

    def test_other_chart_types_respect_element_toggles(self) -> None:
        examples = get_example_datasets()
        plant = examples["One-Way ANOVA & Tukey's HSD: Plant Growth"]
        res_tukey = execute_test(plant, "tukey_hsd")
        for ct in ("box", "violin", "bar", "histogram", "qq", "tukey_ci"):
            for flag in (True, False):
                cfg = PlotConfig(
                    chart_type=ct,
                    show_fit_line=flag,
                    show_error_bars=flag,
                    show_mean=flag,
                    show_kde=flag,
                    show_jitter=flag,
                    show_legend=flag,
                    show_grid=flag,
                    highlight_outliers=flag,
                    sig_overlay="brackets_stars" if flag else "none",
                )
                fig = render_plot(plant, cfg, stat_result=res_tukey)
                self.assertGreater(len(figure_to_png_bytes(fig, dpi=80)), 800)

        env = examples["Correlation Matrix & PCA: Environmental Sensors"]
        res_corr = execute_test(env, "corr_matrix")
        res_pca = execute_test(env, "pca")
        for ct, res in (("heatmap", res_corr), ("pca_biplot", res_pca)):
            for flag in (True, False):
                cfg = PlotConfig(
                    chart_type=ct,
                    show_fit_line=flag,
                    show_equation_box=flag,
                    sig_overlay="brackets_stars" if flag else "none",
                    show_grid=flag,
                )
                fig = render_plot(env, cfg, stat_result=res)
                self.assertGreater(len(figure_to_png_bytes(fig, dpi=80)), 800)

    def test_linear_trendline_extends_to_yaxis_and_beyond_data(self) -> None:
        ds = parse_raw_text("Force (N),Extension (cm)\n1,2.1\n2,4.0\n3,6.1\n4,7.9\n5,10.0\n", name="Hooke")
        cfg = PlotConfig(chart_type="scatter", fit_type="linear", show_fit_line=True)
        fig = render_plot(ds, cfg)
        ax = fig.axes[0]
        x_lo, x_hi = ax.get_xlim()
        # Starts at y-axis (x = 0) and continues past max(x)=5 into space
        self.assertAlmostEqual(x_lo, 0.0, places=5)
        self.assertGreater(x_hi, 5.3)
        # Fit line spans the entire x-axis range [0, x_hi]
        fit_lines = [ln for ln in ax.lines if "Best Fit" in (ln.get_label() or "")]
        self.assertEqual(len(fit_lines), 1)
        xdata = fit_lines[0].get_xdata()
        self.assertAlmostEqual(float(xdata[0]), x_lo, places=5)
        self.assertAlmostEqual(float(xdata[-1]), x_hi, places=5)

    def test_zero_treatment_group_does_not_overlap_axes(self) -> None:
        # Replicate trials with a control/treatment group at x = 0 and y = 0
        raw = (
            "Dose (mg),Trial 1,Trial 2,Trial 3\n"
            "0,0.0,0.2,0.1\n"
            "10,2.1,2.4,2.0\n"
            "20,4.0,4.3,4.2\n"
            "30,6.2,5.9,6.1\n"
        )
        ds = parse_raw_text(raw, name="DoseResponse")
        ds.get_meta("Dose").role = "x"
        for col in ("Trial 1", "Trial 2", "Trial 3"):
            ds.get_meta(col).role = "trial"

        # 1. Scatter with linear trendline + trials + error bars
        fig = render_plot(ds, PlotConfig(chart_type="scatter", fit_type="linear", show_fit_line=True, show_jitter=True))
        ax = fig.axes[0]
        x_lo, x_hi = ax.get_xlim()
        y_lo, y_hi = ax.get_ylim()
        self.assertLess(x_lo, 0.0)
        self.assertGreater(x_hi, 30.0)
        self.assertLess(y_lo, 0.0)
        # Trendline still spans full x-range from left axis through 0 out past max(x)
        fit_lines = [ln for ln in ax.lines if "Best Fit" in (ln.get_label() or "")]
        self.assertEqual(len(fit_lines), 1)
        self.assertAlmostEqual(float(fit_lines[0].get_xdata()[0]), x_lo, places=5)
        self.assertAlmostEqual(float(fit_lines[0].get_xdata()[-1]), x_hi, places=5)

        # 2. Bar chart & box plot with a control group at y = 0 and jitter dots
        grp_ds = parse_raw_text("Control,Low,High\n0,4,9\n0,5,10\n0,6,11\n", name="ZeroControl")
        for ct in ("bar", "box"):
            fig_g = render_plot(grp_ds, PlotConfig(chart_type=ct, show_jitter=True))
            ax_g = fig_g.axes[0]
            gx_lo, gx_hi = ax_g.get_xlim()
            gy_lo, _ = ax_g.get_ylim()
            self.assertLessEqual(gx_lo, -0.55)
            self.assertGreaterEqual(gx_hi, 2.35)
            self.assertLess(gy_lo, 0.0)

    def test_anova_and_box_plot_on_replicate_trial_rows(self) -> None:
        raw = (
            "Col 1,Col 2,Col 3,Col 4,Col 5,Col 6\n"
            "0.0021,0.002,0.0025,0.0027,0.0027,0\n"
            "0.0024,0.0025,0.0021,0.0025,0.0026,12.5\n"
            "0.0036,0.0022,0.0027,0.0031,0.005,25\n"
            "0.0037,0.0035,0.0029,0.0038,0.0035,50\n"
            "0.0075,0.0089,0.0049,0.0063,0.0077,100\n"
        )
        ds = parse_raw_text(raw, name="DyeBiomass")
        for col in ("Col 1", "Col 2", "Col 3", "Col 4", "Col 5"):
            ds.get_meta(col).role = "trial"
        ds.get_meta("Col 6").role = "x"

        # Groups should be the 5 dye concentrations (0, 12.5, 25, 50, 100), not Col 1..Col 6
        groups = ds.extract_groups()
        self.assertEqual(list(groups.keys()), ["0", "12.5", "25", "50", "100"])
        self.assertTrue(all(len(v) == 5 for v in groups.values()))

        # Works both with default args and when explicitly passing group_col='Col 6'
        for extra in ({}, {"group_col": "Col 6", "y_col": "Col 1"}):
            res = execute_test(ds, "tukey_hsd", **extra)
            self.assertEqual(res.metrics["df"], "(4, 20)")
            self.assertEqual(res.cld_letters, {"0": "b", "12.5": "b", "25": "b", "50": "b", "100": "a"})
            pair_labels = {f"{sp.group_a} - {sp.group_b}" for sp in res.sig_pairs}
            self.assertIn("0 - 100", pair_labels)
            self.assertIn("50 - 100", pair_labels)

        # Box plot renders the 5 treatment groups on the x-axis
        fig = render_plot(ds, PlotConfig(chart_type="box", sig_overlay="brackets_stars"), stat_result=res)
        ax = fig.axes[0]
        self.assertEqual([t.get_text() for t in ax.get_xticklabels()], ["0", "12.5", "25", "50", "100"])

    def test_independent_horizontal_and_vertical_error_bars(self) -> None:
        examples = get_example_datasets()
        hooke = examples["IB Physics: Hooke's Law (X/Y Uncertainties & Worst-Fit)"]
        base = dict(
            chart_type="scatter",
            x_err_source="column",
            x_err_col="Δx",
            y_err_source="column",
            y_err_col="Δy",
            fit_type="none",
        )
        # Both X and Y error bars -> 2 LineCollections (horizontal + vertical)
        fig_both = render_plot(hooke, PlotConfig(**base, show_x_error_bars=True, show_y_error_bars=True), x_col="Force", y_col="Extension")
        self.assertEqual(len(fig_both.axes[0].collections), 2)

        # Horizontal only -> 1 LineCollection
        fig_x = render_plot(hooke, PlotConfig(**base, show_x_error_bars=True, show_y_error_bars=False), x_col="Force", y_col="Extension")
        self.assertEqual(len(fig_x.axes[0].collections), 1)

        # Vertical only -> 1 LineCollection
        fig_y = render_plot(hooke, PlotConfig(**base, show_x_error_bars=False, show_y_error_bars=True), x_col="Force", y_col="Extension")
        self.assertEqual(len(fig_y.axes[0].collections), 1)

        # Neither -> 0 LineCollections
        fig_none = render_plot(hooke, PlotConfig(**base, show_x_error_bars=False, show_y_error_bars=False), x_col="Force", y_col="Extension")
        self.assertEqual(len(fig_none.axes[0].collections), 0)

        # Backward compatibility: legacy show_error_bars=False propagates to both X and Y
        legacy = PlotConfig.from_dict({"chart_type": "scatter", "show_error_bars": False})
        self.assertFalse(legacy.show_x_error_bars)
        self.assertFalse(legacy.show_y_error_bars)

    def test_finalize_styling_options_render_and_reset(self) -> None:
        examples = get_example_datasets()
        hooke = examples["IB Physics: Hooke's Law (X/Y Uncertainties & Worst-Fit)"]
        cfg = PlotConfig(
            chart_type="scatter",
            fit_type="linear",
            x_err_source="column",
            x_err_col="Δx",
            y_err_source="column",
            y_err_col="Δy",
            font_family="serif",
            font_size=13,
            bold_title=False,
            data_color="#1D4ED8",
            fit_color="#DC2626",
            error_color="#334155",
            ci_color="#7C3AED",
            outlier_color="#F59E0B",
            bg_color="#FFFBEB",
            data_alpha=0.65,
            line_alpha=0.80,
            ci_alpha=0.25,
            marker_size=8.0,
            line_width=2.8,
            marker_style="D",
            fit_linestyle="--",
            error_capsize=5.0,
            error_linewidth=1.5,
            show_box_frame=True,
            grid_style=":",
            grid_alpha=0.45,
        )
        # Roundtrip through .statlab dict
        cfg2 = PlotConfig.from_dict(cfg.to_dict())
        self.assertEqual(cfg2.font_family, "serif")
        self.assertEqual(cfg2.data_color, "#1D4ED8")
        self.assertAlmostEqual(cfg2.data_alpha, 0.65)
        self.assertEqual(cfg2.marker_style, "D")
        self.assertEqual(cfg2.fit_linestyle, "--")
        self.assertTrue(cfg2.show_box_frame)

        # Renders cleanly with full box frame & custom background
        fig = render_plot(hooke, cfg2, x_col="Force", y_col="Extension")
        ax = fig.axes[0]
        self.assertTrue(ax.spines["top"].get_visible())
        self.assertTrue(ax.spines["right"].get_visible())
        self.assertGreater(len(figure_to_png_bytes(fig, dpi=90)), 1200)

        # Reset style restores defaults while preserving chart/fit/error sources
        cfg2.reset_style()
        self.assertEqual(cfg2.font_family, "sans")
        self.assertEqual(cfg2.data_color, "")
        self.assertAlmostEqual(cfg2.data_alpha, 0.90)
        self.assertFalse(cfg2.show_box_frame)
        self.assertEqual(cfg2.fit_type, "linear")
        self.assertEqual(cfg2.x_err_source, "column")

    def test_automatic_citation_generator_and_cli(self) -> None:
        from datetime import date
        from statlab.citations import format_all_citations, generate_citations

        entries = generate_citations(access_date=date(2026, 12, 29), include_access_date=True)
        by_id = {e.style_id: e for e in entries}
        self.assertEqual(set(by_id.keys()), {"apa", "mla", "chicago", "ieee", "bibtex"})
        self.assertTrue(by_id["apa"].reference.startswith("Schmole, T. (2026)."))
        self.assertEqual(by_id["apa"].in_text, "(Schmole, 2026)")
        self.assertTrue(by_id["mla"].reference.startswith("Schmole, Torsten. StatLab."))
        self.assertEqual(by_id["mla"].in_text, "(Schmole)")
        self.assertTrue(by_id["chicago"].reference.startswith("Schmole, Torsten. 2026."))
        self.assertEqual(by_id["chicago"].in_text, "(Schmole 2026)")
        self.assertTrue(by_id["ieee"].reference.startswith('T. Schmole, "StatLab,"'))
        self.assertIn("author  = {Schmole, Torsten}", by_id["bibtex"].reference)
        self.assertIn("https://torstens-doge-empire.github.io/StatLab/", by_id["apa"].reference)
        self.assertIn("https://torstens-doge-empire.github.io/StatLab/", by_id["bibtex"].reference)
        self.assertIn("December 29, 2026", by_id["apa"].reference)
        self.assertIn("29 Dec. 2026", by_id["mla"].reference)
        self.assertIn("@software{statlab_2026", by_id["bibtex"].reference)
        self.assertIn("Accessed: 2026-12-29", by_id["bibtex"].reference)

        no_date = {e.style_id: e for e in generate_citations(access_date=date(2026, 12, 29), include_access_date=False)}
        self.assertNotIn("Retrieved", no_date["apa"].reference)
        self.assertNotIn("Accessed", no_date["bibtex"].reference)

        all_txt = format_all_citations(access_date=date(2026, 12, 29))
        self.assertIn("APA (7th ed.)", all_txt)
        self.assertIn("BibTeX (LaTeX)", all_txt)

        self.assertEqual(cli_main(["cite", "--format", "apa"]), 0)
        self.assertEqual(cli_main(["cite", "--format", "bibtex", "--no-access-date"]), 0)


if __name__ == "__main__":
    unittest.main()
