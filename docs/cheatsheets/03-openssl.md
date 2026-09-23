# OpenSSL Cheatsheet

The OpenSSL 3.5.x commands this project actually uses — certificate
generation, the TLS 1.3 test server, the benchmark client, and capability
checks. Sources: `lab/certs/setup_certs.sh`, `lab/podman-compose.yml`,
`lab/scripts/run_benchmark.sh`.

> Note: no `openssl.cnf` is used anywhere. All extensions are passed with
> `-addext` or via an inline extension file (`server.ext`).

## 1. Quick reference

| Task | Command |
|------|---------|
| Self-signed CA | `openssl req -x509 -newkey rsa:2048 -nodes -addext ...` |
| Create a CSR | `openssl req -newkey rsa:2048 -nodes -keyout ... -out ... -subj ...` |
| Sign a cert with the CA | `openssl x509 -req -in ... -CA ... -CAkey ... -CAcreateserial -extfile ...` |
| TLS 1.3 server | `openssl s_server -cert ... -key ... -accept 4433 -www -quiet -tls1_3` |
| Benchmark client | `openssl s_client -connect ... -groups <g> -keylogfile ... -tls1_3 -quiet` |
| Version check | `openssl version` → must be `3.5.*` |
| List TLS groups | `openssl list -tls1_3 -tls-groups` |

## 2. Certificate generation (`lab/certs/setup_certs.sh`)

**Step 1 — self-signed Root CA** (setup_certs.sh:15-20):

```bash
openssl req -x509 -newkey rsa:2048 -nodes \
  -keyout "$CERTS/ca.key" -out "$CERTS/ca.crt" -days 365 \
  -subj "/CN=TLS Benchmark Root CA" \
  -addext "basicConstraints=critical,CA:TRUE,pathlen:1" \
  -addext "keyUsage=critical,keyCertSign,cRLSign" \
  >/dev/null 2>&1
```

Flag meaning:
- `req -x509` — self-sign a certificate directly (no CSR round-trip).
- `-newkey rsa:2048` — generate a new RSA-2048 key on the fly.
- `-nodes` — no passphrase on the key ("**n**o **DES**").
- `-subj "/CN=..."` — subject DN without interactive prompts.
- `-addext "..."` — add an X.509 extension from the command line (OpenSSL ≥ 1.1.1).

**Step 2 — server CSR** (setup_certs.sh:22-25):

```bash
openssl req -newkey rsa:2048 -nodes \
  -keyout "$CERTS/server.key" -out "$CERTS/server.csr" \
  -subj "/CN=tls-server" \
  >/dev/null 2>&1
```

**Step 3 — inline extension file** `server.ext` (setup_certs.sh:27-32):

```bash
cat > "$CERTS/server.ext" <<'EOF'
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature,keyEncipherment
extendedKeyUsage=serverAuth
subjectAltName=DNS:tls-server
EOF
```

**Step 4 — sign the CSR with the CA** (setup_certs.sh:34-38):

```bash
openssl x509 -req -in "$CERTS/server.csr" \
  -CA "$CERTS/ca.crt" -CAkey "$CERTS/ca.key" -CAcreateserial \
  -out "$CERTS/server.crt" -days 365 -sha256 \
  -extfile "$CERTS/server.ext" \
  >/dev/null 2>&1
```

Security notes: `umask 077` before generation; `chmod 600 "$CERTS"/*.key`
after; transient `csr`/`ext`/`srl` files removed; everything regenerated only
if **any** of the four artifacts is missing (setup_certs.sh:12-14).

## 3. TLS 1.3 server ($s_server)

Long-running server that serves `GET /` over HTTP/1.1 with `-www`
(client-facing HTML status page):

```bash
openssl s_server \
  -cert /certs/server.crt \
  -key  /certs/server.key \
  -accept 4433 \
  -www \
  -quiet \
  -tls1_3
```
`lab/podman-compose.yml:12-19` (the container `command`).

- `-www` — answer HTTP requests with a status page (what the benchmark "GET" hits).
- `-tls1_3` — force TLS 1.3 only.
- `-quiet` — no connection banner/log noise.
- Default group set: the compose server does **not** pin `-groups`; it offers
  whatever the build provides (so the client drives the group choice).

## 4. Benchmark client ($s_client)

Per-connection client used for each measurement (`run_benchmark.sh:76-84`):

```bash
printf 'GET / HTTP/1.1\r\nHost: tls-server\r\nConnection: close\r\n\r\n' |
  /usr/bin/time -f '%M|%U|%S' -o "$memf" \
    timeout --foreground 15s openssl s_client \
      -connect 172.28.0.2:4433 \
      -servername tls-server \
      -CAfile /certs/ca.crt \
      -verify_hostname tls-server \
      -tls1_3 \
      -groups "$group" \
      -keylogfile "$keylog" \
      -quiet >/dev/null 2>>"$err"
```

Flag meaning:
- `-servername tls-server` — SNI (must match the cert SAN).
- `-CAfile /certs/ca.crt` — trust root.
- `-verify_hostname tls-server` — hostname verification against SAN/CN.
- `-groups "$group"` — **pin the key-exchange group** (`X25519` or `X25519MLKEM768`) — this is the measured variable.
- `-keylogfile "$keylog"` — dump TLS 1.3 keys for offline tshark decryption.
  Format: `CLIENT_RANDOM <hex> <secret>` lines (TLS 1.3 secret exports).
- `-quiet` — suppress the human-readable connection printout.

## 5. Group / capability checks

```bash
# Version gate — hard requirement for the hybrid group.
[[ "$(openssl version | awk '{print $2}')" == 3.5.* ]] || exit 1     # run_benchmark.sh:16

# Is X25519MLKEM768 available in this build?
openssl list -tls1_3 -tls-groups 2>/dev/null \
  | tr ':' '\n' | grep -Fix "$group"                                  # run_benchmark.sh:20
```
`openssl list -tls1_3 -tls-groups` prints supported groups for TLS 1.3
(OpenSSL 3.5+, where the hybrid `X25519MLKEM768` is native per draft-ietf-tls-hybrid-design).

## 6. What the project deliberately does NOT use

- `openssl s_time` / `openssl speed` (throughput benches — out of scope)
- `openssl ciphers` (cipher-suite listing)
- `openssl genpkey` (key generation; `req -newkey` is used instead)
- `openssl pkey` / `openssl pkcs12`
- Any `openssl.cnf` config file
- `verify` / `crl2pkcs7` / ...

If you need background, see `lab/report/report.md` for the methodology and
`lab/report/report_fr.md`/`report_fr.tex` for the IMRAD French write-up.