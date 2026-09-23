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
df = pd.read_csv(path, dtype={...}, ...)                    # common.py:load_csv
df["egress_loss_pct"] = df["egress_loss_pct"].astype(float)

# Row filtering, NaN handling.
df[df.status == "ok"]                                       # valid(): common.py
df.dropna(subset=["e2e_ms"])
df = df.replace({float("nan"): None})

# Grouped transversals (every results section).
g = df.groupby(["algorithm", "egress_delay_ms", "egress_loss_pct"])
g["e2e_ms"].agg(["mean", "median", "std", "count"])          # summary()
g.size() / g.sum()                                           # compact one-liners
```

## 3. numpy — numerics

```python
import numpy as np

np.sqrt / np.log1p / np.log2            # transforms used in regressions & plots
np.linspace(0, 105, 400)                # smooth x-axis for fitted curves (plots.py)
np.polyfit(x, y, deg=1)                 # sanity-line slope/intercept (fig7)
np.round(..., 2) np.log10(...)          # table formatting
```
`np.nan` handling is explicitly delegated to `pd.isna` / `.dropna` rather than
raw NumPy masking.

## 4. scipy — tests

```python
from scipy import stats as sp

# Paired-samples location tests per metric.
sp.ttest_rel(a, b)                      # paired Student t   (stats.py:build_paired_tests)
sp.wilcoxon(a, b)                       # paired Wilcoxon (t-test alt / fallback)
sp.stats.sem(a)                         # standard error of the mean (CI bars)

# Effect size on top of scipy's test objects.
sp.stats.ttest_rel → .statistic, .pvalue
```

## 5. statsmodels — models and multi-test correction

```python
import statsmodels.api as sm
import statsmodels.formula.api as smf

# OLS on log e2e with algorithm × net interaction, centred predictors.
model = smf.ols(
    "np.log2(e2e_ms) ~ C(algorithm) * (egress_delay_ms + egress_loss_pct)",
    data=df,
).fit()
model.params / model.pvalues / model.conf_int() / model.rsquared
```
`stats.py:build_regressions`.

```python
from statsmodels.stats.multitest import multipletests

# Correct the whole battery per metric.
rej, pvals_corrected, _, _ = multipletests(
    pvals, alpha=0.05, method="fdr_bh", is_sorted=False, returnsorted=False,
)
```
`stats.py` — both `fdr_bh` and `bonferroni` variants are emitted; **fdr_bh is
the reported standard**, Bonferroni remains informative.

## 6. matplotlib — figures

```python
import matplotlib
matplotlib.use("Agg")                   # headless render, plots.py:8
import matplotlib.pyplot as plt

figsize=(12, 4)                         # across figures (usually 2 subplots)
plt.subplots(1, 2, figsize=figsize)
ax.boxplot / ax.violinplot / ax.errorbar / ax.scatter
ax.set_xticklabels(labels, rotation=45) / ax.set_xscale("log")
fig.tight_layout(); fig.savefig(path, dpi=300, bbox_inches="tight")  # _save(), plots.py
```
Figure set (fig1–fig10) and their writers are dispatched from a single
`status`/`tag` central loop in `plots.py:run` (L356-366).

## 7. Common API mistakes to avoid

- `multipletests` returned as `(rejected, pvals_corrected, alphacSidak, alphacBonf)`
  — unpack exactly 4 values.
- `sp.ttest_rel` before checking `n` and norm-approx assumptions; paired
  Wilcoxon is available as a fallback when n is tiny.
- `smf.ols` formula strings with **centred** numeric predictors — never raw
  delay/loss in the interaction term.
- Matplotlib: always `matplotlib.use("Agg")` *before* `pyplot` import in a
  headless image; `fig.tight_layout()` inside `sphinx…`-style saves is a
  ~constant fixture here.