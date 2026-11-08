"""Real native metadata refusal controls; no fabricated Source pass or FULL receipt."""

from __future__ import annotations

import asyncio
import gc
import json
import sys
from dataclasses import replace
from threading import Event
from typing import TYPE_CHECKING, cast
from weakref import ref

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service.test_system_startup_recovery import (
    _cancel_record,
    _native_system_actors,
    _real_clock_risk,
    _system_settings,
)
from tests.unit.store.test_system_order_snapshots import (
    issued_system_actors,
    system_record,
    system_request,
    system_risk,
)
from trader.config.keys import REGISTERED_KEYS
from trader.execution.engine import ExecEngine, ExecEngineError, _check_system_origin_engine
from trader.execution.system import SystemStatus
from trader.store.audit_db import AuditLog
from trader.store.journal_db import DbJournal, check_system_journal_originals
from trader.store.repos.system_orders import (
    _SYSTEM_ORDER_METADATA_CHECK,
    _SYSTEM_RECOVERY_BEGIN,
    _SYSTEM_RECOVERY_RECORD,
    SystemDispatchEmitter,
    SystemOrderSnapshots,
    _OriginStage,
)
from trader.store.writer_thread import WriterThread
from trader.sys.service import recon_runtime as defining
from trader.sys.service.oms_runtime import (
    _SYSTEM_CHECK_METHODS,
    _SYSTEM_CHECK_PORTS,
    _SYSTEM_JOURNAL_KEYS,
    _SYSTEM_JOURNAL_NEVER_SENT,
    _SYSTEM_JOURNAL_STATE,
    _SYSTEM_PHYSICAL_REAPED_PROPERTY,
    AsyncOmsRuntime,
)
from trader.sys.service.recon_runtime import NativeLocalStateSource
from trader.sys.service.system_query import NativeSystemQuery
from trader_domain import binance_write
from trader_domain.canonical_json import loads_strict
from trader_domain.exec_journal import DispatchRecord, JournalConflictError, SinkFailureError
from trader_domain.exec_machine import OrderState
from trader_domain.guard_wire import GateOrigin

if TYPE_CHECKING:
    from pathlib import Path
    from types import CodeType
    from weakref import ReferenceType

    from trader.store.connection import WriterConnection


def test_original_native_engine_issues_system_snapshot_in_actual_tx1_and_tx2(
    tmp_path: Path,
) -> None:
    """Closed keyless face grants no send; original Engine/journal really claim the record."""
    with system_risk(tmp_path / "risk") as risk:
        settings = _system_settings(tmp_path / "settings")

        async def scenario() -> None:
            async with _native_system_actors(settings, risk) as actors:
                engine = actors.engine
                journal = engine._journal
                assert type(journal) is DbJournal
                snapshots = journal.system_orders()
                assert type(snapshots) is SystemOrderSnapshots
                request, family = system_request(engine)
                report = await engine.submit_system(
                    request,
                    family=family,
                    envelope=request.envelope,
                    origin=GateOrigin.SYSTEM,
                    trade_id="system-trade-1",
                    safety_exit=True,
                    deadline_ns=engine._clock.monotonic_ns()
                    + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000,
                )
                assert report.key == request.dispatch_key

                def inspect(writer: WriterConnection) -> None:
                    audit = AuditLog(writer, engine._clock)
                    audit.verify_new()
                    rows = writer.query(
                        "SELECT seq FROM audit_log WHERE action=? ORDER BY seq",
                        ("SYSTEM_ORDER_SNAPSHOT_V2",),
                    )
                    bodies = []
                    for (sequence,) in rows:
                        assert type(sequence) is int
                        bodies.append(audit.payload(sequence))
                    assert tuple(body["stage"] for body in bodies) == ("CREATED", "CLAIMED"), (
                        "original Engine SYSTEM phase",
                        report.status.value,
                        None if report.code is None else report.code.value,
                        report.row_state,
                        request.dispatch_key.purpose.value,
                        request.scope.book.value,
                        request.scope.venue_id.value,
                        request.scope.segment.value,
                        GateOrigin.SYSTEM.value,
                        engine._native_system_emitter is not None,
                    )
                    encoded = bodies[0]["dispatch"]
                    assert type(encoded) is str
                    record = DispatchRecord.from_body(loads_strict(encoded.encode("ascii")))
                    assert record.key == request.dispatch_key
                    assert record.trade_id == "system-trade-1"
                    assert snapshots.current_pending(writer, record).state is OrderState.SENT
                    assert writer.query(
                        'SELECT reservation_id FROM "order" WHERE client_id=?', (record.client_id,)
                    ) == [(None,)]

                await asyncio.to_thread(journal.owner.call, inspect)
                assert actors.owner._users == {}
                assert snapshots.physical_work() == ()

        asyncio.run(scenario())


@pytest.mark.parametrize("operation", ["KEYS", "STATE", "NEVER_SENT"])
def test_actual_metadata_observation_timeout_retains_same_writer_debt(  # noqa: C901,PLR0915 -- Real queued callback, timeout, barrier and unconditional resource cleanup form one causal lifetime.
    tmp_path: Path, operation: str
) -> None:
    """Legacy DATA loans prove physical custody only; they never issue V2/O2 permission."""
    settings = _system_settings(tmp_path / "settings")
    journal_wait = settings.get(
        next(key for key in REGISTERED_KEYS if key.name == "exec.journal.db_timeout_ms")
    )
    assert type(journal_wait) is int
    assert journal_wait == 500
    directory = tmp_path / "risk"
    directory.mkdir(mode=0o700)
    with _real_clock_risk(directory, journal_timeout_ms=journal_wait) as risk:

        async def scenario() -> None:  # noqa: C901,PLR0915 -- Keep the actual observer, worker, SQL callback and barrier in one owner scope.
            async with _native_system_actors(settings, risk) as actors:
                owner, engine = actors.owner, actors.engine
                journal = engine._journal
                assert type(journal) is DbJournal
                snapshots = journal.system_orders()
                assert type(snapshots) is SystemOrderSnapshots
                started, release = Event(), Event()
                barrier_seen = asyncio.Event()
                method = {
                    "KEYS": _SYSTEM_JOURNAL_KEYS,
                    "STATE": _SYSTEM_JOURNAL_STATE,
                    "NEVER_SENT": _SYSTEM_JOURNAL_NEVER_SENT,
                }[operation]
                functions = tuple(
                    value
                    for value in method.__code__.co_consts
                    if type(value) is type(method.__code__)
                    and value.co_name == ("apply" if operation == "NEVER_SENT" else "read")
                )
                assert len(functions) == 1
                code = functions[0]
                barrier_code = WriterThread.run.__code__
                record = None if operation == "KEYS" else _cancel_record(engine, 700)
                if record is not None:

                    def seed(writer: WriterConnection) -> None:
                        assert record is not None
                        with writer.transaction():
                            journal.reserve_pending(writer, record)

                    await asyncio.to_thread(
                        journal.owner.call, seed, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
                    )

                def entering(actual: CodeType, _offset: int) -> None:
                    if actual is code:
                        started.set()
                        assert release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                    elif actual is barrier_code and asyncio.current_task() is owner._cleaning:
                        barrier_seen.set()

                async def observe() -> None:
                    owner.enter_system(engine)
                    try:
                        if operation == "KEYS":
                            await owner.system_load_keys(engine)
                        else:
                            assert record is not None
                            current = await owner.system_record(engine, record.key)
                            assert current is not None
                            if operation == "STATE":
                                await owner.system_dispatch_state(engine, current)
                            else:
                                await owner.system_never_sent(engine, current)
                    finally:
                        owner.leave(engine)

                available = tuple(i for i in range(6) if sys.monitoring.get_tool(i) is None)
                assert available
                tool = available[0]
                task: asyncio.Task[None] | None = None
                reaper: asyncio.Task[None] | None = None
                sys.monitoring.use_tool_id(tool, "actual-system-metadata-timeout")
                try:
                    sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, entering)
                    for selected in (code, barrier_code):
                        sys.monitoring.set_local_events(
                            tool, selected, sys.monitoring.events.PY_START
                        )
                    task = asyncio.create_task(observe())
                    assert await asyncio.to_thread(started.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                    with pytest.raises(SinkFailureError, match="DB_WRITE_FAILED"):
                        await task
                    actual_call = owner._system_unobserved[engine]
                    assert actual_call.task is task
                    assert actual_call.thread_id is None
                    assert actual_call.observation is not None
                    assert actual_call.observation in snapshots.recovery_reads()
                    reaper = asyncio.create_task(owner.reap())
                    async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                        await barrier_seen.wait()
                    assert not reaper.done()
                    assert owner._reads.physical_reaped
                    assert not bool(owner.physical_reaped)
                    assert owner._system_unobserved[engine] is actual_call
                    assert owner._native is not None
                    assert not bool(owner._native._closed)
                    release.set()
                    await reaper
                    assert snapshots.recovery_reads() == ()
                    assert owner._system_unobserved == {}
                    assert owner.physical_reaped
                    assert owner.disposal_ready
                    assert bool(owner._native._closed)
                    if record is not None:
                        state = await asyncio.to_thread(journal.dispatch_state, record.key)
                        assert state == ("NOT_SENT" if operation == "NEVER_SENT" else "CREATED")
                finally:
                    release.set()
                    if task is not None and not task.done():
                        await asyncio.gather(task, return_exceptions=True)
                    if reaper is not None:
                        await asyncio.gather(reaper, return_exceptions=True)
                    for selected in (code, barrier_code):
                        sys.monitoring.set_local_events(tool, selected, 0)
                    sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, None)
                    sys.monitoring.free_tool_id(tool)
                assert sys.monitoring.get_tool(tool) is None

        asyncio.run(scenario())


def test_actual_system_journal_rejects_replaced_snapshot_operation_without_effect(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with system_risk(tmp_path / "risk") as risk:
        settings = _system_settings(tmp_path / "settings")

        async def scenario() -> None:
            async with _native_system_actors(settings, risk) as actors:
                journal = actors.engine._journal
                assert type(journal) is DbJournal
                record = system_record(actors.engine)
                request, family = system_request(actors.engine)
                before = await asyncio.to_thread(
                    journal.owner.call,
                    lambda writer: writer.query("SELECT COUNT(*) FROM audit_log"),
                )
                invoked: list[object] = []

                def donated(*values: object) -> None:
                    invoked.append(values)

                with monkeypatch.context() as changed:
                    changed.setattr(SystemOrderSnapshots, "claim_pending", donated)
                    with pytest.raises(
                        JournalConflictError, match="SYSTEM_ORDER_ORIGINAL_METHOD_CHANGED"
                    ):
                        await actors.engine.submit_system(
                            request,
                            family=family,
                            envelope=request.envelope,
                            origin=GateOrigin.SYSTEM,
                            trade_id="system-trade-1",
                            safety_exit=True,
                            deadline_ns=actors.engine._clock.monotonic_ns()
                            + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000,
                        )
                assert invoked == []
                assert await asyncio.to_thread(journal.dispatch_state, record.key) is None
                assert (
                    await asyncio.to_thread(
                        journal.owner.call,
                        lambda writer: writer.query("SELECT COUNT(*) FROM audit_log"),
                    )
                    == before
                )

        asyncio.run(scenario())


@pytest.mark.parametrize("copied", [False, True])
def test_direct_system_record_data_cannot_issue_native_engine_snapshot(
    tmp_path: Path, *, copied: bool
) -> None:
    with system_risk(tmp_path / "risk") as risk:
        settings = _system_settings(tmp_path / "settings")

        async def scenario() -> None:
            async with _native_system_actors(settings, risk) as actors:
                journal = actors.engine._journal
                assert type(journal) is DbJournal
                record = system_record(actors.engine)
                supplied = replace(record) if copied else record
                assert supplied.body() == record.body()
                assert (supplied is record) is not copied
                await asyncio.to_thread(journal.reserve, supplied)
                assert await asyncio.to_thread(journal.dispatch_state, supplied.key) == "CREATED"
                snapshots = journal.system_orders()
                assert type(snapshots) is SystemOrderSnapshots

                def inspect(writer: WriterConnection) -> None:
                    assert writer.query(
                        "SELECT COUNT(*) FROM audit_log WHERE action=?",
                        ("SYSTEM_ORDER_SNAPSHOT_V2",),
                    ) == [(0,)]
                    with pytest.raises(
                        JournalConflictError, match="SYSTEM_ORDER_ORIGINAL_SNAPSHOT_MISSING"
                    ):
                        snapshots.current_pending(writer, supplied)

                await asyncio.to_thread(journal.owner.call, inspect)
                assert snapshots.physical_work() == ()

        asyncio.run(scenario())


def test_original_system_engine_refuses_another_real_actor_emitter_before_tx1(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with system_risk(tmp_path / "risk") as risk:
        settings = _system_settings(tmp_path / "settings")

        async def scenario() -> None:
            async with _native_system_actors(settings, risk) as actors:
                journal = actors.engine._journal
                assert type(journal) is DbJournal
                request, family = system_request(actors.engine)
                before = await asyncio.to_thread(
                    journal.owner.call,
                    lambda writer: writer.query("SELECT COUNT(*) FROM audit_log"),
                )
                with monkeypatch.context() as changed:
                    changed.setattr(
                        actors.engine,
                        "_native_system_emitter",
                        actors.foreign._native_system_emitter,
                    )
                    with pytest.raises(
                        ValueError, match=r"^ASYNC_OMS_ACTUAL_SYSTEM_PORT_REQUIRED$"
                    ):
                        await actors.engine.submit_system(
                            request,
                            family=family,
                            envelope=request.envelope,
                            origin=GateOrigin.SYSTEM,
                            trade_id="system-trade-1",
                            safety_exit=True,
                            deadline_ns=actors.engine._clock.monotonic_ns()
                            + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000,
                        )
                assert await asyncio.to_thread(journal.dispatch_state, request.dispatch_key) is None
                assert (
                    await asyncio.to_thread(
                        journal.owner.call,
                        lambda writer: writer.query("SELECT COUNT(*) FROM audit_log"),
                    )
                    == before
                )
                assert actors.owner._users == {}

        asyncio.run(scenario())


def test_actual_engine_record_cannot_transfer_native_tx2_to_another_real_task(
    tmp_path: Path,
) -> None:
    with system_risk(tmp_path / "risk") as risk:
        settings = _system_settings(tmp_path / "settings")

        async def scenario() -> None:
            async with issued_system_actors(settings, risk) as (actors, record):
                journal = actors.engine._journal
                assert type(journal) is DbJournal
                before = await asyncio.to_thread(
                    journal.owner.call,
                    lambda writer: writer.query("SELECT COUNT(*) FROM audit_log"),
                )

                async def another_task() -> None:
                    actors.owner.enter_system(actors.engine)
                    try:
                        with pytest.raises(
                            JournalConflictError,
                            match="SYSTEM_ORIGIN_ORIGINAL_TASK_RECORD_REQUIRED",
                        ):
                            journal.claim_sent(record)
                    finally:
                        actors.owner.leave(actors.engine)

                await asyncio.create_task(another_task())
                assert await asyncio.to_thread(journal.dispatch_state, record.key) == "CREATED"
                assert (
                    await asyncio.to_thread(
                        journal.owner.call,
                        lambda writer: writer.query("SELECT COUNT(*) FROM audit_log"),
                    )
                    == before
                )

        asyncio.run(scenario())


def test_copy_of_actual_engine_record_does_not_advance_native_snapshot(tmp_path: Path) -> None:
    with system_risk(tmp_path / "risk") as risk:
        settings = _system_settings(tmp_path / "settings")

        async def scenario() -> None:
            async with issued_system_actors(settings, risk) as (actors, record):
                journal = actors.engine._journal
                assert type(journal) is DbJournal
                snapshots = journal.system_orders()
                assert type(snapshots) is SystemOrderSnapshots
                copied = replace(record)
                assert copied is not record
                assert copied.body() == record.body()
                # The original public DATA CAS remains legal, but cannot attest
                # a new native Engine stage from a reconstructed object.
                assert await asyncio.to_thread(journal.claim_sent, copied)

                def inspect(writer: WriterConnection) -> None:
                    assert writer.query(
                        "SELECT COUNT(*) FROM audit_log WHERE action=?",
                        ("SYSTEM_ORDER_SNAPSHOT_V2",),
                    ) == [(1,)]
                    with pytest.raises(
                        JournalConflictError, match="SYSTEM_ORDER_NATIVE_PHYSICAL_STAGE_MISSING"
                    ):
                        snapshots.current_pending(writer, record)

                await asyncio.to_thread(journal.owner.call, inspect)
                assert snapshots.physical_work() == ()

        asyncio.run(scenario())


def test_engine_issued_physical_system_work_survives_same_task_observer_cancellation(
    tmp_path: Path,
) -> None:
    """Actual Writer/FULL loan, no adapter bytes or caller-created receipt."""
    with system_risk(tmp_path / "risk") as risk:
        settings = _system_settings(tmp_path / "settings")

        async def scenario() -> None:
            async with issued_system_actors(settings, risk) as (actors, record):
                journal = actors.engine._journal
                assert type(journal) is DbJournal
                snapshots = journal.system_orders()
                assert type(snapshots) is SystemOrderSnapshots
                work = snapshots.retain_origin(record, _OriginStage.TX2)
                assert work is not None
                task = asyncio.current_task()
                assert task is not None
                assert work.task is task
                started, release = Event(), Event()
                original = journal._with_system_origin(
                    journal._claim_operation(record, native_origin=work), work
                )

                def blocked(writer: WriterConnection) -> bool:
                    started.set()
                    assert release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                    return original(writer)

                # SAME existing Writer queue/pool and original callbacks. The
                # observer is deliberately canceled, not the physical Future.
                physical = asyncio.create_task(journal.owner.run(blocked))
                try:
                    assert await asyncio.to_thread(started.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                    task.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await asyncio.shield(physical)
                    assert snapshots.physical_work() == (work,)
                    assert work.task is task
                    assert not work.done.is_set()
                    assert not physical.done()
                finally:
                    release.set()
                    assert await asyncio.shield(physical)
                    await snapshots.reap_origins()
                assert work.done.is_set()
                assert snapshots.physical_work() == ()
                assert await asyncio.to_thread(journal.dispatch_state, record.key) == "SENT"
                current = await asyncio.to_thread(
                    journal.owner.call, lambda writer: snapshots.current_pending(writer, record)
                )
                assert current.state is OrderState.SENT

        asyncio.run(scenario())


@pytest.mark.parametrize("slot", ["journal", "snapshot", "static", "emitter", "engine"])
def test_actual_system_method_census_refuses_property_before_getter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, slot: str
) -> None:
    with system_risk(tmp_path / "risk") as risk:
        settings = _system_settings(tmp_path / "settings")

        async def scenario() -> None:
            async with _native_system_actors(settings, risk) as actors:
                journal = actors.engine._journal
                assert type(journal) is DbJournal
                snapshots = journal.system_orders()
                assert type(snapshots) is SystemOrderSnapshots
                invoked: list[object] = []

                def getter(owner: object) -> object:
                    invoked.append(owner)
                    return None

                before = await asyncio.to_thread(
                    journal.owner.call,
                    lambda writer: writer.query("SELECT COUNT(*) FROM audit_log"),
                )
                with monkeypatch.context() as changed:
                    if slot == "journal":
                        changed.setattr(DbJournal, "system_orders", property(getter))
                        with pytest.raises(
                            JournalConflictError,
                            match="DB_ORIGINAL_SYSTEM_SNAPSHOT_OPERATION_CHANGED",
                        ):
                            check_system_journal_originals(journal)
                    elif slot == "engine":
                        changed.setattr(ExecEngine, "_system_record", property(getter))
                        with pytest.raises(
                            ExecEngineError, match="EXEC_ORIGINAL_SYSTEM_PRODUCER_CHANGED"
                        ):
                            _check_system_origin_engine(actors.engine)
                    else:
                        if slot == "snapshot":
                            changed.setattr(SystemOrderSnapshots, "claim_pending", property(getter))
                            error = "SYSTEM_ORDER_ORIGINAL_METHOD_CHANGED"
                        elif slot == "static":
                            changed.setattr(SystemOrderSnapshots, "eligible", property(getter))
                            error = "SYSTEM_ORDER_ORIGINAL_KIND_CHANGED"
                        else:
                            assert slot == "emitter"
                            changed.setattr(
                                SystemDispatchEmitter, "check_binding", property(getter)
                            )
                            error = "SYSTEM_ORIGIN_ORIGINAL_EMITTER_CHANGED"
                        with pytest.raises(JournalConflictError, match=error):
                            _SYSTEM_ORDER_METADATA_CHECK(snapshots)
                assert invoked == []
                assert snapshots.physical_work() == ()
                assert (
                    await asyncio.to_thread(
                        journal.owner.call,
                        lambda writer: writer.query("SELECT COUNT(*) FROM audit_log"),
                    )
                    == before
                )

        asyncio.run(scenario())


def test_issued_system_tx2_refuses_writer_call_property_before_getter_or_queue(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with system_risk(tmp_path / "risk") as risk:
        settings = _system_settings(tmp_path / "settings")

        async def scenario() -> None:
            async with issued_system_actors(settings, risk) as (actors, record):
                journal = actors.engine._journal
                assert type(journal) is DbJournal
                snapshots = journal.system_orders()
                assert type(snapshots) is SystemOrderSnapshots
                invoked: list[object] = []

                def getter(owner: object) -> object:
                    invoked.append(owner)
                    return None

                with monkeypatch.context() as changed:
                    changed.setattr(WriterThread, "call", property(getter))
                    with pytest.raises(
                        JournalConflictError, match="DB_ORIGINAL_SYSTEM_WRITER_CHANGED"
                    ):
                        journal.claim_sent(record)
                assert invoked == []
                assert snapshots.physical_work() == ()
                assert await asyncio.to_thread(journal.dispatch_state, record.key) == "CREATED"
                current = await asyncio.to_thread(
                    journal.owner.call, lambda writer: snapshots.current_pending(writer, record)
                )
                assert current.state is OrderState.CREATED

        asyncio.run(scenario())


@pytest.mark.parametrize("slot", ["runtime", "runtime_ports", "runtime_journal"])
def test_actual_recovery_method_census_refuses_property_before_getter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, slot: str
) -> None:
    with system_risk(tmp_path / "risk") as risk:
        settings = _system_settings(tmp_path / "settings")

        async def scenario() -> None:
            async with _native_system_actors(settings, risk) as actors:
                invoked: list[object] = []

                def getter(owner: object) -> object:
                    invoked.append(owner)
                    return None

                with monkeypatch.context() as changed:
                    if slot == "runtime":
                        changed.setattr(AsyncOmsRuntime, "system_record", property(getter))
                        with pytest.raises(
                            ValueError, match="ASYNC_OMS_ORIGINAL_SYSTEM_OPERATION_CHANGED"
                        ):
                            _SYSTEM_CHECK_METHODS(actors.owner)
                    elif slot == "runtime_ports":
                        changed.setattr(AsyncOmsRuntime, "_ports", property(getter))
                        with pytest.raises(
                            ValueError, match="ASYNC_OMS_ORIGINAL_SYSTEM_PORT_CAPTURE_CHANGED"
                        ):
                            _SYSTEM_CHECK_METHODS(actors.owner)
                    else:
                        assert slot == "runtime_journal"
                        changed.setattr(DbJournal, "record", property(getter))
                        with pytest.raises(
                            ValueError, match="ASYNC_OMS_ORIGINAL_SYSTEM_JOURNAL_CHANGED"
                        ):
                            _SYSTEM_CHECK_PORTS(actors.owner, actors.engine)
                assert invoked == []
                assert actors.owner._users == {}

        asyncio.run(scenario())


def test_native_system_query_has_no_source_shaped_fallback(tmp_path: Path) -> None:
    with system_risk(tmp_path / "risk") as risk:
        settings = _system_settings(tmp_path / "settings")

        async def scenario() -> None:
            async with _native_system_actors(settings, risk) as actors:
                with pytest.raises(
                    TypeError, match="SYSTEM_QUERY_ACTUAL_SOURCE_AND_RUNTIME_REQUIRED"
                ):
                    NativeSystemQuery(cast("NativeLocalStateSource", object()), actors.owner)
                with pytest.raises(
                    TypeError, match="SYSTEM_QUERY_ACTUAL_SOURCE_AND_RUNTIME_REQUIRED"
                ):
                    NativeSystemQuery(
                        cast("NativeLocalStateSource", object()), cast("AsyncOmsRuntime", object())
                    )

        asyncio.run(scenario())


def test_actual_native_source_requires_its_defining_original_system_context_issuer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with system_risk(tmp_path / "risk") as risk:
        settings = _system_settings(tmp_path / "settings")

        async def scenario() -> None:
            async with _native_system_actors(settings, risk) as actors:
                source = NativeLocalStateSource(
                    risk.runtime,
                    risk.durable,
                    actors.records._machine,
                    book=actors.engine._writes.scope.book,
                    venue_id=actors.engine._writes.scope.venue_id,
                )
                try:
                    # Explicit missing defining-source issuer, not a donated
                    # validator or incomplete object presented as a positive.
                    with monkeypatch.context() as changed:
                        changed.delattr(
                            defining,
                            "_SOURCE_ORIGINAL_VALIDATE_SYSTEM_QUERY_CONTEXT",
                            raising=False,
                        )
                        with pytest.raises(
                            ValueError, match="SYSTEM_QUERY_SOURCE_SUPPLIER_REQUIRED"
                        ):
                            NativeSystemQuery(source, actors.owner)
                finally:
                    source.close()
                    await source.quiesce()

        asyncio.run(scenario())


def test_actual_system_snapshot_binding_refuses_foreign_and_second_same_owner_instances(
    tmp_path: Path,
) -> None:
    with (
        system_risk(tmp_path / "first") as first,
        system_risk(tmp_path / "second") as second,
    ):
        first_settings = _system_settings(tmp_path / "first-settings")
        second_settings = _system_settings(tmp_path / "second-settings")

        async def scenario() -> None:
            async with (
                _native_system_actors(first_settings, first) as a,
                _native_system_actors(second_settings, second) as b,
            ):
                journal = a.engine._journal
                foreign = b.engine._journal
                assert type(journal) is type(foreign) is DbJournal
                original = journal.system_orders()
                other = foreign.system_orders()
                assert original is not None
                assert other is not None
                assert original.owner is not other.owner
                duplicate = SystemOrderSnapshots(a.records._machine)
                for replacement in (other, duplicate):
                    with pytest.raises(
                        JournalConflictError, match="DB_SYSTEM_SNAPSHOT_BINDING_REFUSED"
                    ):
                        journal.bind_system_orders(replacement)
                    assert journal.system_orders() is original

        asyncio.run(scenario())


@pytest.mark.parametrize("sent", [False, True])
def test_original_engine_restart_reads_actual_v2_without_reissuing_dispatch(  # noqa: PLR0915 -- Both genuine Store lifetimes and all audit/state oracles stay in this causal control.
    tmp_path: Path, sent: bool
) -> None:
    """Two real Store/Writer lifetimes; only actual CREATED may become NOT_SENT."""
    directory = tmp_path / "risk"
    settings = _system_settings(tmp_path / "settings")
    records: list[DispatchRecord] = []
    with system_risk(directory) as risk:

        async def create() -> None:
            async with issued_system_actors(settings, risk, 571) as (actors, record):
                records.append(record)
                journal = actors.engine._journal
                assert type(journal) is DbJournal
                if sent:
                    assert journal.claim_sent(record)
                assert journal.dispatch_state(record.key) == ("SENT" if sent else "CREATED")

        asyncio.run(create())
    assert risk.runtime._closed
    assert len(records) == 1
    original = records[0]
    before_body = original.body()
    with _real_clock_risk(directory) as reopened:
        assert reopened.runtime is not risk.runtime

        async def resume() -> None:
            async with _native_system_actors(settings, reopened) as actors:
                engine = actors.engine
                journal = engine._journal
                assert type(journal) is DbJournal
                snapshots = journal.system_orders()
                assert type(snapshots) is SystemOrderSnapshots
                reports = await engine.resume_system()
                assert len(reports) == 1
                assert reports[0].key == original.key
                assert reports[0].status is (
                    SystemStatus.UNKNOWN_OUTCOME if sent else SystemStatus.NOT_SENT
                )
                row = await asyncio.to_thread(journal.record, original.key)
                assert row is not None
                assert row.body() == before_body

                def inspect(writer: WriterConnection) -> None:
                    audit = AuditLog(writer, engine._clock)
                    audit.verify_new()
                    stages = []
                    for (sequence,) in writer.query(
                        "SELECT seq FROM audit_log WHERE action=? ORDER BY seq",
                        ("SYSTEM_ORDER_SNAPSHOT_V2",),
                    ):
                        assert type(sequence) is int
                        stages.append(audit.payload(sequence)["stage"])
                    assert tuple(stages) == (
                        ("CREATED", "CLAIMED") if sent else ("CREATED", "NOT_SENT")
                    )
                    state = snapshots.current_pending(writer, row)
                    assert state.state is (OrderState.SENT if sent else OrderState.REJECTED)
                    assert state.fills_cursor is None
                    assert state.pre_dispatch_position is None

                await asyncio.to_thread(journal.owner.call, inspect)
                assert not engine._submitted
                assert snapshots.physical_work() == ()
                assert snapshots._recovery_reads == {}
                assert actors.owner._users == {}

        asyncio.run(resume())


def test_actual_recovery_read_cannot_be_copied_transferred_or_used_for_tx2(
    tmp_path: Path,
) -> None:
    directory = tmp_path / "risk"
    settings = _system_settings(tmp_path / "settings")
    originals: list[DispatchRecord] = []
    with system_risk(directory) as risk:

        async def create() -> None:
            async with issued_system_actors(settings, risk, 572) as (_actors, record):
                originals.append(record)

        asyncio.run(create())
    assert len(originals) == 1
    with _real_clock_risk(directory) as reopened:

        async def hostile() -> None:
            async with _native_system_actors(settings, reopened) as actors:
                owner, engine = actors.owner, actors.engine
                journal = engine._journal
                assert type(journal) is DbJournal
                snapshots = journal.system_orders()
                assert type(snapshots) is SystemOrderSnapshots
                owner.enter_system(engine)
                try:
                    record = await owner.system_record(engine, originals[0].key)
                    assert record is not None
                    assert record is not originals[0]
                    assert record.body() == originals[0].body()
                    before = await asyncio.to_thread(
                        journal.owner.call,
                        lambda writer: writer.query("SELECT COUNT(*) FROM audit_log"),
                    )
                    with pytest.raises(
                        ValueError, match="ASYNC_OMS_ORIGINAL_SYSTEM_RECORD_REQUIRED"
                    ):
                        await owner.system_never_sent(engine, replace(record))
                    foreign = asyncio.create_task(owner.system_never_sent(engine, record))
                    with pytest.raises(ValueError, match="ASYNC_OMS_ACTUAL_SYSTEM_TASK_REQUIRED"):
                        await foreign
                    with pytest.raises(JournalConflictError, match="SYSTEM_RECOVERY_O2_ONLY"):
                        snapshots.retain_origin(record, _OriginStage.TX2)
                    assert (
                        await asyncio.to_thread(
                            journal.owner.call,
                            lambda writer: writer.query("SELECT COUNT(*) FROM audit_log"),
                        )
                        == before
                    )
                    assert await asyncio.to_thread(journal.dispatch_state, record.key) == "CREATED"
                    assert snapshots.physical_work() == ()
                    assert snapshots._recovery_reads == {}
                finally:
                    owner.leave(engine)

        asyncio.run(hostile())


@pytest.mark.parametrize("boundary", ["cancel", "swap", "identity", "mutation"])
def test_original_recovery_read_retains_physical_result_without_late_permission(  # noqa: PLR0915 -- Both original Store lifetimes, held read, adversarial boundary and unconditional retirement form one control.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, boundary: str
) -> None:
    directory = tmp_path / "risk"
    settings = _system_settings(tmp_path / "settings")
    originals: list[DispatchRecord] = []
    with system_risk(directory) as risk:

        async def create() -> None:
            async with issued_system_actors(settings, risk, 573) as (_actors, record):
                originals.append(record)

        asyncio.run(create())
    assert len(originals) == 1
    with _real_clock_risk(directory) as reopened:

        async def held() -> None:  # noqa: PLR0915 -- One real paused Writer result, original observer boundary and unconditional same-owner reap.
            async with _native_system_actors(settings, reopened) as actors:
                owner, engine = actors.owner, actors.engine
                journal = engine._journal
                assert type(journal) is DbJournal
                snapshots = journal.system_orders()
                assert type(snapshots) is SystemOrderSnapshots
                started, release = Event(), Event()
                code = (
                    _SYSTEM_RECOVERY_BEGIN.__code__
                    if boundary == "identity"
                    else _SYSTEM_RECOVERY_RECORD.__code__
                )
                event = (
                    sys.monitoring.events.PY_START
                    if boundary == "identity"
                    else sys.monitoring.events.PY_RETURN
                )
                getter_calls: list[object] = []

                def physical_return(actual: CodeType, _offset: int, _value: object) -> None:
                    assert actual is code
                    started.set()
                    assert release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)

                def forbidden(_self: object) -> object:
                    getter_calls.append(_self)
                    raise AssertionError("changed recovery descriptor must never run")

                def physical_start(actual: CodeType, offset: int) -> None:
                    physical_return(actual, offset, None)

                async def observe() -> DispatchRecord | None:
                    owner.enter_system(engine)
                    try:
                        return await owner.system_record(engine, originals[0].key)
                    finally:
                        owner.leave(engine)

                available = tuple(i for i in range(6) if sys.monitoring.get_tool(i) is None)
                assert available
                tool = available[0]
                task: asyncio.Task[DispatchRecord | None] | None = None
                task_reference: ReferenceType[asyncio.Task[DispatchRecord | None]] | None = None
                mutated: DispatchRecord | None = None
                method_name = (
                    "_recovery_read_identity" if boundary == "identity" else "observe_recovery_read"
                )
                original_method = SystemOrderSnapshots.__dict__[method_name]
                sys.monitoring.use_tool_id(tool, "actual-recovery-read-return")
                try:
                    sys.monitoring.register_callback(
                        tool, event, physical_start if boundary == "identity" else physical_return
                    )
                    sys.monitoring.set_local_events(tool, code, event)
                    task = asyncio.create_task(observe())
                    assert await asyncio.to_thread(started.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                    reads = tuple(snapshots._recovery_reads)
                    assert len(reads) == 1
                    read = reads[0]
                    assert read.task is task
                    assert (read in snapshots._recovery_receipts) is (boundary != "identity")
                    assert snapshots._issued == {}
                    if boundary == "cancel":
                        task_reference = ref(task)
                        task.cancel()
                        with pytest.raises(asyncio.CancelledError):
                            await task
                        assert read in snapshots._recovery_reads
                        assert not owner._reads.physical_reaped
                        assert owner._system_unobserved[engine].task is task
                    elif boundary == "mutation":
                        returned = snapshots._recovery_receipts[read].record
                        assert returned is not None
                        assert returned.safety_exit
                        mutated = returned
                        object.__setattr__(returned, "safety_exit", False)
                        release.set()
                        with pytest.raises(
                            JournalConflictError,
                            match="SYSTEM_RECOVERY_ORIGINAL_OBSERVED_READ_REQUIRED",
                        ):
                            await task
                        assert read in snapshots._recovery_reads
                        assert owner._system_origins.get(engine) is None
                    else:
                        monkeypatch.setattr(SystemOrderSnapshots, method_name, property(forbidden))
                        release.set()
                        with pytest.raises(
                            JournalConflictError, match="SYSTEM_ORDER_ORIGINAL_METHOD_CHANGED"
                        ):
                            await task
                        assert getter_calls == []
                    assert snapshots._issued == {}
                finally:
                    release.set()
                    if mutated is not None:
                        object.__setattr__(mutated, "safety_exit", True)
                    monkeypatch.setattr(SystemOrderSnapshots, method_name, original_method)
                    if task is not None and not task.done():
                        task.cancel()
                        await asyncio.gather(task, return_exceptions=True)
                    try:
                        await owner.reap()
                    finally:
                        sys.monitoring.set_local_events(tool, code, 0)
                        sys.monitoring.register_callback(tool, event, None)
                        sys.monitoring.free_tool_id(tool)
                assert sys.monitoring.get_tool(tool) is None
                assert owner.physical_reaped
                assert snapshots._recovery_reads == {}
                assert snapshots._issued == {}
                assert owner._system_unobserved == {}
                if boundary == "cancel":
                    assert task_reference is not None
                    del task, read, reads
                    await asyncio.sleep(0)
                    gc.collect()
                    assert task_reference() is None
                assert (
                    await asyncio.to_thread(journal.dispatch_state, originals[0].key) == "CREATED"
                )

        asyncio.run(held())


def test_original_native_system_record_failure_phase_diagnostic(tmp_path: Path) -> None:
    """Observer overhead/exception metadata only; original complete positive stays intact."""
    functions = (
        ExecEngine._submit_system,
        ExecEngine._system_record,
        binance_write.build_write_request,
        binance_write._native,
        binance_write.request_kind,
        binance_write._params,
        binance_write._new_params,
        binance_write._stp,
        binance_write._gate_shape,
        binance_write._order_params,
        binance_write._number,
    )
    codes = {id(function.__code__): function.__code__ for function in functions}
    observed: list[tuple[str, str, int, str]] = []
    overflow_unknown = False

    def record(event: str, code: CodeType, offset: int, error: BaseException) -> None:
        nonlocal overflow_unknown
        if codes.get(id(code)) is not code:
            return
        if len(observed) >= 32:
            overflow_unknown = True
            return
        observed.append((event, code.co_name, offset, type(error).__name__))

    def raised(code: CodeType, offset: int, error: BaseException) -> None:
        record("RAISE", code, offset, error)

    def handled(code: CodeType, offset: int, error: BaseException) -> None:
        record("EXCEPTION_HANDLED", code, offset, error)

    available = tuple(i for i in range(6) if sys.monitoring.get_tool(i) is None)
    assert available
    tool = available[0]
    sys.monitoring.use_tool_id(tool, "original-system-failure-phase")
    try:
        sys.monitoring.register_callback(tool, sys.monitoring.events.RAISE, raised)
        sys.monitoring.register_callback(tool, sys.monitoring.events.EXCEPTION_HANDLED, handled)
        # CPython exposes these exception events globally, not as local events.
        # Filtering precedes every observation; no unrelated code DATA is retained.
        sys.monitoring.set_events(
            tool, sys.monitoring.events.RAISE | sys.monitoring.events.EXCEPTION_HANDLED
        )
        test_original_native_engine_issues_system_snapshot_in_actual_tx1_and_tx2(tmp_path)
    finally:
        sys.monitoring.set_events(tool, 0)
        sys.monitoring.register_callback(tool, sys.monitoring.events.RAISE, None)
        sys.monitoring.register_callback(tool, sys.monitoring.events.EXCEPTION_HANDLED, None)
        sys.monitoring.free_tool_id(tool)
        assert sys.monitoring.get_tool(tool) is None
        assert all(codes[id(function.__code__)] is function.__code__ for function in functions)
        print(  # noqa: T201 -- Explicit bounded diagnostic must survive the original assertion failure.
            "SYSTEM_FAILURE_PHASE_DIAGNOSTIC",
            json.dumps(
                {
                    "events": observed,
                    "overflow_unknown": overflow_unknown,
                    "owned_tool_retired": True,
                    "observer_overhead": "diagnostic only; no performance/native acceptance",
                }
            ),
        )


def test_changed_original_reap_property_never_executes_getter_or_drops_actual_task(  # noqa: PLR0915 -- Actual held SQL read, observer loss, integrity failure and original cleanup are one causal lifetime.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with system_risk(tmp_path / "risk") as risk:
        settings = _system_settings(tmp_path / "settings")

        async def scenario() -> None:  # noqa: PLR0915 -- Keep actual native owner and its unknown Task until original physical cleanup.
            groups: list[BaseExceptionGroup[BaseException]] = []

            async def drive() -> None:  # noqa: PLR0915 -- One original context owns the real integrity error and physical teardown.
                async with _native_system_actors(settings, risk) as actors:
                    owner, engine = actors.owner, actors.engine
                    source_reap = AsyncOmsRuntime._reap
                    original_property = _SYSTEM_PHYSICAL_REAPED_PROPERTY
                    started, release = Event(), Event()
                    functions = tuple(
                        value
                        for value in _SYSTEM_JOURNAL_KEYS.__code__.co_consts
                        if type(value) is type(_SYSTEM_JOURNAL_KEYS.__code__)
                        and value.co_name == "read"
                    )
                    assert len(functions) == 1
                    code = functions[0]
                    getter_calls: list[object] = []

                    def returned(actual: CodeType, _offset: int, _value: object) -> None:
                        assert actual is code
                        started.set()
                        assert release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)

                    def favourable(actual: object) -> bool:
                        getter_calls.append(actual)
                        return True

                    async def observe() -> tuple[object, ...]:
                        owner.enter_system(engine)
                        try:
                            return await owner.system_load_keys(engine)
                        finally:
                            owner.leave(engine)

                    available = tuple(i for i in range(6) if sys.monitoring.get_tool(i) is None)
                    assert available
                    tool = available[0]
                    task: asyncio.Task[tuple[object, ...]] | None = None
                    sys.monitoring.use_tool_id(tool, "original-reap-property-integrity")
                    try:
                        sys.monitoring.register_callback(
                            tool, sys.monitoring.events.PY_RETURN, returned
                        )
                        sys.monitoring.set_local_events(tool, code, sys.monitoring.events.PY_RETURN)
                        task = asyncio.create_task(observe())
                        assert await asyncio.to_thread(
                            started.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000
                        )
                        task.cancel()
                        with pytest.raises(asyncio.CancelledError):
                            await task
                        actual_call = owner._system_unobserved[engine]
                        assert actual_call.task is task
                        assert not owner._reads.physical_reaped
                        monkeypatch.setattr(
                            AsyncOmsRuntime, "physical_reaped", property(favourable)
                        )
                        release.set()
                        with pytest.raises(BaseExceptionGroup) as first:
                            await owner.reap()
                        groups.append(first.value)
                        assert len(first.value.exceptions) == 1
                        failure = first.value.exceptions[0]
                        assert type(failure) is RuntimeError
                        assert failure.args == ("ASYNC_OMS_ORIGINAL_PHYSICAL_REAPED_REQUIRED",)
                        assert getter_calls == []
                        assert owner._system_unobserved[engine] is actual_call
                        assert owner._native is not None
                        assert not bool(owner._native._closed)
                    finally:
                        release.set()
                        monkeypatch.setattr(AsyncOmsRuntime, "physical_reaped", original_property)
                        if task is not None and not task.done():
                            task.cancel()
                            await asyncio.gather(task, return_exceptions=True)
                        try:
                            # TEST CLEANUP ONLY: original joins/barrier against the
                            # same actual reaped facts after class integrity is restored.
                            # The original failed _cleaning Task/error stays unchanged.
                            await source_reap(owner)
                        finally:
                            sys.monitoring.set_local_events(tool, code, 0)
                            sys.monitoring.register_callback(
                                tool, sys.monitoring.events.PY_RETURN, None
                            )
                            sys.monitoring.free_tool_id(tool)
                    assert sys.monitoring.get_tool(tool) is None
                    assert owner.physical_reaped
                    assert owner.disposal_ready
                    assert owner._system_unobserved == {}
                    assert owner._native is not None
                    assert owner._native._closed
                    assert getter_calls == []

            with pytest.raises(BaseExceptionGroup) as outer:
                await drive()
            assert len(groups) == 1
            assert outer.value is groups[0]

        asyncio.run(scenario())
