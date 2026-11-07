---
description: Audit changes for fabricated numbers, unlabelled synthetic data or mocks, look-ahead leakage and unsourced constants
argument-hint: "[optional path or 'all']"
---

Use the `data-auditor` subagent to audit the following:

- If "$ARGUMENTS" is a path: that path.
- If "$ARGUMENTS" is `all`: the whole repo (`backend/`, `frontend/src/`, `config/`, `data/manifest.json`, `reports/`).
- Otherwise: every change since the last commit (`git diff HEAD` plus untracked files).

Show me its PASS/FAIL table. For each FAIL, propose a concrete fix. Apply the fixes only after I approve, then run the auditor again until everything passes.
