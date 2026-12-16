#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

command -v podman >/dev/null || { echo "podman is required" >&2; exit 1; }

IMG=localhost/lab-tls-bench:latest
DATA_DIR="$ROOT/raw_data"
CODE_DIR="$ROOT/scripts"
OUT_DIR="$ROOT/analysis_out"

if ! podman image exists "$IMG" 2>/dev/null; then
  echo "image $IMG is missing; run 'make bench' first" >&2
  exit 1
fi

if [[ ! -f "$DATA_DIR/benchmark_results.csv" ]]; then
  echo "$DATA_DIR/benchmark_results.csv not found; run 'make bench' first" >&2
  exit 1
fi

mkdir -p "$OUT_DIR"

podman run --rm \
  -v "$DATA_DIR:/data:ro,z" \
  -v "$CODE_DIR:/scripts:ro,z" \
  -v "$OUT_DIR:/out:z" \
  "$IMG" python3 /scripts/analyze.py --data /data/benchmark_results.csv --out /out

printf '%s\n' "Analysis CSV: $OUT_DIR/analysis.csv"
printf '%s\n' "Report:       $OUT_DIR/report.md"
