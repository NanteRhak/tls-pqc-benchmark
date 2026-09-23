# Bash Cheatsheet

The shell commands and idioms actually used by this project's scripts. All
citations point to the live `lab/` scripts.

## 1. Boilerplate and strict mode

```bash
#!/usr/bin/env bash
set -Eeuo pipefail          # exit on error, unset var, and failed pipeline
```
Used in `lab/run.sh:1`, `lab/run_analysis.sh:1`, `lab/certs/setup_certs.sh:1`,
`lab/scripts/run_benchmark.sh:1`.

Get the script's own directory (safe under symlinks) and cd into it:

```bash
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"
```
`lab/run.sh:3-4`, `lab/run_analysis.sh:3-4`. With `..` for a subdirectory:
`lab/certs/setup_certs.sh:3-4`.

## 2. Command existence guards

```bash
command -v podman >/dev/null || { echo "podman est requis" >&2; exit 1; }
```
`lab/run.sh:8`. Batch check in the harness (`run_benchmark.sh:9-15`):

```bash
command -v tc >/dev/null
command -v tshark >/dev/null
command -v openssl >/dev/null
command -v /usr/bin/time >/dev/null      # GNU time by hard path, NOT the shell builtin
```

## 3. Cleanup traps (the crucial pattern)

Guarantee cleanup on exit, Ctrl-C, or TERM:

```bash
clear_qdisc() { tc qdisc del dev eth0 root 2>/dev/null || true; }
trap clear_qdisc EXIT
```
`lab/scripts/run_benchmark.sh:28-29`.

```bash
cleanup() { "${COMPOSE[@]}" down >/dev/null 2>&1 || true; }
trap cleanup EXIT INT TERM
```
`lab/run.sh:33-34`.

## 4. Provider selection (explicitly rejecting a fallback)

`podman compose` is backed by docker-compose, which this project refuses —
only `podman-compose` is accepted (`lab/run.sh:9-16`):

```bash
if command -v podman-compose >/dev/null; then
  COMPOSE=(podman-compose)
elif podman compose version >/dev/null 2>&1; then
  echo "installez podman-compose" >&2
  exit 1
else
  echo "podman-compose est requis: sudo dnf install -y podman-compose" >&2
  exit 1
fi
```

## 5. Silent cleanup of previous run resources

`rm -f` / `network rm` with `|| true` so a missing resource never fails the script:

```bash
podman rm -f tls_server tls_client 2>/dev/null || true
podman network rm -f bench_net lab_bench_net 2>/dev/null || true
```
`lab/run.sh:23-24`.

## 6. Liveness probe loop

Poll `nc -z` up to 30 times, 1s apart, fail loudly at the end (`lab/run.sh:38-50`):

```bash
for attempt in $(seq 1 30); do
  if podman exec tls_client sh -c 'nc -z 172.28.0.2 4433' >/dev/null 2>&1; then
    break
  fi
  sleep 1
  if [[ "$attempt" == 30 ]]; then
    echo "Le serveur TLS n’est pas devenu disponible" >&2
    exit 1
  fi
done
```

## 7. Repeat-run loop with progress display

`run_benchmark.sh:44-47`:

```bash
for run in $(seq 1 "$RUNS_PER_CASE"); do
  CURRENT_CASE=$((CURRENT_CASE + 1))
  printf '\r  [%d/%d] %s  delay=%dms  loss=%d%%  run=%d/%d' \
    "$CURRENT_CASE" "$TOTAL_CASES" "$group" "$delay" "$loss" "$run" "$RUNS_PER_CASE" >&2
```

Command substitution for a subprocess exit code without failing the script
(`set +e` … `set -e`, then `rc=$?`):

```bash
set +e
timeout --foreground 15s openssl s_client ... >/dev/null 2>>"$err"
rc=$?
set -e
```
`lab/scripts/run_benchmark.sh:69-75`.

## 8. Reading a delimited file into variables

Parse GNU time output `MaxRSS|userCPU|sysCPU` (`run_benchmark.sh:38-42`):

```bash
IFS='|' read -r MEM_RSS MEM_CPU_U MEM_CPU_S <<< "$raw"
```

## 9. awk one-liners (inline math / ms conversion)

```bash
openssl version | awk '{print $2}'                                   # -> 3.5.x
awk "BEGIN{printf \"%.1f\", $MEM_CPU_U * 1000}"                      # s -> ms
```
`lab/scripts/run_benchmark.sh:16,48-49`.

## 10. grep/tr/seq/date/timeout/stat — the everyday tools

```bash
openssl list -tls1_3 -tls-groups 2>/dev/null | tr ':' '\n' | grep -Fix "$group"
# -F literal, -i case-insensitive, -x whole line     (run_benchmark.sh:20)

ts="$(date +%s%3N)"                                    # epoch with milliseconds
sleep 1                                                # drain libpcap buffer
kill -TERM "$tshark_pid" 2>/dev/null || true
wait "$tshark_pid" 2>/dev/null || true                 # run_benchmark.sh:62,93-94
[[ -s "$pcap" ]]                                       # non-empty file test
mkdir -p "$CERTS" ; umask 077                          # private dirs (setup_certs.sh:7-8)
chmod 600 "$CERTS"/*.key
```

## 11. Security hygiene in cert generation

```bash
umask 077
# keys chmod 600, temp files (csr/ext/srl) removed, regenerated only when any file missing
```
`lab/certs/setup_certs.sh`.

## 12. Function-style guards

```bash
local delay="$1" loss="$2" group="$3"                  # declare locals in functions
apply_qdisc() { clear_qdisc; ... }                     # reuse before mutation
read_mem_file() { local f="$1"; ...; [[ -s "$f" ]] || return 0; }
```
`run_benchmark.sh:31-42`.

---

**Anti-patterns avoided** (per project convention): no `jq`, no `curl`/`wget`,
no `docker`, no `openssl genpkey`, no `tc class/filter`. Everything is Podman +
coreutils + iproute2 + tshark + GNU time.