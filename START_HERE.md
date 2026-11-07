# START HERE: building Maaru-Mitra with Claude Code

This folder is set up so that Claude Code builds Maaru-Mitra the way it was designed, with **real data only**. Claude Code automatically reads `CLAUDE.md` (the rules) at the start of every session. The `docs/` folder tells it what to build and in what order.

## What's in this folder

| File | Purpose |
|---|---|
| `CLAUDE.md` | Rules Claude Code follows every session (real data only, no look-ahead, labelled mocks, farmer approves) |
| `docs/SPEC.md` | What the product does (features, net-price formula, agent workflow, screens, demo) |
| `docs/DATA_SOURCES.md` | Every real data source, how to get it, validation rules |
| `docs/BACKTEST_PROTOCOL.md` | How we prove ₹ gained on real data (the core of the pitch) |
| `docs/BUILD_PLAN.md` | Phases P0–P9 with acceptance criteria and dates |
| `docs/PROGRESS.md` | Living log Claude updates after every task |
| `config/assumptions.yaml` | Every non-dataset number, with its source and status (some still field-pending) |
| `claude-setup/commands/` → rename the folder to `.claude` (setup step 4) | Slash commands: `/next-phase`, `/audit-data`, `/backtest-report`, `/status` |
| `claude-setup/agents/data-auditor.md` | A strict reviewer subagent that catches fake numbers and leakage |
| `field/` | Templates for your field interviews (real numbers only you will have) |

## One-time setup (Windows)

1. **Install:**
   - Git for Windows
   - Python 3.11+
   - Node.js 20 LTS
   - Claude Code, following the official install guide at docs.claude.com (Claude Code section). A common route is `npm install -g @anthropic-ai/claude-code`; Windows also has a native installer. You need a Claude Pro/Max plan or API credits.
2. **Get keys** (free):
   - data.gov.in API key (register on data.gov.in)
   - Sarvam AI key (free signup credit)
   - your existing Gemini key
   - Google Maps key (optional)
3. In this folder, copy `.env.example` to `.env` and paste the keys. **Never commit `.env`.**
4. **Activate the Claude Code commands and auditor (one time).** They ship in a folder called `claude-setup`, because Cowork isn't allowed to write `.claude` folders on your PC. Open a terminal in this folder and rename it:
   - PowerShell: `Rename-Item claude-setup .claude`
   - Git Bash: `mv claude-setup .claude`

   Afterwards you should have `.claude\commands\next-phase.md` and `.claude\agents\data-auditor.md`.
5. In the same terminal:
   ```
   git init
   git add .
   git commit -m "Project docs and Claude Code setup"
   claude
   ```

## First session (copy-paste)

```
Read CLAUDE.md, then every file in docs/ and config/assumptions.yaml. Summarise in 15 bullets what we are building, the golden rules, and the backtest protocol. Then list anything ambiguous or any risk you see, especially around getting real data. Do not write code yet.
```
Answer its questions. Then start building:
```
/next-phase
```

## The loop for every phase

1. `/next-phase`: Claude proposes a plan and **waits**. Read it. Check that it uses real data and lists what you must download.
2. Approve, and Claude builds. If it says a download is blocked, download the file yourself and put it where it says. Then tell it: *"Files are in data/raw/manual/<source>/. Register them and continue."*
3. Claude pastes **real outputs** for each acceptance criterion. If it only says "done" without numbers, ask: *"Show me the real output for each acceptance criterion."*
4. `/audit-data`: fix every FAIL.
5. Commit: `git add . && git commit -m "<message Claude proposed>"`.
6. Type `/clear` before starting the next phase, to keep Claude's context fresh. It will re-read CLAUDE.md and PROGRESS.md.

Use `/status` any time for a quick summary.

## Useful Claude Code controls

- **Plan mode:** press Shift+Tab to cycle modes. Use plan mode when you want Claude to think without editing.
- **Esc** interrupts Claude. Type a correction and it continues.
- `/clear` resets the conversation (files stay). Use it between phases.
- Review diffs before accepting big edits, especially anything in `costs/`, `forecast/` or `backtest/`.

## Team split (4 people, parallel on git branches)

| Person | Owns | Phases | Branch |
|---|---|---|---|
| A: Data/ML lead | Data, costs, baselines, forecaster, decision engine, backtest | P1–P5 | `data-ml` |
| B: Agent/backend lead | LangGraph agent, gates, mocks, API | P6 | `agent` |
| C: Voice/frontend lead | Kannada voice, farmer PWA, café console, evidence page | P7 | `frontend` |
| D: Design/field/business lead | Field trips, CSVs, consent, pitch, unit economics, UX | P8 + pitch | `field` |

Do P0 together first. Merge to `main` often. Each person runs Claude Code in their own clone or branch, with prompts like `/next-phase P6`.

## Red flags: stop Claude if you see any of these

- "I generated sample/synthetic/dummy data so we can proceed."
- A price, cost or percentage typed into code instead of read from data or `assumptions.yaml`.
- `fillna(0)` or a "default" for a missing cost parameter.
- Backtest gains that look amazing (suspect leakage) or no comparison against **B1**.
- A booking, loan or listing that happens without an approval step.
- Mocked integrations without a visible MOCK badge.

## Key dates

- **14–15 Nov:** first field trips (Kolar, Chintamani). First real baseline numbers (P3).
- **22 Nov:** headline backtest (P5).
- **30 Nov:** submission package frozen.
- **21 Dec:** code freeze.
- **27 Dec:** Grand Finale, Bangalore Palace.
