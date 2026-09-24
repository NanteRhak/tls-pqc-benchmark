"""Point d'entree du pipeline d'analyse (stats puis figures) en conteneur."""
from __future__ import annotations

import argparse
import platform
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

from common import load_csv, valid, MEM_METRIC, CPU_METRICS, RESOURCE_METRICS
import stats as stats_mod
import plots as plots_mod


def check() -> None:
    import numpy, scipy, matplotlib, pandas, statsmodels  # noqa: PLC0415
    print(f"python      : {platform.python_version()}")
    print(f"numpy       : {numpy.__version__}")
    print(f"scipy       : {scipy.__version__}")
    print(f"matplotlib  : {matplotlib.__version__}")
    print(f"pandas      : {pandas.__version__}")
    print(f"statsmodels : {statsmodels.__version__}")


def write_environ(out: Path) -> None:
    proc = subprocess.run([sys.executable, "-m", "pip", "freeze"],
                          capture_output=True, text=True)
    lines = [f"generated_at : {datetime.now().isoformat()}",
             f"python       : {platform.python_version()}",
             f"platform     : {platform.platform()}"]
    lines.append(proc.stdout if proc.returncode == 0 else "(pip freeze indisponible)")
    (out / "environ.txt").write_text("\n".join(lines), encoding="utf-8")
    print("[analyse] environ.txt ecrit")


def write_report(df: pd.DataFrame, out: Path) -> None:
    resume = pd.read_csv(out / "resume_conditions.csv")
    tests = pd.read_csv(out / "tests_appariees.csv")
    t_e2e = tests[tests["metric"] == "e2e_ms"].copy()
    t_tls = tests[tests["metric"] == "tls_handshake_ms"].copy()
    t_mem = tests[tests["metric"] == MEM_METRIC].copy() if MEM_METRIC in tests["metric"].values \
        else pd.DataFrame()
    has_res = MEM_METRIC in df.columns

    def fmt(d, l, metric, col):
        src = {"e2e": t_e2e, "tls": t_tls}.get(metric, t_e2e)
        row = src[(src["egress_delay_ms"] == d) & (src["egress_loss_pct"] == l)]
        if not len(row):
            return "-"
        r = row.iloc[0]
        star = "*" if r.get("p_t_fdr", 1) < 0.05 else ""
        return f"{r['mean_delta']:.2f} ms ({r['cohen_d']:+.2f}){star}"

    def fmt_res(metric):
        """Formate le delta memoire pour 0/0."""
        if not len(t_mem) or metric not in t_mem.columns:
            return "-"
        row = t_mem[(t_mem["egress_delay_ms"] == 0) & (t_mem["egress_loss_pct"] == 0)]
        if not len(row):
            row = t_mem.head(1)
        r = row.iloc[0]
        star = "*" if r.get("p_t_fdr", 1) < 0.05 else ""
        return f"{r['mean_delta']:.1f} Ko ({r['cohen_d']:+.2f}){star}"

    v = valid(df)
    n_rep = int(v.groupby(["algorithm", "egress_delay_ms", "egress_loss_pct"]).size().max()) \
        if len(v) else 0
    n_cells = int(v[["egress_delay_ms", "egress_loss_pct"]].drop_duplicates().shape[0])
    body = f"""# Analyse statistique - benchmark TLS 1.3

| Colonne          | Valeur |
|---|---|
| Communication | X25519 vs X25519MLKEM768 (TLS 1.3, OpenSSL 3.5.8 natif) |
| Echantillon | {len(v)} runs valides sur {len(df)} ({len(df)-len(v)} rejetes) |
| Plan | 2 algos x {n_cells} conditions x {n_rep} repetitions |
| Fichier | `raw_data/benchmark_results.csv` |

## Deltas apparies (hybride - classique)

Delta moyenne sur `e2e_ms` (cohen d), `*` = significatif apres FDR :

| Condition | Delta e2e_ms | Delta tls_handshake_ms |
|---|---|---|
| 0/0   | {fmt(0, 0, "e2e", "")}  | {fmt(0, 0, "tls", "")} |
| 20/0  | {fmt(20, 0, "e2e", "")} | {fmt(20, 0, "tls", "")} |
| 50/0  | {fmt(50, 0, "e2e", "")} | {fmt(50, 0, "tls", "")} |
| 100/0 | {fmt(100, 0, "e2e", "")}| {fmt(100, 0, "tls", "")} |
| 100/10| {fmt(100, 10, "e2e", "")}| {fmt(100, 10, "tls", "")} |

Detail complet : `tests_appariees.csv` (t, Wilcoxon, FDR, Bonferroni, d de Cohen) et
`regressions.txt` (OLS : modele delay a perte=0, modele perte a delay=100).

## Metriques de ressource (memoire et CPU client)

Delta apparie (hybride - classique) sur le pic RSS du processus `openssl s_client` :

| Condition | Delta client_maxrss_kb |
|---|---|
| 0/0 | {fmt_res(MEM_METRIC)} |

Interpretation : le processus s_client execute la negociation TLS 1.3 (y compris le
partage de cles X25519 ou ML-KEM-768 hybride). Le pic RSS reflete l'allocation
maximale du processus pendant cette negociation. Le delta (hybride - classique)
quantifie le surcout memoire du schema post-quantique.

Detail complet : `resume_ressources.csv` (resume agreg par algo) et
`tests_appariees.csv` (tests apparies, FDR).

## Index des figures

1. `fig1_violin_e2e` — distribution de e2e_ms par algorithme, delai en panneaux, perte en abscisse.
2. `fig2_delta_apparie` — difference appariee hybride - classique (+/- IC95), significativite FDR.
3. `fig3_delai_e2e` — e2e_ms vs delai (perte 0) avec reference theorique 2D + c.
4. `fig4_perte_e2e` — e2e_ms vs perte a delay 100 et 50 ms.
5. `fig5_phases` — repartition temporelle par phase (TCP, TLS, requete, reponse).
6. `fig6_ecdf_tls_handshake` — ECDF de la duree du handshake (signature crypto) a 0/0.
7. `fig7_sanity` — etalonnage : tls_to_app = D et e2e = 2D.
8. `fig8_dispersion` — dispersion vs moyenne par condition (heteroscedasticite).
9. `fig9_memoire` — pic RSS client par algo et par condition (boites a moustaches).
10. `fig10_delta_memoire` — delta apparie memoire client hybride - classique (+/- IC95).

## Reproductibilite

`environ.txt` (versions Python + pip freeze). Image : `localhost/lab-analysis:latest`,
script : `run_analysis.sh`, donnees figees : `raw_data/benchmark_results_verified.csv`.
"""
    (out / "analyse.md").write_text(body, encoding="utf-8")
    print("[analyse] analyse.md ecrit")


def main() -> int:
    ap = argparse.ArgumentParser(description="Analyse statistique du benchmark TLS 1.3")
    ap.add_argument("--data", default="/data/benchmark_results.csv")
    ap.add_argument("--out", default="/out")
    ap.add_argument("--subset", type=int, default=0,
                    help="1 = ne traiter que la cellule 0/0 (developpement rapide)")
    ap.add_argument("--check", action="store_true", help="affiche les versions et sort")
    ap.add_argument("--only-stats", action="store_true")
    ap.add_argument("--only-plots", action="store_true")
    args = ap.parse_args()

    if args.check:
        check()
        return 0

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    df = load_csv(args.data)
    if args.subset:
        df = df[(df["egress_delay_ms"] == 0) & (df["egress_loss_pct"] == 0)]
        print(f"[analyse] mode sous-ensemble (n = {len(df)})")

    if not args.only_plots:
        stats_mod.run(df, out)
        write_environ(out)

    tests = pd.read_csv(out / "tests_appariees.csv") if (out / "tests_appariees.csv").exists() \
        else pd.DataFrame(columns=["egress_delay_ms", "egress_loss_pct", "metric"])

    if not args.only_stats:
        plots_mod.run(df, tests, out)

    if not (args.only_stats or args.only_plots):
        write_report(df, out)

    print("[analyse] pipeline termine")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
