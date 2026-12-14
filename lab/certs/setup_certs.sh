#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CERTS="$ROOT/certs"
mkdir -p "$CERTS"
umask 077

if [[ -s "$CERTS/ca.crt" && -s "$CERTS/ca.key" && -s "$CERTS/server.crt" && -s "$CERTS/server.key" ]]; then
  exit 0
fi

rm -f "$CERTS"/{ca.crt,ca.key,ca.srl,server.crt,server.csr,server.key,server.ext}

openssl req -x509 -newkey ed25519 -nodes \
  -keyout "$CERTS/ca.key" -out "$CERTS/ca.crt" -days 365 \
  -subj "/CN=TLS Benchmark Root CA" \
  -addext "basicConstraints=critical,CA:TRUE,pathlen:1" \
  -addext "keyUsage=critical,keyCertSign,cRLSign" \
  >/dev/null 2>&1

openssl req -newkey ed25519 -nodes \
  -keyout "$CERTS/server.key" -out "$CERTS/server.csr" \
  -subj "/CN=tls-server" \
  >/dev/null 2>&1

openssl x509 -req -in "$CERTS/server.csr" \
  -CA "$CERTS/ca.crt" -CAkey "$CERTS/ca.key" -CAcreateserial \
  -out "$CERTS/server.crt" -days 365 \
  >/dev/null 2>&1

rm -f "$CERTS/server.csr" "$CERTS/ca.srl"
chmod 600 "$CERTS"/*.key
