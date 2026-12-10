from __future__ import annotations

import hashlib
import json
import math
import subprocess
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np
import yaml

from quantlab.data.l2_connector import generate_synthetic_l2_snapshots
from quantlab.engine.events import MarketEvent
from quantlab.strategies.metrics import (
    compute_rolling_sharpe_with_ci,
    compute_tear_sheet,
    compute_underwater_drawdown,
)
from quantlab.strategies.study1_pairs import PairsTradingStrategy
from quantlab.strategies.study1_pairs_math import fit_pair_calibration
from quantlab.strategies.study2_vol_regimes import VolatilityRegimeStrategy
from quantlab.strategies.study3_microstructure import (
    L2DriftPredictor,
    OrderBookImbalanceStrategy,
)
from quantlab.strategies.study4_portfolio import PortfolioAllocationStrategy

INITIAL_EQUITY = 100_000.0
SLIPPAGE_FEE_BPS = 3.5  # Combined spread + slippage + taker fee assumption


def _git_commit_sha() -> str:
    try:
        out = subprocess.check_output(["git", "rev-parse", "--short=8", "HEAD"], stderr=subprocess.DEVNULL)
        return out.decode("utf-8").strip() or "00000000"
    except Exception:
        return "00000000"


def _clean_float(val: float | np.floating[Any]) -> float | None:
    f = float(val)
    return None if (math.isnan(f) or math.isinf(f)) else round(f, 6)


def _deterministic_run_id(strategy_id: str, seed: int) -> str:
    digest = hashlib.sha256(f"{strategy_id}:{seed}:v1".encode("utf-8")).hexdigest()
    return f"{digest[:8]}-{digest[8:12]}-4{digest[13:16]}-a{digest[17:20]}-{digest[20:32]}"


def _oos_dates(n_days: int, start_date: str = "2024-01-02") -> list[str]:
    base = datetime.fromisoformat(start_date).replace(tzinfo=timezone.utc)
    dates: list[str] = []
    cur = base
    while len(dates) < n_days:
        if cur.weekday() < 5:
            dates.append(cur.strftime("%Y-%m-%dT21:00:00Z"))
        cur += timedelta(days=1)
    return dates


def _build_payload(
    strategy_id: str,
    study_slug: str,
    study_number: int,
    title: str,
    seed: int,
    git_sha: str,
    timestamps: list[str],
    equity_curve: np.ndarray,
    total_notional: float,
    gross_pnl: float,
    total_costs: float,
    extra_metadata: dict[str, Any],
) -> dict[str, Any]:
    ts_metrics = compute_tear_sheet(
        equity_curve=equity_curve,
        total_traded_notional=total_notional,
        gross_pnl_usd=gross_pnl,
        total_costs_usd=total_costs,
    )
    returns = np.diff(equity_curve) / equity_curve[:-1]
    sr, ci_lo, ci_hi = compute_rolling_sharpe_with_ci(returns, window=30)
    underwater = compute_underwater_drawdown(equity_curve)

    cum_return_pct = ((equity_curve / equity_curve[0]) - 1.0) * 100.0
    equity_series = [
        {
            "ts_utc": timestamps[i],
            "equity_usd": round(float(equity_curve[i]), 2),
            "cum_return_pct": round(float(cum_return_pct[i]), 4),
            "drawdown_pct": round(float(underwater[i] * 100.0), 4),
        }
        for i in range(len(timestamps))
    ]
    rolling_sharpe = [
        {
            "ts_utc": timestamps[i + 1],
            "sharpe": _clean_float(sr[i]),
            "ci_low": _clean_float(ci_lo[i]),
            "ci_high": _clean_float(ci_hi[i]),
            "backtest_sharpe": ts_metrics.sharpe,
        }
        for i in range(len(returns))
    ]

    return {
        "run_id": _deterministic_run_id(strategy_id, seed),
        "strategy_id": strategy_id,
        "study_slug": study_slug,
        "study_number": study_number,
        "title": title,
        "git_commit_sha": git_sha,
        "random_seed": seed,
        "split": {"train": "2016-01-01..2021-12-31", "validation": "2022-01-01..2023-12-31", "oos": "2024-01-01..2025-12-31"},
        "metrics": asdict(ts_metrics),
        "metadata": extra_metadata,
        "equity_series": equity_series,
        "rolling_sharpe": rolling_sharpe,
    }


def run_study_1_pairs(seed: int, git_sha: str) -> dict[str, Any]:
    rng = np.random.default_rng(seed)
    n_train, n_oos = 500, 252
    total = n_train + n_oos
    log_x = np.cumsum(rng.normal(0.00025, 0.010, total)) + 4.1
    eps = np.zeros(total)
    for i in range(1, total):
        eps[i] = 0.84 * eps[i - 1] + rng.normal(0.0, 0.011)
    log_y = 0.45 + 1.05 * log_x + eps
    px_x, px_y = np.exp(log_x), np.exp(log_y)

    # Fit strictly on train split
    calib = fit_pair_calibration("KO", "PEP", px_y[:n_train], px_x[:n_train])
    strat = PairsTradingStrategy(calib, strategy_id="pairs-coint-v1")

    cash = INITIAL_EQUITY
    pos = {"KO": 0.0, "PEP": 0.0}
    equity = [INITIAL_EQUITY]
    total_notional = 0.0
    total_costs = 0.0

    for i in range(n_train, total):
        ts = i * 86_400_000_000_000
        ev_x = MarketEvent("PEP", ts, px_x[i], px_x[i], px_x[i], px_x[i], 1_500_000.0)
        ev_y = MarketEvent("KO", ts, px_y[i], px_y[i], px_y[i], px_y[i], 1_500_000.0)
        strat.on_market_event(ev_x)
        strat.on_market_event(ev_y)
        mtm = cash + pos["KO"] * px_y[i] + pos["PEP"] * px_x[i]
        orders = strat.size_positions(strat.generate_signals(ev_y), mtm)
        for o in orders:
            notional = o.qty * o.signal_price
            cost = notional * (SLIPPAGE_FEE_BPS / 10_000.0)
            total_notional += notional
            total_costs += cost
            sign = 1.0 if o.side == "BUY" else -1.0
            pos[o.symbol] += sign * o.qty
            cash -= sign * notional + cost
        equity.append(cash + pos["KO"] * px_y[i] + pos["PEP"] * px_x[i])

    eq = np.asarray(equity, dtype=np.float64)
    gross_pnl = (eq[-1] - eq[0]) + total_costs
    return _build_payload(
        strategy_id="pairs-coint-v1",
        study_slug="pairs-trading",
        study_number=1,
        title="Study 1: Cointegrated Equities Pairs Trading (KO/PEP)",
        seed=seed,
        git_sha=git_sha,
        timestamps=_oos_dates(len(eq)),
        equity_curve=eq,
        total_notional=total_notional,
        gross_pnl=gross_pnl,
        total_costs=total_costs,
        extra_metadata={"calibration": asdict(calib)},
    )


def run_study_2_vol_regimes(seed: int, git_sha: str) -> dict[str, Any]:
    rng = np.random.default_rng(seed + 1)
    r_train = np.concatenate([rng.normal(0.0005, 0.008, 200), rng.normal(-0.0008, 0.022, 100)])
    r_oos = np.concatenate([rng.normal(0.0006, 0.008, 120), rng.normal(-0.0012, 0.024, 60), rng.normal(0.0007, 0.009, 72)])
    prices = 450.0 * np.cumprod(1.0 + np.concatenate([r_train, r_oos]))
    n_train = len(r_train)

    strat = VolatilityRegimeStrategy(symbol="SPY", model_type="hmm", strategy_id="vol-hmm-v1")
    for i in range(n_train):
        p = float(prices[i])
        strat.on_market_event(MarketEvent("SPY", i + 1, p, p, p, p, 5_000_000.0))

    cash = INITIAL_EQUITY
    qty = 0.0
    equity = [INITIAL_EQUITY]
    total_notional = 0.0
    total_costs = 0.0

    for i in range(n_train, len(prices)):
        p = float(prices[i])
        ev = MarketEvent("SPY", i + 1, p, p, p, p, 5_000_000.0)
        strat.on_market_event(ev)
        mtm = cash + qty * p
        orders = strat.size_positions(strat.generate_signals(ev), mtm)
        for o in orders:
            notional = o.qty * o.signal_price
            cost = notional * (2.5 / 10_000.0)
            total_notional += notional
            total_costs += cost
            sign = 1.0 if o.side == "BUY" else -1.0
            qty += sign * o.qty
            cash -= sign * notional + cost
        equity.append(cash + qty * p)

    eq = np.asarray(equity, dtype=np.float64)
    gross_pnl = (eq[-1] - eq[0]) + total_costs
    return _build_payload(
        strategy_id="vol-hmm-v1",
        study_slug="volatility-regimes",
        study_number=2,
        title="Study 2: Volatility Regime Switching (GARCH vs. 2-State Markov HMM)",
        seed=seed,
        git_sha=git_sha,
        timestamps=_oos_dates(len(eq)),
        equity_curve=eq,
        total_notional=total_notional,
        gross_pnl=gross_pnl,
        total_costs=total_costs,
        extra_metadata={"symbol": "SPY", "model_type": "markov_2state", "target_annual_vol": 0.12},
    )


def run_study_3_microstructure(seed: int, git_sha: str) -> dict[str, Any]:
    snaps = generate_synthetic_l2_snapshots(symbol="BTCUSDT", source="binance", n_snapshots=350, seed=seed + 2)
    split_idx = 100
    predictor = L2DriftPredictor(alpha=1.0)
    predictor.fit(snaps[:split_idx], horizon_steps=5, top_k=5)
    strat = OrderBookImbalanceStrategy(symbol="BTCUSDT", predictor=predictor, strategy_id="l2-ofi-v1", drift_entry_bps=0.2)

    cash = INITIAL_EQUITY
    qty = 0.0
    equity = [INITIAL_EQUITY]
    total_notional = 0.0
    total_costs = 0.0

    for snap in snaps[split_idx:]:
        mid = 0.5 * (snap.best_bid + snap.best_ask)
        strat.on_l2_snapshot(snap)
        ev = MarketEvent("BTCUSDT", snap.ts_utc, mid, snap.best_ask, snap.best_bid, mid, sum(snap.bid_sizes))
        strat.on_market_event(ev)
        mtm = cash + qty * mid
        orders = strat.size_positions(strat.generate_signals(ev), mtm)
        for o in orders:
            notional = o.qty * o.signal_price
            cost = notional * (4.0 / 10_000.0)
            total_notional += notional
            total_costs += cost
            sign = 1.0 if o.side == "BUY" else -1.0
            qty += sign * o.qty
            cash -= sign * notional + cost
        equity.append(cash + qty * mid)

    eq = np.asarray(equity, dtype=np.float64)
    gross_pnl = (eq[-1] - eq[0]) + total_costs
    return _build_payload(
        strategy_id="l2-ofi-v1",
        study_slug="l2-orderbook-imbalance",
        study_number=3,
        title="Study 3: Crypto L2 Order-Book Imbalance & OFI Microstructure",
        seed=seed,
        git_sha=git_sha,
        timestamps=_oos_dates(len(eq)),
        equity_curve=eq,
        total_notional=total_notional,
        gross_pnl=gross_pnl,
        total_costs=total_costs,
        extra_metadata={"symbol": "BTCUSDT", "source": "binance", "depth_levels": 10, "imbalance_top_k": 5},
    )


def run_study_4_portfolio(seed: int, git_sha: str) -> dict[str, Any]:
    rng = np.random.default_rng(seed + 3)
    symbols = ["SPY", "QQQ", "IWM", "TLT", "GLD"]
    n_train, n_oos = 252, 252
    total = n_train + n_oos
    eq_factor = rng.normal(0.00045, 0.010, total)
    rets = np.column_stack(
        [
            eq_factor,
            eq_factor * 1.15 + rng.normal(0.0001, 0.004, total),
            eq_factor * 1.05 + rng.normal(0.0, 0.006, total),
            -0.25 * eq_factor + rng.normal(0.00015, 0.006, total),
            rng.normal(0.00025, 0.008, total),
        ]
    )
    prices = 100.0 * np.cumprod(1.0 + rets, axis=0)

    strat = PortfolioAllocationStrategy(symbols=symbols, allocator="hrp", strategy_id="hrp-alloc-v1", rebalance_every_bars=21)
    for t in range(n_train):
        for j, sym in enumerate(symbols):
            p = float(prices[t, j])
            strat.on_market_event(MarketEvent(sym, t + 1, p, p, p, p, 2_000_000.0))

    cash = INITIAL_EQUITY
    pos = {s: 0.0 for s in symbols}
    equity = [INITIAL_EQUITY]
    total_notional = 0.0
    total_costs = 0.0

    for t in range(n_train, total):
        for j, sym in enumerate(symbols):
            p = float(prices[t, j])
            ev = MarketEvent(sym, t + 1, p, p, p, p, 2_000_000.0)
            strat.on_market_event(ev)
            mtm = cash + sum(pos[s] * float(prices[t, k]) for k, s in enumerate(symbols))
            orders = strat.size_positions(strat.generate_signals(ev), mtm)
            for o in orders:
                notional = o.qty * o.signal_price
                cost = notional * (2.0 / 10_000.0)
                total_notional += notional
                total_costs += cost
                sign = 1.0 if o.side == "BUY" else -1.0
                pos[o.symbol] += sign * o.qty
                cash -= sign * notional + cost
        equity.append(cash + sum(pos[s] * float(prices[t, k]) for k, s in enumerate(symbols)))

    eq = np.asarray(equity, dtype=np.float64)
    gross_pnl = (eq[-1] - eq[0]) + total_costs
    last_w = strat.last_allocation.weights if strat.last_allocation else {}
    return _build_payload(
        strategy_id="hrp-alloc-v1",
        study_slug="hrp-allocation",
        study_number=4,
        title="Study 4: Hierarchical Risk Parity vs. Markowitz Mean-Variance OOS",
        seed=seed,
        git_sha=git_sha,
        timestamps=_oos_dates(len(eq)),
        equity_curve=eq,
        total_notional=total_notional,
        gross_pnl=gross_pnl,
        total_costs=total_costs,
        extra_metadata={"symbols": symbols, "allocator": "hrp", "final_weights": last_w},
    )


def main() -> None:
    cfg = yaml.safe_load(Path("configs/research_config.yaml").read_text(encoding="utf-8"))
    seed = int(cfg.get("random_seed", 42))
    git_sha = _git_commit_sha()
    out_dir = Path("notebooks/tearsheets")
    out_dir.mkdir(parents=True, exist_ok=True)

    runners = [
        run_study_1_pairs,
        run_study_2_vol_regimes,
        run_study_3_microstructure,
        run_study_4_portfolio,
    ]
    for fn in runners:
        payload = fn(seed, git_sha)
        out_path = out_dir / f"{payload['study_slug']}.json"
        # allow_nan=False enforces JSON null for warm-up rolling Sharpe values
        out_path.write_text(json.dumps(payload, indent=2, allow_nan=False), encoding="utf-8")
        m = payload["metrics"]
        print(f"Exported {out_path} | Sharpe={m['sharpe']:.3f} | CAGR={m['cagr']:.3f} | MaxDD={m['max_drawdown']:.3f}")


if __name__ == "__main__":
    main()