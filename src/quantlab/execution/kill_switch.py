import time

from quantlab.core.errors import KillSwitchTrippedError


class KillSwitchGuard:
    """Halts order submission on intraday drawdown breach or stale broker heartbeat."""

    def __init__(self, max_intraday_dd_pct: float = 3.0, heartbeat_timeout_sec: int = 60):
        self.max_intraday_dd_pct = abs(max_intraday_dd_pct)
        self.heartbeat_timeout_sec = heartbeat_timeout_sec
        self.tripped: bool = False
        self.reason: str | None = None

    def check_or_trip(self, intraday_dd_pct: float, last_heartbeat_epoch: float) -> None:
        if self.tripped:
            raise KillSwitchTrippedError(self.reason or "Kill-switch already active.")

        if intraday_dd_pct <= -self.max_intraday_dd_pct:
            self.tripped = True
            self.reason = (
                f"Intraday drawdown {intraday_dd_pct:.2f}% breached limit "
                f"-{self.max_intraday_dd_pct:.2f}%."
            )
            raise KillSwitchTrippedError(self.reason)

        heartbeat_age = time.time() - last_heartbeat_epoch
        if heartbeat_age > self.heartbeat_timeout_sec:
            self.tripped = True
            self.reason = (
                f"Broker heartbeat stale for {heartbeat_age:.1f}s "
                f"(limit {self.heartbeat_timeout_sec}s)."
            )
            raise KillSwitchTrippedError(self.reason)

    def reset(self) -> None:
        self.tripped = False
        self.reason = None