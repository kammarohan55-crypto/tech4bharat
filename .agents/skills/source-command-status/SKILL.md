---
name: "source-command-status"
description: "Summarise where the build stands, the real numbers so far, blockers and the next step"
---

# source-command-status

Use this skill when the user asks to run the migrated source command `status`.

## Command Template

Read `docs/PROGRESS.md`, `docs/BUILD_PLAN.md` and `git log --oneline -15`. Reply in under 15 lines:

- **Phase status:** done / in progress / not started.
- **Real numbers so far:** each with its report path.
- **Blockers:** especially data I need to download, API keys, or field data.
- **Days left:** count down to 30 Nov (submission) and 27 Dec (finale).
- **Next three actions:** say who each one is for — me (human) or Codex.
