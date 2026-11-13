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
| p10 | 861c5a36b | GREEN | 28 | RED failed 1, passed 18617 (PROVEN_CLEAN_AND_UNCHANGED) | RED failed 1, passed 18617 (PROVEN_CLEAN_AND_UNCHANGED) |
| p9 | fc2936ea9 | GREEN | 6 | RED failed 1, passed 7067 (PROVEN_CLEAN_AND_UNCHANGED) | RED failed 1, passed 7067 (PROVEN_CLEAN_AND_UNCHANGED) |
| p17 | 9fbd6d51b | GREEN | 29 | GREEN passed 4219 (PROVEN_CLEAN_AND_UNCHANGED) | GREEN passed 4219 (PROVEN_CLEAN_AND_UNCHANGED) |
| p19 | 88dd9bdbd | GREEN | 13 | GREEN passed 2380 (PROVEN_CLEAN_AND_UNCHANGED) | GREEN passed 2380 (PROVEN_CLEAN_AND_UNCHANGED) |
| p8 | e3d88f4e0 | GREEN | 15 | GREEN passed 9621 (PROVEN_CLEAN_AND_UNCHANGED) | GREEN passed 9621 (PROVEN_CLEAN_AND_UNCHANGED) |
| p7 | 0eb40fd6b | GREEN | 3 | GREEN passed 1521 (PROVEN_CLEAN_AND_UNCHANGED) | GREEN passed 1521 (PROVEN_CLEAN_AND_UNCHANGED) |
| p14 | 3caaf9b6c | GREEN | 21 | GREEN passed 2883 (PROVEN_CLEAN_AND_UNCHANGED) | GREEN passed 2883 (PROVEN_CLEAN_AND_UNCHANGED) |

## p20 leg A failed tests (1 listed, max 60)
- tests/unit/domain/test_release_model_mutants.py::test_mutant_turns_its_control_red[exactly 10 GiB refused]

## p20 leg B failed tests (1 listed, max 60)
- tests/unit/domain/test_release_model_mutants.py::test_mutant_turns_its_control_red[exactly 10 GiB refused]

## p10 leg A failed tests (1 listed, max 60)
- tests/unit/scanner/test_bar_context.py::test_the_readings_replay_exactly_from_the_declared_windows

## p10 leg B failed tests (1 listed, max 60)
- tests/unit/scanner/test_bar_context.py::test_the_readings_replay_exactly_from_the_declared_windows

## p9 leg A failed tests (1 listed, max 60)
- tests/unit/brain/test_candidates.py::test_an_owner_control_holds_and_its_mutant_turns_it_red[owner-journal-custody]

## p9 leg B failed tests (1 listed, max 60)
- tests/unit/brain/test_candidates.py::test_an_owner_control_holds_and_its_mutant_turns_it_red[owner-journal-custody]

