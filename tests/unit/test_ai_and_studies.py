from __future__ import annotations

import asyncio
import json
import types
from pathlib import Path

import duckdb
import numpy as np
import pytest

from quantlab.ai.drift_diagnostics import (
    DriftDiagnosticRequest,
    DriftDiagnosticsEngine,
    compute_psi,
    redact_pii_and_secrets,
)
from quantlab.data.l2_connector import (
    L2Snapshot,
    generate_synthetic_l2_snapshots,
    ingest_l2_snapshots,
)
from quantlab.engine.events import MarketEvent
from quantlab.strategies.metrics import compute_rolling_sharpe_with_ci, compute_tear_sheet
from quantlab.strategies.study1_pairs import PairsTradingStrategy
from quantlab.strategies.study1_pairs_math import (
    PairCalibration,
    fit_pair_calibration,
    next_pairs_state,
)
from quantlab.strategies.study2_vol_regimes import (
    VolatilityRegimeStrategy,
    estimate_garch_vol,
    estimate_markov_vol_regime,
)
from quantlab.strategies.study3_microstructure import (
    L2DriftPredictor,
    OrderBookImbalanceStrategy,
    extract_l2_features,
)
from quantlab.strategies.study4_portfolio import (
    PortfolioAllocationStrategy,
    compute_hrp_weights,
    compute_mvo_weights,
)


def test_l2_validation_and_idempotent_dedup(tmp_path: Path) -> None:
    conn = duckdb.connect(":memory:")
    conn.execute(
        """
        CREATE TABLE l2_orderbook_snapshots (
            symbol VARCHAR, source VARCHAR, ts_utc BIGINT,
            best_bid DOUBLE, best_ask DOUBLE,
            bid_sizes DOUBLE[10], bid_prices DOUBLE[10],
            ask_sizes DOUBLE[10], ask_prices DOUBLE[10],
            PRIMARY KEY (symbol, ts_utc, source)
        )
        """
    )
    snaps = generate_synthetic_l2_snapshots(n_snapshots=10, seed=42)
    inverted = L2Snapshot("BTCUSDT", "binance", 999, 105.0, 100.0, [1.0] * 10, [105.0] * 10, [1.0] * 10, [100.0] * 10)

    a1 = ingest_l2_snapshots(snaps + [inverted], conn, tmp_path, tmp_path / "etl_audit.log")
    a2 = ingest_l2_snapshots(snaps, conn, tmp_path, tmp_path / "etl_audit.log")
    assert a1.rows_written == 10
    assert a1.rows_rejected == 1
    assert a2.rows_written == 0
    assert a2.rows_deduplicated == 10


def test_tear_sheet_and_rolling_sharpe() -> None:
    rng = np.random.default_rng(42)
    rets = rng.normal(0.0006, 0.01, 252)
    eq = 100_000.0 * np.concatenate([[1.0], np.cumprod(1.0 + rets)])
    ts = compute_tear_sheet(eq, total_traded_notional=400_000.0, gross_pnl_usd=20_000.0, total_costs_usd=2_000.0)
    sr, lo, hi = compute_rolling_sharpe_with_ci(rets, window=30)
    assert ts.max_drawdown <= 0.0
    assert abs(ts.cost_drag_pct - 0.1) < 1e-6
    assert np.all(lo[29:] <= sr[29:]) and np.all(sr[29:] <= hi[29:])


def test_study1_pairs_cointegration_and_strategy() -> None:
    rng = np.random.default_rng(42)
    log_x = np.cumsum(rng.normal(0.0002, 0.01, 400)) + 4.0
    eps = np.zeros(400)
    for i in range(1, 400):
        eps[i] = 0.85 * eps[i - 1] + rng.normal(0.0, 0.01)
    log_y = 0.5 + 1.05 * log_x + eps

    calib = fit_pair_calibration("KO", "PEP", np.exp(log_y), np.exp(log_x))
    assert calib.is_tradeable and calib.coint_pvalue < 0.05
    assert next_pairs_state("FLAT", -2.5) == "LONG_SPREAD"
    assert next_pairs_state("LONG_SPREAD", -4.5) == "FLAT"

    strat = PairsTradingStrategy(PairCalibration("KO", "PEP", 1.0, 0.0, 0.01, 5.0, 0.0, 0.02, True))
    strat.on_market_event(MarketEvent("PEP", 1000, 100, 101, 99, 100.0, 1e6))
    ev_y = MarketEvent("KO", 1000, 95, 96, 94, 95.0, 1e6)
    strat.on_market_event(ev_y)
    orders = strat.size_positions(strat.generate_signals(ev_y), 100_000.0)
    assert len(orders) == 2 and {o.side for o in orders} == {"BUY", "SELL"}


def test_study2_vol_regimes_and_fallback() -> None:
    rng = np.random.default_rng(42)
    r = np.concatenate([rng.normal(0.0005, 0.007, 150), rng.normal(-0.001, 0.025, 100)])
    g = estimate_garch_vol(r)
    h = estimate_markov_vol_regime(r)
    fb = estimate_markov_vol_regime(r[:20])
    assert g.model_used == "garch_11"
    assert h.model_used == "markov_2state" and h.high_vol_prob > 0.7
    assert fb.model_used == "ewma_fallback"

    strat = VolatilityRegimeStrategy(symbol="SPY", model_type="garch")
    price = 100.0
    for i, ret in enumerate(r[:30]):
        price *= 1.0 + float(ret)
        ev = MarketEvent("SPY", i + 1, price, price, price, price, 1e6)
        strat.on_market_event(ev)
        sigs = strat.generate_signals(ev)
        if sigs:
            orders = strat.size_positions(sigs, 100_000.0)
            assert len(orders) == 1
            break


def test_study3_l2_microstructure_and_fallback() -> None:
    snaps = generate_synthetic_l2_snapshots(n_snapshots=40, seed=42)
    f0 = extract_l2_features(snaps[1], snaps[0])

    unfitted = L2DriftPredictor()
    _, mode_fb = unfitted.predict_drift_bps(f0)
    assert mode_fb == "imbalance_fallback"

    fitted = L2DriftPredictor()
    fitted.fit(snaps[:30], horizon_steps=3)
    _, mode_fit = fitted.predict_drift_bps(f0)
    assert mode_fit == "ridge_l2"

    strat = OrderBookImbalanceStrategy(predictor=fitted, drift_entry_bps=0.01)
    strat.on_l2_snapshot(snaps[31])
    ev = MarketEvent("BTCUSDT", snaps[31].ts_utc, 95000, 95010, 94990, 95000, 10)
    _ = strat.size_positions(strat.generate_signals(ev), 100_000.0)


def test_study4_hrp_mvo_and_fallback() -> None:
    rng = np.random.default_rng(42)
    syms = ["SPY", "QQQ", "TLT", "GLD"]
    base = rng.normal(0.0004, 0.01, 252)
    r = np.column_stack(
        [base, base * 1.1 + rng.normal(0, 0.003, 252), rng.normal(0.0001, 0.005, 252), rng.normal(0.0002, 0.008, 252)]
    )
    hrp = compute_hrp_weights(syms, r)
    mvo = compute_mvo_weights(syms, r)
    fb = compute_hrp_weights(syms, r[:10])
    assert hrp.allocator_used == "hrp" and abs(sum(hrp.weights.values()) - 1.0) < 1e-4
    assert mvo.allocator_used == "mvo_ledoit_wolf" and abs(sum(mvo.weights.values()) - 1.0) < 1e-4
    assert fb.allocator_used == "equal_weight_fallback"

    strat = PortfolioAllocationStrategy(symbols=syms, allocator="hrp", rebalance_every_bars=40)
    prices = 100.0 * np.cumprod(1.0 + r[:45], axis=0)
    rebalanced = False
    for t in range(45):
        for j, sym in enumerate(syms):
            ev = MarketEvent(sym, t + 1, prices[t, j], prices[t, j], prices[t, j], prices[t, j], 1e6)
            strat.on_market_event(ev)
            sigs = strat.generate_signals(ev)
            if sigs:
                orders = strat.size_positions(sigs, 100_000.0)
                assert len(orders) == 4
                rebalanced = True
    assert rebalanced


def test_ai_drift_redaction_psi_hallucination_and_timeout() -> None:
    assert "[REDACTED_SECRET]" in redact_pii_and_secrets("ALPACA_API_KEY=PK1234567890")
    assert "[REDACTED_EMAIL]" in redact_pii_and_secrets("maya@quantlab.dev")

    rng = np.random.default_rng(42)
    assert compute_psi(rng.normal(0, 1, 500), rng.normal(0, 1, 500)) < 0.1
    assert compute_psi(rng.normal(0, 1, 500), rng.normal(1.5, 1, 500)) > 0.25

    req = DriftDiagnosticRequest(
        strategy_id="pairs-coint-v1",
        last_heartbeat_utc="2026-12-10T00:00:00Z",
        current_drawdown_pct=-0.42,
        backtest_sharpe=1.68,
        live_30d_sharpe=1.54,
        mean_expected_bps=2.5,
        mean_realized_bps=5.5,
    )

    # 1. Hallucinated float (99.99) triggers deterministic fallback
    bad_json = json.dumps(
        {
            "strategy_id": "pairs-coint-v1",
            "severity": "NORMAL",
            "primary_driver": "WITHIN_TOLERANCE",
            "summary": "Sharpe jumped to 99.99 today.",
            "cited_metrics": ["backtest_sharpe"],
            "source_engine": "llm_verified",
        }
    )
    bad_llm = types.SimpleNamespace(generate_json=lambda **kw: asyncio.sleep(0, result=bad_json))
    eng = DriftDiagnosticsEngine(llm_client=bad_llm)
    r1 = asyncio.run(eng.explain(req))
    r2 = asyncio.run(eng.explain(req))
    assert r1.source_engine == "deterministic_fallback"
    assert r1.primary_driver == "SLIPPAGE_DRIFT"
    assert r2.cache_hit is True

    # 2. Slow LLM exceeding timeout triggers deterministic fallback
    slow_llm = types.SimpleNamespace(generate_json=lambda **kw: asyncio.sleep(0.5, result=bad_json))
    eng_timeout = DriftDiagnosticsEngine(llm_client=slow_llm, timeout_sec=0.05)
    r3 = asyncio.run(eng_timeout.explain(req))
    assert r3.source_engine == "deterministic_fallback"