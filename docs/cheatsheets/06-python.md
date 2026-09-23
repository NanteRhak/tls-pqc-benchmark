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

### extract_metrics.py (12 positional args)

```
extract_metrics.py pcap keylog group delay loss run timestamp client_rc status maxrss cpu_user_s cpu_sys_s
```
`lab/scripts/extract_metrics.py:12-13` (13 `argv` entries counting the program
name — the usage string is at line 8). Invoked from the harness
(`run_benchmark.sh:98-99`):

```bash
python3 /scripts/extract_metrics.py "$pcap" "$keylog" "$group" "$delay" "$loss" \
  "$run" "$ts" "$rc" "$status" "$MEM_RSS" "$MEM_CPU_U" "$MEM_CPU_S" >> "$OUT"
```

- `pcap` / `keylog` — capture + TLS 1.3 secrets (decryption only when non-empty).
- `group` `delay` `loss` `run` `timestamp` — passed straight into the CSV row.
- `client_rc` `status` — exit code + `ok`/`fail` marker from the harness.
- `maxrss` `cpu_user_s` `cpu_sys_s` — GNU time values (CPU in *seconds*, converted
  to ms inside).
- On an empty capture (`! -s "$pcap"`) the harness itself appends a row with
  empty phase timings (`run_benchmark.sh:101-103`).

## 3. Data contract (benchmark_results.csv)

| Column | Type | Origin |
|--------|------|--------|
| `timestamp`  | epoch ms (run start) | `date +%s%3N` |
| `run_id` | int | harness counter |
| `algorithm` | str | `X25519` / `X25519MLKEM768` |
| `egress_delay_ms` | int | tc delay |
| `egress_loss_pct` | float | tc loss |
| `status` | str | `ok` (client exit 0) / `fail` |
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
df = pd.read_csv(path, dtype={
    "timestamp": "int64", "run_id": "int64",
    "algorithm": "category", "status": "category",
    "egress_delay_ms": "int64", "egress_loss_pct": "int64",
    "client_exit": "int64",
})
for c in PHASES + ["e2e_ms"]:            # + RESOURCE_METRICS if present
    df[c] = pd.to_numeric(df[c], errors="coerce")
df["algorithm"] = df["algorithm"].astype(str)     # category → str
df["status"] = df["status"].astype(str)
```
`common.py:load_csv` — categorical dtype for filters, `errors="coerce"` so any
malformed timing cell becomes NaN instead of raising.

Validity is the gate for all downstream stats/plots:

```python
def valid(df):
    return df[df["status"] == "ok"]          # only completed connections
        .dropna(subset=["e2e_ms"])           # ... with a measurable e2e
        .reset_index(drop=True)
```
`common.py:valid()`.

## 5. Supporting helpers (`common.py`)

```python
summary(series)        # NaN-safe: n, mean, median, std(ddof=1), se,
                       # ci95 (Student t), iqr                     common.py:49-65
paired_cohens_d(a, b)  # mean(diff) / std(diff) on fused arrays      common.py:68-73
merge_by_run(df, d, l) # pivot_table run_id × algorithm (e2e_ms),
                       # keeps rows where BOTH algos are present    common.py:76-81
conditions(df)         # sorted unique (delay, loss) cells present  common.py:84-87
```
These are the primitives the stats battery is built on — no ad-hoc
`iterrows` loops in the hot path.

## 6. Report assembly (`analyse.py`)

```python
write_report(df: pd.DataFrame, out: Path) -> None:
    resume = pd.read_csv(out / "resume_conditions.csv")
    tests  = pd.read_csv(out / "tests_appariees.csv")
    # format deltas (mean_delta, cohen d, '*' if p_t_fdr < 0.05 per cell)
```
`analyse.py:write_report` — deterministic Markdown (`<out>/analyse.md`):
header table → paired-delta tables for `e2e_ms` / `tls_handshake_ms` → resource
metrics (only when the CSV carries `client_*` columns) → figure index (fig1–10)
→ reproducibility (`environ.txt`).

```python
def check() -> None:      # --check: print library versions, exit 0
    import numpy, scipy, matplotlib, pandas, statsmodels
```
`analyse.py:18-25`. None of the CSVs is ever edited back by the report step —
the report only reads them.

## 7. IO conventions

| Convention | Where |
|-----------|-------|
| CSV read/write via `pd.read_csv` / `df.to_csv(index=False)` | common.py |
| `out.mkdir(parents=True, exist_ok=True)` before writing | analyse.py main, plots.py run |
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