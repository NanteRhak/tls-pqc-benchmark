# Analysis Run — Documentation

## 1. Overview

The analysis run processes the raw benchmark CSV into **statistical summaries**, **paired hypothesis tests**, **regression models**, and **publication-ready figures**. It runs in an isolated Podman container with no host-side Python dependencies.

**Input**: `raw_data/benchmark_results.csv` (720 rows, produced by the benchmark run)

**Output directory**: `analysis_out/`

| Category | Files |
|---|---|
| Statistical summaries | `resume_conditions.csv`, `resume_ressources.csv` |
| Hypothesis tests | `tests_appariees.csv` |
| Regression models | `regressions.txt` |
| Phase decomposition | `phases_decomp.csv` |
| Figures (PNG + PDF) | `fig1_violin_e2e` through `fig10_delta_memoire` |
| Report | `analyse.md` |
| Environment | `environ.txt` |

---

## 2. Architecture

### 2.1 Container Topology

Unlike the benchmark (two containers), the analysis runs in a **single ephemeral container**:

```
Host
+----------------------------------------------+
|  Podman (rootless)                           |
|                                              |
|  +----------------------------------------+  |
|  | localhost/lab-analysis:latest          |  |
|  | python:3.12-slim                       |  |
|  |                                        |  |
|  |  analyse.py (entrypoint)               |  |
|  |    ├─ stats.py                         |  |
|  |    └─ plots.py                         |  |
|  |                                        |  |
|  |  Volumes (read-only):                  |  |
|  |    /data  ← raw_data/                  |  |
|  |    /analysis ← scripts/analysis/       |  |
|  |    /out   → analysis_out/              |  |
|  +----------------------------------------+  |
+----------------------------------------------+
```

- The container is **one-shot**: it runs `analyse.py`, writes outputs to `/out`, and exits.
- All source code is mounted read-only (`:ro,z`); only `/out` is writable.
- No network access is required or granted.

### 2.2 Container Image

| Image | Base | Contents |
|---|---|---|
| `localhost/lab-analysis:latest` | `python:3.12-slim` | numpy, scipy, matplotlib, pandas, statsmodels |

Built from `Dockerfile.analysis`. The `pip install` layer is cached and only rebuilds if `requirements-analysis.txt` changes.

### 2.3 Key Files

| File | Role |
|---|---|
| `run_analysis.sh` | Host-side entry point; builds image if needed, runs container |
| `Dockerfile.analysis` | Defines the analysis image |
| `requirements-analysis.txt` | Pinned Python dependencies |
| `scripts/analysis/analyse.py` | CLI orchestrator — loads data, calls stats, calls plots, writes report |
| `scripts/analysis/common.py` | Data loading, filtering, descriptive statistics, paired Cohen's d |
| `scripts/analysis/stats.py` | Paired tests, OLS regressions, phase decomposition |
| `scripts/analysis/plots.py` | 10 Matplotlib figures (colorblind-safe palette, 300 dpi) |

---

## 3. Pipeline

### 3.1 Entry Point: `run_analysis.sh`

```
run_analysis.sh [--build] [--check] [-- --subset 1] [-- --only-plots]
  │
  ├─ 1. Check podman is installed
  ├─ 2. Build image if not present (or with --build)
  ├─ 3. If --check: print dependency versions and exit
  ├─ 4. mkdir -p analysis_out/
  └─ 5. podman run --rm (one-shot)
        -v raw_data:/data:ro,z
        -v scripts/analysis:/analysis:ro,z
        -v analysis_out:/out:z
        → /analysis/analyse.py --data /data/benchmark_results.csv --out /out [flags]
```

### 3.2 Orchestration: `analyse.py`

```
analyse.py
  │
  ├─ load_csv(path)           ← common.py
  │    Parse CSV with typed columns, coerce numeric fields
  │
  ├─ [if --subset]: filter to delay=0, loss=0 only
  │
  ├─ stats_mod.run(df, out)   ← stats.py
  │    ├─ build_resume()           → resume_conditions.csv
  │    ├─ build_resource_resume()  → resume_ressources.csv
  │    ├─ build_paired_tests()     → tests_appariees.csv
  │    ├─ build_regressions()      → regressions.txt
  │    └─ phase_decomposition()    → phases_decomp.csv
  │
  ├─ write_environ(out)       → environ.txt
  │
  ├─ plots_mod.run(df, tests, out)  ← plots.py
  │    ├─ fig1_violin()       → fig1_violin_e2e.{png,pdf}
  │    ├─ fig2_delta()        → fig2_delta_apparie.{png,pdf}
  │    ├─ fig3_delai()        → fig3_delai_e2e.{png,pdf}
  │    ├─ fig4_perte()        → fig4_perte_e2e.{png,pdf}
  │    ├─ fig5_phases()       → fig5_phases.{png,pdf}
  │    ├─ fig6_ecdf()         → fig6_ecdf_tls_handshake.{png,pdf}
  │    ├─ fig7_sanity()       → fig7_sanity.{png,pdf}
  │    ├─ fig8_dispersion()   → fig8_dispersion.{png,pdf}
  │    ├─ fig9_memoire()      → fig9_memoire.{png,pdf}      (if mem data)
  │    └─ fig10_delta_memoire() → fig10_delta_memoire.{png,pdf}  (if mem data)
  │
  └─ write_report(df, out)    → analyse.md
```

### 3.3 Statistical Tests: `stats.py`

#### Paired Tests (`build_paired_tests`)

For each condition (delay × loss) and each metric (`e2e_ms`, `tls_handshake_ms`, plus resource metrics):

1. **Pivot** by `run_id` to align classical and hybrid runs.
2. Compute delta = hybrid − classical (paired by `run_id`).
3. **Paired t-test** (`scipy.stats.ttest_rel`).
4. **Wilcoxon signed-rank test** (`scipy.stats.wilcoxon`) — non-parametric alternative.
5. **Cohen's d** for paired samples: `mean(delta) / std(delta)`.
6. **Multiple-comparison correction**: FDR (Benjamini–Hochberg) and Bonferroni applied across all conditions for each metric.

#### OLS Regressions (`build_regressions`)

Two models using `statsmodels`:

| Model | Subset | Formula |
|---|---|---|
| 1 | loss = 0 | `e2e_ms ~ C(algorithm) + egress_delay_ms + C(algorithm):egress_delay_ms` |
| 2 | delay = 100 | `e2e_ms ~ C(algorithm) + egress_loss_pct + C(algorithm):egress_loss_pct` |

Both include interaction terms to capture algorithm-dependent slopes.

#### Phase Decomposition (`phase_decomposition`)

Computes mean duration for each TLS phase (`tcp_handshake_ms`, `tls_handshake_ms`, `tls_to_app_ms`, `app_response_ms`) per (algorithm, delay, loss) cell. Written to `phases_decomp.csv` to support figure `fig5_phases`.

### 3.4 Figures: `plots.py`

All figures use a **colorblind-safe palette** (Paul Tol / Okabe-Ito):

| Element | Color |
|---|---|
| X25519 (classique) | `#0072B2` (blue) |
| X25519MLKEM768 (hybride) | `#D55E00` (vermillion) |
| TCP phase | `#CC79A7` (pink) |
| TLS phase | `#0072B2` (blue) |
| TLS→request | `#E69F00` (orange) |
| Server response | `#009E73` (teal) |

| # | Figure | Description |
|---|---|---|
| 1 | `fig1_violin_e2e` | Violin plots of `e2e_ms` by algorithm, 4 panels (one per delay), loss on x-axis |
| 2 | `fig2_delta_apparie` | Paired delta (hybrid − classical) with 95% CI bars, FDR significance colored |
| 3 | `fig3_delai_e2e` | `e2e_ms` vs delay (loss=0) with theoretical 2D+c reference line |
| 4 | `fig4_perte_e2e` | `e2e_ms` vs loss at delay=100 and delay=50, two panels |
| 5 | `fig5_phases` | Stacked bar chart: temporal decomposition by phase for 3 key conditions |
| 6 | `fig6_ecdf_tls_handshake` | ECDF of handshake duration at delay=0/loss=0 (crypto cost isolation) |
| 7 | `fig7_sanity` | Calibration check: `tls_to_app ≈ D` (slope 1) and `e2e ≈ 2D` (slope 2) |
| 8 | `fig8_dispersion` | Heteroscedasticity check: std vs mean per cell |
| 9 | `fig9_memoire` | Boxplots of peak RSS by algorithm (left) and by condition (right) |
| 10 | `fig10_delta_memoire` | Paired delta of memory (hybrid − classical) with 95% CI |

---

## 4. Data Flow

### 4.1 Input

**`raw_data/benchmark_results.csv`** — 15 columns, 720+ rows.

The loader (`common.load_csv`) applies explicit dtype casting:

| Column | dtype |
|---|---|
| `timestamp`, `run_id`, `egress_delay_ms`, `egress_loss_pct` | `int64` |
| `algorithm`, `status` | `category` → cast to `str` |
| All timing and resource columns | `pd.to_numeric(errors="coerce")` |

### 4.2 Filtering

`common.valid(df)` retains only rows where `status == "ok"` and `e2e_ms` is not NaN. Failed connections (timeout, partial captures) are excluded from analysis but tracked in the sample-size report.

### 4.3 Intermediate Artifacts

| File | Producer | Content |
|---|---|---|
| `resume_conditions.csv` | `stats.build_resume` | Per-cell descriptive stats: n, mean, median, std, SE, 95% CI, IQR for `e2e_ms`, `tls_handshake_ms`, memory, CPU |
| `resume_ressources.csv` | `stats.build_resource_resume` | Aggregated by algorithm: mean, median, std, CI95 for memory and CPU metrics |
| `tests_appariees.csv` | `stats.build_paired_tests` | Paired comparisons: delta, t-stat, p-values (raw, FDR, Bonferroni), Wilcoxon, Cohen's d |
| `regressions.txt` | `stats.build_regressions` | Full OLS summary text (two models) |
| `phases_decomp.csv` | `stats.phase_decomposition` | Mean phase durations per cell |

### 4.4 Output

All outputs land in `analysis_out/`:

| File | Format |
|---|---|
| `fig*.png` | Raster, 300 dpi, white background |
| `fig*.pdf` | Vector, for publication |
| `analyse.md` | Markdown summary report |
| `environ.txt` | Python version + `pip freeze` |

---

## 5. Control Flow

### 5.1 CLI Flags

| Flag | Effect |
|---|---|
| `--build` | Rebuild the analysis image and exit |
| `--check` | Print Python/numpy/scipy/matplotlib/pandas/statsmodels versions and exit |
| `--subset 1` | Process only the delay=0/loss=0 cell (fast development mode) |
| `--only-stats` | Run statistical tests only, skip figure generation |
| `--only-plots` | Run figure generation only, skip statistical tests |

### 5.2 Pipeline Stages

```
        ┌─────────────┐
        │  load_csv   │
        └──────┬──────┘
               │
        ┌──────▼──────┐
        │   stats     │  (unless --only-plots)
        │  (5 steps)  │
        └──────┬──────┘
               │
        ┌──────▼──────┐
        │  environ    │  (unless --only-plots or --only-stats)
        └──────┬──────┘
               │
        ┌──────▼──────┐
        │   plots     │  (unless --only-stats)
        │  (10 figs)  │
        └──────┬──────┘
               │
        ┌──────▼──────┐
        │   report    │  (unless --only-plots or --only-stats)
        └─────────────┘
```

### 5.3 Error Handling

- `set -Eeuo pipefail` in `run_analysis.sh`: any failure aborts.
- The container runs with `--rm`: no leftover state on failure.
- Figures 9 and 10 (memory) are skipped gracefully if `client_maxrss_kb` is absent from the CSV.
- Paired tests require at least 3 valid pairs per cell; cells with fewer are silently skipped.
- FDR/Bonferroni corrections are applied across all condition×metric combinations.

---

## 6. Dependencies

### Runtime (Host)

| Tool | Purpose |
|---|---|
| `podman` | Container runtime |

### Inside Container (`lab-analysis`)

| Package | Version (pinned) | Purpose |
|---|---|---|
| `numpy` | — | Array operations, statistics |
| `scipy` | — | t-tests, Wilcoxon, confidence intervals |
| `pandas` | — | DataFrame loading, grouping, pivoting |
| `matplotlib` | — | All 10 figures |
| `statsmodels` | — | OLS regression with interaction terms |

Exact versions are recorded in `requirements-analysis.txt` and frozen in `environ.txt` after each run.

---

## 7. Reproducibility

| Aspect | Mechanism |
|---|---|
| Pinned dependencies | `requirements-analysis.txt` + `environ.txt` (pip freeze) |
| Frozen input data | `raw_data/benchmark_results.csv` (or `_verified.csv` snapshot) |
| Container isolation | All analysis runs use `localhost/lab-analysis:latest` |
| Seed / ordering | No randomness; deterministic iteration over conditions |
| Figure DPI | 300 dpi PNG + vector PDF |
| Colorblind-safe palette | Fixed hex colors in `plots.py` |
| French labels | Consistent FR terminology across figures and report |
