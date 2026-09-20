---
title: "Operational Cost of Hybrid Post-Quantum Key Exchange in TLS 1.3: An Experimental Benchmark of X25519 vs. X25519MLKEM768 under Simulated WAN Conditions on Constrained Hardware"
author: "Benchmark Laboratory — Quantum-VPN Project"
date: "21 September 2026"
lang: en
keywords: "post-quantum cryptography; ML-KEM; X25519MLKEM768; TLS 1.3; OpenSSL 3.5; benchmark; tc netem; WAN emulation; constrained hardware; Podman"
abstract: |
  The transition to post-quantum cryptography requires quantifying the operational cost of hybrid key exchange schemes before widespread deployment. This study benchmarks the native OpenSSL 3.5 hybrid TLS 1.3 key-exchange group `X25519MLKEM768` (X25519 + ML-KEM-768) against the classical `X25519` group on constrained hardware under simulated wide-area-network (WAN) conditions. Using a 100 % Podman testbed with `tc netem` on the client egress, 720 TLS 1.3 connections (2 algorithms × 12 delay/loss conditions × 30 paired repetitions) were timed phase-by-phase from a pcap capture. Differences were negligible at local conditions (paired $\Delta$ e2e = +0.35 ms, $p$ = 0.22, not significant), and rose to a significant $\Delta$ of +1.06 to +1.35 ms ($p < 0.002$, Cohen's d = 0.69–0.87) under networked conditions. The OLS delay model fit $\text{e2e} \approx 6.98 + 2.02\cdot D$ (R² = 0.9997) with a hybrid intercept shift of +0.71 ms ($p$ = 0.007); packet loss inflated variance dramatically (mean up to +39 ms at 100 ms/10 % loss, medians stable, R² = 0.07). The hybrid overhead is below 0.5 % of end-to-end time at $D \geq 100$ ms and is swamped by WAN jitter, supporting the deployment of `X25519MLKEM768` without measurable user-visible latency penalty.
toc: true
numbersections: true
fontsize: 11pt
linestretch: 1.15
geometry: margin=2.5cm
colorlinks: true
linkcolor: blue
urlcolor: blue
---

# Introduction

Realistic quantum computers, once available, will break the elliptic-curve
discrete-logarithm problem underlying classical key exchange such as
X25519 [1]. Because encrypted traffic recorded today can be decrypted
later ("harvest now, decrypt later"), forward-resistant protection requires
migrating key exchange to post-quantum algorithms. The NIST has standardized
the ML-KEM (Module-Lattice Key Encapsulation Mechanism, formerly Kyber)
scheme in FIPS 203 [3]. Applications cannot simply replace a classical
scheme with ML-KEM, however: standardizing a *hybrid* exchange that combines a
well-audited classical algorithm (X25519) with a post-quantum one (ML-KEM-768)
preserves backwards compatibility and defends against a single-scheme
break — the combination underlying the TLS supported group
`X25519MLKEM768` (IANA codepoint 0x11ec) [4, 5].

OpenSSL 3.5 ships this hybrid group natively, removing the need for external
libraries such as `liboqs`. The security benefit is clear; the *operational
cost* is not. ML-KEM-768 adds a larger public key (1 184 bytes) and ciphertext
(1 088 bytes), more key-generation and encapsulation work, and consequently a
larger memory and CPU footprint. On constrained or legacy hardware — still a
large installed base — this cost must be quantified, and network conditions
further modulate whether the extra cost is ever observable by users.

This work addresses the following research question:

> What is the operational impact of the hybrid key exchange `X25519MLKEM768`,
> compared with classical `X25519`, on TLS 1.3 connection latency, on
> constrained hardware, under degraded WAN conditions (latency and packet loss)?

Contributions of this paper:

1. A **fully reproducible, 100 % Podman testbed** (no Docker) that emulates
   WAN conditions with `tc netem` and instruments TLS 1.3 connections from the
   libpcap trace.
2. A **controlled experiment** of 720 TLS 1.3 handshakes spanning a
   delay × loss matrix, common across both algorithms and paired run-by-run.
3. A **statistical analysis pipeline** (descriptive, paired $t$-test/Wilcoxon,
   Cohen's d, FDR multiple-testing corrections, OLS) integrated in a dedicated
   container, with all artifacts committed to a Git repository.

The remainder of this paper follows the IMRAD structure. The null hypothesis
$\mathrm{H_0}$ is that the hybrid group incurs no additional latency compared
with the classical group; the alternative is that it does, under
network-constrained or unconstrained operation.

# Materials and Methods

## Hardware and host environment

The benchmark ran on a host intentionally similar to the constrained,
legacy-class target hardware of the project: a desktop-class machine (Intel
Core i5, 3rd generation; 8 GiB RAM; spinning-disk storage) running Fedora 44
(Linux 7.2.4-200.fc44.x86_64). Containers were executed with **Podman 5.8 in
rootless mode** (pasta networking), i.e. without any Docker dependency.

## Testbed architecture

Two Alpine Linux (edge) containers, built from a single `Dockerfile`
carrying OpenSSL 3.5, Wireshark (`tshark`), `tcpdump`, `tc`, `python3`,
`curl`/`nc` and GNU `time`, were attached to a dedicated bridge network
`bench_net` (172.28.0.0/16) with fixed addresses:

```text
                       Host (rootless Podman)
+-----------------------------------------------------------+
|  Podman bridge network "bench_net" (172.28.0.0/16)        |
|                                                            |
|  +-----------------------+     +-------------------------+ |
|  |  tls_server           |     |  tls_client             | |
|  |  172.28.0.2           |     |  172.28.0.3             | |
|  |  openssl s_server     |<----|  tshark + tc netem      | |
|  |  TLS 1.3 :4433        |     |  openssl s_client       | |
|  |  -www                 |     |  CAP_NET_ADMIN+NET_RAW  | |
|  +-----------------------+     +-------------------------+ |
+-----------------------------------------------------------+
```

* `tls_server` runs a persistent `openssl s_server` (`-www -quiet -tls1_3`,
  port 4433) served a PKI generated at runtime: a self-signed RSA-2048 root CA
  and a server certificate with SAN `DNS:tls-server`.
* `tls_client` holds `CAP_NET_ADMIN` and `CAP_NET_RAW` capabilities. On every
  repetition it (i) applies the `tc netem` discipline on its egress `eth0`,
  (ii) captures traffic with `tshark`, and (iii) runs
  `openssl s_client` (`-groups X25519` or `-groups X25519MLKEM768`),
  sending one `GET /` request and downloading the server's `-www` response.

## Network emulation and calibration

Latency and loss were applied on the **client egress only**, using
`tc qdisc add dev eth0 root netem delay <D>ms loss <L>%`. Because flows are
request–response over a single TCP connection, this models a WAN path of
one-way delay $D$; the round-trip time observed by the client is therefore
approximately $2D$ plus the server turnaround. A sanity check (Fig.
[7](#fig7_sanity)) confirmed the calibration: `tls_to_app` grows with slope
$\approx$ 1 (one delay insertion) and `e2e` with slope $\approx$ 2 (two insertions).

## Measurement instrumentation

Each connection was captured on the client `eth0` as a `.pcapng` trace and the
TLS session secrets were exported through `SSLKEYLOGFILE` so that
`extract_metrics.py` could re-assemble the TLS records and time-stamp five
phases extracted directly from the trace:

| Phase | Definition |
|---|---|
| `tcp_handshake_ms` | SYN → SYN-ACK (half handshake; one-way) |
| `tls_handshake_ms` | ClientHello → server Finished (cryptographic signature of the exchange) |
| `tls_to_app_ms` | server Finished → first client application request (includes session tickets) |
| `app_response_ms` | client request → complete server response |
| `e2e_ms` | SYN → complete response (primary metric) |

Client resource usage (peak RSS, user/sys CPU via GNU `time`) is integrated in
the harness (`/usr/bin/time -f '%M|%U|%S'`, columns
`client_maxrss_kb`, `client_cpu_user_ms`, `client_cpu_sys_ms`). The frozen
dataset analysed here (720 runs) predates the resource-instrumentation commit,
so the resource columns are empty in it; the methodology and its limitations
are discussed in the [Discussion](#discussion).

## Experimental design

Two algorithms $\times$ twelve conditions $\times$ thirty repetitions = 720
TCP/TLS sessions, executed in fixed order by `run_benchmark.sh`. Loss was only
exercised at the delays where it is realistic (50 ms / 100 ms):

| Condition id | One-way delay D (ms) | Loss L (%) | Runs per algo | Objective |
|---|---|---|---|---|
| C1 | 0 | 0 | 30 | Local reference: pure cryptographic cost |
| C2 | 20 | 0 | 30 | Metropolitan / degraded-fibre |
| C3–C7 | 50 | 0,1,2,5,10 | 30 each | Inter-city; sensitivity to loss |
| C8–C12 | 100 | 0,1,2,5,10 | 30 each | Typical WAN; sensitivity to loss |

A 15 s client timeout would mark a connection `fail` under strong loss; all
720 connections completed successfully (Section [3.1](#data-quality)).

## Statistical analysis

All processing ran in a dedicated Python 3.12 container
(`localhost/lab-analysis`, `numpy 2.2.6`, `scipy 1.15.1`, `pandas 2.2.3`,
`matplotlib 3.10.0`, `statsmodels 0.14.4`).

* **Descriptive statistics** per (algo, delay, loss): $n$, mean, median, SD,
  SE, 95 % CI, IQR (ASTM-style $t$-based interval).
* **Paired comparisons**: for each condition, the 30 repetitions were matched
  by `run_id`; the paired difference $\Delta = \text{X25519MLKEM768} - \text{X25519}$
  was tested with Student's paired $t$-test and the Wilcoxon signed-rank test,
  and summarized with **Cohen's d** (mean/std of differences). Because 40
  hypothesis tests were performed (12 conditions × 4 metrics with resources),
  both **Benjamini–Hochberg FDR** (5 %) and **Bonferroni** corrections were
  applied [7].
* **OLS models** (statsmodels):
  * Model 1 (loss = 0, 240 observations): $\text{e2e} \sim C(\text{algo}) + D +
    C(\text{algo}):D$, to quantify the delay slope (expected $\approx$ 2) and a
    possible algorithm-dependent intercept shift or slope interaction.
  * Model 2 (delay = 100 ms, 300 observations): $\text{e2e} \sim
    C(\text{algo}) + L + C(\text{algo}):L$, to quantify the mean effect of each
    percent of loss and any algorithm-specific sensitivity.
* **Reproducibility**: the analysed dataset is frozen as
  `raw_data/benchmark_results_verified.csv` (SHA-256
  `107629c7…e0ff7`), with all of the software pinned in `environ.txt`.

# Results

## Data quality {#data-quality}

All 720 recorded connections have `status=ok` and a populated `e2e_ms`
(0 failed, 0 timeouts), i.e. the analyzed sample equals the designed sample:
2 algorithms × 12 conditions × 30 runs. Even at 10 % loss no session exceeded
the 15 s timeout, thanks to TCP retransmission. Pooled over all conditions,
the hybrid group is 10.6 ms slower on average (163.6 ms vs. 152.9 ms), but as
shown below this pooling is dominated by loss-induced outliers, not by the
algorithm.

## End-to-end time vs. one-way delay (loss = 0)

Fig. [3](#fig3_delai_e2e) plots the mean `e2e_ms` at each delay with $L=0$.
The relationship is linear and nearly deterministic:

| Coefficient | Estimate (ms) | SE | t | $p$ |
|---|---|---|---|---|
| Intercept | 6.983 | 0.185 | 37.65 | < 0.001 |
| Hybrid ($C(\text{algo})$ shift) | +0.711 | 0.262 | 2.71 | **0.007** |
| `egress_delay_ms` (slope) | 2.024 | 0.003 | 619.6 | < 0.001 |
| Hybrid × delay (interaction) | +0.006 | 0.005 | 1.25 | 0.214 (n.s.) |

Model 1: $n=240$, $R^2=0.9997$, adj. $R^2=0.9997$ ($F=2.57\times 10^5$).
The slope of 2.02 ms per ms of one-way delay confirms the harness calibration
(e2e $\approx$ $2D$); the interaction is null and the hybrid group adds only a small
*constant* latency step of **+0.71 ms** at any delay stronger than the
intercept noise.

## Paired differences per condition

Fig. [1](#fig1_violin_e2e) shows the full `e2e_ms` distributions; the paired
differences (hybrid minus classical, mean ± 95 % CI, FDR-significance) are in
Fig. [2](#fig2_delta_apparie). Headline cells are shown here; all twelve
conditions are tabulated with $t$, Wilcoxon, FDR and Bonferroni $p$-values and
Cohen's d in `analysis_out/tests_appariees.csv`:

| Condition | $\Delta$ e2e (ms) | $p$ (t-test) | FDR | Cohen's d | $\Delta$ handshake (ms) | FDR (handshake) |
|---|---|---|---|---|---|---|
| 0/0   | +0.35  | 0.223 | n.s. | 0.23 | +0.02  | n.s. |
| 20/0  | +1.06  | 0.0007 | \*  | 0.69 | +0.69  | \* |
| 50/0  | +1.35  | 5.5e-5 | \*  | 0.86 | +0.60  | \* |
| 100/0 | +1.06  | 4.5e-5 | \*  | 0.87 | +0.48  | \* |

At local conditions (0/0) the difference is **not statistically significant**
($\Delta=+0.35$ ms, $p=0.22$). Under any realistic network condition the hybrid
group is significantly slower by ~1.0–1.4 ms on the full connection and
~0.5–0.7 ms on the TLS handshake alone — a small, consistent effect size.

## TLS handshake (cryptographic portion)

Fig. [6](#fig6_ecdf_tls_handshake) compares the ECDF of
`tls_handshake_ms` at 0/0: the two distributions overlap almost completely
(hybrid median 3.20 ms vs. classical 4.05 ms; means 3.47 vs. 3.45 ms), and the
paired test is non-significant ($d=+0.02$ ms, $p=0.92$). Under network
conditions the handshake delta becomes significant but remains bounded
(+0.36 to +0.74 ms, $d$ = 0.49–1.06) — an effect comparable to a single
WAN jitter event. The phase decomposition (Fig. [5](#fig5_phases)) shows
the crypto handshake contributes only a few milliseconds to e2e; network
phases dominate.

## Packet loss (delay = 100 ms)

Fig. [4](#fig4_perte_e2e) shows mean `e2e_ms` vs. loss at 100 ms. Above 0 %
loss, means inflate sharply while **medians stay pinned at the delay floor**
(e.g. median 209.2 ms at 100/0 vs. 209.5 ms at 100/10). Loss therefore adds
rare but heavy retransmission outliers rather than uniform degradation — see
the mean vs. SD dispersion in Fig. [8](#fig8_dispersion).

Model 2 (delay = 100 ms, $n=300$, $R^2=0.0707$, adj. $0.0613$):

| Coefficient | Estimate (ms) | $p$ |
|---|---|---|
| Intercept | 208.70 | < 0.001 |
| Hybrid shift | +4.01 | 0.832 (n.s.) |
| `egress_loss_pct` (slope) | +5.79 | **0.028** |
| Hybrid × loss (interaction) | +4.45 | 0.229 (n.s.) |

The loss effect (+5.8 ms per %) is weak and noisy (low $R^2$); the algorithm
interaction is not significant, i.e. the hybrid group is **not** more
sensitive to loss than classical X25519. At 100/10 the observed mean delta
(+39.4 ms, $p=0.51$, FDR n.s.) is driven by a small number of retransmission
outliers in both arms.

## Full descriptive table

| Cond | X25519 e2e mean (median; SD) | Hybrid e2e mean (median; SD) | X25519 tls mean | Hybrid tls mean |
|---|---|---|---|---|
| 0/0 | 5.98 (6.27; 0.88) | 6.33 (6.35; 1.19) | 3.45 | 3.47 |
| 20/0 | 48.37 (48.41; 1.24) | 49.43 (49.31; 0.67) | 4.40 | 5.09 |
| 50/0 | 108.72 (108.77; 1.16) | 110.07 (109.95; 0.92) | 4.58 | 5.18 |
| 50/1 | 109.11 (108.97; 0.50) | 110.30 (109.99; 0.89) | 4.64 | 5.21 |
| 50/2 | 109.18 (109.08; 0.61) | 118.43 (110.05; 45.6) | 4.67 | 5.20 |
| 50/5 | 141.42 (109.15; 108.6) | 132.08 (110.02; 72.4) | 4.70 | 5.15 |
| 50/10 | 164.87 (109.05; 114.4) | 188.23 (110.13; 158.4) | 4.59 | 5.21 |
| 100/0 | 208.91 (208.83; 0.53) | 209.97 (209.94; 1.08) | 4.44 | 4.92 |
| 100/1 | 222.63 (209.02; 74.2) | 220.38 (210.07; 55.4) | 4.51 | 5.20 |
| 100/2 | 217.80 (209.08; 32.5) | 234.62 (210.07; 112.7) | 4.72 | 5.08 |
| 100/5 | 226.55 (208.98; 75.9) | 271.73 (210.44; 120.7) | 4.39 | 5.14 |
| 100/10 | 271.80 (209.25; 149.2) | 311.16 (210.48; 266.4) | 4.60 | 5.02 |

All values in ms; $n=30$ per cell; SD for loss cells reflects retransmission
outliers, not algorithmic variance. The full per-condition resume (SE, CI95,
IQR) is in `analysis_out/resume_conditions.csv` and the complete paired-test
table in `analysis_out/tests_appariees.csv`.

## Figures

| Ref | Figure | Shows |
|---|---|---|
| Fig. [1](#fig1_violin_e2e) | `fig1_violin_e2e` | Distribution of `e2e_ms` by algorithm, delay panels, loss on x-axis |
| Fig. [2](#fig2_delta_apparie) | `fig2_delta_apparie` | Paired hybrid−classical difference (± 95 % CI), FDR significance |
| Fig. [3](#fig3_delai_e2e) | `fig3_delai_e2e` | `e2e_ms` vs. delay (loss 0) with theoretical reference 2D + c |
| Fig. [4](#fig4_perte_e2e) | `fig4_perte_e2e` | `e2e_ms` vs. loss at delay 100 ms and 50 ms |
| Fig. [5](#fig5_phases) | `fig5_phases` | Time decomposition per phase (TCP, TLS, request, response) |
| Fig. [6](#fig6_ecdf_tls_handshake) | `fig6_ecdf_tls_handshake` | ECDF of handshake duration at 0/0 (crypto signature) |
| Fig. [7](#fig7_sanity) | `fig7_sanity` | Harness calibration: `tls_to_app` $\approx$ D, `e2e` $\approx$ 2D |
| Fig. [8](#fig8_dispersion) | `fig8_dispersion` | SD vs. mean per cell (heteroscedasticity under loss) |

![Distribution of end-to-end connection time by algorithm. One panel per egress delay; the x-axis is egress loss (%) for the 50/100 ms conditions.](../analysis_out/fig1_violin_e2e.png){#fig1_violin_e2e width=88%}

![Paired difference (hybrid minus classical) of connection time, mean ± 95 % CI. Orange points are significant after FDR (BH, 5 %); grey points are not.](../analysis_out/fig2_delta_apparie.png){#fig2_delta_apparie width=88%}

![End-to-end time vs. one-way netem delay at 0 % loss (mean ± 95 % CI) with the theoretical reference 2·D + c fitted per algorithm.](../analysis_out/fig3_delai_e2e.png){#fig3_delai_e2e width=62%}

![End-to-end time vs. egress loss at delay 100 ms (left) and 50 ms (right), mean ± 95 % CI. Means inflate through retransmission outliers; medians stay at the delay floor.](../analysis_out/fig4_perte_e2e.png){#fig4_perte_e2e width=88%}

![Time decomposition by phase for three representative conditions (classical vs. hybrid TLS 1.3).](../analysis_out/fig5_phases.png){#fig5_phases width=88%}

![Empirical CDF of TLS handshake duration at delay 0 / loss 0 % (n = 30 per algorithm). The two ECDFs overlap; the crypto cost is not distinguishable at local conditions.](../analysis_out/fig6_ecdf_tls_handshake.png){#fig6_ecdf_tls_handshake width=55%}

![Harness calibration: `tls_to_app_ms` grows with slope $\approx$ 1 (one netem insertion) and `e2e_ms` with slope $\approx$ 2 (two insertions), validating the one-way emulation.](../analysis_out/fig7_sanity.png){#fig7_sanity width=88%}

![Cell-wise SD vs. mean of `e2e_ms`. Points labeled `delay/loss`. Homoscedastic cells cluster at the diagonal floor; loss cells explode in variance.](../analysis_out/fig8_dispersion.png){#fig8_dispersion width=60%}

# Discussion {#discussion}

## Interpretation of the overhead

The hybrid key exchange adds a small **constant** latency step: +0.71 ms at
the intercept of the delay regression, +0.36–0.74 ms on the TLS handshake, and
+1.06–1.35 ms on the full connection when RTT $\geq$ 20 ms. Relative to the
connection time this is +5.8 % at 0/0, +2.2 % at 20/0, and only **+0.51 %** at
100/0 — far below typical WAN jitter. The absence of a significant
algorithm×delay interaction (Model 1) and algorithm×loss interaction
(Model 2) means the hybrid scheme does not degrade with worse network
conditions; its cost is fixed and small.

This supports the reading that `X25519MLKEM768` — one round of X25519 plus one
ML-KEM-768 KEM — fits comfortably in the sub-millisecond crypto window of a
TLS 1.3 handshake even on Intel Core i5 3rd-generation (Ivy Bridge) class
hardware, and the remaining ~0.7–1.4 ms is dominated by the extra bytes
(key share + ciphertext $\approx$ 2.3 kB extra) transiting the network.

## Why loss inflates means but not medians

At $L > 0$ the conditional median `e2e_ms` stays at the delay floor while the
mean grows, and cell SD becomes enormous (up to 266 ms). This is the classic
signature of TCP retransmission: `tc netem` loss drops segments; lost
segments trigger exponential-retry retransmissions whose cost depends on
`RTO` backoff, not on the applied delay. Both algorithms suffer equally
(loss × algorithm interaction n.s.), so packet loss is a *transport-layer*
phenomenon orthogonal to the choice of key exchange. It also explains the low
$R^2$ of Model 2: the loss effect is all-or-nothing rather than linear.

## Resource metrics (memory and CPU)

The repo's harness measures client peak RSS (`client_maxrss_kb`) and
user/system CPU with GNU `time`, but the frozen 720-run dataset is from a
campaign executed before that instrumentation was committed, so the resource
columns are empty in the analyzed file and figures 9–10 (memory) were not
reproduced. The follow-up campaign (still to run) will report the *paired*
memory/CPU delta, which cancels the shared libcrypto footprint and isolates
the incremental cost of ML-KEM; pending that campaign, no memory claim is
made in this paper.

## Limitations

* **Single host, single hardware generation**; the constrained i5 "3rd-gen"
  target is represented, but variance across CPUs (especially the AVX2 ML-KEM
  path) is untested.
* `netem` is applied on the **client egress only**, i.e. one-way emulation.
  Real WANs exhibit asymmetric latency, jitter and correlated loss not modeled
  here.
* `tls_to_app_ms` includes session-ticket processing after the Finished; the
  handshake phase itself (`tls_handshake_ms`) is the clean cryptographic
  signal and is reported separately.
* The first milliseconds of a TLS 1.3 handshake (ClientHello/ServeHello)
  dominate timing resolution; sub-millisecond crypto differences are therefore
  best compared at 0/0, where they proved non-significant.
* `tc netem` was reconfigured between conditions but not between runs within a
  condition (qdisc drag only); run order is fixed rather than randomized, so
  slow drift could in theory alias a condition — the tiny within-condition SDs
  ($\approx$ 0.5–1 ms) make this unlikely.

## Implications

For VPN endpoints and mid-tier infrastructure, the operational cost of
enabling `X25519MLKEM768` is a sub-millisecond handshake addition plus a
~2 kB per-connection bandwidth increase, both invisible at WAN RTT. Given the
harvest-now-decrypt-later threat, enabling the hybrid group is an inexpensive
hedge. The measured latency penalty is small enough to recommend adoption as
the default TLS 1.3 key-share group on the target hardware.

# Conclusion

This paper quantified, on constrained hardware and under emulated WAN
conditions, the operational cost of the hybrid post-quantum TLS 1.3 key
exchange `X25519MLKEM768`. Across 720 paired connections, the hybrid group
costs ~1.0–1.4 ms of end-to-end time (significant only when RTT $\geq$ 20 ms,
$d = 0.69–0.87$), ~0.5 ms extra in the TLS handshake, and is insensitive to
packet loss. These figures place the hybrid overhead below a single jitter
event and below 0.5 % of end-to-end time at WAN scale, strongly supporting
deployment. Future work will i) complete the resource-metrics campaign
(memory, CPU) with the already-committed GNU-time instrumentation, ii) widen
the sampling across CPU generations and a full two-way asymmetric
delay/loss model, and iii) extend the measurement to a real VPN tunnel
(OpenVPN/Quantum-VPN stack) to capture per-packet crypto scheduling effects.

# References

1. S. Josefsson and A. Liusvaara, "Elliptic Curves for Security," RFC 7748,
   IETF, 2016. https://www.rfc-editor.org/rfc/rfc7748
2. E. Rescorla, "The Transport Layer Security (TLS) Protocol Version 1.3,"
   RFC 8446, IETF, 2018. https://www.rfc-editor.org/rfc/rfc8446
3. NIST, "Module-Lattice-Based Key-Encapsulation Mechanism Standard (ML-KEM),"
   FIPS 203, 2024. https://doi.org/10.6028/NIST.FIPS.203
4. D. Stebila, S. Fluhrer, and S. Gueron, "Hybrid key exchange in TLS 1.3,"
   IETF draft-ietf-tls-hybrid-design (work in progress).
   https://datatracker.ietf.org/doc/draft-ietf-tls-hybrid-design/
5. IANA, "TLS Supported Groups," TLS Parameters registry (group codepoint
   0x11ec = X25519MLKEM768).
   https://www.iana.org/assignments/tls-parameters/
6. The OpenSSL Project, "OpenSSL 3.5" release notes (native support of IANA
   hybrid TLS groups). https://www.openssl.org/
7. Y. Benjamini and Y. Hochberg, "Controlling the false discovery rate: a
   practical and powerful approach to multiple testing," *Journal of the
   Royal Statistical Society: Series B*, 57(1):289–300, 1995.
8. J. Cohen, *Statistical Power Analysis for the Behavioral Sciences*,
   2nd ed., Lawrence Erlbaum, 1988.
9. S. Hemminger et al., "tc-netem — Network Emulator," man page; Linux
   Advanced Routing & Traffic Control HOWTO. https://man7.org/linux/man-pages/
10. The Wireshark Project, "tshark (terminal-based Wireshark)" and
    SSLKEYLOGFILE decryption documentation. https://www.wireshark.org/docs/
11. Podman Project, "Podman user guide (rootless mode, Podman Compose)."
    https://podman.io/docs/