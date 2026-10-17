"""Refusals of the Store. Every refusal is fail-closed: nothing is left open when one is raised.

A refusal names a ``StoreRefusal`` code (stable, machine readable) and carries a human message.
The core maps them to HALTED during the database part of the preflight (ARCHITECTURE.md AR-M-06,
AR-D-07); this module does not know the state machine.
"""

from enum import StrEnum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from trader.store.grade import SqliteGradeRecord
    from trader.store.writer_lock import HolderInfo


class StoreRefusal(StrEnum):
    """Why the Store refused to open, or to continue with, a database."""

    PLATFORM_UNSUPPORTED = "PLATFORM_UNSUPPORTED"
    PATH_INVALID = "PATH_INVALID"
    VOLUME_NOT_LOCAL_FIXED = "VOLUME_NOT_LOCAL_FIXED"
    WRITER_LOCK_HELD = "WRITER_LOCK_HELD"
    WRITER_ALREADY_OPEN = "WRITER_ALREADY_OPEN"
    SQLITE_TOO_OLD = "SQLITE_TOO_OLD"
    SQLITE_API_MISSING = "SQLITE_API_MISSING"
    SQLITE_GRADE_BLOCKER = "SQLITE_GRADE_BLOCKER"
    NOT_WAL = "NOT_WAL"
    PRAGMA_MISMATCH = "PRAGMA_MISMATCH"
    DATABASE_MISSING = "DATABASE_MISSING"
    OPEN_FAILED = "OPEN_FAILED"
    READ_ONLY_VIOLATION = "READ_ONLY_VIOLATION"
    STATEMENT_REFUSED = "STATEMENT_REFUSED"
    TRANSACTION_STATE = "TRANSACTION_STATE"
    STORE_CLOSED = "STORE_CLOSED"
    HANDLE_CLOSED = "HANDLE_CLOSED"
    INVALID_ARGUMENT = "INVALID_ARGUMENT"


class StoreError(Exception):
    """Base class of every Store refusal."""

    def __init__(self, refusal: StoreRefusal, message: str) -> None:
        """Create a refusal with its stable code and a message for the operator."""
        super().__init__(f"{refusal.value}: {message}")
        self.refusal = refusal
        self.message = message


class WriterLockHeldError(StoreError):
    """The OS-level writer lock of a database file is held by another handle.

    ``holder`` is what the holder wrote into the lock file. It is diagnostic only: it may be
    missing, partial or stale, and is never used to decide whether the lock is free (the OS
    answers that).
    """

    def __init__(self, message: str, holder: "HolderInfo | None") -> None:
        """Create the refusal with the diagnostic record of the current holder, if readable."""
        super().__init__(StoreRefusal.WRITER_LOCK_HELD, message)
        self.holder = holder


class SqliteGradeBlockerError(StoreError):
    """The measured SQLite release and the invariant state grade BLOCKER (AR-D-07)."""

    def __init__(self, message: str, record: "SqliteGradeRecord") -> None:
        """Create the refusal with the grade record that justifies it."""
        super().__init__(StoreRefusal.SQLITE_GRADE_BLOCKER, message)
        self.record = record


class ReadOnlyViolationError(StoreError):
    """A read-only connection was asked to do something that could write or checkpoint."""

    def __init__(self, message: str) -> None:
        """Create the refusal (SW-2)."""
        super().__init__(StoreRefusal.READ_ONLY_VIOLATION, message)


class StatementRefusedError(StoreError):
    """The writer connection was asked for something that would step around SW-1.

    ATTACH or DETACH of another database file, ``load_extension``, or a change of the journal
    mode, locking mode, ``synchronous``, ``query_only`` or automatic checkpoint, or a checkpoint
    that does not go through ``WriterConnection.checkpoint``. Nothing was executed.
    """

    def __init__(self, message: str) -> None:
        """Create the refusal (SW-1)."""
        super().__init__(StoreRefusal.STATEMENT_REFUSED, message)
