"""Data linearization transforms, uncertainty propagation, and candidate model selection."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from scipy import stats

from .data_model import ColumnMeta, Dataset, pretty_var_name, try_parse_float

# (id, display_label, math_symbol_template)
AXIS_TRANSFORMS: list[tuple[str, str, str]] = [
    ("none", "None (v)", "{v}"),
    ("square", "Square (v²)", "{v}²"),
    ("cube", "Cube (v³)", "{v}³"),
    ("sqrt", "Square Root (√v)", "√({v})"),
    ("inv", "Reciprocal (1/v)", "1 / {v}"),
    ("inv_sq", "Inverse Square (1/v²)", "1 / {v}²"),
    ("inv_sqrt", "Inverse Sqrt (1/√v)", "1 / √({v})"),
    ("ln", "Natural Log (ln v)", "ln({v})"),
    ("log10", "Log₁₀ (log₁₀ v)", "log₁₀({v})"),
    ("exp", "Exponential (e^v)", "exp({v})"),
    ("power", "Custom Power (v^p)", "{v}^p"),
]

VALID_TRANSFORMS: set[str] = {t[0] for t in AXIS_TRANSFORMS}

# (preset_id, display_label, x_transform, y_transform, model_equation)
LINEARIZATION_PRESETS: list[tuple[str, str, str, str, str]] = [
    ("none", "None (Raw Data)", "none", "none", "y = m·x + b"),
    ("power_loglog", "Power Law: ln(y) vs ln(x)", "ln", "ln", "y = a·x^b"),
    ("power_log10", "Power Law: log₁₀(y) vs log₁₀(x)", "log10", "log10", "y = a·x^b"),
    ("exponential", "Exponential: ln(y) vs x", "none", "ln", "y = a·e^(b·x)"),
    ("logarithmic", "Logarithmic: y vs ln(x)", "ln", "none", "y = a·ln(x) + b"),
    ("quadratic_x", "Quadratic: y vs x²", "square", "none", "y = m·x² + b"),
    ("sqrt_y2", "Square Root / Pendulum: y² vs x", "none", "square", "y² = m·x + b"),
    ("inverse", "Inverse (Boyle): y vs 1/x", "inv", "none", "y = m/x + b"),
    ("inverse_sq", "Inverse Square: y vs 1/x²", "inv_sq", "none", "y = m/x² + b"),
    ("arrhenius", "Arrhenius: ln(y) vs 1/x", "inv", "ln", "y = a·e^(b/x)"),
    ("reciprocal_y", "Lineweaver-Burk: 1/y vs 1/x", "inv", "inv", "1/y = m/x + b"),
]

PRESET_BY_ID: dict[str, tuple[str, str, str, str, str]] = {
    p[0]: p for p in LINEARIZATION_PRESETS
}

UNC_PROP_METHODS: list[tuple[str, str]] = [
    ("calculus", "First-Order Propagation (|f'(v)|·Δv)"),
    ("half_range", "IB Max/Min Half-Range (|f(v+Δv)−f(v−Δv)|/2)"),
]


def resolve_preset_transforms(
    preset: str | None = None,
    x_transform: str | None = None,
    y_transform: str | None = None,
) -> tuple[str, str]:
    """Resolve preset + optional explicit axis overrides into (x_transform, y_transform)."""
    tx = "none"
    ty = "none"
    if preset and preset in PRESET_BY_ID:
        _, _, tx, ty, _ = PRESET_BY_ID[preset]
    if x_transform and x_transform in VALID_TRANSFORMS:
        tx = x_transform
    if y_transform and y_transform in VALID_TRANSFORMS:
        ty = y_transform
    return tx, ty


def match_preset_id(x_transform: str, y_transform: str) -> str:
    """Return the preset ID matching (x_transform, y_transform), or 'custom'."""
    for pid, _lbl, ptx, pty, _eq in LINEARIZATION_PRESETS:
        if ptx == x_transform and pty == y_transform:
            return pid
    return "custom"


def _fmt_power_str(p: float) -> str:
    if abs(p - round(p)) < 1e-9:
        return str(int(round(p)))
    return f"{p:.3g}"


def format_transformed_var_name(name: str, transform: str, *, power: float = 2.0) -> str:
    """Format a human-readable transformed variable name like 'Time²' or 'ln(Rate)'."""
    base = pretty_var_name(name.strip() or "v")
    if transform == "none":
        return base
    if transform == "square":
        return f"{base}²"
    if transform == "cube":
        return f"{base}³"
    if transform == "sqrt":
        return f"√({base})"
    if transform == "inv":
        return f"1 / {base}"
    if transform == "inv_sq":
        return f"1 / {base}²"
    if transform == "inv_sqrt":
        return f"1 / √({base})"
    if transform == "ln":
        return f"ln({base})"
    if transform == "log10":
        return f"log₁₀({base})"
    if transform == "exp":
        return f"exp({base})"
    if transform == "power":
        return f"{base}^{_fmt_power_str(power)}"
    return base


def format_transformed_unit(unit: str, transform: str, *, power: float = 2.0) -> str:
    """Derive the physical unit of a transformed variable."""
    u = unit.strip()
    if not u or transform == "none":
        return u
    # Logs and exponentials yield dimensionless quantities in standard physics/IB convention
    if transform in ("ln", "log10", "exp"):
        return ""
    needs_parens = any(ch in u for ch in (" ", "/", "·", "*"))
    ub = f"({u})" if needs_parens else u
    if transform == "square":
        return f"{ub}²"
    if transform == "cube":
        return f"{ub}³"
    if transform == "sqrt":
        return f"{ub}^(1/2)"
    if transform == "inv":
        return f"{ub}⁻¹"
    if transform == "inv_sq":
        return f"{ub}⁻²"
    if transform == "inv_sqrt":
        return f"{ub}^(-1/2)"
    if transform == "power":
        return f"{ub}^{_fmt_power_str(power)}"
    return u


def format_transformed_meta(
    meta: ColumnMeta | None,
    transform: str,
    *,
    power: float = 2.0,
    fallback_name: str = "X",
) -> ColumnMeta:
    """Create a ColumnMeta describing the linearized variable (name, derived unit, cleared fixed ±)."""
    base_name = meta.name if meta else fallback_name
    base_unit = meta.unit if meta else ""
    if transform == "none":
        if meta is not None:
            return ColumnMeta(
                name=meta.name,
                unit=meta.unit,
                uncertainty=meta.uncertainty,
                uncertainty_mode=meta.uncertainty_mode,
                role=meta.role,
            )
        return ColumnMeta(name=fallback_name)
    return ColumnMeta(
        name=format_transformed_var_name(base_name, transform, power=power),
        unit=format_transformed_unit(base_unit, transform, power=power),
        uncertainty="",
        uncertainty_mode="none",
        role=meta.role if meta else "auto",
    )


def _eval_scalar_transform(v: float, transform: str, power: float = 2.0) -> float | None:
    """Evaluate f(v) safely; returns None if v is outside the transform's real domain."""
    if not math.isfinite(v):
        return None
    try:
        if transform == "none":
            return v
        if transform == "square":
            out = v * v
        elif transform == "cube":
            out = v * v * v
        elif transform == "sqrt":
            if v < 0:
                return None
            out = math.sqrt(v)
        elif transform == "inv":
            if abs(v) < 1e-15:
                return None
            out = 1.0 / v
        elif transform == "inv_sq":
            if abs(v) < 1e-15:
                return None
            out = 1.0 / (v * v)
        elif transform == "inv_sqrt":
            if v <= 0:
                return None
            out = 1.0 / math.sqrt(v)
        elif transform == "ln":
            if v <= 0:
                return None
            out = math.log(v)
        elif transform == "log10":
            if v <= 0:
                return None
            out = math.log10(v)
        elif transform == "exp":
            if v > 700:
                return None
            out = math.exp(v)
        elif transform == "power":
            if v < 0 and abs(power - round(power)) > 1e-9:
                return None
            if abs(v) < 1e-15 and power < 0:
                return None
            out = math.pow(v, power)
        else:
            return v
        return out if math.isfinite(out) else None
    except (ValueError, OverflowError, ZeroDivisionError):
        return None


def _eval_scalar_derivative(v: float, transform: str, power: float = 2.0) -> float | None:
    """Evaluate |f'(v)| for first-order uncertainty propagation."""
    try:
        if transform == "none":
            return 1.0
        if transform == "square":
            return abs(2.0 * v)
        if transform == "cube":
            return abs(3.0 * v * v)
        if transform == "sqrt":
            return 0.5 / math.sqrt(v) if v > 0 else 0.0
        if transform == "inv":
            return 1.0 / (v * v) if abs(v) > 1e-15 else None
        if transform == "inv_sq":
            return 2.0 / (abs(v) ** 3) if abs(v) > 1e-15 else None
        if transform == "inv_sqrt":
            return 0.5 / (v ** 1.5) if v > 0 else None
        if transform == "ln":
            return 1.0 / abs(v) if v > 0 else None
        if transform == "log10":
            return 1.0 / (abs(v) * math.log(10.0)) if v > 0 else None
        if transform == "exp":
            return math.exp(v) if v <= 700 else None
        if transform == "power":
            if abs(power) < 1e-15:
                return 0.0
            if abs(v) < 1e-15 and power < 1.0:
                return None
            if v < 0 and abs(power - round(power)) > 1e-9:
                return None
            return abs(power * (abs(v) ** (power - 1.0)))
        return 1.0
    except (ValueError, OverflowError, ZeroDivisionError):
        return None


def propagate_uncertainty_scalar(
    v: float,
    dv: float,
    transform: str,
    *,
    power: float = 2.0,
    method: str = "calculus",
) -> float:
    """Propagate uncertainty dv through transform f(v) using calculus or IB half-range."""
    err = abs(float(dv))
    if not math.isfinite(err) or err == 0.0 or transform == "none":
        return err if math.isfinite(err) else 0.0

    if method == "half_range":
        hi = _eval_scalar_transform(v + err, transform, power)
        lo = _eval_scalar_transform(v - err, transform, power)
        if hi is not None and lo is not None:
            return abs(hi - lo) / 2.0
        # Safe fallback to calculus when v - dv crosses domain boundary (e.g., ln(v - dv) <= 0)

    deriv = _eval_scalar_derivative(v, transform, power)
    if deriv is not None and math.isfinite(deriv):
        return abs(deriv * err)
    return 0.0


def transform_axis_values(
    values: np.ndarray,
    transform: str,
    *,
    power: float = 2.0,
    errors: np.ndarray | None = None,
    unc_method: str = "calculus",
) -> tuple[np.ndarray, np.ndarray | None, np.ndarray]:
    """Transform a 1D array of values (and optional errors) with domain validity mask.

    Returns (transformed_full_len, propagated_errors_or_None, valid_mask).
    Invalid entries are NaN in transformed_full_len and False in valid_mask.
    """
    arr = np.asarray(values, dtype=float)
    n = len(arr)
    out = np.full(n, np.nan, dtype=float)
    valid = np.zeros(n, dtype=bool)
    err_arr = np.asarray(errors, dtype=float) if errors is not None else None
    out_err = np.full(n, np.nan, dtype=float) if err_arr is not None else None

    for i in range(n):
        tv = _eval_scalar_transform(float(arr[i]), transform, power)
        if tv is not None:
            out[i] = tv
            valid[i] = True
            if err_arr is not None and out_err is not None:
                e_in = float(err_arr[i]) if i < len(err_arr) and math.isfinite(err_arr[i]) else 0.0
                out_err[i] = propagate_uncertainty_scalar(
                    float(arr[i]), e_in, transform, power=power, method=unc_method
                )
    return out, out_err, valid


@dataclass
class LinearizedXY:
    x_raw: np.ndarray
    y_raw: np.ndarray
    x: np.ndarray
    y: np.ndarray
    dx: np.ndarray | None
    dy: np.ndarray | None
    x_transform: str
    y_transform: str
    x_power: float
    y_power: float
    x_meta: ColumnMeta
    y_meta: ColumnMeta
    dropped_count: int
    valid_mask: np.ndarray


def linearize_xy_arrays(
    x: np.ndarray,
    y: np.ndarray,
    *,
    x_transform: str = "none",
    y_transform: str = "none",
    x_power: float = 2.0,
    y_power: float = 2.0,
    dx: np.ndarray | None = None,
    dy: np.ndarray | None = None,
    x_meta: ColumnMeta | None = None,
    y_meta: ColumnMeta | None = None,
    unc_method: str = "calculus",
) -> LinearizedXY:
    """Apply X and Y linearization transforms and uncertainty propagation cleanly."""
    x_arr = np.asarray(x, dtype=float)
    y_arr = np.asarray(y, dtype=float)
    n = min(len(x_arr), len(y_arr))
    x_arr, y_arr = x_arr[:n], y_arr[:n]
    dx_in = np.asarray(dx, dtype=float)[:n] if dx is not None else None
    dy_in = np.asarray(dy, dtype=float)[:n] if dy is not None else None

    tx_vals, tx_errs, vx = transform_axis_values(
        x_arr, x_transform, power=x_power, errors=dx_in, unc_method=unc_method
    )
    ty_vals, ty_errs, vy = transform_axis_values(
        y_arr, y_transform, power=y_power, errors=dy_in, unc_method=unc_method
    )
    mask = vx & vy
    dropped = int(n - np.sum(mask))

    return LinearizedXY(
        x_raw=x_arr[mask],
        y_raw=y_arr[mask],
        x=tx_vals[mask],
        y=ty_vals[mask],
        dx=tx_errs[mask] if tx_errs is not None else None,
        dy=ty_errs[mask] if ty_errs is not None else None,
        x_transform=x_transform,
        y_transform=y_transform,
        x_power=x_power,
        y_power=y_power,
        x_meta=format_transformed_meta(x_meta, x_transform, power=x_power, fallback_name="X"),
        y_meta=format_transformed_meta(y_meta, y_transform, power=y_power, fallback_name="Y"),
        dropped_count=dropped,
        valid_mask=mask,
    )


def back_transform_y(y_prime: np.ndarray, y_transform: str, y_power: float = 2.0) -> np.ndarray | None:
    """Invert Y' back into original Y space to evaluate original-scale R²/RMSE."""
    yp = np.asarray(y_prime, dtype=float)
    try:
        if y_transform == "none":
            return yp
        if y_transform == "square":
            if np.any(yp < 0):
                return None
            return np.sqrt(yp)
        if y_transform == "cube":
            return np.cbrt(yp)
        if y_transform == "sqrt":
            return yp * yp
        if y_transform == "inv":
            if np.any(np.abs(yp) < 1e-12):
                return None
            return 1.0 / yp
        if y_transform == "inv_sq":
            if np.any(yp <= 0):
                return None
            return 1.0 / np.sqrt(yp)
        if y_transform == "inv_sqrt":
            if np.any(yp <= 0):
                return None
            return 1.0 / (yp * yp)
        if y_transform == "ln":
            if np.any(yp > 700):
                return None
            return np.exp(yp)
        if y_transform == "log10":
            if np.any(yp > 300):
                return None
            return np.power(10.0, yp)
        if y_transform == "exp":
            if np.any(yp <= 0):
                return None
            return np.log(yp)
        if y_transform == "power":
            if abs(y_power) < 1e-12:
                return None
            inv_p = 1.0 / y_power
            if np.any(yp < 0) and abs(inv_p - round(inv_p)) > 1e-9:
                return None
            return np.power(yp, inv_p)
    except Exception:
        return None
    return None


def format_linearized_equations(
    slope: float,
    intercept: float,
    x_transform: str,
    y_transform: str,
    *,
    x_power: float = 2.0,
    y_power: float = 2.0,
) -> tuple[str, str]:
    """Return (linearized_equation, back_transformed_model_equation)."""
    def _f(v: float, d: int = 4) -> str:
        if not math.isfinite(v):
            return "—"
        if abs(v) >= 1e5 or (0 < abs(v) < 1e-3):
            return f"{v:.3e}"
        return f"{v:.{d}f}".rstrip("0").rstrip(".") or "0"

    x_sym = format_transformed_var_name("x", x_transform, power=x_power)
    y_sym = format_transformed_var_name("y", y_transform, power=y_power)
    sign = "−" if intercept < 0 else "+"
    lin_eq = f"{y_sym} = {_f(slope)}·({x_sym}) {sign} {_f(abs(intercept))}" if x_transform != "none" else f"{y_sym} = {_f(slope)}·x {sign} {_f(abs(intercept))}"

    # Derive clean physical / original-space equation for common models
    if x_transform == "none" and y_transform == "none":
        orig_eq = f"y = {_f(slope)}·x {sign} {_f(abs(intercept))}"
    elif x_transform == "ln" and y_transform == "ln":
        a = math.exp(intercept) if intercept < 700 else float("nan")
        orig_eq = f"y = {_f(a)} · x^({_f(slope)})"
    elif x_transform == "log10" and y_transform == "log10":
        a = (10.0 ** intercept) if intercept < 300 else float("nan")
        orig_eq = f"y = {_f(a)} · x^({_f(slope)})"
    elif x_transform == "none" and y_transform == "ln":
        a = math.exp(intercept) if intercept < 700 else float("nan")
        orig_eq = f"y = {_f(a)} · e^({_f(slope)}·x)"
    elif x_transform == "ln" and y_transform == "none":
        orig_eq = f"y = {_f(slope)}·ln(x) {sign} {_f(abs(intercept))}"
    elif x_transform == "square" and y_transform == "none":
        orig_eq = f"y = {_f(slope)}·x² {sign} {_f(abs(intercept))}"
    elif x_transform == "none" and y_transform == "square":
        orig_eq = f"y = √({_f(slope)}·x {sign} {_f(abs(intercept))})"
    elif x_transform == "inv" and y_transform == "none":
        orig_eq = f"y = {_f(slope)}/x {sign} {_f(abs(intercept))}"
    elif x_transform == "inv_sq" and y_transform == "none":
        orig_eq = f"y = {_f(slope)}/x² {sign} {_f(abs(intercept))}"
    elif x_transform == "inv" and y_transform == "ln":
        a = math.exp(intercept) if intercept < 700 else float("nan")
        orig_eq = f"y = {_f(a)} · e^({_f(slope)}/x)"
    elif x_transform == "inv" and y_transform == "inv":
        orig_eq = f"y = 1 / ({_f(slope)}/x {sign} {_f(abs(intercept))})"
    else:
        orig_eq = lin_eq

    return lin_eq, orig_eq


@dataclass
class LinearizationCandidate:
    preset_id: str
    label: str
    x_transform: str
    y_transform: str
    n_valid: int
    r: float
    r2_linear: float
    r2_original: float | None
    slope: float
    intercept: float
    p_value: float
    rmse_linear: float
    linear_eq: str
    original_eq: str


def evaluate_linearization_candidates(
    x: np.ndarray,
    y: np.ndarray,
    *,
    include_identity: bool = True,
) -> list[LinearizationCandidate]:
    """Evaluate all standard linearization presets on (x, y) and rank by linear R² descending."""
    candidates: list[LinearizationCandidate] = []
    for pid, label, tx, ty, _model in LINEARIZATION_PRESETS:
        if pid == "none" and not include_identity:
            continue
        # Skip duplicate power_log10 in auto-ranking since power_loglog has identical R²
        if pid == "power_log10":
            continue
        lxy = linearize_xy_arrays(x, y, x_transform=tx, y_transform=ty)
        if len(lxy.x) < 3 or float(np.ptp(lxy.x)) <= 1e-15 or float(np.ptp(lxy.y)) <= 1e-15:
            continue
        try:
            lin = stats.linregress(lxy.x, lxy.y)
        except Exception:
            continue
        r_val = float(lin.rvalue)
        if not math.isfinite(r_val):
            continue
        r2_lin = r_val * r_val
        y_hat_lin = lin.slope * lxy.x + lin.intercept
        rmse_lin = math.sqrt(float(np.mean((lxy.y - y_hat_lin) ** 2)))

        # Original-space R² for apples-to-apples comparison across different Y transforms
        r2_orig: float | None = None
        y_hat_orig = back_transform_y(y_hat_lin, ty)
        if y_hat_orig is not None and np.all(np.isfinite(y_hat_orig)):
            ss_tot = float(np.sum((lxy.y_raw - np.mean(lxy.y_raw)) ** 2))
            ss_res = float(np.sum((lxy.y_raw - y_hat_orig) ** 2))
            r2_orig = 1.0 - (ss_res / ss_tot) if ss_tot > 0 else 1.0

        lin_eq, orig_eq = format_linearized_equations(
            float(lin.slope), float(lin.intercept), tx, ty
        )
        candidates.append(
            LinearizationCandidate(
                preset_id=pid,
                label=label,
                x_transform=tx,
                y_transform=ty,
                n_valid=len(lxy.x),
                r=r_val,
                r2_linear=r2_lin,
                r2_original=r2_orig,
                slope=float(lin.slope),
                intercept=float(lin.intercept),
                p_value=float(lin.pvalue),
                rmse_linear=rmse_lin,
                linear_eq=lin_eq,
                original_eq=orig_eq,
            )
        )

    # Sort primarily by linear R² (with slight tie-breaker toward original-space R² and simplicity)
    candidates.sort(
        key=lambda c: (
            round(c.r2_linear, 6),
            c.r2_original if c.r2_original is not None else -1e9,
            1 if c.preset_id == "none" else 0,
        ),
        reverse=True,
    )
    return candidates


def detect_best_linearization(x: np.ndarray, y: np.ndarray) -> LinearizationCandidate | None:
    """Return the highest-R² linearization candidate for (x, y)."""
    cands = evaluate_linearization_candidates(x, y, include_identity=True)
    return cands[0] if cands else None


def linearize_dataset(
    dataset: Dataset,
    x_col: str,
    y_col: str,
    *,
    x_transform: str = "none",
    y_transform: str = "none",
    x_power: float = 2.0,
    y_power: float = 2.0,
    x_err_col: str | None = None,
    y_err_col: str | None = None,
    unc_method: str = "calculus",
    append_columns: bool = False,
) -> Dataset:
    """Produce a Dataset with linearized X', Y', and propagated ΔX'/ΔY' columns.

    When `append_columns=True`, keeps all original rows/columns intact (marking the
    new transformed columns as x, y, x_err, y_err) and adds linearized columns on the right.
    When `append_columns=False`, returns a clean new processed Dataset with only the
    linearized columns (and propagated uncertainties if present).
    """
    xi = dataset.col_index(x_col)
    yi = dataset.col_index(y_col)
    x_meta = dataset.get_meta(x_col)
    y_meta = dataset.get_meta(y_col)

    xe_idx = dataset.col_index(x_err_col) if (x_err_col and x_err_col in dataset.col_names()) else None
    ye_idx = dataset.col_index(y_err_col) if (y_err_col and y_err_col in dataset.col_names()) else None

    has_x_unc = xe_idx is not None or (
        x_meta.uncertainty.strip() != "" and x_meta.uncertainty_mode != "none"
    )
    has_y_unc = ye_idx is not None or (
        y_meta.uncertainty.strip() != "" and y_meta.uncertainty_mode != "none"
    )

    def _row_err(row: list[str], val: float, err_idx: int | None, meta: ColumnMeta) -> float | None:
        if err_idx is not None:
            return try_parse_float(row[err_idx] if err_idx < len(row) else "")
        raw_u = meta.uncertainty.strip()
        if not raw_u or meta.uncertainty_mode == "none":
            return None
        num = meta.numeric_uncertainty()
        if num is None:
            return None
        if meta.uncertainty_mode == "percent" or raw_u.endswith("%"):
            return abs(val) * (num / 100.0)
        return num

    tx_meta = format_transformed_meta(x_meta, x_transform, power=x_power, fallback_name=x_col)
    ty_meta = format_transformed_meta(y_meta, y_transform, power=y_power, fallback_name=y_col)
    tx_meta.role = "x"
    ty_meta.role = "y"

    # Ensure unique column names when appending
    existing = set(dataset.col_names()) if append_columns else set()

    def _unique(name: str) -> str:
        if name not in existing:
            existing.add(name)
            return name
        base = f"{name} (lin)"
        cand = base
        k = 2
        while cand in existing:
            cand = f"{base} {k}"
            k += 1
        existing.add(cand)
        return cand

    tx_meta.name = _unique(tx_meta.name)
    ty_meta.name = _unique(ty_meta.name)

    new_cols: list[ColumnMeta] = [tx_meta, ty_meta]
    if has_x_unc:
        dx_name = _unique(f"Δ({tx_meta.name})" if x_transform != "none" else (x_err_col or "Δx"))
        new_cols.append(ColumnMeta(name=dx_name, unit=tx_meta.unit, role="x_err"))
    if has_y_unc:
        dy_name = _unique(f"Δ({ty_meta.name})" if y_transform != "none" else (y_err_col or "Δy"))
        new_cols.append(ColumnMeta(name=dy_name, unit=ty_meta.unit, role="y_err"))

    def _fmt_cell(v: float | None) -> str:
        if v is None or not math.isfinite(v):
            return ""
        return f"{v:.6g}"

    if append_columns:
        out_cols = [
            ColumnMeta(
                name=c.name,
                unit=c.unit,
                uncertainty=c.uncertainty,
                uncertainty_mode=c.uncertainty_mode,
                role="auto" if c.role in ("x", "y", "x_err", "y_err") else c.role,
            )
            for c in dataset.columns
        ] + new_cols
        out_rows: list[list[str]] = []
        for row in dataset.rows:
            base_row = list(row) + [""] * max(0, len(dataset.columns) - len(row))
            xv = try_parse_float(base_row[xi])
            yv = try_parse_float(base_row[yi])
            txv = _eval_scalar_transform(xv, x_transform, x_power) if xv is not None else None
            tyv = _eval_scalar_transform(yv, y_transform, y_power) if yv is not None else None
            extra: list[str] = [_fmt_cell(txv), _fmt_cell(tyv)]
            if has_x_unc:
                dxv = _row_err(base_row, xv, xe_idx, x_meta) if xv is not None else None
                pdx = (
                    propagate_uncertainty_scalar(xv, dxv, x_transform, power=x_power, method=unc_method)
                    if (xv is not None and dxv is not None and txv is not None)
                    else None
                )
                extra.append(_fmt_cell(pdx))
            if has_y_unc:
                dyv = _row_err(base_row, yv, ye_idx, y_meta) if yv is not None else None
                pdy = (
                    propagate_uncertainty_scalar(yv, dyv, y_transform, power=y_power, method=unc_method)
                    if (yv is not None and dyv is not None and tyv is not None)
                    else None
                )
                extra.append(_fmt_cell(pdy))
            out_rows.append(base_row[: len(dataset.columns)] + extra)
        return Dataset(name=dataset.name, columns=out_cols, rows=out_rows)

    # Clean processed sheet with only valid transformed rows
    out_rows = []
    for row in dataset.rows:
        xv = try_parse_float(row[xi] if xi < len(row) else "")
        yv = try_parse_float(row[yi] if yi < len(row) else "")
        if xv is None or yv is None:
            continue
        txv = _eval_scalar_transform(xv, x_transform, x_power)
        tyv = _eval_scalar_transform(yv, y_transform, y_power)
        if txv is None or tyv is None:
            continue
        r_out = [_fmt_cell(txv), _fmt_cell(tyv)]
        if has_x_unc:
            dxv = _row_err(row, xv, xe_idx, x_meta)
            pdx = (
                propagate_uncertainty_scalar(xv, dxv, x_transform, power=x_power, method=unc_method)
                if dxv is not None
                else None
            )
            r_out.append(_fmt_cell(pdx))
        if has_y_unc:
            dyv = _row_err(row, yv, ye_idx, y_meta)
            pdy = (
                propagate_uncertainty_scalar(yv, dyv, y_transform, power=y_power, method=unc_method)
                if dyv is not None
                else None
            )
            r_out.append(_fmt_cell(pdy))
        out_rows.append(r_out)

    return Dataset(name=f"{dataset.name} (Linearized)", columns=new_cols, rows=out_rows)
