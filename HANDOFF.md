# HANDOFF: continue Maaru-Mitra from here (updated 16 December 2026)

This is the entry point for the next developer **and their AI coding agent** (Claude Code, Codex or similar).
It says what the product is, what is done, how to set it up on a new PC, how to test and debug it, what is
known to be weak, and what to build next. Deep detail lives in the files it links.

> **AI agent: read in this order before changing anything.**
> 1. `CLAUDE.md` (Claude Code) or `AGENTS.md` (Codex): the golden rules. They are not optional.
> 2. This file, top to bottom.
> 3. `work.md` (3–7 Dec work log), `docs/PROGRESS.md` (latest entries at the bottom) and `docs/DECISIONS.md`
>    D82–D91 (D90 and D91 are at the top of that file). Android: `flutter.md`.
> 4. `reports/assessment/20261202_assessment.md` (tests, bugs fixed, 2026 forecast check, problem fit).
> 5. `reports/Karnataka farmer income interventions.md` (research on what helps farmers, ranked build plan).
> 6. Only when working on the Store tab / forecasts: `docs/AI_HANDOFF.md` §5 and `docs/F17_PROTOCOL.md`.

---

## 1. What this is

**Maaru-Mitra** (ಮಾರು ಮಿತ್ರ, "selling friend") is a Kannada-first, voice-first web app (PWA) for small farmers in
Karnataka. Hackathon: **Tech4Bharat 2026, Theme 6 Agriculture & Food Processing, PS 6.1 "Farmers sell at the
wrong time, place and price"** (tagged Agentic AI). Grand Finale **27 Dec 2026**, Bangalore Palace. The official
problem-statement brochure: https://thegavshackathon.com/docs/Tech4Bharat-2026-Problem-Statements.pdf

Its edge: **real data only, measured honestly.** Every number on screen comes from a downloaded official dataset,
a sourced line in `config/assumptions.yaml`, or a report our code produced.

## 2. Where things stand

**Branch: `main`** has all the work. On 16 Dec 2026 it was fast-forwarded to `android-flutter-pilot`, which stacks on
`f17-weekly-refresh-mobile-qa`, `f17-farm-brief-offer-check` and `f17-completed-work`; all of those are inside
`main`. Work on a branch made from `main`. The final submission files are in `reports/submission/`.

| Screen (tab) | What it does | Status |
|---|---|---|
| Farmer → voice / typing | Farmer speaks or types in Kannada/English ("I have 10 bags of brinjal, 50 kg each, I'm in Kolar"); Sarvam speech + Gemini extract crop, quantity, unit, bag weight, village; Kannada read-back; "Yes, compare" fills the form and runs it | Works; consent first; all 52 crops |
| Farmer → Where to sell today | Crop (52), quantity, village → nearby mandis with today's real price from **two official sources** (data.gov.in + Krishi Marata Vahini), road km, money in hand, published mini-truck hire estimate, break-even trip, official mandi phone | Works; strongest feature |
| Farmer → Photo check | Photo of produce → condition, keep/sell advice, tomato ripening days | Works (Gemini vision); consent first |
| Prices | Both sources side by side per mandi, cited; route map with distance, hire estimate, nearest bus stand | Works |
| Store | Step 1 "Will the price go up?" headline + 3 reasons + chart + measured accuracy; Step 2 "Is storing worth it for me?" 4 questions → sell now vs store, with official CWC rent and KCC/e-NWR rates | Works; forecast is "guide only" (see §7) |
| Schemes | Official scheme links, link-checked | Works |
| Evidence | Tomato backtest results | Works |
| Backend agent (`/cases`) | LangGraph agent with approval gates and MOCK transport/warehouse/pledge-loan/e-NAM actions | **Built but not reachable from any screen** (see §8, item 0) |

**Done since the 27 Nov handoff** (details in `docs/PROGRESS.md`, `docs/DECISIONS.md`):
- D82–D87: farmer-entered costs with cited hints, official phone numbers, one photo check for all crops, simpler
  screens, cited mini-truck hire rates, 52 crops in "where to sell", verified loan rates.
- D88: simple Store tab (two steps, plain reasons built by code from the weekly release; no LLM text).
- D89: Krishi Marata Vahini (KMV) as a second official price source; hand-checked mandi spellings
  (`config/mandi_names.yaml`, `config/market_spellings.yaml`).
- 2–3 Dec: 2026 out-of-sample forecast check; robustness sweep; 15 bugs fixed (non-finite inputs → 500, Prices tab
  crash when offline, developer text on farmer screens, Windows lock race under load, KMV cache issues, voice limited
  to 4 crops, bag weight lost, contrast/labels/keyboard). Playwright browser suite added.
- Research across all of Theme 6 with a ranked plan (`reports/Karnataka farmer income interventions.md`).

**Done 4–16 Dec** (details in `work.md`):
- D90 Farm Brief (`/farm-brief`, home screen: weather, official advisory, nearby price, news at `/news`) and
  Offer Check (a trader's offer, typed or spoken, compared with nearby mandi money in hand).
- D91 daily IMD Karnataka agromet bulletin check (after 18:00 IST and at start-up; keeps the last verified issue;
  `python -m maaru.cli data fetch-imd --force`). On 16 Dec IMD dropped "State Agro-" from the English header line;
  the publisher check now accepts both layouts (tests in `backend/tests/test_imd_bulletin.py`).
- KMV weekly refresh repaired (`config/kmv_weekly_revisions.yaml`); Store release `20261204T181257Z_release`.
- Flutter Android pilot in `mobile/` (see `flutter.md`); pilot APK at `mobile/distribution/`.
- CEDA key expired (HTTP 401): rebuilding F17 arrivals needs a new `CEDA_API_KEY`.

## 3. Set up on a new PC (Windows)

Install: Git, Python **3.11** (not 3.14), Node.js 20+ (24 works), Google Chrome.

```powershell
git clone https://github.com/kammarohan55-crypto/tech4bharat.git
cd tech4bharat
git checkout main
py -3.11 -m venv backend/.venv
backend\.venv\Scripts\python -m pip install -e "backend[dev]"
npm --prefix frontend install
copy .env.example .env      # then fill in YOUR OWN keys (below)
```

**Keys (`.env`, never commit it, never paste it in chat or an issue):**

| Key | Needed for | Where |
|---|---|---|
| `DATA_GOV_IN_API_KEY` | live mandi prices (Where to sell, Prices) | data.gov.in → sign up → My Account → Generate API key (free) |
| `GEMINI_API_KEY`, `LLM_MODEL` | voice/typed understanding, photo check | Google AI Studio (free tier works) |
| `SARVAM_API_KEY` | Kannada speech to text and read-aloud | sarvam.ai (free credit) |
| `CEDA_API_KEY` | only for rebuilding F17 arrivals data | api.ceda.ashoka.edu.in |
| `HTTP_USER_AGENT` | every outgoing request | a generic name like `maaru-mitra-dev`; never a personal email |

**Data (`data/`, git-ignored, not on GitHub).** The full local `data/` is ~7.3 GB, but **the app needs only a few files**. The owner
shares them privately (Drive); then run `backend\.venv\Scripts\python -m maaru.cli data manifest-verify` (checks every
file against its sha256 in `data/manifest.json`).

| Path | Size | Needed for | Without it |
|---|---|---|---|
| `data/raw/osm/2026-11-07/` (villages, towns, bus stations) | small | village search, route map, bus stand | village search is empty: "where to sell" can't run |
| `data/raw/models/mobilenetv2-12.onnx` | 14 MB | tomato ripeness stage in the photo check | public ONNX Model Zoo file; tomato stage missing |
| `data/raw/commons_spotcheck/` | 3 MB | `backend/scripts/qa/live_ai_check.py` only | that script can't run |
| `data/interim/distances.parquet` | tiny | cached road distances | rebuilt on use (slower first lookups) |
| `data/processed/` | 71 MB | rebuilding F17 forecasts, `assess_2026.py` | rebuild with `hold build` (hours) |
| `F17-weekly-data-2026-12-04.zip`, extracted at the project root | small | Store → market evidence panel for the 4 Dec release; last verified IMD editions | `/storage/market` returns 404 ("unavailable"); the two Store e2e tests fail on that console 404 |

**Not needed to run the app:** `data/raw/laboro/` (3.1 GB photo set, only for re-measuring the tomato checker),
`data/raw/models/chronos-2` and `timesfm-2.5` (1.3 GB, only for the weekly forecast refresh; the published forecast
is in git under `reports/storage/`), `data/raw/s3b`, `kmv`, `manual` (history, only for rebuilding). Live prices need
no files: your own data.gov.in key fetches them when the server starts. Full table: `docs/AI_HANDOFF.md` §2b.

## 4. Run it

```powershell
# production-like: API + built frontend on http://localhost:8080
npm --prefix frontend run build
backend\.venv\Scripts\python -m maaru.cli api serve --prod --port 8080

# or development: API on :8000 and the Vite dev server on :5173 (proxies /api)
backend\.venv\Scripts\python -m maaru.cli api serve --reload
npm --prefix frontend run dev
```

The API refreshes live prices from data.gov.in every hour and pre-reads KMV for the four main crops in the
background. Set `MAARU_AUTO_REFRESH=0` to stop that, `MAARU_KMV_LIVE=0` to switch KMV off.

## 5. Test everything (run all of these before every commit)

| Command | What | Expected (16 Dec 2026) |
|---|---|---|
| `backend\.venv\Scripts\python -m pytest -q backend/tests` | backend unit + API tests (no network) | 384 passed |
| `backend\.venv\Scripts\python -m ruff check backend` | lint | All checks passed |
| `npm --prefix frontend test` | frontend unit tests (incl. "no digits in strings") | 6 passed |
| `npm --prefix frontend run build` | type-check + build | built |
| `$env:PLAYWRIGHT_CHANNEL="chrome"; npm --prefix frontend run e2e` | browser suite: every tab in Kannada and English at 360 px, layout check (overlap, cut-off text, cramped buttons, 44 px targets), axe accessibility, 768/1440 px, where-to-sell, store, prices, route map, server down, AI busy, broken saved plan, farm brief, offer check, mobile photo | 20 passed, 1 skipped (the live-AI test; run it with `$env:MAARU_E2E_LIVE="1"`); without the 4 Dec data zip, 18 passed and the 2 Store tests fail |
| `backend/scripts/qa/*.py` | robustness sweep, non-finite inputs, providers down, load test, live AI check, 2026 forecast check | see `backend/scripts/qa/README.md` for each expected result |

The e2e suite reads live data, so it needs internet, a `.env` and the data in §3. It starts the API itself if
nothing is on port 8080.

## 6. How to debug (what worked on this project)

- **Reproduce in the browser at 360 px first.** The bugs farmers hit were visual or failure-mode bugs that unit
  tests missed. Add a Playwright test that fails, then fix. `frontend/e2e/layout.ts` finds overlap/cut-off text.
- **Failure modes:** route `**/api/**` to 503 in Playwright (see "server down" test) and check nothing crashes and
  the farmer sees a plain message. Each screen is wrapped in `ScreenGuard` (no blank page).
- **API inputs:** every request body inherits `ApiIn` (finite numbers only). Run `backend/scripts/qa/api_sweep.py`
  after adding an endpoint; any HTTP 500 is a bug.
- **Load:** `backend/scripts/qa/load_test.py` against port 8080. The production server allows 30 "where to sell"
  requests per minute per IP on purpose (429 above that).
- **Windows quirks:** file locks can raise `PermissionError` while another writer deletes them (fixed in
  `maaru/data/manifest.py`); use Python 3.11 from `backend/.venv`; in Git Bash set `PYTHONIOENCODING=utf-8` to print Kannada.
- **Server logs:** the API prints tracebacks to its console; search for `Traceback` and the first `maaru\` frame.

## 7. Known weaknesses (honest)

- **Price forecast is weak.** Checked on 2026 data it never saw: typical error 12.1% at 3 months vs 14.1% for
  "price stays the same"; it missed the mid-2026 rallies (paddy, maize, onion, tur). The app labels it
  "guide only" and the cautious store rule recommended no holds in 2026. Do not market it as a prediction engine.
- **The agent is invisible.** The LangGraph agent with approval gates and MOCK actions exists (`backend/maaru/agent/`,
  `/cases`) but no screen uses it. The hackathon's Agentic AI definition requires visible actions with approval.
- **First use is slow:** a new village needs road distances from the public OSRM demo server (1 request / 2 s) and a
  new crop needs its first KMV download (~7 s). Fine for a demo; production needs its own routing.
- **Kannada names** exist only for the 12 pilot mandis; others show English names. All Kannada text was drafted by
  the team and needs a native-speaker review.
- **PS 6.1's figures** (₹5,000–20,000 per cycle, 20–30% losses) are the organisers' and unsourced; field interviews
  at a JanAI Café would let us re-measure them (templates in `field/`).
- **Tomato short-term forecast** has a sealed 2026 test (Dec 2025–May 2026, D50) never opened; opening it is a
  one-time team decision.

## 8. What to build next (ranked; full reasoning and sources in the research report §Conclusion)

Keep every golden rule: real data only, unknowns labelled, the farmer approves, money maths in code (the LLM only
extracts and phrases), consent before personal data, strings without digits, 44 px targets, Kannada first.

0. **Make the agent reachable** from the Farmer screens and a café console, with visible **MOCK** badges and an
   approval step before any money/data action (required by the hackathon rules).
1. **MSP-or-mandi check** (ragi, jowar, tur, groundnut, paddy): eligible quantity under the caps, extra trip, payment
   wait; FRUITS registration step via the café. MSPs from PIB (2026-27 ragi ₹5,205); last season's caps labelled.
2. **"Is this offer fair?" check + online-auction checklist**: farmer says the trader's quote → gap to today's prices
   from both sources; UMP steps (free assaying, right to reject the bid, next-day payment).
3. **Credit panel**: trader advance as a yearly cost next to the 0% cooperative crop loan, KCC 7%/4% (limit ₹3 lakh),
   APMC pledge loan (0% for 90 days, up to ₹2 lakh or 60% of value), PACS 7%, e-NWR 7%. Re-run the Store rules with
   the APMC pledge loan before claiming storing pays.
4. Pooled trips/lots in the café console (labelled simulation until a real FPO pilot).
5. Arrival-surge warning (tomato/onion) that always offers somewhere else to sell.
After the finale: FPO board view (PS 6.4), crop-insurance claim helper (72-hour rule), Kannada speech robustness
(apply for Bhashini).

## 9. Rules for working in this repo

- Never commit `.env`, keys, or anything from `data/` except `data/manifest.json`. Never print keys.
- Commit on a branch made from `main` with clear messages; push only when the owner agrees.
- Every new number needs a source (`config/assumptions.yaml` with URL + status) or a report file.
- Record a design change as a new row in `docs/DECISIONS.md`; add a dated entry to `docs/PROGRESS.md`.
- Run §5 before every commit. A change that is visible in the app is not done until it is checked in the browser
  at 360 px in Kannada and English.
