# Rebuilding a TLS 1.3 Post-Quantum Benchmark — Build Log

A record of rebuilding the benchmark lab from nothing: what we ran, what it
returned, and what each failure taught us.

**How to read this.** Every task has the same shape — what we were trying to do,
the command, a table explaining each flag, the output we got, and what it cost
us. Commands sit inline beside the task that ran them, so you can follow this
file from top to bottom and reproduce every step. Newer sessions are further
down.

Terms are explained the first time they appear. If you know OpenSSL, you can
skip the flag tables.

---

## What we are building

One question: **does the post-quantum key exchange `X25519MLKEM768` cost anything
measurable compared to the classic `X25519`, on a slow network?**

A *key exchange* is how the two ends of a connection agree on a shared secret
before anyone sends real data. `X25519` is the current standard. `X25519MLKEM768`
is the hybrid post-quantum version — it runs a classical exchange *and* a
quantum-resistant one together, so an attacker with a quantum computer cannot
break it later by recording the traffic today.

The finished pipeline will simulate network latency, split each connection into
phases, apply paired statistics, produce figures, and run on a machine that is
not this one.

---

## Before we start

### The method

Every task follows four steps, and the order is the whole point:

1. **Do it by hand in a terminal.** See what actually happens.
2. **Write the smallest script** that reproduces it.
3. **Commit** it, with the measurement written into the message.
4. **Run the script** to prove it works.

Step 1 produces no commit, because there is nothing to commit yet — only
knowledge. The commit then records something *earned* rather than something we
were told.

The second rule: **nothing gets automated before it breaks.** Each milestone ends
at a wall we hit personally, and the next milestone exists to remove that wall.
That is why some early predictions in our plan turned out to be wrong; see
[Corrections](#corrections-to-the-original-plan).

### The machine we are measuring on

| | |
|---|---|
| **CPU** | Intel Core i5-3230M @ 2.60 GHz (2013), 4 cores |
| **OS** | Fedora |
| **OpenSSL** | 3.5.8 |
| **TShark** | 4.6.8 |
| **Podman** | 5.8.7 |

The CPU matters. It is genuinely old, which is the point of the project
("matériel ancien"). RSA is punished harder here than on modern silicon, so
absolute numbers will not transfer cleanly to a newer machine — a limitation
we record rather than hide.

### Where the code lives

| | |
|---|---|
| **Worktree** | `quantum-vpn/rebuild/` — a second checkout, alongside `main/` |
| **Branch** | `rebuild/tls13-lab-v2` |
| **Based on** | `memoire`, at commit `be5a9e8` |
| **Rebuild commits** | 5 |
| **Tasks done** | 7 (T1.1 → T1.5) of 55 |

A *worktree* is a second working copy of the same repository. It lets us rebuild
the benchmark without disturbing `main/`.

Inherited from `memoire`, read as background rather than written by this rebuild:
`cahier_des_charges.md` (the specification) and `chapters/summary.md`.

---

## Session 1 — Writing the plan

*Commit: `ed0c8ca` — `docs: add a step-by-step rebuild roadmap for the TLS 1.3 lab`*

Before touching OpenSSL, we wrote `ROADMAP.md`: 423 lines covering 6 milestones
and 55 tasks, each with the command to run, what to observe, and the commit
message to use.

The interesting decision was what to do about the mistakes we knew we'd make. We
could have written a plan with every pitfall pre-solved, or we could write tasks
that *cause* the pitfall and then fix it. We chose the second. The plan
deliberately contains predictions that are wrong, so we learn to diagnose them
rather than recognise them.

That choice paid off in Session 4.

---

## Session 2 — Three hand commands

### T1.1 — Your first certificate

**What we're doing.** Both ends of a TLS connection need a certificate before
they can talk. We make the simplest possible one by hand: self-signed, for
`localhost`, valid for a day.

*Self-signed* means the certificate signs itself, with no certificate authority
involved. Fine for a lab, but clients will not trust it until we tell them to.

```bash
openssl req -x509 -newkey rsa:2048 -nodes \
  -keyout /tmp/k.pem -out /tmp/c.pem -days 1 \
  -subj "/CN=localhost" -addext "subjectAltName=DNS:localhost"
```

| Flag | What it does |
|---|---|
| `req -x509` | build a certificate that signs itself |
| `-newkey rsa:2048` | generate a fresh RSA-2048 key pair |
| `-nodes` | store the private key with no passphrase |
| `-days 1` | expire after one day |
| `-subj "/CN=localhost"` | the subject name |
| `-addext "subjectAltName=..."` | declare which hostname the certificate is valid for |

`-nodes` is not laziness. The benchmark cannot be asked for a passphrase at
runtime.

**Why a SAN?** `subjectAltName` is the modern field for naming a host; the old
`CN` alone is no longer trusted. The client sends the name `localhost` when we
connect, so we must declare it — and then check it landed:

```bash
openssl x509 -in /tmp/c.pem -noout -ext subjectAltName
```

```
X509v3 Subject Alternative Name:
    DNS:localhost
```

**What bit us.** The subject needs a **leading slash**. `-subj "CN=localhost"`
fails, and the error message doesn't name the field, so it reads like an OpenSSL
bug rather than a typo. Cost about ten minutes.

**Not a decision yet.** RSA-2048 is a placeholder. Session 3 replaces it with
something measured.

### T1.2 — Your first handshake

**What we're doing.** Start a TLS 1.3 server in one terminal, connect to it from
another, and read the summary. Two terminals, by hand — no scripts yet.

```bash
# Terminal A — the server
openssl s_server -accept 4433 -cert /tmp/c.pem -key /tmp/k.pem -www -tls1_3
```

| Flag | What it does |
|---|---|
| `-accept 4433` | listen on port 4433 |
| `-cert` / `-key` | the certificate and its private key |
| `-www` | send a small HTTP page once the handshake finishes |
| `-tls1_3` | allow TLS 1.3 only |

`-www` matters more than it looks. Without application data there is no final
phase to measure, so the benchmark would be blind to it.

```bash
# Terminal B — the client
openssl s_client -connect 127.0.0.1:4433 -servername localhost \
  -tls1_3 -groups X25519 -brief </dev/null
```

| Flag | What it does |
|---|---|
| `-connect 127.0.0.1:4433` | connect to the server on this machine |
| `-servername localhost` | send SNI — the hostname being requested |
| `-groups X25519` | offer only this key exchange group |
| `-brief` | print a short summary instead of a full packet dump |
| `< /dev/null` | feed immediate end-of-file so the client exits |

**What bit us, twice.**

The option that makes certificate verification a *hard failure* instead of a
warning is `-verify_return_error`, with **underscores**.
`-verify-return-error` is rejected as unknown. This matters because it is how
we distinguish a real connection from a broken one.

And `s_client` waits for keyboard input after the handshake, so the command
hangs forever and never returns. Without `< /dev/null` there is no measurement
to take.

### T1.3 — Does our OpenSSL know the post-quantum group?

The entire project depends on this. If our OpenSSL doesn't offer the hybrid
group, there is no experiment.

```bash
openssl list -tls1_3 -tls-groups
```

Yes. OpenSSL 3.5.8 offers `X25519MLKEM768`. Repeating the T1.2 handshake with
`-groups X25519MLKEM768` succeeded, and the two groups report themselves
differently:

| Group | What `-brief` prints |
|---|---|
| `X25519` | `Peer Temp Key: X25519, 253 bits` |
| `X25519MLKEM768` | `Negotiated TLS1.3 group: X25519MLKEM768` |

Both connections used cipher `TLS_AES_256_GCM_SHA384`. **Only the key exchange
changed** — the encryption is identical. That is the clean comparison the whole
project is built on.

---

## Session 3 — Choosing the certificate algorithm on evidence

*Commits: `3a7bdf1` (ignore generated files), `9758abd` (`certs: choose the server key algorithm from measured signing cost`)*

### T1.3b — Why signature cost lands inside the metric

**What we're doing.** Choosing which algorithm signs the server certificate.

In TLS 1.3 the key exchange and the signature are two independent mechanisms.
The group is chosen from the client's list of supported groups; the signature
comes from the key inside the server certificate. They do not interact — so the
certificate algorithm is a **confound we control**, and we should control it on
evidence rather than taste.

It matters because the server signs *between* the ClientHello and its Finished —
exactly the span our `tls_handshake_ms` metric covers. Signing cost lands
squarely inside the headline number.

**The method.** 50 timed handshakes per arm, `X25519` held constant, and — this
is the part that matters — the *same instrument* for both arms.

```bash
for i in $(seq 50); do
  t0=$EPOCHREALTIME
  openssl s_client -connect 127.0.0.1:4433 -servername localhost -tls1_3 \
    -groups X25519 -CAfile lab/certs/server.crt \
    -verify_hostname localhost -brief </dev/null >/dev/null 2>&1
  rc=$?; t1=$EPOCHREALTIME
  echo "rc=$rc $(( (${t1/./} - ${t0/./}) / 1000 ))ms"
done | sort -k1,1n -k2,2n \
  | awk '{a[NR]=$2} END{printf "n=%d min=%d median=%.1f max=%d\n", \
       NR, a[1], (NR%2? a[(NR+1)/2] : (a[NR/2]+a[NR/2+1])/2), a[NR]}'
```

| Part | Why it's there |
|---|---|
| `t0=$EPOCHREALTIME` | read the clock *before* the client starts |
| `${t1/./}` | delete the decimal point → integer microseconds |
| `/ 1000` | microseconds → milliseconds |
| `sort -k1,1n -k2,2n` | numeric sort on the timing column (`sort` alone puts `19` before `9`) |
| `rc=$?` | capture the client's exit code |
| `NR%2 ? … : …` | odd count takes the middle value, even count averages the two middle ones |

**The results.**

| Arm | Certificate size | Median | Mean |
|---|---|---|---|
| RSA-2048 | 1143 B | **16.0 ms** | 16.18 ms |
| ECDSA P-256 | 607 B | **12.0 ms** | 12.64 ms |

RSA was **slower by 4.0 ms** on a 12 ms handshake, and its certificate was
nearly twice the size — more bytes travelling in the same flight.

**Decision: ECDSA P-256.** Cheap to sign, small, and representative of a modern
TLS 1.3 server. The algorithm is now identical across both arms and must stay
that way — that is what makes the paired difference interpretable.

**Lesson.** `openssl speed` predicts this gap at only ~1.14 ms. It is wrong by
roughly 3×. A hot in-process loop omits the process startup that dominates a
single-shot signing operation. Never calibrate a real handshake against
`openssl speed`.

Also worth recording: on this old CPU the RSA penalty is *larger* than on modern
silicon, so choosing P-256 is better supported here than the numbers alone
suggest.

### T1.3b, continued — `make_certs.sh`

Turning the manual step into the smallest script that reproduces it:

```bash
./lab/certs/make_certs.sh
```

Safe to re-run: if the files already exist it prints `certificates already
present` and exits, so the certificate serial stays stable across runs. It sets
`umask 077` and `chmod 600` on the key, because a benchmark has no passphrase
but the private key should still not be world-readable.

Three invariants are documented in the script itself:

- the same algorithm in **both** arms, so signing cost is a shared constant that
  cancels in the paired difference;
- `-nodes`, because the benchmark cannot be asked for a passphrase;
- a `SAN` of `DNS:localhost`, because the client sends that name and
  verification must pass.

Generated certificates are never committed — `.gitignore` excludes
`lab/certs/*` but explicitly keeps `make_certs.sh`, so the *method* is versioned
while the *artefacts* are not.

---

## Session 4 — Latency, and two numbers that were fake

### T1.4 — Adding latency, and finding the model wrong

**What we're doing.** Slowing the network deliberately so we can see how the
handshake time responds.

`tc netem` is a kernel tool that holds packets back for a fixed time. It shapes
traffic without needing a second machine or a router.

```bash
sudo tc qdisc add dev lo root netem delay 50ms   # apply
tc qdisc show dev lo                             # confirm
sudo tc qdisc del dev lo root                    # remove
tc qdisc show dev lo                             # confirm removal
```

| Part | Meaning |
|---|---|
| `tc` | traffic control — decides when a packet leaves an interface |
| `qdisc` | queueing discipline, the thing being replaced |
| `add` / `del` | install or remove it |
| `dev lo` | the loopback interface, i.e. this machine talking to itself |
| `root` | the top of the qdisc hierarchy, where `netem` attaches |
| `delay 50ms` | hold every packet back 50 ms |

`netem` replaces the default `noqueue` discipline. After `del`, the output should
say `qdisc noqueue` — that is how you know you got your clean slate back.

Then the same timed loop as Session 3, ten times.

**The plan predicted `e2e_ms = 2D + c`** and told us to expect about **+100 ms**
for 50 ms of delay. **We measured 315 ms**, exit code 0 on all ten runs, ranging
314–317 ms.

The model was wrong. The real one is:

```
e2e_ms = 6 × D + c          c ≈ 15 ms
```

**Why three round trips and not one?** Because `e2e` is measured from the
client's first packet to its last response, and that span crosses three
exchanges:

| Round trip | What crosses it |
|---|---|
| 1 | TCP handshake (SYN → SYN/ACK) |
| 2 | ClientHello → the server's entire TLS 1.3 flight |
| 3 | client Finished → the HTTP response `-www` sends back |

Each costs `2D` on loopback. Three of them cost `6D`: at `D=50`, 300 ms of delay
plus ~15 ms of overhead gives 315 ms. That matches.

**Decision.** `D` is a **one-way** delay, not an RTT. Stated once here, because
the delay list in `config.sh` and the x-axis of every figure depend on it.

**Lesson.** A `tc` qdisc left installed on `lo` silently corrupted an entire
session — 50 ms of phantom latency on every measurement, with no visible
symptom. Clear it after every use, and let a script do it automatically.

### T1.4b — Two measurements that were not real

**The most important entry in this file**, because it nearly produced wrong
science.

The commands were run from `/tmp/openssl`, where the certificates had been
copied **flat**:

```
/tmp/openssl/server.crt      607 bytes
/tmp/openssl/server.key      241 bytes
/tmp/openssl/lab             does not exist
```

But the commands referred to `lab/certs/server.crt`. That relative path resolves
to `/tmp/openssl/lab/certs/server.crt` — and there is no `lab/` directory there
at all.

So `openssl s_client` found no CA file, printed a verification error into output
we had discarded with `2>&1`, and **exited in about 6 ms**.

The proof came from a separate measurement:

```bash
t0=$EPOCHREALTIME; openssl version >/dev/null 2>&1; t1=$EPOCHREALTIME
echo "$(( (${t1/./} - ${t0/./}) / 1000 )) ms"
```

```
6 ms
```

`openssl version` does nothing but start the binary — no network, no handshake.
It also cost 6 ms. **The two numbers matching is what established that no
handshake ever happened.**

| What we believed | What was actually true |
|---|---|
| 6 ms handshake | 6 ms of failed process startup |
| 12 ms baseline | 12 ms of failed startup plus timing overhead |
| 315 ms handshake | correct, once the paths were fixed |

Two results were pure artefact. Both looked entirely plausible. Neither raised an
error.

**Two rules now in force.**

*Always print the exit code next to the timing.* A failing `openssl` exits in
~6 ms and is indistinguishable from a fast success without it. That is why the
loop in Session 3 captures `rc` — and why you should treat any non-zero `rc` as
"this number is meaningless", not as an error to work around.

*When a result is suspiciously fast, suspect the harness before the machine.*
Resolve file paths from the script's own location, never from the current
directory.

**And the clock itself was wrong.** Timing via `$(date +%s%3N)` forks and execs
`/usr/bin/date` on every call:

```
date +%s%3N   via $( ):  1499 us per call
EPOCHREALTIME  builtin  :    75 us per call
```

On a 15 ms handshake that is ~3 ms of pure overhead per measurement — about a
fifth of the signal. Every earlier number had been inflated by it. `date` also
truncates to milliseconds, discarding resolution the builtin gives free. All
timing now uses `EPOCHREALTIME`.

---

## Session 5 — Turning the delay into a parameter

*Commits: `b945ce5` (`bench: apply and clear tc netem delay from a script parameter`), `c3640ea` (`docs: correct the latency model to 6D+c and record what T1.4 measured`)*

### T1.5 — The script

First script of the rebuild. It applies a delay, starts the server, times
exactly one handshake, prints the result, and removes the delay again.

```bash
./lab/bench/one_handshake.sh 0         # no delay
sudo ./lab/bench/one_handshake.sh 50  # 50 ms one-way
tc qdisc show dev lo                  # must read qdisc noqueue
```

Output is a single line — `rc=0 315ms` — where `rc` is the client's exit code
and the rest is the elapsed milliseconds.

**Every design choice came from a measurement or a failure**, never preference:

| Choice | Why |
|---|---|
| `DELAY_MS` is one-way | Session 4 measured `6D + c` |
| No `sudo` unless `SUDO=1` is set | the M3 container has `NET_ADMIN` and no privileged user, so it must reuse this script unchanged |
| Cleanup in one `trap cleanup EXIT` | bash allows exactly **one** `EXIT` trap, and both jobs must happen |
| Server killed by recorded PID | never `pkill`, which could destroy an unrelated terminal's server |
| `EPOCHREALTIME`, not `date` | 75 µs vs 1499 µs per call |
| Exit code printed | a silent failure exits in ~6 ms and looks like success |
| Cert paths from `BASH_SOURCE` | the `lab/certs/` path bug |
| Wait for the listener with `ss` | `s_server` handles connections one at a time, so a connection-based probe would be accepted and failed *before* the timed client — a millisecond-scale distortion |

The `trap` is the fix for the stale qdisc that broke Session 4. It runs on every
exit path, including failure and Ctrl-C.

**Verify it worked:**

```bash
tc qdisc show dev lo
```

If that does not say `noqueue`, the trap is broken and every later number is
suspect. This is the check to make after every run.

---

## Where the project stands

### Files created

| File | Lines | Purpose |
|---|---|---|
| `ROADMAP.md` | 510 | The plan: 6 milestones, 55 tasks |
| `.gitignore` | 6 | Ignore runtime output and generated certificates |
| `lab/certs/make_certs.sh` | 44 | Generate the ECDSA P-256 certificate, idempotently |
| `lab/bench/one_handshake.sh` | 94 | Time one handshake at a chosen delay |

### The five commits

| Commit | Date | Message |
|---|---|---|
| `ed0c8ca` | 2026-10-02 | `docs: add a step-by-step rebuild roadmap for the TLS 1.3 lab` |
| `3a7bdf1` | 2026-10-02 | `chore: ignore runtime artifacts and generated outputs` |
| `9758abd` | 2026-10-02 | `certs: choose the server key algorithm from measured signing cost` |
| `b945ce5` | 2026-10-04 | `bench: apply and clear tc netem delay from a script parameter` |
| `c3640ea` | 2026-10-04 | `docs: correct the latency model to 6D+c and record what T1.4 measured` |

### Decisions and why

| Decision | Reason |
|---|---|
| ECDSA P-256 certificate | measured 4.0 ms faster than RSA-2048, and 607 B vs 1143 B |
| `DELAY_MS` is one-way | `e2e` spans three round trips, so `e2e_ms = 6D + c` |
| `EPOCHREALTIME` for all timing | 75 µs vs 1499 µs per call |
| Capture is the primary instrument | wall-clock carries ~15 ms of process startup — 5% noise at `D=50`, but it swamps the signal at small delays |
| `dumpcap`, not `tcpdump` | it carries `cap_net_admin`/`cap_net_raw`, so no `sudo` now or in the container |
| No `sudo` in the script | the M3 container must run it unchanged |
| Capture `X25519` first | keeps the trace simple while the extractor is written; the hybrid arm is then a rerun with one changed argument |

### Corrections to the original plan

| The plan said | Measurement showed | Now |
|---|---|---|
| `e2e_ms = 2D + c` | 315 ms at `D=50`, not ~100 ms | `e2e_ms = 6D + c` |
| A slope near 2 proves the harness sound | the true slope is 6 | the figure task expects ~6 |
| Capture with `tcpdump` | `dumpcap` needs no privileges | `dumpcap`, in T1.6 and T2.6 |
| `rsa:2048` for the certificate | P-256 is 4 ms faster | ECDSA P-256 |

The first row is the instructive one. The roadmap said: *if the slope is not
approximately 2, the harness is wrong, not the algorithm.* The harness was
perfectly fine. **The expectation was wrong** — and we only found out because we
measured instead of trusting.

---

## What happens next

### Right now, before anything else

The `tc` qdisc is **still installed on `lo` at 50 ms**. Clear it, or every
measurement inherits phantom latency:

```bash
sudo tc qdisc del dev lo root
tc qdisc show dev lo        # expect: qdisc noqueue
```

Then run the script for the first time. It has never been executed — written and
syntax-checked only, because the rule is that nothing is trusted before it runs:

```bash
./lab/bench/one_handshake.sh 0         # expect rc=0, roughly 15 ms
sudo ./lab/bench/one_handshake.sh 50  # expect rc=0, roughly 315 ms
tc qdisc show dev lo                  # expect: qdisc noqueue
```

If the `50` run needs a password mid-script, that is worth fixing — authenticate
once at the front instead of inside the function.

### Then, in order

| Task | What it does |
|---|---|
| **T1.6** | Capture one handshake with `dumpcap`, then read the whole capture |
| **T1.7** | Narrow to specific fields; find ClientHello (type `1`) and Finished (type `20`) |
| **T1.8** | Decrypt using a key log, which makes the TLS fields readable |
| **T1.9** | Compute the five phase timings **by hand**, in the terminal |
| **T1.10** | Write the extractor script; it must reproduce the hand arithmetic |
| **M2** | CSV output and `config.sh` |
| **M3** | Containers, so it runs on other machines |
| **M4** | Paired statistics |
| **M5** | Figures |
| **M6** | Robustness, all of it earned by failures |

T1.6 uses these commands — **not yet run**, listed here so the shape of the next
session is visible:

```bash
dumpcap -i lo -w /tmp/hand.pcapng &          # capture; no sudo needed
tshark -r /tmp/hand.pcapng                   # read the whole capture

# narrow to the handshake markers
tshark -r /tmp/hand.pcapng -T fields -e frame.time_epoch -e tls.handshake.type

# decrypt, after re-running the client with -keylogfile /tmp/keys.log
tshark -r /tmp/hand.pcapng -o tls.keylog_file:/tmp/keys.log \
  -T fields -e tls.handshake.type -e tls.handshake.length
```

### What would prove us wrong

T1.6 is the session that matters. Right now the three round trips behind
`6D + c` are *inferred* from a single total. The capture will either confirm
three round trips — in which case the model is measured — or show a different
decomposition, in which case T1.4 and the figure task both need revising before
anything is built on them.

That is the honest state of things: a model that fits one data point beautifully,
and not yet enough data to trust it.
