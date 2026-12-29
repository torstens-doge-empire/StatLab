/**
 * StatLab Web — Interactive Studio Controller
 * Wires state, live ResizeObserver rendering, 3-step Test Wizard,
 * Smart Paste, Multi-Format Export (SVG/PNG/PDF/WebP/Batch/Clipboard),
 * editable Data Sheet, and .statlab cross-compatible project files.
 */

import {
  Dataset,
  aggregateReplicates,
  buildDatasetFromPasteWizard,
  describeVariable,
  detectPasteOrientation,
  extractPasteItems,
  getExampleDatasets,
  inferPasteRoles,
  parseRawGrid,
  parseRawText,
  prettyVarName,
} from "./data.js";
import {
  CHART_TYPES,
  FIT_LINESTYLES,
  FONT_FAMILIES,
  GRID_STYLES,
  MARKER_STYLES,
  PALETTES,
  THEMES,
  defaultPlotConfig,
  renderSVGPlot,
  resetPlotStyle,
  svgToBlob,
  svgToPdfBlob,
  svgToRasterBlob,
  triggerDownload,
} from "./plot.js";
import {
  TEST_CATALOG,
  checkGroupAssumptions,
  detectBestLinearization,
  executeTest,
  resultToFormat,
} from "./stats.js";
import {
  AXIS_TRANSFORMS,
  LINEARIZATION_PRESETS,
  linearizeDataset,
  matchPresetId,
  resolvePresetTransforms,
} from "./linearize.js";
import { ExcelSpreadsheet, resolveDatasetFormulas } from "./spreadsheet.js";
import { formatAllCitations, generateCitations } from "./citations.js";

const $ = (id) => document.getElementById(id);

const examples = getExampleDatasets();

const SIMPLE_CHARTS = [
  ["scatter", "Scatter Plot (X vs Y)"],
  ["line", "Line Graph"],
  ["bar", "Bar Chart"],
  ["box", "Box Plot"],
  ["histogram", "Histogram"],
];
const SIMPLE_CHART_IDS = new Set(SIMPLE_CHARTS.map((c) => c[0]));

const SIMPLE_TESTS = [
  ["descriptives", "Summary Stats (Mean, SD, Range)"],
  ["regression_fit", "Best-Fit Line & R²"],
  ["linearize", "Linearize Curved Data"],
  ["ib_gradient", "IB Max/Min Gradient (Worst-Fit)"],
  ["pearson", "Correlation (Pearson's r)"],
  ["ttest_ind", "Compare 2 Groups (t-Test)"],
  ["tukey_hsd", "Compare 3+ Groups (ANOVA)"],
  ["chi2_independence", "Category Counts (Chi-Square)"],
];
const SIMPLE_TEST_IDS = new Set(SIMPLE_TESTS.map((t) => t[0]));

const state = {
  // Start with a clean, usable blank sheet — never force Hooke's Law on launch!
  dataset: Dataset.blank(10),
  plotCfg: defaultPlotConfig(""),
  testId: "descriptives",
  xCol: "X",
  yCol: "Y",
  groupCol: "",
  factorBCol: "",
  alpha: 0.05,
  popmean: 0,
  excludeOutliers: false,
  advancedMode: false,
  lastSigOverlay: "brackets_stars",
  lastResult: null,
  resolvedDs: null,
  dirtyViews: new Set(["diagram", "finalize"]),
  lastColSig: "",
  syncing: false,
};

let spreadsheet = null;
let plotDebounceTimer = null;
let sheetDebounceTimer = null;

function invalidateDataCache() {
  state.resolvedDs = null;
}

function getResolvedDataset() {
  if (!state.resolvedDs) {
    state.resolvedDs = resolveDatasetFormulas(state.dataset);
  }
  return state.resolvedDs;
}

function scheduleRedraw(delayMs = 140) {
  if (plotDebounceTimer) clearTimeout(plotDebounceTimer);
  plotDebounceTimer = setTimeout(() => {
    plotDebounceTimer = null;
    redrawPlot();
  }, delayMs);
}

function setStatus(msg) {
  $("status-text").textContent = msg;
}

// ---- Initialize Select Dropdowns & Menus ----------------------------------

function populateChartAndTestSelects() {
  const chartSel = $("sel-chart");
  const curChart = state.plotCfg.chartType || "scatter";
  chartSel.innerHTML = "";
  const chartList = state.advancedMode ? CHART_TYPES : SIMPLE_CHARTS;
  const seenC = new Set();
  chartList.forEach(([id, label]) => {
    const o = document.createElement("option");
    o.value = id;
    o.textContent = label;
    chartSel.appendChild(o);
    seenC.add(id);
  });
  if (!seenC.has(curChart)) {
    const found = CHART_TYPES.find(([id]) => id === curChart);
    if (found) {
      const o = document.createElement("option");
      o.value = found[0];
      o.textContent = `${found[1]} (Advanced)`;
      chartSel.appendChild(o);
    }
  }
  chartSel.value = curChart;

  const testSel = $("sel-test");
  const curTest = state.testId || "descriptives";
  testSel.innerHTML = "";
  if (state.advancedMode) {
    const byCat = {};
    TEST_CATALOG.forEach((t) => {
      (byCat[t.category] ||= []).push(t);
    });
    Object.entries(byCat).forEach(([cat, list]) => {
      const grp = document.createElement("optgroup");
      grp.label = cat;
      list.forEach((t) => {
        const o = document.createElement("option");
        o.value = t.id;
        o.textContent = t.name;
        grp.appendChild(o);
      });
      testSel.appendChild(grp);
    });
  } else {
    const seenT = new Set();
    SIMPLE_TESTS.forEach(([id, label]) => {
      const o = document.createElement("option");
      o.value = id;
      o.textContent = label;
      testSel.appendChild(o);
      seenT.add(id);
    });
    if (!seenT.has(curTest)) {
      const found = TEST_CATALOG.find((t) => t.id === curTest);
      if (found) {
        const o = document.createElement("option");
        o.value = found.id;
        o.textContent = `${found.name} (Advanced)`;
        testSel.appendChild(o);
      }
    }
  }
  testSel.value = curTest;
}

function setAdvancedMode(enabled) {
  state.advancedMode = Boolean(enabled);
  $("chk-adv-mode").checked = state.advancedMode;
  $("adv-panel").hidden = !state.advancedMode;
  populateChartAndTestSelects();
}

function initStaticMenus() {
  populateChartAndTestSelects();

  const exList = $("examples-menu-list");
  Object.keys(examples).forEach((name) => {
    const b = document.createElement("button");
    b.className = "menu-item";
    b.textContent = name;
    b.addEventListener("click", () => {
      closeDataMenu();
      loadExample(name);
    });
    exList.appendChild(b);
  });

  const linPresetSel = $("sel-lin-preset");
  LINEARIZATION_PRESETS.forEach(([id, lbl]) => {
    const o = document.createElement("option");
    o.value = id;
    o.textContent = lbl;
    linPresetSel.appendChild(o);
  });
  const custOpt = document.createElement("option");
  custOpt.value = "custom";
  custOpt.textContent = "Custom X / Y Transform";
  linPresetSel.appendChild(custOpt);

  ["sel-lin-x", "sel-lin-y"].forEach((id) => {
    const sel = $(id);
    AXIS_TRANSFORMS.forEach(([tid, tlbl]) => {
      const o = document.createElement("option");
      o.value = tid;
      o.textContent = tlbl;
      sel.appendChild(o);
    });
  });

  const fillOpts = (id, list) => {
    const sel = $(id);
    if (!sel) return;
    sel.innerHTML = "";
    list.forEach(([val, lbl]) => {
      const o = document.createElement("option");
      o.value = val;
      o.textContent = lbl;
      sel.appendChild(o);
    });
  };
  fillOpts("fin-font", FONT_FAMILIES);
  fillOpts("fin-marker", MARKER_STYLES);
  fillOpts("fin-ls", FIT_LINESTYLES);
  fillOpts("fin-grid-style", GRID_STYLES);
}

function populateColumnSelects() {
  const names = state.dataset.colNames();
  const numCols = state.dataset.numericColumns();
  const catCols = state.dataset.categoricalColumns();

  const fill = (el, allowNone, preferred, role) => {
    el.innerHTML = "";
    if (allowNone) {
      const o = document.createElement("option");
      o.value = "";
      o.textContent = "(None)";
      o.title = describeVariable("", role);
      el.appendChild(o);
    }
    names.forEach((n) => {
      const o = document.createElement("option");
      o.value = n;
      o.textContent = prettyVarName(n);
      o.title = describeVariable(n, role);
      el.appendChild(o);
    });
    const target = preferred && names.includes(preferred) ? preferred : (allowNone ? "" : names[0] || "");
    el.value = target;
    el.title = describeVariable(target, role);
    return target;
  };

  const roleX = state.dataset.columnsWithRole("x");
  const roleY = state.dataset.columnsWithRole("y");
  const roleGrp = state.dataset.columnsWithRole("group").filter((c) => !state.dataset.isNumericColumn(c));
  const roleDx = state.dataset.columnsWithRole("x_err");
  const roleDy = state.dataset.columnsWithRole("y_err");

  state.xCol = fill($("sel-x"), false, roleX[0] || (names.includes(state.xCol) ? state.xCol : numCols[0]), "x");
  state.yCol = fill($("sel-y"), false, roleY[0] || (names.includes(state.yCol) ? state.yCol : (numCols[1] || numCols[0])), "y");
  state.groupCol = fill(
    $("sel-group"),
    true,
    roleGrp[0] || (names.includes(state.groupCol) ? state.groupCol : (state.dataset.detectFormat() === "long" ? catCols[0] : "")),
    "group"
  );
  state.factorBCol = fill($("sel-factorb"), true, names.includes(state.factorBCol) ? state.factorBCol : catCols[1], "factor_b");
  state.plotCfg.xErrCol = fill($("sel-xerr-col"), true, roleDx[0] || state.plotCfg.xErrCol, "x_err");
  state.plotCfg.yErrCol = fill($("sel-yerr-col"), true, roleDy[0] || state.plotCfg.yErrCol, "y_err");
  if (roleDx.length) {
    state.plotCfg.xErrSource = "column";
    $("sel-xerr").value = "column";
  }
  if (roleDy.length) {
    state.plotCfg.yErrSource = "column";
    $("sel-yerr").value = "column";
  }
}

function refreshVariableTooltips() {
  [
    ["sel-x", "x"],
    ["sel-y", "y"],
    ["sel-xerr-col", "x_err"],
    ["sel-yerr-col", "y_err"],
    ["sel-group", "group"],
    ["sel-factorb", "factor_b"],
  ].forEach(([id, role]) => {
    const el = $(id);
    if (el) el.title = describeVariable(el.value, role);
  });
}

function syncErrColVisibility() {
  $("row-xerr-col").hidden = ($("sel-xerr").value || "none") !== "column";
  $("row-yerr-col").hidden = ($("sel-yerr").value || "none") !== "column";
}

function syncControlsFromState() {
  state.syncing = true;
  populateChartAndTestSelects();
  const c = state.plotCfg;
  $("sel-chart").value = c.chartType;
  $("sel-test").value = state.testId;
  $("inp-title").value = c.title;
  $("inp-subtitle").value = c.subtitle;
  $("chk-ib-notation").checked = c.axisNotation === "ib";
  $("inp-xlabel").value = c.xLabel;
  $("inp-xunit").value = c.xUnit;
  $("inp-xunc").value = c.xUncertainty;
  $("sel-xunc-mode").value = c.xUncertaintyMode;
  $("inp-ylabel").value = c.yLabel;
  $("inp-yunit").value = c.yUnit;
  $("inp-yunc").value = c.yUncertainty;
  $("sel-yunc-mode").value = c.yUncertaintyMode;
  $("sel-xerr").value = c.xErrSource;
  $("sel-xerr-col").value = c.xErrCol;
  $("sel-yerr").value = c.yErrSource;
  $("sel-yerr-col").value = c.yErrCol;
  syncErrColVisibility();
  $("sel-fit").value = c.fitType;
  $("chk-ib-grad").checked = c.showIbGradients;
  $("chk-ci-band").checked = c.showCiBand;
  $("chk-residuals").checked = c.showResiduals;
  $("chk-eq-box").checked = c.showEquationBox;
  $("sel-lin-x").value = c.linearizeX || "none";
  $("sel-lin-y").value = c.linearizeY || "none";
  $("sel-lin-preset").value = matchPresetId(c.linearizeX || "none", c.linearizeY || "none");
  $("inp-lin-xpow").value = String(c.linearizeXPower ?? 2);
  $("inp-lin-ypow").value = String(c.linearizeYPower ?? 2);
  $("sel-unc-prop").value = c.uncPropMethod || "calculus";
  $("row-lin-xpow").hidden = (c.linearizeX || "none") !== "power";
  $("row-lin-ypow").hidden = (c.linearizeY || "none") !== "power";
  if ($("btn-reset-lin")) {
    $("btn-reset-lin").hidden = (c.linearizeX || "none") === "none" && (c.linearizeY || "none") === "none";
  }
  if (c.sigOverlay !== "none") state.lastSigOverlay = c.sigOverlay;
  $("sel-sig").value = c.sigOverlay;
  $("sel-alpha").value = String(state.alpha);
  $("chk-jitter").checked = c.showJitter;
  $("chk-sheet-flag-out").checked = Boolean(c.highlightOutliers);
  $("chk-excl-out").checked = state.excludeOutliers;
  $("sel-plot-theme").value = c.theme;
  $("sel-palette").value = c.palette;
  $("inp-fontsize").value = String(c.fontSize);
  $("chk-grid").checked = c.showGrid;
  $("chk-logx").checked = c.logX;
  $("chk-logy").checked = c.logY;
  $("inp-popmean").value = String(state.popmean);
  syncFinalizeFromState();
  state.syncing = false;
}

function syncFinalizeFromState() {
  const c = state.plotCfg;
  const pal = PALETTES[c.palette] || PALETTES.okabe_ito;
  const th = THEMES[c.theme] || THEMES.publication_white;
  $("fin-theme").value = c.theme;
  $("fin-palette").value = c.palette;
  $("fin-col-data").value = c.dataColor || pal[0];
  $("fin-col-fit").value = c.fitColor || pal[1];
  $("fin-col-err").value = c.errorColor || c.dataColor || pal[0];
  $("fin-col-ci").value = c.ciColor || c.fitColor || pal[1];
  $("fin-col-out").value = c.outlierColor || "#EF4444";
  $("fin-col-bg").value = c.bgColor || th.bg;
  $("fin-font").value = c.fontFamily || "sans";
  $("fin-fontsize").value = String(c.fontSize || 12);
  $("val-fin-fontsize").textContent = `${c.fontSize || 12} pt`;
  if ($("fin-subtitle").value !== c.subtitle) $("fin-subtitle").value = c.subtitle;
  $("fin-bold").checked = c.boldTitle !== false;
  $("fin-grid").checked = Boolean(c.showGrid);
  const dPct = Math.round((c.dataAlpha ?? 0.9) * 100);
  const lPct = Math.round((c.lineAlpha ?? 1.0) * 100);
  const cPct = Math.round((c.ciAlpha ?? 0.16) * 100);
  const gPct = Math.round((c.gridAlpha ?? 0.65) * 100);
  $("fin-data-alpha").value = String(dPct);
  $("val-fin-data-alpha").textContent = `${dPct}%`;
  $("fin-line-alpha").value = String(lPct);
  $("val-fin-line-alpha").textContent = `${lPct}%`;
  $("fin-ci-alpha").value = String(cPct);
  $("val-fin-ci-alpha").textContent = `${cPct}%`;
  $("fin-msize").value = String(c.markerSize ?? 6);
  $("val-fin-msize").textContent = Number(c.markerSize ?? 6).toFixed(1);
  $("fin-lw").value = String(c.lineWidth ?? 2);
  $("val-fin-lw").textContent = Number(c.lineWidth ?? 2).toFixed(1);
  $("fin-marker").value = c.markerStyle || "o";
  $("fin-ls").value = c.fitLinestyle || "-";
  $("fin-cap").value = String(c.errorCapsize ?? 3.5);
  $("val-fin-cap").textContent = Number(c.errorCapsize ?? 3.5).toFixed(1);
  $("fin-err-lw").value = String(c.errorLinewidth ?? 1.1);
  $("val-fin-err-lw").textContent = Number(c.errorLinewidth ?? 1.1).toFixed(1);
  $("fin-box-frame").checked = Boolean(c.showBoxFrame);
  $("fin-grid-style").value = c.gridStyle || "--";
  $("fin-grid-alpha").value = String(gPct);
  $("val-fin-grid-alpha").textContent = `${gPct}%`;
  $("fin-logx").checked = Boolean(c.logX);
  $("fin-logy").checked = Boolean(c.logY);
  $("fin-exp-w").value = String(c.figWidth || 840);
  $("fin-exp-h").value = String(c.figHeight || 560);
  $("fin-exp-dpi").value = String(c.exportDpi || 300);
  $("fin-exp-trans").checked = Boolean(c.exportTransparent);
}

function readControlsToState() {
  const c = state.plotCfg;
  c.chartType = $("sel-chart").value;
  c.title = $("inp-title").value;
  c.subtitle = $("inp-subtitle").value;
  c.axisNotation = $("chk-ib-notation").checked ? "ib" : "parens";
  c.xLabel = $("inp-xlabel").value;
  c.xUnit = $("inp-xunit").value;
  c.xUncertainty = $("inp-xunc").value;
  c.xUncertaintyMode = $("sel-xunc-mode").value;
  c.yLabel = $("inp-ylabel").value;
  c.yUnit = $("inp-yunit").value;
  c.yUncertainty = $("inp-yunc").value;
  c.yUncertaintyMode = $("sel-yunc-mode").value;
  c.xErrSource = $("sel-xerr").value;
  c.xErrCol = $("sel-xerr-col").value;
  c.yErrSource = $("sel-yerr").value;
  c.yErrCol = $("sel-yerr-col").value;
  c.fitType = $("sel-fit").value;
  c.showIbGradients = $("chk-ib-grad").checked;
  c.showCiBand = $("chk-ci-band").checked;
  c.showResiduals = $("chk-residuals").checked;
  c.showEquationBox = $("chk-eq-box").checked;
  c.linearizeX = $("sel-lin-x").value || "none";
  c.linearizeY = $("sel-lin-y").value || "none";
  c.linearizeXPower = Number($("inp-lin-xpow").value) || 2.0;
  c.linearizeYPower = Number($("inp-lin-ypow").value) || 2.0;
  c.uncPropMethod = $("sel-unc-prop").value || "calculus";
  c.sigOverlay = $("sel-sig").value;
  state.alpha = Number($("sel-alpha").value) || 0.05;
  c.showJitter = $("chk-jitter").checked;
  c.highlightOutliers = $("chk-sheet-flag-out").checked;
  state.excludeOutliers = $("chk-excl-out").checked;
  c.theme = $("sel-plot-theme").value;
  c.palette = $("sel-palette").value;
  c.fontSize = Math.max(8, Math.min(20, Number($("inp-fontsize").value) || 12));
  c.showGrid = $("chk-grid").checked;
  c.logX = $("chk-logx").checked;
  c.logY = $("chk-logy").checked;
  state.xCol = $("sel-x").value;
  state.yCol = $("sel-y").value;
  state.groupCol = $("sel-group").value;
  state.factorBCol = $("sel-factorb").value;
  state.popmean = Number($("inp-popmean").value) || 0;
}

// ---- Plot Rendering (Resize-Aware & Tooltip-Enabled) ----------------------

function getPlotContainerSize(hostId = "plot-host") {
  const host = $(hostId);
  const rect = host.getBoundingClientRect();
  const w = rect.width >= 260 ? Math.round(rect.width) : 820;
  const h = rect.height >= 220 ? Math.round(rect.height) : 520;
  return { width: w, height: h };
}

function updateStageVisibility() {
  const hasData = state.dataset.hasData();
  $("empty-stage").hidden = hasData;
  $("graph-bar").hidden = !hasData;
  $("plot-host").hidden = !hasData;
  $("summary-strip").hidden = !hasData;
  $("fin-empty-stage").hidden = hasData;
  $("fin-plot-host").hidden = !hasData;
  if (!hasData) $("graph-opts-menu")?.classList.remove("open");
}

function newBlankProject() {
  closeDataMenu();
  state.dataset = Dataset.blank(10);
  state.plotCfg = defaultPlotConfig("");
  state.testId = "descriptives";
  state.xCol = "X";
  state.yCol = "Y";
  state.groupCol = "";
  state.factorBCol = "";
  state.lastResult = null;
  refreshFromDataset({ runTest: false });
  setActiveView("diagram");
  setStatus("Started a new blank workspace");
}

function redrawPlot() {
  readControlsToState();
  state.dirtyViews.add("diagram");
  state.dirtyViews.add("finalize");
  const curView = !$("view-diagram").hidden ? "diagram" : (!$("view-finalize").hidden ? "finalize" : "data");
  if (curView === "data") return;
  state.dirtyViews.delete(curView);
  updateStageVisibility();
  if (!state.dataset.hasData()) {
    setStatus("Ready — paste data, open a file, or enter values in Data & Tables");
    return;
  }
  const hostId = curView === "finalize" ? "fin-plot-host" : "plot-host";
  const evalDs = getResolvedDataset();
  const { width, height } = getPlotContainerSize(hostId);
  const svg = renderSVGPlot(evalDs, state.plotCfg, {
    xCol: state.xCol,
    yCol: state.yCol,
    groupCol: state.groupCol || null,
    statResult: state.lastResult,
    excludeOutliers: state.excludeOutliers,
    width,
    height,
    transparent: false,
  });
  $(hostId).innerHTML = svg;
  setStatus(`Showing ${state.plotCfg.chartType} diagram • ${state.dataset.name}`);
}

function wireDelegatedPlotTooltips(hostId = "plot-host", tipId = "plot-tooltip", cardId = "canvas-card") {
  const host = $(hostId);
  const tip = $(tipId);
  const card = $(cardId);
  if (!host || !tip || !card) return;
  let activeEl = null;
  host.addEventListener("mouseover", (e) => {
    const el = e.target.closest?.(".sl-pt");
    if (!el || el === activeEl) return;
    activeEl = el;
    const msg = el.getAttribute("data-tip");
    if (!msg) return;
    tip.textContent = msg;
    tip.hidden = false;
  });
  host.addEventListener("mousemove", (e) => {
    if (tip.hidden) return;
    const r = card.getBoundingClientRect();
    const left = Math.min(r.width - tip.offsetWidth - 10, Math.max(8, e.clientX - r.left + 12));
    const top = Math.max(8, e.clientY - r.top - 34);
    tip.style.left = `${left}px`;
    tip.style.top = `${top}px`;
  });
  host.addEventListener("mouseout", (e) => {
    if (!activeEl) return;
    if (!e.relatedTarget || !activeEl.contains(e.relatedTarget)) {
      activeEl = null;
      tip.hidden = true;
    }
  });
}

// ---- Statistical Execution & Clean Numeric Tables -------------------------

function runActiveTest({ autoSwitchPlot = false, autoLinearize = false } = {}) {
  readControlsToState();
  try {
    const evalDs = getResolvedDataset();
    let linPreset = null;
    if (state.testId === "linearize") {
      if (autoLinearize && state.plotCfg.linearizeX === "none" && state.plotCfg.linearizeY === "none") {
        linPreset = "auto";
      } else if (state.plotCfg.linearizeX === "none" && state.plotCfg.linearizeY === "none") {
        linPreset = "none";
      }
    }
    const res = executeTest(evalDs, state.testId, {
      xCol: state.xCol,
      yCol: state.yCol,
      groupCol: state.groupCol || null,
      factorBCol: state.factorBCol || null,
      xErrCol: state.plotCfg.xErrCol || null,
      yErrCol: state.plotCfg.yErrCol || null,
      alpha: state.alpha,
      fitType: state.plotCfg.fitType !== "none" ? state.plotCfg.fitType : "linear",
      popmean: state.popmean,
      excludeOutliers: state.excludeOutliers,
      linearizePreset: linPreset,
      xTransform: state.plotCfg.linearizeX,
      yTransform: state.plotCfg.linearizeY,
      xPower: state.plotCfg.linearizeXPower,
      yPower: state.plotCfg.linearizeYPower,
      uncProp: state.plotCfg.uncPropMethod,
    });
    state.lastResult = res;
    renderSummaryStrip(res);
    renderResultsTables(res);

    if (autoSwitchPlot) {
      state.plotCfg.chartType = res.suggestedPlot;
      if (res.testId === "ib_gradient") {
        state.plotCfg.showIbGradients = true;
        state.plotCfg.showFitLine = true;
        state.plotCfg.showCiBand = false;
        state.plotCfg.fitType = "linear";
      } else if (res.testId === "linearize") {
        state.plotCfg.fitType = "linear";
        state.plotCfg.showFitLine = true;
        if (res.plotPayload?.xTransform !== undefined) {
          state.plotCfg.linearizeX = res.plotPayload.xTransform;
          state.plotCfg.linearizeY = res.plotPayload.yTransform;
        }
      } else if (["pearson", "spearman", "kendall", "regression_fit"].includes(res.testId)) {
        state.plotCfg.showFitLine = true;
        state.plotCfg.showEquationBox = true;
        if (state.plotCfg.fitType === "none") state.plotCfg.fitType = "linear";
      }
      syncControlsFromState();
    }
    redrawPlot();
  } catch (err) {
    state.lastResult = null;
    $("summary-pills").innerHTML = `<span class="muted">${err.message}</span>`;
    $("summary-warn").hidden = true;
    $("results-heading").textContent = "Could not run test with current columns";
    $("results-body").innerHTML = `<div class="warn-banner">${err.message}</div>`;
    redrawPlot();
    setStatus(`Analysis notice: ${err.message}`);
  }
}

function renderSummaryStrip(res) {
  const pills = $("summary-pills");
  pills.innerHTML = `<span class="summary-test-name">${res.testName}</span>` +
    Object.entries(res.metrics || {})
      .slice(0, 4)
      .map(([k, v]) => `<span class="pill">${k}: ${v}</span>`)
      .join("");

  const flagged = (res.assumptions || []).find((a) => !a.passed && a.recommendedTestId);
  const warnBox = $("summary-warn");
  if (flagged) {
    $("summary-warn-text").textContent = flagged.summary;
    const btn = $("summary-warn-btn");
    btn.textContent = `Switch to ${flagged.recommendedTestName}`;
    btn.onclick = () => switchToTest(flagged.recommendedTestId);
    warnBox.hidden = false;
  } else {
    warnBox.hidden = true;
  }
}

function renderResultsTables(res) {
  $("results-heading").textContent = res.testName;
  const body = $("results-body");
  body.innerHTML = "";

  if (Object.keys(res.metrics || {}).length) {
    const row = document.createElement("div");
    row.style.cssText = "display:flex;flex-wrap:wrap;gap:6px;";
    Object.entries(res.metrics).forEach(([k, v]) => {
      const s = document.createElement("span");
      s.className = "pill";
      s.textContent = `${k}: ${v}`;
      row.appendChild(s);
    });
    body.appendChild(row);
  }

  (res.assumptions || []).forEach((n) => {
    const div = document.createElement("div");
    div.className = n.passed ? "ok-banner" : "warn-banner";
    const span = document.createElement("span");
    span.textContent = n.summary;
    div.appendChild(span);
    if (!n.passed && n.recommendedTestId) {
      const b = document.createElement("button");
      b.className = "btn btn-sm";
      b.textContent = `Run ${n.recommendedTestName}`;
      b.addEventListener("click", () => switchToTest(n.recommendedTestId));
      div.appendChild(b);
    }
    body.appendChild(div);
  });

  res.tables.forEach((tbl) => {
    const wrap = document.createElement("div");
    const h = document.createElement("div");
    h.className = "res-table-title";
    h.textContent = tbl.title;
    wrap.appendChild(h);

    const tw = document.createElement("div");
    tw.className = "table-wrap";
    const t = document.createElement("table");
    t.className = "stat-table";
    t.innerHTML =
      `<thead><tr>${tbl.headers.map((x) => `<th>${x}</th>`).join("")}</tr></thead>` +
      `<tbody>${tbl.rows.map((r) => `<tr>${r.map((c) => `<td>${c}</td>`).join("")}</tr>`).join("")}</tbody>`;
    tw.appendChild(t);
    wrap.appendChild(tw);
    body.appendChild(wrap);
  });
}

function switchToTest(testId, plotOverrides = null) {
  state.testId = testId;
  if (plotOverrides) {
    Object.assign(state.plotCfg, plotOverrides);
  }
  if ((!SIMPLE_TEST_IDS.has(testId) || !SIMPLE_CHART_IDS.has(state.plotCfg.chartType)) && !state.advancedMode) {
    setAdvancedMode(true);
  }
  syncControlsFromState();
  runActiveTest({ autoSwitchPlot: !plotOverrides, autoLinearize: testId === "linearize" });
}

// ---- Editable Excel-Like Data Grid ----------------------------------------

function updateDeleteButtonsFromSelection(selRows, selCols) {
  const rowBtn = $("btn-del-row");
  const colBtn = $("btn-del-col");
  if (rowBtn) {
    if (selRows.size > 0) {
      rowBtn.textContent = `Delete ${selRows.size} Row${selRows.size > 1 ? "s" : ""}`;
      rowBtn.classList.add("btn-danger");
    } else {
      rowBtn.textContent = "− Row";
      rowBtn.classList.remove("btn-danger");
    }
  }
  if (colBtn) {
    if (selCols.size > 0) {
      colBtn.textContent = `Delete ${selCols.size} Col${selCols.size > 1 ? "s" : ""}`;
      colBtn.classList.add("btn-danger");
    } else {
      colBtn.textContent = "− Col";
      colBtn.classList.remove("btn-danger");
    }
  }
}

function applyLayoutHints(hints) {
  if (!hints) return;
  if (hints.chartType) state.plotCfg.chartType = hints.chartType;
  if (hints.fitType) state.plotCfg.fitType = hints.fitType;
  if (hints.xCol) state.xCol = hints.xCol;
  if (hints.yCol) state.yCol = hints.yCol;
  if (hints.groupCol !== undefined) state.groupCol = hints.groupCol;
  if (hints.xErrCol) {
    state.plotCfg.xErrCol = hints.xErrCol;
    state.plotCfg.xErrSource = hints.xErrSource || "column";
  }
  if (hints.yErrCol) {
    state.plotCfg.yErrCol = hints.yErrCol;
    state.plotCfg.yErrSource = hints.yErrSource || "column";
  } else if (hints.yErrSource) {
    state.plotCfg.yErrSource = hints.yErrSource;
  }
  if (hints.testId) state.testId = hints.testId;
}

function transposeActiveDataset() {
  closeDataMenu();
  if (!state.dataset.hasData()) {
    setStatus("Add or paste some data first to transpose the table.");
    return;
  }
  spreadsheet?.pushUndo();
  state.dataset = state.dataset.transpose();
  state.xCol = state.yCol = state.groupCol = state.factorBCol = "";
  state.lastResult = null;
  refreshFromDataset({ runTest: true });
  setStatus(`Transposed table to ${state.dataset.rows.length} rows × ${state.dataset.columns.length} columns (Ctrl+Z to undo)`);
}

// ---- 2-Step Paste Data Wizard ---------------------------------------------

const PW_ROLES = [
  ["x", "Independent Variable (X)"],
  ["trial", "Trial / Repeat"],
  ["y", "Dependent Variable (Y)"],
  ["group", "Group / Category"],
  ["series", "Extra Line / Series"],
  ["x_err", "X Error (±Δx)"],
  ["y_err", "Y Error (±Δy)"],
  ["ignore", "Ignore"],
];

const pwRoleClass = (role) => ({
  x: "pw-role-x",
  y: "pw-role-y",
  trial: "pw-role-trial",
  group: "pw-role-group",
  series: "pw-role-series",
  x_err: "pw-role-err",
  y_err: "pw-role-err",
  ignore: "pw-role-ignore",
}[role] || "");

const pwState = {
  step: 1,
  grid: [],
  orientation: "columns",
  hasHeaders: true,
  autoReason: "",
  names: [],
  values: [],
  roles: [],
};

function openPasteWizard() {
  closeDataMenu();
  pwState.step = 1;
  showPasteStep(1);
  updatePasteStep1Status();
  $("modal-paste").showModal();
  $("paste-textarea").focus();
}

function showPasteStep(step) {
  pwState.step = step;
  $("paste-step1").hidden = step !== 1;
  $("paste-step2").hidden = step !== 2;
  $("btn-paste-back").hidden = step !== 2;
  $("btn-paste-next").hidden = step !== 1;
  $("btn-paste-confirm").hidden = step !== 2;
  $("paste-step-badge").textContent = step === 1 ? "STEP 1 OF 2" : "STEP 2 OF 2";
  $("paste-heading").textContent = step === 1
    ? "Paste your table from Google Sheets, Excel, or CSV"
    : "Label your Independent Variable (X) vs Trials";
}

function updatePasteStep1Status() {
  const grid = parseRawGrid($("paste-textarea").value);
  if (!grid.length) {
    $("paste-step1-status").textContent = "Paste or type some numbers above to continue.";
    $("btn-paste-next").disabled = true;
    return;
  }
  const { reason } = detectPasteOrientation(grid);
  $("paste-step1-status").textContent = `Detected ${grid.length} rows × ${grid[0].length} columns.${reason ? ` ${reason}` : ""}`;
  $("btn-paste-next").disabled = false;
}

function reloadPasteItems(autoHeaders = false) {
  const ext = extractPasteItems(pwState.grid, pwState.orientation, autoHeaders ? null : pwState.hasHeaders);
  pwState.hasHeaders = ext.hasHeaders;
  pwState.names = ext.names;
  pwState.values = ext.itemValues;
  pwState.roles = inferPasteRoles(ext.names, ext.itemValues);
  $("pw-has-headers").checked = ext.hasHeaders;
  $("pw-hdr-lbl").textContent = pwState.orientation === "rows" ? "Left column has row names" : "Top row has column names";
  renderPastePreviewTable();
}

function renderPastePreviewTable() {
  const banner = $("pw-detect-banner");
  if (pwState.orientation === "rows") {
    banner.textContent = "Row Mode: Label each row below. When you click Import & Graph, StatLab will transpose rows into columns automatically.";
    banner.hidden = false;
  } else if (pwState.autoReason) {
    banner.textContent = pwState.autoReason;
    banner.hidden = false;
  } else {
    banner.hidden = true;
  }

  const tbl = $("pw-preview-table");
  tbl.innerHTML = "";
  const maxPreview = 6;

  const makeRoleSelect = (idx, role) => {
    const sel = document.createElement("select");
    sel.className = `pw-role-select ${pwRoleClass(role)}`;
    PW_ROLES.forEach(([rid, rlbl]) => {
      const o = document.createElement("option");
      o.value = rid;
      o.textContent = rlbl;
      sel.appendChild(o);
    });
    sel.value = role;
    sel.addEventListener("change", () => {
      pwState.roles[idx] = sel.value;
      sel.className = `pw-role-select ${pwRoleClass(sel.value)}`;
      updatePasteTrialRow();
    });
    return sel;
  };

  const makeNameInput = (idx, name) => {
    const inp = document.createElement("input");
    inp.type = "text";
    inp.className = "pw-name-input";
    inp.value = name;
    inp.addEventListener("input", () => {
      pwState.names[idx] = inp.value;
    });
    return inp;
  };

  if (pwState.orientation === "columns") {
    const thead = document.createElement("thead");
    const trRole = document.createElement("tr");
    const trName = document.createElement("tr");
    pwState.names.forEach((nm, ci) => {
      const thR = document.createElement("th");
      thR.appendChild(makeRoleSelect(ci, pwState.roles[ci]));
      trRole.appendChild(thR);
      const thN = document.createElement("th");
      thN.appendChild(makeNameInput(ci, nm));
      trName.appendChild(thN);
    });
    thead.appendChild(trRole);
    thead.appendChild(trName);
    tbl.appendChild(thead);

    const tbody = document.createElement("tbody");
    const nPreview = Math.min(maxPreview, Math.max(0, ...pwState.values.map((v) => v.length)));
    for (let r = 0; r < nPreview; r++) {
      const tr = document.createElement("tr");
      pwState.values.forEach((colVals) => {
        const td = document.createElement("td");
        td.textContent = colVals[r] ?? "";
        tr.appendChild(td);
      });
      tbody.appendChild(tr);
    }
    tbl.appendChild(tbody);
  } else {
    const thead = document.createElement("thead");
    const trH = document.createElement("tr");
    trH.innerHTML = `<th>Role</th><th>Row Name</th><th colspan="${maxPreview}">Values across row →</th>`;
    thead.appendChild(trH);
    tbl.appendChild(thead);

    const tbody = document.createElement("tbody");
    pwState.names.forEach((nm, ri) => {
      const tr = document.createElement("tr");
      const tdR = document.createElement("td");
      tdR.appendChild(makeRoleSelect(ri, pwState.roles[ri]));
      tr.appendChild(tdR);
      const tdN = document.createElement("td");
      tdN.appendChild(makeNameInput(ri, nm));
      tr.appendChild(tdN);
      const vals = pwState.values[ri] || [];
      for (let vi = 0; vi < Math.min(maxPreview, vals.length); vi++) {
        const td = document.createElement("td");
        td.textContent = vals[vi] ?? "";
        tr.appendChild(td);
      }
      tbody.appendChild(tr);
    });
    tbl.appendChild(tbody);
  }
  updatePasteTrialRow();
}

function updatePasteTrialRow() {
  const nTrials = pwState.roles.filter((r) => r === "trial").length;
  $("pw-trial-err-row").hidden = nTrials < 2;
}

function updateDataMetaSummary() {
  const evalDs = getResolvedDataset();
  let msg = `${state.dataset.rows.length} rows × ${state.dataset.columns.length} cols • ${evalDs.detectFormat().toUpperCase()}`;
  if (state.plotCfg.highlightOutliers) {
    const outliers = evalDs.outlierCells();
    msg += ` • ${outliers.size} flagged outliers`;
  }
  $("data-meta-summary").textContent = msg;
}

function setFlagOutliers(enabled) {
  state.plotCfg.highlightOutliers = Boolean(enabled);
  state.syncing = true;
  $("chk-sheet-flag-out").checked = state.plotCfg.highlightOutliers;
  const menuSw = $("graph-opts-menu")?.querySelector('input[data-ge-key="highlightOutliers"]');
  if (menuSw) menuSw.checked = state.plotCfg.highlightOutliers;
  state.syncing = false;
  spreadsheet?.refreshOutliers(getResolvedDataset());
  updateDataMetaSummary();
  redrawPlot();
  setStatus(state.plotCfg.highlightOutliers ? "Outlier flagging enabled" : "Outlier flagging turned off");
}

function getGraphElementSpecs() {
  const c = state.plotCfg;
  const ct = c.chartType;
  const outSpec = ["highlightOutliers", "Flag Outliers", "Highlight statistical outliers (1.5×IQR) on graph & table", c.highlightOutliers];
  const legSpec = ["showLegend", "Legend", "Show legend", c.showLegend];
  const gridSpec = ["showGrid", "Gridlines", "Show background gridlines", c.showGrid];

  if (ct === "scatter" || ct === "line") {
    const items = ct === "scatter" ? [
      ["showFitLine", "Best-Fit Line", "Show straight or curved trendline", c.showFitLine && c.fitType !== "none"],
      ["showEquationBox", "Equation Placard", "Show equation, R², and slope box on graph", c.showEquationBox],
      ["showCiBand", "95% CI Band", "Show shaded 95% confidence band around linear fit", c.showCiBand],
      ["showIbGradients", "IB Worst-Fit Lines", "Show steepest & shallowest lines through error bars", c.showIbGradients],
    ] : [];
    items.push(
      ["showXErrorBars", "Horizontal Error Bars (X)", "Show horizontal (X) error bars", c.showErrorBars !== false && c.showXErrorBars !== false && c.xErrSource !== "none"],
      ["showYErrorBars", "Vertical Error Bars (Y)", "Show vertical (Y) error bars", c.showErrorBars !== false && c.showYErrorBars !== false && c.yErrSource !== "none"],
      ["showMean", "Mean Points", "Show averaged mean points for repeated trials", c.showMean],
      ["showJitter", "Individual Trials", "Show individual trial dots behind mean points", c.showJitter],
    );
    if (ct === "scatter") items.push(["showResiduals", "Residuals Subplot", "Show fit residuals plot underneath graph", c.showResiduals]);
    return [...items, outSpec, legSpec, gridSpec];
  }

  if (ct === "box" || ct === "violin" || ct === "bar") {
    const mid = ct === "bar"
      ? ["showYErrorBars", "Error Bars", "Show vertical error bars on each bar", c.showErrorBars !== false && c.showYErrorBars !== false && c.yErrSource !== "none"]
      : ["showMean", "Mean Marker", "Show group mean diamond marker", c.showMean];
    return [
      ["showJitter", "Individual Data Points", "Overlay raw data points on each group", c.showJitter],
      mid,
      ["sigMarkers", "Significance Markers", "Show significance brackets or a/b compact letters", c.sigOverlay !== "none"],
      outSpec,
      gridSpec,
    ];
  }

  const specMap = {
    histogram: [["showKde", "Density Curve (KDE)", "Show smooth density curve over histogram bars", c.showKde], ["showMean", "Mean Line", "Show vertical dashed line at the mean", c.showMean], outSpec, legSpec, gridSpec],
    qq: [["showFitLine", "Normal Reference Line", "Show theoretical normal diagonal line", c.showFitLine], outSpec, legSpec, gridSpec],
    tukey_ci: [["showFitLine", "Zero Reference Line", "Show vertical dashed line at zero difference", c.showFitLine], outSpec, gridSpec],
    heatmap: [["showEquationBox", "Cell Values (r)", "Show correlation numbers inside each tile", c.showEquationBox], ["sigMarkers", "Significance Stars (*)", "Show *, **, *** stars for significant pairs", c.sigOverlay !== "none"], outSpec],
    pca_biplot: [["showFitLine", "Variable Loading Arrows", "Show variable direction arrows on biplot", c.showFitLine], outSpec, gridSpec],
    bar_contingency: [legSpec, gridSpec],
    power_curve: [["showFitLine", "Target & Required n Guides", "Show target power and required n guide lines", c.showFitLine], legSpec, gridSpec],
  };
  return specMap[ct] || [outSpec, gridSpec];
}

function populateGraphElementsMenu() {
  readControlsToState();
  const menu = $("graph-opts-menu");
  menu.innerHTML = "";
  const chartEntry = CHART_TYPES.find(([id]) => id === state.plotCfg.chartType);
  const chartLbl = chartEntry ? chartEntry[1] : state.plotCfg.chartType;

  const hdr = document.createElement("div");
  hdr.className = "graph-opts-hdr";
  hdr.textContent = `Show on ${chartLbl}`;
  menu.appendChild(hdr);

  getGraphElementSpecs().forEach(([key, label, tip, isOn]) => {
    const row = document.createElement("label");
    row.className = "graph-opt-row";
    row.title = tip;
    const span = document.createElement("span");
    span.textContent = label;
    const sw = document.createElement("input");
    sw.type = "checkbox";
    sw.className = "mini-switch";
    sw.dataset.geKey = key;
    sw.checked = Boolean(isOn);
    sw.addEventListener("change", () => handleGraphElementToggle(key, sw.checked));
    row.appendChild(span);
    row.appendChild(sw);
    menu.appendChild(row);
  });
}

function handleGraphElementToggle(key, val) {
  if (state.syncing) return;
  const c = state.plotCfg;
  if (key === "highlightOutliers") {
    setFlagOutliers(val);
    return;
  }
  if (key === "showFitLine") {
    c.showFitLine = val;
    if (val && c.chartType === "scatter" && c.fitType === "none") {
      c.fitType = "linear";
    }
  } else if (key === "showXErrorBars") {
    c.showXErrorBars = val;
    if (val) {
      c.showErrorBars = true;
      if (c.xErrSource === "none") {
        if (c.xErrCol) {
          c.xErrSource = "column";
        } else {
          c.xErrSource = "meta";
          if (!(c.xUncertainty || "").trim()) {
            setStatus("Horizontal error bars ON — enter ± Err on X Axis or select a Δx column");
          }
        }
      }
    }
  } else if (key === "showYErrorBars") {
    c.showYErrorBars = val;
    if (val) {
      c.showErrorBars = true;
      if (c.yErrSource === "none") {
        if (c.yErrCol) c.yErrSource = "column";
        else if ((c.yUncertainty || "").trim()) c.yErrSource = "meta";
        else c.yErrSource = "sd";
      }
    }
  } else if (key === "sigMarkers") {
    if (val) {
      c.sigOverlay = state.lastSigOverlay || "brackets_stars";
    } else {
      if (c.sigOverlay !== "none") state.lastSigOverlay = c.sigOverlay;
      c.sigOverlay = "none";
    }
  } else if (key in c) {
    c[key] = val;
  }
  syncControlsFromState();
  redrawPlot();
}

function renderDataGrid() {
  invalidateDataCache();
  state.dataset.ensureRectangular();
  state.lastColSig = state.dataset.columns.map((c) => `${c.name}\0${c.role}`).join("|");
  if (!spreadsheet) {
    spreadsheet = new ExcelSpreadsheet({
      tableEl: $("data-table"),
      refEl: $("xl-cell-ref"),
      formulaEl: $("xl-formula-input"),
      statsEl: $("xl-sel-stats"),
      getNotation: () => state.plotCfg.axisNotation,
      getFlagOutliers: () => state.plotCfg.highlightOutliers,
      onSelectionChanged: updateDeleteButtonsFromSelection,
      onChanged: () => {
        invalidateDataCache();
        const sig = state.dataset.columns.map((c) => `${c.name}\0${c.role}`).join("|");
        if (sig !== state.lastColSig) {
          state.lastColSig = sig;
          populateColumnSelects();
        }
        if (sheetDebounceTimer) clearTimeout(sheetDebounceTimer);
        sheetDebounceTimer = setTimeout(() => {
          sheetDebounceTimer = null;
          const resolved = getResolvedDataset();
          spreadsheet?.refreshOutliers(resolved);
          updateDataMetaSummary();
          if (state.dataset.hasData()) runActiveTest({ autoSwitchPlot: false });
          else redrawPlot();
        }, 120);
      },
    });
  }
  spreadsheet.render(state.dataset);
  updateDataMetaSummary();
}

// ---- Examples & Project Loading -------------------------------------------

function loadExample(name) {
  const fresh = getExampleDatasets()[name];
  if (!fresh) return;
  state.dataset = fresh;
  state.lastResult = null;
  state.plotCfg = defaultPlotConfig(fresh.name);
  state.xCol = "";
  state.yCol = "";
  state.groupCol = "";
  state.factorBCol = "";

  if (name.includes("Hooke")) {
    Object.assign(state.plotCfg, {
      chartType: "scatter",
      axisNotation: "ib",
      xErrSource: "column",
      xErrCol: "Δx",
      yErrSource: "column",
      yErrCol: "Δy",
      fitType: "linear",
      showIbGradients: true,
      showCiBand: false,
    });
    state.testId = "ib_gradient";
  } else if (name.includes("Pendulum")) {
    Object.assign(state.plotCfg, {
      chartType: "scatter",
      axisNotation: "ib",
      xErrSource: "column",
      xErrCol: "Δx",
      yErrSource: "column",
      yErrCol: "Δy",
      fitType: "linear",
      linearizeX: "none",
      linearizeY: "square",
      showIbGradients: true,
      showCiBand: false,
    });
    state.testId = "linearize";
  } else if (name.includes("Plant Growth")) {
    Object.assign(state.plotCfg, { chartType: "box", sigOverlay: "brackets_stars" });
    state.testId = "tukey_hsd";
  } else if (name.includes("Two-Way")) {
    Object.assign(state.plotCfg, { chartType: "box" });
    state.testId = "anova_twoway";
    setAdvancedMode(true);
  } else if (name.includes("Paired")) {
    Object.assign(state.plotCfg, { chartType: "box" });
    state.testId = "ttest_paired";
    setAdvancedMode(true);
  } else if (name.includes("Environmental")) {
    Object.assign(state.plotCfg, { chartType: "heatmap" });
    state.testId = "corr_matrix";
    setAdvancedMode(true);
  } else if (name.includes("Chi-Square")) {
    Object.assign(state.plotCfg, { chartType: "bar_contingency" });
    state.testId = "chi2_independence";
  } else if (name.includes("Enzyme")) {
    Object.assign(state.plotCfg, { chartType: "line", axisNotation: "ib" });
    state.testId = "descriptives";
  }

  refreshFromDataset({ runTest: true });
  setActiveView("diagram");
}

function refreshFromDataset({ runTest = true } = {}) {
  populateColumnSelects();
  syncControlsFromState();
  renderDataGrid();
  if (runTest) runActiveTest({ autoSwitchPlot: false });
  else redrawPlot();
}

// ---- 3-Step Interactive Statistical Test Wizard ---------------------------

const wizState = { step: 1, goal: "compare", design: "3plus", paired: false, normal: true, equalVar: true, relSub: "linear_corr", multiSub: "corr_matrix", autoNote: "" };

function openWizard() {
  // Auto-inspect dataset
  const numCols = state.dataset.numericColumns();
  const catCols = state.dataset.categoricalColumns();
  const fmt = state.dataset.detectFormat();
  const groups = fmt === "long" && catCols.length && numCols.length
    ? state.dataset.extractGroups({ groupCol: catCols[0], valueCol: numCols[0] })
    : state.dataset.extractGroups({ wideCols: numCols });
  const k = Object.keys(groups).length;
  wizState.design = catCols.length >= 2 && numCols.length >= 1 ? "twoway" : k <= 1 ? "1" : k === 2 ? "2" : "3plus";
  wizState.autoNote = "";
  wizState.normal = true;
  wizState.equalVar = true;
  if (k >= 2) {
    try {
      const { notices } = checkGroupAssumptions(groups, 0.05);
      wizState.normal = !notices.some((n) => !n.passed && n.summary.includes("Normality"));
      wizState.equalVar = !notices.some((n) => !n.passed && n.summary.toLowerCase().includes("variance"));
      wizState.autoNote = wizState.normal && wizState.equalVar
        ? `Auto-checked your ${k} groups: normality & equal variance checks passed.`
        : "Auto-checked your data: " + notices.filter((n) => !n.passed).map((n) => n.summary).join(" ");
    } catch (_) {}
  }
  wizState.step = 1;
  renderWizardStep();
  $("modal-wizard").showModal();
}

function renderWizardStep() {
  const body = $("wiz-body");
  const badge = $("wiz-step-badge");
  const head = $("wiz-heading");
  const backBtn = $("wiz-back");
  const nextBtn = $("wiz-next");

  backBtn.hidden = wizState.step <= 1;
  nextBtn.hidden = wizState.step !== 2;

  if (wizState.step === 1) {
    badge.textContent = "STEP 1 OF 3";
    head.textContent = "What do you want to discover from your data?";
    const opts = [
      ["compare", "📊", "Compare Groups (e.g. Control vs Treatment)", "See if different groups have meaningfully different averages (t-test, ANOVA, or non-parametric)"],
      ["relationship", "📈", "Graph X vs Y (Best-Fit, Linearize, or Error Bars)", "Draw a line of best fit, straighten a curved graph, check correlation (r), or add IB worst-fit lines"],
      ["categorical", "🧩", "Compare Category Counts (e.g. Pass vs Fail)", "Check if two category columns are connected using a Chi-Square test"],
      ["multivariate", "🔬", "Advanced Multi-Variable & Study Planning", "Correlation heatmap, PCA, multiple/logistic regression, or sample size calculator"],
    ];
    body.innerHTML = "";
    opts.forEach(([id, ic, title, sub]) => {
      const b = document.createElement("button");
      b.className = "wiz-card";
      b.innerHTML = `<span class="wiz-icon">${ic}</span><div><div class="wiz-title">${title}</div><div class="wiz-sub">${sub}</div></div>`;
      b.addEventListener("click", () => {
        wizState.goal = id;
        wizState.step = 2;
        renderWizardStep();
      });
      body.appendChild(b);
    });
  } else if (wizState.step === 2) {
    badge.textContent = "STEP 2 OF 3";
    head.textContent = "Tell us a little about your data";
    if (wizState.goal === "compare") {
      body.innerHTML =
        (wizState.autoNote ? `<div class="${wizState.normal && wizState.equalVar ? "ok-banner" : "warn-banner"}">${wizState.autoNote}</div>` : "") +
        `<label class="muted">How many groups or factors are you comparing?</label>
        <select id="wiz-design">
          <option value="1">1 group compared against a benchmark value</option>
          <option value="2">2 groups (e.g. Control vs Treatment)</option>
          <option value="3plus">3 or more groups (e.g. Control, Dose 1, Dose 2)</option>
          <option value="twoway">2 categorical factors (Two-Way ANOVA)</option>
        </select>
        <label class="check-row"><input type="checkbox" id="wiz-paired" ${wizState.paired ? "checked" : ""}/> Same subjects measured repeatedly / before &amp; after</label>
        <label class="check-row"><input type="checkbox" id="wiz-normal" ${wizState.normal ? "checked" : ""}/> Data is roughly bell-shaped / normal (parametric)</label>
        <label class="check-row"><input type="checkbox" id="wiz-eqvar" ${wizState.equalVar ? "checked" : ""}/> Groups have roughly similar spread / variance</label>`;
      $("wiz-design").value = wizState.design;
      $("wiz-design").onchange = (e) => (wizState.design = e.target.value);
      $("wiz-paired").onchange = (e) => (wizState.paired = e.target.checked);
      $("wiz-normal").onchange = (e) => (wizState.normal = e.target.checked);
      $("wiz-eqvar").onchange = (e) => (wizState.equalVar = e.target.checked);
    } else if (wizState.goal === "relationship") {
      body.innerHTML = `
        <label class="muted">What kind of X–Y analysis do you need?</label>
        <select id="wiz-rel">
          <option value="ib_gradient">IB / Physics Lab: Best-fit + Max/Min worst-fit lines through error bars</option>
          <option value="linearize">Linearize nonlinear data (y² vs x, ln y vs x, y vs 1/x) &amp; propagate uncertainties</option>
          <option value="linear_corr">Measure correlation strength (Pearson's r or Spearman's ρ)</option>
          <option value="curve_fit">Fit a curve (Linear, Polynomial, Exponential, Power, Log)</option>
        </select>
        <label class="check-row"><input type="checkbox" id="wiz-normal" ${wizState.normal ? "checked" : ""}/> Relationship is roughly linear without severe outliers (parametric)</label>`;
      $("wiz-rel").value = wizState.relSub;
      $("wiz-rel").onchange = (e) => (wizState.relSub = e.target.value);
      $("wiz-normal").onchange = (e) => (wizState.normal = e.target.checked);
    } else if (wizState.goal === "categorical") {
      const cats = state.dataset.categoricalColumns();
      body.innerHTML = `<div class="${cats.length >= 2 ? "ok-banner" : "warn-banner"}">${cats.length >= 2 ? `Detected categorical columns: ${cats.join(", ")}` : "Make sure your sheet has 2 categorical columns (e.g. Method & Pass/Fail)."}</div>
      <p class="muted">StatLab will run Chi-Square Test of Independence with Cramér's V and draw a grouped count bar chart.</p>`;
    } else {
      body.innerHTML = `
        <label class="muted">Which multi-variable or study-planning tool do you need?</label>
        <select id="wiz-multi">
          <option value="corr_matrix">Correlation Matrix Heatmap (all pairs of numeric variables)</option>
          <option value="pca">Principal Component Analysis (PCA Biplot)</option>
          <option value="multiple_regression">Multiple Linear Regression (predict Y from several X columns)</option>
          <option value="logistic_regression">Binary Logistic Regression (predict 0/1 outcome)</option>
          <option value="power_analysis">Power &amp; Sample Size Calculator</option>
        </select>`;
      $("wiz-multi").value = wizState.multiSub;
      $("wiz-multi").onchange = (e) => (wizState.multiSub = e.target.value);
    }
  } else {
    badge.textContent = "STEP 3 OF 3";
    head.textContent = "Click a test to run it and generate your diagram";
    const recs = getWizardRecs();
    body.innerHTML = "";
    recs.forEach((rec, i) => {
      const b = document.createElement("button");
      b.className = `wiz-card ${i === 0 ? "recommended" : ""}`;
      b.innerHTML = `<span class="wiz-icon">${i === 0 ? "★" : "•"}</span><div><div class="wiz-title">${rec.name} ${i === 0 ? "(Recommended)" : ""}</div><div class="wiz-sub">${rec.reason}</div></div>`;
      b.addEventListener("click", () => {
        $("modal-wizard").close();
        switchToTest(rec.id, rec.overrides);
        setActiveView("diagram");
      });
      body.appendChild(b);
    });
  }
}

function getWizardRecs() {
  if (wizState.goal === "compare") {
    if (wizState.design === "twoway") {
      return [
        { id: "anova_twoway", name: "Two-Way ANOVA", reason: "Tests Factor A, Factor B, and their interaction simultaneously.", overrides: { chartType: "box" } },
        { id: "tukey_hsd", name: "One-Way ANOVA + Tukey's HSD", reason: "Alternative if combining into one grouping factor.", overrides: { chartType: "box", sigOverlay: "brackets_stars" } },
      ];
    }
    if (wizState.design === "1") return [{ id: "ttest_1samp", name: "One-Sample t-Test", reason: "Compares one group mean against a benchmark μ₀.", overrides: { chartType: "histogram" } }];
    if (wizState.design === "2") {
      if (wizState.paired) return wizState.normal
        ? [{ id: "ttest_paired", name: "Paired-Samples t-Test", reason: "Matched / before-after parametric comparison.", overrides: { chartType: "box" } }]
        : [{ id: "wilcoxon", name: "Wilcoxon Signed-Rank Test", reason: "Non-parametric paired comparison.", overrides: { chartType: "violin" } }];
      if (!wizState.normal) return [{ id: "mann_whitney", name: "Mann-Whitney U Test", reason: "Non-parametric 2-group comparison.", overrides: { chartType: "violin" } }];
      if (!wizState.equalVar) return [{ id: "ttest_welch", name: "Welch's Independent t-Test", reason: "Robust 2-group t-test for unequal variances.", overrides: { chartType: "box" } }];
      return [{ id: "ttest_ind", name: "Student's Independent t-Test", reason: "Parametric 2-group comparison.", overrides: { chartType: "box" } }];
    }
    if (wizState.paired) return wizState.normal
      ? [{ id: "anova_rm", name: "Repeated-Measures ANOVA", reason: "Same subjects across 3+ conditions.", overrides: { chartType: "box" } }]
      : [{ id: "friedman", name: "Friedman Test", reason: "Non-parametric repeated-measures test.", overrides: { chartType: "violin" } }];
    if (!wizState.normal) return [{ id: "kruskal", name: "Kruskal-Wallis + Dunn's Post-Hoc", reason: "Non-parametric 3+ group comparison.", overrides: { chartType: "violin", sigOverlay: "brackets_stars" } }];
    if (!wizState.equalVar) return [{ id: "anova_welch", name: "Welch's ANOVA + Games-Howell", reason: "Robust 3+ group ANOVA for unequal variances.", overrides: { chartType: "box", sigOverlay: "brackets_stars" } }];
    return [
      { id: "tukey_hsd", name: "One-Way ANOVA + Tukey's HSD", reason: "Compare 3+ group means with pairwise CIs & CLD letters.", overrides: { chartType: "box", sigOverlay: "brackets_stars" } },
      { id: "kruskal", name: "Kruskal-Wallis + Dunn's", reason: "Non-parametric alternative.", overrides: { chartType: "violin", sigOverlay: "brackets_stars" } },
    ];
  }
  if (wizState.goal === "relationship") {
    if (wizState.relSub === "ib_gradient") {
      return [
        { id: "ib_gradient", name: "IB Max/Min Gradient (Worst-Fit) Analysis", reason: "Draws best-fit + steepest & shallowest lines through X/Y error bars.", overrides: { chartType: "scatter", fitType: "linear", showIbGradients: true, showCiBand: false, axisNotation: "ib" } },
        { id: "pearson", name: "Pearson's Correlation (r)", reason: "Measure linear correlation strength r and p-value.", overrides: { chartType: "scatter", fitType: "linear" } },
      ];
    }
    if (wizState.relSub === "linearize") {
      return [
        { id: "linearize", name: "Data Linearization & Model Comparison", reason: "Auto-detects the best linearizing transform, compares candidate models by R², and propagates uncertainties.", overrides: { chartType: "scatter", fitType: "linear", showCiBand: true } },
        { id: "ib_gradient", name: "IB Max/Min Gradient Analysis", reason: "Add worst-fit gradient lines through propagated error bars.", overrides: { chartType: "scatter", fitType: "linear", showIbGradients: true, axisNotation: "ib" } },
      ];
    }
    if (wizState.relSub === "curve_fit") {
      return [{ id: "regression_fit", name: "Curve Fit (Linear / Poly / Exp / Power / Log)", reason: "Fit mathematical trendlines with R² & residuals.", overrides: { chartType: "scatter", fitType: "linear", showCiBand: true } }];
    }
    return wizState.normal
      ? [
          { id: "pearson", name: "Pearson's Correlation (r)", reason: "Linear correlation with 95% CI and R².", overrides: { chartType: "scatter", fitType: "linear", showCiBand: true } },
          { id: "spearman", name: "Spearman's Rank Correlation (ρ)", reason: "Non-parametric monotonic alternative.", overrides: { chartType: "scatter", fitType: "linear" } },
        ]
      : [
          { id: "spearman", name: "Spearman's Rank Correlation (ρ)", reason: "Robust non-parametric rank correlation.", overrides: { chartType: "scatter", fitType: "linear" } },
          { id: "kendall", name: "Kendall's Tau (τ)", reason: "Concordant-pair correlation for small samples.", overrides: { chartType: "scatter", fitType: "linear" } },
        ];
  }
  if (wizState.goal === "categorical") {
    return [{ id: "chi2_independence", name: "Chi-Square Test of Independence", reason: "Tests association between two categorical columns.", overrides: { chartType: "bar_contingency" } }];
  }
  const spec = TEST_CATALOG.find((t) => t.id === wizState.multiSub);
  return [{ id: wizState.multiSub, name: spec?.name || wizState.multiSub, reason: spec?.desc || "", overrides: { chartType: spec?.defaultPlot || "heatmap" } }];
}

// ---- Multi-Format Image Export & Clipboard --------------------------------

function safeSlug() {
  return (state.plotCfg.title || state.dataset.name || "statlab_figure")
    .replace(/[^a-z0-9_-]+/gi, "_")
    .replace(/^_|_$/g, "") || "figure";
}

function renderExportSVG(width, height, transparent) {
  const evalDs = resolveDatasetFormulas(state.dataset);
  return renderSVGPlot(evalDs, state.plotCfg, {
    xCol: state.xCol,
    yCol: state.yCol,
    groupCol: state.groupCol || null,
    statResult: state.lastResult,
    excludeOutliers: state.excludeOutliers,
    width,
    height,
    transparent,
  });
}

async function copyImageToClipboard() {
  try {
    const svg = renderExportSVG(840, 560, false);
    const pngBlob = await svgToRasterBlob(svg, { width: 840, height: 560, dpi: 220, mime: "image/png", transparent: false });
    if (navigator.clipboard && window.ClipboardItem) {
      await navigator.clipboard.write([new window.ClipboardItem({ "image/png": pngBlob })]);
      setStatus("Copied crisp PNG to clipboard (ready to Ctrl+V into Docs / Word / Slides)");
    } else {
      triggerDownload(pngBlob, `${safeSlug()}.png`);
      setStatus("Clipboard image API unavailable in this context — downloaded PNG instead");
    }
  } catch (err) {
    setStatus(`Clipboard copy notice: ${err.message}`);
  }
}

async function handleExport(batch = false) {
  const fmt = $("exp-format").value;
  const dpi = Number($("exp-dpi").value) || 300;
  const w = Math.max(400, Number($("exp-w").value) || 840);
  const h = Math.max(300, Number($("exp-h").value) || 560);
  const transparent = $("exp-transparent").checked;
  const slug = safeSlug();

  const svgSolid = renderExportSVG(w, h, false);
  const svgExport = renderExportSVG(w, h, transparent);

  if (batch) {
    triggerDownload(await svgToRasterBlob(svgExport, { width: w, height: h, dpi, mime: "image/png", transparent }), `${slug}.png`);
    triggerDownload(svgToBlob(svgExport), `${slug}.svg`);
    triggerDownload(await svgToPdfBlob(svgSolid, { width: w, height: h, dpi }), `${slug}.pdf`);
    setStatus(`Batch exported ${slug}.png, ${slug}.svg, and ${slug}.pdf (${dpi} DPI)`);
  } else if (fmt === "svg") {
    triggerDownload(svgToBlob(svgExport), `${slug}.svg`);
    setStatus(`Exported vector SVG: ${slug}.svg`);
  } else if (fmt === "pdf") {
    triggerDownload(await svgToPdfBlob(svgSolid, { width: w, height: h, dpi }), `${slug}.pdf`);
    setStatus(`Exported PDF: ${slug}.pdf (${dpi} DPI)`);
  } else if (fmt === "webp") {
    triggerDownload(await svgToRasterBlob(svgExport, { width: w, height: h, dpi, mime: "image/webp", transparent }), `${slug}.webp`);
    setStatus(`Exported WebP: ${slug}.webp (${dpi} DPI)`);
  } else {
    triggerDownload(await svgToRasterBlob(svgExport, { width: w, height: h, dpi, mime: "image/png", transparent }), `${slug}.png`);
    setStatus(`Exported PNG: ${slug}.png (${dpi} DPI)`);
  }
  $("modal-export").close();
}

// ---- Modals: Column Meta & IB Replicate Aggregator ------------------------

function renderCitationsModal() {
  const list = $("cite-list");
  if (!list) return;
  const incDate = $("chk-cite-date")?.checked !== false;
  list.innerHTML = "";

  const copyWithFeedback = async (text, btn, origLabel, statusMsg) => {
    try {
      await navigator.clipboard.writeText(text);
    } catch (_) {
      const ta = document.createElement("textarea");
      ta.value = text;
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      ta.remove();
    }
    setStatus(statusMsg);
    btn.textContent = "✓ Copied";
    setTimeout(() => { btn.textContent = origLabel; }, 1400);
  };

  generateCitations({ includeAccessDate: incDate }).forEach((entry) => {
    const card = document.createElement("div");
    card.className = "cite-card";

    const head = document.createElement("div");
    head.className = "cite-card-head";

    const left = document.createElement("div");
    left.className = "cite-card-left";
    const title = document.createElement("strong");
    title.style.fontSize = "13px";
    title.textContent = entry.styleName;
    const pill = document.createElement("span");
    pill.className = "pill";
    pill.textContent = `In-text: ${entry.inText}`;
    left.append(title, pill);

    const actions = document.createElement("div");
    actions.className = "cite-card-actions";
    const btnIn = document.createElement("button");
    btnIn.className = "btn btn-sm";
    btnIn.textContent = "Copy In-Text";
    btnIn.addEventListener("click", () => copyWithFeedback(entry.inText, btnIn, "Copy In-Text", `Copied ${entry.styleName} in-text citation`));
    const btnCopy = document.createElement("button");
    btnCopy.className = "btn btn-sm btn-primary";
    btnCopy.textContent = "Copy";
    btnCopy.addEventListener("click", () => copyWithFeedback(entry.reference, btnCopy, "Copy", `Copied ${entry.styleName} citation`));
    actions.append(btnIn, btnCopy);

    head.append(left, actions);

    const pre = document.createElement("pre");
    pre.className = entry.styleId === "bibtex" ? "cite-text cite-mono" : "cite-text";
    pre.textContent = entry.reference;

    card.append(head, pre);
    list.appendChild(card);
  });
}

function openCiteModal() {
  closeDataMenu();
  renderCitationsModal();
  $("modal-cite").showModal();
}

function openColMetaModal() {
  const body = $("col-meta-body");
  body.innerHTML = `<div class="meta-grid">
    <div class="meta-grid-hdr">Column</div><div class="meta-grid-hdr">Unit</div><div class="meta-grid-hdr">± Uncertainty</div><div class="meta-grid-hdr">Mode</div>
    ${state.dataset.columns
      .map(
        (c, i) => `
      <input type="text" data-cm-name="${i}" value="${c.name}"/>
      <input type="text" data-cm-unit="${i}" value="${c.unit}"/>
      <input type="text" data-cm-unc="${i}" value="${c.uncertainty}"/>
      <select data-cm-mode="${i}">
        <option value="fixed" ${c.uncertainty_mode === "fixed" ? "selected" : ""}>Fixed ±</option>
        <option value="percent" ${c.uncertainty_mode === "percent" ? "selected" : ""}>%</option>
        <option value="none" ${c.uncertainty_mode === "none" ? "selected" : ""}>None</option>
      </select>`
      )
      .join("")}
  </div>`;
  $("modal-col-meta").showModal();
}

function openReplicatesModal() {
  const numCols = state.dataset.numericColumns();
  if (numCols.length < 2) {
    setStatus("Need an X column plus 2+ trial columns to aggregate replicates.");
    return;
  }
  const names = state.dataset.colNames();
  const body = $("replicates-body");
  body.innerHTML = `
    <div class="field-row"><label>IV (X) Col</label><select id="rep-x">${names.map((n) => `<option value="${n}">${n}</option>`).join("")}</select></div>
    <div class="field-row"><label>Instr. ±</label><input type="number" id="rep-inst" step="0.01" min="0" value="0"/></div>
    <div class="muted" style="margin-top:4px;">Select trial columns to combine into Mean, SD, SEM, Half-Range &amp; Combined ±:</div>
    <div id="rep-trials">${numCols.slice(1).map((c) => `<label class="check-row"><input type="checkbox" value="${c}" checked/> ${c}</label>`).join("")}</div>`;
  $("modal-replicates").showModal();
}

function openLinearizeModal() {
  const numCols = state.dataset.numericColumns();
  if (numCols.length < 2) {
    setStatus("Need at least 2 numeric columns (X and Y) to linearize data.");
    return;
  }
  const names = state.dataset.colNames();
  const optList = (sel) => names.map((n) => `<option value="${n}" ${n === sel ? "selected" : ""}>${prettyVarName(n)}</option>`).join("");
  const errList = (sel) => `<option value="">(From column metadata / None)</option>` + optList(sel);
  const curPreset = matchPresetId(state.plotCfg.linearizeX || "none", state.plotCfg.linearizeY || "none");
  const presetOpts = `<option value="auto" ${curPreset === "none" ? "selected" : ""}>✦ Auto-Detect Best (Highest R²)</option>` +
    LINEARIZATION_PRESETS.map(([id, lbl]) => `<option value="${id}" ${id === curPreset && curPreset !== "none" ? "selected" : ""}>${lbl}</option>`).join("") +
    `<option value="custom" ${curPreset === "custom" ? "selected" : ""}>Custom X / Y Transform</option>`;
  const trOpts = (sel) => AXIS_TRANSFORMS.map(([id, lbl]) => `<option value="${id}" ${id === sel ? "selected" : ""}>${lbl}</option>`).join("");

  $("linearize-body").innerHTML = `
    <p class="muted">Transform X and/or Y columns into linear form and automatically propagate Δx/Δy uncertainties.</p>
    <div class="field-row"><label>X Column</label><select id="lin-m-x">${optList(state.xCol || numCols[0])}</select></div>
    <div class="field-row"><label>Y Column</label><select id="lin-m-y">${optList(state.yCol || numCols[1])}</select></div>
    <div class="field-row"><label>Δx Column</label><select id="lin-m-dx">${errList(state.plotCfg.xErrCol || "")}</select></div>
    <div class="field-row"><label>Δy Column</label><select id="lin-m-dy">${errList(state.plotCfg.yErrCol || "")}</select></div>
    <div class="field-row"><label>Preset</label><select id="lin-m-preset">${presetOpts}</select></div>
    <div class="field-row"><label>X Transform</label><select id="lin-m-tx">${trOpts(state.plotCfg.linearizeX || "none")}</select></div>
    <div class="field-row"><label>Y Transform</label><select id="lin-m-ty">${trOpts(state.plotCfg.linearizeY || "none")}</select></div>
    <div class="field-row"><label>Custom Power</label><div class="triple-input">
      <input type="number" id="lin-m-xp" step="0.5" value="${state.plotCfg.linearizeXPower ?? 2}" title="X exponent"/>
      <input type="number" id="lin-m-yp" step="0.5" value="${state.plotCfg.linearizeYPower ?? 2}" title="Y exponent"/>
      <span class="muted" style="align-self:center;padding:0 4px;">X^p / Y^p</span>
    </div></div>
    <div class="field-row"><label>± Propagation</label><select id="lin-m-unc">
      <option value="calculus" ${state.plotCfg.uncPropMethod === "calculus" ? "selected" : ""}>First-Order Propagation (|f'(v)|·Δv)</option>
      <option value="half_range" ${state.plotCfg.uncPropMethod === "half_range" ? "selected" : ""}>IB Max/Min Half-Range (|f(v+Δv)−f(v−Δv)|/2)</option>
    </select></div>
    <label class="check-row"><input type="checkbox" id="lin-m-append" checked/> Keep original columns (append linearized columns on the right)</label>`;

  $("lin-m-preset").addEventListener("change", () => {
    const pid = $("lin-m-preset").value;
    if (pid === "auto" || pid === "custom") return;
    const [tx, ty] = resolvePresetTransforms(pid);
    $("lin-m-tx").value = tx;
    $("lin-m-ty").value = ty;
  });
  ["lin-m-tx", "lin-m-ty"].forEach((id) => {
    $(id).addEventListener("change", () => {
      $("lin-m-preset").value = matchPresetId($("lin-m-tx").value, $("lin-m-ty").value);
    });
  });

  $("modal-linearize").showModal();
}

function autoLinearizeActive() {
  const evalDs = resolveDatasetFormulas(state.dataset);
  if (!state.xCol || !state.yCol) {
    setStatus("Select numeric X and Y columns first to auto-linearize.");
    return;
  }
  const paired = evalDs.pairedNumericColumns([state.xCol, state.yCol], { excludeOutliers: state.excludeOutliers });
  const best = detectBestLinearization(paired[state.xCol], paired[state.yCol]);
  if (!best) {
    setStatus("Need at least 3 paired numeric points to auto-linearize.");
    return;
  }
  state.plotCfg.chartType = "scatter";
  state.plotCfg.fitType = "linear";
  state.plotCfg.linearizeX = best.xTransform;
  state.plotCfg.linearizeY = best.yTransform;
  state.testId = "linearize";
  syncControlsFromState();
  runActiveTest({ autoSwitchPlot: false });
  setStatus(`Auto-linearized: ${best.label} (R² = ${best.r2Linear.toFixed(4)})`);
}

// ---- View Switching, Menus & Event Wiring ---------------------------------

function setActiveView(view) {
  document.querySelectorAll(".seg-btn").forEach((b) => b.classList.toggle("active", b.dataset.view === view));
  $("view-diagram").hidden = view !== "diagram";
  $("view-data").hidden = view !== "data";
  $("view-finalize").hidden = view !== "finalize";
  if (view === "finalize") {
    state.syncing = true;
    syncFinalizeFromState();
    state.syncing = false;
  }
  if (view === "diagram" || view === "finalize") {
    const hostId = view === "finalize" ? "fin-plot-host" : "plot-host";
    if (state.dirtyViews.has(view) || !$(hostId).innerHTML) {
      requestAnimationFrame(() => redrawPlot());
    }
  }
}

function closeDataMenu() {
  $("data-menu").classList.remove("open");
  $("btn-data-menu").setAttribute("aria-expanded", "false");
  $("lab-tools-menu")?.classList.remove("open");
  $("graph-opts-menu")?.classList.remove("open");
  $("btn-graph-opts")?.setAttribute("aria-expanded", "false");
}

function wireEvents() {
  // Dropdown menus
  $("btn-data-menu").addEventListener("click", (e) => {
    e.stopPropagation();
    $("lab-tools-menu")?.classList.remove("open");
    $("graph-opts-menu")?.classList.remove("open");
    $("btn-graph-opts")?.setAttribute("aria-expanded", "false");
    const open = $("data-menu").classList.toggle("open");
    $("btn-data-menu").setAttribute("aria-expanded", String(open));
  });
  $("btn-lab-tools")?.addEventListener("click", (e) => {
    e.stopPropagation();
    $("data-menu").classList.remove("open");
    $("graph-opts-menu")?.classList.remove("open");
    $("btn-graph-opts")?.setAttribute("aria-expanded", "false");
    $("lab-tools-menu")?.classList.toggle("open");
  });
  $("btn-graph-opts")?.addEventListener("click", (e) => {
    e.stopPropagation();
    $("data-menu").classList.remove("open");
    $("btn-data-menu").setAttribute("aria-expanded", "false");
    $("lab-tools-menu")?.classList.remove("open");
    const menu = $("graph-opts-menu");
    const willOpen = !menu.classList.contains("open");
    if (willOpen) populateGraphElementsMenu();
    menu.classList.toggle("open", willOpen);
    $("btn-graph-opts").setAttribute("aria-expanded", String(willOpen));
  });
  $("graph-opts-menu")?.addEventListener("click", (e) => {
    e.stopPropagation();
  });
  document.addEventListener("click", (e) => {
    if (
      !$("data-dropdown").contains(e.target) &&
      !$("lab-tools-dropdown")?.contains(e.target) &&
      !$("graph-opts-dropdown")?.contains(e.target)
    ) {
      closeDataMenu();
    }
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeDataMenu();
  });

  // Simple <-> Advanced Options toggle
  $("chk-adv-mode").addEventListener("change", () => {
    setAdvancedMode($("chk-adv-mode").checked);
    setStatus(state.advancedMode ? "Advanced options unlocked (all 26 tests, custom transforms, style)" : "Simple mode active — essentials only");
  });

  // Flag Outliers slider switch on Data Table toolbar (Graph tab uses Graph Elements menu)
  $("chk-sheet-flag-out")?.addEventListener("change", (e) => {
    if (state.syncing) return;
    setFlagOutliers(e.target.checked);
  });

  // Formula & Layout sheet tools toggle
  $("btn-sheet-tools")?.addEventListener("click", () => {
    const btn = $("btn-sheet-tools");
    const show = $("xl-struct-bar").hidden;
    $("xl-struct-bar").hidden = !show;
    $("xl-formula-bar").hidden = !show;
    btn.classList.toggle("active-toggle", show);
    if (show) spreadsheet?._updateFormulaBar();
  });

  // Independent X & Y Error Bars controls
  $("sel-xerr").addEventListener("change", () => {
    if (state.syncing) return;
    const src = $("sel-xerr").value || "none";
    state.plotCfg.xErrSource = src;
    if (src !== "none") {
      state.plotCfg.showErrorBars = true;
      state.plotCfg.showXErrorBars = true;
    }
    syncErrColVisibility();
    redrawPlot();
  });
  $("sel-yerr").addEventListener("change", () => {
    if (state.syncing) return;
    const src = $("sel-yerr").value || "none";
    state.plotCfg.yErrSource = src;
    if (src !== "none") {
      state.plotCfg.showErrorBars = true;
      state.plotCfg.showYErrorBars = true;
    }
    syncErrColVisibility();
    redrawPlot();
  });
  ["sel-xerr-col", "sel-yerr-col"].forEach((id) => {
    $(id).addEventListener("change", () => {
      if (state.syncing) return;
      refreshVariableTooltips();
      redrawPlot();
    });
  });

  // View switcher
  document.querySelectorAll(".seg-btn").forEach((b) => b.addEventListener("click", () => setActiveView(b.dataset.view)));
  $("btn-goto-tables").addEventListener("click", () => setActiveView("data"));

  // UI Light/Dark toggle & Fullscreen
  $("btn-ui-theme").addEventListener("click", () => {
    const cur = document.documentElement.getAttribute("data-ui-theme");
    const next = cur === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-ui-theme", next);
    $("btn-ui-theme").textContent = next === "dark" ? "☀" : "☾";
  });

  $("btn-fullscreen").addEventListener("click", () => {
    if (!document.fullscreenElement) document.documentElement.requestFullscreen?.();
    else document.exitFullscreen?.();
  });
  document.addEventListener("fullscreenchange", () => requestAnimationFrame(() => redrawPlot()));

  // Modal close buttons
  document.querySelectorAll("[data-close]").forEach((b) => {
    b.addEventListener("click", () => $(b.dataset.close).close());
  });

  // Wizard
  $("btn-wizard").addEventListener("click", openWizard);
  $("btn-wizard-inline").addEventListener("click", openWizard);
  $("wiz-back").addEventListener("click", () => { wizState.step = Math.max(1, wizState.step - 1); renderWizardStep(); });
  $("wiz-next").addEventListener("click", () => { wizState.step = 3; renderWizardStep(); });

  // Export & Copy
  $("btn-copy-img").addEventListener("click", copyImageToClipboard);
  $("btn-export").addEventListener("click", () => $("modal-export").showModal());
  $("btn-export-single").addEventListener("click", () => handleExport(false));
  $("btn-export-batch").addEventListener("click", () => handleExport(true));

  // Data menu actions & Empty-State buttons
  $("mi-new").addEventListener("click", newBlankProject);
  $("mi-paste").addEventListener("click", openPasteWizard);
  $("btn-grid-paste").addEventListener("click", openPasteWizard);
  $("btn-empty-paste").addEventListener("click", openPasteWizard);
  $("btn-empty-open").addEventListener("click", () => $("hidden-file-input").click());
  $("btn-empty-sheet").addEventListener("click", () => setActiveView("data"));
  $("mi-transpose")?.addEventListener("click", transposeActiveDataset);
  $("btn-transpose")?.addEventListener("click", transposeActiveDataset);
  $("btn-grid-transpose")?.addEventListener("click", transposeActiveDataset);
  document.querySelectorAll(".chip-btn[data-sample]").forEach((btn) => {
    btn.addEventListener("click", () => loadExample(btn.dataset.sample));
  });

  // Drag & Drop CSV/TSV/JSON/.statlab directly onto canvas card
  const canvasCard = $("canvas-card");
  canvasCard.addEventListener("dragover", (e) => {
    e.preventDefault();
    canvasCard.classList.add("drag-over");
  });
  canvasCard.addEventListener("dragleave", () => canvasCard.classList.remove("drag-over"));
  canvasCard.addEventListener("drop", async (e) => {
    e.preventDefault();
    canvasCard.classList.remove("drag-over");
    const file = e.dataTransfer?.files?.[0];
    if (file) await loadUploadedFile(file);
  });

  // 2-Step Paste Wizard handlers
  $("paste-textarea").addEventListener("input", updatePasteStep1Status);
  $("btn-paste-next").addEventListener("click", () => {
    pwState.grid = parseRawGrid($("paste-textarea").value);
    if (!pwState.grid.length) return;
    const { orientation, reason } = detectPasteOrientation(pwState.grid);
    pwState.orientation = orientation;
    pwState.autoReason = reason;
    $("pw-ori-rows").checked = orientation === "rows";
    $("pw-ori-cols").checked = orientation !== "rows";
    reloadPasteItems(true);
    showPasteStep(2);
  });
  $("btn-paste-back").addEventListener("click", () => showPasteStep(1));
  [$("pw-ori-cols"), $("pw-ori-rows")].forEach((rb) => {
    rb.addEventListener("change", () => {
      const nextOri = $("pw-ori-rows").checked ? "rows" : "columns";
      if (nextOri === pwState.orientation) return;
      pwState.orientation = nextOri;
      reloadPasteItems(true);
    });
  });
  $("pw-has-headers").addEventListener("change", () => {
    pwState.hasHeaders = $("pw-has-headers").checked;
    reloadPasteItems(false);
  });
  $("pw-quick-trials").addEventListener("click", () => {
    pwState.roles = pwState.names.map((_, i) => (i === 0 ? "x" : "trial"));
    renderPastePreviewTable();
  });
  $("pw-quick-xy").addEventListener("click", () => {
    pwState.roles = pwState.names.map((_, i) => (i === 0 ? "x" : i === 1 ? "y" : "ignore"));
    renderPastePreviewTable();
  });
  $("pw-quick-groups").addEventListener("click", () => {
    pwState.roles = pwState.names.map(() => "group");
    renderPastePreviewTable();
  });

  $("btn-paste-confirm").addEventListener("click", () => {
    if (pwState.grid.length) {
      spreadsheet?.pushUndo();
      const { dataset, hints } = buildDatasetFromPasteWizard(pwState.grid, {
        orientation: pwState.orientation,
        roles: pwState.roles,
        names: pwState.names,
        hasHeaders: pwState.hasHeaders,
        datasetName: "Pasted Data",
      });
      if (pwState.roles.filter((r) => r === "trial").length >= 2) {
        hints.yErrSource = $("pw-trial-err").value || "sd";
      }
      state.dataset = dataset;
      state.plotCfg = defaultPlotConfig(state.dataset.name);
      state.xCol = state.yCol = state.groupCol = state.factorBCol = "";
      applyLayoutHints(hints);
      refreshFromDataset({ runTest: true });
      setActiveView("diagram");
      setStatus(`Imported ${state.dataset.rows.length} rows × ${state.dataset.columns.length} columns`);
    }
    $("modal-paste").close();
  });

  $("btn-apply-layout")?.addEventListener("click", () => {
    const layout = $("sel-data-layout")?.value || "auto";
    spreadsheet?.pushUndo();
    const hints = state.dataset.applyLayout(layout);
    applyLayoutHints(hints);
    refreshFromDataset({ runTest: true });
    setStatus(`Applied '${layout}' column structure`);
  });

  async function loadUploadedFile(file) {
    const text = await file.text();
    try {
      if (file.name.endsWith(".statlab")) {
        const proj = JSON.parse(text);
        state.dataset = Dataset.fromJSON(proj.dataset);
        const pc = proj.plot_config || {};
        state.plotCfg = {
          ...defaultPlotConfig(state.dataset.name),
          ...pc,
          chartType: pc.chartType ?? pc.chart_type ?? "scatter",
          fitType: pc.fitType ?? pc.fit_type ?? "none",
          sigOverlay: pc.sigOverlay ?? pc.sig_overlay ?? "brackets_stars",
          xErrSource: pc.xErrSource ?? pc.x_err_source ?? "none",
          yErrSource: pc.yErrSource ?? pc.y_err_source ?? "sd",
          xErrCol: pc.xErrCol ?? pc.x_err_col ?? "",
          yErrCol: pc.yErrCol ?? pc.y_err_col ?? "",
          showFitLine: pc.showFitLine ?? pc.show_fit_line ?? true,
          showErrorBars: pc.showErrorBars ?? pc.show_error_bars ?? true,
          showXErrorBars: pc.showXErrorBars ?? pc.show_x_error_bars ?? pc.showErrorBars ?? pc.show_error_bars ?? true,
          showYErrorBars: pc.showYErrorBars ?? pc.show_y_error_bars ?? pc.showErrorBars ?? pc.show_error_bars ?? true,
          showMean: pc.showMean ?? pc.show_mean ?? true,
          showKde: pc.showKde ?? pc.show_kde ?? true,
          showLegend: pc.showLegend ?? pc.show_legend ?? true,
          showJitter: pc.showJitter ?? pc.show_jitter ?? true,
          showCiBand: pc.showCiBand ?? pc.show_ci_band ?? false,
          showIbGradients: pc.showIbGradients ?? pc.show_ib_gradients ?? false,
          showEquationBox: pc.showEquationBox ?? pc.show_equation_box ?? true,
          showResiduals: pc.showResiduals ?? pc.show_residuals ?? false,
          showGrid: pc.showGrid ?? pc.show_grid ?? true,
          highlightOutliers: pc.highlightOutliers ?? pc.highlight_outliers ?? true,
          linearizeX: pc.linearizeX ?? pc.linearize_x ?? "none",
          linearizeY: pc.linearizeY ?? pc.linearize_y ?? "none",
          linearizeXPower: pc.linearizeXPower ?? pc.linearize_x_power ?? 2.0,
          linearizeYPower: pc.linearizeYPower ?? pc.linearize_y_power ?? 2.0,
          uncPropMethod: pc.uncPropMethod ?? pc.unc_prop_method ?? "calculus",
          fontFamily: pc.fontFamily ?? pc.font_family ?? "sans",
          fontSize: pc.fontSize ?? pc.font_size ?? 12,
          boldTitle: pc.boldTitle ?? pc.bold_title ?? true,
          dataColor: pc.dataColor ?? pc.data_color ?? "",
          fitColor: pc.fitColor ?? pc.fit_color ?? "",
          errorColor: pc.errorColor ?? pc.error_color ?? "",
          ciColor: pc.ciColor ?? pc.ci_color ?? "",
          outlierColor: pc.outlierColor ?? pc.outlier_color ?? "#EF4444",
          bgColor: pc.bgColor ?? pc.bg_color ?? "",
          dataAlpha: pc.dataAlpha ?? pc.data_alpha ?? 0.9,
          lineAlpha: pc.lineAlpha ?? pc.line_alpha ?? 1.0,
          ciAlpha: pc.ciAlpha ?? pc.ci_alpha ?? 0.16,
          markerSize: pc.markerSize ?? pc.marker_size ?? 6.0,
          lineWidth: pc.lineWidth ?? pc.line_width ?? 2.0,
          markerStyle: pc.markerStyle ?? pc.marker_style ?? "o",
          fitLinestyle: pc.fitLinestyle ?? pc.fit_linestyle ?? "-",
          errorCapsize: pc.errorCapsize ?? pc.error_capsize ?? 3.5,
          errorLinewidth: pc.errorLinewidth ?? pc.error_linewidth ?? 1.1,
          showBoxFrame: pc.showBoxFrame ?? pc.show_box_frame ?? false,
          gridStyle: pc.gridStyle ?? pc.grid_style ?? "--",
          gridAlpha: pc.gridAlpha ?? pc.grid_alpha ?? 0.65,
        };
        state.testId = proj.analysis_config?.test_id || "descriptives";
        if (!SIMPLE_TEST_IDS.has(state.testId) || !SIMPLE_CHART_IDS.has(state.plotCfg.chartType)) {
          setAdvancedMode(true);
        }
      } else if (file.name.endsWith(".json")) {
        const raw = JSON.parse(text);
        state.dataset = Array.isArray(raw)
          ? new Dataset(file.name.replace(/\.[^.]+$/, ""), Object.keys(raw[0] || {}).map((k) => ({ name: k })), raw.map((r) => Object.values(r).map(String)))
          : Dataset.fromJSON(raw);
        state.plotCfg = defaultPlotConfig(state.dataset.name);
      } else {
        state.dataset = parseRawText(text, file.name.replace(/\.[^.]+$/, ""));
        state.plotCfg = defaultPlotConfig(state.dataset.name);
      }
      state.xCol = state.yCol = state.groupCol = state.factorBCol = "";
      refreshFromDataset({ runTest: true });
      setActiveView("diagram");
      setStatus(`Loaded ${file.name}`);
    } catch (err) {
      setStatus(`Open error: ${err.message}`);
    }
  }

  $("mi-open").addEventListener("click", () => { closeDataMenu(); $("hidden-file-input").click(); });
  $("hidden-file-input").addEventListener("change", async (e) => {
    const file = e.target.files?.[0];
    if (file) await loadUploadedFile(file);
    e.target.value = "";
  });

  $("mi-save").addEventListener("click", () => {
    closeDataMenu();
    readControlsToState();
    const payload = {
      version: 1,
      dataset: state.dataset.toJSON(),
      plot_config: state.plotCfg,
      analysis_config: { test_id: state.testId },
    };
    triggerDownload(new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" }), `${safeSlug()}.statlab`);
    setStatus(`Saved ${safeSlug()}.statlab`);
  });

  $("mi-export-csv").addEventListener("click", () => {
    closeDataMenu();
    triggerDownload(new Blob([state.dataset.toCSV()], { type: "text/csv" }), `${safeSlug()}.csv`);
  });

  $("mi-cite")?.addEventListener("click", openCiteModal);
  $("btn-fin-cite")?.addEventListener("click", openCiteModal);
  $("chk-cite-date")?.addEventListener("change", renderCitationsModal);
  $("btn-cite-copy-all")?.addEventListener("click", async () => {
    const incDate = $("chk-cite-date")?.checked !== false;
    const allTxt = formatAllCitations({ includeAccessDate: incDate });
    try { await navigator.clipboard.writeText(allTxt); } catch (_) {}
    const btn = $("btn-cite-copy-all");
    btn.textContent = "✓ Copied All";
    setStatus("Copied all citation formats to clipboard");
    setTimeout(() => { btn.textContent = "Copy All Formats"; }, 1400);
  });

  $("mi-col-meta").addEventListener("click", () => { closeDataMenu(); openColMetaModal(); });
  $("btn-grid-meta").addEventListener("click", () => { closeDataMenu(); openColMetaModal(); });
  $("btn-col-meta-save").addEventListener("click", () => {
    state.dataset.columns.forEach((c, i) => {
      c.name = prettyVarName(document.querySelector(`[data-cm-name="${i}"]`).value.trim()) || c.name;
      c.unit = document.querySelector(`[data-cm-unit="${i}"]`).value.trim();
      c.uncertainty = document.querySelector(`[data-cm-unc="${i}"]`).value.trim();
      c.uncertainty_mode = document.querySelector(`[data-cm-mode="${i}"]`).value;
    });
    $("modal-col-meta").close();
    refreshFromDataset({ runTest: false });
  });

  $("mi-replicates").addEventListener("click", () => { closeDataMenu(); openReplicatesModal(); });
  $("btn-grid-agg").addEventListener("click", () => { closeDataMenu(); openReplicatesModal(); });
  $("mi-linearize").addEventListener("click", () => { closeDataMenu(); openLinearizeModal(); });
  $("btn-grid-lin").addEventListener("click", () => { closeDataMenu(); openLinearizeModal(); });
  $("btn-save-lin-sheet").addEventListener("click", openLinearizeModal);
  $("btn-auto-lin").addEventListener("click", autoLinearizeActive);
  $("btn-reset-lin")?.addEventListener("click", () => {
    state.syncing = true;
    state.plotCfg.linearizeX = "none";
    state.plotCfg.linearizeY = "none";
    $("sel-lin-x").value = "none";
    $("sel-lin-y").value = "none";
    $("sel-lin-preset").value = "none";
    $("row-lin-xpow").hidden = true;
    $("row-lin-ypow").hidden = true;
    $("btn-reset-lin").hidden = true;
    state.syncing = false;
    runActiveTest({ autoSwitchPlot: false, autoLinearize: false });
    setStatus("Restored raw (unlinearized) data");
  });

  $("btn-linearize-apply").addEventListener("click", () => {
    const xc = $("lin-m-x").value;
    const yc = $("lin-m-y").value;
    const dxc = $("lin-m-dx").value || null;
    const dyc = $("lin-m-dy").value || null;
    const pid = $("lin-m-preset").value;
    let tx = $("lin-m-tx").value;
    let ty = $("lin-m-ty").value;
    const xp = Number($("lin-m-xp").value) || 2.0;
    const yp = Number($("lin-m-yp").value) || 2.0;
    const um = $("lin-m-unc").value || "calculus";
    const appendColumns = $("lin-m-append").checked;
    if (xc && yc) {
      const evalDs = resolveDatasetFormulas(state.dataset);
      if (pid === "auto") {
        const paired = evalDs.pairedNumericColumns([xc, yc], { excludeOutliers: state.excludeOutliers });
        const best = detectBestLinearization(paired[xc], paired[yc]);
        if (best) { tx = best.xTransform; ty = best.yTransform; }
      }
      spreadsheet?.pushUndo();
      state.dataset = linearizeDataset(evalDs, xc, yc, {
        xTransform: tx, yTransform: ty, xPower: xp, yPower: yp,
        xErrCol: dxc, yErrCol: dyc, uncMethod: um, appendColumns,
      });
      state.plotCfg.linearizeX = "none";
      state.plotCfg.linearizeY = "none";
      state.plotCfg.chartType = "scatter";
      state.plotCfg.fitType = "linear";
      state.plotCfg.title = state.dataset.name;
      state.xCol = state.yCol = "";
      state.testId = (state.dataset.columnsWithRole("x_err").length || state.dataset.columnsWithRole("y_err").length) ? "ib_gradient" : "pearson";
      refreshFromDataset({ runTest: true });
      setActiveView("diagram");
      setStatus(`Materialized linearized columns (${tx} / ${ty}) into Data Sheet`);
    }
    $("modal-linearize").close();
  });

  $("sel-lin-preset").addEventListener("change", () => {
    if (state.syncing) return;
    const pid = $("sel-lin-preset").value;
    if (pid === "custom") return;
    const [tx, ty] = resolvePresetTransforms(pid);
    state.syncing = true;
    state.plotCfg.linearizeX = tx;
    state.plotCfg.linearizeY = ty;
    $("sel-lin-x").value = tx;
    $("sel-lin-y").value = ty;
    $("row-lin-xpow").hidden = tx !== "power";
    $("row-lin-ypow").hidden = ty !== "power";
    if ($("btn-reset-lin")) $("btn-reset-lin").hidden = tx === "none" && ty === "none";
    if ((tx !== "none" || ty !== "none") && $("sel-fit").value === "none") $("sel-fit").value = "linear";
    state.syncing = false;
    runActiveTest({ autoSwitchPlot: false, autoLinearize: false });
    if (tx === "none" && ty === "none") setStatus("Restored raw (unlinearized) data");
  });

  ["sel-lin-x", "sel-lin-y", "inp-lin-xpow", "inp-lin-ypow", "sel-unc-prop"].forEach((id) => {
    $(id).addEventListener("change", () => {
      if (state.syncing) return;
      const tx = $("sel-lin-x").value;
      const ty = $("sel-lin-y").value;
      state.syncing = true;
      state.plotCfg.linearizeX = tx;
      state.plotCfg.linearizeY = ty;
      $("sel-lin-preset").value = matchPresetId(tx, ty);
      $("row-lin-xpow").hidden = tx !== "power";
      $("row-lin-ypow").hidden = ty !== "power";
      if ($("btn-reset-lin")) $("btn-reset-lin").hidden = tx === "none" && ty === "none";
      if ((tx !== "none" || ty !== "none") && $("sel-fit").value === "none") $("sel-fit").value = "linear";
      state.syncing = false;
      runActiveTest({ autoSwitchPlot: false, autoLinearize: false });
      if (tx === "none" && ty === "none") setStatus("Restored raw (unlinearized) data");
    });
  });
  $("btn-replicates-apply").addEventListener("click", () => {
    const xCol = $("rep-x").value;
    const inst = Number($("rep-inst").value) || 0;
    const trials = [...document.querySelectorAll("#rep-trials input:checked")].map((i) => i.value).filter((c) => c !== xCol);
    if (xCol && trials.length) {
      state.dataset = aggregateReplicates(state.dataset, xCol, trials, inst);
      state.plotCfg = { ...defaultPlotConfig(state.dataset.name), chartType: "scatter", yErrSource: "column", yErrCol: "Combined ±" };
      state.xCol = xCol;
      state.yCol = "Mean";
      refreshFromDataset({ runTest: false });
      setActiveView("diagram");
    }
    $("modal-replicates").close();
  });

  // Grid row/col & Undo/Redo buttons
  $("btn-add-row").addEventListener("click", () => {
    spreadsheet?.pushUndo();
    state.dataset.rows.push(new Array(state.dataset.columns.length).fill(""));
    renderDataGrid();
  });
  $("btn-del-row").addEventListener("click", () => {
    const removed = spreadsheet ? spreadsheet.deleteSelectedRows() : 0;
    if (removed) setStatus(`Deleted ${removed} row${removed > 1 ? "s" : ""} (Ctrl+Z to undo)`);
  });
  $("btn-add-col").addEventListener("click", () => {
    spreadsheet?.pushUndo();
    state.dataset.insertColumn(state.dataset.columns.length);
    refreshFromDataset({ runTest: false });
  });
  $("btn-del-col")?.addEventListener("click", () => {
    const removed = spreadsheet ? spreadsheet.deleteSelectedCols() : 0;
    if (removed) setStatus(`Deleted ${removed} column${removed > 1 ? "s" : ""} (Ctrl+Z to undo)`);
    else setStatus("Cannot delete the last remaining column");
  });
  $("btn-undo").addEventListener("click", () => {
    if (spreadsheet?.undo()) setStatus("Undid last spreadsheet edit");
  });
  $("btn-redo").addEventListener("click", () => {
    closeDataMenu();
    if (spreadsheet?.redo()) setStatus("Redid spreadsheet edit");
  });

  // Copy result tables
  const copyRes = async (fmt) => {
    if (!state.lastResult) return;
    await navigator.clipboard.writeText(resultToFormat(state.lastResult, fmt));
    setStatus(`Copied numeric tables (${fmt.toUpperCase()}) to clipboard`);
  };
  $("btn-copy-csv").addEventListener("click", () => copyRes("csv"));
  $("btn-copy-md").addEventListener("click", () => copyRes("markdown"));
  $("btn-copy-latex").addEventListener("click", () => copyRes("latex"));

  // Inspector controls (debounce text typing at 140ms for silky-smooth input!)
  const plotOnlyIds = [
    "sel-chart", "inp-title", "inp-subtitle", "chk-ib-notation",
    "inp-xlabel", "inp-xunit", "inp-xunc", "sel-xunc-mode",
    "inp-ylabel", "inp-yunit", "inp-yunc", "sel-yunc-mode",
    "sel-fit", "chk-ib-grad", "chk-ci-band", "chk-residuals", "chk-eq-box",
    "sel-sig", "chk-jitter", "sel-plot-theme", "sel-palette",
    "inp-fontsize", "chk-grid", "chk-logx", "chk-logy",
  ];
  wireDelegatedPlotTooltips("plot-host", "plot-tooltip", "canvas-card");
  wireDelegatedPlotTooltips("fin-plot-host", "fin-plot-tooltip", "fin-canvas-card");

  // ---- Finalize Tab Wiring -----------------------------------------------
  $("btn-fin-goto-graph")?.addEventListener("click", () => setActiveView("diagram"));
  $("chk-fin-adv")?.addEventListener("change", () => {
    $("fin-adv-panel").hidden = !$("chk-fin-adv").checked;
  });
  $("btn-fin-reset-colors")?.addEventListener("click", () => {
    Object.assign(state.plotCfg, { dataColor: "", fitColor: "", errorColor: "", ciColor: "", outlierColor: "#EF4444" });
    syncControlsFromState();
    redrawPlot();
    setStatus("Reset element colors to active palette");
  });
  $("btn-fin-bg-auto")?.addEventListener("click", () => {
    state.plotCfg.bgColor = "";
    syncControlsFromState();
    redrawPlot();
  });
  $("btn-fin-reset-all")?.addEventListener("click", () => {
    resetPlotStyle(state.plotCfg);
    syncControlsFromState();
    redrawPlot();
    setStatus("Restored default graph style");
  });

  const applyFinalize = (delay = 0) => {
    if (state.syncing) return;
    const c = state.plotCfg;
    c.theme = $("fin-theme").value;
    c.palette = $("fin-palette").value;
    c.fontFamily = $("fin-font").value;
    c.fontSize = Number($("fin-fontsize").value) || 12;
    c.subtitle = $("fin-subtitle").value;
    c.boldTitle = $("fin-bold").checked;
    c.showGrid = $("fin-grid").checked;
    c.dataAlpha = (Number($("fin-data-alpha").value) || 90) / 100;
    c.lineAlpha = (Number($("fin-line-alpha").value) || 100) / 100;
    c.ciAlpha = (Number($("fin-ci-alpha").value) ?? 16) / 100;
    c.markerSize = Number($("fin-msize").value) || 6;
    c.lineWidth = Number($("fin-lw").value) || 2;
    c.markerStyle = $("fin-marker").value;
    c.fitLinestyle = $("fin-ls").value;
    c.errorCapsize = Number($("fin-cap").value) ?? 3.5;
    c.errorLinewidth = Number($("fin-err-lw").value) || 1.1;
    c.showBoxFrame = $("fin-box-frame").checked;
    c.gridStyle = $("fin-grid-style").value;
    c.gridAlpha = (Number($("fin-grid-alpha").value) || 65) / 100;
    c.logX = $("fin-logx").checked;
    c.logY = $("fin-logy").checked;
    c.figWidth = Math.max(400, Number($("fin-exp-w").value) || 840);
    c.figHeight = Math.max(300, Number($("fin-exp-h").value) || 560);
    c.exportDpi = Number($("fin-exp-dpi").value) || 300;
    c.exportTransparent = $("fin-exp-trans").checked;
    // Mirror export defaults into export modal too
    if ($("exp-w")) $("exp-w").value = String(c.figWidth);
    if ($("exp-h")) $("exp-h").value = String(c.figHeight);
    if ($("exp-dpi")) $("exp-dpi").value = String(c.exportDpi);
    if ($("exp-transparent")) $("exp-transparent").checked = c.exportTransparent;
    syncControlsFromState();
    if (delay > 0) scheduleRedraw(delay);
    else redrawPlot();
  };

  [
    ["fin-col-data", "dataColor"],
    ["fin-col-fit", "fitColor"],
    ["fin-col-err", "errorColor"],
    ["fin-col-ci", "ciColor"],
    ["fin-col-out", "outlierColor"],
    ["fin-col-bg", "bgColor"],
  ].forEach(([id, key]) => {
    $(id)?.addEventListener("input", () => {
      if (state.syncing) return;
      state.plotCfg[key] = $(id).value;
      scheduleRedraw(30);
    });
  });

  ["fin-theme", "fin-palette", "fin-font", "fin-bold", "fin-grid", "fin-marker", "fin-ls", "fin-box-frame", "fin-grid-style", "fin-logx", "fin-logy", "fin-exp-w", "fin-exp-h", "fin-exp-dpi", "fin-exp-trans"].forEach((id) => {
    $(id)?.addEventListener("change", () => applyFinalize(0));
  });
  ["fin-fontsize", "fin-data-alpha", "fin-line-alpha", "fin-ci-alpha", "fin-msize", "fin-lw", "fin-cap", "fin-err-lw", "fin-grid-alpha"].forEach((id) => {
    $(id)?.addEventListener("input", () => applyFinalize(35));
  });
  $("fin-subtitle")?.addEventListener("input", () => {
    if (state.syncing) return;
    state.plotCfg.subtitle = $("fin-subtitle").value;
    $("inp-subtitle").value = state.plotCfg.subtitle;
    scheduleRedraw(140);
  });

  plotOnlyIds.forEach((id) => {
    const el = $(id);
    const isText = el.tagName === "INPUT" && el.type === "text";
    el.addEventListener(isText ? "input" : "change", () => {
      if (state.syncing) return;
      if (isText) {
        scheduleRedraw(140);
        return;
      }
      if (id === "sel-fit" && $("sel-fit").value !== "none") {
        state.plotCfg.showFitLine = true;
      }
      refreshVariableTooltips();
      redrawPlot();
      if (id === "chk-ib-notation") renderDataGrid();
    });
  });

  $("sel-test").addEventListener("change", () => {
    if (state.syncing) return;
    state.testId = $("sel-test").value;
    runActiveTest({ autoSwitchPlot: true, autoLinearize: state.testId === "linearize" });
  });

  ["sel-x", "sel-y", "sel-group", "sel-factorb", "sel-alpha", "chk-excl-out", "inp-popmean"].forEach((id) => {
    $(id).addEventListener("change", () => {
      if (state.syncing) return;
      refreshVariableTooltips();
      runActiveTest({ autoSwitchPlot: false });
    });
  });

  // Responsive ResizeObserver on both Graph & Finalize plot containers
  let resizeRaf = null;
  const ro = new ResizeObserver(() => {
    if (resizeRaf) cancelAnimationFrame(resizeRaf);
    resizeRaf = requestAnimationFrame(() => {
      if (!$("view-diagram").hidden || !$("view-finalize").hidden) redrawPlot();
    });
  });
  ro.observe($("plot-host"));
  ro.observe($("fin-plot-host"));

  // Keyboard shortcuts
  document.addEventListener("keydown", (e) => {
    if (!e.ctrlKey && !e.metaKey) return;
    const k = e.key.toLowerCase();
    if (k === "n") { e.preventDefault(); newBlankProject(); }
    else if (k === "e") { e.preventDefault(); $("modal-export").showModal(); }
    else if (e.shiftKey && k === "c") { e.preventDefault(); copyImageToClipboard(); }
    else if (e.shiftKey && k === "v" && document.activeElement.tagName !== "TEXTAREA") { e.preventDefault(); openPasteWizard(); }
    else if (k === "o") { e.preventDefault(); $("hidden-file-input").click(); }
    else if (k === "s") { e.preventDefault(); $("mi-save").click(); }
  });
}

// ---- Boot -----------------------------------------------------------------

initStaticMenus();
wireEvents();
refreshFromDataset({ runTest: false });
