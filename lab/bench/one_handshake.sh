#! /bin/bash
#
# Time a single TLS 1.3 handshake at a chosen network delay.
#
# DELAY_MS is a ONE-WAY tc netem delay, not an RTT. A connection's e2e span
# covers three round trips -- the TCP handshake, the TLS 1.3 flight, then the
# application's data -- and each round trip costs 2 * DELAY_MS, so:
#
#     e2e_ms ~= 6 * DELAY_MS + c
#
# c is process startup plus scheduling, roughly 15 ms on this machine.
# At DELAY_MS=50 that predicted 315 ms, which measured 315 ms.
# DELAY_MS=0 installs no qdisc at all.
#
# tc runs without sudo unless SUDO=1 is set, so the M3 client container can
# use this unchanged given NET_ADMIN:
#
#     ./lab/bench/one_handshake.sh 50
#     SUDO=1 ./lab/bench/one_handshake.sh 50
#     IFACE=eth0 ./lab/bench/one_handshake.sh 20

set -euo pipefail

DELAY_MS="${1:?usage: one_handshake.sh DELAY_MS   # one-way delay in ms}"
IFACE="${IFACE:-lo}"
PORT="${PORT:-4433}"
GROUP="${GROUP:-X25519}"

# Resolved from this script's own location, not the caller's cwd. A relative
# "lab/certs/server.crt" silently produced a 6 ms failed handshake when the
# script was run from /tmp -- s_client found no CA and exited immediately.
CERT_DIR="${CERT_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../certs" && pwd)}"

netem() {
    if [ -n "${SUDO:-}" ]; then
        sudo "$@"
    else
        "$@"
    fi
}

# bash allows one EXIT trap, so killing the server and deleting the qdisc have
# to live in one function. Kill by recorded PID, never pkill, so this cannot
# take out an s_server running in another terminal.
server_pid=""
cleanup() {
    if [ -n "$server_pid" ]; then
        kill "$server_pid" 2>/dev/null || true
        wait "$server_pid" 2>/dev/null || true
    fi
    netem qdisc del dev "$IFACE" root 2>/dev/null || true
}
trap cleanup EXIT

if [ "$DELAY_MS" -ne 0 ]; then
    netem qdisc add dev "$IFACE" root netem delay "${DELAY_MS}ms"
fi

openssl s_server -accept "$PORT" \
    -cert "$CERT_DIR/server.crt" \
    -key "$CERT_DIR/server.key" \
    -www -tls1_3 >/dev/null 2>&1 &
server_pid=$!

# Wait for the listener, or the timer measures a refused connection.
#
# ss inspects the listening socket and opens NO connection. A /dev/tcp probe is
# wrong here: s_server processes accepts sequentially, so the probe would be
# accepted and failed *before* the timed client is reached -- a millisecond-scale
# perturbation in a millisecond-scale measurement. ss ships in the same iproute2
# package as tc, which is already required.
for _ in $(seq 50); do
    if ss -ltn 2>/dev/null | grep -q ":${PORT}[[:space:]]"; then
        break
    fi
    sleep 0.05
done

# EPOCHREALTIME is a bash builtin. $(date +%s%3N) forks and execs, measured at
# 1499 us per call against 75 us -- a third of a ~15 ms handshake.
start=${EPOCHREALTIME/./}
set +e
openssl s_client -connect "127.0.0.1:$PORT" \
    -servername localhost \
    -tls1_3 \
    -groups "$GROUP" \
    -CAfile "$CERT_DIR/server.crt" \
    -verify_hostname localhost \
    -brief </dev/null >/dev/null 2>&1
rc=$?
set -e
end=${EPOCHREALTIME/./}

printf 'rc=%d %dms\n' "$rc" "$(( (end - start) / 1000 ))"
