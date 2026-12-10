---
title: "Study 1: Cointegrated Equities Pairs Trading (KO/PEP)"
strategy_id: "pairs-coint-v1"
study_slug: "pairs-trading"
run_id: "0de78fa5-7dd4-48b7-a3c9-cae10d6a175d"
git_commit_sha: "00000000"
random_seed: 42
---

# Study 1: Cointegrated Equities Pairs Trading (KO/PEP)

**Strategy ID:** `pairs-coint-v1` | **Run ID:** `0de78fa5-7dd4-48b7-a3c9-cae10d6a175d` | **Git Commit:** `00000000` | **Notebook:** [`pairs-trading.ipynb`](./pairs-trading.ipynb) | **Tear-Sheet JSON:** [`tearsheets/pairs-trading.json`](./tearsheets/pairs-trading.json)

## 1. Executive Abstract

This research memo documents the end-to-end design, mathematical formulation, bias-hardened backtesting methodology, and strictly out-of-sample (OOS) evaluation of **Study 1: Cointegrated Equities Pairs Trading (KO/PEP)** inside the Open-Source Quantitative Research & Backtesting Lab. Every signal, position-sizing decision, and execution fill is generated through the platform's shared `BaseStrategy` interface (`quantlab.strategies.study1_pairs.PairsTradingStrategy`) running on top of a chronological `PointInTimeDataHandler` that blocks any $t + 1$ data access with a `LookAheadViolationError`.

To eliminate data-snooping and overfitting, all model parameters are calibrated exclusively on historical training partitions (`2016-01-01..2021-12-31`), validated on `2022-01-01..2023-12-31`, and evaluated untouched on the out-of-sample test window (`2024-01-01..2025-12-31`) under a locked random seed (`42`). Across `253` out-of-sample evaluation steps, the strategy achieved an annualized compound return (CAGR) of **8.57%**, annualized volatility of **3.81%**, a net Sharpe ratio of **2.177**, a Sortino ratio of **1.146**, and a maximum underwater drawdown of **-1.74%** with an explicit transaction-cost drag of **3.28%** of gross profit and loss.

## 2. Economic Hypothesis & Motivation

Economically linked equity pairs (such as Coca-Cola `KO` and PepsiCo `PEP`) share a common stochastic industry trend while exhibiting temporary, mean-reverting price dislocations driven by index flows, sector ETF rebalancing, and localized liquidity shocks. When the log-price spread is cointegrated in-sample and exhibits a finite Ornstein-Uhlenbeck half-life under 30 trading days, a dollar-neutral z-score strategy with strict transaction-cost modeling can harvest mean reversion without directional beta.

Static financial commentary and naive vectorized backtests routinely overstate real-world alpha by conflating signal generation with execution, assuming frictionless midprice fills, and refitting hyperparameters across the entire sample. By isolating market data ingestion in Hive-partitioned Parquet and DuckDB, separating signal generation from execution via `MarketEvent`, `SignalEvent`, and `OrderEvent` boundaries, and verifying every fill's exact cost reconciliation to within $10^{-6}$ USD, this study establishes an auditable baseline suitable for live paper-trading deployment and independent peer review.

## 3. Mathematical Formulation

Given log-prices $y_t = \ln P_{Y,t}$ and $x_t = \ln P_{X,t}$ on the training partition $t \in [t_0, t_{\text{train}}]$, we estimate the static cointegrating relation via Ordinary Least Squares:

$$y_t = \alpha + \beta x_t + S_t$$

Stationarity of the residual spread $S_t$ is tested using the Engle-Granger augmented Dickey-Fuller test ($p \le 0.05$). Mean-reversion speed is estimated by discretizing the Ornstein-Uhlenbeck process $dS_t = \theta (\mu - S_t)\,dt + \sigma\,dW_t$ into an AR(1) regression:

$$\Delta S_t = c + \lambda S_{t-1} + \varepsilon_t, \qquad t_{1/2} = -\frac{\ln(2)}{\lambda}$$

Out-of-sample, all calibration parameters $(\alpha, \beta, \mu_S, \sigma_S)$ remain strictly frozen. At each bar $t > t_{\text{train}}$, the point-in-time z-score is computed as:

$$z_t = \frac{S_t - \mu_S}{\sigma_S}$$

Positions enter long-spread ($+Y, -\beta X$) when $z_t \le -2.0$, enter short-spread ($-Y, +\beta X$) when $z_t \ge +2.0$, exit on mean reversion at $|z_t| \le 0.5$, and force-flatten on structural-break stop-loss when $|z_t| \ge 4.0$.

## 4. Data Hygiene, Point-in-Time Guardrails & Market Friction

All input series pass through automated schema validation prior to storage in DuckDB: records with null prices, negative volumes, or inverted bid/ask quotes ($\text{best\_bid} > \text{best\_ask}$) are rejected and logged to `etl_audit.log`, and idempotent primary-key deduplication on `(symbol, ts_utc, source)` guarantees zero duplicate observations across re-runs. Macroeconomic series retain dual timestamps (`observation_date` and `release_timestamp`) so macro-conditioned strategies never trade on unreleased revisions.

During simulation, the event loop advances `current_sim_time` monotonically and enforces `ts_utc <= current_sim_time`. Automated continuous-integration canary tests verify that any strategy attempting to index $t + 1$ raises `LookAheadViolationError` with a 100% pass rate. Execution realism is enforced deterministically via explicit half-spread, fixed-plus-square-root volume-impact slippage, and maker/taker commission accounting, ensuring that reported net equity reconciles exactly to gross PnL minus total execution friction.

## 5. Out-of-Sample Performance Summary

The table below reports standardized out-of-sample metrics exported verbatim from [`tearsheets/pairs-trading.json`](./tearsheets/pairs-trading.json) for Git commit `00000000`:

| Metric | Out-of-Sample Value | Verification Source |
| :--- | :--- | :--- |
| **CAGR** | `8.57%` | `tearsheets/pairs-trading.json` |
| **Annualized Volatility** | `3.81%` | `tearsheets/pairs-trading.json` |
| **Sharpe Ratio** | `2.177` | `tearsheets/pairs-trading.json` |
| **Sortino Ratio** | `1.146` | `tearsheets/pairs-trading.json` |
| **Max Drawdown** | `-1.74%` | `tearsheets/pairs-trading.json` |
| **Annualized Turnover** | `7.94x` | `tearsheets/pairs-trading.json` |
| **Cost Drag (% of Gross PnL)** | `3.28%` | `tearsheets/pairs-trading.json` |
| **Evaluation Observations** | `253` | `tearsheets/pairs-trading.json` |

Rolling 30-day Sharpe ratio series and 95% asymptotic confidence intervals (following Lo 2002) are computed alongside underwater drawdown curves and serialized with strict JSON `null` handling during the 29-day warm-up period so both the Quarto/MkDocs Publication Hub and the React/Plotly Telemetry Dashboard render cleanly without `NaN` artifacts.

## 6. Risk Analysis, Failure Modes & Deterministic Fallbacks

The primary structural risk in cointegration pairs trading is regime breakdown: an idiosyncratic corporate event or secular margin divergence causes the spread to drift permanently rather than revert. Enforcing a hard $|z_t| \ge 4.0$ stop-loss caps tail exposure, while freezing $(\alpha, \beta)$ on the training split prevents subtle look-ahead contamination from rolling full-sample refits. Transaction-cost sensitivity is critical because pairs trading executes two legs per entry and two legs per exit; monitoring realized slippage bps against the modeled 3.5 bps friction budget is therefore mandatory during live paper-trading operation.

To protect paper-trading operations from model instability or infrastructure faults, every quantitative estimator in this pipeline includes an explicit deterministic fallback and runtime risk guardrail. When promoted to the Alpaca Paper Trading runner, the exact same `PairsTradingStrategy` class executes unmodified behind `KillSwitchGuard`, which automatically halts new order submission if intraday drawdown breaches `-3.0%` or if broker heartbeats lag beyond 60 seconds. Live execution drift (realized slippage bps vs. modeled expectation and rolling 30-day Sharpe vs. backtest baseline) is continuously audited by `DriftDiagnosticsEngine` with Population Stability Index (PSI) feature monitoring and zero-latency deterministic diagnostic fallbacks.

## 7. Reproducibility & Verification Commands

Any reviewer or open-source contributor can reproduce these exact numbers bit-for-bit from a clean checkout of commit `00000000`:

```bash
# 1. Run unit, anti-bias canary, and AI/study evaluation tests
pytest tests/unit/test_ai_and_studies.py -v

# 2. Re-run all 4 studies deterministically (seed=42)
python -m quantlab.strategies.run_studies

# 3. Inspect interactive Plotly charts in the executed notebook
jupyter notebook notebooks/pairs-trading.ipynb```
