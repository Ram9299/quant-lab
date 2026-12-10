from fastapi import Request
from fastapi.responses import JSONResponse


class QuantLabError(Exception):
    status_code: int = 500
    error_type: str = "https://quantlab.dev/errors/internal"
    title: str = "Internal Server Error"

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class LookAheadViolationError(QuantLabError):
    status_code = 422
    error_type = "https://quantlab.dev/errors/lookahead-violation"
    title = "Look-Ahead Bias Violation"


class DataValidationError(QuantLabError):
    status_code = 422
    error_type = "https://quantlab.dev/errors/data-validation"
    title = "Market Data Schema Validation Error"


class StrategyNotFoundError(QuantLabError):
    status_code = 404
    error_type = "https://quantlab.dev/errors/strategy-not-found"
    title = "Strategy Not Found"


class KillSwitchTrippedError(QuantLabError):
    status_code = 409
    error_type = "https://quantlab.dev/errors/kill-switch-active"
    title = "Execution Halted by Kill-Switch"


class LiveBrokerGuardrailError(QuantLabError):
    status_code = 403
    error_type = "https://quantlab.dev/errors/live-broker-forbidden"
    title = "Live Real-Money Broker URL Forbidden"


async def quantlab_exception_handler(request: Request, exc: QuantLabError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        media_type="application/problem+json",
        content={
            "type": exc.error_type,
            "title": exc.title,
            "status": exc.status_code,
            "detail": exc.detail,
            "request_id": getattr(request.state, "request_id", None),
        },
    )