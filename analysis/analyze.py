#!/usr/bin/env python3
"""Analyse de la campagne CDC v1.1-réduite.

Lit data/raw/results.csv, produit statistiques descriptives, Delta apparié,
IC bootstrap, IC Wilson, taux de réussite, et figures minimales.
Dépendances hors mesure uniquement : pandas, scipy, numpy, matplotlib.
Fonctionne en dégradé (stdlib seul) si absentes.
"""
import csv
import json
import math
import os
import sys
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CSV = os.path.join(ROOT, "data", "raw", "results.csv")
OUT = os.path.join(ROOT, "analysis", "out")
MID_ABS = 5.0  # ms (CDC §2.4)

try:
    import pandas as pd
    import numpy as np
    from scipy import stats
    HAS_PD = True
except ImportError:
    HAS_PD = False
    print("pandas/scipy indisponibles: analyse minimale (stdlib seul)", file=sys.stderr)

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    HAS_MPL = True
except ImportError:
    HAS_MPL = False


def load():
    rows = []
    with open(CSV, newline="") as f:
        for row in csv.DictReader(f):
            rows.append(row)
    return rows


def to_ms(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def bootstrap_ci(values, alpha=0.05, seed=42, n_iter=2000):
    """IC percentile bootstrap de la médiane."""
    values = [v for v in values if v is not None]
    if not values:
        return None, None, None
    rng = np.random.default_rng(seed) if HAS_PD else None
    meds = []
    for _ in range(n_iter):
        if HAS_PD:
            sample = rng.choice(values, size=len(values), replace=True)
        else:
            import random
            random.seed(seed + _)
            sample = [random.choice(values) for _ in values]
        meds.append(sorted(sample)[len(sample) // 2])
    meds.sort()
    lo = meds[int((alpha / 2) * n_iter)]
    hi = meds[int((1 - alpha / 2) * n_iter)]
    return float(np.median(values)), lo, hi


def wilson_ci(successes, trials, alpha=0.05):
    if trials == 0:
        return None, None, None
    z = 1.959963984540054  # 95%
    p = successes / trials
    denom = 1 + z ** 2 / trials
    centre = (p + z ** 2 / (2 * trials)) / denom
    half = (z / denom) * math.sqrt(p * (1 - p) / trials + z ** 2 / (4 * trials ** 2))
    return centre - half, p, centre + half


def main():
    if not os.path.exists(CSV):
        print(f"CSV introuvable: {CSV} (faites d'abord make campaign)", file=sys.stderr)
        return 1
    os.makedirs(OUT, exist_ok=True)
    rows = load()
    measure = [r for r in rows if r["phase"] == "measure"]

    print(f"Total runs: {len(rows)}, measure: {len(measure)}")

    if HAS_PD:
        df = pd.DataFrame(measure)
        df["d_hs_ms"] = pd.to_numeric(df["d_hs_ms"], errors="coerce")
        df["status_ok"] = df["status"] == "ok"

        print("\n--- Descriptives d_hs_ms par (algo, scenario) ---")
        g = df.groupby(["algo", "scenario"])["d_hs_ms"]
        desc = g.agg(["count", "median", "mean", "std"])
        print(desc.to_string())

        print("\n--- Delta apparie (hybride - classique) par scenario ---")
        for scen in ["S0", "S1", "S3"]:
            sub = df[(df["scenario"] == scen)]
            pivot = sub.pivot_table(index="block_id", columns="algo", values="d_hs_ms")
            pivot = pivot.dropna()
            if pivot.empty:
                print(f"{scen}: pas de blocs appaires valides")
                continue
            delta = pivot["x25519mlkem768"] - pivot["x25519"]
            med, lo, hi = bootstrap_ci(delta.tolist())
            print(f"{scen}: n={len(delta)} mediane_delta={med:.3f}ms IC95=[{lo:.3f},{hi:.3f}]")
            mid = max(MID_ABS, abs(df[df["algo"] == "x25519"]["d_hs_ms"].median() * 0.10) if not df[df["algo"] == "x25519"].empty else MID_ABS)
            print(f"   MID={mid:.3f}ms | depasse MID: {abs(med) > mid}")

        print("\n--- Taux de réussite avec IC Wilson ---")
        for scen in ["S0", "S1", "S3"]:
            for algo in ["x25519", "x25519mlkem768"]:
                sub = df[(df["scenario"] == scen) & (df["algo"] == algo)]
                n = len(sub)
                ok = int(sub["status_ok"].sum())
                lo, p, hi = wilson_ci(ok, n)
                print(f"{scen} {algo}: {ok}/{n} = {p*100:.1f}% IC95=[{lo*100 if lo else 0:.1f},{hi*100 if hi else 0:.1f}]%")

        if HAS_MPL:
            print("\n--- Figures ---")
            # ECDF par scenario pour x25519
            plt.figure()
            for scen in ["S0", "S1", "S3"]:
                vals = sorted(df[(df["scenario"] == scen) & (df["algo"] == "x25519")]["d_hs_ms"].dropna())
                if vals:
                    y = np.arange(1, len(vals) + 1) / len(vals)
                    plt.plot(vals, y, label=scen)
            plt.xlabel("D_hs (ms)"); plt.ylabel("ECDF"); plt.title("ECDF X25519")
            plt.legend(); plt.grid(True, alpha=0.3)
            plt.savefig(os.path.join(OUT, "ecdf_x25519.png"), dpi=150)
            plt.close()

            # Boîtes des deltas
            plt.figure()
            deltas = []
            labels = []
            for scen in ["S0", "S1", "S3"]:
                sub = df[(df["scenario"] == scen)]
                pivot = sub.pivot_table(index="block_id", columns="algo", values="d_hs_ms").dropna()
                if not pivot.empty:
                    deltas.append((pivot["x25519mlkem768"] - pivot["x25519"]).tolist())
                    labels.append(scen)
            if deltas:
                plt.boxplot(deltas, labels=labels)
                plt.axhline(0, color="red", linestyle="--")
                plt.ylabel("Delta d_hs (ms)"); plt.title("Delta appaire hybride - classique")
                plt.grid(True, alpha=0.3)
                plt.savefig(os.path.join(OUT, "box_delta.png"), dpi=150)
                plt.close()
            print("Figures ecries dans", OUT)

    else:
        print("Analyse minimale: colonnes presentes dans le CSV, voir journal des ecarts.")

    print("\nAnalyse terminee. Sorties:", OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
