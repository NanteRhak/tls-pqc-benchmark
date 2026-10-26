# `scripts/run_benchmark.sh` — reference

The measurement loop. Executed by `run.sh` as
`podman exec [-e DELAY=… …] tls_client /scripts/run_benchmark.sh`, it performs the
720 (by default) TLS 1.3 connections of the experiment and writes one CSV row per
connection.

The script is 141 lines and has exactly three jobs: **resolve the matrix**, **drive the
connections under impairment**, **record provenance**. Everything about turning a
capture into numbers is in [`extract-metrics.md`](extract-metrics.md).

---

## 1. Constants and overridables

```bash
OUT=/raw_data/benchmark_results.csv          # scripts/run_benchmark.sh:4
HEADER="timestamp,run_id,algorithm,…"       # scripts/run_benchmark.sh:5

RUNS_PER_CASE="${RUNS_PER_CASE:-30}"        # scripts/run_benchmark.sh:9
read -r -a TLSGROUPS <<< "${TLSGROUPS:-X25519 X25519MLKEM768}"   # :10
```

| Value | Where | Notes |
|---|---|---|
| `OUT` | `:4` | **Truncated and rewritten with `HEADER` at start-up** (`:40`). Old CSV rows are lost; old pcapng files are not. |
| `HEADER` | `:5` | Must match the column order produced by `scripts/extract_metrics.py:74` and the field count of the fallback `printf` at `:113`. |
| `RUNS_PER_CASE` | `:9` | Repetitions per (cell, algorithm). No upper bound, no validation. |
| `TLSGROUPS` | `:10` | Whitespace-separated list, split by `read -r -a`. Each value must be a group OpenSSL 3.5 accepts. |
| `DELAY`, `LOSS` | `:16` | Optional pair; together they replace the whole matrix. |
| capture paths | `:79-81` | `/raw_data/trace_…`, `/raw_data/key_…`, `/raw_data/client_…` |
| `172.28.0.2:4433`, SNI `tls-server` | `:91-94` | Hard-coded; `run.sh:47` probes the same endpoint for readiness. |
| `timeout --foreground 15s` | `:90` | Per-connection wall-clock limit. |
| `sleep 1` | `:86` | Let `tcpdump` bind before traffic starts. |
| `sleep 1` | `:105` | Let libpcap drain so the pcapng is not truncated by `kill -TERM`. |

`read -r -a TLSGROUPS <<< "$TLSGROUPS"` means the list is re-split on whitespace, so
`TLSGROUPS="X25519  X25519MLKEM768"` (double space) is fine, but a group name
containing a space is impossible — no group name does.

### 1.1 Exit codes

| Code | Cause |
|---|---|
| `0` | Normal end; `clear_qdisc` also runs on this path (`:141`) |
| `1` | Preflight failure (`command -v`, OpenSSL version, `eth0` missing, unknown TLS group) or an unexpected error under `set -Eeuo pipefail` |
| `2` | Invalid `DELAY`/`LOSS` pair (`:18`, `:22`) |

A failing *connection* never changes the exit code: `openssl s_client` is run with
`set +e` / `set -e` around it (`:88-100`), so a timeout or a verification error only
turns into `status=fail` on that row.

---

## 2. Matrix resolution (`:15-37`)

Two mutually exclusive modes.

**Default — the fixed lab matrix.** The comment at `:12-14` is explicit that the design
is 2 groups × 12 cells × 30 runs and is deliberately not configurable. The cells are
built at `:28-36`:

| Delay | Losses | Cells |
|---|---|---|
| 0 ms | 0 % | `0:0` |
| 20 ms | 0 % | `20:0` |
| 50 ms | 0, 1, 2, 5, 10 % | `50:0`, `50:1`, `50:2`, `50:5`, `50:10` |
| 100 ms | 0, 1, 2, 5, 10 % | `100:0`, `100:1`, `100:2`, `100:5`, `100:10` |

12 cells × 2 algorithms × 30 runs = **720 connections**. Latency without loss is only
meaningful at the low end; loss is only explored where an RTT is expensive.

**Override — a single cell.** If *either* `DELAY` or `LOSS` is set (`:16`), both must
be:

```bash
DELAY=50 LOSS=2 ./run.sh        # one cell, both algorithms, 30 runs each → 60 rows
```

Three guards before the cell is accepted:

| Condition | Message (stderr) | Exit |
|---|---|---|
| Only one of the two set | `DELAY et LOSS doivent etre definis ensemble` | 2 |
| Either value not a plain integer | `DELAY et LOSS doivent etre des entiers (ms, %)` | 2 |
| Both valid | `ATTENTION: cellule unique 50ms/2% -- la matrice complete (0/20/50/100 ms) est ignoree.` | continues |

The validation regex is `^[0-9]+$` (`:21`), so `07` and `0` pass, `-5`, `5.5` and `5%`
do not. Percent values above 100 are accepted and will simply fail every connection —
`netem` does not complain.

`CELLS` is an array of `delay:loss` strings; the split happens at `:133-134` with
`${cell%%:*}` / `${cell##*:}`, so neither value may contain a colon.

### 2.1 Loop order and cost

```bash
for cell in "${CELLS[@]}"; do          # :132  delay first, then loss
  for group in "${TLSGROUPS[@]}"; do    # :135
    execute_case "$delay" "$loss" "$group"   # :136
  done
done
```

Algorithm is the **innermost experimental** loop and repetition the innermost loop of
all (`:72`), which means all 30 repetitions of a given (cell, algorithm) pair are taken
back to back before moving on. Two consequences worth knowing before changing this:

- The progress counter is a global `CURRENT_CASE` incremented at `:73`, so it only
  works because `execute_case` is not run in a subshell. Any refactor that pipes it or
  command-substitutes it breaks the counter (but not the CSV, since rows are appended
  with `>>`).
- Because repetitions are contiguous, a slow drift in system load affects a whole
  algorithm's block rather than being spread across the matrix. Interleaving or
  shuffling is a legitimate customisation (see
  [`customization.md` §3](customization.md#3-interleave-or-randomise-the-run-order)).

`TOTAL_CASES` (`:55`) is computed as `cells × groups × RUNS_PER_CASE` and is used both
for the progress bar and for `total_runs:` in the provenance file.

---

## 3. Preflight (`:42-52`)

```bash
command -v tc      # iproute2
command -v tcpdump
command -v openssl
openssl version | awk '{print $2}'  == 3.5.*
[[ -e /sys/class/net/eth0 ]]
for group in "${TLSGROUPS[@]}"; do openssl list -tls1_3 -tls-groups | grep -Fix "$group"; done
```

Each check aborts with a French message on stderr:

| Check | Failure message |
|---|---|
| `tc`, `tcpdump` present | silent (`command -v` exits non-zero under `set -e`) |
| OpenSSL 3.5.x | `OpenSSL 3.5.x requis` |
| `eth0` in the container | `eth0 absent dans le conteneur client` |
| group known to OpenSSL | `Groupe TLS indisponible: <group>` |

The OpenSSL version check is a **string** comparison against `3.5.*` (`:45`), so
3.4.x, 3.6.x and LibreSSL are all rejected: `X25519MLKEM768` is the OpenSSL 3.5
name, and older builds spell it differently or not at all.

The group check uses `grep -Fix` (`:49`) over the colon-separated listing — hence the
`tr ':' '\n'` — so `X25519MLKEM768` is matched exactly, not as a prefix of a longer
name. `2>/dev/null` hides the stderr of the listing command but not the explicit
`echo` that follows.

Preflight runs *after* the CSV header has been written, so a failed preflight leaves a
header-only `benchmark_results.csv` behind. That is intentional: an empty CSV is the
signal that nothing ran.

---

## 4. Impairment (`:57-66`)

```bash
clear_qdisc() { tc qdisc del dev eth0 root 2>/dev/null || true; }
trap clear_qdisc EXIT

apply_qdisc() {
  local delay="$1" loss="$2"
  clear_qdisc
  if (( delay > 0 || loss > 0 )); then
    tc qdisc add dev eth0 root netem delay "${delay}ms" loss "${loss}%"
  fi
}
```

- `clear_qdisc` is deliberately forgiving (`|| true`): `tc qdisc del` returns non-zero
  when there is no root qdisc, which is the normal state at start-up and after
  `DELAY=0 LOSS=0`.
- `trap clear_qdisc EXIT` (`:58`) means the interface is left clean even if the script
  is interrupted, so a stale 100 ms/10 % qdisc can never silently contaminate a
  later manual `openssl s_client` in the same container.
- `apply_qdisc` is called once per (cell, algorithm) at `:70`, i.e. **before** the
  30 repetitions of that pair, not once per run.
- The `delay`/`loss` guard means `0:0` installs nothing: verify with
  `podman exec tls_client tc qdisc show dev eth0` (expect `noqueue`).

Because the qdisc is on the client's egress, it delays and drops the ClientHello, the
client Finished and the application request — the three client-side packets whose
capture timestamps are used as metric boundaries. Server-to-client packets are
untouched, and the capture stamps outbound packets post-delay: so `tls_handshake_ms`
(measured between an outbound request and the inbound reply) stays flat in `DELAY`,
while `tls_to_app_ms` (inbound → outbound) absorbs exactly one configured delay. The
timestamp model and the measured scaling are documented in
[`extract-metrics.md` §8](extract-metrics.md#8-measurement-caveats-read-this-before-analysing).

---

## 5. One run (`:68-118`)

`execute_case delay loss group` opens with `apply_qdisc` and then repeats, for
`run = 1 … RUNS_PER_CASE`:

```bash
ts="$(date +%s%3N)"                                   # :78  epoch ms, GNU date
pcap="/raw_data/trace_${group}_d${delay}_l${loss}_r${run}.pcapng"
keylog="/raw_data/key_${group}_d${delay}_l${loss}_r${run}.log"
err="/raw_data/client_${group}_d${delay}_l${loss}_r${run}.err"

rm -f "$pcap" "$keylog" "$err"                         # :83  never mix two runs
tcpdump -i eth0 -U -w "$pcap" >/dev/null 2>"$err" &    # :84  tcpdump stderr → $err
tcpdump_pid=$!
sleep 1                                               # :86  let it bind

set +e                                                # :88
printf 'GET / HTTP/1.1\r\nHost: tls-server\r\nConnection: close\r\n\r\n' |
  timeout --foreground 15s openssl s_client \
    -connect 172.28.0.2:4433 -servername tls-server \
    -CAfile /certs/ca.crt -verify_hostname tls-server \
    -tls1_3 -groups "$group" -keylogfile "$keylog" -quiet >/dev/null 2>>"$err"
rc=$?                                                 # :99
set -e

status=ok; (( rc == 0 )) || status=fail               # :102
sleep 1                                               # :105  drain libpcap
kill -TERM "$tcpdump_pid" 2>/dev/null || true          # :106
wait  "$tcpdump_pid" 2>/dev/null || true               # :107

if [[ -s "$pcap" ]]; then                              # :109  non-empty ⇒ analyse
  python3 /scripts/extract_metrics.py "$pcap" "$keylog" "$group" "$delay" "$loss" \
      "$run" "$ts" "$rc" "$status" >> "$OUT"
else
  printf '%s,%s,%s,%s,%s,%s,%s,,,,,\n' \
      "$ts" "$run" "$group" "$delay" "$loss" "$status" "$rc" >> "$OUT"
fi
```

Points that matter when reading or modifying the code:

| Detail | Why it is like that |
|---|---|
| `-U` on `tcpdump` (`:84`) | Packet-buffered output. Without it the pcapng would only be flushed at exit and a `kill -TERM` could lose everything. |
| `sleep 1` at `:86` | `tcpdump` needs a moment to bind the socket; otherwise the SYN is missed and all metrics collapse to empty. |
| `2>"$err"` for `tcpdump`, `2>>"$err"` for `s_client` | One diagnostics file per run holding **both** streams. `tcpdump`'s summary is written at exit, so the file reads tcpdump lines first, then the OpenSSL log. |
| `--foreground` on `timeout` (`:90`) | `timeout` otherwise starts a new process group and signals `openssl` through a different group; `--foreground` makes the 15 s limit reliable with `openssl`'s own signal handling. |
| `Connection: close` in the request (`:89`) | Tells `openssl s_server -www` to close after the response, so the capture ends cleanly instead of waiting for the 15 s timeout. It also produces the trailing `close_notify` + `FIN` exchange. |
| `-verify_hostname tls-server` + `-CAfile` | Full verification, so a broken certificate fails the connection instead of warning and continuing — that is why `status` is meaningful. |
| `-keylogfile` | The secrets needed to decrypt the capture offline. Its absence silently degrades the metrics (see [`extract-metrics.md` §5](extract-metrics.md#5-the-key-log-is-not-optional)). |
| `-quiet` and `>/dev/null` | Keeps the OpenSSL transcript out of the run; only the CSV and the artifacts are kept. |
| `[[ -s "$pcap" ]]` (`:109`) | `-s` tests size > 0, i.e. "the capture has packets". Empty ⇒ no extraction at all, and a fallback row is written directly. |
| `set +e` / `set -e` bracket (`:88`, `:100`) | Without it, a non-zero `openssl` exit would abort the whole benchmark under `set -e`. |
| `rm -f` at `:83` | Guarantees the artifacts of run *n* never mix with a stale file from a previous, longer invocation with the same names. |

### 5.1 Per-run wall-clock cost

Each run costs `1 s` + connection duration + `1 s` of fixed sleep, where the connection
is 5-210 ms depending on the cell (measured `e2e_ms` at `DELAY=0` is ~5-10 ms, ~50 ms at
20 ms/1 % loss, ~209 ms at 100 ms) and up to `15 s` when it times out. So roughly
**2.1-2.3 s per successful run**, which puts a full 720-run matrix at about **25-30
minutes** on the reference machine (Intel i5-3230M, podman 5.8). Lossy cells push it up,
both because retransmissions lengthen connections and because failures burn the full
timeout. Plan storage too: one run occupies ~11 kB here (capture ~8-11 kB + key log
~1 kB + diagnostics ~0.2 kB), so a full 720-run matrix stays under 10 MB.

### 5.2 Output discipline

The script writes **nothing** to stdout at all. Everything a human sees goes to stderr: the banner (`:120`), the per-run `\r`-overwritten progress
line (`:74`), the trailing newline (`:117`) and every warning. Only two files are
written: `benchmark_results.csv` and `run_meta.txt`.

Progress line format (stderr):

```
  [145/720] X25519MLKEM768  delay=100ms  loss=5%  run=5/30
```

The `\r` rewrites it in place; on a non-tty stderr (a CI log) it becomes one very long
line, which is cosmetic only.

### 5.3 `status` and `client_exit`

`status` is derived from nothing but the client exit code (`:102`), and the row is
written either way. The two failure modes that look identical in the CSV:

| `status` | `client_exit` | Timings | Meaning |
|---|---|---|---|
| `ok` | 0 | filled | Normal run. |
| `ok` | 0 | **empty** | The client succeeded but the capture was lost — `status` lies; the empty timing columns are the real signal. Check `client_*.err`. |
| `fail` | `124` | empty | `timeout` killed the connection at 15 s — heavy loss, or a server that never answered. |
| `fail` | other | empty or partial | OpenSSL error (certificate, hostname, protocol). The message is in `client_*.err`. |

There is no explicit `wait`-based capture-status check: if `tcpdump` itself fails to
start, the run silently becomes a fallback row with `status=ok` when the client
succeeded. `client_*.err` is the only place that failure is visible.

---

## 6. Provenance append (`:122-130`)

```bash
{
  echo "algorithms:    ${TLSGROUPS[*]}"
  echo "runs_per_case: $RUNS_PER_CASE"
  echo "cells:         ${CELLS[*]}"
  echo "total_runs:    $TOTAL_CASES"
  echo "csv schema:    $HEADER"
} >> /raw_data/run_meta.txt
```

This runs **after** the banner and before the first connection, and it *appends* to the
file `run.sh` created with `>` at `run.sh:75`. The split is deliberate: the matrix logic
lives here, so the resolved plan is recorded from where it is computed rather than
re-derived on the host. `csv schema` is the copy of `HEADER` written to disk, which
makes an accidental schema drift detectable after the fact.

Ordering note: preflight (`:42-52`) runs *before* this block, so a failed preflight
produces a header-only CSV and leaves `run_meta.txt` without the plan block. A
`run_meta.txt` that contains `total_runs:` but no data rows is therefore impossible;
`total_runs:` is written only after the benchmark is about to start.

---

## 7. End of run

`:140-141` prints a blank line to stderr and calls `clear_qdisc` explicitly. The
`EXIT` trap then calls it a second time, harmlessly. Nothing else is finalised: the CSV
is left open for the next run to truncate, and the containers are torn down by `run.sh`
on its own `EXIT`/`INT`/`TERM` trap.

To resume a partial matrix, re-run the remaining cells one at a time and collect the
rows yourself — each `./run.sh` truncates the CSV (`printf '%s\n' "$HEADER" > "$OUT"`,
`:40`), so nothing accumulates by itself:

```bash
: > all.csv                                  # start empty; header added by the first run
for l in 0 1 2 5 10; do
  DELAY=50 LOSS=$l ./run.sh
  [[ -s all.csv ]] || head -1 raw_data/benchmark_results.csv >> all.csv
  tail -n +2 raw_data/benchmark_results.csv >> all.csv
done
wc -l all.csv                                # 1 header + 5 cells x 2 algorithms x 30 runs
```

---

## 8. Failure modes

| Symptom | Cause | Fix |
|---|---|---|
| `OpenSSL 3.5.x requis` | Image built before the OpenSSL 3.5 bump, or built by an older `Dockerfile` | `podman rmi localhost/lab-tls-bench:latest && ./run.sh` (the image is only built when absent) |
| `Groupe TLS indisponible: X25519MLKEM768` | Same cause, or a group renamed upstream | `podman exec tls_client openssl list -tls1_3 -tls-groups` to see the accepted names |
| `eth0 absent dans le conteneur client` | The client was started without the usual compose file, or a different network mode | Start through `run.sh` / `podman-compose.yml` |
| `RTNETLINK answers: Operation not permitted` | `CAP_NET_ADMIN` missing | Check `cap_add` in `podman-compose.yml` (rootless + pasta works, tested with podman 5.8) |
| `tcpdump: … Operation not permitted` | `CAP_NET_RAW` missing | Same as above |
| `DELAY et LOSS doivent etre definis ensemble` | Only one of the pair set | Set both, or neither |
| `DELAY et LOSS doivent etre des entiers (ms, %)` | Non-integer value | `DELAY=50 LOSS=2` — no units, no decimals, no minus |
| Empty `pcapng` for some runs | `tcpdump` not bound yet, or killed mid-write | Raise the two `sleep 1` at `:86` and `:105` |
| All timing columns empty, captures fine | `tshark` missing from the image | Rebuild the image |
| Row says `ok` with empty timings | Capture lost | Read `client_<group>_d…_r….err` |
| Every row identical to the millisecond | Repetitions too few, or the metrics are dominated by fixed sleep/quantisation — not a bug | Raise `RUNS_PER_CASE`; see the caveat in [`extract-metrics.md` §8](extract-metrics.md#8-measurement-caveats-read-this-before-analysing) |
| Progress bar never advances | `execute_case` invoked in a subshell/pipeline by an edit | `CURRENT_CASE` increment at `:73` must run in the current shell |