# Roadmap — TLS 1.3 Post-Quantum Lab, from nothing to `main`-equivalent

Rebuild the benchmark lab from first principles, learning each layer by hand before
automating it. The end state must be a professional, reproducible pipeline equivalent
in capability to the `main` branch — but written so that every line has a story you
personally lived through.

---

## Workspace facts

| | |
|---|---|
| **Branch** | `rebuild/tls13-lab-v2` |
| **Worktree** | `./rebuild/` (inside the repository root, alongside `./main/`) |
| **Base** | branched from `memoire` at `be5a9e8` |
| **Current checkout** | stays on `memoire` — this worktree is never entered for the rebuild |
| **Inherited files** | `cahier_des_charges.md`, `chapters/` — context from `memoire`, not part of the rebuild |

Create commands already executed:

```bash
git worktree add -b rebuild/tls13-lab-v2 ./rebuild refs/heads/memoire
```

---

## Goal

Build a containerised benchmark that measures whether the hybrid post-quantum TLS 1.3
key exchange (`X25519MLKEM768`) costs anything measurable against the classic group
(`X25519`), decomposed into connection phases, analysed with paired statistics, and
reported with figures — all reproducible on a machine that is not yours.

## Non-negotiable principles

1. **The rhythm.** Every task is: *do it by hand in a terminal → write the smallest
   script that reproduces it → commit → run the script.* Manual exploration produces no
   commit, because there is nothing to commit yet. The commit captures understanding
   you have just earned, never a design you have merely been told about.
2. **The pain ledger.** Each milestone ends at a wall you hit personally. The next
   milestone exists to remove that wall. Nothing is automated speculatively.
3. **One config surface.** Every tunable lives in `lab/config.sh` and nowhere else.
4. **Nothing defensive before M6.** Clarity beats hardening until you know what
   actually breaks. Every robustness feature in M6 is earned by a failure you watched.
5. **Human-maintainable over machine-optimised.** Boring, explicit, readable code.
   A five-line loop that a reader understands beats a clever one they must trust.
6. **Highly customisable.** Changing the algorithms, the delays or the repetition count
   must never require editing logic.

### Pain ledger

| Transition | Wall that motivates it |
|---|---|
| M1 → M2 | "I retyped the same commands with different values and threw the numbers away." |
| M2 → M3 | "It broke on a different machine — wrong openssl, no PQ group, missing tshark." |
| M3 → M4 | "Three repetitions cannot separate signal from noise; outliers drag the mean." |
| M4 → M5 | "The table tells me *what*, but I cannot see the shape of the distribution." |
| M5 → M6 | "It works on my machine, takes 40 minutes, and there is no record of what ran." |

### Explicitly out of scope

Not rebuilt in this branch: `graphify-out/`, `docs/cheatsheets/`, `lab/report/`
(LaTeX + PDF), `.claude/`, `.opencode/`, `AGENTS.md`, `CLAUDE.md`.

The full 720-handshake matrix is **documented but not executed** here — see M7.

### Target layout

```
lab/
  config.sh                     # every knob; sourced by all scripts
  certs/make_certs.sh           # PKI, generated at runtime
  bench/                        # runs INSIDE the client container
    env_check.sh                #   toolchain assumptions
    run_benchmark.sh            #   the measurement loop
    extract_phases.py           #   pcap + keylog -> one CSV row
  analysis/                     # runs INSIDE the analysis container
    describe.py                 #   descriptive statistics
    paired.py                   #   paired tests, Cohen's d, FDR
    common.py                   #   shared data contract
    figures.py                  #   figure suite
    analyse.py                  #   orchestrator + report generator
  Dockerfile                    # measurement image
  Dockerfile.analysis           # analysis image
  podman-compose.yml            # topology
  run.sh                        # benchmark orchestrator
  run_analysis.sh               # analysis orchestrator
  README.md                     # written last, in M6
  raw_data/                     # generated, gitignored
  analysis_out/                 # generated, gitignored
```

---

## M0 — Prepare the workspace

**Exit when:** the branch is live and runtime artifacts cannot be committed.

- [ ] **T0.1** Confirm the worktree is on the right branch
  - `run:` `git rev-parse --abbrev-ref HEAD` → `rebuild/tls13-lab-v2`
- [ ] **T0.2** Add `.gitignore`
  - paths: `lab/raw_data/`, `lab/analysis_out/`, `lab/certs/*.{key,crt,csr,srl}`,
    `__pycache__/`, `*.pyc`, `lab/certs/`
  - `run:` `git check-ignore -v lab/certs/server.key lab/raw_data/r.csv lab/analysis_out/a.md`
    → expect three hits
  - `commit:` `chore: ignore runtime artifacts and generated outputs`

---

## M1 — One handshake, by hand, on loopback

No containers, no compose, no scripts yet. Two terminals, host tools only.

**Exit when:** you have personally derived the five phase timings from a packet
capture, you can reproduce them with a script, and your certificate algorithm is a
decision backed by a measurement rather than a default.

- [x] **T1.1** Generate a self-signed certificate by hand
  - `run:` `openssl req -x509 -newkey rsa:2048 -nodes -keyout /tmp/k.pem -out /tmp/c.pem -days 1 -subj "/CN=localhost" -addext "subjectAltName=DNS:localhost"`
  - `observe:` `openssl x509 -in /tmp/c.pem -noout -ext subjectAltName` → `DNS:localhost`
  - `note:` RSA-2048 here is a **placeholder**. It is deliberately the wrong choice for
    this benchmark and T1.3b will prove why, on measured data, before you commit to one.
  - `gotcha:` the subject needs a **leading slash** — `-subj "CN=localhost"` fails, and
    the error names no field, so it reads like an OpenSSL bug.
  - `commit:` `certs: generate a self-signed localhost certificate`
- [x] **T1.2** Serve in terminal A, connect in terminal B, read `-brief`
  - `run:` `openssl s_server -accept 4433 -cert /tmp/c.pem -key /tmp/k.pem -www -tls1_3`
  - `run:` `openssl s_client -connect 127.0.0.1:4433 -servername localhost -tls1_3 -groups X25519 -brief`
  - `observe:` where the negotiated group surfaces; `-verify_return_error` vs the default
  - `gotcha:` the option is `-verify_return_error` with **underscores**. `-verify-return-error`
    is rejected as unknown.
  - `gotcha:` `s_client` waits on stdin after the handshake. Without `< /dev/null` the
    command hangs forever and the timing never terminates.
- [x] **T1.3** Discover whether *your* openssl knows the post-quantum group
  - `run:` `openssl list -tls1_3 -tls-groups` → this openssl 3.5.8 **does** offer `X25519MLKEM768`
  - `run:` repeat T1.2 with `-groups X25519MLKEM768`
  - `observe:` classical shows `Peer Temp Key: X25519, 253 bits`; hybrid shows
    `Negotiated TLS1.3 group: X25519MLKEM768`. Cipher stayed `TLS_AES_256_GCM_SHA384`.
  - `commit:` `bench: script a single client/server handshake for both groups`
- [x] **T1.3b** Quantify the signature cost **before** choosing a certificate algorithm
  - *why this task exists.* In TLS 1.3 the key exchange and the signature are two
    independent mechanisms. The group is selected by the client's `supported_groups`
    (`s_client -groups`); the authentication signature is produced by the key inside the
    server certificate. They do not interact — so a certificate algorithm is a free
    choice, and therefore a **confound you control**.
  - *why it matters.* The server signs between ClientHello and its Finished, which is
    exactly the span your `tls_handshake_ms` metric covers. The signing cost lands
    *inside* the headline number.
  - `run:` generate a second server cert with `-newkey ec -pkeyopt ec_paramgen_curve:P-256`
  - `run:` repeat the same handshake roughly 20× against each cert, `time` it, compare
  - `observe:` the gap **is** the signing cost — RSA-2048 signing is an order of magnitude
    slower and far more variable than ECDSA P-256, and it is of the same order as the
    entire X25519 key exchange
  - `observe:` the certificate is also roughly twice as large, adding bytes to the flight
  - `decide:` record the chosen algorithm **and the measurement that justifies it** in the
    body of the `certs/make_certs.sh` commit. Recommended: **ECDSA P-256** — cheap to sign,
    small, and the most representative of a modern TLS 1.3 server. Ed25519 is marginally
    cheaper and smaller if you want the lowest possible floor.
  - `rules:` the algorithm must be **identical across both arms** (X25519 and
    X25519MLKEM768) — that is what makes the paired difference interpretable. Never pick
    per-arm.
  - `rules:` keep `-CAfile` and `-verify_hostname` enabled on the client. Verification is
    local and outside the timed path; disabling it would make the numbers unrepresentative
    of a real connection.
  - `note:` `-sigalgs` is redundant here. That extension constrains what the server *may*
    choose, but since you generate the server certificate yourself, its key type already
    pins the choice.
  - `commit:` `certs: choose the server key algorithm from measured signing cost`
  - **RESULT — ECDSA P-256.** 50 timed handshakes per arm, `X25519` held constant, both
    arms using the same instrument so the delta stays valid:
    | arm | cert size | median | mean |
    |---|---|---|---|
    | RSA-2048 | 1143 B | **16.0 ms** | 16.18 ms |
    | ECDSA P-256 | 607 B | **12.0 ms** | 12.64 ms |
    Median gap: **RSA slower by 4.0 ms**, on a 12 ms handshake.
  - `gotcha:` `openssl speed` predicted only ~1.14 ms for that gap. A hot in-process loop
    **underestimates real handshake cost by roughly 3×** — process startup and config
    loading dominate a single-shot signing operation. Do not calibrate against `speed`.
  - `observe:` the host is an i5-3230M @ 2.60 GHz (2013). The RSA penalty is *larger* here
    than on modern silicon, which strengthens rather than weakens the conclusion.
  - `note:` the absolute values above were inflated ~3 ms by the instrument. See T1.4.
- [x] **T1.4** Feel the latency model before ever plotting it — **the stated model was wrong**
  - `run:` time `openssl s_client …` at zero delay, then under
    `tc qdisc add dev lo root netem delay 50ms`
  - **RESULT: `e2e_ms = 6D + c`, not `2D + c`.** Measured median **315 ms** at
    `D=50`, exit code 0 on all 10 runs. The delay component is 300 ms, leaving
    `c ≈ 15 ms`.
  - `why:` `e2e` spans **three** round trips, not one — the TCP handshake, the TLS 1.3
    flight (ClientHello → the server's whole response), and the client's Finished →
    the application data `s_server -www` sends back. Each costs `2D`.
  - `decide:` `D` is **one-way**, so `DELAYS` holds one-way netem values and the
    x-axis of every figure means one-way delay. Stated here once so fig1's axis is
    never mislabelled as RTT.
  - `gotcha:` **a stale `tc` qdisc silently corrupts the next run.** A 50 ms qdisc was
    left installed on `lo` across an entire measurement session, and two "fast"
    results turned out to be something else entirely — see T1.4b.
  - `gotcha:` **always print the client's exit code alongside the timing.** A silent
    `openssl` failure exits in ~6 ms and looks like an excellent handshake.
  - `gotcha:` `$(date +%s%3N)` forks and execs — measured 1499 µs/call against 75 µs
    for bash's `EPOCHREALTIME` builtin. On a 15 ms handshake `date` inflates every
    number by ~3 ms. Use `EPOCHREALTIME`; `date`'s millisecond truncation also costs
    you a digit of resolution.
- [x] **T1.4b** The path bug that produced two fake results
  - *why this is its own entry.* Two separate "measurements" looked plausible and were
    both meaningless, and the failure mode is silent. Worth recording so it is not
    repeated.
  - `observe:` commands were run from `/tmp/openssl` with certs copied there **flat**,
    while the command asked for `lab/certs/server.crt`. That relative path resolves to
    `/tmp/openssl/lab/certs/server.crt`, which does not exist — there is no `lab/`
    directory there at all.
  - `observe:` `openssl s_client` found no CA file, printed a verification error to the
    discarded `2>&1`, and **exited in ~6 ms**. A separate `openssl version` call — which
    does nothing but start the binary — also measured **6 ms**. The two matching is the
    proof that no handshake ever occurred.
  - `decide:` resolve certificate paths from the **script's own location**
    (`BASH_SOURCE`), never from the caller's cwd. Fixed in
    `lab/bench/one_handshake.sh` via `CERT_DIR`.
  - `rules:` when a result is *suspiciously fast*, suspect the harness before the
    machine. Confirm `rc=0` and confirm the timing is still non-trivial after adding.
- [x] **T1.5** Add a `DELAY_MS` knob that applies and clears `tc`
  - `note:` `DELAY_MS` is a **one-way** netem delay, per the T1.4 decision. `0` installs
    no qdisc at all.
  - `decide:` call `tc` without `sudo` by default, gated on an env var — so the M3 client
    container can reuse this unchanged under `NET_ADMIN`. Never hardcode `sudo`.
  - `decide:` bash permits exactly **one** `EXIT` trap, so killing the server and
    deleting the qdisc must live in a single `cleanup` function. Kill by recorded PID,
    never `pkill`, or the script can destroy an `s_server` in an unrelated terminal.
  - `decide:` wait for the listener via bash's `/dev/tcp`, not `nc`, to avoid depending
    on a binary whose presence is unverified.
  - `run:` `./lab/bench/one_handshake.sh 0` then `sudo ./lab/bench/one_handshake.sh 50`,
    then `tc qdisc show dev lo` → **`noqueue`**, or the trap is broken.
  - `commit:` `bench: apply and clear tc netem delay from a script parameter`
  - **STATUS: script written and committed, smoke test still pending.** The user runs it
    by hand, per the M1 rule that nothing is committed before it has been executed.
- [ ] **T1.6** Capture one handshake, then read the whole capture
  - `decide:` use **`dumpcap`, not `tcpdump`** — it carries `cap_net_admin,cap_net_raw`,
    so no `sudo` is needed, and neither will M3's container have any. The M3 client
    captures its own traffic over `eth0` from inside the container.
  - `decide:` capture with **`X25519`** first. Decrypted classical TLS keeps the trace
    simple while the extractor is being written; the hybrid arm is then a rerun with one
    changed argument.
  - `decide:` the capture is the **primary instrument**, not a cross-check. Wall-clock
    carries `c ≈ 15 ms` of process startup, which is 5% noise at `D=50` but would swamp
    the signal at small delays — exactly the regime M1 needs to resolve.
  - `run:` `dumpcap -i lo -w /tmp/hand.pcapng &` around one handshake
  - `run:` `tshark -r /tmp/hand.pcapng`
  - `observe:` this is where `6D + c` stops being inference. If three round trips appear
    in the capture, the model is measured. If it decomposes otherwise, revise T1.4 and
    T5.2 before building on either.
- [ ] **T1.7** Narrow to fields and locate the handshake markers
  - `run:` `tshark -r /tmp/hand.pcapng -T fields -e frame.time_epoch -e tls.handshake.type`
  - `observe:` type `1` is ClientHello, type `20` is Finished
- [ ] **T1.8** Unlock decryption with the key log
  - `run:` add `-keylogfile /tmp/keys.log` to `s_client`, rerun, then
    `tshark -r /tmp/hand.pcapng -o tls.keylog_file:/tmp/keys.log -T fields -e tls.handshake.type -e tls.handshake.length`
  - `observe:` TLS becomes readable — this is what makes phase timing exact
- [ ] **T1.9** Compute the five deltas **by hand**, in the terminal
  - `syn→synack`, `ClientHello→Finished`, `Finished→request`, `request→response`, `syn→response`
  - `observe:` `e2e = tcp + tls + tls_to_app + app_response`
- [ ] **T1.10** Write the first draft of the extractor — deliberately unglamorous
  - hardcoded `/tmp/hand.pcapng`, no argparse, prints the five numbers
  - `run:` `python3 lab/bench/extract_phases.py` → must match your hand arithmetic
  - `commit:` `bench: extract five connection phases from pcap plus keylog (first draft)`

> **Wall:** you retyped the same commands with different values and threw the numbers away.

---

## M2 — A CSV, and the birth of `config.sh`

**Exit when:** one command produces a machine-readable dataset you can reshape without
touching code.

- [ ] **T2.1** A deliberately dumb nested loop: hand-written header, one row per run
  - 2 groups × 2 delays × 3 repetitions; no `set -e`, no traps, no preflight
  - `run:` `bash lab/bench/run_benchmark.sh` then `column -s, -t lab/raw_data/results.csv` → 12 rows
  - `commit:` `bench: append one CSV row per handshake`
- [ ] **T2.2** Create `lab/config.sh` as the single source of tunables
  - keys: `GROUPS`, `DELAYS`, `REPETITIONS`, `BASE_DELAY`, `PORT`, `IFACE`
  - `commit:` `lab: centralise every tunable in config.sh`
- [ ] **T2.3** Make both bench scripts `source config.sh`
  - `run:` change only `REPETITIONS` → the row count must follow
  - `commit:` `bench: drive the matrix from config.sh`
- [ ] **T2.4** Add `status` and `client_exit` columns, after an unexplained `fail`
  - `commit:` `bench: record per-run status and client exit code`
- [ ] **T2.5** Add resource metrics with `/usr/bin/time -f '%M|%U|%S'`
  - `observe:` real MaxRSS values, and their roughly 4 KB page granularity
  - `commit:` `bench: capture client peak RSS and CPU with GNU time`
- [ ] **T2.6** Apply the naive drain fix, after producing an **empty pcap**
  - `sleep 1` before sending `SIGTERM` to **dumpcap**
  - `commit:` `bench: drain the capture buffer before terminating dumpcap`

> **Wall:** it broke on a different machine — wrong openssl, no PQ group, missing tshark.

---

## M3 — Pin the environment (containers, minimally)

Containers arrive here, and only here — because you now need them.

**Exit when:** the run is reproducible on a machine that differs from yours.

- [ ] **T3.1** `bench/env_check.sh` — state explicitly which binaries and versions the pipeline assumes
  - `run:` `bash lab/bench/env_check.sh` → your host baseline (openssl 3.5.8, podman 5.8.7)
  - `commit:` `bench: report the assumed toolchain`
- [ ] **T3.2** A minimal `lab/Dockerfile` — `FROM alpine:edge` plus one `apk add --no-cache` line, **no retry wrappers yet**
  - `run:` `podman build -t localhost/lab-bench lab && podman run --rm localhost/lab-bench openssl version`
  - `observe:` the version is pinned by the image, not by your host
  - `commit:` `lab: add minimal benchmark image`
- [ ] **T3.3** Imperative containers — type the flags yourself in `bench/up.sh` / `down.sh`
  - server: `--net bench_net --ip 172.28.0.2`
  - client: `--ip 172.28.0.3 --cap-add NET_ADMIN --cap-add NET_RAW --entrypoint tail -f /dev/null`
  - `run:` `podman exec lab-client ip -4 addr show eth0` → `172.28.0.3`
  - `run:` `podman exec lab-client tc qdisc show dev eth0` → **works**; the same command in the server → **fails**
  - `observe:` why the capability is scoped to a single container
  - `commit:` `bench: run the two containers imperatively with static IPs`
- [ ] **T3.4** Now write `lab/podman-compose.yml` — put it beside T3.3 and observe that compose is a transliteration of the flags you just typed
  - `commit:` `lab: translate the imperative run into podman-compose`
- [ ] **T3.5** Move `tc` **inside** the client container onto `eth0` — no host-veth / `iflink` gymnastics
  - `commit:` `bench: apply netem inside the client container`
- [ ] **T3.6** `lab/run.sh` — up → readiness loop (`for i in $(seq 30); do nc -z …`) → exec benchmark → down; loop inline for now
  - `run:` `./lab/run.sh`, then `podman ps -a` → observe what leaks
  - `commit:` `run: orchestrate up, readiness probe, benchmark and down`

> **Wall:** three repetitions per cell cannot separate signal from noise; at high loss the outliers drag the mean far from the typical case.

---

## M4 — Statistics, one concept per commit

`lab/analysis/` starts empty. Each step adds exactly one idea and prints a table you read.

**Exit when:** a reported difference carries an interval and a multiplicity-corrected p-value.

- [ ] **T4.1** `analysis/describe.py` — `groupby(["group","delay_ms"]).e2e_ms.agg(["count","mean","std","median"])`
  - `run:` `python3 lab/analysis/describe.py`
  - `observe:` `std` exploding at high loss
  - `commit:` `analysis: print count, mean, std and median per cell`
- [ ] **T4.2** Add IQR beside mean and median — one sentence in the commit body on why it matters here
  - `commit:` `analysis: add IQR alongside the mean`
- [ ] **T4.3** Add `se = std/sqrt(n)` and a 95 % t-interval
  - `run:` at n=3 → the interval explodes; raise `REPETITIONS`, run again → it shrinks
  - `observe:` this is what *justifies* `REPETITIONS` instead of guessing it
  - `commit:` `analysis: add standard error and a 95% t interval`
- [ ] **T4.4** Inspect the outliers and make an explicit, written decision to trim or not — **the decision is the artifact**
  - `observe:` know which noise you are looking at. Pairing (T4.5) already absorbs
    per-run variance — including the signature cost you measured in T1.3b, which is
    common to both arms. Decide against that background, not against raw spread.
  - `commit:` `analysis: record the outlier-handling decision`
- [ ] **T4.5** Pair the two groups by repetition and inspect the *differences*
  - `observe:` pairing removes between-run variance; most of the unpaired spread was that
  - `commit:` `analysis: pair the two groups by repetition`
- [ ] **T4.6** Add paired Cohen's *d* and a paired t-test, then read the p-value
  - `commit:` `analysis: add paired Cohen's d and a paired t-test`
- [ ] **T4.7** Face multiplicity: 4 metrics × 8 cells = 32 tests. Add Benjamini-Hochberg FDR
  - `observe:` how many "significant" results survive correction
  - `commit:` `analysis: control the false discovery rate across cells`
- [ ] **T4.8** Consolidate loading, validation and descriptives into `analysis/common.py`
  - `run:` every script still passes — the extraction is behaviour-preserving
  - `commit:` `analysis: extract the shared data contract into common.py`

> **Wall:** the table tells me *what*, but I cannot see the shape of the distribution or spot the one broken cell.

---

## M5 — Figures, one commit each

**Exit when:** every claim from M4 has a picture that makes it checkable.

- [ ] **T5.1** `figures.py` scaffold — palette, `_save` (PNG), dispatcher
  - `commit:` `figures: add figure scaffold and dispatcher`
- [ ] **T5.2** fig1 — `e2e` versus delay per group, **with the `6D + c` reference measured in T1.4**
  - `run:` generate, then look at the PNG
  - `observe:` slope approximately **6**, not 2. `e2e` spans three round trips, each
    costing `2D` on a one-way delay axis. A slope near 2 means the harness is wrong; the
    original expectation of 2 was simply the wrong expectation, corrected in T1.4.
  - `label:` the x-axis is **one-way** delay in ms, per the T1.4 decision. Never label it RTT.
  - `commit:` `figures: e2e versus delay with the 6D+c calibration reference`
- [ ] **T5.3** fig2 — ECDF of `tls_handshake_ms` at zero delay, the hybrid's crypto signature
  - `commit:` `figures: ECDF of handshake time as the crypto signature`
- [ ] **T5.4** fig3 — paired delta with confidence intervals
  - `commit:` `figures: paired delta with confidence intervals`
- [ ] **T5.5** fig4 — distribution per condition
  - `commit:` `figures: distribution per condition`
- [ ] **T5.6** fig5 — temporal breakdown by phase
  - `commit:` `figures: temporal breakdown by phase`
- [ ] **T5.7** fig6 — dispersion versus mean
  - `run:` after each figure — look at the PNG before committing
  - `commit:` `figures: dispersion versus mean`

> **Wall:** it works on my machine, takes 40 minutes, and there is no record of what actually ran.

---

## M6 — Professional finish (the `main` feature set, each one earned)

**Exit when:** the pipeline is robust, self-documenting, and reproducible months later.

- [ ] **T6.1** `set -Eeuo pipefail`, `trap clear_qdisc EXIT`, per-run status recording
  - *earned by:* a stale `tc qdisc` silently corrupting the next run
  - `commit:` `bench: fail fast and always clear the qdisc on exit`
- [ ] **T6.2** Make `CSV_COLUMNS` a single constant and assert row arity
  - *earned by:* `main` hand-appends a fallback row with **17** fields against a **15**-column header
  - `run:` corrupt a row deliberately → the assert must fire with expected versus actual counts
  - `commit:` `bench: single-source the CSV header and assert row arity`
- [ ] **T6.3** One row writer — `extract_phases.py` always emits the row (empty metrics when there is no capture)
  - `run:` point it at a nonexistent pcap → a valid row and exit 0
  - `commit:` `bench: make the extractor the sole CSV row writer`
- [ ] **T6.4** Adaptive drain — poll until the file exceeds 24 bytes, then until its size is stable — replacing your `sleep 1`
  - `run:` five consecutive smoke runs → every pcapng is non-empty
  - `commit:` `bench: replace the fixed drain sleep with a size-stability poll`
- [ ] **T6.5** Idempotent certificates: early-exit, `umask 077`, SAN extension, `chmod 600`
  - keep the algorithm chosen in T1.3b — do **not** fall back to `rsa:2048` while
    "simplifying"; that is the confound T1.3b was measured to eliminate
  - *earned by:* regenerating certificates every run until it broke something
  - `run:` run twice → the serial must not change
  - `run:` `openssl s_server -cert …` transmits only the leaf, so the **CA** key type is
    irrelevant to handshake timing — confirm with `tshark -r … -Y tls.handshake` that no
    CA certificate appears in the flight, then stop thinking about it
  - `commit:` `certs: make generation idempotent and key permissions explicit`
- [ ] **T6.6** Add an `apk` retry wrapper, then split `tshark` into its own layer
  - *earned by:* a mirror failure in the middle of a build
  - `commit:` `lab: retry flaky apk installs and layer tshark separately`
- [ ] **T6.7** Split out `run_analysis.sh` and `Dockerfile.analysis` with pinned requirements
  - `run:` `./lab/run_analysis.sh --check` → five library versions printed
  - `commit:` `analysis: separate the analysis image and runner`
- [ ] **T6.8** Preflight gates: openssl 3.5.x, group advertised by the library, `eth0` present, refuse the docker-compose provider
  - *earned by:* each already bit you once, in the order you hit them
  - `run:` break each gate in turn → the message must tell you how to fix it
  - `commit:` `run: validate the toolchain with actionable preflight gates`
- [ ] **T6.9** Write `environ.txt` (versions plus `pip freeze`) during the analysis run
  - `commit:` `analysis: record the analysis environment for reproducibility`
- [ ] **T6.10** `analyse.py` generates `analysis_out/analyse.md` with a **dynamic** header
  - *earned by:* `main` hardcodes `…_verified.csv` while reading `benchmark_results.csv`
  - `run:` grep the generated report for the filename actually read
  - `commit:` `analysis: generate the report with a dynamic header`
- [ ] **T6.11** Write `lab/README.md` last, from your own M6 notes
  - `commit:` `docs: document the pipeline, the CSV format and troubleshooting`
- [ ] **T6.12** Reduced-matrix end-to-end run: `REPETITIONS=5`, three cells
  - `run:` verify `results.csv` → `analyse.md` + figures all regenerate
  - `commit:` `lab: validate the full pipeline end to end`
- [ ] **T6.13** Tag `v1`

---

## M7 — Deferred (documented, not executed here)

- [ ] **T7.1** The full matrix — 12 delay/loss cells × 30 repetitions = 720 handshakes
  - recorded in the README as a single command with the exact `BENCH_CASES` and `REPETITIONS` values
  - **not** run on this branch by design; execute it when you want the paper numbers

---

## Totals

- **7 milestones**, **54 tasks**, **45 commits** (the other 9 tasks are pure exploration
  and deliberately produce no commit — they produce understanding).
- **Time shape:** M1 and M2 are dominated by your own exploration and are the two worth
  resisting the urge to rush — every later milestone leans on them. T1.3b is the highest-
  leverage half hour in the roadmap: it removes a confound from every number you will
  ever publish on this branch. M3–M5 are steady. M6 is mechanical because the thinking
  is already done. M7 is one command you own.

---

## Design decisions you are deliberately *not* inheriting

Carried forward from `main` and `demo-minimal`, deliberately introduced late so that
each one is earned rather than assumed:

| Fix | What `main` does | Introduced in |
|---|---|---|
| **Certificate algorithm chosen from measurement** | `rsa:2048` for CA and leaf; signing cost lands inside `tls_handshake_ms` | **T1.3b** (early, and measured) — **done, chose ECDSA P-256** |
| Latency model assumed rather than measured | assumes `e2e = 2D + c`; `e2e` actually spans three round trips | **T1.4** — **corrected to `6D + c`** |
| Privileged capture | `tcpdump` on the host | **T1.6** — `dumpcap`, already `cap_net_raw` |
| Cert paths resolved from cwd | breaks silently when run from elsewhere | **T1.4b** — resolved from `BASH_SOURCE` |
| Wall clock as primary metric | `date`-based timing with a ~3 ms fork tax | **T1.6** — capture is primary, clock corroborates |
| Adaptive capture drain | `sleep 1`, producing empty pcaps | T6.4 (after you hit it in T2.6) |
| CSV row arity | fallback row emits 17 fields vs a 15-column header | T6.2 |
| Single CSV row writer | shell hand-writes a second row that can drift | T6.3 |
| Data-shape-agnostic analysis | hardcoded `DELAYS` / `LOSSES` constants | `config.sh` from T2.2 |
| Guarded degenerate statistics | unguarded `t.interval(scale=0)`, `ttest_rel` | T4.3 / T4.6 |
| Report header honesty | hardcodes a filename it does not read | T6.10 |

### Why the certificate algorithm is the one decision that comes *first*

It is the only entry above that cannot be deferred to M6, because every measurement
downstream inherits it. RSA-2048 does not break the experiment — the paired difference
`hybrid − classic` stays valid, since the signing cost appears in both arms and cancels.
What it breaks is **interpretation**:

- `tls_handshake_ms` stops being a clean proxy for key-exchange cost; it becomes
  "key exchange **+** signature".
- The hybrid overhead gets diluted, because a large constant sits between the two arms
  in the ratio that a reader will mentally form ("the handshake is 62 % of the
  connection, and the hybrid changes it by 2.2 %").
- Variance rises. RSA signing cost is the *variable* kind — blinding, cache state, clock
  frequency — inside a measurement whose total is a few milliseconds.

None of this is visible from reading the code. It is visible from one afternoon of
measurement, which is exactly what T1.3b is for.

### What stays the same on purpose

The chosen signature algorithm must be **identical for X25519 and X25519MLKEM768**. That
is the whole point of the paired design: a shared constant cancels in the difference, so
the only thing left in the delta is the key exchange. Vary the certificate per arm and
you have destroyed the comparison you spent M4 building.

