"""Chargement et statistiques descriptives du benchmark TLS 1.3."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats as sst

ALGOS = ["X25519", "X25519MLKEM768"]
ALGO_LABELS = {"X25519": "X25519 (classique)", "X25519MLKEM768": "X25519MLKEM768 (hybride)"}

PHASES = ["tcp_handshake_ms", "tls_handshake_ms", "tls_to_app_ms", "app_response_ms"]
DELAYS = [0, 20, 50, 100]
LOSSES = [0, 1, 2, 5, 10]

MEM_METRIC = "client_maxrss_kb"
CPU_METRICS = ["client_cpu_user_ms", "client_cpu_sys_ms"]
RESOURCE_METRICS = [MEM_METRIC] + CPU_METRICS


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
    for c in PHASES + ["e2e_ms"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    for c in RESOURCE_METRICS:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    df["algorithm"] = df["algorithm"].astype(str)
    df["status"] = df["status"].astype(str)
    return df


def valid(df: pd.DataFrame) -> pd.DataFrame:
    return df[df["status"] == "ok"].dropna(subset=["e2e_ms"]).reset_index(drop=True)


def summary(series: pd.Series) -> dict[str, float]:
    """Statistiques descriptives d'une série (NaN-safe)."""
    s = series.dropna().to_numpy(dtype=float)
    n = len(s)
    if n == 0:
        return {"n": 0, "mean": np.nan, "median": np.nan, "std": np.nan,
                "se": np.nan, "ci95_lo": np.nan, "ci95_hi": np.nan, "iqr": np.nan}
    mean = float(np.mean(s))
    std = float(np.std(s, ddof=1)) if n > 1 else 0.0
    se = std / np.sqrt(n)
    # Serie constante (se == 0) : IC degenere, t.interval(scale=0) avertit.
    if se == 0:
        lo = hi = mean
    else:
        lo, hi = sst.t.interval(0.95, max(n - 1, 1), loc=mean, scale=se)
    q1, q3 = np.percentile(s, [25, 75])
    return {
        "n": n, "mean": mean, "median": float(np.median(s)), "std": std,
        "se": se, "ci95_lo": float(lo), "ci95_hi": float(hi),
        "iqr": float(q3 - q1),
    }


def paired_cohens_d(a: np.ndarray, b: np.ndarray) -> float:
    """d de Cohen pour données appariées : mean(diff) / std(diff)."""
    d = np.asarray(a, dtype=float) - np.asarray(b, dtype=float)
    if d.size == 0 or np.std(d, ddof=1) == 0:
        return np.nan if d.size == 0 else 0.0
    return float(np.mean(d) / np.std(d, ddof=1))


def merge_by_run(df: pd.DataFrame, delay: int, loss: int) -> pd.DataFrame:
    """Fusionne les deux algorithmes par run_id pour une cellule (delay, loss)."""
    a = valid(df[(df["egress_delay_ms"] == delay) & (df["egress_loss_pct"] == loss)])
    p = a.pivot_table(index="run_id", columns="algorithm", values="e2e_ms", aggfunc="first")
    mask = p["X25519"].notna() & p["X25519MLKEM768"].notna()
    return p[mask]


def conditions(df: pd.DataFrame) -> pd.DataFrame:
    """Liste des (delay, loss) effectivement présentes dans les données."""
    cols = df[["egress_delay_ms", "egress_loss_pct"]].drop_duplicates()
    return cols.sort_values(["egress_delay_ms", "egress_loss_pct"]).reset_index(drop=True)