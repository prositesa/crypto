---
name: ai-trader-desktop
description: "The autonomous multi-AI crypto trader in C:\\Users\\NSDAA\\CRYPTO: what it is, where its rules live, and non-obvious technical lessons; current status is docs/HANDOFF.md"
metadata:
  node_type: memory
  type: project
  originSessionId: 4dacd28e-6ae5-461e-8ef4-26ff2367b9c7
  modified: 2026-11-13T14:56:57.748267Z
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

- HUMMINGBOT-20261108 in readme-answers/RULES supplements the external-component decision (12 candidates): existing P5, P10-11, P12-13 and LE12/13 (15-16) owners evaluate selective order/connector/execution/paper/market-making references. Keep one OMS/ledger/risk authority; no automatic full bot, DEX/wallet, P6 rewrite or repeated accepted work. All current owners/status stay in HANDOFF.

- JESSE-20261108 in readme-answers/RULES adds the13th selective candidate to existing P12-13,LE10-13 (14-16),P17 plans: research/validation/ML lineage/trade explanations only where measured gaps exist. No5/6 change/full-framework install/paid premium dependency; next-bar significance is not net profitability. Preserve original OOS/FM2/PAPER/promotion and source ownership; current status only in HANDOFF.

- AGENT-ENGINE-REFERENCES-20261108 adds candidates14-17: TradingAgents/AI Hedge Fund (phase9+research),NautilusTrader (P5 comparisons/P12-13+research),HKUDS AI-Trader (experiment/evaluation/P17 reference). Reuse amended existing plans; no second engine or Rust rewrite. HKUDS code copying blocked until actual license verified; Nautilus LGPL disposition required. Current17-project allocation/status/owners only in readme-answers/HANDOFF; current5/6 priority unchanged.

- COMPONENT-PHASE-EXIT-20261108: external-component benefit is a mandatory per-project/per-owning-phase exit obligation for all17 allocated projects. Actual adopted/reference deliverable+evidence required; reading/planning alone is insufficient. Pending licensing/qualification/delivery blocks that phase; no silent drop, forced install or repeated valid checks. See existing readme-answers/AGENTS/phase amendments; current checklist/status stays in HANDOFF.

- PORTAL-REACT-TS-20261108 officially adopts React+TypeScript full P17 static router-served browser portal, superseding earlier candidate-only wording. P18 security,P19 recovery,P20 packaging/deploy affected; early B11/L12 retained until accepted migration. No5/6 rewrite, Node/Electron/SSR production service, rawHTML/relaxedCSP/CDN or new financial authority. Existing phase owners keep source leases; actual status in HANDOFF.

- PORTAL-DESIGN-CONTINUITY-20261108: user reaffirmed SAME light developer-console design (readme-answers Portal look,replaced 2026-10-15/LX AMENDMENT2) for official React+TypeScript P17 migration. Existing artifact/mockups are references, not a new template identity. Preserve Arabic-first light cards/nav/limit rings/activity/provider tiles and green/red safety colors; dark optional only. Require visual parity, keep early portal until accepted migration; status in HANDOFF.

- Causal native PAPER controls must follow the currently active plans owner to its actual Source/controller/hub and original supported publisher. A retained bootstrap Source can belong to an older chain; _MarketRows.source is VenueId DATA, not the bridge object. Preserve the exact first subject exception through joined-task and fixture cleanup while retaining secondary errors. See AGENTS.md rule91; current owners/results stay only in HANDOFF.

- Native test evidence custody (2026-11-13): a successful governed test/cleanup report is separate from a later Root metadata proof. Read the original report schema and producer-defined resource labels; preserve any bad offline assertion/query as unqualified, then qualify only the corrected facts without replaying the tests. Original one-use native maintenance callers and unknown interrupted attempts are never rerun. Existing scripts and current status stay in HANDOFF/AGENTS, not memory.

- Risk fault diagnostics (2026-11-13): EVALUATE_FAULT/collection and its inputs hash do not reveal the caught original exception. Read the deepest actual assertion/call site, not an outer context-manager yield/teardown frame. An observer must enclose the original failing call before it occurs; reuse the existing fixed-Code observer with bounded selected locals and exact mask/error retirement, without guessing funding age, restamping facts or changing product time limits. Fresh lastprice/24h volume does not prove fresh TOP or an open Symbol/Global quality gate. In the native loopback fixture MARK arrives every1s and TOP every5s; do not quiesce merely after the next MARK. When an actual readiness wait expires, retain bounded original verdict input/evidence rows at that same failure point instead of guessing the failed component or repeating only an opaque gate assertion.

- Native PAPER first-admission evidence (2026-11-14): account observation time and guard facts are derived from the same actual committed financial cut. Fresh public prices do not refresh that financial cut. A missing guard can be the original age-filter refusal, not an absent guard provider. Use the real original PAPER MARKET/paired-Writer publication before admission; never restamp a read, fabricate empty facts or relax the original age limits. A real MARKET publication legitimately advances machine publication_id even with empty orders/dispatches; positive controls compare the unchanged inventory, while original rollback controls retain object-identity oracles. Current implementation/results remain only in HANDOFF.
