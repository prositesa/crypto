"""Real native financial/OMS FULL; selected private-read facts are explicit DATA.

The SQL receiver is not a Source/private-reader lease, account update or native
Cover close. Original financial algorithms, ledger verification and real Writer
are exercised; no entry reservation is invented for the reducing SYSTEM order.
"""

from __future__ import annotations

import asyncio
from decimal import Decimal
from hashlib import sha256
from typing import TYPE_CHECKING

import pytest
from pydantic import TypeAdapter

from tests.unit.execution import oms_normal_inputs
from tests.unit.recon import test_compare as query_cases
from tests.unit.service.test_system_startup_recovery import (
    _native_system_actors,
    _real_clock_risk,
    _system_settings,
)
from tests.unit.store.test_system_order_snapshots import system_record
from trader.execution.oms import OMS, NativeReconPreparation, OmsConflictError
from trader.risk.durable_repository import _issue_native_recon_store
from trader.store.journal_db import DbJournal
from trader.store.repos.base import load_row
from trader.store.repos.models import FillRow
from trader.store.repos.recon_runtime import NativeQueryFillReception
from trader.store.repos.risk_publication import RiskPublicationRepository
from trader_domain.exchange_models import OrderStatus, Side
from trader_domain.exec_ids import Ownership
from trader_domain.exec_publication import PreparedReconPublication, ReconOrderData
from trader_domain.recon_model import ReconLocalState, ReconPolicy, compare
from trader_domain.risk_ports import AuditWriteError
from trader_domain.venue_models import VenueFill, VenueResult

if TYPE_CHECKING:
    from pathlib import Path

    from tests.unit.execution.test_reservations_handoff import HandoffRig
    from trader.store.connection import WriterConnection
    from trader_domain.exec_journal import DispatchRecord
    from trader_domain.exec_machine import OrderEvidence, OrderRecord


def prepare_system(
    oms: OMS, record: DispatchRecord, *, wrong_side: bool = False, missing_fill: bool = False
) -> tuple[NativeReconPreparation, VenueFill]:
    journal = oms._journal
    snapshots = journal.system_orders()
    assert snapshots is not None
    before = journal.owner.call(lambda writer: snapshots.current_pending(writer, record))
    at = journal.clock.monotonic_ns()
    observed = oms_normal_inputs.snapshot(
        before,
        OrderStatus.PARTIALLY_FILLED,
        Decimal("0.5"),
        side=record.side,
        reduce_only=True,
        update_time_ms=2000,
        average_price=Decimal("100.5"),
    )
    assert record.side is not None
    fill = VenueFill(
        scope=before.scope,
        key=before.key,
        trade_id="system-query-fill",
        order_id=observed.order_id,
        client_id=before.client_id,
        side=(Side.BUY if record.side is Side.SELL else Side.SELL) if wrong_side else record.side,
        quantity=Decimal("0.5"),
        price=Decimal("100.5"),
        commission=Decimal("-0.02"),
        commission_asset="USDT",
        realized_pnl=Decimal("7.5"),
        event_time_ms=2000,
        ownership=Ownership.OWN,
    )
    fills = () if missing_fill else (fill,)
    packet = query_cases.packet(
        at,
        before.scope,
        orders=query_cases.capture((observed,), before.scope, at),
        all_orders=query_cases.capture((observed,), before.scope, at),
        fills=query_cases.capture(fills, before.scope, at - 2),
    )
    read = query_cases.read(
        at,
        book=before.scope.book,
        venue_id=before.scope.venue_id,
        boot_id=record.tx2_boot_id,
        started_mono_ns=at - 5,
        as_of_utc_ns=journal.clock.now_utc_ns(),
        full=False,
        segments=(packet,),
    )
    local = ReconLocalState(
        book=before.scope.book, venue_id=before.scope.venue_id, orders=(before,)
    )
    policy = ReconPolicy()
    selected: list[tuple[OrderRecord, OrderRecord, OrderEvidence]] = []
    verdicts = compare(local, read, policy, order_evidence=selected)
    assert len(selected) == 1
    _before, after, evidence = selected[0]
    assert packet.fills is not None
    raw = TypeAdapter(VenueResult[tuple[VenueFill, ...]]).dump_json(packet.fills.result)
    reception = NativeQueryFillReception(
        before.scope, record.tx2_boot_id, at - 2, sha256(raw).hexdigest(), fills
    )
    head = RiskPublicationRepository(journal.owner).load()
    assert head is not None
    return oms.prepare_reconciliation(
        head.sha256,
        local,
        read,
        policy,
        verdicts,
        (ReconOrderData(record.key, before, after, evidence),),
        (reception,),
    ), fill


class SystemSqlReceiver:
    """Explicit controlled original SQL composition, never the native Source."""

    def __init__(
        self, risk: HandoffRig, oms: OMS, prepared: NativeReconPreparation, *, fail: bool = False
    ) -> None:
        self.risk, self.oms, self.prepared, self.fail = risk, oms, prepared, fail
        self._owner = oms._owner
        self._writer, self._clock, self._journal = self._owner, self._owner.clock, oms._journal
        self.binding = _issue_native_recon_store(
            self.publish, self.verify, self.validate, self, self._owner
        )

    def verify(self) -> None:
        self.oms.verify_native_owner()

    def validate(self, lease: object, prepared: PreparedReconPublication) -> None:
        assert lease is self
        assert prepared is self.prepared.prepared
        self.prepared.check(self.oms)

    def publish(
        self,
        original: object,
        before: str,
        candidates: tuple[bytes, ...],
        prepared: PreparedReconPublication,
    ) -> None:
        assert original is self._owner
        assert prepared is self.prepared.prepared

        def write(writer: WriterConnection) -> None:
            with writer.transaction():
                self.oms.reconciliation_pending(writer, before, candidates, self.prepared)
                RiskPublicationRepository(self._owner).complete_reconciliation_pending(
                    writer, before, candidates, prepared.data
                )
                if self.fail:
                    raise RuntimeError("controlled actual FULL rollback")

        self._owner.call(write)


@pytest.mark.parametrize("fail", [False, True], ids=["commit", "rollback"])
def test_system_nonzero_query_fill_keeps_original_financial_ledger_in_same_full(
    tmp_path: Path, fail: bool
) -> None:
    with _real_clock_risk(tmp_path / "risk") as risk:
        settings = _system_settings(tmp_path / "settings")

        async def scenario() -> None:
            async with _native_system_actors(settings, risk) as actors:
                journal = actors.engine._journal
                assert type(journal) is DbJournal
                record = system_record(actors.engine)
                await asyncio.to_thread(journal.reserve, record)
                assert await asyncio.to_thread(journal.claim_sent, record)
                oms = actors.owner.native_composition()._oms
                prepared, fill = await asyncio.to_thread(prepare_system, oms, record)
                data = prepared.prepared.data
                assert data.lifecycle == ()
                assert data.ledger_after == data.ledger_before
                receiver = SystemSqlReceiver(risk, oms, prepared, fail=fail)
                if fail:
                    with pytest.raises(
                        AuditWriteError, match="native FULL reconciliation Store did not commit"
                    ):
                        await asyncio.to_thread(
                            risk.durable.repository.commit_reconciliation,
                            prepared.prepared,
                            receiver.binding,
                        )
                else:
                    assert (
                        await asyncio.to_thread(
                            risk.durable.repository.commit_reconciliation,
                            prepared.prepared,
                            receiver.binding,
                        )
                        is None
                    )

                def inspect(writer: WriterConnection) -> None:
                    current = RiskPublicationRepository(journal.owner)._verified(writer)
                    assert current is not None
                    assert current.row.sha256 == data.financial_before
                    assert current.head.ledger == data.ledger_before
                    row = load_row(
                        writer,
                        FillRow,
                        (
                            fill.scope.venue_id.value,
                            fill.key.segment.value,
                            fill.key.symbol,
                            fill.trade_id,
                        ),
                        journal.clock,
                    )
                    if fail:
                        assert row is None
                    else:
                        assert row is not None
                        assert record.side is not None
                        assert row.side == record.side.value
                        assert row.trade_ref == record.trade_id
                        assert row.realized_pnl == Decimal("7.5")
                        assert row.commission == Decimal("-0.02")
                        assert row.commission_asset == "USDT"
                        assert row.qty == Decimal("0.5")

                await asyncio.to_thread(journal.owner.call, inspect)

        asyncio.run(scenario())


@pytest.mark.parametrize("defect", ["side", "missing_fill"])
def test_system_query_wrong_reducing_side_or_missing_unique_fill_is_no_effect(
    tmp_path: Path, defect: str
) -> None:
    with _real_clock_risk(tmp_path / "risk") as risk:
        settings = _system_settings(tmp_path / "settings")

        async def scenario() -> None:
            async with _native_system_actors(settings, risk) as actors:
                journal = actors.engine._journal
                assert type(journal) is DbJournal
                record = system_record(actors.engine)
                await asyncio.to_thread(journal.reserve, record)
                assert await asyncio.to_thread(journal.claim_sent, record)
                oms = actors.owner.native_composition()._oms
                with pytest.raises(
                    OmsConflictError,
                    match=r"OMS_SYSTEM_(FILL_NATIVE_IDENTITY_CHANGED|UNIQUE_NATIVE_FILLS_REQUIRED)",
                ):
                    await asyncio.to_thread(
                        prepare_system,
                        oms,
                        record,
                        wrong_side=defect == "side",
                        missing_fill=defect == "missing_fill",
                    )
                assert await asyncio.to_thread(
                    journal.owner.call, lambda writer: writer.query("SELECT COUNT(*) FROM fill")
                ) == [(0,)]

        asyncio.run(scenario())
