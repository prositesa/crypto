"""Authorizer of read-only connections (ARCHITECTURE.md AR-D-07 SW-2, research/runtime.md DB-07).

SW-2: every opener other than the single writer uses ``mode=ro`` plus ``query_only`` and never
calls ``wal_checkpoint``. The AR-VP-01 measurement (docs/evidence/step-1b/ar-vp-experiments.md)
shows why a third layer is worth having: ``query_only`` alone does NOT stop a read-write
connection from checkpointing, and a ``mode=ro`` connection that is asked to checkpoint does not
refuse cleanly, it fails with ``SQLITE_IOERR_WRITE`` after it has touched the WAL locks. The
authorizer rejects such statements at prepare time, before the engine acts.

Policy of ``read_only_authorizer``: deny by default. Allowed are reads, function calls (not
``load_extension``), read-only transaction control and an allow-list of read forms of PRAGMA.

The writer needs the opposite default (it writes), but it must not be able to step around SW-1
either, so ``WriterAuthorizer`` allows everything except a short deny-list: ``ATTACH`` of a file
and ``DETACH`` (a second database file opened read-write on the same connection, with no writer
lock of its own), ``load_extension`` (arbitrary code in the process), and every way to change the
journal mode, the locking mode, ``synchronous``, ``query_only``, the automatic checkpoint or to run
a checkpoint (SW-1, AR-D-07: the WAL-reset bug needs two checkpointers). The Store's own methods
(``WriterConnection.checkpoint`` today, backups later) lift the deny-list for the length of one
statement through ``WriterAuthorizer.store_statement``.

Two details of the engine shape the ATTACH rule. A plain ``VACUUM`` attaches a private temporary
database (empty file name) to itself, so ``ATTACH`` of ``''`` and of ``:memory:`` is allowed: they
name no file anyone else can open. ``VACUUM INTO 'file'`` reaches the authorizer as an ``ATTACH`` of
that file, indistinguishable from the statement, so it is refused on the writer too until a Store
method owns it.
"""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Final

_ALLOWED_ACTIONS: Final = frozenset(
    {
        sqlite3.SQLITE_SELECT,
        sqlite3.SQLITE_READ,
        sqlite3.SQLITE_RECURSIVE,
        sqlite3.SQLITE_TRANSACTION,
        sqlite3.SQLITE_SAVEPOINT,
    }
)
_FORBIDDEN_FUNCTIONS: Final = frozenset({"load_extension"})

# PRAGMAs that may be read with no argument. An argument turns most of them into a setter.
_READ_PRAGMAS: Final = frozenset(
    {
        "busy_timeout",
        "collation_list",
        "compile_options",
        "data_version",
        "database_list",
        "encoding",
        "foreign_keys",
        "freelist_count",
        "function_list",
        "journal_mode",
        "locking_mode",
        "module_list",
        "page_count",
        "page_size",
        "pragma_list",
        "query_only",
        "schema_version",
        "synchronous",
        "table_list",
        "user_version",
        "wal_autocheckpoint",
    }
)
# PRAGMAs whose argument names an object or a count and never changes state.
_ARGUMENT_PRAGMAS: Final = frozenset(
    {
        "foreign_key_check",
        "foreign_key_list",
        "index_info",
        "index_list",
        "index_xinfo",
        "integrity_check",
        "quick_check",
        "table_info",
        "table_xinfo",
    }
)


def read_only_authorizer(
    action: int,
    arg1: str | None,
    arg2: str | None,
    dbname: str | None,  # noqa: ARG001 - fixed signature of sqlite3.Connection.set_authorizer
    source: str | None,  # noqa: ARG001 - fixed signature of sqlite3.Connection.set_authorizer
) -> int:
    """Return ``SQLITE_OK`` for a read, ``SQLITE_DENY`` for anything that could write."""
    if action in _ALLOWED_ACTIONS:
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_FUNCTION:
        forbidden = arg2 is not None and arg2.lower() in _FORBIDDEN_FUNCTIONS
        return sqlite3.SQLITE_DENY if forbidden else sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_PRAGMA and arg1 is not None:
        name = arg1.lower()
        if name in _ARGUMENT_PRAGMAS or (name in _READ_PRAGMAS and arg2 is None):
            return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


class SnapshotVacuumAuthorizer:
    """One fixed VACUUM INTO on a private mode=ro source connection.

    SQLite builds its copy in an internally named attached schema. Its name changes
    between SQLite releases, so the boundary is the single exact output ATTACH,
    never a guessed vacuum schema name. The connection and fixed SQL stay inside
    the Store operation; this object grants no general SQL or source write API.
    """

    def __init__(self, target: str) -> None:
        self._target = target
        self._attached = False

    def __call__(
        self,
        action: int,
        arg1: str | None,
        arg2: str | None,
        dbname: str | None,
        source: str | None,
    ) -> int:
        if action == sqlite3.SQLITE_ATTACH:
            if self._attached or arg1 != self._target:
                return sqlite3.SQLITE_DENY
            self._attached = True
            return sqlite3.SQLITE_OK
        if action == sqlite3.SQLITE_DETACH:
            return sqlite3.SQLITE_DENY
        readonly = read_only_authorizer(action, arg1, arg2, dbname, source)
        if readonly == sqlite3.SQLITE_OK:
            return readonly
        # Only SQLite's attached copy can receive schema/data writes. The source
        # main database and temp remain denied even during the one copy operation.
        if (
            self._attached
            and dbname not in {None, "main", "temp"}
            and action
            in {
                sqlite3.SQLITE_CREATE_INDEX,
                sqlite3.SQLITE_CREATE_TABLE,
                sqlite3.SQLITE_INSERT,
                sqlite3.SQLITE_UPDATE,
            }
        ):
            return sqlite3.SQLITE_OK
        return sqlite3.SQLITE_DENY


# PRAGMAs that the Store sets itself and reads back at every ``verify_handles``: giving them an
# argument changes the state that SW-1 depends on.
_WRITER_GUARDED_PRAGMAS: Final = frozenset(
    {"journal_mode", "locking_mode", "synchronous", "query_only", "wal_autocheckpoint"}
)
# A checkpoint is the writer's alone and only through ``WriterConnection.checkpoint``.
_CHECKPOINT_PRAGMA: Final = "wal_checkpoint"
# ATTACH targets that name no file: a private temporary database (what VACUUM attaches) and memory.
_PRIVATE_DATABASE_NAMES: Final = frozenset({"", ":memory:"})


class WriterAuthorizer:
    """Authorizer of the writer connection: everything is allowed except the deny-list above.

    One instance belongs to one connection, which belongs to one thread (``check_same_thread``).
    """

    def __init__(self) -> None:
        """Create the authorizer with the deny-list in force."""
        self._store_statement = False

    @contextmanager
    def store_statement(self) -> Iterator[None]:
        """Lift the deny-list while the Store itself runs one of its own statements."""
        self._store_statement = True
        try:
            yield
        finally:
            self._store_statement = False

    def __call__(  # noqa: PLR0911 - audit deny precedes Store statements; existing six returns unchanged
        self,
        action: int,
        arg1: str | None,
        arg2: str | None,
        dbname: str | None,  # noqa: ARG002 - fixed signature of sqlite3.Connection.set_authorizer
        source: str | None,  # noqa: ARG002 - fixed signature of sqlite3.Connection.set_authorizer
    ) -> int:
        """Return ``SQLITE_DENY`` for the deny-list, ``SQLITE_OK`` for everything else."""
        if action in {sqlite3.SQLITE_UPDATE, sqlite3.SQLITE_DELETE} and arg1 == "audit_log":
            return sqlite3.SQLITE_DENY
        if self._store_statement:
            return sqlite3.SQLITE_OK
        if action == sqlite3.SQLITE_DETACH:
            return sqlite3.SQLITE_DENY
        if action == sqlite3.SQLITE_ATTACH:
            return sqlite3.SQLITE_OK if arg1 in _PRIVATE_DATABASE_NAMES else sqlite3.SQLITE_DENY
        if action == sqlite3.SQLITE_FUNCTION:
            forbidden = arg2 is not None and arg2.lower() in _FORBIDDEN_FUNCTIONS
            return sqlite3.SQLITE_DENY if forbidden else sqlite3.SQLITE_OK
        if action == sqlite3.SQLITE_PRAGMA and arg1 is not None:
            name = arg1.lower()
            if name == _CHECKPOINT_PRAGMA or (name in _WRITER_GUARDED_PRAGMAS and arg2 is not None):
                return sqlite3.SQLITE_DENY
        return sqlite3.SQLITE_OK
