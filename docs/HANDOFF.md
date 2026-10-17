# HANDOFF: where the work stands (read after AGENTS.md)

Keep this file current: the "Now" section and the work board change with the work, in the same
commit. History stays in git; this file says only what is true now.

## ملخص للمستخدم (Arabic summary for the user)

- كل نسخة تُعمل في أي مكان (اللابتوب، جلسة سحابية، أي ذكاء اصطناعي) تُرفع إلى GitHub، وكل تعديل
  على GitHub ينزل لكل مكان، والراوتر يتحدث من اللابتوب بعد نجاح فحوصات كل ملف. الأداة:
  `scripts/sync_state.py`، وتعمل في الخلفية على اللابتوب باسم `CRYPTO sync`.
- مجلد `.cache` (الخطط وسكربتات الراوتر) يُحفظ في فرع خاص اسمه `sync-state` ولا يدخل الكود.
- سجلات المحادثات لا تُرفع لأنها تحتوي مفاتيح لصقتها سابقاً في المحادثة؛ تبقى على جهازك وعلى claude.ai.

## Now (2026-10-17, cloud session `claude/funny-noether-sk1rnh`)

- The laptop session (claude.ai session "UQCO production trading platform") hit the weekly
  usage limit on 2026-10-16 06:37 UTC; it resets 2026-10-22 07:00 UTC (10:00 Riyadh). On
  2026-10-17 the user committed the brain stage A merge himself: `697b659` = merge of `7422441`
  (Phases 1-3 hardened, router image 0.1.2, Linux port chunk A L1-L5, Phase 4 R0-R4 risk L0,
  multi-venue MV0-MV1) and `9956bf2` (brain stage A B0-B5). No conflict markers remain; 18 files
  carry changes of both sides.
- This cloud session built the three-way sync (`scripts/sync_state.py`) so that work continues
  from any place without loss, and checked the merge (section "Merge check" below).
- The laptop ran the bootstrap on 2026-10-17 (machine `win-naji`): `.cache` and `_wf` are in
  `sync-state` (57309 files; 2866 skipped and listed in `machines/win-naji.json`, among them
  false hits of the secret filter such as `.cache/okx-check/kraken_key_check.py`), `main` carries
  this work, and the background task `CRYPTO sync` runs on the laptop.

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
| three-way sync, handoff docs, merge check | cloud `claude/funny-noether-sk1rnh` | done; waiting for the laptop bootstrap |
| merge reviews (both-sides, hazards, mutation) on `697b659` | cloud `cloud-funny-noether` | in progress |
| Phase 4 R5-R7 | cloud `cloud-funny-noether` | claimed; starts after the merge reviews |
| MV lane (MV2...MV16) | - | next; the partial MV2 of 2026-10-16 is saved as `sync-wip/win-naji/lane-newfiles` (18 files) |
| RC-KR2 review, router deploy of RC-KR1..4 | - | waiting for `.cache`; deploy from the laptop |
| Kraken and SAFE BOX hardening round 2 | cloud `cloud-funny-noether` | in progress (`_wf/design_harden.js`, args.root = the cloud clone) |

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
