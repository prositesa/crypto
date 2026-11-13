# Linux legs of Claude's phase-lane branches (first runs; measurement only, no commit)

User request 2026-11-13: run every lane's checks that need no quota and document them. Each lane: detached frozen worktree .claude/worktrees/c85-lane-<lane> at the exact origin head, the pre-gate's affected set, legs A and B through run_with_receipt.py. Logs: linux-runs/<label>/ in this folder; receipts: .cache/integration/receipts/.

| lane | head | pre-gate | affected | leg A | leg B |
|---|---|---|---|---|---|
| p15 | 30fe38481 | GREEN | 7 | GREEN passed 1953 (PROVEN_CLEAN_AND_UNCHANGED) | GREEN passed 1953 (PROVEN_CLEAN_AND_UNCHANGED) |
| p20 | 805d39abe | GREEN | 9 | RED failed 1, passed 2370 (PROVEN_CLEAN_AND_UNCHANGED) | RED failed 1, passed 2370 (PROVEN_CLEAN_AND_UNCHANGED) |
| p18 | bf9069ae6 | GREEN | 11 | GREEN passed 3931 (PROVEN_CLEAN_AND_UNCHANGED) | GREEN passed 3931 (PROVEN_CLEAN_AND_UNCHANGED) |
| p16 | 6db9819ea | GREEN | 8 | GREEN passed 2900 (PROVEN_CLEAN_AND_UNCHANGED) | GREEN passed 2900 (PROVEN_CLEAN_AND_UNCHANGED) |
| p14 | 97aad5dbe | RED | 0 | NOT_RUN  (no receipt) | NOT_RUN  (no receipt) |
| p13 | cae1880dc | GREEN | 13 | GREEN passed 2824 (PROVEN_CLEAN_AND_UNCHANGED) | GREEN passed 2824 (PROVEN_CLEAN_AND_UNCHANGED) |
| p12 | 4daa53a18 | RED | 0 | NOT_RUN  (no receipt) | NOT_RUN  (no receipt) |
| p11 | eef5a6b87 | RED | 0 | NOT_RUN  (no receipt) | NOT_RUN  (no receipt) |

## p20 leg A failed tests (1 listed, max 60)
- tests/unit/domain/test_release_model_mutants.py::test_mutant_turns_its_control_red[exactly 10 GiB refused]

## p20 leg B failed tests (1 listed, max 60)
- tests/unit/domain/test_release_model_mutants.py::test_mutant_turns_its_control_red[exactly 10 GiB refused]

