# QA scripts (robustness, load, live AI, forecast check)

Run from the repo root with the backend venv (`backend\.venv\Scripts\python.exe` on Windows). They found the
bugs fixed on 2-3 Dec 2026 (see docs/PROGRESS.md). Expected result for each is below; anything else is a bug.

| Script | Needs | What it checks | Expected |
|---|---|---|---|
| `api_sweep.py` | nothing running (in-process), no network | every endpoint with empty, huge, wrong-type, unicode, script and path-traversal inputs | prints `N problems`; the only allowed ones are the test client failing to send `inf` itself (ValueError lines) |
| `api_non_finite.py` | in-process | raw JSON with 1e309/NaN/Infinity on the money endpoints | every line starts with 422 |
| `providers_down.py` | in-process | Gemini/Sarvam network down and HTTP 500/429/503 | text/audio/tts 503 with a clear message; photo 200 with `ai_error: "unavailable"` |
| `load_test.py` | the app running on http://localhost:8080 (`python -m maaru.cli api serve --prod --port 8080`), internet | 28 where-to-sell + 10 price boards + 20 store plans at once | no 500s. 429s only if you exceed 30 sell requests/minute from one IP (that limit is deliberate) |
| `live_ai_check.py` | app on :8080, `.env` with Gemini key, `data/raw/commons_spotcheck/` photos | real photo check (4 photos) and 2 typed requests (Kannada, English) | onion good -> good_can_store; rot -> sort_and_sell_now; sprouting potato -> sell_soon_do_not_store; slots exact |
| `assess_2026.py` | `reports/storage/20261127T111722Z_lockbox/predictions_V6.parquet` and `data/processed/features_storage_v3.parquet` (both git-ignored; from the owner's data bundle) | 2026 out-of-sample forecast vs actual prices | rewrites `reports/assessment/20261202_forecast_2026/` with the same numbers |

The browser suite is separate: `npm --prefix frontend run e2e` (see frontend/e2e/).
