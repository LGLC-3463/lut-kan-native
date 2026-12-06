"""
NTC-02 analysis, run after ntc02_run.py --stage matrice:
    PYTHONPATH=src python scripts/ntc02_report.py

The statistical unit is the sensor: campaigns and seeds of the same sensor are
averaged first and the bootstrap resamples sensors. Output goes to
results/ntc02/matrice/sintesi/.
"""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path

import numpy as np
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results" / "ntc02" / "matrice"
LABELS = {"nominale": "Curva nominale", "un_punto": "Correzione a un punto",
          "polinomio": "Polinomio", "steinhart_hart": "Steinhart-Hart",
          "lut_lineare": "LUT lineare", "lut_kan": "LUT-KAN (nominale)",
          "lut_kan_zero": "LUT-KAN (da zero)"}
STYLE = {"lut_kan": ("#257de0", "o"), "steinhart_hart": ("#f47230", "s"),
         "polinomio": ("#00b894", "^"), "lut_lineare": ("#f2a600", "D"),
         "un_punto": ("#ee7fac", "v"), "nominale": ("#008a17", "P"),
         "lut_kan_zero": ("#6a4ce2", "X")}
REGIONS = {"cal": "zona calibrata 15-30 °C", "out": "fuori zona"}
METRICS = {"mae": "MAE", "rmse": "RMSE", "max": "errore massimo"}


def per_sensor(rows, method, N, key):
    """Mean over campaigns and seeds for each sensor; failed runs excluded."""
    acc = defaultdict(list)
    for r in rows:
        if r["method"] == method and r["N"] == N and r["status"] == "ok":
            acc[r["sensor"]].append(r[key])
    return np.array([np.mean(acc[s]) for s in sorted(acc)])


def bootstrap_ci(v, rng, n):
    means = v[rng.integers(0, len(v), size=(n, len(v)))].mean(axis=1)
    return np.percentile(means, 2.5), np.percentile(means, 97.5)


def write_csv(path, rows):
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        for r in rows:
            w.writerow({k: f"{v:.6g}" if isinstance(v, (float, np.floating)) else v
                        for k, v in r.items()})


def main():
    cfg = json.loads((ROOT / "configs" / "ntc02.json").read_text())
    with (RES / "risultati.csv").open() as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["sensor"], r["N"], r["campaign"] = int(r["sensor"]), int(r["N"]), int(r["campaign"])
        for k in ("mae_cal", "rmse_cal", "max_cal", "mae_out", "rmse_out", "max_out"):
            r[k] = float(r[k])
    rng = np.random.default_rng(cfg["analysis"]["bootstrap_seed"])
    n_boot, thr, Ns = cfg["analysis"]["bootstrap_resamples"], cfg["analysis"]["useful_threshold_C"], cfg["N_values"]
    out = RES / "sintesi"
    out.mkdir(exist_ok=True)

    # Median, quartiles and mean with bootstrap interval over sensors
    summary = []
    for m in cfg["methods"]:
        for N in Ns:
            failed = sum(r["status"] != "ok" for r in rows if r["method"] == m and r["N"] == N)
            for reg in REGIONS:
                for met in METRICS:
                    v = per_sensor(rows, m, N, f"{met}_{reg}")
                    lo, hi = bootstrap_ci(v, rng, n_boot)
                    summary.append(dict(method=m, N=N, region=reg, metric=met, failed_runs=failed,
                                        median=np.median(v), q1=np.percentile(v, 25),
                                        q3=np.percentile(v, 75), mean=v.mean(), ci_lo=lo, ci_hi=hi))
    write_csv(out / "sintesi.csv", summary)

    # Protocol criterion: MAE in the calibrated zone, LUT-KAN against each method
    comp = []
    for N in Ns:
        ref = per_sensor(rows, "lut_kan", N, "mae_cal")
        for m in cfg["methods"]:
            if m != "lut_kan":
                d = per_sensor(rows, m, N, "mae_cal") - ref
                lo, hi = bootstrap_ci(d, rng, n_boot)
                comp.append(dict(N=N, method=m, mean_diff=d.mean(), ci_lo=lo, ci_hi=hi,
                                 sensors_lut_kan_better=int((d > 0).sum()),
                                 lut_kan_useful="si" if d.mean() >= thr and lo > 0 else "no"))
    write_csv(out / "confronti_appaiati.csv", comp)

    # Variability of MAE in the zone: between sensors, campaigns and seeds
    var = []
    for m in cfg["methods"]:
        for N in Ns:
            cell = defaultdict(list)
            for r in rows:
                if r["method"] == m and r["N"] == N and r["status"] == "ok":
                    cell[(r["sensor"], r["campaign"])].append(r["mae_cal"])
            camp = defaultdict(list)
            for (s, _), v in cell.items():
                camp[s].append(np.mean(v))
            seed_sd = [np.std(v, ddof=1) for v in cell.values() if len(v) > 1]
            var.append(dict(method=m, N=N,
                            sd_sensors=np.std([np.mean(v) for v in camp.values()], ddof=1),
                            sd_campaigns=np.mean([np.std(v, ddof=1) for v in camp.values()]),
                            sd_seeds=np.mean(seed_sd) if seed_sd else ""))
    write_csv(out / "variabilita.csv", var)

    # Figure: MAE, RMSE and maximum error against N, inside and outside the zone
    fig, axes = plt.subplots(2, 3, figsize=(12, 7.2), sharex=True)
    for i, reg in enumerate(REGIONS):
        for j, met in enumerate(METRICS):
            ax = axes[i, j]
            for m in cfg["methods"]:
                s = sorted((r for r in summary if r["method"] == m and r["region"] == reg
                            and r["metric"] == met), key=lambda r: r["N"])
                c, mk = STYLE[m]
                ax.fill_between(Ns, [r["q1"] for r in s], [r["q3"] for r in s], color=c,
                                alpha=0.12, linewidth=0)
                ax.plot(Ns, [r["median"] for r in s], color=c, marker=mk, markersize=6,
                        linewidth=2, markeredgecolor="white", label=LABELS[m])
            ax.set_xscale("log"); ax.set_yscale("log")
            ax.minorticks_off()
            ax.set_xticks(Ns); ax.set_xticklabels([str(n) for n in Ns])
            ax.yaxis.set_major_locator(matplotlib.ticker.LogLocator(subs=(1, 2, 5)))
            ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:g}"))
            ax.set_title(f"{METRICS[met]}, {REGIONS[reg]}", fontsize=9)
            ax.grid(True, color="#e4e4e4", linewidth=0.6)
            for side in ("top", "right"):
                ax.spines[side].set_visible(False)
            if j == 0:
                ax.set_ylabel("errore (°C)", fontsize=9)
            if i == 1:
                ax.set_xlabel("punti di calibrazione N", fontsize=9)
    h, l = axes[0, 0].get_legend_handles_labels()
    fig.legend(h, l, loc="lower center", ncol=4, frameon=False, fontsize=9)
    fig.suptitle("Errore sui 20 sensori: mediana e quartili (media su campagne e seed)", fontsize=11)
    fig.tight_layout(rect=(0, 0.07, 1, 0.96))
    fig.savefig(out / "metriche.png", dpi=160)
    print(f"Sintesi, confronti, variabilità e grafico in {out}")


if __name__ == "__main__":
    main()
