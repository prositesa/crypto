"""Boundary test of Step 1b (ARCHITECTURE.md AR-P-01 exit key ``boundary_test``).

* ``test_import_contracts``: the import-linter contracts of pyproject.toml hold on the tree, and
  each one is broken, alone, by its own violating fixture.
* ``test_process_boundaries``: the same process boundaries re-derived from the syntax trees, plus
  the lock-closure check of every third-party import.
* ``test_tripwires``: static tripwires for the Step 1b scope law and the code rules.
* ``rules/``: the rule implementations (proven able to fail by ``tests/unit/boundary``).

Run ``.venv/Scripts/python.exe -m pytest tests/architecture tests/unit/boundary`` (add
``-p no:cacheprovider``) and ``.venv/Scripts/lint-imports.exe --cache-dir .cache/import-linter-X``.
"""
