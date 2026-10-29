# LE-0-extract mutations (2026-10-29 11:58:42, Windows .venv, scratch copy C:\Users\NSDAA\CRYPTO\.cache\claude-85437152\p7-p10\LE-0-extract\mutroot)

| Id | Mutation | File | Result | First failing test | s |
|---|---|---|---|---|---|
| baseline | none | - | PASS | 204 passed in 28.11s | 30 |
| LM03-min | m_learn_of defensive min() removed (expected equivalent) | src/trader_domain/learn_adapt.py | SURVIVED | 204 passed in 23.31s | 25 |
| LM28 | HOLD lets NEUTRAL through | src/trader_domain/learn_adapt.py | KILLED | FAILED tests/unit/learn/test_adapt.py::test_hold_allows_tighten_but_blocks_neutral | 2 |
| LM30 | unreadable freeze state treated as OFF | src/trader_domain/learn_adapt.py | KILLED | FAILED tests/unit/learn/test_adapt.py::test_unreadable_full_and_restore_freeze_refuse_changes[None] | 2 |
