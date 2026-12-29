"""Interactive 3-step Statistical Test Wizard for StatLab (IB/High-School friendly + Research ready)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

from .data_model import Dataset
from .runner import TEST_SPEC_BY_ID
from .stats_engine import check_group_assumptions, recommend_tests


@dataclass
class WizardSelection:
    test_id: str
    plot_overrides: dict[str, Any]


def _make_choice_card(title: str, subtitle: str, icon_emoji: str = "") -> Gtk.Button:
    btn = Gtk.Button()
    btn.get_style_context().add_class("statlab-wizard-card")
    box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
    box.set_margin_top(6)
    box.set_margin_bottom(6)
    box.set_margin_start(8)
    box.set_margin_end(8)

    if icon_emoji:
        ic = Gtk.Label(label=icon_emoji)
        ic.get_style_context().add_class("statlab-wizard-icon")
        box.pack_start(ic, False, False, 0)

    text_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
    t_lbl = Gtk.Label(label=title, xalign=0)
    t_lbl.get_style_context().add_class("statlab-card-title")
    t_lbl.set_line_wrap(True)
    s_lbl = Gtk.Label(label=subtitle, xalign=0)
    s_lbl.get_style_context().add_class("statlab-muted")
    s_lbl.set_line_wrap(True)
    text_box.pack_start(t_lbl, False, False, 0)
    text_box.pack_start(s_lbl, False, False, 0)

    box.pack_start(text_box, True, True, 0)
    arrow = Gtk.Label(label="›")
    arrow.get_style_context().add_class("statlab-muted")
    box.pack_end(arrow, False, False, 4)

    btn.add(box)
    return btn


class TestWizardDialog(Gtk.Dialog):
    """Guided 3-step wizard that inspects the active dataset and recommends the right test + chart."""

    def __init__(self, parent: Gtk.Window, dataset: Dataset) -> None:
        super().__init__(
            title="Help Me Pick a Graph & Test",
            transient_for=parent,
            modal=True,
            destroy_with_parent=True,
        )
        self.dataset = dataset
        self.selection: WizardSelection | None = None
        self._goal: str = "compare"
        self._step: int = 1

        # Step 2 state (pre-populated from dataset auto-inspection)
        self._group_design: str = "3plus"
        self._paired: bool = False
        self._normal: bool = True
        self._equal_var: bool = True
        self._rel_subtype: str = "linear_corr"
        self._multi_subtype: str = "corr_matrix"
        self._auto_check_summary: str = ""

        self._inspect_dataset_defaults()

        self.set_default_size(580, 540)
        self.set_border_width(0)

        root = self.get_content_area()
        root.set_spacing(0)

        # Header strip
        header_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        header_box.set_margin_top(16)
        header_box.set_margin_bottom(12)
        header_box.set_margin_start(20)
        header_box.set_margin_end(20)

        self._step_badge = Gtk.Label(label="STEP 1 OF 3", xalign=0)
        self._step_badge.get_style_context().add_class("statlab-step-badge")
        header_box.pack_start(self._step_badge, False, False, 0)

        self._heading_lbl = Gtk.Label(label="What do you want to discover from your data?", xalign=0)
        self._heading_lbl.get_style_context().add_class("statlab-wizard-heading")
        header_box.pack_start(self._heading_lbl, False, False, 0)
        root.pack_start(header_box, False, False, 0)
        root.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 0)

        # Stack for Steps 1, 2, 3
        self._stack = Gtk.Stack()
        self._stack.set_transition_type(Gtk.StackTransitionType.SLIDE_LEFT_RIGHT)
        self._stack.set_transition_duration(180)
        self._stack.add_named(self._build_step1(), "step1")
        self._step2_container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self._step2_container.set_margin_top(16)
        self._step2_container.set_margin_bottom(16)
        self._step2_container.set_margin_start(20)
        self._step2_container.set_margin_end(20)
        self._stack.add_named(self._step2_container, "step2")

        self._step3_container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self._step3_container.set_margin_top(16)
        self._step3_container.set_margin_bottom(16)
        self._step3_container.set_margin_start(20)
        self._step3_container.set_margin_end(20)
        self._stack.add_named(self._step3_container, "step3")

        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.add(self._stack)
        root.pack_start(scroll, True, True, 0)

        # Footer buttons
        root.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 0)
        footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        footer.set_margin_top(10)
        footer.set_margin_bottom(12)
        footer.set_margin_start(16)
        footer.set_margin_end(16)

        cancel_btn = Gtk.Button(label="Cancel")
        cancel_btn.connect("clicked", lambda *_: self.response(Gtk.ResponseType.CANCEL))
        footer.pack_start(cancel_btn, False, False, 0)

        self._next_btn = Gtk.Button(label="See Recommendations ›")
        self._next_btn.get_style_context().add_class("suggested-action")
        self._next_btn.set_no_show_all(True)
        self._next_btn.connect("clicked", lambda *_: self._go_step(3))
        footer.pack_end(self._next_btn, False, False, 0)

        self._back_btn = Gtk.Button(label="‹ Back")
        self._back_btn.set_no_show_all(True)
        self._back_btn.connect("clicked", lambda *_: self._go_step(self._step - 1))
        footer.pack_end(self._back_btn, False, False, 0)

        root.pack_end(footer, False, False, 0)
        self.show_all()
        self._update_nav()

    def _inspect_dataset_defaults(self) -> None:
        num_cols = self.dataset.numeric_columns()
        cat_cols = self.dataset.categorical_columns()
        fmt = self.dataset.detect_format()

        if fmt == "long" and cat_cols and num_cols:
            groups = self.dataset.extract_groups(group_col=cat_cols[0], value_col=num_cols[0])
        else:
            groups = self.dataset.extract_groups(wide_cols=num_cols)

        k = len(groups)
        if len(cat_cols) >= 2 and len(num_cols) >= 1:
            self._group_design = "twoway"
        elif k <= 1:
            self._group_design = "1"
        elif k == 2:
            self._group_design = "2"
        else:
            self._group_design = "3plus"

        if k >= 2:
            try:
                notices, _ = check_group_assumptions(groups, alpha=0.05)
                self._normal = not any("Normality" in n.summary and not n.passed for n in notices)
                self._equal_var = not any("variance" in n.summary.lower() and not n.passed for n in notices)
                if self._normal and self._equal_var:
                    self._auto_check_summary = f"Auto-checked your {k} groups: normality & equal variance checks passed."
                else:
                    flagged = [n.summary for n in notices if not n.passed]
                    self._auto_check_summary = "Auto-checked your data: " + " ".join(flagged)
            except Exception:
                self._auto_check_summary = ""

    def _build_step1(self) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.set_margin_top(16)
        box.set_margin_bottom(16)
        box.set_margin_start(20)
        box.set_margin_end(20)

        choices = [
            (
                "compare",
                "📊",
                "Compare Groups (e.g. Control vs Treatment)",
                "See if different groups have meaningfully different averages (t-test, ANOVA, or non-parametric)",
            ),
            (
                "relationship",
                "📈",
                "Graph X vs Y (Best-Fit, Linearize, or Error Bars)",
                "Draw a line of best fit, straighten a curved graph, check correlation (r), or add IB worst-fit lines",
            ),
            (
                "categorical",
                "🧩",
                "Compare Category Counts (e.g. Pass vs Fail)",
                "Check if two category columns are connected using a Chi-Square test",
            ),
            (
                "multivariate",
                "🔬",
                "Advanced Multi-Variable & Study Planning",
                "Correlation heatmap, PCA, multiple/logistic regression, or sample size calculator",
            ),
        ]
        for goal_id, icon, title, sub in choices:
            card = _make_choice_card(title, sub, icon)
            card.connect("clicked", lambda _w, g=goal_id: self._select_goal(g))
            box.pack_start(card, False, False, 0)

        return box

    def _select_goal(self, goal_id: str) -> None:
        self._goal = goal_id
        self._populate_step2()
        self._go_step(2)

    def _populate_step2(self) -> None:
        for ch in self._step2_container.get_children():
            self._step2_container.remove(ch)

        if self._goal == "compare":
            if self._auto_check_summary:
                info = Gtk.Label(label=self._auto_check_summary, xalign=0)
                info.set_line_wrap(True)
                info.get_style_context().add_class(
                    "statlab-banner-ok" if (self._normal and self._equal_var) else "statlab-banner-warn"
                )
                self._step2_container.pack_start(info, False, False, 0)

            self._step2_container.pack_start(Gtk.Label(label="How many groups or factors are you comparing?", xalign=0), False, False, 0)
            grp_combo = Gtk.ComboBoxText()
            for gid, glbl in (
                ("1", "1 group compared against a known benchmark value"),
                ("2", "2 groups (e.g. Control vs Treatment)"),
                ("3plus", "3 or more groups (e.g. Control, Dose 1, Dose 2, Dose 3)"),
                ("twoway", "2 categorical factors (e.g. Supplement × Dose — Two-Way ANOVA)"),
            ):
                grp_combo.append(gid, glbl)
            grp_combo.set_active_id(self._group_design)
            grp_combo.connect("changed", lambda c: setattr(self, "_group_design", c.get_active_id() or "3plus"))
            self._step2_container.pack_start(grp_combo, False, False, 0)

            paired_chk = Gtk.CheckButton(label="Same subjects tested twice / before & after (paired data)")
            paired_chk.set_active(self._paired)
            paired_chk.connect("toggled", lambda c: setattr(self, "_paired", c.get_active()))
            self._step2_container.pack_start(paired_chk, False, False, 4)

            norm_chk = Gtk.CheckButton(label="Data looks roughly bell-shaped without extreme skew (standard test)")
            norm_chk.set_active(self._normal)
            norm_chk.connect("toggled", lambda c: setattr(self, "_normal", c.get_active()))
            self._step2_container.pack_start(norm_chk, False, False, 0)

            eqv_chk = Gtk.CheckButton(label="Groups have similar spread (standard equal-variance test)")
            eqv_chk.set_active(self._equal_var)
            eqv_chk.connect("toggled", lambda c: setattr(self, "_equal_var", c.get_active()))
            self._step2_container.pack_start(eqv_chk, False, False, 0)

        elif self._goal == "relationship":
            self._step2_container.pack_start(Gtk.Label(label="What do you want to do with your X and Y data?", xalign=0), False, False, 0)
            rel_combo = Gtk.ComboBoxText()
            for rid, rlbl in (
                ("ib_gradient", "IB / Physics Lab: Straight line + steepest/shallowest worst-fit lines"),
                ("linearize", "Straighten a curved graph (e.g. y² vs x, y vs 1/x, ln y vs x)"),
                ("linear_corr", "Check how strongly X and Y are correlated (r or ρ)"),
                ("curve_fit", "Draw a straight or curved trendline with R² equation"),
            ):
                rel_combo.append(rid, rlbl)
            rel_combo.set_active_id(self._rel_subtype)
            rel_combo.connect("changed", lambda c: setattr(self, "_rel_subtype", c.get_active_id() or "linear_corr"))
            self._step2_container.pack_start(rel_combo, False, False, 0)

            norm_chk = Gtk.CheckButton(label="Points follow a clean straight trend without big outliers")
            norm_chk.set_active(self._normal)
            norm_chk.connect("toggled", lambda c: setattr(self, "_normal", c.get_active()))
            self._step2_container.pack_start(norm_chk, False, False, 6)

        elif self._goal == "categorical":
            cats = self.dataset.categorical_columns()
            msg = (
                f"Detected categorical columns: {', '.join(cats)}."
                if len(cats) >= 2
                else "Tip: Make sure your sheet has 2 categorical columns (e.g., Method and Pass/Fail)."
            )
            lbl = Gtk.Label(label=msg, xalign=0)
            lbl.set_line_wrap(True)
            lbl.get_style_context().add_class("statlab-banner-ok" if len(cats) >= 2 else "statlab-banner-warn")
            self._step2_container.pack_start(lbl, False, False, 0)

            desc = Gtk.Label(
                label="StatLab will run Chi-Square Test of Independence (plus Fisher's Exact automatically for 2×2 tables) and generate a clean grouped bar chart.",
                xalign=0,
            )
            desc.set_line_wrap(True)
            self._step2_container.pack_start(desc, False, False, 4)

        else:
            self._step2_container.pack_start(Gtk.Label(label="Which multi-variable or study-planning tool do you need?", xalign=0), False, False, 0)
            m_combo = Gtk.ComboBoxText()
            for mid, mlbl in (
                ("corr_matrix", "Correlation Matrix Heatmap (all pairs of numeric variables)"),
                ("pca", "Principal Component Analysis (PCA Biplot & variance explained)"),
                ("multiple_regression", "Multiple Linear Regression (predict Y from several X variables)"),
                ("logistic_regression", "Binary Logistic Regression (predict 0/1 outcome)"),
                ("power_analysis", "Power & Sample Size Calculator (plan how many samples you need)"),
            ):
                m_combo.append(mid, mlbl)
            m_combo.set_active_id(self._multi_subtype)
            m_combo.connect("changed", lambda c: setattr(self, "_multi_subtype", c.get_active_id() or "corr_matrix"))
            self._step2_container.pack_start(m_combo, False, False, 0)

        self._step2_container.show_all()

    def _compute_recommendations(self) -> list[tuple[str, str, str, dict[str, Any]]]:
        if self._goal == "compare":
            if self._group_design == "twoway":
                return [
                    ("anova_twoway", "Two-Way ANOVA", "Tests Factor A, Factor B, and their interaction simultaneously.", {"chart_type": "box"}),
                    ("tukey_hsd", "One-Way ANOVA + Tukey's HSD", "Alternative if combining into a single grouping factor.", {"chart_type": "box", "sig_overlay": "brackets_stars"}),
                ]
            n_g = 1 if self._group_design == "1" else (2 if self._group_design == "2" else 3)
            recs = recommend_tests("compare", n_groups=n_g, paired=self._paired, normal=self._normal, equal_var=self._equal_var)
            out = []
            for tid, tname, reason in recs:
                spec = TEST_SPEC_BY_ID.get(tid)
                ov: dict[str, Any] = {"chart_type": spec.default_plot if spec else "box"}
                if tid in ("tukey_hsd", "anova_welch", "kruskal", "ttest_ind", "ttest_welch"):
                    ov["sig_overlay"] = "brackets_stars"
                out.append((tid, tname, reason, ov))
            return out

        if self._goal == "relationship":
            if self._rel_subtype == "ib_gradient":
                return [
                    ("ib_gradient", "IB Max/Min Gradient (Worst-Fit) Analysis", "Plots best-fit, steepest, and shallowest lines through your X/Y error bars and calculates m ± Δm and b ± Δb.", {"chart_type": "scatter", "fit_type": "linear", "show_ib_gradients": True, "show_ci_band": False, "axis_notation": "ib"}),
                    ("pearson", "Pearson's Correlation (r)", "Also inspect linear correlation coefficient r and p-value.", {"chart_type": "scatter", "fit_type": "linear", "show_ib_gradients": False}),
                ]
            if self._rel_subtype == "linearize":
                return [
                    ("linearize", "Data Linearization & Model Comparison", "Auto-detects the best linearizing transform, compares candidate models by R², and propagates X/Y uncertainties.", {"chart_type": "scatter", "fit_type": "linear", "show_ci_band": True}),
                    ("ib_gradient", "IB Max/Min Gradient Analysis", "Add worst-fit lines through propagated error bars on linearized data.", {"chart_type": "scatter", "fit_type": "linear", "show_ib_gradients": True, "axis_notation": "ib"}),
                ]
            if self._rel_subtype == "curve_fit":
                return [
                    ("regression_fit", "Curve Fit (Linear / Polynomial / Exp / Power / Log)", "Fits your chosen mathematical curve with R², RMSE, and optional residuals plot.", {"chart_type": "scatter", "fit_type": "linear", "show_ci_band": True}),
                    ("ib_gradient", "IB Max/Min Gradient Analysis", "Add worst-fit gradient uncertainty lines for lab reports.", {"chart_type": "scatter", "fit_type": "linear", "show_ib_gradients": True}),
                ]
            if not self._normal:
                return [
                    ("spearman", "Spearman's Rank Correlation (ρ)", "Robust monotonic correlation that doesn't require normal data.", {"chart_type": "scatter", "fit_type": "linear"}),
                    ("kendall", "Kendall's Tau Correlation (τ)", "Strong non-parametric alternative for small samples or ties.", {"chart_type": "scatter", "fit_type": "linear"}),
                    ("pearson", "Pearson's Correlation (r)", "Classic parametric linear correlation.", {"chart_type": "scatter", "fit_type": "linear"}),
                ]
            return [
                ("pearson", "Pearson's Correlation (r)", "Standard parametric measure of linear relationship with 95% CI and R².", {"chart_type": "scatter", "fit_type": "linear", "show_ci_band": True}),
                ("spearman", "Spearman's Rank Correlation (ρ)", "Non-parametric alternative if the trend is curved or skewed.", {"chart_type": "scatter", "fit_type": "linear"}),
            ]

        if self._goal == "categorical":
            return [
                ("chi2_independence", "Chi-Square / Fisher's Exact Test", "Tests independence between two categorical variables and generates a grouped count bar chart.", {"chart_type": "bar_contingency"}),
            ]

        spec = TEST_SPEC_BY_ID.get(self._multi_subtype)
        primary = (
            self._multi_subtype,
            spec.name if spec else self._multi_subtype,
            spec.description if spec else "",
            {"chart_type": spec.default_plot if spec else "heatmap"},
        )
        return [primary]

    def _populate_step3(self) -> None:
        for ch in self._step3_container.get_children():
            self._step3_container.remove(ch)

        recs = self._compute_recommendations()
        for idx, (tid, tname, reason, overrides) in enumerate(recs):
            badge = "★ Recommended" if idx == 0 else "Alternative"
            card = _make_choice_card(f"{tname}   ({badge})", reason, "✓" if idx == 0 else "•")
            if idx == 0:
                card.get_style_context().add_class("suggested-action")
            card.connect("clicked", lambda _w, t=tid, ov=overrides: self._finish_with(t, ov))
            self._step3_container.pack_start(card, False, False, 0)

        self._step3_container.show_all()

    def _finish_with(self, test_id: str, plot_overrides: dict[str, Any]) -> None:
        self.selection = WizardSelection(test_id=test_id, plot_overrides=plot_overrides)
        self.response(Gtk.ResponseType.OK)

    def _go_step(self, step: int) -> None:
        self._step = max(1, min(3, step))
        if self._step == 3:
            self._populate_step3()
        self._stack.set_visible_child_name(f"step{self._step}")
        self._update_nav()

    def _update_nav(self) -> None:
        titles = {
            1: ("STEP 1 OF 3", "What do you want to discover from your data?"),
            2: ("STEP 2 OF 3", "Tell us a little about your data"),
            3: ("STEP 3 OF 3", "Click a test to run it and generate your graph"),
        }
        badge, heading = titles[self._step]
        self._step_badge.set_label(badge)
        self._heading_lbl.set_label(heading)
        self._back_btn.set_visible(self._step > 1)
        self._next_btn.set_visible(self._step == 2)
