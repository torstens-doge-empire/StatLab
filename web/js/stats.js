/**
 * StatLab Web — Pure-JS Statistical Engine (zero external dependencies).
 * Implements special probability distributions (Normal, t, F, Chi-Square, Studentized Range q)
 * and all 25 statistical analyses with clean numeric tables, effect sizes, CIs, CLD letters,
 * IB Max/Min Gradients, and assumption checks.
 */

import { formatAxisLabel, numericUncertainty, quantile, tryParseFloat } from "./data.js";
import {
  LINEARIZATION_PRESETS,
  backTransformY,
  formatLinearizedEquations,
  linearizeXYArrays,
  matchPresetId,
  resolvePresetTransforms,
} from "./linearize.js";

// ---- Formatting Helpers ---------------------------------------------------

export function fmtNum(val, digits = 4) {
  if (val === null || val === undefined || !Number.isFinite(Number(val))) return "—";
  const f = Number(val);
  if (Math.abs(f) >= 1e5 || (Math.abs(f) > 0 && Math.abs(f) < 1e-3)) return f.toExponential(3);
  return f.toFixed(digits).replace(/\.?0+$/, "") || "0";
}

export function fmtP(p) {
  if (p === null || p === undefined || !Number.isFinite(p)) return "—";
  if (p < 0.0001) return "< 0.0001";
  return p.toFixed(4);
}

export function fmtPEq(p) {
  const s = fmtP(p);
  return s.startsWith("<") ? `p ${s}` : `p = ${s}`;
}

export function pToStars(p) {
  if (!Number.isFinite(p)) return "";
  if (p < 0.001) return "***";
  if (p < 0.01) return "**";
  if (p < 0.05) return "*";
  return "ns";
}

// ---- Core Array Statistics ------------------------------------------------

export function mean(a) {
  return a.length ? a.reduce((s, v) => s + v, 0) / a.length : 0;
}

export function variance(a, ddof = 1) {
  const n = a.length;
  if (n <= ddof) return 0;
  const m = mean(a);
  return a.reduce((s, v) => s + (v - m) ** 2, 0) / (n - ddof);
}

export function stdev(a, ddof = 1) {
  return Math.sqrt(variance(a, ddof));
}

export function median(a) {
  if (!a.length) return 0;
  return quantile([...a].sort((x, y) => x - y), 0.5);
}

function rankData(arr) {
  const indexed = arr.map((v, i) => ({ v, i })).sort((a, b) => a.v - b.v);
  const ranks = new Array(arr.length);
  let i = 0;
  while (i < indexed.length) {
    let j = i;
    while (j + 1 < indexed.length && indexed[j + 1].v === indexed[i].v) j++;
    const avgRank = (i + j) / 2 + 1;
    for (let k = i; k <= j; k++) ranks[indexed[k].i] = avgRank;
    i = j + 1;
  }
  return ranks;
}

// ---- Special Probability Functions ----------------------------------------

function logGamma(z) {
  const g = 7;
  const p = [
    0.99999999999980993, 676.5203681218851, -1259.1392167224028,
    771.32342877765313, -176.61502916214059, 12.507343278686905,
    -0.13857109526572012, 9.9843695780195716e-6, 1.5056327351493116e-7,
  ];
  if (z < 0.5) return Math.log(Math.PI / Math.sin(Math.PI * z)) - logGamma(1 - z);
  z -= 1;
  let x = p[0];
  for (let i = 1; i < g + 2; i++) x += p[i] / (z + i);
  const t = z + g + 0.5;
  return 0.5 * Math.log(2 * Math.PI) + (z + 0.5) * Math.log(t) - t + Math.log(x);
}

export function erf(x) {
  const sign = x < 0 ? -1 : 1;
  const ax = Math.abs(x);
  const t = 1 / (1 + 0.3275911 * ax);
  const y =
    1 -
    (((((1.061405429 * t - 1.453152027) * t + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t) *
      Math.exp(-ax * ax);
  return sign * y;
}

export function normCdf(x) {
  return 0.5 * (1 + erf(x / Math.SQRT2));
}

export function normSf(x) {
  return 1 - normCdf(x);
}

export function normPpf(p) {
  // Acklam's rational approximation (accurate to ~1e-9)
  const clamped = Math.min(1 - 1e-15, Math.max(1e-15, p));
  const a = [-3.969683028665376e1, 2.209460984245205e2, -2.759285104469687e2, 1.38357751867269e2, -3.066479806614716e1, 2.506628277459239];
  const b = [-5.447609879822406e1, 1.615858368580409e2, -1.556989798598866e2, 6.680131188771972e1, -1.328068155288572e1];
  const c = [-7.784894002430293e-3, -3.223964580411365e-1, -2.400758277161838, -2.549732539343734, 4.374664141464968, 2.938163982698783];
  const d = [7.784695709041462e-3, 3.224671290700398e-1, 2.445134137142996, 3.754408661907416];
  const plow = 0.02425;
  if (clamped < plow) {
    const q = Math.sqrt(-2 * Math.log(clamped));
    return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) /
      ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1);
  }
  if (clamped > 1 - plow) {
    const q = Math.sqrt(-2 * Math.log(1 - clamped));
    return -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) /
      ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1);
  }
  const q = clamped - 0.5;
  const r = q * q;
  return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q /
    (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1);
}

function betacf(a, b, x) {
  const MAXIT = 200;
  const EPS = 3e-12;
  const FPMIN = 1e-30;
  let qab = a + b, qap = a + 1, qam = a - 1;
  let c = 1, d = 1 - (qab * x) / qap;
  if (Math.abs(d) < FPMIN) d = FPMIN;
  d = 1 / d;
  let h = d;
  for (let m = 1; m <= MAXIT; m++) {
    const m2 = 2 * m;
    let aa = (m * (b - m) * x) / ((qam + m2) * (a + m2));
    d = 1 + aa * d; if (Math.abs(d) < FPMIN) d = FPMIN;
    c = 1 + aa / c; if (Math.abs(c) < FPMIN) c = FPMIN;
    d = 1 / d; h *= d * c;
    aa = (-(a + m) * (qab + m) * x) / ((a + m2) * (qap + m2));
    d = 1 + aa * d; if (Math.abs(d) < FPMIN) d = FPMIN;
    c = 1 + aa / c; if (Math.abs(c) < FPMIN) c = FPMIN;
    d = 1 / d;
    const del = d * c;
    h *= del;
    if (Math.abs(del - 1) < EPS) break;
  }
  return h;
}

function regIncompleteBeta(x, a, b) {
  if (x <= 0) return 0;
  if (x >= 1) return 1;
  const bt = Math.exp(logGamma(a + b) - logGamma(a) - logGamma(b) + a * Math.log(x) + b * Math.log(1 - x));
  if (x < (a + 1) / (a + b + 2)) return (bt * betacf(a, b, x)) / a;
  return 1 - (bt * betacf(b, a, 1 - x)) / b;
}

function regGammaQ(a, x) {
  if (x <= 0) return 1;
  if (x < a + 1) {
    let ap = a, sum = 1 / a, del = sum;
    for (let n = 1; n <= 200; n++) {
      ap += 1;
      del *= x / ap;
      sum += del;
      if (Math.abs(del) < Math.abs(sum) * 1e-12) break;
    }
    const p = sum * Math.exp(-x + a * Math.log(x) - logGamma(a));
    return Math.max(0, Math.min(1, 1 - p));
  }
  let b = x + 1 - a, c = 1e30, d = 1 / b, h = d;
  for (let i = 1; i <= 200; i++) {
    const an = -i * (i - a);
    b += 2;
    d = an * d + b; if (Math.abs(d) < 1e-30) d = 1e-30;
    c = b + an / c; if (Math.abs(c) < 1e-30) c = 1e-30;
    d = 1 / d;
    const del = d * c;
    h *= del;
    if (Math.abs(del - 1) < 1e-12) break;
  }
  return Math.max(0, Math.min(1, Math.exp(-x + a * Math.log(x) - logGamma(a)) * h));
}

export function tSfTwoSided(t, df) {
  if (!Number.isFinite(t) || df <= 0) return 1;
  const x = df / (df + t * t);
  return Math.min(1, Math.max(0, regIncompleteBeta(x, df / 2, 0.5)));
}

export function tPpf(p, df) {
  // Bisection on two-sided / one-sided t CDF
  if (df > 200) return normPpf(p);
  const target = p >= 0.5 ? p : 1 - p;
  let lo = 0, hi = 120;
  for (let i = 0; i < 65; i++) {
    const mid = (lo + hi) / 2;
    const cdf = 1 - 0.5 * tSfTwoSided(mid, df);
    if (cdf < target) lo = mid;
    else hi = mid;
  }
  const ans = (lo + hi) / 2;
  return p >= 0.5 ? ans : -ans;
}

export function fSf(fVal, df1, df2) {
  if (!Number.isFinite(fVal) || fVal <= 0 || df1 <= 0 || df2 <= 0) return 1;
  const x = df2 / (df2 + df1 * fVal);
  return Math.min(1, Math.max(0, regIncompleteBeta(x, df2 / 2, df1 / 2)));
}

export function chi2Sf(x, df) {
  if (!Number.isFinite(x) || x <= 0 || df <= 0) return 1;
  return regGammaQ(df / 2, x / 2);
}

// Studentized Range CDF P(Q <= q | k, df) via Simpson numerical integration
function studentizedRangeCdf(q, k, df) {
  if (q <= 0) return 0;
  // Inner range integral P(range of k standard normals <= w)
  const rangeCdf = (w) => {
    if (w <= 0) return 0;
    const zMin = -5.5, zMax = 5.5, steps = 48;
    const h = (zMax - zMin) / steps;
    let sum = 0;
    for (let i = 0; i <= steps; i++) {
      const z = zMin + i * h;
      const coeff = i === 0 || i === steps ? 1 : i % 2 === 1 ? 4 : 2;
      const phi = Math.exp(-0.5 * z * z) / Math.sqrt(2 * Math.PI);
      const diff = Math.max(0, normCdf(z + w) - normCdf(z));
      sum += coeff * k * phi * Math.pow(diff, k - 1);
    }
    return Math.min(1, Math.max(0, (sum * h) / 3));
  };

  if (df > 200) return rangeCdf(q);

  // Integrate over s = sqrt(chi2_df / df)
  const v = df;
  const logConst = (v / 2) * Math.log(v / 2) - logGamma(v / 2) + Math.log(2);
  const sMax = Math.max(3.5, 1 + 6 / Math.sqrt(v));
  const steps = 44;
  const h = sMax / steps;
  let total = 0;
  for (let i = 1; i <= steps; i++) {
    const s = i * h;
    const coeff = i === steps ? 1 : i % 2 === 1 ? 4 : 2;
    const logPdf = logConst + (v - 1) * Math.log(s) - 0.5 * v * s * s;
    const pdf = Math.exp(logPdf);
    if (Number.isFinite(pdf)) total += coeff * pdf * rangeCdf(q * s);
  }
  return Math.min(1, Math.max(0, (total * h) / 3));
}

export function studentizedRangeSf(q, k, df) {
  return Math.max(0, Math.min(1, 1 - studentizedRangeCdf(q, k, df)));
}

export function studentizedRangePpf(p, k, df) {
  let lo = 0.01, hi = 40;
  for (let i = 0; i < 36; i++) {
    const mid = (lo + hi) / 2;
    if (studentizedRangeCdf(mid, k, df) < p) lo = mid;
    else hi = mid;
  }
  return (lo + hi) / 2;
}

// ---- Linear Algebra Helpers (OLS & Jacobi Eigen for PCA) ------------------

function solveLinearSystem(A, b) {
  const n = A.length;
  const M = A.map((row, i) => [...row, b[i]]);
  for (let col = 0; col < n; col++) {
    let pivot = col;
    for (let r = col + 1; r < n; r++) {
      if (Math.abs(M[r][col]) > Math.abs(M[pivot][col])) pivot = r;
    }
    [M[col], M[pivot]] = [M[pivot], M[col]];
    const diag = M[col][col];
    if (Math.abs(diag) < 1e-12) continue;
    for (let j = col; j <= n; j++) M[col][j] /= diag;
    for (let r = 0; r < n; r++) {
      if (r === col) continue;
      const factor = M[r][col];
      for (let j = col; j <= n; j++) M[r][j] -= factor * M[col][j];
    }
  }
  return M.map((row) => row[n]);
}

function invertMatrix(A) {
  const n = A.length;
  const M = A.map((row, i) => [
    ...row,
    ...Array.from({ length: n }, (_, j) => (i === j ? 1 : 0)),
  ]);
  for (let col = 0; col < n; col++) {
    let pivot = col;
    for (let r = col + 1; r < n; r++) {
      if (Math.abs(M[r][col]) > Math.abs(M[pivot][col])) pivot = r;
    }
    [M[col], M[pivot]] = [M[pivot], M[col]];
    const diag = M[col][col];
    if (Math.abs(diag) < 1e-12) continue;
    for (let j = 0; j < 2 * n; j++) M[col][j] /= diag;
    for (let r = 0; r < n; r++) {
      if (r === col) continue;
      const f = M[r][col];
      for (let j = 0; j < 2 * n; j++) M[r][j] -= f * M[col][j];
    }
  }
  return M.map((row) => row.slice(n));
}

function olsFit(X, y) {
  const n = X.length;
  const p = X[0].length;
  const XtX = Array.from({ length: p }, () => new Array(p).fill(0));
  const Xty = new Array(p).fill(0);
  for (let i = 0; i < n; i++) {
    for (let j = 0; j < p; j++) {
      Xty[j] += X[i][j] * y[i];
      for (let k = 0; k < p; k++) XtX[j][k] += X[i][j] * X[i][k];
    }
  }
  // Tiny ridge safeguard for singular matrices
  for (let j = 0; j < p; j++) XtX[j][j] += 1e-12;
  const beta = solveLinearSystem(XtX, Xty);
  const yPred = X.map((row) => row.reduce((s, v, j) => s + v * beta[j], 0));
  const residuals = y.map((yi, i) => yi - yPred[i]);
  const sse = residuals.reduce((s, r) => s + r * r, 0);
  return { beta, yPred, residuals, sse, XtX };
}

function jacobiEigenSymmetric(A) {
  const n = A.length;
  const M = A.map((r) => [...r]);
  const V = Array.from({ length: n }, (_, i) => Array.from({ length: n }, (_, j) => (i === j ? 1 : 0)));
  for (let iter = 0; iter < 100 * n * n; iter++) {
    let p = 0, q = 1, maxVal = 0;
    for (let i = 0; i < n; i++) {
      for (let j = i + 1; j < n; j++) {
        if (Math.abs(M[i][j]) > maxVal) {
          maxVal = Math.abs(M[i][j]);
          p = i;
          q = j;
        }
      }
    }
    if (maxVal < 1e-11) break;
    const diff = M[q][q] - M[p][p];
    const t = Math.abs(M[p][q]) < 1e-18 ? 0 : (() => {
      const phi = diff / (2 * M[p][q]);
      return Math.sign(phi || 1) / (Math.abs(phi) + Math.sqrt(1 + phi * phi));
    })();
    const c = 1 / Math.sqrt(1 + t * t);
    const s = t * c;
    const app = M[p][p], aqq = M[q][q], apq = M[p][q];
    M[p][p] = app - t * apq;
    M[q][q] = aqq + t * apq;
    M[p][q] = M[q][p] = 0;
    for (let k = 0; k < n; k++) {
      if (k !== p && k !== q) {
        const akp = M[k][p], akq = M[k][q];
        M[k][p] = M[p][k] = c * akp - s * akq;
        M[k][q] = M[q][k] = s * akp + c * akq;
      }
      const vkp = V[k][p], vkq = V[k][q];
      V[k][p] = c * vkp - s * vkq;
      V[k][q] = s * vkp + c * vkq;
    }
  }
  const order = Array.from({ length: n }, (_, i) => i).sort((a, b) => M[b][b] - M[a][a]);
  const eigenvalues = order.map((i) => Math.max(0, M[i][i]));
  const eigenvectors = Array.from({ length: n }, (_, r) => order.map((c) => V[r][c]));
  return { eigenvalues, eigenvectors };
}

// ---- Result Table Formatters ----------------------------------------------

export function tableToMarkdown(tbl) {
  const lines = [
    `### ${tbl.title}`,
    `| ${tbl.headers.join(" | ")} |`,
    `| ${tbl.headers.map(() => "---").join(" | ")} |`,
    ...tbl.rows.map((r) => `| ${r.join(" | ")} |`),
  ];
  return lines.join("\n");
}

export function tableToCSV(tbl) {
  const esc = (s) => (/[",\n]/.test(String(s)) ? `"${String(s).replace(/"/g, '""')}"` : String(s));
  return [tbl.headers.map(esc).join(","), ...tbl.rows.map((r) => r.map(esc).join(","))].join("\n");
}

export function tableToLaTeX(tbl) {
  const esc = (s) => String(s).replace(/\\/g, "\\textbackslash{}").replace(/_/g, "\\_").replace(/%/g, "\\%").replace(/&/g, "\\&");
  const cols = "l" + "r".repeat(Math.max(0, tbl.headers.length - 1));
  return [
    "\\begin{table}[htbp]",
    "\\centering",
    `\\caption{${esc(tbl.title)}}`,
    `\\begin{tabular}{${cols}}`,
    "\\hline",
    `${tbl.headers.map(esc).join(" & ")} \\\\`,
    "\\hline",
    ...tbl.rows.map((r) => `${r.map(esc).join(" & ")} \\\\`),
    "\\hline",
    "\\end{tabular}",
    "\\end{table}",
  ].join("\n");
}

export function resultToFormat(res, fmt) {
  if (!res) return "";
  if (fmt === "csv") return res.tables.map((t) => `# ${t.title}\n${tableToCSV(t)}`).join("\n\n");
  if (fmt === "latex") return res.tables.map(tableToLaTeX).join("\n\n");
  const header = `## ${res.testName}\n` + Object.entries(res.metrics || {}).map(([k, v]) => `- **${k}:** ${v}`).join("\n");
  return [header, ...res.tables.map(tableToMarkdown)].join("\n\n");
}

// ---- Holm Adjustment & Compact Letter Display -----------------------------

function holmAdjust(pvals) {
  const m = pvals.length;
  const indexed = pvals.map((p, i) => ({ p, i })).sort((a, b) => a.p - b.p);
  const adj = new Array(m);
  let runMax = 0;
  indexed.forEach((item, rank) => {
    runMax = Math.max(runMax, Math.min(1, item.p * (m - rank)));
    adj[item.i] = runMax;
  });
  return adj;
}

export function computeCLD(groupNames, meansMap, sigPairs, alpha = 0.05) {
  const ordered = [...groupNames].sort((a, b) => (meansMap[b] ?? 0) - (meansMap[a] ?? 0));
  const sigSet = new Set();
  for (const sp of sigPairs) {
    if (sp.pValue < alpha) {
      sigSet.add(`${sp.groupA}|||${sp.groupB}`);
      sigSet.add(`${sp.groupB}|||${sp.groupA}`);
    }
  }
  const isSig = (a, b) => sigSet.has(`${a}|||${b}`);
  const cliques = [];
  for (const g of ordered) {
    let placed = false;
    for (const c of cliques) {
      if ([...c].every((m) => !isSig(g, m))) {
        c.add(g);
        placed = true;
      }
    }
    if (!placed) {
      const nc = new Set([g]);
      for (const prev of ordered) {
        if (prev === g) break;
        if ([...nc].every((m) => !isSig(prev, m))) nc.add(prev);
      }
      cliques.push(nc);
    }
  }
  const maximal = cliques.filter(
    (c, i) => !cliques.some((o, j) => i !== j && c.size < o.size && [...c].every((x) => o.has(x)))
  );
  maximal.sort((a, b) => Math.max(...[...b].map((x) => meansMap[x] ?? 0)) - Math.max(...[...a].map((x) => meansMap[x] ?? 0)));
  const alphaChars = "abcdefghijklmnopqrstuvwxyz";
  const out = Object.fromEntries(groupNames.map((g) => [g, ""]));
  maximal.forEach((c, idx) => {
    const ch = idx < alphaChars.length ? alphaChars[idx] : `g${idx}`;
    for (const m of c) out[m] += ch;
  });
  for (const g of groupNames) if (!out[g]) out[g] = "a";
  return out;
}

// ---- Assumption Checks (Normality via Skew/Kurtosis/QQ-r + Levene) --------

function normalityCheck(arr) {
  const n = arr.length;
  if (n < 3) return { stat: 1, p: 1 };
  const sorted = [...arr].sort((a, b) => a - b);
  if (sorted[n - 1] - sorted[0] <= 0) return { stat: 1, p: 1 };
  // Filliben / Shapiro-Francia W' (squared correlation with normal order stats) + Jarque-Bera blend
  const m = sorted.map((_, i) => normPpf((i + 1 - 0.375) / (n + 0.25)));
  const r = pearsonCore(m, sorted).r;
  const wPrime = Math.min(1, Math.max(0, r * r));
  // Royston approximate transform for W' -> z -> p
  const lnN = Math.log(n);
  const mu = -1.2725 + 1.0521 * (Math.log(lnN) - lnN);
  const sigma = 1.0308 - 0.26758 * (Math.log(lnN) + 2 / lnN);
  const y = Math.log(Math.max(1e-12, 1 - wPrime));
  const z = (y - mu) / Math.max(0.1, sigma);
  const p = Math.min(1, Math.max(0, normSf(z)));
  return { stat: wPrime, p };
}

export function checkGroupAssumptions(groups, alpha = 0.05, paired = false) {
  const notices = [];
  const rows = [];
  let normFailed = false;
  const entries = Object.entries(groups).filter(([, a]) => a.length >= 2);

  if (paired && entries.length >= 2) {
    const n = Math.min(entries[0][1].length, entries[1][1].length);
    const diffs = Array.from({ length: n }, (_, i) => entries[0][1][i] - entries[1][1][i]);
    const nc = normalityCheck(diffs);
    const ok = nc.p >= alpha;
    normFailed = !ok;
    rows.push(["Normality (Differences)", `W' = ${fmtNum(nc.stat)}`, fmtP(nc.p), ok ? "Pass" : "Flag"]);
  } else {
    for (const [name, arr] of entries) {
      if (arr.length >= 3 && Math.max(...arr) - Math.min(...arr) > 0) {
        const nc = normalityCheck(arr);
        const ok = nc.p >= alpha;
        if (!ok) normFailed = true;
        rows.push([`Normality (${name})`, `W' = ${fmtNum(nc.stat)}`, fmtP(nc.p), ok ? "Pass" : "Flag"]);
      }
    }
  }

  let varFailed = false;
  const validArrs = entries.map(([, a]) => a).filter((a) => Math.max(...a) - Math.min(...a) > 0);
  if (!paired && validArrs.length >= 2) {
    // Brown-Forsythe / Levene (median-centered)
    const zGroups = validArrs.map((a) => {
      const med = median(a);
      return a.map((v) => Math.abs(v - med));
    });
    const lev = oneWayAnovaCore(zGroups);
    const ok = lev.p >= alpha;
    varFailed = !ok;
    rows.push(["Levene Equal Variance", `F = ${fmtNum(lev.F)}`, fmtP(lev.p), ok ? "Pass" : "Flag"]);
  }

  if (normFailed) {
    if (paired) {
      notices.push({ passed: false, summary: "Normality flagged (p < α).", recommendedTestId: "wilcoxon", recommendedTestName: "Wilcoxon Signed-Rank" });
    } else if (entries.length === 2) {
      notices.push({ passed: false, summary: "Normality flagged in ≥1 group (p < α).", recommendedTestId: "mann_whitney", recommendedTestName: "Mann-Whitney U" });
    } else {
      notices.push({ passed: false, summary: "Normality flagged in ≥1 group (p < α).", recommendedTestId: "kruskal", recommendedTestName: "Kruskal-Wallis + Dunn's" });
    }
  }
  if (varFailed) {
    if (entries.length === 2) {
      notices.push({ passed: false, summary: "Equal-variance assumption flagged (Levene p < α).", recommendedTestId: "ttest_welch", recommendedTestName: "Welch's t-Test" });
    } else {
      notices.push({ passed: false, summary: "Equal-variance assumption flagged (Levene p < α).", recommendedTestId: "anova_welch", recommendedTestName: "Welch's ANOVA + Games-Howell" });
    }
  }
  if (!notices.length && rows.length) {
    notices.push({ passed: true, summary: "Normality & equal-variance checks passed (p ≥ α)." });
  }
  return { notices, table: { title: "Assumption Checks", headers: ["Check", "Statistic", "p-value", "Status"], rows } };
}

// ---- Core Statistical Primitives ------------------------------------------

export function linRegressCore(x, y) {
  const n = Math.min(x.length, y.length);
  const mx = mean(x.slice(0, n)), my = mean(y.slice(0, n));
  let sxx = 0, syy = 0, sxy = 0;
  for (let i = 0; i < n; i++) {
    const dx = x[i] - mx, dy = y[i] - my;
    sxx += dx * dx;
    syy += dy * dy;
    sxy += dx * dy;
  }
  const slope = sxx > 0 ? sxy / sxx : 0;
  const intercept = my - slope * mx;
  const r = sxx > 0 && syy > 0 ? Math.max(-1, Math.min(1, sxy / Math.sqrt(sxx * syy))) : 0;
  const r2 = r * r;
  const sse = Math.max(0, syy - slope * sxy);
  const df = Math.max(1, n - 2);
  const seSlope = sxx > 0 ? Math.sqrt(sse / df / sxx) : 0;
  const seInt = sxx > 0 ? Math.sqrt((sse / df) * (1 / n + (mx * mx) / sxx)) : 0;
  const tStat = seSlope > 0 ? slope / seSlope : (Math.abs(r) > 0.999999 ? 1e9 : 0);
  const p = n > 2 ? tSfTwoSided(tStat, df) : 1;
  return { slope, intercept, r, r2, p, seSlope, seInt, sxx, sse, n };
}

function pearsonCore(x, y) {
  return linRegressCore(x, y);
}

function oneWayAnovaCore(arrays) {
  const k = arrays.length;
  const all = arrays.flat();
  const N = all.length;
  const gm = mean(all);
  let ssB = 0, ssW = 0;
  for (const a of arrays) {
    const m = mean(a);
    ssB += a.length * (m - gm) ** 2;
    ssW += a.reduce((s, v) => s + (v - m) ** 2, 0);
  }
  const dfB = k - 1;
  const dfW = N - k;
  const msB = dfB > 0 ? ssB / dfB : 0;
  const msW = dfW > 0 ? ssW / dfW : 0;
  const F = msW > 0 ? msB / msW : 0;
  const p = dfB > 0 && dfW > 0 ? fSf(F, dfB, dfW) : 1;
  const ssT = ssB + ssW;
  const eta2 = ssT > 0 ? ssB / ssT : 0;
  const omega2 = ssT + msW > 0 ? Math.max(0, (ssB - dfB * msW) / (ssT + msW)) : 0;
  return { F, p, dfB, dfW, ssB, ssW, ssT, msB, msW, eta2, omega2, N };
}

export function computeIBGradients(x, y, dx = 0, dy = 0) {
  const n = Math.min(x.length, y.length);
  if (n < 2) throw new Error("IB gradient analysis requires at least 2 points.");
  const idx = Array.from({ length: n }, (_, i) => i).sort((a, b) => x[a] - x[b]);
  const xs = idx.map((i) => x[i]);
  const ys = idx.map((i) => y[i]);
  const dxs = idx.map((i) => (Array.isArray(dx) ? Math.abs(dx[i] ?? 0) : Math.abs(dx || 0)));
  const dys = idx.map((i) => (Array.isArray(dy) ? Math.abs(dy[i] ?? 0) : Math.abs(dy || 0)));

  const lin = linRegressCore(xs, ys);
  let x1Max = xs[0] + dxs[0], y1Max = ys[0] - dys[0];
  let x2Max = xs[n - 1] - dxs[n - 1], y2Max = ys[n - 1] + dys[n - 1];
  if (Math.abs(x2Max - x1Max) < 1e-12) { x1Max = xs[0]; x2Max = xs[n - 1]; }
  let mMax = Math.abs(x2Max - x1Max) > 1e-12 ? (y2Max - y1Max) / (x2Max - x1Max) : lin.slope;
  let bMax = y1Max - mMax * x1Max;

  let x1Min = xs[0] - dxs[0], y1Min = ys[0] + dys[0];
  let x2Min = xs[n - 1] + dxs[n - 1], y2Min = ys[n - 1] - dys[n - 1];
  if (Math.abs(x2Min - x1Min) < 1e-12) { x1Min = xs[0]; x2Min = xs[n - 1]; }
  let mMin = Math.abs(x2Min - x1Min) > 1e-12 ? (y2Min - y1Min) / (x2Min - x1Min) : lin.slope;
  let bMin = y1Min - mMin * x1Min;

  if (mMax < mMin) {
    [mMax, mMin] = [mMin, mMax];
    [bMax, bMin] = [bMin, bMax];
  }
  const dm = Math.abs(mMax - mMin) / 2;
  const db = Math.abs(bMax - bMin) / 2;
  const pctDm = Math.abs(lin.slope) > 1e-12 ? (dm / Math.abs(lin.slope)) * 100 : 0;
  return { mBest: lin.slope, bBest: lin.intercept, mMax, bMax, mMin, bMin, dm, db, pctDm, r2: lin.r2 };
}

// ---- Test Catalog & Unified Executor --------------------------------------

export const TEST_CATALOG = [
  { id: "descriptives", name: "Descriptive Statistics", category: "Lab & Descriptives", desc: "Mean, SD, SEM, 95% CI, Median, IQR, Half-Range", defaultPlot: "box" },
  { id: "ib_gradient", name: "IB Max/Min Gradient (Worst-Fit)", category: "Lab & Descriptives", desc: "Best-fit + steepest & shallowest lines through X/Y error bars", defaultPlot: "scatter" },
  { id: "assumptions", name: "Assumption Checks (Normality & Levene)", category: "Lab & Descriptives", desc: "Normality & equal-variance tests + Q-Q plot", defaultPlot: "qq" },
  { id: "tukey_hsd", name: "One-Way ANOVA + Tukey's HSD", category: "Group Comparisons", desc: "3+ group ANOVA with Tukey pairwise CIs & CLD letters", defaultPlot: "box" },
  { id: "anova_welch", name: "Welch's ANOVA + Games-Howell", category: "Group Comparisons", desc: "Unequal-variance ANOVA with Games-Howell post-hoc", defaultPlot: "box" },
  { id: "anova_twoway", name: "Two-Way ANOVA (2 Factors)", category: "Group Comparisons", desc: "Factor A, Factor B, and A×B interaction (Type II SS)", defaultPlot: "box" },
  { id: "anova_rm", name: "Repeated-Measures ANOVA", category: "Group Comparisons", desc: "Same subjects across 3+ conditions + Holm post-hoc", defaultPlot: "box" },
  { id: "ttest_ind", name: "Student's Independent t-Test", category: "Group Comparisons", desc: "Compare 2 independent groups (equal variance)", defaultPlot: "box" },
  { id: "ttest_welch", name: "Welch's Independent t-Test", category: "Group Comparisons", desc: "Compare 2 independent groups (unequal variance)", defaultPlot: "box" },
  { id: "ttest_paired", name: "Paired-Samples t-Test", category: "Group Comparisons", desc: "Compare 2 matched / before-after columns", defaultPlot: "box" },
  { id: "ttest_1samp", name: "One-Sample t-Test", category: "Group Comparisons", desc: "Compare 1 column against reference mean μ₀", defaultPlot: "histogram" },
  { id: "kruskal", name: "Kruskal-Wallis + Dunn's Post-Hoc", category: "Non-Parametric", desc: "Non-parametric 3+ group test + Dunn pairwise post-hoc", defaultPlot: "violin" },
  { id: "mann_whitney", name: "Mann-Whitney U Test", category: "Non-Parametric", desc: "Non-parametric comparison of 2 independent groups", defaultPlot: "violin" },
  { id: "wilcoxon", name: "Wilcoxon Signed-Rank Test", category: "Non-Parametric", desc: "Non-parametric paired comparison", defaultPlot: "violin" },
  { id: "friedman", name: "Friedman Repeated-Measures", category: "Non-Parametric", desc: "Non-parametric test across 3+ repeated conditions", defaultPlot: "violin" },
  { id: "pearson", name: "Pearson's Correlation (r)", category: "Correlation & Regression", desc: "Linear correlation, 95% CI, R², and scatter fit", defaultPlot: "scatter" },
  { id: "spearman", name: "Spearman's Rank Correlation (ρ)", category: "Correlation & Regression", desc: "Monotonic rank correlation", defaultPlot: "scatter" },
  { id: "kendall", name: "Kendall's Tau Correlation (τ)", category: "Correlation & Regression", desc: "Concordant-pair rank correlation", defaultPlot: "scatter" },
  { id: "regression_fit", name: "Curve Fit (Linear / Poly / Exp / Power / Log)", category: "Correlation & Regression", desc: "Fit trendlines with R², RMSE, and residuals", defaultPlot: "scatter" },
  { id: "linearize", name: "Data Linearization & Model Comparison", category: "Correlation & Regression", desc: "Transform X/Y to linear form with propagated uncertainties & candidate R² ranking", defaultPlot: "scatter" },
  { id: "multiple_regression", name: "Multiple Linear Regression", category: "Correlation & Regression", desc: "Predict Y from multiple numeric X columns", defaultPlot: "scatter" },
  { id: "logistic_regression", name: "Binary Logistic Regression", category: "Correlation & Regression", desc: "Predict binary 0/1 outcome with Odds Ratios", defaultPlot: "scatter" },
  { id: "corr_matrix", name: "Correlation Matrix Heatmap", category: "Correlation & Regression", desc: "All pairwise correlations across numeric columns", defaultPlot: "heatmap" },
  { id: "chi2_independence", name: "Chi-Square / Fisher's Exact", category: "Categorical & Design", desc: "Association between 2 categorical columns + Cramér's V", defaultPlot: "bar_contingency" },
  { id: "pca", name: "Principal Component Analysis (PCA)", category: "Categorical & Design", desc: "Variance explained, loadings, and PCA biplot", defaultPlot: "pca_biplot" },
  { id: "power_analysis", name: "Power & Sample Size Calculator", category: "Categorical & Design", desc: "Required n and statistical power curve", defaultPlot: "power_curve" },
];

export function evaluateLinearizationCandidates(xArr, yArr, includeIdentity = true) {
  const candidates = [];
  for (const [pid, label, tx, ty] of LINEARIZATION_PRESETS) {
    if (pid === "none" && !includeIdentity) continue;
    if (pid === "power_log10") continue;
    const lxy = linearizeXYArrays(xArr, yArr, { xTransform: tx, yTransform: ty });
    if (lxy.x.length < 3) continue;
    const xRange = Math.max(...lxy.x) - Math.min(...lxy.x);
    const yRange = Math.max(...lxy.y) - Math.min(...lxy.y);
    if (xRange <= 1e-15 || yRange <= 1e-15) continue;
    const lin = linRegressCore(lxy.x, lxy.y);
    if (!Number.isFinite(lin.r)) continue;
    const yHatLin = lxy.x.map((v) => lin.slope * v + lin.intercept);
    const rmseLin = Math.sqrt(lxy.y.reduce((s, v, i) => s + (v - yHatLin[i]) ** 2, 0) / lxy.y.length);
    let r2Orig = null;
    const yHatOrig = backTransformY(yHatLin, ty);
    if (yHatOrig) {
      const my = mean(lxy.yRaw);
      const ssTot = lxy.yRaw.reduce((s, v) => s + (v - my) ** 2, 0);
      const ssRes = lxy.yRaw.reduce((s, v, i) => s + (v - yHatOrig[i]) ** 2, 0);
      r2Orig = ssTot > 0 ? 1 - ssRes / ssTot : 1;
    }
    const [linEq, origEq] = formatLinearizedEquations(lin.slope, lin.intercept, tx, ty);
    candidates.push({
      presetId: pid,
      label,
      xTransform: tx,
      yTransform: ty,
      nValid: lxy.x.length,
      r: lin.r,
      r2Linear: lin.r2,
      r2Original: r2Orig,
      slope: lin.slope,
      intercept: lin.intercept,
      pValue: lin.p,
      rmseLinear: rmseLin,
      linearEq: linEq,
      originalEq: origEq,
    });
  }
  candidates.sort((a, b) => {
    const diff = Number(b.r2Linear.toFixed(6)) - Number(a.r2Linear.toFixed(6));
    if (diff !== 0) return diff;
    const oA = a.r2Original ?? -1e9, oB = b.r2Original ?? -1e9;
    if (oB !== oA) return oB - oA;
    return (b.presetId === "none" ? 1 : 0) - (a.presetId === "none" ? 1 : 0);
  });
  return candidates;
}

export function detectBestLinearization(xArr, yArr) {
  const cands = evaluateLinearizationCandidates(xArr, yArr, true);
  return cands.length ? cands[0] : null;
}

export function executeTest(dataset, testId, opts = {}) {
  const {
    xCol = null,
    yCol = null,
    groupCol = null,
    factorBCol = null,
    xErrCol = null,
    yErrCol = null,
    alpha = 0.05,
    fitType = "linear",
    popmean = 0,
    excludeOutliers = false,
    powerParams = {},
    linearizePreset = null,
    xTransform = "none",
    yTransform = "none",
    xPower = 2.0,
    yPower = 2.0,
    uncProp = "calculus",
  } = opts;

  const numCols = dataset.numericColumns();
  const catCols = dataset.categoricalColumns();
  const names = dataset.colNames();
  const roleX = dataset.columnsWithRole("x");
  const roleY = dataset.columnsWithRole("y");
  const trialCols = dataset.columnsWithRole("trial").filter((c) => names.includes(c));
  const xName = xCol && names.includes(xCol) ? xCol : roleX[0] || numCols[0] || null;
  const yName = yCol && names.includes(yCol) ? yCol : roleY[0] || numCols[1] || xName;

  const getXYWithTrials = (wantErr = false) => {
    const useTrials = Boolean(xName) && trialCols.length >= 2 && !roleY.length && (!yCol || trialCols.includes(yCol));
    if (useTrials) {
      const xi = dataset.colIndex(xName);
      const tIdxs = trialCols.map((c) => dataset.colIndex(c));
      const xv = [], yv = [], dyT = [];
      for (const row of dataset.rows) {
        const xVal = tryParseFloat(row[xi]);
        if (xVal === null) continue;
        const clean = tIdxs.map((ti) => tryParseFloat(row[ti])).filter((v) => v !== null);
        if (!clean.length) continue;
        xv.push(xVal);
        yv.push(mean(clean));
        dyT.push(clean.length > 1 ? stdev(clean) : 0);
      }
      const xm = dataset.getMeta(xName);
      const ym = { name: `Mean (${trialCols.length} Trials)`, unit: dataset.getMeta(trialCols[0])?.unit || "", uncertainty: "", uncertainty_mode: "none" };
      let dxA = null;
      if (wantErr) {
        if (xErrCol && names.includes(xErrCol)) {
          dxA = dataset.pairedNumericColumns([xName, xErrCol])[xErrCol]?.map(Math.abs) || null;
        } else {
          dxA = metaErrorArray(xv, xName, null, {});
        }
      }
      return { xn: xName, yn: ym.name, xv, yv, dx: dxA, dy: wantErr ? dyT : null, xm, ym };
    }
    if (!xName || !yName) throw new Error("Select numeric X and Y columns.");
    const cols = [xName, yName];
    if (wantErr) {
      if (xErrCol && names.includes(xErrCol)) cols.push(xErrCol);
      if (yErrCol && names.includes(yErrCol)) cols.push(yErrCol);
    }
    const paired = dataset.pairedNumericColumns([...new Set(cols)], { excludeOutliers });
    const xv = paired[xName], yv = paired[yName];
    const dxA = wantErr ? metaErrorArray(xv, xName, xErrCol, paired) : null;
    const dyA = wantErr ? metaErrorArray(yv, yName, yErrCol, paired) : null;
    return { xn: xName, yn: yName, xv, yv, dx: dxA, dy: dyA, xm: dataset.getMeta(xName), ym: dataset.getMeta(yName) };
  };

  const getGroups = () => {
    if (groupCol && names.includes(groupCol) && yName) {
      return dataset.extractGroups({ xCol: xName, groupCol, valueCol: yName, excludeOutliers });
    }
    return dataset.extractGroups({ xCol: xName, excludeOutliers });
  };

  if (testId === "descriptives") {
    const groups = getGroups();
    const rows = Object.entries(groups).map(([g, a]) => {
      const n = a.length, m = mean(a), s = stdev(a), sem = n > 1 ? s / Math.sqrt(n) : 0;
      const tC = n > 1 ? tPpf(1 - alpha / 2, n - 1) : 0;
      const sorted = [...a].sort((u, v) => u - v);
      const q1 = quantile(sorted, 0.25), q3 = quantile(sorted, 0.75);
      const hr = n > 1 ? (sorted[n - 1] - sorted[0]) / 2 : 0;
      return [g, String(n), fmtNum(m), fmtNum(s), fmtNum(sem), `[${fmtNum(m - tC * sem)}, ${fmtNum(m + tC * sem)}]`, fmtNum(median(a)), fmtNum(q3 - q1), fmtNum(sorted[0]), fmtNum(sorted[n - 1]), fmtNum(hr)];
    });
    return {
      testId, testName: "Descriptive Statistics", alpha,
      metrics: { Groups: String(rows.length), "Total n": String(Object.values(groups).reduce((s, a) => s + a.length, 0)) },
      tables: [{ title: "Descriptive Statistics", headers: ["Group", "n", "Mean", "SD", "SEM", `${Math.round((1 - alpha) * 100)}% CI`, "Median", "IQR", "Min", "Max", "Half-Range"], rows }],
      assumptions: [], sigPairs: [], cldLetters: {}, suggestedPlot: rows.length > 1 ? "box" : "histogram", plotPayload: {},
    };
  }

  if (testId === "assumptions") {
    const { notices, table } = checkGroupAssumptions(getGroups(), alpha);
    return { testId, testName: "Assumption Checks", alpha, metrics: { Checks: String(table.rows.length) }, tables: [table], assumptions: notices, sigPairs: [], cldLetters: {}, suggestedPlot: "qq", plotPayload: {} };
  }

  if (testId === "ttest_1samp") {
    const target = yName || xName;
    if (!target) throw new Error("Select a numeric column for One-Sample t-Test.");
    const a = dataset.numericValues(target, { excludeOutliers });
    if (a.length < 2) throw new Error("Requires at least 2 observations.");
    const n = a.length, m = mean(a), s = stdev(a), se = s / Math.sqrt(n);
    const t = se > 0 ? (m - popmean) / se : 0;
    const p = tSfTwoSided(t, n - 1);
    const d = s > 0 ? (m - popmean) / s : 0;
    const tC = tPpf(1 - alpha / 2, n - 1);
    const { notices, table: atbl } = checkGroupAssumptions({ [target]: a }, alpha);
    return {
      testId, testName: "One-Sample t-Test", alpha,
      metrics: { t: fmtNum(t), df: String(n - 1), p: fmtP(p), "Cohen's d": fmtNum(d) },
      tables: [{ title: "One-Sample t-Test", headers: ["Variable", "n", "Mean", "μ₀", "t", "df", "p-value", "Cohen's d", "95% CI"], rows: [[target, String(n), fmtNum(m), fmtNum(popmean), fmtNum(t), String(n - 1), fmtP(p), fmtNum(d), `[${fmtNum(m - tC * se)}, ${fmtNum(m + tC * se)}]`]] }, atbl],
      assumptions: notices, sigPairs: [], cldLetters: {}, suggestedPlot: "histogram", plotPayload: {},
    };
  }

  if (testId === "ttest_ind" || testId === "ttest_welch" || testId === "mann_whitney") {
    const groups = getGroups();
    const gNames = Object.keys(groups);
    if (gNames.length < 2) throw new Error("Requires at least 2 groups.");
    const [gA, gB] = gNames;
    const a = groups[gA], b = groups[gB];
    if (a.length < 2 || b.length < 2) throw new Error("Each group needs at least 2 observations.");
    if (testId === "mann_whitney") {
      const comb = [...a, ...b];
      const ranks = rankData(comb);
      const r1 = ranks.slice(0, a.length).reduce((s, v) => s + v, 0);
      const u1 = r1 - (a.length * (a.length + 1)) / 2;
      const u2 = a.length * b.length - u1;
      const U = Math.min(u1, u2);
      const mu = (a.length * b.length) / 2;
      const sigma = Math.sqrt((a.length * b.length * (a.length + b.length + 1)) / 12);
      const z = sigma > 0 ? (Math.abs(u1 - mu) - 0.5) / sigma : 0;
      const p = 2 * normSf(Math.max(0, z));
      const rRb = 1 - (2 * U) / (a.length * b.length);
      const sp = { groupA: gA, groupB: gB, pValue: p, diff: median(a) - median(b), significant: p < alpha };
      return {
        testId, testName: "Mann-Whitney U Test", alpha,
        metrics: { U: fmtNum(U, 1), p: fmtP(p), "Rank-Biserial r": fmtNum(rRb) },
        tables: [{ title: "Mann-Whitney U Test", headers: ["Comparison", "U", "z", "p-value", "Rank-Biserial r", `Median (${gA})`, `Median (${gB})`], rows: [[`${gA} vs ${gB}`, fmtNum(U, 1), fmtNum(z), fmtP(p), fmtNum(rRb), fmtNum(median(a)), fmtNum(median(b))]] }],
        assumptions: [], sigPairs: [sp], cldLetters: computeCLD([gA, gB], { [gA]: median(a), [gB]: median(b) }, [sp], alpha), suggestedPlot: "violin", plotPayload: {},
      };
    }
    const equalVar = testId === "ttest_ind";
    const n1 = a.length, n2 = b.length, m1 = mean(a), m2 = mean(b), v1 = variance(a), v2 = variance(b), diff = m1 - m2;
    let df, se, spPool;
    if (equalVar) {
      df = n1 + n2 - 2;
      spPool = Math.sqrt(((n1 - 1) * v1 + (n2 - 1) * v2) / df);
      se = spPool * Math.sqrt(1 / n1 + 1 / n2);
    } else {
      se = Math.sqrt(v1 / n1 + v2 / n2);
      const num = (v1 / n1 + v2 / n2) ** 2;
      const den = ((v1 / n1) ** 2) / (n1 - 1) + ((v2 / n2) ** 2) / (n2 - 1);
      df = den > 0 ? num / den : n1 + n2 - 2;
      spPool = Math.sqrt((v1 + v2) / 2);
    }
    const t = se > 0 ? diff / se : 0;
    const p = tSfTwoSided(t, df);
    const d = spPool > 0 ? diff / spPool : 0;
    const tC = tPpf(1 - alpha / 2, df);
    const sp = { groupA: gA, groupB: gB, pValue: p, diff, ciLow: diff - tC * se, ciHigh: diff + tC * se, significant: p < alpha };
    const { notices, table: atbl } = checkGroupAssumptions({ [gA]: a, [gB]: b }, alpha);
    const title = equalVar ? "Student's Independent t-Test" : "Welch's Independent t-Test";
    return {
      testId, testName: title, alpha,
      metrics: { t: fmtNum(t), df: fmtNum(df, 2), p: fmtP(p), "Cohen's d": fmtNum(d) },
      tables: [{ title, headers: ["Comparison", "Mean Diff", "SE", "t", "df", "p-value", "Cohen's d", "95% CI"], rows: [[`${gA} − ${gB}`, fmtNum(diff), fmtNum(se), fmtNum(t), fmtNum(df, 2), fmtP(p), fmtNum(d), `[${fmtNum(sp.ciLow)}, ${fmtNum(sp.ciHigh)}]`]] }, atbl],
      assumptions: notices, sigPairs: [sp], cldLetters: computeCLD([gA, gB], { [gA]: m1, [gB]: m2 }, [sp], alpha), suggestedPlot: "box", plotPayload: {},
    };
  }

  if (testId === "ttest_paired" || testId === "wilcoxon") {
    const cA = xName, cB = yName && yName !== xName ? yName : numCols[1];
    if (!cA || !cB) throw new Error("Paired test requires 2 distinct numeric columns.");
    const paired = dataset.pairedNumericColumns([cA, cB], { excludeOutliers });
    const a = paired[cA], b = paired[cB], n = a.length;
    if (n < 2) throw new Error("Requires at least 2 complete pairs.");
    const diffs = a.map((v, i) => v - b[i]);
    if (testId === "wilcoxon") {
      const nz = diffs.filter((d) => Math.abs(d) > 1e-12);
      const ranks = rankData(nz.map(Math.abs));
      let wPos = 0, wNeg = 0;
      nz.forEach((d, i) => { if (d > 0) wPos += ranks[i]; else wNeg += ranks[i]; });
      const W = Math.min(wPos, wNeg);
      const m = nz.length;
      const mu = (m * (m + 1)) / 4;
      const sigma = Math.sqrt((m * (m + 1) * (2 * m + 1)) / 24);
      const z = sigma > 0 ? Math.max(0, Math.abs(W - mu) - 0.5) / sigma : 0;
      const p = m > 0 ? 2 * normSf(z) : 1;
      const sp = { groupA: cA, groupB: cB, pValue: p, diff: median(diffs), significant: p < alpha };
      return {
        testId, testName: "Wilcoxon Signed-Rank Test", alpha,
        metrics: { W: fmtNum(W, 1), p: fmtP(p), n: String(n) },
        tables: [{ title: "Wilcoxon Signed-Rank Test", headers: ["Pair", "n", "W", "z", "p-value", `Median (${cA})`, `Median (${cB})`], rows: [[`${cA} vs ${cB}`, String(n), fmtNum(W, 1), fmtNum(z), fmtP(p), fmtNum(median(a)), fmtNum(median(b))]] }],
        assumptions: [], sigPairs: [sp], cldLetters: {}, suggestedPlot: "violin", plotPayload: {},
      };
    }
    const md = mean(diffs), sd = stdev(diffs), se = sd / Math.sqrt(n);
    const t = se > 0 ? md / se : 0, p = tSfTwoSided(t, n - 1), dz = sd > 0 ? md / sd : 0;
    const tC = tPpf(1 - alpha / 2, n - 1);
    const sp = { groupA: cA, groupB: cB, pValue: p, diff: md, ciLow: md - tC * se, ciHigh: md + tC * se, significant: p < alpha };
    const { notices, table: atbl } = checkGroupAssumptions({ [cA]: a, [cB]: b }, alpha, true);
    return {
      testId, testName: "Paired-Samples t-Test", alpha,
      metrics: { t: fmtNum(t), df: String(n - 1), p: fmtP(p), "Cohen's dz": fmtNum(dz) },
      tables: [{ title: "Paired-Samples t-Test", headers: ["Pair", "n", "Mean Diff", "SD Diff", "t", "df", "p-value", "Cohen's dz", "95% CI"], rows: [[`${cA} − ${cB}`, String(n), fmtNum(md), fmtNum(sd), fmtNum(t), String(n - 1), fmtP(p), fmtNum(dz), `[${fmtNum(sp.ciLow)}, ${fmtNum(sp.ciHigh)}]`]] }, atbl],
      assumptions: notices, sigPairs: [sp], cldLetters: {}, suggestedPlot: "box", plotPayload: {},
    };
  }

  if (testId === "tukey_hsd" || testId === "anova_welch") {
    const groups = Object.fromEntries(Object.entries(getGroups()).filter(([, a]) => a.length >= 2));
    const gNames = Object.keys(groups);
    if (gNames.length < 2) throw new Error("ANOVA requires at least 2 groups with ≥ 2 values each.");
    const arrays = gNames.map((g) => groups[g]);
    const k = arrays.length;
    const meansMap = Object.fromEntries(gNames.map((g, i) => [g, mean(arrays[i])]));

    if (testId === "anova_welch") {
      const ns = arrays.map((a) => a.length);
      const ms = arrays.map(mean);
      const vs = arrays.map((a) => Math.max(1e-12, variance(a)));
      const ws = ns.map((n, i) => n / vs[i]);
      const wSum = ws.reduce((s, v) => s + v, 0);
      const yBar = ws.reduce((s, w, i) => s + w * ms[i], 0) / wSum;
      const fNum = ws.reduce((s, w, i) => s + w * (ms[i] - yBar) ** 2, 0) / (k - 1);
      const lam = ws.reduce((s, w, i) => s + ((1 - w / wSum) ** 2) / (ns[i] - 1), 0);
      const fDen = 1 + ((2 * (k - 2)) / (k * k - 1)) * lam;
      const F = fNum / fDen;
      const df1 = k - 1, df2 = lam > 0 ? (k * k - 1) / (3 * lam) : ns.reduce((a, b) => a + b, 0) - k;
      const p = fSf(F, df1, df2);
      const pairs = [], phRows = [];
      for (let i = 0; i < k; i++) {
        for (let j = i + 1; j < k; j++) {
          const diff = ms[i] - ms[j];
          const se = Math.sqrt(vs[i] / ns[i] + vs[j] / ns[j]);
          const df = ((vs[i] / ns[i] + vs[j] / ns[j]) ** 2) / (((vs[i] / ns[i]) ** 2) / (ns[i] - 1) + ((vs[j] / ns[j]) ** 2) / (ns[j] - 1));
          const q = se > 0 ? Math.abs(diff) / (se / Math.SQRT2) : 0;
          const pAdj = studentizedRangeSf(q, k, df);
          const qCrit = studentizedRangePpf(1 - alpha, k, df);
          const margin = (qCrit * se) / Math.SQRT2;
          pairs.push({ groupA: gNames[i], groupB: gNames[j], pValue: pAdj, diff, ciLow: diff - margin, ciHigh: diff + margin, significant: pAdj < alpha });
          phRows.push([`${gNames[i]} − ${gNames[j]}`, fmtNum(diff), fmtNum(df, 1), `[${fmtNum(diff - margin)}, ${fmtNum(diff + margin)}]`, fmtP(pAdj), pToStars(pAdj)]);
        }
      }
      return {
        testId, testName: "Welch's ANOVA + Games-Howell", alpha,
        metrics: { "F (Welch)": fmtNum(F), df: `(${df1}, ${fmtNum(df2, 1)})`, p: fmtP(p) },
        tables: [
          { title: "Welch's One-Way ANOVA", headers: ["F (Welch)", "df1", "df2", "p-value"], rows: [[fmtNum(F), String(df1), fmtNum(df2, 2), fmtP(p)]] },
          { title: "Games-Howell Post-Hoc Comparisons", headers: ["Comparison", "Mean Diff", "df", "95% CI", "adj. p", "Sig."], rows: phRows },
        ],
        assumptions: [], sigPairs: pairs, cldLetters: computeCLD(gNames, meansMap, pairs, alpha), suggestedPlot: "box", plotPayload: {},
      };
    }

    const an = oneWayAnovaCore(arrays);
    const qCrit = studentizedRangePpf(1 - alpha, k, an.dfW);
    const pairs = [], phRows = [];
    for (let i = 0; i < k; i++) {
      for (let j = i + 1; j < k; j++) {
        const diff = mean(arrays[i]) - mean(arrays[j]);
        const se = Math.sqrt(0.5 * an.msW * (1 / arrays[i].length + 1 / arrays[j].length));
        const q = se > 0 ? Math.abs(diff) / se : 0;
        const pAdj = studentizedRangeSf(q, k, an.dfW);
        const margin = qCrit * se;
        pairs.push({ groupA: gNames[i], groupB: gNames[j], pValue: pAdj, diff, ciLow: diff - margin, ciHigh: diff + margin, significant: pAdj < alpha });
        phRows.push([`${gNames[i]} − ${gNames[j]}`, fmtNum(diff), `[${fmtNum(diff - margin)}, ${fmtNum(diff + margin)}]`, fmtP(pAdj), pToStars(pAdj)]);
      }
    }
    const { notices, table: atbl } = checkGroupAssumptions(groups, alpha);
    return {
      testId, testName: "One-Way ANOVA + Tukey's HSD", alpha,
      metrics: { F: fmtNum(an.F), df: `(${an.dfB}, ${an.dfW})`, p: fmtP(an.p), "η²": fmtNum(an.eta2), "ω²": fmtNum(an.omega2) },
      tables: [
        {
          title: "One-Way ANOVA Summary",
          headers: ["Source", "SS", "df", "MS", "F", "p-value", "η²", "ω²"],
          rows: [
            ["Between Groups", fmtNum(an.ssB), String(an.dfB), fmtNum(an.msB), fmtNum(an.F), fmtP(an.p), fmtNum(an.eta2), fmtNum(an.omega2)],
            ["Within Groups", fmtNum(an.ssW), String(an.dfW), fmtNum(an.msW), "—", "—", "—", "—"],
            ["Total", fmtNum(an.ssT), String(an.N - 1), "—", "—", "—", "—", "—"],
          ],
        },
        { title: "Tukey's HSD Post-Hoc Pairwise Comparisons", headers: ["Comparison", "Mean Diff", `${Math.round((1 - alpha) * 100)}% CI`, "adj. p", "Sig."], rows: phRows },
        atbl,
      ],
      assumptions: notices, sigPairs: pairs, cldLetters: computeCLD(gNames, meansMap, pairs, alpha), suggestedPlot: "box", plotPayload: {},
    };
  }

  if (testId === "anova_twoway") {
    const faCol = groupCol && names.includes(groupCol) ? groupCol : catCols[0];
    const fbCol = factorBCol && names.includes(factorBCol) ? factorBCol : catCols[1];
    const valCol = yName || numCols[0];
    if (!faCol || !fbCol || !valCol) throw new Error("Two-Way ANOVA needs 2 categorical factor columns and 1 numeric value column.");
    const ia = dataset.colIndex(faCol), ib = dataset.colIndex(fbCol), iy = dataset.colIndex(valCol);
    const fa = [], fb = [], yv = [];
    for (const row of dataset.rows) {
      const a = (row[ia] || "").trim(), b = (row[ib] || "").trim(), v = tryParseFloat(row[iy]);
      if (a && b && v !== null) { fa.push(a); fb.push(b); yv.push(v); }
    }
    const levA = [...new Set(fa)].sort(), levB = [...new Set(fb)].sort();
    if (levA.length < 2 || levB.length < 2) throw new Error("Both Factor A and Factor B need ≥ 2 levels.");
    const dummy = (vals, levs) => vals.map((v) => levs.slice(0, -1).map((lv) => (v === lv ? 1 : v === levs[levs.length - 1] ? -1 : 0)));
    const xa = dummy(fa, levA), xb = dummy(fb, levB);
    const xab = xa.map((ra, i) => ra.flatMap((va) => xb[i].map((vb) => va * vb)));
    const sseFull = olsFit(xa.map((r, i) => [1, ...r, ...xb[i], ...xab[i]]), yv).sse;
    const sseNoAB = olsFit(xa.map((r, i) => [1, ...r, ...xb[i]]), yv).sse;
    const sseOnlyB = olsFit(xb.map((r) => [1, ...r]), yv).sse;
    const sseOnlyA = olsFit(xa.map((r) => [1, ...r]), yv).sse;
    const ssAB = Math.max(0, sseNoAB - sseFull), ssA = Math.max(0, sseOnlyB - sseNoAB), ssB = Math.max(0, sseOnlyA - sseNoAB);
    const dfA = levA.length - 1, dfB = levB.length - 1, dfAB = dfA * dfB, dfE = yv.length - (1 + dfA + dfB + dfAB);
    if (dfE <= 0) throw new Error("Not enough replicates per cell for Two-Way ANOVA.");
    const msE = sseFull / dfE;
    const mkRow = (lbl, ss, df) => {
      const ms = ss / df, F = msE > 0 ? ms / msE : 0, p = fSf(F, df, dfE), pe2 = ss + sseFull > 0 ? ss / (ss + sseFull) : 0;
      return [lbl, fmtNum(ss), String(df), fmtNum(ms), fmtNum(F), fmtP(p), fmtNum(pe2)];
    };
    const rA = mkRow(faCol, ssA, dfA), rB = mkRow(fbCol, ssB, dfB), rAB = mkRow(`${faCol} × ${fbCol}`, ssAB, dfAB);
    const cellGroups = {}, cellRows = [];
    for (const la of levA) {
      for (const lb of levB) {
        const vals = yv.filter((_, i) => fa[i] === la && fb[i] === lb);
        if (vals.length) {
          cellGroups[`${la} / ${lb}`] = vals;
          cellRows.push([la, lb, String(vals.length), fmtNum(mean(vals)), fmtNum(stdev(vals))]);
        }
      }
    }
    return {
      testId, testName: "Two-Way ANOVA", alpha,
      metrics: { [`F(${faCol})`]: `${rA[4]} (p=${rA[5]})`, [`F(${fbCol})`]: `${rB[4]} (p=${rB[5]})`, "F(Interaction)": `${rAB[4]} (p=${rAB[5]})` },
      tables: [
        { title: "Two-Way ANOVA (Type II SS)", headers: ["Source", "SS", "df", "MS", "F", "p-value", "Partial η²"], rows: [rA, rB, rAB, ["Residual", fmtNum(sseFull), String(dfE), fmtNum(msE), "—", "—", "—"]] },
        { title: "Cell Means", headers: [faCol, fbCol, "n", "Mean", "SD"], rows: cellRows },
      ],
      assumptions: [], sigPairs: [], cldLetters: {}, suggestedPlot: "box", plotPayload: { cellGroups },
    };
  }

  if (testId === "anova_rm") {
    const groups = getGroups();
    const gNames = Object.keys(groups);
    const k = gNames.length;
    if (k < 2) throw new Error("Repeated-Measures ANOVA requires ≥ 2 condition columns.");
    const n = Math.min(...gNames.map((g) => groups[g].length));
    if (n < 2) throw new Error("Requires ≥ 2 complete subject rows.");
    const mat = Array.from({ length: n }, (_, r) => gNames.map((g) => groups[g][r]));
    const gm = mean(mat.flat());
    const cMeans = gNames.map((_, c) => mean(mat.map((r) => r[c])));
    const sMeans = mat.map((r) => mean(r));
    const ssC = n * cMeans.reduce((s, m) => s + (m - gm) ** 2, 0);
    const ssS = k * sMeans.reduce((s, m) => s + (m - gm) ** 2, 0);
    const ssT = mat.flat().reduce((s, v) => s + (v - gm) ** 2, 0);
    const ssE = Math.max(0, ssT - ssC - ssS);
    const dfC = k - 1, dfS = n - 1, dfE = dfC * dfS;
    const msC = ssC / dfC, msE = ssE / dfE, F = msE > 0 ? msC / msE : 0, p = fSf(F, dfC, dfE);
    const pe2 = ssC + ssE > 0 ? ssC / (ssC + ssE) : 0;
    const rawP = [];
    for (let i = 0; i < k; i++) {
      for (let j = i + 1; j < k; j++) {
        const diffs = mat.map((r) => r[i] - r[j]);
        const md = mean(diffs), se = stdev(diffs) / Math.sqrt(n), t = se > 0 ? md / se : 0;
        rawP.push({ ga: gNames[i], gb: gNames[j], diff: md, t, pRaw: tSfTwoSided(t, n - 1) });
      }
    }
    const adj = holmAdjust(rawP.map((x) => x.pRaw));
    const pairs = rawP.map((x, idx) => ({ groupA: x.ga, groupB: x.gb, pValue: adj[idx], diff: x.diff, significant: adj[idx] < alpha }));
    const meansMap = Object.fromEntries(gNames.map((g, i) => [g, cMeans[i]]));
    return {
      testId, testName: "Repeated-Measures ANOVA", alpha,
      metrics: { F: fmtNum(F), df: `(${dfC}, ${dfE})`, p: fmtP(p), "Partial η²": fmtNum(pe2) },
      tables: [
        { title: "One-Way Repeated-Measures ANOVA", headers: ["Source", "SS", "df", "MS", "F", "p-value", "Partial η²"], rows: [["Condition", fmtNum(ssC), String(dfC), fmtNum(msC), fmtNum(F), fmtP(p), fmtNum(pe2)], ["Subjects", fmtNum(ssS), String(dfS), fmtNum(ssS / dfS), "—", "—", "—"], ["Error", fmtNum(ssE), String(dfE), fmtNum(msE), "—", "—", "—"]] },
        { title: "Paired Post-Hoc (Holm Adjusted)", headers: ["Comparison", "Mean Diff", "t", "raw p", "adj. p", "Sig."], rows: rawP.map((x, i) => [`${x.ga} − ${x.gb}`, fmtNum(x.diff), fmtNum(x.t), fmtP(x.pRaw), fmtP(adj[i]), pToStars(adj[i])]) },
      ],
      assumptions: [], sigPairs: pairs, cldLetters: computeCLD(gNames, meansMap, pairs, alpha), suggestedPlot: "box", plotPayload: {},
    };
  }

  if (testId === "kruskal") {
    const groups = Object.fromEntries(Object.entries(getGroups()).filter(([, a]) => a.length >= 2));
    const gNames = Object.keys(groups);
    if (gNames.length < 2) throw new Error("Kruskal-Wallis requires ≥ 2 groups.");
    const arrays = gNames.map((g) => groups[g]);
    const all = arrays.flat();
    const N = all.length, k = arrays.length;
    const ranks = rankData(all);
    const counts = {};
    all.forEach((v) => { counts[v] = (counts[v] || 0) + 1; });
    const tieSum = Object.values(counts).reduce((s, c) => s + (c ** 3 - c), 0);
    const tieFactor = N > 1 ? 1 - tieSum / (N ** 3 - N) : 1;
    let pos = 0, sumR2n = 0;
    const meanRanks = [];
    for (const a of arrays) {
      const slice = ranks.slice(pos, pos + a.length);
      pos += a.length;
      const sr = slice.reduce((s, v) => s + v, 0);
      sumR2n += (sr * sr) / a.length;
      meanRanks.push(sr / a.length);
    }
    const H = ((12 / (N * (N + 1))) * sumR2n - 3 * (N + 1)) / Math.max(1e-12, tieFactor);
    const p = chi2Sf(H, k - 1);
    const eps2 = N > k ? Math.max(0, (H - k + 1) / (N - k)) : 0;
    const varRank = (N * (N + 1)) / 12 - tieSum / (12 * Math.max(1, N - 1));
    const rawDunn = [];
    for (let i = 0; i < k; i++) {
      for (let j = i + 1; j < k; j++) {
        const se = Math.sqrt(varRank * (1 / arrays[i].length + 1 / arrays[j].length));
        const z = se > 0 ? (meanRanks[i] - meanRanks[j]) / se : 0;
        rawDunn.push({ ga: gNames[i], gb: gNames[j], z, pRaw: 2 * normSf(Math.abs(z)) });
      }
    }
    const adj = holmAdjust(rawDunn.map((d) => d.pRaw));
    const pairs = rawDunn.map((d, i) => ({ groupA: d.ga, groupB: d.gb, pValue: adj[i], diff: d.z, significant: adj[i] < alpha }));
    const medMap = Object.fromEntries(gNames.map((g, i) => [g, median(arrays[i])]));
    return {
      testId, testName: "Kruskal-Wallis + Dunn's Post-Hoc", alpha,
      metrics: { H: fmtNum(H), df: String(k - 1), p: fmtP(p), "ε²": fmtNum(eps2) },
      tables: [
        { title: "Kruskal-Wallis H Test", headers: ["H", "df", "p-value", "Epsilon² (ε²)"], rows: [[fmtNum(H), String(k - 1), fmtP(p), fmtNum(eps2)]] },
        { title: "Dunn's Post-Hoc Comparisons (Holm Adjusted)", headers: ["Comparison", "z", "raw p", "adj. p", "Sig."], rows: rawDunn.map((d, i) => [`${d.ga} − ${d.gb}`, fmtNum(d.z), fmtP(d.pRaw), fmtP(adj[i]), pToStars(adj[i])]) },
      ],
      assumptions: [], sigPairs: pairs, cldLetters: computeCLD(gNames, medMap, pairs, alpha), suggestedPlot: "violin", plotPayload: {},
    };
  }

  if (testId === "friedman") {
    const groups = getGroups();
    const gNames = Object.keys(groups);
    const k = gNames.length;
    if (k < 3) throw new Error("Friedman test requires ≥ 3 repeated-measure columns.");
    const n = Math.min(...gNames.map((g) => groups[g].length));
    const colSums = new Array(k).fill(0);
    for (let r = 0; r < n; r++) {
      const rks = rankData(gNames.map((g) => groups[g][r]));
      rks.forEach((rk, c) => { colSums[c] += rk; });
    }
    const qStat = (12 / (n * k * (k + 1))) * colSums.reduce((s, v) => s + v * v, 0) - 3 * n * (k + 1);
    const p = chi2Sf(qStat, k - 1);
    const W = n > 0 ? qStat / (n * (k - 1)) : 0;
    return {
      testId, testName: "Friedman Repeated-Measures Test", alpha,
      metrics: { "χ²": fmtNum(qStat), df: String(k - 1), p: fmtP(p), "Kendall's W": fmtNum(W) },
      tables: [{ title: "Friedman Test", headers: ["χ² (Friedman)", "df", "p-value", "Kendall's W", "Subjects (n)"], rows: [[fmtNum(qStat), String(k - 1), fmtP(p), fmtNum(W), String(n)]] }],
      assumptions: [], sigPairs: [], cldLetters: {}, suggestedPlot: "violin", plotPayload: {},
    };
  }

  const metaErrorArray = (vals, colName, errCol, pairedMap) => {
    if (errCol && pairedMap[errCol]) return pairedMap[errCol].map(Math.abs);
    const meta = dataset.getMeta(colName);
    if (!meta || meta.uncertainty_mode === "none" || !meta.uncertainty?.trim()) return null;
    const num = numericUncertainty(meta);
    if (num === null) return null;
    if (meta.uncertainty_mode === "percent" || meta.uncertainty.trim().endsWith("%")) {
      return vals.map((v) => Math.abs(v) * (num / 100));
    }
    return vals.map(() => num);
  };

  const [txEff, tyEff] = resolvePresetTransforms(
    linearizePreset === "auto" ? null : linearizePreset,
    xTransform !== "none" ? xTransform : null,
    yTransform !== "none" ? yTransform : null
  );

  if (testId === "linearize") {
    const { xn, yn, xv: xr, yv: yr, dx: dxArr, dy: dyArr, xm, ym } = getXYWithTrials(true);
    if (xr.length < 3) throw new Error("Data linearization requires ≥ 3 paired points.");

    const candidates = evaluateLinearizationCandidates(xr, yr, true);
    let autoSel = linearizePreset === "auto" || (linearizePreset === null && txEff === "none" && tyEff === "none");
    let useTx = txEff, useTy = tyEff;
    if (linearizePreset === "none") {
      autoSel = false;
      useTx = "none";
      useTy = "none";
    }
    if (autoSel && candidates.length) {
      useTx = candidates[0].xTransform;
      useTy = candidates[0].yTransform;
    }

    const lxy = linearizeXYArrays(xr, yr, {
      xTransform: useTx,
      yTransform: useTy,
      xPower,
      yPower,
      dx: dxArr,
      dy: dyArr,
      xMeta: xm,
      yMeta: ym,
      uncMethod: uncProp,
    });
    if (lxy.x.length < 3) {
      throw new Error(`Linearization (${lxy.xMeta.name} vs ${lxy.yMeta.name}) left fewer than 3 valid points.`);
    }
    const lin = linRegressCore(lxy.x, lxy.y);
    const yHat = lxy.x.map((v) => lin.slope * v + lin.intercept);
    const rmse = Math.sqrt(lxy.y.reduce((s, v, i) => s + (v - yHat[i]) ** 2, 0) / lxy.y.length);
    let r2OrigStr = "—";
    const yHatOrig = backTransformY(yHat, useTy, yPower);
    if (yHatOrig) {
      const my = mean(lxy.yRaw);
      const ssTot = lxy.yRaw.reduce((s, v) => s + (v - my) ** 2, 0);
      const ssRes = lxy.yRaw.reduce((s, v, i) => s + (v - yHatOrig[i]) ** 2, 0);
      r2OrigStr = fmtNum(ssTot > 0 ? 1 - ssRes / ssTot : 1, 4);
    }
    const [linEq, origEq] = formatLinearizedEquations(lin.slope, lin.intercept, useTx, useTy, xPower, yPower);

    const fitRows = [
      ["Transformed X'", formatAxisLabel(lxy.xMeta, "parens"), "—", "—"],
      ["Transformed Y'", formatAxisLabel(lxy.yMeta, "parens"), "—", "—"],
      ["Slope (m)", fmtNum(lin.slope), fmtNum(lin.seSlope), fmtP(lin.p)],
      ["Intercept (b)", fmtNum(lin.intercept), fmtNum(lin.seInt), "—"],
      ["Linear r / R²", `r = ${fmtNum(lin.r, 4)}, R² = ${fmtNum(lin.r2, 4)}`, `Orig. R² = ${r2OrigStr}`, `RMSE = ${fmtNum(rmse, 4)}`],
      ["Linearized Equation", linEq, "—", "—"],
      ["Implied Model", origEq, "—", "—"],
    ];

    const hasErr = (lxy.dx && lxy.dx.some((v) => v > 0)) || (lxy.dy && lxy.dy.some((v) => v > 0));
    let ibGrad = null;
    if (hasErr) {
      ibGrad = computeIBGradients(lxy.x, lxy.y, lxy.dx || 0, lxy.dy || 0);
      fitRows.push(["IB Gradient (m ± Δm)", `${fmtNum(ibGrad.mBest)} ± ${fmtNum(ibGrad.dm)} (${fmtNum(ibGrad.pctDm, 2)}%)`, `Max: ${fmtNum(ibGrad.mMax)}`, `Min: ${fmtNum(ibGrad.mMin)}`]);
      fitRows.push(["IB Intercept (b ± Δb)", `${fmtNum(ibGrad.bBest)} ± ${fmtNum(ibGrad.db)}`, `Max: ${fmtNum(ibGrad.bMax)}`, `Min: ${fmtNum(ibGrad.bMin)}`]);
    }
    if (lxy.droppedCount > 0) fitRows.push(["Out-of-Domain Dropped", String(lxy.droppedCount), "—", "—"]);

    const candRows = candidates.map((c) => [
      c.label, c.xTransform, c.yTransform, fmtNum(c.r2Linear, 4),
      c.r2Original !== null ? fmtNum(c.r2Original, 4) : "—",
      fmtNum(c.slope, 4), fmtNum(c.intercept, 4), c.originalEq, String(c.nValid),
    ]);

    const dataHeaders = [xn, yn, lxy.xMeta.name, lxy.yMeta.name];
    if (lxy.dx) dataHeaders.push(`Δ(${lxy.xMeta.name})`);
    if (lxy.dy) dataHeaders.push(`Δ(${lxy.yMeta.name})`);
    const dataRows = [];
    for (let i = 0; i < Math.min(50, lxy.x.length); i++) {
      const r = [fmtNum(lxy.xRaw[i], 4), fmtNum(lxy.yRaw[i], 4), fmtNum(lxy.x[i], 4), fmtNum(lxy.y[i], 4)];
      if (lxy.dx) r.push(fmtNum(lxy.dx[i], 4));
      if (lxy.dy) r.push(fmtNum(lxy.dy[i], 4));
      dataRows.push(r);
    }

    return {
      testId: "linearize",
      testName: `Data Linearization (${lxy.yMeta.name} vs ${lxy.xMeta.name})`,
      alpha,
      metrics: {
        Transform: `${lxy.yMeta.name} vs ${lxy.xMeta.name}`,
        "R²": fmtNum(lin.r2, 4),
        Slope: ibGrad ? `${fmtNum(ibGrad.mBest)} ± ${fmtNum(ibGrad.dm)}` : fmtNum(lin.slope, 4),
        Model: origEq,
      },
      tables: [
        { title: `Linearized Fit: ${lxy.yMeta.name} vs ${lxy.xMeta.name}`, headers: ["Metric", "Value", "SE / Detail", "p-value / Note"], rows: fitRows },
        { title: "Candidate Linearization Comparison (Ranked by R²)", headers: ["Model", "X'", "Y'", "Linear R²", "Orig. R²", "Slope", "Intercept", "Equation", "n"], rows: candRows },
        { title: `Linearized Data & Propagated Uncertainties (${uncProp})`, headers: dataHeaders, rows: dataRows },
      ],
      assumptions: [],
      sigPairs: [],
      cldLetters: {},
      suggestedPlot: "scatter",
      plotPayload: {
        xTransform: useTx,
        yTransform: useTy,
        xPower,
        yPower,
        presetId: matchPresetId(useTx, useTy),
        uncMethod: uncProp,
        r2: lin.r2,
        slope: lin.slope,
        intercept: lin.intercept,
        linEq,
        origEq,
        ibGradient: ibGrad,
      },
    };
  }

  if (testId === "pearson" || testId === "spearman" || testId === "kendall") {
    let { xn: xnLbl, yn: ynLbl, xv: x, yv: y, xm, ym } = getXYWithTrials(false);
    if (txEff !== "none" || tyEff !== "none") {
      const lxy = linearizeXYArrays(x, y, {
        xTransform: txEff, yTransform: tyEff, xPower, yPower,
        xMeta: xm, yMeta: ym, uncMethod: uncProp,
      });
      x = lxy.x; y = lxy.y; xnLbl = lxy.xMeta.name; ynLbl = lxy.yMeta.name;
    }
    const n = x.length;
    if (n < 3) throw new Error("Correlation requires ≥ 3 paired observations.");
    const lin = linRegressCore(x, y);
    let statVal, pVal, sym, tName;
    if (testId === "spearman") {
      const sp = linRegressCore(rankData(x), rankData(y));
      statVal = sp.r; pVal = sp.p; sym = "ρ"; tName = "Spearman's Rank Correlation";
    } else if (testId === "kendall") {
      let conc = 0, disc = 0;
      for (let i = 0; i < n; i++) {
        for (let j = i + 1; j < n; j++) {
          const prod = (x[i] - x[j]) * (y[i] - y[j]);
          if (prod > 0) conc++; else if (prod < 0) disc++;
        }
      }
      statVal = conc + disc > 0 ? (conc - disc) / (conc + disc) : 0;
      const varT = (2 * (2 * n + 5)) / (9 * n * (n - 1));
      pVal = 2 * normSf(Math.abs(statVal) / Math.sqrt(varT));
      sym = "τ"; tName = "Kendall's Tau Correlation";
    } else {
      statVal = lin.r; pVal = lin.p; sym = "r"; tName = "Pearson's Correlation";
    }
    let ciStr = "—";
    if (n > 3 && Math.abs(statVal) < 0.999999) {
      const z = Math.atanh(statVal), se = 1 / Math.sqrt(n - 3), zc = normPpf(1 - alpha / 2);
      ciStr = `[${fmtNum(Math.tanh(z - zc * se))}, ${fmtNum(Math.tanh(z + zc * se))}]`;
    }
    return {
      testId, testName: tName, alpha,
      metrics: { [sym]: fmtNum(statVal), "R²": fmtNum(statVal * statVal), p: fmtP(pVal), n: String(n) },
      tables: [{ title: tName, headers: ["X", "Y", "n", sym, "R²", "p-value", "95% CI", "Slope", "Intercept"], rows: [[xnLbl, ynLbl, String(n), fmtNum(statVal), fmtNum(statVal * statVal), fmtP(pVal), ciStr, fmtNum(lin.slope), fmtNum(lin.intercept)]] }],
      assumptions: [], sigPairs: [], cldLetters: {}, suggestedPlot: "scatter", plotPayload: { r: statVal, r2: statVal * statVal, p: pVal, symbol: sym },
    };
  }

  if (testId === "regression_fit") {
    let { xn: xnLbl, yn: ynLbl, xv: x, yv: y, xm, ym } = getXYWithTrials(false);
    if (txEff !== "none" || tyEff !== "none") {
      const lxy = linearizeXYArrays(x, y, {
        xTransform: txEff, yTransform: tyEff, xPower, yPower,
        xMeta: xm, yMeta: ym, uncMethod: uncProp,
      });
      x = lxy.x; y = lxy.y; xnLbl = lxy.xMeta.name; ynLbl = lxy.yMeta.name;
    }
    const n = x.length;
    if (n < 3) throw new Error("Curve fitting requires ≥ 3 points.");
    let eqStr = "", rows = [], yPred = [];
    if (fitType === "poly2" || fitType === "poly3") {
      const deg = fitType === "poly2" ? 2 : 3;
      const X = x.map((v) => Array.from({ length: deg + 1 }, (_, p) => v ** p));
      const { beta, yPred: yp } = olsFit(X, y);
      yPred = yp;
      rows = beta.map((b, p) => [`c_${p} (x^${p})`, fmtNum(b), "—", "—"]);
      eqStr = "y = " + beta.map((b, p) => (p === 0 ? fmtNum(b, 3) : `${fmtNum(b, 3)}x${p > 1 ? `^${p}` : ""}`)).reverse().join(" + ");
    } else if (fitType === "exponential") {
      if (y.some((v) => v <= 0)) throw new Error("Exponential fit requires y > 0.");
      const lin = linRegressCore(x, y.map(Math.log));
      const a = Math.exp(lin.intercept), b = lin.slope;
      yPred = x.map((v) => a * Math.exp(b * v));
      eqStr = `y = ${fmtNum(a, 4)}·e^(${fmtNum(b, 4)}x)`;
      rows = [["a (scale)", fmtNum(a), "—", "—"], ["b (rate)", fmtNum(b), fmtNum(lin.seSlope), fmtP(lin.p)]];
    } else if (fitType === "power") {
      if (x.some((v) => v <= 0) || y.some((v) => v <= 0)) throw new Error("Power fit requires x > 0 and y > 0.");
      const lin = linRegressCore(x.map(Math.log), y.map(Math.log));
      const a = Math.exp(lin.intercept), b = lin.slope;
      yPred = x.map((v) => a * v ** b);
      eqStr = `y = ${fmtNum(a, 4)}·x^(${fmtNum(b, 4)})`;
      rows = [["a (coeff)", fmtNum(a), "—", "—"], ["b (exponent)", fmtNum(b), fmtNum(lin.seSlope), fmtP(lin.p)]];
    } else if (fitType === "logarithmic") {
      if (x.some((v) => v <= 0)) throw new Error("Logarithmic fit requires x > 0.");
      const lin = linRegressCore(x.map(Math.log), y);
      yPred = x.map((v) => lin.slope * Math.log(v) + lin.intercept);
      eqStr = `y = ${fmtNum(lin.slope, 4)}·ln(x) ${lin.intercept < 0 ? "−" : "+"} ${fmtNum(Math.abs(lin.intercept), 4)}`;
      rows = [["a (ln coeff)", fmtNum(lin.slope), fmtNum(lin.seSlope), fmtP(lin.p)], ["b (intercept)", fmtNum(lin.intercept), fmtNum(lin.seInt), "—"]];
    } else {
      const lin = linRegressCore(x, y);
      yPred = x.map((v) => lin.slope * v + lin.intercept);
      eqStr = `y = ${fmtNum(lin.slope, 4)}x ${lin.intercept < 0 ? "−" : "+"} ${fmtNum(Math.abs(lin.intercept), 4)}`;
      rows = [["Slope (m)", fmtNum(lin.slope), fmtNum(lin.seSlope), fmtP(lin.p)], ["Intercept (b)", fmtNum(lin.intercept), fmtNum(lin.seInt), "—"]];
    }
    const ssRes = y.reduce((s, v, i) => s + (v - yPred[i]) ** 2, 0);
    const my = mean(y);
    const ssTot = y.reduce((s, v) => s + (v - my) ** 2, 0);
    const r2 = ssTot > 0 ? 1 - ssRes / ssTot : 1;
    const rmse = Math.sqrt(ssRes / n);
    return {
      testId, testName: `Curve Fit (${fitType})`, alpha,
      metrics: { Equation: eqStr, "R²": fmtNum(r2), RMSE: fmtNum(rmse), n: String(n) },
      tables: [{ title: `Curve Fit (${fitType}): ${ynLbl} vs ${xnLbl}`, headers: ["Parameter", "Estimate", "SE", "p-value"], rows }],
      assumptions: [], sigPairs: [], cldLetters: {}, suggestedPlot: "scatter", plotPayload: { r2, rmse, eqStr },
    };
  }

  if (testId === "ib_gradient") {
    let { xn: xnLbl, yn: ynLbl, xv, yv, dx, dy, xm, ym } = getXYWithTrials(true);
    if (txEff !== "none" || tyEff !== "none") {
      const lxy = linearizeXYArrays(xv, yv, {
        xTransform: txEff, yTransform: tyEff, xPower, yPower,
        dx, dy, xMeta: xm, yMeta: ym, uncMethod: uncProp,
      });
      xv = lxy.x; yv = lxy.y; dx = lxy.dx; dy = lxy.dy;
      xnLbl = lxy.xMeta.name; ynLbl = lxy.yMeta.name;
    }
    const g = computeIBGradients(xv, yv, dx || 0, dy || 0);
    return {
      testId, testName: "IB Max/Min Gradient (Worst-Fit) Analysis", alpha,
      metrics: { Gradient: `${fmtNum(g.mBest)} ± ${fmtNum(g.dm)}`, "Y-Intercept": `${fmtNum(g.bBest)} ± ${fmtNum(g.db)}`, "% Unc. in m": `${fmtNum(g.pctDm, 2)}%`, "R²": fmtNum(g.r2) },
      tables: [{
        title: `IB Max/Min Gradient Analysis (${ynLbl} vs ${xnLbl})`,
        headers: ["Line", "Gradient (m)", "Y-Intercept (b)"],
        rows: [
          ["Best Fit", fmtNum(g.mBest), fmtNum(g.bBest)],
          ["Maximum Gradient", fmtNum(g.mMax), fmtNum(g.bMax)],
          ["Minimum Gradient", fmtNum(g.mMin), fmtNum(g.bMin)],
          ["Uncertainty (±)", `± ${fmtNum(g.dm)} (${fmtNum(g.pctDm, 2)}%)`, `± ${fmtNum(g.db)}`],
        ],
      }],
      assumptions: [], sigPairs: [], cldLetters: {}, suggestedPlot: "scatter", plotPayload: { ibGradient: g },
    };
  }

  if (testId === "corr_matrix") {
    if (numCols.length < 2) throw new Error("Correlation matrix requires ≥ 2 numeric columns.");
    const paired = dataset.pairedNumericColumns(numCols, { excludeOutliers });
    const k = numCols.length;
    const rMat = Array.from({ length: k }, () => new Array(k).fill(1));
    const pMat = Array.from({ length: k }, () => new Array(k).fill(0));
    for (let i = 0; i < k; i++) {
      for (let j = i + 1; j < k; j++) {
        const res = pearsonCore(paired[numCols[i]], paired[numCols[j]]);
        rMat[i][j] = rMat[j][i] = res.r;
        pMat[i][j] = pMat[j][i] = res.p;
      }
    }
    const rows = numCols.map((cn, i) => [cn, ...numCols.map((_, j) => (i === j ? "1.000" : `${fmtNum(rMat[i][j], 3)} ${pToStars(pMat[i][j])}`.trim()))]);
    return {
      testId, testName: "Correlation Matrix (Pearson)", alpha,
      metrics: { Variables: String(k), Method: "Pearson" },
      tables: [{ title: "Correlation Matrix (Pearson)", headers: ["Variable", ...numCols], rows }],
      assumptions: [], sigPairs: [], cldLetters: {}, suggestedPlot: "heatmap", plotPayload: { names: numCols, rMatrix: rMat, pMatrix: pMat },
    };
  }

  if (testId === "multiple_regression") {
    const preds = numCols.filter((c) => c !== yName);
    if (!yName || !preds.length) throw new Error("Requires Y target + ≥ 1 numeric predictor.");
    const paired = dataset.pairedNumericColumns([yName, ...preds], { excludeOutliers });
    const y = paired[yName], n = y.length, k = preds.length;
    if (n <= k + 1) throw new Error("Need more rows than predictors + 1.");
    const X = Array.from({ length: n }, (_, i) => [1, ...preds.map((p) => paired[p][i])]);
    const { beta, sse, XtX } = olsFit(X, y);
    const my = mean(y), ssTot = y.reduce((s, v) => s + (v - my) ** 2, 0);
    const dfRes = n - k - 1, r2 = ssTot > 0 ? 1 - sse / ssTot : 1;
    const adjR2 = 1 - ((1 - r2) * (n - 1)) / dfRes;
    const mse = sse / dfRes, F = mse > 0 ? ((ssTot - sse) / k) / mse : 0, fP = fSf(F, k, dfRes);
    const inv = invertMatrix(XtX);
    const rows = ["(Intercept)", ...preds].map((lbl, j) => {
      const se = Math.sqrt(Math.max(0, mse * inv[j][j]));
      const t = se > 0 ? beta[j] / se : 0;
      const pv = tSfTwoSided(t, dfRes);
      return [lbl, fmtNum(beta[j]), fmtNum(se), fmtNum(t), fmtP(pv), pToStars(pv)];
    });
    return {
      testId, testName: "Multiple Linear Regression", alpha,
      metrics: { "R²": fmtNum(r2), "Adj. R²": fmtNum(adjR2), F: `${fmtNum(F)} (p=${fmtP(fP)})`, n: String(n) },
      tables: [{ title: `Multiple Linear Regression (Target: ${yName})`, headers: ["Predictor", "Estimate (β)", "SE", "t", "p-value", "Sig."], rows }],
      assumptions: [], sigPairs: [], cldLetters: {}, suggestedPlot: "scatter", plotPayload: {},
    };
  }

  if (testId === "logistic_regression") {
    const preds = numCols.filter((c) => c !== yName);
    if (!yName || !preds.length) throw new Error("Requires binary (0/1) Y target + ≥ 1 predictor.");
    const paired = dataset.pairedNumericColumns([yName, ...preds], { excludeOutliers });
    const yRaw = paired[yName], n = yRaw.length;
    const uniq = [...new Set(yRaw)].sort((a, b) => a - b);
    if (uniq.length !== 2) throw new Error("Binary Logistic Regression requires exactly 2 distinct target values (e.g., 0 and 1).");
    const y = yRaw.map((v) => (v === uniq[1] ? 1 : 0));
    const X = Array.from({ length: n }, (_, i) => [1, ...preds.map((p) => paired[p][i])]);
    const p = X[0].length;
    let beta = new Array(p).fill(0);
    // IRLS Newton-Raphson
    for (let iter = 0; iter < 25; iter++) {
      const probs = X.map((row) => 1 / (1 + Math.exp(-Math.max(-25, Math.min(25, row.reduce((s, v, j) => s + v * beta[j], 0))))));
      const H = Array.from({ length: p }, () => new Array(p).fill(0));
      const grad = new Array(p).fill(0);
      for (let i = 0; i < n; i++) {
        const w = Math.max(1e-6, probs[i] * (1 - probs[i]));
        for (let j = 0; j < p; j++) {
          grad[j] += X[i][j] * (y[i] - probs[i]);
          for (let k = 0; k < p; k++) H[j][k] += w * X[i][j] * X[i][k];
        }
      }
      for (let j = 0; j < p; j++) H[j][j] += 1e-6;
      const step = solveLinearSystem(H, grad);
      beta = beta.map((b, j) => b + step[j]);
      if (Math.max(...step.map(Math.abs)) < 1e-7) break;
    }
    const probs = X.map((row) => 1 / (1 + Math.exp(-Math.max(-25, Math.min(25, row.reduce((s, v, j) => s + v * beta[j], 0))))));
    const H = Array.from({ length: p }, () => new Array(p).fill(0));
    for (let i = 0; i < n; i++) {
      const w = Math.max(1e-6, probs[i] * (1 - probs[i]));
      for (let j = 0; j < p; j++) for (let k = 0; k < p; k++) H[j][k] += w * X[i][j] * X[i][k];
    }
    for (let j = 0; j < p; j++) H[j][j] += 1e-8;
    const cov = invertMatrix(H);
    const acc = probs.filter((pr, i) => (pr >= 0.5 ? 1 : 0) === y[i]).length / n;
    const rows = ["(Intercept)", ...preds].map((lbl, j) => {
      const se = Math.sqrt(Math.max(1e-12, cov[j][j]));
      const z = beta[j] / se;
      const pv = 2 * normSf(Math.abs(z));
      return [lbl, fmtNum(beta[j]), fmtNum(se), fmtNum(Math.exp(Math.max(-20, Math.min(20, beta[j])))), fmtNum(z), fmtP(pv)];
    });
    return {
      testId, testName: "Binary Logistic Regression", alpha,
      metrics: { Accuracy: `${(acc * 100).toFixed(1)}%`, n: String(n) },
      tables: [{ title: `Binary Logistic Regression (Target: ${yName})`, headers: ["Predictor", "Log-Odds (β)", "SE", "Odds Ratio", "Wald z", "p-value"], rows }],
      assumptions: [], sigPairs: [], cldLetters: {}, suggestedPlot: "scatter", plotPayload: {},
    };
  }

  if (testId === "chi2_independence") {
    const ca = groupCol && names.includes(groupCol) ? groupCol : catCols[0];
    const cb = factorBCol && names.includes(factorBCol) ? factorBCol : catCols[1];
    if (!ca || !cb) throw new Error("Chi-Square requires 2 categorical columns.");
    const rawA = dataset.rawColumn(ca), rawB = dataset.rawColumn(cb);
    const pairs = rawA.map((a, i) => [a.trim(), (rawB[i] || "").trim()]).filter(([a, b]) => a && b);
    const rLabs = [...new Set(pairs.map(([a]) => a))].sort();
    const cLabs = [...new Set(pairs.map(([, b]) => b))].sort();
    if (rLabs.length < 2 || cLabs.length < 2) throw new Error("Need ≥ 2 categories in both columns.");
    const mat = rLabs.map(() => new Array(cLabs.length).fill(0));
    pairs.forEach(([a, b]) => { mat[rLabs.indexOf(a)][cLabs.indexOf(b)]++; });
    const N = pairs.length;
    const rSum = mat.map((r) => r.reduce((s, v) => s + v, 0));
    const cSum = cLabs.map((_, j) => mat.reduce((s, r) => s + r[j], 0));
    let chi2 = 0;
    for (let i = 0; i < rLabs.length; i++) {
      for (let j = 0; j < cLabs.length; j++) {
        const exp = (rSum[i] * cSum[j]) / N;
        if (exp > 0) chi2 += ((mat[i][j] - exp) ** 2) / exp;
      }
    }
    const df = (rLabs.length - 1) * (cLabs.length - 1);
    const p = chi2Sf(chi2, df);
    const minDim = Math.min(rLabs.length - 1, cLabs.length - 1);
    const cramersV = minDim > 0 && N > 0 ? Math.sqrt(chi2 / (N * minDim)) : 0;
    return {
      testId, testName: "Chi-Square Test of Independence", alpha,
      metrics: { "χ²": fmtNum(chi2), df: String(df), p: fmtP(p), "Cramér's V": fmtNum(cramersV), n: String(N) },
      tables: [
        { title: "Categorical Independence Test", headers: ["Test", "Statistic", "df", "p-value", "Cramér's V"], rows: [["Chi-Square (χ²)", fmtNum(chi2), String(df), fmtP(p), fmtNum(cramersV)]] },
        { title: `Contingency Table (${ca} × ${cb})`, headers: [ca, ...cLabs, "Total"], rows: rLabs.map((rl, i) => [rl, ...mat[i].map(String), String(rSum[i])]) },
      ],
      assumptions: [], sigPairs: [], cldLetters: {}, suggestedPlot: "bar_contingency",
      plotPayload: { rowLabels: rLabs, colLabels: cLabs, matrix: mat, rowName: ca, colName: cb },
    };
  }

  if (testId === "pca") {
    if (numCols.length < 2) throw new Error("PCA requires ≥ 2 numeric columns.");
    const paired = dataset.pairedNumericColumns(numCols, { excludeOutliers });
    const k = numCols.length, n = paired[numCols[0]].length;
    if (n < 3) throw new Error("PCA requires ≥ 3 complete rows.");
    const means = numCols.map((c) => mean(paired[c]));
    const sds = numCols.map((c) => Math.max(1e-12, stdev(paired[c])));
    const Z = Array.from({ length: n }, (_, r) => numCols.map((c, j) => (paired[c][r] - means[j]) / sds[j]));
    // Correlation matrix (k x k)
    const cov = Array.from({ length: k }, (_, i) =>
      Array.from({ length: k }, (_, j) => Z.reduce((s, row) => s + row[i] * row[j], 0) / (n - 1))
    );
    const { eigenvalues, eigenvectors } = jacobiEigenSymmetric(cov);
    const tot = eigenvalues.reduce((s, v) => s + v, 0) || 1;
    const explained = eigenvalues.map((v) => v / tot);
    const scores = Z.map((row) => Array.from({ length: k }, (_, pc) => row.reduce((s, v, j) => s + v * eigenvectors[j][pc], 0)));
    let cum = 0;
    const varRows = eigenvalues.map((ev, i) => {
      cum += explained[i];
      return [`PC${i + 1}`, fmtNum(ev), `${(explained[i] * 100).toFixed(1)}%`, `${(cum * 100).toFixed(1)}%`];
    });
    const nShow = Math.min(3, k);
    const loadRows = numCols.map((cn, r) => [cn, ...Array.from({ length: nShow }, (_, c) => fmtNum(eigenvectors[r][c], 3))]);
    return {
      testId, testName: "Principal Component Analysis (PCA)", alpha,
      metrics: { "PC1": `${(explained[0] * 100).toFixed(1)}%`, "PC1+PC2": `${((explained[0] + (explained[1] || 0)) * 100).toFixed(1)}%`, Variables: String(k) },
      tables: [
        { title: "PCA Explained Variance", headers: ["Component", "Eigenvalue", "Variance %", "Cumulative %"], rows: varRows },
        { title: "PCA Variable Loadings", headers: ["Variable", ...Array.from({ length: nShow }, (_, i) => `PC${i + 1}`)], rows: loadRows },
      ],
      assumptions: [], sigPairs: [], cldLetters: {}, suggestedPlot: "pca_biplot",
      plotPayload: { scores, loadings: eigenvectors, explained, names: numCols },
    };
  }

  if (testId === "power_analysis") {
    const tType = powerParams.testType || "ttest_ind";
    const es = Math.max(0.05, Math.abs(Number(powerParams.effectSize || 0.5)));
    const targetPower = Math.min(0.99, Math.max(0.5, Number(powerParams.targetPower || 0.8)));
    const zA = normPpf(1 - alpha / 2), zB = normPpf(targetPower);
    let nReq, ns, powers, unitLabel;
    if (tType === "pearson") {
      const r = Math.min(0.95, es);
      nReq = Math.max(4, Math.ceil(((zA + zB) / Math.atanh(r)) ** 2 + 3));
      const step = Math.max(1, Math.floor(nReq / 12));
      ns = Array.from({ length: 18 }, (_, i) => Math.max(4, Math.floor(nReq / 4) + i * step));
      powers = ns.map((n) => normCdf(Math.atanh(r) * Math.sqrt(Math.max(1, n - 3)) - zA));
      unitLabel = "Total n";
    } else {
      nReq = Math.max(2, Math.ceil(2 * ((zA + zB) / es) ** 2));
      const step = Math.max(1, Math.floor(nReq / 12));
      ns = Array.from({ length: 18 }, (_, i) => Math.max(2, Math.floor(nReq / 3) + i * step));
      powers = ns.map((n) => normCdf(es * Math.sqrt(n / 2) - zA));
      unitLabel = "n per group";
    }
    return {
      testId, testName: "Power & Sample Size Analysis", alpha,
      metrics: { "Required n": `${nReq} (${unitLabel})`, "Target Power": `${Math.round(targetPower * 100)}%`, "Effect Size": fmtNum(es) },
      tables: [{ title: "Power & Sample Size", headers: ["Parameter", "Value"], rows: [["Test", tType], ["Effect Size", fmtNum(es)], ["Alpha (α)", fmtNum(alpha)], ["Target Power", `${Math.round(targetPower * 100)}%`], [`Required ${unitLabel}`, String(nReq)]] }],
      assumptions: [], sigPairs: [], cldLetters: {}, suggestedPlot: "power_curve",
      plotPayload: { ns, powers, nReq, targetPower, unitLabel },
    };
  }

  throw new Error(`Unknown test: ${testId}`);
}
