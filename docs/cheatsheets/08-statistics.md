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

Per cell ($i$) and per algorithm, computed with `summary()` (NaN-safe):

$$\bar{y}_{i} = \mathrm{mean}(y),\quad \tilde{y}_{i} = \mathrm{median}(y),\quad s_{i} = \mathrm{std}(y;\; \mathrm{ddof}=1),\quad n_{i}$$

with the standard error and Student-$\mathrm{t}$ CI on the mean:

$$\mathrm{SE}_{i} = \frac{s_{i}}{\sqrt{n_{i}}}, \qquad \mathrm{CI}_{95} = \bar{y}_{i} \pm t_{0.975,\, n_{i}-1}\cdot \mathrm{SE}_{i}$$

and the IQR $= Q_{3}-Q_{1}$. Reported for every (algo, delay, loss) cell for
`e2e_ms` and `tls_handshake_ms` (`resume_conditions.csv`).

## 3. Paired comparison ($\mathrm{X25519}$ vs $\mathrm{X25519MLKEM768}$)

Paired within cell: run $r$ of X25519 is paired with run $r$ of the hybrid in
the **same** cell (same $d$, same $\ell$). All tests are two-sided and use the
**hybrid-minus-classical** difference:

$$D_{r} = y^{\mathrm{X25519MLKEM768}}_{r} - y^{\mathrm{X25519}}_{r}$$

**Paired Student t-test** (`scipy.stats.ttest_rel`, stats.py:99):

$$t = \frac{\bar{D}}{\,s_{D}/\sqrt{n_{D}}\,}, \qquad \mathrm{df} = n_{D} - 1, \qquad H_0:\; \mu_{D}=0$$

**Wilcoxon signed-rank test** (`scipy.stats.wilcoxon`, stats.py:100) — the
nonparametric companion, computed on the same differences:

$$W = \sum_{r} \operatorname{sgn}(D_{r})\, R_{|D_{r}|}$$

**Effect size (paired Cohen's d)** (`common.py:paired_cohens_d`):

$$d = \frac{\bar{D}}{s_{D}}, \qquad s_{D} = \sqrt{\tfrac{1}{n_{D}-1}\sum_{r}(D_{r}-\bar{D})^{2}}$$

Convention: $d = 0.2/0.5/0.8$ → small / medium / large.

**Student-t 95% CI of the mean difference** (same formula as §2, applied to the
$D_{r}$; `scipy.stats.t.interval` in plots.py:94,331):

$$\mathrm{CI}_{95}(\bar{D}) = \bar{D} \pm t_{0.975,\, n_{D}-1}\cdot \frac{s_{D}}{\sqrt{n_{D}}}$$

## 4. Multiple-testing correction (`statsmodels.stats.multitest.multipletests`)

The battery tests **many cells × many metrics**. With $k$ raw $p$-values:

**Benjamini–Hochberg (FDR)** — the reported standard:

$$p^{(\mathrm{BH})}_{(j)} = \min_{i \ge j} \frac{k}{i}\, p_{(i)}$$

Reject $H_{0}$ when $p^{(\mathrm{BH})}_{(j)} < 0.05$. **Bonferroni** per
univariate test: $p^{(\mathrm{Bonf})} = \min(1, k\, p)$. Both are applied to
$p_t$ and $p_{\mathrm{wilcoxon}}$ independently (stats.py:114-115); Bonferroni
columns are always printed but **never consumed** downstream.

## 5. Regression models (`stats.py:build_regressions`)

Two **design-aware OLS models on raw $\mathrm{e2e}\_{ms}$** (no transform),
each with an algorithm × predictor interaction:

**Model 1 — delay, at loss = 0:**

$$\mathrm{e2e}_{i} = \beta_{0} + \beta_{1}\,\mathbb{1}[\text{hybrid}] + \beta_{2}\, d_{i} + \beta_{3}\,\mathbb{1}[\text{hybrid}]\cdot d_{i} + \varepsilon_{i}$$

fitted on the rows with `egress_loss_pct == 0`
(`stats.py:128`, formula `e2e_ms ~ C(algorithm) + egress_delay_ms + C(algorithm):egress_delay_ms`).

**Model 2 — loss, at delay = 100 ms:**

$$\mathrm{e2e}_{i} = \gamma_{0} + \gamma_{1}\,\mathbb{1}[\text{hybrid}] + \gamma_{2}\, \ell_{i} + \gamma_{3}\,\mathbb{1}[\text{hybrid}]\cdot \ell_{i} + \varepsilon_{i}$$

fitted on the rows with `egress_delay_ms == 100`
(`stats.py:134-135`, formula `e2e_ms ~ C(algorithm) + egress_loss_pct + C(algorithm):egress_loss_pct`).

Interpretation (from `lab/report/statistics.md`):

| Coef | Meaning |
|------|---------|
| $\beta_{0}$ / $\gamma_{0}$ | Baseline `e2e_ms`, classical, at 0 |
| $\beta_{1}$ / $\gamma_{1}$ | Hybrid overhead at delay 0 / loss 0 (intercept shift) |
| $\beta_{2}$ / $\gamma_{2}$ | Slope per extra ms / % for the classical |
| $\beta_{3}$ / $\gamma_{3}$ | **Additional slope for the hybrid (interaction)** |

Reported: $n$, $R^{2}$, $R^{2}_{\mathrm{adj}}$ and the full `model.summary()`
text written to `regressions.txt`.

## 6. Phase decomposition (`stats.py:phase_decomposition`)

For each phase $p \in \{$tcp, tls, tls_to_app, app_response$\}$ and every
(algo, delay, loss) cell, the mean phase duration is written to
`phases_decomp.csv`:

$$\bar{y}_{p}^{(\mathrm{alg}, d, \ell)} = \frac{1}{n}\sum_{r} y_{p,r}, \qquad \bar{\mathrm{e2e}}^{(\mathrm{alg}, d, \ell)} = \frac{1}{n}\sum_{r} \mathrm{e2e}_{r}$$

The per-cell *means* (not shares) are what `fig5_phases` stacks; the paired
tests of §3 on `tls_handshake_ms`/`e2e_ms` + `fig2_delta_apparie` together
locate where the hybrid overhead concentrates.

## 7. The sanity bench (fig7 + fig3, `plots.py`)

netem applies one-way delay $D$; a connection pays it twice (request + reply):

$$\mathrm{e2e}_{\mathrm{th}}(d) = 2d + c$$

where $c$ is **not fitted** — `fig3_delai_e2e` draws $2d + c_{0}$ using the
empirical $c_{0} = \bar{y}(d{=}0)$ per algorithm (plots.py:127-132), and
`fig7_sanity` overlays the references $\mathrm{tls\_to\_app} = D$ and
$\mathrm{e2e} = 2D + 6\,\text{ms}$ (plots.py:227-229). A measured slope of
$\approx 1$ ($\mathrm{tls\_to\_app}$) and $\approx 2$ ($\mathrm{e2e}$) confirms
the harness is well-calibrated; large deviations flag capture/slicing problems.

## 8. Resource metrics (dormant path)

When the input carries `client_*` columns (`_has_resource()` true — stats.py), the
same battery is run on `client_maxrss_kb`, `client_cpu_user_ms`,
`client_cpu_sys_ms` ($H_0$: identical MaxRSS / CPU between groups; the
post-quantum difference layer feeds fig9/fig10 + `resume_ressources.csv`). The
current committed CSVs predate those columns, so this path is skipped.

## 9. Decision rules (the "if in doubt" table)

| Question | Criterion used |
|----------|----------------|
| Is there a measurable difference? | $p^{(\mathrm{BH})} < 0.05$ on the paired battery ($p\_t\_fdr$ and $p\_wilcoxon\_fdr$) |
| How big is it? | paired Cohen's $d$ + Student-$t$ 95% CI of $\bar{D}$ |
| Is the hybrid *more* delay/loss-sensitive? | OLS interaction $\beta_{3}$ / $\gamma_{3}$ ($p$-value, `regressions.txt`) |
| Which phase pays the cost? | per-phase means (`phases_decomp.csv`) + fig5 + paired tests on `tls_handshake_ms` |
| Is the capture sane? | measured slopes vs $D$ and $2D + c$ (fig3, fig7) |

## 10. Implementation notes (`stats.py`)

- Both `fdr_bh` and `bonferroni` are computed by
  `multipletests(pvals, alpha=0.05, method=...)` inside the same loop that
  builds `tests_appariees.csv`.
- `build_paired_tests` pairs on **`run_id`** (pivot `run_id` × algorithm), and
  requires `len(sub) >= 3` BEFORE a raw `p` is emitted (stats.py:96).
- `build_regressions` consumes the **valid()** subset split by design
  (`loss == 0` for delay; `delay == 100` for loss).
- Every output CSV is written with `index=False` and consumed verbatim by
  `analyse.py:write_report`.