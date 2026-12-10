from pathlib import Path

import polars as pl
import typer

from quantlab.core.config import settings
from quantlab.data.catalog import get_duckdb_connection, init_analytical_catalog
from quantlab.data.connectors import (
    fetch_dukascopy_fx_hourly,
    fetch_fred_macro,
    fetch_yahoo_bars,
)
from quantlab.data.validator import append_etl_audit_log, validate_market_bars

app = typer.Typer(help="QuantLab Point-in-Time Market Data ETL CLI")


@app.callback()
def main() -> None:
    """QuantLab ETL command group."""


def _write_partitioned_parquet(df: pl.DataFrame, table: str, source: str) -> Path:
    df_with_year = df.with_columns(
        pl.from_epoch(pl.col("ts_utc"), time_unit="ns").dt.year().alias("year")
    )
    out_root = settings.parquet_lake_dir / table / f"source={source}"
    for (year,), part in df_with_year.group_by(["year"]):
        part_dir = out_root / f"year={year}"
        part_dir.mkdir(parents=True, exist_ok=True)
        part_file = part_dir / "data.parquet"
        clean_part = part.drop("year")
        if part_file.exists():
            existing = pl.read_parquet(part_file)
            merged = pl.concat([existing, clean_part]).unique(
                subset=["symbol", "ts_utc", "source"], keep="last"
            )
            merged.sort(["symbol", "ts_utc"]).write_parquet(part_file)
        else:
            clean_part.sort(["symbol", "ts_utc"]).write_parquet(part_file)
    return out_root


def _count_rows(conn, table: str) -> int:
    rows = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchall()
    return int(rows[0][0]) if rows else 0


@app.command("run")
def run_etl(
    source: str = typer.Option(..., "--source", help="yahoo | fred | dukascopy"),
    symbols: str = typer.Option(..., "--symbols", help="Comma-separated symbols, e.g. SPY,AAPL"),
    start: str = typer.Option(..., "--start", help="Start date YYYY-MM-DD"),
    end: str = typer.Option(..., "--end", help="End date YYYY-MM-DD"),
) -> None:
    init_analytical_catalog()
    symbol_list = [s.strip() for s in symbols.split(",") if s.strip()]
    src = source.lower()

    if src == "fred":
        raw_df = fetch_fred_macro(symbol_list, start, end)
        if raw_df.is_empty():
            typer.echo("No FRED observations returned.")
            return
        conn = get_duckdb_connection()
        try:
            before = _count_rows(conn, "macro_releases")
            conn.register("incoming_macro", raw_df.to_arrow())
            conn.execute("""
                INSERT OR REPLACE INTO macro_releases
                SELECT series_id, source, CAST(observation_date AS DATE),
                       release_timestamp, value, revision_seq
                FROM incoming_macro
            """)
            after = _count_rows(conn, "macro_releases")
        finally:
            conn.close()
        written = after - before
        deduped = raw_df.height - written
        append_etl_audit_log(src, symbol_list, start, end, written, 0, deduped)
        typer.echo(f"FRED ETL complete: written={written}, deduplicated={deduped}")
        return

    if src == "yahoo":
        raw_df = fetch_yahoo_bars(symbol_list, start, end)
    elif src == "dukascopy":
        raw_df = fetch_dukascopy_fx_hourly(symbol_list, start, end)
    else:
        raise typer.BadParameter(f"Unsupported source '{source}'. Use yahoo, fred, or dukascopy.")

    result = validate_market_bars(raw_df)
    if result.valid_df.is_empty():
        append_etl_audit_log(src, symbol_list, start, end, 0, result.rejected_count, 0)
        typer.echo(f"No valid rows to write (rejected={result.rejected_count}).")
        return

    _write_partitioned_parquet(result.valid_df, table="market_bars", source=src)

    conn = get_duckdb_connection()
    try:
        before = _count_rows(conn, "market_bars")
        conn.register("incoming_bars", result.valid_df.to_arrow())
        conn.execute("""
            INSERT OR REPLACE INTO market_bars
            SELECT symbol, source, asset_class, ts_utc, timeframe,
                   open, high, low, close, volume, adj_factor, ingested_at_utc
            FROM incoming_bars
        """)
        after = _count_rows(conn, "market_bars")
    finally:
        conn.close()

    written = after - before
    deduped = result.valid_df.height - written
    append_etl_audit_log(src, symbol_list, start, end, written, result.rejected_count, deduped)
    typer.echo(
        f"{src.upper()} ETL complete: written={written}, "
        f"rejected={result.rejected_count}, deduplicated={deduped}"
    )