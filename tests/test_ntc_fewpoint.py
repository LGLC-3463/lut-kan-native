"""
Tests for NTC-02 (src/lut_native/ntc_fewpoint.py): the rules fixed in
docs/protocollo_ntc.md on points, budget, split and normalization.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from lut_native import ntc_fewpoint as nf
from lut_native.core import lut_forward_numpy
from lut_native.training import TrainConfig, train_lut_edge

CFG = json.loads((Path(__file__).resolve().parents[1] / "configs" / "ntc02.json").read_text())
UNITS = nf.make_units(CFG)
NORM = nf.make_normalization(CFG)


def test_units_respect_tolerances():
    s = CFG["sensors"]
    assert len(UNITS) == s["n_sensors"]
    assert all(abs(u.B / s["B_nom_K"] - 1) <= s["B_spread_rel"] for u in UNITS)
    assert all(abs(u.R0 / s["R25_nom_ohm"] - 1) <= s["R25_tolerance_rel"] for u in UNITS)


@pytest.mark.parametrize("N, expected", [(3, 22.5), (5, 22.5), (10, 15 + 4 * 15 / 9),
                                         (20, 15 + 9 * 15 / 19), (50, 15 + 24 * 15 / 49)])
def test_planned_points_and_one_point_follow_protocol_table(N, expected):
    T = nf.planned_temperatures(CFG, N)
    assert len(T) == N and T[0] == 15.0 and T[-1] == 30.0
    assert T[nf.one_point_index(T, 22.5)] == pytest.approx(expected)


def test_campaign_is_reproducible_and_inside_range():
    a = nf.make_campaign(CFG, UNITS[3], 3, 10, 2)
    b = nf.make_campaign(CFG, UNITS[3], 3, 10, 2)
    np.testing.assert_array_equal(a["adc"], b["adc"])
    assert a["T_eff"].min() >= 15.0 and a["T_eff"].max() <= 30.0
    assert np.all(np.abs(a["T_eff"] - a["T_plan"]) <= 0.5 + 1e-12)


def test_normalization_comes_from_the_datasheet_curve():
    x = NORM.x(nf.nominal_adc(CFG, np.array([-5.0, 55.0])))
    np.testing.assert_allclose(np.sort(x), [-1.0, 1.0], atol=1e-12)
    assert NORM.y(-5.0) == pytest.approx(-1.0) and NORM.y(55.0) == pytest.approx(1.0)


def test_nominal_init_reproduces_nominal_curve():
    T = np.linspace(0.0, 50.0, 201)
    adc = nf.nominal_adc(CFG, T)
    lut = nf.lutkan_init(CFG, NORM, "nominal")
    T_lut = NORM.T(lut_forward_numpy(NORM.x(adc).astype(np.float32), lut))
    assert np.max(np.abs(T_lut - T)) < 0.05


def test_steinhart_hart_exact_without_noise():
    camp = nf.make_campaign(CFG, UNITS[5], 5, 5, 0)
    clean = dict(camp, adc=camp["adc_true"], T_ref=camp["T_eff"])
    m = nf.run_method(CFG, "steinhart_hart", clean, nf.test_grid(CFG, UNITS[5]), NORM)
    assert m["status"] == "ok" and max(m["max_cal"], m["max_out"]) < 1e-3


def test_one_point_uses_only_the_chosen_point():
    camp = nf.make_campaign(CFG, UNITS[1], 1, 10, 0)
    other = dict(camp, T_ref=camp["T_ref"].copy(), adc=camp["adc"].copy())
    mask = np.arange(10) != camp["one_point"]
    other["T_ref"][mask] += 5.0
    other["adc"][mask] += 20.0
    grid = nf.test_grid(CFG, UNITS[1])
    a = nf.run_method(CFG, "un_punto", camp, grid, NORM)
    b = nf.run_method(CFG, "un_punto", other, grid, NORM)
    assert a["points_used"] == 1 and a["mae_cal"] == b["mae_cal"]


@pytest.mark.parametrize("method", ["polinomio", "steinhart_hart", "lut_lineare", "lut_kan"])
def test_methods_use_exactly_the_N_points(method):
    cfg = json.loads(json.dumps(CFG)); cfg["lutkan"]["epochs"] = 5
    camp = nf.make_campaign(cfg, UNITS[0], 0, 5, 0)
    m = nf.run_method(cfg, method, camp, nf.test_grid(cfg, UNITS[0]), NORM, 0)
    assert m["status"] == "ok" and m["points_used"] == 5


def test_linear_lut_passes_through_points_and_extends_segments():
    camp = nf.make_campaign(CFG, UNITS[2], 2, 5, 1)
    predict, _ = nf.fit_linear_lut(CFG, camp, NORM)
    np.testing.assert_allclose(predict(camp["adc"]), camp["T_ref"], atol=1e-9)
    o = np.argsort(camp["adc"]); a, T = camp["adc"][o], camp["T_ref"][o]
    assert predict(np.array([a[0] - 30.0]))[0] == pytest.approx(T[0] - 30.0 * (T[1] - T[0]) / (a[1] - a[0]))


def test_lutkan_final_table_ignores_validation_arguments():
    camp = nf.make_campaign(CFG, UNITS[0], 0, 5, 0)
    x = NORM.x(camp["adc"]).astype(np.float32); y = NORM.y(camp["T_ref"]).astype(np.float32)
    tc = TrainConfig(lambda_2=1.0, lr=0.01, epochs=40, batch_size=5, init_noise_std_rel=0.0,
                     eval_every_epochs=10, seed=1)
    z = np.linspace(-1, 1, 7).astype(np.float32)
    lut0 = nf.lutkan_init(CFG, NORM, "nominal")
    a = train_lut_edge(lut0, x, y, x, y, x, y, -1.0, 1.0, tc).lut_final
    b = train_lut_edge(lut0, x, y, z, z, z, -z, -1.0, 1.0, tc).lut_final
    np.testing.assert_array_equal(a, b)


def test_failures_are_recorded_not_raised():
    camp = nf.make_campaign(CFG, UNITS[0], 0, 3, 0)
    bad = dict(camp, adc=np.array([500.0, 500.0, 400.0]))
    m = nf.run_method(CFG, "lut_lineare", bad, nf.test_grid(CFG, UNITS[0]), NORM)
    assert m["status"].startswith("failed") and np.isnan(m["mae_cal"])
