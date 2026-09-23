# Python Cheatsheet — The Analysis Codebase

Structural reference for the Python analysis pipeline: module map, CLI,
IO schema, and the idioms that recur across the scripts. Source files live in
`lab/scripts/` and `lab/scripts/analysis/`.

## 1. Module map

| Module | Role | Entry point |
|--------|------|-------------|
| `lab/scripts/extract_metrics.py` | pcapng → CSV row (tshark subprocess) | CLI, 13 args |
| `lab/scripts/analysis/analyse.py` | Pipeline orchestrator | `main()` |
| `lab/scripts/analysis/common.py` | CSV IO, validation, descriptives, Cohen's d | helpers |
| `lab/scripts/analysis/stats.py` | Hypothesis tests, OLS, phases | `run(df, out)` |
| `lab/scripts/analysis/plots.py` | Figures fig1–fig10 | `run(df, tests, out)` |

Dependency direction: `analyse.py` → `common.py` + `stats.py` + `plots.py`;
`stats.py` and `plots.py` each import helpers from `common.py`.
Graphify god-nodes confirm `analyse.py` is the hub (highest in-/out-degree).

## 2. CLI surface

### analyse.py (`lab/scripts/analysis/analyse.py:131+`)

```
usage: analyse.py [--data CSV] [--out DIR] [--subset 0|1] [--check]
                  [--only-stats] [--only-plots]
```

| Flag | Meaning | Default |
|------|---------|---------|
| `--data` | input `benchmark_results.csv` | `/data/benchmark_results.csv` |
| `--out` | output directory | `/out` |
| `--subset 0/1` | process only the delay=0, loss=0 cell (fast dev) | 0 |
| `--check` | print env + library versions, exit 0 | off |
| `--only-stats` | run statistics, skip figures + environ | off |
| `--only-plots` | run figures only | off |

Path defaults are **container paths**; the host wrapper
(`lab/run_analysis.sh:14-17`) maps `/data:/data`, `/out:/out`, `/analysis`.
Pass-through: everything after `--` is forwarded verbatim
(`lab/run_analysis.sh:22,32-36`).

### extract_metrics.py (13 positional args)

```
extract_metrics.py <pcap> <out_csv> <algo> <delay_ms> <loss_pct> <run_id> <timestamp>
                   <exit_code> <maxrss_kb> <cpu_user_ms> <cpu_sys_ms> <client_ip> <server_ip>
```
Called from `run_benchmark.sh:96-100` with the driver values; it computes the
derived timings itself from the tshark field dump.

## 3. Data contract (benchmark_results.csv)

| Column | Type | Origin |
|--------|------|--------|
| `timestamp`  | epoch ms (run start) | `date +%s%3N` |
| `run_id` | int | harness counter |
| `algorithm` | str | `X25519` / `X25519MLKEM768` |
| `egress_delay_ms` | int | tc delay |
| `egress_loss_pct` | float | tc loss |
| `status` | str `ok`/`error` | client exit code + checks |
| `client_exit` | int | exit code of `timeout openssl` |
| `tcp_handshake_ms` | float | pcap-derived |
| `tls_handshake_ms` | float | pcap-derived |
| `tls_to_app_ms` | float | pcap-derived |
| `app_response_ms` | float | pcap-derived |
| `e2e_ms` | float | SYN → response |
| `client_maxrss_kb` | int | GNU time `%M` |
| `client_cpu_user_ms` | float | GNU time `%U` × 1000 |
| `client_cpu_sys_ms` | float | GNU time `%S` × 1000 |

## 4. Loading (`common.py`)

```python
dtype_map = { "algorithm": str, "egress_delay_ms": int, ... }
df = pd.read_csv(path, dtype=dtype_map, ...)
df["egress_loss_pct"] = df["egress_loss_pct"].astype(float)
df = df.replace({float("nan"): None})          # NaN → None before any logging
```
`common.py:load_csv` (dtype map + `errors="coerce"` on the numeric columns).

Validity is the gate for all downstream stats/plots:

```python
def valid(d):
    return d[d.status == "ok"]                      # row must have completed
        .dropna(subset=["e2e_ms"])                  # ... and a measurable e2e
```
`common.py:valid()`.

## 5. Recursive `collect` and safety eyes (analyse.py:8-13)

```python
def collect(d, c, tag, eye=0):
    out = []                                        # accumulator
    cmis = {}                                       # missing-value bookkeeping
    if eye: apply_to_all(d)                         # first pass pre-filter
    return out
```
Recursive accumulating pattern (traverses the data frame cell-by-cell to build
per-tag lists); the `eye` parameter gates a pre-pass that is off by default
(dev/debug). This is the project's own dialect — not a pandas idiom.

## 6. Report assembly (`analyse.py`)

```python
# write_report(out, txt): builds analyse.md from all CSV outputs + figures
md  = f"# Analyse {ts}\n\n## Environnement\n```\n{environ}\n```\n\n"
md += f"`{len(df)}` lignes (`{len(df[df.status=='ok'])}` ok)"
```
`analyse.py:write_report` — deterministic order of sections (synthèse →
conditions → tests → régressions → phases → figures), plain Markdown written to
`<out>/analyse.md`.

```python
# version probe for --check
def check(): ...
    import numpy, scipy, pandas, statsmodels, matplotlib
    print(version_of(each))
```
`analyse.py:check`.

## 7. IO conventions

| Convention | Where |
|-----------|-------|
| CSV read/write via `pd.read_csv` / `df.to_csv(index=False)` | common.py |
| `os.makedirs(out, exist_ok=True)` before writing | analyse.py main |
| Every figure saved `dpi=300, bbox_inches="tight"` | plots.py `_save` |
| Transient files only ever in `raw_data/` and `analysis_out/` (both gitignored) | .gitignore |
| `matplotlib.use("Agg")` + `MPLBACKEND=Agg` | plots.py:8, Dockerfile.analysis |

## 8. Idioms to mimic (and to avoid)

Prefer:
```python
pd.to_numeric(..., errors="coerce")        # tolerant column casts
df.groupby(["algorithm", "egress_delay_ms", "egress_loss_pct"])
d[d.status == "ok"]                        # boolean-mask row filter
df.to_csv(..., index=False)                # never keep RangeIndex noise
```

Avoid:
```python
df.iterrows() / df.apply(axis=1)           # O(n) Python loops — the pipeline is vectorised
pd.merge(how="outer") unless needed
```
The pipeline is deliberately vectorised (groupby → agg → testing outside
pandas); no `itertuples` hotspots exist in the committed code.

## 9. Subprocess usage

```python
subprocess.run(                                   # version/tshark calls
    ["tshark", "-r", pcap, "-T", "fields", ...],
    capture_output=True, text=True, check=False,
)
subprocess.run([sys.executable, "-m", "pip", "freeze"], capture_output=True, text=True)
```
`extract_metrics.py:15-25`, `analyse.py:29`. Always `capture_output=`, and
`check=False` so a degraded capture still yields a row.