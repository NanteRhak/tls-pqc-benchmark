#!/usr/bin/env bash
set -Eeuo pipefail

OUT=/raw_data/benchmark_results.csv
RUNS_PER_CASE=30
TLSGROUPS=(X25519 X25519MLKEM768)
HEADER="timestamp,run_id,algorithm,egress_delay_ms,egress_loss_pct,status,client_exit,tcp_handshake_ms,tls_handshake_ms,tls_to_app_ms,app_response_ms,e2e_ms"

mkdir -p /raw_data
printf '%s\n' "$HEADER" > "$OUT"

command -v tc >/dev/null
command -v tshark >/dev/null
command -v openssl >/dev/null
[[ "$(openssl version | awk '{print $2}')" == 3.5.* ]] || { echo "OpenSSL 3.5.x requis" >&2; exit 1; }
[[ -e /sys/class/net/eth0 ]] || { echo "eth0 absent dans le conteneur client" >&2; exit 1; }

for group in "${TLSGROUPS[@]}"; do
  openssl list -tls1_3 -tls-groups 2>/dev/null | tr ':' '\n' | grep -Fix "$group" >/dev/null || {
    echo "Groupe TLS indisponible: $group" >&2; exit 1;
  }
done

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
    local ts pcap keylog err rc status
    ts="$(date +%s%3N)"
    pcap="/raw_data/trace_${group}_d${delay}_l${loss}_r${run}.pcapng"
    keylog="/raw_data/key_${group}_d${delay}_l${loss}_r${run}.log"
    err="/raw_data/client_${group}_d${delay}_l${loss}_r${run}.err"

    rm -f "$pcap" "$keylog" "$err"
    tshark -i eth0 -w "$pcap" -q >/dev/null 2>"$err" &
    local tshark_pid=$!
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
    # Laisse le temps à la capture (buffer libpcap) de drainer les trames,
    # sinon la sauvegarde du pcapng est vide après kill -TERM.
    sleep 1
    kill -TERM "$tshark_pid" 2>/dev/null || true
    wait "$tshark_pid" 2>/dev/null || true

    if [[ -s "$pcap" ]]; then
      python3 /scripts/extract_metrics.py "$pcap" "$keylog" "$group" "$delay" "$loss" "$run" "$ts" "$rc" "$status" >> "$OUT"
    else
      printf '%s,%s,%s,%s,%s,%s,%s,,,,,\n' "$ts" "$run" "$group" "$delay" "$loss" "$status" "$rc" >> "$OUT"
    fi
  done
}

for delay in 0 20 50 100; do
  if (( delay == 0 || delay == 20 )); then losses=(0); else losses=(0 1 2 5 10); fi
  for loss in "${losses[@]}"; do
    for group in "${TLSGROUPS[@]}"; do
      execute_case "$delay" "$loss" "$group"
    done
  done
done

clear_qdisc
