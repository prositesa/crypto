"""Native SYSTEM metadata over real owners; request/venue DATA grants no LIVE authority.

These controls exercise original journal transactions, not a Source pass/Cover,
exchange send or account/financial permission. No snapshot is retrofitted.
"""

from __future__ import annotations

import asyncio
import sys
from contextlib import asynccontextmanager, contextmanager
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.test_plan import dispatch
from tests.unit.service.test_system_startup_recovery import (
    _native_system_actors,
    _real_clock_risk,
    _system_settings,
)
from trader.execution.engine import _system_operation, _SystemBinding
from trader.execution.protection import system_envelope
from trader.store.journal_db import DbJournal
from trader.store.repos.system_orders import SystemOrderSnapshots
from trader_domain.exchange_models import Side
from trader_domain.exec_ids import BookLetter, ClientIdRole, DispatchKey, DispatchPurpose, client_id
from trader_domain.exec_journal import DispatchRecord, JournalConflictError
from trader_domain.exec_machine import OrderState
from trader_domain.guard_wire import GateOrigin
from trader_domain.venue_models import OrderRequest, OrderType, StpMode

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator
    from pathlib import Path
    from types import CodeType

    from tests.unit.execution.test_reservations_handoff import HandoffRig
    from tests.unit.service.test_system_startup_recovery import _SystemActors
    from trader.config.settings import Settings
    from trader.execution.engine import ExecEngine
    from trader.store.connection import WriterConnection
    from trader_domain.contract_family import ContractFamily


def system_request(engine: ExecEngine, index: int = 1) -> tuple[OrderRequest, ContractFamily]:
    """Request DATA only; only actual submit_system may issue its native record."""
    plan = dispatch()
    template = plan.request
    assert template.envelope is not None
    scope = engine._writes.scope
    key = DispatchKey("ti_" + format(index, "026X"), DispatchPurpose.EMERGENCY, 0, 0)
    envelope = system_envelope(template.envelope)
    request = OrderRequest(
        scope=scope,
        key=template.key,
        dispatch_key=key,
        envelope=envelope,
        client_id=client_id(key, ClientIdRole.EMG, BookLetter.LIVE, scope.segment, 0),
        side=Side.SELL,
        stp=StpMode.EXPIRE_MAKER,
        resp_type=template.resp_type,
        order_type=OrderType.MARKET,
        quantity=Decimal(1),
        price=None,
        tif=None,
        good_till_date_ms=None,
        reduce_only=True,
    )
    return request, plan.approved.family


def system_record(engine: ExecEngine, index: int = 1) -> DispatchRecord:
    """Original final-record constructor; this direct result remains unissued DATA."""
    request, family = system_request(engine, index)
    envelope = request.envelope
    assert envelope is not None
    record = engine._system_record(
        _system_operation(request),
        request,
        _SystemBinding(
            family=family,
            envelope=envelope,
            origin=GateOrigin.SYSTEM,
            trade_id="system-trade-" + str(index),
            safety_exit=True,
        ),
        engine._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000,
    )
    assert record is not None
    return record


@contextmanager
def system_risk(directory: Path) -> Iterator[HandoffRig]:
    """Explicit fixture path preparation; the original Store constructor is unchanged."""
    directory.mkdir(mode=0o700)
    with _real_clock_risk(directory) as risk:
        yield risk


class _BeforeSystemHandoffError(Exception):
    """Explicit test stop after genuine Engine TX1, before any adapter invocation."""


@asynccontextmanager
async def issued_system_actors(
    settings: Settings, risk: HandoffRig, index: int = 1
) -> AsyncIterator[tuple[_SystemActors, DispatchRecord]]:
    """Observe original Engine issuance; never synthesize a receipt or register DATA."""
    async with _native_system_actors(settings, risk) as actors:
        engine = actors.engine
        journal = engine._journal
        assert type(journal) is DbJournal
        snapshots = journal.system_orders()
        assert type(snapshots) is SystemOrderSnapshots
        request, family = system_request(engine, index)
        code = type(engine)._system_handoff.__code__
        task = asyncio.current_task()
        assert task is not None
        captured: list[DispatchRecord] = []

        def stop(actual_code: CodeType, _offset: int) -> None:
            assert actual_code is code
            for entry in snapshots._issued.values():
                record = entry.record()
                if entry.task() is task and record is not None:
                    captured.append(record)
            assert len(captured) == 1
            raise _BeforeSystemHandoffError

        available = tuple(i for i in range(6) if sys.monitoring.get_tool(i) is None)
        assert available
        tool = available[0]
        sys.monitoring.use_tool_id(tool, "system-origin-tx1-fixture")
        try:
            sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, stop)
            sys.monitoring.set_local_events(tool, code, sys.monitoring.events.PY_START)
            with pytest.raises(_BeforeSystemHandoffError):
                await engine.submit_system(
                    request,
                    family=family,
                    envelope=request.envelope,
                    origin=GateOrigin.SYSTEM,
                    trade_id="system-trade-" + str(index),
                    safety_exit=True,
                    deadline_ns=engine._clock.monotonic_ns()
                    + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000,
                )
        finally:
            sys.monitoring.set_local_events(tool, code, 0)
            sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, None)
            sys.monitoring.free_tool_id(tool)
        assert sys.monitoring.get_tool(tool) is None
        assert len(captured) == 1
        assert actors.owner._users == {}
        # Original service lifetime registration, same initiating Task/actor.
        # The snapshot authority was issued only by the original Engine above.
        actors.owner.enter_system(engine)
        try:
            yield actors, captured[0]
        finally:
            actors.owner.leave(engine)


def test_system_original_tx1_tx2_has_no_primary_machine_or_entry_reservation(
    tmp_path: Path,
) -> None:
    with system_risk(tmp_path / "risk") as risk:
        settings = _system_settings(tmp_path / "settings")

        async def scenario() -> None:
            async with issued_system_actors(settings, risk) as (actors, record):
                journal = actors.engine._journal
                assert type(journal) is DbJournal
                snapshots = journal.system_orders()
                assert type(snapshots) is SystemOrderSnapshots
                assert snapshots.machine is actors.records._machine
                journal.reserve(record)
                baseline = await asyncio.to_thread(
                    journal.owner.call, lambda writer: snapshots.current_pending(writer, record)
                )
                assert baseline.state is OrderState.CREATED
                assert baseline.sent_mono_ns is baseline.sent_exchange_ms is None
                assert journal.claim_sent(record)

                def inspect(writer: WriterConnection) -> None:
                    current = snapshots.current_pending(writer, record)
                    assert current.state is OrderState.SENT
                    assert current.sent_mono_ns is not None
                    assert current.acceptance_horizon_mono_ns == record.horizon_local_ns
                    assert current.sent_exchange_ms is None
                    assert writer.query(
                        "SELECT COUNT(*) FROM order_machine WHERE client_id=?", (record.client_id,)
                    ) == [(0,)]
                    assert writer.query(
                        'SELECT reservation_id,side,qty FROM "order" WHERE client_id=?',
                        (record.client_id,),
                    )[0][:2] == (None, Side.SELL.value)

                await asyncio.to_thread(journal.owner.call, inspect)

        asyncio.run(scenario())


def test_system_original_o2_replays_without_claim_or_entry_release(tmp_path: Path) -> None:
    with system_risk(tmp_path / "risk") as risk:
        settings = _system_settings(tmp_path / "settings")

        async def scenario() -> None:
            async with issued_system_actors(settings, risk, 2) as (actors, record):
                journal = actors.engine._journal
                assert type(journal) is DbJournal
                journal.reserve(record)
                journal.never_sent(record.key)
                snapshots = journal.system_orders()
                assert snapshots is not None
                current = await asyncio.to_thread(
                    journal.owner.call, lambda writer: snapshots.current_pending(writer, record)
                )
                assert current.state is OrderState.REJECTED
                assert current.sent_mono_ns is current.sent_exchange_ms is None
                assert await asyncio.to_thread(journal.dispatch_state, record.key) == "NOT_SENT"
                journal.never_sent(record.key)

        asyncio.run(scenario())


def test_system_legacy_dispatch_without_original_snapshot_stays_held(tmp_path: Path) -> None:
    with system_risk(tmp_path / "risk") as risk:
        settings = _system_settings(tmp_path / "settings")

        async def scenario() -> None:
            async with _native_system_actors(settings, risk) as actors:
                journal = actors.engine._journal
                assert type(journal) is DbJournal
                legacy = DbJournal(journal.owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
                record = system_record(actors.engine, 3)
                await asyncio.to_thread(legacy.reserve, record)
                snapshots = journal.system_orders()
                assert snapshots is not None
                with pytest.raises(
                    JournalConflictError, match="SYSTEM_ORDER_ORIGINAL_SNAPSHOT_MISSING"
                ):
                    await asyncio.to_thread(
                        journal.owner.call, lambda writer: snapshots.current_pending(writer, record)
                    )

        asyncio.run(scenario())
