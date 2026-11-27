"""E19 SIM composition over the actual E5 sinks, without native startup authority.

The adapter only projects the real sinks' record and handed facts into the E11
read port. JournalChain still owns reserve/claim and ExecEngine owns dispatch.
No fallback policy, replay, protective decision or result is implemented here.
"""

from __future__ import annotations

import errno
import os
import sqlite3
import traceback
from contextlib import contextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.e11_support import MemoryJournal, RowOrders, SimAdmission
from trader.admin.audit.replay import EmergencyReplay
from trader.execution.ejournal import EmergencyJournal, JournalChain
from trader.execution.engine import ExecEngine
from trader.execution.guard import Guard, GuardJob, GuardJobKind
from trader.execution.protection import ProtectionDesk
from trader.execution.volatile import VolatileJournal
from trader.store import core_database_settings
from trader.store.audit_db import AuditLog
from trader.store.connection import WriterConnection
from trader.store.journal_db import DbJournal
from trader.store.writer_thread import WriterThread
from trader_domain.exec_journal import (
    DispatchRecord,
    JournalConflictError,
    SinkFailureError,
    ej_replay,
)

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from tests.unit.execution.e12_support import E12Rig
    from trader.execution.guard import GuardResult
    from trader.store.connection import Params, WriteResult
    from trader_domain.exec_ids import DispatchKey


class SinkRows:
    """Read actual durable/volatile facts; the old PRIMARY is the E12 SIM seed."""

    def __init__(
        self,
        database: DbJournal,
        emergency: EmergencyJournal,
        volatile: VolatileJournal,
        chain: JournalChain,
        primary: MemoryJournal,
    ) -> None:
        self.database = database
        self.emergency = emergency
        self.volatile = volatile
        self.chain = chain
        self.primary = primary

    def record(self, key: DispatchKey) -> DispatchRecord | None:
        if key in self.volatile.load_keys():
            return self.chain.selected_record(key)
        for row in ej_replay(self.emergency.read_bytes()).dispatches:
            if row.key == key:
                return row.record
        return self.database.record(key) or self.primary.record(key)

    def dispatch_state(self, key: DispatchKey) -> str | None:
        if key in self.volatile.load_keys():
            return "SENT" if self.volatile.handed(key) else "CREATED"
        for row in ej_replay(self.emergency.read_bytes()).dispatches:
            if row.key == key:
                return "SENT" if row.marked_sent else "CREATED"
        return self.database.dispatch_state(key) or self.primary.dispatch_state(key)

    def load_keys(self) -> tuple[DispatchKey, ...]:
        return tuple(set(self.chain.load_keys()) | set(self.primary.load_keys()))

    def reserve(self, record: DispatchRecord) -> None:
        self.chain.reserve(record)

    def claim_sent(self, record: DispatchRecord) -> bool:
        return self.chain.claim_sent(record)

    def never_sent(self, key: DispatchKey) -> None:
        record = self.chain.selected_record(key)
        if record.journal_source != "DB":
            raise JournalConflictError("E19_FALLBACK_CREATED_O2_NOT_IMPLEMENTED_BY_FIXTURE")
        self.database.never_sent(key)


@dataclass
class EmergencyCase:
    rig: E12Rig
    database: DbJournal
    emergency: EmergencyJournal
    volatile: VolatileJournal
    chain: JournalChain
    rows: SinkRows
    owner: WriterThread
    events: list[str]

    def reopen(self) -> None:
        """The SIM process-death model discards owners and every volatile fact."""
        settings = self.owner.settings
        directory = self.emergency._directory.path
        paths = (settings.path, directory / self.emergency.file_name)
        inodes = tuple((path.stat().st_dev, path.stat().st_ino) for path in paths)
        self.emergency.close()
        self.owner.close()
        self.owner = WriterThread(settings, self.rig.clock)
        self.database = DbJournal(self.owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        self.emergency = EmergencyJournal(
            directory,
            "e19-boot-a",
            self.rig.clock,
            owner_uid=os.geteuid(),
            prealloc_mb=1,
            spare_files=0,
            existing_only=True,
        )
        self.volatile = VolatileJournal()
        self.events = []
        self.chain = JournalChain(
            self.database,
            self.emergency,
            self.volatile,
            self.rig.clock,
            db_retry_s=30,
            emergency_open=False,
            observe=lambda event, _record: self.events.append(event),
        )
        self.rows = SinkRows(
            self.database, self.emergency, self.volatile, self.chain, self.rows.primary
        )
        self.rig.engine = bound_engine(self.rig, self.rows)
        self.rig.desk = ProtectionDesk(
            clock=self.rig.clock,
            writer=self.rig.engine,
            reads=self.rig.venue,
            keys=self.rig.keys,
        )
        assert tuple((path.stat().st_dev, path.stat().st_ino) for path in paths) == inodes

    async def protect(self) -> GuardResult:
        guard = Guard(
            clock=self.rig.clock, desk=self.rig.desk, writer=self.rig.engine, keys=self.rig.keys
        )
        guard.enqueue(
            GuardJob(kind=GuardJobKind.PROTECT, binding=self.rig.binding, fills=self.rig.fills)
        )
        native_run = guard._run

        async def observed_run(job: GuardJob) -> GuardResult:
            try:
                return await native_run(job)
            except SinkFailureError as error:
                # Passive only: preserve the SAME exception/type and every
                # original deadline/result before Guard records its fault.
                traceback.print_exception(error, limit=40)
                raise

        with pytest.MonkeyPatch.context() as observation:
            observation.setattr(guard, "_run", observed_run)
            (result,) = await guard.run_due()
        assert result.error is None, (result, guard.incidents)
        return result

    def merge(self) -> None:
        replay = EmergencyReplay(self.owner, db_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        data = self.emergency.read_bytes()
        first = replay.merge(self.emergency.file_name, data)
        assert first.verified
        assert not first.torn_tail
        assert not first.unresolved_keys
        before = self.owner.call(lambda writer: AuditLog(writer, self.rig.clock).verify())
        keys = self.database.load_keys()
        assert len(keys) == len(set(keys))
        assert all(self.database.handed(key) for key in first.readable_keys)
        second = replay.merge(self.emergency.file_name, data)
        assert second.audit_rows_added == second.dispatches_imported == 0
        assert self.owner.call(lambda writer: AuditLog(writer, self.rig.clock).verify()) == before
        assert self.database.load_keys() == keys
        assert self.emergency.read_bytes() == data


def bound_engine(rig: E12Rig, rows: SinkRows) -> ExecEngine:
    """Reuse the E12 DATA/intake fixture; only the actual journal ports change."""
    previous = rig.engine
    return ExecEngine(
        clock=rig.clock,
        journal=rows,
        writes=previous._writes,
        rows=previous._rows,
        admission=SimAdmission(rows),
        plans=previous._plans,
        uncertainty=previous._uncertainty,
        orders=RowOrders(rows),
        oms=previous._oms,
        outcomes=previous._outcomes,
        occupancy=previous._occupancy,
        intake=previous._intake,
        timing=previous._timing,
        boot_id=previous._boot_id,
        system=rows,
    )


@contextmanager
def emergency_case(
    tmp_path: Path, rig: E12Rig, *, db_timeout_ms: int = FUNCTIONAL_JOURNAL_WAIT_MS
) -> Iterator[EmergencyCase]:
    data = tmp_path / "core"
    data.mkdir()
    directory = tmp_path / "emergency"
    directory.mkdir(mode=0o700)
    owner = WriterThread(
        core_database_settings(data, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), rig.clock
    )
    emergency: EmergencyJournal | None = None
    case: EmergencyCase | None = None
    try:
        emergency = EmergencyJournal(
            directory,
            "e19-boot-a",
            rig.clock,
            owner_uid=os.geteuid(),
            prealloc_mb=1,
            spare_files=0,
        )
        database = DbJournal(owner, timeout_ms=db_timeout_ms)
        volatile = VolatileJournal()
        events: list[str] = []
        chain = JournalChain(
            database,
            emergency,
            volatile,
            rig.clock,
            db_retry_s=30,
            emergency_open=False,
            observe=lambda event, _record: events.append(event),
        )
        primary = rig.sink.journal
        assert isinstance(primary, MemoryJournal)
        rows = SinkRows(database, emergency, volatile, chain, primary)
        rig.engine = bound_engine(rig, rows)
        rig.desk = ProtectionDesk(
            clock=rig.clock, writer=rig.engine, reads=rig.venue, keys=rig.keys
        )
        case = EmergencyCase(rig, database, emergency, volatile, chain, rows, owner, events)
        yield case
    finally:
        if case is not None:
            case.emergency.close()
            case.owner.close()
        elif emergency is not None:
            emergency.close()
        owner.close()


@contextmanager
def blocked_database(
    case: EmergencyCase,
    monkeypatch: pytest.MonkeyPatch,
    *,
    mode: Literal["all-writes", "tx2"] = "all-writes",
) -> Iterator[list[str]]:
    """Inject native SQLite BUSY at the actual core Writer's write boundary."""
    native = WriterConnection.execute
    attempts: list[str] = []

    def fault(writer: WriterConnection, sql: str, params: Params = ()) -> WriteResult:
        normalized = sql.lstrip().upper()
        write = normalized.startswith(("INSERT", "UPDATE", "DELETE"))
        tx2 = normalized.startswith("UPDATE") and "DISPATCH" in normalized
        if (
            writer.settings.path == case.owner.settings.path
            and write
            and (mode == "all-writes" or tx2)
        ):
            attempts.append(sql)
            error = sqlite3.OperationalError("E19 scripted core.db locked")
            error.sqlite_errorcode = sqlite3.SQLITE_BUSY
            raise error
        return native(writer, sql, params)

    with monkeypatch.context() as patch:
        patch.setattr(WriterConnection, "execute", fault)
        yield attempts


@contextmanager
def failed_emergency_file(case: EmergencyCase, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """An actual pwrite failure before any new EJ byte, not a successful fake sink."""
    target = case.emergency._directory.path / case.emergency.file_name
    inode = (target.stat().st_dev, target.stat().st_ino)
    native = os.pwrite

    def fault(fd: int, data: bytes, offset: int) -> int:
        info = os.fstat(fd)
        if (info.st_dev, info.st_ino) == inode:
            raise OSError(errno.EIO, "E19 scripted emergency-journal I/O fault")
        return native(fd, data, offset)

    with monkeypatch.context() as patch:
        patch.setattr(os, "pwrite", fault)
        yield
