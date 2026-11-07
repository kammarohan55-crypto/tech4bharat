---
description: Run the walk-forward backtest for a config and write an honest, reproducible report
argument-hint: "[config path, default config/backtest/tomato_central.yaml]"
---

1. Use the backtest config at "$ARGUMENTS". If none is given, use `config/backtest/tomato_central.yaml`; if that doesn't exist, list the available configs and ask me which to run.
2. Confirm the inputs before running:
   - the processed data snapshot hashes;
   - the assumptions in use, including which ones are field_pending and covered by the sensitivity grid;
   - the test period and the lockbox period. Do NOT open the lockbox unless I explicitly say "open the lockbox".
3. Run `python -m maaru.cli backtest run --config <config>`.
4. Check the leakage results (`leakage_checks.json`). If any check fails, stop and report it instead of the metrics.
5. Write or refresh `reports/backtest/<run_id>/summary.md` following the reporting rules in `docs/BACKTEST_PROTOCOL.md` §10:
   - median, then mean;
   - downside frequency;
   - MM vs B1 as well as MM vs B0;
   - 95% CIs;
   - the sensitivity range;
   - limitations (modal price vs price actually received, stale transport rates).
6. Give me a 5-line plain-English summary I could say to a judge, where every number is copied exactly from `metrics.json`.
7. If MM is not clearly better than B1, say so plainly and suggest what to investigate next.
