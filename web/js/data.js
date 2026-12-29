/**
 * StatLab Web — Data Model, Smart Paste Parser, Uncertainty Metadata,
 * Outlier Detection, IB Replicate Aggregator, .statlab Projects & Examples.
 */

export function tryParseFloat(value) {
  if (value === null || value === undefined) return null;
  if (typeof value === "number") return Number.isFinite(value) ? value : null;
  let text = String(value).trim();
  if (!text || /^(na|n\/a|nan|null|none|-|--)$/i.test(text)) return null;
  if (/^[+-]?\d{1,3}(,\d{3})+(\.\d+)?$/.test(text)) {
    text = text.replace(/,/g, "");
  }
  const n = Number(text);
  return Number.isFinite(n) ? n : null;
}

export function prettyVarName(name) {
  let text = String(name ?? "").trim();
  if (!text) return text;
  const m = text.match(/^delta[_\s-]*([a-z0-9]+)?[_\s-]*$/i);
  if (m) {
    const suffix = (m[1] || "").replace(/^[_\s-]+|[_\s-]+$/g, "");
    return suffix ? `Δ${suffix}` : "Δ";
  }
  return text
    .replace(/\bdelta[_\s-]+([a-z0-9]+)/gi, "Δ$1")
    .replace(/\bdelta([xy])_/gi, "Δ$1_");
}

export function describeVariable(name, role = "") {
  const raw = String(name || "").trim();
  const low = raw.toLowerCase().replace(/[\s_-]+/g, "");

  if (["δx", "Δx", "deltax", "dx", "xerr", "errx"].includes(low) || raw === "Δx") {
    return "Horizontal error bars (Δx)";
  }
  if (["δy", "Δy", "deltay", "dy", "yerr", "erry"].includes(low) || raw === "Δy") {
    return "Vertical error bars (Δy)";
  }
  if (raw.startsWith("Δ") || low.startsWith("δ") || low.startsWith("delta")) {
    return `Measurement uncertainty (${prettyVarName(raw)})`;
  }
  if (low.startsWith("trial")) return "Repeated experimental trial data";
  if (["mean", "average", "avg"].includes(low) || low.startsWith("mean")) return "Average across replicate trials";
  if (["sd", "stdev", "std"].includes(low)) return "Sample standard deviation";
  if (low === "sem") return "Standard error of mean";
  if (low.includes("halfrange")) return "Half of max minus min";
  if (low.includes("combined")) return "Combined random and tool uncertainty";

  const roleBlurbs = {
    x: "Horizontal axis independent variable",
    y: "Vertical axis dependent variable",
    x_err: "Horizontal error bars (Δx)",
    y_err: "Vertical error bars (Δy)",
    group: "Primary category grouping variable",
    factor_b: "Secondary two-way factor variable",
    trial: "Repeated trial averaged with error",
    series: "Additional Y curve on XY plot",
    ignore: "Exclude column from plots & tests",
  };
  if (role && roleBlurbs[role]) return roleBlurbs[role];
  return raw ? `Data column: ${prettyVarName(raw)}` : "Select a data column";
}

export const COLUMN_ROLES = [
  ["auto", "Auto", "Automatically detect column role"],
  ["x", "X", "Horizontal axis independent variable"],
  ["y", "Y", "Vertical axis dependent variable"],
  ["series", "Series", "Additional Y curve on XY plot"],
  ["trial", "Trial", "Repeated trial averaged with error"],
  ["group", "Group", "Treatment group or category label"],
  ["x_err", "Δx", "Horizontal error bars (Δx)"],
  ["y_err", "Δy", "Vertical error bars (Δy)"],
  ["ignore", "Ignore", "Exclude column from plots & tests"],
];

export const DATA_LAYOUTS = [
  ["auto", "Auto-Detect", "Infer column roles automatically"],
  ["xy", "XY + Errors", "Independent X, dependent Y, Δx/Δy"],
  ["trials", "Repeated Trials", "Shared X with replicate trials averaged"],
  ["groups", "Treatment Groups", "Compare means across treatment groups"],
  ["series", "Multi-Series XY", "Overlay multiple Y curves vs X"],
];

export function roleTooltip(role) {
  const found = COLUMN_ROLES.find(([id]) => id === role);
  return found ? found[2] : "Set how column is plotted";
}

export function formatAxisLabel(meta, style = "parens", customLabel = "") {
  const base = prettyVarName((customLabel || "").trim() || (meta?.name || "").trim() || "Value");
  const unit = (meta?.unit || "").trim();
  const uncRaw = (meta?.uncertainty || "").trim();
  const mode = meta?.uncertainty_mode || "fixed";

  let uncStr = "";
  if (uncRaw && mode !== "none") {
    if (mode === "percent" || uncRaw.endsWith("%")) {
      const clean = uncRaw.replace(/%$/, "").trim();
      uncStr = `± ${clean}%`;
    } else {
      uncStr = unit ? `± ${uncRaw} ${unit}` : `± ${uncRaw}`;
    }
  }

  if (style === "ib") {
    if (unit && uncStr) return `${base} / ${unit} (${uncStr})`;
    if (unit) return `${base} / ${unit}`;
    if (uncStr) return `${base} (${uncStr})`;
    return base;
  }

  if (unit && uncStr) {
    return uncStr.includes("%") ? `${base} (${unit}, ${uncStr})` : `${base} (${unit} ${uncStr})`;
  }
  if (unit) return `${base} (${unit})`;
  if (uncStr) return `${base} (${uncStr})`;
  return base;
}

export function numericUncertainty(meta) {
  if (!meta || meta.uncertainty_mode === "none") return null;
  const clean = String(meta.uncertainty || "").replace(/%$/, "").trim();
  if (!clean) return null;
  const v = Number(clean);
  return Number.isFinite(v) ? Math.abs(v) : null;
}

export function detectOutliersMask(arr, method = "iqr") {
  const n = arr.length;
  const mask = new Array(n).fill(false);
  if (n < 4) return mask;
  if (method === "zscore") {
    const mean = arr.reduce((a, b) => a + b, 0) / n;
    const sd = Math.sqrt(arr.reduce((s, v) => s + (v - mean) ** 2, 0) / (n - 1));
    if (sd <= 0) return mask;
    return arr.map((v) => Math.abs((v - mean) / sd) > 3.0);
  }
  const sorted = [...arr].sort((a, b) => a - b);
  const q1 = quantile(sorted, 0.25);
  const q3 = quantile(sorted, 0.75);
  const iqr = q3 - q1;
  if (iqr <= 0) return mask;
  const lo = q1 - 1.5 * iqr;
  const hi = q3 + 1.5 * iqr;
  return arr.map((v) => v < lo || v > hi);
}

export function quantile(sorted, q) {
  if (!sorted.length) return 0;
  const pos = (sorted.length - 1) * q;
  const base = Math.floor(pos);
  const rest = pos - base;
  if (sorted[base + 1] !== undefined) {
    return sorted[base] + rest * (sorted[base + 1] - sorted[base]);
  }
  return sorted[base];
}

export class Dataset {
  constructor(name = "Untitled Dataset", columns = [], rows = []) {
    this.name = name;
    this.columns = columns.map((c) => ({
      name: String(c.name || "Col"),
      unit: String(c.unit || ""),
      uncertainty: String(c.uncertainty || ""),
      uncertainty_mode: c.uncertainty_mode || "fixed",
      role: c.role || "auto",
    }));
    this.rows = rows.map((r) => r.map((cell) => String(cell ?? "")));
    this.ensureRectangular();
  }

  colNames() {
    return this.columns.map((c) => c.name);
  }

  colIndex(name) {
    return this.columns.findIndex((c) => c.name === name);
  }

  getMeta(name) {
    const idx = this.colIndex(name);
    return idx >= 0 ? this.columns[idx] : null;
  }

  rawColumn(name) {
    const idx = this.colIndex(name);
    if (idx < 0) return [];
    return this.rows.map((r) => (idx < r.length ? r[idx] : ""));
  }

  isNumericColumn(name) {
    const vals = this.rawColumn(name).map((v) => v.trim()).filter(Boolean);
    if (!vals.length) return false;
    const parsed = vals.filter((v) => tryParseFloat(v) !== null).length;
    return parsed / vals.length >= 0.6;
  }

  numericColumns(includeIgnored = false) {
    return this.columns
      .filter((c) => (includeIgnored || c.role !== "ignore") && this.isNumericColumn(c.name))
      .map((c) => c.name);
  }

  categoricalColumns(includeIgnored = false) {
    return this.columns
      .filter((c) => (includeIgnored || c.role !== "ignore") && !this.isNumericColumn(c.name))
      .map((c) => c.name);
  }

  columnsWithRole(role) {
    return this.columns.filter((c) => c.role === role).map((c) => c.name);
  }

  deleteRows(indices) {
    const valid = [...new Set(indices.filter((i) => i >= 0 && i < this.rows.length))].sort((a, b) => b - a);
    let removed = 0;
    for (const idx of valid) {
      if (this.rows.length <= 1) {
        this.rows[0] = new Array(this.columns.length).fill("");
        break;
      }
      this.rows.splice(idx, 1);
      removed++;
    }
    return removed;
  }

  deleteColumns(indices) {
    const valid = [...new Set(indices.filter((i) => i >= 0 && i < this.columns.length))].sort((a, b) => b - a);
    let removed = 0;
    for (const idx of valid) {
      if (this.columns.length <= 1) break;
      this.columns.splice(idx, 1);
      for (const row of this.rows) {
        if (idx < row.length) row.splice(idx, 1);
      }
      removed++;
    }
    this.ensureRectangular();
    return removed;
  }

  insertRow(index) {
    const idx = Math.max(0, Math.min(index, this.rows.length));
    this.rows.splice(idx, 0, new Array(this.columns.length).fill(""));
  }

  insertColumn(index, name = "") {
    const idx = Math.max(0, Math.min(index, this.columns.length));
    const existing = new Set(this.colNames());
    let colName = name;
    if (!colName) {
      let n = this.columns.length + 1;
      while (existing.has(`Col ${n}`)) n++;
      colName = `Col ${n}`;
    }
    this.columns.splice(idx, 0, {
      name: prettyVarName(colName),
      unit: "",
      uncertainty: "",
      uncertainty_mode: "none",
      role: "auto",
    });
    for (const row of this.rows) {
      if (idx <= row.length) row.splice(idx, 0, "");
      else row.push("");
    }
    this.ensureRectangular();
  }

  applyLayout(layout = "auto") {
    this.ensureRectangular();
    for (const col of this.columns) {
      if (col.role !== "ignore") col.role = "auto";
    }
    const activeNames = this.columns.filter((c) => c.role !== "ignore").map((c) => c.name);
    const nums = this.numericColumns();
    const cats = this.categoricalColumns();
    const hints = {};

    const isDx = (n) => ["δx", "Δx", "deltax", "dx", "xerr", "errx"].includes(n.trim().toLowerCase().replace(/[\s_-]+/g, ""));
    const isDy = (n) => ["δy", "Δy", "deltay", "dy", "yerr", "erry"].includes(n.trim().toLowerCase().replace(/[\s_-]+/g, ""));
    const isTrial = (n) => /^(trial|run|rep|replicate|t)\s*[\d_#-]+$/i.test(n.trim());

    const dxCols = activeNames.filter(isDx);
    const dyCols = activeNames.filter(isDy);
    const coreNums = nums.filter((n) => !dxCols.includes(n) && !dyCols.includes(n));

    if (layout === "auto") {
      if (dxCols.length) { this.getMeta(dxCols[0]).role = "x_err"; hints.xErrCol = dxCols[0]; }
      if (dyCols.length) { this.getMeta(dyCols[0]).role = "y_err"; hints.yErrCol = dyCols[0]; }
      const trialLike = coreNums.filter(isTrial);
      if (trialLike.length >= 2 && coreNums.length && !trialLike.includes(coreNums[0])) {
        this.getMeta(coreNums[0]).role = "x";
        trialLike.forEach((n) => (this.getMeta(n).role = "trial"));
        Object.assign(hints, { chartType: "scatter", xCol: coreNums[0], yErrSource: "sd" });
      } else if (this.detectFormat() === "long" && cats.length && coreNums.length) {
        this.getMeta(cats[0]).role = "group";
        if (coreNums.length >= 2) {
          this.getMeta(coreNums[0]).role = "x";
          this.getMeta(coreNums[1]).role = "y";
          Object.assign(hints, { chartType: "scatter", xCol: coreNums[0], yCol: coreNums[1], groupCol: cats[0] });
        } else {
          this.getMeta(coreNums[0]).role = "y";
          Object.assign(hints, { chartType: "box", yCol: coreNums[0], groupCol: cats[0] });
        }
      } else if (coreNums.length >= 2) {
        this.getMeta(coreNums[0]).role = "x";
        this.getMeta(coreNums[1]).role = "y";
        Object.assign(hints, { xCol: coreNums[0], yCol: coreNums[1] });
      }
      return hints;
    }

    if (layout === "xy") {
      if (coreNums[0]) { this.getMeta(coreNums[0]).role = "x"; hints.xCol = coreNums[0]; }
      if (coreNums[1]) { this.getMeta(coreNums[1]).role = "y"; hints.yCol = coreNums[1]; }
      if (dxCols[0]) { this.getMeta(dxCols[0]).role = "x_err"; hints.xErrCol = dxCols[0]; hints.xErrSource = "column"; }
      if (dyCols[0]) { this.getMeta(dyCols[0]).role = "y_err"; hints.yErrCol = dyCols[0]; hints.yErrSource = "column"; }
      hints.chartType = "scatter";
      return hints;
    }

    if (layout === "trials") {
      const xName = coreNums[0] || activeNames[0] || "";
      if (xName) { this.getMeta(xName).role = "x"; hints.xCol = xName; }
      coreNums.forEach((n) => { if (n !== xName) this.getMeta(n).role = "trial"; });
      if (dxCols[0]) { this.getMeta(dxCols[0]).role = "x_err"; hints.xErrCol = dxCols[0]; hints.xErrSource = "column"; }
      hints.chartType = "scatter";
      hints.yErrSource = "sd";
      return hints;
    }

    if (layout === "groups") {
      if (cats.length && coreNums.length) {
        this.getMeta(cats[0]).role = "group";
        this.getMeta(coreNums[0]).role = "y";
        const nGrp = new Set(this.rawColumn(cats[0]).map((v) => v.trim()).filter(Boolean)).size;
        Object.assign(hints, { groupCol: cats[0], yCol: coreNums[0], chartType: "box", testId: nGrp === 2 ? "ttest_ind" : "anova_oneway" });
      } else {
        coreNums.forEach((n) => (this.getMeta(n).role = "group"));
        Object.assign(hints, { groupCol: "", chartType: "box", testId: coreNums.length === 2 ? "ttest_ind" : "anova_oneway" });
      }
      return hints;
    }

    if (layout === "series") {
      if (coreNums[0]) { this.getMeta(coreNums[0]).role = "x"; hints.xCol = coreNums[0]; }
      if (coreNums[1]) { this.getMeta(coreNums[1]).role = "y"; hints.yCol = coreNums[1]; }
      coreNums.slice(2).forEach((n) => (this.getMeta(n).role = "series"));
      hints.chartType = "line";
      return hints;
    }

    return hints;
  }

  numericValues(name, { excludeOutliers = false, outlierMethod = "iqr" } = {}) {
    const nums = [];
    for (const raw of this.rawColumn(name)) {
      const v = tryParseFloat(raw);
      if (v !== null) nums.push(v);
    }
    if (excludeOutliers && nums.length >= 4) {
      const mask = detectOutliersMask(nums, outlierMethod);
      return nums.filter((_, i) => !mask[i]);
    }
    return nums;
  }

  pairedNumericColumns(names, { excludeOutliers = false, outlierMethod = "iqr" } = {}) {
    const idxs = names.map((n) => this.colIndex(n));
    const collected = Object.fromEntries(names.map((n) => [n, []]));
    for (const row of this.rows) {
      const parsed = idxs.map((i) => (i >= 0 && i < row.length ? tryParseFloat(row[i]) : null));
      if (parsed.every((v) => v !== null)) {
        names.forEach((n, k) => collected[n].push(parsed[k]));
      }
    }
    if (excludeOutliers && names.length && collected[names[0]].length >= 4) {
      const n = collected[names[0]].length;
      const keep = new Array(n).fill(true);
      for (const name of names) {
        const mask = detectOutliersMask(collected[name], outlierMethod);
        mask.forEach((isOut, i) => {
          if (isOut) keep[i] = false;
        });
      }
      for (const name of names) {
        collected[name] = collected[name].filter((_, i) => keep[i]);
      }
    }
    return collected;
  }

  detectFormat() {
    const cats = this.categoricalColumns();
    const nums = this.numericColumns();
    if (cats.length >= 1 && nums.length >= 1) {
      const vals = this.rawColumn(cats[0]).map((v) => v.trim()).filter(Boolean);
      const unique = new Set(vals);
      if (unique.size >= 2 && unique.size <= Math.max(12, Math.floor(vals.length / 2)) && vals.length >= unique.size * 2) {
        return "long";
      }
    }
    return "wide";
  }

  extractGroups({ xCol = null, groupCol = null, valueCol = null, wideCols = null, excludeOutliers = false, outlierMethod = "iqr" } = {}) {
    const colNames = this.colNames();
    const trialCols = this.columnsWithRole("trial").filter((c) => colNames.includes(c) && this.isNumericColumn(c));
    const roleY = this.columnsWithRole("y").filter((c) => colNames.includes(c));
    const useTrialsAsGroups =
      !wideCols &&
      trialCols.length >= 2 &&
      !(groupCol && valueCol && roleY.includes(valueCol) && !trialCols.includes(valueCol));

    if (useTrialsAsGroups) {
      let labelCol = null;
      if (groupCol && colNames.includes(groupCol) && !trialCols.includes(groupCol)) {
        labelCol = groupCol;
      } else if (xCol && colNames.includes(xCol) && !trialCols.includes(xCol)) {
        labelCol = xCol;
      } else {
        const roleX = this.columnsWithRole("x").filter((c) => colNames.includes(c) && !trialCols.includes(c));
        const roleG = this.columnsWithRole("group").filter((c) => colNames.includes(c) && !trialCols.includes(c));
        const other = this.columns
          .filter((c) => !["ignore", "trial", "x_err", "y_err"].includes(c.role) && !trialCols.includes(c.name))
          .map((c) => c.name);
        labelCol = roleX[0] || roleG[0] || other[0] || null;
      }
      const tIdxs = trialCols.map((c) => this.colIndex(c));
      const lblIdx = labelCol ? this.colIndex(labelCol) : -1;
      const buckets = {};
      for (const row of this.rows) {
        const vals = [];
        for (const ti of tIdxs) {
          const v = tryParseFloat(ti < row.length ? row[ti] : "");
          if (v !== null) vals.push(v);
        }
        if (!vals.length) continue;
        let lbl = lblIdx >= 0 && lblIdx < row.length ? String(row[lblIdx] || "").trim() : "";
        if (!lbl) lbl = `Group ${Object.keys(buckets).length + 1}`;
        if (!buckets[lbl]) buckets[lbl] = [];
        buckets[lbl].push(...vals);
      }
      const out = {};
      for (const [k, vals] of Object.entries(buckets)) {
        let arr = vals;
        if (excludeOutliers && arr.length >= 4) {
          const m = detectOutliersMask(arr, outlierMethod);
          arr = arr.filter((_, i) => !m[i]);
        }
        if (arr.length) out[k] = arr;
      }
      if (Object.keys(out).length) return out;
    }

    if (groupCol && valueCol && this.colIndex(groupCol) >= 0 && this.colIndex(valueCol) >= 0) {
      const gi = this.colIndex(groupCol);
      const vi = this.colIndex(valueCol);
      const buckets = {};
      for (const row of this.rows) {
        const g = (row[gi] || "").trim();
        const v = tryParseFloat(row[vi]);
        if (g && v !== null) {
          if (!buckets[g]) buckets[g] = [];
          buckets[g].push(v);
        }
      }
      const out = {};
      for (const [k, vals] of Object.entries(buckets)) {
        let arr = vals;
        if (excludeOutliers && arr.length >= 4) {
          const m = detectOutliersMask(arr, outlierMethod);
          arr = arr.filter((_, i) => !m[i]);
        }
        if (arr.length) out[k] = arr;
      }
      return out;
    }

    let cols = wideCols;
    if (!cols) {
      const explicitGroups = this.columns
        .filter((c) => c.role === "group" && this.isNumericColumn(c.name))
        .map((c) => c.name);
      cols = explicitGroups.length >= 2
        ? explicitGroups
        : this.columns
            .filter((c) => !["ignore", "x_err", "y_err"].includes(c.role) && this.isNumericColumn(c.name))
            .map((c) => c.name);
    }
    const out = {};
    for (const c of cols) {
      if (this.colIndex(c) < 0) continue;
      const arr = this.numericValues(c, { excludeOutliers, outlierMethod });
      if (arr.length) out[c] = arr;
    }
    return out;
  }

  outlierCells(method = "iqr") {
    const flagged = new Set();
    const rows = this.rows;
    const nrows = rows.length;
    for (let ci = 0; ci < this.columns.length; ci++) {
      const rIdxs = [];
      const vals = [];
      let nonEmpty = 0;
      for (let ri = 0; ri < nrows; ri++) {
        const raw = rows[ri][ci];
        if (raw && raw.trim()) {
          nonEmpty++;
          const v = tryParseFloat(raw);
          if (v !== null) {
            rIdxs.push(ri);
            vals.push(v);
          }
        }
      }
      if (nonEmpty === 0 || vals.length < 4 || vals.length / nonEmpty < 0.6) continue;
      const mask = detectOutliersMask(vals, method);
      for (let k = 0; k < mask.length; k++) {
        if (mask[k]) flagged.add(`${rIdxs[k]}:${ci}`);
      }
    }
    return flagged;
  }

  hasData() {
    return this.rows.some((r) => r.some((cell) => String(cell || "").trim().length > 0));
  }

  static blank(nRows = 10) {
    return new Dataset(
      "Untitled Dataset",
      [
        { name: "X", unit: "", uncertainty: "", uncertainty_mode: "none" },
        { name: "Y", unit: "", uncertainty: "", uncertainty_mode: "none" },
      ],
      Array.from({ length: nRows }, () => ["", ""])
    );
  }

  ensureRectangular() {
    const n = this.columns.length;
    for (const row of this.rows) {
      while (row.length < n) row.push("");
      if (row.length > n) row.length = n;
    }
  }

  toCSV() {
    this.ensureRectangular();
    const esc = (s) => {
      const str = String(s ?? "");
      return /[",\n]/.test(str) ? `"${str.replace(/"/g, '""')}"` : str;
    };
    const lines = [this.colNames().map(esc).join(",")];
    for (const row of this.rows) lines.push(row.map(esc).join(","));
    return lines.join("\n") + "\n";
  }

  transpose() {
    this.ensureRectangular();
    const headerRow = this.columns.map((c) => formatAxisLabel(c, "parens"));
    const trimmedRows = this.rows.map((r) => [...r]);
    while (trimmedRows.length && !trimmedRows[trimmedRows.length - 1].some((cell) => String(cell || "").trim())) {
      trimmedRows.pop();
    }
    let grid = [headerRow, ...trimmedRows];
    if (!grid.length || !grid[0].length) return Dataset.blank(8);

    let ncols = grid[0].length;
    while (ncols > 1 && !grid.some((row) => String(row[ncols - 1] || "").trim())) {
      ncols--;
    }
    grid = grid.map((row) => row.slice(0, ncols));

    const transposed = Array.from({ length: ncols }, (_, c) =>
      Array.from({ length: grid.length }, (_, r) => grid[r][c])
    );
    const rawHeaders = transposed[0];
    const dataRows = transposed.slice(1);
    const seen = {};
    const newCols = rawHeaders.map((h, idx) => {
      const meta = parseHeaderMeta(String(h || "").trim() || `Col ${idx + 1}`);
      const base = meta.name;
      if (seen[base]) {
        seen[base]++;
        meta.name = `${base}_${seen[base]}`;
      } else {
        seen[base] = 1;
      }
      return { ...meta, role: "auto" };
    });
    return new Dataset(this.name, newCols, dataRows);
  }

  toJSON() {
    this.ensureRectangular();
    return { name: this.name, columns: this.columns, rows: this.rows };
  }

  static fromJSON(obj) {
    return new Dataset(obj.name || "Untitled Dataset", obj.columns || [], obj.rows || []);
  }
}

export function parseHeaderMeta(rawHeader) {
  const text = String(rawHeader || "").trim();
  const ibMatch = text.match(/^(.+?)\s*\/\s*([^()]+?)(?:\s*\(\s*[±+/-]+\s*([^)]+)\))?$/);
  if (ibMatch) {
    const name = prettyVarName(ibMatch[1].trim());
    const unit = ibMatch[2].trim();
    let unc = (ibMatch[3] || "").trim();
    if (unit && unc.endsWith(unit)) unc = unc.slice(0, -unit.length).trim();
    const mode = unc.includes("%") ? "percent" : unc ? "fixed" : "none";
    return { name, unit, uncertainty: unc, uncertainty_mode: mode };
  }
  const pMatch = text.match(/^(.+?)\s*\(([^()]+)\)$/);
  if (pMatch) {
    const name = prettyVarName(pMatch[1].trim());
    const inside = pMatch[2].trim();
    if (inside.includes("±")) {
      const [left, right] = inside.split("±");
      const unit = left.trim().replace(/,$/, "").trim();
      let unc = right.trim();
      if (unit && unc.endsWith(unit)) unc = unc.slice(0, -unit.length).trim();
      const mode = unc.includes("%") ? "percent" : "fixed";
      return { name, unit, uncertainty: unc, uncertainty_mode: mode };
    }
    return { name, unit: inside, uncertainty: "", uncertainty_mode: "none" };
  }
  return { name: prettyVarName(text) || "Column", unit: "", uncertainty: "", uncertainty_mode: "none" };
}

function splitDelimitedLine(line, delim) {
  const out = [];
  let cur = "";
  let inQuotes = false;
  for (let i = 0; i < line.length; i++) {
    const ch = line[i];
    if (ch === '"') {
      if (inQuotes && line[i + 1] === '"') {
        cur += '"';
        i++;
      } else {
        inQuotes = !inQuotes;
      }
    } else if (ch === delim && !inQuotes) {
      out.push(cur.trim());
      cur = "";
    } else {
      cur += ch;
    }
  }
  out.push(cur.trim());
  return out;
}

export function parseRawText(text, name = "Pasted Data") {
  const lines = String(text || "")
    .split(/\r?\n/)
    .map((l) => l.trim())
    .filter(Boolean);
  if (!lines.length) {
    return new Dataset(name, [{ name: "X" }, { name: "Y" }], []);
  }

  // Label: Value format
  if (lines.every((l) => l.includes(":") && !l.includes(",") && !l.includes("\t"))) {
    const rows = lines.map((l) => {
      const idx = l.indexOf(":");
      return [l.slice(0, idx).trim(), l.slice(idx + 1).trim()];
    });
    return new Dataset(name, [{ name: "Category" }, { name: "Value" }], rows);
  }

  // Single line of numbers
  if (lines.length === 1) {
    const toks = lines[0].split(/[\s,;]+/).filter(Boolean);
    if (toks.length > 1 && toks.every((t) => tryParseFloat(t) !== null)) {
      return new Dataset(name, [{ name: "Value" }], toks.map((t) => [t]));
    }
  }

  const sample = lines.slice(0, 10).join("\n");
  let parsedRows;
  if (sample.includes("\t")) {
    parsedRows = lines.map((l) => splitDelimitedLine(l, "\t"));
  } else if (sample.includes(";") && !sample.includes(",")) {
    parsedRows = lines.map((l) => splitDelimitedLine(l, ";"));
  } else if (sample.includes(",")) {
    parsedRows = lines.map((l) => splitDelimitedLine(l, ","));
  } else {
    parsedRows = lines.map((l) => l.split(/\s+/));
  }

  const maxCols = Math.max(...parsedRows.map((r) => r.length));
  parsedRows.forEach((r) => {
    while (r.length < maxCols) r.push("");
  });

  const first = parsedRows[0];
  const firstAllNum = first.filter(Boolean).every((c) => tryParseFloat(c) !== null);
  let headers;
  let dataRows;
  if (!firstAllNum && parsedRows.length >= 2) {
    headers = first.map((c, i) => c || `Col ${i + 1}`);
    dataRows = parsedRows.slice(1);
  } else {
    headers = maxCols === 2 ? ["X", "Y"] : Array.from({ length: maxCols }, (_, i) => `Col ${i + 1}`);
    dataRows = parsedRows;
  }

  const seen = {};
  const cols = headers.map((h) => {
    const meta = parseHeaderMeta(h);
    const base = meta.name;
    if (seen[base]) {
      seen[base]++;
      meta.name = `${base}_${seen[base]}`;
    } else {
      seen[base] = 1;
    }
    return meta;
  });

  return new Dataset(name, cols, dataRows);
}

export function parseRawGrid(text) {
  const lines = String(text || "")
    .split(/\r?\n/)
    .map((l) => l.trim())
    .filter(Boolean);
  if (!lines.length) return [];

  if (lines.every((l) => l.includes(":") && !l.includes(",") && !l.includes("\t"))) {
    return lines.map((l) => {
      const idx = l.indexOf(":");
      return [l.slice(0, idx).trim(), l.slice(idx + 1).trim()];
    });
  }

  if (lines.length === 1) {
    const toks = lines[0].split(/[\s,;]+/).filter(Boolean);
    if (toks.length > 1 && toks.every((t) => tryParseFloat(t) !== null)) {
      return toks.map((t) => [t]);
    }
  }

  const sample = lines.slice(0, 10).join("\n");
  let parsedRows;
  if (sample.includes("\t")) parsedRows = lines.map((l) => splitDelimitedLine(l, "\t"));
  else if (sample.includes(";") && !sample.includes(",")) parsedRows = lines.map((l) => splitDelimitedLine(l, ";"));
  else if (sample.includes(",")) parsedRows = lines.map((l) => splitDelimitedLine(l, ","));
  else parsedRows = lines.map((l) => l.split(/\s+/));

  parsedRows = parsedRows.filter((r) => r.some((c) => String(c || "").trim()));
  if (!parsedRows.length) return [];
  const maxCols = Math.max(...parsedRows.map((r) => r.length));
  parsedRows.forEach((r) => {
    while (r.length < maxCols) r.push("");
  });
  return parsedRows;
}

const isTrialLabel = (s) => /^(trial|run|rep|replicate|test|attempt|sample|t)\s*[\d_#-]+$/i.test(s.trim()) || s.trim().toLowerCase().startsWith("trial");
const isDxLabel = (s) => ["δx", "Δx", "deltax", "dx", "xerr", "errx"].includes(s.trim().toLowerCase().replace(/[\s_-]+/g, ""));
const isDyLabel = (s) => ["δy", "Δy", "deltay", "dy", "yerr", "erry"].includes(s.trim().toLowerCase().replace(/[\s_-]+/g, ""));

export function detectPasteOrientation(grid) {
  if (!grid || grid.length < 2 || grid[0].length < 2) return { orientation: "columns", reason: "" };
  const nrows = grid.length;
  const rowTrialHits = grid.filter((r) => isTrialLabel(r[0] || "")).length;
  const colTrialHits = grid[0].filter((c) => isTrialLabel(c || "")).length;
  if (rowTrialHits >= 2 && colTrialHits === 0) {
    return { orientation: "rows", reason: "Detected trial labels down the left side — each row looks like an item or trial." };
  }
  const col0Text = grid.filter((r) => String(r[0] || "").trim() && tryParseFloat(r[0]) === null).length;
  const row0Rest = grid[0].slice(1).filter((c) => String(c || "").trim());
  const row0RestNum = row0Rest.filter((c) => tryParseFloat(c) !== null).length;
  if (col0Text >= Math.max(2, Math.floor(nrows * 0.6)) && row0Rest.length >= 2 && row0RestNum / row0Rest.length >= 0.7) {
    return { orientation: "rows", reason: "Left column has labels and top row has numeric values — looks like a horizontal table." };
  }
  if (colTrialHits >= 2) {
    return { orientation: "columns", reason: "Detected trial labels across the top — each column looks like an item or trial." };
  }
  return { orientation: "columns", reason: "" };
}

export function extractPasteItems(grid, orientation = "columns", hasHeaders = null) {
  if (!grid || !grid.length || !grid[0].length) return { names: [], itemValues: [], hasHeaders: false };
  const nrows = grid.length, ncols = grid[0].length;
  if (orientation === "rows") {
    const col0 = grid.map((r) => r[0]);
    const col0AllNum = col0.filter((c) => String(c || "").trim()).every((c) => tryParseFloat(c) !== null);
    const useHdr = hasHeaders === null ? (!col0AllNum && ncols >= 2) : hasHeaders;
    const names = grid.map((r, idx) => (useHdr && String(r[0] || "").trim() ? String(r[0]).trim() : `Row ${idx + 1}`));
    const itemValues = grid.map((r) => (useHdr ? r.slice(1) : [...r]));
    return { names, itemValues, hasHeaders: useHdr };
  }
  const row0 = grid[0];
  const row0AllNum = row0.filter((c) => String(c || "").trim()).every((c) => tryParseFloat(c) !== null);
  const useHdr = hasHeaders === null ? (!row0AllNum && nrows >= 2) : hasHeaders;
  const names = Array.from({ length: ncols }, (_, c) =>
    useHdr && String(row0[c] || "").trim() ? String(row0[c]).trim() : (ncols === 2 ? ["X", "Y"][c] : `Col ${c + 1}`)
  );
  const startR = useHdr ? 1 : 0;
  const itemValues = Array.from({ length: ncols }, (_, c) =>
    Array.from({ length: nrows - startR }, (_, r) => grid[startR + r][c])
  );
  return { names, itemValues, hasHeaders: useHdr };
}

export function inferPasteRoles(names, itemValues) {
  const n = names.length;
  if (!n) return [];
  const isNum = (vals) => {
    const clean = vals.map((v) => String(v || "").trim()).filter(Boolean);
    if (!clean.length) return false;
    return clean.filter((v) => tryParseFloat(v) !== null).length / clean.length >= 0.6;
  };
  const roles = new Array(n).fill("auto");
  const dxIdxs = names.map((nm, i) => (isDxLabel(nm) ? i : -1)).filter((i) => i >= 0);
  const dyIdxs = names.map((nm, i) => (isDyLabel(nm) ? i : -1)).filter((i) => i >= 0);
  if (dxIdxs.length) roles[dxIdxs[0]] = "x_err";
  if (dyIdxs.length) roles[dyIdxs[0]] = "y_err";

  const numIdxs = names.map((_, i) => i).filter((i) => roles[i] === "auto" && isNum(itemValues[i]));
  const catIdxs = names.map((_, i) => i).filter((i) => roles[i] === "auto" && !isNum(itemValues[i]));
  const trialIdxs = numIdxs.filter((i) => isTrialLabel(names[i]));

  if (trialIdxs.length >= 2) {
    const nonTrialNums = numIdxs.filter((i) => !trialIdxs.includes(i));
    if (nonTrialNums.length) roles[nonTrialNums[0]] = "x";
    else if (catIdxs.length) roles[catIdxs[0]] = "x";
    trialIdxs.forEach((ti) => (roles[ti] = "trial"));
    numIdxs.forEach((i) => {
      const low = names[i].trim().toLowerCase();
      if (roles[i] === "auto" && ["mean", "average", "avg", "sd", "stdev", "std", "sem"].includes(low)) {
        roles[i] = "ignore";
      }
    });
  } else if (numIdxs.length >= 3 && !catIdxs.length) {
    const firstClean = itemValues[numIdxs[0]].map(tryParseFloat).filter((v) => v !== null);
    const isMono = firstClean.length >= 3 && (
      firstClean.every((v, k) => k === 0 || firstClean[k - 1] < v) ||
      firstClean.every((v, k) => k === 0 || firstClean[k - 1] > v)
    );
    if (isMono) {
      roles[numIdxs[0]] = "x";
      numIdxs.slice(1).forEach((i) => (roles[i] = "trial"));
    } else {
      numIdxs.forEach((i) => (roles[i] = "group"));
    }
  } else if (catIdxs.length && numIdxs.length) {
    roles[catIdxs[0]] = "group";
    roles[numIdxs[0]] = "y";
    if (numIdxs.length >= 2) {
      roles[numIdxs[0]] = "x";
      roles[numIdxs[1]] = "y";
    }
  } else if (numIdxs.length === 2) {
    roles[numIdxs[0]] = "x";
    roles[numIdxs[1]] = "y";
  } else if (numIdxs.length === 1) {
    roles[numIdxs[0]] = "y";
  }

  return roles.map((r) => (r === "auto" ? "ignore" : r));
}

export function buildDatasetFromPasteWizard(grid, opts = {}) {
  const {
    orientation = "columns",
    roles = null,
    names = null,
    hasHeaders = null,
    datasetName = "Pasted Data",
  } = opts;
  const extracted = extractPasteItems(grid, orientation, hasHeaders);
  if (!extracted.names.length) return { dataset: Dataset.blank(10), hints: {} };

  const useNames = names && names.length === extracted.names.length ? [...names] : [...extracted.names];
  const useRoles = roles && roles.length === extracted.names.length ? [...roles] : inferPasteRoles(useNames, extracted.itemValues);
  const validRoleIds = new Set(COLUMN_ROLES.map((r) => r[0]));

  const seen = {};
  let trialCounter = 1;
  const columns = useNames.map((rawN, idx) => {
    const role = validRoleIds.has(useRoles[idx]) ? useRoles[idx] : "auto";
    const fallback = role === "x" ? "X" : role === "trial" ? `Trial ${trialCounter}` : `Col ${idx + 1}`;
    if (role === "trial") trialCounter++;
    const meta = parseHeaderMeta(String(rawN || "").trim() || fallback);
    const base = meta.name;
    if (seen[base]) {
      seen[base]++;
      meta.name = `${base}_${seen[base]}`;
    } else {
      seen[base] = 1;
    }
    return { ...meta, role };
  });

  const nRows = Math.max(0, ...extracted.itemValues.map((v) => v.length));
  const rows = Array.from({ length: nRows }, (_, ri) =>
    columns.map((_, ci) => (ri < extracted.itemValues[ci].length ? extracted.itemValues[ci][ri] : ""))
  );

  const ds = new Dataset(datasetName, columns, rows);
  const hints = {};
  const xCols = ds.columnsWithRole("x");
  const yCols = ds.columnsWithRole("y");
  const trialCols = ds.columnsWithRole("trial");
  const groupCols = ds.columnsWithRole("group");
  const seriesCols = ds.columnsWithRole("series");
  const dxCols = ds.columnsWithRole("x_err");
  const dyCols = ds.columnsWithRole("y_err");

  if (xCols.length) hints.xCol = xCols[0];
  if (yCols.length) hints.yCol = yCols[0];
  if (dxCols.length) { hints.xErrCol = dxCols[0]; hints.xErrSource = "column"; }
  if (dyCols.length) { hints.yErrCol = dyCols[0]; hints.yErrSource = "column"; }

  if (xCols.length && trialCols.length >= 2) {
    hints.chartType = "scatter";
    hints.yErrSource = hints.yErrSource || "sd";
    hints.fitType = "linear";
    hints.testId = "regression_fit";
  } else if (xCols.length && seriesCols.length) {
    hints.chartType = "line";
    hints.testId = "descriptives";
  } else if (groupCols.length >= 2 || (groupCols.length === 1 && yCols.length && !xCols.length)) {
    hints.chartType = "box";
    if (groupCols.length === 1) {
      hints.groupCol = groupCols[0];
      const nGrp = new Set(ds.rawColumn(groupCols[0]).map((v) => v.trim()).filter(Boolean)).size;
      hints.testId = nGrp === 2 ? "ttest_ind" : "tukey_hsd";
    } else {
      hints.groupCol = "";
      hints.testId = groupCols.length === 2 ? "ttest_ind" : "tukey_hsd";
    }
  } else if (xCols.length && yCols.length) {
    hints.chartType = "scatter";
    hints.fitType = "linear";
    hints.testId = (dxCols.length || dyCols.length) ? "ib_gradient" : "regression_fit";
  } else {
    hints.chartType = ds.numericColumns().length >= 2 ? "box" : "histogram";
    hints.testId = "descriptives";
  }

  return { dataset: ds, hints };
}

export function aggregateReplicates(dataset, xCol, trialCols, instrumentalUnc = 0) {
  const xMeta = dataset.getMeta(xCol) || { name: xCol, unit: "", uncertainty: "", uncertainty_mode: "none" };
  const yUnit = (trialCols.length && dataset.getMeta(trialCols[0])?.unit) || "";
  const xi = dataset.colIndex(xCol);
  const tis = trialCols.map((c) => dataset.colIndex(c)).filter((i) => i >= 0);

  const outCols = [
    { ...xMeta },
    { name: "Mean", unit: yUnit, uncertainty: "", uncertainty_mode: "none" },
    { name: "SD", unit: yUnit, uncertainty: "", uncertainty_mode: "none" },
    { name: "SEM", unit: yUnit, uncertainty: "", uncertainty_mode: "none" },
    { name: "Half-Range", unit: yUnit, uncertainty: "", uncertainty_mode: "none" },
    { name: "Combined ±", unit: yUnit, uncertainty: "", uncertainty_mode: "none" },
    { name: "n", unit: "", uncertainty: "", uncertainty_mode: "none" },
  ];

  const outRows = [];
  for (const row of dataset.rows) {
    const xRaw = (row[xi] || "").trim();
    const vals = tis.map((i) => tryParseFloat(row[i])).filter((v) => v !== null);
    if (!xRaw || !vals.length) continue;
    const n = vals.length;
    const mean = vals.reduce((a, b) => a + b, 0) / n;
    const sd = n > 1 ? Math.sqrt(vals.reduce((s, v) => s + (v - mean) ** 2, 0) / (n - 1)) : 0;
    const sem = n > 1 ? sd / Math.sqrt(n) : 0;
    const halfRange = n > 1 ? (Math.max(...vals) - Math.min(...vals)) / 2 : 0;
    const combined = Math.hypot(Math.max(halfRange, sem), instrumentalUnc);
    outRows.push([
      xRaw,
      Number(mean.toPrecision(4)).toString(),
      Number(sd.toPrecision(4)).toString(),
      Number(sem.toPrecision(4)).toString(),
      Number(halfRange.toPrecision(4)).toString(),
      Number(combined.toPrecision(4)).toString(),
      String(n),
    ]);
  }
  return new Dataset(`${dataset.name} (Processed)`, outCols, outRows);
}

export function getExampleDatasets() {
  return {
    "IB Physics: Hooke's Law (X/Y Uncertainties & Worst-Fit)": new Dataset(
      "Hooke's Law Spring Extension",
      [
        { name: "Force", unit: "N", uncertainty: "0.05", uncertainty_mode: "fixed" },
        { name: "Extension", unit: "cm", uncertainty: "0.15", uncertainty_mode: "fixed" },
        { name: "Δx", unit: "N" },
        { name: "Δy", unit: "cm" },
      ],
      [
        ["0.50", "1.9", "0.05", "0.15"],
        ["1.00", "4.1", "0.05", "0.15"],
        ["1.50", "5.9", "0.05", "0.20"],
        ["2.00", "8.2", "0.05", "0.20"],
        ["2.50", "9.8", "0.05", "0.25"],
        ["3.00", "12.1", "0.05", "0.25"],
        ["3.50", "14.0", "0.05", "0.30"],
        ["4.00", "16.3", "0.05", "0.30"],
      ]
    ),
    "IB Physics: Pendulum Period vs Length (Linearization)": new Dataset(
      "Simple Pendulum Period vs Length",
      [
        { name: "Length", unit: "m", uncertainty: "0.005", uncertainty_mode: "fixed", role: "x" },
        { name: "Period", unit: "s", uncertainty: "0.02", uncertainty_mode: "fixed", role: "y" },
        { name: "Δx", unit: "m", role: "x_err" },
        { name: "Δy", unit: "s", role: "y_err" },
      ],
      [
        ["0.20", "0.90", "0.005", "0.02"],
        ["0.35", "1.19", "0.005", "0.02"],
        ["0.50", "1.42", "0.005", "0.02"],
        ["0.65", "1.62", "0.005", "0.02"],
        ["0.80", "1.80", "0.005", "0.02"],
        ["0.95", "1.96", "0.005", "0.02"],
        ["1.10", "2.11", "0.005", "0.03"],
        ["1.25", "2.24", "0.005", "0.03"],
      ]
    ),
    "IB Chemistry: Enzyme Rate Trials (Replicate Aggregator)": new Dataset(
      "Catalase Reaction Rate by Temperature",
      [
        { name: "Temperature", unit: "°C", uncertainty: "0.5", uncertainty_mode: "fixed" },
        { name: "Trial 1", unit: "mL/s" },
        { name: "Trial 2", unit: "mL/s" },
        { name: "Trial 3", unit: "mL/s" },
        { name: "Trial 4", unit: "mL/s" },
        { name: "Trial 5", unit: "mL/s" },
      ],
      [
        ["10", "0.42", "0.45", "0.40", "0.44", "0.41"],
        ["20", "0.88", "0.91", "0.85", "0.90", "0.87"],
        ["30", "1.52", "1.48", "1.55", "1.50", "1.54"],
        ["40", "1.96", "2.02", "1.91", "1.98", "1.95"],
        ["50", "1.12", "1.05", "1.18", "1.10", "1.09"],
      ]
    ),
    "One-Way ANOVA & Tukey's HSD: Plant Growth": new Dataset(
      "Plant Dry Weight by Fertilizer",
      [
        { name: "Control", unit: "g", uncertainty: "0.01", uncertainty_mode: "fixed" },
        { name: "Treatment A", unit: "g", uncertainty: "0.01", uncertainty_mode: "fixed" },
        { name: "Treatment B", unit: "g", uncertainty: "0.01", uncertainty_mode: "fixed" },
        { name: "Treatment C", unit: "g", uncertainty: "0.01", uncertainty_mode: "fixed" },
      ],
      [
        ["4.17", "4.81", "6.31", "5.12"],
        ["5.58", "4.17", "5.12", "5.89"],
        ["5.18", "4.41", "5.54", "6.02"],
        ["6.11", "3.59", "5.50", "5.45"],
        ["4.50", "5.87", "5.37", "5.73"],
        ["4.61", "3.83", "5.29", "6.21"],
        ["5.17", "6.03", "4.92", "5.64"],
        ["4.53", "4.89", "6.15", "5.91"],
        ["5.33", "4.32", "5.80", "5.48"],
        ["5.14", "4.69", "5.26", "5.82"],
      ]
    ),
    "Two-Way ANOVA: Supplement & Dose": new Dataset(
      "Tooth Growth (Two-Way ANOVA)",
      [
        { name: "Supplement" },
        { name: "Dose" },
        { name: "Length", unit: "mm", uncertainty: "0.1", uncertainty_mode: "fixed" },
      ],
      [
        ["OJ", "Low", "15.2"], ["OJ", "Low", "17.6"], ["OJ", "Low", "14.5"], ["OJ", "Low", "16.8"], ["OJ", "Low", "15.9"],
        ["OJ", "High", "25.5"], ["OJ", "High", "26.4"], ["OJ", "High", "24.8"], ["OJ", "High", "27.1"], ["OJ", "High", "26.0"],
        ["VC", "Low", "7.3"], ["VC", "Low", "8.2"], ["VC", "Low", "9.1"], ["VC", "Low", "7.9"], ["VC", "Low", "8.6"],
        ["VC", "High", "23.6"], ["VC", "High", "24.9"], ["VC", "High", "25.1"], ["VC", "High", "23.2"], ["VC", "High", "24.4"],
      ]
    ),
    "Paired t-test / Wilcoxon: Pre vs Post Training": new Dataset(
      "Reaction Time Before & After Training",
      [
        { name: "Before", unit: "ms", uncertainty: "1", uncertainty_mode: "fixed" },
        { name: "After", unit: "ms", uncertainty: "1", uncertainty_mode: "fixed" },
      ],
      [
        ["312", "278"], ["298", "265"], ["345", "301"], ["287", "269"],
        ["329", "288"], ["304", "272"], ["351", "310"], ["295", "260"],
        ["318", "285"], ["334", "294"], ["308", "276"], ["322", "281"],
      ]
    ),
    "Correlation Matrix & PCA: Environmental Sensors": new Dataset(
      "Watershed Water Quality Measurements",
      [
        { name: "Temp", unit: "°C", uncertainty: "0.1", uncertainty_mode: "fixed" },
        { name: "Dissolved_O2", unit: "mg/L", uncertainty: "0.2", uncertainty_mode: "fixed" },
        { name: "pH", unit: "", uncertainty: "0.05", uncertainty_mode: "fixed" },
        { name: "Turbidity", unit: "NTU", uncertainty: "0.5", uncertainty_mode: "fixed" },
        { name: "Conductivity", unit: "µS/cm", uncertainty: "2", uncertainty_mode: "fixed" },
      ],
      [
        ["12.1", "10.6", "7.4", "3.2", "210"],
        ["14.5", "9.9", "7.3", "4.1", "235"],
        ["16.8", "9.3", "7.5", "5.0", "260"],
        ["18.2", "8.7", "7.2", "6.4", "295"],
        ["20.4", "8.1", "7.1", "7.9", "320"],
        ["22.0", "7.6", "7.0", "9.2", "355"],
        ["23.5", "7.2", "6.9", "11.1", "390"],
        ["19.1", "8.5", "7.2", "6.8", "305"],
        ["15.3", "9.6", "7.4", "4.5", "248"],
        ["13.0", "10.3", "7.5", "3.6", "222"],
        ["21.2", "7.8", "7.0", "8.5", "340"],
        ["17.6", "9.0", "7.3", "5.7", "278"],
      ]
    ),
    "Chi-Square Contingency: Study Method vs Outcome": new Dataset(
      "Study Method vs Exam Pass",
      [{ name: "Method" }, { name: "Outcome" }],
      [
        ...Array.from({ length: 28 }, () => ["Active Recall", "Pass"]),
        ...Array.from({ length: 6 }, () => ["Active Recall", "Fail"]),
        ...Array.from({ length: 15 }, () => ["Rereading", "Pass"]),
        ...Array.from({ length: 19 }, () => ["Rereading", "Fail"]),
        ...Array.from({ length: 31 }, () => ["Practice Tests", "Pass"]),
        ...Array.from({ length: 5 }, () => ["Practice Tests", "Fail"]),
      ]
    ),
  };
}
