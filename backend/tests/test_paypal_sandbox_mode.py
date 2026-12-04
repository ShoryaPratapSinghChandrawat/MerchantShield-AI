"""PAYPAL_MODE=sandbox must fail closed, never silently downgrade to MOCK.

Regression coverage for the confirmed defect where an explicit ``sandbox``
request with missing/incomplete credentials logged a warning and fell back to
the MOCK adapter. These tests fail against that behaviour:

* the facade refuses to construct (PayPalConfigurationError);
* every PayPal-dependent endpoint answers a clean 503 with an actionable
  message and creates no records;
* /api/health and /api/about/methodology report the misconfiguration so the UI
  can explain it;
* ``auto`` and ``mock`` keep their documented behaviour.

No test here touches the network: conftest blocks non-loopback sockets and the
facade is never able to construct a live client in these scenarios.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.core.config import Settings
from app.db.base import get_session_factory
from app.models.action import Action
from app.models.enums import ActionStatus
from app.models.order import Order
from app.services.paypal_service import (
    PayPalConfigurationError,
    PayPalService,
    effective_paypal_mode,
    sandbox_configuration_error,
)


# --------------------------------------------------------------------- helpers
def _sandbox_client(make_client: Callable[..., TestClient], **extra: str) -> TestClient:
    """A demo client that requests Sandbox but has NO credentials."""
    return make_client(demo_mode=True, paypal_mode="sandbox", db_name="sandbox.db", **extra)


# ------------------------------------------------------------- pure mode logic
def test_sandbox_without_credentials_raises_instead_of_mocking() -> None:
    with pytest.raises(PayPalConfigurationError) as excinfo:
        PayPalService(Settings(paypal_mode="sandbox", demo_mode=True))
    message = str(excinfo.value)
    assert "PAYPAL_CLIENT_ID" in message
    assert "PAYPAL_CLIENT_SECRET" in message
    assert "not silently fall back to MOCK" in message


@pytest.mark.parametrize(
    "client_id,client_secret,missing",
    [
        (None, None, "PAYPAL_CLIENT_ID and PAYPAL_CLIENT_SECRET"),
        ("abc", None, "PAYPAL_CLIENT_SECRET"),
        (None, "def", "PAYPAL_CLIENT_ID"),
        ("   ", "def", "PAYPAL_CLIENT_ID"),
        ("abc", "  ", "PAYPAL_CLIENT_SECRET"),
        ("  ", "  ", "PAYPAL_CLIENT_ID and PAYPAL_CLIENT_SECRET"),
    ],
)
def test_incomplete_or_blank_credentials_fail_closed(
    client_id: str | None, client_secret: str | None, missing: str
) -> None:
    settings = Settings(
        paypal_mode="sandbox",
        paypal_client_id=client_id,
        paypal_client_secret=client_secret,
        demo_mode=True,
    )
    error = sandbox_configuration_error(settings)
    assert error is not None
    assert missing in error
    assert effective_paypal_mode(settings) == "misconfigured"
    with pytest.raises(PayPalConfigurationError):
        PayPalService(settings)


def test_sandbox_with_complete_credentials_is_live_sandbox() -> None:
    settings = Settings(
        paypal_mode="sandbox",
        paypal_client_id="abc",
        paypal_client_secret="def",
        demo_mode=True,
    )
    assert sandbox_configuration_error(settings) is None
    assert effective_paypal_mode(settings) == "live-sandbox"
    service = PayPalService(settings)
    assert service.mode == "live-sandbox"
    assert service.source_label == "PAYPAL_SANDBOX"


def test_auto_without_credentials_still_falls_back_to_labelled_mock() -> None:
    """auto is documented to fall back; only the explicit sandbox request fails closed."""
    settings = Settings(paypal_mode="auto", demo_mode=True)
    assert sandbox_configuration_error(settings) is None
    assert effective_paypal_mode(settings) == "mock"
    service = PayPalService(settings)
    assert service.mode == "mock"
    assert service.source_label == "MOCK"


def test_auto_with_blank_credentials_does_not_select_a_broken_live_client() -> None:
    settings = Settings(
        paypal_mode="auto", paypal_client_id="  ", paypal_client_secret="  ", demo_mode=True
    )
    assert settings.has_paypal_credentials is False
    assert effective_paypal_mode(settings) == "mock"
    assert PayPalService(settings).mode == "mock"


def test_mock_mode_never_requires_credentials() -> None:
    settings = Settings(paypal_mode="mock", demo_mode=True)
    assert sandbox_configuration_error(settings) is None
    assert effective_paypal_mode(settings) == "mock"
    assert PayPalService(settings).mode == "mock"


# ----------------------------------------------------------------- API surface
def test_checkout_returns_503_and_creates_no_order(make_client: Callable[..., TestClient]) -> None:
    client = _sandbox_client(make_client)
    before = client.get("/api/orders").json()["count"]

    response = client.post("/api/store/checkout", json={"product_id": "P-200"})

    assert response.status_code == 503, response.text
    detail = response.json()["detail"]
    assert "PAYPAL_MODE=sandbox" in detail
    assert "PAYPAL_CLIENT_ID" in detail
    # No MOCK order was silently created.
    assert client.get("/api/orders").json()["count"] == before
    session = get_session_factory()()
    try:
        mock_orders = session.scalar(
            select(func.count()).select_from(Order).where(Order.source == "MOCK")
        )
        assert mock_orders == 0
    finally:
        session.close()


def test_execute_returns_503_and_leaves_action_approved(make_client: Callable[..., TestClient]) -> None:
    client = _sandbox_client(make_client)
    proposed = client.post(
        "/api/orders/1/propose-action",
        json={
            "type": "ADD_TRACKING",
            "payload": {"tracking_number": "1Z999AA10123456784", "carrier": "UPS"},
            "rationale": "test",
        },
    )
    assert proposed.status_code in (200, 201), proposed.text
    action_id = proposed.json()["id"]
    assert client.post(f"/api/actions/{action_id}/approve").status_code == 200

    response = client.post(f"/api/actions/{action_id}/execute")

    assert response.status_code == 503, response.text
    assert "PAYPAL_MODE=sandbox" in response.json()["detail"]
    # Human approval is preserved; nothing was executed or claimed.
    action = client.get(f"/api/actions/{action_id}").json()
    assert action["status"] == "APPROVED"


def test_reconcile_returns_503_and_unknown_stays_unknown(make_client: Callable[..., TestClient]) -> None:
    client = _sandbox_client(make_client)
    session = get_session_factory()()
    try:
        action = Action(
            order_id=1,
            type="ADD_TRACKING",
            status=ActionStatus.UNKNOWN.value,
            payload={"tracking_number": "1Z999AA10123456784", "carrier": "UPS"},
            source="SIMULATED",
            is_demo=True,
        )
        session.add(action)
        session.commit()
        action_id = action.id
    finally:
        session.close()

    response = client.post(f"/api/actions/{action_id}/reconcile", json={})

    assert response.status_code == 503, response.text
    # An ambiguous outcome must remain unresolved until reconciliation succeeds.
    assert client.get(f"/api/actions/{action_id}").json()["status"] == "UNKNOWN"


def test_run_story_returns_503(make_client: Callable[..., TestClient]) -> None:
    client = _sandbox_client(make_client)
    response = client.post("/api/demo/run-story")
    assert response.status_code == 503, response.text
    assert "PAYPAL_MODE=sandbox" in response.json()["detail"]


def test_health_reports_the_misconfiguration_without_secrets(make_client: Callable[..., TestClient]) -> None:
    client = _sandbox_client(make_client)
    body = client.get("/api/health").json()

    assert body["status"] == "ok"
    assert body["paypal_mode"] == "sandbox"
    assert body["paypal_effective_mode"] == "misconfigured"
    assert body["paypal_credentials_present"] is False
    assert body["paypal_configuration_error"] is not None
    assert "PAYPAL_CLIENT_ID" in body["paypal_configuration_error"]


def test_methodology_reports_misconfigured_paypal(make_client: Callable[..., TestClient]) -> None:
    client = _sandbox_client(make_client)
    response = client.get("/api/about/methodology")
    assert response.status_code == 200, response.text
    paypal = response.json()["paypal"]
    assert paypal["mode"] == "misconfigured"
    assert paypal["source_label"] is None
    assert paypal["error"] is not None
    assert "PAYPAL_MODE=sandbox" in paypal["error"]


def test_healthy_mock_client_reports_no_configuration_error(make_client: Callable[..., TestClient]) -> None:
    client = make_client(demo_mode=True, paypal_mode="mock", db_name="mock-ok.db")
    body = client.get("/api/health").json()
    assert body["paypal_effective_mode"] == "mock"
    assert body["paypal_configuration_error"] is None
