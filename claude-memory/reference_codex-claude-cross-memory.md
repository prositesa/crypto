---
name: codex-claude-cross-memory
description: "Where Codex's and Kimi Code's working context lives (their session transcripts; Codex's own memory DB is empty) and how Claude reads them safely, and the reverse"
metadata:
  node_type: memory
  type: reference
  originSessionId: 85437152-55c0-479b-ac80-6607b16cd72c
  modified: 2026-11-07T00:00:00.000Z
---

User 2026-10-22: "ادخلو جوا ذواكر بعض" (the assistants read each other's memories). The rule is in AGENTS.md section 3 ("Cross memory"); this note is the reading recipe it points to.

- Codex's native memory store `C:/Users/NSDAA/.codex/memories_1.sqlite` is EMPTY (0 rows in stage1_outputs, rechecked 2026-11-07). Codex uses THIS Claude memory folder plus docs/HANDOFF.md.
- Codex's working context = its transcripts `C:/Users/NSDAA/.codex/sessions/YYYY/MM/DD/rollout-*-<thread-id>.jsonl`; finished threads are moved to `C:/Users/NSDAA/.codex/archived_sessions/`. Thread names and ids are in `C:/Users/NSDAA/.codex/session_index.jsonl`, but its updated_at can lag, so take the most recently modified rollout. Root Codex still signs claims as 01a187fc. That thread's transcript was archived on 2026-11-05 (`archived_sessions/rollout-2026-10-29T17-07-14-01a187fc-7bd0-75a0-b2c4-d07af93e2528.jsonl`). Root's live continuation since 2026-11-05 is thread `01a1a8b8-0ada-7c71-82dc-c709c3c2de25` (`sessions/2026/11/05/rollout-2026-11-05T01-39-56-01a1a8b8-0ada-7c71-82dc-c709c3c2de25.jsonl`, worktree `C:/Users/NSDAA/.codex/worktrees/p8-gemini/CRYPTO`, still being written on 2026-11-07). Assistant text = records with type response_item, payload.type message, role assistant (content[].text); user text = role user.
- Kimi Code's event log: `C:/Users/NSDAA/.kimi-code/sessions/wd_crypto_32d84ef57596/session_bf64e024-0103-4fc4-8e5a-23450d8276af/agents/main/wire.jsonl` (large, over 60 MB: read only its tail); its app log is `logs/kimi-code.log` in the same session folder.
- Claude's transcripts, for Codex and Kimi: `C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO*/<session-id>.jsonl` (a worktree session has its own key, e.g. `...-CRYPTO--claude-worktrees-<name>`).
- Reading rule, every direction: only the LAST few assistant messages of the latest session for the task; write them as UTF-8 to the scratchpad (the console mangles Arabic); redact long tokens; never copy transcript text into tracked files (transcripts can hold secrets the user pasted); never open auth.json, .sandbox-secrets or config tokens. Compare what you read with HANDOFF's next step.

See [[ai-trader-desktop]] and [[continue-without-asking]].
