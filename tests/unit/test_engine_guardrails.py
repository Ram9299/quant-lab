import time

import duckdb
import polars as pl
import pytest

from quantlab.core.config import settings
from quantlab.core.errors import (
    KillSwitchTrippedError,
    LiveBrokerGuardrailError,
    LookAheadViolationError,
)
from quantlab.data.catalog import SCHEMA_DDL
from quantlab.data.validator import validate_l2_quotes, validate_market_bars
from quantlab.engine.events import MarketEvent, OrderEvent
from quantlab.engine.execution import FrictionConfig, SimulatedExecutionHandler
from quantlab.engine.point_in_time import PointInTimeDataHandler
from quantlab.execution.alpaca_paper import AlpacaPaperExecutionHandler
from quantlab.execution.kill_switch import KillSwitchGuard


def test_canary_strategy_blocks_bar_and_macro_lookahead():
    conn = duckdb.connect(":memory:")
    conn.execute(SCHEMA_DDL)
    conn.execute("""
        INSERT INTO market_bars VALUES
            ('SPY', 'yahoo', 'equity', 1000, '1d', 100, 101, 99, 100.5, 1e6, 1.0, 900),
            ('SPY', 'yahoo', 'equity', 2000, '1d', 101, 105, 100, 104.0, 1e6, 1.0, 900);
        INSERT INTO macro_releases VALUES
            ('CPIAUCSL', 'fred', DATE '2024-01-01', 1500, 308.4, 0),
            ('CPIAUCSL', 'fred', DATE '2024-02-01', 2500, 310.3, 0);
    """)
    handler = PointInTimeDataHandler(conn)
    handler.advance_clock(1000)

    assert len(handler.get_bars("SPY", 0, 1000)) == 1
    assert handler.get_latest_macro("CPIAUCSL") is None  # Released at 1500 > 1000

    with pytest.raises(LookAheadViolationError):
        handler.get_bars("SPY", 0, 2000)

    handler.advance_clock(1600)
    macro = handler.get_latest_macro("CPIAUCSL")
    assert macro is not None and macro[2] == pytest.approx(308.4)
    conn.close()


def test_cost_accounting_reconciles_within_1e6_and_is_deterministic():
    cfg = FrictionConfig(spread_bps=2.0, fixed_slip_bps=1.5, impact_coeff=0.1, taker_fee_bps=1.0)
    exec_h = SimulatedExecutionHandler(cfg)
    bar_entry = MarketEvent("AAPL", 1000, 150.0, 151.0, 149.0, 150.0, 1_000_000.0)
    bar_exit = MarketEvent("AAPL", 2000, 155.0, 156.0, 154.0, 155.0, 1_000_000.0)

    ord_entry = OrderEvent("pairs-coint-v1", "AAPL", 1000, "BUY", 100.0, signal_price=150.0)
    ord_exit = OrderEvent("pairs-coint-v1", "AAPL", 2000, "SELL", 100.0, signal_price=155.0)

    f1 = exec_h.execute_order(ord_entry, bar_entry)
    f1_repeat = exec_h.execute_order(ord_entry, bar_entry)
    assert f1 == f1_repeat

    f2 = exec_h.execute_order(ord_exit, bar_exit)
    gross_pnl = (f2.signal_price - f1.signal_price) * 100.0
    total_costs = (
        f1.spread_cost + f1.slippage_cost + f1.commission_cost
        + f2.spread_cost + f2.slippage_cost + f2.commission_cost
    )
    realized_net = (f2.fill_price - f1.fill_price) * 100.0 - (f1.commission_cost + f2.commission_cost)
    assert abs(realized_net - (gross_pnl - total_costs)) < 1e-6


def test_kill_switch_and_live_broker_guardrail(monkeypatch):
    guard = KillSwitchGuard(max_intraday_dd_pct=3.0, heartbeat_timeout_sec=60)
    guard.check_or_trip(intraday_dd_pct=-1.0, last_heartbeat_epoch=time.time())

    with pytest.raises(KillSwitchTrippedError, match="Intraday drawdown"):
        guard.check_or_trip(intraday_dd_pct=-3.1, last_heartbeat_epoch=time.time())

    guard_hb = KillSwitchGuard(max_intraday_dd_pct=3.0, heartbeat_timeout_sec=60)
    with pytest.raises(KillSwitchTrippedError, match="heartbeat stale"):
        guard_hb.check_or_trip(intraday_dd_pct=-0.1, last_heartbeat_epoch=time.time() - 65)

    monkeypatch.setattr(settings, "alpaca_base_url", "https://api.alpaca.markets")
    with pytest.raises(LiveBrokerGuardrailError):
        AlpacaPaperExecutionHandler("pairs-coint-v1", dry_run=True)


def test_etl_validators_reject_invalid_rows():
    bars = pl.DataFrame(
        {
            "symbol": ["SPY", "SPY", "SPY"],
            "source": ["yahoo", "yahoo", "yahoo"],
            "ts_utc": [1000, 2000, 3000],
            "open": [100.0, None, 100.0],
            "high": [101.0, 101.0, 101.0],
            "low": [99.0, 99.0, 99.0],
            "close": [100.5, 100.5, 100.5],
            "volume": [1000.0, 1000.0, -5.0],
        }
    )
    res_bars = validate_market_bars(bars)
    assert res_bars.valid_df.height == 1
    assert res_bars.rejected_count == 2

    l2 = pl.DataFrame(
        {
            "symbol": ["BTCUSDT", "BTCUSDT"],
            "source": ["binance", "binance"],
            "ts_utc": [1000, 2000],
            "best_bid": [50000.0, 50010.0],
            "best_ask": [50001.0, 50005.0],  # Inverted quote
        }
    )
    res_l2 = validate_l2_quotes(l2)
    assert res_l2.valid_df.height == 1
    assert res_l2.rejected_count == 1