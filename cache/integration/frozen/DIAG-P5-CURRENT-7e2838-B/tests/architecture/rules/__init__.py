"""Static rules of the Step 1b boundary test (ARCHITECTURE.md AR-R-01, AR-P-01, AR-D-07).

Each module holds one family of rules as plain functions over a parsed ``ast.Module``, so the
same function runs on the real tree (tests/architecture) and on a deliberately violating
snippet (tests/unit/boundary). A rule that cannot fail is worthless: every rule has a
violating snippet in tests/unit/boundary that it must flag.
"""
