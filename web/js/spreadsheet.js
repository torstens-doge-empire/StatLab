/**
 * StatLab Web — Excel-like Interactive Spreadsheet & Formula Evaluator
 * Features: A/B/C column letters, inline editable headers, Formula Bar (fx),
 * click/drag/Shift+Arrow range selection, instant click-to-type, Enter/Tab/Arrow navigation,
 * direct Ctrl+C/Ctrl+X/Ctrl+V multi-cell paste, Ctrl+Z/Ctrl+Y undo/redo, live Count/Sum/Avg,
 * and Excel formulas (=SUM, =AVERAGE, =STDEV, =MEDIAN, =MIN, =MAX, =A1*2+1, etc.).
 */

import {
  COLUMN_ROLES,
  Dataset,
  describeVariable,
  formatAxisLabel,
  parseHeaderMeta,
  prettyVarName,
  roleTooltip,
  tryParseFloat,
} from "./data.js";
import { mean, median, stdev } from "./stats.js";

export function colIndexToLetter(idx) {
  let out = "";
  let n = idx + 1;
  while (n > 0) {
    const rem = (n - 1) % 26;
    out = String.fromCharCode(65 + rem) + out;
    n = Math.floor((n - 1) / 26);
  }
  return out;
}

export function colLetterToIndex(letters) {
  let idx = 0;
  for (const ch of letters.toUpperCase()) {
    idx = idx * 26 + (ch.charCodeAt(0) - 64);
  }
  return Math.max(0, idx - 1);
}

const RANGE_FUNC_RE = /\b(SUM|AVERAGE|AVG|MEAN|STDEV|SD|MEDIAN|MIN|MAX|COUNT)\s*\(\s*([A-Za-z]{1,2})(\d+)\s*:\s*([A-Za-z]{1,2})(\d+)\s*\)/gi;
const CELL_REF_RE = /\b([A-Za-z]{1,2})(\d+)\b/g;
const SAFE_MATH_RE = /Math\.(sqrt|abs|round|log10|log|exp|sin|cos|tan|pow|min|max|PI)/g;
const BAD_EXPR_RE = /[^0-9+\-*/().,\s%eE]/;
const isFormulaStr = (v) => {
  const s = String(v ?? "");
  return s.length > 0 && (s[0] === "=" || s.trimStart()[0] === "=");
};

export function evaluateFormula(expr, dataset, depth = 0, memo = null) {
  if (depth > 6) return "#CYCLE!";
  const text = String(expr || "").trim();
  if (!text.startsWith("=")) return text;
  const body = text.slice(1).trim();
  if (!body) return "";
  const cache = memo || new Map();

  const cellNum = (ci, ri) => {
    if (ri < 0 || ri >= dataset.rows.length || ci < 0 || ci >= dataset.columns.length) return null;
    const key = ri * 1024 + ci;
    if (cache.has(key)) return cache.get(key);
    let raw = String(dataset.rows[ri][ci] ?? "");
    if (isFormulaStr(raw)) raw = evaluateFormula(raw, dataset, depth + 1, cache);
    const v = tryParseFloat(raw);
    cache.set(key, v);
    return v;
  };

  const rangeVals = (c1, r1, c2, r2) => {
    const ci1 = colLetterToIndex(c1), ri1 = Number(r1) - 1;
    const ci2 = colLetterToIndex(c2), ri2 = Number(r2) - 1;
    const loC = Math.min(ci1, ci2), hiC = Math.max(ci1, ci2);
    const loR = Math.min(ri1, ri2), hiR = Math.max(ri1, ri2);
    const vals = [];
    for (let r = loR; r <= hiR; r++) {
      for (let c = loC; c <= hiC; c++) {
        const v = cellNum(c, r);
        if (v !== null) vals.push(v);
      }
    }
    return vals;
  };

  let parsed = body.replace(RANGE_FUNC_RE, (_, fnName, c1, r1, c2, r2) => {
    const fn = fnName.toUpperCase();
    const vals = rangeVals(c1, r1, c2, r2);
    if (fn === "COUNT") return String(vals.length);
    if (!vals.length) return "0";
    if (fn === "SUM") return String(vals.reduce((a, b) => a + b, 0));
    if (fn === "AVERAGE" || fn === "AVG" || fn === "MEAN") return String(mean(vals));
    if (fn === "STDEV" || fn === "SD") return String(vals.length > 1 ? stdev(vals) : 0);
    if (fn === "MEDIAN") return String(median(vals));
    if (fn === "MIN") return String(Math.min(...vals));
    if (fn === "MAX") return String(Math.max(...vals));
    return "0";
  });

  parsed = parsed.replace(CELL_REF_RE, (_, colL, rowS) => {
    const v = cellNum(colLetterToIndex(colL), Number(rowS) - 1);
    return v !== null ? `(${v})` : "0";
  });

  parsed = parsed
    .replace(/\^/g, "**")
    .replace(/\b(SQRT|ABS|ROUND|LOG10|EXP|SIN|COS|TAN|POW|MIN|MAX)\s*\(/gi, (_, fn) => `Math.${fn.toLowerCase()}(`)
    .replace(/\bLN\s*\(/gi, "Math.log(")
    .replace(/\bLOG\s*\(/gi, "Math.log10(")
    .replace(/\bPI\b/gi, "Math.PI");

  if (BAD_EXPR_RE.test(parsed.replace(SAFE_MATH_RE, ""))) return "#ERR!";

  try {
    const val = Function(`"use strict"; return (${parsed});`)();
    if (typeof val === "number" && Number.isFinite(val)) {
      return Number(val.toPrecision(6)).toString();
    }
    return String(val);
  } catch (_) {
    return "#ERR!";
  }
}

export function resolveDatasetFormulas(dataset) {
  const hasFormula = dataset.rows.some((r) => r.some(isFormulaStr));
  if (!hasFormula) return dataset;
  const memo = new Map();
  const evalRows = dataset.rows.map((r) =>
    r.map((c) => (isFormulaStr(c) ? evaluateFormula(c, dataset, 0, memo) : c))
  );
  return new Dataset(dataset.name, dataset.columns, evalRows);
}

export class ExcelSpreadsheet {
  constructor({ tableEl, refEl, formulaEl, statsEl, onChanged, getNotation, onSelectionChanged = null, getFlagOutliers = null }) {
    this.tableEl = tableEl;
    this.refEl = refEl;
    this.formulaEl = formulaEl;
    this.statsEl = statsEl;
    this.onChanged = onChanged;
    this.getNotation = getNotation;
    this.onSelectionChanged = onSelectionChanged;
    this.getFlagOutliers = getFlagOutliers || (() => true);

    this.dataset = Dataset.blank(10);
    this.anchor = { r: 0, c: 0 };
    this.focus = { r: 0, c: 0 };
    this.selectedRows = new Set();
    this.selectedCols = new Set();
    this.rowAnchor = null;
    this.colAnchor = null;
    this.dragKind = null; // "cell" | "row" | "col"
    this.dragging = false;
    this.editing = false;
    this.undoStack = [];
    this.redoStack = [];
    this._ctxMenuEl = null;
    this._tbody = null;
    this._hasFormulas = false;

    this._wireGlobalHandlers();
  }

  _snapshot() {
    return JSON.stringify(this.dataset.toJSON());
  }

  pushUndo() {
    this.undoStack.push(this._snapshot());
    if (this.undoStack.length > 50) this.undoStack.shift();
    this.redoStack.length = 0;
  }

  undo() {
    if (!this.undoStack.length) return false;
    this.redoStack.push(this._snapshot());
    const prev = Dataset.fromJSON(JSON.parse(this.undoStack.pop()));
    this.dataset.columns = prev.columns;
    this.dataset.rows = prev.rows;
    this.render(this.dataset);
    this.onChanged();
    return true;
  }

  redo() {
    if (!this.redoStack.length) return false;
    this.undoStack.push(this._snapshot());
    const nxt = Dataset.fromJSON(JSON.parse(this.redoStack.pop()));
    this.dataset.columns = nxt.columns;
    this.dataset.rows = nxt.rows;
    this.render(this.dataset);
    this.onChanged();
    return true;
  }

  selectionBounds() {
    return {
      r0: Math.min(this.anchor.r, this.focus.r),
      r1: Math.max(this.anchor.r, this.focus.r),
      c0: Math.min(this.anchor.c, this.focus.c),
      c1: Math.max(this.anchor.c, this.focus.c),
    };
  }

  activeRow() {
    return this.focus.r;
  }

  activeCol() {
    return this.focus.c;
  }

  clearHeaderSelection() {
    if (this.selectedRows.size || this.selectedCols.size) {
      this.selectedRows.clear();
      this.selectedCols.clear();
      this._notifySelection();
    }
  }

  _notifySelection() {
    if (this.onSelectionChanged) {
      this.onSelectionChanged(new Set(this.selectedRows), new Set(this.selectedCols));
    }
  }

  deleteSelectedRows() {
    const targets = this.selectedRows.size ? [...this.selectedRows] : [this.focus.r];
    if (!targets.length) return 0;
    this.pushUndo();
    const removed = this.dataset.deleteRows(targets);
    this.selectedRows.clear();
    this.render(this.dataset);
    this.onChanged();
    return removed;
  }

  deleteSelectedCols() {
    const targets = this.selectedCols.size ? [...this.selectedCols] : [this.focus.c];
    if (!targets.length || this.dataset.columns.length <= 1) return 0;
    this.pushUndo();
    const removed = this.dataset.deleteColumns(targets);
    this.selectedCols.clear();
    this.render(this.dataset);
    this.onChanged();
    return removed;
  }

  insertRowAt(idx) {
    this.pushUndo();
    this.dataset.insertRow(idx);
    this.selectedRows.clear();
    this.anchor = { r: idx, c: this.focus.c };
    this.focus = { r: idx, c: this.focus.c };
    this.render(this.dataset);
    this.onChanged();
  }

  insertColAt(idx) {
    this.pushUndo();
    this.dataset.insertColumn(idx);
    this.selectedCols.clear();
    this.anchor = { r: this.focus.r, c: idx };
    this.focus = { r: this.focus.r, c: idx };
    this.render(this.dataset);
    this.onChanged();
  }

  clearSelectedRows() {
    const targets = this.selectedRows.size ? [...this.selectedRows] : [this.focus.r];
    this.pushUndo();
    for (const r of targets) {
      if (r >= 0 && r < this.dataset.rows.length) {
        this.dataset.rows[r] = new Array(this.dataset.columns.length).fill("");
      }
    }
    this.render(this.dataset);
    this.onChanged();
  }

  clearSelectedCols() {
    const targets = this.selectedCols.size ? [...this.selectedCols] : [this.focus.c];
    this.pushUndo();
    for (const c of targets) {
      if (c >= 0 && c < this.dataset.columns.length) {
        for (const row of this.dataset.rows) row[c] = "";
      }
    }
    this.render(this.dataset);
    this.onChanged();
  }

  setSelectedColsRole(role) {
    const targets = this.selectedCols.size ? [...this.selectedCols] : [this.focus.c];
    this.pushUndo();
    for (const c of targets) {
      if (c >= 0 && c < this.dataset.columns.length) {
        this.dataset.columns[c].role = role;
      }
    }
    this.render(this.dataset);
    this.onChanged();
  }

  render(dataset) {
    this.dataset = dataset;
    this.dataset.ensureRectangular();
    while (this.dataset.rows.length < 10) {
      this.dataset.rows.push(new Array(this.dataset.columns.length).fill(""));
    }
    const nrows = this.dataset.rows.length;
    const ncols = this.dataset.columns.length;
    this.anchor.r = Math.min(this.anchor.r, nrows - 1);
    this.anchor.c = Math.min(this.anchor.c, ncols - 1);
    this.focus.r = Math.min(this.focus.r, nrows - 1);
    this.focus.c = Math.min(this.focus.c, ncols - 1);
    this.selectedRows = new Set([...this.selectedRows].filter((r) => r >= 0 && r < nrows));
    this.selectedCols = new Set([...this.selectedCols].filter((c) => c >= 0 && c < ncols));

    const resolved = resolveDatasetFormulas(this.dataset);
    this._hasFormulas = resolved !== this.dataset;
    const outliers = this.getFlagOutliers() ? resolved.outlierCells() : new Set();
    const notation = this.getNotation();

    const letterRow =
      `<tr class="xl-letter-row"><th class="xl-corner" title="Click to select all rows">All</th>` +
      this.dataset.columns
        .map(
          (_, ci) =>
            `<th class="xl-col-letter" data-col-hdr="${ci}" title="Click/drag to highlight column; right-click for menu">${colIndexToLetter(ci)}</th>`
        )
        .join("") +
      `</tr>`;

    const headerRow =
      `<tr class="xl-header-row"><th class="xl-row-num xl-row-static">Name</th>` +
      this.dataset.columns
        .map((meta, ci) => {
          const dispName = prettyVarName(meta.name);
          const blurb = describeVariable(meta.name, meta.role !== "auto" ? meta.role : "");
          const tip = `${blurb} — ${formatAxisLabel(meta, notation)}`;
          const unitBadge = meta.unit || meta.uncertainty ? ` <span class="xl-unit-hint">${meta.unit}${meta.uncertainty ? ` ±${meta.uncertainty}` : ""}</span>` : "";
          return `<th class="xl-hdr-th" title="${tip.replace(/"/g, "&quot;")}"><input class="xl-hdr-input" data-hdr-col="${ci}" value="${dispName.replace(/"/g, "&quot;")}" title="${blurb.replace(/"/g, "&quot;")}" />${unitBadge}</th>`;
        })
        .join("") +
      `</tr>`;

    const roleRow =
      `<tr class="xl-role-row"><th class="xl-row-num xl-row-static" title="Assign Trial, Group, Series, or XY role">Role</th>` +
      this.dataset.columns
        .map((meta, ci) => {
          const role = meta.role || "auto";
          const roleCls = role === "x_err" || role === "y_err" ? "err" : role;
          const opts = COLUMN_ROLES.map(
            ([rid, rlbl, rtip]) =>
              `<option value="${rid}" title="${rtip.replace(/"/g, "&quot;")}" ${rid === role ? "selected" : ""}>${rlbl}</option>`
          ).join("");
          return `<th class="xl-role-th"><select class="xl-role-select xl-role-${roleCls}" data-role-col="${ci}" title="${roleTooltip(role).replace(/"/g, "&quot;")}">${opts}</select></th>`;
        })
        .join("") +
      `</tr>`;

    const bodyRows = this.dataset.rows
      .map((row, ri) => {
        const resRow = resolved.rows[ri] || row;
        const tds = row
          .map((raw, ci) => {
            const isForm = isFormulaStr(raw);
            const disp = isForm ? resRow[ci] : raw;
            const cls = [
              "xl-cell",
              isForm ? "xl-formula-cell" : "",
              outliers.has(`${ri}:${ci}`) ? "outlier-cell" : "",
            ]
              .filter(Boolean)
              .join(" ");
            return `<td class="${cls}" tabindex="-1" data-r="${ri}" data-c="${ci}" title="${isForm ? `Formula: ${raw}` : ""}">${disp}</td>`;
          })
          .join("");
        return `<tr><td class="xl-row-num xl-row-hdr" data-row-hdr="${ri}" title="Click/drag to highlight row; right-click for menu">${ri + 1}</td>${tds}</tr>`;
      })
      .join("");

    this.tableEl.innerHTML = `<thead>${letterRow}${headerRow}${roleRow}</thead><tbody>${bodyRows}</tbody>`;
    this._tbody = this.tableEl.tBodies[0] || null;
    this._applySelectionStyles();
    this._updateFormulaBar();
  }

  refreshOutliers(resolved = null) {
    if (!this._tbody) return;
    const outliers = this.getFlagOutliers()
      ? (resolved || resolveDatasetFormulas(this.dataset)).outlierCells()
      : new Set();
    const trs = this._tbody.rows;
    for (let r = 0; r < trs.length; r++) {
      const cells = trs[r].cells;
      for (let c = 1; c < cells.length; c++) {
        cells[c].classList.toggle("outlier-cell", outliers.has(`${r}:${c - 1}`));
      }
    }
  }

  _closeContextMenu() {
    if (this._ctxMenuEl) {
      this._ctxMenuEl.remove();
      this._ctxMenuEl = null;
    }
  }

  _openContextMenu(x, y, kind, idx) {
    this._closeContextMenu();
    const menu = document.createElement("div");
    menu.className = "xl-ctx-menu";
    menu.style.left = `${Math.min(x, window.innerWidth - 220)}px`;
    menu.style.top = `${Math.min(y, window.innerHeight - 260)}px`;

    const addItem = (label, fn, danger = false) => {
      const b = document.createElement("button");
      b.className = danger ? "xl-ctx-item danger" : "xl-ctx-item";
      b.textContent = label;
      b.addEventListener("click", () => {
        this._closeContextMenu();
        fn();
      });
      menu.appendChild(b);
    };
    const addSep = () => {
      const hr = document.createElement("div");
      hr.className = "xl-ctx-sep";
      menu.appendChild(hr);
    };

    if (kind === "row") {
      const n = this.selectedRows.size || 1;
      addItem("Insert Row Above", () => this.insertRowAt(idx));
      addItem("Insert Row Below", () => this.insertRowAt(idx + 1));
      addSep();
      addItem(`Clear ${n} Row${n > 1 ? "s" : ""}`, () => this.clearSelectedRows());
      addItem(`Delete ${n} Highlighted Row${n > 1 ? "s" : ""}`, () => this.deleteSelectedRows(), true);
    } else {
      const n = this.selectedCols.size || 1;
      addItem("Insert Column Left", () => this.insertColAt(idx));
      addItem("Insert Column Right", () => this.insertColAt(idx + 1));
      addSep();
      addItem(`Clear ${n} Column${n > 1 ? "s" : ""}`, () => this.clearSelectedCols());
      addItem(`Delete ${n} Highlighted Column${n > 1 ? "s" : ""}`, () => this.deleteSelectedCols(), true);
      addSep();
      const hdr = document.createElement("div");
      hdr.className = "xl-ctx-hdr";
      hdr.textContent = "Set Column Role";
      menu.appendChild(hdr);
      COLUMN_ROLES.forEach(([rid, rlbl, rtip]) => {
        addItem(`${rlbl} — ${rtip}`, () => this.setSelectedColsRole(rid));
      });
    }

    document.body.appendChild(menu);
    this._ctxMenuEl = menu;
  }

  _wireGlobalHandlers() {
    window.addEventListener("mouseup", () => {
      this.dragging = false;
      this.dragKind = null;
    });
    document.addEventListener("mousedown", (e) => {
      if (this._ctxMenuEl && !this._ctxMenuEl.contains(e.target)) this._closeContextMenu();
    });

    const selectHdr = (kind, idx, e) => {
      if (e.button === 2) return;
      e.preventDefault();
      this.commitActiveEdit();
      const isCol = kind === "col";
      const anchorVal = isCol ? this.colAnchor : this.rowAnchor;
      const sel = isCol ? this.selectedCols : this.selectedRows;
      (isCol ? this.selectedRows : this.selectedCols).clear();
      let nextSet = sel;
      if (e.shiftKey && anchorVal !== null) {
        const lo = Math.min(anchorVal, idx), hi = Math.max(anchorVal, idx);
        nextSet = new Set(Array.from({ length: hi - lo + 1 }, (_, k) => lo + k));
      } else if (e.ctrlKey || e.metaKey) {
        if (sel.has(idx)) sel.delete(idx); else sel.add(idx);
        if (isCol) this.colAnchor = idx; else this.rowAnchor = idx;
      } else {
        nextSet = new Set([idx]);
        if (isCol) this.colAnchor = idx; else this.rowAnchor = idx;
        this.dragging = true;
        this.dragKind = kind;
      }
      if (isCol) {
        this.selectedCols = nextSet;
        this.anchor = { r: 0, c: idx };
        this.focus = { r: this.dataset.rows.length - 1, c: idx };
      } else {
        this.selectedRows = nextSet;
        this.anchor = { r: idx, c: 0 };
        this.focus = { r: idx, c: this.dataset.columns.length - 1 };
      }
      this._applySelectionStyles();
      this._updateFormulaBar();
      this._cellEl(isCol ? 0 : idx, isCol ? idx : 0)?.focus();
    };

    // Delegated table pointer, header, role, and cell interactions (O(1) listeners instead of O(rows*cols)!)
    this.tableEl.addEventListener("mousedown", (e) => {
      if (e.target.closest(".xl-corner")) {
        e.preventDefault();
        this.commitActiveEdit();
        this.selectedCols.clear();
        this.selectedRows = this.selectedRows.size === this.dataset.rows.length
          ? new Set()
          : new Set(this.dataset.rows.map((_, i) => i));
        this._applySelectionStyles();
        this._updateFormulaBar();
        return;
      }
      const colTh = e.target.closest("th.xl-col-letter");
      if (colTh) { selectHdr("col", Number(colTh.dataset.colHdr), e); return; }
      const rowTd = e.target.closest("td.xl-row-hdr");
      if (rowTd) { selectHdr("row", Number(rowTd.dataset.rowHdr), e); return; }
      const td = e.target.closest("td.xl-cell");
      if (td) {
        if (this.editing && td.isContentEditable) return;
        const r = Number(td.dataset.r), c = Number(td.dataset.c);
        this.commitActiveEdit();
        this.clearHeaderSelection();
        if (e.shiftKey) {
          this.focus = { r, c };
        } else {
          this.anchor = { r, c };
          this.focus = { r, c };
          this.dragging = true;
          this.dragKind = "cell";
        }
        this._applySelectionStyles();
        this._updateFormulaBar();
        td.focus();
      }
    });

    this.tableEl.addEventListener("mouseover", (e) => {
      if (!this.dragging) return;
      if (this.dragKind === "col" && this.colAnchor !== null) {
        const colTh = e.target.closest("th.xl-col-letter");
        if (!colTh) return;
        const ci = Number(colTh.dataset.colHdr);
        const lo = Math.min(this.colAnchor, ci), hi = Math.max(this.colAnchor, ci);
        this.selectedCols = new Set(Array.from({ length: hi - lo + 1 }, (_, k) => lo + k));
        this.focus = { r: this.dataset.rows.length - 1, c: ci };
      } else if (this.dragKind === "row" && this.rowAnchor !== null) {
        const rowTd = e.target.closest("td.xl-row-hdr");
        if (!rowTd) return;
        const ri = Number(rowTd.dataset.rowHdr);
        const lo = Math.min(this.rowAnchor, ri), hi = Math.max(this.rowAnchor, ri);
        this.selectedRows = new Set(Array.from({ length: hi - lo + 1 }, (_, k) => lo + k));
        this.focus = { r: ri, c: this.dataset.columns.length - 1 };
      } else if (this.dragKind === "cell") {
        const td = e.target.closest("td.xl-cell");
        if (!td) return;
        this.focus = { r: Number(td.dataset.r), c: Number(td.dataset.c) };
      } else {
        return;
      }
      this._applySelectionStyles();
      this._updateFormulaBar();
    });

    this.tableEl.addEventListener("dblclick", (e) => {
      const td = e.target.closest("td.xl-cell");
      if (td) this.startEditing(Number(td.dataset.r), Number(td.dataset.c));
    });

    this.tableEl.addEventListener("contextmenu", (e) => {
      const colTh = e.target.closest("th.xl-col-letter");
      if (colTh) {
        e.preventDefault();
        const ci = Number(colTh.dataset.colHdr);
        if (!this.selectedCols.has(ci)) {
          this.selectedRows.clear();
          this.selectedCols = new Set([ci]);
          this.colAnchor = ci;
          this._applySelectionStyles();
        }
        this._openContextMenu(e.clientX, e.clientY, "col", ci);
        return;
      }
      const rowTd = e.target.closest("td.xl-row-hdr");
      if (rowTd) {
        e.preventDefault();
        const ri = Number(rowTd.dataset.rowHdr);
        if (!this.selectedRows.has(ri)) {
          this.selectedCols.clear();
          this.selectedRows = new Set([ri]);
          this.rowAnchor = ri;
          this._applySelectionStyles();
        }
        this._openContextMenu(e.clientX, e.clientY, "row", ri);
      }
    });

    this.tableEl.addEventListener("change", (e) => {
      const inp = e.target.closest(".xl-hdr-input");
      if (inp) {
        const ci = Number(inp.dataset.hdrCol);
        const val = prettyVarName(inp.value.trim());
        if (val && val !== this.dataset.columns[ci].name) {
          this.pushUndo();
          this.dataset.columns[ci].name = val;
          inp.value = val;
          this.onChanged();
        }
        return;
      }
      const sel = e.target.closest(".xl-role-select");
      if (sel) {
        const ci = Number(sel.dataset.roleCol);
        const newRole = sel.value || "auto";
        if (this.dataset.columns[ci].role === newRole) return;
        this.pushUndo();
        if (["x", "x_err", "y_err"].includes(newRole)) {
          this.dataset.columns.forEach((other, idx) => {
            if (idx !== ci && other.role === newRole) other.role = "auto";
          });
        }
        this.dataset.columns[ci].role = newRole;
        this.render(this.dataset);
        this.onChanged();
      }
    });

    // Formula bar live sync
    this.formulaEl.addEventListener("input", () => {
      const td = this._cellEl(this.focus.r, this.focus.c);
      if (td) td.textContent = this.formulaEl.value;
    });
    this.formulaEl.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        this._setCellValue(this.focus.r, this.focus.c, this.formulaEl.value);
        this.moveFocus(1, 0);
      } else if (e.key === "Escape") {
        this._updateFormulaBar();
        this.selectCell(this.focus.r, this.focus.c);
      }
    });

    // Excel keyboard navigation & direct copy/paste inside the grid
    this.tableEl.addEventListener("keydown", (e) => {
      if (e.target.classList.contains("xl-hdr-input")) {
        if (e.key === "Enter") {
          e.preventDefault();
          e.target.blur();
          this.selectCell(0, Number(e.target.dataset.hdrCol));
        }
        return;
      }
      if (e.target.classList.contains("xl-role-select")) return;
      const ctrl = e.ctrlKey || e.metaKey;

      if (ctrl && e.key.toLowerCase() === "z") {
        e.preventDefault();
        this.undo();
        return;
      }
      if (ctrl && e.key.toLowerCase() === "y") {
        e.preventDefault();
        this.redo();
        return;
      }
      if (ctrl && e.key === "-") {
        e.preventDefault();
        if (this.selectedCols.size) this.deleteSelectedCols();
        else this.deleteSelectedRows();
        return;
      }
      if (ctrl && e.key.toLowerCase() === "c" && !this.editing) {
        e.preventDefault();
        this._copySelection();
        return;
      }
      if (ctrl && e.key.toLowerCase() === "x" && !this.editing) {
        e.preventDefault();
        this._copySelection();
        this._clearSelection();
        return;
      }

      if (e.key === "Enter") {
        e.preventDefault();
        this.commitActiveEdit();
        this.moveFocus(e.shiftKey ? -1 : 1, 0);
        return;
      }
      if (e.key === "Tab") {
        e.preventDefault();
        this.commitActiveEdit();
        this.moveFocus(0, e.shiftKey ? -1 : 1);
        return;
      }
      if (e.key === "Escape") {
        e.preventDefault();
        this.cancelEdit();
        return;
      }
      if (e.key === "F2" && !this.editing) {
        e.preventDefault();
        this.startEditing(this.focus.r, this.focus.c);
        return;
      }

      if (!this.editing) {
        if (e.key === "ArrowDown") { e.preventDefault(); this.moveFocus(1, 0, e.shiftKey); return; }
        if (e.key === "ArrowUp") { e.preventDefault(); this.moveFocus(-1, 0, e.shiftKey); return; }
        if (e.key === "ArrowRight") { e.preventDefault(); this.moveFocus(0, 1, e.shiftKey); return; }
        if (e.key === "ArrowLeft") { e.preventDefault(); this.moveFocus(0, -1, e.shiftKey); return; }
        if (e.key === "Delete" || e.key === "Backspace") {
          e.preventDefault();
          if (this.selectedRows.size) this.deleteSelectedRows();
          else if (this.selectedCols.size) this.deleteSelectedCols();
          else this._clearSelection();
          return;
        }
        // Printable character: instant Excel click-and-type!
        if (e.key.length === 1 && !ctrl && !e.altKey) {
          this.startEditing(this.focus.r, this.focus.c, e.key);
          e.preventDefault();
        }
      }
    });

    // Direct Ctrl+V multi-cell paste straight into the grid
    this.tableEl.addEventListener("paste", (e) => {
      if (e.target.classList.contains("xl-hdr-input")) return;
      const text = e.clipboardData?.getData("text/plain");
      if (!text) return;
      const lines = text.split(/\r?\n/).filter((l) => l.length > 0);
      const isMulti = lines.length > 1 || text.includes("\t");
      if (!isMulti && this.editing) return; // normal single-cell text paste while editing

      e.preventDefault();
      this.editing = false;
      this.pushUndo();

      const delim = text.includes("\t") ? "\t" : (lines[0].includes(",") ? "," : null);
      const parsed = lines.map((ln) => (delim ? ln.split(delim) : ln.trim().split(/\s+/)).map((s) => s.trim()));
      const maxW = Math.max(...parsed.map((r) => r.length));

      const sr = this.focus.r, sc = this.focus.c;
      const wasBlank = !this.dataset.hasData();
      let startIdx = 0;
      if (wasBlank && sr === 0 && sc === 0 && parsed.length >= 2) {
        const row0HasText = parsed[0].some((v) => v && tryParseFloat(v) === null);
        const row1HasNum = parsed[1].some((v) => tryParseFloat(v) !== null);
        if (row0HasText && row1HasNum) {
          this.dataset.columns = parsed[0].map((h, k) => ({
            ...parseHeaderMeta(h || `Col ${k + 1}`),
            role: "auto",
          }));
          this.dataset.rows = [];
          startIdx = 1;
        }
      }

      while (this.dataset.columns.length < sc + maxW) {
        this.dataset.columns.push({ name: `Col ${this.dataset.columns.length + 1}`, unit: "", uncertainty: "", uncertainty_mode: "none", role: "auto" });
      }
      this.dataset.ensureRectangular();
      const dataRows = parsed.slice(startIdx);
      while (this.dataset.rows.length < sr + dataRows.length) {
        this.dataset.rows.push(new Array(this.dataset.columns.length).fill(""));
      }
      dataRows.forEach((prow, dr) => {
        prow.forEach((val, dc) => {
          this.dataset.rows[sr + dr][sc + dc] = val;
        });
      });
      if (wasBlank && startIdx === 1) {
        this.dataset.applyLayout("auto");
      }
      this.anchor = { r: sr, c: sc };
      this.focus = { r: sr + Math.max(0, dataRows.length - 1), c: sc + maxW - 1 };
      this.render(this.dataset);
      this.onChanged();
    });
  }

  _cellEl(r, c) {
    return this._tbody?.rows[r]?.cells[c + 1] || null;
  }

  _appendBlankRowDom(ri, ncols) {
    if (!this._tbody) return;
    const tr = document.createElement("tr");
    let html = `<td class="xl-row-num xl-row-hdr" data-row-hdr="${ri}" title="Click/drag to highlight row; right-click for menu">${ri + 1}</td>`;
    for (let c = 0; c < ncols; c++) {
      html += `<td class="xl-cell" tabindex="-1" data-r="${ri}" data-c="${c}"></td>`;
    }
    tr.innerHTML = html;
    this._tbody.appendChild(tr);
  }

  selectCell(r, c) {
    this.anchor = { r, c };
    this.focus = { r, c };
    this._applySelectionStyles();
    this._updateFormulaBar();
    const td = this._cellEl(r, c);
    if (td) {
      td.focus();
      td.scrollIntoView({ block: "nearest", inline: "nearest" });
    }
  }

  moveFocus(dr, dc, extend = false) {
    const ncols = this.dataset.columns.length;
    let nr = this.focus.r + dr;
    let nc = this.focus.c + dc;
    if (nc >= ncols) { nc = 0; nr += 1; }
    if (nc < 0) { nc = Math.max(0, ncols - 1); nr = Math.max(0, nr - 1); }
    nr = Math.max(0, nr);

    if (nr >= this.dataset.rows.length) {
      const newRi = this.dataset.rows.length;
      this.dataset.rows.push(new Array(ncols).fill(""));
      this._appendBlankRowDom(newRi, ncols);
      this.focus = { r: nr, c: nc };
      if (!extend) this.anchor = { r: nr, c: nc };
      this._applySelectionStyles();
      this._updateFormulaBar();
      const td = this._cellEl(nr, nc);
      if (td) {
        td.focus();
        td.scrollIntoView({ block: "nearest", inline: "nearest" });
      }
      return;
    }

    this.focus = { r: nr, c: nc };
    if (!extend) this.anchor = { r: nr, c: nc };
    this._applySelectionStyles();
    this._updateFormulaBar();
    const td = this._cellEl(nr, nc);
    if (td) {
      td.focus();
      td.scrollIntoView({ block: "nearest", inline: "nearest" });
    }
  }

  startEditing(r, c, replaceWithChar = null) {
    const td = this._cellEl(r, c);
    if (!td) return;
    this.editing = true;
    td.contentEditable = "true";
    td.classList.add("xl-editing");
    const raw = this.dataset.rows[r][c] ?? "";
    td.textContent = replaceWithChar !== null ? replaceWithChar : raw;
    this.formulaEl.value = td.textContent;
    td.focus();
    // Place caret at end
    const range = document.createRange();
    range.selectNodeContents(td);
    range.collapse(false);
    const sel = window.getSelection();
    sel.removeAllRanges();
    sel.addRange(range);

    td.oninput = () => {
      this.formulaEl.value = td.textContent;
    };
    td.onblur = () => {
      if (this.editing) this.commitActiveEdit();
    };
  }

  commitActiveEdit() {
    if (!this.editing) return;
    const td = this._cellEl(this.focus.r, this.focus.c);
    this.editing = false;
    if (!td) return;
    const val = td.textContent.trim();
    td.contentEditable = "false";
    td.classList.remove("xl-editing");
    td.oninput = null;
    td.onblur = null;
    this._setCellValue(this.focus.r, this.focus.c, val);
  }

  cancelEdit() {
    if (!this.editing) return;
    const td = this._cellEl(this.focus.r, this.focus.c);
    this.editing = false;
    if (td) {
      td.contentEditable = "false";
      td.classList.remove("xl-editing");
      const raw = this.dataset.rows[this.focus.r][this.focus.c] ?? "";
      td.textContent = raw.trim().startsWith("=") ? evaluateFormula(raw, this.dataset) : raw;
      td.focus();
    }
    this._updateFormulaBar();
  }

  _setCellValue(r, c, val) {
    const cleaned = String(val ?? "").trim();
    const td = this._cellEl(r, c);
    if (this.dataset.rows[r][c] === cleaned) {
      if (td && isFormulaStr(cleaned)) td.textContent = evaluateFormula(cleaned, this.dataset);
      return;
    }
    this.pushUndo();
    this.dataset.rows[r][c] = cleaned;
    const isForm = isFormulaStr(cleaned);
    if (isForm) this._hasFormulas = true;
    if (td) {
      td.classList.toggle("xl-formula-cell", isForm);
      td.title = isForm ? `Formula: ${cleaned}` : "";
      td.textContent = isForm ? evaluateFormula(cleaned, this.dataset) : cleaned;
    }
    if (this._hasFormulas && this._tbody) {
      let anyForm = false;
      const memo = new Map();
      const trs = this._tbody.rows;
      for (let rr = 0; rr < this.dataset.rows.length; rr++) {
        const row = this.dataset.rows[rr];
        for (let cc = 0; cc < row.length; cc++) {
          if (isFormulaStr(row[cc])) {
            anyForm = true;
            const cellEl = trs[rr]?.cells[cc + 1];
            if (cellEl) cellEl.textContent = evaluateFormula(row[cc], this.dataset, 0, memo);
          }
        }
      }
      this._hasFormulas = anyForm;
    }
    this._updateFormulaBar();
    this.onChanged();
  }

  _clearSelection() {
    const { r0, r1, c0, c1 } = this.selectionBounds();
    let changed = false;
    for (let r = r0; r <= r1; r++) {
      for (let c = c0; c <= c1; c++) {
        if (this.dataset.rows[r][c] !== "") changed = true;
      }
    }
    if (!changed) return;
    this.pushUndo();
    for (let r = r0; r <= r1; r++) {
      for (let c = c0; c <= c1; c++) this.dataset.rows[r][c] = "";
    }
    this.render(this.dataset);
    this.onChanged();
  }

  _copySelection() {
    const { r0, r1, c0, c1 } = this.selectionBounds();
    const lines = [];
    for (let r = r0; r <= r1; r++) {
      const cells = [];
      for (let c = c0; c <= c1; c++) {
        const raw = this.dataset.rows[r][c] ?? "";
        cells.push(raw.trim().startsWith("=") ? evaluateFormula(raw, this.dataset) : raw);
      }
      lines.push(cells.join("\t"));
    }
    navigator.clipboard?.writeText(lines.join("\n")).catch(() => {});
  }

  _applySelectionStyles() {
    const { r0, r1, c0, c1 } = this.selectionBounds();
    const hasHdrSel = this.selectedRows.size > 0 || this.selectedCols.size > 0;
    this.tableEl.querySelectorAll("th.xl-col-letter").forEach((th) => {
      th.classList.toggle("xl-sel-hdr", this.selectedCols.has(Number(th.dataset.colHdr)));
    });
    this.tableEl.querySelectorAll("td.xl-row-hdr").forEach((td) => {
      td.classList.toggle("xl-sel-hdr", this.selectedRows.has(Number(td.dataset.rowHdr)));
    });
    this.tableEl.querySelectorAll("td.xl-cell").forEach((td) => {
      const r = Number(td.dataset.r), c = Number(td.dataset.c);
      const inHdr = this.selectedRows.has(r) || this.selectedCols.has(c);
      const inRange = !hasHdrSel && r >= r0 && r <= r1 && c >= c0 && c <= c1;
      const isFocus = !hasHdrSel && r === this.focus.r && c === this.focus.c;
      td.classList.toggle("xl-in-range", inRange || inHdr);
      td.classList.toggle("xl-sel-cell", inHdr);
      td.classList.toggle("xl-active", isFocus);
    });
    this._notifySelection();
  }

  _updateFormulaBar() {
    if (this.formulaEl?.closest(".xl-formula-bar")?.hidden) return;
    const { r0, r1, c0, c1 } = this.selectionBounds();
    const single = r0 === r1 && c0 === c1;
    this.refEl.textContent = single
      ? `${colIndexToLetter(c0)}${r0 + 1}`
      : `${colIndexToLetter(c0)}${r0 + 1}:${colIndexToLetter(c1)}${r1 + 1}`;
    this.formulaEl.value = this.dataset.rows[this.focus.r]?.[this.focus.c] ?? "";

    // Compute Excel-style selection stats (Count / Sum / Avg)
    const vals = [];
    for (let r = r0; r <= r1; r++) {
      for (let c = c0; c <= c1; c++) {
        const raw = this.dataset.rows[r]?.[c] ?? "";
        const eff = isFormulaStr(raw) ? evaluateFormula(raw, this.dataset) : raw;
        const n = tryParseFloat(eff);
        if (n !== null) vals.push(n);
      }
    }
    if (vals.length > 0) {
      const sum = vals.reduce((a, b) => a + b, 0);
      const avg = sum / vals.length;
      this.statsEl.textContent = `Count: ${vals.length}  •  Sum: ${Number(sum.toPrecision(5))}  •  Avg: ${Number(avg.toPrecision(5))}`;
    } else {
      this.statsEl.textContent = "Tip: Click any cell and type, or Ctrl+V from Excel / Sheets";
    }
  }
}
