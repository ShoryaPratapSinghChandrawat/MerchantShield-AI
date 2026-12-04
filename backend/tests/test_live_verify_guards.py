"""Guards for the owner-gated live-verification scripts.

These tests never touch the network (conftest blocks it; the success paths use
httpx.MockTransport). They prove the scripts:

* refuse to run without configuration (exit 2) instead of pretending to verify;
* claim success ONLY from a live model response, never from a template fallback;
* still report a live response when the hallucination guard replaces the draft;
* never write the API key into the evidence file or stdout.

The scripts live outside the ``app`` package, so they are imported by path
(same pattern as test_mutation_check_tooling.py).
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType

import httpx
import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]


def _load(name: str) -> ModuleType:
    path = REPO_ROOT / "scripts" / name
    spec = importlib.util.spec_from_file_location(f"ms_{name[:-3]}", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def gemini_script() -> ModuleType:
    return _load("verify_gemini_live.py")


@pytest.fixture(scope="module")
def paypal_script() -> ModuleType:
    return _load("verify_paypal_live.py")


@pytest.fixture(autouse=True)
def _clean_llm_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in ("LLM_PROVIDER", "LLM_API_KEY", "LLM_MODEL"):
        monkeypatch.delenv(key, raising=False)


def _gemini_reply(body_text: str) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {"content": {"parts": [{"text": body_text}]}}
                ]
            },
        )

    return httpx.MockTransport(handler)


# --------------------------------------------------------------------- refusal
async def test_gemini_script_refuses_without_a_key(
    gemini_script: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    code = await gemini_script.main(evidence_dir=tmp_path)
    assert code == 2
    assert not (tmp_path / "gemini-verification.json").exists()


async def test_gemini_script_refuses_when_provider_is_none(
    gemini_script: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "none")
    monkeypatch.setenv("LLM_API_KEY", "key-should-never-appear-123")
    code = await gemini_script.main(evidence_dir=tmp_path)
    assert code == 2


async def test_paypal_script_refuses_without_credentials(
    paypal_script: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("PAYPAL_CLIENT_ID", raising=False)
    monkeypatch.delenv("PAYPAL_CLIENT_SECRET", raising=False)
    code = await paypal_script.main()
    assert code == 2


# ----------------------------------------------------------------- live success
async def test_gemini_live_success_writes_sanitized_evidence(
    gemini_script: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("LLM_API_KEY", "key-should-never-appear-123")
    body = json.dumps(
        {
            "body": (
                "Order MS-LIVECHECK for the Synthetic verification item. The buyer "
                "states the item was not received. We are still gathering the "
                "tracking number and will provide it when available."
            ),
            "missing_evidence": ["tracking number"],
            "strategy_note": "Lead with the evidence still being gathered.",
        }
    )
    code = await gemini_script.main(
        transport=_gemini_reply(body), evidence_dir=tmp_path
    )
    assert code == 0

    evidence_file = tmp_path / "gemini-verification.json"
    evidence = json.loads(evidence_file.read_text(encoding="utf-8"))
    assert evidence["live_response_received"] is True
    assert evidence["response_label"] == "LIVE"
    assert evidence["input_label"] == "SYNTHETIC"
    assert evidence["draft_origin"] == "AI draft"
    assert evidence["hallucination_guard_triggered"] is False
    assert evidence["cost"] == "UNKNOWN"

    # The key must never appear in the evidence file or in stdout.
    assert "key-should-never-appear-123" not in evidence_file.read_text(encoding="utf-8")
    assert "key-should-never-appear-123" not in capsys.readouterr().out


async def test_gemini_http_error_is_a_fail_not_a_fallback_pass(
    gemini_script: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("LLM_API_KEY", "key-should-never-appear-123")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, json={"error": {"status": "PERMISSION_DENIED"}})

    code = await gemini_script.main(
        transport=httpx.MockTransport(handler), evidence_dir=tmp_path
    )
    assert code == 1, "a rejected key must FAIL, never pass via the template fallback"
    evidence = json.loads((tmp_path / "gemini-verification.json").read_text(encoding="utf-8"))
    assert evidence["live_response_received"] is False
    assert evidence["response_label"] == "NONE"
    assert evidence["fallback_reason"] == "http-403"
    assert "key-should-never-appear-123" not in json.dumps(evidence)


async def test_gemini_guard_triggered_is_still_a_live_response(
    gemini_script: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("LLM_API_KEY", "key-should-never-appear-123")
    body = json.dumps(
        {
            "body": "The parcel shipped under tracking 1Z999AA10123456784.",
            "missing_evidence": [],
            "strategy_note": "Invented tracking on purpose.",
        }
    )
    code = await gemini_script.main(
        transport=_gemini_reply(body), evidence_dir=tmp_path
    )
    assert code == 0, "a live response that the guard replaced still verifies connectivity"
    evidence = json.loads((tmp_path / "gemini-verification.json").read_text(encoding="utf-8"))
    assert evidence["live_response_received"] is True
    assert evidence["hallucination_guard_triggered"] is True
    assert "1Z999AA10123456784" in evidence["invented_tokens"]
    assert evidence["draft_origin"] == "Template draft"


# ------------------------------------------------------- CI observability
async def test_gemini_failure_emits_ci_annotation_with_reason(
    gemini_script: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """In CI the failure reason must be a check-run annotation (readable via the
    GitHub API), and it must never contain the key."""
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("LLM_API_KEY", "key-should-never-appear-123")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, json={"error": {"status": "PERMISSION_DENIED"}})

    code = await gemini_script.main(
        transport=httpx.MockTransport(handler), evidence_dir=tmp_path
    )
    assert code == 1
    out = capsys.readouterr().out
    assert "::error::" in out
    assert "http-403" in out
    assert "key-should-never-appear-123" not in out


async def test_gemini_success_emits_ci_notice(
    gemini_script: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("LLM_API_KEY", "key-should-never-appear-123")
    body = json.dumps(
        {
            "body": "Order MS-LIVECHECK: we are gathering the tracking number.",
            "missing_evidence": ["tracking number"],
            "strategy_note": "Lead with the evidence still being gathered.",
        }
    )
    code = await gemini_script.main(
        transport=_gemini_reply(body), evidence_dir=tmp_path
    )
    assert code == 0
    out = capsys.readouterr().out
    assert "::notice::" in out
    assert "PASS" in out
    assert "key-should-never-appear-123" not in out


async def test_no_annotation_outside_ci(
    gemini_script: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("LLM_API_KEY", "key-should-never-appear-123")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, json={})

    await gemini_script.main(transport=httpx.MockTransport(handler), evidence_dir=tmp_path)
    out = capsys.readouterr().out
    assert "::error::" not in out


# --------------------------------------------------------- model listing mode
async def test_list_models_reports_api_names_and_never_the_key(
    gemini_script: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """--list-models discovers valid model ids from the API (never guessed),
    makes exactly one read-only call, and never prints the key."""
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("LLM_API_KEY", "key-should-never-appear-123")
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(
            200,
            json={
                "models": [
                    {
                        "name": "models/gemini-example-a",
                        "supportedGenerationMethods": ["generateContent"],
                    },
                    {
                        "name": "models/embedding-only",
                        "supportedGenerationMethods": ["embedContent"],
                    },
                ]
            },
        )

    code = await gemini_script.main(
        transport=httpx.MockTransport(handler), list_only=True
    )
    assert code == 0
    assert len(seen) == 1, "listing must be a single read-only call, no draft call"
    assert seen[0].method == "GET"
    assert seen[0].url.path == "/v1beta/models"
    out = capsys.readouterr().out
    assert "gemini-example-a" in out
    assert "embedding-only" not in out, "only generateContent models are usable"
    assert "::notice::" in out
    assert "key-should-never-appear-123" not in out


async def test_list_models_fails_cleanly_on_http_error(
    gemini_script: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("LLM_API_KEY", "key-should-never-appear-123")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, json={"error": {"status": "PERMISSION_DENIED"}})

    code = await gemini_script.main(
        transport=httpx.MockTransport(handler), list_only=True
    )
    assert code == 1
    out = capsys.readouterr().out
    assert "::error::" in out
    assert "http-403" in out
    assert "key-should-never-appear-123" not in out
