# Artifacts and CSV — the data contract

Everything the harness leaves behind, and the rules that must hold for it to be usable.
`lab/raw_data/` is the lab's output directory (git-ignored): one capture, one key log
and one diagnostics file per connection, plus the aggregated CSV and the provenance file.

```
raw_data/
├── benchmark_results.csv                                   ← one row per connection
├── run_meta.txt                                            ← provenance (host + run plan)
├── trace_<group>_d<delay>_l<loss>_r<run>.pcapng            ← primary artifact
├── key_<group>_d<delay>_l<loss>_r<run>.log                 ← TLS secrets (SSLKEYLOGFILE)
└── client_<group>_d<delay>_l<loss>_r<run>.err              ← tcpdump + openssl stderr
```

The captures are the primary output; the CSV is a convenience index that can be
regenerated from them at any time (see
[`extract-metrics.md` §9](extract-metrics.md#9-re-extracting-metrics-from-existing-captures)).
This is the deliberate design decision behind the harness: **nothing is lost when the
analysis code is wrong**, only time.

---

## 1. Per-run artifacts

### 1.1 Naming scheme

```
<prefix>_<group>_d<delay>_l<loss>_r<run>.<ext>
```

| Field | Values | Encodes |
|---|---|---|
| `group` | `X25519`, `X25519MLKEM768`, … | the forced TLS group (from `TLSGROUPS`) |
| `delay` | integer ms | configured egress delay |
| `loss` | integer % | configured egress loss |
| `run` | 1 … `RUNS_PER_CASE` | repetition index **within** the (cell, group) pair |

The scheme is produced at `run_benchmark.sh:79-81` and is what makes the captures
self-describing: a file name alone tells you the experimental conditions, so a rebuild
from captures never has to consult the CSV to know which cell a run belongs to. It also
means **`run` is not globally unique** — run 7 of `X25519_d50_l2` and run 7 of
`X25519MLKEM768_d50_l2` are different connections. A primary key for a row is
`(algorithm, egress_delay_ms, egress_loss_pct, run_id)`.

Files are removed before each run (`:83`), so a capture is never a mixture of two
connections, but `raw_data/` itself is **never** cleared between runs: artifacts from an
earlier matrix remain, and only `benchmark_results.csv` is truncated. A dataset built
from the directory must therefore be filtered by name, or the old directory moved aside
first.

### 1.2 `trace_*.pcapng`

The pcapng written by `tcpdump -i eth0 -U -w …` on the client, i.e. **both directions**
of the traffic, taken on the impaired interface. Because `-U` packet-buffers the output
and the script waits one second before `kill -TERM`, a non-empty file is a complete
connection, up to the final `close_notify`/`FIN` exchange.

Reference sizes from a 4-run sample: 8.5-11 kB per connection. A full 720-run matrix is
therefore tens of megabytes.

Read them with `tshark`, not `tcpdump`:

```bash
podman exec tls_client tshark -r /raw_data/trace_X25519_d20_l1_r1.pcapng \
  -o tls.keylog_file:/raw_data/key_X25519_d20_l1_r1.log \
  -T fields -E separator='|' -E occurrence=a \
  -e frame.number -e frame.time_epoch -e ip.src -e tcp.len -e tls.handshake.type
```

Three properties to keep in mind when interpreting a capture (details and evidence in
[`extract-metrics.md` §7](extract-metrics.md#7-worked-walkthrough-x25519mlkem768-same-cell)
and §8.1):

- The capture may contain non-TCP frames — IPv6 neighbour discovery from the bridge
  appears as leading frames in some captures, with an empty `ip.src`.
- Captured frames are **pre-segmentation** (segmentation offload on the veth): a single
  captured frame carried 2497 TCP payload bytes for the hybrid server flight, more than
  the 1448-byte MSS. Captured frame count ≠ wire packet count, and `tcp.len` is not a
  segment size.
- Timestamps are **not** a single clock: outbound packets are stamped after netem has
  released them, inbound ones at local arrival. Comparing a packet's timestamp against
  the configured `egress_delay_ms` requires that model
  ([`extract-metrics.md` §8.1](extract-metrics.md#81-the-timestamp-model)).

### 1.3 `key_*.log`

The `SSLKEYLOGFILE` format written by `openssl s_client -keylogfile`, one per run
(`CLIENT_HANDSHAKE_TRAFFIC_SECRET`, `SERVER_HANDSHAKE_TRAFFIC_SECRET`, `EXPORTER_SECRET`
lines). It contains the session's secrets and **is credential-equivalent for that
capture** — never share a `raw_data/` directory.

It is not optional: without it, `tshark` cannot dissect the handshake and the metrics
degrade silently ([`extract-metrics.md` §5](extract-metrics.md#5-the-key-log-is-not-optional)).
A key log can legitimately be empty or near-empty for a connection that failed before
the key exchange; that is why the extraction script attaches it only when it is
non-empty.

### 1.4 `client_*.err`

Both diagnostic streams for one run, in one file: `tcpdump`'s stderr (`2>` at
`:84`) and `openssl s_client`'s stderr (`2>>` at `:98`). Because `tcpdump` writes its
summary on exit, the file reads tcpdump lines first, then the OpenSSL log:

```
tcpdump: listening on eth0, link-type EN10MB (Ethernet), snapshot length 262144 bytes
23 packets captured
23 packets received by filter
0 packets dropped by kernel
h=0 CN=tls-server
verify return:1
```

What to look for:

| Content | Meaning |
|---|---|
| `listen …` missing | `tcpdump` never started (missing `CAP_NET_RAW`) — the run will be a `status=ok` row with empty timings |
| `0 packets captured` | capture bound but saw nothing: qdisc still pending, or the client failed before connecting |
| `packets dropped by kernel` > 0 | the capture itself lost packets; metrics are then unreliable for that run |
| `verify return:1` | the chain verified against `/certs/ca.crt` — the happy path |
| `verify error` / `depth=0 … error=…` | certificate or hostname failure; the row will be `fail` |
| `timeout`-style absence of an OpenSSL error, with `0 packets captured` | the connection was killed mid-handshake |

This file is the first place to look for any run that misbehaved, because the CSV alone
cannot distinguish "client failed", "capture failed" and "capture fine".

---

## 2. `benchmark_results.csv`

### 2.1 Schema

```
timestamp,run_id,algorithm,egress_delay_ms,egress_loss_pct,status,client_exit,
tcp_handshake_ms,tls_handshake_ms,tls_to_app_ms,app_response_ms,e2e_ms
```

Written at `/raw_data/benchmark_results.csv` (host: `lab/raw_data/benchmark_results.csv`).
The header is written once at start-up (`run_benchmark.sh:40`); rows are appended, one
per connection, by `extract_metrics.py` or by the fallback `printf`.

| # | Column | Type | Source | Meaning |
|---|---|---|---|---|
| 1 | `timestamp` | int, epoch ms | `date +%s%3N` at run start (`:78`) | Wall-clock of the connection start |
| 2 | `run_id` | int | repetition counter | Index within the (cell, algorithm) pair, 1…`RUNS_PER_CASE` |
| 3 | `algorithm` | string | `TLSGROUPS` entry | Forced TLS group |
| 4 | `egress_delay_ms` | int | cell | Configured netem delay, one-way, client egress |
| 5 | `egress_loss_pct` | int | cell | Configured netem loss, client egress |
| 6 | `status` | `ok` \| `fail` | `openssl s_client` exit code (`:102`) | Client outcome only |
| 7 | `client_exit` | int | `rc` | Raw client exit code (`124` = `timeout` fired) |
| 8 | `tcp_handshake_ms` | float, 3 dp, or empty | SYN → SYN-ACK | **Not a link metric**: 0.04-0.10 ms at any delay, both endpoints sitting on the same post-netem boundary |
| 9 | `tls_handshake_ms` | float, 3 dp, or empty | ClientHello → server flight arrival | Server-side crypto and transmission; flat in `egress_delay_ms` |
| 10 | `tls_to_app_ms` | float, 3 dp, or empty | server flight → first client application data | Carries exactly one egress delay |
| 11 | `app_response_ms` | float, 3 dp, or empty | client request → server application data | Server's own processing |
| 12 | `e2e_ms` | float, 3 dp, or empty | SYN → server application data | Client-side end-to-end, ≈ 2 × `egress_delay_ms` |

Which columns move when `egress_delay_ms` moves is explained, with measured values, in
[`extract-metrics.md` §8.1](extract-metrics.md#81-the-timestamp-model).

Reference rows from an actual run (`DELAY=20 LOSS=1 RUNS_PER_CASE=2`):

```
timestamp,run_id,algorithm,egress_delay_ms,egress_loss_pct,status,client_exit,tcp_handshake_ms,tls_handshake_ms,tls_to_app_ms,app_response_ms,e2e_ms
1792006141515,1,X25519,20,1,ok,0,0.071,6.263,21.827,1.294,50.119
1792006143858,2,X25519,20,1,ok,0,0.063,4.659,21.857,1.656,48.869
1792006146214,1,X25519MLKEM768,20,1,ok,0,0.065,5.524,22.105,1.287,49.908
1792006148558,2,X25519MLKEM768,20,1,ok,0,0.063,4.960,22.124,1.397,49.451
```

A full default run has 721 lines (1 header + 720 measurements).

### 2.2 Empty-cell conventions

An empty timing field means "this interval could not be located in the capture", and
the causes are different:

| Pattern | Cause |
|---|---|
| all five empty, `status=ok` | capture empty/lost, or `tshark` missing |
| all five empty, `status=fail`, `client_exit=124` | connection killed at 15 s, nothing measured |
| 8-11 filled, 9-10 empty | key log absent or unusable (handshake not dissectable) |
| only `e2e_ms` filled | partial capture: TCP boundaries present, TLS events absent |
| all filled, values tiny | capture without the corresponding traffic; check `.err` |

The empty string, not `0`, is used on purpose: a float column with an empty cell forces
the loader to make the exclusion explicit instead of silently treating a missing
measurement as an instant one.

### 2.3 The two row producers

| Producer | When | Content |
|---|---|---|
| `extract_metrics.py` (`:74-78`) | capture non-empty (`[[ -s "$pcap" ]]`, `run_benchmark.sh:109`) | 12 fields, timings computed from the pcap |
| `printf` fallback (`run_benchmark.sh:113-114`) | capture empty or missing | 7 metadata fields + 5 empty timings |

Both must emit the same 12 columns in the same order; the fallback writes its empties
literally as `,,,,,`. Changing the schema without changing both is the classic silent
corruption of this lab, which is why
[`customization.md` §7](customization.md#7-change-the-csv-schema) includes a column-count
assertion.

### 2.4 Recommended filters when building a dataset

```bash
# usable rows only: a row needs all five timings
python3 - <<'PY'
import csv
with open("raw_data/benchmark_results.csv") as fh:
    rows = [r for r in csv.DictReader(fh)
            if all(r[c] for c in ("tcp_handshake_ms","tls_handshake_ms",
                                  "tls_to_app_ms","app_response_ms","e2e_ms"))]
print(len(rows), "usable rows")
PY
```

Do not filter on `status == "ok"` alone: as shown above, that includes rows whose
capture was lost.

---

## 3. `run_meta.txt`

Two producers, in this order:

**Host block** — written by `run.sh:67-75` with `>` (truncating), before the harness is
entered:

```
benchmark run provenance
generated:  2026-10-14T19:28:59Z
host kernel: Linux 7.2.7-200.fc44.x86_64 x86_64 GNU/Linux
cpu model:   Intel(R) Core(TM) i5-3230M CPU @ 2.60GHz
podman:      podman version 5.8.7
image:       cd6fecb4802813e5fa2d1fac95bca9f8f3e0822233a20409e36c35f6188fcdd3
openssl:     OpenSSL 3.5.8 25 Aug 2026 (Library: OpenSSL 3.5.8 25 Aug 2026)
```

The `openssl` line is read **from inside the client container**, and `image` is the image
id — together they are what makes a dataset attributable to a specific build even though
`run.sh` skips rebuilding when the tag exists.

**Harness block** — appended by `run_benchmark.sh:124-130` once the matrix is resolved,
i.e. it records what actually ran, not what was requested:

```
algorithms:    X25519 X25519MLKEM768
runs_per_case: 2
cells:         20:1
total_runs:    4
csv schema:    timestamp,run_id,algorithm,egress_delay_ms,egress_loss_pct,status,client_exit,tcp_handshake_ms,tls_handshake_ms,tls_to_app_ms,app_response_ms,e2e_ms
```

| Key | Use |
|---|---|
| `algorithms:` | the resolved `TLSGROUPS`, in order |
| `runs_per_case:` | resolved `RUNS_PER_CASE` |
| `cells:` | the resolved cells — reveals whether a single-cell override was used |
| `total_runs:` | expected data rows; compare with `wc -l` on the CSV minus the header |
| `csv schema:` | copy of `HEADER` at run time, so a later schema change is detectable |

`run_meta.txt` describes the **most recent run only** — the host block truncates. If a
run has to be interrupted and resumed with different parameters, archive the file first;
otherwise the CSV and its provenance will disagree.

---

## 4. Cross-file invariants

The two scripts and this documentation rely on the following agreements. Breaking one
produces wrong data rather than an error, so they are worth checking after any edit:

| Invariant | Held by |
|---|---|
| Argument order `pcap keylog group delay loss run timestamp client_rc status` | `run_benchmark.sh:110` ⇄ `extract_metrics.py:8,12` |
| 12 columns, same order | `run_benchmark.sh:5` ⇄ `extract_metrics.py:74-76` ⇄ `run_benchmark.sh:113` |
| Artifact names match the extraction inputs | `run_benchmark.sh:79-81` ⇄ re-extraction recipe |
| `total_runs:` equals the CSV data-row count | `run_benchmark.sh:55,128` |
| Client/server addresses | `podman-compose.yml` ⇄ `run.sh:47` ⇄ `run_benchmark.sh:91` ⇄ `extract_metrics.py:51` |
| `raw_data/` is never cleared; the CSV is truncated every run | `run_benchmark.sh:40` |
| Documented schema matches the code | this directory ⇄ `lab/README.md` §6 |

---

## 5. Housekeeping

```bash
# what a run produced
ls -1 raw_data/ | wc -l                                   # 1 CSV + 1 meta + 3 per run
du -sh raw_data/

# archive one dataset, then clear for the next
mv raw_data "raw_data_$(date +%Y%m%d-%H%M%S)"
mkdir -p raw_data

# full wipe (also removes the stacks)
podman rm -f tls_server tls_client
podman network rm -f bench_net lab_bench_net
rm -rf raw_data
```

Because `benchmark_results.csv` is rewritten from scratch on every run, collecting
results from several runs means saving it (or the captures) before the next `./run.sh`.
Nothing in the harness does that for you.