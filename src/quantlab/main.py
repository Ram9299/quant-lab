import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from quantlab.api.v1.strategies import router as strategies_router
from quantlab.core.config import settings
from quantlab.core.errors import QuantLabError, quantlab_exception_handler
from quantlab.storage.state_db import init_state_db

limiter = Limiter(key_func=get_remote_address, default_limits=["120/minute"])

app = FastAPI(
    title="Open-Source Quant Lab Telemetry API",
    version="1.0.0",
    description="Live paper-trading vs. backtest drift telemetry and control plane.",
)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_exception_handler(QuantLabError, quantlab_exception_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def attach_request_id(request: Request, call_next):
    request.state.request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
    response = await call_next(request)
    response.headers["X-Request-ID"] = request.state.request_id
    return response


@app.get("/api/v1/health", tags=["system"])
async def health():
    init_state_db()
    return {"status": "ok"}


app.include_router(strategies_router)