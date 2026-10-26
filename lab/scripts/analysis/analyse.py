"""Point d'entrée de l'analyse statistique du benchmark TLS 1.3."""
from __future__ import annotations

import argparse
import platform
from pathlib import Path

import stats as stats_mod
from common import load_csv


def check() -> None:
    import numpy
    import pandas
    import scipy
    import statsmodels

    print(f"python      : {platform.python_version()}")
    print(f"numpy       : {numpy.__version__}")
    print(f"scipy       : {scipy.__version__}")
    print(f"pandas      : {pandas.__version__}")
    print(f"statsmodels : {statsmodels.__version__}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Analyse statistique du benchmark TLS 1.3"
    )
    parser.add_argument("--data", default="/data/benchmark_results.csv")
    parser.add_argument("--out", default="/out")
    parser.add_argument(
        "--subset",
        type=int,
        default=0,
        help="1 = ne traiter que la cellule 0/0 (développement rapide)",
    )
    parser.add_argument("--check", action="store_true", help="affiche les versions et sort")
    args = parser.parse_args()

    if args.check:
        check()
        return 0

    data = Path(args.data)
    if not data.is_file():
        print(f"[analyse] fichier introuvable : {data}")
        return 1

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    df = load_csv(data)
    if args.subset:
        df = df[
            (df["egress_delay_ms"] == 0) & (df["egress_loss_pct"] == 0)
        ]
        print(f"[analyse] mode sous-ensemble (n = {len(df)})")

    stats_mod.run(df, out)
    print(f"[analyse] {out / 'tests_statistiques.csv'} ecrit")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
