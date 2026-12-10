import pytest
from httpx import ASGITransport, AsyncClient

from quantlab.core.config import settings
from quantlab.main import app


@pytest.mark.asyncio
async def test_telemetry_and_rbac_integration(monkeypatch):
    monkeypatch.setattr(settings, "operator_token", "test-operator-secret")
    transport = ASGITransport(app=app)

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        health = await client.get("/api/v1/health")
        assert health.status_code == 200
        assert "X-Request-ID" in health.headers

        strats = await client.get("/api/v1/strategies")
        assert strats.status_code == 200
        body = strats.json()
        assert len(body["strategies"]) == 4
        assert "heartbeat_age_sec" in body["strategies"][0]

        missing = await client.get("/api/v1/strategies/does-not-exist/telemetry")
        assert missing.status_code == 404
        assert missing.headers["content-type"].startswith("application/problem+json")

        trades = await client.get("/api/v1/strategies/pairs-coint-v1/trades?limit=2")
        assert trades.status_code == 200
        if trades.json()["items"]:
            assert "latency_ms" in trades.json()["items"][0]

        unauth = await client.post(
            "/api/v1/strategies/pairs-coint-v1/kill-switch",
            json={"active": True, "reason": "Unauthorized attempt"},
        )
        assert unauth.status_code == 401

        forbidden = await client.post(
            "/api/v1/strategies/pairs-coint-v1/kill-switch",
            headers={"Authorization": "Bearer wrong-token"},
            json={"active": True, "reason": "Wrong token attempt"},
        )
        assert forbidden.status_code == 403

        ok_halt = await client.post(
            "/api/v1/strategies/pairs-coint-v1/kill-switch",
            headers={"Authorization": "Bearer test-operator-secret"},
            json={"active": True, "reason": "Integration test halt"},
        )
        assert ok_halt.status_code == 200
        assert ok_halt.json()["status"] == "HALTED"

        # Reset back to active so local dev state stays clean
        ok_reset = await client.post(
            "/api/v1/strategies/pairs-coint-v1/kill-switch",
            headers={"Authorization": "Bearer test-operator-secret"},
            json={"active": False, "reason": "Integration test reset"},
        )
        assert ok_reset.status_code == 200
        assert ok_reset.json()["status"] == "PAPER_ACTIVE"