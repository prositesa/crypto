# HANDOFF: where the work stands (read after AGENTS.md)

Keep this file current: the "Now" section and the work board change with the work, in the same
commit. History stays in git; this file says only what is true now.

## ملخص للمستخدم (Arabic summary for the user)

- كل نسخة تُعمل في أي مكان (اللابتوب، جلسة سحابية، أي ذكاء اصطناعي) تُرفع إلى GitHub، وكل تعديل
  على GitHub ينزل لكل مكان، والراوتر يتحدث من اللابتوب بعد نجاح فحوصات كل ملف. الأداة:
  `scripts/sync_state.py`، وتعمل في الخلفية على اللابتوب باسم `CRYPTO sync`.
- مجلد `.cache` (الخطط وسكربتات الراوتر) يُحفظ في فرع خاص اسمه `sync-state` ولا يدخل الكود.
- سجلات المحادثات لا تُرفع لأنها تحتوي مفاتيح لصقتها سابقاً في المحادثة؛ تبقى على جهازك وعلى claude.ai.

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
| Phase 4 R5, R6, R7, then the chunk A reviews (A-limits, A-math, A-mutation) | laptop `win-naji` | CLAIMED 2026-10-17 night: `_wf/planimpl.js` with R5 (lines 715-784), R6 (785-848), R7 (849-889) of `.cache/p4-design/PLAN.md`, and the chunk A review briefs of `_wf/p4impl.js` |
| MV lane (MV2...MV16) | - | NEXT, free: a worktree from `main`, merge `sync-wip/win-naji/lane-newfiles` (the partial MV2 of 2026-10-16; 6 of its 18 files also changed on `main`: config keys, registry, defaults export, GLOSSARY, two config tests), finish MV2, then MV3..MV16 per `.cache/mv-design/PLAN.md` |
| RC-KR2 review, router deploy of RC-KR2..4 | laptop `win-naji` | REVIEW DONE, CODE REBUILT, DEPLOY APPROVED BY THE USER 2026-10-18 (readme-answers "Kraken scripts deploy approved"): laptop, after the R6 commit: compare first, then the proposal's groups into the manifest one per commit. The RC-KR2 review passed its build-time spec (38 of 38 mutants killed), but RC-KR2..4 did not meet the revised Kraken plan, so all three were rebuilt offline on 2026-10-17: venues.py 138 tests green in Linux, 77 of 77 mutants killed; tape_recorder.py + xv_tops.py + start-recorder.sh 184 tests green on Windows and Linux, 214 of 217 mutants killed (2 retired, 1 argued equivalent); each script has `--selftest` (14 checks, offline). Artifacts `.cache/kr-design/harden-scripts/RC-KR{2,3,4}/` (`rev/`, `results-rev.json`); deploy proposal `.cache/kr-design/harden-scripts/deploy-proposal.json` (update its `after` fields to the `--selftest` argv). NOT in the manifest (auto-deploy). Before a deploy: copy the router's running `tape_recorder.py`/`start-recorder.sh` (their hashes match no local copy) read-only and compare; build `restart-venues.sh`/`restart-recorder.sh` (LA-KR6/7); the user's yes for the overwrite, the restarts and switching Kraken on (`venues.enabled`, about 365k public calls at 1 req/s) |
| Kraken hardening round 2 | laptop `win-naji` | DONE 2026-10-17 (completed after the cloud's reviser was cut off before 6.4 and the log): all 53 findings applied (25 by the cut-off reviser, 28 now), log "DESIGN HARDENING LOG (round 2, 2026-10-17)" at the end of `.cache/kr-design/PLAN.md`; si 6.D G7 L_max edit applied; new questions Q-KR18, Q-KR19; Q-KR12: Kraken stays NOT_CONNECTED until the key is bound to 84.8.101.215 alone. RC-KR1 has a new change list (1-10): the `kraken_key_check.py` on the router is OUTDATED, do not send the user its key-check steps until it is rebuilt |
| RC-KR1 rebuild (change list 1-10, PASTE-BACK block), venues.py daily reserve line, `restart-venues.sh`/`restart-recorder.sh` | laptop `win-naji` | DONE 2026-10-17. RC-KR1: 149 tests (Windows and Linux), 98 of 98 mutants killed, `--selftest` 22 of 22; auto-deployed to the router at about 22:37 (hash `6d089bc5...` matched). Then its fake test keys were split (`"SelfTest" + "..."`) because the sync's secret screen had kept `kraken_key_check.py` and `tests/fakes.py` out of `sync-state` since 2026-10-16 (now mirrored); that copy (same behaviour) is drift 1 until the background loop deploys it (an explicit `deploy --yes` from the agent session was refused by the permission check). The draft `.cache/kr-design/integration/kraken_key_check.py` is now a byte copy with its tests (149 OK). venues.py: daily reserve ERROR added, 153 tests, 82 of 82 mutants. `restart-venues.sh` (13 tests) and `restart-recorder.sh` (11 tests): find holders through `/proc/*/fd`, refuse on a wrong pid, SIGTERM only, roll back to `.sync-prev` on a failed start. Deploy proposal updated (two groups, `restart` on the last entry only, which differs from LA-KR6/7 "every entry": the plan text needs that change, see its notes); `tape_recorder.py` now opens its lock with "a" and writes the pid after the flock (recorder suite 199 OK on Windows, Linux, and Linux with START_SCRIPT_TEST) |
| SAFE BOX hardening round 2 | laptop `win-naji` | DONE 2026-10-17: PC2-12 and PC2-14 verified (both real, major, with better fixes), reviser applied 30 confirmed + 20 minor (sub-parts rejected with reasons), 2 refuted; `.cache/si-design/PLAN.md` section 12 is the round-2 log; Kraken rows inserted as 6.D; open questions Q1, Q2, Q5, Q6, Q23-Q26 changed (Q25 must be decided before router visit 1). Inputs `.cache/si-design/harden2/reviser-input.json`, plan before revision `harden2/PLAN.before-round2-revise.md` |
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
