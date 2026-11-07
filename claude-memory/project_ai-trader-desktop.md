---
name: ai-trader-desktop
description: "The autonomous multi-AI crypto trader in C:\\Users\\NSDAA\\CRYPTO: what it is, where its rules live, and non-obvious technical lessons; current status is docs/HANDOFF.md"
metadata:
  node_type: memory
  type: project
  originSessionId: 4dacd28e-6ae5-461e-8ef4-26ff2367b9c7
  modified: 2026-11-07T00:00:00.000Z
---

Where things are decided (read these, not old memory):
- Product spec: `docs/spec/master-prompt.md`, amended by `docs/spec/RULES-PRECEDENCE.md` and the user's answers in `docs/spec/readme-answers.md` (every user decision, with date and his words).
- Working rules: `AGENTS.md`. Current status, owners, PR heads, blockers and exact next steps: `docs/HANDOFF.md` only.
- The dated status log that filled this note until 2026-11-07 (R4-R11 and Phase 4 checkpoints, the 2026-10-15/16 router, design and planning narration) was removed by the 2026-11-07 memory cleanup. Its full text (499,126 bytes) stays in git: `git show 11ce0b8fba:claude-memory/project_ai-trader-desktop.md` (sync-state commit of 2026-11-06 23:50). A full copy of every memory file as it was before the cleanup is in `.cache/memory-archive/2026-11-07/` (mirrored through sync-state). It is historical; never resume work from it.

What the project is (orientation; details and dates are in readme-answers):
- An autonomous multi-AI crypto trader. Started 2026-10-08 in the same folder after the user deleted the first project (UQCO). Repo prositesa/crypto.
- Product scope (readme-answers 2026-10-23): Binance, Bybit, OKX and Kraken are each built completely with every product they offer (spot, margin, perpetual and dated futures, options), but the bot trades FUTURES only by default. Every other product stays OFF until the user himself switches it on per exchange in the portal (a human switch the AI can never change). The exchanges launch together. Never claim a venue or component is built unless its code is merged; check HANDOFF.
- Production is Linux only, in containers on the user's MikroTik CCR2116 router (see AGENTS.md); the laptop is only for development, tests, sync and as a browser.
- The AI "brains" (the user's official subscription CLIs; no AI API keys) make the trading decisions; the Risk Engine vetoes; nothing opens or increases a position without brain authority. The bot adjusts itself inside the user's ceilings (he calls self-adjustment the most important point) and he wants as little intervention as possible («قلل تدخلي»).
- The user's own acts: GO LIVE (one press) and STOP LIVE, switching a non-futures product on for an exchange, exchange keys (typed only into the program's sealed prompt/safe-box page, never into chat), RouterOS changes, provider sign-ins, purchases, real money. The assistants design, build, test and deploy, but never trade and never see credentials.

Non-obvious technical lessons (not recorded in AGENTS.md, readme-answers or HANDOFF):
- Git Bash calling Windows `ssh.exe`: prefix `MSYS_NO_PATHCONV=1` when the remote command starts with a `/path`.
- Never put `pkill -f <pattern>` inside an ssh command string that itself contains the pattern: it matches and kills the ssh shell itself. The tape recorder is checked through the pid in `/data/tape/.lock`; its manual start is `/data/recorder/start-recorder.sh`.
- RouterOS commands we write for him: verify syntax for his RouterOS version with `/console/inspect request=child|syntax path=...` before giving a command, and label every block "run" or "do not run". `/system/script/set ... source=` resets the script's policy to empty, so set the policy again afterwards. A container `restart-interval` of 0s caused a restart loop on 2026-10-15; use 30s.
- After a dirty power cut the router's NVMe may not enumerate until power is fully removed for about a minute (a warm reboot does not help); the `start-trader-vps` script waits for nvme1 for that reason.
- From his home line Binance fapi is about 290 ms round trip, so a 300 ms clock alarm cannot be proven. The `serverTime` inside the `exchangeInfo` body was observed as a frozen stamp hours old while the content was current: never use it as a freshness proof (cross-check with ticker/bookTicker).
- Orchestration scripts in `_wf/`: a resume needs `resumeFromRunId`; the script path must be inside the project folder; scripts need LF line endings. The auto-mode classifier refuses edits to settings/permission files (the user changes those himself; never edit `~/.claude/settings.json`) and once refused SSH to trader-vps from subagents while the main loop's SSH worked.
- Portal look reference: the design canvas artifact https://claude.ai/artifact/A6w635s3JJ1HGJRQvGDuKK (last published 2026-10-16, light developer-console style, Arabic first); the binding portal decisions are the readme-answers rows.

Related: [[continue-without-asking]], [[secret-output-isolation]], [[project_pr-workflow]].

- External components: EXTERNAL-COMPONENTS-20261107 in docs/spec/readme-answers.md and RULES-PRECEDENCE allocates all eleven candidate projects to the existing phase plans. Reuse those amendments; keep one financial/order/risk authority and no-tools brains. Selective integration is approved, not blanket installation. Lightweight Charts has a scoped P17 attribution/local-packaging exception; React/Electron wholesale migration is not approved by this allocation. Library qualification and license dispositions remain mandatory; current owners/status are only in HANDOFF.
