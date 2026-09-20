"""Tests statistiques et modèles OLS pour le benchmark TLS 1.3."""
from __future__ import annotations

import io
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats as sst
from statsmodels.formula.api import ols
from statsmodels.stats.multitest import multipletests

from common import ALGOS, PHASES, conditions, merge_by_run, paired_cohens_d, summary, valid


def build_resume(df: pd.DataFrame, out: Path) -> None:
    """Résumé par (algo, delay, loss) pour e2e_ms et tls_handshake_ms."""
    rows = []
    v = valid(df)
    for (algo, delay, loss), g in v.groupby(["algorithm", "egress_delay_ms", "egress_loss_pct"]):
        e2e = summary(g["e2e_ms"])
        tls = summary(g["tls_handshake_ms"])
        rows.append({
            "algorithm": algo, "egress_delay_ms": delay, "egress_loss_pct": loss,
            "n": int(e2e["n"]),
            "e2e_mean_ms": e2e["mean"], "e2e_median_ms": e2e["median"],
            "e2e_std_ms": e2e["std"], "e2e_se_ms": e2e["se"],
            "e2e_ci95_lo_ms": e2e["ci95_lo"], "e2e_ci95_hi_ms": e2e["ci95_hi"],
            "e2e_iqr_ms": e2e["iqr"],
            "tls_handshake_mean_ms": tls["mean"], "tls_handshake_median_ms": tls["median"],
            "tls_handshake_std_ms": tls["std"],
        })
    pd.DataFrame(rows).sort_values(
        ["egress_delay_ms", "egress_loss_pct", "algorithm"]
    ).to_csv(out / "resume_conditions.csv", index=False)
    print(f"[stats] resume_conditions.csv ecrit ({len(rows)} lignes)")


def build_paired_tests(df: pd.DataFrame, out: Path) -> None:
    """Tests appariés hybride - classique sur e2e_ms et tls_handshake_ms."""
    rows = []
    for _, (delay, loss) in conditions(df).iterrows():
        for metric in ["e2e_ms", "tls_handshake_ms"]:
            a = valid(df[(df["egress_delay_ms"] == delay) & (df["egress_loss_pct"] == loss)])
            p = a.pivot_table(index="run_id", columns="algorithm", values=metric, aggfunc="first")
            sub = p[["X25519", "X25519MLKEM768"]].dropna()
            if len(sub) < 3:
                continue
            delta = sub["X25519MLKEM768"].to_numpy() - sub["X25519"].to_numpy()
            t_stat, p_val = sst.ttest_rel(sub["X25519MLKEM768"], sub["X25519"])
            w_stat, w_pval = sst.wilcoxon(sub["X25519MLKEM768"], sub["X25519"])
            rows.append({
                "egress_delay_ms": delay, "egress_loss_pct": loss, "metric": metric,
                "n_paires": int(len(sub)),
                "mean_delta_ms": float(np.mean(delta)),
                "median_delta_ms": float(np.median(delta)),
                "std_delta_ms": float(np.std(delta, ddof=1)),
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
    """Deux modèles OLS design-aware, résultats en texte."""
    v = valid(df)
    buf = io.StringIO()
    buf.write("Benchmark TLS 1.3 - Regressions OLS (e2e_ms)\n")
    buf.write("=" * 72 + "\n\n")

    d0 = v[v["egress_loss_pct"] == 0].copy()
    m1 = ols("e2e_ms ~ C(algorithm) + egress_delay_ms + C(algorithm):egress_delay_ms", d0).fit()
    buf.write("Modele 1 (delay, perte = 0)\n")
    buf.write(f"  n = {int(m1.nobs)}, R2 = {m1.rsquared:.4f}, adj R2 = {m1.rsquared_adj:.4f}\n\n")
    buf.write(str(m1.summary()))
    buf.write("\n" + "=" * 72 + "\n\n")

    l100 = v[v["egress_delay_ms"] == 100].copy()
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
        row = {"algorithm": algo, "egress_delay_ms": delay, "egress_loss_pct": loss}
        for ph in PHASES:
            row[ph] = float(g[ph].mean())
        row["e2e_mean_ms"] = float(g["e2e_ms"].mean())
        rows.append(row)
    pd.DataFrame(rows).to_csv(out / "phases_decomp.csv", index=False)
    print(f"[stats] phases_decomp.csv ecrit ({len(rows)} lignes)")


def run(df: pd.DataFrame, out: Path) -> None:
    build_resume(df, out)
    build_paired_tests(df, out)
    build_regressions(df, out)
    phase_decomposition(df, out)