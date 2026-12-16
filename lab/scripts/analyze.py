#!/usr/bin/env python3
"""Median delta analysis: hybrid - classical per cell, plus Markdown report."""
from __future__ import annotations

import argparse
import csv
from pathlib import Path
from statistics import median

BASELINE = "X25519"
HYBRID = "X25519MLKEM768"
METRIC = "tls_handshake_ms"
OUTPUT_CSV = "analysis.csv"
OUTPUT_REPORT = "report.md"


def load_rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as fh:
        return list(csv.DictReader(fh))


def median_value(rows, delay, loss, algorithm):
    values = [
        float(r[METRIC])
        for r in rows
        if (
            r["egress_delay_ms"] == str(delay)
            and r["egress_loss_pct"] == str(loss)
            and r["algorithm"] == algorithm
            and r["status"] == "ok"
            and r.get(METRIC)
        )
    ]
    return median(values) if values else None


def build_report(data: Path, analysis_csv: Path, analysis_rows) -> str:
    lines = [
        "# TLS 1.3 Handshake Benchmark — X25519 vs X25519MLKEM768",
        "",
        "Comparison: median `tls_handshake_ms` per algorithm per cell; "
        "`delta = hybrid median - classical median` (X25519MLKEM768 - X25519) "
        "in milliseconds. No statistical analysis.",
        "",
        "## Run metadata",
        "",
    ]
    meta = data.parent / "run_meta.txt"
    if meta.is_file():
        lines += ["```text", meta.read_text().rstrip(), "```", ""]
    else:
        lines += ["_run_meta.txt not found_", ""]

    lines += [
        "## Results",
        "",
        f"- Benchmark CSV: `{data.name}` (in `lab/raw_data/`)",
        f"- Analysis CSV: `{analysis_csv.name}` (in `lab/analysis_out/`)",
        "",
        "## Median delta per cell",
        "",
        "| delay (ms) | loss (%) | x25519 median (ms) | x25519mlkem768 median (ms) | delta (ms) | status |",
        "|---|---|---|---|---|---|",
    ]
    for delay, loss, baseline, hybrid, delta, status in analysis_rows:
        lines.append(
            f"| {delay} | {loss} | {baseline} | {hybrid} | {delta} | {status} |"
        )
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="TLS 1.3 handshake median delta analysis")
    parser.add_argument("--data", default="/data/benchmark_results.csv")
    parser.add_argument("--out", default="/out")
    args = parser.parse_args()

    data = Path(args.data)
    if not data.is_file():
        print(f"[analyze] file not found: {data}")
        return 1

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    rows = load_rows(data)
    cells = sorted({(int(r["egress_delay_ms"]), int(r["egress_loss_pct"])) for r in rows})

    analysis_rows = []
    for delay, loss in cells:
        baseline = median_value(rows, delay, loss, BASELINE)
        hybrid = median_value(rows, delay, loss, HYBRID)
        if baseline is None or hybrid is None:
            analysis_rows.append([delay, loss, "", "", "", "missing"])
            continue
        analysis_rows.append([
            delay, loss,
            f"{baseline:.3f}", f"{hybrid:.3f}",
            f"{hybrid - baseline:.3f}", "ok",
        ])

    with (out / OUTPUT_CSV).open("w", newline="") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow([
            "egress_delay_ms", "egress_loss_pct",
            "x25519_median_ms", "x25519mlkem768_median_ms",
            "delta_ms", "status",
        ])
        writer.writerows(analysis_rows)

    report = build_report(data, out / OUTPUT_CSV, analysis_rows)
    (out / OUTPUT_REPORT).write_text(report)

    print(f"[analyze] wrote {out / OUTPUT_CSV}")
    print(f"[analyze] wrote {out / OUTPUT_REPORT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
