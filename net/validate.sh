#!/usr/bin/env bash
# Valide RTT + perte d'un scenario (ping -c 100). Ecrit un rapport de validation.
# Usage: sudo net/validate.sh <S0|S1|S3>
set -euo pipefail
SCEN="${1:-S0}"
REPORT="${QV_REPORT_DIR:-data/metadata}/net_validation_${SCEN}.txt"
mkdir -p "$(dirname "$REPORT")"

case "$SCEN" in
  S0) TARGET_RTT=0; TARGET_LOSS=0; DELAY="" ;;
  S1) TARGET_RTT=50; TARGET_LOSS=0; DELAY="delay 25ms" ;;
  S3) TARGET_RTT=50; TARGET_LOSS=1; DELAY="delay 25ms loss 1%" ;;
  *) echo "scenario inconnu: $SCEN" >&2; exit 2 ;;
esac

{
  echo "validation reseau - scenario $SCEN"
  echo "genere: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "cible: RTT=${TARGET_RTT}ms perte=${TARGET_LOSS}% netem=$DELAY"
  echo "--- ping -c 100 ns_client -> ns_server (10.0.0.2) ---"
  ip netns exec ns_client ping -c 100 -i 0.02 10.0.0.2 || true
  echo "--- tc qdisc ---"
  ip netns exec ns_client tc -s qdisc show dev veth-c || true
  ip netns exec ns_server tc -s qdisc show dev veth-s || true
} | tee "$REPORT"

echo "rapport de validation: $REPORT"
