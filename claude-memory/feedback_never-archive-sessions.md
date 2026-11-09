---
name: feedback_never-archive-sessions
description: "Never archive, clear or delete any conversation/session (this one or any other), and never offer to"
metadata:
  node_type: memory
  type: feedback
  originSessionId: 85437152-55c0-479b-ac80-6607b16cd72c
  modified: 2026-11-09T08:18:18.297Z
---

Never archive, clear or delete a conversation or session: not this one, not a session I started, not another
assistant's. Do not offer "archive" buttons in wrap_up either.

**Why:** the user said on 2026-11-09 «لاعاد تارشف المحادثه او تحذفها». The app's own auto-archive settings
(auto_archive_on_pr_close, auto_archive_inactive_days) were already Off when checked, so the only source left is
an assistant action.

**How to apply:** never call archive_session, clear_session or delete_session. Never pass the `archive` action in
wrap_up. If the app itself ever archives something, tell the user and leave the setting to him. Related:
[[feedback_arabic-only]].
