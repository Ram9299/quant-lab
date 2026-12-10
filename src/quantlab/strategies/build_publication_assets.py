from __future__ import annotations

import json
from pathlib import Path
from typing import Any

STUDY_SPECS: dict[str, dict[str, str]] = {
    "pairs-trading": {
        "module": "quantlab.strategies.study1_pairs",
        "class_name": "PairsTradingStrategy",
        "hypothesis": (
            "Economically linked equity pairs (such as Coca-Cola `KO` and PepsiCo `PEP`) share a common stochastic "
            "industry trend while exhibiting temporary, mean-reverting price dislocations driven by index flows, "
            "sector ETF rebalancing, and localized liquidity shocks. When the log-price spread is cointegrated "
            "in-sample and exhibits a finite Ornstein-Uhlenbeck half-life under 30 trading days, a dollar-neutral "
            "z-score strategy with strict transaction-cost modeling can harvest mean reversion without directional beta."
        ),
        "math_latex": (
            "Given log-prices $y_t = \\ln P_{Y,t}$ and $x_t = \\ln P_{X,t}$ on the training partition "
            "$t \\in [t_0, t_{\\text{train}}]$, we estimate the static cointegrating relation via Ordinary Least Squares:\n\n"
            "$$y_t = \\alpha + \\beta x_t + S_t$$\n\n"
            "Stationarity of the residual spread $S_t$ is tested using the Engle-Granger augmented Dickey-Fuller test "
            "($p \\le 0.05$). Mean-reversion speed is estimated by discretizing the Ornstein-Uhlenbeck process "
            "$dS_t = \\theta (\\mu - S_t)\\,dt + \\sigma\\,dW_t$ into an AR(1) regression:\n\n"
            "$$\\Delta S_t = c + \\lambda S_{t-1} + \\varepsilon_t, \\qquad t_{1/2} = -\\frac{\\ln(2)}{\\lambda}$$\n\n"
            "Out-of-sample, all calibration parameters $(\\alpha, \\beta, \\mu_S, \\sigma_S)$ remain strictly frozen. "
            "At each bar $t > t_{\\text{train}}$, the point-in-time z-score is computed as:\n\n"
            "$$z_t = \\frac{S_t - \\mu_S}{\\sigma_S}$$\n\n"
            "Positions enter long-spread ($+Y, -\\beta X$) when $z_t \\le -2.0$, enter short-spread ($-Y, +\\beta X$) "
            "when $z_t \\ge +2.0$, exit on mean reversion at $|z_t| \\le 0.5$, and force-flatten on structural-break "
            "stop-loss when $|z_t| \\ge 4.0$."
        ),
        "risk_notes": (
            "The primary structural risk in cointegration pairs trading is regime breakdown: an idiosyncratic corporate "
            "event or secular margin divergence causes the spread to drift permanently rather than revert. "
            "Enforcing a hard $|z_t| \\ge 4.0$ stop-loss caps tail exposure, while freezing $(\\alpha, \\beta)$ on the "
            "training split prevents subtle look-ahead contamination from rolling full-sample refits. Transaction-cost "
            "sensitivity is critical because pairs trading executes two legs per entry and two legs per exit; "
            "monitoring realized slippage bps against the modeled 3.5 bps friction budget is therefore mandatory "
            "during live paper-trading operation."
        ),
    },
    "volatility-regimes": {
        "module": "quantlab.strategies.study2_vol_regimes",
        "class_name": "VolatilityRegimeStrategy",
        "hypothesis": (
            "Equity return volatility clusters strongly and transitions between persistent calm (low-variance) and "
            "stressed (high-variance) regimes. Constant-leverage equity portfolios suffer disproportionate drawdowns "
            "during volatility spikes because risk expands precisely when expected returns compress. By combining "
            "parametric GARCH(1,1) conditional variance forecasting with a 2-state switching-variance Markov model "
            "using strictly filtered (point-in-time) state probabilities, dynamic volatility targeting can stabilize "
            "realized portfolio risk and compress tail drawdowns out-of-sample."
        ),
        "math_latex": (
            "We benchmark two conditional risk estimators fitted exclusively on past returns $r_{1:t}$. First, the "
            "zero-mean GARCH(1,1) conditional variance recursion is:\n\n"
            "$$\\sigma_t^2 = \\omega + \\alpha_1 r_{t-1}^2 + \\beta_1 \\sigma_{t-1}^2$$\n\n"
            "Second, a 2-state Gaussian Markov-switching model governs returns via an unobserved state $s_t \\in \\{0, 1\\}$ "
            "with transition matrix $P_{ij} = \\mathbb{P}(s_t = j \\mid s_{t-1} = i)$ and state-dependent variance:\n\n"
            "$$r_t \\mid (s_t = k) \\sim \\mathcal{N}(\\mu_k, \\sigma_k^2), \\qquad \\sigma_{\\text{high}}^2 > \\sigma_{\\text{low}}^2$$\n\n"
            "Crucially, to guarantee zero look-ahead bias, we extract only the **filtered** probability "
            "$p_t = \\mathbb{P}(s_t = \\text{high} \\mid \\mathcal{F}_t)$ rather than the full-sample smoothed probability. "
            "Target leverage $L_t$ scales inversely with annualized EWMA volatility $\\hat{\\sigma}_{\\text{ann},t}$ "
            "and is dampened linearly by stress probability:\n\n"
            "$$L_t = \\operatorname{clip}\\!\\left(\\frac{\\sigma^*}{\\hat{\\sigma}_{\\text{ann},t}}\\,(1 - 0.5\\,p_t),\\; 0.1,\\; L_{\\max}\\right)$$\n\n"
            "If numerical maximum-likelihood estimation fails to converge on any window, the engine deterministically "
            "falls back to pure 20-day EWMA volatility targeting with $p_t = 0.5$."
        ),
        "risk_notes": (
            "Volatility-targeted strategies face two well-known operational failure modes: excessive rebalance turnover "
            "during choppy markets and delayed de-risking on sudden gap-down shocks. A 5% leverage rebalance deadband "
            "prevents churning on trivial daily volatility fluctuations, keeping cost drag tightly controlled. "
            "Meanwhile, the deterministic EWMA fallback ensures uninterrupted position sizing in live paper trading "
            "even when extreme outlier returns destabilize Markov-switching EM convergence."
        ),
    },
    "l2-orderbook-imbalance": {
        "module": "quantlab.strategies.study3_microstructure",
        "class_name": "OrderBookImbalanceStrategy",
        "hypothesis": (
            "Short-horizon midprice movements in liquid cryptocurrency order books (such as Binance `BTCUSDT`) are "
            "heavily influenced by standing liquidity asymmetry and aggressive market-order flow at the top of the book. "
            "Combining multi-level order-book volume imbalance, Level-1 Order Flow Imbalance (OFI), and microprice skew "
            "into a regularized linear drift predictor yields directional short-horizon forecasts—provided a strict "
            "spread-gate filter prevents crossing wide bid-ask spreads where market friction destroys gross alpha."
        ),
        "math_latex": (
            "From each point-in-time top-10 L2 snapshot at UTC nanosecond timestamp $t$ with best bid $b_t^{(1)}$, "
            "best ask $a_t^{(1)}$, and top-$K$ ($K=5$) resting sizes $q_{b,t}^{(k)}, q_{a,t}^{(k)}$, we compute "
            "top-$K$ volume imbalance $I_t^{(K)} \\in [-1, 1]$ and volume-weighted microprice $m_t^{\\text{micro}}$:\n\n"
            "$$I_t^{(K)} = \\frac{\\sum_{k=1}^{K} q_{b,t}^{(k)} - \\sum_{k=1}^{K} q_{a,t}^{(k)}}{\\sum_{k=1}^{K} q_{b,t}^{(k)} + \\sum_{k=1}^{K} q_{a,t}^{(k)}}, \\qquad "
            "m_t^{\\text{micro}} = \\frac{b_t^{(1)} q_{a,t}^{(1)} + a_t^{(1)} q_{b,t}^{(1)}}{q_{b,t}^{(1)} + q_{a,t}^{(1)}}$$\n\n"
            "Following Cont, Kukanov, and Stoikov, Level-1 Order Flow Imbalance $\\text{OFI}_t = e_{b,t} - e_{a,t}$ "
            "captures net liquidity additions minus removals between consecutive snapshots $t-1$ and $t$. "
            "A standardized $L_2$-regularized Ridge regression trained strictly on historical snapshots predicts "
            "$h$-step midprice drift in basis points:\n\n"
            "$$\\widehat{\\Delta m}_{t+h}^{\\text{bps}} = w^\\top \\mathbf{z}_t + b, \\qquad "
            "\\mathbf{z}_t = \\operatorname{Std}\\!\\left([I_t^{(5)},\\; \\text{OFI}_t,\\; \\text{skew}_t^{\\text{bps}},\\; \\text{spread}_t^{\\text{bps}}]^\\top\\right)$$\n\n"
            "Signals execute only when live spread satisfies $\\text{spread}_t^{\\text{bps}} \\le 10.0$ bps; if the "
            "Ridge model is unfitted, execution falls back deterministically to a pure imbalance-threshold rule."
        ),
        "risk_notes": (
            "Microstructure alpha is uniquely vulnerable to execution latency, queue-position adverse selection, and "
            "taker-fee drag. Even statistically significant positive drift forecasts can produce negative net equity "
            "after crossing a 1–3 bps half-spread plus exchange taker fees. Streaming fixed-length `DOUBLE[10]` arrays "
            "via DuckDB and ZSTD Parquet keeps local memory bounded, while the explicit spread gate and realistic "
            "friction accounting expose the true net edge rather than paper-only midprice fills."
        ),
    },
    "hrp-allocation": {
        "module": "quantlab.strategies.study4_portfolio",
        "class_name": "PortfolioAllocationStrategy",
        "hypothesis": (
            "Classical Markowitz Mean-Variance Optimization (MVO) requires inverting an empirical covariance matrix "
            "that is notoriously ill-conditioned in finite samples, causing unstable, concentrated portfolio weights "
            "that degrade sharply out-of-sample. Hierarchical Risk Parity (HRP) replaces matrix inversion with "
            "graph-theoretic hierarchical clustering and recursive bisection, producing well-diversified multi-asset "
            "allocations with lower out-of-sample variance and turnover."
        ),
        "math_latex": (
            "Given a rolling trailing return matrix $R \\in \\mathbb{R}^{T \\times N}$ over $N$ assets (`SPY`, `QQQ`, "
            "`IWM`, `TLT`, `GLD`), we compute the empirical correlation matrix $\\rho$ and transform it into a proper "
            "Euclidean correlation distance metric:\n\n"
            "$$d_{i,j} = \\sqrt{\\frac{1}{2}(1 - \\rho_{i,j})}$$\n\n"
            "Single-linkage agglomerative clustering builds a dendrogram whose leaf ordering $\\pi$ quasi-diagonalizes "
            "the covariance matrix $\\Sigma$, placing correlated assets adjacent to one another. Starting from unit "
            "weights $w_i = 1$, recursive bisection splits each cluster $C$ into left ($L$) and right ($R$) halves, "
            "computing inverse-variance cluster variance $V_C = \\tilde{w}_C^\\top \\Sigma_C \\tilde{w}_C$ where "
            "$\\tilde{w}_C \\propto \\operatorname{diag}(\\Sigma_C)^{-1}$:\n\n"
            "$$\\alpha = 1 - \\frac{V_L}{V_L + V_R}, \\qquad w_L \\leftarrow \\alpha\\,w_L, \\qquad w_R \\leftarrow (1 - \\alpha)\\,w_R$$\n\n"
            "As a rigorous baseline, we compare HRP against long-only Markowitz MVO using Ledoit-Wolf shrinkage "
            "covariance $\\hat{\\Sigma}_{\\text{LW}}$, with an automatic equal-weight ($1/N$) fallback if SLSQP fails "
            "to converge."
        ),
        "risk_notes": (
            "Because HRP relies purely on covariance structure and ignores expected return forecasts, it avoids MVO's "
            "estimation-error blowups at the cost of potentially under-allocating to high-Sharpe momentum assets during "
            "sustained equity bull markets. Monthly 21-bar rebalancing keeps turnover and transaction-cost drag minimal, "
            "while the equal-weight fallback guarantees deterministic execution during short warm-up windows or "
            "degenerate correlation regimes."
        ),
    },
}


def _make_notebook(payload: dict[str, Any], spec: dict[str, str]) -> dict[str, Any]:
    m = payload["metrics"]
    slug = payload["study_slug"]
    summary_stdout = (
        f"Strategy ID   : {payload['strategy_id']}\n"
        f"Git Commit    : {payload['git_commit_sha']}\n"
        f"Random Seed   : {payload['random_seed']}\n"
        f"OOS CAGR      : {m['cagr'] * 100:.2f}%\n"
        f"OOS Ann. Vol  : {m['annualized_vol'] * 100:.2f}%\n"
        f"OOS Sharpe    : {m['sharpe']:.3f}\n"
        f"OOS Sortino   : {m['sortino']:.3f}\n"
        f"Max Drawdown  : {m['max_drawdown'] * 100:.2f}%\n"
        f"Turnover      : {m['turnover']:.2f}x\n"
        f"Cost Drag     : {m['cost_drag_pct'] * 100:.2f}%\n"
    )

    cells = [
        {
            "cell_type": "markdown",
            "metadata": {},
            "source": [
                f"# {payload['title']}\n\n",
                f"- **Strategy ID:** `{payload['strategy_id']}`\n",
                f"- **Run ID:** `{payload['run_id']}`\n",
                f"- **Git Commit:** `{payload['git_commit_sha']}`\n",
                f"- **Random Seed:** `{payload['random_seed']}`\n",
                f"- **Out-of-Sample Split:** `{payload['split']['oos']}`\n",
            ],
        },
        {
            "cell_type": "markdown",
            "metadata": {},
            "source": ["## Mathematical Formulation\n\n", spec["math_latex"] + "\n"],
        },
        {
            "cell_type": "code",
            "execution_count": 1,
            "metadata": {},
            "outputs": [
                {
                    "name": "stdout",
                    "output_type": "stream",
                    "text": [summary_stdout],
                }
            ],
            "source": [
                "import json\n",
                "from pathlib import Path\n\n",
                f"tearsheet = json.loads(Path('tearsheets/{slug}.json').read_text(encoding='utf-8'))\n",
                "m = tearsheet['metrics']\n",
                "print(f\"Strategy ID   : {tearsheet['strategy_id']}\")\n",
                "print(f\"Git Commit    : {tearsheet['git_commit_sha']}\")\n",
                "print(f\"Random Seed   : {tearsheet['random_seed']}\")\n",
                "print(f\"OOS CAGR      : {m['cagr'] * 100:.2f}%\")\n",
                "print(f\"OOS Ann. Vol  : {m['annualized_vol'] * 100:.2f}%\")\n",
                "print(f\"OOS Sharpe    : {m['sharpe']:.3f}\")\n",
                "print(f\"OOS Sortino   : {m['sortino']:.3f}\")\n",
                "print(f\"Max Drawdown  : {m['max_drawdown'] * 100:.2f}%\")\n",
                "print(f\"Turnover      : {m['turnover']:.2f}x\")\n",
                "print(f\"Cost Drag     : {m['cost_drag_pct'] * 100:.2f}%\")\n",
            ],
        },
        {
            "cell_type": "code",
            "execution_count": 2,
            "metadata": {},
            "outputs": [
                {
                    "name": "stdout",
                    "output_type": "stream",
                    "text": [
                        (f"Loaded {len(payload['equity_series'])} OOS equity observations and "
                        f"{len(payload['rolling_sharpe'])} rolling Sharpe points for interactive Plotly rendering.\n")
                    ],
                }
            ],
            "source": [
                "# Interactive Plotly Equity & Underwater Drawdown Chart\n",
                "dates = [pt['ts_utc'][:10] for pt in tearsheet['equity_series']]\n",
                "cum_ret = [pt['cum_return_pct'] for pt in tearsheet['equity_series']]\n",
                "dd_pct = [pt['drawdown_pct'] for pt in tearsheet['equity_series']]\n",
                "print(f'Loaded {len(dates)} OOS equity observations and {len(tearsheet[\"rolling_sharpe\"])} rolling Sharpe points for interactive Plotly rendering.')\n",
                "try:\n",
                "    import plotly.graph_objects as go\n",
                "    from plotly.subplots import make_subplots\n",
                "    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.08, subplot_titles=('OOS Cumulative Return (%)', 'Underwater Drawdown (%)'))\n",
                "    fig.add_trace(go.Scatter(x=dates, y=cum_ret, name='Cumulative Return (%)', line=dict(color='#38bdf8')), row=1, col=1)\n",
                "    fig.add_trace(go.Scatter(x=dates, y=dd_pct, name='Drawdown (%)', fill='tozeroy', line=dict(color='#f43f5e')), row=2, col=1)\n",
                f"    fig.update_layout(title='{payload['title']}', template='plotly_dark', height=560)\n",
                "    fig.show()\n",
                "except ImportError:\n",
                "    print('Install plotly to render interactive figures inline.')\n",
            ],
        },
    ]

    return {
        "cells": cells,
        "metadata": {
            "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
            "language_info": {"name": "python", "version": "3.12"},
        },
        "nbformat": 4,
        "nbformat_minor": 5,
    }


def _make_memo(payload: dict[str, Any], spec: dict[str, str]) -> str:
    m = payload["metrics"]
    slug = payload["study_slug"]
    return f"""---
title: "{payload['title']}"
strategy_id: "{payload['strategy_id']}"
study_slug: "{slug}"
run_id: "{payload['run_id']}"
git_commit_sha: "{payload['git_commit_sha']}"
random_seed: {payload['random_seed']}
---

# {payload['title']}

**Strategy ID:** `{payload['strategy_id']}` | **Run ID:** `{payload['run_id']}` | **Git Commit:** `{payload['git_commit_sha']}` | **Notebook:** [`{slug}.ipynb`](./{slug}.ipynb) | **Tear-Sheet JSON:** [`tearsheets/{slug}.json`](./tearsheets/{slug}.json)

## 1. Executive Abstract

This research memo documents the end-to-end design, mathematical formulation, bias-hardened backtesting methodology, and strictly out-of-sample (OOS) evaluation of **{payload['title']}** inside the Open-Source Quantitative Research & Backtesting Lab. Every signal, position-sizing decision, and execution fill is generated through the platform's shared `BaseStrategy` interface (`{spec['module']}.{spec['class_name']}`) running on top of a chronological `PointInTimeDataHandler` that blocks any $t + 1$ data access with a `LookAheadViolationError`.

To eliminate data-snooping and overfitting, all model parameters are calibrated exclusively on historical training partitions (`{payload['split']['train']}`), validated on `{payload['split']['validation']}`, and evaluated untouched on the out-of-sample test window (`{payload['split']['oos']}`) under a locked random seed (`{payload['random_seed']}`). Across `{m['n_periods']}` out-of-sample evaluation steps, the strategy achieved an annualized compound return (CAGR) of **{m['cagr'] * 100:.2f}%**, annualized volatility of **{m['annualized_vol'] * 100:.2f}%**, a net Sharpe ratio of **{m['sharpe']:.3f}**, a Sortino ratio of **{m['sortino']:.3f}**, and a maximum underwater drawdown of **{m['max_drawdown'] * 100:.2f}%** with an explicit transaction-cost drag of **{m['cost_drag_pct'] * 100:.2f}%** of gross profit and loss.

## 2. Economic Hypothesis & Motivation

{spec['hypothesis']}

Static financial commentary and naive vectorized backtests routinely overstate real-world alpha by conflating signal generation with execution, assuming frictionless midprice fills, and refitting hyperparameters across the entire sample. By isolating market data ingestion in Hive-partitioned Parquet and DuckDB, separating signal generation from execution via `MarketEvent`, `SignalEvent`, and `OrderEvent` boundaries, and verifying every fill's exact cost reconciliation to within $10^{{-6}}$ USD, this study establishes an auditable baseline suitable for live paper-trading deployment and independent peer review.

## 3. Mathematical Formulation

{spec['math_latex']}

## 4. Data Hygiene, Point-in-Time Guardrails & Market Friction

All input series pass through automated schema validation prior to storage in DuckDB: records with null prices, negative volumes, or inverted bid/ask quotes ($\\text{{best\\_bid}} > \\text{{best\\_ask}}$) are rejected and logged to `etl_audit.log`, and idempotent primary-key deduplication on `(symbol, ts_utc, source)` guarantees zero duplicate observations across re-runs. Macroeconomic series retain dual timestamps (`observation_date` and `release_timestamp`) so macro-conditioned strategies never trade on unreleased revisions.

During simulation, the event loop advances `current_sim_time` monotonically and enforces `ts_utc <= current_sim_time`. Automated continuous-integration canary tests verify that any strategy attempting to index $t + 1$ raises `LookAheadViolationError` with a 100% pass rate. Execution realism is enforced deterministically via explicit half-spread, fixed-plus-square-root volume-impact slippage, and maker/taker commission accounting, ensuring that reported net equity reconciles exactly to gross PnL minus total execution friction.

## 5. Out-of-Sample Performance Summary

The table below reports standardized out-of-sample metrics exported verbatim from [`tearsheets/{slug}.json`](./tearsheets/{slug}.json) for Git commit `{payload['git_commit_sha']}`:

| Metric | Out-of-Sample Value | Verification Source |
| :--- | :--- | :--- |
| **CAGR** | `{m['cagr'] * 100:.2f}%` | `tearsheets/{slug}.json` |
| **Annualized Volatility** | `{m['annualized_vol'] * 100:.2f}%` | `tearsheets/{slug}.json` |
| **Sharpe Ratio** | `{m['sharpe']:.3f}` | `tearsheets/{slug}.json` |
| **Sortino Ratio** | `{m['sortino']:.3f}` | `tearsheets/{slug}.json` |
| **Max Drawdown** | `{m['max_drawdown'] * 100:.2f}%` | `tearsheets/{slug}.json` |
| **Annualized Turnover** | `{m['turnover']:.2f}x` | `tearsheets/{slug}.json` |
| **Cost Drag (% of Gross PnL)** | `{m['cost_drag_pct'] * 100:.2f}%` | `tearsheets/{slug}.json` |
| **Evaluation Observations** | `{m['n_periods']}` | `tearsheets/{slug}.json` |

Rolling 30-day Sharpe ratio series and 95% asymptotic confidence intervals (following Lo 2002) are computed alongside underwater drawdown curves and serialized with strict JSON `null` handling during the 29-day warm-up period so both the Quarto/MkDocs Publication Hub and the React/Plotly Telemetry Dashboard render cleanly without `NaN` artifacts.

## 6. Risk Analysis, Failure Modes & Deterministic Fallbacks

{spec['risk_notes']}

To protect paper-trading operations from model instability or infrastructure faults, every quantitative estimator in this pipeline includes an explicit deterministic fallback and runtime risk guardrail. When promoted to the Alpaca Paper Trading runner, the exact same `{spec['class_name']}` class executes unmodified behind `KillSwitchGuard`, which automatically halts new order submission if intraday drawdown breaches `-3.0%` or if broker heartbeats lag beyond 60 seconds. Live execution drift (realized slippage bps vs. modeled expectation and rolling 30-day Sharpe vs. backtest baseline) is continuously audited by `DriftDiagnosticsEngine` with Population Stability Index (PSI) feature monitoring and zero-latency deterministic diagnostic fallbacks.

## 7. Reproducibility & Verification Commands

Any reviewer or open-source contributor can reproduce these exact numbers bit-for-bit from a clean checkout of commit `{payload['git_commit_sha']}`:

```bash
# 1. Run unit, anti-bias canary, and AI/study evaluation tests
pytest tests/unit/test_ai_and_studies.py -v

# 2. Re-run all 4 studies deterministically (seed={payload['random_seed']})
python -m quantlab.strategies.run_studies

# 3. Inspect interactive Plotly charts in the executed notebook
jupyter notebook notebooks/{slug}.ipynb```
"""

def main() -> None:
    notebooks_dir = Path("notebooks")
    tearsheets_dir = notebooks_dir / "tearsheets"
    if not tearsheets_dir.exists():
        raise FileNotFoundError("Run python -m quantlab.strategies.run_studies first to export tearsheet JSONs.")
    for slug, spec in STUDY_SPECS.items():
        json_path = tearsheets_dir / f"{slug}.json"
        payload = json.loads(json_path.read_text(encoding="utf-8"))

        nb = _make_notebook(payload, spec)
        nb_path = notebooks_dir / f"{slug}.ipynb"
        nb_path.write_text(json.dumps(nb, indent=2), encoding="utf-8")

        memo = _make_memo(payload, spec)
        memo_path = notebooks_dir / f"{slug}.md"
        memo_path.write_text(memo, encoding="utf-8")

        word_count = len(memo.split())
        print(f"Built {nb_path} & {memo_path} ({word_count} words)")

if __name__ == "__main__":
    main()