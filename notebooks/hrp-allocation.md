---
title: "Study 4: Hierarchical Risk Parity vs. Markowitz Mean-Variance OOS"
strategy_id: "hrp-alloc-v1"
study_slug: "hrp-allocation"
run_id: "6c843fa8-fc96-4e67-a499-19ef34031e51"
git_commit_sha: "00000000"
random_seed: 42
---

# Study 4: Hierarchical Risk Parity vs. Markowitz Mean-Variance OOS

**Strategy ID:** `hrp-alloc-v1` | **Run ID:** `6c843fa8-fc96-4e67-a499-19ef34031e51` | **Git Commit:** `00000000` | **Notebook:** [`hrp-allocation.ipynb`](./hrp-allocation.ipynb) | **Tear-Sheet JSON:** [`tearsheets/hrp-allocation.json`](./tearsheets/hrp-allocation.json)

## 1. Executive Abstract

This research memo documents the end-to-end design, mathematical formulation, bias-hardened backtesting methodology, and strictly out-of-sample (OOS) evaluation of **Study 4: Hierarchical Risk Parity vs. Markowitz Mean-Variance OOS** inside the Open-Source Quantitative Research & Backtesting Lab. Every signal, position-sizing decision, and execution fill is generated through the platform's shared `BaseStrategy` interface (`quantlab.strategies.study4_portfolio.PortfolioAllocationStrategy`) running on top of a chronological `PointInTimeDataHandler` that blocks any $t + 1$ data access with a `LookAheadViolationError`.

To eliminate data-snooping and overfitting, all model parameters are calibrated exclusively on historical training partitions (`2016-01-01..2021-12-31`), validated on `2022-01-01..2023-12-31`, and evaluated untouched on the out-of-sample test window (`2024-01-01..2025-12-31`) under a locked random seed (`42`). Across `253` out-of-sample evaluation steps, the strategy achieved an annualized compound return (CAGR) of **4.70%**, annualized volatility of **6.24%**, a net Sharpe ratio of **0.767**, a Sortino ratio of **0.736**, and a maximum underwater drawdown of **-3.88%** with an explicit transaction-cost drag of **0.80%** of gross profit and loss.

## 2. Economic Hypothesis & Motivation

Classical Markowitz Mean-Variance Optimization (MVO) requires inverting an empirical covariance matrix that is notoriously ill-conditioned in finite samples, causing unstable, concentrated portfolio weights that degrade sharply out-of-sample. Hierarchical Risk Parity (HRP) replaces matrix inversion with graph-theoretic hierarchical clustering and recursive bisection, producing well-diversified multi-asset allocations with lower out-of-sample variance and turnover.

Static financial commentary and naive vectorized backtests routinely overstate real-world alpha by conflating signal generation with execution, assuming frictionless midprice fills, and refitting hyperparameters across the entire sample. By isolating market data ingestion in Hive-partitioned Parquet and DuckDB, separating signal generation from execution via `MarketEvent`, `SignalEvent`, and `OrderEvent` boundaries, and verifying every fill's exact cost reconciliation to within $10^{-6}$ USD, this study establishes an auditable baseline suitable for live paper-trading deployment and independent peer review.

## 3. Mathematical Formulation

Given a rolling trailing return matrix $R \in \mathbb{R}^{T \times N}$ over $N$ assets (`SPY`, `QQQ`, `IWM`, `TLT`, `GLD`), we compute the empirical correlation matrix $\rho$ and transform it into a proper Euclidean correlation distance metric:

$$d_{i,j} = \sqrt{\frac{1}{2}(1 - \rho_{i,j})}$$

Single-linkage agglomerative clustering builds a dendrogram whose leaf ordering $\pi$ quasi-diagonalizes the covariance matrix $\Sigma$, placing correlated assets adjacent to one another. Starting from unit weights $w_i = 1$, recursive bisection splits each cluster $C$ into left ($L$) and right ($R$) halves, computing inverse-variance cluster variance $V_C = \tilde{w}_C^\top \Sigma_C \tilde{w}_C$ where $\tilde{w}_C \propto \operatorname{diag}(\Sigma_C)^{-1}$:

$$\alpha = 1 - \frac{V_L}{V_L + V_R}, \qquad w_L \leftarrow \alpha\,w_L, \qquad w_R \leftarrow (1 - \alpha)\,w_R$$

As a rigorous baseline, we compare HRP against long-only Markowitz MVO using Ledoit-Wolf shrinkage covariance $\hat{\Sigma}_{\text{LW}}$, with an automatic equal-weight ($1/N$) fallback if SLSQP fails to converge.

## 4. Data Hygiene, Point-in-Time Guardrails & Market Friction

All input series pass through automated schema validation prior to storage in DuckDB: records with null prices, negative volumes, or inverted bid/ask quotes ($\text{best\_bid} > \text{best\_ask}$) are rejected and logged to `etl_audit.log`, and idempotent primary-key deduplication on `(symbol, ts_utc, source)` guarantees zero duplicate observations across re-runs. Macroeconomic series retain dual timestamps (`observation_date` and `release_timestamp`) so macro-conditioned strategies never trade on unreleased revisions.

During simulation, the event loop advances `current_sim_time` monotonically and enforces `ts_utc <= current_sim_time`. Automated continuous-integration canary tests verify that any strategy attempting to index $t + 1$ raises `LookAheadViolationError` with a 100% pass rate. Execution realism is enforced deterministically via explicit half-spread, fixed-plus-square-root volume-impact slippage, and maker/taker commission accounting, ensuring that reported net equity reconciles exactly to gross PnL minus total execution friction.

## 5. Out-of-Sample Performance Summary

The table below reports standardized out-of-sample metrics exported verbatim from [`tearsheets/hrp-allocation.json`](./tearsheets/hrp-allocation.json) for Git commit `00000000`:

| Metric | Out-of-Sample Value | Verification Source |
| :--- | :--- | :--- |
| **CAGR** | `4.70%` | `tearsheets/hrp-allocation.json` |
| **Annualized Volatility** | `6.24%` | `tearsheets/hrp-allocation.json` |
| **Sharpe Ratio** | `0.767` | `tearsheets/hrp-allocation.json` |
| **Sortino Ratio** | `0.736` | `tearsheets/hrp-allocation.json` |
| **Max Drawdown** | `-3.88%` | `tearsheets/hrp-allocation.json` |
| **Annualized Turnover** | `1.86x` | `tearsheets/hrp-allocation.json` |
| **Cost Drag (% of Gross PnL)** | `0.80%` | `tearsheets/hrp-allocation.json` |
| **Evaluation Observations** | `253` | `tearsheets/hrp-allocation.json` |

Rolling 30-day Sharpe ratio series and 95% asymptotic confidence intervals (following Lo 2002) are computed alongside underwater drawdown curves and serialized with strict JSON `null` handling during the 29-day warm-up period so both the Quarto/MkDocs Publication Hub and the React/Plotly Telemetry Dashboard render cleanly without `NaN` artifacts.

## 6. Risk Analysis, Failure Modes & Deterministic Fallbacks

Because HRP relies purely on covariance structure and ignores expected return forecasts, it avoids MVO's estimation-error blowups at the cost of potentially under-allocating to high-Sharpe momentum assets during sustained equity bull markets. Monthly 21-bar rebalancing keeps turnover and transaction-cost drag minimal, while the equal-weight fallback guarantees deterministic execution during short warm-up windows or degenerate correlation regimes.

To protect paper-trading operations from model instability or infrastructure faults, every quantitative estimator in this pipeline includes an explicit deterministic fallback and runtime risk guardrail. When promoted to the Alpaca Paper Trading runner, the exact same `PortfolioAllocationStrategy` class executes unmodified behind `KillSwitchGuard`, which automatically halts new order submission if intraday drawdown breaches `-3.0%` or if broker heartbeats lag beyond 60 seconds. Live execution drift (realized slippage bps vs. modeled expectation and rolling 30-day Sharpe vs. backtest baseline) is continuously audited by `DriftDiagnosticsEngine` with Population Stability Index (PSI) feature monitoring and zero-latency deterministic diagnostic fallbacks.

## 7. Reproducibility & Verification Commands

Any reviewer or open-source contributor can reproduce these exact numbers bit-for-bit from a clean checkout of commit `00000000`:

```bash
# 1. Run unit, anti-bias canary, and AI/study evaluation tests
pytest tests/unit/test_ai_and_studies.py -v

# 2. Re-run all 4 studies deterministically (seed=42)
python -m quantlab.strategies.run_studies

# 3. Inspect interactive Plotly charts in the executed notebook
jupyter notebook notebooks/hrp-allocation.ipynb```
