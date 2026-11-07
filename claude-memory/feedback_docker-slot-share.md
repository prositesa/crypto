---
name: feedback_docker-slot-share
description: "Never hold all 6 laptop Docker gate slots; keep at most 4 so Codex's runs are not starved"
metadata:
  node_type: memory
  type: feedback
  originSessionId: 85437152-55c0-479b-ac80-6607b16cd72c
  modified: 2026-11-06T18:36:30.053Z
---

Keep at most 4 of the 6 `trader-linux-slot-*` Docker slots busy with my own gates and legs at any time; leave 2 for Codex.

**Why:** 2026-11-06 Claude ran three full train gates at once (6 slots for about 2.5 h). Codex's SafeBox installed-role smoke run and admin-audit run sat waiting the whole time, and the user noticed it «سموك تيست له خمس ساعا». When Claude stopped one gate, Codex's two waiting runs took the slots within seconds.

**How to apply:** before starting a gate or leg, count `docker ps --format "{{.Names}}" | grep -c "^trader-linux-slot-"` and how many are mine (mount path under my worktrees); a full gate takes 2 slots. Queue my extra gates (`_wf/claude-85437152/gate_when_free2.sh <worktree> <label> <maxbusy>`, mirrored through sync-state with a threshold that leaves 2 free) instead of starting them. When the user asks about a long-running test, check who is waiting on slots first. Related: [[feedback_lean-agent-use]], [[project_pr-workflow]].
