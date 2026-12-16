#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CERTS="$ROOT/certs"
mkdir -p "$CERTS"
umask 077

# Keep existing certificates only if they are already Ed25519; regenerate otherwise.
need_certs=1
if [[ -s "$CERTS/ca.crt" && -s "$CERTS/ca.key" && -s "$CERTS/server.crt" && -s "$CERTS/server.key" ]]; then
  if openssl x509 -in "$CERTS/server.crt" -noout -text 2>/dev/null | grep -qi "ed25519"; then
    need_certs=0
  fi
fi
if (( need_certs == 0 )); then
  exit 0
fi

rm -f "$CERTS"/{ca.crt,ca.key,ca.srl,server.crt,server.csr,server.key,server.ext}

openssl genpkey -algorithm ed25519 -out "$CERTS/ca.key" >/dev/null 2>&1
openssl req -x509 -new -key "$CERTS/ca.key" -out "$CERTS/ca.crt" -days 365 \
  -subj "/CN=TLS Benchmark Root CA" \
  -addext "basicConstraints=critical,CA:TRUE,pathlen:1" \
  -addext "keyUsage=critical,keyCertSign,cRLSign" \
  >/dev/null 2>&1

openssl genpkey -algorithm ed25519 -out "$CERTS/server.key" >/dev/null 2>&1
openssl req -new -key "$CERTS/server.key" -out "$CERTS/server.csr" \
  -subj "/CN=tls-server" \
  >/dev/null 2>&1

cat > "$CERTS/server.ext" <<'EOF'
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature
extendedKeyUsage=serverAuth
subjectAltName=DNS:tls-server
EOF

openssl x509 -req -in "$CERTS/server.csr" \
  -CA "$CERTS/ca.crt" -CAkey "$CERTS/ca.key" -CAcreateserial \
  -out "$CERTS/server.crt" -days 365 \
  -extfile "$CERTS/server.ext" \
  >/dev/null 2>&1

rm -f "$CERTS/server.csr" "$CERTS/server.ext" "$CERTS/ca.srl"
chmod 600 "$CERTS"/*.key
