---
description: Plan and build the next incomplete phase from docs/BUILD_PLAN.md, with real-data proof for every acceptance criterion
argument-hint: "[optional phase id, e.g. P3]"
---

You are continuing the Maaru-Mitra build.

1. Read `CLAUDE.md`, `docs/PROGRESS.md` and `docs/BUILD_PLAN.md`. Pick the phase to work on: the phase named in "$ARGUMENTS" if one is given, otherwise the first phase whose acceptance criteria are not all ticked in PROGRESS.md. Check that the phases it depends on are done; if not, say so and stop.
2. Re-read the parts of `docs/SPEC.md`, `docs/DATA_SOURCES.md`, `docs/BACKTEST_PROTOCOL.md` and `config/assumptions.yaml` that this phase touches.
3. **Plan first and wait for my approval before writing code.** The plan must list:
   - the files you will create or change;
   - the real data each step needs, and where it comes from;
   - any data you cannot fetch automatically, with exactly what I must download and where to put it;
   - the tests you will write (including leakage tests where relevant);
   - for each acceptance criterion, the real output you will show to prove it.
4. Implement in small steps. Run `pytest -q backend/tests` after each meaningful change.
5. Run every acceptance check and **paste the real outputs**: row counts, date ranges, metric tables, file paths. Do not summarise success without evidence.
6. Use the `data-auditor` subagent to review all changes. Fix every FAIL and re-run it until it passes.
7. Update `docs/PROGRESS.md`:
   - tick the criteria that are met;
   - add the real numbers, each with its report file path;
   - record the data sources you verified, with dates;
   - list open issues and the next step.
8. Propose a concise git commit message. Do not commit unless I say so.

Hard rules that apply throughout:
- Never fabricate, simulate or "sample" data to get unblocked. Stop and ask.
- Never replace a null assumption with a default.
- If a result looks too good, investigate leakage before reporting it.
