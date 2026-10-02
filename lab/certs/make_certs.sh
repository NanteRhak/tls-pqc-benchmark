#! /bin/bash
#
# Generate the self-signed localhost certificate used by every TLS 1.3
# handshake in this benchmark.
#
# Key algorithm: ECDSA P-256. This is NOT a default — it was chosen from
# measurement. See the commit that introduced this file for the numbers.
#
# Invariants:
#   * the same algorithm and the same parameters are used for BOTH benchmark
#     arms (X25519 and X25519MLKEM768), so the signing cost is a shared
#     constant that cancels in the paired difference;
#   * -nodes, because the benchmark cannot be asked for a passphrase;
#   * a SAN of DNS:localhost, because the client sends SNI "localhost"
#     (see -servername in the bench scripts) and verification must pass.

set -euo pipefail

CERTS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CN="${CN:-localhost}"
DAYS="${CERT_DAYS:-365}"
CERT="${CERTS_DIR}/server.crt"
KEY="${CERTS_DIR}/server.key"

if [ -f "${CERT}" ] && [ -f "${KEY}" ]; then
    echo "certificates already present in ${CERTS_DIR}, nothing to do"
    exit 0
fi

umask 077

openssl req -x509 \
    -newkey ec \
    -pkeyopt ec_paramgen_curve:P-256 \
    -nodes \
    -keyout "${KEY}" \
    -out "${CERT}" \
    -days "${DAYS}" \
    -subj "/CN=${CN}" \
    -addext "subjectAltName=DNS:${CN}"

chmod 600 "${KEY}"

echo "wrote ${CERT} and ${KEY} (ECDSA P-256, CN=${CN}, ${DAYS} days)"
