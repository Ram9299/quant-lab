import lzma
import struct
import time
from datetime import datetime, timedelta, timezone
import httpx
import polars as pl
import yfinance as yf
from quantlab.core.config import settings


def _now_ns() -> int:
    return time.time_ns()


def _http_get_with_backoff(url: str, params: dict | None = None, max_retries: int = 3) -> httpx.Response:
    for attempt in range(max_retries):
        resp = httpx.get(url, params=params, timeout=20.0)
        if resp.status_code == 200:
            return resp
        if resp.status_code in {429, 500, 502, 503, 504} and attempt < max_retries - 1:
            time.sleep(2**attempt)
            continue
        resp.raise_for_status()
    raise RuntimeError(f"Exhausted retries for {url}")


def fetch_yahoo_bars(symbols: list[str], start: str, end: str) -> pl.DataFrame:
    ingested_ns = _now_ns()
    frames: list[pl.DataFrame] = []

    for sym in symbols:
        pdf = yf.download(sym, start=start, end=end, progress=False, auto_adjust=False)
        if pdf is None or pdf.empty:
            continue
        # Flatten MultiIndex columns returned by yfinance >= 0.2.48
        if hasattr(pdf.columns, "levels"):
            pdf.columns = [c[0] if isinstance(c, tuple) else c for c in pdf.columns]
        pdf = pdf.reset_index()
        date_col = "Date" if "Date" in pdf.columns else "Datetime"

        rows = []
        for row in pdf.itertuples(index=False):
            dt = getattr(row, date_col).to_pydatetime()
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            ts_ns = int(dt.astimezone(timezone.utc).timestamp() * 1_000_000_000)
            close_val = float(row.Close)
            adj_close = float(getattr(row, "Adj_Close", close_val) if hasattr(row, "Adj_Close") else close_val)
            adj_factor = (adj_close / close_val) if close_val > 0 else 1.0
            rows.append(
                {
                    "symbol": sym.upper(),
                    "source": "yahoo",
                    "asset_class": "equity",
                    "ts_utc": ts_ns,
                    "timeframe": "1d",
                    "open": float(row.Open),
                    "high": float(row.High),
                    "low": float(row.Low),
                    "close": close_val,
                    "volume": float(row.Volume),
                    "adj_factor": adj_factor,
                    "ingested_at_utc": ingested_ns,
                }
            )
        if rows:
            frames.append(pl.DataFrame(rows))

    return pl.concat(frames) if frames else pl.DataFrame()


def fetch_fred_macro(series_ids: list[str], start: str, end: str) -> pl.DataFrame:
    if not settings.fred_api_key or settings.fred_api_key == "your_fred_api_key_here":
        raise ValueError("Set a valid FRED_API_KEY in .env before running FRED ETL.")

    rows = []
    url = "https://api.stlouisfed.org/fred/series/observations"
    for series_id in series_ids:
        resp = _http_get_with_backoff(
            url,
            params={
                "series_id": series_id.upper(),
                "api_key": settings.fred_api_key,
                "file_type": "json",
                "observation_start": start,
                "observation_end": end,
            },
        )
        for obs in resp.json().get("observations", []):
            if obs.get("value") in {None, "."}:
                continue
            rt_start = datetime.strptime(obs["realtime_start"], "%Y-%m-%d").replace(tzinfo=timezone.utc)
            rows.append(
                {
                    "series_id": series_id.upper(),
                    "source": "fred",
                    "observation_date": obs["date"],
                    "release_timestamp": int(rt_start.timestamp() * 1_000_000_000),
                    "value": float(obs["value"]),
                    "revision_seq": 0,
                }
            )
    return pl.DataFrame(rows) if rows else pl.DataFrame()


def fetch_dukascopy_fx_hourly(symbols: list[str], start: str, end: str) -> pl.DataFrame:
    """Fetch Dukascopy hourly FX bid candles (.bi5 LZMA binary) with UTC ns timestamps."""
    ingested_ns = _now_ns()
    start_dt = datetime.strptime(start, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    end_dt = datetime.strptime(end, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    rows = []

    for sym in symbols:
        pair = sym.upper().replace("/", "")
        point_scale = 1_000.0 if pair.endswith("JPY") else 100_000.0
        cur = start_dt
        while cur <= end_dt:
            # Dukascopy months are 0-indexed (Jan = 00)
            url = (
                f"https://datafeed.dukascopy.com/datafeed/{pair}/"
                f"{cur.year:04d}/{cur.month - 1:02d}/{cur.day:02d}/BID_candles_hour_1.bi5"
            )
            resp = httpx.get(url, timeout=15.0)
            if resp.status_code == 200 and resp.content:
                raw = lzma.decompress(resp.content)
                for offset in range(0, len(raw), 24):
                    sec, o, c, l, h, vol = struct.unpack(">5If", raw[offset : offset + 24])
                    ts_ns = int((cur + timedelta(seconds=sec)).timestamp() * 1_000_000_000)
                    rows.append(
                        {
                            "symbol": pair,
                            "source": "dukascopy",
                            "asset_class": "fx",
                            "ts_utc": ts_ns,
                            "timeframe": "1h",
                            "open": o / point_scale,
                            "high": h / point_scale,
                            "low": l / point_scale,
                            "close": c / point_scale,
                            "volume": float(vol),
                            "adj_factor": 1.0,
                            "ingested_at_utc": ingested_ns,
                        }
                    )
            cur += timedelta(days=1)

    return pl.DataFrame(rows) if rows else pl.DataFrame()