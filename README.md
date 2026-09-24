# TLS 1.3 Post-Quantum Benchmark — Live Demo

Minimal, academic benchmark comparing two TLS 1.3 key-exchange algorithms over a
real client–server setup (Podman containers, `tc netem` impairment):

- **X25519** — classic elliptic-curve key exchange (baseline)
- **X25519MLKEM768** — hybrid classic + post-quantum ML-KEM-768 (NIST FIPS 203)

This is a **reduced live-demo edition** of a larger study: it keeps the delay
dimension and the paired statistics, but drops the loss dimension and uses fewer
repetitions so that a full run fits in **< 5 minutes** for a presentation.

## Requirements

- Linux with **Podman** and **podman-compose** (rootless is fine)
- Internet access on the **first** run (image build: OpenSSL 3.5, tshark, tcpdump, Python)
- Rootless Podman is sufficient; `NET_ADMIN` is granted to the client container

## Quickstart

```bash
cd lab
./run.sh
```

Done: the CSV of 64 connection timings and the full analysis (markdown report +
10 figures, PNG/PDF) are produced in `lab/raw_data/` and `lab/analysis_out/`.

Open the report:

```bash
open lab/analysis_out/analyse.md
```

## What the demo measures

For each one-way **egress delay** `D = {0, 20, 50, 100} ms` applied with `tc netem`
and **zero loss**, the client performs `n = 8` TLS 1.3 handshakes with each
algorithm (64 connections total). A live `tcpdump` capture plus the OpenSSL keylog
let `extract_metrics.py` decompose the connection time into:

1. `tcp_handshake_ms` — TCP (SYN → SYN-ACK)
2. `tls_handshake_ms` — TLS (ClientHello → Finished)
3. `tls_to_app_ms` — Finished → request (one-way delay *D*)
4. `app_response_ms` — request → response
5. `e2e_ms` — full connection

Resource use of the client is captured via GNU `time` (peak RSS, user/sys CPU).

The analysis pipeline then produces:

- **Paired Δ (hybrid − classic)** with 95 % CI and FDR-corrected significance,
  per condition (`fig2`, `tests_appariees.csv`)
- **Delay-vs-latency trend** with the theoretical reference `e2e ≈ 2D + c`
  (`fig3`, `fig7` calibration sanity check)
- **ECDF of the handshake time** at 0/0 — the crypto signature of each algorithm
  (`fig6`)
- Memory/CPU footprint compare (`fig9`, `fig10`, `resume_ressources.csv`)
- OLS regressions for the delay model (`regressions.txt`)

## Expected timing (cached images)

| Step | Time |
|---|---|
| Compose up + server ready | ~15–25 s |
| Benchmark (64 runs) | ~1.5–2 min |
| Analysis (container + 10 figures) | ~40–60 s |
| **Total** | **≈ 2.5–4 min** |

## Configuration (manual override)

The demo defaults are environment variables, settable on the command line:

```bash
RUNS_PER_CASE=5 BENCH_CASES="0:0 100:0" ./run.sh
```

| Variable | Default | Meaning |
|---|---|---|
| `RUNS_PER_CASE` | `8` | repetitions per (delay, loss, algorithm) cell — paired tests need ≥ 3 |
| `BENCH_CASES` | `0:0 20:0 50:0 100:0` | cells `"delay:loss"` to test |
| `CAP_START_SLEEP` | `0.3` | capture warm-up before the client (s) |
| `CAP_END_SLEEP` | `0.3` | capture drain floor before `kill -TERM` (s; the capture waits for the write to settle, self-calibrated) |

Restore the **full 12-cell plan** of the parent study:

```bash
BENCH_CASES="0:0 20:0 50:0 50:1 50:2 50:5 50:10 100:0 100:1 100:2 100:5 100:10" \
RUNS_PER_CASE=30 ./run.sh
```

## Project layout

```
README.md                     ← this file
.gitignore
lab/
  Dockerfile                  ← benchmark image (OpenSSL 3.5, tcpdump, tshark, tc)
  Dockerfile.analysis         ← analysis image (pandas, scipy, statsmodels, matplotlib)
  requirements-analysis.txt
  podman-compose.yml          ← two containers on a dedicated bridge network
  run.sh                      ← single entry point: build, compose, benchmark, analysis
  certs/setup_certs.sh        ← CA + server certificate generation
  scripts/
    run_benchmark.sh          ← benchmark loop (tc netem, tcpdump, openssl s_client)
    extract_metrics.py        ← pcap → phases (tshark field extraction, keylog)
    analysis/
      common.py               ← data loading, summary, helpers
      stats.py                ← resume, paired tests (t, Wilcoxon, FDR), OLS
      plots.py                ← 10 figures (PNG + PDF, 300 dpi)
      analyse.py              ← pipeline entry point + markdown report
```

## Academic notes

- **Soundness**: measurements are real TLS 1.3 exchanges with tcpdump-verified
  timing and OpenSSL keylogging; statistics are paired by run (tests require ≥ 3 pairs).
- **Critical honesty for the talk**: `n = 8` gives limited statistical power — the
  demo shows *method and direction of effects*, not the definitive estimates.
  The full `n = 30`, 12-condition study lives on the main branch for the written report.
- The delay calibration (`fig7`: `tls_to_app ≈ D`, `e2e ≈ 2D`) is the strongest
  reproducibility argument: it validates the `netem` harness itself.