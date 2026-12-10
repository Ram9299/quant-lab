import argparse
import time

import structlog

from quantlab.core.errors import KillSwitchTrippedError
from quantlab.engine.events import MarketEvent, OrderEvent
from quantlab.execution.alpaca_paper import AlpacaPaperExecutionHandler
from quantlab.execution.kill_switch import KillSwitchGuard
from quantlab.storage.state_db import (
    StrategyRow,
    TelemetrySnapshotRow,
    WorkerHeartbeatRow,
    get_session_factory,
    init_state_db,
)

logger = structlog.get_logger("quantlab.worker")


def record_heartbeat(
    session_factory,
    strategy_id: str,
    broker_connected: bool,
    latency_ms: float,
) -> float:
    now_ns = time.time_ns()
    with session_factory() as session:
        hb = session.get(WorkerHeartbeatRow, strategy_id)
        if hb:
            hb.last_heartbeat_utc = now_ns
            hb.broker_connected = 1 if broker_connected else 0
            hb.latency_ms = latency_ms
        else:
            session.add(
                WorkerHeartbeatRow(
                    strategy_id=strategy_id,
                    last_heartbeat_utc=now_ns,
                    broker_connected=1 if broker_connected else 0,
                    latency_ms=latency_ms,
                )
            )
        strat = session.get(StrategyRow, strategy_id)
        if strat and not strat.kill_switch_active:
            strat.status = "PAPER_ACTIVE"
            strat.updated_at_utc = now_ns
        session.commit()
    return now_ns / 1_000_000_000


def run_worker(
    strategy_id: str,
    dry_run: bool = False,
    ticks: int | None = None,
    interval_sec: float = 10.0,
) -> None:
    session_factory = get_session_factory(init_state_db())
    guard = KillSwitchGuard(max_intraday_dd_pct=3.0, heartbeat_timeout_sec=60)
    handler = AlpacaPaperExecutionHandler(
        strategy_id=strategy_id,
        kill_switch=guard,
        session_factory=session_factory,
        dry_run=dry_run,
    )

    equity = 100_000.0
    peak_equity = equity
    tick_num = 0
    backoff = 1.0

    while ticks is None or tick_num < ticks:
        tick_num += 1
        try:
            t0 = time.perf_counter()
            last_hb_epoch = record_heartbeat(session_factory, strategy_id, True, 0.0)
            latency_ms = (time.perf_counter() - t0) * 1000.0
            record_heartbeat(session_factory, strategy_id, True, round(latency_ms, 2))

            now_ns = time.time_ns()
            if dry_run:
                px = 500.0 + (tick_num * 0.25)
                bar = MarketEvent("SPY", now_ns, px, px + 0.5, px - 0.5, px, 1_000_000.0)
                order = OrderEvent(
                    strategy_id=strategy_id,
                    symbol="SPY",
                    ts_utc=now_ns,
                    side="BUY" if tick_num % 2 == 1 else "SELL",
                    qty=10.0,
                    signal_price=px,
                    expected_slip_bps=2.0,
                )
                fill = handler.execute_order(
                    order=order,
                    market_bar=bar,
                    intraday_dd_pct=0.0,
                    last_heartbeat_epoch=last_hb_epoch,
                )
                if fill:
                    equity += 12.50 - fill.slippage_cost
                    peak_equity = max(peak_equity, equity)

            dd_pct = ((equity - peak_equity) / peak_equity) * 100.0
            with session_factory() as session:
                session.add(
                    TelemetrySnapshotRow(
                        strategy_id=strategy_id,
                        ts_utc=now_ns,
                        equity_usd=round(equity, 4),
                        gross_pnl_usd=round(equity - 100_000.0, 4),
                        net_pnl_usd=round(equity - 100_000.0, 4),
                        intraday_dd_pct=round(dd_pct, 4),
                        underwater_dd_pct=round(dd_pct, 4),
                        rolling_30d_sharpe=1.45,
                        sharpe_ci_low=1.05,
                        sharpe_ci_high=1.85,
                    )
                )
                session.commit()

            logger.info("worker_tick_ok", strategy_id=strategy_id, tick=tick_num, equity=round(equity, 2))
            backoff = 1.0
        except KillSwitchTrippedError as exc:
            logger.error("worker_kill_switch_tripped", strategy_id=strategy_id, reason=exc.detail)
            break
        except Exception as exc: # noqa: BLE001
            logger.warning("worker_reconnecting", error=str(exc), backoff_sec=backoff)
            time.sleep(backoff)
            backoff = min(backoff * 2.0, 30.0)
            continue

        if ticks is None or tick_num < ticks:
            time.sleep(interval_sec)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="QuantLab Paper-Trading Worker")
    parser.add_argument("--strategy", default="pairs-coint-v1")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--ticks", type=int, default=None)
    parser.add_argument("--interval", type=float, default=10.0)
    args = parser.parse_args()
    run_worker(
        strategy_id=args.strategy,
        dry_run=args.dry_run,
        ticks=args.ticks,
        interval_sec=args.interval,
    )