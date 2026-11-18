#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

command -v podman >/dev/null || { echo "podman is required" >&2; exit 1; }

IMG=localhost/lab-analysis:latest
DATA_DIR="$ROOT/raw_data"
CODE_DIR="$ROOT/scripts/analysis"
OUT_DIR="$ROOT/analysis_out/csv"

if [[ "${1:-}" == "--build" ]]; then
  podman build -f Dockerfile.analysis -t "$IMG" .
  exit 0
fi

if ! podman image exists "$IMG" 2>/dev/null; then
  echo "image $IMG is missing; build it with $0 --build" >&2
  exit 1
fi

if [[ "${1:-}" == "--check" ]]; then
  podman run --rm -v "$CODE_DIR:/analysis:ro,z" "$IMG" /analysis/analyze.py --check
  exit 0
fi

mkdir -p "$OUT_DIR"

podman run --rm \
  -v "$DATA_DIR:/data:ro,z" \
  -v "$CODE_DIR:/analysis:ro,z" \
  -v "$OUT_DIR:/out:z" \
  "$IMG" /analysis/analyze.py --data /data/benchmark_results.csv --out /out "$@"

printf '%s\n' "Analysis complete: $OUT_DIR/tests_statistics.csv"
