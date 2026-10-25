"""The tests of the safe box (.cache/si-design/PLAN.md section 4.3; class SAFE_BOX, section 4.9).

* ``frozen/``: the frozen tests. Each carries the header line ``# FROZEN: invariant`` or
  ``# FROZEN: pin <bound data path>`` and is listed with that kind in
  src/trader_safebox/data/MANIFEST.toml (``frozen/test_boundary.py`` asserts both).
* ``test_wire_parity.py``: the safe-box wire and its L0 mirror trader_domain.guard_wire are equal
  in both directions (C28).
* ``test_wire_codec.py``: the canonical JSON codec of both refuses what it must.

The suite has its own ``pytest.ini`` (it never needs tests/conftest.py); from task SI14 on the gate
also runs it a second time with that ini and ``--confcutdir`` (si-design 5.2 (a)). It runs inside
the full suite of the gate as well. Every file here is a safe-box file with its sha256 in
MANIFEST.toml.
"""
