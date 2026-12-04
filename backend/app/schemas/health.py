"""Health endpoint schema."""

from __future__ import annotations

from pydantic import BaseModel

from app.schemas.common import UtcZDatetime


class HealthResponse(BaseModel):
    """Liveness + the few non-secret facts the frontend needs to render honestly."""

    status: str
    phase: str
    demo_mode: bool
    paypal_mode: str
    paypal_credentials_present: bool
    llm_provider: str = "none"
    server_time: UtcZDatetime
    #: What the PayPal facade will actually do ("live-sandbox" | "mock" |
    #: "misconfigured"), as opposed to the requested ``paypal_mode``. Additive
    #: with a default so older clients keep working.
    paypal_effective_mode: str = "mock"
    #: Non-null when an explicit ``PAYPAL_MODE=sandbox`` request cannot be
    #: honoured (missing/incomplete credentials). The UI shows this verbatim.
    paypal_configuration_error: str | None = None
