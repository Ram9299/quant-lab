from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import duckdb
import httpx
import numpy as np
import polars as pl

L2Source = Literal["binance", "kraken"]
DEPTH_LEVELS = 10


@dataclass(frozen=True)
class L2Snapshot:
    symbol: str
    source: L2Source
    ts_utc: int
    best_bid: float
    best_ask: float
    bid_sizes: list[float]
    bid_prices: list[float]
    ask_sizes: list[float]
    ask_prices: list[float]


@dataclass(frozen=True)
class L2ETLAudit:
    audit_id: str
    source: L2Source
    rows_input: int
    rows_written: int
    rows_rejected: int
    rows_deduplicated: int
    status: Literal["SUCCESS", "PARTIAL", "FAILED"]


def _pad_levels(levels: list[list[str | float]], k: int = DEPTH_LEVELS) -> tuple[list[float], list[float]]:
    """Extract top-k (prices, sizes) as fixed-length float lists."""
    prices: list[float] = []
    sizes: list[float] = []
    for entry in levels[:k]:
        prices.append(float(entry[0]))
        sizes.append(float(entry[1]))
    while len(prices) < k:
        prices.append(0.0)
        sizes.append(0.0)
    return prices, sizes


def fetch_l2_snapshot(
    source: L2Source,
    symbol: str,
    timeout_sec: float = 5.0,
    max_retries: int = 3,
) -> L2Snapshot:
    """Fetch a single top-10 L2 order-book snapshot from Binance or Kraken with exponential backoff."""
    if source == "binance":
        url = "https://api.binance.com/api/v3/depth"
        params = {"symbol": symbol.upper(), "limit": DEPTH_LEVELS}
    elif source == "kraken":
        url = "https://api.kraken.com/0/public/Depth"
        params = {"pair": symbol.upper(), "count": DEPTH_LEVELS}
    else:
        raise ValueError(f"Unsupported L2 source: {source}")

    last_exc: Exception | None = None
    for attempt in range(max_retries):
        try:
            with httpx.Client(timeout=timeout_sec) as client:
                resp = client.get(url, params=params)
                resp.raise_for_status()
                payload = resp.json()

            ts_utc = time.time_ns()
            if source == "binance":
                raw_bids = payload["bids"]
                raw_asks = payload["asks"]
            else:
                if payload.get("error"):
                    raise RuntimeError(f"Kraken API error: {payload['error']}")
                pair_data = next(iter(payload["result"].values()))
                raw_bids = pair_data["bids"]
                raw_asks = pair_data["asks"]

            bid_prices, bid_sizes = _pad_levels(raw_bids, DEPTH_LEVELS)
            ask_prices, ask_sizes = _pad_levels(raw_asks, DEPTH_LEVELS)
            return L2Snapshot(
                symbol=symbol.upper(),
                source=source,
                ts_utc=ts_utc,
                best_bid=bid_prices[0],
                best_ask=ask_prices[0],
                bid_sizes=bid_sizes,
                bid_prices=bid_prices,
                ask_sizes=ask_sizes,
                ask_prices=ask_prices,
            )
        except Exception as exc:
            last_exc = exc
            time.sleep(0.5 * (2**attempt))

    raise RuntimeError(f"Failed to fetch L2 snapshot from {source} for {symbol}: {last_exc}")


def validate_l2_snapshots(snapshots: list[L2Snapshot]) -> tuple[list[L2Snapshot], int]:
    """Reject snapshots with inverted quotes (best_bid > best_ask), non-positive prices, or negative sizes."""
    valid: list[L2Snapshot] = []
    rejected = 0
    for snap in snapshots:
        lengths_ok = (
            len(snap.bid_prices) == DEPTH_LEVELS
            and len(snap.bid_sizes) == DEPTH_LEVELS
            and len(snap.ask_prices) == DEPTH_LEVELS
            and len(snap.ask_sizes) == DEPTH_LEVELS
        )
        prices_ok = snap.best_bid > 0 and snap.best_ask > 0 and snap.best_bid <= snap.best_ask
        sizes_ok = all(s >= 0 for s in snap.bid_sizes) and all(s >= 0 for s in snap.ask_sizes)
        if lengths_ok and prices_ok and sizes_ok:
            valid.append(snap)
        else:
            rejected += 1
    return valid, rejected


def ingest_l2_snapshots(
    snapshots: list[L2Snapshot],
    duckdb_conn: duckdb.DuckDBPyConnection,
    lake_root: Path,
    audit_log_path: Path = Path("etl_audit.log"),
) -> L2ETLAudit:
    """Validate, deduplicate on (symbol, ts_utc, source), write Parquet, and upsert into DuckDB."""
    audit_id = str(uuid.uuid4())
    now_ns = time.time_ns()
    rows_input = len(snapshots)
    source: L2Source = snapshots[0].source if snapshots else "binance"

    valid, rows_rejected = validate_l2_snapshots(snapshots)
    if not valid:
        audit = L2ETLAudit(
            audit_id=audit_id,
            source=source,
            rows_input=rows_input,
            rows_written=0,
            rows_rejected=rows_rejected,
            rows_deduplicated=0,
            status="FAILED" if rows_input > 0 else "SUCCESS",
        )
        with audit_log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(audit.__dict__ | {"ts_utc": now_ns}) + "\n")
        return audit

    # Deduplicate within incoming batch on (symbol, ts_utc, source)
    dedup_map: dict[tuple[str, int, str], L2Snapshot] = {}
    for snap in valid:
        dedup_map[(snap.symbol, snap.ts_utc, snap.source)] = snap
    in_batch_dupes = len(valid) - len(dedup_map)

    records = [s.__dict__ for s in dedup_map.values()]
    batch_df = pl.DataFrame(
        records,
        schema={
            "symbol": pl.String,
            "source": pl.String,
            "ts_utc": pl.Int64,
            "best_bid": pl.Float64,
            "best_ask": pl.Float64,
            "bid_sizes": pl.Array(pl.Float64, DEPTH_LEVELS),
            "bid_prices": pl.Array(pl.Float64, DEPTH_LEVELS),
            "ask_sizes": pl.Array(pl.Float64, DEPTH_LEVELS),
            "ask_prices": pl.Array(pl.Float64, DEPTH_LEVELS),
        },
    )

    duckdb_conn.register("incoming_l2", batch_df.to_arrow())
    new_arrow = duckdb_conn.execute(
        """
        SELECT b.*
        FROM incoming_l2 b
        WHERE NOT EXISTS (
            SELECT 1
            FROM l2_orderbook_snapshots t
            WHERE b.symbol = t.symbol
              AND b.ts_utc = t.ts_utc
              AND b.source = t.source
        )
        """
    ).to_arrow_table()
    duckdb_conn.unregister("incoming_l2")

    new_df = pl.from_arrow(new_arrow)
    cross_run_dupes = batch_df.height - new_df.height
    rows_deduplicated = in_batch_dupes + cross_run_dupes

    if new_df.height > 0:
        for (src, sym), part_df in new_df.group_by(["source", "symbol"]):
            out_dir = lake_root / "l2" / "schema_version=v1" / f"source={src}" / f"symbol={sym}"
            out_dir.mkdir(parents=True, exist_ok=True)
            part_df.write_parquet(out_dir / f"part-{now_ns}-{audit_id[:8]}.parquet", compression="zstd")

        duckdb_conn.register("to_insert_l2", new_df.to_arrow())
        duckdb_conn.execute("INSERT INTO l2_orderbook_snapshots SELECT * FROM to_insert_l2")
        duckdb_conn.unregister("to_insert_l2")

    status: Literal["SUCCESS", "PARTIAL", "FAILED"] = (
        "PARTIAL" if rows_rejected > 0 and new_df.height > 0 else "SUCCESS"
    )
    audit = L2ETLAudit(
        audit_id=audit_id,
        source=source,
        rows_input=rows_input,
        rows_written=new_df.height,
        rows_rejected=rows_rejected,
        rows_deduplicated=rows_deduplicated,
        status=status,
    )
    with audit_log_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(audit.__dict__ | {"ts_utc": now_ns}) + "\n")
    return audit


def generate_synthetic_l2_snapshots(
    symbol: str = "BTCUSDT",
    source: L2Source = "binance",
    n_snapshots: int = 50,
    seed: int = 42,
) -> list[L2Snapshot]:
    """Deterministic offline L2 fixture generator for unit tests and CI."""
    rng = np.random.default_rng(seed)
    base_ts = 1_735_689_600_000_000_000  # 2025-01-01T00:00:00Z in ns
    mid = 95_000.0
    snapshots: list[L2Snapshot] = []

    for i in range(n_snapshots):
        mid += float(rng.normal(0.0, 5.0))
        spread = float(rng.uniform(0.5, 2.0))
        best_bid = round(mid - spread / 2.0, 2)
        best_ask = round(mid + spread / 2.0, 2)
        bid_prices = [round(best_bid - 0.5 * lvl, 2) for lvl in range(DEPTH_LEVELS)]
        ask_prices = [round(best_ask + 0.5 * lvl, 2) for lvl in range(DEPTH_LEVELS)]
        bid_sizes = [round(float(rng.uniform(0.2, 5.0)), 4) for _ in range(DEPTH_LEVELS)]
        ask_sizes = [round(float(rng.uniform(0.2, 5.0)), 4) for _ in range(DEPTH_LEVELS)]
        snapshots.append(
            L2Snapshot(
                symbol=symbol,
                source=source,
                ts_utc=base_ts + i * 1_000_000_000,
                best_bid=best_bid,
                best_ask=best_ask,
                bid_sizes=bid_sizes,
                bid_prices=bid_prices,
                ask_sizes=ask_sizes,
                ask_prices=ask_prices,
            )
        )
    return snapshots