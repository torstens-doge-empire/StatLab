# StatLab — Development Processes & Contributor Guide

This document defines the concrete engineering workflow, parity rules, verification gates, and handoff conventions for maintaining and extending StatLab (for both human contributors and AI coding agents).

---

## 1. Cold-Start Protocol (New Chat / New Model / New Contributor)

Before editing any code:
1. Read [`ARCHITECTURE.md`](ARCHITECTURE.md) for the exact module map, schemas, data-transfer pipelines, and UI invariants.
2. Read [`PHILOSOPHY.md`](PHILOSOPHY.md) so UI changes preserve calm progressive disclosure and student usability.
3. Run the test suite once to confirm a clean baseline:
   ```bash
   python3 -m unittest discover -s tests -v
   ```

---

## 2. Feature & Bugfix Workflow

### Step 1 — Identify Every Affected Layer
StatLab has **three surfaces** that must stay aligned:
- **Core Python + Desktop GTK 3** (`statlab/*.py`)
- **Static Web Studio** (`web/index.html`, `web/styles.css`, `web/js/*.js`)
- **Headless CLI** (`statlab/cli.py`) — whenever a new data transform, test, export, or utility applies headlessly

Use the **Symbol Quick-Lookup Index** in `ARCHITECTURE.md` §6 to find the exact Python and JS counterparts before starting.

### Step 2 — Respect Non-Negotiable Engineering Invariants
Check these before writing or reviewing any PR/patch:

1. **Desktop ↔ Web Parity:**
   - Any new `PlotConfig` field must be added in BOTH `statlab/plot_engine.py` (`PlotConfig` + `reset_style` if styling) AND `web/js/plot.js` (`defaultPlotConfig` + `resetPlotStyle`), AND mapped in `web/js/app.js` `loadUploadedFile()` (`snake_case` ↔ `camelCase`) so `.statlab` project files stay cross-compatible.
   - Any statistical logic, group-extraction rule, linearization rule, or axis-padding rule changed in Python must be mirrored identically in `web/js/`.
2. **GTK 3 Startup & Re-entrancy Safety (`statlab/gui.py`):**
   - Never trigger `_read_cfg_from_inspector()`, `_redraw_plot()`, or `_run_selected_test()` before `self._ui_ready = True`.
   - Always pass `active_id=...` to `_make_combo()` rather than calling `set_active_id()` after `.connect("changed", ...)`.
   - Wrap all programmatic widget updates in `self._syncing = True ... finally: self._syncing = False`.
   - Always pass `preserve_size=True` to `render_plot()` when drawing onto an interactive GTK canvas (`self.figure` / `self._fin_figure`).
3. **Typing Smoothness & Lazy Redraws:**
   - Use `_schedule_redraw()` (debounced) for text-entry `changed` signals; never call synchronous `_redraw_plot()` per keystroke.
   - Invalidate formula caches (`self._resolved_cache = None` / `state.resolvedDs = null`) on every dataset mutation.
   - Keep hidden-tab deferral intact (`_dirty_views` / `state.dirtyViews`).
4. **Non-Destructive Raw Data:**
   - Keep raw cells (including formulas) in `dataset.rows`; run stats/plots against `resolved_dataset()`.
   - Live linearization must modify `PlotConfig`, not overwrite `Dataset`, unless the user explicitly chooses "Apply to Sheet".
5. **Axis Breathing Room:**
   - Never pin data points, error bars, or jitter dots directly onto an axis spine (`x = 0` or `y = 0`).

---

## 3. Verification & Quality Gates (Run Before Every Commit)

Run all four checks locally before committing:

### 3.1 Python Compile + Full Unit Test Suite (28+ tests)
```bash
python3 -m compileall -q statlab tests
python3 -m unittest discover -s tests -v
```
Every bug fix or new behavior must include a focused regression test in `tests/test_statlab.py` covering both the happy path and the edge case (e.g., `x = 0` treatment group, replicate-trial ANOVA, project `.statlab` roundtrip, CLI invocation).

### 3.2 GTK CSS & Web DOM / ES-Module Integrity Check
Because StatLab Web uses native ES modules with no build step and GTK loads inline CSS, run this automated static check whenever editing `statlab/gui.py`, `web/index.html`, or `web/js/*.js`:

```bash
python3 -c '
import re, pathlib, gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk
from statlab.gui import STUDIO_CSS

p = Gtk.CssProvider()
p.load_from_data(STUDIO_CSS if isinstance(STUDIO_CSS, bytes) else STUDIO_CSS.encode("utf-8"))
print("GTK CSS: OK")

html = pathlib.Path("web/index.html").read_text()
app_js = pathlib.Path("web/js/app.js").read_text()
all_ids = set(re.findall(r"id=\"([^\"]+)\"", html)) | set(re.findall(r"id=\"([^\"]+)\"", app_js))
refs = {a or b for a, b in re.findall(r"\$\(\x27([^#\x27]+)\x27\)|\$\(\"([^#\"]+)\"\)", app_js)}
missing = sorted(refs - all_ids)
assert not missing, f"Missing DOM IDs: {missing}"

js_dir = pathlib.Path("web/js")
exports = {}
for f in js_dir.glob("*.js"):
    src = f.read_text()
    ex = set(re.findall(r"export\s+(?:async\s+)?(?:function|const|let|var|class)\s+(\w+)", src))
    for grp in re.findall(r"export\s*\{([^}]+)\}", src):
        for item in grp.split(","):
            if item.strip():
                ex.add(item.strip().split(" as ")[-1].strip())
    exports[f.name] = ex

for f in js_dir.glob("*.js"):
    for names, mod in re.findall(r"import\s*\{([^}]+)\}\s*from\s*[\x27\"]\./([^\x27\"]+)[\x27\"]", f.read_text()):
        for item in names.split(","):
            sym = item.strip().split(" as ")[0].strip()
            if sym:
                assert sym in exports.get(mod, set()), f"{f.name} missing {sym} from {mod}"
print("Web DOM IDs & ES module imports/exports: OK")
'
```

### 3.3 Manual Visual / Interactive Smoke Test
- **Desktop GTK 3:** `./statlab-app` (verify Graph, Data & Results, and Finalize tabs; Paste Wizard; Graph Elements menu; Cite StatLab dialog; Export).
- **Web Studio:**
  ```bash
  python3 -m http.server 8765 --bind 127.0.0.1 --directory web
  ```
  Open `http://127.0.0.1:8765/` and verify identical behavior + browser console has 0 errors.

---

## 4. Desktop Installation & Release Process

### Local Linux Panel Integration
Run after changing `statlab-app`, `assets/statlab.svg`, or `statlab/cli.py::_install_desktop()`:
```bash
./statlab-app install
desktop-file-validate ~/.local/share/applications/io.github.statlab.StatLab.desktop
```
This installs:
- `~/.local/bin/statlab` → symlink to `./statlab-app`
- `~/.local/share/icons/hicolor/scalable/apps/io.github.statlab.StatLab.svg`
- `~/.local/share/applications/io.github.statlab.StatLab.desktop` (`StartupWMClass=io.github.statlab.StatLab`)

### Versioning & Git Hygiene
- Bump version consistently in three places:
  1. `statlab/__init__.py` (`__version__`)
  2. `pyproject.toml` (`version`)
  3. `web/js/citations.js` (`STATLAB_META.version`)
- Update `CHANGELOG.md` under `[Unreleased]` or the new version heading for every user-visible feature, fix, or performance change.
- Update `ARCHITECTURE.md` whenever adding a module, changing a `.statlab` schema field, or altering a core data pipeline.
- Keep commits focused, atomic, and clean (`git status` must exclude `__pycache__/`, `*.pyc`, `.pytest_cache/`, and temporary exports via `.gitignore`).
- Default branch: `main` (`https://github.com/torstens-doge-empire/StatLab`).
