# `scripts/extract_metrics.py` — reference

Offline metric extraction. Invoked once per connection by
`scripts/run_benchmark.sh:110` with nine positional arguments, it reads the finished
capture, and prints **exactly one CSV row** on stdout (appended to
`raw_data/benchmark_results.csv`).

The script measures nothing itself: it has no state between runs, opens no sockets, and
touches no network. Everything it reports is a difference between two packet timestamps.

---

## 1. Interface

```
usage: extract_metrics.py pcap keylog group delay loss run timestamp client_rc status
```

| Position | Argument | Origin | Used for |
|---|---|---|---|
| 1 | `pcap` | `run_benchmark.sh:79` | pcapng to analyse |
| 2 | `keylog` | `run_benchmark.sh:80` | TLS secrets for decryption (optional in practice) |
| 3 | `group` | loop variable | copied verbatim into `algorithm` |
| 4 | `delay` | cell | copied into `egress_delay_ms` |
| 5 | `loss` | cell | copied into `egress_loss_pct` |
| 6 | `run` | repetition | copied into `run_id` |
| 7 | `timestamp` | `date +%s%3N` | copied into `timestamp` |
| 8 | `client_rc` | `openssl s_client` | copied into `client_exit` |
| 9 | `status` | derived at `run_benchmark.sh:102` | copied into `status` |

| Exit code | Meaning |
|---|---|
| `2` | Wrong argument count (`:7-10`). Usage line on stderr, nothing on stdout. |
| `0` | Always, once the row has been printed — including when `tshark` is missing, when the pcap cannot be read, or when no packet matched. |

The last row is the important design property: **this script never fails a run, it only
produces emptier rows.** Every path ends in `csv.writer(...).writerow(out)` at `:77-78`.
Diagnostics therefore have to come from the *content* of the row (empty timing columns)
and from `client_*.err`, not from a non-zero exit status.

Seven of the nine arguments are pass-through metadata. The capture itself carries none
of the experimental conditions, which is deliberate: re-extraction from an old capture
needs the caller to re-supply them, and there is no way for the CSV to disagree with the
matrix it claims to belong to.

---

## 2. The `tshark` invocation

```python
fields = [                                                        # :14-18
    "frame.time_epoch", "ip.src", "ip.dst", "tcp.stream",
    "tcp.flags.syn", "tcp.flags.ack", "tcp.len",
    "tls.handshake.type", "http.request", "http.response.code"
]
cmd = ["tshark", "-r", pcap, "-T", "fields",                      # :19-20
       "-E", f"separator={chr(9)}", "-E", "occurrence=a"]
for field in fields:
    cmd += ["-e", field]
if os.path.exists(keylog) and os.path.getsize(keylog) > 0:         # :23
    cmd += ["-o", f"tls.keylog_file:{keylog}"]
```

Three options do the real work:

| Option | Consequence in the parsing code |
|---|---|
| `-T fields` with no `-Y` display filter | **Every frame is a line**, including ACK-only frames and the IPv6 neighbour-discovery chatter the container bridge emits. Predicates filter them out later, which is cheaper and more debuggable than a display filter. |
| `separator=<TAB>` | `line.split("\t")` (`:33`) becomes a pure split; nothing in the data contains a tab. `chr(9)` instead of `"\t"` avoids shell-quoting noise in the source. |
| `occurrence=a` | **All** values of a field in a frame are emitted, comma-separated. This is what makes `"20" in r["tls.handshake.type"].split(",")` work: a TCP segment carrying the whole server flight reports `2,8,11,15,20`. With the default (`occurrence=f`) only the first value would appear and the handshake would never be detected. |

`frame.time_epoch` is the first column and the only one every row has. With
`occurrence=a` a repeated `frame.time_epoch` is impossible, so the field/row alignment
is stable; that is why `time_of` can blindly `float()` it (`:36`).

The key log is attached only if it exists **and** is non-empty (`:23-24`): OpenSSL
writes nothing to a key log for a connection that never reached a key exchange (e.g. a
certificate failure), and passing an empty file to `tshark` is harmless but pointless.
The preference name is `tls.keylog_file` — the modern name; `ssl.keylog_file` was the
pre-3.0 spelling.

### 2.1 Errors are swallowed on purpose

```python
try:
    raw = subprocess.check_output(cmd, text=True, stderr=subprocess.PIPE)
except (subprocess.CalledProcessError, FileNotFoundError):
    raw = ""                                                        # :26-29
```

- `FileNotFoundError` → `tshark` is not installed (image built from an old `Dockerfile`).
- `CalledProcessError` → pcap unreadable or truncated.

Either way `raw` becomes empty, `rows` becomes empty, every timestamp is `None`, and
the row is printed with **five empty timing fields but the passed-through `status` and
`client_exit`**. So a missing `tshark` produces a CSV that looks like a benchmark where
every connection silently produced nothing — check for that before trusting a dataset.
`stderr=subprocess.PIPE` keeps `tshark`'s own errors out of the log; that trade is what
makes the failure invisible, which is why §5 exists.

---

## 3. Row parsing (`:31-39`)

```python
for line in raw.splitlines():
    values = line.split("\t")
    values += [""] * (len(fields) - len(values))
    try:
        t = float(values[0])
    except ValueError:
        continue
    rows.append(dict(zip(fields, values)))
```

- **Padding**: frames that lack a field yield short rows (e.g. a pure ACK has no
  `tcp.len` yet still emits an empty trailing column). Padding to `len(fields)` makes
  `dict(zip(...))` total.
- **The `float()` guard**: a line whose first column is not a float is skipped outright.
  In practice this only guards against `tshark` header/footer noise; every real frame
  starts with a parseable epoch. If the first field ever became optional, this guard
  would silently drop those rows.
- **Non-IP frames are kept.** In `trace_X25519_d20_l1_r1.pcapng` the first four frames
  are IPv6 (`eth.type 0x86dd`, no IPv4 `ip.src`) — bridge neighbour discovery. They
  parse fine, have an empty `ip.src`, and are skipped by every predicate that compares
  against the client or server address. This is why the `tcp.stream` field is requested
  but never used: with exactly one connection per capture, stream discrimination is
  unnecessary.

### 3.1 Who is the client?

```python
client = server = None
for row in rows:
    if truthy(row["tcp.flags.syn"]) and not truthy(row["tcp.flags.ack"]):
        client = row["ip.src"]; server = row["ip.dst"]
        break
if client is None:
    client, server = "172.28.0.3", "172.28.0.2"                  # :44-51
```

The first bare SYN names the client and the server — no configuration needed, so the
script works against any address. Two caveats:

- The **first** SYN wins. `tcpdump` is started one second before the connection, so this
  is the measurement connection. If a capture ever contained two connections (a retry
  that reconnected, a scan), metrics would be taken from the first one.
- The fallback constants are the compose topology. If the client never sends a bare SYN
  (e.g. a capture starting mid-handshake), the fallback happens to be right in this lab
  and silently wrong anywhere else. This is the single most likely thing to break when
  the lab is retargeted — see [`customization.md` §5](customization.md#5-retarget-the-server-or-the-client-addresses).

`truthy` (`:41-42`) accepts `1`, `True`, `true`, `TRUE` because flag fields differ
between `tshark` versions and output formats.

---

## 4. Event detection and metrics

```python
def time_of(predicate):                    # :52-56  first match wins
    for row in rows:
        if predicate(row):
            return float(row["frame.time_epoch"])
    return None
```

`time_of` returns the timestamp of the **first** frame satisfying a predicate. Every
metric is therefore a difference between two first-occurrences.

| Event | Predicate | Line |
|---|---|---|
| `syn` | `ip.src == client` and SYN set and ACK clear | `:64` |
| `synack` | `ip.src == server` and SYN set and ACK set | `:65` |
| `client_hello` | `ip.src == client` and `"1" in tls.handshake.type.split(",")` | `:66` |
| `finished` | `ip.src == server` and `"20" in tls.handshake.type.split(",")` | `:67` |
| `request` | `ip.src == client` and `tcp.len > 0` and `tls.handshake.type == ""` | `:68` |
| `response` | `ip.src == server` and `tcp.len > 0` and `tls.handshake.type == ""` | `:69` |

Handshake message numbers are TLS wire values: `1` = ClientHello, `2` = ServerHello,
`8` = EncryptedExtensions, `11` = Certificate, `15` = CertificateVerify, `20` = Finished,
`4` = NewSessionTicket, `23` = application data record.

| Column | Formula |
|---|---|
| `tcp_handshake_ms` | `synack − syn` |
| `tls_handshake_ms` | `finished − client_hello` |
| `tls_to_app_ms` | `request − finished` |
| `app_response_ms` | `response − request` |
| `e2e_ms` | `response − syn` |

`ms(a, b)` (`:71-72`) returns `""` if either side is missing, otherwise
`(b − a) * 1000` formatted `%.3f` — milliseconds, three decimals, absolute timestamps
cancelled out.

### 4.1 Three predicate subtleties that are load-bearing

**`finished` is really "the server flight arrived".** The four server messages
(EncryptedExtensions, Certificate, CertificateVerify, Finished) are coalesced by TCP
into a single segment, so `occurrence=a` reports `2,8,11,15,20` on one frame and
`finished` is that frame's timestamp. `tls_handshake_ms` is therefore
ClientHello → arrival of the *entire* server flight — the server's own processing time
is inside it, but no client round trip is.

**`request` is only the application request *if the capture decrypts*.** The client
sends its Finished (an encrypted handshake record) before the GET. With the key log,
that frame reports `tls.handshake.type = 20` and is excluded; the first frame with data
and no handshake type is the GET. Without the key log the Finished is opaque, reports an
empty handshake type, and `request` locks onto the *Finished* instead — see §5.

**`response` deliberately skips NewSessionTicket.** `openssl s_server -www` sends its
response body and then two 250-byte NewSessionTicket records. Those carry handshake type
`4`, so the `tls.handshake.type == ""` test skips them and `response` lands on the first
application-data frame. Without that exclusion, `app_response_ms` and `e2e_ms` would be
biased by roughly 0.6 ms — the gap between frames 14 and 16 in the walkthrough below.

---

## 5. The key log is not optional

Same capture, same code, key log omitted:

```bash
python3 scripts/extract_metrics.py raw_data/trace_X25519_d20_l1_r1.pcapng \
        raw_data/key_X25519_d20_l1_r1.log X25519 20 1 1 1792006141515 0 ok
# 1792006141515,1,X25519,20,1,ok,0,0.071,6.263,21.827,1.294,50.119

python3 scripts/extract_metrics.py raw_data/trace_X25519_d20_l1_r1.pcapng \
        /tmp/nokey.log X25519 20 1 1 1792006141515 0 ok
# 1792006141515,1,X25519,20,1,ok,0,0.071,,,0.896,49.554
```

| Column | With key log | Without | Cause |
|---|---|---|---|
| `tcp_handshake_ms` | `0.071` | `0.071` | TCP flags are readable unencrypted |
| `tls_handshake_ms` | `6.263` | *(empty)* | ClientHello is encrypted; `client_hello` and `finished` are both `None` |
| `tls_to_app_ms` | `21.827` | *(empty)* | `finished` is `None` |
| `app_response_ms` | `1.294` | `0.896` | `request` slipped back to the client's encrypted Finished (frame 12); `response` slipped forward to the first NewSessionTicket (frame 14) |
| `e2e_ms` | `50.119` | `49.554` | Same two slips, in opposite directions, partly cancelling |

Two independent failures hide behind one row, and the row does not look wrong — it looks
like a slightly faster connection. When a dataset shows suspiciously fast or empty
handshake timings, check that `key_*.log` files are present and non-empty before
analysing anything else.

---

## 6. Worked walkthrough: `X25519`, 20 ms, 1 % loss, run 1

`raw_data/trace_X25519_d20_l1_r1.pcapng`, decoded with the matching key log. Fields:
`frame.number | time | ip.src | tcp.len | tls.record.length | tls.handshake.type`.

```
1  1792006141.578173   (IPv6, no ip.src — bridge neighbour discovery)
2  1792006141.622202   (IPv6)
3  1792006141.814247   (IPv6)
4  1792006142.454257   (IPv6)
5  1792006142.555803   172.28.0.3  len 0     SYN                       ← syn
6  1792006142.555874   172.28.0.2  len 0     SYN-ACK                   ← synack
7  1792006142.575961   172.28.0.3  len 0     ACK                       (+20.1 ms: s_client startup)
8  1792006142.576538   172.28.0.3  len 236   record 231    ClientHello  ← client_hello
9  1792006142.576595   172.28.0.2  len 0     ACK
10 1792006142.582801   172.28.0.2  len 1431  SH 122, EE 45, Cert 883,
                                            CV 281, Fin 69            ← finished (all five)
11 1792006142.602856   172.28.0.3  len 0     ACK
12 1792006142.604461   172.28.0.3  len 80    record 1 + 69  Finished
13 1792006142.604628   172.28.0.3  len 77    record 72    app data   ← request  (GET /)
14 1792006142.605357   172.28.0.2  len 255   record 250   NewSessionTicket  (skipped)
15 1792006142.605635   172.28.0.2  len 255   record 250   NewSessionTicket  (skipped)
16 1792006142.605922   172.28.0.2  len 4488  record 4483  app data   ← response (-www body)
17 1792006142.605947   172.28.0.2  len 24    (final record)
18-19                   pure ACKs
20 1792006142.626197   172.28.0.3  len 24    record 19    close_notify
21-23                   FIN/ACK exchange (Connection: close)
```

Arithmetic, exactly as `ms()` computes it:

| Column | Computation | Result |
|---|---|---|
| `tcp_handshake_ms` | `142.555874 − 142.555803` | **0.071** |
| `tls_handshake_ms` | `142.582801 − 142.576538` | **6.263** |
| `tls_to_app_ms` | `142.604628 − 142.582801` | **21.827** |
| `app_response_ms` | `142.605922 − 142.604628` | **1.294** |
| `e2e_ms` | `142.605922 − 142.555803` | **50.119** |

Matching CSV row in `raw_data/benchmark_results.csv`:

```
1792006141515,1,X25519,20,1,ok,0,0.071,6.263,21.827,1.294,50.119
```

Read this trace for what it says about the setup:

- **`tcp_handshake_ms` = 0.071 ms at a 20 ms delay.** The SYN's capture timestamp is
  stamped *after* netem has released it, and the SYN-ACK comes back on the unimpaired
  return path 71 µs later — the delay is already "paid" on both ends of the interval.
  This column measures local loopback at any setting, never the emulated link.
- **20.7 ms between the SYN (frame 5) and the ClientHello (frame 8).** That is the
  configured 20 ms egress delay on the ACK and the ClientHello, plus ~0.7 ms of process
  startup. It is *not* one RTT. Do not read it as handshake cost.
- **`tls_to_app_ms` ≈ 21.8 ms ≈ one 20 ms egress delay** plus ~1.8 ms of client
  processing. The server flight is an inbound packet (stamped at local arrival); the
  client's Finished and its GET are outbound (stamped post-delay). This is the column
  that carries the configured delay — see the scaling table in §8.
- **`tls_handshake_ms` ≈ 5-6 ms is server-side work**, unpadded by delay: the
  ClientHello is stamped post-delay on the way out and the server flight is stamped on
  the way back, so only the server's own crypto and transmission time remains. It is
  the column where a larger hybrid key share shows up as more server processing and a
  bigger segment.

A comparable `DELAY=0 LOSS=0` run (no qdisc at all) gives `tcp_handshake_ms` 0.036,
`tls_handshake_ms` 6.451, `tls_to_app_ms` 1.893, `app_response_ms` 0.661,
`e2e_ms` 9.675 — the columns that scale with `DELAY` are `tls_to_app_ms` and `e2e_ms`,
and the two "handshake" columns stay flat. The full scaling table is in §8.

---

## 7. Worked walkthrough: `X25519MLKEM768`, same cell

`raw_data/trace_X25519MLKEM768_d20_l1_r1.pcapng` (19 frames, no IPv6 chatter this run).

```
1  1792006147.255335   172.28.0.3  len 0     SYN                       ← syn
2  1792006147.255400   172.28.0.2  len 0     SYN-ACK                   ← synack
3  1792006147.275470   172.28.0.3  len 0     ACK
4  1792006147.276327   172.28.0.3  len 1412  record 1407   ClientHello  ← client_hello
5  1792006147.276410   172.28.0.2  len 0     ACK
6  1792006147.281851   172.28.0.2  len 2497  SH 1210, EE 23, Cert 883,
                                            CV 281, Fin 69             ← finished
7  1792006147.301941   172.28.0.3  len 0     ACK
8  1792006147.303781   172.28.0.3  len 80    record 1 + 69  Finished
9  1792006147.303956   172.28.0.3  len 77    record 72    app data   ← request
10 1792006147.304644   172.28.0.2  len 255   record 250   NewSessionTicket  (skipped)
11 1792006147.304927   172.28.0.2  len 255   record 250   NewSessionTicket  (skipped)
12 1792006147.305243   172.28.0.2  len 4504  record 4499  app data   ← response
13-19                   close_notify + FIN/ACK
```

```
0.065  = .255400 − .255335     5.524 = .281851 − .276327
22.105 = .303956 − .281851     1.287 = .305243 − .303956
49.908 = .305243 − .255335
```

Matching CSV row:

```
1792006146214,1,X25519MLKEM768,20,1,ok,0,0.065,5.524,22.105,1.287,49.908
```

Side by side with `X25519` in the same cell, the mechanism of the overhead is visible
in the sizes rather than in the millisecond columns:

| | `X25519` | `X25519MLKEM768` | Δ |
|---|---|---|---|
| ClientHello TLS bytes | 231 | 1407 | +1176 (ML-KEM-768 encapsulation key + share) |
| ClientHello TCP payload | 236 | 1412 | +1176 |
| Server flight TLS bytes | 1401 | 2467 | +1066 (ML-KEM-768 ciphertext) |
| Server flight TCP payload | 1431 | 2497 | +1066 |
| Captured segments per flight | 1 | 1 (**2497 bytes — larger than the 1448-byte MSS**) | — |

The last row is worth pausing on: frame 6 is one captured frame of 2497 TCP payload
bytes (`ip.len` 2549, `frame.cap_len` 2563) — segmentation offload is active on the
veth, so the capture shows **pre-segmentation** skbs. Two implications for the analysis:

- Captured frame counts are not wire packet counts. `X25519`'s server flight genuinely
  fits one MSS; the hybrid flight would be 2 wire segments but appears as 1 captured
  frame.
- The hybrid ClientHello (1407 TLS bytes, 1412 on the wire) sits **41 bytes below the
  1448-byte MSS**. It fits, but only just — any MTU reduction or extra extension would
  push it into two segments, changing both the loss exposure and the segment counts at
  the same time. This is the single most fragile quantity in the whole harness.
- Because netem sits on the egress path and receives the coalesced skb, `loss N%` acts
  on that 2497-byte unit rather than on each of the two segments a real link would
  carry. Verify in your own environment if you plan to make claims about per-segment
  loss behaviour.

---

## 8. Measurement caveats (read this before analysing)

### 8.1 The timestamp model

The capture runs on the impaired interface, and its timestamps reflect netem's
intervention:

- an **outbound** (client → server) packet is stamped once netem has released it, so its
  timestamp is essentially the **server's arrival time** — the delay is included;
- an **inbound** (server → client) packet is stamped at **local arrival**, with no
  return-path delay.

Evidence at `DELAY=100`, `X25519` (one run, `DELAY=100 LOSS=0`):

```
2  …735.967622  client  SYN                      ← syn
3  …735.967724  server  SYN-ACK                  ← synack   (+0.102 ms)
4  …736.067803  client  pure ACK                 ← +100.181 ms: the egress delay
5  …736.068420  client  ClientHello              ← +100.7 ms from the SYN-ACK
6  …736.068451  server  ACK                      ← +31 µs: the server saw the ClientHello
                                                    as soon as it was stamped
7  …736.073944  server  server flight (2,8,11,15,20)
9  …736.175856  client  Finished                 ← +101.9 ms
10 …736.176093  client  application request      ← +102.1 ms
13 …736.177040  server  application response     ← +103.4 ms
```

That frame 5/frame 6 pair is the decisive one: a 31 µs gap is only possible if the
outbound packet's timestamp is its post-delay release time.

The consequence is a clean division of labour between the columns. Measured on the
reference machine (podman 5.8, i5-3230M, OpenSSL 3.5.8), `X25519`, run 1 of each cell:

| Column | `DELAY=0` | `DELAY=20`¹ | `DELAY=100` | Scales with `DELAY`? |
|---|---|---|---|---|
| `tcp_handshake_ms` | 0.036 | 0.071 | 0.102 | no — both ends of the interval sit on the same post-delay boundary |
| `tls_handshake_ms` | 6.451 | 6.263 | 5.524 | no — the request leaves already stamped, the reply returns at once |
| `tls_to_app_ms` | 1.893 | 21.827 | 102.149 | **yes, exactly one egress delay** |
| `app_response_ms` | 0.661 | 1.294 | 0.947 | no — server-side processing |
| `e2e_ms` | 9.675 | 50.119 | 209.418 | **yes, ≈ 2 × delay** |

¹ the `DELAY=20` capture is the `raw_data/` reference run at 1 % loss; the other two are
0 % loss.

### 8.2 Caveats

1. **`tcp_handshake_ms` is not a network metric.** It measures the loopback between two
   packets stamped on the same post-delay boundary and stays at 0.04-0.10 ms from 0 to
   100 ms of delay. Treat it as a connectivity check only.
2. **Timings are client-side and pre-segmentation.** They come from a capture on the
   impaired host, so they include the client's own processing and the local scheduling
   jitter of a shared machine, and they never include the server's own view.
3. **`tls_to_app_ms` and `e2e_ms` carry the configured delay**, and they carry it *one
   way*. On a symmetric link this exchange would cost about 3 RTTs from SYN to response
   (6 × the one-way delay: SYN, SYN-ACK, ClientHello, server flight, Finished + request,
   response). Here only the three client-to-server legs are delayed, so `e2e_ms` ≈
   2 × `DELAY` + ~10 ms of processing — measured 9.7 ms at 0, 50.1 ms at 20, 209.4 ms at
   100. Any comparison with a real WAN must account for that factor.
4. **`tls_handshake_ms` is flat in `DELAY` but not noise-free**: it is the server's
   crypto and transmission time, ~2-6 ms on this hardware. It is the column where the
   hybrid algorithm's extra bytes and key-share computation show up, not the column that
   reflects the network.
5. **The sub-millisecond numbers (`app_response_ms`, `tcp_handshake_ms`) are close to
   scheduler noise.** At `DELAY=0` a full handshake runs 2-7 ms, so single-run
   differences below ~1 ms mean nothing and 30 repetitions are the minimum for any
   statement about the last millisecond.
6. **A missing key log degrades metrics silently** (§5).
7. **A missing or empty capture yields `status=ok` with empty timings** — the status
   column reports the *client*, not the *capture*. Filter on the timing columns when
   building a dataset.
8. **First-occurrence semantics.** Every metric is anchored on the first matching
   frame. A capture containing two connections, or a retransmission that precedes the
   "real" packet, shifts the boundaries. The harness guarantees one connection per
   capture; a custom client might not.

---

## 9. Re-extracting metrics from existing captures

Because the script is pure and takes the experimental parameters as arguments, an
entire CSV can be rebuilt from `raw_data/` without touching the network.

Single run:

```bash
cd lab
python3 scripts/extract_metrics.py \
  raw_data/trace_X25519MLKEM768_d20_l1_r1.pcapng \
  raw_data/key_X25519MLKEM768_d20_l1_r1.log \
  X25519MLKEM768 20 1 1 1792006146214 0 ok
```

Rebuild a CSV from the file names themselves — the naming scheme encodes group, delay,
loss and run id, and only `timestamp`, `client_rc` and `status` have to be recovered
from elsewhere (they are not in the artifact names):

```bash
cd lab
head -1 raw_data/benchmark_results.csv > /tmp/rebuilt.csv
for pcap in raw_data/trace_*.pcapng; do
  base=${pcap##*/trace_}; base=${base%.pcapng}    # GROUP_dDELAY_lLOSS_rRUN
  group=${base%%_d*}
  rest=${base#*_d}
  cell=${rest%_r*}
  runid=${rest##*_r}
  delay=${cell%%_*}; loss=${cell##*_l}
  python3 scripts/extract_metrics.py "$pcap" "raw_data/key_${group}_d${delay}_l${loss}_r${runid}.log" \
    "$group" "$delay" "$loss" "$runid" "$(date +%s%3N)" "" "" >> /tmp/rebuilt.csv
done
column -s, -t /tmp/rebuilt.csv | head
```

Do not parse the name with `IFS='_' read -r group cell run <<< "$b"`: the name has
**four** underscore-separated tokens, so the extra token silently lands in the last
variable and `run_id` becomes `l1_r1` with an empty delay and loss. The positional
expansions above are used instead.

Verified: running this over the reference `raw_data/` reproduces the timing columns of
the existing CSV exactly (`0.071,6.263,21.827,1.294,50.119` and friends).

Two caveats for this workflow: the recovered `timestamp`, `client_rc` and `status` are
placeholders unless you take them from the original CSV row for the same run id, and
`raw_data/` is never cleared, so a rebuild mixes captures from runs with different
parameters — check `run_meta.txt`, or filter by file name, before treating the result as
one dataset.

---

## 10. Extending this script

The script has no configuration; changing its behaviour means editing it. The full
recipe — including the three places the CSV schema must stay in sync, an example metric
(`client_hello_bytes`, directly relevant to the hybrid key exchange), and the
verification commands — is in [`customization.md` §7](customization.md#7-change-the-csv-schema).