---
title: "Statistical Analysis — TLS 1.3 Benchmark"
subtitle: "Methods, Formulas, and Justifications"
author: "quantum-vpn laboratory"
date: "September 2026"
geometry: margin=2.5cm
fontsize: 11pt
documentclass: report
toc: true
toc-depth: 3
numbersections: true
header-includes:
  - \usepackage{amsmath}
  - \usepackage{amssymb}
  - \usepackage{booktabs}
  - \usepackage{longtable}
  - \usepackage{graphicx}
  - \usepackage{fancyhdr}
  - \pagestyle{fancy}
  - \fancyhead[L]{\leftmark}
  - \fancyhead[R]{TLS 1.3 Benchmark}
  - \fancyfoot[C]{\thepage}
  - \renewcommand{\headrulewidth}{0.4pt}
  - \newcommand{\mat}[1]{\mathbf{#1}}
---

\newpage

# Introduction

This document describes every statistical method used in the analysis of the TLS 1.3 benchmark comparing the classical `X25519` key exchange with the hybrid post-quantum `X25519MLKEM768` scheme. The goal is to provide a self-contained reference that explains not only *what* formulas are used, but *why* each method is appropriate for this particular experimental setting.

## Experimental Context

The benchmark measures the **end-to-end connection time** (`e2e_ms`) and other timing/resource metrics for TLS 1.3 connections under controlled network conditions. The key design features that drive our statistical choices are:

1. **Paired design**: For every network condition (delay, loss), both algorithms are tested in the same `run_id` block. This means each classical measurement has a direct hybrid counterpart under identical system state.

2. **Repeated measures across conditions**: The same 30-run structure is repeated across 12 network conditions (delay $\times$ loss combinations), creating a factorial structure.

3. **Non-independent measurements**: Within a condition block, successive runs share the same `tc netem` configuration and container state, introducing potential serial correlation.

4. **Metrics of different scales**: End-to-end time (ms), memory (KB), and CPU time (ms) have very different distributions and units.

These properties determine which statistical tests are valid and which are not.

\newpage

# Descriptive Statistics

Before any inference, we compute descriptive statistics for each cell (algorithm $\times$ delay $\times$ loss). These summarise the central tendency, spread, and uncertainty of each metric.

## Sample Size

For each cell, the number of valid observations is:

$$n = \sum_{i=1}^{30} \mathbb{1}[\text{status}_i = \text{ok} \;\wedge\; \text{e2e\_ms}_i \neq \text{NaN}]$$

Only runs where `openssl s_client` exited successfully **and** produced a valid end-to-end time are counted. Failed runs (timeout, empty capture) are excluded from analysis but reported in the sample size.

**Why this matters**: Under high packet loss (e.g., 10\%), some connections time out. Excluding them prevents bias from imputed zeros, while the reported $n$ alerts the reader to reduced reliability.

## Sample Mean

$$\bar{x} = \frac{1}{n} \sum_{i=1}^{n} x_i$$

The arithmetic mean is the standard measure of central tendency. For approximately symmetric distributions (which timing data often is, after removing outliers), the mean is efficient and intuitive.

## Sample Median

$$\tilde{x} = \text{median}(x_1, x_2, \ldots, x_n)$$

The median is reported alongside the mean as a robust alternative. When distributions are skewed (e.g., `e2e_ms` under high loss, where occasional retransmissions create long tails), the median better represents the "typical" value.

**Why report both**: If the mean and median diverge substantially, it signals skewness. The reader can then judge which measure is more representative.

## Sample Standard Deviation

$$s = \sqrt{\frac{1}{n-1} \sum_{i=1}^{n} (x_i - \bar{x})^2}$$

We use the **Bessel-corrected** version ($n-1$ in the denominator) because we are estimating the population standard deviation from a sample. The $n-1$ correction ensures that $s^2$ is an unbiased estimator of $\sigma^2$.

**Why not the population version**: With only $n = 30$ observations per cell, the bias from using $n$ would be non-negligible (about 3\% underestimate of variance).

## Standard Error of the Mean

$$\text{SE} = \frac{s}{\sqrt{n}}$$

The standard error quantifies how precisely we have estimated the mean. It is the standard deviation of the sampling distribution of $\bar{x}$.

**Why it matters**: The SE is the denominator in confidence intervals and hypothesis tests. A small SE relative to the effect size indicates that the experiment has sufficient power.

## 95\% Confidence Interval for the Mean

$$\text{CI}_{95\%} = \bar{x} \pm t_{0.975,\; n-1} \cdot \frac{s}{\sqrt{n}}$$

where $t_{0.975,\; n-1}$ is the 97.5th percentile of the Student $t$-distribution with $n-1$ degrees of freedom.

**Why the $t$-distribution instead of the normal**: The population standard deviation $\sigma$ is unknown and estimated by $s$. For small samples ($n < 30$), the $t$-distribution has heavier tails than the normal, providing more conservative (wider) intervals. With $n = 30$, the $t$ and normal quantiles are close ($t_{0.975,29} = 2.045$ vs. $z_{0.975} = 1.960$), but using $t$ is correct in general and necessary when some cells have fewer than 30 valid runs.

## Interquartile Range

$$\text{IQR} = Q_3 - Q_1$$

where $Q_1 = \text{percentile}(x, 25)$ and $Q_3 = \text{percentile}(x, 75)$.

The IQR measures the spread of the middle 50\% of the data. Unlike the standard deviation, it is not influenced by extreme values or outliers.

**Why report IQR**: Timing measurements under lossy conditions can have occasional extreme values (e.g., TCP retransmission timeouts). The IQR provides a robust complement to $s$.

\newpage

# Paired Hypothesis Tests

The core scientific question is: *Does the hybrid post-quantum key exchange add measurable overhead compared to classical X25519?*

Because the experiment is **paired** (each `run_id` has both a classical and hybrid measurement under the same conditions), we use **paired tests** that analyse the differences directly.

## Computing the Paired Differences

For each condition (delay $\times$ loss) and each run $i = 1, \ldots, n$:

$$d_i = x_i^{\text{hybrid}} - x_i^{\text{classical}}$$

where $x_i^{\text{hybrid}}$ is the metric for `X25519MLKEM768` and $x_i^{\text{classical}}$ is the metric for `X25519`, both at the same `run_id`.

**Why differences instead of independent groups**: A paired design controls for run-to-run variability (system load, scheduling, kernel state). By analysing $d_i$ rather than the raw values, we remove this nuisance variation, increasing the power to detect a real difference.

## Paired $t$-Test

The paired $t$-test evaluates whether the mean difference is significantly different from zero.

### Hypotheses

$$H_0: \mu_d = 0 \qquad \text{(no difference between algorithms)}$$
$$H_1: \mu_d \neq 0 \qquad \text{(two-sided: either algorithm could be slower)}$$

### Test Statistic

$$t = \frac{\bar{d}}{s_d / \sqrt{n}}$$

where:

- $\bar{d} = \frac{1}{n} \sum_{i=1}^{n} d_i$ is the sample mean of the differences,
- $s_d = \sqrt{\frac{1}{n-1} \sum_{i=1}^{n} (d_i - \bar{d})^2}$ is the sample standard deviation of the differences,
- $n$ is the number of paired observations.

Under $H_0$, this statistic follows a Student $t$-distribution with $n - 1$ degrees of freedom.

### $p$-Value

$$p = 2 \cdot P\big(T_{n-1} \geq |t|\big)$$

where $T_{n-1}$ is a random variable following the $t$-distribution with $n-1$ degrees of freedom. The factor of 2 accounts for the two-sided alternative.

**Why the paired $t$-test**: 

1. **Correct for the design**: The paired $t$-test is the natural analysis for a paired experiment. It is mathematically equivalent to a one-sample $t$-test on the differences $d_i$.

2. **Assumption of normality**: The $t$-test assumes that the differences $d_i$ are approximately normally distributed. With $n = 30$ per cell, the Central Limit Theorem provides some robustness against moderate non-normality. We also report the Wilcoxon test (below) as a non-parametric check.

3. **High power**: When the normality assumption holds (or is approximately met), the paired $t$-test is the most powerful test for detecting a mean difference.

## Wilcoxon Signed-Rank Test

The Wilcoxon signed-rank test is a **non-parametric** alternative to the paired $t$-test. It does not assume normality of the differences.

### Procedure

1. Compute $d_i = x_i^{\text{hybrid}} - x_i^{\text{classical}}$ for each pair.
2. Remove any pairs where $d_i = 0$ (ties at zero).
3. Rank the absolute differences $|d_i|$ from smallest to largest.
4. Compute:

$$W^+ = \sum_{i:\, d_i > 0} R_i, \qquad W^- = \sum_{i:\, d_i < 0} R_i$$

where $R_i$ is the rank of $|d_i|$.

5. The test statistic is $W = \min(W^+, W^-)$.

For $n \geq 20$, the distribution of $W$ is well approximated by the normal distribution, and the $p$-value is computed from this approximation.

**Why the Wilcoxon test**:

1. **No normality assumption**: The test only requires that the differences are symmetric about the median (under $H_0$), which is a weaker assumption than normality. This is important because timing data under lossy conditions can be right-skewed.

2. **Robustness to outliers**: A single extreme difference (e.g., from a TCP retransmission timeout) can inflate the $t$-statistic. The Wilcoxon test uses ranks, which bounded the influence of any single observation.

3. **Complementary evidence**: Reporting both the $t$-test and Wilcoxon test allows the reader to assess whether conclusions depend on distributional assumptions. When both agree, the result is robust.

**When they might disagree**: If the differences are heavily skewed, the $t$-test may detect a mean shift that the Wilcoxon test misses (or vice versa, if the shift is in the median but not the mean). In this benchmark, the two tests generally agree because the $n = 30$ sample size provides CLT robustness.

\newpage

# Effect Size: Cohen's $d$ for Paired Data

Statistical significance (low $p$-value) does not indicate the *magnitude* of a difference. Cohen's $d$ quantifies the effect size in standardised units.

## Formula

$$d_{\text{paired}} = \frac{\bar{d}}{s_d}$$

where $\bar{d}$ and $s_d$ are the mean and standard deviation of the paired differences (same as in the $t$-test).

Note that $t = d_{\text{paired}} \cdot \sqrt{n}$, so the $t$-statistic and Cohen's $d$ carry the same information when $n$ is known.

## Interpretation Scale

| $|d|$ | Interpretation |
|:---:|:---|
| $< 0.2$ | Negligible |
| $0.2 - 0.5$ | Small |
| $0.5 - 0.8$ | Medium |
| $> 0.8$ | Large |

These are Cohen's (1988) conventional benchmarks. In the context of network latency, even a "small" effect of $d = 0.3$ may be practically significant if it translates to a consistent 1--2 ms overhead per connection.

**Why Cohen's $d$**:

1. **Scale-free**: $d$ is dimensionless, making it comparable across metrics (e.g., comparing the overhead on `e2e_ms` vs. `tls_handshake_ms`).

2. **Directly interpretable**: A $d$ of 0.5 means the hybrid algorithm's mean is half a standard deviation above the classical -- a statement that requires no statistical training to understand.

3. **Complements $p$-values**: With $n = 30$, even a tiny difference (e.g., 0.1 ms) can be "statistically significant" ($p < 0.05$). Cohen's $d$ tells us whether the difference is *practically meaningful*.

\newpage

# Multiple Comparisons Correction

We perform hypothesis tests across **12 conditions** (delay $\times$ loss) and **5 metrics** (`e2e_ms`, `tls_handshake_ms`, `client_maxrss_kb`, `client_cpu_user_ms`, `client_cpu_sys_ms`), yielding up to 60 tests. Without correction, we would expect $60 \times 0.05 = 3$ false positives by chance.

## The Problem

When performing $m$ independent hypothesis tests at significance level $\alpha$, the **family-wise error rate** (FWER) -- the probability of at least one false positive -- is:

$$\text{FWER} = 1 - (1 - \alpha)^m$$

For $m = 60$ and $\alpha = 0.05$: $\text{FWER} \approx 1 - 0.95^{60} \approx 0.954$. That is, a 95\% chance of at least one false discovery.

## Benjamini--Hochberg (FDR) Correction

The Benjamini--Hochberg (BH) procedure controls the **false discovery rate** (FDR) -- the expected proportion of false positives among all rejected hypotheses.

### Procedure

1. Sort the $m$ $p$-values in ascending order: $p_{(1)} \leq p_{(2)} \leq \cdots \leq p_{(m)}$.
2. For each $p_{(i)}$, compute the adjusted threshold:

$$p_{(i)}^{\text{BH}} = \min\left(1,\; \frac{m}{i} \cdot p_{(i)}\right)$$

3. More precisely, define the adjusted $p$-value as:

$$p_{(i)}^{\text{FDR}} = \min_{j \geq i}\left(\frac{m}{j} \cdot p_{(j)}\right)$$

4. Reject all hypotheses where $p_{(i)}^{\text{FDR}} < \alpha$.

**Why FDR instead of Bonferroni**: 

- **Bonferroni** controls FWER (the probability of *any* false positive). It is very conservative: for 60 tests, the effective threshold is $\alpha / 60 = 0.00083$. This means real effects can be missed (Type II error).
- **FDR** controls the expected *proportion* of false positives. It is less conservative and more powerful when performing many tests. In an exploratory benchmark where we want to identify *all* conditions with meaningful differences, FDR is more appropriate.

## Bonferroni Correction

As a conservative complement, we also report Bonferroni-adjusted $p$-values:

$$p_{(i)}^{\text{Bonf}} = \min(1,\; m \cdot p_{(i)})$$

**Why report both**: FDR is more powerful but can be liberal if tests are positively correlated (which they are here, because conditions share the same runs). Bonferroni is valid under any dependence structure. When both agree, the conclusion is unambiguous.

\newpage

# Ordinary Least Squares Regression

Paired tests compare algorithms within each condition. To model how the overhead *varies continuously* with delay and loss, we use OLS regression with interaction terms.

## Model 1: Effect of Delay (Loss = 0)

For runs where packet loss is 0\%:

$$\text{e2e\_ms}_i = \beta_0 + \beta_1 \cdot \mathbb{1}[\text{algo}_i = \text{hybrid}] + \beta_2 \cdot \text{delay}_i + \beta_3 \cdot \mathbb{1}[\text{algo}_i = \text{hybrid}] \cdot \text{delay}_i + \varepsilon_i$$

where $\varepsilon_i \sim \mathcal{N}(0, \sigma^2)$.

### Coefficient Interpretation

| Coefficient | Meaning |
|:---:|:---|
| $\beta_0$ | Baseline `e2e_ms` for the classical algorithm at delay = 0 |
| $\beta_1$ | Overhead of hybrid at delay = 0 (intercept shift) |
| $\beta_2$ | Effect of each additional ms of delay for the classical algorithm (slope) |
| $\beta_3$ | *Additional* slope for the hybrid algorithm (interaction) |

The predicted `e2e_ms` for each algorithm is:

- **Classical**: $\hat{y} = \beta_0 + \beta_2 \cdot D$
- **Hybrid**: $\hat{y} = (\beta_0 + \beta_1) + (\beta_2 + \beta_3) \cdot D$

where $D$ is the one-way delay in ms.

## Model 2: Effect of Loss (Delay = 100 ms)

For runs where the delay is fixed at 100 ms:

$$\text{e2e\_ms}_i = \gamma_0 + \gamma_1 \cdot \mathbb{1}[\text{algo}_i = \text{hybrid}] + \gamma_2 \cdot \text{loss}_i + \gamma_3 \cdot \mathbb{1}[\text{algo}_i = \text{hybrid}] \cdot \text{loss}_i + \varepsilon_i$$

### Coefficient Interpretation

| Coefficient | Meaning |
|:---:|:---|
| $\gamma_0$ | Baseline at loss = 0\%, delay = 100 ms, classical |
| $\gamma_1$ | Hybrid overhead at loss = 0\% |
| $\gamma_2$ | Effect of each additional percent of loss for classical |
| $\gamma_3$ | Additional loss sensitivity for hybrid |

## Why Interaction Terms?

The interaction term ($\beta_3$ or $\gamma_3$) is critical. Without it, we would assume that the hybrid overhead is a *constant* additive cost regardless of delay/loss. The interaction allows the overhead to *scale* with network conditions.

**In this benchmark, the interaction tests whether**:

- The hybrid algorithm is disproportionately affected by delay (e.g., because ML-KEM key generation takes longer, and the delay compounds with the larger handshake).
- Packet loss impacts the hybrid more than classical (e.g., because the larger ClientHello is more likely to be fragmented or lost).

## Goodness of Fit

### $R^2$ (Coefficient of Determination)

$$R^2 = 1 - \frac{\text{SS}_{\text{res}}}{\text{SS}_{\text{tot}}} = 1 - \frac{\sum_{i=1}^{n}(y_i - \hat{y}_i)^2}{\sum_{i=1}^{n}(y_i - \bar{y})^2}$$

$R^2$ represents the proportion of variance in `e2e_ms` explained by the model. An $R^2$ near 1 means the model captures nearly all variability; an $R^2$ near 0 means the predictors are uninformative.

### Adjusted $R^2$

$$R^2_{\text{adj}} = 1 - \frac{(1 - R^2)(n - 1)}{n - p - 1}$$

where $p = 3$ is the number of predictors (excluding the intercept). The adjusted $R^2$ penalises for adding predictors that do not improve the model. It is always $\leq R^2$.

**Why report adjusted $R^2$**: With only 4 parameters and $n \geq 60$ observations, the penalty is small. But reporting both allows the reader to check whether the interaction term is justified (a large gap between $R^2$ and $R^2_{\text{adj}}$ would suggest overfitting).

## Why OLS (Not Mixed Effects or GLS)?

Several alternatives exist for this type of data:

| Method | Assumption | Why not used here |
|:---|:---|:---|
| **OLS** (retained) | Independent errors | Simple, interpretable, and valid when conditions are analysed separately |
| **Mixed-effects model** | Random effects for run_id | The paired structure is already handled by the interaction; random effects add complexity without benefit when conditions are analysed in separate models |
| **GLS (heteroscedastic)** | Known variance structure | We do not model the variance function; Figure 8 (dispersion plot) checks this visually |
| **ANCOVA** | Continuous covariates | Delay and loss are intentionally discrete (controlled factors), not covariates |

The separate-models approach is chosen for clarity: each model answers a focused scientific question (delay effect or loss effect) without conflating them.

\newpage

# Phase Decomposition

The end-to-end connection time is decomposed into four sequential phases:

$$\text{e2e\_ms} = \text{tcp\_handshake\_ms} + \text{tls\_handshake\_ms} + \text{tls\_to\_app\_ms} + \text{app\_response\_ms}$$

For each phase and each cell, we compute the **arithmetic mean** across the 30 runs:

$$\bar{x}_{\text{phase}} = \frac{1}{n} \sum_{i=1}^{n} x_{i,\text{phase}}$$

**Why mean and not median for phases**: Phase durations are typically symmetric (no extreme outliers at the phase level, because individual packet timestamps are precise). The mean is more efficient and easier to interpret in a stacked bar chart.

**Why decompose**: The total `e2e_ms` can be dominated by network delay (which is identical for both algorithms). Phase decomposition isolates the **TLS handshake phase** -- the only phase affected by the key-exchange algorithm -- and shows exactly where the overhead occurs.

\newpage

# Empirical Cumulative Distribution Function (ECDF)

For the TLS handshake duration at delay = 0 / loss = 0, we plot the ECDF:

$$\hat{F}_n(t) = \frac{1}{n} \sum_{i=1}^{n} \mathbb{1}[x_i \leq t]$$

The ECDF is a step function that increases by $1/n$ at each observation. It provides a complete picture of the distribution without the smoothing assumptions of a density plot.

**Why the ECDF for handshake timing**:

1. **No bandwidth choice**: Unlike kernel density estimation, the ECDF requires no smoothing parameter. The result is exact and reproducible.
2. **Direct probability reading**: For any time $t$, $\hat{F}_n(t)$ gives the fraction of handshakes completed within $t$ ms. This is directly useful for understanding latency percentiles.
3. **Comparison of distributions**: Plotting both algorithms on the same axes allows visual comparison of the entire distribution, not just the mean or median.

\newpage

# Sanity Checks and Calibration

## Theoretical Reference Lines

The benchmark harness is calibrated so that, under zero loss:

- `tls_to_app_ms` should equal the one-way delay $D$ (the time from the server's Finished to the client's first request, which traverses the network once).
- `e2e_ms` should equal $2D + c$, where $c$ is a constant representing the fixed processing time (TCP handshake + TLS handshake + server processing).

These relationships are verified visually in Figure 7 (`fig7_sanity`). The slope of `tls_to_app_ms` vs. $D$ should be approximately 1, and the slope of `e2e_ms` vs. $D$ should be approximately 2.

## Dispersion Check

Figure 8 (`fig8_dispersion`) plots the standard deviation against the mean for each cell. If the points fall on a line through the origin, the coefficient of variation is constant (homoscedasticity in relative terms). A fan-shaped pattern indicates heteroscedasticity, which is common in timing data (longer measurements tend to have more variability).

This diagnostic justifies using the $t$-test (which is robust to moderate heteroscedasticity with $n = 30$) rather than requiring a variance-stabilising transformation.

\newpage

# Summary of Methods

| Method | Formula | Purpose | Why chosen |
|:---|:---|:---|:---|
| Sample mean | $\bar{x} = \frac{1}{n}\sum x_i$ | Central tendency | Standard, efficient for symmetric data |
| Sample median | $\tilde{x} = \text{median}(x_i)$ | Robust central tendency | Resistant to skewness and outliers |
| Standard deviation | $s = \sqrt{\frac{1}{n-1}\sum(x_i - \bar{x})^2}$ | Spread | Unbiased estimator ($n-1$ correction) |
| Standard error | $\text{SE} = s / \sqrt{n}$ | Precision of mean | Denominator of CI and $t$-test |
| 95\% CI | $\bar{x} \pm t_{0.975,n-1} \cdot \text{SE}$ | Uncertainty quantification | Correct for unknown $\sigma$ (uses $t$) |
| IQR | $Q_3 - Q_1$ | Robust spread | Unaffected by extreme values |
| Paired $t$-test | $t = \bar{d} / (s_d / \sqrt{n})$ | Test mean difference = 0 | Correct for paired design, powerful under normality |
| Wilcoxon signed-rank | Rank-based $W$ | Test median difference = 0 | Non-parametric, robust to non-normality |
| Cohen's $d$ (paired) | $d = \bar{d} / s_d$ | Effect size | Scale-free, directly interpretable |
| FDR (Benjamini--Hochberg) | $p^{\text{FDR}} = \min_{j \geq i}(\frac{m}{j} p_{(j)})$ | Multiple testing (FDR) | Less conservative than Bonferroni, more power |
| Bonferroni | $p^{\text{Bonf}} = m \cdot p_{(i)}$ | Multiple testing (FWER) | Conservative complement, valid under dependence |
| OLS with interaction | $y = \beta_0 + \beta_1 A + \beta_2 X + \beta_3 AX + \varepsilon$ | Model continuous effects | Quantifies how overhead scales with delay/loss |
| $R^2$ / Adjusted $R^2$ | $1 - \text{SS}_{\text{res}} / \text{SS}_{\text{tot}}$ | Goodness of fit | Proportion of variance explained |
| ECDF | $\hat{F}(t) = \frac{1}{n}\sum \mathbb{1}[x_i \leq t]$ | Distribution shape | Exact, no smoothing, direct percentile reading |

\newpage

# Software and Versions

All analyses are performed in a containerised environment for reproducibility. The exact versions are recorded in `analysis_out/environ.txt` after each run.

| Package | Role |
|:---|:---|
| Python 3.12 | Interpreter |
| NumPy | Array operations, `np.mean`, `np.std`, `np.percentile` |
| SciPy | `scipy.stats.ttest_rel`, `scipy.stats.wilcoxon`, `scipy.stats.t.interval` |
| pandas | DataFrame loading, grouping, pivoting |
| statsmodels | `statsmodels.formula.api.ols`, `statsmodels.stats.multitest.multipletests` |
| Matplotlib | All figures (Agg backend, no display) |

\newpage

# References

1. Cohen, J. (1988). *Statistical Power Analysis for the Behavioral Sciences* (2nd ed.). Lawrence Erlbaum Associates.
2. Benjamini, Y., & Hochberg, Y. (1995). Controlling the false discovery rate: a practical and powerful approach to multiple testing. *Journal of the Royal Statistical Society: Series B*, 57(1), 289--300.
3. Wilcoxon, F. (1945). Individual comparisons by ranking methods. *Biometrics Bulletin*, 1(6), 80--83.
4. Student (1908). The probable error of a mean. *Biometrika*, 6(1), 1--25.
5. Cohen, J. (1992). A power primer. *Psychological Bulletin*, 112(1), 155--159.
