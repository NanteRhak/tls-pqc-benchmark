#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

command -v podman >/dev/null || { echo "podman is required" >&2; exit 1; }
if ! command -v podman-compose >/dev/null; then
  if podman compose version >/dev/null 2>&1; then
    echo "podman compose delegates to docker-compose; install podman-compose." >&2
    echo "  sudo dnf install -y podman-compose" >&2
  else
    echo "podman-compose is required: sudo dnf install -y podman-compose" >&2
  fi
  exit 1
fi
COMPOSE=(podman-compose)

# Remove resources left by a previous run.
podman rm -f tls_server tls_client 2>/dev/null || true
podman network rm -f bench_net lab_bench_net 2>/dev/null || true

mkdir -p raw_data/control certs
rm -f raw_data/control/*
./certs/setup_certs.sh

# Build once; the image is only rebuilt when it is absent.
IMAGE=localhost/lab-tls-bench:latest
if podman image exists "$IMAGE"; then
  echo "Image present; skipping build: $IMAGE" >&2
else
  podman build -t "$IMAGE" .
fi

cleanup() {
  "${COMPOSE[@]}" down >/dev/null 2>&1 || true
}
trap cleanup EXIT INT TERM

# The image was prepared above, so compose must not rebuild it.
"${COMPOSE[@]}" up -d --no-build

for attempt in {1..30}; do
  if podman exec tls_client sh -c 'nc -z 172.28.0.2 4433' >/dev/null 2>&1; then
    break
  fi
  (( attempt < 30 )) || { echo "TLS server did not become available" >&2; exit 1; }
  sleep 1
done

META="$ROOT/raw_data/run_meta.txt"

# podman exec does not inherit the host environment: forward overrides explicitly.
EXEC_ENV=()
for var in DELAY LOSS RUNS_PER_CASE TLSGROUPS JITTER; do
  if [[ -n "${!var:-}" ]]; then
    EXEC_ENV+=(-e "$var=${!var}")
  fi
done

{
  echo "benchmark run provenance"
  echo "generated:   $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "host kernel: $(uname -srmo)"
  echo "cpu model:   $(awk -F': ' '/model name/ {print $2; exit}' /proc/cpuinfo 2>/dev/null || echo unknown)"
  echo "podman:      $(podman --version)"
  echo "image:       $(podman image inspect "$IMAGE" --format '{{.Id}}')"
  echo "openssl:     $(podman exec tls_client openssl version)"
} > "$META"

podman exec "${EXEC_ENV[@]}" tls_client /scripts/run_benchmark.sh

printf '%s\n' "Results:    $ROOT/raw_data/benchmark_results.csv"
printf '%s\n' "Captures:   $ROOT/raw_data/"
printf '%s\n' "Provenance: $META"
