# Lab harness scripts — documentation

Reference documentation for the two scripts that make up the measurement harness of
this lab, `scripts/run_benchmark.sh` and `scripts/extract_metrics.py`.

The harness exists to answer one question: **what does a post-quantum hybrid TLS 1.3
key exchange cost operationally, compared to the classical baseline, over a WAN link?**
`X25519MLKEM768` (X25519 + ML-KEM-768, native in OpenSSL 3.5) is measured against
`X25519`, under latency and packet loss applied with `tc netem`.

This directory documents *how* the harness produces its numbers, not how to install it
and not how to analyse the result. Those live elsewhere:

| Need | Document |
|---|---|
| Install Podman, run `./run.sh`, read the CSV, troubleshoot | [`lab/README.md`](../../README.md) |
| How the measurement loop works, knob by knob | [`run-benchmark.md`](run-benchmark.md) |
| How a pcap becomes five timing numbers | [`extract-metrics.md`](extract-metrics.md) |
| File names, CSV schema, invariants to preserve | [`artifacts-and-csv.md`](artifacts-and-csv.md) |
| Change the matrix, add metrics, retarget the server | [`customization.md`](customization.md) |

---

## 1. The two scripts

| Script | Runs | Responsibility |
|---|---|---|
| `scripts/run_benchmark.sh` | inside the `tls_client` container | Drives the experiment: resolves the measurement matrix, installs `tc netem` qdiscs, captures each connection with `tcpdump`, runs one `openssl s_client` connection per repetition, appends one CSV row per run |
| `scripts/extract_metrics.py` | inside the `tls_client` container | Offline analysis of one finished capture: runs `tshark` over the pcap (decrypted with the run's key log) and prints exactly one CSV row on stdout |

The split matters: **measurement and analysis never overlap**. `tshark` reads a pcap
that is already closed, so a slow analysis step can never perturb the traffic that was
measured. It also means every timing number in the CSV can be regenerated from the
captures afterwards, without re-running the benchmark (see
[`extract-metrics.md` §9](extract-metrics.md#9-re-extracting-metrics-from-existing-captures)).

`run.sh` is the host-side entry point: it builds the image, starts the stack, waits for
the server, writes the provenance file and finally does
`podman exec tls_client /scripts/run_benchmark.sh`.

---

## 2. Data flow

```
host                                  tls_client container                tls_server container
─────────────────────────────────────────────────────────────────────────────────────────────
./run.sh
  ├─ podman build (only if image absent)
  ├─ podman-compose up -d --no-build
  ├─ wait nc -z 172.28.0.2:4433 ─────────────────────────────────────────►  openssl s_server -www
  ├─ write raw_data/run_meta.txt (host provenance)
  └─ podman exec [-e DELAY …] tls_client /scripts/run_benchmark.sh
                                          │
                                          │  run_benchmark.sh
                                          │   ├─ resolve CELLS from DELAY/LOSS or the fixed matrix
                                          │   ├─ preflight: tc, tcpdump, openssl 3.5.x, eth0, groups
                                          │   ├─ for each cell → tc qdisc del + add root netem on eth0
                                          │   ├─ for each run:
                                          │   │     tcpdump -i eth0 -U -w trace_*.pcapng &
                                          │   │     openssl s_client -groups <group> … ──────────►  one TLS 1.3
                                          │   │     kill -TERM tcpdump                          connection
                                          │   │     extract_metrics.py trace.pcapng key.log ──►  1 CSV row
                                          │   └─ append run plan to /raw_data/run_meta.txt
                                          ▼
                              raw_data/  trace_*.pcapng   key_*.log   client_*.err
                                         benchmark_results.csv
```

### 2.1 Where the impairment sits

`tc qdisc add dev eth0 root netem …` is installed **in the client container**, on the
client's egress interface. Consequences that shape every number in the dataset:

- Only the **client → server** direction is delayed and lossy. The server's replies
  (including the server flight that carries the bulk of a hybrid key exchange) travel
  back unimpaired.
- The capture also runs on the client `eth0`, and its timestamps reflect the delay:
  an outbound packet is stamped once netem has released it, so **outbound timestamps
  look like the server's clock** (arrival times), while inbound packets are stamped at
  local arrival, with no return-path delay. Measured at `DELAY=100`: the server's ACK
  for the ClientHello appears 31 µs after the ClientHello's capture timestamp, and
  the client's ACK of the SYN-ACK appears 100.2 ms after it. What this model implies
  for the metrics:
  - `tls_handshake_ms` (ClientHello → server flight) is **not** inflated by the delay —
    the request goes out already stamped post-delay, the reply comes back at once.
  - `tls_to_app_ms` (server flight → client's request) carries **exactly one** egress
    delay: 1.9 ms at `DELAY=0`, 21.8 ms at 20 ms, 102.1 ms at 100 ms.
  - `tcp_handshake_ms` (SYN → SYN-ACK) stays at ~0.07-0.1 ms at every delay, because
    both endpoints of that interval sit on the same post-delay boundary.
  See [`extract-metrics.md` §8](extract-metrics.md#8-measurement-caveats-read-this-before-analysing).
- `DELAY=0 LOSS=0` installs **no qdisc at all** (the `if (( delay > 0 || loss > 0 ))`
  guard at `scripts/run_benchmark.sh:63` is false), so the baseline really is
  unimpaired rather than "netem with zero parameters".

---

## 3. Runtime contract

`run_benchmark.sh` is not a general-purpose script. It is written against one specific
container layout, and it fails loudly rather than adapting.

| Requirement | Where it comes from |
|---|---|
| Exec'd by `podman exec` inside `tls_client` | `run.sh:77` |
| `/scripts` present, read-only | `podman-compose.yml` volume `./scripts:/scripts:ro,z` |
| `/raw_data` present, writable | `podman-compose.yml` volume `./raw_data:/raw_data:z` |
| `/certs/ca.crt` present, read-only | `podman-compose.yml` volume `./certs:/certs:ro,z` |
| Interface named `eth0` | `scripts/run_benchmark.sh:46` refuses to start otherwise |
| `CAP_NET_ADMIN` | `tc qdisc`, declared for `tls_client` |
| `CAP_NET_RAW` | `tcpdump`, declared for `tls_client` |
| `openssl` 3.5.x | `scripts/run_benchmark.sh:45` pins the major.minor version |
| `tc`, `tcpdump`, `python3`, `timeout`, `date` | `Dockerfile` (`iproute2`, `tcpdump`, `python3`, `coreutils`) |
| `tshark` | `Dockerfile`, separate layer, **used offline only** |
| Server reachable at `172.28.0.2:4433` | `scripts/run_benchmark.sh:91` |

The host-side paths are `lab/raw_data`, `lab/scripts` and `lab/certs`; inside the
container the same directories are `/raw_data`, `/scripts` and `/certs`. Every path
written in the two scripts is the **container-side** one.

---

## 4. Knobs at a glance

| Knob | Default | Defined in | Effect | Image rebuild needed? |
|---|---|---|---|---|
| `RUNS_PER_CASE` | `30` | `scripts/run_benchmark.sh:9` | Repetitions per (cell, algorithm) | no |
| `TLSGROUPS` | `X25519 X25519MLKEM768` | `scripts/run_benchmark.sh:10` | Algorithms to measure; validated against OpenSSL | no |
| `DELAY` + `LOSS` | unset | `scripts/run_benchmark.sh:16` | Selects a **single** cell across both algorithms, bypassing the fixed matrix | no |
| measurement matrix | 0/20/50/100 ms | `scripts/run_benchmark.sh:28` (deliberately hard-coded) | The 12 cells of the lab design | n/a — edit the script |
| client timeout | `15s` | `scripts/run_benchmark.sh:90` | Per-connection timeout | no |
| capture settle sleeps | `1s` ×2 | `scripts/run_benchmark.sh:86,105` | Before traffic, and before killing `tcpdump` | no |
| CSV schema | 12 columns | `scripts/run_benchmark.sh:5` + `scripts/extract_metrics.py:74` | Must stay in sync in **three** places | no |
| netem parameters | delay + loss only | `scripts/run_benchmark.sh:64` | No jitter, correlation, rate limit or reordering | no |

`podman exec` does not inherit the host environment, so `run.sh` forwards exactly these
four variables (`DELAY`, `LOSS`, `RUNS_PER_CASE`, `TLSGROUPS`) at `run.sh:61`. Adding a
new environment knob therefore means adding it in **two** places: the
`${VAR:-default}` in the harness *and* the forwarding loop in `run.sh`.

Because `./scripts` is bind-mounted into the container, editing either script takes
effect on the next run — no rebuild. Only `Dockerfile` changes (adding a package, for
instance) require `podman rmi localhost/lab-tls-bench:latest && ./run.sh`, since
`run.sh` skips the build whenever the image already exists.

---

## 5. Conventions used in these documents

- `scripts/run_benchmark.sh:64` style anchors point at the current line numbers; they
  are meant to be re-checked after editing the scripts.
- Verbatim console messages are quoted in `code` spans, in their original French, so
  they can be matched against what the terminal prints.
- "Client" always means `172.28.0.3` (the container that is impaired and captured),
  "server" always means `172.28.0.2`.
- Worked examples use real captures from `raw_data/` (`trace_X25519_d20_l1_r1.pcapng`,
  `trace_X25519MLKEM768_d20_l1_r1.pcapng`). The CSV rows quoted are the ones the harness
  actually wrote, reproduced from the packet timestamps and checked against the files.
- Where a comparison needs a delay the `raw_data/` sample does not contain (0 ms and
  100 ms), the numbers come from probe runs of the same lab on the same host and image
  and are labelled as such. Nothing in these documents is estimated.