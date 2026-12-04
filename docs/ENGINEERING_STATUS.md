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

Final status (evidence in §7, §10):

- [x] **PASS** — `PAYPAL_MODE=sandbox` cannot silently switch to MOCK (T2; before/after proof; live 503).
- [x] **PASS** — Missing/incomplete Sandbox credentials fail safely with clear UI/API output (503 + health flag + banner; screenshots 08–09).
- [x] **PASS** — Production PayPal hosts remain rejected (`test_config_guard.py`, T1; unchanged guard).
- [x] **PASS** — Human approval required before consequential actions (`test_actions.py`, T1; execute requires APPROVED; misconfigured execute leaves action APPROVED).
- [x] **PASS** — UNKNOWN/ambiguous outcomes stay unresolved until reconciliation (`test_actions.py` + new reconcile-503 test keeps UNKNOWN).
- [x] **PASS** — Historical test counts replaced with observed current counts (248 across 24 files after the live-verify guard + annotation + list-models tests; README/REVIEWER_GUIDE/HANDOFF updated).
- [x] **PASS** — Backend, frontend, Playwright, mutation tests, and CI actually run (T1–T7; CI run 47260779870 all green).
- [x] **PASS** — README and `.env` template match runtime configuration (mode comments + sandbox note verified against behaviour).
- [x] **PASS** — Synthetic/mock/Sandbox/generated/unknown states remain distinct (source labels unchanged; honesty scan T8; misconfigured is a distinct non-record state).
- [x] **PASS (Gemini) / NOT RUN (PayPal Sandbox)** — Live Gemini verified PASS on 2026-12-04 via the owner-gated workflow with the owner's repository secret (run 47267202992, model `gemini-3.5-flash`, guard passed; §7 campaign). Live PayPal Sandbox explicitly NOT RUN — Sandbox credentials not supplied (§8). No live result inferred from mocks.
- [x] **PASS** — Existing license and copyright notices unchanged (`LICENSE` untouched; placeholder preserved).
- [x] **PASS** — A live hosted demo is not claimed without deployment evidence (local live preview provided; public deployment BLOCKED; README makes no public-demo claim).

## 7. Test and CI evidence

All local runs below are on the implemented tree (commit `9d07e576` unless noted).
"Local" = this sandbox; mocked HTTP only; no live provider calls.

| # | Exact command | Result | Exit |
| --- | --- | --- | --- |
| T1 | `cd backend && ../.venv/bin/python -m pytest -o addopts="" --strict-markers --strict-config -q` | **237 passed, 0 failed**, 4 warnings | 0 |
| T2 | `cd backend && ../.venv/bin/python -m pytest tests/test_paypal_sandbox_mode.py -q` | **18 passed** (new fail-closed suite) | 0 |
| T3 | `cd backend && ../.venv/bin/python -m pytest tests/test_agent_safety.py tests/test_demo.py -q` | **9 passed** (shipment-safety + story regression) | 0 |
| T4 | `cd frontend && npx tsc --noEmit` (Node 24.23.0) | clean | 0 |
| T5 | `cd frontend && npx vite build` | clean | 0 |
| T6 | `cd frontend && npx playwright test` (substitute Chromium 153, `MS_ARTIFACT_ENV=quality-linux`, `CI=true`) | **32 passed** | 0 |
| T7 | `.venv/bin/python scripts/mutation_check.py --phase 6` | **16/16 caught, 0 survived**; working-tree fingerprint unchanged | 0 |
| T8 | `cd backend && ../.venv/bin/python -m pytest tests/test_honesty.py tests/test_env_file.py -q` | **16 passed** (after doc edits) | 0 |

**Before/after proof of the core fix (F1):** with the original
`paypal_service.py` restored from `HEAD`, `PayPalService(Settings(paypal_mode="sandbox"))`
returned `mode=mock, source_label=MOCK` (silent downgrade, warning log only).
With the fix it raises `PayPalConfigurationError` naming the missing variables.
The new test module cannot even import against the original (the API did not
exist), confirming the tests are meaningful regression coverage.

**Live API proof (misconfigured Sandbox instance, port 8001, no credentials):**
- Startup logged `ERROR ... PayPal configuration invalid: PAYPAL_MODE=sandbox requires PAYPAL_CLIENT_ID and PAYPAL_CLIENT_SECRET ...`.
- `GET /api/health` → `paypal_effective_mode="misconfigured"`, `paypal_configuration_error` set.
- `POST /api/store/checkout` → **HTTP 503** with the actionable `detail`.
- UI banner captured in `docs/screenshots/08-sandbox-misconfigured-banner.png`.

### CI (authoritative, pinned browser)

- **Current code-commit run URL:** <https://github.com/ShoryaPratapSinghChandrawat/MerchantShield-AI/actions/runs/47266831420>
  on commit `f2684fac8b556de485aa4f7a2d561328b6bc59f7` (annotations + model
  discovery; **SUCCESS**, all three jobs). The doc commit that records this run
  changes only Markdown/`.env.example` comments; its own push run is recorded
  in PR #2.
- **`main` after owner merged PR #1:** run
  <https://github.com/ShoryaPratapSinghChandrawat/MerchantShield-AI/actions/runs/47264308861>
  on merge commit `c19ac5c` — **SUCCESS**.
- **Earlier milestone runs (all SUCCESS, historical):** 47260779870 (`9d07e576`),
  47261266203 (`4685fff`), 47261525124 (`ab4b8fd`), 47263490975 + 47263780210
  (`b058128`), 47266454913 (`2c382c2`).
- **Trigger:** push to `arena/90e45926-merchantshield-ai`
- **Overall conclusion (both runs):** **SUCCESS**
  - Backend tests (Python 3.11): **success**
  - Mutation check (phase-aware): **success**
  - Frontend build + Playwright (Node 24): **success** — including
    `Install Chromium for Playwright` (the pinned browser installed in CI) and
    `Upload screenshots, console logs and the HTML report`.
- **Note:** raw CI job logs could not be downloaded in this sandbox (the
  `results-receiver.actions.githubusercontent.com` host is blocked); the per-job
  conclusions above come from the GitHub Actions API. CI runs the same backend
  suite that passed locally (248 tests at the current commit; T13).
- **Non-blocking annotations:** GitHub flagged that `actions/checkout@v4`,
  `setup-python@v5`, `setup-node@v4`, `upload-artifact@v4` target Node 20 and are
  force-run on Node 24 (deprecation warning). The workflow is green; bumping these
  action majors is recorded as next-work (§11), not changed in this milestone to
  avoid introducing CI risk.

### Follow-up work (owner approved opening a PR; asked how to supply credentials)

Added the safe, owner-gated live-verification path so credentials never enter
chat or source:

- `scripts/verify_gemini_live.py` — one live `generateContent` call through the
  app's own `LLMClient`/`draft_dispute_response` path with a tiny SYNTHETIC
  packet. Claims success ONLY from a live model response (a template fallback is
  FAIL); a guard-replaced draft still counts as a live response and is labelled
  as such. Writes sanitized evidence (`artifacts/phase-6/live/gemini-verification.json`);
  the key is never printed or written. Exit 2 without configuration.
- `.github/workflows/live-verification.yml` — **workflow_dispatch only** (manual
  gate; never runs on push/PR, so secrets are never exposed to forks). Reads
  `LLM_API_KEY` / `PAYPAL_CLIENT_ID` / `PAYPAL_CLIENT_SECRET` repository secrets
  at run time, checks presence with a clear error, runs the scripts, uploads
  sanitized artifacts. PayPal job is Sandbox-only, captures nothing. Gemini cost
  is UNKNOWN (owner's plan); at most two HTTP attempts.
- `backend/tests/test_live_verify_guards.py` — 6 tests: refusal without config
  (both scripts), mocked live success + key-never-in-evidence, HTTP 403 is FAIL
  not fallback-PASS, guard-triggered is still a live response.

| # | Exact command | Result | Exit |
| --- | --- | --- | --- |
| T9 | `cd backend && ../.venv/bin/python -m pytest tests/test_live_verify_guards.py -v` | **6 passed** | 0 |
| T10 | `cd backend && ../.venv/bin/python -m pytest -q` (full suite) | **243 passed, 0 failed** | 0 |
| T11 | `.venv/bin/python scripts/verify_gemini_live.py` (no config) | refuses: "LLM_PROVIDER must be 'gemini'" | 2 |

**Credential handoff (two safe paths, documented in README):**
1. Local: owner sets env vars in their own terminal and runs the scripts; the
   key never leaves their machine. Works immediately.
2. GitHub repository secrets + the manual workflow. **Constraint:** GitHub
   registers `workflow_dispatch` only once the workflow file is on the DEFAULT
   branch, so this path activates after the PR merges. Until then, path 1.

Live Gemini / live PayPal Sandbox remain **NOT RUN** until the owner executes
one of these paths. No live result is inferred from the mocked guard tests.
*(Superseded for Gemini by the live-verification campaign below; PayPal
Sandbox is still NOT RUN.)*

### Live-verification campaign (2026-12-04, after owner merged PR #1)

**Owner actions:** merged PR #1 personally (2026-12-04T04:08:12Z) → the manual
workflow is registered on `main`; added `LLM_API_KEY` as a **repository**
Actions secret (first two attempts placed it as an *Environment* secret under
env `jwjw`, which a job without an `environment:` key cannot read — runs
47264703037 and 47265349444 failed the presence check; the key value was never
seen by this session).

**Observability fix (commits `2c382c2`, `f2684fa`):** run 47265918561 passed the
secret check but the live step failed exit 1 with no readable reason (artifact
blob + raw-log hosts are unreachable from this sandbox). Both verification
scripts now emit `::error::`/`::notice::` check-run annotations and append to
`GITHUB_STEP_SUMMARY` in CI (key never included; no-op outside CI), and
`verify_gemini_live.py` gained a read-only `--list-models` mode (one
`GET /v1beta/models`; prints only API-reported `generateContent` model ids).
The workflow gained `gemini_model` and `list_models` inputs. Dispatching with
`--ref arena/90e45926-merchantshield-ai` uses the branch's workflow + code, so
this was exercised without a merge.

**Dispatch history (all `workflow_dispatch`, Gemini job only, PayPal skipped):**

| Run | Input | Result (from check-run annotations API) |
| --- | --- | --- |
| 47264703037 | default | FAIL — secret empty (Environment-secret misplacement) |
| 47265349444 | default | FAIL — secret empty (same cause) |
| 47265918561 | default | secret OK; live step exit 1, reason unreadable (pre-annotation script) |
| 47266465252 | default, branch ref | FAIL — `http-404`: default model `gemini-2.5-flash` not served for this key |
| 47266830780 | `list_models=true` | SUCCESS — API listed the key's `generateContent` models (incl. `gemini-2.5-flash`, `gemini-flash-latest`, `gemini-3.5-flash`, …); listing alone does not prove serving |
| 47266945072 | `gemini_model=gemini-flash-latest` | FAIL — `ReadTimeout` (exceeds the adapter's real 20 s runtime budget, both attempts) |
| 47267116230 | `gemini_model=gemini-2.5-flash-lite` | FAIL — `http-404` |
| **47267202992** | `gemini_model=gemini-3.5-flash` | **PASS — live model response, 1 HTTP attempt, hallucination guard passed** |

**Live Gemini verdict: PASS** —
<https://github.com/ShoryaPratapSinghChandrawat/MerchantShield-AI/actions/runs/47267202992>
(commit `f2684fa`, job 144820646967 SUCCESS, PayPal job skipped; sanitized
evidence artifact `live-gemini-evidence`, id 15809027434, 1574 B — downloadable
from the run page in a browser; this sandbox cannot reach the blob host; cost
UNKNOWN, owner's Google plan; input was a SYNTHETIC facts packet, no real
order/dispute data). Model ids were discovered from the API, never guessed.

**Owner decision this creates:** the app's default `LLM_MODEL`
(`gemini-2.5-flash`) 404s for this key, so runtime AI drafts would fall back to
templates (honestly labelled). To get real AI drafts, set
`LLM_MODEL=gemini-3.5-flash` in the runtime environment. The app default was
NOT changed (other keys may serve 2.5-flash; availability varies per key).
README / `.env.example` / HANDOFF / REVIEWER_GUIDE document this.

**Live PayPal Sandbox: still NOT RUN** — `PAYPAL_CLIENT_ID` /
`PAYPAL_CLIENT_SECRET` repository secrets have not been supplied.

| # | Exact command | Result | Exit |
| --- | --- | --- | --- |
| T12 | `cd backend && ../.venv/bin/python -m pytest tests/test_live_verify_guards.py -o addopts="" -q` | **11 passed** (6 original + 3 annotation + 2 list-models guards) | 0 |
| T13 | `cd backend && ../.venv/bin/python -m pytest -o addopts="" --strict-markers --strict-config -q` (full suite) | **248 passed, 0 failed** across 24 files | 0 |
| T14 | `gh workflow run live-verification.yml --ref arena/90e45926-merchantshield-ai -f verify_gemini=true -f gemini_model=gemini-3.5-flash -f verify_paypal=false` | run 47267202992 **SUCCESS**; annotation: "Gemini LIVE verification PASS (model=gemini-3.5-flash, attempts=1, guard_triggered=False)" | 0 |

### README media milestone (2026-12-04, owner request: screenshots + narrated video in README)

Owner merged PR #2 personally (2026-12-04T04:53:09Z). Then, at the owner's
request ("place best screenshots … in readme and also make video … choose any
male voice"):

- **New screenshot** `docs/screenshots/10-dispute-packet.png` — the real dispute
  packet (evidence checklist 80/100, tracking trail, template draft v1, green
  SIMULATED-submission banner), captured full-page (1500×1417) from the running
  MOCK demo via the same substitute-Chromium Playwright setup; zero console
  errors. Provenance row added to `docs/screenshots/README.md`. (The older
  `04-disputes.png` is the empty list state; the packet shot is the informative
  one.)
- **New video** `artifacts/video/merchantshield-ai-walkthrough.mp4` — **2:31**,
  380 words, 8 scenes / 13 shots, 1920×1080 h264 + AAC, 15.9 MB. Narration:
  synthesised **male voice**, owner-selected from two audition candidates; the
  exact spoken text is in `artifacts/video/walkthrough-manifest.json`. Covers
  the idea, feature tour, how it was built, and the differentiation — with the
  honest boundaries spoken aloud (simulated demo data, one live Gemini call
  verified, PayPal Sandbox owner-gated, nothing moves real money).
- **Pipeline** `scripts/build_walkthrough_video.py` — imports the proven
  helpers of `build_video.py` (captioned frames, zoom, audio-timed cuts) but
  owns its scenes and writes `walkthrough-manifest.json`; the historical
  explainer and its manifest are untouched. Two local fixes over the shared
  helpers: zoom-safe text margins (captions never clip at 1.06× zoom) and a
  dedicated outro card (the shared title card cannot wrap the long repo URL,
  which ran off-screen — verified fixed by frame extraction). Two shots are
  explicit crops of the full-page dispute capture, recorded per shot in the
  manifest.
- **README** — new top-of-page "See it in action" section: video link with the
  overview as poster, then four inline screenshots (orders drawer, dispute
  packet, guided story, fail-closed banner). "Videos" section documents both
  videos and flags the explainer's 215-test narration as historical.
  Verification table gains the walkthrough row. `.gitignore` whitelists the new
  MP4 + manifest only.
- **Verification:** frames extracted at 5 s / 66 s / 75 s / 148 s and inspected
  (title, packet top/bottom, outro all readable); duration 151.57 s matches the
  summed narration; audio stream present (AAC 48 kHz stereo). Backend suite
  re-run after the README edits (honesty scan included): **248 passed**.

## 8. Blocked decisions and owner prerequisites

| Item | Status | What the owner must do |
| --- | --- | --- |
| Live PayPal Sandbox verification | **BLOCKED — no credentials** | Add `PAYPAL_CLIENT_ID`/`PAYPAL_CLIENT_SECRET` (Sandbox app) as **repository** Actions secrets, then run the PayPal job of the manual workflow — or set them locally and run `scripts/verify_paypal_live.py`. Never paste secrets into chat. |
| Live Gemini verification | **DONE — PASS (2026-12-04)** | Owner added the `LLM_API_KEY` repository secret; run 47267202992 verified model `gemini-3.5-flash` (§7 campaign). Remaining owner choice: set `LLM_MODEL=gemini-3.5-flash` at runtime (the 2.5-flash default 404s for this key). |
| Public hosted demo deployment | **BLOCKED — deployment authorization** | Owner must authorize a hosting target. A local live preview is provided; no public deployment is claimed. |
| License copyright holder | **BLOCKED — owner decision** | Replace `[COPYRIGHT HOLDER - owner to confirm]` in `LICENSE`. Not changed by this work. |
| Branch name `agent/merchantshield-quality` | **BLOCKED — session constraint** | Arena pins this session to `arena/90e45926-merchantshield-ai`; work lands here. |
| Opening/merging a PR | **PR #1 merged by owner; PR #2 pending** | Owner merged PR #1 personally (2026-12-04T04:08:12Z). PR #2 (annotations + model discovery + live-result docs) awaits the owner's personal merge approval. |

## 9. Remaining risks

- Substitute Chromium 153 (not Playwright's exact pinned build) is used locally;
  CI installs the pinned browser and passed, so CI is the authoritative browser
  evidence.
- `auto` mode does not probe OAuth at startup (F7) — safe (no silent runtime
  downgrade, no false EXECUTED), but a misconfigured `auto` deployment only
  discovers credential problems on the first call.
- CI action majors (`checkout@v4`, `setup-python@v5`, `setup-node@v4`,
  `upload-artifact@v4`) emit Node-20 deprecation warnings (non-blocking).
- The audit log is append-only by convention, not tamper-evident (unchanged).
- No exactly-once guarantee for external calls (unchanged, documented).
- Windows 11 / PowerShell has still not executed this build (commands are written
  for it; `scripts/windows_check.ps1` exists). The README label was corrected
  from "VERIFIED ON WINDOWS" to "NOT VERIFIED ON WINDOWS".

## 10. Final evidence-based assessment

**Implemented (this milestone):**
- `PAYPAL_MODE=sandbox` fails closed: `PayPalConfigurationError` at the facade,
  clean 503 at `paypal_dep`, misconfigured block in `/api/about/methodology`,
  `paypal_effective_mode` + `paypal_configuration_error` in `/api/health`, startup
  ERROR log, and a persistent UI banner (App + About). `auto`/`mock` unchanged.
  Whitespace-only credentials count as missing.
- Demo story classifies its own MOCK checkout row as demo data so the labelled
  sample tracking works again; real Sandbox story rows stay `is_demo=False`.
- Test-isolation fix: the process-wide PayPal facade is reset per test client.
- 31 new backend tests (18 sandbox fail-closed + 1 story classification + 1
  source-axis planner defense + 11 live-verify script guards incl. CI
  annotations and read-only model listing). Suite:
  **248 passed, 0 failed** across 24 files.
- Owner-gated live-verification path: `scripts/verify_gemini_live.py` +
  `.github/workflows/live-verification.yml` (workflow_dispatch only, repository
  secrets, sanitized evidence, `::error::`/`::notice::` annotations,
  `gemini_model`/`list_models` inputs). **Live Gemini: PASS** (run 47267202992,
  model `gemini-3.5-flash`; the 2.5-flash default 404s for the owner's key —
  runtime needs `LLM_MODEL=gemini-3.5-flash`). Live PayPal Sandbox: NOT RUN.
- Docs truth: 215 → 248, shipment-safety tests marked verified, Windows label
  corrected, `.env.example` matches runtime, sixth honesty rule documented,
  README explains both safe credential paths.
- 9 screenshots published under `docs/screenshots/` (incl. fail-closed evidence).

**Observed results:** T1–T14 (§7) all green; mutation 16/16; Playwright 32/32;
CI all three jobs SUCCESS on every recorded commit (see §7 CI list), including
`main` after the owner's PR #1 merge (run 47264308861) and the current code
commit `f2684fa` (run 47266831420). Live Gemini PASS (run 47267202992).

**Distinct states preserved:** MOCK / SIMULATED / PAYPAL_SANDBOX source labels
unchanged; `misconfigured` is a non-record operational state (no rows produced);
UNKNOWN still exits only via reconciliation; synthetic ML estimate still labelled
ESTIMATE/SYNTHETIC.

**NOT RUN / BLOCKED (no fabrication):** live PayPal Sandbox call (credentials
not supplied), public hosted deployment, Windows execution, license-holder
decision. Live Gemini is **PASS** (run 47267202992) — no longer in this list.

**Independent review:** this session implemented the work and must not score it.
The /10 criteria scores are reserved for a fresh independent reviewer (§12).
The factual acceptance checklist in §6 is PASS except live PayPal Sandbox
verification, which is NOT RUN pending owner Sandbox credentials.

## 11. Highest-value next work

1. Owner supplies `PAYPAL_CLIENT_ID` / `PAYPAL_CLIENT_SECRET` repository secrets
   and runs the PayPal job of the manual workflow (or
   `scripts/verify_paypal_live.py` locally) to produce the first live PayPal
   Sandbox evidence. Gemini is already verified (run 47267202992).
2. Owner merges PR #2 (annotations + model discovery + docs) so the new
   workflow inputs appear in the Actions UI on `main`, and sets
   `LLM_MODEL=gemini-3.5-flash` wherever runtime AI drafts are wanted.
3. Bump CI action majors to clear the Node-20 deprecation warnings.
4. Owner confirms the `LICENSE` copyright holder.
5. Optional: a startup OAuth probe for `auto` mode (would surface bad credentials
   earlier; must not break zero-credential boot or add a network call to tests).
6. Windows 11 / PowerShell verification on a real machine.
7. Public deployment only after explicit owner authorization.

## 12. Independent review handoff

Provide the independent reviewer (a **fresh session**, not this one):
- Original owner prompt (the Master Execution Contract + repository-specific prompt).
- Target branch: `arena/90e45926-merchantshield-ai` (serves the requested
  `agent/merchantshield-quality` role; Arena pins the session branch).
- Base branch: `main` @ `3754c6c1abab0e68d01a4fd630a971a10cdfd8d6`.
- Full diff: `git diff main...arena/90e45926-merchantshield-ai`.
- This document (`docs/ENGINEERING_STATUS.md`).
- Test logs: T1–T8 commands above; CI runs
  <https://github.com/ShoryaPratapSinghChandrawat/MerchantShield-AI/actions/runs/47261266203>
  (final commit) and
  <https://github.com/ShoryaPratapSinghChandrawat/MerchantShield-AI/actions/runs/47260779870>
  (code commit) — both all-green.
- Repository commit: see `git log` on the branch; the final tree includes the
  fail-closed fix, the demo-story fix, 20 new tests, docs truth updates, and
  published screenshots.

The reviewer must not edit code and must report blockers before implementation
resumes. No PR has been opened and nothing has been merged; the branch is left
ready for the owner's review and approval.
