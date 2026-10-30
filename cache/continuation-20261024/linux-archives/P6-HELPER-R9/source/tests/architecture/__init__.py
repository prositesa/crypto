"""Boundary test of Step 1b (ARCHITECTURE.md AR-P-01 exit key ``boundary_test``).

* ``test_import_contracts``: the import-linter contracts of pyproject.toml hold on the tree, and
  each one is broken, alone, by its own violating fixture.
* ``test_process_boundaries``: the same process boundaries re-derived from the syntax trees, plus
  the lock-closure check of every third-party import.
* ``test_tripwires``: static tripwires for the Step 1b scope law and the code rules.
* ``rules/``: the rule implementations (proven able to fail by ``tests/unit/boundary``).

Run them in the Linux runner (the product is Linux only since 2026-10-15):
``python -I scripts/linux_gate.py pytest -- tests/architecture tests/unit/boundary`` and
``python -I scripts/linux_gate.py tool lint-imports``.
"""
