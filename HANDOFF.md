# MerchantShield AI — current handoff

**Updated:** 2026-11-24  
**Repository:** [ShoryaPratapSinghChandrawat/MerchantShield-AI](https://github.com/ShoryaPratapSinghChandrawat/MerchantShield-AI)

This file replaces an old Phase 0 handoff that described an earlier workspace
and is no longer an accurate description of the current repository.

## Current project state

MerchantShield AI is a sandbox-first prototype for helping small merchants
identify missing order evidence and prepare dispute-response material. The
repository contains the full application source at its root, a root-level
GitHub Actions workflow, documentation, scripts and a committed explainer
video.

The implementation includes:

- FastAPI backend and React/TypeScript frontend served as one application.
- Twenty-five deterministic order-risk rules with attributed explanations.
- A separate logistic-regression estimate trained on synthetic data.
- Evidence-readiness scoring and dispute evidence packets.
- Human-approved action proposals and an explicit execution/reconciliation
  state machine.
- PayPal Orders v2 Sandbox client code, with strict Sandbox-host validation.
- Optional Gemini draft provider with template fallback and a narrow factual
  guard.
- Source labels distinguishing `PAYPAL_SANDBOX`, `SIMULATED` and `MOCK`.

## Verification record and limits

The latest full local verification is dated **2026-12-04** (quality milestone):

- **248 backend tests passed, 0 failed** across 24 files (local, mocked HTTP).
- Live provider verification is owner-gated: `scripts/verify_gemini_live.py` and
  `scripts/verify_paypal_live.py` run locally with env-var credentials, or via
  the manual `Live verification (manual)` workflow (active on `main`) using
  GitHub repository secrets. **Live Gemini: PASS on 2026-12-04** (owner's key,
  model `gemini-3.5-flash`, 1 attempt, hallucination guard passed —
  [run 47267202992](https://github.com/ShoryaPratapSinghChandrawat/MerchantShield-AI/actions/runs/47267202992)).
  The app-default `gemini-2.5-flash` returned 404 for this key; set
  `LLM_MODEL=gemini-3.5-flash` at runtime for real AI drafts. Live PayPal
  Sandbox: still **NOT RUN** (no Sandbox credentials supplied).
- 16 Playwright tests across two viewport sizes (32 browser runs) passed.
- The two planner shipment-data safety regression tests added on 2026-11-24
  **have now been run and pass**; 18 new `PAYPAL_MODE=sandbox` fail-closed tests
  also pass.
- 16/16 applicable mutations were caught.
- TypeScript type-check and Vite build passed.
- Fresh `.venv` + `npm ci` setup from the documented commands in a Linux sandbox.

The GitHub Actions result for the quality branch is recorded in
[`docs/ENGINEERING_STATUS.md`](docs/ENGINEERING_STATUS.md); the earlier Phase-0
green run (`048cdd4`) is historical. Inspect the latest Actions run before
treating the branch as CI-green.

**Not verified in the recorded build:**

- No live PayPal Sandbox request was made. The client was tested using mocked
  HTTP transports; the demo defaults to the local mock adapter.
- One live Gemini draft call was verified (PASS, run 47267202992, model
  `gemini-3.5-flash`). The default response-drafting path still uses
  deterministic templates unless `LLM_PROVIDER=gemini` + a working
  `LLM_MODEL` are configured; the 2.5-flash default 404s for the owner's key.
- Dispute submission/evidence upload to PayPal is not implemented; submission
  is simulated.
- No Windows machine executed the build.
- The synthetic-data model does not establish real-world predictive accuracy.
- The local SQLite audit log is not tamper-evident.

## How to evaluate the current checkout

1. Start with [REVIEWER_GUIDE.md](REVIEWER_GUIDE.md).
2. Follow the quick-start instructions in [README.md](README.md).
3. Run the guided **Run the story** walkthrough.
4. Inspect [AI_DISCLOSURE.md](AI_DISCLOSURE.md) and
   [DEVPOST_TEXT.md](DEVPOST_TEXT.md) for the exact AI and integration boundaries.
5. Use [DECISIONS.md](DECISIONS.md) and [BUGS_FIXED.md](BUGS_FIXED.md) for
   design rationale and documented defects.

## Work still needed for a more complete product

These are future product-development tasks, not capabilities claimed by this
checkout:

1. Run and record the credentialed PayPal Sandbox verification script.
2. Add and test the supported PayPal Disputes API workflow before claiming
   evidence submission.
3. Run the Gemini path with a real key and retain a redacted verification
   record.
4. Validate model usefulness on real, consented and properly governed merchant
   data before making predictive claims.
5. Obtain Windows verification and a current full CI run.
6. Consider external or tamper-evident audit storage before production use.
