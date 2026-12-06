"""
NTC-02: few-point calibration of simulated NTC units.

Usage, from the repository root:
    PYTHONPATH=src python scripts/ntc02_run.py --stage controllo
    PYTHONPATH=src python scripts/ntc02_run.py --stage matrice
    PYTHONPATH=src python scripts/ntc02_report.py

Settings and seeds are in configs/ntc02.json. Output goes to results/ntc02/<stage>/.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import platform
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from lut_native import ntc_fewpoint as nf  # noqa: E402

RESULT_KEYS = (["sensor", "B_K", "R25_ohm", "N", "campaign", "method", "seed", "status"]
               + nf.METRIC_KEYS + ["points_used", "cells_with_data"])
POINT_KEYS = ["sensor", "N", "campaign", "T_plan_C", "T_eff_C", "T_ref_C", "adc_true", "adc_meas"]


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def environment(cfg_path, cfg, stage):
    import torch, scipy, matplotlib
    return dict(command=f"python scripts/ntc02_run.py --stage {stage}",
                git_commit=git("rev-parse", "HEAD"),
                git_dirty=bool(git("status", "--porcelain", "--", "src", "scripts", "configs")),
                config_sha256=hashlib.sha256(cfg_path.read_bytes()).hexdigest(),
                python=platform.python_version(), numpy=np.__version__, torch=torch.__version__,
                scipy=scipy.__version__, matplotlib=matplotlib.__version__,
                platform=platform.platform(),
                seeds=dict(sensors=cfg["sensors"]["seed"], measurements=cfg["measurement_seed"],
                           optimization=cfg["optimization_seeds"],
                           bootstrap=cfg["analysis"]["bootstrap_seed"]))


def write_csv(path, keys, rows):
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: f"{v:.6g}" if isinstance(v, float) else v for k, v in r.items()})


def check_domain(cfg, units, norm):
    """The protocol requires every test reading inside the LUT domain."""
    for i, u in enumerate(units):
        x = norm.x(nf.test_grid(cfg, u)["adc"])
        if x.min() < -1 or x.max() >= 1:
            raise SystemExit(f"sensor {i}: test reading outside the LUT domain")


def stage_matrix(cfg, units, norm, out):
    rows, points = [], []
    for i, u in enumerate(units):
        grid = nf.test_grid(cfg, u)
        for N in cfg["N_values"]:
            for c in range(cfg["n_campaigns"]):
                camp = nf.make_campaign(cfg, u, i, N, c)
                base = dict(sensor=i, B_K=u.B, R25_ohm=u.R0, N=N, campaign=c)
                for method in cfg["methods"]:
                    for s in (cfg["optimization_seeds"] if method in nf.LUTKAN else [""]):
                        rows.append(dict(base, method=method, seed=s,
                                         **nf.run_method(cfg, method, camp, grid, norm, s)))
                points += [dict(sensor=i, N=N, campaign=c, T_plan_C=camp["T_plan"][k],
                                T_eff_C=camp["T_eff"][k], T_ref_C=camp["T_ref"][k],
                                adc_true=camp["adc_true"][k], adc_meas=camp["adc"][k])
                           for k in range(N)]
        print(f"  sensore {i + 1}/{len(units)}", flush=True)
    write_csv(out / "risultati.csv", RESULT_KEYS, rows)
    write_csv(out / "punti_calibrazione.csv", POINT_KEYS, points)
    print(f"Righe: {len(rows)}, fallite: {sum(r['status'] != 'ok' for r in rows)}")


def nominal_error_expected(cfg, unit, T_C):
    """Nominal-curve error predicted from B and R25 of a beta-model unit:
    1/T_nom = 1/T0 + [ln(R25/R25_nom) + B (1/T - 1/T0)] / B_nom."""
    s = cfg["sensors"]
    T0, T = 25 + nf.KELVIN, T_C + nf.KELVIN
    inv = 1 / T0 + (np.log(unit.R0 / s["R25_nom_ohm"]) + unit.B * (1 / T - 1 / T0)) / s["B_nom_K"]
    return 1 / inv - T


def noise_limit(cfg, N):
    """Per-point noise (thermometer plus 1 LSB through the nominal slope at the
    centre of the range) times sqrt(3 / N) for a three-parameter fit."""
    r = cfg["reference"]
    Tc = sum(r["cal_range_C"]) / 2
    slope = abs(np.diff(nf.nominal_adc(cfg, np.array([Tc - 0.01, Tc + 0.01])))[0]) / 0.02
    sigma = np.hypot(r["thermometer_sigma_C"], cfg["adc"]["noise_sigma_lsb"] / slope)
    return sigma * np.sqrt(3 / N)


def stage_check(cfg, units, norm, out):
    """50 points on a few sensors: the nominal curve must err as the tolerances
    predict and Steinhart-Hart must stay near the noise limit."""
    N = cfg["check"]["N"]
    lim = noise_limit(cfg, N)
    table, passed = [], True
    for i in cfg["check"]["sensors"]:
        u = units[i]
        grid = nf.test_grid(cfg, u)
        exp = nf.metrics(nominal_error_expected(cfg, u, grid["T"]), grid["in_cal"])
        nom = nf.run_method(cfg, "nominale", None, grid, norm)
        sh = [nf.run_method(cfg, "steinhart_hart", nf.make_campaign(cfg, u, i, N, c), grid, norm)
              for c in range(cfg["n_campaigns"])]
        ok = (abs(nom["mae_cal"] - exp["mae_cal"]) < 1e-3 and abs(nom["mae_out"] - exp["mae_out"]) < 1e-3
              and max(r["rmse_cal"] for r in sh) <= 2 * lim)
        passed &= ok
        table.append(dict(sensore=f"S{i + 1:02d}", B_K=round(u.B, 1), R25_ohm=round(u.R0, 1),
                          nominale_MAE_zona=nom["mae_cal"], nominale_MAE_zona_atteso=exp["mae_cal"],
                          nominale_MAE_fuori=nom["mae_out"], nominale_MAE_fuori_atteso=exp["mae_out"],
                          SH_RMSE_zona=float(np.mean([r["rmse_cal"] for r in sh])),
                          SH_RMSE_zona_limite=float(lim),
                          SH_MAE_fuori=float(np.mean([r["mae_out"] for r in sh])),
                          esito="ok" if ok else "da verificare"))
    write_csv(out / "controllo.csv", list(table[0]), table)
    for r in table:
        print("  " + ", ".join(f"{k}={v:.4g}" if isinstance(v, float) else f"{k}={v}" for k, v in r.items()))
    print("Controllo superato" if passed else "CONTROLLO NON SUPERATO")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["controllo", "matrice"], required=True)
    a = ap.parse_args()
    cfg_path = ROOT / "configs" / "ntc02.json"
    cfg = json.loads(cfg_path.read_text())
    out = ROOT / "results" / "ntc02" / a.stage
    out.mkdir(parents=True, exist_ok=True)
    units, norm = nf.make_units(cfg), nf.make_normalization(cfg)
    check_domain(cfg, units, norm)
    (stage_check if a.stage == "controllo" else stage_matrix)(cfg, units, norm, out)
    (out / "ambiente.json").write_text(json.dumps(environment(cfg_path, cfg, a.stage), indent=2) + "\n")


if __name__ == "__main__":
    main()
