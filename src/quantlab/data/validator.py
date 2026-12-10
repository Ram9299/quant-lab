import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import polars as pl
from quantlab.core.config import settings


@dataclass(frozen=True)
class ValidationResult:
    valid_df: pl.DataFrame
    rejected_count: int


def validate_market_bars(df: pl.DataFrame) -> ValidationResult:
    """Reject rows with null/non-positive prices, negative volume, or inverted high/low."""
    if df.is_empty():
        return ValidationResult(valid_df=df, rejected_count=0)

    valid_mask = (
        pl.col("symbol").is_not_null()
        & pl.col("ts_utc").is_not_null()
        & pl.col("open").is_not_null() & (pl.col("open") > 0)
        & pl.col("high").is_not_null() & (pl.col("high") > 0)
        & pl.col("low").is_not_null() & (pl.col("low") > 0)
        & pl.col("close").is_not_null() & (pl.col("close") > 0)
        & pl.col("volume").is_not_null() & (pl.col("volume") >= 0)
        & (pl.col("high") >= pl.col("open"))
        & (pl.col("high") >= pl.col("close"))
        & (pl.col("low") <= pl.col("open"))
        & (pl.col("low") <= pl.col("close"))
        & (pl.col("low") <= pl.col("high"))
    )

    valid_df = df.filter(valid_mask).unique(subset=["symbol", "ts_utc", "source"], keep="last")
    rejected_count = df.height - df.filter(valid_mask).height
    return ValidationResult(valid_df=valid_df, rejected_count=rejected_count)


def validate_l2_quotes(df: pl.DataFrame) -> ValidationResult:
    """Reject L2 snapshots with null prices or inverted bid/ask (best_bid > best_ask)."""
    if df.is_empty():
        return ValidationResult(valid_df=df, rejected_count=0)

    valid_mask = (
        pl.col("best_bid").is_not_null() & (pl.col("best_bid") > 0)
        & pl.col("best_ask").is_not_null() & (pl.col("best_ask") > 0)
        & (pl.col("best_bid") <= pl.col("best_ask"))
    )
    valid_df = df.filter(valid_mask).unique(subset=["symbol", "ts_utc", "source"], keep="last")
    rejected_count = df.height - df.filter(valid_mask).height
    return ValidationResult(valid_df=valid_df, rejected_count=rejected_count)


def append_etl_audit_log(
    source: str,
    symbols: list[str],
    start: str,
    end: str,
    rows_written: int,
    rows_rejected: int,
    rows_deduplicated: int,
    log_path: Path | None = None,
) -> None:
    target = log_path or settings.etl_audit_log_path
    target.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "ts_utc": datetime.now(timezone.utc).isoformat(),
        "source": source,
        "symbols": symbols,
        "start": start,
        "end": end,
        "rows_written": rows_written,
        "rows_rejected": rows_rejected,
        "rows_deduplicated": rows_deduplicated,
    }
    with target.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record) + "\n")