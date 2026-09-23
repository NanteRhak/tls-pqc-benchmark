# Python Libraries Cheatsheet

The exact library APIs this project pins and calls. Versions come from
`lab/requirements-analysis.txt` (exact pins); call sites from
`lab/scripts/analysis/{common,stats,plots}.py`.

## 1. Version pins (`lab/requirements-analysis.txt`)

| Library | Version |
|---------|---------|
| `numpy` | `==2.2.6` |
| `scipy` | `==1.15.1` |
| `matplotlib` | `==3.10.0` |
| `pandas` | `==2.2.3` |
| `statsmodels` | `==0.14.4` |

All five are installed inside `localhost/lab-analysis:latest`
(`python:3.12-slim`). Matplotlib runs headless via `MPLBACKEND=Agg`.

## 2. pandas — tables

```python
import pandas as pd

# Read benchmark CSV with an explicit dtype map + tolerant numeric parse.
df = pd.read_csv(path, dtype={...},)                # common.py:load_csv
df["algorithm"] = df["algorithm"].astype(str)       # category -> str
df[c] = pd.to_numeric(df[c], errors="coerce")       # tolerant casts

# Row filtering / NaN handling.
df[df.status == "ok"]                               # valid(): common.py:46
df.dropna(subset=["e2e_ms"])
valid(df).reset_index(drop=True)

# Grouped transversals (every results/plots section).
g = df.groupby(["algorithm", "egress_delay_ms", "egress_loss_pct"])
g["e2e_ms"].apply(summary)                          # summary() per cell

# Paired layout: pivot run_id x algorithm, drop incomplete pairs.
p = a.pivot_table(index="run_id", columns="algorithm",
                  values=metric, aggfunc="first")   # common.py:merge_by_run
p[mask]                                             # keep rows with BOTH algos
sub = p[["X25519", "X25519MLKEM768"]].dropna()
```

## 3. numpy — numerics

```python
import numpy as np

np.mean(s)                 # mean of a per-cell series           common.py:summary
np.std(s, ddof=1)          # Bessel-corrected std                common.py/np
np.sqrt(n)                 # SE denominator                      common.py:58
np.median(s)               # robust location                     common.py:63
np.percentile(s, [25, 75]) # quartiles for the IQR               common.py:60
np.sort(s); np.arange(1, n+1)/n   # ECDF stepper                 plots.py:fig6
np.subtract(means, los)    # asymmetric error-bar deltas         plots.py:fig3/4
```
Native `np.nan` handling is deliberately avoided: the pipeline uses
`pd.to_numeric(errors="coerce")` + `.dropna()` instead of raw NaN masking.

## 4. scipy — tests and intervals

```python
from scipy import stats as sst

sst.ttest_rel(hyb, cls)          # paired Student t               stats.py:99
sst.wilcoxon(hyb, cls)           # paired Wilcoxon (companion)    stats.py:100
sst.t.interval(0.95, n-1, loc=m, scale=se)  # 95% CI for a mean   common.py:59, plots.py:94,331
```
Note the pairing convention `hyb - cls` (`X25519MLKEM768 - X25519`), and the
**two-sided** tests (either algorithm could be slower).

## 5. statsmodels — models and multi-test correction

```python
import statsmodels.formula.api as smf
from statsmodels.stats.multitest import multipletests

# Two design-aware OLS models on RAW e2e_ms (no transform), per dataset.
m1 = smf.ols(
    "e2e_ms ~ C(algorithm) + egress_delay_ms + C(algorithm):egress_delay_ms",
    v[v["egress_loss_pct"] == 0]).fit()           # Model 1: delay, loss=0
m2 = smf.ols(
    "e2e_ms ~ C(algorithm) + egress_loss_pct + C(algorithm):egress_loss_pct",
    v[v["egress_delay_ms"] == 100]).fit()         # Model 2: loss, delay=100
m.nobs, m.rsquared, m.rsquared_adj, m.summary()
```
`stats.py:build_regressions:128,135`. Also `smf.ols("...").fit()` docs cover
`m.params` / `m.pvalues` too.

```python
rej, pvals_corrected, ashSidak, aBonf = multipletests(
    pvals, alpha=0.05, method="fdr_bh")
res[f"{col}_fdr"]  = multipletests(res[col], method="fdr_bh")[1]
res[f"{col}_bonf"] = multipletests(res[col], method="bonferroni")[1]
```
`stats.py:114-115` — both `fdr_bh` and `bonferroni` variants are emitted;
**fdr_bh is the reported standard**, Bonferroni remains informative.

## 6. matplotlib — figures

```python
import matplotlib as mpl
mpl.use("Agg")                     # headless render, plots.py:8
import matplotlib.pyplot as plt

fig, axes = plt.subplots(1, n, figsize=(w, h), sharey=...)   # panels per delay
ax.violinplot(data, positions=..., widths=..., showmedians=True)
ax.boxplot(data, positions=[i], patch_artist=True, ...)
ax.errorbar(x, y, yerr=[lo, hi], marker="o", capsize=3)
ax.scatter(x, y, c=colors, s=45, zorder=2, edgecolor="#222222")
ax.step(ecdf_x, ecdf_y, where="post")          # fig6 ECDF
ax.bar(x, val, bottom=cum, color=..., edgecolor="white")
ax.axhline(0)/ax.axvline(median)               # zero-lines / median markers
ax.annotate("d/l", (m, sd), xytext=(4, 4))     # fig8 labels
ax.legend(handles=[plt.Line2D(...), Patch(...)], frameon=False)
fig.tight_layout(); _save(fig, out, name)      # .png dpi=300 + .pdf, bbox_inches="tight"
```
`plots.py:_save:39-45` renders **both** `.png` (300 dpi) and `.pdf` per figure.
Figure functions `fig1_violin`…`fig10_delta_memoire` are dispatched explicitly
in `plots.py:run` (L356-366); `fig9`/`fig10` are skipped when the CSV lacks
`client_*` columns.

## 7. Common API mistakes to avoid

- `multipletests` returns `(rejected, pvals_corrected, alphacSidak, alphacBonf)`
  — unpack exactly 4 values; take `[1]` for the corrected p-values.
- Pairing order matters: `ttest_rel(hyb, cls)` and `wilcoxon(hyb, cls)` must
  both use `X25519MLKEM768 - X25519` so `mean_delta` and effect directions agree.
- OLS models here are **two separate design-aware fits** (`loss==0` and
  `delay==100`), not a single grand model — mirror that split, don't collapse.
  There is **no log/centring transform** in the committed models.
- Matplotlib: call `mpl.use("Agg")` *before* `import matplotlib.pyplot`; then
  `fig.tight_layout()` and save `.png`/`.pdf` with `bbox_inches="tight"`.