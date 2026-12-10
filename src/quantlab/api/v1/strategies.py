from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from quantlab.core.security import require_role
from quantlab.services.telemetry_service import TelemetryService, get_telemetry_service

router = APIRouter(prefix="/api/v1/strategies", tags=["strategies"])
STALE_THRESHOLD_SECONDS = 300


class KillSwitchRequest(BaseModel):
    active: bool
    reason: str = Field(..., min_length=3, max_length=240)


class KillSwitchResponse(BaseModel):
    strategy_id: str
    status: Literal["PAPER_ACTIVE", "HALTED"]
    kill_switch_active: bool
    kill_switch_reason: str | None
    updated_at_utc: datetime


@router.get("")
async def list_strategies(svc: TelemetryService = Depends(get_telemetry_service)):
    return {"strategies": svc.list_strategies(stale_after_sec=STALE_THRESHOLD_SECONDS)}


@router.get("/{strategy_id}/telemetry")
async def get_strategy_telemetry(
    strategy_id: str,
    window: Literal["7d", "30d", "90d", "all"] = Query(default="30d"),
    svc: TelemetryService = Depends(get_telemetry_service),
):
    return svc.get_telemetry(
        strategy_id=strategy_id,
        window=window,
        stale_after_sec=STALE_THRESHOLD_SECONDS,
    )


@router.get("/{strategy_id}/trades")
async def get_strategy_trades(
    strategy_id: str,
    limit: int = Query(default=50, ge=1, le=200),
    cursor: str | None = Query(default=None),
    svc: TelemetryService = Depends(get_telemetry_service),
):
    return svc.get_trades(strategy_id=strategy_id, limit=limit, cursor=cursor)


@router.post("/{strategy_id}/kill-switch", response_model=KillSwitchResponse)
async def set_kill_switch(
    strategy_id: str,
    payload: KillSwitchRequest,
    _auth=require_role("operator"),
    svc: TelemetryService = Depends(get_telemetry_service),
):
    updated = svc.set_kill_switch(strategy_id, active=payload.active, reason=payload.reason)
    return KillSwitchResponse(
        strategy_id=strategy_id,
        status="HALTED" if updated.kill_switch_active else "PAPER_ACTIVE",
        kill_switch_active=bool(updated.kill_switch_active),
        kill_switch_reason=updated.kill_switch_reason,
        updated_at_utc=datetime.now(UTC),
    )