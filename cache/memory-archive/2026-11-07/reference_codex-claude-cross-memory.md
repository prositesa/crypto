---
name: codex-claude-cross-memory
description: "Where Codex's working memory lives (session transcripts; its own memory DB is empty) and how Claude reads it safely, and the reverse"
metadata:
  node_type: memory
  type: reference
  originSessionId: 85437152-55c0-479b-ac80-6607b16cd72c
  modified: 2026-10-22T14:06:53.419Z
---

User 2026-10-22: "ادخلو جوا ذواكر بعض" (Claude and Codex read each other's memories).

- Codex's native memory store `C:/Users/NSDAA/.codex/memories_1.sqlite` is EMPTY (0 rows in
  stage1_outputs, checked 2026-10-22). Codex uses THIS Claude memory folder plus docs/HANDOFF.md
  (AGENTS.md "Shared memory"), so Codex already reads Claude's memory.
- Codex's working context = its transcripts: `C:/Users/NSDAA/.codex/sessions/YYYY/MM/DD/rollout-*-<thread-id>.jsonl`;
  thread names and ids in `C:/Users/NSDAA/.codex/session_index.jsonl` (the R11 thread is
  01a16039-a535-7ca0-9f5f-3036fa31388a, "أكمل العمل الحالي"). Assistant text = records with
  type response_item, payload.type message, role assistant (content[].text); user text = role user.
  Read only the LAST few messages, write them as UTF-8 to the scratchpad (the console mangles
  Arabic), redact long tokens, never copy transcript text into tracked files: transcripts can hold
  secrets the user pasted. Never open auth.json, .sandbox-secrets or config tokens.
- Claude's transcripts for Codex to read: `C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO*/<session-id>.jsonl`
  (a worktree session has its own key, e.g. ...-CRYPTO--claude-worktrees-project-status-remaining-dd262f).
- Check 2026-10-22: Codex's last R11 message (11:52 UTC) = "starting the whole gate", exactly
  HANDOFF's NEXT; the bridge works when every step's result and NEXT go into HANDOFF.
- Kimi Code (joined the balance 2026-10-23, readme-answers): its session logs live at
  `C:/Users/NSDAA/.kimi-code/sessions/wd_crypto_32d84ef57596/` (event log wire.jsonl). The same
  reading rule applies both ways: LAST few assistant messages only, UTF-8 to scratchpad, never
  into tracked files. Kimi reads Claude's and Codex's transcripts the same way.

See [[ai-trader-desktop]] and [[continue-without-asking]].
