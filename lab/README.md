# Lab: TLS 1.3 Benchmark — X25519 vs X25519MLKEM768

This lab measures the operational impact of the **post-quantum hybrid key exchange
`X25519MLKEM768`** (X25519 + ML-KEM-768, native in OpenSSL 3.5) compared with the
classical **`X25519`**, over **TLS 1.3** connections, under simulated WAN conditions
(latency, packet loss and jitter) applied with `tc netem`.

It is designed to be **100% Podman**: no dependency on Docker or `docker-compose`.

This branch contains the **measurement harness** and a lightweight **median-delta
analysis** of the resulting timing CSV. It evaluates the **full TLS handshake only**
(no HTTP request/response) and reports `X25519MLKEM768 − X25519` in milliseconds,
comparing the median of 10 runs per algorithm per cell. There is **no statistical
analysis** (no t-test, no FDR, no effect size).

---

## 1. Expected result

After a **full run** (no overrides), `raw_data/benchmark_results.csv` contains
**61 lines** (1 header + 60 measurements):

- **2 algorithms**: `X25519`, `X25519MLKEM768`
- **3 cells**: `0:0`, `50:0`, `50:1` — the 0 ms baseline has no packet loss
- **no jitter** by default; opt in with `JITTER=<ms>`
- **10 repetitions** per combination

That gives 3 cells × 2 algorithms × 10 runs = **60 connections** measured individually.

Each connection also writes, in `raw_data/`:

- `pcap/trace_<algo>_d<delay>_l<loss>_r<run>.pcapng` — network capture (tcpdump)
- `keylog/key_<algo>_d<delay>_l<loss>_r<run>.log` — TLS secrets (SSLKEYLOGFILE) needed
  to decrypt the pcap
- `client_err/client_<algo>_d<delay>_l<loss>_r<run>.err` — stderr from **both**
  `tcpdump` and `openssl s_client`; the first place to look when a run misbehaves

All three are kept for every run, including successful ones, so that metrics can be
re-extracted from a previous run without re-capturing. `run_meta.txt` records the
conditions the captures were taken under — see §5.

---

## 2. Architecture

```mermaid
flowchart TB
  subgraph HOST["Host (rootless Podman OK)"]
    subgraph NET["Podman network bench_net (172.28.0.0/16, bridge)"]
      S["tls_server<br/>172.28.0.2<br/>openssl s_server<br/>TLS 1.3 :4433<br/>-www + tc netem"]
      C["tls_client<br/>172.28.0.3<br/>tcpdump<br/>openssl s_client<br/>extract_metrics.py<br/>tshark (offline)"]
      S <-->|TLS 1.3 handshake| C
    end
    CTRL["raw_data/control/<br/>netem → applied"]
    C -. writes cell .-> CTRL
    CTRL -. applies netem .-> S
  end
```

- **Latency, loss and jitter** are applied on the server's `eth0` (`tc netem`, egress
  direction). `scripts/run_server.sh` applies each cell's values when the harness
  writes them to the shared `raw_data/control/` directory.
- **Capture** runs on the client's `eth0`, so it sees both directions. Because the
  impairment is on the server's egress, the client-observed SYN-ACK and server Finished
  timestamps include the configured delay and loss.
- The configured delay is one-way; the observed TCP RTT is roughly twice that.
- Capture uses `tcpdump`; `tshark` is used offline, on the finished pcap, to derive the
  phase timings.

### Why no HTTP

Each run performs only the TLS 1.3 handshake: `openssl s_client` is started with stdin
closed (`</dev/null`), so it completes the handshake and exits without sending an HTTP
request. Only the transport and TLS handshake intervals are measured; application-data
metrics are not produced.

### Why no resource measurement

An earlier version of this harness measured peak RSS and CPU time for the
`openssl s_client` process, using GNU time (`/usr/bin/time -f '%M|%U|%S'`) and writing
one `mem_<algo>_*.txt` per connection.

**Those metrics are gone from this branch.** Resource usage is out of scope for the
current work, so the measurement, the `time` package and the three corresponding CSV
columns have all been removed rather than merely ignored downstream. The captures still
contain everything needed to measure memory or CPU later, if that analysis comes back.

---

## 3. Files

| File | Role |
|---|---|
| `Makefile` | Entry point: `make bench`, `make analysis`, `make report`, `make all`, `make clean`, `make help`. |
| `Dockerfile` | Alpine Edge image: bash, coreutils, iproute2 (for `tc`), OpenSSL 3.5, python3, tcpdump, procps, ca-certificates, netcat-openbsd, plus `tshark` installed in a separate layer. |
| `podman-compose.yml` | Defines the network and the two containers (fixed IPs, capabilities, volumes). |
| `run.sh` | Build the image if absent, start the stack, wait for the server, write the provenance file, run the harness. |
| `certs/setup_certs.sh` | Generates an Ed25519 CA and an Ed25519 server certificate (SAN `tls-server`) if absent. |
| `scripts/run_server.sh` | Starts `openssl s_server` and applies each requested cell's `tc netem` on the server egress via `/control`. |
| `scripts/run_benchmark.sh` | Measurement loop: request netem cell → capture → `openssl s_client` (handshake only) → metric extraction. |
| `scripts/extract_metrics.py` | Reads the pcap (with the TLS key log) and emits one CSV row (8 columns). |
| `scripts/analyze.py` | Computes the median `X25519MLKEM768 − X25519` per cell, writes `analysis_out/analysis.csv` and `analysis_out/report.md`. |
| `run_analysis.sh` | Runs `scripts/analyze.py` in the existing lab image. |

---

## 4. Prerequisites (Podman only)

```bash
sudo dnf install -y podman podman-compose iproute
```

Docker is **neither required nor used**. The scripts refuse to go through
docker-compose. The lab works **rootless** (tested with podman 5.8 + pasta).

> Note: if `podman compose` is used by mistake, Podman delegates to
> `/usr/libexec/docker/cli-plugins/docker-compose`. `run.sh` detects this situation and
> requires `podman-compose` (the native Podman provider).

---

## 5. Usage

```bash
make bench        # full benchmark: 60 runs
make analysis     # analysis_out/analysis.csv + analysis_out/report.md
make report       # alias for make analysis
make all          # bench + analysis
make clean        # remove containers and outputs
make help         # list targets
```

`make bench` runs `./run.sh` with `RUNS_PER_CASE=10`,
`TLSGROUPS="X25519 X25519MLKEM768"` and `JITTER=0`.

### What `run.sh` does automatically

1. checks for `podman` and `podman-compose` (not Docker);
2. cleans up any containers/network left by a previous run (`tls_server`, `tls_client`,
   `bench_net`, `lab_bench_net`);
3. generates the Ed25519 certificates if needed;
4. builds the image **only if it is absent**, then brings up the stack with
   `--no-build` (`podman-compose up -d`);
5. waits for `tls_server` to answer on `172.28.0.2:4433`;
6. writes `raw_data/run_meta.txt` — see below;
7. runs the measurements inside the client container — 8 by default, fewer if
   `DELAY`/`LOSS`/`RUNS_PER_CASE`/`TLSGROUPS`/`JITTER` are set — with a **live progress
   bar**;
8. prints the paths of the CSV, the captures and the provenance file.

The stack is torn down cleanly at the end (trap `cleanup`).

> **Note**: because the image is only built when absent, editing the `Dockerfile` no
> longer triggers an automatic rebuild. Run `podman rmi localhost/lab-tls-bench:latest`
> (or `podman build -t localhost/lab-tls-bench:latest .`) after changing it.

### Overrides

The default cells (`0:0`, `50:0`, `50:1`) are fixed by the lab design; the 0 ms baseline
has no packet loss. `DELAY` and `LOSS` replace them with a single custom cell. These
variables are, and `run.sh` forwards them into the container:

| Variable | Default | Effect |
|---|---|---|
| `JITTER` | `0` | Server-egress jitter in ms (`netem`), applied to every cell. Default off; set e.g. `JITTER=5` to add it. |
| `DELAY` | unset | Server-egress delay in ms. Must be set together with `LOSS`. |
| `LOSS` | unset | Server-egress loss in percent. Must be set together with `DELAY`. |
| `RUNS_PER_CASE` | `10` | Repetitions per cell. |
| `TLSGROUPS` | `X25519 X25519MLKEM768` | Algorithms to measure; may be a single custom group. |

Setting `DELAY` and `LOSS` selects **one cell measured across every algorithm in
`TLSGROUPS`**, skipping the matrix walk entirely. The run prints a warning that the fixed
matrix is being overridden, and the progress total reflects the single cell rather than
60 runs. Setting only one of the two is an error.

```bash
# Add 5 ms jitter to the full delay/loss matrix
make bench JITTER=5

# One custom cell, both algorithms, 10 repetitions each
DELAY=50 LOSS=1 make bench

# One algorithm only, custom cell, 3 repetitions
TLSGROUPS=X25519 DELAY=50 LOSS=1 RUNS_PER_CASE=3 make bench
```

`DELAY=0 LOSS=0 JITTER=0` (the default) is the un-impaired baseline: no `netem` qdisc is
applied at all. With `JITTER>0`, a jitter-only qdisc is installed even at `0:0`.

### Provenance

`raw_data/run_meta.txt` is written on every run. `run.sh` records the host environment —
timestamp, kernel, CPU model, `podman` version, image id, and the OpenSSL version read
from inside the container — and the harness appends the resolved run plan: algorithms,
repetitions, jitter, the exact cells, the total, and the CSV schema. The matrix logic
lives in the harness, so it is recorded from there rather than recomputed on the host.

---

## 6. CSV format

```text
timestamp,run_id,algorithm,egress_delay_ms,egress_loss_pct,status,client_exit,tls_handshake_ms
```

| Column | Meaning |
|---|---|
| `timestamp` | epoch milliseconds (GNU date) at connection start |
| `run_id` | repetition number |
| `algorithm` | forced TLS group (`X25519` or `X25519MLKEM768`) |
| `egress_delay_ms` / `egress_loss_pct` | `netem` latency/loss applied on the server egress |
| `status` | `ok` if `openssl s_client` returned 0, otherwise `fail` |
| `client_exit` | client exit code |
| `tls_handshake_ms` | ClientHello → server Finished |

If the capture came out empty the row is still written, with the timing field empty.
`status` then reflects the client exit code alone, so it can read `ok` on a run whose
capture was lost — an empty timing field is the reliable failure signal.

The timing column is a convenience index over the captures, derived by `tshark` from the
pcap and the key log. The captures are the primary output; the CSV can be regenerated
from them at any time.

---

## 7. Analysis

`make analysis` reads `raw_data/benchmark_results.csv` and writes:

- `analysis_out/analysis.csv` — one row per cell with `x25519_median_ms`,
  `x25519mlkem768_median_ms` and `delta_ms` (`hybrid − classical`);
- `analysis_out/report.md` — a Markdown report with the run metadata, the per-cell
  median deltas, and the paths of both CSVs.

The comparison metric is the **median** `tls_handshake_ms` over the successful runs of
each algorithm in a cell, then `X25519MLKEM768 median − X25519 median` in milliseconds
(signed). Only `status=ok` rows with non-empty timings are used; a cell with no data for
either algorithm is reported as `missing`. **No statistical test is performed.**

The comparison is fixed to `X25519` and `X25519MLKEM768`; a custom `TLSGROUPS` run still
captures data, but cells without both groups are reported as `missing` here.

The analysis runs in the existing lab image (`localhost/lab-tls-bench:latest`), so
`make bench` must have run at least once first.

---

## 8. Reproducibility and limits

- Timing measurements are extracted from the **network capture** on the client side:
  they reflect the client's point of view, including the server-egress `netem` delay and
  loss.
- `tls_handshake_ms` covers ClientHello → server Finished (the full TLS handshake).
- A connection may be `fail` (15 s timeout) under loss; the row is still written, with
  an empty timing field if the pcap is absent.
- The lab is built for constrained hardware; the first milliseconds of the TLS 1.3
  handshake (ServerHello/ClientHello) dominate the timings. At `delay=0` a handshake runs
  a few milliseconds, close to scheduler noise. `RUNS_PER_CASE=10` by default, so the
  reported delta compares medians rather than a single sample.
- `raw_data/` is not cleared between runs, so captures from earlier runs with different
  parameters remain in place.

---

## 9. Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `TLS group unavailable` | OpenSSL < 3.5 in the image; rebuild with `podman rmi localhost/lab-tls-bench:latest && podman build -t localhost/lab-tls-bench:latest .`. |
| `RTNETLINK answers: Operation not permitted` | `CAP_NET_ADMIN` missing on `tls_server`; declared in `podman-compose.yml` (`cap_add`). |
| `server failed to apply netem` / `server did not apply netem` | The server watcher rejected the requested cell or did not acknowledge it. Check `podman logs tls_server` and that `./raw_data/control` is mounted in both containers. |
| `dumpcap: Operation not permitted` | `CAP_RAW` missing; declared in `podman-compose.yml` (`cap_add`). |
| `subnet 172.28.0.0/16 already used` | A local network already uses this subnet; remove it (`podman network ls`) and retry. |
| Empty CSV / pcap with no packets | The capture was stopped too early; `run_benchmark.sh` waits 1 s after traffic before stopping it. |
| A row reads `status=ok` but its timings are empty | The capture was lost. Open the matching `client_err/client_<algo>_*.err` — it holds tcpdump's diagnostics as well as the OpenSSL log. |
| `DELAY and LOSS must be set together` | Only one of the two single-cell overrides was set. |
| `DELAY and LOSS must be integers (ms, %)` | Either value was non-numeric. Both must be plain non-negative integers. |
| `JITTER must be an integer (ms)` | `JITTER` was not a plain non-negative integer. |
| `TLS server did not become available` | The server container did not answer on 172.28.0.2:4433 within 30 s. Check `podman-compose.yml` and any stale `tls_server` container. |
| Timings empty on every row | `tshark` missing from the image; it is only added when the image is built. |
| `image ... is missing; run 'make bench' first` | `make analysis` was run before the lab image was built. Run `make bench` first. |

---

## 10. Cleanup

The script stops the stack automatically. To wipe everything:

```bash
make clean
```

or, manually:

```bash
podman rm -f tls_server tls_client
podman network rm -f bench_net lab_bench_net
rm -rf raw_data analysis_out
```

The Ed25519 keys in `certs/` are regenerated on demand via `./certs/setup_certs.sh`;
they must not be used outside the lab.

---

## 11. Diagrams

Mermaid versions of the figures documented in `memoire/annexes.md` (A.01, A.02, F.01,
G.01). A.01 is the same topology as §2 and is not repeated here.

### Sequence of a measured connection (A.02)

```mermaid
sequenceDiagram
  participant C as tls_client
  participant S as tls_server
  C->>S: écrit control/netem : "50 1 0"
  S-->>C: acquitte control/applied : "50 1 0"
  Note over C: tcpdump démarre (eth0)
  C->>S: openssl s_client -groups G
  C->>S: ClientHello (X25519 [+ ML-KEM])
  S-->>C: ServerHello (X25519 [+ ML-KEM]) [netem]
  S-->>C: Finished (serveur) [netem]
  Note over C: tcpdump s'arrête
  Note over C: tshark hors ligne : ClientHello → Finished
  Note over C: une ligne CSV (8 colonnes)
```

### Execution chain (F.01)

```mermaid
flowchart TB
  A[make bench] --> B[run.sh]
  B --> B1[vérifie podman + podman-compose]
  B1 --> B2[nettoie conteneurs et réseau]
  B2 --> B3[génère les certificats si absents]
  B3 --> B4[construit l'image si absente]
  B4 --> B5[podman-compose up -d --no-build]
  B5 --> B6[attend 172.28.0.2:4433]
  B6 --> B7[écrit raw_data/run_meta.txt]
  B7 --> C[run_benchmark.sh dans tls_client]
  C --> C1["3 cellules × 2 groupes × 10 runs = 60"]
  C1 --> D[raw_data/benchmark_results.csv + pcap/ + keylog/ + client_err/]
  D --> E[make analysis]
  E --> F[run_analysis.sh → podman run … analyze.py]
  F --> G[analysis_out/analysis.csv + analysis_out/report.md]
```

### Troubleshooting decision tree (G.01)

```mermaid
flowchart TD
  A[Un run est suspect] --> B{status=fail ?}
  B -- oui --> B1[lire client_err/*.err<br/>timeout 15 s ? perte ? netem ?]
  B -- non --> C{status=ok mais tls_handshake_ms vide ?}
  C -- oui --> C1[capture perdue<br/>lire client_err/*.err<br/>vérifier tcpdump et le pcap]
  C -- non --> D{temps aberrant ?}
  D -- oui --> D1[retransmission TCP probable<br/>conserver : le protocole n'écarte pas les valeurs atypiques]
  D -- non --> E{aucune donnée du tout ?}
  E -- oui --> E1[serveur indisponible ?<br/>sous-réseau en conflit ?<br/>image absente ?]
```
