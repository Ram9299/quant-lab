from abc import ABC, abstractmethod

from quantlab.engine.events import MarketEvent, OrderEvent, SignalEvent


class BaseStrategy(ABC):
    """Standard interface shared identically between backtester and live paper runner."""

    def __init__(self, strategy_id: str, params: dict | None = None):
        self.strategy_id = strategy_id
        self.params = params or {}

    @abstractmethod
    def on_market_event(self, event: MarketEvent) -> None:
        """Update internal rolling state with the latest point-in-time market bar."""

    @abstractmethod
    def generate_signals(self, event: MarketEvent) -> list[SignalEvent]:
        """Produce directional signals using only data with ts_utc <= event.ts_utc."""

    @abstractmethod
    def size_positions(self, signals: list[SignalEvent], equity_usd: float) -> list[OrderEvent]:
        """Convert signals into concrete OrderEvents given current portfolio equity."""