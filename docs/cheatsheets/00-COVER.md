---
title: "Quantum-VPN — TLS 1.3 Benchmark Cheatsheet Set"
subtitle: "X25519 vs X25519MLKEM768 under emulated WAN conditions"
date: "September 2026"
lang: en
geometry: margin=2.2cm
fontsize: 10pt
linkcolor: blue
toc-depth: 2
mainfont: DejaVu Sans
monofont: DejaVu Sans Mono
colorlinks: true
headcolor: black
---

# Work Summary

This document collects the full set of cheatsheets produced for the
`quantum-vpn` project together with a concise summary of the work done during
this session. This PDF is generated from the nine Markdown files under
`docs/cheatsheets/` via `pandoc`.

## What this project is

A containerised benchmark comparing the classical `X25519` TLS 1.3 key
exchange with the hybrid post-quantum `X25519MLKEM768` scheme (ML-KEM-768 /
FIPS 203, native in OpenSSL 3.5). A client container emulates one-way
**delay** and **loss** with `tc netem`, then completes 30 TLS 1.3 handshakes
per 12 condition cells per algorithm (720 connections total). Each connection
is captured with `tshark`, decrypted with the TLS keylog, and summarised as
one CSV row of phase timings plus client resource use (GNU time). A Python
statistics pipeline (pandas / scipy / statsmodels / matplotlib) then applies
paired tests (Student + Wilcoxon, BH-FDR corrected), effect sizes, Student-$t$
confidence intervals, and two design-aware OLS regression models with
interaction terms.

## Coverage of the set

| File | Subject |
|------|---------|
| `00-INDEX.md` | Master index + end-to-end flow of the benchmark and analysis |
| `01-bash.md` | Shell idioms used by the `lab/` scripts |
| `02-podman.md` | Rootless Podman + `podman-compose`, capabilities, volumes, images |
| `03-openssl.md` | Certificate generation, `s_server`, `s_client`, group checks |
| `04-tc.md` | `tc netem` delay/loss emulation in the client container |
| `05-tools.md` | tshark, GNU time, nc, ss, awk/grep/tr, apk, pip freeze |
| `06-python.md` | Structure of the analysis codebase: modules, CLI, data contract |
| `07-python-libraries.md` | The pinned library APIs used (pandas/numpy/scipy/statsmodels/matplotlib) |
| `08-statistics.md` | Methodology with inline LaTeX formulas |

## Highlights established during this session

- The environment is fully podman-rootless; the harness only lives in the
  `tls_client` container and always cleans its qdisc via a trap.
- FDR (Benjamini–Hochberg) is the significance standard; Bonferroni columns are
  informative only.
- The client-resource analysis path (`client_*` columns, fig9/fig10) is dormant
  because the committed CSVs predate those columns.
- An `openssl version` gate (3.5.x) plus a group-membership check are the two
  runtime capabilities the harness verifies before benchmarking.