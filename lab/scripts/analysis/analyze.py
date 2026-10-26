"""Command-line entry point for the TLS 1.3 statistical analysis."""
from __future__ import annotations

import argparse
import platform
from pathlib import Path

import stats as stats_mod
from common import OUTPUT_FILE, load_csv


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
        description="TLS 1.3 benchmark statistical analysis"
    )
    parser.add_argument("--data", default="/data/benchmark_results.csv")
    parser.add_argument("--out", default="/out")
    parser.add_argument(
        "--subset",
        type=int,
        default=0,
        help="1 = only process the 0/0 cell (fast development)",
    )
    parser.add_argument("--check", action="store_true", help="print versions and exit")
    args = parser.parse_args()

    if args.check:
        check()
        return 0

    data = Path(args.data)
    if not data.is_file():
        print(f"[analyze] file not found: {data}")
        return 1

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    df = load_csv(data)
    if args.subset:
        df = df[
            (df["egress_delay_ms"] == 0) & (df["egress_loss_pct"] == 0)
        ]
        print(f"[analyze] subset mode (n = {len(df)})")

    count = stats_mod.build_paired_tests(df, out)
    print(f"[analyze] wrote {count} rows to {out / OUTPUT_FILE}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
