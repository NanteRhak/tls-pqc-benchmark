#!/usr/bin/env bash
set -Eeuo pipefail

OUT=/raw_data/benchmark_results.csv
HEADER="timestamp,run_id,algorithm,egress_delay_ms,egress_loss_pct,status,client_exit,tcp_handshake_ms,tls_handshake_ms,tls_to_app_ms,app_response_ms,e2e_ms"

# Overridable from the environment; see lab/README.md. podman exec does not inherit
# the host environment, so run.sh forwards these explicitly.
RUNS_PER_CASE="${RUNS_PER_CASE:-30}"
read -r -a TLSGROUPS <<< "${TLSGROUPS:-X25519 X25519MLKEM768}"

# The measurement matrix is fixed by the lab design (2 groups x 12 cells x 30 runs)
# and is deliberately not configurable. DELAY and LOSS instead select a single
# (delay, loss) cell, measured across every algorithm.
declare -a CELLS=()
if [[ -n "${DELAY:-}" || -n "${LOSS:-}" ]]; then
  if [[ -z "${DELAY:-}" || -z "${LOSS:-}" ]]; then
    echo "DELAY et LOSS doivent etre definis ensemble" >&2
    exit 2
  fi
  if ! [[ "$DELAY" =~ ^[0-9]+$ ]] || ! [[ "$LOSS" =~ ^[0-9]+$ ]]; then
    echo "DELAY et LOSS doivent etre des entiers (ms, %)" >&2
    exit 2
  fi
  CELLS=("${DELAY}:${LOSS}")
  echo "ATTENTION: cellule unique ${DELAY}ms/${LOSS}% -- la matrice complete (0/20/50/100 ms) est ignoree." >&2
else
  for delay in 0 20 50 100; do
    if (( delay == 0 || delay == 20 )); then
      CELLS+=("${delay}:0")
    else
      for loss in 0 1 2 5 10; do
        CELLS+=("${delay}:${loss}")
      done
    fi
  done
fi

mkdir -p /raw_data
printf '%s\n' "$HEADER" > "$OUT"

command -v tc >/dev/null
command -v tcpdump >/dev/null
command -v openssl >/dev/null
[[ "$(openssl version | awk '{print $2}')" == 3.5.* ]] || { echo "OpenSSL 3.5.x requis" >&2; exit 1; }
[[ -e /sys/class/net/eth0 ]] || { echo "eth0 absent dans le conteneur client" >&2; exit 1; }

for group in "${TLSGROUPS[@]}"; do
  openssl list -tls1_3 -tls-groups 2>/dev/null | tr ':' '\n' | grep -Fix "$group" >/dev/null || {
    echo "Groupe TLS indisponible: $group" >&2; exit 1;
  }
done

CURRENT_CASE=0
TOTAL_CASES=$(( ${#CELLS[@]} * ${#TLSGROUPS[@]} * RUNS_PER_CASE ))

clear_qdisc() { tc qdisc del dev eth0 root 2>/dev/null || true; }
trap clear_qdisc EXIT

apply_qdisc() {
  local delay="$1" loss="$2"
  clear_qdisc
  if (( delay > 0 || loss > 0 )); then
    tc qdisc add dev eth0 root netem delay "${delay}ms" loss "${loss}%"
  fi
}

execute_case() {
  local delay="$1" loss="$2" group="$3"
  apply_qdisc "$delay" "$loss"

  for run in $(seq 1 "$RUNS_PER_CASE"); do
    CURRENT_CASE=$((CURRENT_CASE + 1))
    printf '\r  [%d/%d] %s  delay=%dms  loss=%d%%  run=%d/%d' \
      "$CURRENT_CASE" "$TOTAL_CASES" "$group" "$delay" "$loss" "$run" "$RUNS_PER_CASE" >&2

    local ts pcap keylog err rc status
    ts="$(date +%s%3N)"
    pcap="/raw_data/trace_${group}_d${delay}_l${loss}_r${run}.pcapng"
    keylog="/raw_data/key_${group}_d${delay}_l${loss}_r${run}.log"
    err="/raw_data/client_${group}_d${delay}_l${loss}_r${run}.err"

    rm -f "$pcap" "$keylog" "$err"
    tcpdump -i eth0 -U -w "$pcap" >/dev/null 2>"$err" &
    local tcpdump_pid=$!
    sleep 1

    set +e
    printf 'GET / HTTP/1.1\r\nHost: tls-server\r\nConnection: close\r\n\r\n' |
      timeout --foreground 15s openssl s_client \
        -connect 172.28.0.2:4433 \
        -servername tls-server \
        -CAfile /certs/ca.crt \
        -verify_hostname tls-server \
        -tls1_3 \
        -groups "$group" \
        -keylogfile "$keylog" \
        -quiet >/dev/null 2>>"$err"
    rc=$?
    set -e

    if (( rc == 0 )); then status=ok; else status=fail; fi
    # Laisse le temps a la capture (buffer libpcap) de drainer les trames,
    # sinon la sauvegarde du pcapng est vide apres kill -TERM.
    sleep 1
    kill -TERM "$tcpdump_pid" 2>/dev/null || true
    wait "$tcpdump_pid" 2>/dev/null || true

    if [[ -s "$pcap" ]]; then
      python3 /scripts/extract_metrics.py "$pcap" "$keylog" "$group" "$delay" "$loss" "$run" "$ts" "$rc" "$status" \
        >> "$OUT"
    else
      printf '%s,%s,%s,%s,%s,%s,%s,,,,,\n' \
        "$ts" "$run" "$group" "$delay" "$loss" "$status" "$rc" >> "$OUT"
    fi
  done
  printf '\n' >&2
}

echo "=== Benchmark: ${#CELLS[@]} cellules, ${#TLSGROUPS[@]} algos, $TOTAL_CASES runs ===" >&2

# Append the resolved run plan to the provenance file that run.sh started.
# The matrix logic lives here, so it is recorded from here rather than recomputed.
{
  echo "algorithms:    ${TLSGROUPS[*]}"
  echo "runs_per_case: $RUNS_PER_CASE"
  echo "cells:         ${CELLS[*]}"
  echo "total_runs:    $TOTAL_CASES"
  echo "csv schema:    $HEADER"
} >> /raw_data/run_meta.txt

for cell in "${CELLS[@]}"; do
  delay="${cell%%:*}"
  loss="${cell##*:}"
  for group in "${TLSGROUPS[@]}"; do
    execute_case "$delay" "$loss" "$group"
  done
done

echo "" >&2
clear_qdisc