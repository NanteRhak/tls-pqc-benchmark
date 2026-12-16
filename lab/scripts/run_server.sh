#!/usr/bin/env bash
set -Eeuo pipefail

# Apply each cell's netem settings to the server's egress. The client harness writes
# "delay loss jitter" to /control/netem and waits for /control/applied to echo it, so
# the impairment is active before the measured connection starts.
(
  REQ=/control/netem
  ACK=/control/applied
  last=""
  while true; do
    if [[ -r "$REQ" ]]; then
      delay="" loss="" jitter=""
      read -r delay loss jitter < "$REQ" || true
      key="$delay $loss $jitter"
      if [[ -n "$delay" && -n "$loss" && -n "$jitter" && "$key" != "$last" ]]; then
        if ! [[ "$delay" =~ ^[0-9]+$ && "$loss" =~ ^[0-9]+$ && "$jitter" =~ ^[0-9]+$ ]]; then
          printf 'error bad netem parameters: %s\n' "$key" > "$ACK"
          last="$key"
        else
          tc qdisc del dev eth0 root 2>/dev/null || true
          if (( delay > 0 || loss > 0 || jitter > 0 )); then
            if msg="$(tc qdisc add dev eth0 root netem delay "${delay}ms" "${jitter}ms" loss "${loss}%" 2>&1)"; then
              last="$key"
              printf '%s\n' "$key" > "$ACK"
            else
              printf 'error %s\n' "$msg" > "$ACK"
              last="$key"
            fi
          else
            last="$key"
            printf '%s\n' "$key" > "$ACK"
          fi
        fi
      fi
    fi
    sleep 0.05
  done
) &

exec openssl s_server \
  -cert /certs/server.crt \
  -key /certs/server.key \
  -accept 4433 \
  -www \
  -quiet \
  -tls1_3
