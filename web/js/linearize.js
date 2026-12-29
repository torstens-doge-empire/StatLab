/**
 * StatLab Web — Data Linearization Transforms, Uncertainty Propagation & Candidate Selection
 * Mirrors statlab/linearize.py for 100% parity with the Python desktop & CLI engine.
 */

import { Dataset, numericUncertainty, prettyVarName, tryParseFloat } from "./data.js";

export const AXIS_TRANSFORMS = [
  ["none", "None (v)", "{v}"],
  ["square", "Square (v²)", "{v}²"],
  ["cube", "Cube (v³)", "{v}³"],
  ["sqrt", "Square Root (√v)", "√({v})"],
  ["inv", "Reciprocal (1/v)", "1 / {v}"],
  ["inv_sq", "Inverse Square (1/v²)", "1 / {v}²"],
  ["inv_sqrt", "Inverse Sqrt (1/√v)", "1 / √({v})"],
  ["ln", "Natural Log (ln v)", "ln({v})"],
  ["log10", "Log₁₀ (log₁₀ v)", "log₁₀({v})"],
  ["exp", "Exponential (e^v)", "exp({v})"],
  ["power", "Custom Power (v^p)", "{v}^p"],
];

export const VALID_TRANSFORMS = new Set(AXIS_TRANSFORMS.map((t) => t[0]));

export const LINEARIZATION_PRESETS = [
  ["none", "None (Raw Data)", "none", "none", "y = m·x + b"],
  ["power_loglog", "Power Law: ln(y) vs ln(x)", "ln", "ln", "y = a·x^b"],
  ["power_log10", "Power Law: log₁₀(y) vs log₁₀(x)", "log10", "log10", "y = a·x^b"],
  ["exponential", "Exponential: ln(y) vs x", "none", "ln", "y = a·e^(b·x)"],
  ["logarithmic", "Logarithmic: y vs ln(x)", "ln", "none", "y = a·ln(x) + b"],
  ["quadratic_x", "Quadratic: y vs x²", "square", "none", "y = m·x² + b"],
  ["sqrt_y2", "Square Root / Pendulum: y² vs x", "none", "square", "y² = m·x + b"],
  ["inverse", "Inverse (Boyle): y vs 1/x", "inv", "none", "y = m/x + b"],
  ["inverse_sq", "Inverse Square: y vs 1/x²", "inv_sq", "none", "y = m/x² + b"],
  ["arrhenius", "Arrhenius: ln(y) vs 1/x", "inv", "ln", "y = a·e^(b/x)"],
  ["reciprocal_y", "Lineweaver-Burk: 1/y vs 1/x", "inv", "inv", "1/y = m/x + b"],
];

export const UNC_PROP_METHODS = [
  ["calculus", "First-Order Propagation (|f'(v)|·Δv)"],
  ["half_range", "IB Max/Min Half-Range (|f(v+Δv)−f(v−Δv)|/2)"],
];

export function resolvePresetTransforms(preset = null, xTransform = null, yTransform = null) {
  let tx = "none";
  let ty = "none";
  if (preset) {
    const found = LINEARIZATION_PRESETS.find((p) => p[0] === preset);
    if (found) {
      tx = found[2];
      ty = found[3];
    }
  }
  if (xTransform && VALID_TRANSFORMS.has(xTransform)) tx = xTransform;
  if (yTransform && VALID_TRANSFORMS.has(yTransform)) ty = yTransform;
  return [tx, ty];
}

export function matchPresetId(xTransform, yTransform) {
  const found = LINEARIZATION_PRESETS.find((p) => p[2] === xTransform && p[3] === yTransform);
  return found ? found[0] : "custom";
}

function fmtPowerStr(p) {
  if (Math.abs(p - Math.round(p)) < 1e-9) return String(Math.round(p));
  return Number(p.toPrecision(3)).toString();
}

export function formatTransformedVarName(name, transform, power = 2.0) {
  const base = prettyVarName((name || "v").trim() || "v");
  if (transform === "none") return base;
  if (transform === "square") return `${base}²`;
  if (transform === "cube") return `${base}³`;
  if (transform === "sqrt") return `√(${base})`;
  if (transform === "inv") return `1 / ${base}`;
  if (transform === "inv_sq") return `1 / ${base}²`;
  if (transform === "inv_sqrt") return `1 / √(${base})`;
  if (transform === "ln") return `ln(${base})`;
  if (transform === "log10") return `log₁₀(${base})`;
  if (transform === "exp") return `exp(${base})`;
  if (transform === "power") return `${base}^${fmtPowerStr(power)}`;
  return base;
}

export function formatTransformedUnit(unit, transform, power = 2.0) {
  const u = (unit || "").trim();
  if (!u || transform === "none") return u;
  if (transform === "ln" || transform === "log10" || transform === "exp") return "";
  const needsParens = /[ /·*]/.test(u);
  const ub = needsParens ? `(${u})` : u;
  if (transform === "square") return `${ub}²`;
  if (transform === "cube") return `${ub}³`;
  if (transform === "sqrt") return `${ub}^(1/2)`;
  if (transform === "inv") return `${ub}⁻¹`;
  if (transform === "inv_sq") return `${ub}⁻²`;
  if (transform === "inv_sqrt") return `${ub}^(-1/2)`;
  if (transform === "power") return `${ub}^${fmtPowerStr(power)}`;
  return u;
}

export function formatTransformedMeta(meta, transform, power = 2.0, fallbackName = "X") {
  const baseName = meta?.name || fallbackName;
  const baseUnit = meta?.unit || "";
  if (transform === "none") {
    return meta
      ? { ...meta }
      : { name: fallbackName, unit: "", uncertainty: "", uncertainty_mode: "none", role: "auto" };
  }
  return {
    name: formatTransformedVarName(baseName, transform, power),
    unit: formatTransformedUnit(baseUnit, transform, power),
    uncertainty: "",
    uncertainty_mode: "none",
    role: meta?.role || "auto",
  };
}

export function evalScalarTransform(v, transform, power = 2.0) {
  if (!Number.isFinite(v)) return null;
  let out;
  if (transform === "none") out = v;
  else if (transform === "square") out = v * v;
  else if (transform === "cube") out = v * v * v;
  else if (transform === "sqrt") {
    if (v < 0) return null;
    out = Math.sqrt(v);
  } else if (transform === "inv") {
    if (Math.abs(v) < 1e-15) return null;
    out = 1 / v;
  } else if (transform === "inv_sq") {
    if (Math.abs(v) < 1e-15) return null;
    out = 1 / (v * v);
  } else if (transform === "inv_sqrt") {
    if (v <= 0) return null;
    out = 1 / Math.sqrt(v);
  } else if (transform === "ln") {
    if (v <= 0) return null;
    out = Math.log(v);
  } else if (transform === "log10") {
    if (v <= 0) return null;
    out = Math.log10(v);
  } else if (transform === "exp") {
    if (v > 700) return null;
    out = Math.exp(v);
  } else if (transform === "power") {
    if (v < 0 && Math.abs(power - Math.round(power)) > 1e-9) return null;
    if (Math.abs(v) < 1e-15 && power < 0) return null;
    out = Math.pow(v, power);
  } else {
    out = v;
  }
  return Number.isFinite(out) ? out : null;
}

function evalScalarDerivative(v, transform, power = 2.0) {
  if (transform === "none") return 1;
  if (transform === "square") return Math.abs(2 * v);
  if (transform === "cube") return Math.abs(3 * v * v);
  if (transform === "sqrt") return v > 0 ? 0.5 / Math.sqrt(v) : 0;
  if (transform === "inv") return Math.abs(v) > 1e-15 ? 1 / (v * v) : null;
  if (transform === "inv_sq") return Math.abs(v) > 1e-15 ? 2 / (Math.abs(v) ** 3) : null;
  if (transform === "inv_sqrt") return v > 0 ? 0.5 / (v ** 1.5) : null;
  if (transform === "ln") return v > 0 ? 1 / Math.abs(v) : null;
  if (transform === "log10") return v > 0 ? 1 / (Math.abs(v) * Math.LN10) : null;
  if (transform === "exp") return v <= 700 ? Math.exp(v) : null;
  if (transform === "power") {
    if (Math.abs(power) < 1e-15) return 0;
    if (Math.abs(v) < 1e-15 && power < 1) return null;
    if (v < 0 && Math.abs(power - Math.round(power)) > 1e-9) return null;
    return Math.abs(power * (Math.abs(v) ** (power - 1)));
  }
  return 1;
}

export function propagateUncertaintyScalar(v, dv, transform, power = 2.0, method = "calculus") {
  const err = Math.abs(Number(dv));
  if (!Number.isFinite(err) || err === 0 || transform === "none") {
    return Number.isFinite(err) ? err : 0;
  }
  if (method === "half_range") {
    const hi = evalScalarTransform(v + err, transform, power);
    const lo = evalScalarTransform(v - err, transform, power);
    if (hi !== null && lo !== null) return Math.abs(hi - lo) / 2;
  }
  const deriv = evalScalarDerivative(v, transform, power);
  return deriv !== null && Number.isFinite(deriv) ? Math.abs(deriv * err) : 0;
}

export function linearizeXYArrays(xArr, yArr, opts = {}) {
  const {
    xTransform = "none",
    yTransform = "none",
    xPower = 2.0,
    yPower = 2.0,
    dx = null,
    dy = null,
    xMeta = null,
    yMeta = null,
    uncMethod = "calculus",
  } = opts;

  const n = Math.min(xArr.length, yArr.length);
  const xRaw = [], yRaw = [], xOut = [], yOut = [];
  const dxOut = dx ? [] : null;
  const dyOut = dy ? [] : null;
  let droppedCount = 0;

  for (let i = 0; i < n; i++) {
    const tx = evalScalarTransform(xArr[i], xTransform, xPower);
    const ty = evalScalarTransform(yArr[i], yTransform, yPower);
    if (tx === null || ty === null) {
      droppedCount++;
      continue;
    }
    xRaw.push(xArr[i]);
    yRaw.push(yArr[i]);
    xOut.push(tx);
    yOut.push(ty);
    if (dxOut) {
      const ex = i < dx.length && Number.isFinite(dx[i]) ? dx[i] : 0;
      dxOut.push(propagateUncertaintyScalar(xArr[i], ex, xTransform, xPower, uncMethod));
    }
    if (dyOut) {
      const ey = i < dy.length && Number.isFinite(dy[i]) ? dy[i] : 0;
      dyOut.push(propagateUncertaintyScalar(yArr[i], ey, yTransform, yPower, uncMethod));
    }
  }

  return {
    xRaw,
    yRaw,
    x: xOut,
    y: yOut,
    dx: dxOut,
    dy: dyOut,
    xTransform,
    yTransform,
    xPower,
    yPower,
    xMeta: formatTransformedMeta(xMeta, xTransform, xPower, "X"),
    yMeta: formatTransformedMeta(yMeta, yTransform, yPower, "Y"),
    droppedCount,
  };
}

export function backTransformY(ypArr, yTransform, yPower = 2.0) {
  const out = [];
  for (const yp of ypArr) {
    let v;
    if (yTransform === "none") v = yp;
    else if (yTransform === "square") { if (yp < 0) return null; v = Math.sqrt(yp); }
    else if (yTransform === "cube") v = Math.cbrt(yp);
    else if (yTransform === "sqrt") v = yp * yp;
    else if (yTransform === "inv") { if (Math.abs(yp) < 1e-12) return null; v = 1 / yp; }
    else if (yTransform === "inv_sq") { if (yp <= 0) return null; v = 1 / Math.sqrt(yp); }
    else if (yTransform === "inv_sqrt") { if (yp <= 0) return null; v = 1 / (yp * yp); }
    else if (yTransform === "ln") { if (yp > 700) return null; v = Math.exp(yp); }
    else if (yTransform === "log10") { if (yp > 300) return null; v = 10 ** yp; }
    else if (yTransform === "exp") { if (yp <= 0) return null; v = Math.log(yp); }
    else if (yTransform === "power") {
      if (Math.abs(yPower) < 1e-12) return null;
      const invP = 1 / yPower;
      if (yp < 0 && Math.abs(invP - Math.round(invP)) > 1e-9) return null;
      v = Math.pow(yp, invP);
    } else v = yp;
    if (!Number.isFinite(v)) return null;
    out.push(v);
  }
  return out;
}

export function formatLinearizedEquations(slope, intercept, xTransform, yTransform, xPower = 2.0, yPower = 2.0) {
  const f = (v, d = 4) => {
    if (!Number.isFinite(v)) return "—";
    if (Math.abs(v) >= 1e5 || (Math.abs(v) > 0 && Math.abs(v) < 1e-3)) return v.toExponential(3);
    return v.toFixed(d).replace(/\.?0+$/, "") || "0";
  };
  const xSym = formatTransformedVarName("x", xTransform, xPower);
  const ySym = formatTransformedVarName("y", yTransform, yPower);
  const sign = intercept < 0 ? "−" : "+";
  const linEq = xTransform !== "none"
    ? `${ySym} = ${f(slope)}·(${xSym}) ${sign} ${f(Math.abs(intercept))}`
    : `${ySym} = ${f(slope)}·x ${sign} ${f(Math.abs(intercept))}`;

  let origEq = linEq;
  if (xTransform === "none" && yTransform === "none") {
    origEq = `y = ${f(slope)}·x ${sign} ${f(Math.abs(intercept))}`;
  } else if (xTransform === "ln" && yTransform === "ln") {
    origEq = `y = ${f(intercept < 700 ? Math.exp(intercept) : NaN)} · x^(${f(slope)})`;
  } else if (xTransform === "log10" && yTransform === "log10") {
    origEq = `y = ${f(intercept < 300 ? 10 ** intercept : NaN)} · x^(${f(slope)})`;
  } else if (xTransform === "none" && yTransform === "ln") {
    origEq = `y = ${f(intercept < 700 ? Math.exp(intercept) : NaN)} · e^(${f(slope)}·x)`;
  } else if (xTransform === "ln" && yTransform === "none") {
    origEq = `y = ${f(slope)}·ln(x) ${sign} ${f(Math.abs(intercept))}`;
  } else if (xTransform === "square" && yTransform === "none") {
    origEq = `y = ${f(slope)}·x² ${sign} ${f(Math.abs(intercept))}`;
  } else if (xTransform === "none" && yTransform === "square") {
    origEq = `y = √(${f(slope)}·x ${sign} ${f(Math.abs(intercept))})`;
  } else if (xTransform === "inv" && yTransform === "none") {
    origEq = `y = ${f(slope)}/x ${sign} ${f(Math.abs(intercept))}`;
  } else if (xTransform === "inv_sq" && yTransform === "none") {
    origEq = `y = ${f(slope)}/x² ${sign} ${f(Math.abs(intercept))}`;
  } else if (xTransform === "inv" && yTransform === "ln") {
    origEq = `y = ${f(intercept < 700 ? Math.exp(intercept) : NaN)} · e^(${f(slope)}/x)`;
  } else if (xTransform === "inv" && yTransform === "inv") {
    origEq = `y = 1 / (${f(slope)}/x ${sign} ${f(Math.abs(intercept))})`;
  }
  return [linEq, origEq];
}

export function linearizeDataset(dataset, xCol, yCol, opts = {}) {
  const {
    xTransform = "none",
    yTransform = "none",
    xPower = 2.0,
    yPower = 2.0,
    xErrCol = null,
    yErrCol = null,
    uncMethod = "calculus",
    appendColumns = false,
  } = opts;

  const xi = dataset.colIndex(xCol);
  const yi = dataset.colIndex(yCol);
  const xMeta = dataset.getMeta(xCol);
  const yMeta = dataset.getMeta(yCol);
  const names = dataset.colNames();
  const xeIdx = xErrCol && names.includes(xErrCol) ? dataset.colIndex(xErrCol) : -1;
  const yeIdx = yErrCol && names.includes(yErrCol) ? dataset.colIndex(yErrCol) : -1;

  const hasXUnc = xeIdx >= 0 || (xMeta?.uncertainty?.trim() && xMeta.uncertainty_mode !== "none");
  const hasYUnc = yeIdx >= 0 || (yMeta?.uncertainty?.trim() && yMeta.uncertainty_mode !== "none");

  const rowErr = (row, val, errIdx, meta) => {
    if (errIdx >= 0) return tryParseFloat(row[errIdx]);
    if (!meta || meta.uncertainty_mode === "none" || !meta.uncertainty?.trim()) return null;
    const num = numericUncertainty(meta);
    if (num === null) return null;
    if (meta.uncertainty_mode === "percent" || meta.uncertainty.trim().endsWith("%")) {
      return Math.abs(val) * (num / 100);
    }
    return num;
  };

  const txMeta = formatTransformedMeta(xMeta, xTransform, xPower, xCol);
  const tyMeta = formatTransformedMeta(yMeta, yTransform, yPower, yCol);
  txMeta.role = "x";
  tyMeta.role = "y";

  const existing = new Set(appendColumns ? names : []);
  const unique = (name) => {
    if (!existing.has(name)) { existing.add(name); return name; }
    let cand = `${name} (lin)`, k = 2;
    while (existing.has(cand)) cand = `${name} (lin) ${k++}`;
    existing.add(cand);
    return cand;
  };
  txMeta.name = unique(txMeta.name);
  tyMeta.name = unique(tyMeta.name);

  const newCols = [txMeta, tyMeta];
  if (hasXUnc) {
    newCols.push({
      name: unique(xTransform !== "none" ? `Δ(${txMeta.name})` : (xErrCol || "Δx")),
      unit: txMeta.unit,
      uncertainty: "",
      uncertainty_mode: "none",
      role: "x_err",
    });
  }
  if (hasYUnc) {
    newCols.push({
      name: unique(yTransform !== "none" ? `Δ(${tyMeta.name})` : (yErrCol || "Δy")),
      unit: tyMeta.unit,
      uncertainty: "",
      uncertainty_mode: "none",
      role: "y_err",
    });
  }

  const fmtCell = (v) => (v === null || !Number.isFinite(v) ? "" : Number(v.toPrecision(6)).toString());

  if (appendColumns) {
    const outCols = [
      ...dataset.columns.map((c) => ({
        ...c,
        role: ["x", "y", "x_err", "y_err"].includes(c.role) ? "auto" : c.role,
      })),
      ...newCols,
    ];
    const outRows = dataset.rows.map((row) => {
      const base = [...row];
      while (base.length < dataset.columns.length) base.push("");
      const xv = tryParseFloat(base[xi]), yv = tryParseFloat(base[yi]);
      const txv = xv !== null ? evalScalarTransform(xv, xTransform, xPower) : null;
      const tyv = yv !== null ? evalScalarTransform(yv, yTransform, yPower) : null;
      const extra = [fmtCell(txv), fmtCell(tyv)];
      if (hasXUnc) {
        const dxv = xv !== null ? rowErr(base, xv, xeIdx, xMeta) : null;
        extra.push(xv !== null && dxv !== null && txv !== null ? fmtCell(propagateUncertaintyScalar(xv, dxv, xTransform, xPower, uncMethod)) : "");
      }
      if (hasYUnc) {
        const dyv = yv !== null ? rowErr(base, yv, yeIdx, yMeta) : null;
        extra.push(yv !== null && dyv !== null && tyv !== null ? fmtCell(propagateUncertaintyScalar(yv, dyv, yTransform, yPower, uncMethod)) : "");
      }
      return [...base.slice(0, dataset.columns.length), ...extra];
    });
    return new Dataset(dataset.name, outCols, outRows);
  }

  const outRows = [];
  for (const row of dataset.rows) {
    const xv = tryParseFloat(row[xi]), yv = tryParseFloat(row[yi]);
    if (xv === null || yv === null) continue;
    const txv = evalScalarTransform(xv, xTransform, xPower);
    const tyv = evalScalarTransform(yv, yTransform, yPower);
    if (txv === null || tyv === null) continue;
    const rOut = [fmtCell(txv), fmtCell(tyv)];
    if (hasXUnc) {
      const dxv = rowErr(row, xv, xeIdx, xMeta);
      rOut.push(dxv !== null ? fmtCell(propagateUncertaintyScalar(xv, dxv, xTransform, xPower, uncMethod)) : "");
    }
    if (hasYUnc) {
      const dyv = rowErr(row, yv, yeIdx, yMeta);
      rOut.push(dyv !== null ? fmtCell(propagateUncertaintyScalar(yv, dyv, yTransform, yPower, uncMethod)) : "");
    }
    outRows.push(rOut);
  }
  return new Dataset(`${dataset.name} (Linearized)`, newCols, outRows);
}
