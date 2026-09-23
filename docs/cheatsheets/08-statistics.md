# Statistics Cheatsheet

The statistical methodology of the analysis pipeline, with the exact formulas
inline (LaTeX). Implementation: `lab/scripts/analysis/stats.py`; reference
report: `lab/report/statistics.md`.

## 1. Notation and the data model

Let:

- $n_{c}$ = number of completed runs in a condition cell (target $n=30$ per cell),
- $y$ = a measured metric (default **$y = \mathrm{e2e}\_\mathrm{ms}$**; the phase
  metrics and client-resource metrics are analysed the same way),
- $\text{alg} \in \{\mathrm{X25519}, \mathrm{X25519MLKEM768}\}$,
- $(d, \ell)$ = (one-way **delay** in ms, **loss** in %) of a cell.

Only rows with `status == ok` **and** a non-null $y$ enter the analysis
(`common.py:valid()`). Embedded missing values are `NaN`→`None`-normalised; no
imputation.

Design space (12 cells × 2 algorithms):

$$(d, \ell) \in \{ (0,0), (20,0), (50, \ell), (100, \ell) \}, \quad \ell \in \{0,1,2,5,10\}$$

## 2. Descriptives (`common.py:summary`, stats.py `build_resume`)

Per cell ($i$) and per algorithm, computed with pandas `agg`:

$$\bar{y}_{i} = \mathrm{mean}(y),\quad m_{i} = \mathrm{median}(y),\quad s_{i} = \mathrm{std}(y),\quad n_{i},\quad \mathrm{min},\ \mathrm{max}$$

Coefficient of variation:

$$\mathrm{CV}_{i} = \frac{s_{i}}{\bar{y}_{i}}$$

## 3. Paired comparison ($\mathrm{X25519}$ vs $\mathrm{X25519MLKEM768}$)

Paired within cell: run $r$ of X25519 is paired with run $r$ of the hybrid in
the **same** cell (same $d$, same $\ell$).

For each metric, each cell, and each test:

**Paired Student t-test** (`scipy.stats.ttest_rel`):

$$t = \frac{\bar{D}}{\,s_{D}/\sqrt{n_{D}}\,}, \qquad D_{r} = y^{\mathrm{X25519}}_{r} - y^{\mathrm{X25519MLKEM768}}_{r},\quad \mathrm{ddf} = n_{D} - 1$$

**Wilcoxon signed-rank test** (`scipy.stats.wilcoxon`) — nonparametric fallback
for small $n$ / non-normality:

$$W = \sum_{r} \operatorname{sgn}(D_{r})\, R_{|D_{r}|}$$

**Effect size (paired Cohen's d)** (`common.py`):

$$d = \frac{\bar{D}}{s_{D}},\qquad s_{D} = \sqrt{\tfrac{1}{n_{D}-1}\sum (D_{r}-\bar{D})^{2}}$$

Convention: $d = 0.2/0.5/0.8$ → small / medium / large.

**Bootstrap 95% CI of the mean difference** (5000 resamples):

$$\mathrm{CI}_{95}(\bar{D}) = \big[\, P_{2.5}(\bar{D}^{*}),\; P_{97.5}(\bar{D}^{*})\,\big]$$

## 4. Multiple-testing correction (`statsmodels.stats.multitest.multipletests`)

The battery tests **many cells × many metrics**. With $k$ raw $p$-values:

**Benjamini–Hochberg (FDR)** — the reported standard:

$$p^{(\mathrm{BH})}_{(j)} = \frac{k}{\hat{k}}\; p_{(j)},\quad \hat{k} = \max\Big\{ i : p_{(i)} \le \tfrac{i}{k}\,0.05 \Big\}$$

Reject $H_{0}$ when $p^{(\mathrm{BH})}_{(j)} < 0.05$. **Bonferroni** per
univariate test: $p^{(\mathrm{Bonf})} = \min(1, k\, p)$. Bonferroni columns are
always printed but **never consumed** downstream.

## 5. Regression models (`stats.py:build_regressions`)

Per metric, OLS on the log-transformed outcome with an **interaction**:

$$\log_{2}(\mathrm{e2e}\_\mathrm{ms}) \sim \beta_0 + \beta_{A}\,\mathbb{1}[\text{hybrid}] + \beta_{d}\,d_{c} + \beta_{\ell}\,\ell_{c} + \beta_{Ad}\,\mathbb{1}[\text{hybrid}]\cdot d_{c} + \beta_{A\ell}\,\mathbb{1}[\text{hybrid}]\cdot \ell_{c} + \varepsilon$$

with centred predictors $d_{c} = d - \bar{d}$, $\ell_{c} = \ell - \bar{\ell}$.
Reported: coefficients $\beta$, $p$-values, 95% CIs, $R^{2}$.

The **interaction terms** $\beta_{Ad}, \beta_{A\ell}$ test whether the hybrid
group's sensitivity to delay/loss differs from X25519's.

## 6. Phase decomposition (per phase)

For each phase $p \in \{$tcp, tls, tls_to_app, app_response$\}$ define the
share $\phi_{p} = y_{p}/\mathrm{e2e}$. Then per phase and cell:

$$\Delta_{p} = \bar{y}_{p}^{\mathrm{hyb}} - \bar{y}_{p}^{\mathrm{x}}, \qquad \mathrm{share}_{p} = \bar{\phi}_{p}$$

A paired t-test per phase with BH correction judges which phase carries the
hybrid overhead (`stats.py:phase_decomposition`).

## 7. The sanity bench (fig7, `plots.py`)

Theoretical e2e for the null network-model with delay $d$:

$$\mathrm{e2e}_{\mathrm{th}}(d) = 2d + c, \qquad c>0 \ \text{(constant)}$$

fitted by least squares $\hat{c}, \hat{2}$ on the $(0,0),(20,0),(50,0),(100,0)$
delay-only cells. Discrepancy between the measured line and $2d+c$ flags
capture/slicing problems.

## 8. Resource metrics (dormant path)

When the input carries `client_*` columns (`_has_resource()` true — stats.py), the
same battery is run on `client_maxrss_kb`, `client_cpu_user_ms`,
`client_cpu_sys_ms` ($H_0$: identical MaxRSS / CPU between groups; the
post-quantum difference layer feeds fig9/fig10 + `resume_ressources.csv`). The
current committed CSVs predate those columns, so this path is skipped.

## 9. Decision rules (the "if in doubt" table)

| Question | Criterion used |
|----------|----------------|
| Is there a measurable difference? | $p^{(\mathrm{BH})} < 0.05$ on the paired battery |
| How big is it? | paired Cohen's $d$ + bootstrap 95% CI of $\bar{D}$ |
| Is the hybrid *more* delay/loss-sensitive? | OLS interaction $\beta_{Ad},\beta_{A\ell}$ ($p$-value) |
| Which phase pays the cost? | per-phase $\Delta_{p}$ with BH |
| Is the capture sane? | delay-only line vs $2d+c$ (fig7) |

## 10. Implementation notes (`stats.py`)

- Both `fdr_bh` and `bonferroni` are computed by
  `multipletests(pvals, alpha=0.05, method=...)` inside the same loop that
  builds `tests_appariees.csv`.
- `build_paired_tests` pairs by run index within cell; `build_regressions`
  consumes the **valid()** subset directly.
- Every output CSV is written with `index=False` and consumed verbatim by
  `analyse.py:write_report`.