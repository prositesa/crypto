---
name: mybot-router-autostart-reminder
description: Reminder owed to the user at the very end of mybot - add the router scheduler that restarts container mybot if it stops
metadata:
  node_type: memory
  type: project
  originSessionId: 3e576a17-98d5-4fd5-b94e-ceea59dd4ff0
  modified: 2026-12-09T13:01:49.492Z
---

2026-12-09: user said the temporary router scheduled task (auto-start container `mybot` when found stopped) is a protection step to do LATER, and told me to remind him when everything else is finished.

**Why:** the scanner backlog crash (fixed in PR #656) stops the container ~40 min after start; a scheduler only covers gaps, it is a permanent router setting so it needs his go-ahead (he gave it for "later").

**How to apply:** do NOT add it now. When all phases/rows are closed, remind him once in Arabic and then add it (ssh via botops agent, no firewall/user changes).
