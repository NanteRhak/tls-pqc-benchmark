# Lab: TLS 1.3 Benchmark — X25519 vs X25519MLKEM768

This lab measures the operational impact of the **post-quantum hybrid key exchange
`X25519MLKEM768`** (X25519 + ML-KEM-768, native in OpenSSL 3.5) compared with the
classical **`X25519`**, over **TLS 1.3** connections, under simulated WAN conditions
(latency and packet loss) applied with `tc netem`.

It also measures the **resource footprint** (memory and CPU time) of each algorithm,
client side.

It is designed to be **100% Podman**: no dependency on Docker or `docker-compose`.

This branch is the **measurement harness only**. The statistical analysis that used to
live here is being rewritten from scratch; `Dockerfile.analysis` and
`requirements-analysis.txt` are parked for that work and are not wired to anything yet.

---

## 1. Expected result

After a run, `raw_data/benchmark_results.csv` contains **721 lines** (1 header + 720
measurements):

- **2 algorithms**: `X25519`, `X25519MLKEM768`
- **4 latencies**: 0, 20, 50, 100 ms
- **6 loss scenarios**: 0% for 0/20 ms; 0, 1, 2, 5, 10% for 50/100 ms
- **30 repetitions** per combination

That is: 2 × 12 combinations × 30 = **720 connections** measured individually.

Each connection also writes, in `raw_data/`:

- `trace_<algo>_d<delay>_l<loss>_r<run>.pcapng` — network capture (tcpdump)
- `key_<algo>_d<delay>_l<loss>_r<run>.log` — TLS secrets (SSLKEYLOGFILE) needed to
  decrypt the pcap

Per-run working files — `client_<algo>_...err` (client log) and
`mem_<algo>_...txt` (raw GNU time output) — are deleted once the CSV row has been
written. They are kept **only when the connection failed**, where the `.err` file is
the only diagnostic available. Keeping the pcaps and keylogs means metrics can be
re-extracted from a previous run without re-capturing.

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
|  |  -www                 |     |  GNU time (MaxRSS+CPU)  | |
|  +-----------------------+     |  tshark (offline)       | |
|                                +-------------------------+ |
+-----------------------------------------------------------+
```

- **Latency and loss** are applied on the client's `eth0` (`tc netem`, egress direction).
- **Capture** runs on the client's `eth0`, so it sees both directions.
- The configured delay is one-way; the observed TCP RTT is roughly twice that.
- Capture uses `tcpdump`; `tshark` is used offline, on the finished pcap, to derive the
  phase timings.

### Why GNU time for the resource metrics

To measure memory and CPU for the `openssl s_client` process, we use **GNU time**
(`/usr/bin/time -f '%M|%U|%S'`), provided by the Alpine `time` package.

**Why GNU time rather than an alternative?**

| Approach | Advantage | Drawback |
|---|---|---|
| **GNU time** (chosen) | Measures peak RSS (`%M`) and CPU (`%U`, `%S`) via `getrusage(RUSAGE_CHILDREN)` — reliable regardless of process duration. No code instrumentation. | Adds the `time` package to the image. |
| Polling `/proc/<pid>/status` (VmHWM) | No extra dependency. | Can miss the peak on short connections (< 5 ms). Needs an external polling script. |
| `resource.getrusage()` in Python | No external dependency. | Requires rewriting the launcher in Python. Python's `ru_maxrss` covers direct children only — unreliable under `timeout`. |
| `podman stats` | No instrumentation. | Measures whole-container memory (openssl + tcpdump + shell), not attributable per run or per algorithm. |

The peak RSS reported by GNU time corresponds to the maximum resident set reached by the
`openssl s_client` process over its whole lifetime (including the `timeout` fork). It is
the standard Linux metric for peak resident memory.

**Client-side choice**: `openssl s_client` is the process performing the cryptographic
work client side (X25519 or ML-KEM-768 key generation). `openssl s_server` is a
long-lived process handling every connection, so per-run memory isolation server side
would require spawning a server per connection on a dedicated port, or instrumenting
`/proc` from another container. The client-side memory delta (hybrid − classical) is the
signal relevant to comparing the two schemes.

**Metric limits**: the peak RSS includes the code and data pages of `libcrypto` (AES,
SHA, TLS state machine) — not just the incremental ML-KEM allocation. The **paired
delta** (hybrid − classical) isolates the hybrid scheme's incremental cost, because the
common components cancel in the subtraction.

---

## 3. Files

| File | Role |
|---|---|
| `Dockerfile` | Alpine Edge image (bash, OpenSSL 3.5, tshark, tcpdump, tc, python3, nc, GNU time). |
| `podman-compose.yml` | Defines the network and the two containers (fixed IPs, capabilities, volumes). |
| `run.sh` | Entry point: single build, starts the stack, waits for the server, runs the benchmark, prints the CSV path. |
| `certs/setup_certs.sh` | Generates a CA and a server certificate (RSA 2048, SAN `tls-server`) if absent. |
| `scripts/run_benchmark.sh` | Measurement loop: netem → capture → `openssl s_client` (under GNU time) → metric extraction. |
| `scripts/extract_metrics.py` | Reads the pcap (with the TLS key log) and emits one CSV row (15 columns). |
| `Dockerfile.analysis` | **Parked.** Python 3.12-slim analysis image, retained for the statistics rewrite. Not built by anything. |
| `requirements-analysis.txt` | **Parked.** Pinned versions of the analysis stack, retained for the statistics rewrite. Not installed by anything. |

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
./run.sh   # single build + full benchmark (720 runs)
```

### What `run.sh` does automatically

1. checks for `podman` and `podman-compose` (not Docker);
2. cleans up any containers/network left by a previous run (`tls_server`, `tls_client`,
   `bench_net`, `lab_bench_net`);
3. generates the certificates if needed;
4. builds the image **once** (`podman build`, if the image
   `localhost/lab-tls-bench:latest` does not exist yet);
5. brings up the stack (`podman-compose up -d`);
6. waits for `tls_server` to answer on `172.28.0.2:4433`;
7. runs the 720 measurements inside the client container, with a **live progress bar**;
8. prints: `Resultats : .../lab/raw_data/benchmark_results.csv`.

The stack is torn down cleanly at the end (trap `cleanup`).

---

## 6. CSV format

```text
timestamp,run_id,algorithm,egress_delay_ms,egress_loss_pct,status,client_exit,
tcp_handshake_ms,tls_handshake_ms,tls_to_app_ms,app_response_ms,e2e_ms,
client_maxrss_kb,client_cpu_user_ms,client_cpu_sys_ms
```

| Column | Meaning |
|---|---|
| `timestamp` | epoch milliseconds (GNU date) at connection start |
| `run_id` | repetition number (1..30) |
| `algorithm` | forced TLS group (`X25519` or `X25519MLKEM768`) |
| `egress_delay_ms` / `egress_loss_pct` | `netem` latency/loss applied |
| `status` | `ok` if `openssl s_client` returned 0, otherwise `fail` |
| `client_exit` | client exit code |
| `tcp_handshake_ms` | SYN → SYN-ACK |
| `tls_handshake_ms` | ClientHello → server Finished |
| `tls_to_app_ms` | server Finished → first application request |
| `app_response_ms` | request → application response |
| `e2e_ms` | SYN → complete response |
| `client_maxrss_kb` | Peak RSS (MaxRSS) of the `openssl s_client` process in KB, from GNU time (`%M`) via `getrusage(RUSAGE_CHILDREN)`. Reflects peak resident memory during the TLS negotiation (keygen + handshake). |
| `client_cpu_user_ms` | Client user CPU time in ms, from GNU time (`%U * 1000`). Includes pure cryptographic work (X25519/ML-KEM keygen, sign, verify). |
| `client_cpu_sys_ms` | Client system CPU time in ms, from GNU time (`%S * 1000`). Includes system calls (socket read/write, memory allocation). |

### Why these metric formats

- **MaxRSS (KB)**: the standard Linux metric for peak resident memory. Unlike `VmSize`
  (virtual memory, includes shared mappings), `VmRSS` reflects memory actually resident.
  `VmHWM` gives the same result but is less reliably captured (requires continuous polling
  during the process lifetime).
- **CPU (ms)**: `getrusage` resolution is 1 ms on Linux, sufficient for TLS handshakes of
  2–20 ms. User time isolates the cryptographic work from system time (network I/O).
  Together they give a complete CPU profile of the handshake.

---

## 7. Reproducibility and limits

- Timing measurements are extracted from the **network capture** client side: they reflect
  the client's point of view (including `netem` timestamps).
- `tcp_handshake_ms` covers only SYN → SYN-ACK (half the handshake).
- `tls_to_app_ms` includes the client Finished and session tickets.
- A connection may be `fail` (15 s timeout) under heavy loss; the row is still written,
  with empty timing fields if the pcap is absent.
- The lab is built for constrained hardware; the first milliseconds of the TLS 1.3
  handshake (ServerHello/ClientHello) dominate the timings.

### Limits specific to the resource metrics

- **Memory**: the peak RSS measured by GNU time includes the whole `openssl s_client`
  process (libcrypto, libssl, libc, code pages). The delta (hybrid − classical) isolates
  the hybrid scheme's incremental cost, because common components cancel in the
  subtraction.
- **CPU**: user and system times are measured at 1 ms granularity. For very short
  handshakes (2–3 ms at delay=0) the resolution can be coarse.
- **Server side**: server-side memory is not measured, because `openssl s_server` is a
  long-lived process with no per-run separation. The client-side memory delta is the
  signal relevant to comparing the two schemes.
- **Inter-run variability**: memory metrics can vary with system state (cache,
  fragmentation). The paired design (30 runs per condition) exists to control this.

---

## 8. Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `Groupe TLS indisponible` | OpenSSL < 3.5 in the image; rebuild with `podman build`. |
| `RTNETLINK answers: Operation not permitted` | `CAP_NET_ADMIN` missing; declared in `podman-compose.yml` (`cap_add`). |
| `dumpcap: Operation not permitted` | `CAP_RAW` missing; declared in `podman-compose.yml` (`cap_add`). |
| `subnet 172.28.0.0/16 already used` | A local network already uses this subnet; remove it (`podman network ls`) and retry. |
| Empty CSV / pcap with no packets | The capture was stopped too early; `run_benchmark.sh` waits 1 s after traffic before stopping it. |
| `MaxRSS` empty / CPU at 0 | The `time` package is not installed. Check that `Dockerfile` includes `time` in `apk_add_retry`. |

---

## 9. Cleanup

The script stops the stack automatically. To wipe everything:

```bash
podman rm -f tls_server tls_client
podman network rm -f bench_net lab_bench_net
rm -rf raw_data
```

The keys in `certs/` are regenerated on demand via `./certs/setup_certs.sh`;
they must not be used outside the lab.