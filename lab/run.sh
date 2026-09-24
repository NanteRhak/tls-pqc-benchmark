#!/usr/bin/env bash
set -Eeuo pipefail

# Live-demo bench: minimal TLS 1.3 benchmark (X25519 vs X25519MLKEM768).
# Defaults target < 5 min total. Images are built once (network needed on first build).

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

# Ce laboratoire utilise exclusivement Podman (aucun Docker).
command -v podman >/dev/null || { echo "podman est requis" >&2; exit 1; }
if command -v podman-compose >/dev/null; then
  COMPOSE=(podman-compose)
elif podman compose version >/dev/null 2>&1; then
  echo "ATTENTION: 'podman compose' utilise docker-compose comme fournisseur externe." >&2
  echo "Utilisation de podman-compose requis. Abandon." >&2
  exit 1
else
  echo "podman-compose est requis : sudo dnf install -y podman-compose" >&2
  exit 1
fi

# Paramètres du benchmark (tunables ; valeurs par défaut réglées pour la démo < 5 min).
RUNS_PER_CASE="${RUNS_PER_CASE:-8}"
BENCH_CASES="${BENCH_CASES:-0:0 20:0 50:0 100:0}"
CAP_START_SLEEP="${CAP_START_SLEEP:-0.3}"
CAP_END_SLEEP="${CAP_END_SLEEP:-0.3}"

# Nettoyage des ressources résiduelles d'un run précédent (conteneurs et réseau).
podman rm -f tls_server tls_client >/dev/null 2>&1 || true
podman network rm -f bench_net lab_bench_net >/dev/null 2>&1 || true

mkdir -p raw_data certs scripts
chmod +x certs/setup_certs.sh scripts/run_benchmark.sh scripts/extract_metrics.py
./certs/setup_certs.sh

# Construction unique des images (couches en cache : build quasi instantané ensuite).
podman image exists localhost/lab-tls-bench:latest >/dev/null 2>&1 || \
  podman build -t localhost/lab-tls-bench:latest .
podman image exists localhost/lab-analysis:latest >/dev/null 2>&1 || \
  podman build -f Dockerfile.analysis -t localhost/lab-analysis:latest .

cleanup() {
  "${COMPOSE[@]}" down >/dev/null 2>&1 || true
}
trap cleanup EXIT INT TERM

"${COMPOSE[@]}" up -d

for attempt in $(seq 1 30); do
  if podman exec tls_client sh -c 'nc -z -w 1 172.28.0.2 4433' >/dev/null 2>&1; then
    break
  fi
  sleep 1
  if [[ "$attempt" == 30 ]]; then
    echo "Le serveur TLS n’est pas devenu disponible" >&2
    exit 1
  fi
done

ts_start=$(date +%s)
podman exec \
  -e RUNS_PER_CASE="$RUNS_PER_CASE" \
  -e BENCH_CASES="$BENCH_CASES" \
  -e CAP_START_SLEEP="$CAP_START_SLEEP" \
  -e CAP_END_SLEEP="$CAP_END_SLEEP" \
  tls_client /scripts/run_benchmark.sh
ts_end=$(date +%s)

"${COMPOSE[@]}" down
printf 'Benchmark terminé en %ds : %s\n' "$((ts_end - ts_start))" "$ROOT/raw_data/benchmark_results.csv"

# Analyse statistique + figures dans analysis_out/ (conteneur Python dédié).
mkdir -p analysis_out
podman run --rm \
  -v "$ROOT/raw_data:/data:ro,z" \
  -v "$ROOT/scripts/analysis:/analysis:ro,z" \
  -v "$ROOT/analysis_out:/out:z" \
  localhost/lab-analysis:latest /analysis/analyse.py --data /data/benchmark_results.csv --out /out

printf '%s\n' "Analyse terminée : $ROOT/analysis_out (analyse.md + figures)"