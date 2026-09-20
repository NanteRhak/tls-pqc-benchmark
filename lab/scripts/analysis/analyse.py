"""Point d'entrée du pipeline d'analyse (stats puis figures) en conteneur."""
from __future__ import annotations

import argparse
import platform
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

from common import load_csv, valid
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

    def fmt(d, l, metric, col):
        row = t_e2e[(t_e2e["egress_delay_ms"] == d) & (t_e2e["egress_loss_pct"] == l)] if metric == "e2e" \
            else t_tls[(t_tls["egress_delay_ms"] == d) & (t_tls["egress_loss_pct"] == l)]
        if not len(row):
            return "-"
        r = row.iloc[0]
        star = "*" if r.get("p_t_fdr", 1) < 0.05 else ""
        return f"{r['mean_delta_ms']:.2f} ms ({r['cohen_d']:+.2f}){star}"

    v = valid(df)
    body = f"""# Analyse statistique - benchmark TLS 1.3

| Colonne          | Valeur |
|---|---|
| Communication | X25519 vs X25519MLKEM768 (TLS 1.3, OpenSSL 3.5.8 natif) |
| Échantillon | {len(v)} runs valides sur {len(df)} ({len(df)-len(v)} rejetés) |
| Plan | 2 algos × 12 conditions × 30 répétitions |
| Fichier | `raw_data/benchmark_results_verified.csv` |

## Deltas appariés (hybride − classique)

Δ moyenne sur `e2e_ms` (cohen d), `*` = significatif après FDR :

| Condition | Δ e2e_ms | Δ tls_handshake_ms |
|---|---|---|
| 0/0   | {fmt(0, 0, "e2e", "")}  | {fmt(0, 0, "tls", "")} |
| 20/0  | {fmt(20, 0, "e2e", "")} | {fmt(20, 0, "tls", "")} |
| 50/0  | {fmt(50, 0, "e2e", "")} | {fmt(50, 0, "tls", "")} |
| 100/0 | {fmt(100, 0, "e2e", "")}| {fmt(100, 0, "tls", "")} |
| 100/10| {fmt(100, 10, "e2e", "")}| {fmt(100, 10, "tls", "")} |

Détail complet : `tests_appariees.csv` (t, Wilcoxon, FDR, Bonferroni, d de Cohen) et
`regressions.txt` (OLS : modèle délai à perte=0, modèle perte à délai=100).

## Index des figures

1. `fig1_violin_e2e` — distribution de e2e_ms par algorithme, délai en panneaux, perte en abscisse.
2. `fig2_delta_apparie` — différence appariée hybride − classique (± IC95), significativité FDR.
3. `fig3_delai_e2e` — e2e_ms vs délai (perte 0) avec référence théorique 2D + c.
4. `fig4_perte_e2e` — e2e_ms vs perte à délai 100 et 50 ms.
5. `fig5_phases` — répartition temporelle par phase (TCP, TLS, requête, réponse).
6. `fig6_ecdf_tls_handshake` — ECDF de la durée du handshake (signature crypto) à 0/0.
7. `fig7_sanity` — étalonnage : tls_to_app ≈ D et e2e ≈ 2D.
8. `fig8_dispersion` — dispersion vs moyenne par condition (hétéroscédasticité).

## Reproductibilité

`environ.txt` (versions Python + pip freeze). Image : `localhost/lab-analysis:latest`,
script : `run_analysis.sh`, données figées : `raw_data/benchmark_results_verified.csv`.
"""
    (out / "analyse.md").write_text(body, encoding="utf-8")
    print("[analyse] analyse.md ecrit")


def main() -> int:
    ap = argparse.ArgumentParser(description="Analyse statistique du benchmark TLS 1.3")
    ap.add_argument("--data", default="/data/benchmark_results.csv")
    ap.add_argument("--out", default="/out")
    ap.add_argument("--subset", type=int, default=0,
                    help="1 = ne traiter que la cellule 0/0 (développement rapide)")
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

    print("[analyse] pipeline terminé")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())