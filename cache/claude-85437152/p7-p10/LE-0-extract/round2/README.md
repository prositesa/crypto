# LE-0-extract round 2 (Claude 85437152, branch claude/le1-le2, review findings)

Commits a06a5a563..14a33ea01 (pushed): 352fd7a12 (5.4 table, L7, L9, adapt tests), 8ed4f8d54
(VWAP binding, record tests), cd790b1d7 (LE1 tests), 09abb7841 (world sizes by profile),
14a33ea01 (static rule).

## Files here
- mutate_r2.py: driver (scratch copies under roots/, never the worktree). Mutants: the 30
  planned ones of ../mutate.py, the reviewer's 85 of ../review-strength/own_mutants.py (A22, A23
  replaced by the 5.4 table; A30 removed as unreachable; A24 re-targeted), 58 X mutants of the
  guards added or left untested in round 1.
- mutations.md / .json / mutations-run.log: final run at 14a33ea01, 173 mutants, 172 KILLED,
  1 SURVIVED (LM03-min, the known equivalent defensive min() in m_learn_of).
- mutations-first-run.*: the first run at the same commit (174 mutants with ids N01..N59; N10
  collided with the planned N10 and N30 was an invalid mutant, a syntax error, so both were fixed
  before the final run; same outcome otherwise: 173 KILLED, 1 SURVIVED LM03-min).
- win-learn.log: Windows .venv tests/unit/learn, 416 passed (34.25 s). win-ruff.log, win-mypy.log:
  clean (mypy --strict, 22 files).
- linux-legB-learn.log: linux_gate pytest leg B tests/unit/learn, 416 passed, 0 skipped
  (pytest step 14.1 s). linux-legB-broad.log: tests/unit/learn + tests/architecture +
  tests/unit/scaffold/test_hypothesis.py, 1661 passed, 0 failed, 0 skipped (641.3 s).
- win-thorough-worlds.log: test_worlds.py with --hypothesis-profile=thorough and no
  HYPOTHESIS_PROFILE variable (on a scratch copy, removed after the run): 13 passed in 1214.6 s; EB null
  4,000 x 500 looks 536 s, OFF slow 304 s, OFF fast 261 s, THROTTLE 4,000 reps 112 s.

## Measured EB null cost (sizing of the gate)
Gate horizon 100 (400 x 100 = 40,000 EB updates): 9.2 s Windows, 3.98 s Linux leg B.
Horizon 500 at gate was measured once on Windows: 49.4 s for that one test. PLAN 14 caps the
gate at about 50,000 kernel updates per leg and PLAN 18 sizes the gate from the measured cost,
so 500 looks run at the thorough exit (passed, above). At 500 on Linux the gate would add
about 16 s per leg (estimate from the 100-look time, not measured).
