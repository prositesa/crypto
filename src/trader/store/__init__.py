"""Store: the only SQLite opener (single-writer guard, graded SQLite release, migrations).

Owner document: ARCHITECTURE.md AR-D-07 (SW-1..SW-5), AR-DB-01..AR-DB-03 and GLOSSARY.md 1.10.
Filled in: Phase 1 opener/grade/guard and Phase 5 E4 numbered STRICT migrations,
    single-writer executor, typed repositories, DbJournal, risk storage and per-file audit.

Step 1b content: ``Store`` (opens ``core.db`` and ``market.db``), ``WriterConnection`` and
``ReaderConnection``, the OS-level ``WriterLock`` keyed on the identity of the database file
(``DatabaseFile``), the volume grade (``VolumeAssessment``), the release grade (PASS, WARN,
BLOCKER) with its invariant report, and the VP-07 measurement. E4 lives in migrate,
writer_thread, repos, journal_db and admin.audit; backup acceptance remains separate.
"""

from trader.store.connection import (
    CheckpointMode,
    CheckpointResult,
    ReaderConnection,
    Row,
    SqlValue,
    WriterConnection,
    WriteResult,
)
from trader.store.database_file import DatabaseFile, resolve_database_file
from trader.store.errors import (
    ReadOnlyViolationError,
    SqliteGradeBlockerError,
    StatementRefusedError,
    StoreError,
    StoreRefusal,
    WriterLockHeldError,
)
from trader.store.grade import (
    InvariantResult,
    InvariantStatus,
    SqliteGrade,
    SqliteGradeRecord,
    grade_release,
    is_fixed_release,
    parse_sqlite_version,
)
from trader.store.runtime_facts import SqliteRuntimeFacts, collect_runtime_facts
from trader.store.settings import (
    DatabaseSettings,
    SynchronousMode,
    core_database_settings,
    market_database_settings,
)
from trader.store.store import Store, measured_sqlite_version
from trader.store.volume import VolumeAssessment, VolumeGrade
from trader.store.writer_lock import (
    EventLockWaiter,
    HolderInfo,
    LockAcquisition,
    LockWaiter,
    WriterLock,
    lock_path_for,
)

__all__ = [
    "CheckpointMode",
    "CheckpointResult",
    "DatabaseFile",
    "DatabaseSettings",
    "EventLockWaiter",
    "HolderInfo",
    "InvariantResult",
    "InvariantStatus",
    "LockAcquisition",
    "LockWaiter",
    "ReadOnlyViolationError",
    "ReaderConnection",
    "Row",
    "SqlValue",
    "SqliteGrade",
    "SqliteGradeBlockerError",
    "SqliteGradeRecord",
    "SqliteRuntimeFacts",
    "StatementRefusedError",
    "Store",
    "StoreError",
    "StoreRefusal",
    "SynchronousMode",
    "VolumeAssessment",
    "VolumeGrade",
    "WriteResult",
    "WriterConnection",
    "WriterLock",
    "WriterLockHeldError",
    "collect_runtime_facts",
    "core_database_settings",
    "grade_release",
    "is_fixed_release",
    "lock_path_for",
    "market_database_settings",
    "measured_sqlite_version",
    "parse_sqlite_version",
    "resolve_database_file",
]
