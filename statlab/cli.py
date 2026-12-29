"""Command-line interface for StatLab (headless stats, multi-format plotting, and GUI launcher)."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Sequence

from . import __app_id__, __app_name__, __version__
from .citations import format_all_citations, generate_citations
from .data_model import Dataset, load_data_file, parse_raw_text
from .linearize import (
    AXIS_TRANSFORMS,
    LINEARIZATION_PRESETS,
    detect_best_linearization,
    linearize_dataset,
    resolve_preset_transforms,
)
from .plot_engine import PlotConfig, export_batch, export_figure, render_plot
from .runner import TEST_CATALOG, execute_test

_TRANSFORM_CHOICES = tuple(t[0] for t in AXIS_TRANSFORMS)
_PRESET_CHOICES = ("auto",) + tuple(p[0] for p in LINEARIZATION_PRESETS)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="statlab",
        description=f"{__app_name__} — Visual-first statistics & publication graphing studio for Linux",
    )
    parser.add_argument("--version", action="version", version=f"{__app_name__} {__version__}")

    sub = parser.add_subparsers(dest="command")

    # gui / open
    p_open = sub.add_parser("open", help="Launch the GTK 3 Studio (optionally loading a file)")
    p_open.add_argument("file", nargs="?", help="Path to .csv, .tsv, .xlsx, .json, or .statlab")

    # list tests
    sub.add_parser("tests", help="List all available statistical tests")

    # run test (+ optional plot export)
    p_run = sub.add_parser("run", help="Run a statistical test and optionally export a publication figure")
    p_run.add_argument("test_id", help="Test ID (e.g. tukey_hsd, pearson, ib_gradient, anova_twoway, pca)")
    p_run.add_argument("file", help="Input data file (.csv, .tsv, .xlsx, .json) or '-' for stdin")
    p_run.add_argument("-x", "--x-col", default=None, help="X column name")
    p_run.add_argument("-y", "--y-col", default=None, help="Y column name")
    p_run.add_argument("-g", "--group-col", default=None, help="Group / Factor A column name")
    p_run.add_argument("--factor-b", default=None, help="Factor B column name (Two-Way ANOVA / Chi-Square)")
    p_run.add_argument("--x-err-col", default=None, help="X error-bar column name")
    p_run.add_argument("--y-err-col", default=None, help="Y error-bar column name")
    p_run.add_argument("--alpha", type=float, default=0.05, help="Significance level α (default: 0.05)")
    p_run.add_argument("--fit", default="linear", help="Curve fit type: linear, poly2, poly3, exponential, power, logarithmic")
    p_run.add_argument("--linearize", choices=_PRESET_CHOICES, default=None, help="Linearization preset (auto, power_loglog, exponential, logarithmic, quadratic_x, sqrt_y2, inverse, inverse_sq, arrhenius, reciprocal_y)")
    p_run.add_argument("--x-transform", choices=_TRANSFORM_CHOICES, default="none", help="X-axis linearization transform")
    p_run.add_argument("--y-transform", choices=_TRANSFORM_CHOICES, default="none", help="Y-axis linearization transform")
    p_run.add_argument("--x-power", type=float, default=2.0, help="Exponent p for --x-transform power (default: 2.0)")
    p_run.add_argument("--y-power", type=float, default=2.0, help="Exponent p for --y-transform power (default: 2.0)")
    p_run.add_argument("--unc-prop", choices=("calculus", "half_range"), default="calculus", help="Uncertainty propagation method for linearization")
    p_run.add_argument("--transpose", action="store_true", help="Transpose rows and columns before analysis")
    p_run.add_argument("--flag-outliers", action=argparse.BooleanOptionalAction, default=True, help="Highlight IQR-flagged outliers on plots (use --no-flag-outliers to disable)")
    p_run.add_argument("--exclude-outliers", action="store_true", help="Exclude IQR-flagged outliers")
    p_run.add_argument("--format", choices=("markdown", "csv", "latex", "json"), default="markdown", help="Table output format")
    p_run.add_argument("--plot", default=None, help="Export figure to path (e.g. fig.png, fig.svg, fig.pdf)")
    p_run.add_argument("--batch-plot", default=None, help="Export PNG + SVG + PDF using this base path")
    p_run.add_argument("--chart", default=None, help="Override chart type (scatter, box, violin, bar, line, histogram, qq, tukey_ci, heatmap, pca_biplot)")
    p_run.add_argument("--title", default="", help="Custom graph title")
    p_run.add_argument("--x-label", default="", help="Custom X axis label")
    p_run.add_argument("--x-unit", default="", help="X axis unit")
    p_run.add_argument("--x-unc", default="", help="X axis ± uncertainty (e.g. 0.05 or 2%)")
    p_run.add_argument("--y-label", default="", help="Custom Y axis label")
    p_run.add_argument("--y-unit", default="", help="Y axis unit")
    p_run.add_argument("--y-unc", default="", help="Y axis ± uncertainty")
    p_run.add_argument("--notation", choices=("parens", "ib"), default="parens", help="Axis label notation")
    p_run.add_argument("--ib-gradients", action="store_true", help="Draw IB max/min worst-fit gradient lines")
    p_run.add_argument("--sig-overlay", choices=("none", "brackets_stars", "brackets_p", "cld"), default="brackets_stars")
    p_run.add_argument("--theme", default="publication_white", help="Plot theme (publication_white, clean_light, modern_dark, minimal_gray)")
    p_run.add_argument("--dpi", type=int, default=300, help="Export DPI (150/300/600)")
    p_run.add_argument("--transparent", action="store_true", help="Transparent background for export")

    # linearize data subcommand
    p_lin = sub.add_parser("linearize", help="Linearize XY data with propagated uncertainties (CSV export, model comparison, and plotting)")
    p_lin.add_argument("file", help="Input data file (.csv, .tsv, .xlsx, .json) or '-' for stdin")
    p_lin.add_argument("-x", "--x-col", default=None, help="X column name")
    p_lin.add_argument("-y", "--y-col", default=None, help="Y column name")
    p_lin.add_argument("--x-err-col", default=None, help="X error-bar column name")
    p_lin.add_argument("--y-err-col", default=None, help="Y error-bar column name")
    p_lin.add_argument("--preset", choices=_PRESET_CHOICES, default="auto", help="Linearization preset (default: auto)")
    p_lin.add_argument("--x-transform", choices=_TRANSFORM_CHOICES, default="none", help="Explicit X-axis transform override")
    p_lin.add_argument("--y-transform", choices=_TRANSFORM_CHOICES, default="none", help="Explicit Y-axis transform override")
    p_lin.add_argument("--x-power", type=float, default=2.0, help="Exponent p when --x-transform power")
    p_lin.add_argument("--y-power", type=float, default=2.0, help="Exponent p when --y-transform power")
    p_lin.add_argument("--unc-prop", choices=("calculus", "half_range"), default="calculus", help="Uncertainty propagation method")
    p_lin.add_argument("--transpose", action="store_true", help="Transpose rows and columns before linearizing")
    p_lin.add_argument("--append", action="store_true", help="Append linearized columns alongside original columns")
    p_lin.add_argument("-o", "--output", default=None, help="Write linearized dataset as CSV to this path")
    p_lin.add_argument("--compare", action="store_true", help="Print candidate linearization fit comparison instead of raw CSV")
    p_lin.add_argument("--format", choices=("markdown", "csv", "latex", "json"), default="markdown", help="Report format when --compare is set")
    p_lin.add_argument("--plot", default=None, help="Export linearized plot to path (e.g. fig.png, fig.svg, fig.pdf)")
    p_lin.add_argument("--batch-plot", default=None, help="Export PNG + SVG + PDF using this base path")
    p_lin.add_argument("--title", default="", help="Custom graph title")
    p_lin.add_argument("--notation", choices=("parens", "ib"), default="parens", help="Axis label notation")
    p_lin.add_argument("--ib-gradients", action="store_true", help="Draw IB max/min worst-fit gradient lines on linearized plot")
    p_lin.add_argument("--theme", default="publication_white", help="Plot theme")
    p_lin.add_argument("--dpi", type=int, default=300, help="Export DPI")
    p_lin.add_argument("--transparent", action="store_true", help="Transparent background for export")

    # transpose table subcommand
    p_tr = sub.add_parser("transpose", help="Transpose a data table (flip rows and columns) and output CSV")
    p_tr.add_argument("file", help="Input data file (.csv, .tsv, .xlsx, .json) or '-' for stdin")
    p_tr.add_argument("-o", "--output", default=None, help="Write transposed CSV to this path (default: stdout)")

    # cite subcommand
    p_cite = sub.add_parser("cite", help="Generate ready-to-paste academic citations for StatLab")
    p_cite.add_argument("--format", choices=("apa", "mla", "chicago", "ieee", "bibtex", "all"), default="all", help="Citation style")
    p_cite.add_argument("--no-access-date", action="store_true", help="Omit today's access date from generated citations")

    # install / uninstall desktop integration
    sub.add_parser("install", help="Install pinnable desktop shortcut, icon, and ~/.local/bin/statlab launcher")
    sub.add_parser("uninstall", help="Remove desktop shortcut, icon, and ~/.local/bin/statlab launcher")

    return parser


def _load_cli_dataset(file_arg: str) -> Dataset:
    if file_arg == "-":
        return parse_raw_text(sys.stdin.read(), name="stdin")
    return load_data_file(Path(file_arg))


def _install_desktop() -> int:
    import shutil
    import subprocess

    root = Path(__file__).resolve().parent.parent
    launcher = root / "statlab-app"
    launcher.chmod(launcher.stat().st_mode | 0o111)

    local_bin = Path.home() / ".local/bin"
    local_bin.mkdir(parents=True, exist_ok=True)
    link = local_bin / "statlab"
    if link.is_symlink() or link.exists():
        link.unlink()
    link.symlink_to(launcher)
    print(f"Linked CLI launcher: {link}")

    xdg_data = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share"))

    # Install scalable icon matching GTK application_id so panels/docks render it cleanly when pinned
    icon_dir = xdg_data / "icons/hicolor/scalable/apps"
    icon_dir.mkdir(parents=True, exist_ok=True)
    icon_dst = icon_dir / f"{__app_id__}.svg"
    shutil.copy2(root / "assets/statlab.svg", icon_dst)
    print(f"Installed app icon: {icon_dst}")

    app_dir = xdg_data / "applications"
    app_dir.mkdir(parents=True, exist_ok=True)
    # Remove any legacy non-app-id shortcut to avoid duplicate panel icons
    legacy = app_dir / "statlab.desktop"
    if legacy.is_symlink() or legacy.exists():
        legacy.unlink()

    desktop = app_dir / f"{__app_id__}.desktop"
    desktop.write_text(
        "[Desktop Entry]\n"
        "Version=1.0\n"
        "Type=Application\n"
        f"Name={__app_name__}\n"
        "GenericName=Visual Statistics & Graphing Studio\n"
        "Comment=Generate publication graphs with uncertainties and run statistical tests\n"
        f"Exec={link} %F\n"
        f"Icon={__app_id__}\n"
        "Terminal=false\n"
        "Categories=Education;Science;Math;GTK;\n"
        "Keywords=statistics;graph;plot;anova;tukey;pearson;uncertainty;ib;science;\n"
        f"StartupWMClass={__app_id__}\n"
        "StartupNotify=true\n",
        encoding="utf-8",
    )
    desktop.chmod(0o755)
    print(f"Installed pinnable application shortcut: {desktop}")

    for cmd in (
        ["update-desktop-database", str(app_dir)],
        ["gtk-update-icon-cache", "-f", "-t", str(xdg_data / "icons/hicolor")],
    ):
        try:
            subprocess.run(cmd, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except FileNotFoundError:
            pass
    return 0


def _uninstall_desktop() -> int:
    xdg_data = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share"))
    removed = False
    for p in (
        Path.home() / ".local/bin/statlab",
        xdg_data / "applications/statlab.desktop",
        xdg_data / f"applications/{__app_id__}.desktop",
        xdg_data / f"icons/hicolor/scalable/apps/{__app_id__}.svg",
    ):
        if p.is_symlink() or p.exists():
            p.unlink()
            print(f"Removed: {p}")
            removed = True
    if not removed:
        print("Nothing to remove.")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command is None or args.command == "open":
        target = Path(args.file) if getattr(args, "file", None) else None
        from .gui import run_gui

        return run_gui(initial_file=target)

    if args.command == "tests":
        for spec in TEST_CATALOG:
            print(f"{spec.test_id:22s} [{spec.category}] {spec.name} — {spec.description}")
        return 0

    if args.command == "cite":
        inc = not args.no_access_date
        if args.format == "all":
            print(format_all_citations(include_access_date=inc))
        else:
            for entry in generate_citations(include_access_date=inc):
                if entry.style_id == args.format:
                    print(entry.reference)
                    break
        return 0

    if args.command == "install":
        return _install_desktop()

    if args.command == "uninstall":
        return _uninstall_desktop()

    if args.command == "transpose":
        ds = _load_cli_dataset(args.file).transpose()
        if args.output:
            out_p = Path(args.output)
            out_p.parent.mkdir(parents=True, exist_ok=True)
            out_p.write_text(ds.to_csv_string(), encoding="utf-8")
            print(f"Saved transposed CSV ({len(ds.rows)} rows × {len(ds.columns)} cols): {out_p}", file=sys.stderr)
        else:
            print(ds.to_csv_string(), end="")
        return 0

    if args.command == "linearize":
        import matplotlib

        matplotlib.use("Agg")

        ds = _load_cli_dataset(args.file)
        if args.transpose:
            ds = ds.transpose()
        num_cols = ds.numeric_columns()
        x_name = args.x_col if args.x_col in ds.col_names() else (num_cols[0] if len(num_cols) >= 1 else None)
        y_name = args.y_col if args.y_col in ds.col_names() else (num_cols[1] if len(num_cols) >= 2 else x_name)
        if not x_name or not y_name:
            print("Error: Could not find numeric X and Y columns to linearize.", file=sys.stderr)
            return 1

        explicit_axis = args.x_transform != "none" or args.y_transform != "none"
        if args.preset == "auto" and not explicit_axis:
            paired = ds.paired_numeric_columns([x_name, y_name])
            best = detect_best_linearization(paired[x_name], paired[y_name])
            tx, ty = (best.x_transform, best.y_transform) if best else ("none", "none")
        else:
            tx, ty = resolve_preset_transforms(
                None if args.preset == "auto" else args.preset,
                args.x_transform if args.x_transform != "none" else None,
                args.y_transform if args.y_transform != "none" else None,
            )

        lin_ds = linearize_dataset(
            ds,
            x_name,
            y_name,
            x_transform=tx,
            y_transform=ty,
            x_power=args.x_power,
            y_power=args.y_power,
            x_err_col=args.x_err_col,
            y_err_col=args.y_err_col,
            unc_method=args.unc_prop,
            append_columns=args.append,
        )

        if args.output:
            out_csv = Path(args.output)
            out_csv.parent.mkdir(parents=True, exist_ok=True)
            out_csv.write_text(lin_ds.to_csv_string(), encoding="utf-8")
            print(f"Saved linearized CSV ({tx} / {ty}): {out_csv}", file=sys.stderr)

        if args.compare:
            res = execute_test(
                ds,
                "linearize",
                x_col=x_name,
                y_col=y_name,
                x_err_col=args.x_err_col,
                y_err_col=args.y_err_col,
                linearize_preset=None,
                x_transform=tx,
                y_transform=ty,
                x_power=args.x_power,
                y_power=args.y_power,
                unc_prop=args.unc_prop,
            )
            if args.format == "json":
                print(
                    json.dumps(
                        {
                            "test_id": res.test_id,
                            "test_name": res.test_name,
                            "metrics": res.metrics,
                            "tables": [{"title": t.title, "headers": t.headers, "rows": t.rows} for t in res.tables],
                        },
                        indent=2,
                    )
                )
            elif args.format == "csv":
                print(res.to_csv())
            elif args.format == "latex":
                print(res.to_latex())
            else:
                print(res.to_markdown())
        elif not args.output:
            print(lin_ds.to_csv_string(), end="")

        if args.plot or args.batch_plot:
            cfg = PlotConfig(
                chart_type="scatter",
                title=args.title or f"{ds.name} (Linearized)",
                axis_notation=args.notation,
                x_err_source="column" if args.x_err_col else ("meta" if ds.get_meta(x_name).uncertainty.strip() else "none"),
                x_err_col=args.x_err_col or "",
                y_err_source="column" if args.y_err_col else ("meta" if ds.get_meta(y_name).uncertainty.strip() else "none"),
                y_err_col=args.y_err_col or "",
                fit_type="linear",
                show_ib_gradients=args.ib_gradients,
                linearize_x=tx,
                linearize_y=ty,
                linearize_x_power=args.x_power,
                linearize_y_power=args.y_power,
                unc_prop_method=args.unc_prop,
                theme=args.theme,
                export_dpi=args.dpi,
                export_transparent=args.transparent,
            )
            fig = render_plot(ds, cfg, x_col=x_name, y_col=y_name)
            if args.plot:
                out = export_figure(fig, Path(args.plot), dpi=args.dpi, transparent=args.transparent)
                print(f"\nSaved plot: {out}", file=sys.stderr)
            if args.batch_plot:
                outs = export_batch(fig, Path(args.batch_plot), ("png", "svg", "pdf"), dpi=args.dpi, transparent=args.transparent)
                print(f"\nBatch saved plots: {', '.join(str(p) for p in outs)}", file=sys.stderr)
        return 0

    if args.command == "run":
        import matplotlib

        matplotlib.use("Agg")

        ds = _load_cli_dataset(args.file)
        if args.transpose:
            ds = ds.transpose()
        res = execute_test(
            ds,
            args.test_id,
            x_col=args.x_col,
            y_col=args.y_col,
            group_col=args.group_col,
            factor_b_col=args.factor_b,
            x_err_col=args.x_err_col,
            y_err_col=args.y_err_col,
            alpha=args.alpha,
            fit_type=args.fit,
            exclude_outliers=args.exclude_outliers,
            linearize_preset=args.linearize,
            x_transform=args.x_transform,
            y_transform=args.y_transform,
            x_power=args.x_power,
            y_power=args.y_power,
            unc_prop=args.unc_prop,
        )

        if args.format == "json":
            print(
                json.dumps(
                    {
                        "test_id": res.test_id,
                        "test_name": res.test_name,
                        "metrics": res.metrics,
                        "tables": [{"title": t.title, "headers": t.headers, "rows": t.rows} for t in res.tables],
                        "cld_letters": res.cld_letters,
                    },
                    indent=2,
                )
            )
        elif args.format == "csv":
            print(res.to_csv())
        elif args.format == "latex":
            print(res.to_latex())
        else:
            print(res.to_markdown())

        if args.plot or args.batch_plot:
            if res.test_id == "linearize" and "x_transform" in res.plot_payload:
                lin_x = str(res.plot_payload["x_transform"])
                lin_y = str(res.plot_payload["y_transform"])
            else:
                lin_x, lin_y = resolve_preset_transforms(
                    None if args.linearize == "auto" else args.linearize,
                    args.x_transform if args.x_transform != "none" else None,
                    args.y_transform if args.y_transform != "none" else None,
                )
            cfg = PlotConfig(
                chart_type=args.chart or res.suggested_plot,
                title=args.title or ds.name,
                x_label=args.x_label,
                x_unit=args.x_unit,
                x_uncertainty=args.x_unc,
                y_label=args.y_label,
                y_unit=args.y_unit,
                y_uncertainty=args.y_unc,
                axis_notation=args.notation,
                x_err_source="column" if args.x_err_col else ("meta" if args.x_unc else "none"),
                x_err_col=args.x_err_col or "",
                y_err_source="column" if args.y_err_col else ("meta" if args.y_unc else "sd"),
                y_err_col=args.y_err_col or "",
                fit_type="linear" if res.test_id == "linearize" else (args.fit if res.test_id in ("pearson", "spearman", "kendall", "regression_fit", "ib_gradient") else "none"),
                show_ib_gradients=args.ib_gradients or res.test_id == "ib_gradient",
                linearize_x=lin_x,
                linearize_y=lin_y,
                linearize_x_power=args.x_power,
                linearize_y_power=args.y_power,
                unc_prop_method=args.unc_prop,
                highlight_outliers=args.flag_outliers,
                sig_overlay=args.sig_overlay,
                theme=args.theme,
                export_dpi=args.dpi,
                export_transparent=args.transparent,
            )
            fig = render_plot(
                ds,
                cfg,
                x_col=args.x_col,
                y_col=args.y_col,
                group_col=args.group_col,
                stat_result=res,
                exclude_outliers=args.exclude_outliers,
            )
            if args.plot:
                out = export_figure(fig, Path(args.plot), dpi=args.dpi, transparent=args.transparent)
                print(f"\nSaved plot: {out}", file=sys.stderr)
            if args.batch_plot:
                outs = export_batch(fig, Path(args.batch_plot), ("png", "svg", "pdf"), dpi=args.dpi, transparent=args.transparent)
                print(f"\nBatch saved plots: {', '.join(str(p) for p in outs)}", file=sys.stderr)

        return 0

    parser.print_help()
    return 0
