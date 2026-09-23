# Other Tools Cheatsheet

Every smaller tool the pipeline leans on, beyond Podman, OpenSSL, tc, and the
Python stack. Sources: `lab/scripts/run_benchmark.sh`, `lab/scripts/extract_metrics.py`,
`lab/run.sh`, and the Dockerfiles.

## 1. tshark (Wireshark CLI) — packet capture + metrics extraction

Two distinct roles: **live capture** in the harness and **offline read** in
`extract_metrics.py`.

### Live capture (`lab/scripts/run_benchmark.sh:69-73`)

```bash
tshark -i eth0 -w "$pcap" -q >/dev/null 2>"$err" &
local tshark_pid=$!
sleep 1                                  # let capture initialise
...
sleep 1                                  # drain libpcap buffer before TERM
kill -TERM "$tshark_pid" 2>/dev/null || true
wait "$tshark_pid" 2>/dev/null || true
```

- `-i eth0` — capture interface (client container).
- `-w file.pcapng` — write raw capture.
- `-q` — quiet: suppress per-packet console output.
- Output: `lab/raw_data/trace_<algo>_d<delay>_l<loss>_r<run>.pcapng`.
- Requires `NET_RAW` capability (`podman-compose.yml:27-29`).

### Offline read (`lab/scripts/extract_metrics.py:15-25`)

```bash
tshark -r "$pcap" -T fields \
  -E "separator=$(printf '\t')" -E "occurrence=a" \
  -e frame.time_epoch -e ip.src -e ip.dst -e tcp.stream \
  -e tcp.flags.syn -e tcp.flags.ack -e tcp.len \
  -e tls.handshake.type -e http.request -e http.response.code \
  [ -o tls.keylog_file:$keylog ]        # only if keylog is non-empty
```

- `-r pcap` — read mode.
- `-T fields -e ...` — emit only named fields, one line per packet.
- `-E occurrence=a` — emit **all** occurrences (multiple values comma-joined).
- `-o tls.keylog_file:` — supply TLS 1.3 secrets from `s_client -keylogfile`
  for **offline decryption**.

The parser then derives 4 phases from marker packets (`extract_metrics.py:65-91`):

| Phase metric | From / to | Packet predicate |
|-------------|-----------|------------------|
| `tcp_handshake_ms` | SYN → SYN-ACK | `ip.src==client & SYN & !ACK` → server SYN+ACK |
| `tls_handshake_ms` | ClientHello → Finished | `tls.handshake.type` 1 → 20 |
| `tls_to_app_ms` | Finished → request | server Finished → first HTTP GET |
| `app_response_ms` | request → response | HTTP GET → server response |
| `e2e_ms` | SYN → response | full connection |

## 2. GNU time `/usr/bin/time`

Measures process resource use with a custom format (`run_benchmark.sh:76-84`):

```bash
/usr/bin/time -f '%M|%U|%S' -o "$memf" timeout --foreground 15s openssl s_client ...
```

- `-f '%M|%U|%S'` — format string: `%M` MaxRSS (KB), `%U` user CPU (s),
  `%S` sys CPU (s); `|` delimits for easy parsing.
- `-o file` — write to file (not stderr), so it can sit on a pipe.
- Parsed by `read_mem_file` (`run_benchmark.sh:38-42`): `IFS='|' read -r ...`,
  CPU seconds converted to ms with `awk`.

Note the **hard path** `/usr/bin/time` — the shell keyword `time` has no
`-f`/`-o` and would silently break (`command -v /usr/bin/time` guard at
`run_benchmark.sh:15`).

## 3. nc (netcat-openbsd) — TCP port probe

```bash
podman exec tls_client sh -c 'nc -z 172.28.0.2 4433'
```
`lab/run.sh:41` inside the 30-attempt liveness loop. `-z` = zero-I/O scan: just
probe reachability, exit 0 on success. Alpine package: `netcat-openbsd`.

## 4. ss (iproute2) — listening-socket check

```bash
podman exec tls_server sh -c "ss -ltn | grep -q ':$PORT '"
```
`ss -ltn` lists TCP listeners numerically, no reverse-DNS. Used by the legacy
MVP harness under `draft/` (excluded from this doc set); in the current lab the
readiness probe is `nc -z` (`run.sh:41`) and the server exits the moment
`run_benchmark.sh` finishes, so no `ss` call exists in the committed code.

## 5. awk — inline math (the pipeline's calculator)

```bash
openssl version | awk '{print $2}'                       # 3.5.8
awk "BEGIN{printf \"%.1f\", $MEM_CPU_U * 1000}"          # seconds -> ms, 1 decimal
```
`run_benchmark.sh:16,48-49`. The legacy MVP (`draft/`, excluded from this doc
set) also used `awk -F': ' '...'` as a h:m:s → seconds converter.

## 6. grep — pattern filtering

```bash
openssl list -tls1_3 -tls-groups 2>/dev/null | tr ':' '\n' | grep -Fix "$group"
```
- `-F` literal string (no regex metacharacter surprises),
- `-i` case-insensitive,
- `-x` whole-line match.

## 7. tr / seq / date / timeout / stat

```bash
tr ':' '\n'        # split the colon-separated TLS group list        run_benchmark.sh:20
seq 1 30           # repeat counts                                    run.sh:40, run_benchmark.sh:56
date +%s%3N        # epoch milliseconds timestamp                     run_benchmark.sh:62
timeout --foreground 15s CMD   # kill command after 15 s wall time    run_benchmark.sh:80
stat -c '%s' "$pcap"          # file size (bandwidth proxy)  (legacy MVP, draft/)
```

`--foreground` matters: it lets the wrapped command keep the foreground
terminal group so Ctrl-C / signal propagation behaves.

## 8. Coreutils used across the lab

Small GNU coretools that show up in the harness, orchestration scripts and
Dockerfiles.

```bash
cat "$f"                      # read GNU-time output file         run_benchmark.sh:46
cat > "$CERTS/server.ext" <<'EOF' ... EOF   # write ext file      setup_certs.sh:27-32
dirname "${BASH_SOURCE[0]}"   # script dir in the ROOT idiom      run.sh:4, run_analysis.sh:4, setup_certs.sh:4
pwd                           # resolve the script directory      run.sh:4, run_analysis.sh:4
mkdir -p raw_data certs scripts                 # host dirs       run.sh:26, setup_certs.sh:6, run_benchmark.sh:9, run_analysis.sh:26
chmod +x certs/setup_certs.sh scripts/run_benchmark.sh            run.sh:27
chmod 600 "$CERTS"/*.key      # private keys                      setup_certs.sh:41
rm -f "$CERTS"/{ca.crt,ca.key,ca.srl,server.crt,server.csr,server.key,server.ext}   setup_certs.sh:13
rm -f "$pcap" "$keylog" "$err" "$memf"          # fresh per run   run_benchmark.sh:68
sleep 1                       # let tshark init / drain           run.sh:44, run_benchmark.sh:71,91, Dockerfile:10
echo "message" >&2            # diagnostics to stderr             many
```

`kill -TERM` / `wait` / `exec` / `printf` are bash builtins (see `01-bash.md`);
the *primary owner* of every command is tabulated in `00-INDEX.md` § Command
inventory.

## 9. apk (Alpine package manager)

Retry wrapper around `apk add` for flaky mirrors (`lab/Dockerfile:4-12`):

```bash
apk_add_retry() {
  i=0
  while ! apk add --no-cache "$@"; do
    i=$((i+1))
    [ "$i" -ge 5 ] && { echo "apk: abandon apres 5 tentatives" >&2; exit 1; }
    sleep 3
  done
}
```

`tshark` is installed in a **separate layer** with its own retry so a failure
there does not re-pull the whole base set (`lab/Dockerfile:21-31`).

## 10. pip freeze — environment snapshot

```python
subprocess.run([sys.executable, "-m", "pip", "freeze"],
               capture_output=True, text=True)
```
`lab/scripts/analysis/analyse.py:29` — writes `environ.txt` (Python version +
platform + full transitive freeze) for reproducibility.