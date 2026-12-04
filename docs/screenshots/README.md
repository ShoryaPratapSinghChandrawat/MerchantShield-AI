# Screenshots

Captured on **2026-12-04** from the running build (FastAPI serving the built SPA
in `frontend/dist`) during the quality milestone. Browser: substitute Chromium
153.0.8010.0 via Playwright 1.64.1 on Node 24.23.0, viewport 1500×900. Zero
console errors were recorded during capture.

These are **MOCK / SIMULATED** demo screens. No real PayPal Sandbox or production
call was made, and no live provider verification is implied by these images.

| File | What it shows |
| --- | --- |
| `01-overview.png` | Overview dashboard: stat cards, highest-risk orders, the Runtime card (PayPal mode `mock`, credentials not configured), and the provenance-label legend. |
| `02-orders.png` | Orders grid with the MS-2001 drawer open: order facts (`SIMULATED` chip), the rule-based risk reasons with point values, and the model-estimate section. |
| `03-store.png` | Storefront with the four demo products (MOCK checkout). |
| `04-disputes.png` | Disputes list. |
| `05-audit.png` | Audit log with source labels. |
| `06-walkthrough.png` | Guided story after "Run the story": every step labelled with its real source. |
| `07-methodology.png` | Methodology page: rule score, synthetic-data ML estimate metrics, source-label counts. |
| `08-sandbox-misconfigured-banner.png` | **Fail-closed evidence:** an instance started with `PAYPAL_MODE=sandbox` and no credentials. The header pill reads `PAYPAL SANDBOX (MISCONFIGURED)` and a red banner names the missing variables. The app did **not** fall back to MOCK. |
| `09-sandbox-misconfigured-methodology.png` | The same misconfigured instance's Methodology page, reporting the PayPal configuration error instead of claiming a live adapter. |
| `10-dispute-packet.png` | The dispute packet after the guided story ran: dispute `MS-79D2FC19` (`SIMULATED`), the evidence checklist at 80/100 with the tracking trail, the template response draft v1, and the green "Recorded with submission mode SIMULATED" banner. Full-page capture (1500×1417), taken later on 2026-12-04 from the same MOCK instance; zero console errors. |

## How to reproduce

Start the demo (MOCK) and capture, or start a misconfigured Sandbox instance to
reproduce images 08–09:

```bash
# MOCK demo (images 01–07)
DEMO_MODE=true PAYPAL_MODE=mock \
  .venv/bin/python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000

# Misconfigured Sandbox (images 08–09) — no credentials set
DEMO_MODE=true PAYPAL_MODE=sandbox \
  .venv/bin/python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8001
```

Then navigate the SPA (`#/overview`, `#/orders`, …) and screenshot each page. For
image 10, press **Run the story** on the Overview first, then open **Disputes →
Open** and take a full-page screenshot. The capture used Playwright with
`MS_CHROMIUM_PATH` pointing at a local Chromium because the pinned browser
download host is blocked in the build sandbox.
