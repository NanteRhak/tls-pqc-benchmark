#!/usr/bin/env bash
set -Eeuo pipefail

OUT=/raw_data/benchmark_results.csv
RUNS_PER_CASE="${RUNS_PER_CASE:-8}"
TLSGROUPS=(X25519 X25519MLKEM768)
CAP_START_SLEEP="${CAP_START_SLEEP:-0.3}"
CAP_END_SLEEP="${CAP_END_SLEEP:-0.3}"
# Cellules "delay:loss" (defaut : live-demo reduite a 4 delais a perte 0).
# Le plan complet 12 cellules revient avec :
#   BENCH_CASES="0:0 20:0 50:0 50:1 50:2 50:5 50:10 100:0 100:1 100:2 100:5 100:10"
BENCH_CASES="${BENCH_CASES:-0:0 20:0 50:0 100:0}"
read -r -a CASES <<< "$BENCH_CASES"
HEADER="timestamp,run_id,algorithm,egress_delay_ms,egress_loss_pct,status,client_exit,tcp_handshake_ms,tls_handshake_ms,tls_to_app_ms,app_response_ms,e2e_ms,client_maxrss_kb,client_cpu_user_ms,client_cpu_sys_ms"

mkdir -p /raw_data
printf '%s\n' "$HEADER" > "$OUT"

command -v tc >/dev/null
command -v tcpdump >/dev/null
command -v openssl >/dev/null
command -v /usr/bin/time >/dev/null
[[ "$(openssl version | awk '{print $2}')" == 3.5.* ]] || { echo "OpenSSL 3.5.x requis" >&2; exit 1; }
[[ -e /sys/class/net/eth0 ]] || { echo "eth0 absent dans le conteneur client" >&2; exit 1; }

for group in "${TLSGROUPS[@]}"; do
  openssl list -tls1_3 -tls-groups 2>/dev/null | tr ':' '\n' | grep -Fix "$group" >/dev/null || {
    echo "Groupe TLS indisponible: $group" >&2; exit 1;
  }
done

TOTAL_CASES=0
CURRENT_CASE=0

clear_qdisc() { tc qdisc del dev eth0 root 2>/dev/null || true; }
trap clear_qdisc EXIT

apply_qdisc() {
  local delay="$1" loss="$2"
  clear_qdisc
  if (( delay > 0 || loss > 0 )); then
    tc qdisc add dev eth0 root netem delay "${delay}ms" loss "${loss}%"
  fi
}

# Parse GNU time output file: MaxRSS(KB)|userCPU(s)|sysCPU(s)
# Converts CPU seconds to milliseconds. Safe when file is missing/empty.
read_mem_file() {
  local f="$1"
  MEM_RSS="" ; MEM_CPU_U="" ; MEM_CPU_S=""
  [[ -s "$f" ]] || return 0
  local raw
  raw="$(cat "$f")"
  IFS='|' read -r MEM_RSS MEM_CPU_U MEM_CPU_S <<< "$raw"
  [[ -n "$MEM_CPU_U" ]] && MEM_CPU_U="$(awk "BEGIN{printf \"%.1f\", $MEM_CPU_U * 1000}")"
  [[ -n "$MEM_CPU_S" ]] && MEM_CPU_S="$(awk "BEGIN{printf \"%.1f\", $MEM_CPU_S * 1000}")"
}

execute_case() {
  local delay="$1" loss="$2" group="$3"
  apply_qdisc "$delay" "$loss"

  for run in $(seq 1 "$RUNS_PER_CASE"); do
    CURRENT_CASE=$((CURRENT_CASE + 1))
    printf '\r  [%d/%d] %s  delay=%dms  loss=%d%%  run=%d/%d' \
      "$CURRENT_CASE" "$TOTAL_CASES" "$group" "$delay" "$loss" "$run" "$RUNS_PER_CASE" >&2

    local ts pcap keylog err memf rc status
    ts="$(date +%s%3N)"
    pcap="/raw_data/trace_${group}_d${delay}_l${loss}_r${run}.pcapng"
    keylog="/raw_data/key_${group}_d${delay}_l${loss}_r${run}.log"
    err="/raw_data/client_${group}_d${delay}_l${loss}_r${run}.err"
    memf="/raw_data/mem_${group}_d${delay}_l${loss}_r${run}.txt"

    rm -f "$pcap" "$keylog" "$err" "$memf"
    tcpdump -i eth0 -U -w "$pcap" >/dev/null 2>"$err" &
    local tcpdump_pid=$!
    sleep "$CAP_START_SLEEP"

    set +e
    printf 'GET / HTTP/1.1\r\nHost: tls-server\r\nConnection: close\r\n\r\n' |
      /usr/bin/time -f '%M|%U|%S' -o "$memf" \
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
    # Laisse la capture drainer son buffer avant kill -TERM. Un simple delai
    # fixe est fragile : selon l'hote, tcpdump peut mettre ~0.7 s a ecrire les
    # trames recues (le pcapng reste alors vide apres TERM). On attend donc que
    # l'ecriture commence puis s'arrete (auto-etallonage, borne par un delai max).
    sleep "$CAP_END_SLEEP"
    local i size
    for i in $(seq 1 50); do
      size=$(stat -c %s "$pcap" 2>/dev/null || echo 0)
      [ "${size:-0}" -gt 24 ] && break
      sleep 0.1
    done
    for i in $(seq 1 30); do
      local before after
      before=$(stat -c %s "$pcap" 2>/dev/null || echo 0)
      sleep 0.1
      after=$(stat -c %s "$pcap" 2>/dev/null || echo 0)
      [ "$after" = "$before" ] && break
    done
    kill -TERM "$tcpdump_pid" 2>/dev/null || true
    wait "$tcpdump_pid" 2>/dev/null || true

    read_mem_file "$memf"

    if [[ -s "$pcap" ]]; then
      python3 /scripts/extract_metrics.py "$pcap" "$keylog" "$group" "$delay" "$loss" "$run" "$ts" "$rc" "$status" \
        "$MEM_RSS" "$MEM_CPU_U" "$MEM_CPU_S" >> "$OUT"
    else
      printf '%s,%s,%s,%s,%s,%s,%s,,,,,,%s,%s,%s\n' \
        "$ts" "$run" "$group" "$delay" "$loss" "$status" "$rc" \
        "$MEM_RSS" "$MEM_CPU_U" "$MEM_CPU_S" >> "$OUT"
    fi
  done
  printf '\n' >&2
}

# Pre-count total cases for progress display.
TOTAL_CASES=$(( ${#CASES[@]} * ${#TLSGROUPS[@]} * RUNS_PER_CASE ))

echo "=== Benchmark: ${#TLSGROUPS[@]} algos, ${#CASES[@]} conditions, $TOTAL_CASES runs ===" >&2

for cell in "${CASES[@]}"; do
  delay="${cell%%:*}"
  loss="${cell#*:}"
  for group in "${TLSGROUPS[@]}"; do
    execute_case "$delay" "$loss" "$group"
  done
done

echo "" >&2
clear_qdisc
