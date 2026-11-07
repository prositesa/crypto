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

**How to apply:** at session start (after sync) run it with `--seed` only if the seen file is missing, then start the watcher; restart it after every wake-up. Related: [[feedback_errors-become-rules]], [[project_pr-workflow]].
