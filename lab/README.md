# Lab: TLS 1.3 Benchmark — X25519 vs X25519MLKEM768

This lab measures the operational impact of the **post-quantum hybrid key exchange
`X25519MLKEM768`** (X25519 + ML-KEM-768, native in OpenSSL 3.5) compared with the
classical **`X25519`**, over **TLS 1.3** connections, under simulated WAN conditions
(latency and packet loss) applied with `tc netem`.

It is designed to be **100% Podman**: no dependency on Docker or `docker-compose`.

This branch contains the **measurement harness** and a containerised **statistical
analysis** of the resulting timing CSV. The analysis runs in Podman with the
dependencies pinned in `requirements-analysis.txt`.

---

## 1. Expected result

After a **full run** (no overrides), `raw_data/benchmark_results.csv` contains
**721 lines** (1 header + 720 measurements):

- **2 algorithms**: `X25519`, `X25519MLKEM768`
- **4 latencies**: 0, 20, 50, 100 ms
- **loss**: 0% only at 0 and 20 ms; 0, 1, 2, 5, 10 % at 50 and 100 ms
- **30 repetitions** per combination

That gives **12 cells** per algorithm — 2 cells at loss 0%, plus 2 × 5 — so
2 × 12 × 30 = **720 connections** measured individually.

Each connection also writes, in `raw_data/`:

- `trace_<algo>_d<delay>_l<loss>_r<run>.pcapng` — network capture (tcpdump)
- `key_<algo>_d<delay>_l<loss>_r<run>.log` — TLS secrets (SSLKEYLOGFILE) needed to
  decrypt the pcap
- `client_<algo>_d<delay>_l<loss>_r<run>.err` — stderr from **both** `tcpdump` and
  `openssl s_client`; the first place to look when a run misbehaves

All three are kept for every run, including successful ones, so that metrics can be
re-extracted from a previous run without re-capturing. `run_meta.txt` records the
conditions the captures were taken under — see §5.

---

## 2. Architecture

```
                    Host (rootless Podman OK)
+-----------------------------------------------------------+
|  Podman network "bench_net"  (172.28.0.0/16, bridge)      |
|                                                            |
|  +-----------------------+     +-------------------------+ |
|  |  tls_server           |     |  tls_client             | |
|  |  172.28.0.2           |     |  172.28.0.3             | |
|  |  openssl s_server     |<----|  tcpdump + tc netem     | |
|  |  TLS 1.3 :4433        |     |  openssl s_client       | |
|  |  -www                 |     |  extract_metrics.py     | |
|  +-----------------------+     |  tshark (offline)       | |
|                                +-------------------------+ |
+-----------------------------------------------------------+
```

- **Latency and loss** are applied on the client's `eth0` (`tc netem`, egress direction).
- **Capture** runs on the client's `eth0`, so it sees both directions.
- The configured delay is one-way; the observed TCP RTT is roughly twice that.
- Capture uses `tcpdump`; `tshark` is used offline, on the finished pcap, to derive the
  phase timings.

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
| `Dockerfile` | Alpine Edge image: bash, coreutils, iproute2 (for `tc`), OpenSSL 3.5, python3, tcpdump, procps, ca-certificates, netcat-openbsd, plus `tshark` installed in a separate layer. |
| `podman-compose.yml` | Defines the network and the two containers (fixed IPs, capabilities, volumes). |
| `run.sh` | Entry point: build the image if absent, start the stack, wait for the server, write the provenance file, run the harness. |
| `certs/setup_certs.sh` | Generates a CA and a server certificate (RSA 2048, SAN `tls-server`) if absent. |
| `scripts/run_benchmark.sh` | Measurement loop: netem → capture → `openssl s_client` → metric extraction. |
| `scripts/extract_metrics.py` | Reads the pcap (with the TLS key log) and emits one CSV row (12 columns). |
| `run_analysis.sh` | Entry point for the statistical analysis: runs the analysis image on `raw_data/benchmark_results.csv` and writes `analysis_out/tests_statistiques.csv`. |
| `scripts/analysis/` | Paired Student t-tests, global Benjamini-Hochberg FDR and paired Cohen's d, containerised with the image below. |
| `docs/scripts/` | Reference documentation for the two measurement scripts, the artifacts they produce, and a customization guide. Start at [`docs/scripts/README.md`](docs/scripts/README.md). |
| `Dockerfile.analysis` | Python 3.12-slim analysis image with the dependencies from `requirements-analysis.txt`. |
| `requirements-analysis.txt` | Pinned versions of the analysis stack (numpy, scipy, matplotlib, pandas, statsmodels). |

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
./run.sh   # full benchmark: 720 runs
```

### What `run.sh` does automatically

1. checks for `podman` and `podman-compose` (not Docker);
2. cleans up any containers/network left by a previous run (`tls_server`, `tls_client`,
   `bench_net`, `lab_bench_net`);
3. generates the certificates if needed;
4. builds the image **only if it is absent**, then brings up the stack with
   `--no-build` (`podman-compose up -d`);
5. waits for `tls_server` to answer on `172.28.0.2:4433`;
6. writes `raw_data/run_meta.txt` — see below;
7. runs the measurements inside the client container — 720 by default, fewer if
   `DELAY`/`LOSS`/`RUNS_PER_CASE`/`TLSGROUPS` are set — with a **live progress bar**;
8. prints the paths of the CSV, the captures and the provenance file.

The stack is torn down cleanly at the end (trap `cleanup`).

> **Note**: because the image is only built when absent, editing the `Dockerfile` no
> longer triggers an automatic rebuild. Run `podman rmi localhost/lab-tls-bench:latest`
> (or `podman build -t localhost/lab-tls-bench:latest .`) after changing it.

### Overrides

The 0/20/50/100 ms matrix is fixed by the lab design and is **not** configurable.
These variables are, and `run.sh` forwards them into the container:

| Variable | Default | Effect |
|---|---|---|
| `DELAY` | unset | Egress delay in ms. Must be set together with `LOSS`. |
| `LOSS` | unset | Egress loss in percent. Must be set together with `DELAY`. |
| `RUNS_PER_CASE` | `30` | Repetitions per cell. |
| `TLSGROUPS` | `X25519 X25519MLKEM768` | Algorithms to measure. |

Setting `DELAY` and `LOSS` selects **one cell measured across both algorithms**, skipping
the matrix walk entirely. The run prints a warning that the fixed matrix is being
overridden, and the progress total reflects the single cell rather than 720 runs. Setting
only one of the two is an error.

```bash
# One cell, both algorithms, 30 repetitions each
DELAY=50 LOSS=2 ./run.sh

# A single connection, for a quick sanity check
DELAY=0 LOSS=0 RUNS_PER_CASE=1 TLSGROUPS=X25519 ./run.sh
```

`DELAY=0 LOSS=0` is the un-impaired baseline: no `netem` qdisc is applied at all.

### Provenance

`raw_data/run_meta.txt` is written on every run. `run.sh` records the host environment —
timestamp, kernel, CPU model, `podman` version, image id, and the OpenSSL version read
from inside the container — and the harness appends the resolved run plan: algorithms,
repetitions, the exact cells, the total, and the CSV schema. The matrix logic lives in
the harness, so it is recorded from there rather than recomputed on the host.

---

## 6. CSV format

```text
timestamp,run_id,algorithm,egress_delay_ms,egress_loss_pct,status,client_exit,
tcp_handshake_ms,tls_handshake_ms,tls_to_app_ms,app_response_ms,e2e_ms
```

| Column | Meaning |
|---|---|
| `timestamp` | epoch milliseconds (GNU date) at connection start |
| `run_id` | repetition number |
| `algorithm` | forced TLS group (`X25519` or `X25519MLKEM768`) |
| `egress_delay_ms` / `egress_loss_pct` | `netem` latency/loss applied |
| `status` | `ok` if `openssl s_client` returned 0, otherwise `fail` |
| `client_exit` | client exit code |
| `tcp_handshake_ms` | SYN → SYN-ACK |
| `tls_handshake_ms` | ClientHello → server Finished |
| `tls_to_app_ms` | server Finished → first application request |
| `app_response_ms` | request → application response |
| `e2e_ms` | SYN → complete response |

If the capture came out empty the row is still written, with the five timing fields
empty. `status` then reflects the client exit code alone, so it can read `ok` on a run
whose capture was lost — an empty timing field is the reliable failure signal.

The timing columns are a convenience index over the captures, derived by `tshark` from
the pcap and the key log. The captures are the primary output; the CSV can be regenerated
from them at any time.

---

## 7. Statistical analysis

The analysis compares `X25519MLKEM768` with `X25519` for every `(delay, loss)` cell,
pairing runs by `run_id`. It covers all timing columns
(`tcp_handshake_ms`, `tls_handshake_ms`, `tls_to_app_ms`, `app_response_ms`, `e2e_ms`)
and applies:

- a **paired Student t-test** (two-sided) per cell and metric;
- a **global Benjamini-Hochberg FDR** correction across all cell × metric tests;
- a **paired Cohen's d** (`mean(delta) / std(delta, ddof=1)`);
- a 95 % confidence interval for the mean delta.

Only `status=ok` rows with non-empty paired timings are used; at least two complete
pairs are required. The delta is always `X25519MLKEM768 − X25519`.

```bash
./run_analysis.sh          # uses localhost/lab-analysis:latest
./run_analysis.sh --check  # prints the Python analysis stack versions
```

The result is `analysis_out/tests_statistiques.csv`, one row per cell × metric, with
the raw p-value, the FDR-adjusted p-value, the significance flag and Cohen's d.

The analysis image is built explicitly if needed; it is not rebuilt automatically:

```bash
./run_analysis.sh --build
```

---

## 8. Reproducibility and limits

- Timing measurements are extracted from the **network capture** client side: they reflect
  the client's point of view (including `netem` timestamps).
- `tcp_handshake_ms` covers only SYN → SYN-ACK (half the handshake).
- `tls_to_app_ms` includes the client Finished and session tickets.
- A connection may be `fail` (15 s timeout) under heavy loss; the row is still written,
  with empty timing fields if the pcap is absent.
- The lab is built for constrained hardware; the first milliseconds of the TLS 1.3
  handshake (ServerHello/ClientHello) dominate the timings. At `delay=0` a handshake runs
  2–7 ms, which is close to scheduler noise on a single run.
- `raw_data/` is not cleared between runs, so captures from earlier runs with different
  parameters remain in place.

---

## 9. Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `Groupe TLS indisponible` | OpenSSL < 3.5 in the image; rebuild with `podman rmi localhost/lab-tls-bench:latest && podman build -t localhost/lab-tls-bench:latest .`. |
| `RTNETLINK answers: Operation not permitted` | `CAP_NET_ADMIN` missing; declared in `podman-compose.yml` (`cap_add`). |
| `dumpcap: Operation not permitted` | `CAP_RAW` missing; declared in `podman-compose.yml` (`cap_add`). |
| `subnet 172.28.0.0/16 already used` | A local network already uses this subnet; remove it (`podman network ls`) and retry. |
| Empty CSV / pcap with no packets | The capture was stopped too early; `run_benchmark.sh` waits 1 s after traffic before stopping it. |
| A row reads `status=ok` but its timings are empty | The capture was lost. Open the matching `client_<algo>_*.err` — it holds tcpdump's diagnostics as well as the OpenSSL log. |
| `DELAY et LOSS doivent etre definis ensemble` | Only one of the two single-cell overrides was set. |
| `DELAY et LOSS doivent etre des entiers (ms, %)` | Either value was non-numeric. Both must be plain non-negative integers. |
| `Le serveur TLS n'est pas devenu disponible` | The server container did not answer on 172.28.0.2:4433 within 30 s. Check `podman-compose.yml` and any stale `tls_server` container. |
| Timings empty on every row | `tshark` missing from the image; it is only added when the image is built. |

---

## 10. Cleanup

The script stops the stack automatically. To wipe everything:

```bash
podman rm -f tls_server tls_client
podman network rm -f bench_net lab_bench_net
rm -rf raw_data
```

The keys in `certs/` are regenerated on demand via `./certs/setup_certs.sh`;
they must not be used outside the lab.