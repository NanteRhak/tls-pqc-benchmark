# Benchmark Run — Documentation

## 1. Overview

The benchmark run measures the operational cost of **TLS 1.3 key-exchange** under two algorithms:

| Algorithm | Description |
|---|---|
| `X25519` | Classical ECDH (baseline) |
| `X25519MLKEM768` | Hybrid post-quantum (X25519 + ML-KEM-768), native OpenSSL 3.5 |

For every combination of **latency**, **packet loss**, and **algorithm**, 30 TLS 1.3 connections are performed inside Podman containers. Each connection produces timing data extracted from a live packet capture, plus resource metrics (peak RSS, CPU time) from GNU time.

### Experimental Design

| Dimension | Values |
|---|---|
| Algorithms | 2 (`X25519`, `X25519MLKEM768`) |
| Egress delay (ms) | 0, 20, 50, 100 |
| Egress loss (%) | 0 for delay 0/20; 0, 1, 2, 5, 10 for delay 50/100 |
| Repetitions | 30 per cell |
| **Total** | **720 connections** |

---

## 2. Architecture

### 2.1 Container Topology

```
Host (rootless Podman)
+----------------------------------------------------------------+
|  Podman bridge network "bench_net"  (172.28.0.0/16)            |
|                                                                |
|  +---------------------------+   +---------------------------+ |
|  | tls_server                |   | tls_client                | |
|  | 172.28.0.2                |   | 172.28.0.3                | |
|  | openssl s_server          |<--| tshark (capture)          | |
|  | TLS 1.3 on :4433          |   | tc netem (delay + loss)   | |
|  | -www (HTTP response)      |   | openssl s_client          | |
|  +---------------------------+   | /usr/bin/time (RSS+CPU)   | |
|                                  | CAP_NET_ADMIN, CAP_RAW    | |
|                                  +---------------------------+ |
+----------------------------------------------------------------+
```

- **Network**: A dedicated Podman bridge (`172.28.0.0/16`) isolates benchmark traffic. Both containers get fixed IPs.
- **Server**: Runs `openssl s_server` bound to `:4433`, serving a static HTTP response over TLS 1.3.
- **Client**: Executes the measurement loop. `NET_ADMIN` is required for `tc netem`; `NET_RAW` for `tshark`/`tcpdump`.

### 2.2 Container Images

| Image | Base | Contents |
|---|---|---|
| `localhost/lab-tls-bench:latest` | `alpine:edge` | bash, coreutils, iproute2, openssl 3.5, python3, tshark, tcpdump, procps, GNU time, netcat |

Built once via `podman build -t localhost/lab-tls-bench:latest .` inside `run.sh`. The Dockerfile separates the `tshark` install into its own layer for build-cache efficiency.

### 2.3 TLS Certificates

Generated on-demand by `certs/setup_certs.sh`:

- Self-signed CA (RSA 2048, `CN=TLS Benchmark Root CA`)
- Server certificate (`CN=tls-server`, SAN `DNS:tls-server`, signed by the CA)
- Files: `ca.crt`, `ca.key`, `server.crt`, `server.key` — mounted read-only into both containers.

---

## 3. Pipeline

### 3.1 Entry Point: `run.sh`

```
run.sh
  │
  ├─ 1. Check podman + podman-compose (rejects Docker)
  ├─ 2. Clean up residual containers/network from prior runs
  ├─ 3. Generate TLS certs (setup_certs.sh)
  ├─ 4. Build image (podman build — skipped if image exists)
  ├─ 5. Start stack (podman-compose up -d)
  ├─ 6. Wait for server readiness (nc probe, up to 30 s)
  ├─ 7. Execute benchmark inside client container
  └─ 8. Print result path → raw_data/benchmark_results.csv
```

A `trap cleanup EXIT INT TERM` ensures `podman-compose down` runs on any exit.

### 3.2 Benchmark Loop: `scripts/run_benchmark.sh`

Runs **inside** the `tls_client` container. Pseudocode:

```
for each (delay, loss) in condition_matrix:
    apply tc netem on eth0
    for each group in [X25519, X25519MLKEM768]:
        for run in 1..30:
            1. Start tshark background capture → trace_*.pcapng
            2. sleep 1  (let tshark bind)
            3. Run openssl s_client under /usr/bin/time
               - Connects to 172.28.0.2:4433
               - Forces -tls1_3 -groups <group>
               - Exports SSLKEYLOGFILE for decryption
               - Wrapped in `timeout 15s`
            4. sleep 1  (drain pcap buffer)
            5. Kill tshark
            6. Read GNU time output → MaxRSS, CPU user, CPU sys
            7. Call extract_metrics.py → append CSV row
```

#### Condition Matrix (delay × loss)

| Delay (ms) | Losses (%) |
|---|---|
| 0 | 0 |
| 20 | 0 |
| 50 | 0, 1, 2, 5, 10 |
| 100 | 0, 1, 2, 5, 10 |

### 3.3 Metric Extraction: `scripts/extract_metrics.py`

A Python script invoked once per run. It:

1. Reads the `.pcapng` capture with `tshark -r` (field extraction mode).
2. Optionally decrypts using the SSLKEYLOGFILE (`-o tls.keylog_file:`).
3. Identifies key packet timestamps from the TCP/TLS stream:

   | Event | Packet |
   |---|---|
   | `syn` | Client → Server TCP SYN |
   | `synack` | Server → Client SYN-ACK |
   | `client_hello` | Client TLS ClientHello |
   | `finished` | Server TLS Finished |
   | `request` | First application data from client |
   | `response` | First application data from server |

4. Computes deltas:

   | Metric | Calculation |
   |---|---|
   | `tcp_handshake_ms` | SYN → SYN-ACK |
   | `tls_handshake_ms` | ClientHello → Server Finished |
   | `tls_to_app_ms` | Server Finished → first request |
   | `app_response_ms` | Request → response |
   | `e2e_ms` | SYN → response (end-to-end) |

5. Converts GNU time CPU seconds → milliseconds.
6. Writes one CSV row to stdout (appended to `benchmark_results.csv`).

If the pcap is empty or missing (e.g., tshark failed to start), the row is written with empty timing fields.

---

## 4. Data Flow

### 4.1 Raw Artifacts Per Run

Each of the 720 connections produces up to 4 files in `raw_data/`:

| File | Content |
|---|---|
| `trace_<algo>_d<delay>_l<loss>_r<run>.pcapng` | Full packet capture (both directions) |
| `key_<algo>_d<delay>_l<loss>_r<run>.log` | TLS key log (SSLKEYLOGFILE) for decryption |
| `client_<algo>_d<delay>_l<loss>_r<run>.err` | stderr from `openssl s_client` |
| `mem_<algo>_d<delay>_l<loss>_r<run>.txt` | GNU time output: `MaxRSS\|userCPU\|sysCPU` |

### 4.2 Output CSV

**File**: `raw_data/benchmark_results.csv` (721 lines: 1 header + 720 data rows)

| Column | Type | Description |
|---|---|---|
| `timestamp` | int64 | Epoch ms at connection start |
| `run_id` | int64 | Repetition number (1–30) |
| `algorithm` | category | `X25519` or `X25519MLKEM768` |
| `egress_delay_ms` | int64 | Configured netem delay |
| `egress_loss_pct` | int64 | Configured netem loss |
| `status` | category | `ok` (exit 0) or `fail` |
| `client_exit` | int64 | Raw exit code of `openssl s_client` |
| `tcp_handshake_ms` | float | SYN → SYN-ACK |
| `tls_handshake_ms` | float | ClientHello → Server Finished |
| `tls_to_app_ms` | float | Server Finished → first request |
| `app_response_ms` | float | Request → response |
| `e2e_ms` | float | SYN → response (end-to-end) |
| `client_maxrss_kb` | float | Peak RSS of `openssl s_client` (KB) |
| `client_cpu_user_ms` | float | User CPU time (ms) |
| `client_cpu_sys_ms` | float | System CPU time (ms) |

---

## 5. Control Flow

### 5.1 Loop Ordering

The outer loop iterates over **delay**, then **loss**, then **algorithm**. This ensures `tc qdisc` is applied once per (delay, loss) pair and only reset between condition changes.

```
for delay in [0, 20, 50, 100]:
    for loss in losses_for(delay):
        apply_qdisc(delay, loss)
        for group in [X25519, X25519MLKEM768]:
            for run in 1..30:
                execute_single_connection(...)
```

### 5.2 Error Handling

- **`set -Eeuo pipefail`** in all scripts: any error aborts the pipeline.
- `trap clear_qdisc EXIT` ensures the `tc` qdisc is always removed.
- `trap cleanup EXIT INT TERM` in `run.sh` ensures `podman-compose down` runs.
- If `openssl s_client` returns non-zero, the run is marked `fail` but the row is still recorded.
- If `tshark` fails to produce a capture, the row is written with empty timing fields.
- Server readiness is probed with `nc -z` for up to 30 seconds before starting.

### 5.3 Progress Display

A real-time progress line is printed to stderr for each connection:

```
[145/720] X25519MLKEM768  delay=100ms  loss=5%  run=5/30
```

---

## 6. Dependencies

### Runtime (Host)

| Tool | Purpose |
|---|---|
| `podman` | Container runtime (rootless) |
| `podman-compose` | Multi-container orchestration |

### Inside Container (`lab-tls-bench`)

| Tool | Purpose |
|---|---|
| `openssl` 3.5.x | TLS 1.3 server/client, certificate generation |
| `tshark` | Packet capture and field extraction |
| `tc` (iproute2) | Network impairment via `netem` |
| `python3` | Runs `extract_metrics.py` |
| `GNU time` (`/usr/bin/time`) | Measures peak RSS and CPU of `openssl s_client` |
| `timeout` (coreutils) | 15-second connection timeout |
| `netcat` (`nc`) | Server readiness probe |

### Python Packages (inside container)

Only the Python standard library + `subprocess` are used. No pip dependencies.

---

## 7. Reproducibility

| Aspect | Mechanism |
|---|---|
| Image versioning | `localhost/lab-tls-bench:latest` built from pinned `Dockerfile` (Alpine edge) |
| Certificates | Regenerated on-demand; not shared across runs |
| Frozen input data | `raw_data/benchmark_results.csv` is the authoritative output |
| Seed / ordering | Fixed iteration order; no randomness beyond system scheduling |
| Network isolation | Dedicated Podman bridge; no external interference |
| Kernel features | Requires `tc netem` (iproute2) and `AF_PACKET` (for tshark) |
