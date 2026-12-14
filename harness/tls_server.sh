#!/usr/bin/env bash
# Serveur TLS 1.3: un seul groupe, cipher unique, sans reprise (TLS-01..TLS-06).
# Usage: tls_server.sh <port> <group>
set -euo pipefail
PORT="${1:-4433}"
GROUP="${2:-x25519}"
CERT_DIR="${CERT_DIR:-/certs}"
exec openssl s_server \
  -cert "$CERT_DIR/server.crt" \
  -key "$CERT_DIR/server.key" \
  -accept "$PORT" \
  -www \
  -quiet \
  -tls1_3 \
  -ciphersuites "TLS_AES_128_GCM_SHA256" \
  -groups "$GROUP" \
  -num_tickets 0 \
  -no_ticket \
  -no_resume_ephemeral
