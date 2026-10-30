"""The numbered STRICT SQL migrations of the store (0001_core.sql and onward): data, not code.

Owner document: ARCHITECTURE.md AR-D-07 (SW-1..SW-5) and AR-DB-01..AR-DB-03.
Filled in: Phase 5 E4 numbered per-file migrations. ``trader.store.migrate`` reads each file by
    its registered version and name through ``importlib.resources`` and checksums its bytes; this
    module holds no code, so the directory is a regular package and never an implicit namespace.
"""
