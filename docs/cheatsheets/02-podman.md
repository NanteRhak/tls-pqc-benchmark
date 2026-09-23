# Podman Cheatsheet

Everything this project does with Podman — rootless-only, `podman-compose`
mandated, no Docker. Citations refer to `lab/run.sh`, `lab/run_analysis.sh`,
`lab/podman-compose.yml`, and the Dockerfiles.

## 1. Quick reference

| Action | Command |
|--------|---------|
| Build benchmark image | `podman build -t localhost/lab-tls-bench:latest .` |
| Build analysis image | `podman build -f Dockerfile.analysis -t localhost/lab-analysis:latest .` |
| Start stack | `podman-compose up -d` |
| Tear down stack | `podman-compose down` |
| Remove containers (best effort) | `podman rm -f tls_server tls_client 2>/dev/null \|\| true` |
| Remove networks (best effort) | `podman network rm -f bench_net lab_bench_net 2>/dev/null \|\| true` |
| Image exists? | `podman image exists localhost/lab-analysis:latest` |
| Reject docker-backed provider | `podman compose version` (must **fail** here — see §7) |
| Probe a container port | `podman exec tls_client sh -c "nc -z 172.28.0.2 4433"` |
| Run the harness inside client | `podman exec tls_client /scripts/run_benchmark.sh` |
| Client idle entrypoint | `tail -f /dev/null` (never exits; keeps container alive) |
| Install tool (Fedora) | `sudo dnf install -y podman-compose` |

Exact call sites: `lab/run.sh:9-16,23-24,31,38,41,51,34`, `lab/run_analysis.sh:15,19,22,32-36`,
`lab/podman-compose.yml:37`.

> Entry points that are NOT used by this project's code (general Podman
> knowledge only): `podman cp`, `podman network create`, `podman logs`,
> `podman ps`. Everything production goes through `run.sh` /
> `run_analysis.sh`.

## 2. Builds

```bash
# Image reused by both compose services — built once, then compose uses it.
podman build -t localhost/lab-tls-bench:latest .              # lab/run.sh:31

# Separate analysis image from the Python Dockerfile.
podman build -f Dockerfile.analysis -t "$IMG" .               # IMG=localhost/lab-analysis:latest
```
`lab/run_analysis.sh:14-16`. It also has a tolerance pattern — build only if missing:

```bash
podman image exists "$IMG" 2>/dev/null || exec podman build -f Dockerfile.analysis -t "$IMG" .
```
`lab/run_analysis.sh:19`.

## 3. Running containers

Read-only analysis check (no data mount, just the code):

```bash
podman run --rm -v "$CODE_DIR:/analysis:ro,z" "$IMG" /analysis/analyse.py --check
```
Full analysis with three volume mounts (`lab/run_analysis.sh:32-36`):

```bash
podman run --rm \
  -v "$DATA_DIR:/data:ro,z" \
  -v "$CODE_DIR:/analysis:ro,z" \
  -v "$OUT_DIR:/out:z" \
  "$IMG" /analysis/analyse.py --data /data/benchmark_results.csv --out /out "${extra[@]}"
```

Podman rootless exec of the in-container harness:

```bash
podman exec tls_client /scripts/run_benchmark.sh              # lab/run.sh:51
```

## 4. Volume flags (SELinux is everywhere on Fedora)

| Flag | Meaning |
|------|---------|
| `:ro,z` | read-only + relabel (shared certs, scripts, data) |
| `:z`   | writable + relabel (output dir) |

Used in `lab/podman-compose.yml:7-8,31-33` and `lab/run_analysis.sh:22,34-35`.

## 5. `podman-compose.yml` reference

Two services, both `image: localhost/lab-tls-bench:latest`:

```yaml
services:
  tls_server:
    container_name: tls_server
    volumes: [./certs:/certs:ro,z, ./scripts:/scripts:ro,z]
    networks: { bench_net: { ipv4_address: 172.28.0.2 } }
    command: openssl s_server -cert /certs/server.crt -key /certs/server.key \
             -accept 4433 -www -quiet -tls1_3        # the TLS 1.3 server

  tls_client:
    container_name: tls_client
    depends_on: [tls_server]
    cap_add: [NET_ADMIN, NET_RAW]                     # tc + tshark/dumpcap
    volumes: [./certs:/certs:ro,z, ./raw_data:/raw_data:z, ./scripts:/scripts:ro,z]
    networks: { bench_net: { ipv4_address: 172.28.0.3 } }
    entrypoint: ["tail", "-f", "/dev/null"]           # idle; harness is exec'd in

networks:
  bench_net: { driver: bridge, ipam: { config: [ { subnet: 172.28.0.0/16 } ] } }
```
`lab/podman-compose.yml`.

Key design points:
- Static IPs (172.28.0.2 server / .3 client) so the harness can target
  `-connect 172.28.0.2:4433`.
- `cap_add NET_ADMIN` is what lets the **client** modify its own network
  (tc/netem); `NET_RAW` is required by tshark/dumpcap to capture.
- Static `container_name` lets `podman exec tls_*` work without ID lookups.

## 6. Capabilities

| Capability | Needed by | Signature tool |
|-----------|-----------|----------------|
| `NET_ADMIN` | tc qdisc manipulation | `tc qdisc add dev eth0 root netem ...` |
| `NET_RAW` | packet capture | `tshark -i eth0 -w ...` / `tcpdump` |

Granted via `cap_add` in `lab/podman-compose.yml:27-29`.

## 7. Rootless specifics

- No Docker at all: `podman-compose` is required and `podman compose`
  (docker-compose provider) is **explicitly rejected** (`lab/run.sh:11-16`).
- Rootless networking is handled by **pasta** (podman ≥ 5.x default).
- The analysis Dockerfile runs as root by design so volume mounts to host
  directories stay writable under rootless Podman (`lab/Dockerfile.analysis`
  comment). No `USER` directive.

## 8. Images: what they contain

`lab/Dockerfile` → `localhost/lab-tls-bench:latest` (`alpine:edge`):

```
apk add bash coreutils iproute2 openssl python3 tcpdump procps time
      ca-certificates netcat-openbsd        # retry loop: 5 attempts, 3s sleep
apk add tshark                              # separate layer, same retry pattern
```
`lab/Dockerfile:4-32`. The `bash` package exists because the harness is a
`#!/usr/bin/env bash` script executed inside the container (`run.sh:51`);
`iproute2` provides `tc`, `tcpdump`/`tshark` packet capture, `procps` + GNU
`time` the resource metrics, `netcat-openbsd` the `nc` probe, and `openssl`
3.5.x the TLS endpoints.

`lab/Dockerfile.analysis` → `localhost/lab-analysis:latest` (`python:3.12-slim`):

```
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 MPLBACKEND=Agg
pip install --upgrade pip && pip install -r requirements-analysis.txt
ENTRYPOINT ["python"] ; CMD ["--check"]
```
`lab/Dockerfile.analysis`. `MPLBACKEND=Agg` is also forced in code
(`plots.py:8` via `matplotlib.use("Agg")`) so the headless image can render.
The analysis image is built once with `podman build -f Dockerfile.analysis -t
localhost/lab-analysis:latest .` (or auto-built on first `run_analysis.sh`).

The iproute2/tcpdump/openssl packages come from Alpine; the benchmark requires
OpenSSL **3.5.x** for native `X25519MLKEM768` (enforced at `run_benchmark.sh:16`).