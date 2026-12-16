#!/usr/bin/env bash
set -Eeuo pipefail

OUT=/raw_data/benchmark_results.csv
HEADER="timestamp,run_id,algorithm,egress_delay_ms,egress_loss_pct,status,client_exit,tcp_handshake_ms,tls_handshake_ms"

# Overridable from the environment; see lab/README.md. podman exec does not inherit
# the host environment, so run.sh forwards these explicitly.
RUNS_PER_CASE="${RUNS_PER_CASE:-1}"
JITTER="${JITTER:-5}"
read -r -a TLSGROUPS <<< "${TLSGROUPS:-X25519 X25519MLKEM768}"

# The measurement matrix is fixed by the lab design (2 groups x 4 cells x 1 run)
# and is deliberately not configurable. DELAY and LOSS instead select a single
# (delay, loss) cell, measured across every algorithm.
declare -a CELLS=()
if [[ -n "${DELAY:-}" || -n "${LOSS:-}" ]]; then
  if [[ -z "${DELAY:-}" || -z "${LOSS:-}" ]]; then
    echo "DELAY and LOSS must be set together" >&2
    exit 2
  fi
  if ! [[ "$DELAY" =~ ^[0-9]+$ ]] || ! [[ "$LOSS" =~ ^[0-9]+$ ]]; then
    echo "DELAY and LOSS must be integers (ms, %)" >&2
    exit 2
  fi
  CELLS=("${DELAY}:${LOSS}")
  echo "WARNING: single cell ${DELAY}ms/${LOSS}% -- the full matrix (0/50 ms) is ignored." >&2
else
  for delay in 0 50; do
    for loss in 0 1; do
      CELLS+=("${delay}:${loss}")
    done
  done
fi

if ! [[ "$JITTER" =~ ^[0-9]+$ ]]; then
  echo "JITTER must be an integer (ms)" >&2
  exit 2
fi

mkdir -p /raw_data/pcap /raw_data/keylog /raw_data/client_err
printf '%s\n' "$HEADER" > "$OUT"

command -v tc >/dev/null
command -v tcpdump >/dev/null
command -v openssl >/dev/null
[[ "$(openssl version | awk '{print $2}')" == 3.5.* ]] || { echo "OpenSSL 3.5.x is required" >&2; exit 1; }
[[ -e /sys/class/net/eth0 ]] || { echo "eth0 is missing from the client container" >&2; exit 1; }

for group in "${TLSGROUPS[@]}"; do
  openssl list -tls1_3 -tls-groups 2>/dev/null | tr ':' '\n' | grep -Fix "$group" >/dev/null || {
    echo "TLS group unavailable: $group" >&2; exit 1;
  }
done

CURRENT_CASE=0
TOTAL_CASES=$(( ${#CELLS[@]} * ${#TLSGROUPS[@]} * RUNS_PER_CASE ))

# The server egress is shaped; the client capture observes the delay and loss. Ask the
# server watcher to switch cells and wait for its acknowledgement before measuring.
apply_netem() {
  local delay="$1" loss="$2" want="$delay $loss $JITTER" reply
  rm -f /raw_data/control/applied
  printf '%s\n' "$want" > /raw_data/control/netem.tmp
  mv /raw_data/control/netem.tmp /raw_data/control/netem
  for _ in {1..100}; do
    reply="$(cat /raw_data/control/applied 2>/dev/null || true)"
    if [[ "$reply" == "$want" ]]; then
      return 0
    fi
    if [[ "$reply" == error* ]]; then
      echo "server failed to apply netem ($want): $reply" >&2
      exit 1
    fi
    sleep 0.05
  done
  echo "server did not apply netem: $want" >&2
  exit 1
}

execute_case() {
  local delay="$1" loss="$2" group="$3"

  for run in $(seq 1 "$RUNS_PER_CASE"); do
    CURRENT_CASE=$((CURRENT_CASE + 1))
    printf '\r  [%d/%d] %s  delay=%dms  loss=%d%%  run=%d/%d' \
      "$CURRENT_CASE" "$TOTAL_CASES" "$group" "$delay" "$loss" "$run" "$RUNS_PER_CASE" >&2

    local ts pcap keylog err rc status
    ts="$(date +%s%3N)"
    pcap="/raw_data/pcap/trace_${group}_d${delay}_l${loss}_r${run}.pcapng"
    keylog="/raw_data/keylog/key_${group}_d${delay}_l${loss}_r${run}.log"
    err="/raw_data/client_err/client_${group}_d${delay}_l${loss}_r${run}.err"

    rm -f "$pcap" "$keylog" "$err"
    tcpdump -i eth0 -U -w "$pcap" >/dev/null 2>"$err" &
    local tcpdump_pid=$!
    sleep 1

    set +e
    timeout --foreground 15s openssl s_client \
      -connect 172.28.0.2:4433 \
      -servername tls-server \
      -CAfile /certs/ca.crt \
      -verify_hostname tls-server \
      -tls1_3 \
      -groups "$group" \
      -keylogfile "$keylog" </dev/null >/dev/null 2>>"$err"
    rc=$?
    set -e

    if (( rc == 0 )); then status=ok; else status=fail; fi
    # Give the libpcap buffer time to drain; otherwise kill -TERM can leave an empty pcapng.
    sleep 1
    kill -TERM "$tcpdump_pid" 2>/dev/null || true
    wait "$tcpdump_pid" 2>/dev/null || true

    if [[ -s "$pcap" ]]; then
      python3 /scripts/extract_metrics.py "$pcap" "$keylog" "$group" "$delay" "$loss" "$run" "$ts" "$rc" "$status" \
        >> "$OUT"
    else
      printf '%s,%s,%s,%s,%s,%s,%s,,\n' \
        "$ts" "$run" "$group" "$delay" "$loss" "$status" "$rc" >> "$OUT"
    fi
  done
  printf '\n' >&2
}

echo "=== Benchmark: ${#CELLS[@]} cells, ${#TLSGROUPS[@]} algorithms, $TOTAL_CASES runs ===" >&2

# Append the resolved run plan to the provenance file that run.sh started.
{
  echo "algorithms:    ${TLSGROUPS[*]}"
  echo "runs_per_case: $RUNS_PER_CASE"
  echo "jitter_ms:     $JITTER"
  echo "cells:         ${CELLS[*]}"
  echo "total_runs:    $TOTAL_CASES"
  echo "csv schema:    $HEADER"
} >> /raw_data/run_meta.txt

for cell in "${CELLS[@]}"; do
  delay="${cell%%:*}"
  loss="${cell##*:}"
  apply_netem "$delay" "$loss"
  for group in "${TLSGROUPS[@]}"; do
    execute_case "$delay" "$loss" "$group"
  done
done
