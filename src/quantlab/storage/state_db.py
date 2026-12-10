import time
from pathlib import Path

from sqlalchemy import (
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    create_engine,
    event,
    select,
)
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from quantlab.core.config import settings


class Base(DeclarativeBase):
    pass


class StrategyRow(Base):
    __tablename__ = "strategies"

    strategy_id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    study_number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False, default="BACKTEST_ONLY")
    baseline_run_id: Mapped[str] = mapped_column(String, nullable=False, default="unassigned")
    max_intraday_dd_pct: Mapped[float] = mapped_column(Float, nullable=False, default=3.0)
    heartbeat_timeout_sec: Mapped[int] = mapped_column(Integer, nullable=False, default=60)
    kill_switch_active: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    kill_switch_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at_utc: Mapped[int] = mapped_column(Integer, nullable=False)

    __table_args__ = (
        CheckConstraint(
            "status IN ('BACKTEST_ONLY', 'PAPER_ACTIVE', 'HALTED')",
            name="ck_strategies_status",
        ),
    )


class PaperOrderRow(Base):
    __tablename__ = "paper_orders"

    order_id: Mapped[str] = mapped_column(String, primary_key=True)
    broker_order_id: Mapped[str | None] = mapped_column(String, unique=True, nullable=True)
    strategy_id: Mapped[str] = mapped_column(
        String, ForeignKey("strategies.strategy_id"), nullable=False
    )
    symbol: Mapped[str] = mapped_column(String, nullable=False)
    side: Mapped[str] = mapped_column(String, nullable=False)
    qty: Mapped[float] = mapped_column(Float, nullable=False)
    order_type: Mapped[str] = mapped_column(String, nullable=False)
    signal_price: Mapped[float] = mapped_column(Float, nullable=False)
    expected_slip_bps: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    status: Mapped[str] = mapped_column(String, nullable=False)
    submitted_at_utc: Mapped[int] = mapped_column(Integer, nullable=False)
    acked_at_utc: Mapped[int | None] = mapped_column(Integer, nullable=True)

    __table_args__ = (
        CheckConstraint("side IN ('BUY', 'SELL')", name="ck_orders_side"),
        CheckConstraint("qty > 0", name="ck_orders_qty_pos"),
        CheckConstraint("order_type IN ('MARKET', 'LIMIT')", name="ck_orders_type"),
        CheckConstraint(
            "status IN ('SUBMITTED', 'ACKED', 'PARTIAL', 'FILLED', 'REJECTED', 'CANCELED')",
            name="ck_orders_status",
        ),
        Index("idx_paper_orders_strat_time", "strategy_id", "submitted_at_utc"),
    )


class PaperFillRow(Base):
    __tablename__ = "paper_fills"

    fill_id: Mapped[str] = mapped_column(String, primary_key=True)
    order_id: Mapped[str] = mapped_column(
        String, ForeignKey("paper_orders.order_id"), nullable=False
    )
    strategy_id: Mapped[str] = mapped_column(
        String, ForeignKey("strategies.strategy_id"), nullable=False
    )
    symbol: Mapped[str] = mapped_column(String, nullable=False)
    fill_price: Mapped[float] = mapped_column(Float, nullable=False)
    fill_qty: Mapped[float] = mapped_column(Float, nullable=False)
    spread_cost: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    slippage_cost: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    commission_cost: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    realized_slip_bps: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    filled_at_utc: Mapped[int] = mapped_column(Integer, nullable=False)

    __table_args__ = (Index("idx_paper_fills_strat_time", "strategy_id", "filled_at_utc"),)


class TelemetrySnapshotRow(Base):
    __tablename__ = "telemetry_snapshots"

    snapshot_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    strategy_id: Mapped[str] = mapped_column(
        String, ForeignKey("strategies.strategy_id"), nullable=False
    )
    ts_utc: Mapped[int] = mapped_column(Integer, nullable=False)
    equity_usd: Mapped[float] = mapped_column(Float, nullable=False)
    gross_pnl_usd: Mapped[float] = mapped_column(Float, nullable=False)
    net_pnl_usd: Mapped[float] = mapped_column(Float, nullable=False)
    intraday_dd_pct: Mapped[float] = mapped_column(Float, nullable=False)
    underwater_dd_pct: Mapped[float] = mapped_column(Float, nullable=False)
    rolling_30d_sharpe: Mapped[float | None] = mapped_column(Float, nullable=True)
    sharpe_ci_low: Mapped[float | None] = mapped_column(Float, nullable=True)
    sharpe_ci_high: Mapped[float | None] = mapped_column(Float, nullable=True)

    __table_args__ = (
        UniqueConstraint("strategy_id", "ts_utc", name="uq_telemetry_strat_ts"),
        Index("idx_telemetry_strat_ts", "strategy_id", "ts_utc"),
    )


class WorkerHeartbeatRow(Base):
    __tablename__ = "worker_heartbeats"

    strategy_id: Mapped[str] = mapped_column(
        String, ForeignKey("strategies.strategy_id"), primary_key=True
    )
    last_heartbeat_utc: Mapped[int] = mapped_column(Integer, nullable=False)
    broker_connected: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)


def _enable_sqlite_wal(dbapi_conn, _connection_record) -> None:
    cursor = dbapi_conn.cursor()
    cursor.execute("PRAGMA journal_mode=WAL;")
    cursor.execute("PRAGMA synchronous=NORMAL;")
    cursor.execute("PRAGMA foreign_keys=ON;")
    cursor.close()


def create_state_engine(db_url: str | None = None) -> Engine:
    url = db_url or settings.state_db_url
    if url.startswith("sqlite:///"):
        db_file = Path(url.removeprefix("sqlite:///"))
        if str(db_file) != ":memory:":
            db_file.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(url, future=True, connect_args={"check_same_thread": False})
    if url.startswith("sqlite"):
        event.listen(engine, "connect", _enable_sqlite_wal)
    return engine


def init_state_db(engine: Engine | None = None) -> Engine:
    eng = engine or create_state_engine()
    Base.metadata.create_all(eng)
    seed_default_strategies(eng)
    return eng


def get_session_factory(engine: Engine | None = None) -> sessionmaker[Session]:
    eng = engine or create_state_engine()
    return sessionmaker(bind=eng, expire_on_commit=False, future=True)


DEFAULT_STRATEGIES = [
    ("pairs-coint-v1", "Study 1: Cointegrated Equities Pairs", 1),
    ("vol-hmm-v1", "Study 2: Volatility Regimes (GARCH vs HMM)", 2),
    ("l2-ofi-v1", "Study 3: L2 Order-Book Imbalance Drift", 3),
    ("hrp-alloc-v1", "Study 4: Hierarchical Risk Parity Allocation", 4),
]


def seed_default_strategies(engine: Engine) -> None:
    now_ns = time.time_ns()
    with Session(engine) as session:
        for sid, name, study_num in DEFAULT_STRATEGIES:
            exists = session.execute(
                select(StrategyRow.strategy_id).where(StrategyRow.strategy_id == sid)
            ).first()
            if not exists:
                session.add(
                    StrategyRow(
                        strategy_id=sid,
                        name=name,
                        study_number=study_num,
                        status="BACKTEST_ONLY",
                        baseline_run_id="unassigned",
                        updated_at_utc=now_ns,
                    )
                )
        session.commit()