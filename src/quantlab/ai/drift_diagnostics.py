from __future__ import annotations

import asyncio
import hashlib
import json
import re
import time
from typing import Literal, Protocol

import numpy as np
from pydantic import BaseModel, Field

_SENSITIVE_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(r"(?i)(alpaca|fred|binance|kraken|bearer|token|secret|api[_-]?key)[=:\s]+[A-Za-z0-9_\-\.]{8,}"),
        "[REDACTED_SECRET]",
    ),
    (re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[REDACTED_EMAIL]"),
    (re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), "[REDACTED_ID]"),
]


def redact_pii_and_secrets(text: str) -> str:
    """Scrub API keys, bearer tokens, emails, and IDs before any LLM call or log write."""
    cleaned = text
    for pattern, repl in _SENSITIVE_PATTERNS:
        cleaned = pattern.sub(repl, cleaned)
    return cleaned


def compute_psi(expected: np.ndarray, actual: np.ndarray, bins: int = 10) -> float:
    """Compute Population Stability Index (PSI) between reference backtest and live distributions."""
    exp = np.asarray(expected, dtype=np.float64)
    act = np.asarray(actual, dtype=np.float64)
    if exp.size < 10 or act.size < 10:
        return 0.0

    quantiles = np.linspace(0.0, 1.0, bins + 1)
    edges = np.unique(np.quantile(exp, quantiles))
    if edges.size < 3:
        return 0.0

    exp_counts, _ = np.histogram(exp, bins=edges)
    act_counts, _ = np.histogram(act, bins=edges)

    eps = 1e-6
    exp_pct = np.maximum(exp_counts / exp.size, eps)
    act_pct = np.maximum(act_counts / act.size, eps)
    return round(float(np.sum((act_pct - exp_pct) * np.log(act_pct / exp_pct))), 6)


class DriftDiagnosticRequest(BaseModel):
    strategy_id: str
    window: Literal["7d", "30d", "90d", "all"] = "30d"
    is_stale: bool = False
    last_heartbeat_utc: str
    current_drawdown_pct: float
    drawdown_alert_threshold_pct: float = -3.0
    live_30d_sharpe: float | None = None
    backtest_sharpe: float
    mean_expected_bps: float
    mean_realized_bps: float


class DriftDiagnosticResponse(BaseModel):
    strategy_id: str
    severity: Literal["NORMAL", "ELEVATED", "CRITICAL"]
    primary_driver: Literal["SLIPPAGE_DRIFT", "REGIME_SHIFT", "DRAWDOWN_BREACH", "STALE_FEED", "WITHIN_TOLERANCE"]
    summary: str = Field(..., max_length=400)
    cited_metrics: list[str] = Field(..., min_length=1, max_length=6)
    source_engine: Literal["llm_verified", "deterministic_fallback"]
    latency_ms: int = 0
    cache_hit: bool = False


class AsyncJSONLLMClient(Protocol):
    async def generate_json(self, system: str, user: str, temperature: float = 0.0) -> str: ...


SYSTEM_PROMPT = (
    "You are a quantitative risk auditor. Analyze ONLY the JSON telemetry payload provided. "
    "Return strict JSON matching DriftDiagnosticResponse with <= 2 concise sentences. "
    "Never invent numbers or keys absent from the input JSON."
)


def deterministic_drift_fallback(req: DriftDiagnosticRequest) -> DriftDiagnosticResponse:
    """Zero-latency, 100% deterministic diagnostic when LLM is disabled, slow, or ungrounded."""
    if req.is_stale:
        return DriftDiagnosticResponse(
            strategy_id=req.strategy_id,
            severity="CRITICAL",
            primary_driver="STALE_FEED",
            summary="Telemetry feed is stale (>5 minutes since last heartbeat); live drift cannot be verified.",
            cited_metrics=["is_stale", "last_heartbeat_utc"],
            source_engine="deterministic_fallback",
        )
    if req.current_drawdown_pct <= req.drawdown_alert_threshold_pct:
        return DriftDiagnosticResponse(
            strategy_id=req.strategy_id,
            severity="CRITICAL",
            primary_driver="DRAWDOWN_BREACH",
            summary=(
                f"Current drawdown ({req.current_drawdown_pct:.2f}%) breached the "
                f"{req.drawdown_alert_threshold_pct:.2f}% alert threshold."
            ),
            cited_metrics=["current_drawdown_pct", "drawdown_alert_threshold_pct"],
            source_engine="deterministic_fallback",
        )
    if req.mean_realized_bps > req.mean_expected_bps * 1.5 and (req.mean_realized_bps - req.mean_expected_bps) >= 1.5:
        diff = req.mean_realized_bps - req.mean_expected_bps
        return DriftDiagnosticResponse(
            strategy_id=req.strategy_id,
            severity="ELEVATED",
            primary_driver="SLIPPAGE_DRIFT",
            summary=(
                f"Realized slippage ({req.mean_realized_bps:.2f} bps) exceeds modeled expectation "
                f"({req.mean_expected_bps:.2f} bps) by {diff:.2f} bps."
            ),
            cited_metrics=["mean_realized_bps", "mean_expected_bps"],
            source_engine="deterministic_fallback",
        )
    if req.live_30d_sharpe is not None and req.live_30d_sharpe < req.backtest_sharpe - 0.5:
        return DriftDiagnosticResponse(
            strategy_id=req.strategy_id,
            severity="ELEVATED",
            primary_driver="REGIME_SHIFT",
            summary=(
                f"Rolling 30d Sharpe ({req.live_30d_sharpe:.2f}) trails backtest baseline "
                f"({req.backtest_sharpe:.2f}) by more than 0.50."
            ),
            cited_metrics=["live_30d_sharpe", "backtest_sharpe"],
            source_engine="deterministic_fallback",
        )
    return DriftDiagnosticResponse(
        strategy_id=req.strategy_id,
        severity="NORMAL",
        primary_driver="WITHIN_TOLERANCE",
        summary=(
            f"Live execution tracks backtest assumptions (realized slippage {req.mean_realized_bps:.2f} bps "
            f"vs {req.mean_expected_bps:.2f} bps expected)."
        ),
        cited_metrics=["mean_realized_bps", "mean_expected_bps", "current_drawdown_pct"],
        source_engine="deterministic_fallback",
    )


def verify_numeric_grounding(resp: DriftDiagnosticResponse, req: DriftDiagnosticRequest) -> bool:
    """Reject LLM output if cited keys are missing or if any float is absent from the input payload."""
    payload = req.model_dump()
    if not all(k in payload for k in resp.cited_metrics):
        return False

    allowed = {round(abs(float(v)), 2) for v in payload.values() if isinstance(v, (int, float)) and not isinstance(v, bool)}
    extracted = [abs(float(m)) for m in re.findall(r"-?\d+\.\d+", resp.summary)]
    for num in extracted:
        if not any(abs(num - a) <= 0.05 for a in allowed):
            return False
    return True


class DriftDiagnosticsEngine:
    """Tiered diagnostic router with TTL caching, timeout guard, and deterministic fallback."""

    def __init__(
        self,
        llm_client: AsyncJSONLLMClient | None = None,
        timeout_sec: float = 2.5,
        cache_ttl_sec: int = 300,
    ) -> None:
        self._llm = llm_client
        self._timeout_sec = timeout_sec
        self._cache_ttl_sec = cache_ttl_sec
        self._cache: dict[str, tuple[float, DriftDiagnosticResponse]] = {}

    def _cache_key(self, req: DriftDiagnosticRequest) -> str:
        quantized = {
            "id": req.strategy_id,
            "w": req.window,
            "stale": req.is_stale,
            "dd": round(req.current_drawdown_pct, 2),
            "sr": round(req.live_30d_sharpe, 2) if req.live_30d_sharpe is not None else None,
            "slip": round(req.mean_realized_bps, 2),
        }
        return hashlib.sha256(json.dumps(quantized, sort_keys=True).encode("utf-8")).hexdigest()

    async def explain(self, req: DriftDiagnosticRequest) -> DriftDiagnosticResponse:
        t0 = time.perf_counter()
        key = self._cache_key(req)
        now = time.monotonic()

        cached = self._cache.get(key)
        if cached and (now - cached[0]) < self._cache_ttl_sec:
            return cached[1].model_copy(update={"cache_hit": True, "latency_ms": 0})

        # Tier-0 short-circuit: always use deterministic path when LLM absent or feed stale
        if self._llm is None or req.is_stale:
            result = deterministic_drift_fallback(req)
        else:
            safe_payload = redact_pii_and_secrets(req.model_dump_json())
            try:
                raw = await asyncio.wait_for(
                    self._llm.generate_json(system=SYSTEM_PROMPT, user=safe_payload, temperature=0.0),
                    timeout=self._timeout_sec,
                )
                parsed = DriftDiagnosticResponse.model_validate_json(raw)
                if verify_numeric_grounding(parsed, req):
                    result = parsed.model_copy(update={"source_engine": "llm_verified"})
                else:
                    result = deterministic_drift_fallback(req)
            except Exception:
                result = deterministic_drift_fallback(req)

        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        final = result.model_copy(update={"latency_ms": elapsed_ms, "cache_hit": False})
        self._cache[key] = (now, final)
        return final