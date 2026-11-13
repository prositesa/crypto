# Linux legs of Claude's phase-lane branches (first runs; measurement only, no commit)

User request 2026-11-13: run every lane's checks that need no quota and document them. Each lane: detached frozen worktree .claude/worktrees/c85-lane-<lane> at the exact origin head, the pre-gate's affected set, legs A and B through run_with_receipt.py. Logs: linux-runs/<label>/ in this folder; receipts: .cache/integration/receipts/.

| lane | head | pre-gate | affected | leg A | leg B |
|---|---|---|---|---|---|
| p15 | 30fe38481 | GREEN | 7 | GREEN passed 1953 (PROVEN_CLEAN_AND_UNCHANGED) | GREEN passed 1953 (PROVEN_CLEAN_AND_UNCHANGED) |

