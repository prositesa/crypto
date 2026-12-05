"""README: the frozen core invariants (.cache/si-design/PLAN.md sections 4.3, 4.9 and 6; task SI0).

What lives here: the frozen tests that every candidate release of the program must pass, run
against the CANDIDATE code but always taken from the ACTIVE safe-box release (TW11): the attest
invariant (tests/invariants/test_attest.py, INVARIANT), the frozen FakeGuard that the risk engine's
tests use (P4 AMENDMENT 8, R9 INDEP-02 and R11), and the core invariants of the later SI tasks.

Rules (si-design 4.9):

* every file here is class SAFE_BOX: changed only with two reviewers from two other vendors and
  his approval; its sha256 is in src/trader_safebox/data/MANIFEST.toml;
* a frozen file carries the header line ``# FROZEN: invariant`` or ``# FROZEN: pin <bound data
  path>`` and is listed with that kind in MANIFEST (tests/safebox/frozen/test_boundary.py asserts
  it); removing or changing an AST node of an INVARIANT file is LOCKED, adding a test function is
  SAFE_BOX;
* the suite has its own ``pytest.ini`` and runs with ``--confcutdir tests/invariants`` (C26), so
  a candidate's conftest.py is never loaded for it.

Task SI0 creates the directory, this README and the ini; it holds no test yet.
"""
