# HANDOFF: where the work stands (read after AGENTS.md)

Keep this file current: the "Now" section and the work board change with the work, in the same
commit. History stays in git; this file says only what is true now.

## ظ…ظ„ط®طµ ظ„ظ„ظ…ط³طھط®ط¯ظ… (Arabic summary for the user)

- ظƒظ„ ظ†ط³ط®ط© طھظڈط¹ظ…ظ„ ظپظٹ ط£ظٹ ظ…ظƒط§ظ† (ط§ظ„ظ„ط§ط¨طھظˆط¨طŒ ط¬ظ„ط³ط© ط³ط­ط§ط¨ظٹط©طŒ ط£ظٹ ط°ظƒط§ط، ط§طµط·ظ†ط§ط¹ظٹ) طھظڈط±ظپط¹ ط¥ظ„ظ‰ GitHubطŒ ظˆظƒظ„ طھط¹ط¯ظٹظ„
  ط¹ظ„ظ‰ GitHub ظٹظ†ط²ظ„ ظ„ظƒظ„ ظ…ظƒط§ظ†طŒ ظˆط§ظ„ط±ط§ظˆطھط± ظٹطھط­ط¯ط« ظ…ظ† ط§ظ„ظ„ط§ط¨طھظˆط¨ ط¨ط¹ط¯ ظ†ط¬ط§ط­ ظپط­ظˆطµط§طھ ظƒظ„ ظ…ظ„ظپ. ط§ظ„ط£ط¯ط§ط©:
  `scripts/sync_state.py`طŒ ظˆطھط¹ظ…ظ„ ظپظٹ ط§ظ„ط®ظ„ظپظٹط© ط¹ظ„ظ‰ ط§ظ„ظ„ط§ط¨طھظˆط¨ ط¨ط§ط³ظ… `CRYPTO sync`.
- ظ…ط¬ظ„ط¯ `.cache` (ط§ظ„ط®ط·ط· ظˆط³ظƒط±ط¨طھط§طھ ط§ظ„ط±ط§ظˆطھط±) ظٹظڈط­ظپط¸ ظپظٹ ظپط±ط¹ ط®ط§طµ ط§ط³ظ…ظ‡ `sync-state` ظˆظ„ط§ ظٹط¯ط®ظ„ ط§ظ„ظƒظˆط¯.
- ط³ط¬ظ„ط§طھ ط§ظ„ظ…ط­ط§ط¯ط«ط§طھ ظ„ط§ طھظڈط±ظپط¹ ظ„ط£ظ†ظ‡ط§ طھط­طھظˆظٹ ظ…ظپط§طھظٹط­ ظ„طµظ‚طھظ‡ط§ ط³ط§ط¨ظ‚ط§ظ‹ ظپظٹ ط§ظ„ظ…ط­ط§ط¯ط«ط©ط› طھط¨ظ‚ظ‰ ط¹ظ„ظ‰ ط¬ظ‡ط§ط²ظƒ ظˆط¹ظ„ظ‰ claude.ai.

## Now (2026-10-17 evening; the cloud session `cloud-funny-noether` is about to run out of credit)

- Working from the laptop on the Console API credit (the Claude Code APP is not covered by that
  credit; the Agent SDK and the plain API are, verified 2026-10-17): in PowerShell run
  `powershell -ExecutionPolicy Bypass -File C:\Users\NSDAA\CRYPTO\.cache\agent-sdk\start.ps1`
  (asks the key hidden, then a chat with the same engine as Claude Code: AGENTS.md, CLAUDE.md, the
  hooks). After the weekly reset (2026-10-22 10:00 Riyadh) Claude Code on the subscription again.
- The laptop's background sync stopped after its 11th round (Windows stops `schtasks /SC ONLOGON`
  tasks on battery). Fixed in `802214f`: re-run `C:\Python314\python.exe -I scripts\sync_state.py
  install-task` on the laptop once that commit is in its tree (the task is then defined by XML:
  battery on, no time limit, restart on failure).
- MERGE-1 is closed: the reviews of the brain stage A merge ran (both-sides, hazards, mutation),
  nothing of either parent was lost, four tripwire and contract gaps were closed (`d810992`).
  Cloud gate on that tree: GREEN except one tripwire (ENC-3) in the sync change, fixed and checked
  by its tests; a confirming full cloud gate run was started.
- Automatic takeover (the laptop starts by itself when the cloud stops): DESIGNED, NOT BUILT. Spec
  `.cache/agent-sdk/TAKEOVER-SPEC.md`; a partial, unreviewed `.cache/agent-sdk/takeover.py` exists
  from a stopped run: do not install it; build it from the spec, with review, first.
- Kraken hardening round 2: DONE (plan revised). SAFE BOX round 2: stopped for the credit before its
  reviser; see the work board. The cloud session stopped all background work at 17:25 UTC to keep
  a few dollars for talking.

## Runs that were cut off by the limit on 2026-10-16 (do NOT resume blindly)

All were started from HEAD `7422441`; the tree has moved since (the merge `697b659`).

| Run (laptop) | What | State at the cut | What to do |
|---|---|---|---|
| `wf_5870941f-0db` MERGE-1 (`_wf/planimpl.js`, plan `.cache/merge-brain/PLAN.md` 1-18) | finish the merge of brain stage A with both sides intact, gate green; reviews "both-sides" and "mutation" | the merge was finished and committed by the user as `697b659`; the reviews never ran | run the both-sides audit and the mutation review on `697b659` (needs the plan) |
| (next in the main tree) | Phase 4 R5-R7 | not started | after the merge reviews |
| `wf_669643a6-2cc` MV lane (worktree `C:/Users/NSDAA/CRYPTO-lane`, branch `lane-newfiles`, plan `.cache/mv-design/PLAN.md`) | MV2 (943-989), MV3 (990-1016), MV4 (1017-1063), MV6 (1099-1127), MV7 (1128-1163), MV8 (1164-1199), MV11 (1246-1279), MV16 (1440-1485) | MV2 stopped after about 51 minutes of agent work: the lane worktree may hold UNCOMMITTED partial MV2 work (the first laptop `sync` saves it as `sync-wip/<laptop>/lane-newfiles`) | inspect the WIP, then redo or finish MV2 and the rest; Kraken KR tasks (`.cache/kr-design/PLAN.md`) come after |
| `wf_05004084-9ca` Kraken router scripts | RC-KR1 `kraken_key_check.py` (`.cache/okx-check/`), RC-KR2 Kraken in `venues.py`/`start-venues.sh` (`.cache/venues/`), RC-KR3 `tape_recorder.py`, RC-KR4 `xv_tops.py`/`start-recorder.sh` (`.cache/recorder/`) | all four built with offline tests; reviews of KR1, KR3, KR4 passed; the review of KR2 was cut off; NOTHING deployed | finish the KR2 review, add the four to the router manifest, deploy through `sync_state.py deploy` |
| `wf_d85af5e0-f27` Kraken design hardening round 2 (`_wf/design_harden.js`) | three lenses + reviser on `.cache/kr-design/PLAN.md` | no agent finished | rerun |
| `wf_1f99738c-858` SAFE BOX design hardening round 2 | three lenses + reviser on `.cache/si-design/PLAN.md` | no agent finished | rerun |

Deploy facts recorded by the RC-KR1 run: target `/home/trader/kraken_key_check.py` in
`trader-vps` (next to `okx_key_check.py` and `binance_key_check.py`); self-check
`/data/recorder/venv/bin/python -I /home/trader/kraken_key_check.py --selftest` must end with
`SELFTEST: PASS (11 of 11 checks passed; no network was used)`. The user later runs it ALONE with
his Kraken key (`ssh -t ...`, a terminal is required) and pastes back only the line
`Signed path form that worked: FULL|SHORT` (settles U-KR-2 and KRAKEN_AUTH_PATH_FORM; his output
also answers U-KR-4 and half of U-KR-1).

## Work board (claim before you start; one line per task)

| Task | Machine | State |
|---|---|---|
| three-way sync, handoff docs, merge check | cloud `cloud-funny-noether` | DONE (laptop enrolled as `win-naji`) |
| MERGE-1 reviews (both-sides, hazards, mutation) on `697b659` | cloud `cloud-funny-noether` | DONE (`d810992`) |
| Phase 4 R5, R6, R7, then the chunk A reviews (A-limits, A-math, A-mutation) | - | NEXT, free: `_wf/planimpl.js` with R5 (lines 715-784), R6 (785-848), R7 (849-889) of `.cache/p4-design/PLAN.md`, and the chunk A review briefs of `_wf/p4impl.js` |
| MV lane (MV2...MV16) | - | NEXT, free: a worktree from `main`, merge `sync-wip/win-naji/lane-newfiles` (the partial MV2 of 2026-10-16; 6 of its 18 files also changed on `main`: config keys, registry, defaults export, GLOSSARY, two config tests), finish MV2, then MV3..MV16 per `.cache/mv-design/PLAN.md` |
| RC-KR2 review, router deploy of RC-KR2..4 | laptop `win-naji` | CLAIMED 2026-10-17 evening (RC-KR1 is on the router already: drift 0) |
| Kraken hardening round 2 | cloud `cloud-funny-noether` | DONE: `.cache/kr-design/PLAN.md` revised, its DESIGN HARDENING LOG (round 2) at the end; journal `.cache/kr-design/harden2/round2-journal.jsonl` |
| SAFE BOX hardening round 2 | laptop `win-naji` | IN PROGRESS 2026-10-17 evening (Agent SDK session on the laptop): refuters of PC2-12 and PC2-14 running, then the reviser (Agent tool, prompts of `_wf/design_harden.js`). CLAIMED 2026-10-17 (the user asked the laptop to continue the cloud's tasks): the 2 missing verifications are PC2-12 and PC2-14 (PC2-13 finished), then the reviser; split journal in `.cache/si-design/harden2/resume-state.json`. Was: stopped for the credit with 33 of 35 agents done (attacks and nearly all verifications; findings in `.cache/si-design/harden2/round2-journal.jsonl`); left: the last 2 verifications (PC2-13, PC2-14) and the reviser; the Kraken reviser left notes for it at the end of `.cache/kr-design/PLAN.md` ("Notes for the SAFE BOX reviser") |
| automatic takeover from `.cache/agent-sdk/TAKEOVER-SPEC.md` | - | free; review before install |

## Laptop bootstrap (once; Git Bash in `C:\Users\NSDAA\CRYPTO`)

    git fetch origin claude/funny-noether-sk1rnh && git show FETCH_HEAD:scripts/sync_state.py > ../sync_state.py && /c/Python314/python.exe -I ../sync_state.py sync && /c/Python314/python.exe -I scripts/sync_state.py install-task

The first `sync` uploads `.cache`, `_wf`, the Claude memory, WIP snapshots of every worktree and
the local-only branches, reads the router inventory (hashes only), and brings this branch's
commits into the laptop's `main`. `install-task` starts the background sync at every logon
(Task Scheduler, or the user's Startup folder when Task Scheduler wants an elevated prompt).
Then the laptop's loop deploys what `.cache/sync-router/manifest.json` lists (today only
`kraken_key_check.py`, RC-KR1: its tests first, its self-check on the router after, rolled back
if that fails).

## Closing the access when the programming is done (the user's decision, 2026-10-17)

The sync access is for the development period only. When the user says the programming is
finished: `python -I scripts/sync_state.py uninstall-task` on the laptop (stops the background
sync), remove the hooks from `.claude/settings.json`, set `"auto_deploy": false` and empty the
`entries` of `.cache/sync-router/manifest.json`, and ask him whether to delete the `sync-state`,
`sync-wip/*` and `sync-backup/*` branches on GitHub (they hold the only copy of some history, so
never without his yes).

## Merge check (`697b659`)

GREEN by the gate's own verdict (cloud run of 2026-10-17, label MERGE-main): ruff check, ruff
format, mypy (exactly the 6 ledger errors), lint-imports (17 of 17 contracts kept), lock verify;
pytest leg A and leg B each 20340 passed, 115 skipped, and exactly the ledger's failures
(5 failed and 3 collection errors per leg, all owned by L6 and L7: the Windows vault). Still open
from MERGE-1: the both-sides audit and the mutation review (they need `.cache/merge-brain/PLAN.md`).

## Checks in a cloud session

A fresh cloud container rebuilds the cloud gate with `sh .cache/cloud-gate/setup.sh` (after the
first sync has brought `.cache`); then `/opt/venv/bin/python /home/user/gate/drive.py LABEL [--src TREE]`.
`_wf/planimpl.js` takes `args.main` (`/home/user/crypto` in the cloud) and then uses this gate.

The gate image needs `deb.debian.org`, which the cloud network refuses. The cloud runs the same
steps with CPython 3.14 and the same hash-pinned locks, as uid 1000, in separate mount
namespaces with the gate's own leg environments, and judges them with the gate's own
`observe()`/`compare()` against `scripts/linux_ledger.json`. The laptop's Docker gate stays the
authority.
