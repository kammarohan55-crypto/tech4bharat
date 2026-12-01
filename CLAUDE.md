# Maaru-Mitra: project rules for Claude Code

> Read this whole file at the start of every session, then read `docs/PROGRESS.md` to see where we are.
> **Handoff (27 Nov 2026):** `docs/AI_HANDOFF.md` has the full logic, status, results and pending work.
> Full spec: `docs/SPEC.md` · Data: `docs/DATA_SOURCES.md` · Proof method: `docs/BACKTEST_PROTOCOL.md` · Phases: `docs/BUILD_PLAN.md` · Why things are the way they are: `docs/DECISIONS.md` (never contradict a decision silently; add a superseding row)

## What we are building

**Maaru-Mitra** (ಮಾರು ಮಿತ್ರ, "selling friend") is a Kannada, voice-first agent for small farmers in Karnataka. It decides **when and where to sell** produce using real mandi data, then **acts**: it books transport, reserves storage, drafts a pledge loan and lists the produce on e-NAM. The farmer approves every step that involves money or personal data.

- Hackathon: Tech4Bharat 2026 (JanAI Mass Entrepreneurship Challenge), Theme 6 Agriculture & Food Processing, **PS 6.1 "Farmers sell at the wrong time, place and price"**, tagged **Agentic AI**.
- Online submission target: **30 Nov 2026**. Grand Finale: **27 Dec 2026**, Bangalore Palace.
- Judging: technical (architecture, AI quality, working prototype, innovation) and entrepreneurial (problem relevance, market, business model, scalability, job creation).
- **Our edge is proof on real data.** A walk-forward backtest on real Agmarknet prices and arrivals shows ₹ gained per quintal against what farmers do today. Most competing teams will show a price chart and a chatbot. We show measured rupees.

## Golden rules (non-negotiable)

1. **Real data only. Never invent a number.** Every number the app uses or shows must come from one of three places:
   - a downloaded real dataset in `data/raw/` with an entry in `data/manifest.json`;
   - `config/assumptions.yaml`, with a source URL and a status;
   - an output file our code produced (`reports/`, model artefacts).

   If a value is unknown, set it to `null` with `status: field_pending`. Never fill in a "reasonable default". In the backtest, an unknown cost is handled by a sensitivity grid, a computed break-even, or an explicit labelled exclusion (see `docs/BACKTEST_PROTOCOL.md` §7).
2. **If you can't get real data, STOP and ask.** If a download fails (403, login wall, captcha, changed URL, rate limit), do **not** generate synthetic, sample or placeholder data to keep going. Tell the human exactly what to download, from which page, and where to put it (`data/raw/manual/<source>/`).
3. **Label anything synthetic or mocked, everywhere.**
   - Mock integrations live in `backend/maaru/integrations/mocks/`, return `"mock": true`, and show a visible **MOCK** badge in the UI.
   - Simulated quantities in the backtest (for example crates per farmer) are declared parameters in the backtest config. They are never presented as observed data.
4. **No look-ahead.** A forecast or decision for day **D** may only use data dated **D−1 or earlier**, because Agmarknet data for a day exists only after that day ends.
   - Use the walk-forward harness. Never fit on the full dataset and then evaluate inside it.
   - Fit scalers, encoders and target statistics on the training window only.
   - The `data-auditor` subagent checks for this.
5. **Money math is deterministic.** The LLM never computes, rounds or edits prices, costs or gains. It does only two jobs:
   - extract slots from speech or text into a strict JSON schema;
   - phrase explanations of numbers that code has already computed.

   Every rupee shown must be reproducible from code plus data.
6. **The farmer decides.** The system recommends with uncertainty (P10/P50/P90). It never sells, books, borrows or shares data without an explicit approval step (a LangGraph `interrupt()`). This is an official boundary of PS 6.1.
7. **Privacy.**
   - No Aadhaar, bank account numbers or personal names in data files, logs, fixtures or prompts sent to LLMs.
   - The phone number is the only identifier, stored hashed.
   - Consent is recorded before any personal data is stored.
8. **Don't hardcode volatile external details.** API model names, endpoints, filter syntax and portal URLs change. Check the provider's docs at build time and keep these values in `.env` or `config/`. Note the date you verified them in `docs/DATA_SOURCES.md`.
9. **Every HTTP client** sends a generic `User-Agent` from `HTTP_USER_AGENT` in `.env`, never a personal email. It respects the source's rate limits and caches responses on disk.

## Tech stack

| Layer | Choice |
|---|---|
| Language/runtime | **Python 3.11** (`py -3.11 -m venv backend/.venv` + pip; `uv` optional). The machine default is 3.14; don't use it for the backend |
| API | FastAPI, Pydantic v2 |
| Data | DuckDB + Parquet; pandas or polars for transforms |
| ML | LightGBM quantile regression; scikit-learn for metrics and calibration |
| Agent | LangGraph state graph, `interrupt()` for approval gates, SQLite checkpointer for case memory |
| LLM | Provider-agnostic interface `maaru.llm`; default Gemini (team has a key); used only for slot extraction and phrasing |
| Speech | Sarvam AI STT/TTS for Kannada (look up current model names at docs.sarvam.ai); fallback AI4Bharat IndicConformer; text input always works |
| Distances | OSRM (public demo server for development only, every result cached to `data/interim/distances.parquet`) or Google Distance Matrix if `GOOGLE_MAPS_API_KEY` is set |
| Frontend | React + TypeScript + Vite PWA, Tailwind, Recharts (fan charts), Leaflet + OSM tiles; Kannada-first strings with an English toggle |
| Tests | pytest (backend), vitest (frontend) |
| OS | The team develops on **Windows**. Use cross-platform Python CLIs (`python -m maaru.cli ...`) and npm scripts. No bash-only scripts and no Makefiles |

## Repo layout (create as phases need it)

```
maaru-mitra/
  CLAUDE.md  START_HERE.md  .env.example  .gitignore
  .claude/commands/        # /next-phase /audit-data /backtest-report /status
  .claude/agents/          # data-auditor
  config/
    assumptions.yaml       # every non-dataset number, with source + status
    mandis.yaml            # generated in Phase 2 from real data (names, codes, lat/lon)
    backtest/*.yaml        # backtest run configs
  data/                    # gitignored except manifest.json and snapshots/demo/
    raw/  raw/manual/  interim/  processed/  snapshots/demo/  manifest.json
  backend/
    pyproject.toml
    maaru/
      cli.py  config.py
      data/        # fetchers, cleaners, validators, manifest
      geo/         # mandis, villages, distances
      costs/       # net-price cost model
      forecast/    # features, quantile models, glut classifier
      decide/      # decision engine (options, risk rule, debt logic)
      backtest/    # walk-forward harness, baselines, metrics, reports
      agent/       # LangGraph graph, nodes, gates, memory
      integrations/real/   integrations/mocks/
      speech/  llm/  api/
    tests/
  frontend/                # farmer PWA (Farmer, Prices, Store, Schemes, Evidence tabs)
  field/                   # interview + transport-quote CSVs (real field data)
  reports/                 # backtest/forecast outputs cited in the pitch
  docs/
```

## Commands

Keep this list current as you add commands.

Below, `python` means the backend venv's interpreter (`backend\.venv\Scripts\python.exe` on Windows, or activate the venv first).

- Install backend: `py -3.11 -m venv backend/.venv`, then `backend\.venv\Scripts\python -m pip install -e "backend[dev]"`
- Tests: `python -m pytest -q backend/tests` · lint: `python -m ruff check backend`
- Config: `python -m maaru.cli config validate` (fails loudly on a broken assumptions file), `python -m maaru.cli config show <dotted.path>`
- Manifest: `python -m maaru.cli data manifest-list`, `data manifest-verify`, `data manifest-add <file> --source S1 --url <page> --by human`
- Data: `python -m maaru.cli data fetch-historical` (verified S3b history for config/crops.yaml), `data build` (clean + validate + coverage reports), `data fetch-live` (live price board refresh; `--force` ignores the rate limit)
- Schemes: `python -m maaru.cli schemes check-links` (re-check every official link; the app shows only passing links)
- Backtest (P3, not built yet): `python -m maaru.cli backtest run --config config/backtest/<name>.yaml`
- API: `python -m maaru.cli api serve --reload` (http://127.0.0.1:8000/health)
- F17 store-or-sell (branch `f17-hold-or-sell`, rules in `docs/F17_PROTOCOL.md`): `python -m maaru.cli hold build` (prices → weekly index → features), `hold ceda` (S22 arrivals; needs `CEDA_API_KEY`), `hold kmv` (S21 KMV backfill + build), `hold baselines`, `hold release --model-run <reports/storage run>` (weekly outlook; API `/storage/*`, UI tab ಸಂಗ್ರಹ)
- Contacts: `python -m maaru.cli contacts import-horticulture` (official Horticulture Department office phones, S27 → `config/contacts_horticulture.yaml`; mandi office numbers are hand-checked in `config/mandi_contacts.yaml`)
- Frontend: `npm --prefix frontend install` once, then `npm --prefix frontend run dev` (http://localhost:5173, proxies `/api` to the backend) · tests: `npm --prefix frontend test` · build: `npm --prefix frontend run build` · browser tests (360 px, Kannada and English, live data; starts the API if needed): `npm --prefix frontend run e2e` (set `PLAYWRIGHT_CHANNEL=chrome` to use the installed Chrome instead of downloading Playwright's Chromium)

## How to work in this repo

- **First-run check:** if `claude-setup/` exists and `.claude/commands/` does not, ask the human for permission, then move `claude-setup/commands` and `claude-setup/agents` into `.claude/` (or ask them to run `Rename-Item claude-setup .claude`). The slash commands and the `data-auditor` subagent live there.
- Work **one phase at a time** from `docs/BUILD_PLAN.md`. Use `/next-phase`.
- Start each phase in plan mode: propose a plan, wait for approval, then implement.
- Take small, verifiable steps. Show **real outputs** (row counts, date ranges, metric values) instead of claiming success.
- **If a result looks too good** (for example a mean gain above 20% over baseline, or forecast error far below the naive baseline), suspect leakage first and investigate before reporting it.
- Write every number you produce into `reports/` (markdown + CSV/JSON) together with the config, data snapshot hash and git commit, so the pitch can cite it.
- After each task:
  1. run the tests;
  2. run `/audit-data`;
  3. update `docs/PROGRESS.md`;
  4. propose a git commit message.
- Ask before adding a new external service or dependency that needs an account or key.

## Definition of done (every feature)

- [ ] Tests pass, including the leakage tests for anything that touches forecasting or the backtest.
- [ ] The `data-auditor` subagent reports no unlabelled synthetic data, no look-ahead and no unsourced constants.
- [ ] Every displayed number traces to `data/manifest.json`, `config/assumptions.yaml` or a file in `reports/`.
- [ ] Mocked integrations are visibly badged **MOCK**.
- [ ] Farmer-facing strings exist in Kannada and the UI works on a 360 px wide screen.
- [ ] `docs/PROGRESS.md` is updated.
