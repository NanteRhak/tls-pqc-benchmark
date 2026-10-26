"""TLS 1.3 benchmark CSV loading and shared statistics helpers."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

BASELINE = "X25519"
HYBRID = "X25519MLKEM768"
PHASES = ["tcp_handshake_ms", "tls_handshake_ms", "tls_to_app_ms", "app_response_ms"]
METRICS = PHASES + ["e2e_ms"]
OUTPUT_FILE = "tests_statistics.csv"


def load_csv(path: str | Path) -> pd.DataFrame:
    df = pd.read_csv(
        path,
        dtype={
            "timestamp": "int64",
            "run_id": "int64",
            "algorithm": "category",
            "egress_delay_ms": "int64",
            "egress_loss_pct": "int64",
            "status": "category",
            "client_exit": "int64",
        },
    )
    for column in METRICS:
        df[column] = pd.to_numeric(df[column], errors="coerce")
    df["algorithm"] = df["algorithm"].astype(str)
    df["status"] = df["status"].astype(str)
    return df


def successful(df: pd.DataFrame) -> pd.DataFrame:
    return df[df["status"] == "ok"].copy()


def paired_cohens_d(hybrid: np.ndarray, baseline: np.ndarray) -> float:
    """Return paired Cohen's d: mean(difference) / std(difference)."""
    difference = np.asarray(hybrid, dtype=float) - np.asarray(baseline, dtype=float)
    if difference.size == 0:
        return np.nan
    std = np.std(difference, ddof=1) if difference.size > 1 else 0.0
    if std == 0:
        return 0.0
    return float(np.mean(difference) / std)


def conditions(df: pd.DataFrame) -> pd.DataFrame:
    """Return the distinct (delay, loss) cells present in the data."""
    return (
        df[["egress_delay_ms", "egress_loss_pct"]]
        .drop_duplicates()
        .sort_values(["egress_delay_ms", "egress_loss_pct"])
        .reset_index(drop=True)
    )
