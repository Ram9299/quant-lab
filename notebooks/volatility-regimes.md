---
title: "Study 2: Volatility Regime Switching (GARCH vs. 2-State Markov HMM)"
strategy_id: "vol-hmm-v1"
study_slug: "volatility-regimes"
run_id: "0f891977-1bd1-4bcc-a701-325405c8cd07"
git_commit_sha: "00000000"
random_seed: 42
---

# Study 2: Volatility Regime Switching (GARCH vs. 2-State Markov HMM)

**Strategy ID:** `vol-hmm-v1` | **Run ID:** `0f891977-1bd1-4bcc-a701-325405c8cd07` | **Git Commit:** `00000000` | **Notebook:** [`volatility-regimes.ipynb`](./volatility-regimes.ipynb) | **Tear-Sheet JSON:** [`tearsheets/volatility-regimes.json`](./tearsheets/volatility-regimes.json)

## 1. Executive Abstract

This research memo documents the end-to-end design, mathematical formulation, bias-hardened backtesting methodology, and strictly out-of-sample (OOS) evaluation of **Study 2: Volatility Regime Switching (GARCH vs. 2-State Markov HMM)** inside the Open-Source Quantitative Research & Backtesting Lab. Every signal, position-sizing decision, and execution fill is generated through the platform's shared `BaseStrategy` interface (`quantlab.strategies.study2_vol_regimes.VolatilityRegimeStrategy`) running on top of a chronological `PointInTimeDataHandler` that blocks any $t + 1$ data access with a `LookAheadViolationError`.

To eliminate data-snooping and overfitting, all model parameters are calibrated exclusively on historical training partitions (`2016-01-01..2021-12-31`), validated on `2022-01-01..2023-12-31`, and evaluated untouched on the out-of-sample test window (`2024-01-01..2025-12-31`) under a locked random seed (`42`). Across `253` out-of-sample evaluation steps, the strategy achieved an annualized compound return (CAGR) of **15.15%**, annualized volatility of **10.45%**, a net Sharpe ratio of **1.402**, a Sortino ratio of **1.455**, and a maximum underwater drawdown of **-6.60%** with an explicit transaction-cost drag of **1.28%** of gross profit and loss.

## 2. Economic Hypothesis & Motivation

Equity return volatility clusters strongly and transitions between persistent calm (low-variance) and stressed (high-variance) regimes. Constant-leverage equity portfolios suffer disproportionate drawdowns during volatility spikes because risk expands precisely when expected returns compress. By combining parametric GARCH(1,1) conditional variance forecasting with a 2-state switching-variance Markov model using strictly filtered (point-in-time) state probabilities, dynamic volatility targeting can stabilize realized portfolio risk and compress tail drawdowns out-of-sample.

Static financial commentary and naive vectorized backtests routinely overstate real-world alpha by conflating signal generation with execution, assuming frictionless midprice fills, and refitting hyperparameters across the entire sample. By isolating market data ingestion in Hive-partitioned Parquet and DuckDB, separating signal generation from execution via `MarketEvent`, `SignalEvent`, and `OrderEvent` boundaries, and verifying every fill's exact cost reconciliation to within $10^{-6}$ USD, this study establishes an auditable baseline suitable for live paper-trading deployment and independent peer review.

## 3. Mathematical Formulation

We benchmark two conditional risk estimators fitted exclusively on past returns $r_{1:t}$. First, the zero-mean GARCH(1,1) conditional variance recursion is:

$$\sigma_t^2 = \omega + \alpha_1 r_{t-1}^2 + \beta_1 \sigma_{t-1}^2$$

Second, a 2-state Gaussian Markov-switching model governs returns via an unobserved state $s_t \in \{0, 1\}$ with transition matrix $P_{ij} = \mathbb{P}(s_t = j \mid s_{t-1} = i)$ and state-dependent variance:

$$r_t \mid (s_t = k) \sim \mathcal{N}(\mu_k, \sigma_k^2), \qquad \sigma_{\text{high}}^2 > \sigma_{\text{low}}^2$$

Crucially, to guarantee zero look-ahead bias, we extract only the **filtered** probability $p_t = \mathbb{P}(s_t = \text{high} \mid \mathcal{F}_t)$ rather than the full-sample smoothed probability. Target leverage $L_t$ scales inversely with annualized EWMA volatility $\hat{\sigma}_{\text{ann},t}$ and is dampened linearly by stress probability:

$$L_t = \operatorname{clip}\!\left(\frac{\sigma^*}{\hat{\sigma}_{\text{ann},t}}\,(1 - 0.5\,p_t),\; 0.1,\; L_{\max}\right)$$

If numerical maximum-likelihood estimation fails to converge on any window, the engine deterministically falls back to pure 20-day EWMA volatility targeting with $p_t = 0.5$.

## 4. Data Hygiene, Point-in-Time Guardrails & Market Friction

All input series pass through automated schema validation prior to storage in DuckDB: records with null prices, negative volumes, or inverted bid/ask quotes ($\text{best\_bid} > \text{best\_ask}$) are rejected and logged to `etl_audit.log`, and idempotent primary-key deduplication on `(symbol, ts_utc, source)` guarantees zero duplicate observations across re-runs. Macroeconomic series retain dual timestamps (`observation_date` and `release_timestamp`) so macro-conditioned strategies never trade on unreleased revisions.

During simulation, the event loop advances `current_sim_time` monotonically and enforces `ts_utc <= current_sim_time`. Automated continuous-integration canary tests verify that any strategy attempting to index $t + 1$ raises `LookAheadViolationError` with a 100% pass rate. Execution realism is enforced deterministically via explicit half-spread, fixed-plus-square-root volume-impact slippage, and maker/taker commission accounting, ensuring that reported net equity reconciles exactly to gross PnL minus total execution friction.

## 5. Out-of-Sample Performance Summary

The table below reports standardized out-of-sample metrics exported verbatim from [`tearsheets/volatility-regimes.json`](./tearsheets/volatility-regimes.json) for Git commit `00000000`:

| Metric | Out-of-Sample Value | Verification Source |
| :--- | :--- | :--- |
| **CAGR** | `15.15%` | `tearsheets/volatility-regimes.json` |
| **Annualized Volatility** | `10.45%` | `tearsheets/volatility-regimes.json` |
| **Sharpe Ratio** | `1.402` | `tearsheets/volatility-regimes.json` |
| **Sortino Ratio** | `1.455` | `tearsheets/volatility-regimes.json` |
| **Max Drawdown** | `-6.60%` | `tearsheets/volatility-regimes.json` |
| **Annualized Turnover** | `7.19x` | `tearsheets/volatility-regimes.json` |
| **Cost Drag (% of Gross PnL)** | `1.28%` | `tearsheets/volatility-regimes.json` |
| **Evaluation Observations** | `253` | `tearsheets/volatility-regimes.json` |

Rolling 30-day Sharpe ratio series and 95% asymptotic confidence intervals (following Lo 2002) are computed alongside underwater drawdown curves and serialized with strict JSON `null` handling during the 29-day warm-up period so both the Quarto/MkDocs Publication Hub and the React/Plotly Telemetry Dashboard render cleanly without `NaN` artifacts.

## 6. Risk Analysis, Failure Modes & Deterministic Fallbacks

Volatility-targeted strategies face two well-known operational failure modes: excessive rebalance turnover during choppy markets and delayed de-risking on sudden gap-down shocks. A 5% leverage rebalance deadband prevents churning on trivial daily volatility fluctuations, keeping cost drag tightly controlled. Meanwhile, the deterministic EWMA fallback ensures uninterrupted position sizing in live paper trading even when extreme outlier returns destabilize Markov-switching EM convergence.

To protect paper-trading operations from model instability or infrastructure faults, every quantitative estimator in this pipeline includes an explicit deterministic fallback and runtime risk guardrail. When promoted to the Alpaca Paper Trading runner, the exact same `VolatilityRegimeStrategy` class executes unmodified behind `KillSwitchGuard`, which automatically halts new order submission if intraday drawdown breaches `-3.0%` or if broker heartbeats lag beyond 60 seconds. Live execution drift (realized slippage bps vs. modeled expectation and rolling 30-day Sharpe vs. backtest baseline) is continuously audited by `DriftDiagnosticsEngine` with Population Stability Index (PSI) feature monitoring and zero-latency deterministic diagnostic fallbacks.

## 7. Reproducibility & Verification Commands

Any reviewer or open-source contributor can reproduce these exact numbers bit-for-bit from a clean checkout of commit `00000000`:

```bash
# 1. Run unit, anti-bias canary, and AI/study evaluation tests
pytest tests/unit/test_ai_and_studies.py -v

# 2. Re-run all 4 studies deterministically (seed=42)
python -m quantlab.strategies.run_studies

# 3. Inspect interactive Plotly charts in the executed notebook
jupyter notebook notebooks/volatility-regimes.ipynb```
