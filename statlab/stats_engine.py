"""Comprehensive numpy/scipy statistical engine for StatLab.

Returns clean numeric tables, effect sizes, 95% CIs, assumption check flags,
and structured visual overlays (significance pairs, CLD letters, fit curves,
IB max/min gradient lines) without imposing opinionated prose conclusions.
"""

from __future__ import annotations

import csv
import io
import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from scipy import optimize, stats


@dataclass
class ResultTable:
    title: str
    headers: list[str]
    rows: list[list[str]]

    def to_markdown(self) -> str:
        if not self.headers:
            return ""
        lines = [
            f"### {self.title}",
            "| " + " | ".join(self.headers) + " |",
            "| " + " | ".join(["---"] * len(self.headers)) + " |",
        ]
        for r in self.rows:
            lines.append("| " + " | ".join(str(c) for c in r) + " |")
        return "\n".join(lines)

    def to_csv(self) -> str:
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(self.headers)
        w.writerows(self.rows)
        return buf.getvalue()

    def to_latex(self) -> str:
        cols = "l" + "r" * max(0, len(self.headers) - 1)
        esc = lambda s: (
            str(s)
            .replace("\\", "\\textbackslash{}")
            .replace("_", "\\_")
            .replace("%", "\\%")
            .replace("&", "\\&")
        )
        lines = [
            "\\begin{table}[htbp]",
            "\\centering",
            f"\\caption{{{esc(self.title)}}}",
            f"\\begin{{tabular}}{{{cols}}}",
            "\\hline",
            " & ".join(esc(h) for h in self.headers) + " \\\\",
            "\\hline",
        ]
        for r in self.rows:
            lines.append(" & ".join(esc(c) for c in r) + " \\\\")
        lines.extend(["\\hline", "\\end{tabular}", "\\end{table}"])
        return "\n".join(lines)


@dataclass
class AssumptionNotice:
    passed: bool
    summary: str
    recommended_test_id: str | None = None
    recommended_test_name: str | None = None


@dataclass
class SigPair:
    group_a: str
    group_b: str
    p_value: float
    diff: float = 0.0
    ci_low: float | None = None
    ci_high: float | None = None
    significant: bool = False


@dataclass
class StatResult:
    test_id: str
    test_name: str
    alpha: float = 0.05
    metrics: dict[str, str] = field(default_factory=dict)
    tables: list[ResultTable] = field(default_factory=list)
    assumptions: list[AssumptionNotice] = field(default_factory=list)
    sig_pairs: list[SigPair] = field(default_factory=list)
    cld_letters: dict[str, str] = field(default_factory=dict)
    suggested_plot: str = "box"
    plot_payload: dict[str, Any] = field(default_factory=dict)
    apa_line: str = ""  # Compact numeric statistic notation (optional copy)

    def to_markdown(self) -> str:
        parts = [f"## {self.test_name}"]
        if self.apa_line:
            parts.append(f"`{self.apa_line}`")
        if self.metrics:
            parts.append(
                "\n".join(f"- **{k}:** {v}" for k, v in self.metrics.items())
            )
        for tbl in self.tables:
            parts.append(tbl.to_markdown())
        return "\n\n".join(parts)

    def to_latex(self) -> str:
        return "\n\n".join(tbl.to_latex() for tbl in self.tables)

    def to_csv(self) -> str:
        return "\n\n".join(f"# {tbl.title}\n{tbl.to_csv()}" for tbl in self.tables)


def fmt_num(val: float | int | None, digits: int = 4) -> str:
    if val is None:
        return "—"
    try:
        f = float(val)
    except (TypeError, ValueError):
        return str(val)
    if not math.isfinite(f):
        return "—"
    if abs(f) >= 1e5 or (0 < abs(f) < 1e-3):
        return f"{f:.3e}"
    return f"{f:.{digits}f}".rstrip("0").rstrip(".") or "0"


def fmt_p(p: float | None) -> str:
    if p is None or not math.isfinite(p):
        return "—"
    if p < 0.0001:
        return "< 0.0001"
    return f"{p:.4f}"


def fmt_p_eq(p: float | None) -> str:
    """Format p-value with relational operator, e.g. 'p = 0.0231' or 'p < 0.0001'."""
    s = fmt_p(p)
    if s.startswith("<"):
        return f"p {s}"
    return f"p = {s}"


def p_to_stars(p: float) -> str:
    if not math.isfinite(p):
        return ""
    if p < 0.001:
        return "***"
    if p < 0.01:
        return "**"
    if p < 0.05:
        return "*"
    return "ns"


def compute_cld(group_names: list[str], means: dict[str, float], sig_pairs: list[SigPair], alpha: float = 0.05) -> dict[str, str]:
    """Compute Compact Letter Display ('a', 'b', 'ab', ...) from pairwise significance results.

    Groups sharing a letter are NOT significantly different at `alpha`.
    """
    ordered = sorted(group_names, key=lambda g: means.get(g, 0.0), reverse=True)
    sig_set: set[tuple[str, str]] = set()
    for sp in sig_pairs:
        if sp.p_value < alpha:
            sig_set.add((sp.group_a, sp.group_b))
            sig_set.add((sp.group_b, sp.group_a))

    # Build maximal non-significantly-different cliques via greedy sweep (Piepho-style)
    cliques: list[set[str]] = []
    for g in ordered:
        placed = False
        for c in cliques:
            if all((g, member) not in sig_set for member in c):
                c.add(g)
                placed = True
        if not placed:
            # Start new clique with g and any earlier compatible groups
            new_c = {g}
            for earlier in ordered:
                if earlier == g:
                    break
                if all((earlier, m) not in sig_set for m in new_c):
                    new_c.add(earlier)
            cliques.append(new_c)

    # Remove cliques that are strict subsets of another clique
    maximal: list[set[str]] = []
    for c in cliques:
        if not any(c < other for other in cliques):
            if c not in maximal:
                maximal.append(c)

    # Sort cliques by highest mean member first
    maximal.sort(key=lambda c: max(means.get(m, 0.0) for m in c), reverse=True)
    alphabet = "abcdefghijklmnopqrstuvwxyz"
    letters: dict[str, list[str]] = {g: [] for g in group_names}
    for idx, clique in enumerate(maximal):
        ch = alphabet[idx] if idx < len(alphabet) else f"g{idx}"
        for member in clique:
            letters[member].append(ch)
    return {g: "".join(chs) or "a" for g, chs in letters.items()}


def _holm_adjust(pvals: list[float]) -> list[float]:
    m = len(pvals)
    if m == 0:
        return []
    indexed = sorted(enumerate(pvals), key=lambda x: x[1])
    adjusted = [0.0] * m
    running_max = 0.0
    for rank, (orig_idx, p) in enumerate(indexed):
        val = min(1.0, p * (m - rank))
        running_max = max(running_max, val)
        adjusted[orig_idx] = running_max
    return adjusted


# ---- 1. Descriptives & Assumption Checks ----------------------------------


def run_descriptives(groups: dict[str, np.ndarray], alpha: float = 0.05) -> StatResult:
    rows: list[list[str]] = []
    for name, arr in groups.items():
        n = len(arr)
        if n == 0:
            continue
        mean = float(np.mean(arr))
        median = float(np.median(arr))
        sd = float(np.std(arr, ddof=1)) if n > 1 else 0.0
        var = sd * sd
        sem = sd / math.sqrt(n) if n > 1 else 0.0
        t_crit = float(stats.t.ppf(1.0 - alpha / 2.0, df=n - 1)) if n > 1 else 0.0
        ci_half = t_crit * sem
        q1, q3 = np.percentile(arr, [25, 75])
        iqr = float(q3 - q1)
        half_rng = float((np.max(arr) - np.min(arr)) / 2.0) if n > 1 else 0.0
        skew = float(stats.skew(arr)) if n >= 3 else float("nan")
        kurt = float(stats.kurtosis(arr)) if n >= 4 else float("nan")
        rows.append(
            [
                name,
                str(n),
                fmt_num(mean),
                fmt_num(sd),
                fmt_num(sem),
                f"[{fmt_num(mean - ci_half)}, {fmt_num(mean + ci_half)}]",
                fmt_num(median),
                fmt_num(iqr),
                fmt_num(float(np.min(arr))),
                fmt_num(float(np.max(arr))),
                fmt_num(half_rng),
                fmt_num(skew, 3),
                fmt_num(kurt, 3),
                fmt_num(var),
            ]
        )

    tbl = ResultTable(
        title="Descriptive Statistics",
        headers=[
            "Group",
            "n",
            "Mean",
            "SD",
            "SEM",
            f"{int((1 - alpha) * 100)}% CI",
            "Median",
            "IQR",
            "Min",
            "Max",
            "Half-Range",
            "Skew",
            "Kurtosis",
            "Variance",
        ],
        rows=rows,
    )
    return StatResult(
        test_id="descriptives",
        test_name="Descriptive Statistics",
        alpha=alpha,
        metrics={"Groups": str(len(rows)), "Total n": str(sum(len(a) for a in groups.values()))},
        tables=[tbl],
        suggested_plot="box" if len(groups) > 1 else "histogram",
    )


def check_group_assumptions(
    groups: dict[str, np.ndarray],
    alpha: float = 0.05,
    *,
    paired: bool = False,
) -> tuple[list[AssumptionNotice], ResultTable]:
    notices: list[AssumptionNotice] = []
    rows: list[list[str]] = []
    normality_failed = False

    if paired and len(groups) == 2:
        arrs = list(groups.values())
        n = min(len(arrs[0]), len(arrs[1]))
        diffs = arrs[0][:n] - arrs[1][:n]
        if len(diffs) >= 3 and float(np.ptp(diffs)) > 0:
            w_stat, p_val = stats.shapiro(diffs)
            ok = p_val >= alpha
            normality_failed = not ok
            rows.append(["Shapiro-Wilk (Differences)", f"W = {fmt_num(w_stat)}", fmt_p(p_val), "Pass" if ok else "Flag"])
    else:
        for name, arr in groups.items():
            if len(arr) >= 3 and float(np.ptp(arr)) > 0:
                w_stat, p_val = stats.shapiro(arr)
                ok = p_val >= alpha
                if not ok:
                    normality_failed = True
                rows.append([f"Shapiro-Wilk ({name})", f"W = {fmt_num(w_stat)}", fmt_p(p_val), "Pass" if ok else "Flag"])

    variance_failed = False
    valid_arrays = [a for a in groups.values() if len(a) >= 2 and float(np.ptp(a)) > 0]
    if not paired and len(valid_arrays) >= 2:
        lev_stat, lev_p = stats.levene(*valid_arrays)
        lev_ok = lev_p >= alpha
        variance_failed = not lev_ok
        rows.append(["Levene's Equal Variance", f"F = {fmt_num(lev_stat)}", fmt_p(lev_p), "Pass" if lev_ok else "Flag"])
        if all(float(np.var(a, ddof=1)) > 0 for a in valid_arrays):
            try:
                bart_stat, bart_p = stats.bartlett(*valid_arrays)
                rows.append(["Bartlett's Equal Variance", f"T = {fmt_num(bart_stat)}", fmt_p(bart_p), "Pass" if bart_p >= alpha else "Flag"])
            except Exception:
                pass

    if normality_failed:
        if paired:
            notices.append(
                AssumptionNotice(
                    passed=False,
                    summary="Normality flagged (Shapiro-Wilk p < α).",
                    recommended_test_id="wilcoxon",
                    recommended_test_name="Wilcoxon Signed-Rank",
                )
            )
        elif len(groups) == 2:
            notices.append(
                AssumptionNotice(
                    passed=False,
                    summary="Normality flagged in ≥1 group (Shapiro-Wilk p < α).",
                    recommended_test_id="mann_whitney",
                    recommended_test_name="Mann-Whitney U",
                )
            )
        else:
            notices.append(
                AssumptionNotice(
                    passed=False,
                    summary="Normality flagged in ≥1 group (Shapiro-Wilk p < α).",
                    recommended_test_id="kruskal",
                    recommended_test_name="Kruskal-Wallis + Dunn's",
                )
            )

    if variance_failed:
        if len(groups) == 2:
            notices.append(
                AssumptionNotice(
                    passed=False,
                    summary="Equal-variance assumption flagged (Levene p < α).",
                    recommended_test_id="ttest_welch",
                    recommended_test_name="Welch's t-test",
                )
            )
        else:
            notices.append(
                AssumptionNotice(
                    passed=False,
                    summary="Equal-variance assumption flagged (Levene p < α).",
                    recommended_test_id="anova_welch",
                    recommended_test_name="Welch's ANOVA + Games-Howell",
                )
            )

    if not notices and rows:
        notices.append(AssumptionNotice(passed=True, summary="Normality & equal-variance checks passed (p ≥ α)."))

    tbl = ResultTable(
        title="Assumption Checks",
        headers=["Check", "Statistic", "p-value", "Status"],
        rows=rows,
    )
    return notices, tbl


def run_assumptions(groups: dict[str, np.ndarray], alpha: float = 0.05) -> StatResult:
    notices, tbl = check_group_assumptions(groups, alpha=alpha)
    return StatResult(
        test_id="assumptions",
        test_name="Assumption Checks (Normality & Variance)",
        alpha=alpha,
        tables=[tbl],
        assumptions=notices,
        suggested_plot="qq",
    )


# ---- 2. t-tests -----------------------------------------------------------


def run_ttest_1samp(
    name: str,
    arr: np.ndarray,
    popmean: float = 0.0,
    alpha: float = 0.05,
    alternative: str = "two-sided",
) -> StatResult:
    if len(arr) < 2:
        raise ValueError("One-sample t-test requires at least 2 observations.")
    res = stats.ttest_1samp(arr, popmean=popmean, alternative=alternative)
    n = len(arr)
    mean = float(np.mean(arr))
    sd = float(np.std(arr, ddof=1))
    se = sd / math.sqrt(n)
    d = (mean - popmean) / sd if sd > 0 else 0.0
    t_crit = float(stats.t.ppf(1.0 - alpha / 2.0, df=n - 1))
    ci_l, ci_h = mean - t_crit * se, mean + t_crit * se
    notices, atbl = check_group_assumptions({name: arr}, alpha=alpha)

    tbl = ResultTable(
        title="One-Sample t-Test",
        headers=["Variable", "n", "Mean", "Test μ₀", "t", "df", "p-value", "Cohen's d", f"{int((1-alpha)*100)}% CI"],
        rows=[[name, str(n), fmt_num(mean), fmt_num(popmean), fmt_num(res.statistic), str(n - 1), fmt_p(res.pvalue), fmt_num(d), f"[{fmt_num(ci_l)}, {fmt_num(ci_h)}]"]],
    )
    return StatResult(
        test_id="ttest_1samp",
        test_name="One-Sample t-Test",
        alpha=alpha,
        metrics={"t": fmt_num(res.statistic), "df": str(n - 1), "p": fmt_p(res.pvalue), "Cohen's d": fmt_num(d)},
        tables=[tbl, atbl],
        assumptions=notices,
        suggested_plot="histogram",
        apa_line=f"t({n - 1}) = {fmt_num(res.statistic, 2)}, p = {fmt_p(res.pvalue)}, d = {fmt_num(d, 2)}",
    )


def run_ttest_ind(
    group_a: str,
    a: np.ndarray,
    group_b: str,
    b: np.ndarray,
    *,
    equal_var: bool = True,
    alpha: float = 0.05,
    alternative: str = "two-sided",
) -> StatResult:
    if len(a) < 2 or len(b) < 2:
        raise ValueError("Independent t-test requires at least 2 observations per group.")
    res = stats.ttest_ind(a, b, equal_var=equal_var, alternative=alternative)
    n1, n2 = len(a), len(b)
    m1, m2 = float(np.mean(a)), float(np.mean(b))
    v1, v2 = float(np.var(a, ddof=1)), float(np.var(b, ddof=1))
    diff = m1 - m2
    if equal_var:
        df = float(n1 + n2 - 2)
        sp = math.sqrt(((n1 - 1) * v1 + (n2 - 1) * v2) / df) if df > 0 else 0.0
        se = sp * math.sqrt(1.0 / n1 + 1.0 / n2)
    else:
        se = math.sqrt(v1 / n1 + v2 / n2)
        num = (v1 / n1 + v2 / n2) ** 2
        den = ((v1 / n1) ** 2) / (n1 - 1) + ((v2 / n2) ** 2) / (n2 - 1)
        df = num / den if den > 0 else float(n1 + n2 - 2)
        sp = math.sqrt((v1 + v2) / 2.0)

    d = diff / sp if sp > 0 else 0.0
    hedges_g = d * (1.0 - 3.0 / (4.0 * (n1 + n2) - 9.0)) if (n1 + n2) > 3 else d
    t_crit = float(stats.t.ppf(1.0 - alpha / 2.0, df=df))
    ci_l, ci_h = diff - t_crit * se, diff + t_crit * se

    notices, atbl = check_group_assumptions({group_a: a, group_b: b}, alpha=alpha)
    title = "Student's Independent t-Test" if equal_var else "Welch's Independent t-Test"
    tid = "ttest_ind" if equal_var else "ttest_welch"

    tbl = ResultTable(
        title=title,
        headers=["Comparison", "Mean Diff", "SE", "t", "df", "p-value", "Cohen's d", "Hedges' g", f"{int((1-alpha)*100)}% CI"],
        rows=[[f"{group_a} − {group_b}", fmt_num(diff), fmt_num(se), fmt_num(res.statistic), fmt_num(df, 2), fmt_p(res.pvalue), fmt_num(d), fmt_num(hedges_g), f"[{fmt_num(ci_l)}, {fmt_num(ci_h)}]"]],
    )
    spair = SigPair(group_a, group_b, float(res.pvalue), diff, ci_l, ci_h, float(res.pvalue) < alpha)
    return StatResult(
        test_id=tid,
        test_name=title,
        alpha=alpha,
        metrics={"t": fmt_num(res.statistic), "df": fmt_num(df, 2), "p": fmt_p(res.pvalue), "Cohen's d": fmt_num(d), "Mean Diff": fmt_num(diff)},
        tables=[tbl, atbl],
        assumptions=notices,
        sig_pairs=[spair],
        cld_letters=compute_cld([group_a, group_b], {group_a: m1, group_b: m2}, [spair], alpha=alpha),
        suggested_plot="box",
        apa_line=f"t({fmt_num(df, 2)}) = {fmt_num(res.statistic, 2)}, p = {fmt_p(res.pvalue)}, d = {fmt_num(d, 2)}",
    )


def run_ttest_paired(
    group_a: str,
    a: np.ndarray,
    group_b: str,
    b: np.ndarray,
    *,
    alpha: float = 0.05,
    alternative: str = "two-sided",
) -> StatResult:
    n = min(len(a), len(b))
    if n < 2:
        raise ValueError("Paired t-test requires at least 2 complete pairs.")
    a_c, b_c = a[:n], b[:n]
    res = stats.ttest_rel(a_c, b_c, alternative=alternative)
    diffs = a_c - b_c
    mean_d = float(np.mean(diffs))
    sd_d = float(np.std(diffs, ddof=1))
    se_d = sd_d / math.sqrt(n)
    dz = mean_d / sd_d if sd_d > 0 else 0.0
    t_crit = float(stats.t.ppf(1.0 - alpha / 2.0, df=n - 1))
    ci_l, ci_h = mean_d - t_crit * se_d, mean_d + t_crit * se_d
    notices, atbl = check_group_assumptions({group_a: a_c, group_b: b_c}, alpha=alpha, paired=True)

    tbl = ResultTable(
        title="Paired-Samples t-Test",
        headers=["Pair", "n", "Mean Diff", "SD Diff", "t", "df", "p-value", "Cohen's dz", f"{int((1-alpha)*100)}% CI"],
        rows=[[f"{group_a} − {group_b}", str(n), fmt_num(mean_d), fmt_num(sd_d), fmt_num(res.statistic), str(n - 1), fmt_p(res.pvalue), fmt_num(dz), f"[{fmt_num(ci_l)}, {fmt_num(ci_h)}]"]],
    )
    spair = SigPair(group_a, group_b, float(res.pvalue), mean_d, ci_l, ci_h, float(res.pvalue) < alpha)
    return StatResult(
        test_id="ttest_paired",
        test_name="Paired-Samples t-Test",
        alpha=alpha,
        metrics={"t": fmt_num(res.statistic), "df": str(n - 1), "p": fmt_p(res.pvalue), "Cohen's dz": fmt_num(dz)},
        tables=[tbl, atbl],
        assumptions=notices,
        sig_pairs=[spair],
        suggested_plot="box",
        apa_line=f"t({n - 1}) = {fmt_num(res.statistic, 2)}, p = {fmt_p(res.pvalue)}, dz = {fmt_num(dz, 2)}",
    )


# ---- 3. ANOVA & Post-Hoc (Tukey's HSD, Games-Howell, Dunnett, Holm) -------


def _tukey_hsd_pairs(names: list[str], arrays: list[np.ndarray], alpha: float = 0.05) -> tuple[list[SigPair], ResultTable]:
    res = stats.tukey_hsd(*arrays)
    ci = res.confidence_interval(confidence_level=1.0 - alpha)
    pairs: list[SigPair] = []
    rows: list[list[str]] = []
    k = len(names)
    for i in range(k):
        for j in range(i + 1, k):
            diff = float(res.statistic[i, j])
            p = float(res.pvalue[i, j])
            lo = float(ci.low[i, j])
            hi = float(ci.high[i, j])
            sig = p < alpha
            pairs.append(SigPair(names[i], names[j], p, diff, lo, hi, sig))
            rows.append([
                f"{names[i]} − {names[j]}",
                fmt_num(diff),
                f"[{fmt_num(lo)}, {fmt_num(hi)}]",
                fmt_p(p),
                p_to_stars(p),
            ])
    tbl = ResultTable(
        title="Tukey's HSD Post-Hoc Pairwise Comparisons",
        headers=["Comparison", "Mean Diff", f"{int((1-alpha)*100)}% CI", "adj. p", "Sig."],
        rows=rows,
    )
    return pairs, tbl


def _games_howell_pairs(names: list[str], arrays: list[np.ndarray], alpha: float = 0.05) -> tuple[list[SigPair], ResultTable]:
    k = len(names)
    pairs: list[SigPair] = []
    rows: list[list[str]] = []
    for i in range(k):
        for j in range(i + 1, k):
            a, b = arrays[i], arrays[j]
            n1, n2 = len(a), len(b)
            m1, m2 = float(np.mean(a)), float(np.mean(b))
            v1, v2 = float(np.var(a, ddof=1)), float(np.var(b, ddof=1))
            diff = m1 - m2
            se = math.sqrt(v1 / n1 + v2 / n2)
            num = (v1 / n1 + v2 / n2) ** 2
            den = ((v1 / n1) ** 2) / max(1, n1 - 1) + ((v2 / n2) ** 2) / max(1, n2 - 1)
            df = num / den if den > 0 else float(n1 + n2 - 2)
            q = abs(diff) / (se / math.sqrt(2.0)) if se > 0 else 0.0
            p = float(stats.studentized_range.sf(q, k, df))
            q_crit = float(stats.studentized_range.ppf(1.0 - alpha, k, df))
            margin = q_crit * se / math.sqrt(2.0)
            lo, hi = diff - margin, diff + margin
            pairs.append(SigPair(names[i], names[j], p, diff, lo, hi, p < alpha))
            rows.append([f"{names[i]} − {names[j]}", fmt_num(diff), fmt_num(df, 1), f"[{fmt_num(lo)}, {fmt_num(hi)}]", fmt_p(p), p_to_stars(p)])
    tbl = ResultTable(
        title="Games-Howell Post-Hoc Comparisons (Unequal Variances)",
        headers=["Comparison", "Mean Diff", "df", f"{int((1-alpha)*100)}% CI", "adj. p", "Sig."],
        rows=rows,
    )
    return pairs, tbl


def _holm_pairwise_ttests(names: list[str], arrays: list[np.ndarray], alpha: float = 0.05) -> tuple[list[SigPair], ResultTable]:
    raw_pairs: list[tuple[str, str, float, float, float]] = []
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            res = stats.ttest_ind(arrays[i], arrays[j], equal_var=False)
            diff = float(np.mean(arrays[i]) - np.mean(arrays[j]))
            raw_pairs.append((names[i], names[j], diff, float(res.statistic), float(res.pvalue)))
    adj = _holm_adjust([rp[4] for rp in raw_pairs])
    pairs: list[SigPair] = []
    rows: list[list[str]] = []
    for (ga, gb, diff, tstat, p_raw), p_adj in zip(raw_pairs, adj):
        pairs.append(SigPair(ga, gb, p_adj, diff, None, None, p_adj < alpha))
        rows.append([f"{ga} − {gb}", fmt_num(diff), fmt_num(tstat), fmt_p(p_raw), fmt_p(p_adj), p_to_stars(p_adj)])
    tbl = ResultTable(
        title="Pairwise Welch t-Tests (Holm-Bonferroni Adjusted)",
        headers=["Comparison", "Mean Diff", "t", "raw p", "adj. p", "Sig."],
        rows=rows,
    )
    return pairs, tbl


def run_anova_oneway(
    groups: dict[str, np.ndarray],
    *,
    alpha: float = 0.05,
    posthoc: str = "tukey",
) -> StatResult:
    valid = {k: v for k, v in groups.items() if len(v) >= 2}
    if len(valid) < 2:
        raise ValueError("One-Way ANOVA requires at least 2 groups with ≥ 2 values each.")
    names = list(valid.keys())
    arrays = list(valid.values())
    f_stat, p_val = stats.f_oneway(*arrays)

    # Exact ANOVA sums of squares + effect sizes
    all_vals = np.concatenate(arrays)
    grand_mean = float(np.mean(all_vals))
    n_total = len(all_vals)
    k = len(arrays)
    ss_between = sum(len(a) * (float(np.mean(a)) - grand_mean) ** 2 for a in arrays)
    ss_within = sum(float(np.sum((a - np.mean(a)) ** 2)) for a in arrays)
    ss_total = ss_between + ss_within
    df_b = k - 1
    df_w = n_total - k
    ms_b = ss_between / df_b if df_b > 0 else 0.0
    ms_w = ss_within / df_w if df_w > 0 else 0.0
    eta2 = ss_between / ss_total if ss_total > 0 else 0.0
    omega2 = max(0.0, (ss_between - df_b * ms_w) / (ss_total + ms_w)) if (ss_total + ms_w) > 0 else 0.0

    anova_tbl = ResultTable(
        title="One-Way ANOVA Summary",
        headers=["Source", "SS", "df", "MS", "F", "p-value", "η²", "ω²"],
        rows=[
            ["Between Groups", fmt_num(ss_between), str(df_b), fmt_num(ms_b), fmt_num(f_stat), fmt_p(p_val), fmt_num(eta2), fmt_num(omega2)],
            ["Within Groups", fmt_num(ss_within), str(df_w), fmt_num(ms_w), "—", "—", "—", "—"],
            ["Total", fmt_num(ss_total), str(n_total - 1), "—", "—", "—", "—", "—"],
        ],
    )

    if posthoc == "games_howell":
        pairs, ph_tbl = _games_howell_pairs(names, arrays, alpha=alpha)
    elif posthoc == "holm":
        pairs, ph_tbl = _holm_pairwise_ttests(names, arrays, alpha=alpha)
    else:
        pairs, ph_tbl = _tukey_hsd_pairs(names, arrays, alpha=alpha)

    means = {n: float(np.mean(a)) for n, a in valid.items()}
    cld = compute_cld(names, means, pairs, alpha=alpha)
    notices, atbl = check_group_assumptions(valid, alpha=alpha)

    tid = "tukey_hsd" if posthoc == "tukey" else "anova_oneway"
    tname = "One-Way ANOVA + Tukey's HSD" if posthoc == "tukey" else f"One-Way ANOVA + {posthoc.replace('_', ' ').title()}"

    return StatResult(
        test_id=tid,
        test_name=tname,
        alpha=alpha,
        metrics={"F": fmt_num(f_stat), "df": f"({df_b}, {df_w})", "p": fmt_p(p_val), "η²": fmt_num(eta2), "ω²": fmt_num(omega2)},
        tables=[anova_tbl, ph_tbl, atbl],
        assumptions=notices,
        sig_pairs=pairs,
        cld_letters=cld,
        suggested_plot="box",
        apa_line=f"F({df_b}, {df_w}) = {fmt_num(f_stat, 2)}, p = {fmt_p(p_val)}, η² = {fmt_num(eta2, 3)}",
    )


def run_anova_welch(groups: dict[str, np.ndarray], alpha: float = 0.05) -> StatResult:
    valid = {k: v for k, v in groups.items() if len(v) >= 2}
    if len(valid) < 2:
        raise ValueError("Welch's ANOVA requires at least 2 groups with ≥ 2 values each.")
    names = list(valid.keys())
    arrays = list(valid.values())
    k = len(arrays)
    ns = np.array([len(a) for a in arrays], dtype=float)
    means_arr = np.array([np.mean(a) for a in arrays], dtype=float)
    vars_arr = np.array([np.var(a, ddof=1) for a in arrays], dtype=float)
    vars_arr = np.where(vars_arr <= 0, 1e-12, vars_arr)
    w = ns / vars_arr
    w_sum = float(np.sum(w))
    y_bar_w = float(np.sum(w * means_arr) / w_sum)
    f_num = float(np.sum(w * (means_arr - y_bar_w) ** 2) / (k - 1))
    lam = float(np.sum(((1.0 - w / w_sum) ** 2) / (ns - 1.0)))
    f_den = 1.0 + (2.0 * (k - 2) / (k * k - 1.0)) * lam
    f_stat = f_num / f_den
    df1 = k - 1
    df2 = (k * k - 1.0) / (3.0 * lam) if lam > 0 else float(np.sum(ns) - k)
    p_val = float(stats.f.sf(f_stat, df1, df2))

    tbl = ResultTable(
        title="Welch's One-Way ANOVA (Unequal Variances)",
        headers=["F (Welch)", "df1", "df2", "p-value"],
        rows=[[fmt_num(f_stat), str(df1), fmt_num(df2, 2), fmt_p(p_val)]],
    )
    pairs, ph_tbl = _games_howell_pairs(names, arrays, alpha=alpha)
    cld = compute_cld(names, {n: float(m) for n, m in zip(names, means_arr)}, pairs, alpha=alpha)
    return StatResult(
        test_id="anova_welch",
        test_name="Welch's ANOVA + Games-Howell",
        alpha=alpha,
        metrics={"F (Welch)": fmt_num(f_stat), "df": f"({df1}, {fmt_num(df2, 1)})", "p": fmt_p(p_val)},
        tables=[tbl, ph_tbl],
        sig_pairs=pairs,
        cld_letters=cld,
        suggested_plot="box",
        apa_line=f"Welch's F({df1}, {fmt_num(df2, 1)}) = {fmt_num(f_stat, 2)}, p = {fmt_p(p_val)}",
    )


def run_anova_twoway(
    factor_a_vals: list[str],
    factor_b_vals: list[str],
    y_vals: np.ndarray,
    *,
    factor_a_name: str = "Factor A",
    factor_b_name: str = "Factor B",
    alpha: float = 0.05,
) -> StatResult:
    """Two-Way ANOVA via OLS design matrix (Type II sums of squares, works for balanced & unbalanced)."""
    n = len(y_vals)
    levels_a = sorted(set(factor_a_vals))
    levels_b = sorted(set(factor_b_vals))
    if len(levels_a) < 2 or len(levels_b) < 2:
        raise ValueError("Two-Way ANOVA requires at least 2 levels in both Factor A and Factor B.")

    # Sum-to-zero (effects) coding for clean Type II SS
    def _dummy_matrix(vals: list[str], levels: list[str]) -> np.ndarray:
        cols = []
        for lv in levels[:-1]:
            c = np.array([1.0 if v == lv else (-1.0 if v == levels[-1] else 0.0) for v in vals])
            cols.append(c)
        return np.column_stack(cols)

    x0 = np.ones((n, 1))
    xa = _dummy_matrix(factor_a_vals, levels_a)
    xb = _dummy_matrix(factor_b_vals, levels_b)
    xab_cols = [xa[:, i] * xb[:, j] for i in range(xa.shape[1]) for j in range(xb.shape[1])]
    xab = np.column_stack(xab_cols)

    def _sse(X: np.ndarray) -> float:
        coef, *_ = np.linalg.lstsq(X, y_vals, rcond=None)
        resid = y_vals - X @ coef
        return float(np.sum(resid ** 2))

    sse_full = _sse(np.hstack([x0, xa, xb, xab]))
    sse_no_ab = _sse(np.hstack([x0, xa, xb]))
    sse_only_b = _sse(np.hstack([x0, xb]))
    sse_only_a = _sse(np.hstack([x0, xa]))

    ss_ab = max(0.0, sse_no_ab - sse_full)
    ss_a = max(0.0, sse_only_b - sse_no_ab)
    ss_b = max(0.0, sse_only_a - sse_no_ab)
    ss_err = sse_full

    df_a = len(levels_a) - 1
    df_b = len(levels_b) - 1
    df_ab = df_a * df_b
    df_err = n - (1 + df_a + df_b + df_ab)
    if df_err <= 0:
        raise ValueError("Not enough replicates per cell for Two-Way ANOVA error degrees of freedom.")

    ms_err = ss_err / df_err

    def _row(label: str, ss: float, df: int) -> list[str]:
        ms = ss / df
        f_v = ms / ms_err if ms_err > 0 else 0.0
        p_v = float(stats.f.sf(f_v, df, df_err))
        p_eta2 = ss / (ss + ss_err) if (ss + ss_err) > 0 else 0.0
        return [label, fmt_num(ss), str(df), fmt_num(ms), fmt_num(f_v), fmt_p(p_v), fmt_num(p_eta2)]

    r_a = _row(factor_a_name, ss_a, df_a)
    r_b = _row(factor_b_name, ss_b, df_b)
    r_ab = _row(f"{factor_a_name} × {factor_b_name}", ss_ab, df_ab)
    r_err = ["Residual", fmt_num(ss_err), str(df_err), fmt_num(ms_err), "—", "—", "—"]

    tbl = ResultTable(
        title="Two-Way ANOVA (Type II SS)",
        headers=["Source", "SS", "df", "MS", "F", "p-value", "Partial η²"],
        rows=[r_a, r_b, r_ab, r_err],
    )

    # Cell summary table
    cell_rows: list[list[str]] = []
    cell_groups: dict[str, np.ndarray] = {}
    for la in levels_a:
        for lb in levels_b:
            vals = np.array([y_vals[i] for i in range(n) if factor_a_vals[i] == la and factor_b_vals[i] == lb], dtype=float)
            if len(vals) > 0:
                key = f"{la} / {lb}"
                cell_groups[key] = vals
                cell_rows.append([la, lb, str(len(vals)), fmt_num(float(np.mean(vals))), fmt_num(float(np.std(vals, ddof=1)) if len(vals) > 1 else 0.0)])

    cell_tbl = ResultTable(
        title="Cell Means",
        headers=[factor_a_name, factor_b_name, "n", "Mean", "SD"],
        rows=cell_rows,
    )
    return StatResult(
        test_id="anova_twoway",
        test_name="Two-Way ANOVA",
        alpha=alpha,
        metrics={
            f"F({factor_a_name})": f"{r_a[4]} (p={r_a[5]})",
            f"F({factor_b_name})": f"{r_b[4]} (p={r_b[5]})",
            "F(Interaction)": f"{r_ab[4]} (p={r_ab[5]})",
        },
        tables=[tbl, cell_tbl],
        suggested_plot="box",
        plot_payload={"cell_groups": cell_groups, "factor_a": factor_a_name, "factor_b": factor_b_name},
    )


def run_anova_rm(groups: dict[str, np.ndarray], alpha: float = 0.05) -> StatResult:
    """One-Way Repeated-Measures ANOVA (rows = subjects, columns = conditions)."""
    names = list(groups.keys())
    k = len(names)
    if k < 2:
        raise ValueError("Repeated-Measures ANOVA requires at least 2 condition columns.")
    n = min(len(v) for v in groups.values())
    if n < 2:
        raise ValueError("Repeated-Measures ANOVA requires at least 2 complete subject rows.")
    mat = np.column_stack([groups[c][:n] for c in names])

    grand_mean = float(np.mean(mat))
    cond_means = np.mean(mat, axis=0)
    subj_means = np.mean(mat, axis=1)

    ss_cond = float(n * np.sum((cond_means - grand_mean) ** 2))
    ss_subj = float(k * np.sum((subj_means - grand_mean) ** 2))
    ss_total = float(np.sum((mat - grand_mean) ** 2))
    ss_err = max(0.0, ss_total - ss_cond - ss_subj)

    df_cond = k - 1
    df_subj = n - 1
    df_err = df_cond * df_subj
    ms_cond = ss_cond / df_cond
    ms_err = ss_err / df_err if df_err > 0 else 0.0
    f_stat = ms_cond / ms_err if ms_err > 0 else 0.0
    p_val = float(stats.f.sf(f_stat, df_cond, df_err))
    p_eta2 = ss_cond / (ss_cond + ss_err) if (ss_cond + ss_err) > 0 else 0.0

    tbl = ResultTable(
        title="One-Way Repeated-Measures ANOVA",
        headers=["Source", "SS", "df", "MS", "F", "p-value", "Partial η²"],
        rows=[
            ["Condition", fmt_num(ss_cond), str(df_cond), fmt_num(ms_cond), fmt_num(f_stat), fmt_p(p_val), fmt_num(p_eta2)],
            ["Subjects", fmt_num(ss_subj), str(df_subj), fmt_num(ss_subj / df_subj), "—", "—", "—"],
            ["Error", fmt_num(ss_err), str(df_err), fmt_num(ms_err), "—", "—", "—"],
        ],
    )
    # Paired Holm post-hoc
    raw_pairs: list[tuple[str, str, float, float, float]] = []
    for i in range(k):
        for j in range(i + 1, k):
            r = stats.ttest_rel(mat[:, i], mat[:, j])
            raw_pairs.append((names[i], names[j], float(cond_means[i] - cond_means[j]), float(r.statistic), float(r.pvalue)))
    adj = _holm_adjust([rp[4] for rp in raw_pairs])
    pairs = [SigPair(ga, gb, pa, diff, None, None, pa < alpha) for (ga, gb, diff, _, _), pa in zip(raw_pairs, adj)]
    ph_tbl = ResultTable(
        title="Paired Post-Hoc (Holm Adjusted)",
        headers=["Comparison", "Mean Diff", "t", "raw p", "adj. p", "Sig."],
        rows=[[f"{ga} − {gb}", fmt_num(diff), fmt_num(ts), fmt_p(pr), fmt_p(pa), p_to_stars(pa)] for (ga, gb, diff, ts, pr), pa in zip(raw_pairs, adj)],
    )
    cld = compute_cld(names, {names[i]: float(cond_means[i]) for i in range(k)}, pairs, alpha=alpha)
    return StatResult(
        test_id="anova_rm",
        test_name="Repeated-Measures ANOVA",
        alpha=alpha,
        metrics={"F": fmt_num(f_stat), "df": f"({df_cond}, {df_err})", "p": fmt_p(p_val), "Partial η²": fmt_num(p_eta2)},
        tables=[tbl, ph_tbl],
        sig_pairs=pairs,
        cld_letters=cld,
        suggested_plot="box",
        apa_line=f"F({df_cond}, {df_err}) = {fmt_num(f_stat, 2)}, p = {fmt_p(p_val)}, ηp² = {fmt_num(p_eta2, 3)}",
    )


# ---- 4. Non-Parametric Tests ----------------------------------------------


def run_mann_whitney(group_a: str, a: np.ndarray, group_b: str, b: np.ndarray, alpha: float = 0.05) -> StatResult:
    res = stats.mannwhitneyu(a, b, alternative="two-sided")
    n1, n2 = len(a), len(b)
    r_rb = 1.0 - (2.0 * float(res.statistic)) / (n1 * n2)
    tbl = ResultTable(
        title="Mann-Whitney U Test",
        headers=["Comparison", "U", "p-value", "Rank-Biserial r", f"Median ({group_a})", f"Median ({group_b})"],
        rows=[[f"{group_a} vs {group_b}", fmt_num(res.statistic), fmt_p(res.pvalue), fmt_num(r_rb), fmt_num(float(np.median(a))), fmt_num(float(np.median(b)))]],
    )
    sp = SigPair(group_a, group_b, float(res.pvalue), float(np.median(a) - np.median(b)), None, None, float(res.pvalue) < alpha)
    return StatResult(
        test_id="mann_whitney",
        test_name="Mann-Whitney U Test",
        alpha=alpha,
        metrics={"U": fmt_num(res.statistic), "p": fmt_p(res.pvalue), "Rank-Biserial r": fmt_num(r_rb)},
        tables=[tbl],
        sig_pairs=[sp],
        suggested_plot="violin",
        apa_line=f"U = {fmt_num(res.statistic, 1)}, p = {fmt_p(res.pvalue)}, r = {fmt_num(r_rb, 3)}",
    )


def run_wilcoxon(group_a: str, a: np.ndarray, group_b: str, b: np.ndarray, alpha: float = 0.05) -> StatResult:
    n = min(len(a), len(b))
    res = stats.wilcoxon(a[:n], b[:n])
    tbl = ResultTable(
        title="Wilcoxon Signed-Rank Test",
        headers=["Pair", "n", "W", "p-value", f"Median ({group_a})", f"Median ({group_b})"],
        rows=[[f"{group_a} vs {group_b}", str(n), fmt_num(res.statistic), fmt_p(res.pvalue), fmt_num(float(np.median(a[:n]))), fmt_num(float(np.median(b[:n])))]],
    )
    sp = SigPair(group_a, group_b, float(res.pvalue), float(np.median(a[:n] - b[:n])), None, None, float(res.pvalue) < alpha)
    return StatResult(
        test_id="wilcoxon",
        test_name="Wilcoxon Signed-Rank Test",
        alpha=alpha,
        metrics={"W": fmt_num(res.statistic), "p": fmt_p(res.pvalue)},
        tables=[tbl],
        sig_pairs=[sp],
        suggested_plot="violin",
        apa_line=f"W = {fmt_num(res.statistic, 1)}, p = {fmt_p(res.pvalue)}",
    )


def run_kruskal(groups: dict[str, np.ndarray], alpha: float = 0.05) -> StatResult:
    valid = {k: v for k, v in groups.items() if len(v) >= 2}
    if len(valid) < 2:
        raise ValueError("Kruskal-Wallis test requires at least 2 groups.")
    names = list(valid.keys())
    arrays = list(valid.values())
    h_stat, p_val = stats.kruskal(*arrays)
    n_total = sum(len(a) for a in arrays)
    k = len(arrays)
    eps2 = max(0.0, (float(h_stat) - k + 1) / (n_total - k)) if n_total > k else 0.0

    # Dunn's post-hoc test (Holm adjusted)
    all_vals = np.concatenate(arrays)
    ranks = stats.rankdata(all_vals)
    # Tie correction factor
    _, counts = np.unique(all_vals, return_counts=True)
    tie_corr = float(np.sum(counts ** 3 - counts)) / (12.0 * (n_total - 1)) if n_total > 1 else 0.0
    var_rank = (n_total * (n_total + 1)) / 12.0 - tie_corr

    mean_ranks: list[float] = []
    pos = 0
    for a in arrays:
        mean_ranks.append(float(np.mean(ranks[pos : pos + len(a)])))
        pos += len(a)

    raw_dunn: list[tuple[str, str, float, float]] = []
    for i in range(k):
        for j in range(i + 1, k):
            se = math.sqrt(var_rank * (1.0 / len(arrays[i]) + 1.0 / len(arrays[j])))
            z = (mean_ranks[i] - mean_ranks[j]) / se if se > 0 else 0.0
            p_raw = float(2.0 * stats.norm.sf(abs(z)))
            raw_dunn.append((names[i], names[j], z, p_raw))
    adj = _holm_adjust([d[3] for d in raw_dunn])
    pairs = [SigPair(ga, gb, pa, z, None, None, pa < alpha) for (ga, gb, z, _), pa in zip(raw_dunn, adj)]

    kw_tbl = ResultTable(
        title="Kruskal-Wallis H Test",
        headers=["H", "df", "p-value", "Epsilon² (ε²)"],
        rows=[[fmt_num(h_stat), str(k - 1), fmt_p(p_val), fmt_num(eps2)]],
    )
    dunn_tbl = ResultTable(
        title="Dunn's Post-Hoc Comparisons (Holm Adjusted)",
        headers=["Comparison", "z", "raw p", "adj. p", "Sig."],
        rows=[[f"{ga} − {gb}", fmt_num(z), fmt_p(pr), fmt_p(pa), p_to_stars(pa)] for (ga, gb, z, pr), pa in zip(raw_dunn, adj)],
    )
    medians = {n: float(np.median(a)) for n, a in valid.items()}
    cld = compute_cld(names, medians, pairs, alpha=alpha)
    return StatResult(
        test_id="kruskal",
        test_name="Kruskal-Wallis + Dunn's Post-Hoc",
        alpha=alpha,
        metrics={"H": fmt_num(h_stat), "df": str(k - 1), "p": fmt_p(p_val), "ε²": fmt_num(eps2)},
        tables=[kw_tbl, dunn_tbl],
        sig_pairs=pairs,
        cld_letters=cld,
        suggested_plot="violin",
        apa_line=f"H({k - 1}) = {fmt_num(h_stat, 2)}, p = {fmt_p(p_val)}, ε² = {fmt_num(eps2, 3)}",
    )


def run_friedman(groups: dict[str, np.ndarray], alpha: float = 0.05) -> StatResult:
    names = list(groups.keys())
    k = len(names)
    if k < 3:
        raise ValueError("Friedman test requires at least 3 repeated-measure columns.")
    n = min(len(v) for v in groups.values())
    cols = [groups[c][:n] for c in names]
    stat, p_val = stats.friedmanchisquare(*cols)
    kendall_w = float(stat) / (n * (k - 1)) if n > 0 else 0.0
    tbl = ResultTable(
        title="Friedman Test",
        headers=["χ² (Friedman)", "df", "p-value", "Kendall's W", "Subjects (n)"],
        rows=[[fmt_num(stat), str(k - 1), fmt_p(p_val), fmt_num(kendall_w), str(n)]],
    )
    return StatResult(
        test_id="friedman",
        test_name="Friedman Repeated-Measures Test",
        alpha=alpha,
        metrics={"χ²": fmt_num(stat), "df": str(k - 1), "p": fmt_p(p_val), "Kendall's W": fmt_num(kendall_w)},
        tables=[tbl],
        suggested_plot="violin",
        apa_line=f"χ²({k - 1}) = {fmt_num(stat, 2)}, p = {fmt_p(p_val)}, W = {fmt_num(kendall_w, 3)}",
    )


# ---- 5. Correlation, Curve Fits, IB Max/Min Gradients & Regressions -------


def run_correlation(
    x_name: str,
    x: np.ndarray,
    y_name: str,
    y: np.ndarray,
    *,
    method: str = "pearson",
    alpha: float = 0.05,
) -> StatResult:
    if len(x) < 3 or len(y) < 3:
        raise ValueError("Correlation requires at least 3 paired observations.")
    n = min(len(x), len(y))
    xc, yc = x[:n], y[:n]

    if method == "spearman":
        r, p = stats.spearmanr(xc, yc)
        symbol, tname, tid = "ρ", "Spearman's Rank Correlation", "spearman"
    elif method == "kendall":
        r, p = stats.kendalltau(xc, yc)
        symbol, tname, tid = "τ", "Kendall's Tau Correlation", "kendall"
    else:
        r, p = stats.pearsonr(xc, yc)
        symbol, tname, tid = "r", "Pearson's Correlation", "pearson"

    r_val = float(r)
    p_val = float(p)
    r2 = r_val * r_val
    # Fisher z 95% CI for Pearson/Spearman
    ci_str = "—"
    if n > 3 and abs(r_val) < 0.999999:
        z = math.atanh(r_val)
        se = 1.0 / math.sqrt(n - 3)
        z_crit = float(stats.norm.ppf(1.0 - alpha / 2.0))
        ci_l, ci_h = math.tanh(z - z_crit * se), math.tanh(z + z_crit * se)
        ci_str = f"[{fmt_num(ci_l)}, {fmt_num(ci_h)}]"

    lin = stats.linregress(xc, yc)
    tbl = ResultTable(
        title=tname,
        headers=["X", "Y", "n", symbol, "R²", "p-value", f"{int((1-alpha)*100)}% CI", "Slope", "Intercept"],
        rows=[[x_name, y_name, str(n), fmt_num(r_val), fmt_num(r2), fmt_p(p_val), ci_str, fmt_num(lin.slope), fmt_num(lin.intercept)]],
    )
    return StatResult(
        test_id=tid,
        test_name=tname,
        alpha=alpha,
        metrics={symbol: fmt_num(r_val), "R²": fmt_num(r2), "p": fmt_p(p_val), "n": str(n)},
        tables=[tbl],
        suggested_plot="scatter",
        plot_payload={"r": r_val, "r2": r2, "p": p_val, "symbol": symbol, "slope": float(lin.slope), "intercept": float(lin.intercept)},
        apa_line=f"{symbol}({n - 2}) = {fmt_num(r_val, 3)}, p = {fmt_p(p_val)}, R² = {fmt_num(r2, 3)}",
    )


def run_correlation_matrix(data: dict[str, np.ndarray], method: str = "pearson", alpha: float = 0.05) -> StatResult:
    names = list(data.keys())
    k = len(names)
    if k < 2:
        raise ValueError("Correlation matrix requires at least 2 numeric columns.")
    r_mat = np.ones((k, k), dtype=float)
    p_mat = np.zeros((k, k), dtype=float)
    for i in range(k):
        for j in range(i + 1, k):
            a, b = data[names[i]], data[names[j]]
            n = min(len(a), len(b))
            if n < 3:
                r_mat[i, j] = r_mat[j, i] = float("nan")
                p_mat[i, j] = p_mat[j, i] = float("nan")
                continue
            if method == "spearman":
                r, p = stats.spearmanr(a[:n], b[:n])
            elif method == "kendall":
                r, p = stats.kendalltau(a[:n], b[:n])
            else:
                r, p = stats.pearsonr(a[:n], b[:n])
            r_mat[i, j] = r_mat[j, i] = float(r)
            p_mat[i, j] = p_mat[j, i] = float(p)

    rows = [[names[i]] + [f"{fmt_num(r_mat[i, j], 3)} {p_to_stars(p_mat[i, j]) if i != j else ''}".strip() for j in range(k)] for i in range(k)]
    tbl = ResultTable(
        title=f"Correlation Matrix ({method.title()})",
        headers=["Variable"] + names,
        rows=rows,
    )
    return StatResult(
        test_id="corr_matrix",
        test_name=f"Correlation Matrix ({method.title()})",
        alpha=alpha,
        metrics={"Variables": str(k), "Method": method.title()},
        tables=[tbl],
        suggested_plot="heatmap",
        plot_payload={"names": names, "r_matrix": r_mat, "p_matrix": p_mat, "method": method},
    )


def run_curve_fit(
    x_name: str,
    x: np.ndarray,
    y_name: str,
    y: np.ndarray,
    *,
    fit_type: str = "linear",
    alpha: float = 0.05,
) -> StatResult:
    """Fit linear, poly2, poly3, exponential, power, or logarithmic model."""
    n = min(len(x), len(y))
    if n < 3:
        raise ValueError("Curve fitting requires at least 3 paired points.")
    xc, yc = x[:n].astype(float), y[:n].astype(float)

    eq_str = ""
    params_rows: list[list[str]] = []
    fit_info: dict[str, Any] = {"fit_type": fit_type}

    if fit_type == "linear":
        lin = stats.linregress(xc, yc)
        y_pred = lin.slope * xc + lin.intercept
        sign = "−" if lin.intercept < 0 else "+"
        eq_str = f"y = {fmt_num(lin.slope, 4)}x {sign} {fmt_num(abs(lin.intercept), 4)}"
        params_rows = [
            ["Slope (m)", fmt_num(lin.slope), fmt_num(lin.stderr), fmt_p(lin.pvalue)],
            ["Intercept (b)", fmt_num(lin.intercept), fmt_num(lin.intercept_stderr), "—"],
        ]
        fit_info.update({"slope": float(lin.slope), "intercept": float(lin.intercept), "p": float(lin.pvalue)})
    elif fit_type in ("poly2", "poly3"):
        deg = 2 if fit_type == "poly2" else 3
        if n <= deg:
            raise ValueError(f"Degree-{deg} polynomial requires at least {deg + 1} points.")
        coeffs = np.polyfit(xc, yc, deg)
        y_pred = np.polyval(coeffs, xc)
        terms = []
        for idx, c in enumerate(coeffs):
            pwr = deg - idx
            params_rows.append([f"c_{pwr} (x^{pwr})", fmt_num(float(c)), "—", "—"])
            if pwr > 1:
                terms.append(f"{fmt_num(float(c), 3)}x^{pwr}")
            elif pwr == 1:
                terms.append(f"{fmt_num(float(c), 3)}x")
            else:
                terms.append(f"{fmt_num(float(c), 3)}")
        eq_str = "y = " + " + ".join(terms)
        fit_info["coeffs"] = [float(c) for c in coeffs]
    elif fit_type == "exponential":
        if np.any(yc <= 0):
            raise ValueError("Exponential fit requires strictly positive Y values (y > 0).")
        lin = stats.linregress(xc, np.log(yc))
        a = math.exp(float(lin.intercept))
        b = float(lin.slope)
        y_pred = a * np.exp(b * xc)
        eq_str = f"y = {fmt_num(a, 4)} · e^({fmt_num(b, 4)}x)"
        params_rows = [["a (scale)", fmt_num(a), "—", "—"], ["b (rate)", fmt_num(b), fmt_num(lin.stderr), fmt_p(lin.pvalue)]]
        fit_info.update({"a": a, "b": b})
    elif fit_type == "power":
        if np.any(xc <= 0) or np.any(yc <= 0):
            raise ValueError("Power-law fit requires strictly positive X and Y values.")
        lin = stats.linregress(np.log(xc), np.log(yc))
        a = math.exp(float(lin.intercept))
        b = float(lin.slope)
        y_pred = a * np.power(xc, b)
        eq_str = f"y = {fmt_num(a, 4)} · x^({fmt_num(b, 4)})"
        params_rows = [["a (coeff)", fmt_num(a), "—", "—"], ["b (exponent)", fmt_num(b), fmt_num(lin.stderr), fmt_p(lin.pvalue)]]
        fit_info.update({"a": a, "b": b})
    elif fit_type == "logarithmic":
        if np.any(xc <= 0):
            raise ValueError("Logarithmic fit requires strictly positive X values (x > 0).")
        lin = stats.linregress(np.log(xc), yc)
        a = float(lin.slope)
        b = float(lin.intercept)
        y_pred = a * np.log(xc) + b
        eq_str = f"y = {fmt_num(a, 4)}·ln(x) + {fmt_num(b, 4)}"
        params_rows = [["a (ln coeff)", fmt_num(a), fmt_num(lin.stderr), fmt_p(lin.pvalue)], ["b (intercept)", fmt_num(b), "—", "—"]]
        fit_info.update({"a": a, "b": b})
    else:
        raise ValueError(f"Unknown fit type: {fit_type}")

    residuals = yc - y_pred
    ss_res = float(np.sum(residuals ** 2))
    ss_tot = float(np.sum((yc - np.mean(yc)) ** 2))
    r2 = 1.0 - (ss_res / ss_tot) if ss_tot > 0 else 1.0
    rmse = math.sqrt(ss_res / n)

    fit_info.update({"r2": r2, "rmse": rmse, "equation": eq_str, "residuals": residuals})
    tbl = ResultTable(
        title=f"Curve Fit ({fit_type.title()}): {y_name} vs {x_name}",
        headers=["Parameter", "Estimate", "SE", "p-value"],
        rows=params_rows,
    )
    return StatResult(
        test_id="regression_fit",
        test_name=f"Curve Fit ({fit_type.title()})",
        alpha=alpha,
        metrics={"Equation": eq_str, "R²": fmt_num(r2), "RMSE": fmt_num(rmse), "n": str(n)},
        tables=[tbl],
        suggested_plot="scatter",
        plot_payload=fit_info,
        apa_line=f"{eq_str}, R² = {fmt_num(r2, 4)}, RMSE = {fmt_num(rmse, 4)}",
    )


def compute_ib_max_min_gradients(
    x: np.ndarray,
    y: np.ndarray,
    dx: np.ndarray | float = 0.0,
    dy: np.ndarray | float = 0.0,
) -> dict[str, float]:
    """Compute IB IA best-fit line AND maximum/minimum gradient (worst-fit) lines.

    Uses the standard IB method anchored to the first and last error-bar corners
    (steepest: bottom-right of first to top-left of last; shallowest: top-left of
    first to bottom-right of last), ensuring lines stay consistent with error bars.
    """
    n = min(len(x), len(y))
    if n < 2:
        raise ValueError("IB gradient analysis requires at least 2 points.")
    order = np.argsort(x[:n])
    xs = x[:n][order].astype(float)
    ys = y[:n][order].astype(float)
    dx_arr = np.full(n, float(dx)) if np.ndim(dx) == 0 else np.asarray(dx, dtype=float)[:n][order]
    dy_arr = np.full(n, float(dy)) if np.ndim(dy) == 0 else np.asarray(dy, dtype=float)[:n][order]

    lin = stats.linregress(xs, ys)
    m_best = float(lin.slope)
    b_best = float(lin.intercept)

    # Steepest (max gradient) through extreme corners of first & last points
    x1_max = xs[0] + dx_arr[0]
    y1_max = ys[0] - dy_arr[0]
    x2_max = xs[-1] - dx_arr[-1]
    y2_max = ys[-1] + dy_arr[-1]
    if abs(x2_max - x1_max) < 1e-12:
        x1_max, x2_max = xs[0], xs[-1]
    m_max = (y2_max - y1_max) / (x2_max - x1_max) if abs(x2_max - x1_max) > 1e-12 else m_best
    b_max = y1_max - m_max * x1_max

    # Shallowest (min gradient) through opposite extreme corners
    x1_min = xs[0] - dx_arr[0]
    y1_min = ys[0] + dy_arr[0]
    x2_min = xs[-1] + dx_arr[-1]
    y2_min = ys[-1] - dy_arr[-1]
    if abs(x2_min - x1_min) < 1e-12:
        x1_min, x2_min = xs[0], xs[-1]
    m_min = (y2_min - y1_min) / (x2_min - x1_min) if abs(x2_min - x1_min) > 1e-12 else m_best
    b_min = y1_min - m_min * x1_min

    # Ensure m_max >= m_min even for negative slopes
    if m_max < m_min:
        m_max, m_min = m_min, m_max
        b_max, b_min = b_min, b_max

    dm = abs(m_max - m_min) / 2.0
    db = abs(b_max - b_min) / 2.0
    pct_dm = (dm / abs(m_best) * 100.0) if abs(m_best) > 1e-12 else 0.0

    return {
        "m_best": m_best,
        "b_best": b_best,
        "m_max": float(m_max),
        "b_max": float(b_max),
        "m_min": float(m_min),
        "b_min": float(b_min),
        "dm": float(dm),
        "db": float(db),
        "pct_dm": float(pct_dm),
        "r2": float(lin.rvalue ** 2),
    }


def run_ib_gradient(
    x_name: str,
    x: np.ndarray,
    y_name: str,
    y: np.ndarray,
    dx: np.ndarray | float = 0.0,
    dy: np.ndarray | float = 0.0,
    alpha: float = 0.05,
) -> StatResult:
    g = compute_ib_max_min_gradients(x, y, dx=dx, dy=dy)
    tbl = ResultTable(
        title=f"IB Max/Min Gradient Analysis ({y_name} vs {x_name})",
        headers=["Line", "Gradient (m)", "Y-Intercept (b)"],
        rows=[
            ["Best Fit", fmt_num(g["m_best"]), fmt_num(g["b_best"])],
            ["Maximum Gradient", fmt_num(g["m_max"]), fmt_num(g["b_max"])],
            ["Minimum Gradient", fmt_num(g["m_min"]), fmt_num(g["b_min"])],
            ["Uncertainty (±)", f"± {fmt_num(g['dm'])} ({fmt_num(g['pct_dm'], 2)}%)", f"± {fmt_num(g['db'])}"],
        ],
    )
    return StatResult(
        test_id="ib_gradient",
        test_name="IB Max/Min Gradient (Worst-Fit) Analysis",
        alpha=alpha,
        metrics={
            "Gradient": f"{fmt_num(g['m_best'])} ± {fmt_num(g['dm'])}",
            "Y-Intercept": f"{fmt_num(g['b_best'])} ± {fmt_num(g['db'])}",
            "% Unc. in m": f"{fmt_num(g['pct_dm'], 2)}%",
            "R²": fmt_num(g["r2"]),
        },
        tables=[tbl],
        suggested_plot="scatter",
        plot_payload={"ib_gradient": g},
        apa_line=f"m = {fmt_num(g['m_best'])} ± {fmt_num(g['dm'])}, b = {fmt_num(g['b_best'])} ± {fmt_num(g['db'])}, R² = {fmt_num(g['r2'])}",
    )


def run_linearization(
    x_name: str,
    x: np.ndarray,
    y_name: str,
    y: np.ndarray,
    *,
    x_transform: str = "none",
    y_transform: str = "none",
    x_power: float = 2.0,
    y_power: float = 2.0,
    dx: np.ndarray | float | None = None,
    dy: np.ndarray | float | None = None,
    x_meta: Any | None = None,
    y_meta: Any | None = None,
    unc_method: str = "calculus",
    auto_select: bool = False,
    alpha: float = 0.05,
) -> StatResult:
    """Linearize (X, Y) data, propagate uncertainties, fit linear model, and compare candidates."""
    from .data_model import ColumnMeta
    from .linearize import (
        back_transform_y,
        evaluate_linearization_candidates,
        format_linearized_equations,
        linearize_xy_arrays,
        match_preset_id,
    )

    n_raw = min(len(x), len(y))
    if n_raw < 3:
        raise ValueError("Data linearization requires at least 3 paired numeric points.")
    xr = np.asarray(x[:n_raw], dtype=float)
    yr = np.asarray(y[:n_raw], dtype=float)

    candidates = evaluate_linearization_candidates(xr, yr, include_identity=True)
    if auto_select and candidates:
        best = candidates[0]
        x_transform = best.x_transform
        y_transform = best.y_transform

    dx_arr: np.ndarray | None = None
    if dx is not None:
        dx_arr = np.full(n_raw, abs(float(dx)), dtype=float) if np.ndim(dx) == 0 else np.abs(np.asarray(dx, dtype=float)[:n_raw])
    dy_arr: np.ndarray | None = None
    if dy is not None:
        dy_arr = np.full(n_raw, abs(float(dy)), dtype=float) if np.ndim(dy) == 0 else np.abs(np.asarray(dy, dtype=float)[:n_raw])

    xm = x_meta if isinstance(x_meta, ColumnMeta) else ColumnMeta(name=x_name)
    ym = y_meta if isinstance(y_meta, ColumnMeta) else ColumnMeta(name=y_name)

    lxy = linearize_xy_arrays(
        xr,
        yr,
        x_transform=x_transform,
        y_transform=y_transform,
        x_power=x_power,
        y_power=y_power,
        dx=dx_arr,
        dy=dy_arr,
        x_meta=xm,
        y_meta=ym,
        unc_method=unc_method,
    )
    if len(lxy.x) < 3:
        raise ValueError(
            f"Linearization ({lxy.x_meta.name} vs {lxy.y_meta.name}) left fewer than 3 valid in-domain points."
        )

    lin = stats.linregress(lxy.x, lxy.y)
    r_val = float(lin.rvalue)
    r2_lin = r_val * r_val
    y_hat = lin.slope * lxy.x + lin.intercept
    rmse = math.sqrt(float(np.mean((lxy.y - y_hat) ** 2)))

    r2_orig_str = "—"
    y_hat_orig = back_transform_y(y_hat, y_transform, y_power)
    if y_hat_orig is not None and np.all(np.isfinite(y_hat_orig)):
        ss_tot = float(np.sum((lxy.y_raw - np.mean(lxy.y_raw)) ** 2))
        ss_res = float(np.sum((lxy.y_raw - y_hat_orig) ** 2))
        r2_orig = 1.0 - (ss_res / ss_tot) if ss_tot > 0 else 1.0
        r2_orig_str = fmt_num(r2_orig, 4)

    lin_eq, orig_eq = format_linearized_equations(
        float(lin.slope),
        float(lin.intercept),
        x_transform,
        y_transform,
        x_power=x_power,
        y_power=y_power,
    )

    fit_rows = [
        ["Transformed X'", lxy.x_meta.format_axis_label("parens"), "—", "—"],
        ["Transformed Y'", lxy.y_meta.format_axis_label("parens"), "—", "—"],
        ["Slope (m)", fmt_num(float(lin.slope)), fmt_num(float(lin.stderr)), fmt_p(float(lin.pvalue))],
        ["Intercept (b)", fmt_num(float(lin.intercept)), fmt_num(float(lin.intercept_stderr)), "—"],
        ["Linear r / R²", f"r = {fmt_num(r_val, 4)}, R² = {fmt_num(r2_lin, 4)}", f"Orig. R² = {r2_orig_str}", f"RMSE = {fmt_num(rmse, 4)}"],
        ["Linearized Equation", lin_eq, "—", "—"],
        ["Implied Model", orig_eq, "—", "—"],
    ]

    has_err = (lxy.dx is not None and np.any(lxy.dx > 0)) or (lxy.dy is not None and np.any(lxy.dy > 0))
    ib_grad: dict[str, float] | None = None
    if has_err:
        ib_grad = compute_ib_max_min_gradients(
            lxy.x,
            lxy.y,
            dx=lxy.dx if lxy.dx is not None else 0.0,
            dy=lxy.dy if lxy.dy is not None else 0.0,
        )
        fit_rows.append(
            [
                "IB Gradient (m ± Δm)",
                f"{fmt_num(ib_grad['m_best'])} ± {fmt_num(ib_grad['dm'])} ({fmt_num(ib_grad['pct_dm'], 2)}%)",
                f"Max: {fmt_num(ib_grad['m_max'])}",
                f"Min: {fmt_num(ib_grad['m_min'])}",
            ]
        )
        fit_rows.append(
            [
                "IB Intercept (b ± Δb)",
                f"{fmt_num(ib_grad['b_best'])} ± {fmt_num(ib_grad['db'])}",
                f"Max: {fmt_num(ib_grad['b_max'])}",
                f"Min: {fmt_num(ib_grad['b_min'])}",
            ]
        )

    if lxy.dropped_count > 0:
        fit_rows.append(["Out-of-Domain Dropped", str(lxy.dropped_count), "—", "—"])

    fit_tbl = ResultTable(
        title=f"Linearized Fit: {lxy.y_meta.name} vs {lxy.x_meta.name}",
        headers=["Metric", "Value", "SE / Detail", "p-value / Note"],
        rows=fit_rows,
    )

    cand_rows = [
        [
            c.label,
            c.x_transform,
            c.y_transform,
            fmt_num(c.r2_linear, 4),
            fmt_num(c.r2_original, 4) if c.r2_original is not None else "—",
            fmt_num(c.slope, 4),
            fmt_num(c.intercept, 4),
            c.original_eq,
            str(c.n_valid),
        ]
        for c in candidates
    ]
    cand_tbl = ResultTable(
        title="Candidate Linearization Comparison (Ranked by R²)",
        headers=["Model", "X'", "Y'", "Linear R²", "Orig. R²", "Slope", "Intercept", "Equation", "n"],
        rows=cand_rows,
    )

    # Preview table of linearized values & propagated uncertainties
    data_headers = [x_name, y_name, lxy.x_meta.name, lxy.y_meta.name]
    if lxy.dx is not None:
        data_headers.append(f"Δ({lxy.x_meta.name})")
    if lxy.dy is not None:
        data_headers.append(f"Δ({lxy.y_meta.name})")
    data_rows: list[list[str]] = []
    for i in range(min(50, len(lxy.x))):
        row_vals = [
            fmt_num(float(lxy.x_raw[i]), 4),
            fmt_num(float(lxy.y_raw[i]), 4),
            fmt_num(float(lxy.x[i]), 4),
            fmt_num(float(lxy.y[i]), 4),
        ]
        if lxy.dx is not None:
            row_vals.append(fmt_num(float(lxy.dx[i]), 4))
        if lxy.dy is not None:
            row_vals.append(fmt_num(float(lxy.dy[i]), 4))
        data_rows.append(row_vals)
    data_tbl = ResultTable(
        title=f"Linearized Data & Propagated Uncertainties ({unc_method})",
        headers=data_headers,
        rows=data_rows,
    )

    metrics: dict[str, str] = {
        "Transform": f"{lxy.y_meta.name} vs {lxy.x_meta.name}",
        "R²": fmt_num(r2_lin, 4),
        "Slope": (
            f"{fmt_num(ib_grad['m_best'])} ± {fmt_num(ib_grad['dm'])}"
            if ib_grad is not None
            else fmt_num(float(lin.slope), 4)
        ),
        "Model": orig_eq,
    }
    return StatResult(
        test_id="linearize",
        test_name=f"Data Linearization ({lxy.y_meta.name} vs {lxy.x_meta.name})",
        alpha=alpha,
        metrics=metrics,
        tables=[fit_tbl, cand_tbl, data_tbl],
        suggested_plot="scatter",
        plot_payload={
            "x_transform": x_transform,
            "y_transform": y_transform,
            "x_power": x_power,
            "y_power": y_power,
            "preset_id": match_preset_id(x_transform, y_transform),
            "unc_method": unc_method,
            "r2": r2_lin,
            "slope": float(lin.slope),
            "intercept": float(lin.intercept),
            "lin_eq": lin_eq,
            "orig_eq": orig_eq,
            "ib_gradient": ib_grad,
        },
        apa_line=f"{lin_eq}, r = {fmt_num(r_val, 4)}, R² = {fmt_num(r2_lin, 4)}, {fmt_p_eq(float(lin.pvalue))}",
    )


def run_multiple_regression(
    y_name: str,
    y: np.ndarray,
    x_dict: dict[str, np.ndarray],
    alpha: float = 0.05,
) -> StatResult:
    p_names = list(x_dict.keys())
    k = len(p_names)
    n = len(y)
    if k < 1 or n <= k + 1:
        raise ValueError("Multiple regression requires n > number of predictors + 1.")
    X = np.column_stack([np.ones(n)] + [x_dict[p][:n] for p in p_names])
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    y_pred = X @ beta
    resid = y - y_pred
    df_res = n - k - 1
    ss_res = float(np.sum(resid ** 2))
    ss_tot = float(np.sum((y - np.mean(y)) ** 2))
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else 1.0
    adj_r2 = 1.0 - (1.0 - r2) * (n - 1) / df_res
    mse = ss_res / df_res
    ms_reg = (ss_tot - ss_res) / k
    f_stat = ms_reg / mse if mse > 0 else 0.0
    f_p = float(stats.f.sf(f_stat, k, df_res))

    cov = mse * np.linalg.pinv(X.T @ X)
    se = np.sqrt(np.maximum(0.0, np.diag(cov)))
    t_vals = np.where(se > 0, beta / se, 0.0)
    p_vals = 2.0 * stats.t.sf(np.abs(t_vals), df=df_res)

    rows = []
    for label, b, s, tv, pv in zip(["(Intercept)"] + p_names, beta, se, t_vals, p_vals):
        rows.append([label, fmt_num(float(b)), fmt_num(float(s)), fmt_num(float(tv)), fmt_p(float(pv)), p_to_stars(float(pv))])

    tbl = ResultTable(
        title=f"Multiple Linear Regression (Target: {y_name})",
        headers=["Predictor", "Estimate (β)", "SE", "t", "p-value", "Sig."],
        rows=rows,
    )
    return StatResult(
        test_id="multiple_regression",
        test_name="Multiple Linear Regression",
        alpha=alpha,
        metrics={"R²": fmt_num(r2), "Adj. R²": fmt_num(adj_r2), "F": f"{fmt_num(f_stat)} (p={fmt_p(f_p)})", "n": str(n)},
        tables=[tbl],
        suggested_plot="scatter",
        plot_payload={"y_true": y, "y_pred": y_pred, "residuals": resid, "r2": r2},
        apa_line=f"F({k}, {df_res}) = {fmt_num(f_stat, 2)}, p = {fmt_p(f_p)}, R² = {fmt_num(r2, 3)}, Adj. R² = {fmt_num(adj_r2, 3)}",
    )


def run_logistic_regression(
    y_name: str,
    y_raw: np.ndarray,
    x_dict: dict[str, np.ndarray],
    alpha: float = 0.05,
) -> StatResult:
    p_names = list(x_dict.keys())
    n = len(y_raw)
    unique = sorted(set(float(v) for v in y_raw))
    if len(unique) != 2:
        raise ValueError("Binary Logistic Regression requires a target column with exactly 2 distinct values (e.g., 0 and 1).")
    y = np.array([1.0 if v == unique[1] else 0.0 for v in y_raw], dtype=float)
    X = np.column_stack([np.ones(n)] + [x_dict[p][:n] for p in p_names])
    k = X.shape[1]

    def _neg_ll(b: np.ndarray) -> float:
        z = np.clip(X @ b, -30, 30)
        p = 1.0 / (1.0 + np.exp(-z))
        return float(-np.sum(y * np.log(p + 1e-12) + (1.0 - y) * np.log(1.0 - p + 1e-12)))

    opt = optimize.minimize(_neg_ll, np.zeros(k), method="BFGS")
    beta = opt.x
    z = np.clip(X @ beta, -30, 30)
    probs = 1.0 / (1.0 + np.exp(-z))
    W = np.diag(probs * (1.0 - probs))
    cov = np.linalg.pinv(X.T @ W @ X)
    se = np.sqrt(np.maximum(1e-12, np.diag(cov)))
    wald_z = beta / se
    p_vals = 2.0 * stats.norm.sf(np.abs(wald_z))
    acc = float(np.mean((probs >= 0.5) == (y >= 0.5)))

    rows = []
    for label, b, s, zv, pv in zip(["(Intercept)"] + p_names, beta, se, wald_z, p_vals):
        or_val = math.exp(float(np.clip(b, -20, 20)))
        rows.append([label, fmt_num(float(b)), fmt_num(float(s)), fmt_num(or_val), fmt_num(float(zv)), fmt_p(float(pv))])

    tbl = ResultTable(
        title=f"Binary Logistic Regression (Target: {y_name})",
        headers=["Predictor", "Log-Odds (β)", "SE", "Odds Ratio", "Wald z", "p-value"],
        rows=rows,
    )
    return StatResult(
        test_id="logistic_regression",
        test_name="Binary Logistic Regression",
        alpha=alpha,
        metrics={"Accuracy": f"{acc * 100:.1f}%", "Log-Likelihood": fmt_num(-opt.fun), "n": str(n)},
        tables=[tbl],
        suggested_plot="scatter",
        plot_payload={"x_first": x_dict[p_names[0]][:n], "y_bin": y, "probs": probs, "x_name": p_names[0]},
    )


# ---- 6. Categorical Tests -------------------------------------------------


def run_chi2_independence(
    col_a_name: str,
    col_a: list[str],
    col_b_name: str,
    col_b: list[str],
    alpha: float = 0.05,
) -> StatResult:
    pairs_clean = [(a.strip(), b.strip()) for a, b in zip(col_a, col_b) if a.strip() and b.strip()]
    if not pairs_clean:
        raise ValueError("No valid categorical pairs found.")
    rows_labels = sorted(set(a for a, _ in pairs_clean))
    cols_labels = sorted(set(b for _, b in pairs_clean))
    if len(rows_labels) < 2 or len(cols_labels) < 2:
        raise ValueError("Chi-Square test requires at least 2 categories in both columns.")

    mat = np.zeros((len(rows_labels), len(cols_labels)), dtype=int)
    r_map = {v: i for i, v in enumerate(rows_labels)}
    c_map = {v: j for j, v in enumerate(cols_labels)}
    for a, b in pairs_clean:
        mat[r_map[a], c_map[b]] += 1

    chi2, p_val, dof, expected = stats.chi2_contingency(mat)
    n_tot = int(np.sum(mat))
    min_dim = min(mat.shape[0] - 1, mat.shape[1] - 1)
    cramers_v = math.sqrt(float(chi2) / (n_tot * min_dim)) if n_tot > 0 and min_dim > 0 else 0.0

    obs_tbl = ResultTable(
        title=f"Contingency Table ({col_a_name} × {col_b_name})",
        headers=[col_a_name] + cols_labels + ["Total"],
        rows=[[rows_labels[i]] + [str(int(mat[i, j])) for j in range(len(cols_labels))] + [str(int(np.sum(mat[i])))] for i in range(len(rows_labels))],
    )
    stat_rows = [["Chi-Square (χ²)", fmt_num(float(chi2)), str(int(dof)), fmt_p(float(p_val)), fmt_num(cramers_v)]]
    if mat.shape == (2, 2):
        or_val, fish_p = stats.fisher_exact(mat)
        stat_rows.append(["Fisher's Exact (2×2)", f"OR = {fmt_num(float(or_val))}", "—", fmt_p(float(fish_p)), "—"])

    stat_tbl = ResultTable(
        title="Categorical Independence Tests",
        headers=["Test", "Statistic", "df", "p-value", "Cramér's V"],
        rows=stat_rows,
    )
    return StatResult(
        test_id="chi2_independence",
        test_name="Chi-Square Test of Independence",
        alpha=alpha,
        metrics={"χ²": fmt_num(float(chi2)), "df": str(int(dof)), "p": fmt_p(float(p_val)), "Cramér's V": fmt_num(cramers_v), "n": str(n_tot)},
        tables=[stat_tbl, obs_tbl],
        suggested_plot="bar_contingency",
        plot_payload={"row_labels": rows_labels, "col_labels": cols_labels, "matrix": mat, "row_name": col_a_name, "col_name": col_b_name},
        apa_line=f"χ²({int(dof)}, N = {n_tot}) = {fmt_num(float(chi2), 2)}, p = {fmt_p(float(p_val))}, V = {fmt_num(cramers_v, 3)}",
    )


# ---- 7. Power Analysis & PCA ----------------------------------------------


def run_power_analysis(
    test_type: str = "ttest_ind",
    effect_size: float = 0.5,
    alpha: float = 0.05,
    target_power: float = 0.80,
    n_groups: int = 3,
) -> StatResult:
    """Compute required sample size per group and power curve using normal/noncentral-F approximations."""
    es = max(0.05, abs(float(effect_size)))
    z_a = float(stats.norm.ppf(1.0 - alpha / 2.0))
    z_b = float(stats.norm.ppf(target_power))

    if test_type == "pearson":
        r = min(0.95, es)
        n_req = max(4, int(math.ceil(((z_a + z_b) / math.atanh(r)) ** 2 + 3)))
        ns = np.arange(max(4, n_req // 4), max(20, int(n_req * 1.8)), max(1, n_req // 15))
        powers = [float(stats.norm.cdf(math.atanh(r) * math.sqrt(max(1, n - 3)) - z_a)) for n in ns]
        unit_label = "Total n"
    elif test_type == "anova":
        # Cohen's f
        k = max(2, int(n_groups))
        n_req = 2
        for cand in range(2, 2000):
            df1 = k - 1
            df2 = k * (cand - 1)
            nc = k * cand * (es ** 2)
            fcrit = float(stats.f.ppf(1.0 - alpha, df1, df2))
            pw = float(stats.ncf.sf(fcrit, df1, df2, nc))
            if pw >= target_power:
                n_req = cand
                break
        ns = np.arange(max(2, n_req // 3), max(15, int(n_req * 1.8)), max(1, n_req // 15))
        powers = [
            float(stats.ncf.sf(float(stats.f.ppf(1.0 - alpha, k - 1, k * (int(n) - 1))), k - 1, k * (int(n) - 1), k * int(n) * (es ** 2)))
            for n in ns
        ]
        unit_label = f"n per group ({k} groups)"
    else:
        # Independent t-test (Cohen's d)
        n_req = max(2, int(math.ceil(2.0 * ((z_a + z_b) / es) ** 2)))
        ns = np.arange(max(2, n_req // 3), max(15, int(n_req * 1.8)), max(1, n_req // 15))
        powers = [float(stats.norm.cdf(es * math.sqrt(int(n) / 2.0) - z_a)) for n in ns]
        unit_label = "n per group (2 groups)"

    tbl = ResultTable(
        title="Statistical Power & Sample Size",
        headers=["Parameter", "Value"],
        rows=[
            ["Test", test_type],
            ["Effect Size", fmt_num(es)],
            ["Significance α", fmt_num(alpha)],
            ["Target Power (1 − β)", f"{target_power * 100:.0f}%"],
            [f"Required {unit_label}", str(n_req)],
        ],
    )
    return StatResult(
        test_id="power_analysis",
        test_name="Power & Sample Size Analysis",
        alpha=alpha,
        metrics={"Required n": f"{n_req} ({unit_label})", "Target Power": f"{target_power * 100:.0f}%", "Effect Size": fmt_num(es)},
        tables=[tbl],
        suggested_plot="power_curve",
        plot_payload={"ns": ns, "powers": np.array(powers), "n_req": n_req, "target_power": target_power, "unit_label": unit_label},
    )


def run_pca(data: dict[str, np.ndarray], alpha: float = 0.05) -> StatResult:
    """Standardized Principal Component Analysis via SVD."""
    names = list(data.keys())
    k = len(names)
    if k < 2:
        raise ValueError("PCA requires at least 2 numeric columns.")
    n = min(len(v) for v in data.values())
    if n < 3:
        raise ValueError("PCA requires at least 3 complete rows.")
    X = np.column_stack([data[c][:n] for c in names]).astype(float)
    std = np.std(X, axis=0, ddof=1)
    std = np.where(std <= 0, 1.0, std)
    Z = (X - np.mean(X, axis=0)) / std

    U, S, Vt = np.linalg.svd(Z, full_matrices=False)
    eigvals = (S ** 2) / (n - 1)
    total_var = float(np.sum(eigvals))
    explained = eigvals / total_var if total_var > 0 else np.zeros_like(eigvals)
    cum_exp = np.cumsum(explained)
    scores = U * S
    loadings = Vt.T

    var_tbl = ResultTable(
        title="PCA Explained Variance",
        headers=["Component", "Eigenvalue", "Variance %", "Cumulative %"],
        rows=[[f"PC{i + 1}", fmt_num(float(eigvals[i])), f"{explained[i] * 100:.1f}%", f"{cum_exp[i] * 100:.1f}%"] for i in range(len(eigvals))],
    )
    n_show = min(3, loadings.shape[1])
    load_tbl = ResultTable(
        title="PCA Variable Loadings",
        headers=["Variable"] + [f"PC{i + 1}" for i in range(n_show)],
        rows=[[names[r]] + [fmt_num(float(loadings[r, c]), 3) for c in range(n_show)] for r in range(k)],
    )
    return StatResult(
        test_id="pca",
        test_name="Principal Component Analysis (PCA)",
        alpha=alpha,
        metrics={"PC1 Variance": f"{explained[0] * 100:.1f}%", "PC1+PC2": f"{cum_exp[min(1, len(cum_exp)-1)] * 100:.1f}%", "Variables": str(k)},
        tables=[var_tbl, load_tbl],
        suggested_plot="pca_biplot",
        plot_payload={"scores": scores, "loadings": loadings, "explained": explained, "names": names},
    )


# ---- 8. Test Advisor Wizard -----------------------------------------------


def recommend_tests(
    goal: str,
    n_groups: int = 2,
    paired: bool = False,
    normal: bool = True,
    equal_var: bool = True,
) -> list[tuple[str, str, str]]:
    """Return list of (test_id, test_name, short_reason) recommendations."""
    if goal == "relationship":
        out = [
            ("pearson", "Pearson's Correlation (r)", "Linear correlation between two continuous variables"),
            ("linearize", "Data Linearization & Model Comparison", "Transform X/Y to linear form with propagated uncertainties & candidate R² ranking"),
            ("regression_fit", "Curve Fit / Linear Regression", "Fit linear, polynomial, exponential, power, or log curve"),
            ("ib_gradient", "IB Max/Min Gradient Analysis", "Best-fit + worst-fit lines through X/Y error bars"),
        ]
        if not normal:
            out.insert(0, ("spearman", "Spearman's Rank Correlation (ρ)", "Monotonic relationship without normality assumption"))
        return out

    if goal == "categorical":
        return [
            ("chi2_independence", "Chi-Square / Fisher's Exact", "Association between two categorical variables"),
        ]

    if goal == "multivariate":
        return [
            ("corr_matrix", "Correlation Matrix Heatmap", "Pairwise correlations across 3+ numeric variables"),
            ("pca", "Principal Component Analysis (PCA)", "Dimensionality reduction & biplot"),
            ("multiple_regression", "Multiple Linear Regression", "Predict Y from multiple X variables"),
        ]

    # Default: compare groups
    if n_groups == 1:
        return [("ttest_1samp", "One-Sample t-Test", "Compare 1 group mean against a known reference value")]
    if n_groups == 2:
        if paired:
            if normal:
                return [("ttest_paired", "Paired-Samples t-Test", "Matched/repeated measurements across 2 conditions")]
            return [("wilcoxon", "Wilcoxon Signed-Rank", "Non-parametric paired comparison")]
        if not normal:
            return [("mann_whitney", "Mann-Whitney U Test", "Non-parametric comparison of 2 independent groups")]
        if not equal_var:
            return [("ttest_welch", "Welch's Independent t-Test", "Robust 2-group t-test for unequal variances")]
        return [("ttest_ind", "Student's Independent t-Test", "Parametric comparison of 2 independent groups")]

    # 3+ groups
    if paired:
        if normal:
            return [("anova_rm", "Repeated-Measures ANOVA", "Same subjects measured across 3+ conditions")]
        return [("friedman", "Friedman Test", "Non-parametric repeated-measures comparison across 3+ conditions")]
    if not normal:
        return [("kruskal", "Kruskal-Wallis + Dunn's Post-Hoc", "Non-parametric 3+ group comparison")]
    if not equal_var:
        return [("anova_welch", "Welch's ANOVA + Games-Howell", "Robust 3+ group ANOVA for unequal variances")]
    return [
        ("tukey_hsd", "One-Way ANOVA + Tukey's HSD", "Compare 3+ group means + all pairwise comparisons"),
        ("anova_twoway", "Two-Way ANOVA", "Test 2 categorical factors + their interaction"),
    ]
