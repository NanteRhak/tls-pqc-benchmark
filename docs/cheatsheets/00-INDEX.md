# Project Cheatsheet — quantum-vpn TLS 1.3 Benchmark

Master index and end-to-end quick reference for the whole project. Every detailed
cheatsheet lives in its own file (see the table at the bottom of this document).

**What this project is.** A containerised benchmark that compares the classical
`X25519` TLS 1.3 key exchange against the hybrid post-quantum `X25519MLKEM768`
scheme (ML-KEM-768 / FIPS 203, native in OpenSSL 3.5). It measures connection
timing and client resource usage under emulated WAN conditions (`tc netem`),
then runs a full statistical analysis pipeline.

---

## 1. End-to-end flow

```
host                                   containers (podman rootless, pasta)
------                                 ---------------------------------------
run.sh ── podman build ──┬─► tls_server 172.28.0.2
         compose up -d   │     └─ openssl s_server -www -tls1_3 -groups default
         liveness probe  └─► tls_client 172.28.0.3
                                ├─ tc qdisc netem delay Dms loss L%   (NET_ADMIN)
                                ├─ tshark  -i eth0 -w trace_*.pcapng  (NET_RAW)
                                ├─ openssl s_client --keylogfile       (X25519 / X25519MLKEM768)
                                ├─ /usr/bin/time -f '%M|%U|%S'         (MaxRSS + CPU)
                                ├─ extract_metrics.py  ──► raw_data/benchmark_results.csv
                                └─ run_analysis.sh ──► analyse.py ──► analysis_out/
                                                              │
                                                              ├─ stats.py  (tests, OLS)   → resume_conditions.csv, tests_appariees.csv, ...
                                                              └─ plots.py  (fig1..fig10)  → PNG + PDF figures, analyse.md
```

Every connection produces one row in `benchmark_results.csv` with the header
(15 columns, `lab/scripts/run_benchmark.sh:7`):

```
timestamp,run_id,algorithm,egress_delay_ms,egress_loss_pct,status,client_exit,
tcp_handshake_ms,tls_handshake_ms,tls_to_app_ms,app_response_ms,e2e_ms,
client_maxrss_kb,client_cpu_user_ms,client_cpu_sys_ms
```

## 2. Environment matrix

| Item | Value | Where enforced |
|------|-------|----------------|
| Container engine | **Podman rootless only** (no Docker); `podman-compose` mandated | `lab/run.sh:9-16` |
| OpenSSL | **3.5.x required** (`X25519MLKEM768` native) | `run_benchmark.sh:16`, `draft/Dockerfile` build gate |
| Base image | `alpine:edge` (`lab/Dockerfile`); analysis: `python:3.12-slim` | `lab/Dockerfile:1`, `lab/Dockerfile.analysis:1` |
| Server / client IPs | 172.28.0.2 / 172.28.0.3 (bridge `bench_net`, subnet `172.28.0.0/16`) | `lab/podman-compose.yml:11,36,44` |
| Client capabilities | `NET_ADMIN` (tc) + `NET_RAW` (tshark/dumpcap) | `lab/podman-compose.yml:27-29` |
| TLS port | 4433 | `s_server -accept 4433` |
| TLS groups | `X25519`, `X25519MLKEM768` | `run_benchmark.sh:6`, run_benchmark.sh:20 |
| Runs per condition cell | 30 | `RUNS_PER_CASE=30`, run_benchmark.sh:4 |
| Delay / loss matrix | delay ∈ {0,20,50,100} ms; loss ∈ {0,1,2,5,10} % — only delay>20 carries loss | run_benchmark.sh:106-107,112-113 |

## 3. Key paths

| Path | Role |
|------|------|
| `lab/run.sh` | Benchmark orchestrator (build → compose → probe → execute) |
| `lab/run_analysis.sh` | Analysis launcher (`--build` / `--check` / pass-through flags) |
| `lab/certs/setup_certs.sh` | CA + server certificate generation (`openssl req/x509`) |
| `lab/scripts/run_benchmark.sh` | In-container benchmark harness (tc + tshark + s_client + time) |
| `lab/scripts/extract_metrics.py` | pcapng → CSV row (tshark subprocess, phase timings) |
| `lab/scripts/analysis/analyse.py` | Pipeline entry point (`main()`) + `write_report` |
| `lab/scripts/analysis/common.py` | CSV load, validation, descriptives, Cohen's d |
| `lab/scripts/analysis/stats.py` | Hypothesis tests, FDR/Bonferroni, OLS, phases |
| `lab/scripts/analysis/plots.py` | Figures fig1–fig10 (matplotlib, Agg) |
| `lab/podman-compose.yml` | Two-service compose: `tls_server`, `tls_client` |
| `lab/requirements-analysis.txt` | Pinned Python deps for the analysis image |
| `lab/raw_data/` | Benchmark inputs/outputs (CSV, pcapng, keylog, mem, err) |
| `lab/analysis_out/` | Analysis outputs (CSVs, figures, `analyse.md`, `environ.txt`) |
| `lab/report/` | Committed reports (report.md/fr.tex/fr.pdf, statistics.md/pdf) |

## 4. Common tasks — quickstart

Rebuild and re-run the benchmark:

```bash
cd lab
./run.sh                                     # builds image, starts compose, runs harness
# results: lab/raw_data/benchmark_results.csv, trace_*.pcapng, key_*.log
```

Run the full analysis:

```bash
./run_analysis.sh --build                    # build localhost/lab-analysis:latest once
./run_analysis.sh                            # defaults: --data /data/benchmark_results.csv --out /out
./run_analysis.sh --check                    # print library versions, exit
./run_analysis.sh -- --subset 1              # fast dev: only the 0/0 condition cell
./run_analysis.sh -- --only-stats            # skip figures
./run_analysis.sh -- --only-plots            # skip stats + environ
```

Check environment versions:

```bash
openssl version                              # must be 3.5.x
openssl list -tls1_3 -tls-groups | tr ':' '\n' | grep -Fix X25519MLKEM768
```

Regenerate certificates (deleted keys force a rebuild):

```bash
./certs/setup_certs.sh
```

## 5. Cross-reference to the dedicated cheatsheets

| Cheatsheet | File | Covers |
|-----------|------|--------|
| Bash / shell | [`01-bash.md`](01-bash.md) | Script idioms, coreutils, loops, traps |
| Podman | [`02-podman.md`](02-podman.md) | Build, compose, exec, volumes, SELinux, caps |
| OpenSSL | [`03-openssl.md`](03-openssl.md) | Certs, `s_server`, `s_client`, group checks |
| tc / netem | [`04-tc.md`](04-tc.md) | Qdisc add/del, delay+loss matrix |
| Other tools | [`05-tools.md`](05-tools.md) | tshark, GNU time, nc, ss, awk/grep/tr |
| Python code | [`06-python.md`](06-python.md) | Module map, CLI, IO schema, idioms |
| Python libraries | [`07-python-libraries.md`](07-python-libraries.md) | pandas/numpy/scipy/statsmodels/matplotlib APIs |
| Statistics | [`08-statistics.md`](08-statistics.md) | Methods with inline LaTeX math |

## 6. Facts worth remembering

- **FDR (Benjamini–Hochberg) is the significance standard** (`p_t_fdr < 0.05`);
  Bonferroni columns are computed but never consumed by the report or figures.
- The **resource path is currently dormant**: the committed CSVs predate the
  `client_*` columns, so `_has_resource()` is False and fig9/fig10 +
  `resume_ressources.csv` are skipped (`stats.py:57-59`, `plots.py:364-368`).
- The client `openssl` handshake keylog (`-keylogfile`) lets tshark decrypt the
  TLS stream offline (`-o tls.keylog_file:`).
- `trap clear_qdisc EXIT` guarantees the container's tc qdisc is always removed,
  even on Ctrl-C.