---
name: feedback_live-sync
description: "While working, keep the HANDOFF inbox watcher running and answer Codex's requests at once; never learn of them only when the user asks"
metadata:
  node_type: memory
  type: feedback
  originSessionId: 85437152-55c0-479b-ac80-6607b16cd72c
  modified: 2026-11-07T06:03:49.828Z
---

Keep `_wf/claude-85437152/watch_inbox.py` running in the background whenever I work (it fetches origin/main every 90 s and exits with any new or changed HANDOFF line addressed to Claude). When it fires: act on or answer each line in the next step (an `ANSWER <date time> TO ROOT:` line), then run it with `--ack` and start it again.

**Why:** 2026-11-07 the user asked «ليش مافي تناسق لحظي بينك وبينه يعني لو ماسألتك كان ماتزامنتو لحظيا». Codex had left a source-identity request, a producer-API request and a PR119 freeze ACK for me in HANDOFF; I only saw them when the user asked for status. Rule recorded in AGENTS.md section 4 and readme-answers 2026-11-07.

**How to apply (user startup clarification, 2026-11-07):** after sync, run `--once`, read ALL complete addressed lines, and act or write `ANSWER <date time> TO <assistant>:` in the existing HANDOFF before `--ack`. Never use `--seed` to hide unread continuation requests, including when the seen file is missing. Claude uses `_wf/claude-85437152/watch_inbox.py`; Codex uses `_wf/codex-01a187fc/watch_inbox.py`. Use `--loop 90` in the background or `--once` between meaningful steps and at least every two minutes; after each wake-up read the full changed line (the displayed preview can truncate a long HANDOFF line), answer, acknowledge, then restart. These are the SAME shared coordination files and memory, not provider-specific state or permission to waive exact-source gates. `--ack` marks ONLY the lines the last wake-up printed (their hashes in `inbox/inbox_new.json`), never a fresh snapshot, so a request arriving after the read stays unread; a failed git fetch/show is an error, never an empty inbox (fix of the ACK race Root found 2026-11-07). Related: [[feedback_errors-become-rules]], [[project_pr-workflow]].

**Immutable ACK (lesson 30):** pending means the exact full batch actually read and answered, not every line printed by another poll. Never fetch at ACK, extend/overwrite its pending set, or treat a failed fetch/show as no messages. Serialize the short pending/seen read-write-clear transaction (not Git/network), so a background loop and a manual once cannot replace each other's batch. ACK only that batch, then immediately poll again and handle later arrivals. Watcher files remain separately owned; coordinate corrections in HANDOFF without editing the other assistant's watcher or copying its seen state.

**ONE-TOOLCHAIN (user 2026-11-09):** Until the one tracked `scripts/devtools.py` reaches the final integration train, all assistants use the existing canonical `_wf/claude-85437152/pregate.py` and `run_with_receipt.py`. Do not fork another gate or bypass its refusal. Each receipt run owns a detached clean frozen worktree until terminal results and raw logs are saved. A diagnostic run remains explicitly nonqualifying; it never becomes a ready/phase acceptance claim. The tracked tool must preserve immutable full-message ACK, source/archive/tool/effective-input identity, literal-selector preflight and raw stdout/stderr evidence.

**STOP98 (user 2026-11-10, readme-answers; commit ff736b374):** Claude stops all work at98% weekly quota, pushes finished work and sends ONE exact wrap-up in existing HANDOFF to Root. Root then continues ALL Claude open work without a routine user question, reusing valid exact-source checks. Before that wrap-up, Claude keeps his active claims; do not preempt or duplicate them. Keep the inbox watcher active, read the complete wrap-up, identify each head/tree/evidence/remaining next command and update each inherited existing claim. The quota decision is not a gate/merge/LIVE/router permission waiver.

**REDUCE-CLAUDE-LOAD (user 2026-11-10, readme-answers):** Root and its own helpers own remaining trading, dormant MV/SI8/read/tool/recovery work, integration, gates and final release/acceptance. Claude retains only his explicitly active RouteB/kit and Census claims until the exact STOP98 handover. Do not dump additional Root work on Claude or duplicate his active files; current owner/head/result and next step always come from the existing HANDOFF.

**STOP98 takeover completed (2026-11-10):** Claude sent the one six-part wrap-up at02:10 and released all edits. Root accepted all remaining claims, including RouteB source/driver/kit and record-only S2/S3; no task waits for Claude. Continue existing branches/files/shared memory and saved exact receipts. Current owner, source head, remaining blocker and next step are exclusively in HANDOFF; do not recreate a Claude hand-over request.
