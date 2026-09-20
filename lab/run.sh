#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

# Ce laboratoire utilise exclusivement Podman (aucun Docker).
command -v podman >/dev/null || { echo "podman est requis" >&2; exit 1; }
if command -v podman-compose >/dev/null; then
  COMPOSE=(podman-compose)
elif podman compose version >/dev/null 2>&1; then
  echo "ATTENTION: 'podman compose' utilise docker-compose comme fournisseur externe." >&2
  echo "Installez podman-compose pour une exécution 100% Podman :" >&2
  echo "  sudo dnf install -y podman-compose" >&2
  echo "Utilisation de podman-compose requis. Abandon." >&2
  exit 1
else
  echo "podman-compose est requis : sudo dnf install -y podman-compose" >&2
  exit 1
fi

# Nettoyage des ressources résiduelles d'un run précédent (conteneurs et réseau).
podman rm -f tls_server tls_client 2>/dev/null || true
podman network rm -f bench_net lab_bench_net 2>/dev/null || true

mkdir -p raw_data certs scripts
chmod +x certs/setup_certs.sh scripts/run_benchmark.sh
./certs/setup_certs.sh

# Construction unique de l'image (évite un double build via podman-compose).
podman build -t localhost/lab-tls-bench:latest .

cleanup() {
  "${COMPOSE[@]}" down >/dev/null 2>&1 || true
}
trap cleanup EXIT INT TERM

"${COMPOSE[@]}" up -d

for attempt in $(seq 1 30); do
  if podman exec tls_client sh -c 'nc -z 172.28.0.2 4433' >/dev/null 2>&1; then
    break
  fi
  sleep 1
  if [[ "$attempt" == 30 ]]; then
    echo "Le serveur TLS n’est pas devenu disponible" >&2
    exit 1
  fi
done

podman exec tls_client /scripts/run_benchmark.sh
printf '%s\n' "Résultats : $ROOT/raw_data/benchmark_results.csv"