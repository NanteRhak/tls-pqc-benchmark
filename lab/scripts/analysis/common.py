"""Chargement et statistiques descriptives du benchmark TLS 1.3."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ALGOS = ["X25519", "X25519MLKEM768"]
PHASES = ["tcp_handshake_ms", "tls_handshake_ms", "tls_to_app_ms", "app_response_ms"]
METRICS = PHASES + ["e2e_ms"]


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
    for c in METRICS:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["algorithm"] = df["algorithm"].astype(str)
    df["status"] = df["status"].astype(str)
    return df


def valid(df: pd.DataFrame) -> pd.DataFrame:
    return df[df["status"] == "ok"].copy()


def paired_cohens_d(a: np.ndarray, b: np.ndarray) -> float:
    """d de Cohen pour données appariées : mean(diff) / std(diff)."""
    d = np.asarray(a, dtype=float) - np.asarray(b, dtype=float)
    if d.size == 0:
        return np.nan
    std = np.std(d, ddof=1) if d.size > 1 else 0.0
    if std == 0:
        return 0.0
    return float(np.mean(d) / std)


def conditions(df: pd.DataFrame) -> pd.DataFrame:
    """Liste des (delay, loss) effectivement présentes dans les données."""
    cols = df[["egress_delay_ms", "egress_loss_pct"]].drop_duplicates()
    return cols.sort_values(["egress_delay_ms", "egress_loss_pct"]).reset_index(drop=True)
