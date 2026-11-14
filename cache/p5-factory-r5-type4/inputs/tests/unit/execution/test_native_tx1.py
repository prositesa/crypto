"""Actual RiskEngine preparation + FULL Store TX1, with no exchange or LIVE authority.

Structured request data uses the retained synthetic journal fixture; this tests
native publication, not a registry/profile/read producer or a signing gate.
"""

import asyncio
import hashlib
from dataclasses import replace
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.test_journal_model import make_record
from tests.unit.execution.test_reservations_handoff import (
    HandoffRig,
    HandoffSource,
    clock_config,
    handoff_rig,
)
from tests.unit.risk.test_engine_evaluate import RELEASE
from trader.risk import memory_store as native_memory
from trader.risk.engine import PreviewPacket, RiskEngine
from trader.risk.inputs import RepositoryClock
from trader.risk.memory_store import AdmissionStamp, InvalidCommit, Stale
from trader.risk.prepared import EntryCommitted, PreparedEntry
from trader.store import core_database_settings
from trader.store.audit_db import AuditLog
from trader.store.connection import WriterConnection
from trader.store.repos.risk_publication import RiskPublicationRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service.entry_publication import NativeEntryPublication
from trader.sys.service.risk_wiring import DurableRiskPublication
from trader_domain.clock import ManualClock
from trader_domain.contract_family import decimal_text
from trader_domain.exec_ids import BookLetter, ClientIdRole, DispatchKey, DispatchPurpose, client_id
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_plan import _envelope
from trader_domain.guard_wire import GateOrigin, WriteRequest, decode, encode
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.risk_ports import AuditWriteError
from trader_domain.risk_reservations import ReservationPhase, empty_ledger
from trader_domain.venue_models import VenueScope
from trader_domain.venues import venue_of


def publication(current: HandoffRig) -> NativeEntryPublication:
    return NativeEntryPublication(current.engine, current.durable, current.runtime.intents)


def dispatch_data(prepared: PreparedEntry) -> DispatchRecord:
    approval = prepared.answer.approval
    assert approval is not None
    approval.verify()
    key = DispatchKey(approval.intent_id, DispatchPurpose.PRIMARY, 0, 0)
    cid = client_id(key, ClientIdRole.ENT, BookLetter.LIVE, approval.venue, 0)
    base = make_record()
    original = decode(WriteRequest, base.canonical_request)
    params = {
        "symbol": approval.symbol,
        "side": approval.side.value,
        "quantity": decimal_text(approval.quantity),
        "type": approval.order_kind.value,
    }
    if approval.entry_price is not None:
        params["price"] = decimal_text(approval.entry_price)
    if approval.time_in_force is not None:
        params["timeInForce"] = approval.time_in_force.value
    wire = replace(
        original,
        request_id="native-tx1-" + approval.intent_id,
        client_id=cid,
        intent_id=approval.intent_id,
        params=params,
        envelope=_envelope(approval),
    )
    encoded = encode(wire)
    return replace(
        base,
        key=key,
        origin=GateOrigin(prepared.intent.origin.value),
        scope=VenueScope(
            book=approval.book, venue_id=venue_of(approval.venue), segment=approval.venue
        ),
        instrument=approval.key,
        family=approval.family,
        client_id=cid,
        side=approval.side,
        quantity=approval.quantity,
        canonical_request=encoded,
        request_hash=hashlib.sha256(encoded).hexdigest(),
        gate_request_sha256=hashlib.sha256(encoded).hexdigest(),
    )


def counts(current: HandoffRig) -> tuple[int, ...]:
    def read(writer: WriterConnection) -> tuple[int, ...]:
        result = []
        for query in (
            "SELECT COUNT(*) FROM risk_publication",
            "SELECT COUNT(*) FROM risk_check",
            "SELECT COUNT(*) FROM trade_intent",
            "SELECT COUNT(*) FROM dispatch",
            'SELECT COUNT(*) FROM "order"',
            "SELECT COUNT(*) FROM event_outbox",
        ):
            value = writer.query(query)[0][0]
            assert type(value) is int
            result.append(value)
        return tuple(result)

    return current.runtime.journal.owner.call(read)


def test_real_prepared_decision_and_dispatch_commit_as_one_full_native_unit(tmp_path: Path) -> None:
    with handoff_rig(tmp_path) as current:
        service = publication(current)
        before = current.durable.repository.financial_snapshot()
        initial = counts(current)

        async def run() -> EntryCommitted:
            async with current.engine.prepare_entry(current.world.intents[0]) as prepared:
                assert current.durable.repository.financial_snapshot() == before
                assert counts(current) == initial
                result = service.commit(prepared, dispatch_data(prepared))
                assert isinstance(result, EntryCommitted)
                return result

        result = asyncio.run(run())
        assert result.receipt.cash is not None
        assert result.receipt.context is not None
        assert result.ledger.items[0].phase is ReservationPhase.DISPATCHED
        assert not result.duplicate
        after = counts(current)
        assert after[0] == initial[0] + 2
        assert after[1:5] == (1, 1, 1, 1)
        owner = current.runtime.journal.owner
        assert owner.call(lambda writer: writer.query("SELECT state FROM trade_intent")) == [
            ("DISPATCHED",)
        ]
        assert owner.call(lambda writer: writer.query("SELECT state FROM dispatch")) == [
            ("CREATED",)
        ]
        assert owner.call(lambda writer: writer.query('SELECT state FROM "order"')) == [
            ("CREATED",)
        ]
        stored = RiskPublicationRepository(owner).load()
        assert stored is not None
        assert stored.snapshot == current.durable.repository.financial_snapshot()
        assert current.durable.is_durable() is True
        assert not hasattr(result, "token")
        assert not hasattr(result, "live_authorized")


def test_twenty_actual_concurrent_preparations_publish_one_dispatch(tmp_path: Path) -> None:
    with handoff_rig(tmp_path) as current:
        service = publication(current)
        initial = counts(current)

        async def submit() -> EntryCommitted:
            async with current.engine.prepare_entry(current.world.intents[0]) as prepared:
                key = DispatchKey(prepared.intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)
                retained = service.retained(prepared, key)
                result = service.commit(prepared, retained or dispatch_data(prepared))
                assert isinstance(result, EntryCommitted)
                return result

        async def run() -> tuple[EntryCommitted, ...]:
            return tuple(await asyncio.gather(*(submit() for _ in range(20))))

        results = asyncio.run(run())
        assert len(results) == 20
        assert sum(not result.duplicate for result in results) == 1
        assert all(result.dispatch == results[0].dispatch for result in results)
        after = counts(current)
        assert after[0] == initial[0] + 2
        assert after[1:5] == (1, 1, 1, 1)
        assert current.durable.is_durable() is True


@pytest.mark.parametrize("stage", ["intent", "dispatch", "order", "final_checkpoint"])
def test_real_sql_failure_rolls_back_whole_native_tx1(tmp_path: Path, stage: str) -> None:
    with handoff_rig(tmp_path) as current:
        service = publication(current)
        before = current.durable.repository.financial_snapshot()
        initial = counts(current)
        owner = current.runtime.journal.owner
        head = owner.call(lambda writer: AuditLog(writer, owner.clock).verify())
        tables = {
            "intent": "trade_intent",
            "dispatch": "dispatch",
            "order": "'order'",
            "final_checkpoint": "risk_publication",
        }
        condition = " WHEN NEW.seq > " + str(initial[0] + 1) if stage == "final_checkpoint" else ""
        owner.call(
            lambda writer: writer.execute(
                "CREATE TRIGGER synthetic_native_tx1_failure BEFORE INSERT ON "
                + tables[stage]
                + condition
                + " BEGIN SELECT RAISE(ABORT,'synthetic native TX1 failure'); END"
            )
        )
        try:

            async def run() -> None:
                async with current.engine.prepare_entry(current.world.intents[0]) as prepared:
                    with pytest.raises(
                        AuditWriteError, match="native FULL entry Store did not commit"
                    ):
                        service.commit(prepared, dispatch_data(prepared))

            asyncio.run(run())
            assert counts(current) == initial
            assert current.durable.repository.financial_snapshot() == before
            assert owner.call(lambda writer: AuditLog(writer, owner.clock).verify()) == head
            assert current.durable.is_durable() is True
        finally:
            owner.call(lambda writer: writer.execute("DROP TRIGGER synthetic_native_tx1_failure"))


def test_foreign_real_full_store_with_identical_native_genesis_is_refused(tmp_path: Path) -> None:
    (tmp_path / "one").mkdir()
    (tmp_path / "two").mkdir()
    with handoff_rig(tmp_path / "one") as one, handoff_rig(tmp_path / "two") as two:
        assert (
            one.durable.repository.financial_snapshot()
            == two.durable.repository.financial_snapshot()
        )
        with pytest.raises(InvalidCommit, match="same actual risk and Store owners"):
            NativeEntryPublication(one.engine, one.durable, two.runtime.intents)


@pytest.mark.parametrize("target", ["owner", "backend"])
def test_postprepare_foreign_real_store_replacement_is_refused(tmp_path: Path, target: str) -> None:
    (tmp_path / "one").mkdir()
    (tmp_path / "two").mkdir()
    with handoff_rig(tmp_path / "one") as one, handoff_rig(tmp_path / "two") as two:
        service = publication(one)
        before_one, before_two = counts(one), counts(two)
        original_owner = one.durable._store.owner
        original_backend = one.durable.repository._store

        async def run() -> None:
            async with one.engine.prepare_entry(one.world.intents[0]) as prepared:
                record = dispatch_data(prepared)
                try:
                    if target == "owner":
                        one.durable._store.owner = two.runtime.journal.owner
                    else:
                        one.durable.repository._store = two.durable.repository._store
                    with pytest.raises(
                        InvalidCommit, match=r"original writer changed|original owner changed"
                    ):
                        service.commit(prepared, record)
                finally:
                    one.durable._store.owner = original_owner
                    one.durable.repository._store = original_backend

        asyncio.run(run())
        assert counts(one) == before_one
        assert counts(two) == before_two


def test_expired_preparation_lease_never_publishes(tmp_path: Path) -> None:
    with handoff_rig(tmp_path) as current:
        service = publication(current)
        before = counts(current)

        async def run() -> None:
            async with current.engine.prepare_entry(current.world.intents[0]) as prepared:
                record = dispatch_data(prepared)
            with pytest.raises(InvalidCommit, match="lease or owner changed"):
                service.commit(prepared, record)

        asyncio.run(run())
        assert counts(current) == before


def test_actual_clock_root_change_makes_preparation_stale_without_effect(tmp_path: Path) -> None:
    with handoff_rig(tmp_path) as current:
        service = publication(current)
        before = counts(current)

        async def run() -> None:
            async with current.engine.prepare_entry(current.world.intents[0]) as prepared:
                record = dispatch_data(prepared)
                await current.durable.repository.clock_source().probe_once()
                assert isinstance(service.commit(prepared, record), Stale)

        asyncio.run(run())
        assert counts(current) == before


def test_restart_reuses_actual_committed_native_tx1_without_fresh_authority(tmp_path: Path) -> None:
    with handoff_rig(tmp_path) as current:
        service = publication(current)

        async def first() -> EntryCommitted:
            async with current.engine.prepare_entry(current.world.intents[0]) as prepared:
                result = service.commit(prepared, dispatch_data(prepared))
                assert isinstance(result, EntryCommitted)
                return result

        original = asyncio.run(first())
        retained = current.durable.repository.financial_snapshot()
        before = counts(current)
        current.runtime.close()
        later = ExecutionStoreRuntime(
            ManualClock(current.world.inputs.now_utc_ns),
            journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        try:
            later.open_writer(
                core_database_settings(tmp_path, busy_timeout_ms=500), wait_for_dead_holder=True
            )
            financial = DurableRiskPublication(
                later.journal.owner,
                states=(current.world.state,),
                ledgers=(empty_ledger(RiskBook.LIVE),),
                clock_config=clock_config(current.world),
            )
            engine = RiskEngine(
                financial.repository,
                HandoffSource(current.world, financial.repository),
                release_sha256=RELEASE,
            )
            successor = NativeEntryPublication(engine, financial, later.intents)
            assert RepositoryClock(financial.repository).now_utc_ns() is None

            async def replay() -> EntryCommitted:
                async with engine.prepare_entry(current.world.intents[0]) as prepared:
                    key = DispatchKey(prepared.intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)
                    record = successor.retained(prepared, key)
                    assert record == original.dispatch
                    result = successor.commit(prepared, record)
                    assert isinstance(result, EntryCommitted)
                    return result

            again = asyncio.run(replay())
            assert again.duplicate
            assert again.receipt == original.receipt
            assert financial.repository.financial_snapshot() == retained
            assert counts(HandoffRig(later, financial, engine, current.world)) == before
        finally:
            later.close()


class UnavailableSource:
    async def collect(self, intent: TradeIntent, expected: AdmissionStamp) -> PreviewPacket:
        del intent, expected
        raise OSError("declared synthetic source unavailable")


def test_actual_native_source_failure_publishes_rejection_without_dispatch(tmp_path: Path) -> None:
    with handoff_rig(tmp_path) as current:
        engine = RiskEngine(current.durable.repository, UnavailableSource(), release_sha256=RELEASE)
        service = NativeEntryPublication(engine, current.durable, current.runtime.intents)

        async def run() -> EntryCommitted:
            async with engine.prepare_entry(current.world.intents[0]) as prepared:
                assert prepared.answer.approval is None
                result = service.commit(prepared, None)
                assert isinstance(result, EntryCommitted)
                return result

        result = asyncio.run(run())
        assert result.receipt.answer.approval is None
        assert result.dispatch is None
        owner = current.runtime.journal.owner
        assert owner.call(lambda writer: writer.query("SELECT state FROM trade_intent")) == [
            ("REJECTED",)
        ]
        assert counts(current)[1:5] == (1, 1, 0, 0)


def test_original_fee_operations_are_held_before_the_actual_source_callback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with handoff_rig(tmp_path) as current:

        def forbidden(*_args: object, **_kwargs: object) -> None:
            raise AssertionError("late fee-association replacement must not be used")

        class LateChangingSource(HandoffSource):
            async def collect(self, intent: TradeIntent, expected: AdmissionStamp) -> PreviewPacket:
                packet = await super().collect(intent, expected)
                monkeypatch.setattr(native_memory, "_fee_association", forbidden)
                return packet

        repository = current.durable.repository
        engine = RiskEngine(
            repository, LateChangingSource(current.world, repository), release_sha256=RELEASE
        )
        service = NativeEntryPublication(engine, current.durable, current.runtime.intents)

        async def run() -> EntryCommitted:
            async with engine.prepare_entry(current.world.intents[0]) as prepared:
                result = service.commit(prepared, dispatch_data(prepared))
                assert isinstance(result, EntryCommitted)
                return result

        result = asyncio.run(run())
        assert result.ledger.items[0].phase is ReservationPhase.DISPATCHED
        assert current.durable.is_durable() is True


def test_actual_mismatched_dispatch_origin_rolls_back_native_tx1(tmp_path: Path) -> None:
    with handoff_rig(tmp_path) as current:
        service = publication(current)
        before = current.durable.repository.financial_snapshot()
        initial = counts(current)
        owner = current.runtime.journal.owner
        head = owner.call(lambda writer: AuditLog(writer, owner.clock).verify())

        async def run() -> None:
            async with current.engine.prepare_entry(current.world.intents[0]) as prepared:
                record = dispatch_data(prepared)
                assert record.origin is GateOrigin.MANUAL
                changed = replace(record, origin=GateOrigin.AI)
                with pytest.raises(
                    AuditWriteError, match="native FULL entry Store did not commit"
                ) as raised:
                    service.commit(prepared, changed)
                assert type(raised.value.__cause__) is ValueError
                assert raised.value.__cause__.args == ("dispatch approval binding refused",)

        asyncio.run(run())
        assert counts(current) == initial
        assert current.durable.repository.financial_snapshot() == before
        assert owner.call(lambda writer: AuditLog(writer, owner.clock).verify()) == head
        assert current.durable.is_durable() is True
