"""Interactive 2-step Paste Data Wizard for StatLab GTK 3.

Lets high-school & IB students paste raw spreadsheet data, flip rows ↔ columns
(transpose) if their trials are horizontal, and label which rows or columns are
the Independent Variable (X) settings vs Trials / Dependent Variable / Errors.
"""

from __future__ import annotations

from typing import Any

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gtk  # noqa: E402

from .data_model import (
    Dataset,
    build_dataset_from_paste_wizard,
    detect_paste_orientation,
    extract_paste_items,
    infer_paste_roles,
    parse_raw_grid,
)

WIZARD_ROLE_CHOICES: list[tuple[str, str]] = [
    ("x", "Independent Variable (X)"),
    ("trial", "Trial / Repeat"),
    ("y", "Dependent Variable (Y)"),
    ("group", "Group / Category"),
    ("series", "Extra Line / Series"),
    ("x_err", "X Error (±Δx)"),
    ("y_err", "Y Error (±Δy)"),
    ("ignore", "Ignore"),
]

_ROLE_CSS_MAP: dict[str, str] = {
    "x": "excel-role-x",
    "y": "excel-role-y",
    "trial": "excel-role-trial",
    "group": "excel-role-group",
    "series": "excel-role-series",
    "x_err": "excel-role-err",
    "y_err": "excel-role-err",
    "ignore": "excel-role-ignore",
}


class PasteWizardDialog(Gtk.Dialog):
    """2-step visual wizard for pasting data, choosing row/column orientation, and labeling IV vs Trials."""

    def __init__(self, parent: Gtk.Window) -> None:
        super().__init__(
            title="Paste Data Wizard",
            transient_for=parent,
            modal=True,
            destroy_with_parent=True,
        )
        self.set_default_size(720, 560)
        self.result_dataset: Dataset | None = None
        self.result_hints: dict[str, Any] = {}

        self._step: int = 1
        self._grid: list[list[str]] = []
        self._orientation: str = "columns"  # "columns" or "rows"
        self._has_headers: bool = True
        self._auto_reason: str = ""
        self._item_names: list[str] = []
        self._item_values: list[list[str]] = []
        self._item_roles: list[str] = []
        self._syncing = False

        root = self.get_content_area()
        root.set_spacing(0)

        # Header
        hdr = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        hdr.set_margin_top(14)
        hdr.set_margin_bottom(10)
        hdr.set_margin_start(18)
        hdr.set_margin_end(18)
        self._badge_lbl = Gtk.Label(label="STEP 1 OF 2", xalign=0)
        self._badge_lbl.get_style_context().add_class("statlab-step-badge")
        self._heading_lbl = Gtk.Label(label="Paste your table from Google Sheets, Excel, or CSV", xalign=0)
        self._heading_lbl.get_style_context().add_class("statlab-wizard-heading")
        hdr.pack_start(self._badge_lbl, False, False, 0)
        hdr.pack_start(self._heading_lbl, False, False, 0)
        root.pack_start(hdr, False, False, 0)
        root.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 0)

        # Stack for Step 1 & Step 2
        self._stack = Gtk.Stack()
        self._stack.set_transition_type(Gtk.StackTransitionType.SLIDE_LEFT_RIGHT)
        self._stack.set_transition_duration(160)
        self._stack.add_named(self._build_step1(), "step1")
        self._stack.add_named(self._build_step2(), "step2")
        root.pack_start(self._stack, True, True, 0)

        # Footer
        root.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 0)
        foot = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        foot.set_margin_top(10)
        foot.set_margin_bottom(12)
        foot.set_margin_start(16)
        foot.set_margin_end(16)

        cancel_btn = Gtk.Button(label="Cancel")
        cancel_btn.connect("clicked", lambda *_: self.response(Gtk.ResponseType.CANCEL))
        foot.pack_start(cancel_btn, False, False, 0)

        self._import_btn = Gtk.Button(label="Import & Graph")
        self._import_btn.get_style_context().add_class("suggested-action")
        self._import_btn.set_no_show_all(True)
        self._import_btn.connect("clicked", lambda *_: self._finish_import())
        foot.pack_end(self._import_btn, False, False, 0)

        self._next_btn = Gtk.Button(label="Next: Label Rows & Columns ›")
        self._next_btn.get_style_context().add_class("suggested-action")
        self._next_btn.set_no_show_all(True)
        self._next_btn.connect("clicked", lambda *_: self._go_step2())
        foot.pack_end(self._next_btn, False, False, 0)

        self._back_btn = Gtk.Button(label="‹ Back")
        self._back_btn.set_no_show_all(True)
        self._back_btn.connect("clicked", lambda *_: self._go_step1())
        foot.pack_end(self._back_btn, False, False, 0)

        root.pack_end(foot, False, False, 0)
        self.show_all()
        self._update_nav()
        self._on_text_changed()

    def _build_step1(self) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_margin_top(14)
        box.set_margin_bottom(14)
        box.set_margin_start(18)
        box.set_margin_end(18)

        hint = Gtk.Label(
            label="Copy cells from Google Sheets, Excel, or LibreOffice and paste below. In the next step you'll choose which rows or columns are your Independent Variable (X) vs Trials.",
            xalign=0,
        )
        hint.set_line_wrap(True)
        hint.get_style_context().add_class("statlab-muted")
        box.pack_start(hint, False, False, 0)

        sw = Gtk.ScrolledWindow()
        sw.set_shadow_type(Gtk.ShadowType.IN)
        self._tv = Gtk.TextView()
        self._tv.set_monospace(True)
        clip = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).wait_for_text()
        if clip and len(clip) < 200_000:
            self._tv.get_buffer().set_text(clip)
        self._tv.get_buffer().connect("changed", lambda *_: self._on_text_changed())
        sw.add(self._tv)
        box.pack_start(sw, True, True, 0)

        self._step1_status = Gtk.Label(label="", xalign=0)
        self._step1_status.get_style_context().add_class("statlab-muted")
        box.pack_start(self._step1_status, False, False, 0)
        return box

    def _build_step2(self) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=9)
        box.set_margin_top(12)
        box.set_margin_bottom(12)
        box.set_margin_start(18)
        box.set_margin_end(18)

        # Orientation row (Columns vs Rows / Transpose)
        ori_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        ori_lbl = Gtk.Label(label="Data layout:", xalign=0)
        ori_lbl.get_style_context().add_class("statlab-section")
        ori_row.pack_start(ori_lbl, False, False, 0)

        self._rb_cols = Gtk.RadioButton.new_with_label(None, "Items are in Columns")
        self._rb_rows = Gtk.RadioButton.new_with_label_from_widget(
            self._rb_cols, "Items are in Rows (Transpose ⇄)"
        )
        self._rb_cols.connect("toggled", self._on_orientation_toggled)
        self._rb_rows.connect("toggled", self._on_orientation_toggled)
        ori_row.pack_start(self._rb_cols, False, False, 0)
        ori_row.pack_start(self._rb_rows, False, False, 0)
        box.pack_start(ori_row, False, False, 0)

        # Quick presets + header checkbox
        quick_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        q_lbl = Gtk.Label(label="Quick fill:", xalign=0)
        q_lbl.get_style_context().add_class("statlab-muted")
        quick_row.pack_start(q_lbl, False, False, 0)
        for lbl, mode in (
            ("IV + Trials", "trials"),
            ("X vs Y", "xy"),
            ("Compare Groups", "groups"),
        ):
            b = Gtk.Button(label=lbl)
            b.connect("clicked", lambda _w, m=mode: self._apply_quick_roles(m))
            quick_row.pack_start(b, False, False, 0)

        self._hdr_chk = Gtk.CheckButton(label="First row/col has names")
        self._hdr_chk.set_active(True)
        self._hdr_chk.connect("toggled", self._on_headers_toggled)
        quick_row.pack_end(self._hdr_chk, False, False, 0)
        box.pack_start(quick_row, False, False, 0)

        # Auto-detection notice banner
        self._detect_banner = Gtk.Label(label="", xalign=0)
        self._detect_banner.set_line_wrap(True)
        self._detect_banner.get_style_context().add_class("statlab-banner-ok")
        self._detect_banner.set_no_show_all(True)
        box.pack_start(self._detect_banner, False, False, 0)

        # Scrollable live preview table with role dropdowns
        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        sw.get_style_context().add_class("excel-scroll")
        self._preview_grid = Gtk.Grid()
        self._preview_grid.set_column_spacing(0)
        self._preview_grid.set_row_spacing(0)
        sw.add(self._preview_grid)
        box.pack_start(sw, True, True, 0)

        # Trial error-bar selector (visible only when 2+ Trial items exist)
        self._trial_opts_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self._trial_opts_row.set_no_show_all(True)
        t_lbl = Gtk.Label(label="When averaging trials, show error bars as:", xalign=0)
        t_lbl.get_style_context().add_class("statlab-muted")
        self._trial_err_combo = Gtk.ComboBoxText()
        for eid, elbl in (
            ("sd", "Standard Deviation (SD)"),
            ("half_range", "IB Half-Range ((max − min) / 2)"),
            ("sem", "Standard Error (SEM)"),
            ("ci95", "95% Confidence Interval"),
        ):
            self._trial_err_combo.append(eid, elbl)
        self._trial_err_combo.set_active_id("sd")
        self._trial_opts_row.pack_start(t_lbl, False, False, 0)
        self._trial_opts_row.pack_start(self._trial_err_combo, False, False, 0)
        box.pack_start(self._trial_opts_row, False, False, 0)

        return box

    def _raw_text(self) -> str:
        buf = self._tv.get_buffer()
        return buf.get_text(buf.get_start_iter(), buf.get_end_iter(), True)

    def _on_text_changed(self) -> None:
        raw = self._raw_text()
        grid = parse_raw_grid(raw)
        if not grid:
            self._step1_status.set_label("Paste or type some numbers above to continue.")
            self._next_btn.set_sensitive(False)
            return
        ori, reason = detect_paste_orientation(grid)
        msg = f"Detected {len(grid)} rows × {len(grid[0])} columns."
        if reason:
            msg += f"  {reason}"
        self._step1_status.set_label(msg)
        self._next_btn.set_sensitive(True)

    def _go_step1(self) -> None:
        self._step = 1
        self._stack.set_visible_child_name("step1")
        self._update_nav()

    def _go_step2(self) -> None:
        self._grid = parse_raw_grid(self._raw_text())
        if not self._grid:
            return
        ori, reason = detect_paste_orientation(self._grid)
        self._orientation = ori
        self._auto_reason = reason
        self._syncing = True
        self._rb_rows.set_active(ori == "rows")
        self._rb_cols.set_active(ori != "rows")
        self._syncing = False
        self._reload_items(auto_headers=True)
        self._step = 2
        self._stack.set_visible_child_name("step2")
        self._update_nav()

    def _reload_items(self, *, auto_headers: bool = False) -> None:
        names, vals, used_hdr = extract_paste_items(
            self._grid,
            orientation=self._orientation,
            has_headers=None if auto_headers else self._has_headers,
        )
        self._has_headers = used_hdr
        self._item_names = names
        self._item_values = vals
        self._item_roles = infer_paste_roles(names, vals)
        self._syncing = True
        self._hdr_chk.set_active(used_hdr)
        self._hdr_chk.set_label(
            "Left column has row names" if self._orientation == "rows" else "Top row has column names"
        )
        self._syncing = False
        self._rebuild_preview()

    def _on_orientation_toggled(self, _btn: Gtk.RadioButton) -> None:
        if self._syncing:
            return
        new_ori = "rows" if self._rb_rows.get_active() else "columns"
        if new_ori == self._orientation:
            return
        self._orientation = new_ori
        self._reload_items(auto_headers=True)

    def _on_headers_toggled(self, chk: Gtk.CheckButton) -> None:
        if self._syncing:
            return
        self._has_headers = chk.get_active()
        self._reload_items(auto_headers=False)

    def _apply_quick_roles(self, mode: str) -> None:
        n = len(self._item_names)
        if n == 0:
            return
        if mode == "trials":
            self._item_roles = ["x"] + ["trial"] * max(0, n - 1)
        elif mode == "xy":
            self._item_roles = ["x"] + (["y"] if n >= 2 else []) + ["ignore"] * max(0, n - 2)
        elif mode == "groups":
            self._item_roles = ["group"] * n
        self._rebuild_preview()

    def _apply_role_css(self, combo: Gtk.ComboBoxText, role: str) -> None:
        ctx = combo.get_style_context()
        for cls in set(_ROLE_CSS_MAP.values()):
            ctx.remove_class(cls)
        if role in _ROLE_CSS_MAP:
            ctx.add_class(_ROLE_CSS_MAP[role])

    def _rebuild_preview(self) -> None:
        for ch in list(self._preview_grid.get_children()):
            self._preview_grid.remove(ch)

        if self._orientation == "rows":
            self._detect_banner.set_label(
                "Row Mode: Label each row below. When you click Import & Graph, StatLab will transpose rows into columns automatically."
            )
            self._detect_banner.show()
        elif self._auto_reason:
            self._detect_banner.set_label(self._auto_reason)
            self._detect_banner.show()
        else:
            self._detect_banner.hide()

        max_preview = 6

        if self._orientation == "columns":
            # Row 0: Role dropdowns, Row 1: Editable names, Rows 2+: Sample values
            for ci, (nm, role) in enumerate(zip(self._item_names, self._item_roles)):
                rc = Gtk.ComboBoxText()
                for rid, rlbl in WIZARD_ROLE_CHOICES:
                    rc.append(rid, rlbl)
                rc.set_active_id(role)
                rc.get_style_context().add_class("excel-role-combo")
                self._apply_role_css(rc, role)
                rc.connect("changed", self._on_item_role_changed, ci)
                self._preview_grid.attach(rc, ci, 0, 1, 1)

                ne = Gtk.Entry(text=nm)
                ne.set_width_chars(14)
                ne.get_style_context().add_class("excel-header-cell")
                ne.connect("changed", self._on_item_name_changed, ci)
                self._preview_grid.attach(ne, ci, 1, 1, 1)

                vals = self._item_values[ci]
                for ri in range(min(max_preview, len(vals))):
                    lbl = Gtk.Label(label=vals[ri], xalign=0)
                    lbl.set_margin_start(6)
                    lbl.set_margin_end(6)
                    lbl.set_margin_top(3)
                    lbl.set_margin_bottom(3)
                    lbl.get_style_context().add_class("excel-cell")
                    self._preview_grid.attach(lbl, ci, ri + 2, 1, 1)
        else:
            # Row Mode: Col 0 = Role dropdown, Col 1 = Editable Row Name, Cols 2+ = Sample values across the row
            for ci, hdr_txt in enumerate(("Role", "Row Name", "Values across row →")):
                hl = Gtk.Label(label=hdr_txt, xalign=0)
                hl.set_margin_start(6)
                hl.set_margin_end(6)
                hl.set_margin_top(4)
                hl.set_margin_bottom(4)
                hl.get_style_context().add_class("excel-col-letter")
                span = max_preview if ci == 2 else 1
                self._preview_grid.attach(hl, ci, 0, span, 1)

            for ri, (nm, role) in enumerate(zip(self._item_names, self._item_roles)):
                rc = Gtk.ComboBoxText()
                for rid, rlbl in WIZARD_ROLE_CHOICES:
                    rc.append(rid, rlbl)
                rc.set_active_id(role)
                rc.get_style_context().add_class("excel-role-combo")
                self._apply_role_css(rc, role)
                rc.connect("changed", self._on_item_role_changed, ri)
                self._preview_grid.attach(rc, 0, ri + 1, 1, 1)

                ne = Gtk.Entry(text=nm)
                ne.set_width_chars(16)
                ne.get_style_context().add_class("excel-header-cell")
                ne.connect("changed", self._on_item_name_changed, ri)
                self._preview_grid.attach(ne, 1, ri + 1, 1, 1)

                vals = self._item_values[ri]
                for vi in range(min(max_preview, len(vals))):
                    lbl = Gtk.Label(label=vals[vi], xalign=0)
                    lbl.set_margin_start(6)
                    lbl.set_margin_end(6)
                    lbl.set_margin_top(3)
                    lbl.set_margin_bottom(3)
                    lbl.get_style_context().add_class("excel-cell")
                    self._preview_grid.attach(lbl, vi + 2, ri + 1, 1, 1)

        self._preview_grid.show_all()
        self._update_trial_opts_visibility()

    def _on_item_role_changed(self, combo: Gtk.ComboBoxText, idx: int) -> None:
        role = combo.get_active_id() or "ignore"
        if 0 <= idx < len(self._item_roles):
            self._item_roles[idx] = role
            self._apply_role_css(combo, role)
        self._update_trial_opts_visibility()

    def _on_item_name_changed(self, entry: Gtk.Entry, idx: int) -> None:
        if 0 <= idx < len(self._item_names):
            self._item_names[idx] = entry.get_text()

    def _update_trial_opts_visibility(self) -> None:
        n_trials = sum(1 for r in self._item_roles if r == "trial")
        if n_trials >= 2:
            self._trial_opts_row.show_all()
        else:
            self._trial_opts_row.hide()

    def _update_nav(self) -> None:
        if self._step == 1:
            self._badge_lbl.set_label("STEP 1 OF 2")
            self._heading_lbl.set_label("Paste your table from Google Sheets, Excel, or CSV")
            self._back_btn.hide()
            self._import_btn.hide()
            self._next_btn.show()
        else:
            self._badge_lbl.set_label("STEP 2 OF 2")
            self._heading_lbl.set_label("Label your Independent Variable (X) vs Trials")
            self._back_btn.show()
            self._next_btn.hide()
            self._import_btn.show()

    def _finish_import(self) -> None:
        ds, hints = build_dataset_from_paste_wizard(
            self._grid,
            orientation=self._orientation,
            roles=self._item_roles,
            names=self._item_names,
            has_headers=self._has_headers,
            dataset_name="Pasted Data",
        )
        if sum(1 for r in self._item_roles if r == "trial") >= 2:
            hints["y_err_source"] = self._trial_err_combo.get_active_id() or "sd"
        self.result_dataset = ds
        self.result_hints = hints
        self.response(Gtk.ResponseType.OK)
