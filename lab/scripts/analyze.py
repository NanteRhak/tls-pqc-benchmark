#!/usr/bin/env python3
"""Delta analysis: hybrid - classical per cell and metric, plus Markdown report."""
from __future__ import annotations

import argparse
import csv
from pathlib import Path

BASELINE = "X25519"
HYBRID = "X25519MLKEM768"
METRICS = ("tcp_handshake_ms", "tls_handshake_ms")
OUTPUT_CSV = "analysis.csv"
OUTPUT_REPORT = "report.md"


def load_rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as fh:
        return list(csv.DictReader(fh))


def value(rows, delay, loss, run_id, algorithm, metric):
    for row in rows:
        if (
            row["egress_delay_ms"] == str(delay)
            and row["egress_loss_pct"] == str(loss)
            and row["run_id"] == str(run_id)
            and row["algorithm"] == algorithm
            and row["status"] == "ok"
            and row.get(metric)
        ):
            return float(row[metric])
    return None


def build_report(data: Path, analysis_csv: Path, analysis_rows) -> str:
    lines = [
        "# TLS 1.3 Handshake Benchmark — X25519 vs X25519MLKEM768",
        "",
        "Comparison metric: `hybrid - classical` (X25519MLKEM768 - X25519) in milliseconds. No statistical analysis.",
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
        "## Delta per cell",
        "",
        "| delay (ms) | loss (%) | metric | x25519 (ms) | x25519mlkem768 (ms) | delta (ms) | status |",
        "|---|---|---|---|---|---|---|",
    ]
    for row in analysis_rows:
        delay, loss, _run_id, metric, baseline, hybrid, delta, status = row
        lines.append(
            f"| {delay} | {loss} | {metric} | {baseline} | {hybrid} | {delta} | {status} |"
        )
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="TLS 1.3 handshake delta analysis")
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
    run_ids = sorted({int(r["run_id"]) for r in rows})

    analysis_rows = []
    for delay, loss in cells:
        for run_id in run_ids:
            for metric in METRICS:
                baseline = value(rows, delay, loss, run_id, BASELINE, metric)
                hybrid = value(rows, delay, loss, run_id, HYBRID, metric)
                if baseline is None or hybrid is None:
                    analysis_rows.append(
                        [delay, loss, run_id, metric, "", "", "", "missing"]
                    )
                    continue
                delta = hybrid - baseline
                analysis_rows.append([
                    delay, loss, run_id, metric,
                    f"{baseline:.3f}", f"{hybrid:.3f}",
                    f"{delta:.3f}", "ok",
                ])

    with (out / OUTPUT_CSV).open("w", newline="") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow([
            "egress_delay_ms", "egress_loss_pct", "run_id", "metric",
            "x25519_ms", "x25519mlkem768_ms", "delta_ms", "status",
        ])
        writer.writerows(analysis_rows)

    report = build_report(data, out / OUTPUT_CSV, analysis_rows)
    (out / OUTPUT_REPORT).write_text(report)

    print(f"[analyze] wrote {out / OUTPUT_CSV}")
    print(f"[analyze] wrote {out / OUTPUT_REPORT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
