"""Actual incremental SYSTEM cause history; DATA never grants Source readiness.

The original Engine, journal, reducer and financial FULL produce these rows.
Declared query observations and metadata volume are test DATA. The actual
historical Source/Cover receiver is a separate unchanged physical control.
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from time import perf_counter_ns
from typing import TYPE_CHECKING, NoReturn

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.test_system_query_publication import SystemSqlReceiver, prepare_system
from tests.unit.service.test_system_startup_recovery import _real_clock_risk, _system_settings
from tests.unit.store import test_system_order_snapshots as system_fixture
from tests.unit.store.test_system_order_snapshots import issued_system_actors, system_request
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.journal_db import DbJournal
from trader.store.repos import execution as protocol
from trader.store.repos.base import RepositoryConflictError
from trader.store.repos.models import OrderRow
from trader_domain.exec_machine import OrderState
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import OrderRequest, StpMode

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from tests.unit.execution.test_reservations_handoff import HandoffRig
    from tests.unit.service.test_system_startup_recovery import _SystemActors
    from trader.config.settings import Settings
    from trader.execution.engine import ExecEngine
    from trader.store.connection import WriterConnection
    from trader_domain.contract_family import ContractFamily
    from trader_domain.exec_journal import DispatchRecord
    from trader_domain.venue_models import VenueFill


@asynccontextmanager
async def _committed_query(
    risk: HandoffRig, settings: Settings
) -> AsyncIterator[tuple[_SystemActors, DispatchRecord, VenueFill]]:
    def reducing_request(engine: ExecEngine, index: int = 1) -> tuple[OrderRequest, ContractFamily]:
        # Paired declared request DATA only. The original reducing serializer
        # requires Maker, whereas the shared PRIMARY template uses Taker.
        request, family = system_request(engine, index)
        body = {name: getattr(request, name) for name in type(request).model_fields}
        body["stp"] = StpMode.EXPIRE_MAKER
        corrected = OrderRequest.model_validate(body, strict=True)
        assert corrected.reduce_only
        assert corrected.stp is StpMode.EXPIRE_MAKER
        return corrected, family

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(system_fixture, "system_request", reducing_request)
        async with issued_system_actors(settings, risk) as (actors, record):
            journal = actors.engine._journal
            assert type(journal) is DbJournal
            journal.reserve(record)
            assert journal.claim_sent(record)
            oms = actors.owner.native_composition()._oms
            prepared, fill = await asyncio.to_thread(prepare_system, oms, record)
            original = risk.durable.repository.financial_snapshot()
            receiver = SystemSqlReceiver(risk, oms, prepared)
            await asyncio.to_thread(
                risk.durable.repository.commit_reconciliation, prepared.prepared, receiver.binding
            )
            assert risk.durable.repository.financial_snapshot() == original
            observed = await asyncio.to_thread(
                risk.runtime.intents.ownership_snapshot,
                RiskBook.LIVE,
                risk.durable.repository._digest,
            )
            assert any(
                row.client_id == record.client_id and row.cum_qty == fill.quantity
                for row in observed.orders
            )
            yield actors, record, fill


def _causes(risk: HandoffRig) -> tuple[protocol.OwnershipSystemQueryCause, ...]:
    owner = risk.runtime.core_writer
    risk.runtime.intents.ownership_snapshot(RiskBook.LIVE, risk.durable.repository._digest)

    def read(writer: WriterConnection) -> tuple[protocol.OwnershipSystemQueryCause, ...]:
        assert writer is owner._writer
        assert owner.audit_connection_is_owned(writer)
        with writer.transaction():
            audit = AuditLog(writer, risk.runtime.clock)
            audit.verify_new()
            return risk.runtime.intents._system_query_history_pending(
                writer, RiskBook.LIVE, audit.head().sequence
            )

    return owner.call(read, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


def test_actual_system_fill_history_retains_only_original_nonempty_cause_at_production_volume(
    tmp_path: Path,
) -> None:
    directory = tmp_path / "risk"
    directory.mkdir(mode=0o700)
    with _real_clock_risk(directory) as risk:
        settings = _system_settings(tmp_path / "settings")

        async def scenario() -> None:
            async with _committed_query(risk, settings) as (_actors, record, fill):
                original = await asyncio.to_thread(_causes, risk)
                assert len(original) == 1
                cause = original[0]
                assert type(cause) is protocol.OwnershipSystemQueryCause
                assert cause.book is RiskBook.LIVE
                assert cause.client_id == record.client_id
                assert type(cause.before) is type(cause.after) is OrderRow
                assert cause.before.cum_qty == 0
                assert cause.after.cum_qty == fill.quantity
                assert cause.after.state == OrderState.PARTIALLY_FILLED.value
                assert (
                    0
                    < cause.before_economic_sequence
                    <= cause.before_sequence
                    < cause.query_sequence
                )
                owner, clock = risk.runtime.core_writer, risk.runtime.clock
                database_before = await asyncio.to_thread(
                    owner.call,
                    lambda writer: (
                        tuple(writer.query('SELECT * FROM "order" ORDER BY client_id')),
                        tuple(writer.query("SELECT * FROM fill ORDER BY trade_id")),
                        tuple(writer.query("SELECT * FROM risk_publication ORDER BY seq")),
                    ),
                    wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                )

                def seed() -> None:
                    for first in range(0, 20_000, 128):

                        def append(writer: WriterConnection, first: int = first) -> None:
                            assert writer is owner._writer
                            with writer.transaction():
                                audit = AuditLog(writer, clock)
                                for index in range(first, min(first + 128, 20_000)):
                                    audit.append_pending(
                                        "reconciliation.history.volume-data",
                                        {"index": index},
                                        AuditContext(
                                            "SYSTEM", "reconciliation.history.test", RiskBook.LIVE
                                        ),
                                    )

                        owner.call(append, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)

                await asyncio.to_thread(seed)
                started, real_started = perf_counter_ns(), clock.monotonic_ns()
                after = await asyncio.to_thread(_causes, risk)
                elapsed, real_elapsed = (
                    perf_counter_ns() - started,
                    clock.monotonic_ns() - real_started,
                )
                assert 0 < elapsed < FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
                assert real_elapsed > 0  # Actual SystemClock, no frozen or substituted read clock.
                assert after == original
                assert after[0] is original[0]
                repeated = await asyncio.to_thread(_causes, risk)
                assert repeated == original
                assert repeated[0] is original[0]

                def inspect(writer: WriterConnection) -> None:
                    assert writer is owner._writer
                    assert (
                        tuple(writer.query('SELECT * FROM "order" ORDER BY client_id')),
                        tuple(writer.query("SELECT * FROM fill ORDER BY trade_id")),
                        tuple(writer.query("SELECT * FROM risk_publication ORDER BY seq")),
                    ) == database_before
                    assert writer.query(
                        "SELECT COUNT(*) FROM audit_log WHERE action=?",
                        ("reconciliation.history.volume-data",),
                    ) == [(20_000,)]
                    assert writer.query(
                        "SELECT row_hash FROM audit_log WHERE seq=?", (cause.query_sequence,)
                    ) == [(cause.query_row_hash,)]
                    fill_count = writer.query("SELECT COUNT(*) FROM fill")[0][0]
                    assert type(fill_count) is int
                    assert len(after) <= fill_count

                await asyncio.to_thread(
                    owner.call, inspect, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
                )

        asyncio.run(scenario())


@pytest.mark.parametrize(
    "damage", ["cause-constructor", "cause-field", "history-fold", "supplier-method"]
)
def test_actual_system_history_checks_defining_originals_before_constructor_or_getter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, damage: str
) -> None:
    directory = tmp_path / "risk"
    directory.mkdir(mode=0o700)
    with _real_clock_risk(directory) as risk:
        settings = _system_settings(tmp_path / "settings")

        async def scenario() -> None:
            async with _committed_query(risk, settings):
                baseline = await asyncio.to_thread(_causes, risk)
                assert len(baseline) == 1
                owner = risk.runtime.core_writer
                calls: list[bool] = []

                def trap(*_args: object, **_kwargs: object) -> NoReturn:
                    calls.append(True)
                    raise AssertionError("changed definition must never execute")

                def inspect(writer: WriterConnection) -> tuple[object, ...]:
                    return (
                        AuditLog(writer, risk.runtime.clock).head(),
                        tuple(writer.query('SELECT * FROM "order" ORDER BY client_id')),
                        tuple(writer.query("SELECT * FROM fill ORDER BY trade_id")),
                        tuple(writer.query("SELECT total_changes()")),
                    )

                before = await asyncio.to_thread(
                    owner.call, inspect, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
                )
                with monkeypatch.context() as patch:
                    if damage == "cause-constructor":
                        patch.setattr(protocol.OwnershipSystemQueryCause, "__init__", trap)
                    elif damage == "cause-field":
                        patch.setattr(protocol.OwnershipSystemQueryCause, "before", property(trap))
                    elif damage == "history-fold":
                        patch.setattr(protocol, "_ownership_history", trap)
                    else:
                        patch.setattr(
                            protocol.IntentRepository, "_system_query_history_pending", trap
                        )

                    def reject(writer: WriterConnection) -> None:
                        with (
                            writer.transaction(),
                            pytest.raises(
                                RepositoryConflictError,
                                match=r"^OWNERSHIP_SYSTEM_ORIGINAL_HISTORY_DEFINITION_CHANGED$",
                            ),
                        ):
                            protocol._NATIVE_SYSTEM_QUERY_HISTORY_PENDING_ORIGINAL(
                                risk.runtime.intents,
                                writer,
                                RiskBook.LIVE,
                                AuditLog(writer, risk.runtime.clock).head().sequence,
                            )

                    await asyncio.to_thread(
                        owner.call, reject, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
                    )
                    assert calls == []
                assert await asyncio.to_thread(_causes, risk) == baseline
                assert (
                    await asyncio.to_thread(
                        owner.call, inspect, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
                    )
                    == before
                )

        asyncio.run(scenario())
