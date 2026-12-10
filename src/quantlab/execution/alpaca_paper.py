import time
import uuid

from sqlalchemy.orm import Session, sessionmaker

from quantlab.core.config import settings
from quantlab.core.errors import KillSwitchTrippedError, LiveBrokerGuardrailError
from quantlab.engine.events import FillEvent, MarketEvent, OrderEvent
from quantlab.execution.kill_switch import KillSwitchGuard
from quantlab.storage.state_db import (
    PaperFillRow,
    PaperOrderRow,
    StrategyRow,
    get_session_factory,
    init_state_db,
)

ALLOWED_PAPER_URL = "https://paper-api.alpaca.markets"


class AlpacaPaperExecutionHandler:
    """Drop-in replacement for SimulatedExecutionHandler targeting Alpaca Paper API only."""

    def __init__(
        self,
        strategy_id: str,
        kill_switch: KillSwitchGuard | None = None,
        session_factory: sessionmaker[Session] | None = None,
        dry_run: bool = False,
    ):
        if settings.alpaca_base_url.rstrip("/") != ALLOWED_PAPER_URL:
            raise LiveBrokerGuardrailError(
                f"Refusing to boot with ALPACA_BASE_URL='{settings.alpaca_base_url}'. "
                f"Only '{ALLOWED_PAPER_URL}' is permitted."
            )

        self.strategy_id = strategy_id
        self.kill_switch = kill_switch or KillSwitchGuard()
        self._session_factory = session_factory or get_session_factory(init_state_db())
        self.dry_run = dry_run
        self._trading_client = None

        if not self.dry_run:
            from alpaca.trading.client import TradingClient

            if not settings.alpaca_api_key or not settings.alpaca_secret_key:
                raise ValueError("ALPACA_API_KEY and ALPACA_SECRET_KEY are required when dry_run=False.")
            self._trading_client = TradingClient(
                api_key=settings.alpaca_api_key,
                secret_key=settings.alpaca_secret_key,
                paper=True,
            )

    def _assert_not_halted_in_db(self) -> None:
        with self._session_factory() as session:
            strat = session.get(StrategyRow, self.strategy_id)
            if strat and strat.kill_switch_active:
                raise KillSwitchTrippedError(
                    strat.kill_switch_reason or "Strategy halted via control-plane kill-switch."
                )

    def _persist_kill_switch_trip(self, reason: str) -> None:
        with self._session_factory() as session:
            strat = session.get(StrategyRow, self.strategy_id)
            if strat:
                strat.kill_switch_active = 1
                strat.kill_switch_reason = reason
                strat.status = "HALTED"
                strat.updated_at_utc = time.time_ns()
                session.commit()

    def execute_order(
        self,
        order: OrderEvent,
        market_bar: MarketEvent,
        intraday_dd_pct: float = 0.0,
        last_heartbeat_epoch: float | None = None,
    ) -> FillEvent | None:
        self._assert_not_halted_in_db()
        try:
            self.kill_switch.check_or_trip(
                intraday_dd_pct=intraday_dd_pct,
                last_heartbeat_epoch=last_heartbeat_epoch or time.time(),
            )
        except KillSwitchTrippedError as exc:
            self._persist_kill_switch_trip(exc.detail)
            raise

        order_id = str(uuid.uuid4())
        submitted_ns = time.time_ns()
        signal_price = order.signal_price if order.signal_price > 0 else market_bar.close

        if self.dry_run:
            broker_order_id = f"dry-{order_id[:8]}"
            acked_ns = time.time_ns()
            side_sign = 1.0 if order.side == "BUY" else -1.0
            fill_price = signal_price * (1.0 + side_sign * (2.5 / 10_000.0))
            fill_qty = order.qty
            filled_ns = time.time_ns()
        else:
            from alpaca.trading.enums import OrderSide, TimeInForce
            from alpaca.trading.requests import MarketOrderRequest

            req = MarketOrderRequest(
                symbol=order.symbol,
                qty=order.qty,
                side=OrderSide.BUY if order.side == "BUY" else OrderSide.SELL,
                time_in_force=TimeInForce.DAY,
            )
            submitted = self._trading_client.submit_order(order_data=req)
            broker_order_id = str(submitted.id)
            acked_ns = time.time_ns()
            fill_price = float(submitted.filled_avg_price or signal_price)
            fill_qty = float(submitted.filled_qty or order.qty)
            filled_ns = time.time_ns()

        side_sign = 1.0 if order.side == "BUY" else -1.0
        realized_slip_bps = ((fill_price - signal_price) / max(signal_price, 1e-9)) * 10_000.0 * side_sign
        slippage_cost = abs(fill_price - signal_price) * fill_qty
        fill_id = str(uuid.uuid4())

        with self._session_factory() as session:
            session.add(
                PaperOrderRow(
                    order_id=order_id,
                    broker_order_id=broker_order_id,
                    strategy_id=self.strategy_id,
                    symbol=order.symbol,
                    side=order.side,
                    qty=order.qty,
                    order_type=order.order_type,
                    signal_price=signal_price,
                    expected_slip_bps=order.expected_slip_bps,
                    status="FILLED",
                    submitted_at_utc=submitted_ns,
                    acked_at_utc=acked_ns,
                )
            )
            session.flush()
            session.add(
                PaperFillRow(
                    fill_id=fill_id,
                    order_id=order_id,
                    strategy_id=self.strategy_id,
                    symbol=order.symbol,
                    fill_price=fill_price,
                    fill_qty=fill_qty,
                    spread_cost=0.0,
                    slippage_cost=slippage_cost,
                    commission_cost=0.0,
                    realized_slip_bps=realized_slip_bps,
                    filled_at_utc=filled_ns,
                )
            )
            session.commit()

        return FillEvent(
            strategy_id=self.strategy_id,
            symbol=order.symbol,
            side=order.side,
            qty=fill_qty,
            signal_price=signal_price,
            fill_price=fill_price,
            spread_cost=0.0,
            slippage_cost=slippage_cost,
            commission_cost=0.0,
            ts_utc=filled_ns,
        )