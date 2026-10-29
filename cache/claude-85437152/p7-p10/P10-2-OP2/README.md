# P10-2-OP2 evidence (Claude 85437152, lane P10)

Branch claude/p10-op2, head 2038f8f6024744d63a9bfa4966e1b775c5ca00e1, draft PR #45.

- windows-focused.log: 1060 passed, 40 deselected (Windows, .venv; at f64571844, the tests are unchanged since).
- linux-focused.log: leg B, 983 passed, 40 deselected, GREEN (a9370f8d9..8c645040c tree).
- linux-broad.log: leg B over tests/unit/risk, tests/unit/ctl, tests/integration/risk and
  tests/architecture at f64571844: 12233 passed, 1 failed
  (test_verify_independence::test_verifier_uses_no_risk_calculation_imports; fixed in 2038f8f60).
- linux-final-focused.log: leg B on 2038f8f60, 793 passed, 40 deselected, GREEN (includes the
  failing test above).
- mut/: mutate.py (driver: a scratch copy, the worktree untouched, sha256 restore checks),
  mutation.log, run/results.json, table.md: control M0 95 passed; M1..M16 (18 mutants) all KILLED.
- *.ABORTED.log: two Windows full tests/unit/risk runs stopped at about 1% (too slow on Windows;
  the broad Linux run replaces them). Not evidence of a result.
