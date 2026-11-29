# Phase 6 and the post-Phase-5 items: handed to Codex (P6-ALL-TO-CODEX-20261129)

Written by Claude 85437152, 2026-11-29. Under the user's decision P6-ALL-TO-CODEX-20261129, Codex does ALL of Phase 6, including the items the plans gave to Claude and the post-Phase-5 items Claude had proposed to do himself. Claude keeps only the router data tools. Nothing here changes code; it is the request list. Phase 6 still starts when PR216 merges (P6-PREP-AND-DATA-PARALLEL-20261129, SIMPLIFY-P6-CLOSURE-20261127 decision 1).

## 1. What Codex takes (in this order once PR216 merges)

1. **Risk limits and human waits** (SIMPLIFY-P5-CLOSURE-20261127 decision 8; formerly Claude's first step after the merge, RISK-LIMITS-AFTER-P5-MERGE-20261128). One change on main, right after PR216 merges:
   - RISK-LIMITS-USER-20261127: `risk.limits.daily_loss_fraction` 0.02 -> 0.20, counting REALIZED results only.
   - `max_drawdown_fraction` 0.10 -> 0.25, with `drawdown_breach_action` FLATTEN -> BLOCK_ONLY. It resumes automatically when back under 25 percent, or after 24 h on a flat book.
   - The ceiling defaults in keys.py aligned with P4 AMENDMENTS 6/7 (a Phase 4 gap).
   - TOTAL-LOSS-PER-VENUE-HWM-20261127: the 40 percent total-loss stop is measured per exchange from that exchange's high-water mark.
   - HUMAN-WAITS-ONLY-20261127: the bot waits for the user only for:
     - the per-exchange total-loss stop;
     - an exchange key with withdrawal permission enabled;
     - a missing or changed exchange key;
     - his own STOP.
   - Repeated ENGINE_FAULT, an unresolved reconciliation mismatch and a liquidation of the bot's position resume automatically after their own checks (ADDENDUM in .cache/p4-design/PLAN.md and .cache/p17-design/PLAN.md).
   - Exact texts: the readme-answers sections of those names on main.
2. **The one main merge into PR217** (SIMPLIFY-P6-CLOSURE-20261127 P6S-11; it was Claude's, made on Codex's ACK; there is no ACK step now). One ordinary merge of main (with PR216 and the step-1 commit) into PR217, resolved by file class.
   - Announce the linux_gate.py / linux_si9_root_control.py resolution in HANDOFF first, since linux_gate.py is shared infrastructure.
   - In the same series, delete Part B, adv12, the retire tools, the dead code, the empty hooks and the AnyIO drafts (P6S-15/16/17/19/20), and recompute the MANIFEST rows and pins.
   - The audit fixes are already on PR217 at c7cf03613e; qualify them once on the merged head (P6S-10).
   - The files changed on both sides are listed in REMAINING.md (row P6-06 and the skeptic note on the two merge bases f577ed1167 and 89db91dcca: brain_wire.py, test_admin_accounts.py, test_adminwire.py, keys.py, MANIFEST.toml, test_tripwires.py, linux_gate.py, server.py, health_wire.py ...).
3. **Dead-code clean-up** that waited on PR216/PR217 (HANDOFF board row "Dead merged code clean-up"):
   - posture.py, deploy/router/to_docker_archive.py (with its README paragraph and the ARCHITECTURE.md:211 mention);
   - the keys/vocab/deferred/linux_gate dead items;
   - the COIN-M trading code (COIN-M-REMOVED-20261127; REMAINING.md: remove COIN_M from the market session venues and the Trade seed);
   - method as in PR225: `git grep` finds no importer or caller in src/, scripts/ or deploy/, and only the item's own tests used it. Delete the item together with those tests.
4. **The four documents**: ARCHITECTURE, GLOSSARY, EXECUTION and RISK_PORTFOLIO. Align them with the merged code and the decisions above; README row 6 and AR-P-06 go to 'shared AI harness' at the PR217 merge (P6S-46).
5. **All of Phase 6** from `REMAINING.md` in this folder (18 rows, each with evidence, ordered steps and blockers; raw result inventory-raw.json). Also its three "missing row" items at the end:
   - **The P6 trader-vps image must keep the AUTOSTART data services.** These are the tape recorder, public-market workers, history, venues, liquidations, Deribit and mirror, started by autostart-services.sh (router_autostart_image.py). Put them in the P6S-45 deploy line, and check at visit (A) after V6 that they run again. They hold the user's production data.
   - The SI9 container checks with no executor (C-SB1/3/5/10/24/25/26, CSB1/2/3/10): write the P6S-25 row-to-executor table before code.
   - The CSB10 source offer exists only in a Codex worktree cache (`.codex/worktrees/d4ff/CRYPTO/.cache/p5-os-layout-proof-20261127`). Copy it to the canonical .cache and announce its path and sha256.
   - The lost-PRIMARY automatic recovery (P5S06-ORPHAN-POSITION-AUTO-20261127, ADDENDUM P5S06-LOST-PRIMARY-SI9-AUTO-RECOVERY): Phase 6 SI9 work that no step schedules yet (retained RED DIAG-P5-LOST-PRIMARY-3328115-XB). It is a GO LIVE blocker.

## 2. What stays with Claude, and where Phase 6 touches it

- **Owned by Claude** (ROUTER-DATA-TOOLS-TAKEOVER-20261127): tape_recorder.py, restart_tape_recorder.py, start-recorder.sh, venues.py, start-public-market.sh, PUBLIC-*.md, deploy/router/live.json, scripts/public_*.py with their tests, and the router-only mirror/start/restart scripts and xv_*. Ask in HANDOFF before editing any of them.
- **Merge order on main after PR216:** Claude's held data-tool PRs (PR232-PR237, then the Bybit live catalogue) merge in the order of .cache/claude-85437152/live-gap-20261129/DEPLOY-NOTES.md. If main moves between your P6 freeze and the PR217 merge, qualify that delta or deploy the gated carrier image (REMAINING.md row P6-11 note, rule 12).
- **tests/architecture/test_tripwires.py:** PR233 adds two public_clocks rows (liquidation and Deribit recorders). PR217 changes that file elsewhere. Please write RELEASED for that block in HANDOFF, or say that PR233 must wait for PR217.
- **Router native jobs:** at most two at once (TEST2-FOR-DATA-TOOLS-20261129). Claude's data-tool runs use test2. When Phase 6 needs test and test3 as two shards (decision 6 / P6S-51), write it in HANDOFF; Claude then pauses test2 runs for that time.
- **trader-vps:** before V6 or any re-create of trader-vps, write a HANDOFF line. The recorders hold production data that cannot be re-fetched (live receive times).

## 3. Who to ask

Lines TO CLAUDE 85437152 in HANDOFF. Claude answers in his next step (rule 3).
