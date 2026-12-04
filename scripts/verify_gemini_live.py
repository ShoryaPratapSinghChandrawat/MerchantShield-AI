#!/usr/bin/env python3
"""Verify a real Gemini API key, by hand or via the manual CI workflow.

This script is deliberately separate from the test suite (which never touches
the network). It makes ONE live ``generateContent`` call through the app's own
LLM adapter (``app.services.llm``), so a PASS verifies the exact code path the
Disputes page uses - not a bespoke request shape.

Honesty rules enforced here:

* Success is claimed ONLY when a live model response was received. A template
  fallback (bad key, HTTP error, network failure, unparsable reply) is a FAIL,
  never a silent PASS.
* If the model answers but the hallucination guard replaces the draft, that is
  still a live response: the script says so explicitly and records it.
* The API key is never printed, never written to the evidence file, and never
  included in error text. Only the model name, endpoint host, outcome labels
  and the generated draft text are recorded.
* The input facts are a tiny SYNTHETIC packet, labelled as such. This verifies
  connectivity and the guard, not any scientific claim.
* Cost is UNKNOWN (it depends on the owner's Google account plan). At most two
  HTTP attempts are made (the adapter's single retry).

Usage (PowerShell, from the repository root):

    $env:LLM_PROVIDER = "gemini"
    $env:LLM_API_KEY = "your-key"          # never commit this
    .\\.venv\\Scripts\\python.exe scripts\\verify_gemini_live.py

Or add ``LLM_API_KEY`` as a GitHub repository secret and run the manually
gated workflow ``.github/workflows/live-verification.yml`` (Actions tab ->
"Live verification (manual)" -> Run workflow). The key then never appears in
chat, source, or logs (GitHub masks repository secrets).

Exit codes:
    0  a live Gemini response was received (guard status reported separately)
    1  the call failed (the reason says which step)
    2  configuration missing: LLM_PROVIDER must be gemini and LLM_API_KEY set
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "backend"))

from app.core.config import Settings  # noqa: E402
from app.services.llm import (  # noqa: E402
    GEMINI_ENDPOINT,
    LLMClient,
    ORIGIN_AI,
    draft_dispute_response,
)

#: A tiny, explicitly synthetic packet. No real merchant or buyer data.
SYNTHETIC_FACTS: dict[str, Any] = {
    "order_ref": "MS-LIVECHECK",
    "buyer_name": "Synthetic Buyer",
    "item_name": "Synthetic verification item",
    "amount": "1.00",
    "currency": "USD",
    "buyer_claim": "Item not received (synthetic connectivity check)",
    "missing_evidence": ["tracking number"],
}


def _fail(message: str, code: int = 1) -> int:
    print(f"FAIL  {message}")
    _annotate(message, level="error")
    return code


def _annotate(message: str, *, level: str = "notice") -> None:
    """Surface the outcome where CI readers (and the API) can see it.

    In GitHub Actions, ``::error::`` / ``::notice::`` become check-run
    annotations, which are readable through the GitHub API even when the raw
    job logs and artifact blobs are not reachable. The message never contains
    the API key. Outside CI this is a no-op.
    """
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print(f"::{level}::{message}")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        try:
            with open(summary, "a", encoding="utf-8") as handle:
                handle.write(f"- {level.upper()}: {message}\n")
        except OSError:
            pass


#: The documented "list models" endpoint. Used only by --list-models so a valid
#: model name is discovered from the API rather than guessed.
GEMINI_MODELS_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models"


async def _list_models(settings: Settings, transport: httpx.AsyncBaseTransport | None) -> int:
    """Print the models this key can actually use for generateContent.

    Never prints the key. Model names come from the API response, so nothing is
    invented. This is a read-only call.
    """
    try:
        async with httpx.AsyncClient(timeout=20.0, transport=transport) as client:
            response = await client.get(
                GEMINI_MODELS_ENDPOINT, params={"key": settings.llm_api_key or ""}
            )
    except Exception as exc:  # network problems must not crash the diagnostic
        return _fail(f"could not reach the models endpoint ({type(exc).__name__})")
    if response.status_code != 200:
        return _fail(f"could not list models: http-{response.status_code}")
    try:
        data = response.json()
    except ValueError:
        return _fail("models endpoint returned unparsable JSON")
    names = sorted(
        str(m.get("name", "")).removeprefix("models/")
        for m in data.get("models", [])
        if "generateContent" in (m.get("supportedGenerationMethods") or [])
    )
    if not names:
        return _fail("the key lists no models supporting generateContent")
    print("Models available to this key for generateContent:")
    for name in names:
        print(f"  - {name}")
    _annotate("Available Gemini models (generateContent): " + ", ".join(names), level="notice")
    return 0


async def main(
    *,
    transport: httpx.AsyncBaseTransport | None = None,
    evidence_dir: Path | None = None,
    list_only: bool = False,
) -> int:
    settings = Settings()
    if settings.llm_provider != "gemini":
        return _fail(
            "LLM_PROVIDER must be 'gemini' for a live check "
            f"(got {settings.llm_provider!r}). Set LLM_PROVIDER=gemini.",
            code=2,
        )
    if not (settings.llm_api_key or "").strip():
        return _fail(
            "LLM_API_KEY is not set. Provide it via the environment or a GitHub "
            "repository secret; never commit it or paste it into chat.",
            code=2,
        )

    if list_only:
        return await _list_models(settings, transport)

    client = LLMClient(settings=settings, transport=transport)
    model = client.model
    host = GEMINI_ENDPOINT.format(model=model).split("/")[2]
    print(f"==> host    : {host}")
    print(f"==> model   : {model}")
    print("==> key     : (never printed)")
    print("==> input   : SYNTHETIC facts packet (connectivity check only)")
    print("==> cost    : UNKNOWN (depends on the owner's Google account plan)")

    result = await draft_dispute_response(SYNTHETIC_FACTS, client=client)

    live_response = result.origin == ORIGIN_AI or result.guard_triggered
    evidence: dict[str, Any] = {
        "verified_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "provider": "gemini",
        "model": model,
        "endpoint_host": host,
        "http_attempts": client.calls,
        "input_label": "SYNTHETIC",
        "input_facts": SYNTHETIC_FACTS,
        "live_response_received": live_response,
        "response_label": "LIVE" if live_response else "NONE",
        "draft_origin": result.origin,
        "hallucination_guard_triggered": result.guard_triggered,
        "invented_tokens": result.invented,
        "fallback_reason": result.fallback_reason,
        # Generated text only. Never the key, never request URLs (the key is a
        # query parameter), never raw exception text.
        "draft_payload": result.payload,
        "cost": "UNKNOWN",
    }

    out_dir = evidence_dir or (REPO_ROOT / "artifacts" / "phase-6" / "live")
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / "gemini-verification.json"
    out_file.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    print(f"==> evidence: {out_file} (sanitized; key never included)")

    if not live_response:
        return _fail(
            "no live model response; the adapter fell back to the template "
            f"(reason: {result.fallback_reason or 'unknown'}). A fallback is "
            "NOT provider verification. Check the key, model name and quota."
        )

    if result.guard_triggered:
        message = (
            "live Gemini response received, but the hallucination guard "
            f"replaced the draft (invented: {result.invented}). Connectivity is "
            "verified; the guard did its job."
        )
        print(f"PASS  {message}")
    else:
        message = "live Gemini response received and the hallucination guard passed."
        print(f"PASS  {message}")
    print(f"      draft origin: {result.origin} | HTTP attempts: {client.calls}")
    print("      In the app this draft would be labelled 'AI draft' (LIVE provider).")
    _annotate(
        f"Gemini LIVE verification PASS (model={model}, attempts={client.calls}, "
        f"guard_triggered={result.guard_triggered}): {message}",
        level="notice",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main(list_only="--list-models" in sys.argv[1:])))
