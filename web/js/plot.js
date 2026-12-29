/**
 * StatLab Web — Publication-Grade Pure SVG Plotting Engine & Multi-Format Exporter
 * Supports all 12 chart types, IB & Standard ± uncertainty axis labels, X & Y error bars,
 * IB Max/Min worst-fit gradient lines, curve fits + 95% CI + residuals, significance brackets & CLD,
 * interactive tooltips, and SVG / PNG (150-600 DPI) / WebP / PDF / Clipboard / Batch export.
 */

import { detectOutliersMask, formatAxisLabel, quantile, tryParseFloat } from "./data.js";
import {
  formatLinearizedEquations,
  formatTransformedMeta,
  linearizeXYArrays,
} from "./linearize.js";
import {
  computeIBGradients,
  executeTest,
  fmtNum,
  fmtPEq,
  linRegressCore,
  mean,
  median,
  normPpf,
  pToStars,
  stdev,
  tPpf,
} from "./stats.js";

export const PALETTES = {
  okabe_ito: ["#0072B2", "#E69F00", "#009E73", "#D55E00", "#CC79A7", "#56B4E9", "#F0E442", "#111827"],
  muted_research: ["#3B6EA5", "#D95F02", "#1B9E77", "#7570B3", "#E7298A", "#66A61E", "#E6AB02", "#666666"],
  viridis: ["#440154", "#3B528B", "#21918C", "#5EC962", "#D4B816", "#2C728E", "#472D7B", "#95D840"],
  tab10: ["#1F77B4", "#FF7F0E", "#2CA02C", "#D62728", "#9467BD", "#8C564B", "#E377C2", "#7F7F7F"],
  monochrome: ["#111827", "#4B5563", "#6B7280", "#374151", "#9CA3AF", "#1F2937", "#000000"],
};

export const THEMES = {
  publication_white: { bg: "#FFFFFF", axBg: "#FFFFFF", fg: "#111827", muted: "#4B5563", grid: "#E5E7EB", spine: "#111827", boxBg: "#F9FAFB", boxBorder: "#D1D5DB" },
  clean_light: { bg: "#F8FAFC", axBg: "#FFFFFF", fg: "#1E293B", muted: "#475569", grid: "#E2E8F0", spine: "#64748B", boxBg: "#F1F5F9", boxBorder: "#CBD5E1" },
  modern_dark: { bg: "#0F172A", axBg: "#1E293B", fg: "#F1F5F9", muted: "#94A3B8", grid: "#334155", spine: "#94A3B8", boxBg: "#0F172A", boxBorder: "#475569" },
  minimal_gray: { bg: "#FFFFFF", axBg: "#F4F4F5", fg: "#18181B", muted: "#52525B", grid: "#FFFFFF", spine: "#52525B", boxBg: "#FFFFFF", boxBorder: "#D4D4D8" },
};

export const CHART_TYPES = [
  ["scatter", "Scatter / XY Plot"],
  ["line", "Line Plot"],
  ["box", "Box Plot + Points"],
  ["violin", "Violin Plot + Points"],
  ["bar", "Bar Chart + Error Bars"],
  ["histogram", "Histogram + Density"],
  ["qq", "Q-Q Normality Plot"],
  ["tukey_ci", "Post-Hoc Mean Diff CI"],
  ["heatmap", "Correlation Heatmap"],
  ["pca_biplot", "PCA Biplot"],
  ["bar_contingency", "Contingency Grouped Bar"],
  ["power_curve", "Power vs Sample Size"],
];

export const FONT_FAMILIES = [
  ["sans", "Clean Sans (Default)", "'Inter', 'Plus Jakarta Sans', 'Noto Sans', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif"],
  ["serif", "Serif (Lab Report / Times)", "Georgia, 'Times New Roman', 'Liberation Serif', Times, serif"],
  ["mono", "Monospace (Technical)", "'JetBrains Mono', 'Liberation Mono', 'DejaVu Sans Mono', monospace"],
  ["classic", "Classic Sans (Helvetica)", "'Helvetica Neue', Helvetica, Arial, sans-serif"],
];

export const MARKER_STYLES = [
  ["o", "Circle (●)"],
  ["s", "Square (■)"],
  ["^", "Triangle (▲)"],
  ["D", "Diamond (◆)"],
  ["x", "Cross (✕)"],
];

export const FIT_LINESTYLES = [
  ["-", "Solid (—)"],
  ["--", "Dashed (– –)"],
  [":", "Dotted (···)"],
  ["-.", "Dash-Dot (–·–)"],
];

export const GRID_STYLES = [
  ["--", "Dashed"],
  ["-", "Solid"],
  [":", "Dotted"],
];

export function defaultPlotConfig(title = "") {
  return {
    chartType: "scatter",
    title,
    subtitle: "",
    xLabel: "",
    xUnit: "",
    xUncertainty: "",
    xUncertaintyMode: "fixed",
    yLabel: "",
    yUnit: "",
    yUncertainty: "",
    yUncertaintyMode: "fixed",
    axisNotation: "parens",
    xErrSource: "none",
    xErrCol: "",
    yErrSource: "sd",
    yErrCol: "",
    fitType: "none",
    showFitLine: true,
    showErrorBars: true,
    showXErrorBars: true,
    showYErrorBars: true,
    showMean: true,
    showKde: true,
    showLegend: true,
    showCiBand: true,
    showIbGradients: false,
    showResiduals: false,
    showEquationBox: true,
    linearizeX: "none",
    linearizeY: "none",
    linearizeXPower: 2.0,
    linearizeYPower: 2.0,
    uncPropMethod: "calculus",
    showJitter: true,
    highlightOutliers: true,
    sigOverlay: "brackets_stars",
    theme: "publication_white",
    palette: "okabe_ito",
    fontFamily: "sans",
    fontSize: 12,
    boldTitle: true,
    dataColor: "",
    fitColor: "",
    errorColor: "",
    ciColor: "",
    outlierColor: "#EF4444",
    bgColor: "",
    dataAlpha: 0.9,
    lineAlpha: 1.0,
    ciAlpha: 0.16,
    markerSize: 6.0,
    lineWidth: 2.0,
    markerStyle: "o",
    fitLinestyle: "-",
    errorCapsize: 3.5,
    errorLinewidth: 1.1,
    showBoxFrame: false,
    showGrid: true,
    gridStyle: "--",
    gridAlpha: 0.65,
    logX: false,
    logY: false,
    figWidth: 800,
    figHeight: 540,
    exportDpi: 300,
    exportTransparent: false,
  };
}

export function resetPlotStyle(cfg) {
  Object.assign(cfg, {
    theme: "publication_white",
    palette: "okabe_ito",
    fontFamily: "sans",
    fontSize: 12,
    boldTitle: true,
    dataColor: "",
    fitColor: "",
    errorColor: "",
    ciColor: "",
    outlierColor: "#EF4444",
    bgColor: "",
    dataAlpha: 0.9,
    lineAlpha: 1.0,
    ciAlpha: 0.16,
    markerSize: 6.0,
    lineWidth: 2.0,
    markerStyle: "o",
    fitLinestyle: "-",
    errorCapsize: 3.5,
    errorLinewidth: 1.1,
    showBoxFrame: false,
    showGrid: true,
    gridStyle: "--",
    gridAlpha: 0.65,
    logX: false,
    logY: false,
  });
}

function dashAttr(ls) {
  if (ls === "--") return ' stroke-dasharray="7,4"';
  if (ls === ":") return ' stroke-dasharray="2.5,3.5"';
  if (ls === "-.") return ' stroke-dasharray="7,3,2,3"';
  return "";
}

function svgMarker(shape, cx, cy, r, fill, stroke, strokeW, alpha, tipAttr = "") {
  const x = cx.toFixed(1), y = cy.toFixed(1), rf = r.toFixed(1), op = alpha.toFixed(2);
  if (shape === "s") {
    const d = (r * 1.75).toFixed(1);
    return `<rect class="sl-pt"${tipAttr} x="${(cx - r * 0.875).toFixed(1)}" y="${(cy - r * 0.875).toFixed(1)}" width="${d}" height="${d}" fill="${fill}" fill-opacity="${op}" stroke="${stroke}" stroke-width="${strokeW}"/>`;
  }
  if (shape === "^") {
    const h = r * 1.25;
    return `<polygon class="sl-pt"${tipAttr} points="${x},${(cy - h).toFixed(1)} ${(cx + h).toFixed(1)},${(cy + h * 0.78).toFixed(1)} ${(cx - h).toFixed(1)},${(cy + h * 0.78).toFixed(1)}" fill="${fill}" fill-opacity="${op}" stroke="${stroke}" stroke-width="${strokeW}"/>`;
  }
  if (shape === "D") {
    const h = r * 1.15;
    return `<polygon class="sl-pt"${tipAttr} points="${x},${(cy - h).toFixed(1)} ${(cx + h).toFixed(1)},${y} ${x},${(cy + h).toFixed(1)} ${(cx - h).toFixed(1)},${y}" fill="${fill}" fill-opacity="${op}" stroke="${stroke}" stroke-width="${strokeW}"/>`;
  }
  if (shape === "x") {
    const h = r * 0.9;
    return `<path class="sl-pt"${tipAttr} d="M${(cx - h).toFixed(1)},${(cy - h).toFixed(1)} L${(cx + h).toFixed(1)},${(cy + h).toFixed(1)} M${(cx + h).toFixed(1)},${(cy - h).toFixed(1)} L${(cx - h).toFixed(1)},${(cy + h).toFixed(1)}" stroke="${fill}" stroke-width="${Math.max(1.8, r * 0.42).toFixed(1)}" stroke-opacity="${op}" stroke-linecap="round"/>`;
  }
  return `<circle class="sl-pt"${tipAttr} cx="${x}" cy="${y}" r="${rf}" fill="${fill}" fill-opacity="${op}" stroke="${stroke}" stroke-width="${strokeW}"/>`;
}

function escXml(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function niceTicks(minVal, maxVal, targetCount = 6) {
  if (!Number.isFinite(minVal) || !Number.isFinite(maxVal)) return [0, 1];
  if (Math.abs(maxVal - minVal) < 1e-12) {
    const pad = Math.abs(minVal) > 0 ? Math.abs(minVal) * 0.2 : 1;
    minVal -= pad;
    maxVal += pad;
  }
  const range = maxVal - minVal;
  const roughStep = range / Math.max(2, targetCount - 1);
  const mag = 10 ** Math.floor(Math.log10(roughStep));
  const norm = roughStep / mag;
  const niceNorm = norm <= 1.2 ? 1 : norm <= 2.5 ? 2 : norm <= 5.5 ? 5 : 10;
  const step = niceNorm * mag;
  const start = Math.floor(minVal / step) * step;
  const end = Math.ceil(maxVal / step) * step;
  const ticks = [];
  for (let v = start; v <= end + step * 0.5 && ticks.length < 20; v += step) {
    ticks.push(Math.abs(v) < step * 1e-9 ? 0 : Number(v.toPrecision(10)));
  }
  return ticks;
}

function formatTick(v) {
  if (Math.abs(v) >= 1e5 || (Math.abs(v) > 0 && Math.abs(v) < 1e-3)) return v.toExponential(1);
  return Number(v.toFixed(4)).toString();
}

function resolveAxisTitle(cfg, side, fallbackMeta) {
  const isX = side === "x";
  const label = (isX ? cfg.xLabel : cfg.yLabel).trim();
  const unit = (isX ? cfg.xUnit : cfg.yUnit).trim();
  const unc = (isX ? cfg.xUncertainty : cfg.yUncertainty).trim();
  const mode = isX ? cfg.xUncertaintyMode : cfg.yUncertaintyMode;
  const meta = {
    name: label || fallbackMeta?.name || (isX ? "X" : "Y"),
    unit: unit || fallbackMeta?.unit || "",
    uncertainty: unc || fallbackMeta?.uncertainty || "",
    uncertainty_mode: unc ? mode : (fallbackMeta?.uncertainty_mode || "none"),
  };
  return formatAxisLabel(meta, cfg.axisNotation);
}

function resolveXYError(vals, source, errColVals, uncStr, uncMode, fallbackMeta) {
  if (!vals.length || source === "none") return null;
  if (source === "column" && errColVals && errColVals.length >= vals.length) {
    return errColVals.slice(0, vals.length).map(Math.abs);
  }
  if (source === "meta") {
    const raw = (uncStr || "").trim() || (fallbackMeta?.uncertainty || "").trim();
    const mode = (uncStr || "").trim() ? uncMode : (fallbackMeta?.uncertainty_mode || "fixed");
    const num = Number(raw.replace(/%$/, "").trim());
    if (!raw || !Number.isFinite(num)) return null;
    if (mode === "percent" || raw.endsWith("%")) return vals.map((v) => Math.abs(v) * (Math.abs(num) / 100));
    return vals.map(() => Math.abs(num));
  }
  return null;
}

function groupErr(arr, mode) {
  const n = arr.length;
  if (n <= 1 || mode === "none") return 0;
  const s = stdev(arr);
  if (mode === "sem") return s / Math.sqrt(n);
  if (mode === "ci95") return tPpf(0.975, n - 1) * (s / Math.sqrt(n));
  if (mode === "half_range") return (Math.max(...arr) - Math.min(...arr)) / 2;
  return s;
}

function rdBuColor(r) {
  // Diverging RdBu_r colormap: -1 (blue #1d4ed8) -> 0 (white #f8fafc) -> +1 (red #b91c1c)
  const v = Math.max(-1, Math.min(1, r));
  if (v < 0) {
    const t = 1 + v; // 0 at -1, 1 at 0
    const R = Math.round(29 + (248 - 29) * t);
    const G = Math.round(78 + (250 - 78) * t);
    const B = Math.round(216 + (252 - 216) * t);
    return `rgb(${R},${G},${B})`;
  }
  const t = v;
  const R = Math.round(248 + (185 - 248) * t);
  const G = Math.round(250 + (28 - 250) * t);
  const B = Math.round(252 + (28 - 252) * t);
  return `rgb(${R},${G},${B})`;
}

// Deterministic pseudo-random jitter so plots don't jump on redraw
function seededJitter(i, seed = 42) {
  const x = Math.sin((i + 1) * 12.9898 + seed * 78.233) * 43758.5453;
  return (x - Math.floor(x)) * 2 - 1;
}

function computeKDE(arr, grid) {
  const n = arr.length;
  const s = stdev(arr) || 1;
  const bw = 1.06 * s * Math.pow(n, -0.2);
  const c = 1 / (n * bw * Math.sqrt(2 * Math.PI));
  return grid.map((x) => {
    let sum = 0;
    for (let i = 0; i < n; i++) {
      const z = (x - arr[i]) / bw;
      sum += Math.exp(-0.5 * z * z);
    }
    return c * sum;
  });
}

function solvePolyFit(x, y, deg) {
  const n = x.length, p = deg + 1;
  const A = Array.from({ length: p }, () => new Array(p).fill(0));
  const b = new Array(p).fill(0);
  for (let i = 0; i < n; i++) {
    for (let j = 0; j < p; j++) {
      b[j] += y[i] * x[i] ** j;
      for (let k = 0; k < p; k++) A[j][k] += x[i] ** (j + k);
    }
  }
  for (let j = 0; j < p; j++) A[j][j] += 1e-12;
  const M = A.map((r, i) => [...r, b[i]]);
  for (let col = 0; col < p; col++) {
    let piv = col;
    for (let r = col + 1; r < p; r++) if (Math.abs(M[r][col]) > Math.abs(M[piv][col])) piv = r;
    [M[col], M[piv]] = [M[piv], M[col]];
    const d = M[col][col] || 1e-12;
    for (let j = col; j <= p; j++) M[col][j] /= d;
    for (let r = 0; r < p; r++) {
      if (r === col) continue;
      const f = M[r][col];
      for (let j = col; j <= p; j++) M[r][j] -= f * M[col][j];
    }
  }
  return M.map((r) => r[p]);
}

export function renderSVGPlot(dataset, cfg, opts = {}) {
  const {
    xCol = null,
    yCol = null,
    groupCol = null,
    statResult = null,
    excludeOutliers = false,
    width = cfg.figWidth || 800,
    height = cfg.figHeight || 540,
    transparent = false,
  } = opts;

  const W = Math.max(360, Math.round(width));
  const H = Math.max(280, Math.round(height));
  const compact = W < 540 || H < 360;
  const fs = Math.max(9, (cfg.fontSize || 12) - (compact ? 2 : 0));
  const baseTh = THEMES[cfg.theme] || THEMES.publication_white;
  const bgOv = (cfg.bgColor || "").trim();
  const th = bgOv ? { ...baseTh, bg: bgOv, axBg: bgOv } : baseTh;
  const pal = PALETTES[cfg.palette] || PALETTES.okabe_ito;
  const cData = (cfg.dataColor || "").trim() || pal[0];
  const cFit = (cfg.fitColor || "").trim() || pal[1];
  const cErr = (cfg.errorColor || "").trim() || cData;
  const cCi = (cfg.ciColor || "").trim() || cFit;
  const cOut = (cfg.outlierColor || "").trim() || "#EF4444";
  const dAlpha = Math.max(0.05, Math.min(1, Number(cfg.dataAlpha ?? 0.9)));
  const lAlpha = Math.max(0.05, Math.min(1, Number(cfg.lineAlpha ?? 1.0)));
  const ciAlpha = Math.max(0, Math.min(0.85, Number(cfg.ciAlpha ?? 0.16)));
  const mRadius = Math.max(2, Math.min(12, Number(cfg.markerSize ?? 6) * 0.74));
  const lw = Math.max(0.5, Math.min(6, Number(cfg.lineWidth ?? 2.0)));
  const mShape = cfg.markerStyle || "o";
  const fitDash = dashAttr(cfg.fitLinestyle || "-");
  const gridDash = dashAttr(cfg.gridStyle || "--");
  const gridOp = Math.max(0.05, Math.min(1, Number(cfg.gridAlpha ?? 0.65))).toFixed(2);
  const errCap = Math.max(0, Math.min(12, Number(cfg.errorCapsize ?? 3.5) * 1.15));
  const errLw = Math.max(0.4, Math.min(4, Number(cfg.errorLinewidth ?? 1.1) * 1.15)).toFixed(1);
  const fontCss = (FONT_FAMILIES.find(([id]) => id === cfg.fontFamily) || FONT_FAMILIES[0])[2];

  const numCols = dataset.numericColumns();
  const names = dataset.colNames();
  const roleX = dataset.columnsWithRole("x");
  const roleY = dataset.columnsWithRole("y");
  const defX = xCol && names.includes(xCol) ? xCol : roleX[0] || numCols[0] || null;
  const defY = yCol && names.includes(yCol) ? yCol : roleY[0] || numCols[1] || defX;

  let groups = {};
  if (statResult?.plotPayload?.cellGroups) {
    groups = statResult.plotPayload.cellGroups;
  } else if (groupCol && names.includes(groupCol) && defY) {
    groups = dataset.extractGroups({ xCol: defX, groupCol, valueCol: defY, excludeOutliers });
  } else {
    groups = dataset.extractGroups({ xCol: defX, excludeOutliers });
  }

  const els = [];
  const defs = [];
  const legendItems = []; // { label, color, style: 'line'|'dash'|'dot'|'dotline'|'box' }

  // Header & Title measurement
  const titleStr = (cfg.title || "").trim() || dataset.name;
  const hasSubtitle = Boolean((cfg.subtitle || "").trim());
  const titleY = compact ? 22 : 28;
  const subY = titleY + fs + 6;

  // We collect legend items during layout prep or reserve space cleanly above plot
  const contentEls = [];
  const ctype = cfg.chartType;

  const wantResiduals = ctype === "scatter" && cfg.showResiduals && (cfg.showFitLine !== false) && cfg.fitType !== "none";

  // Helper to build axes & ticks inside a box
  function buildLinearScale(minV, maxV, px0, px1, isLog = false) {
    if (isLog && minV > 0 && maxV > 0) {
      const l0 = Math.log10(minV), l1 = Math.log10(maxV);
      const span = Math.max(1e-6, l1 - l0);
      return (v) => px0 + ((Math.log10(Math.max(minV * 0.5, v)) - l0) / span) * (px1 - px0);
    }
    const span = Math.max(1e-9, maxV - minV);
    return (v) => px0 + ((v - minV) / span) * (px1 - px0);
  }

  // Reserve clean top header space (will place legend strip cleanly above axes)
  const needsLegendEstimate = ctype === "scatter" || ctype === "line" || ctype === "histogram" || ctype === "qq" || ctype === "bar_contingency" || ctype === "power_curve";
  const legendRowsEst = ctype === "scatter" && cfg.showIbGradients ? 2 : (needsLegendEstimate ? 1 : 0);
  const topPad = (hasSubtitle ? subY + 12 : titleY + 14) + legendRowsEst * (fs + 10) + 8;
  const bottomPad = compact ? 48 : 56;
  const leftPad = ctype === "tukey_ci" ? Math.min(180, Math.round(W * 0.28)) : (ctype === "heatmap" ? Math.min(130, Math.round(W * 0.2)) : (compact ? 58 : 72));
  const rightPad = ctype === "heatmap" ? 76 : (compact ? 18 : 26);

  const plotL = leftPad;
  const plotR = W - rightPad;
  const plotW = Math.max(120, plotR - plotL);
  const fullPlotH = Math.max(110, H - topPad - bottomPad);
  const plotT = topPad;
  const plotB = wantResiduals ? plotT + Math.round(fullPlotH * 0.72) : plotT + fullPlotH;
  const plotH = plotB - plotT;
  const resT = plotB + 16;
  const resB = plotT + fullPlotH;

  function drawAxesFrame(l, t, r, b, xTicks, yTicks, sx, sy, xTitle, yTitle, showXLabels = true) {
    contentEls.push(`<rect x="${l}" y="${t}" width="${r - l}" height="${b - t}" fill="${th.axBg}"/>`);
    if (cfg.showGrid) {
      for (const xt of xTicks) {
        const px = sx(xt);
        if (px >= l - 1 && px <= r + 1) {
          contentEls.push(`<line x1="${px.toFixed(1)}" y1="${t}" x2="${px.toFixed(1)}" y2="${b}" stroke="${th.grid}" stroke-opacity="${gridOp}"${gridDash} stroke-width="0.9"/>`);
        }
      }
      for (const yt of yTicks) {
        const py = sy(yt);
        if (py >= t - 1 && py <= b + 1) {
          contentEls.push(`<line x1="${l}" y1="${py.toFixed(1)}" x2="${r}" y2="${py.toFixed(1)}" stroke="${th.grid}" stroke-opacity="${gridOp}"${gridDash} stroke-width="0.9"/>`);
        }
      }
    }
    // Spines (left & bottom by default; full box frame if showBoxFrame is enabled)
    contentEls.push(`<line x1="${l}" y1="${b}" x2="${r}" y2="${b}" stroke="${th.spine}" stroke-width="1.4"/>`);
    contentEls.push(`<line x1="${l}" y1="${t}" x2="${l}" y2="${b}" stroke="${th.spine}" stroke-width="1.4"/>`);
    if (cfg.showBoxFrame) {
      contentEls.push(`<line x1="${l}" y1="${t}" x2="${r}" y2="${t}" stroke="${th.spine}" stroke-width="1.2"/>`);
      contentEls.push(`<line x1="${r}" y1="${t}" x2="${r}" y2="${b}" stroke="${th.spine}" stroke-width="1.2"/>`);
    }

    // X ticks
    for (const xt of xTicks) {
      const px = sx(xt);
      if (px < l - 2 || px > r + 2) continue;
      contentEls.push(`<line x1="${px.toFixed(1)}" y1="${b}" x2="${px.toFixed(1)}" y2="${b + 5}" stroke="${th.spine}" stroke-width="1.1"/>`);
      if (showXLabels) {
        contentEls.push(`<text x="${px.toFixed(1)}" y="${b + fs + 7}" text-anchor="middle" fill="${th.fg}" font-size="${fs - 1}">${escXml(formatTick(xt))}</text>`);
      }
    }
    // Y ticks
    for (const yt of yTicks) {
      const py = sy(yt);
      if (py < t - 2 || py > b + 2) continue;
      contentEls.push(`<line x1="${l - 5}" y1="${py.toFixed(1)}" x2="${l}" y2="${py.toFixed(1)}" stroke="${th.spine}" stroke-width="1.1"/>`);
      contentEls.push(`<text x="${l - 9}" y="${(py + (fs - 1) * 0.35).toFixed(1)}" text-anchor="end" fill="${th.fg}" font-size="${fs - 1}">${escXml(formatTick(yt))}</text>`);
    }
    if (xTitle) {
      contentEls.push(`<text x="${((l + r) / 2).toFixed(1)}" y="${b + fs * 2 + 16}" text-anchor="middle" fill="${th.fg}" font-size="${fs}" font-weight="600">${escXml(xTitle)}</text>`);
    }
    if (yTitle) {
      const cy = (t + b) / 2;
      contentEls.push(`<text x="${Math.max(15, l - 48)}" y="${cy.toFixed(1)}" text-anchor="middle" fill="${th.fg}" font-size="${fs}" font-weight="600" transform="rotate(-90 ${Math.max(15, l - 48)} ${cy.toFixed(1)})">${escXml(yTitle)}</text>`);
    }
  }

  function drawEmptyNotice(msg) {
    contentEls.push(`<rect x="${plotL}" y="${plotT}" width="${plotW}" height="${plotH}" fill="${th.axBg}" stroke="${th.grid}"/>`);
    contentEls.push(`<text x="${plotL + plotW / 2}" y="${plotT + plotH / 2}" text-anchor="middle" fill="${th.muted}" font-size="${fs}">${escXml(msg)}</text>`);
  }

  // ---- 1. SCATTER & LINE (Single XY, Multi-Series, Live Trials, Grouped XY) -
  if (ctype === "scatter" || ctype === "line") {
    const trialCols = dataset.columnsWithRole("trial").filter((c) => c !== defX && names.includes(c));
    const seriesCols = dataset.columnsWithRole("series").filter((c) => c !== defX && names.includes(c));
    const linX = cfg.linearizeX || "none";
    const linY = cfg.linearizeY || "none";
    const linXPow = Number(cfg.linearizeXPower ?? 2.0) || 2.0;
    const linYPow = Number(cfg.linearizeYPower ?? 2.0) || 2.0;
    const uncProp = cfg.uncPropMethod || "calculus";
    const linActive = linX !== "none" || linY !== "none";

    const linearTrendlineXBounds = (rawMin, rawMax, isLog) => {
      if (isLog) {
        const lo = rawMin > 0 ? Math.max(1e-9, rawMin * 0.82) : 1e-3;
        const hi = Math.max(lo * 2, rawMax * 1.18);
        return [lo, hi];
      }
      const rawSpan = rawMax - rawMin;
      const span = rawSpan > 1e-9 ? rawSpan : Math.max(1.0, Math.abs(rawMin) * 0.2);
      const padLeft = 0.08 * span;
      let xRight = rawMax + 0.14 * span;
      let xLeft;
      if (rawMin >= 0.06 * span && rawMin <= 2.0 * span) {
        xLeft = 0;
      } else if (rawMin >= 0 && rawMin < 0.06 * span) {
        xLeft = -padLeft;
      } else {
        xLeft = rawMin - padLeft;
      }
      if (rawMax <= 0 && Math.abs(rawMax) <= 2.0 * span) xRight = Math.max(0.08 * span, xRight);
      return [xLeft, xRight];
    };

    // Helper for multi-series / grouped XY rendering
    const renderMultiSeries = (seriesList, xMetaObj, yAxisFallback) => {
      const allX = seriesList.flatMap((s) => s.xs);
      const allY = seriesList.flatMap((s) => s.ys);
      if (!allX.length) {
        drawEmptyNotice("No complete numeric X/Series rows found");
        return;
      }
      const rawXMin = Math.min(...allX), rawXMax = Math.max(...allX);
      let yMin = Math.min(...allY), yMax = Math.max(...allY);
      const xSpan = rawXMax - rawXMin > 1e-9 ? rawXMax - rawXMin : Math.max(1.0, Math.abs(rawXMin) * 0.2);
      const ySpan = yMax - yMin > 1e-9 ? yMax - yMin : Math.max(1.0, Math.abs(yMin) * 0.2);
      const wantMultiLin = ctype === "scatter" && (cfg.showFitLine !== false) && cfg.fitType === "linear";
      let xMin, xMax;
      if (wantMultiLin) {
        [xMin, xMax] = linearTrendlineXBounds(rawXMin, rawXMax, cfg.logX);
      } else {
        xMin = rawXMin - xSpan * 0.08;
        xMax = rawXMax + xSpan * 0.08;
      }
      yMin -= ySpan * 0.08; yMax += ySpan * 0.1;

      const xTicks = niceTicks(xMin, xMax, compact ? 5 : 7);
      const yTicks = niceTicks(yMin, yMax, compact ? 5 : 6);
      const xDomMin = wantMultiLin ? xMin : Math.min(xMin, xTicks[0]);
      const xDomMax = wantMultiLin ? Math.max(xMax, xTicks[xTicks.length - 1]) : Math.max(xMax, xTicks[xTicks.length - 1]);
      const sx = buildLinearScale(xDomMin, xDomMax, plotL, plotR, cfg.logX);
      const sy = buildLinearScale(Math.min(yMin, yTicks[0]), Math.max(yMax, yTicks[yTicks.length - 1]), plotB, plotT, cfg.logY);
      const xTitle = resolveAxisTitle(cfg, "x", xMetaObj);
      const yTitle = cfg.yLabel.trim() ? resolveAxisTitle(cfg, "y", yAxisFallback) : (yAxisFallback?.name ? resolveAxisTitle(cfg, "y", yAxisFallback) : "Value");
      drawAxesFrame(plotL, plotT, plotR, plotB, xTicks, yTicks, sx, sy, xTitle, yTitle, true);
      defs.push(`<clipPath id="plot-clip"><rect x="${plotL}" y="${plotT}" width="${plotW}" height="${plotH}"/></clipPath>`);
      const clipEls = [];
      seriesList.forEach((ser, si) => {
        const col = pal[si % pal.length];
        if (ctype === "line" && ser.xs.length > 1) {
          const pts = ser.xs.map((x, i) => `${sx(x).toFixed(1)},${sy(ser.ys[i]).toFixed(1)}`).join(" ");
          clipEls.push(`<polyline points="${pts}" fill="none" stroke="${col}" stroke-width="2.2"/>`);
        }
        if (wantMultiLin && ser.xs.length >= 3) {
          const lin = linRegressCore(ser.xs, ser.ys);
          clipEls.push(`<line x1="${sx(xDomMin).toFixed(1)}" y1="${sy(lin.slope * xDomMin + lin.intercept).toFixed(1)}" x2="${sx(xDomMax).toFixed(1)}" y2="${sy(lin.slope * xDomMax + lin.intercept).toFixed(1)}" stroke="${col}" stroke-width="1.5" stroke-dasharray="5,3" opacity="0.8"/>`);
        }
        ser.xs.forEach((x, i) => {
          const tip = `${ser.label} | ${defX}: ${fmtNum(x, 4)}, Y: ${fmtNum(ser.ys[i], 4)}`;
          clipEls.push(`<circle class="sl-pt" data-tip="${escXml(tip)}" cx="${sx(x).toFixed(1)}" cy="${sy(ser.ys[i]).toFixed(1)}" r="4.3" fill="${col}" stroke="${th.axBg}" stroke-width="1.1"/>`);
        });
        legendItems.push({ label: ser.label, color: col, style: ctype === "line" ? "dotline" : "dotline" });
      });
      contentEls.push(`<g clip-path="url(#plot-clip)">${clipEls.join("")}</g>`);
    };

    // Case 1A: Multi-Series Wide (1 X + multiple Y/Series columns)
    if (defX && seriesCols.length > 0) {
      const xMeta = dataset.getMeta(defX);
      const yList = [];
      const defYMeta = defY ? dataset.getMeta(defY) : null;
      if (defY && defY !== defX && !seriesCols.includes(defY) && !["ignore", "x_err", "y_err", "group"].includes(defYMeta?.role)) {
        yList.push(defY);
      }
      yList.push(...seriesCols);
      const seriesList = yList.map((scol) => {
        const pairedS = dataset.pairedNumericColumns([defX, scol], { excludeOutliers });
        let xvS = pairedS[defX] || [], yvS = pairedS[scol] || [];
        if (linActive && xvS.length > 0) {
          const lxyS = linearizeXYArrays(xvS, yvS, { xTransform: linX, yTransform: linY, xPower: linXPow, yPower: linYPow, uncMethod: uncProp });
          xvS = lxyS.x; yvS = lxyS.y;
        }
        const ord = xvS.map((_, i) => i).sort((a, b) => xvS[a] - xvS[b]);
        return { label: scol, xs: ord.map((i) => xvS[i]), ys: ord.map((i) => yvS[i]) };
      }).filter((s) => s.xs.length > 0);
      const xMetaDisp = linActive ? formatTransformedMeta(xMeta, linX, linXPow, defX) : xMeta;
      const yMetaDisp = linActive ? formatTransformedMeta({ name: "Value", unit: "" }, linY, linYPow, "Value") : { name: "Value", unit: "", uncertainty: "", uncertainty_mode: "none" };
      renderMultiSeries(seriesList, xMetaDisp, yMetaDisp);
    }
    // Case 1B: Long-Format Grouped XY (X + Y + categorical Group column)
    else if (defX && defY && groupCol && names.includes(groupCol) && groupCol !== defX && groupCol !== defY && trialCols.length === 0) {
      const xMeta = dataset.getMeta(defX);
      const yMeta = dataset.getMeta(defY);
      const xi = dataset.colIndex(defX), yi = dataset.colIndex(defY), gi = dataset.colIndex(groupCol);
      const buckets = new Map();
      for (const row of dataset.rows) {
        const gval = (row[gi] || "").trim();
        const xv = tryParseFloat(row[xi]), yv = tryParseFloat(row[yi]);
        if (gval && xv !== null && yv !== null) {
          if (!buckets.has(gval)) buckets.set(gval, { xs: [], ys: [] });
          buckets.get(gval).xs.push(xv);
          buckets.get(gval).ys.push(yv);
        }
      }
      const seriesList = [...buckets.entries()].map(([label, d]) => {
        let gxs = d.xs, gys = d.ys;
        if (linActive && gxs.length > 0) {
          const lxyG = linearizeXYArrays(gxs, gys, { xTransform: linX, yTransform: linY, xPower: linXPow, yPower: linYPow, uncMethod: uncProp });
          gxs = lxyG.x; gys = lxyG.y;
        }
        const ord = gxs.map((_, i) => i).sort((a, b) => gxs[a] - gxs[b]);
        return { label, xs: ord.map((i) => gxs[i]), ys: ord.map((i) => gys[i]) };
      }).filter((s) => s.xs.length > 0);
      const xMetaDisp = linActive ? formatTransformedMeta(xMeta, linX, linXPow, defX) : xMeta;
      const yMetaDisp = linActive ? formatTransformedMeta(yMeta, linY, linYPow, defY) : yMeta;
      renderMultiSeries(seriesList, xMetaDisp, yMetaDisp);
    }
    // Case 1C: Standard Single XY OR Live Aggregated Replicate Trials
    else if (!defX || (!defY && trialCols.length === 0)) {
      drawEmptyNotice("Select numeric X and Y columns to plot");
    } else {
      let xMeta = dataset.getMeta(defX);
      const usingTrials = trialCols.length >= 2;
      let xv = [], yv = [], xerr = null, yerr = null, rawTrials = [];
      let yMeta = defY ? dataset.getMeta(defY) : null;

      if (usingTrials) {
        const errMode = ["none", "sd", "sem", "ci95", "half_range"].includes(cfg.yErrSource) ? cfg.yErrSource : "sd";
        const xi = dataset.colIndex(defX);
        const tIdxs = trialCols.map((c) => dataset.colIndex(c));
        const trialErrs = [];
        for (const row of dataset.rows) {
          const xVal = tryParseFloat(row[xi]);
          if (xVal === null) continue;
          const clean = tIdxs.map((ti) => tryParseFloat(row[ti])).filter((v) => v !== null);
          if (!clean.length) continue;
          xv.push(xVal);
          yv.push(mean(clean));
          rawTrials.push(clean);
          trialErrs.push(groupErr(clean, errMode));
        }
        yMeta = { name: `Mean (${trialCols.length} Trials)`, unit: dataset.getMeta(trialCols[0])?.unit || "", uncertainty: "", uncertainty_mode: "none" };
        const xErrPaired = cfg.xErrSource === "column" && cfg.xErrCol && names.includes(cfg.xErrCol)
          ? dataset.pairedNumericColumns([defX, cfg.xErrCol])[cfg.xErrCol]
          : null;
        xerr = resolveXYError(xv, cfg.xErrSource, xErrPaired, cfg.xUncertainty, cfg.xUncertaintyMode, xMeta);
        yerr = errMode !== "none" ? trialErrs : null;
      } else {
        const colsNeed = [defX, defY];
        if (cfg.xErrSource === "column" && cfg.xErrCol && names.includes(cfg.xErrCol)) colsNeed.push(cfg.xErrCol);
        if (cfg.yErrSource === "column" && cfg.yErrCol && names.includes(cfg.yErrCol)) colsNeed.push(cfg.yErrCol);
        const paired = dataset.pairedNumericColumns([...new Set(colsNeed)], { excludeOutliers });
        xv = paired[defX] || [];
        yv = paired[defY] || [];
        xerr = resolveXYError(xv, cfg.xErrSource, paired[cfg.xErrCol], cfg.xUncertainty, cfg.xUncertaintyMode, xMeta);
        yerr = resolveXYError(yv, cfg.yErrSource, paired[cfg.yErrCol], cfg.yUncertainty, cfg.yUncertaintyMode, yMeta);
      }

      let droppedLin = 0;
      if (linActive && xv.length > 0) {
        const lxy = linearizeXYArrays(xv, yv, {
          xTransform: linX,
          yTransform: linY,
          xPower: linXPow,
          yPower: linYPow,
          dx: xerr,
          dy: yerr,
          xMeta,
          yMeta,
          uncMethod: uncProp,
        });
        xv = lxy.x; yv = lxy.y;
        xerr = lxy.dx; yerr = lxy.dy;
        xMeta = lxy.xMeta; yMeta = lxy.yMeta;
        droppedLin = lxy.droppedCount;
        if (usingTrials) rawTrials = [];
      }

      if (!xv.length) {
        drawEmptyNotice(linActive ? "No valid in-domain points after linearization transform" : "No complete numeric X/Y rows found");
      } else {
        const order = xv.map((_, i) => i).sort((a, b) => xv[a] - xv[b]);
        const xs = order.map((i) => xv[i]);
        const ys = order.map((i) => yv[i]);
        const xes = xerr && xerr.length === xv.length ? order.map((i) => xerr[i]) : null;
        const yes = yerr && yerr.length === xv.length ? order.map((i) => yerr[i]) : null;
        const sortedRawTrials = usingTrials ? order.map((i) => rawTrials[i]) : [];

        const showXErr = cfg.showErrorBars !== false && cfg.showXErrorBars !== false;
        const showYErr = cfg.showErrorBars !== false && cfg.showYErrorBars !== false;
        const xesDraw = showXErr ? xes : null;
        const yesDraw = showYErr ? yes : null;
        const rawXMin = Math.min(...xs.map((v, i) => v - (xesDraw ? xesDraw[i] : 0)));
        const rawXMax = Math.max(...xs.map((v, i) => v + (xesDraw ? xesDraw[i] : 0)));
        let yMin = Math.min(...ys.map((v, i) => v - (yesDraw ? yesDraw[i] : 0)));
        let yMax = Math.max(...ys.map((v, i) => v + (yesDraw ? yesDraw[i] : 0)));
        if (usingTrials && cfg.showJitter && sortedRawTrials.length) {
          const flatT = sortedRawTrials.flat();
          if (flatT.length) {
            yMin = Math.min(yMin, ...flatT);
            yMax = Math.max(yMax, ...flatT);
          }
        }
        const xSpan = rawXMax - rawXMin > 1e-9 ? rawXMax - rawXMin : Math.max(1.0, Math.abs(rawXMin) * 0.2);
        const ySpanData = yMax - yMin > 1e-9 ? yMax - yMin : Math.max(1.0, Math.abs(yMin) * 0.2);
        const hasLinearExt = ctype === "scatter" && (
          ((cfg.showFitLine !== false) && cfg.fitType === "linear" && xs.length >= 3) ||
          (cfg.showIbGradients && xs.length >= 2)
        );
        let xMin, xMax;
        if (hasLinearExt) {
          [xMin, xMax] = linearTrendlineXBounds(rawXMin, rawXMax, cfg.logX);
          if (xMin <= 0 && 0 <= xMax) {
            const yLoOrig = yMin, yHiOrig = yMax;
            const considerIntercept = (yb) => {
              if (Number.isFinite(yb) && (Math.abs(yb - yLoOrig) <= 2.0 * ySpanData || Math.abs(yb - yHiOrig) <= 2.0 * ySpanData)) {
                yMin = Math.min(yMin, yb);
                yMax = Math.max(yMax, yb);
              }
            };
            if ((cfg.showFitLine !== false) && cfg.fitType === "linear" && xs.length >= 3) {
              try { considerIntercept(linRegressCore(xs, ys).intercept); } catch (_) {}
            }
            if (cfg.showIbGradients && xs.length >= 2) {
              try {
                const gPre = computeIBGradients(xs, ys, xesDraw || 0, yesDraw || 0);
                considerIntercept(gPre.bBest);
                considerIntercept(gPre.bMax);
                considerIntercept(gPre.bMin);
              } catch (_) {}
            }
          }
        } else {
          xMin = rawXMin - xSpan * 0.08;
          xMax = rawXMax + xSpan * 0.08;
        }
        const ySpan = yMax - yMin > 1e-9 ? yMax - yMin : Math.max(1.0, Math.abs(yMin) * 0.2);
        yMin -= ySpan * 0.08; yMax += ySpan * 0.1;

        const xTicks = niceTicks(xMin, xMax, compact ? 5 : 7);
        const yTicks = niceTicks(yMin, yMax, compact ? 5 : 6);
        const xDomMin = hasLinearExt ? xMin : Math.min(xMin, xTicks[0]);
        const xDomMax = hasLinearExt ? Math.max(xMax, xTicks[xTicks.length - 1]) : Math.max(xMax, xTicks[xTicks.length - 1]);
        const sx = buildLinearScale(xDomMin, xDomMax, plotL, plotR, cfg.logX);
        const sy = buildLinearScale(Math.min(yMin, yTicks[0]), Math.max(yMax, yTicks[yTicks.length - 1]), plotB, plotT, cfg.logY);

        const xTitle = resolveAxisTitle(cfg, "x", xMeta);
        const yTitle = resolveAxisTitle(cfg, "y", yMeta);
        drawAxesFrame(plotL, plotT, plotR, plotB, xTicks, yTicks, sx, sy, wantResiduals ? "" : xTitle, yTitle, !wantResiduals);

        defs.push(`<clipPath id="plot-clip"><rect x="${plotL}" y="${plotT}" width="${plotW}" height="${plotH}"/></clipPath>`);
        const clipEls = [];
        const annotLines = [];
        let residVals = null;

        // Subtle individual trial dots behind Mean ± Error when plotting live trials
        if (usingTrials && cfg.showJitter && sortedRawTrials.length) {
          sortedRawTrials.forEach((arrT, idx) => {
            const cx = sx(xs[idx]);
            arrT.forEach((tv, ti) => {
              clipEls.push(`<circle class="sl-pt" data-tip="${escXml(`Trial ${ti + 1}: ${fmtNum(tv, 4)}`)}" cx="${cx.toFixed(1)}" cy="${sy(tv).toFixed(1)}" r="${Math.max(2, mRadius * 0.62).toFixed(1)}" fill="${cData}" opacity="${Math.max(0.12, dAlpha * 0.35).toFixed(2)}"/>`);
            });
          });
          legendItems.push({ label: "Individual Trials", color: cData, style: "dot" });
        }

        // Curve fit + 95% CI band
        if (ctype === "scatter" && (cfg.showFitLine !== false) && cfg.fitType !== "none" && xs.length >= 3) {
          const gx0 = cfg.fitType === "linear" ? xDomMin : xs[0];
          const gx1 = cfg.fitType === "linear" ? xDomMax : xs[xs.length - 1];
          const xGrid = Array.from({ length: 120 }, (_, i) => gx0 + ((gx1 - gx0) * i) / 119);
          let yHat = null, yGrid = null;
          try {
            if (cfg.fitType === "linear") {
              const lin = linRegressCore(xs, ys);
              yHat = xs.map((v) => lin.slope * v + lin.intercept);
              yGrid = xGrid.map((v) => lin.slope * v + lin.intercept);
              if (linActive) {
                const [linEq, origEq] = formatLinearizedEquations(lin.slope, lin.intercept, linX, linY, linXPow, linYPow);
                annotLines.push(linEq);
                if (origEq !== linEq) annotLines.push(`(${origEq})`);
              } else {
                const sign = lin.intercept < 0 ? "−" : "+";
                annotLines.push(`y = ${fmtNum(lin.slope, 4)}x ${sign} ${fmtNum(Math.abs(lin.intercept), 4)}`);
              }
              annotLines.push(`r = ${fmtNum(lin.r, 4)}, R² = ${fmtNum(lin.r2, 4)}, ${fmtPEq(lin.p)}`);
              if (droppedLin > 0) annotLines.push(`(${droppedLin} out-of-domain pt${droppedLin > 1 ? "s" : ""} omitted)`);
              if (cfg.showCiBand && xs.length > 2 && lin.sxx > 0) {
                const seY = Math.sqrt(lin.sse / (xs.length - 2));
                const tc = tPpf(0.975, xs.length - 2);
                const mx = mean(xs);
                const upper = xGrid.map((xg, i) => `${sx(xg).toFixed(1)},${sy(yGrid[i] + tc * seY * Math.sqrt(1 / xs.length + ((xg - mx) ** 2) / lin.sxx)).toFixed(1)}`);
                const lower = [...xGrid].reverse().map((xg, ri) => {
                  const i = xGrid.length - 1 - ri;
                  return `${sx(xg).toFixed(1)},${sy(yGrid[i] - tc * seY * Math.sqrt(1 / xs.length + ((xg - mx) ** 2) / lin.sxx)).toFixed(1)}`;
                });
                clipEls.push(`<polygon points="${upper.concat(lower).join(" ")}" fill="${cCi}" fill-opacity="${ciAlpha.toFixed(2)}"/>`);
                legendItems.push({ label: "95% CI Band", color: cCi, style: "box" });
              }
            } else if (cfg.fitType === "poly2" || cfg.fitType === "poly3") {
              const deg = cfg.fitType === "poly2" ? 2 : 3;
              if (xs.length > deg) {
                const c = solvePolyFit(xs, ys, deg);
                const evalP = (v) => c.reduce((s, ci, p) => s + ci * v ** p, 0);
                yHat = xs.map(evalP);
                yGrid = xGrid.map(evalP);
                const ssRes = ys.reduce((s, v, i) => s + (v - yHat[i]) ** 2, 0);
                const my = mean(ys), ssTot = ys.reduce((s, v) => s + (v - my) ** 2, 0);
                annotLines.push(`Polynomial (deg ${deg}): R² = ${fmtNum(ssTot > 0 ? 1 - ssRes / ssTot : 1, 4)}`);
              }
            } else if (cfg.fitType === "exponential" && ys.every((v) => v > 0)) {
              const lin = linRegressCore(xs, ys.map(Math.log));
              const a = Math.exp(lin.intercept), b = lin.slope;
              yHat = xs.map((v) => a * Math.exp(b * v));
              yGrid = xGrid.map((v) => a * Math.exp(b * v));
              const ssRes = ys.reduce((s, v, i) => s + (v - yHat[i]) ** 2, 0), my = mean(ys), ssTot = ys.reduce((s, v) => s + (v - my) ** 2, 0);
              annotLines.push(`y = ${fmtNum(a, 3)}·e^(${fmtNum(b, 3)}x), R² = ${fmtNum(1 - ssRes / Math.max(1e-12, ssTot), 4)}`);
            } else if (cfg.fitType === "power" && xs.every((v) => v > 0) && ys.every((v) => v > 0)) {
              const lin = linRegressCore(xs.map(Math.log), ys.map(Math.log));
              const a = Math.exp(lin.intercept), b = lin.slope;
              yHat = xs.map((v) => a * v ** b);
              yGrid = xGrid.map((v) => a * v ** b);
              const ssRes = ys.reduce((s, v, i) => s + (v - yHat[i]) ** 2, 0), my = mean(ys), ssTot = ys.reduce((s, v) => s + (v - my) ** 2, 0);
              annotLines.push(`y = ${fmtNum(a, 3)}·x^(${fmtNum(b, 3)}), R² = ${fmtNum(1 - ssRes / Math.max(1e-12, ssTot), 4)}`);
            } else if (cfg.fitType === "logarithmic" && xs.every((v) => v > 0)) {
              const lin = linRegressCore(xs.map(Math.log), ys);
              yHat = xs.map((v) => lin.slope * Math.log(v) + lin.intercept);
              yGrid = xGrid.map((v) => lin.slope * Math.log(v) + lin.intercept);
              const ssRes = ys.reduce((s, v, i) => s + (v - yHat[i]) ** 2, 0), my = mean(ys), ssTot = ys.reduce((s, v) => s + (v - my) ** 2, 0);
              annotLines.push(`y = ${fmtNum(lin.slope, 3)}·ln(x) ${lin.intercept < 0 ? "−" : "+"} ${fmtNum(Math.abs(lin.intercept), 3)}, R² = ${fmtNum(1 - ssRes / Math.max(1e-12, ssTot), 4)}`);
            }
            if (yGrid) {
              const pts = xGrid.map((xg, i) => `${sx(xg).toFixed(1)},${sy(yGrid[i]).toFixed(1)}`).join(" ");
              clipEls.push(`<polyline points="${pts}" fill="none" stroke="${cFit}" stroke-width="${lw.toFixed(1)}" stroke-opacity="${lAlpha.toFixed(2)}"${fitDash}/>`);
              legendItems.push({ label: `Best Fit (${cfg.fitType})`, color: cFit, style: "line" });
            }
            if (yHat) residVals = ys.map((v, i) => v - yHat[i]);
          } catch (_) {}
        }

        // IB Max/Min Gradients
        if (cfg.showIbGradients && xs.length >= 2) {
          const g = computeIBGradients(xs, ys, xesDraw || 0, yesDraw || 0);
          const x0 = xDomMin, x1 = xDomMax;
          if (cfg.showFitLine === false || cfg.fitType === "none") {
            clipEls.push(`<line x1="${sx(x0).toFixed(1)}" y1="${sy(g.mBest * x0 + g.bBest).toFixed(1)}" x2="${sx(x1).toFixed(1)}" y2="${sy(g.mBest * x1 + g.bBest).toFixed(1)}" stroke="${cFit}" stroke-width="${lw.toFixed(1)}" stroke-opacity="${lAlpha.toFixed(2)}"${fitDash}/>`);
            legendItems.push({ label: "Best-Fit Line", color: cFit, style: "line" });
          }
          clipEls.push(`<line x1="${sx(x0).toFixed(1)}" y1="${sy(g.mMax * x0 + g.bMax).toFixed(1)}" x2="${sx(x1).toFixed(1)}" y2="${sy(g.mMax * x1 + g.bMax).toFixed(1)}" stroke="${pal[3]}" stroke-width="${Math.max(1, lw * 0.78).toFixed(1)}" stroke-opacity="${lAlpha.toFixed(2)}" stroke-dasharray="6,4"/>`);
          clipEls.push(`<line x1="${sx(x0).toFixed(1)}" y1="${sy(g.mMin * x0 + g.bMin).toFixed(1)}" x2="${sx(x1).toFixed(1)}" y2="${sy(g.mMin * x1 + g.bMin).toFixed(1)}" stroke="${pal[2]}" stroke-width="${Math.max(1, lw * 0.78).toFixed(1)}" stroke-opacity="${lAlpha.toFixed(2)}" stroke-dasharray="2,3"/>`);
          legendItems.push({ label: `Max Gradient (${fmtNum(g.mMax, 3)})`, color: pal[3], style: "dash" });
          legendItems.push({ label: `Min Gradient (${fmtNum(g.mMin, 3)})`, color: pal[2], style: "dot" });
          annotLines.push(`m = ${fmtNum(g.mBest, 3)} ± ${fmtNum(g.dm, 3)} (${fmtNum(g.pctDm, 1)}%)`);
          annotLines.push(`b = ${fmtNum(g.bBest, 3)} ± ${fmtNum(g.db, 3)}`);
        }

        // Connected line if line plot
        if (ctype === "line" && (!usingTrials || cfg.showMean !== false)) {
          const pts = xs.map((x, i) => `${sx(x).toFixed(1)},${sy(ys[i]).toFixed(1)}`).join(" ");
          clipEls.push(`<polyline points="${pts}" fill="none" stroke="${cData}" stroke-width="${lw.toFixed(1)}" stroke-opacity="${lAlpha.toFixed(2)}"/>`);
        }

        // Error bars + Data points (with hover data attributes)
        const outMask = cfg.highlightOutliers && !excludeOutliers && ys.length >= 4
          ? detectOutliersMask(ys).map((o, i) => o || detectOutliersMask(xs)[i])
          : ys.map(() => false);
        if (!usingTrials || cfg.showMean !== false) {
          for (let i = 0; i < xs.length; i++) {
            const cx = sx(xs[i]), cy = sy(ys[i]);
            if (xesDraw && xesDraw[i] > 0) {
              const lx = sx(xs[i] - xesDraw[i]), rx = sx(xs[i] + xesDraw[i]);
              clipEls.push(`<line x1="${lx.toFixed(1)}" y1="${cy.toFixed(1)}" x2="${rx.toFixed(1)}" y2="${cy.toFixed(1)}" stroke="${cErr}" stroke-width="${errLw}"/>`);
              if (errCap > 0) {
                clipEls.push(`<line x1="${lx.toFixed(1)}" y1="${(cy - errCap).toFixed(1)}" x2="${lx.toFixed(1)}" y2="${(cy + errCap).toFixed(1)}" stroke="${cErr}" stroke-width="${errLw}"/>`);
                clipEls.push(`<line x1="${rx.toFixed(1)}" y1="${(cy - errCap).toFixed(1)}" x2="${rx.toFixed(1)}" y2="${(cy + errCap).toFixed(1)}" stroke="${cErr}" stroke-width="${errLw}"/>`);
              }
            }
            if (yesDraw && yesDraw[i] > 0) {
              const ty = sy(ys[i] + yesDraw[i]), by = sy(ys[i] - yesDraw[i]);
              clipEls.push(`<line x1="${cx.toFixed(1)}" y1="${ty.toFixed(1)}" x2="${cx.toFixed(1)}" y2="${by.toFixed(1)}" stroke="${cErr}" stroke-width="${errLw}"/>`);
              if (errCap > 0) {
                clipEls.push(`<line x1="${(cx - errCap).toFixed(1)}" y1="${ty.toFixed(1)}" x2="${(cx + errCap).toFixed(1)}" y2="${ty.toFixed(1)}" stroke="${cErr}" stroke-width="${errLw}"/>`);
                clipEls.push(`<line x1="${(cx - errCap).toFixed(1)}" y1="${by.toFixed(1)}" x2="${(cx + errCap).toFixed(1)}" y2="${by.toFixed(1)}" stroke="${cErr}" stroke-width="${errLw}"/>`);
              }
            }
            const tip = `${xMeta?.name || defX}: ${fmtNum(xs[i], 4)}${xesDraw ? ` ± ${fmtNum(xesDraw[i], 3)}` : ""} | ${yMeta?.name || defY}: ${fmtNum(ys[i], 4)}${yesDraw ? ` ± ${fmtNum(yesDraw[i], 3)}` : ""}`;
            clipEls.push(svgMarker(mShape, cx, cy, mRadius, cData, th.axBg, "1.2", dAlpha, ` data-tip="${escXml(tip)}"`));
            if (outMask[i]) {
              clipEls.push(`<circle cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" r="${(mRadius + 3.5).toFixed(1)}" fill="none" stroke="${cOut}" stroke-width="1.8"/>`);
            }
          }
          legendItems.push({ label: usingTrials ? (yMeta?.name || "Mean") : (ctype === "line" ? (yMeta?.name || "Series") : (linActive ? "Linearized Data" : "Measured Data")), color: cData, style: "dotline" });
        }

        contentEls.push(`<g clip-path="url(#plot-clip)">${clipEls.join("")}</g>`);

        // Equation / Stats box cleanly placed in emptiest corner (zero legend collision!)
        if (cfg.showEquationBox && annotLines.length) {
          const rising = xs.length < 2 || ys[ys.length - 1] >= ys[0];
          const boxFs = Math.max(9, fs - 1.5);
          const lineH = boxFs + 5;
          const maxLen = Math.max(...annotLines.map((l) => l.length));
          const boxW = Math.min(plotW * 0.56, Math.max(145, maxLen * boxFs * 0.56 + 20));
          const boxH = annotLines.length * lineH + 14;
          const bx = rising ? plotL + 12 : plotR - boxW - 12;
          const by = plotT + 10;
          contentEls.push(`<rect x="${bx.toFixed(1)}" y="${by.toFixed(1)}" width="${boxW.toFixed(1)}" height="${boxH.toFixed(1)}" rx="7" fill="${th.boxBg}" fill-opacity="0.94" stroke="${th.boxBorder}" stroke-width="1"/>`);
          annotLines.forEach((ln, idx) => {
            contentEls.push(`<text x="${(bx + 10).toFixed(1)}" y="${(by + 10 + boxFs + idx * lineH).toFixed(1)}" fill="${th.fg}" font-size="${boxFs}">${escXml(ln)}</text>`);
          });
        }

        // Optional Residuals Subplot
        if (wantResiduals && residVals) {
          const rMax = Math.max(1e-6, ...residVals.map(Math.abs)) * 1.25;
          const rTicks = niceTicks(-rMax, rMax, 3);
          const syR = buildLinearScale(-rMax, rMax, resB, resT, false);
          drawAxesFrame(plotL, resT, plotR, resB, xTicks, rTicks, sx, syR, xTitle, "Resid.", true);
          contentEls.push(`<line x1="${plotL}" y1="${syR(0).toFixed(1)}" x2="${plotR}" y2="${syR(0).toFixed(1)}" stroke="${th.spine}" stroke-dasharray="4,3" stroke-width="1"/>`);
          xs.forEach((x, i) => {
            contentEls.push(`<circle cx="${sx(x).toFixed(1)}" cy="${syR(residVals[i]).toFixed(1)}" r="3.5" fill="${pal[0]}"/>`);
          });
        }
      }
    }
  }

  // ---- 2. BOX / VIOLIN / BAR (Group Comparisons + Sig Brackets / CLD) ----
  else if (ctype === "box" || ctype === "violin" || ctype === "bar") {
    const gNames = Object.keys(groups);
    if (!gNames.length) {
      drawEmptyNotice("No numeric groups available");
    } else {
      const gArrs = gNames.map((g) => groups[g]);
      const allVals = gArrs.flat();
      let yMin = ctype === "bar" ? Math.min(0, ...allVals) : Math.min(...allVals);
      let yMax = Math.max(...allVals);
      if (ctype === "bar") {
        const errMode = ["none", "sd", "sem", "ci95", "half_range"].includes(cfg.yErrSource) ? cfg.yErrSource : "sd";
        gArrs.forEach((a) => {
          const m = mean(a), e = groupErr(a, errMode);
          yMax = Math.max(yMax, m + e);
          yMin = Math.min(yMin, m - e);
        });
      }
      const span = yMax - yMin > 1e-9 ? yMax - yMin : Math.max(1.0, Math.abs(yMin) * 0.2);
      // Extra top room for significance brackets or CLD letters
      const sigPairs = (statResult?.sigPairs || []).filter((sp) => sp.significant && gNames.includes(sp.groupA) && gNames.includes(sp.groupB));
      const extraTop = cfg.sigOverlay === "cld" && Object.keys(statResult?.cldLetters || {}).length
        ? span * 0.22
        : (cfg.sigOverlay !== "none" && sigPairs.length ? span * (0.14 + Math.min(5, sigPairs.length) * 0.12) : span * 0.1);
      const minRawVal = Math.min(...allVals);
      const barNeedsZeroPad = ctype === "bar" && (yMin < 0 || (cfg.showJitter && minRawVal <= 0.03 * span));
      yMin -= ctype === "bar" ? (barNeedsZeroPad ? span * 0.07 : 0) : span * 0.08;
      yMax += extraTop;

      const yTicks = niceTicks(yMin, yMax, compact ? 5 : 6);
      const yDomMin = ctype === "bar" && !barNeedsZeroPad ? 0 : Math.min(yMin, yTicks[0]);
      const sy = buildLinearScale(yDomMin, Math.max(yMax, yTicks[yTicks.length - 1]), plotB, plotT, cfg.logY);
      const stepX = plotW / gNames.length;
      const cxOf = (i) => plotL + stepX * (i + 0.5);

      let yMeta, xMeta;
      const trialColsG = dataset.columnsWithRole("trial").filter((c) => names.includes(c) && dataset.isNumericColumn(c));
      if (trialColsG.length >= 2 && !(groupCol && defY && roleY.includes(defY) && !trialColsG.includes(defY))) {
        const ivCol =
          groupCol && names.includes(groupCol) && !trialColsG.includes(groupCol)
            ? groupCol
            : (defX && !trialColsG.includes(defX) ? defX : roleX[0] || null);
        xMeta = ivCol ? dataset.getMeta(ivCol) : { name: "Group", unit: "", uncertainty: "", uncertainty_mode: "none" };
        const ft = dataset.getMeta(trialColsG[0]);
        yMeta = { name: "Value", unit: ft?.unit || "", uncertainty: ft?.uncertainty || "", uncertainty_mode: ft?.uncertainty_mode || "none" };
      } else if (groupCol && names.includes(groupCol) && defY) {
        yMeta = dataset.getMeta(defY);
        xMeta = dataset.getMeta(groupCol);
      } else {
        const fg = dataset.getMeta(gNames[0]);
        yMeta = { name: "Value", unit: fg?.unit || "", uncertainty: fg?.uncertainty || "", uncertainty_mode: fg?.uncertainty_mode || "none" };
        xMeta = { name: "Group", unit: "", uncertainty: "", uncertainty_mode: "none" };
      }

      // Draw frame with category labels
      drawAxesFrame(plotL, plotT, plotR, plotB, [], yTicks, (v) => v, sy, resolveAxisTitle(cfg, "x", xMeta), resolveAxisTitle(cfg, "y", yMeta), false);
      if (barNeedsZeroPad) {
        const y0 = sy(0);
        contentEls.push(`<line x1="${plotL}" y1="${y0.toFixed(1)}" x2="${plotR}" y2="${y0.toFixed(1)}" stroke="${th.spine}" stroke-opacity="0.55" stroke-width="1.0"/>`);
      }
      gNames.forEach((gn, i) => {
        const cx = cxOf(i);
        contentEls.push(`<line x1="${cx.toFixed(1)}" y1="${plotB}" x2="${cx.toFixed(1)}" y2="${plotB + 5}" stroke="${th.spine}" stroke-width="1.1"/>`);
        const rot = gNames.length > 5 ? ` transform="rotate(-18 ${cx.toFixed(1)} ${plotB + fs + 9})"` : "";
        contentEls.push(`<text x="${cx.toFixed(1)}" y="${plotB + fs + 9}" text-anchor="${gNames.length > 5 ? "end" : "middle"}" fill="${th.fg}" font-size="${fs - 1}"${rot}>${escXml(gn)}</text>`);
      });

      const boxW = Math.min(72, stepX * 0.52);

      gArrs.forEach((arr, i) => {
        const cx = cxOf(i), col = (cfg.dataColor || "").trim() || pal[i % pal.length];
        const sorted = [...arr].sort((a, b) => a - b);
        if (ctype === "box") {
          const q1 = quantile(sorted, 0.25), med = quantile(sorted, 0.5), q3 = quantile(sorted, 0.75);
          const iqr = q3 - q1;
          const lowW = sorted.find((v) => v >= q1 - 1.5 * iqr) ?? sorted[0];
          const highW = [...sorted].reverse().find((v) => v <= q3 + 1.5 * iqr) ?? sorted[sorted.length - 1];
          // Whiskers
          contentEls.push(`<line x1="${cx.toFixed(1)}" y1="${sy(highW).toFixed(1)}" x2="${cx.toFixed(1)}" y2="${sy(q3).toFixed(1)}" stroke="${th.spine}" stroke-width="1.3"/>`);
          contentEls.push(`<line x1="${cx.toFixed(1)}" y1="${sy(q1).toFixed(1)}" x2="${cx.toFixed(1)}" y2="${sy(lowW).toFixed(1)}" stroke="${th.spine}" stroke-width="1.3"/>`);
          contentEls.push(`<line x1="${(cx - boxW * 0.28).toFixed(1)}" y1="${sy(highW).toFixed(1)}" x2="${(cx + boxW * 0.28).toFixed(1)}" y2="${sy(highW).toFixed(1)}" stroke="${th.spine}" stroke-width="1.3"/>`);
          contentEls.push(`<line x1="${(cx - boxW * 0.28).toFixed(1)}" y1="${sy(lowW).toFixed(1)}" x2="${(cx + boxW * 0.28).toFixed(1)}" y2="${sy(lowW).toFixed(1)}" stroke="${th.spine}" stroke-width="1.3"/>`);
          // Box
          const yTop = sy(q3), yBot = sy(q1);
          const tip = `${gNames[i]}: n=${arr.length}, Mean=${fmtNum(mean(arr), 3)}, Med=${fmtNum(med, 3)}, IQR=${fmtNum(iqr, 3)}`;
          contentEls.push(`<rect class="sl-pt" data-tip="${escXml(tip)}" x="${(cx - boxW / 2).toFixed(1)}" y="${yTop.toFixed(1)}" width="${boxW.toFixed(1)}" height="${Math.max(2, yBot - yTop).toFixed(1)}" fill="${col}" fill-opacity="${Math.max(0.15, dAlpha * 0.65).toFixed(2)}" stroke="${th.spine}" stroke-width="1.2" rx="2"/>`);
          contentEls.push(`<line x1="${(cx - boxW / 2).toFixed(1)}" y1="${sy(med).toFixed(1)}" x2="${(cx + boxW / 2).toFixed(1)}" y2="${sy(med).toFixed(1)}" stroke="${th.fg}" stroke-width="2.2"/>`);
          if (cfg.showMean !== false) {
            const my = sy(mean(arr));
            contentEls.push(`<polygon points="${cx.toFixed(1)},${(my - 4.5).toFixed(1)} ${(cx + 4.5).toFixed(1)},${my.toFixed(1)} ${cx.toFixed(1)},${(my + 4.5).toFixed(1)} ${(cx - 4.5).toFixed(1)},${my.toFixed(1)}" fill="${th.fg}" stroke="${th.axBg}" stroke-width="1"/>`);
          }
        } else if (ctype === "violin") {
          const lo = sorted[0], hi = sorted[sorted.length - 1];
          const grid = Array.from({ length: 40 }, (_, k) => lo + ((hi - lo) * k) / 39);
          const dens = arr.length >= 3 && hi > lo ? computeKDE(arr, grid) : grid.map(() => 1);
          const maxD = Math.max(...dens) || 1;
          const halfW = boxW * 0.58;
          const rightPts = grid.map((v, k) => `${(cx + (dens[k] / maxD) * halfW).toFixed(1)},${sy(v).toFixed(1)}`);
          const leftPts = [...grid].reverse().map((v, rk) => {
            const k = grid.length - 1 - rk;
            return `${(cx - (dens[k] / maxD) * halfW).toFixed(1)},${sy(v).toFixed(1)}`;
          });
          contentEls.push(`<polygon points="${rightPts.concat(leftPts).join(" ")}" fill="${col}" fill-opacity="${Math.max(0.15, dAlpha * 0.60).toFixed(2)}" stroke="${th.spine}" stroke-width="1.2"/>`);
          contentEls.push(`<line x1="${(cx - halfW * 0.55).toFixed(1)}" y1="${sy(median(arr)).toFixed(1)}" x2="${(cx + halfW * 0.55).toFixed(1)}" y2="${sy(median(arr)).toFixed(1)}" stroke="${th.fg}" stroke-width="2.2"/>`);
          if (cfg.showMean !== false) {
            const my = sy(mean(arr));
            contentEls.push(`<polygon points="${cx.toFixed(1)},${(my - 4.5).toFixed(1)} ${(cx + 4.5).toFixed(1)},${my.toFixed(1)} ${cx.toFixed(1)},${(my + 4.5).toFixed(1)} ${(cx - 4.5).toFixed(1)},${my.toFixed(1)}" fill="${th.fg}" stroke="${th.axBg}" stroke-width="1"/>`);
          }
        } else {
          const m = mean(arr);
          const errMode = ["none", "sd", "sem", "ci95", "half_range"].includes(cfg.yErrSource) ? cfg.yErrSource : "sd";
          const err = groupErr(arr, errMode);
          const yZero = sy(0), yVal = sy(m);
          const tip = `${gNames[i]}: Mean=${fmtNum(m, 3)} ± ${fmtNum(err, 3)} (${errMode.toUpperCase()}), n=${arr.length}`;
          contentEls.push(`<rect class="sl-pt" data-tip="${escXml(tip)}" x="${(cx - boxW / 2).toFixed(1)}" y="${Math.min(yVal, yZero).toFixed(1)}" width="${boxW.toFixed(1)}" height="${Math.max(1, Math.abs(yZero - yVal)).toFixed(1)}" fill="${col}" fill-opacity="${dAlpha.toFixed(2)}" stroke="${th.spine}" stroke-width="1.1" rx="2"/>`);
          if (cfg.showErrorBars !== false && cfg.showYErrorBars !== false && errMode !== "none" && err > 0) {
            const ty = sy(m + err), by = sy(m - err);
            const barErrCol = (cfg.errorColor || "").trim() || th.fg;
            const bCap = Math.max(0, errCap + 2);
            contentEls.push(`<line x1="${cx.toFixed(1)}" y1="${ty.toFixed(1)}" x2="${cx.toFixed(1)}" y2="${by.toFixed(1)}" stroke="${barErrCol}" stroke-width="${errLw}"/>`);
            if (bCap > 0) {
              contentEls.push(`<line x1="${(cx - bCap).toFixed(1)}" y1="${ty.toFixed(1)}" x2="${(cx + bCap).toFixed(1)}" y2="${ty.toFixed(1)}" stroke="${barErrCol}" stroke-width="${errLw}"/>`);
              contentEls.push(`<line x1="${(cx - bCap).toFixed(1)}" y1="${by.toFixed(1)}" x2="${(cx + bCap).toFixed(1)}" y2="${by.toFixed(1)}" stroke="${barErrCol}" stroke-width="${errLw}"/>`);
            }
          }
        }

        if (cfg.showJitter) {
          const gOut = cfg.highlightOutliers && !excludeOutliers && arr.length >= 4 ? detectOutliersMask(arr) : arr.map(() => false);
          arr.forEach((v, j) => {
            const jx = cx + seededJitter(i * 100 + j) * (boxW * 0.24);
            contentEls.push(svgMarker(mShape, jx, sy(v), Math.max(2.2, mRadius * 0.78), col, th.fg, "0.7", dAlpha, ` data-tip="${escXml(`${gNames[i]}: ${fmtNum(v, 4)}`)}"`));
            if (gOut[j]) {
              contentEls.push(`<circle cx="${jx.toFixed(1)}" cy="${sy(v).toFixed(1)}" r="${(mRadius * 0.78 + 3.2).toFixed(1)}" fill="none" stroke="${cOut}" stroke-width="1.6"/>`);
            }
          });
        }
      });

      // Significance Overlays (CLD or Brackets)
      if (statResult && cfg.sigOverlay !== "none") {
        const gMaxs = gArrs.map((a) => Math.max(...a));
        const globalMax = Math.max(...gMaxs);
        if (cfg.sigOverlay === "cld" && statResult.cldLetters) {
          gNames.forEach((gn, i) => {
            const letter = statResult.cldLetters[gn];
            if (letter) {
              contentEls.push(`<text x="${cxOf(i).toFixed(1)}" y="${(sy(gMaxs[i]) - 9).toFixed(1)}" text-anchor="middle" fill="${th.fg}" font-size="${fs}" font-weight="700">${escXml(letter)}</text>`);
            }
          });
        } else if (sigPairs.length) {
          const orderedPairs = [...sigPairs]
            .sort((a, b) => Math.abs(gNames.indexOf(a.groupA) - gNames.indexOf(a.groupB)) - Math.abs(gNames.indexOf(b.groupA) - gNames.indexOf(b.groupB)))
            .slice(0, 5);
          orderedPairs.forEach((sp, lvl) => {
            const i1 = gNames.indexOf(sp.groupA), i2 = gNames.indexOf(sp.groupB);
            const x1 = cxOf(Math.min(i1, i2)), x2 = cxOf(Math.max(i1, i2));
            const yVal = globalMax + span * (0.08 + lvl * 0.11);
            const py = sy(yVal);
            contentEls.push(`<path d="M ${x1.toFixed(1)} ${(py + 6).toFixed(1)} L ${x1.toFixed(1)} ${py.toFixed(1)} L ${x2.toFixed(1)} ${py.toFixed(1)} L ${x2.toFixed(1)} ${(py + 6).toFixed(1)}" fill="none" stroke="${th.fg}" stroke-width="1.2"/>`);
            const lbl = cfg.sigOverlay === "brackets_p" ? fmtPEq(sp.pValue) : pToStars(sp.pValue);
            contentEls.push(`<text x="${((x1 + x2) / 2).toFixed(1)}" y="${(py - 4).toFixed(1)}" text-anchor="middle" fill="${th.fg}" font-size="${fs - 1}" font-weight="700">${escXml(lbl)}</text>`);
          });
        }
      }
    }
  }

  // ---- 3. HISTOGRAM + KDE ------------------------------------------------
  else if (ctype === "histogram") {
    const target = defY || defX;
    const arr = target ? dataset.numericValues(target, { excludeOutliers }) : [];
    if (arr.length < 2) {
      drawEmptyNotice("Need at least 2 numeric values for histogram");
    } else {
      const minV = Math.min(...arr), maxV = Math.max(...arr);
      const nBins = Math.max(5, Math.min(24, Math.round(Math.sqrt(arr.length) * 1.5)));
      const bw = Math.max(1e-9, (maxV - minV) / nBins);
      const counts = new Array(nBins).fill(0);
      arr.forEach((v) => {
        const idx = Math.min(nBins - 1, Math.floor((v - minV) / bw));
        counts[idx]++;
      });
      const densities = counts.map((c) => c / (arr.length * bw));
      const xGrid = Array.from({ length: 120 }, (_, i) => minV + ((maxV - minV) * i) / 119);
      const kde = arr.length >= 4 && maxV > minV ? computeKDE(arr, xGrid) : null;
      const yMax = Math.max(...densities, ...(kde || [0])) * 1.15;
      const xTicks = niceTicks(minV, maxV, 6), yTicks = niceTicks(0, yMax, 5);
      const sx = buildLinearScale(Math.min(minV, xTicks[0]), Math.max(maxV, xTicks[xTicks.length - 1]), plotL, plotR);
      const sy = buildLinearScale(0, Math.max(yMax, yTicks[yTicks.length - 1]), plotB, plotT);
      drawAxesFrame(plotL, plotT, plotR, plotB, xTicks, yTicks, sx, sy, resolveAxisTitle(cfg, "x", dataset.getMeta(target)), cfg.yLabel.trim() || "Density");
      densities.forEach((d, i) => {
        const x1 = sx(minV + i * bw), x2 = sx(minV + (i + 1) * bw);
        contentEls.push(`<rect class="sl-pt" data-tip="Count: ${counts[i]}" x="${x1.toFixed(1)}" y="${sy(d).toFixed(1)}" width="${Math.max(1, x2 - x1 - 1).toFixed(1)}" height="${(plotB - sy(d)).toFixed(1)}" fill="${pal[0]}" fill-opacity="0.62" stroke="${th.spine}" stroke-width="0.9"/>`);
      });
      if (kde && cfg.showKde !== false) {
        const pts = xGrid.map((x, i) => `${sx(x).toFixed(1)},${sy(kde[i]).toFixed(1)}`).join(" ");
        contentEls.push(`<polyline points="${pts}" fill="none" stroke="${pal[1]}" stroke-width="2.2"/>`);
        legendItems.push({ label: "KDE", color: pal[1], style: "line" });
      }
      if (cfg.showMean !== false) {
        const mVal = mean(arr);
        contentEls.push(`<line x1="${sx(mVal).toFixed(1)}" y1="${plotT}" x2="${sx(mVal).toFixed(1)}" y2="${plotB}" stroke="${pal[3]}" stroke-dasharray="5,4" stroke-width="1.7"/>`);
        legendItems.push({ label: `Mean (${fmtNum(mVal, 3)})`, color: pal[3], style: "dash" });
      }
    }
  }

  // ---- 4. Q-Q NORMALITY PLOT ---------------------------------------------
  else if (ctype === "qq") {
    const target = defY || defX;
    const arr = target ? dataset.numericValues(target, { excludeOutliers }) : [];
    if (arr.length < 3) {
      drawEmptyNotice("Need at least 3 numeric values for Q-Q plot");
    } else {
      const sorted = [...arr].sort((a, b) => a - b);
      const n = sorted.length;
      const theo = sorted.map((_, i) => normPpf((i + 1 - 0.375) / (n + 0.25)));
      const lin = linRegressCore(theo, sorted);
      const theoSpan = Math.max(1e-6, theo[n - 1] - theo[0]);
      const ySpanQ = sorted[n - 1] - sorted[0] > 1e-9 ? sorted[n - 1] - sorted[0] : Math.max(1.0, Math.abs(sorted[0]) * 0.2);
      const xTicks = niceTicks(theo[0] - theoSpan * 0.08, theo[n - 1] + theoSpan * 0.08, 6);
      const yTicks = niceTicks(sorted[0] - ySpanQ * 0.08, sorted[n - 1] + ySpanQ * 0.08, 6);
      const sx = buildLinearScale(Math.min(theo[0] - theoSpan * 0.08, xTicks[0]), Math.max(theo[n - 1] + theoSpan * 0.08, xTicks[xTicks.length - 1]), plotL, plotR);
      const sy = buildLinearScale(Math.min(sorted[0] - ySpanQ * 0.08, yTicks[0]), Math.max(sorted[n - 1] + ySpanQ * 0.08, yTicks[yTicks.length - 1]), plotB, plotT);
      drawAxesFrame(plotL, plotT, plotR, plotB, xTicks, yTicks, sx, sy, cfg.xLabel.trim() || "Theoretical Quantiles", resolveAxisTitle(cfg, "y", dataset.getMeta(target)));
      if (cfg.showFitLine !== false) {
        contentEls.push(`<line x1="${sx(theo[0]).toFixed(1)}" y1="${sy(lin.slope * theo[0] + lin.intercept).toFixed(1)}" x2="${sx(theo[n - 1]).toFixed(1)}" y2="${sy(lin.slope * theo[n - 1] + lin.intercept).toFixed(1)}" stroke="${pal[3]}" stroke-dasharray="6,4" stroke-width="1.8"/>`);
      }
      theo.forEach((tq, i) => {
        contentEls.push(`<circle class="sl-pt" data-tip="z=${fmtNum(tq, 2)}, y=${fmtNum(sorted[i], 3)}" cx="${sx(tq).toFixed(1)}" cy="${sy(sorted[i]).toFixed(1)}" r="4.2" fill="${pal[0]}"/>`);
      });
      legendItems.push({ label: target, color: pal[0], style: "dotline" });
      if (cfg.showFitLine !== false) {
        legendItems.push({ label: `Normal Line (R²=${fmtNum(lin.r2, 3)})`, color: pal[3], style: "dash" });
      }
    }
  }

  // ---- 5. TUKEY / POST-HOC CI PLOT ---------------------------------------
  else if (ctype === "tukey_ci") {
    const pairs = (statResult?.sigPairs || []).filter((sp) => Number.isFinite(sp.ciLow) && Number.isFinite(sp.ciHigh));
    if (!pairs.length) {
      drawEmptyNotice("Run Tukey's HSD or Games-Howell to plot pairwise CIs");
    } else {
      const minX = Math.min(0, ...pairs.map((p) => p.ciLow));
      const maxX = Math.max(0, ...pairs.map((p) => p.ciHigh));
      const pad = (maxX - minX) * 0.08 || 1;
      const xTicks = niceTicks(minX - pad, maxX + pad, 6);
      const sx = buildLinearScale(xTicks[0], xTicks[xTicks.length - 1], plotL, plotR);
      drawAxesFrame(plotL, plotT, plotR, plotB, xTicks, [], sx, (v) => v, cfg.xLabel.trim() || "Mean Difference (with 95% CI)", "", true);
      if (cfg.showFitLine !== false) {
        contentEls.push(`<line x1="${sx(0).toFixed(1)}" y1="${plotT}" x2="${sx(0).toFixed(1)}" y2="${plotB}" stroke="${th.spine}" stroke-dasharray="5,4" stroke-width="1.2"/>`);
      }
      const stepY = plotH / pairs.length;
      pairs.forEach((sp, i) => {
        const py = plotT + stepY * (i + 0.5);
        const col = sp.significant ? pal[3] : pal[0];
        contentEls.push(`<text x="${plotL - 9}" y="${(py + fs * 0.35).toFixed(1)}" text-anchor="end" fill="${th.fg}" font-size="${fs - 1}">${escXml(`${sp.groupA} − ${sp.groupB}`)}</text>`);
        contentEls.push(`<line x1="${sx(sp.ciLow).toFixed(1)}" y1="${py.toFixed(1)}" x2="${sx(sp.ciHigh).toFixed(1)}" y2="${py.toFixed(1)}" stroke="${col}" stroke-width="2.2"/>`);
        contentEls.push(`<line x1="${sx(sp.ciLow).toFixed(1)}" y1="${(py - 5).toFixed(1)}" x2="${sx(sp.ciLow).toFixed(1)}" y2="${(py + 5).toFixed(1)}" stroke="${col}" stroke-width="1.8"/>`);
        contentEls.push(`<line x1="${sx(sp.ciHigh).toFixed(1)}" y1="${(py - 5).toFixed(1)}" x2="${sx(sp.ciHigh).toFixed(1)}" y2="${(py + 5).toFixed(1)}" stroke="${col}" stroke-width="1.8"/>`);
        contentEls.push(`<circle class="sl-pt" data-tip="${escXml(`${sp.groupA} − ${sp.groupB}: Δ=${fmtNum(sp.diff, 3)}, ${fmtPEq(sp.pValue)}`)}" cx="${sx(sp.diff).toFixed(1)}" cy="${py.toFixed(1)}" r="4.5" fill="${col}"/>`);
      });
    }
  }

  // ---- 6. CORRELATION MATRIX HEATMAP -------------------------------------
  else if (ctype === "heatmap") {
    let payload = statResult?.plotPayload?.rMatrix ? statResult.plotPayload : null;
    if (!payload && numCols.length >= 2) {
      payload = executeTest(dataset, "corr_matrix", { excludeOutliers }).plotPayload;
    }
    if (!payload) {
      drawEmptyNotice("Need ≥ 2 numeric columns for Correlation Heatmap");
    } else {
      const vNames = payload.names, rMat = payload.rMatrix, pMat = payload.pMatrix;
      const k = vNames.length;
      const cellW = plotW / k, cellH = plotH / k;
      for (let i = 0; i < k; i++) {
        contentEls.push(`<text x="${plotL - 8}" y="${(plotT + (i + 0.5) * cellH + fs * 0.35).toFixed(1)}" text-anchor="end" fill="${th.fg}" font-size="${fs - 1}">${escXml(vNames[i])}</text>`);
        const cx = plotL + (i + 0.5) * cellW;
        contentEls.push(`<text x="${cx.toFixed(1)}" y="${(plotB + fs + 8).toFixed(1)}" text-anchor="end" fill="${th.fg}" font-size="${fs - 1}" transform="rotate(-24 ${cx.toFixed(1)} ${(plotB + fs + 8).toFixed(1)})">${escXml(vNames[i])}</text>`);
        for (let j = 0; j < k; j++) {
          const r = rMat[i][j], p = pMat[i][j];
          const x = plotL + j * cellW, y = plotT + i * cellH;
          const tc = Math.abs(r) > 0.55 ? "#FFFFFF" : "#111827";
          const stars = i !== j && cfg.sigOverlay !== "none" ? pToStars(p) : "";
          contentEls.push(`<rect class="sl-pt" data-tip="${escXml(`${vNames[i]} vs ${vNames[j]}: r = ${fmtNum(r, 4)}, ${fmtPEq(p)}`)}" x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${(cellW + 0.6).toFixed(1)}" height="${(cellH + 0.6).toFixed(1)}" fill="${rdBuColor(r)}" stroke="none"/>`);
          if (cfg.showEquationBox !== false) {
            contentEls.push(`<text x="${(x + cellW / 2).toFixed(1)}" y="${(y + cellH / 2 + (stars && stars !== "ns" ? -2 : 4)).toFixed(1)}" text-anchor="middle" fill="${tc}" font-size="${Math.max(8, fs - 2)}" font-weight="600">${r.toFixed(2)}</text>`);
            if (stars && stars !== "ns") {
              contentEls.push(`<text x="${(x + cellW / 2).toFixed(1)}" y="${(y + cellH / 2 + fs).toFixed(1)}" text-anchor="middle" fill="${tc}" font-size="${Math.max(8, fs - 2)}">${stars}</text>`);
            }
          }
        }
      }
      // Colorbar legend on right
      defs.push(`<linearGradient id="rdbu-grad" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="${rdBuColor(1)}"/><stop offset="50%" stop-color="${rdBuColor(0)}"/><stop offset="100%" stop-color="${rdBuColor(-1)}"/></linearGradient>`);
      const cbX = plotR + 14;
      contentEls.push(`<rect x="${cbX}" y="${plotT}" width="16" height="${plotH}" fill="url(#rdbu-grad)" stroke="${th.spine}" stroke-width="0.8"/>`);
      [1, 0.5, 0, -0.5, -1].forEach((val, idx) => {
        const y = plotT + (idx / 4) * plotH;
        contentEls.push(`<text x="${cbX + 22}" y="${(y + 4).toFixed(1)}" fill="${th.fg}" font-size="${fs - 2}">${val.toFixed(1)}</text>`);
      });
    }
  }

  // ---- 7. PCA BIPLOT -----------------------------------------------------
  else if (ctype === "pca_biplot") {
    let payload = statResult?.plotPayload?.scores ? statResult.plotPayload : null;
    if (!payload && numCols.length >= 2) {
      try { payload = executeTest(dataset, "pca", { excludeOutliers }).plotPayload; } catch (_) {}
    }
    if (!payload) {
      drawEmptyNotice("Run PCA with ≥ 2 numeric columns and ≥ 3 rows");
    } else {
      const scores = payload.scores, loads = payload.loadings, exp = payload.explained, vNames = payload.names;
      const xs = scores.map((r) => r[0]), ys = scores.map((r) => r[1] || 0);
      const maxAbs = Math.max(1e-6, ...xs.map(Math.abs), ...ys.map(Math.abs)) * 1.15;
      const ticks = niceTicks(-maxAbs, maxAbs, 5);
      const sx = buildLinearScale(ticks[0], ticks[ticks.length - 1], plotL, plotR);
      const sy = buildLinearScale(ticks[0], ticks[ticks.length - 1], plotB, plotT);
      drawAxesFrame(plotL, plotT, plotR, plotB, ticks, ticks, sx, sy, cfg.xLabel.trim() || `PC1 (${(exp[0] * 100).toFixed(1)}%)`, cfg.yLabel.trim() || `PC2 (${((exp[1] || 0) * 100).toFixed(1)}%)`);
      contentEls.push(`<line x1="${plotL}" y1="${sy(0).toFixed(1)}" x2="${plotR}" y2="${sy(0).toFixed(1)}" stroke="${th.grid}" stroke-width="1.2"/>`);
      contentEls.push(`<line x1="${sx(0).toFixed(1)}" y1="${plotT}" x2="${sx(0).toFixed(1)}" y2="${plotB}" stroke="${th.grid}" stroke-width="1.2"/>`);
      xs.forEach((x, i) => {
        contentEls.push(`<circle class="sl-pt" data-tip="Obs ${i + 1}: PC1=${fmtNum(x, 2)}, PC2=${fmtNum(ys[i], 2)}" cx="${sx(x).toFixed(1)}" cy="${sy(ys[i]).toFixed(1)}" r="4.5" fill="${pal[0]}" fill-opacity="0.85"/>`);
      });
      const scale = maxAbs * 0.78;
      if (cfg.showFitLine !== false) {
        defs.push(`<marker id="pca-arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z" fill="${pal[3]}"/></marker>`);
        vNames.forEach((vn, i) => {
          const lx = loads[i][0] * scale, ly = (loads[i][1] || 0) * scale;
          contentEls.push(`<line x1="${sx(0).toFixed(1)}" y1="${sy(0).toFixed(1)}" x2="${sx(lx).toFixed(1)}" y2="${sy(ly).toFixed(1)}" stroke="${pal[3]}" stroke-width="1.8" marker-end="url(#pca-arrow)"/>`);
          contentEls.push(`<text x="${sx(lx * 1.1).toFixed(1)}" y="${sy(ly * 1.1).toFixed(1)}" text-anchor="middle" fill="${pal[3]}" font-size="${fs - 1}" font-weight="700">${escXml(vn)}</text>`);
        });
      }
    }
  }

  // ---- 8. CONTINGENCY GROUPED BAR ----------------------------------------
  else if (ctype === "bar_contingency") {
    const payload = statResult?.plotPayload?.matrix ? statResult.plotPayload : null;
    if (!payload) {
      drawEmptyNotice("Run Chi-Square Independence on 2 categorical columns");
    } else {
      const rLabs = payload.rowLabels, cLabs = payload.colLabels, mat = payload.matrix;
      const yMax = Math.max(1, ...mat.flat()) * 1.15;
      const yTicks = niceTicks(0, yMax, 5);
      const sy = buildLinearScale(0, Math.max(yMax, yTicks[yTicks.length - 1]), plotB, plotT);
      drawAxesFrame(plotL, plotT, plotR, plotB, [], yTicks, (v) => v, sy, cfg.xLabel.trim() || payload.rowName, cfg.yLabel.trim() || "Count", false);
      const stepX = plotW / rLabs.length;
      const barW = Math.min(48, (stepX * 0.72) / cLabs.length);
      rLabs.forEach((rl, i) => {
        const cx = plotL + stepX * (i + 0.5);
        contentEls.push(`<text x="${cx.toFixed(1)}" y="${plotB + fs + 9}" text-anchor="middle" fill="${th.fg}" font-size="${fs - 1}">${escXml(rl)}</text>`);
        cLabs.forEach((cl, j) => {
          const v = mat[i][j];
          const x = cx + (j - (cLabs.length - 1) / 2) * (barW + 2) - barW / 2;
          contentEls.push(`<rect class="sl-pt" data-tip="${escXml(`${rl} / ${cl}: ${v}`)}" x="${x.toFixed(1)}" y="${sy(v).toFixed(1)}" width="${barW.toFixed(1)}" height="${(plotB - sy(v)).toFixed(1)}" fill="${pal[j % pal.length]}" stroke="${th.spine}" stroke-width="0.9" rx="2"/>`);
        });
      });
      cLabs.forEach((cl, j) => legendItems.push({ label: cl, color: pal[j % pal.length], style: "box" }));
    }
  }

  // ---- 9. POWER CURVE ----------------------------------------------------
  else if (ctype === "power_curve") {
    const payload = statResult?.plotPayload?.powers ? statResult.plotPayload : null;
    if (!payload) {
      drawEmptyNotice("Run Power & Sample Size Analysis to display power curve");
    } else {
      const ns = payload.ns, powers = payload.powers.map((p) => p * 100);
      const xTicks = niceTicks(Math.min(...ns), Math.max(...ns), 6);
      const yTicks = [0, 20, 40, 60, 80, 100];
      const sx = buildLinearScale(xTicks[0], xTicks[xTicks.length - 1], plotL, plotR);
      const sy = buildLinearScale(0, 105, plotB, plotT);
      drawAxesFrame(plotL, plotT, plotR, plotB, xTicks, yTicks, sx, sy, cfg.xLabel.trim() || payload.unitLabel, cfg.yLabel.trim() || "Statistical Power (%)");
      const pts = ns.map((n, i) => `${sx(n).toFixed(1)},${sy(powers[i]).toFixed(1)}`).join(" ");
      contentEls.push(`<polyline points="${pts}" fill="none" stroke="${pal[0]}" stroke-width="2.3"/>`);
      ns.forEach((n, i) => contentEls.push(`<circle class="sl-pt" data-tip="n=${n}: ${powers[i].toFixed(1)}% power" cx="${sx(n).toFixed(1)}" cy="${sy(powers[i]).toFixed(1)}" r="3.8" fill="${pal[0]}"/>`));
      if (cfg.showFitLine !== false) {
        contentEls.push(`<line x1="${plotL}" y1="${sy(payload.targetPower * 100).toFixed(1)}" x2="${plotR}" y2="${sy(payload.targetPower * 100).toFixed(1)}" stroke="${pal[3]}" stroke-dasharray="6,4" stroke-width="1.5"/>`);
        contentEls.push(`<line x1="${sx(payload.nReq).toFixed(1)}" y1="${plotT}" x2="${sx(payload.nReq).toFixed(1)}" y2="${plotB}" stroke="${pal[2]}" stroke-dasharray="3,3" stroke-width="1.6"/>`);
        legendItems.push({ label: `Target (${Math.round(payload.targetPower * 100)}%)`, color: pal[3], style: "dash" });
        legendItems.push({ label: `Required n = ${payload.nReq}`, color: pal[2], style: "dot" });
      }
    }
  }

  // ---- Render Title, Subtitle & Non-Overlapping Horizontal Legend Strip --
  if (!transparent) {
    els.push(`<rect x="0" y="0" width="${W}" height="${H}" fill="${th.bg}"/>`);
  }
  els.push(`<text x="${(W / 2).toFixed(1)}" y="${titleY}" text-anchor="middle" fill="${th.fg}" font-size="${fs + 3}" font-weight="${cfg.boldTitle === false ? "500" : "700"}">${escXml(titleStr)}</text>`);
  if (hasSubtitle) {
    els.push(`<text x="${(W / 2).toFixed(1)}" y="${subY}" text-anchor="middle" fill="${th.muted}" font-size="${fs}">${escXml(cfg.subtitle.trim())}</text>`);
  }

  if (cfg.showLegend !== false && legendItems.length > 1) {
    const legFs = Math.max(9, fs - 1.5);
    const cols = Math.min(compact ? 2 : 3, legendItems.length);
    const itemW = Math.min(200, (W - 40) / cols);
    const startY = (hasSubtitle ? subY + 14 : titleY + 16) + legFs * 0.5;
    legendItems.forEach((item, idx) => {
      const r = Math.floor(idx / cols), c = idx % cols;
      const itemsInRow = Math.min(cols, legendItems.length - r * cols);
      const rowStartX = W / 2 - (itemsInRow * itemW) / 2;
      const x = rowStartX + c * itemW + 6;
      const y = startY + r * (legFs + 8);
      if (item.style === "box") {
        els.push(`<rect x="${x.toFixed(1)}" y="${(y - 7).toFixed(1)}" width="14" height="10" rx="2" fill="${item.color}" fill-opacity="0.65"/>`);
      } else if (item.style === "dotline") {
        els.push(`<circle cx="${(x + 8).toFixed(1)}" cy="${(y - 2).toFixed(1)}" r="4" fill="${item.color}"/>`);
      } else {
        const da = item.style === "dash" ? ' stroke-dasharray="5,3"' : (item.style === "dot" ? ' stroke-dasharray="2,3"' : "");
        els.push(`<line x1="${x.toFixed(1)}" y1="${(y - 2).toFixed(1)}" x2="${(x + 18).toFixed(1)}" y2="${(y - 2).toFixed(1)}" stroke="${item.color}" stroke-width="2.2"${da}/>`);
      }
      els.push(`<text x="${(x + 23).toFixed(1)}" y="${(y + 2).toFixed(1)}" fill="${th.fg}" font-size="${legFs}">${escXml(item.label)}</text>`);
    });
  }

  els.push(...contentEls);

  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" style="font-family: ${fontCss};">
  <defs>${defs.join("")}</defs>
  ${els.join("\n  ")}
</svg>`;
}

// ---- Multi-Format Export (SVG, High-DPI PNG, WebP, Single-Page PDF, Clipboard, Batch) ----

export function svgToBlob(svgText) {
  return new Blob([svgText], { type: "image/svg+xml;charset=utf-8" });
}

export async function svgToRasterBlob(svgText, { width = 800, height = 540, dpi = 300, mime = "image/png", transparent = false } = {}) {
  const scale = dpi / 96;
  const pxW = Math.round(width * scale);
  const pxH = Math.round(height * scale);
  const url = URL.createObjectURL(svgToBlob(svgText));
  try {
    const img = await new Promise((resolve, reject) => {
      const i = new Image();
      i.onload = () => resolve(i);
      i.onerror = reject;
      i.src = url;
    });
    const canvas = document.createElement("canvas");
    canvas.width = pxW;
    canvas.height = pxH;
    const ctx = canvas.getContext("2d");
    if (!transparent) {
      ctx.fillStyle = "#FFFFFF";
      ctx.fillRect(0, 0, pxW, pxH);
    }
    ctx.drawImage(img, 0, 0, pxW, pxH);
    return await new Promise((resolve) => canvas.toBlob(resolve, mime, 0.96));
  } finally {
    URL.revokeObjectURL(url);
  }
}

export async function svgToPdfBlob(svgText, { width = 800, height = 540, dpi = 300 } = {}) {
  // Pure-JS single-page PDF embedding a crisp high-DPI JPEG (zero external CDN libraries!)
  const jpgBlob = await svgToRasterBlob(svgText, { width, height, dpi, mime: "image/jpeg", transparent: false });
  const jpgBytes = new Uint8Array(await jpgBlob.arrayBuffer());
  const scale = dpi / 96;
  const imgW = Math.round(width * scale);
  const imgH = Math.round(height * scale);
  // Page size in PDF points (72 pt/in)
  const ptW = Math.round((width / 96) * 72);
  const ptH = Math.round((height / 96) * 72);

  const enc = new TextEncoder();
  const chunks = [];
  const offsets = [0];
  let pos = 0;
  const pushStr = (s) => { const b = enc.encode(s); chunks.push(b); pos += b.length; };
  const pushBytes = (b) => { chunks.push(b); pos += b.length; };

  pushStr("%PDF-1.4\n%\xE2\xE3\xCF\xD3\n");
  offsets.push(pos); pushStr("1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n");
  offsets.push(pos); pushStr("2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n");
  offsets.push(pos); pushStr(`3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 ${ptW} ${ptH}] /Resources << /XObject << /Im0 4 0 R >> >> /Contents 5 0 R >> endobj\n`);
  offsets.push(pos); pushStr(`4 0 obj << /Type /XObject /Subtype /Image /Width ${imgW} /Height ${imgH} /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ${jpgBytes.length} >>\nstream\n`);
  pushBytes(jpgBytes);
  pushStr("\nendstream endobj\n");
  const streamContent = `q ${ptW} 0 0 ${ptH} 0 0 cm /Im0 Do Q`;
  offsets.push(pos); pushStr(`5 0 obj << /Length ${streamContent.length} >>\nstream\n${streamContent}\nendstream endobj\n`);

  const xrefPos = pos;
  pushStr(`xref\n0 ${offsets.length}\n0000000000 65535 f \n`);
  for (let i = 1; i < offsets.length; i++) {
    pushStr(`${String(offsets[i]).padStart(10, "0")} 00000 n \n`);
  }
  pushStr(`trailer << /Size ${offsets.length} /Root 1 0 R >>\nstartxref\n${xrefPos}\n%%EOF`);
  return new Blob(chunks, { type: "application/pdf" });
}

export function triggerDownload(blob, filename) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1500);
}
