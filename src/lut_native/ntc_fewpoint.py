"""
ntc_fewpoint.py — NTC calibration with few reference points (thesis NTC-02).

Implements docs/protocollo_ntc.md (commit 0fb8837). Every method receives
the same campaign, i.e. the noisy ADC readings and the thermometer readings,
and never sees the test grid or the true parameters of the unit.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .core import lut_forward_numpy
from .sensors import NTCSensorUnit, fit_onepoint_offset_baseline, ntc_T_from_adc_nominal
from .training import TrainConfig, train_lut_edge

ADC_MAX = 1023.0
KELVIN = 273.15


# Sensors, campaigns and test grid

def make_units(cfg):
    """B spread and R25 tolerance, both uniform, from one seed."""
    s = cfg["sensors"]
    rng = np.random.default_rng(s["seed"])
    n = s["n_sensors"]
    B = s["B_nom_K"] * (1 + rng.uniform(-s["B_spread_rel"], s["B_spread_rel"], n))
    R25 = s["R25_nom_ohm"] * (1 + rng.uniform(-s["R25_tolerance_rel"], s["R25_tolerance_rel"], n))
    return [NTCSensorUnit(B=float(b), R0=float(r), R_fix=s["R_fix_ohm"]) for b, r in zip(B, R25)]


def planned_temperatures(cfg, N):
    lo, hi = cfg["reference"]["cal_range_C"]
    return np.linspace(lo, hi, N)


def one_point_index(T_planned, target):
    """Planned temperature closest to target; on a tie, the lower one."""
    d = np.abs(T_planned - target)
    tied = np.flatnonzero(d <= d.min() + 1e-9)
    return int(tied[np.argmin(T_planned[tied])])


def make_campaign(cfg, unit, sensor, N, campaign):
    """T_eff is the water temperature, T_ref the thermometer reading, adc the
    noisy reading. Only adc and T_ref reach the methods."""
    r = cfg["reference"]
    lo, hi = r["cal_range_C"]
    rng = np.random.default_rng([cfg["measurement_seed"], sensor, N, campaign])
    T_plan = planned_temperatures(cfg, N)
    offset = rng.uniform(-r["offset_halfwidth_C"], r["offset_halfwidth_C"], N)
    th_err = rng.normal(0.0, r["thermometer_sigma_C"], N)
    adc_err = rng.normal(0.0, cfg["adc"]["noise_sigma_lsb"], N)
    T_eff = np.clip(T_plan + offset, lo, hi)
    adc_true = unit.adc_from_T(T_eff).astype(np.float64)
    return dict(T_plan=T_plan, T_eff=T_eff, T_ref=T_eff + th_err, adc_true=adc_true,
                adc=adc_true + adc_err,
                one_point=one_point_index(T_plan, r["one_point_target_C"]))


def test_grid(cfg, unit):
    t = cfg["test"]
    T = np.linspace(t["T_min_C"], t["T_max_C"], t["n_points"])
    lo, hi = cfg["reference"]["cal_range_C"]
    return dict(T=T, adc=unit.adc_from_T(T).astype(np.float64),
                in_cal=(T >= lo - 1e-9) & (T <= hi + 1e-9))


# Datasheet curve and normalization

def nominal_T(adc):
    return ntc_T_from_adc_nominal(np.asarray(adc, dtype=np.float64)).astype(np.float64)


def nominal_adc(cfg, T_C):
    s = cfg["sensors"]
    T_K = np.asarray(T_C, dtype=np.float64) + KELVIN
    R = s["R25_nom_ohm"] * np.exp(s["B_nom_K"] * (1 / T_K - 1 / (25 + KELVIN)))
    return ADC_MAX * R / (s["R_fix_ohm"] + R)


@dataclass(frozen=True)
class Normalization:
    """Affine maps fixed by the datasheet curve between T_lo and T_hi."""
    adc_mid: float
    adc_half: float
    T_mid: float
    T_half: float

    def x(self, adc):
        return (np.asarray(adc, dtype=np.float64) - self.adc_mid) / self.adc_half

    def adc(self, x):
        return np.asarray(x, dtype=np.float64) * self.adc_half + self.adc_mid

    def y(self, T):
        return (np.asarray(T, dtype=np.float64) - self.T_mid) / self.T_half

    def T(self, y):
        return np.asarray(y, dtype=np.float64) * self.T_half + self.T_mid


def make_normalization(cfg):
    lo, hi = cfg["normalization"]["T_lo_C"], cfg["normalization"]["T_hi_C"]
    a = nominal_adc(cfg, np.array([lo, hi]))
    return Normalization((a.max() + a.min()) / 2, (a.max() - a.min()) / 2,
                         (hi + lo) / 2, (hi - lo) / 2)


# Methods: each returns a predictor ADC -> °C and the number of points used

class FitFailure(RuntimeError):
    pass


def fit_nominal(cfg, camp, norm):
    return nominal_T, {"points_used": 0}


def fit_one_point(cfg, camp, norm):
    """Repository one-point correction; its test arguments are bookkeeping only."""
    res = fit_onepoint_offset_baseline(camp["adc"], camp["T_ref"], camp["adc"][:1],
                                       camp["T_ref"][:1], factory_predict=nominal_T,
                                       point_index=camp["one_point"])
    return (lambda adc: nominal_T(adc) + res["delta"]), {"points_used": res["n_reference_used"]}


def fit_polynomial(cfg, camp, norm):
    N = len(camp["adc"])
    p = cfg["polynomial"]
    deg = p["degree_if_N_le_3"] if N <= 3 else p["degree_otherwise"]
    if deg + 1 >= N:
        raise FitFailure(f"degree {deg} needs more than {N} points")
    c = np.polyfit(norm.x(camp["adc"]), norm.y(camp["T_ref"]), deg)
    return (lambda adc: norm.T(np.polyval(c, norm.x(adc)))), {"points_used": N}


def resistance(cfg, adc):
    adc = np.asarray(adc, dtype=np.float64)
    return cfg["sensors"]["R_fix_ohm"] * adc / (ADC_MAX - adc)


def fit_steinhart_hart(cfg, camp, norm):
    """1/T = A + B ln R + C (ln R)^3, least squares on the noisy points."""
    lnR = np.log(resistance(cfg, camp["adc"]))
    X = np.column_stack([np.ones_like(lnR), lnR, lnR ** 3])
    coef, _, rank, _ = np.linalg.lstsq(X, 1 / (camp["T_ref"] + KELVIN), rcond=None)
    if rank < 3:
        raise FitFailure(f"rank {rank} < 3")

    def predict(adc):
        l = np.log(resistance(cfg, adc))
        return 1 / (coef[0] + coef[1] * l + coef[2] * l ** 3) - KELVIN

    return predict, {"points_used": len(lnR)}


def fit_linear_lut(cfg, camp, norm):
    """Segments through the measured points, first and last extended."""
    order = np.argsort(camp["adc"])
    a, T = camp["adc"][order], camp["T_ref"][order]
    if np.any(np.diff(a) <= 0):
        raise FitFailure("repeated ADC readings")

    def predict(adc):
        adc = np.asarray(adc, dtype=np.float64)
        out = np.interp(adc, a, T)
        lo, hi = adc < a[0], adc > a[-1]
        out[lo] = T[0] + (adc[lo] - a[0]) * (T[1] - T[0]) / (a[1] - a[0])
        out[hi] = T[-1] + (adc[hi] - a[-1]) * (T[-1] - T[-2]) / (a[-1] - a[-2])
        return out

    return predict, {"points_used": len(a)}


def lutkan_init(cfg, norm, kind):
    """For K = 1 the forward places cell i at x = -1 + 2 i / (L - 1)."""
    L = cfg["lutkan"]["L"]
    if kind == "zero":
        return np.zeros((1, L), np.float32)
    T = nominal_T(norm.adc(np.linspace(-1.0, 1.0, L)))
    return norm.y(T).astype(np.float32).reshape(1, L)


def cells_with_data(x, L):
    """Cells that receive a data gradient: the two neighbours of each point."""
    r0 = np.floor(np.clip((x + 1) / 2, 0, 1) * (L - 1)).astype(int)
    return int(np.unique(np.concatenate([r0, np.minimum(r0 + 1, L - 1)])).size)


def fit_lutkan(cfg, camp, norm, init, seed):
    """Repository NTC configuration, final table. train_lut_edge requires
    validation and test arrays: the calibration points are passed there and
    lut_final does not depend on them."""
    k = cfg["lutkan"]
    N = len(camp["adc"])
    x = norm.x(camp["adc"]).astype(np.float32)
    y = norm.y(camp["T_ref"]).astype(np.float32)
    tc = TrainConfig(lambda_2=k["lambda_2"], lr=k["lr"], epochs=k["epochs"],
                     batch_size=min(N, k["batch_cap"]), init_noise_std_rel=k["init_noise_std_rel"],
                     eval_every_epochs=k["epochs"], seed=seed)
    table = train_lut_edge(lutkan_init(cfg, norm, init), x, y, x, y, x, y, -1.0, 1.0, tc).lut_final
    predict = lambda adc: norm.T(lut_forward_numpy(norm.x(adc).astype(np.float32), table))
    return predict, {"points_used": N, "cells_with_data": cells_with_data(x, k["L"])}


METHODS = {"nominale": fit_nominal, "un_punto": fit_one_point, "polinomio": fit_polynomial,
           "steinhart_hart": fit_steinhart_hart, "lut_lineare": fit_linear_lut}
LUTKAN = {"lut_kan": "nominal", "lut_kan_zero": "zero"}

METRIC_KEYS = [f"{m}_{r}" for r in ("cal", "out") for m in ("mae", "rmse", "max")]


def metrics(err, in_cal):
    out = {}
    for name, mask in (("cal", in_cal), ("out", ~in_cal)):
        e = np.abs(err[mask])
        out.update({f"mae_{name}": e.mean(), f"rmse_{name}": np.sqrt((e ** 2).mean()),
                    f"max_{name}": e.max()})
    return out


def run_method(cfg, method, camp, grid, norm, seed=None):
    """Fit and evaluate one method; a failure is recorded, never raised."""
    try:
        if method in METHODS:
            predict, info = METHODS[method](cfg, camp, norm)
        else:
            predict, info = fit_lutkan(cfg, camp, norm, LUTKAN[method], seed)
        with np.errstate(all="ignore"):
            T_pred = predict(grid["adc"])
        if not np.all(np.isfinite(T_pred)):
            raise FitFailure("non-finite prediction")
        return dict(status="ok", **metrics(T_pred - grid["T"], grid["in_cal"]), **info)
    except (FitFailure, np.linalg.LinAlgError, ValueError) as exc:
        return dict(status=f"failed: {exc}", **{k: float("nan") for k in METRIC_KEYS})
