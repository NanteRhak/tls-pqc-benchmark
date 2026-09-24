"""Tests statistiques et modeles OLS pour le benchmark TLS 1.3."""
from __future__ import annotations

import io
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats as sst
from statsmodels.formula.api import ols
from statsmodels.stats.multitest import multipletests

from common import (ALGOS, PHASES, MEM_METRIC, CPU_METRICS, RESOURCE_METRICS,
                    conditions, merge_by_run, paired_cohens_d, summary, valid)


def _has_resource(df):
    return all(c in df.columns for c in RESOURCE_METRICS)


def build_resume(df: pd.DataFrame, out: Path) -> None:
    """Resume par (algo, delay, loss) pour e2e_ms, tls_handshake_ms et ressources."""
    rows = []
    v = valid(df)
    has_res = _has_resource(df)
    for (algo, delay, loss), g in v.groupby(["algorithm", "egress_delay_ms", "egress_loss_pct"]):
        e2e = summary(g["e2e_ms"])
        tls = summary(g["tls_handshake_ms"])
        row = {
            "algorithm": algo, "egress_delay_ms": delay, "egress_loss_pct": loss,
            "n": int(e2e["n"]),
            "e2e_mean_ms": e2e["mean"], "e2e_median_ms": e2e["median"],
            "e2e_std_ms": e2e["std"], "e2e_se_ms": e2e["se"],
            "e2e_ci95_lo_ms": e2e["ci95_lo"], "e2e_ci95_hi_ms": e2e["ci95_hi"],
            "e2e_iqr_ms": e2e["iqr"],
            "tls_handshake_mean_ms": tls["mean"], "tls_handshake_median_ms": tls["median"],
            "tls_handshake_std_ms": tls["std"],
        }
        if has_res:
            mem = summary(g[MEM_METRIC])
            row["mem_mean_kb"] = mem["mean"]
            row["mem_median_kb"] = mem["median"]
            row["mem_std_kb"] = mem["std"]
            for cpu_m in CPU_METRICS:
                cs = summary(g[cpu_m])
                row[f"{cpu_m}_mean"] = cs["mean"]
                row[f"{cpu_m}_median"] = cs["median"]
        rows.append(row)
    pd.DataFrame(rows).sort_values(
        ["egress_delay_ms", "egress_loss_pct", "algorithm"]
    ).to_csv(out / "resume_conditions.csv", index=False)
    print(f"[stats] resume_conditions.csv ecrit ({len(rows)} lignes)")


def build_resource_resume(df: pd.DataFrame, out: Path) -> None:
    """Resume agrege par algorithme : metriques ressource (memoire, CPU)."""
    if not _has_resource(df):
        print("[stats] metriques ressource absentes, resume_ressources.csv ignore")
        return
    rows = []
    v = valid(df)
    for algo, g in v.groupby("algorithm"):
        mem = summary(g[MEM_METRIC])
        row = {
            "algorithm": algo,
            "n_runs": int(mem["n"]),
            "mem_mean_kb": mem["mean"], "mem_median_kb": mem["median"],
            "mem_std_kb": mem["std"], "mem_se_kb": mem["se"],
            "mem_ci95_lo_kb": mem["ci95_lo"], "mem_ci95_hi_kb": mem["ci95_hi"],
        }
        for cpu_m in CPU_METRICS:
            cs = summary(g[cpu_m])
            row[f"{cpu_m}_mean"] = cs["mean"]
            row[f"{cpu_m}_median"] = cs["median"]
            row[f"{cpu_m}_std"] = cs["std"]
            row[f"{cpu_m}_ci95_lo"] = cs["ci95_lo"]
            row[f"{cpu_m}_ci95_hi"] = cs["ci95_hi"]
        rows.append(row)
    pd.DataFrame(rows).to_csv(out / "resume_ressources.csv", index=False)
    print(f"[stats] resume_ressources.csv ecrit ({len(rows)} lignes)")


def build_paired_tests(df: pd.DataFrame, out: Path) -> None:
    """Tests apparies hybride - classique sur e2e_ms, tls_handshake_ms et metriques ressource."""
    rows = []
    all_metrics = ["e2e_ms", "tls_handshake_ms"]
    if _has_resource(df):
        all_metrics += RESOURCE_METRICS
    for _, (delay, loss) in conditions(df).iterrows():
        for metric in all_metrics:
            a = valid(df[(df["egress_delay_ms"] == delay) & (df["egress_loss_pct"] == loss)])
            p = a.pivot_table(index="run_id", columns="algorithm", values=metric, aggfunc="first")
            if "X25519" not in p.columns or "X25519MLKEM768" not in p.columns:
                continue
            sub = p[["X25519", "X25519MLKEM768"]].dropna()
            if len(sub) < 3:
                continue
            delta = sub["X25519MLKEM768"].to_numpy() - sub["X25519"].to_numpy()
            sd_delta = float(np.std(delta, ddof=1))
            if sd_delta == 0:
                # Deltas tous identiques : tests apparies degeneres (p ex. CPU tout a 0).
                t_stat, p_val, w_stat, w_pval = 0.0, 1.0, 0.0, 1.0
            else:
                t_stat, p_val = sst.ttest_rel(sub["X25519MLKEM768"], sub["X25519"])
                w_stat, w_pval = sst.wilcoxon(sub["X25519MLKEM768"], sub["X25519"])
            rows.append({
                "egress_delay_ms": delay, "egress_loss_pct": loss, "metric": metric,
                "n_paires": int(len(sub)),
                "mean_delta": float(np.mean(delta)),
                "median_delta": float(np.median(delta)),
                "std_delta": float(np.std(delta, ddof=1)),
                "t_stat": float(t_stat), "p_t": float(p_val),
                "wilcoxon_stat": float(w_stat), "p_wilcoxon": float(w_pval),
                "cohen_d": paired_cohens_d(sub["X25519MLKEM768"], sub["X25519"]),
            })
    res = pd.DataFrame(rows)
    if len(res):
        for col in ["p_t", "p_wilcoxon"]:
            res[f"{col}_fdr"] = multipletests(res[col], method="fdr_bh")[1]
            res[f"{col}_bonf"] = multipletests(res[col], method="bonferroni")[1]
    res.to_csv(out / "tests_appariees.csv", index=False)
    print(f"[stats] tests_appariees.csv ecrit ({len(res)} lignes)")


def build_regressions(df: pd.DataFrame, out: Path) -> None:
    """Deux modeles OLS design-aware, resultats en texte."""
    v = valid(df)
    buf = io.StringIO()
    buf.write("Benchmark TLS 1.3 - Regressions OLS (e2e_ms)\n")
    buf.write("=" * 72 + "\n\n")

    d0 = v[v["egress_loss_pct"] == 0].copy()
    if d0["egress_delay_ms"].nunique() < 2:
        buf.write("Modele 1 (delay, perte = 0)\n")
        buf.write("  ignore : une seule valeur de delai dans les donnees "
                  f"({d0['egress_delay_ms'].unique().tolist()})\n\n")
    else:
        m1 = ols("e2e_ms ~ C(algorithm) + egress_delay_ms + C(algorithm):egress_delay_ms", d0).fit()
        buf.write("Modele 1 (delay, perte = 0)\n")
        buf.write(f"  n = {int(m1.nobs)}, R2 = {m1.rsquared:.4f}, adj R2 = {m1.rsquared_adj:.4f}\n\n")
        buf.write(str(m1.summary()))
    buf.write("\n" + "=" * 72 + "\n\n")

    l100 = v[v["egress_delay_ms"] == 100].copy()
    if l100["egress_loss_pct"].nunique() < 2:
        buf.write("Modele 2 (perte, delay = 100 ms)\n")
        buf.write("  ignore : une seule valeur de perte dans les donnees "
                  f"({l100['egress_loss_pct'].unique().tolist()})\n\n")
    else:
        m2 = ols("e2e_ms ~ C(algorithm) + egress_loss_pct + C(algorithm):egress_loss_pct", l100).fit()
        buf.write("Modele 2 (perte, delay = 100 ms)\n")
        buf.write(f"  n = {int(m2.nobs)}, R2 = {m2.rsquared:.4f}, adj R2 = {m2.rsquared_adj:.4f}\n\n")
        buf.write(str(m2.summary()))
    buf.write("\n" + "=" * 72 + "\n\n")

    (out / "regressions.txt").write_text(buf.getvalue(), encoding="utf-8")
    print("[stats] regressions.txt ecrit")


def phase_decomposition(df: pd.DataFrame, out: Path) -> None:
    """Moyennes par phase pour les conditions 0/0 et 100/0 — appui des figures."""
    v = valid(df)
    rows = []
    for (algo, delay, loss), g in v.groupby(["algorithm", "egress_delay_ms", "egress_loss_pct"]):
        if not len(g):
            continue
        row = {"algorithm": algo, "egress_delay_ms": delay, "egress_loss_pct": loss}
        for ph in PHASES:
            row[ph] = float(g[ph].mean())
        row["e2e_mean_ms"] = float(g["e2e_ms"].mean())
        rows.append(row)
    pd.DataFrame(rows).to_csv(out / "phases_decomp.csv", index=False)
    print(f"[stats] phases_decomp.csv ecrit ({len(rows)} lignes)")


def run(df: pd.DataFrame, out: Path) -> None:
    build_resume(df, out)
    build_resource_resume(df, out)
    build_paired_tests(df, out)
    build_regressions(df, out)
    phase_decomposition(df, out)
