#!/usr/bin/env bash
# Detruit les namespaces et la paire veth.
set -euo pipefail
ip netns del ns_client 2>/dev/null || true
ip netns del ns_server 2>/dev/null || true
ip link del veth-c 2>/dev/null || true
echo "teardown ok"
