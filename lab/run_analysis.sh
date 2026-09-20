#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

command -v podman >/dev/null || { echo "podman est requis" >&2; exit 1; }

IMG=localhost/lab-analysis:latest
DATA_DIR="$ROOT/raw_data"
CODE_DIR="$ROOT/scripts/analysis"
OUT_DIR="$ROOT/analysis_out"

if [[ "${1:-}" == "--build" ]]; then
  podman build -f Dockerfile.analysis -t "$IMG" .
  exit 0
fi

podman image exists "$IMG" 2>/dev/null || exec podman build -f Dockerfile.analysis -t "$IMG" .

if [[ "${1:-}" == "--check" ]]; then
  podman run --rm -v "$CODE_DIR:/analysis:ro,z" "$IMG" /analysis/analyse.py --check
  exit 0
fi

mkdir -p "$OUT_DIR"

# Arguments supplémentaires passés au pipeline (--subset, --only-stats, --only-plots).
extra=()
if [[ "$#" -gt 0 ]]; then extra=("${@}"); fi

podman run --rm \
  -v "$DATA_DIR:/data:ro,z" \
  -v "$CODE_DIR:/analysis:ro,z" \
  -v "$OUT_DIR:/out:z" \
  "$IMG" /analysis/analyse.py --data /data/benchmark_results.csv --out /out "${extra[@]}"

printf '%s\n' "Analyse terminée : $OUT_DIR"