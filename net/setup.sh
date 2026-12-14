#!/usr/bin/env bash
# Cree 2 network namespaces (ns_client, ns_server) + paire veth dediee + netem
# selon le scénario CDC S0/S1/S3. Root requis (ip/tc).
# Usage: sudo net/setup.sh <S0|S1|S3>
set -euo pipefail
SCEN="${1:-S0}"
NS_C="ns_client"
NS_S="ns_server"
VC="veth-c"
VS="veth-s"

ip netns del "$NS_C" 2>/dev/null || true
ip netns del "$NS_S" 2>/dev/null || true
ip link del "$VC" 2>/dev/null || true

ip netns add "$NS_C"
ip netns add "$NS_S"
ip link add "$VC" type veth peer name "$VS"
ip link set "$VC" netns "$NS_C"
ip link set "$VS" netns "$NS_S"

ip netns exec "$NS_C" ip addr add 10.0.0.1/24 dev "$VC"
ip netns exec "$NS_C" ip link set "$VC" up
ip netns exec "$NS_C" ip link set lo up
ip netns exec "$NS_S" ip addr add 10.0.0.2/24 dev "$VS"
ip netns exec "$NS_S" ip link set "$VS" up
ip netns exec "$NS_S" ip link set lo up

apply_netem() {
  local ns="$1" dev="$2" delay="$3" loss="$4"
  local args=()
  if [ -n "$delay" ]; then args+=(delay "$delay"); fi
  if [ -n "$loss" ]; then args+=(loss "$loss"); fi
  if [ ${#args[@]} -gt 0 ]; then
    ip netns exec "$ns" tc qdisc add dev "$dev" root netem "${args[@]}"
  fi
}

case "$SCEN" in
  S0) ;;                                                   # pas de qdisc: RTT 0, perte 0
  S1)                                                      # RTT 50: 25 ms chaque sens
    apply_netem "$NS_C" "$VC" 25ms ""                      # perte 0
    apply_netem "$NS_S" "$VS" 25ms ""
    ;;
  S3)                                                      # RTT 50 + perte 1%
    apply_netem "$NS_C" "$VC" 25ms 1%
    apply_netem "$NS_S" "$VS" 25ms 1%
    ;;
  *)
    echo "scenario inconnu: $SCEN (attendu S0|S1|S3)" >&2
    exit 2
    ;;
esac

ip netns list
echo "setup $SCEN ok"
