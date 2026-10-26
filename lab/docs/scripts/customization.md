# Customising the lab harness

How to change what `scripts/run_benchmark.sh` and `scripts/extract_metrics.py`
actually measure, without breaking the cross-file agreements that make the output
trustworthy.

Read [`run-benchmark.md`](run-benchmark.md) and [`extract-metrics.md`](extract-metrics.md)
first if you have not; this document assumes you know what the default run does.
Commands below are shown as run from `lab/`, the directory that contains `run.sh`.

---

## 1. Ground rules

### 1.1 What needs an image rebuild

| Change | Rebuild? |
|---|---|
| Anything in `scripts/` | **No** — `./scripts` is bind-mounted into the container (`podman-compose.yml`) |
| `certs/setup_certs.sh` | No, same mount; but existing certificates are kept unless deleted, so remove `certs/*.crt` to regenerate |
| `podman-compose.yml`, `run.sh` | No — `run.sh` recreates the stack every run |
| `Dockerfile` (new package, different base image) | **Yes**: `podman rmi localhost/lab-tls-bench:latest && ./run.sh`. `run.sh` skips the build when the tag exists, so editing the Dockerfile alone changes nothing |

### 1.2 Invariants that must survive any edit

1. **The nine positional arguments** of `extract_metrics.py` are passed positionally at
   `run_benchmark.sh:110`. Reordering one without the other silently corrupts the CSV —
   the script does not validate its arguments beyond the count.
2. **The CSV schema lives in three places**: `HEADER` (`run_benchmark.sh:5`), the `out`
   list (`extract_metrics.py:74`), and the fallback `printf` (`:113`). All three must
   produce the same column order and the same number of columns.
3. **The artifact naming scheme** `trace_…pcapng` / `key_…log` / `client_…err` is what
   makes re-extraction (§9 of the extract-metrics doc) possible. Keep
   `<group>_d<delay>_l<loss>_r<run>` intact, or update the re-extraction recipe.
4. **Container-side paths** (`/raw_data`, `/scripts`, `/certs`, `eth0`,
   `172.28.0.2:4433`) must keep matching `podman-compose.yml`. Host-side paths are
   `lab/raw_data`, `lab/scripts`, `lab/certs`.
5. **The fallback IP pair** in `extract_metrics.py:51` must match the compose topology.
   It is only used when no bare SYN is found, but then it is the *only* thing
   identifying the client.
6. **`run_meta.txt` is append-only for the harness block.** `run.sh` truncates it with
   `>`, the harness appends with `>>`; anything else loses provenance.

### 1.3 Iterating quickly

The full matrix is ~25-30 minutes. For any change below, validate it first on a single
cell with one repetition:

```bash
cd lab
DELAY=0 LOSS=0 RUNS_PER_CASE=1 TLSGROUPS="X25519 X25519MLKEM768" ./run.sh
column -s, -t raw_data/benchmark_results.csv
```

---

## 2. Pick a scenario without editing anything

| Goal | Command |
|---|---|
| One cell, both algorithms | `DELAY=50 LOSS=2 ./run.sh` |
| One algorithm only | `TLSGROUPS=X25519 ./run.sh` |
| Three algorithms, more repetitions | `TLSGROUPS="X25519 X25519MLKEM768 SecP256r1MLKEM768" RUNS_PER_CASE=50 ./run.sh` |
| Unimpaired baseline | `DELAY=0 LOSS=0 ./run.sh` |
| Quick smoke test (4 runs) | `DELAY=20 LOSS=1 RUNS_PER_CASE=2 ./run.sh` |

`TLSGROUPS` values must be accepted by the OpenSSL 3.5 in the image. The list in the
reference image is:

```console
$ podman exec tls_client openssl list -tls1_3 -tls-groups
secp256r1:secp384r1:secp521r1:x25519:x448:brainpoolP256r1tls13:…:MLKEM512:MLKEM768:
MLKEM1024:SecP256r1MLKEM768:X25519MLKEM768:SecP384r1MLKEM1024
```

Note the case: the harness matches with `grep -Fix`, so `x25519` and `secp256r1` are
*not* accepted even though the same curves appear in the ClientHello the server offers.
The TLS 1.3 group names usable here are `X25519`, `X25519MLKEM768`,
`SecP256r1MLKEM768`, `SecP384r1MLKEM1024`, `MLKEM512/768/1024`, `x25519`, `x448`, the
`secp*`/`brainpool*` curves and `ffdhe*`. Re-check after any OpenSSL bump.

Adding an environment knob later requires editing **two** places: the `${VAR:-default}`
in `run_benchmark.sh` and the forwarding loop at `run.sh:61` (`podman exec` does not
inherit the host environment — this is the single most common reason a new variable
appears to be ignored).

---

## 3. Interleave or randomise the run order

Default order is cell → algorithm → 30 contiguous repetitions, which means all 30
measurements of one algorithm sit in one contiguous block. Two reasons to change that:
a drifting host load then biases one algorithm, and any state that builds up over time
(local port exhaustion, ARP cache warming, thermal behaviour) correlates with algorithm
instead of being spread across the design.

**Interleave algorithms** — swap the two loops at `run_benchmark.sh:132-138`:

```bash
for cell in "${CELLS[@]}"; do
  delay="${cell%%:*}"; loss="${cell##*:}"
  for run in $(seq 1 "$RUNS_PER_CASE"); do          # repetitions outermost
    for group in "${TLSGROUPS[@]}"; do
      execute_case "$delay" "$loss" "$group"
    done
  done
done
```

`execute_case` re-applies the qdisc per call, which is now once per (cell, algorithm,
run) instead of once per (cell, algorithm). That is still correct — `apply_qdisc` calls
`clear_qdisc` first — but it adds a `tc` round trip per run and changes which repetition
the *first* run of each block sits in.

**Shuffle the full plan** — build a flat list of cases and iterate it shuffled once, so
the order is fixed for the whole run but not predictable:

```bash
mapfile -t CASES < <(
  for cell in "${CELLS[@]}"; do
    for group in "${TLSGROUPS[@]}"; do
      for run in $(seq 1 "$RUNS_PER_CASE"); do echo "$cell:$group:$run"; done
    done
  done | shuf
)
for c in "${CASES[@]}"; do
  IFS=: read -r cell group run <<< "$c"
  IFS=: read -r delay loss <<< "$cell"
  execute_case "$delay" "$loss" "$group"          # $run is no longer used for names
done
```

Note the second form breaks artifact naming: `execute_case` numbers runs from its own
loop (`:72`), so a shuffled order would overwrite `trace_…_r1.pcapng` thirty times.
Pass the original run id through instead — either add a `run` parameter to
`execute_case` or derive the name outside it. Also record the shuffled order in
`run_meta.txt` (the block at `:124-130`) or the dataset becomes unreproducible.

Verification: `TOTAL_CASES` is unaffected, so the progress bar must still reach
`[720/720]`, and `raw_data/benchmark_results.csv` must have 721 lines with 720 distinct
`(algorithm, egress_delay_ms, egress_loss_pct, run_id)` combinations:

```bash
tail -n +2 raw_data/benchmark_results.csv | cut -d, -f2-5 | sort | uniq -d | head   # must be empty
```

Columns 2-5 are `run_id,algorithm,egress_delay_ms,egress_loss_pct`, the composite key
of a row; include column 6 (`status`) and you will "find" duplicates that are just two
repetitions of the same cell.

---

## 4. Change the measurement matrix and the impairment

### 4.1 Different latency/loss grid

The matrix is hard-coded at `run_benchmark.sh:28-36` on purpose (see the comment at
`:12-14`). To change the design, edit the loop *and* the comment, then update
`lab/README.md` §1 (which states 721 lines) and its "Overrides" section.

```bash
else
  for delay in 0 10 40 80 150; do              # was: 0 20 50 100
    if (( delay <= 10 )); then
      CELLS+=("${delay}:0")
    else
      for loss in 0 0.5 3 7 15; do             # was: 0 1 2 5 10
        CELLS+=("${delay}:${loss}")
      done
    fi
  done
fi
```

Fractions are fine here: the `^[0-9]+$` guard at `:21` validates only the `DELAY`/`LOSS`
*environment override*, and `netem` itself accepts `loss 0.5%`. A `loss` of `0.5` in the
matrix therefore works but cannot be reproduced through the env override without
relaxing that regex — a good reason to prefer the declarative form:

```bash
MATRIX=(
  "0:0" "10:0" "10:2"
  "40:0" "40:1" "40:5"
  "80:0" "80:2" "80:10"
)
CELLS=("${MATRIX[@]}")
```

`TOTAL_CASES` (`:55`) recomputes automatically, and `cells:` in `run_meta.txt` records
the resolved list, so the provenance stays truthful.

### 4.2 Jitter, correlation, rate limiting, reordering

`apply_qdisc` (`:60-66`) passes exactly two `netem` parameters. Replace its body:

```bash
apply_qdisc() {
  local delay="$1" loss="$2"
  clear_qdisc
  if (( delay > 0 || loss > 0 )) || [[ -n "${RATE:-}" ]]; then
    local args=(delay "${delay}ms")
    [[ -n "${JITTER:-}" ]] && args+=( "${JITTER}ms" distribution "${DIST:-normal}" )
    args+=( loss "${loss}%" )
    [[ -n "${CORRELATION:-}" ]] && args+=( "${CORRELATION}%" )
    [[ -n "${REORDER:-}" ]] && args+=( reorder "${REORDER}%" )
    [[ -n "${RATE:-}" ]] && args+=( rate "${RATE}" )
    tc qdisc add dev eth0 root netem "${args[@]}"
  fi
}
```

Forward the new variables in `run.sh:61` as well, e.g.

```bash
JITTER=5 CORRELATION=25 RATE=10mbit ./run.sh   # after adding the names to the loop
```

Effects on the dataset: jitter widens the spread of every timing column, so 30
repetitions may no longer be enough; `loss X% Y%` makes losses bursty and correlated
(TCP will retransmit whole flights at once); `reorder` needs `gap` or `delay` to be set
or `netem` refuses the qdisc; `rate` turns the experiment into a bandwidth study and the
per-connection duration becomes dominated by the transfer.

Verify the qdisc is what you think it is before trusting 60 connections:

```bash
podman exec tls_client tc -s qdisc show dev eth0
```

### 4.3 Per-run pacing

The two `sleep 1` (`:86` and `:105`) dominate the wall-clock cost, and `:105` is load
-bearing for the capture. Make them explicit rather than tuning the literal:

```bash
CAPTURE_ARM="${CAPTURE_ARM:-1}"      # before traffic
CAPTURE_DRAIN="${CAPTURE_DRAIN:-1}"  # before kill -TERM
```

Lowering `CAPTURE_DRAIN` to 0 or 0.2 will produce empty or truncated pcapng files; if
you need a faster loop, cut `RUNS_PER_CASE` or the matrix size instead.

---

## 5. Retarget the server or the client addresses

Five hard-coded places, all of which must move together:

| Location | What |
|---|---|
| `podman-compose.yml:11,36` | the two fixed IPv4 addresses and the subnet |
| `run.sh:47` | readiness probe `nc -z 172.28.0.2 4433` |
| `run_benchmark.sh:91-94` | `-connect`, `-servername`, `-CAfile`, `-verify_hostname` |
| `extract_metrics.py:51` | fallback client/server pair |
| `run_benchmark.sh:46` | `[[ -e /sys/class/net/eth0 ]]` — only valid because the client is the impaired interface |

To change the server address inside the lab, e.g. to `172.28.0.4` on port 8443:

```bash
# podman-compose.yml
  tls_server:
    networks:
      bench_net:
        ipv4_address: 172.28.0.4
    command: openssl s_server -cert /certs/server.crt -key /certs/server.key
             -accept 8443 -www -quiet -tls1_3
```

and then, in `run_benchmark.sh`:

```bash
      -connect 172.28.0.4:8443 \
      -servername tls-server \
      -CAfile /certs/ca.crt \
      -verify_hostname tls-server \
```

and in `run.sh:47`:

```bash
  if podman exec tls_client sh -c 'nc -z 172.28.0.4 8443' >/dev/null 2>&1; then
```

`extract_metrics.py:51` needs **no** change: client and server are inferred from the
first bare SYN. Leave the fallback only if the compose addresses are still
`172.28.0.3`/`.2`. If you want the fallback to be honest, parameterise it or delete it —
a stale constant is worse than a loud failure:

```python
if client is None:
    print("no bare SYN in capture; cannot identify client", file=sys.stderr)
    client = server = None            # every predicate then matches nothing → empty timings
```

Certificate names must follow too: `-servername`/`-verify_hostname` must match the SAN
that `certs/setup_certs.sh:31` bakes into the certificate
(`subjectAltName=DNS:tls-server`). That script exits early when the four certificate
files already exist, so changing the hostname means removing them first — otherwise
`setup_certs.sh` keeps serving the old name and every run fails verification:

```bash
rm -f certs/ca.crt certs/ca.key certs/server.crt certs/server.key
# edit certs/setup_certs.sh, then re-run ./run.sh (it calls setup_certs.sh itself)
```

Verification:

```bash
DELAY=0 LOSS=0 RUNS_PER_CASE=1 ./run.sh
podman exec tls_client tshark -r /raw_data/trace_X25519_d0_l0_r1.pcapng -T fields -e ip.src -e ip.dst | sort -u
```

---

## 6. Change the connection itself

### 6.1 Larger or different request payload

The request is a single `printf` at `run_benchmark.sh:89`:

```bash
PAYLOAD_BYTES="${PAYLOAD_BYTES:-0}"
if (( PAYLOAD_BYTES > 0 )); then
  # one GET request with a long path/query, so the request itself crosses segments
  { printf 'GET /'
    head -c "$PAYLOAD_BYTES" /dev/zero | tr '\0' 'a'
    printf ' HTTP/1.1\r\nHost: tls-server\r\nConnection: close\r\n\r\n'; } |
    timeout --foreground 15s openssl s_client …
else
  printf 'GET / HTTP/1.1\r\nHost: tls-server\r\nConnection: close\r\n\r\n' |
    timeout --foreground 15s openssl s_client …
fi
```

`…` stands for the unchanged `openssl s_client` invocation that follows the `printf` in
the real script; `PAYLOAD_BYTES` also has to be added to the forwarding loop at
`run.sh:61` to be usable from the host.

Two effects to expect: `app_response_ms` grows because `openssl s_server -www` must
receive and answer a bigger request, and with a path this long the request spans
multiple segments, which changes the loss exposure of `request` — `tls_to_app_ms`
becomes partly a retransmission metric. Note the `-www` handler answers with its own
fixed status page regardless of the path, so the response size does not track
`PAYLOAD_BYTES`.

### 6.2 Longer or shorter client timeout

```bash
CLIENT_TIMEOUT="${CLIENT_TIMEOUT:-15s}"
...
timeout --foreground "$CLIENT_TIMEOUT" openssl s_client …
```

As with `PAYLOAD_BYTES`, add the name to the forwarding loop at `run.sh:61`.

Keep `--foreground`. Removing it makes `timeout` signal a different process group, and
`openssl s_client` may survive the timeout — leaving `tcpdump` to be killed by the
`EXIT` trap with an unfinished capture.

Under heavy loss a 15 s timeout can also cut off retransmissions that would have
succeeded; the row is then `fail` with `client_exit=124`, which is a legitimate data
point but must be counted as such, not silently dropped.

### 6.3 A different TLS client

Replace the `openssl s_client` invocation at `:89-98`. Requirements for the substitute:

- Force the group (`-groups` equivalent, e.g. `curl --curves`/`--tlsv1.3`, or Python
  `ssl` with `set_ecdh_curve('X25519MLKEM768')` — verify support in your build).
- Write a key log, or the metrics degrade silently (see
  [`extract-metrics.md` §5](extract-metrics.md#5-the-key-log-is-not-optional)).
- Emit one request and close (`Connection: close`), otherwise the run waits for the
  timeout and the capture ends mid-stream.
- Write to stdout only; diagnostics belong in `2>>"$err"` so the artifact set stays
  complete.

If the new client is not OpenSSL, also drop the `OpenSSL 3.5.x` preflight (`:45`) or the
group check (`:48-52`) will reject a perfectly good setup.

---

## 7. Change the CSV schema

Adding a column means editing **three** files' worth of places, in the same order.

Example: record the size of the ClientHello, the quantity that actually differs between
`X25519` and the hybrid (231 vs 1407 TLS bytes in the reference captures).

**1. `extract_metrics.py` — add the value to the row** (`:74-76`):

```python
def first_len(predicate):
    for row in rows:
        if predicate(row):
            value = f(row, "tcp.len")
            return int(value) if value is not None else ""
    return ""

client_hello_bytes = first_len(
    lambda r: r["ip.src"] == client and "1" in r["tls.handshake.type"].split(","))

out = [timestamp, run_id, group, delay, loss, status, client_rc,
       ms(syn, synack), ms(client_hello, finished), ms(finished, request),
       ms(request, response), ms(syn, response), client_hello_bytes]
```

**2. `run_benchmark.sh` — extend `HEADER`** (`:5`), keeping the order identical:

```bash
HEADER="timestamp,run_id,algorithm,egress_delay_ms,egress_loss_pct,status,client_exit,tcp_handshake_ms,tls_handshake_ms,tls_to_app_ms,app_response_ms,e2e_ms,client_hello_bytes"
```

**3. `run_benchmark.sh` — extend the fallback row** (`:113-114`). It prints 7 values and
then five empty fields (12 columns); a thirteenth column needs six:

```bash
    printf '%s,%s,%s,%s,%s,%s,%s,,,,,\n' \
      "$ts" "$run" "$group" "$delay" "$loss" "$status" "$rc" >> "$OUT"
# becomes
    printf '%s,%s,%s,%s,%s,%s,%s,,,,,,\n' \
      "$ts" "$run" "$group" "$delay" "$loss" "$status" "$rc" >> "$OUT"
```

Mis-counting this is the most common way to silently break the dataset: the fallback
path only triggers on a lost capture, so a wrong field count surfaces weeks later, in
the rows nobody re-checks. Assert it instead:

```bash
python3 - <<'PY'
import csv
rows = list(csv.reader(open("raw_data/benchmark_results.csv")))
header, data = rows[0], rows[1:]
assert all(len(r) == len(header) for r in data), [(i, len(r)) for i, r in enumerate(data) if len(r) != len(header)]
print(f"{len(header)} columns, {len(data)} rows, all consistent")
PY
```

**4. Update `lab/README.md` §6** (the CSV format block and the column table) so the
documented schema matches the code.

Other useful additions with the same three code edits: TCP retransmission counts
(`tcp.analysis.retransmission` needs adding to `fields` at `:14-18` too), capture
duration (`last − first frame.time_epoch`), the resolved OpenSSL version written into
every row, or the negotiated cipher suite (`tls.handshake.cipher_suite`).

---

## 8. Change capture behaviour

| Goal | Change |
|---|---|
| Capture each direction separately | Replace `:84` with two `tcpdump` invocations, `tcpdump -i eth0 -Q in -w …_in.pcapng` and `-Q out`, both with `-U`, and terminate both. Direction filtering needs libpcap ≥ 1.9 with a `tcpdump` that exposes `-Q` (4.99+): check `tcpdump --help` in the image first (4.99 exposes `-Q in\|out\|inout`). `extract_metrics.py` would then need both files merged or run once per direction |
| Longer snapshot / no truncation | `-s 0` on `tcpdump` (currently 262144 by default); only matters for large segments |
| Filter out background traffic | Add a BPF filter, e.g. `tcpdump -i eth0 -U 'tcp port 4433' -w "$pcap"` — fewer junk frames, but a filter that excludes the SYN makes every metric empty |
| Stop recording key material | Drop `-keylogfile "$keylog"` at `:97`; expect `tls_handshake_ms` and `tls_to_app_ms` to go empty for every row ([`extract-metrics.md` §5](extract-metrics.md#5-the-key-log-is-not-optional)) |
| Keep only successful runs in the CSV | Filter on `status` when building the dataset, not in the loop — deleting rows in the loop would leave `total_runs:` in `run_meta.txt` inconsistent with the file |
| Prune captures during the run | Add a retention step after `execute_case`; `raw_data/` is otherwise never cleaned, so a matrix change accumulates the previous matrix's captures and disk grows silently |

---

## 9. Re-enable resource measurement (RSS/CPU)

The previous harness measured peak RSS and CPU time of `openssl s_client` with GNU
`time`; it was removed from this branch, including its three CSV columns. To bring it
back:

1. **`Dockerfile`** — add the `time` package (`apk add --no-cache … time`; BusyBox
   provides a `time` *builtin*, not `/usr/bin/time`). This change **does** require
   `podman rmi localhost/lab-tls-bench:latest && ./run.sh`.
2. **`run_benchmark.sh`** — wrap the client and read the output:

   ```bash
   res="/raw_data/res_${group}_d${delay}_l${loss}_r${run}.txt"
   /usr/bin/time -f '%M|%U|%S' -o "$res" timeout --foreground 15s openssl s_client …
   # after the run:  rss|user|system  →  three new columns, in ms for the last two
   ```

   Note `/usr/bin/time` measures `timeout`, whose child is `openssl`; the reported RSS
   is the peak of any single process in the tree, and user/sys CPU are summed over the
   tree. `rc=$?` still refers to `timeout`, since `/usr/bin/time` propagates it.
3. **Schema** — extend `HEADER`, the `out` list and the fallback `printf` as in §7, and
   document the columns in `lab/README.md` §6.

The captures already contain everything needed to derive CPU and memory behaviour
without rerunning anything, so consider whether a new run is necessary at all.

---

## 10. Run outside the default topology

The harness is happy in any container where the contract in
[`README.md` §3](README.md#3-runtime-contract) holds — `eth0`, `/raw_data`, `/certs`,
`CAP_NET_ADMIN`, `CAP_NET_RAW`, OpenSSL 3.5, `tshark`. For example, a single container
acting as both client and server:

- Loopback has no `eth0`-style separate interface to impair; either use a `dummy`
  interface plus a bridge, or accept that `-i lo` captures appear twice (both
  directions) and netem must be applied per direction.
- `tcpdump` on loopback with `netem` does not delay packets the way a real link does;
  validate any measurement before trusting it.
- `extract_metrics.py` still infers client/server from the first bare SYN, which works,
  but both endpoints share one `ip.src` vocabulary — make sure the two sides have
  distinct addresses.

For a client outside Podman entirely (physical host, remote server), keep the script and
change only the `eth0`/address constants: the capture must sit on the same interface the
impairment does, otherwise `tcp_handshake_ms` and the timing boundaries stop describing
the same path.

---

## 11. Verification checklist after every change

```bash
# 1. syntax
bash -n scripts/run_benchmark.sh
python3 -m py_compile scripts/extract_metrics.py

# 2. a four-run smoke test
DELAY=0 LOSS=0 RUNS_PER_CASE=1 TLSGROUPS="X25519 X25519MLKEM768" ./run.sh

# 3. one row per connection, schema consistent, non-empty timings
tail -n +2 raw_data/benchmark_results.csv | wc -l            # 4
python3 -c "import csv;r=list(csv.reader(open('raw_data/benchmark_results.csv')));print(len(r[0]),{len(x) for x in r[1:]})"

# 4. the metrics are plausible, not empty and not identical
column -s, -t raw_data/benchmark_results.csv

# 5. the interface was left clean — only checkable while the stack is still up,
#    so run this from a second shell during a long run, or after podman-compose up
podman exec tls_client tc qdisc show dev eth0                # noqueue once the harness exits

# 6. provenance describes what actually ran
cat raw_data/run_meta.txt          # total_runs: must equal the CSV data-row count
```

Then, before the real run: confirm `TOTAL_CASES` in the banner is what you expect
(`cells × groups × RUNS_PER_CASE`), confirm `key_*.log` files are non-empty for the runs
you just produced (`ls -l raw_data/key_*.log | awk '$5==0'` should print nothing), and
confirm the CSV row count matches `total_runs:`.

---

## 12. Traps

- **Trusting `status` as a success flag.** It reports the *client*, not the capture. A
  lost pcap yields `status=ok` with empty timings.
- **Comparing `tcp_handshake_ms` across delays.** It stays at ~0.04-0.10 ms from 0 to
  100 ms of configured delay, because both endpoints of that interval are stamped at the
  same post-netem boundary; only `tls_to_app_ms` and `e2e_ms` carry the delay (see
  [`extract-metrics.md` §8](extract-metrics.md#8-measurement-caveats-read-this-before-analysing)).
- **Editing `Dockerfile` and rerunning.** Nothing rebuilds; the image tag already exists.
- **Adding an env var in `run_benchmark.sh` only.** It will be empty in the container
  and silently fall back to its default. Add it to the `run.sh:61` forwarding loop.
- **Renaming artifacts.** Re-extraction and the recipes in these docs depend on the
  `<group>_d<delay>_l<loss>_r<run>` scheme.
- **Mixing `raw_data/` from different matrices.** The directory is never cleared, and
  `benchmark_results.csv` is truncated each run — so captures from an old matrix sit
  next to a new CSV. Filter by file name or move the old directory aside before a run.
- **Assuming the matrix is still 720 runs after editing `DELAY`/`LOSS`.** A single-cell
  override prints the warning at `:26` to stderr; it is easy to miss in a long log.
- **Believing `tc netem` sees wire segments.** With segmentation offload the qdisc
  receives the coalesced skb, so large hybrid flights are impaired as one unit
  ([`extract-metrics.md` §7](extract-metrics.md#7-worked-walkthrough-x25519mlkem768-same-cell)).