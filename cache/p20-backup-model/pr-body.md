## Owner

Kimi Code session_bf64e024 (win-naji), within the user's independent logical-only continuation. Other LE0 enums already exist on PR44 and admin_wire has its Phase5 owner; neither is duplicated or replaced here.

## Scope

Pure FN27 retention planning for verified snapshots, with no actual snapshot, deletion, restore, database, filesystem, runtime or router action.

- `src/trader_domain/backup_model.py`
- `tests/unit/domain/test_backup_model.py`

The model pins 4 recent six-hour snapshots, 14 daily, 8 weekly and 5 pre-activation snapshots per kind, with a 50 GiB cap. It prunes oldest eligible rows first, never deletes the newest of a kind, refuses duplicate/unverified snapshots, and fails closed when the cap cannot be met without deleting a newest row.

## Checks

- Host: 24 passed; Ruff check, format and strict mypy GREEN.
- Preserved failures: 22 passed + 2 fixture failures (newest timestamp and cap expectations), corrected only in the fixtures. Two mypy redundant-expression findings were repaired with an object-typed verification helper, without weakening validation.
- FIRST changed-source x86 P20-BACKUP-MODEL-A and B: 1410 passed each (new24 + architecture), zero fail/error/skip/deselected, 2017-file snapshots on exact source `d72dbbf1fd6ea8358ac21b094ade71a1aebb3b63`.
- Evidence: `.cache/p20-backup-model/{host,native}.json`.

This is not a full gate, an actual snapshot/restore, FN27 completion or Phase 20 acceptance. The PR remains DRAFT.
