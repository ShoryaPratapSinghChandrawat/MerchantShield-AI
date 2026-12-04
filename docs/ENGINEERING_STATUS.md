# Engineering status — MerchantShield AI quality milestone

This is the **single progress document** for the quality milestone. It records
scope, baseline evidence, finding classifications, the ordered plan, test
evidence, CI status, blocked decisions, and remaining risks. It is updated after
each meaningful milestone. Truth takes precedence over presentation: every
result below states whether it was local, mocked, sandbox, CI, or live.

## 1. Scope and target milestone

- **Repository:** `ShoryaPratapSinghChandrawat/MerchantShield-AI`
- **Base branch:** `main` (base commit `3754c6c1abab0e68d01a4fd630a971a10cdfd8d6`)
- **Working branch:** `arena/90e45926-merchantshield-ai`
  - The owner requested `agent/merchantshield-quality`. This Arena session is
    pinned to the branch above and cannot create or switch branches, so all
    quality work lands here. This branch serves the role of the requested
    quality branch for review.
- **Target milestone (owner's highest priority):**
  1. Fix the PayPal `sandbox` → `MOCK` silent-downgrade defect and verify the
     shipment-safety tests.
  2. Fix and re-run the complete CI workflow.
  3. Replace historical "215-test" claims with an observed current count.
  4. Run the added shipment-safety tests.
  5. Publish screenshots and a live hosted demo (deployment is BLOCKED — see §8).
  6. Complete at least one live PayPal Sandbox or Gemini verification
     (BLOCKED — no credentials; see §8).
- **Out of scope:** architecture rewrites, new providers, Docker/cloud
  provisioning, license/copyright changes, production PayPal, real payments.

## 2. Environment

| Item | Value |
| --- | --- |
| OS | Debian GNU/Linux 12 (bookworm), x86_64 |
| Python | 3.11.2 (`.venv`, pinned `backend/requirements.txt`) |
| Node | 24.23.0 (obtained from `registry.npmjs.org` `node@24` package; matches `.nvmrc` / `engines >=24 <25`) |
| npm | 10.9.8 |
| Playwright | 1.64.1 (pinned in `frontend/package-lock.json`) |
| Browser | Substitute **Chromium 153.0.8010.0** via `MS_CHROMIUM_PATH` (the pinned `cdn.playwright.dev` download host is blocked in this sandbox). Binary from the `@sparticuz/chromium@153.0.0` npm tarball; NSS/NSPR libs from its `al2023` bundle; SwiftShader + fontconfig wired locally. This mirrors the substitute-browser approach the README's historical baseline used. |
| Commit at baseline | `3754c6c1abab0e68d01a4fd630a971a10cdfd8d6` |
| Provider credentials | `PAYPAL_CLIENT_ID`, `PAYPAL_CLIENT_SECRET`, `LLM_API_KEY` all **absent**; no `.env` file. |

## 3. Baseline commands and observed outcomes

All commands run from the repository root unless noted. "Local" = this sandbox.

| # | Exact command | Result | Exit | Classification |
| --- | --- | --- | --- | --- |
| B1 | `cd backend && ../.venv/bin/python -m pytest -o addopts="" --strict-markers --strict-config --tb=no -q` | **216 passed, 1 failed**, 4 warnings | 1 | Local, mocked HTTP only |
| B2 | `cd backend && ../.venv/bin/python -m pytest tests/test_agent_safety.py -v` | **2 passed** | 0 | Local, mocked |
| B3 | `cd frontend && npx tsc --noEmit` (Node 24.23.0) | clean | 0 | Local |
| B4 | `cd frontend && npx vite build` | clean (`dist/` built) | 0 | Local |
| B5 | `cd frontend && npx playwright test` (Node 24, substitute Chromium 153, `MS_ARTIFACT_ENV=baseline-linux`, `CI=true`) | **32 passed** (16 tests × 2 viewports) | 0 | Local, real browser, mock backend |
| B6 | `.venv/bin/python scripts/mutation_check.py --phase 6` | **BASELINE FAILED — the unmutated copy is already red** (refuses to mutate a red suite) | 2 | Local tooling, blocked by B1 |
| B7 | GitHub Actions CI | **NOT RUN at baseline** (no push yet this session) | — | NOT VERIFIED |
| B8 | Live PayPal Sandbox call | **NOT RUN** — no credentials | — | BLOCKED |
| B9 | Live Gemini call | **NOT RUN** — no credentials | — | BLOCKED |

**The one failing backend test (B1):**
`tests/test_demo.py::test_run_story_plays_the_whole_v1_flow` — `assert None` at
`order["order"]["tracking_number"]`. Root cause in §4 F2.

Baseline logs retained this session at `/tmp/baseline_pytest.log`,
`/tmp/baseline_playwright2.log`, `/tmp/baseline_mutation.log`. Playwright
evidence (screenshots, console logs, JSON report) written under
`artifacts/phase-7/baseline-linux/` (gitignored by repository convention).

## 4. Finding classifications

Each prior/observed finding is classified exactly once, with evidence.

| ID | Finding | Classification | Evidence |
| --- | --- | --- | --- |
| F1 | `PAYPAL_MODE=sandbox` with missing/incomplete credentials silently falls back to MOCK (warning log only). Contradicts `.env.example` ("sandbox — require Sandbox; fail loudly rather than silently mocking") and the fail-closed acceptance criterion. | **CONFIRMED** | `backend/app/services/paypal_service.py` `_configure()`: `if s.paypal_mode == "sandbox": logger.warning(... falling back to MOCK ...)` then `self.mode = "mock"`. No test covers sandbox-without-credentials. |
| F2 | Demo story regression: the story's mock-checkout order is `is_demo=False`, so the shipment-safety planner gate refuses the labelled sample tracking; the story ends with no tracking number. | **CONFIRMED** | B1 failure. `store.checkout` sets `is_demo=False`; `agent._is_mock_demo_order` requires `is_demo=True` AND source in {SIMULATED, MOCK}; `demo_story.run_story` never marks its order as demo. |
| F3 | Mutation check cannot run because the baseline suite is red. | **CONFIRMED** | B6 exit 2, "BASELINE FAILED". Downstream of F2. |
| F4 | Historical "215-test recorded baseline" claims are stale; 2 safety tests were added but never counted/run in docs. | **CONFIRMED** | `README.md` L197/L225, `REVIEWER_GUIDE.md` L78/L123, `HANDOFF.md` L34/L36 say "215" + "pending execution". Observed: **217 collected** (216 pass + 1 fail), 22 test files; the 2 safety tests pass (B2). |
| F5 | CI green only claimed for Phase 0 commit `048cdd4`; later phases "NOT VERIFIED IN CI". | **CONFIRMED (stale claim)** | `README.md` verification table. Will be resolved by an actual push + Actions run (§7). |
| F6 | Whitespace-only PayPal credentials count as "present" (`bool(" ")` is True), so `auto` would select a broken live client and `sandbox` would not detect the incomplete config. | **CONFIRMED (edge case)** | `config.has_paypal_credentials` uses `bool(self.paypal_client_id and self.paypal_client_secret)` without stripping. |
| F7 | `auto` mode selects `live-sandbox` on credential presence alone, without confirming OAuth succeeds (MASTER §5 wording: "auto uses live Sandbox only when ... OAuth succeeds"). | **PARTIALLY CONFIRMED — no safety gap** | `_configure` checks presence only. At runtime a failed OAuth/HTTP call returns `FAILED`/`UNKNOWN`; there is **no** runtime downgrade to MOCK and no false `EXECUTED`. Records get `PAYPAL_SANDBOX` only on confirmed success. The fail-closed/no-silent-mock property holds; a startup OAuth probe is intentionally NOT added (the demo must boot with zero credentials and no network). Documented, not changed. |
| F8 | Production PayPal hosts must remain rejected. | **ALREADY FIXED — verified** | `config.validate_paypal_base_url` allowlist; `tests/test_config_guard.py` (12 production hosts rejected, sandbox accepted, `.env` path covered). Re-run green in B1. |
| F9 | Human approval required before consequential actions; UNKNOWN stays unresolved until reconciliation. | **ALREADY FIXED — verified** | `services/actions.py` execute requires APPROVED, conditional claim, UNKNOWN only exits via reconcile; `tests/test_actions.py` green in B1. |
| F10 | Shipment-safety planner tests (added 2026-11-24) unrun. | **ALREADY FIXED — now verified** | B2: 2 passed. Planner gate intact; F2 is the story-side regression, not a planner defect. |
| F11 | Live hosted demo / screenshots not published. | **CONFIRMED (gap)** | No screenshots tracked in repo; no deployment evidence. Deployment BLOCKED (§8); screenshots + local live preview addressed in §5 P4. |
| F12 | License copyright holder is a placeholder. | **BLOCKED — owner decision** | `LICENSE` reads `[COPYRIGHT HOLDER - owner to confirm]`. Not changed (rights are owner decisions). |

## 5. Ordered plan (prioritized)

Priority order: security/correctness → broken core behavior → misleading
claims → test quality/CI → maintainability → docs.

### P1 — PayPal `sandbox` fail-closed (F1, F6) — highest risk
- **Files:** `backend/app/services/paypal_service.py`, `backend/app/api/actions.py`
  (`paypal_dep`), `backend/app/api/about.py`, `backend/app/api/health.py`,
  `backend/app/schemas/health.py`, `backend/app/main.py` (startup ERROR log),
  `backend/app/core/config.py` (strip-aware credential check);
  frontend `types.ts`, `api/client.ts`, `App.tsx`, `pages/About.tsx`.
- **Problem/evidence:** F1 — explicit `sandbox` request downgrades to MOCK.
- **Expected behavior:** `PAYPAL_MODE=sandbox` with missing/blank id or secret
  must NOT mock. The facade raises `PayPalConfigurationError`; the API boundary
  converts it to a clean **503** JSON with an actionable message; `/api/health`
  reports `paypal_effective_mode="misconfigured"` + `paypal_configuration_error`;
  startup logs an ERROR; the UI shows a persistent banner. `auto`/`mock`
  behavior unchanged (auto still falls back to labelled MOCK by design).
- **Acceptance:** sandbox never silently mocks; missing/incomplete creds fail
  safely with clear UI/API output; production hosts still rejected; human
  approval + UNKNOWN semantics untouched.
- **Regression tests (fail without the fix):** new
  `backend/tests/test_paypal_sandbox_mode.py` — constructor raises for
  missing id / missing secret / both / whitespace-only; `auto` still falls back;
  checkout/execute/reconcile/run-story return 503 with the message; health and
  about report the misconfiguration; no MOCK order/action rows are created.
- **Risks/back-compat:** additive health fields (defaults) keep existing clients
  working; `PayPalService(...)` now raises for an invalid sandbox config —
  intentional, covered by tests. No change to mock/auto paths.

### P2 — Demo story shipment-safety regression (F2, F3)
- **File:** `backend/app/services/demo_story.py`.
- **Problem/evidence:** F2 — story order not classified as demo, so the planner
  refuses the labelled sample and the story test fails.
- **Expected behavior:** the story marks its **own MOCK** checkout order
  `is_demo=True, demo_run_id=<run id>` (only when `source==MOCK`), with an audit
  entry. A real `PAYPAL_SANDBOX` story order stays `is_demo=False` and never
  receives the sample. The planner gate is unchanged.
- **Acceptance:** B1 story test green; safety tests still green; reset still
  keeps live rows; mutation baseline unblocked.
- **Regression tests:** story order is demo-labelled and carries the labelled
  sample tracking; a SANDBOX-sourced story order is not marked demo.
- **Risks:** reset now deletes MOCK story orders (they are demo rows) — correct
  per reset semantics; e2e reset test counts dynamically by `is_demo` (verified
  compatible).

### P3 — Truthful test counts and docs (F4, F5)
- Replace every "215" claim with the **observed current count** (final number
  recorded after P1/P2 tests are added). Update `README.md` verification table +
  architecture line, `REVIEWER_GUIDE.md`, `HANDOFF.md`. Confirm `.env.example`
  matches runtime. Keep license/copyright unchanged.

### P4 — CI rerun, screenshots, live preview (F3, F5, F11)
- Re-run mutation check (green baseline) → expect 16/16.
- Push this branch → GitHub Actions runs all three jobs; record URL + status.
- Capture key screenshots into `docs/screenshots/` (tracked, small) and reference
  them. Start the app on `0.0.0.0:8000` as a live preview for the owner.
- **Public deployment is BLOCKED** (owner authorization required); no public
  live-demo claim is made.

### P5 — Independent review handoff
- Provide full diff, this document, test logs, CI URL, commit hash.
- Independent reviewer must be a **fresh session** (this session must not score
  its own implementation). Acceptance checklist is factual; the /10 criteria
  scores are reserved for the independent reviewer.

## 6. Acceptance criteria (owner's milestone)

Tracked here; final PASS/FAIL/BLOCKED recorded in §10 after implementation.

- [ ] `PAYPAL_MODE=sandbox` cannot silently switch to MOCK
- [ ] Missing/incomplete Sandbox credentials fail safely with clear UI/API output
- [ ] Production PayPal hosts remain rejected
- [ ] Human approval required before consequential actions
- [ ] UNKNOWN/ambiguous outcomes stay unresolved until reconciliation
- [ ] Historical test counts replaced with observed current counts
- [ ] Backend, frontend, Playwright, mutation tests, and CI actually run
- [ ] README and `.env` template match runtime configuration
- [ ] Synthetic/mock/Sandbox/generated/unknown states remain distinct
- [ ] Live provider verification evidenced or explicitly NOT RUN/BLOCKED
- [ ] Existing license and copyright notices unchanged
- [ ] A live hosted demo is not claimed without deployment evidence

## 7. Test and CI evidence

Updated as work lands. Baseline in §3. Final observed counts and CI URL are
recorded in §10.

## 8. Blocked decisions and owner prerequisites

| Item | Status | What the owner must do |
| --- | --- | --- |
| Live PayPal Sandbox verification | **BLOCKED — no credentials** | Set `PAYPAL_CLIENT_ID`/`PAYPAL_CLIENT_SECRET` (Sandbox app) outside source/chat, then run `.venv/bin/python scripts/verify_paypal_live.py`. Never paste secrets into chat. |
| Live Gemini verification | **BLOCKED — no credentials** | Set `LLM_PROVIDER=gemini` + `LLM_API_KEY`, then exercise a draft. |
| Public hosted demo deployment | **BLOCKED — deployment authorization** | Owner must authorize a hosting target. A local live preview is provided; no public deployment is claimed. |
| License copyright holder | **BLOCKED — owner decision** | Replace `[COPYRIGHT HOLDER - owner to confirm]` in `LICENSE`. Not changed by this work. |
| Branch name `agent/merchantshield-quality` | **BLOCKED — session constraint** | Arena pins this session to `arena/90e45926-merchantshield-ai`; work lands here. |
| Opening/merging a PR | **PENDING owner approval** | Branch left ready for review; no PR opened or merged without explicit approval. |

## 9. Remaining risks

- Substitute Chromium 153 (not Playwright's exact pinned build) is used locally;
  CI installs the pinned browser, so CI is the authoritative browser evidence.
- `auto` mode does not probe OAuth at startup (F7) — safe, but a misconfigured
  `auto` deployment only discovers credential problems on the first call.
- The audit log is append-only by convention, not tamper-evident (unchanged).
- No exactly-once guarantee for external calls (unchanged, documented).

## 10. Final evidence-based assessment

_Populated after implementation, full test rerun, CI, and diff inspection._
