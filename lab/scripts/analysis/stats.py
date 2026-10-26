"""Paired statistical tests for the TLS 1.3 benchmark."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats as sst
from statsmodels.stats.multitest import multipletests

from common import (
    BASELINE,
    HYBRID,
    METRICS,
    OUTPUT_FILE,
    conditions,
    paired_cohens_d,
    successful,
)

OUTPUT_COLUMNS = [
    "test", "algorithm_a", "algorithm_b",
    "egress_delay_ms", "egress_loss_pct", "metric",
    "n_pairs",
    "mean_x25519_ms", "mean_x25519mlkem768_ms",
    "mean_delta_ms", "median_delta_ms", "std_delta_ms",
    "ci95_delta_lo_ms", "ci95_delta_hi_ms",
    "t_stat", "df", "p_value_raw", "p_value_fdr_bh",
    "significant_fdr_0_05", "cohen_d_paired",
]


def build_paired_tests(df: pd.DataFrame, out: Path) -> int:
    """Run paired hybrid-vs-classical tests for every cell and metric."""
    rows = []
    data = successful(df)

    for _, (delay, loss) in conditions(df).iterrows():
        cell = data[
            (data["egress_delay_ms"] == delay)
            & (data["egress_loss_pct"] == loss)
        ]
        for metric in METRICS:
            pivot = cell.pivot_table(
                index="run_id", columns="algorithm", values=metric, aggfunc="first"
            )
            if not {BASELINE, HYBRID}.issubset(pivot.columns):
                continue
            sub = pivot[[BASELINE, HYBRID]].dropna()
            n_pairs = len(sub)
            if n_pairs < 2:
                continue

            baseline = sub[BASELINE].to_numpy(dtype=float)
            hybrid = sub[HYBRID].to_numpy(dtype=float)
            delta = hybrid - baseline

            t_stat, p_raw = sst.ttest_rel(hybrid, baseline)
            dfree = n_pairs - 1
            mean_delta = float(np.mean(delta))
            std_delta = float(np.std(delta, ddof=1))
            se_delta = std_delta / np.sqrt(n_pairs)
            if np.isfinite(se_delta) and se_delta > 0:
                ci_lo, ci_hi = sst.t.interval(
                    0.95, dfree, loc=mean_delta, scale=se_delta
                )
            elif np.isfinite(mean_delta):
                ci_lo = ci_hi = mean_delta
            else:
                ci_lo = ci_hi = np.nan

            rows.append({
                "test": "student_t_paired",
                "algorithm_a": BASELINE,
                "algorithm_b": HYBRID,
                "egress_delay_ms": int(delay),
                "egress_loss_pct": int(loss),
                "metric": metric,
                "n_pairs": n_pairs,
                "mean_x25519_ms": float(np.mean(baseline)),
                "mean_x25519mlkem768_ms": float(np.mean(hybrid)),
                "mean_delta_ms": mean_delta,
                "median_delta_ms": float(np.median(delta)),
                "std_delta_ms": std_delta,
                "ci95_delta_lo_ms": float(ci_lo),
                "ci95_delta_hi_ms": float(ci_hi),
                "t_stat": float(t_stat),
                "df": dfree,
                "p_value_raw": float(p_raw),
                "p_value_fdr_bh": np.nan,
                "significant_fdr_0_05": False,
                "cohen_d_paired": paired_cohens_d(hybrid, baseline),
            })

    res = pd.DataFrame(rows, columns=OUTPUT_COLUMNS)
    if len(res):
        p_values = res["p_value_raw"].to_numpy(dtype=float)
        fdr = np.full_like(p_values, np.nan)
        finite = np.isfinite(p_values)
        if finite.any():
            fdr[finite] = multipletests(p_values[finite], method="fdr_bh")[1]
        res["p_value_fdr_bh"] = fdr
        res["significant_fdr_0_05"] = np.isfinite(fdr) & (fdr < 0.05)

    res.to_csv(out / OUTPUT_FILE, index=False)
    return len(res)
