"""E11 real RiskEngine + native financial models + actual FULL Store publication.

LIVE facts here are explicit retained synthetic fixture facts, not runtime
consent, a real guard/registry or exchange evidence. No VenueWrites is composed.
"""

import asyncio
import json
import sqlite3
from collections import Counter
from collections.abc import Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from fractions import Fraction
from pathlib import Path
from threading import Event, get_ident
from typing import Literal

import pytest
from pydantic import ValidationError

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.risk.engine_support import entry_case, on_book
from tests.unit.risk.test_engine_evaluate import RELEASE, World
from trader.risk.clock_source import OwnedClockConfig
from trader.risk.durable_repository import DurableRiskRepository, NativeFinancialStore
from trader.risk.durable_state import decode_state
from trader.risk.engine import PreviewPacket, RiskEngine
from trader.risk.inputs import RepositoryClock
from trader.risk.memory_store import (
    AdmissionStamp,
    EvaluationRequest,
    InvalidCommit,
    LifecycleApplied,
    MemoryRiskRepository,
    NativeRiskRepository,
    PreparedStateEvents,
    StateEventsCommitted,
)
from trader.risk.reservations import Dispatch, Fill, Revoke, Terminal, Unknown
from trader.store import core_database_settings
from trader.store.audit_db import AuditHead, AuditLog
from trader.store.connection import WriterConnection
from trader.store.repos import risk_publication
from trader.store.repos.native import intent_copy
from trader.store.repos.risk_publication import PublicationRow, RiskPublicationRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service.risk_wiring import DurableRiskPublication
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import ClockOffsetPolicy, ManualClock
from trader_domain.risk_intent import RiskBook, TradeIntent, parse_intent_json
from trader_domain.risk_ports import AuditWriteError
from trader_domain.risk_records import canonical_json, plain_object
from trader_domain.risk_reservations import (
    OrderBinding,
    ReservationEvent,
    ReservationEventKind,
    empty_ledger,
    reservation_views,
)
from trader_domain.risk_state import RiskState, establish_restored, transition_records
from trader_domain.venues import VenueId


@dataclass(frozen=True, slots=True)
class FixtureTime:
    ms: int

    async def server_time_ms(self) -> int:
        return self.ms


def live_world() -> World:
    intent, inputs, limits, state, derived, policy = on_book(entry_case(), RiskBook.LIVE)
    initial = RiskState.start(
        book=RiskBook.LIVE,
        scope=state.scope,
        equity=state.ledger.equity,
        durable=True,
        now_ns=inputs.now_utc_ns,
    )
    return World((intent,), inputs, limits, initial, derived, policy, {})


def clock_config(world: World) -> OwnedClockConfig:
    return OwnedClockConfig(
        source=VenueId.BINANCE,
        policy=ClockOffsetPolicy(sample_count=1),
        clock=ManualClock(world.inputs.now_utc_ns),
        time_source=FixtureTime(world.inputs.now_utc_ns // 1_000_000),
    )


@dataclass
class HandoffSource:
    """The retained read-only fixture packet pattern over either exact native owner."""

    world: World
    repository: NativeRiskRepository
    calls: Counter[str] = field(default_factory=Counter)

    async def collect(self, intent: TradeIntent, expected: AdmissionStamp) -> PreviewPacket:
        self.calls[intent.intent_id] += 1
        await asyncio.sleep(0)
        snapshot = self.repository.read(intent.book)
        assert snapshot is not None
        return PreviewPacket(
            intent=intent,
            expected=expected,
            inputs=self.world.inputs.model_copy(
                update={"reservations": reservation_views(snapshot.ledger).views}
            ),
            limits=self.world.limits,
            policy=self.world.policy_of(intent),
            derived=self.world.derived,
            stage_a=None,
        )


@dataclass(frozen=True, slots=True)
class HandoffRig:
    runtime: ExecutionStoreRuntime
    durable: DurableRiskPublication
    engine: RiskEngine
    world: World


@contextmanager
def handoff_rig(
    tmp_path: Path, *, requested_leverage: Literal[1] | None = None
) -> Iterator[HandoffRig]:
    world = live_world()
    if requested_leverage is not None:
        if type(requested_leverage) is not int or requested_leverage != 1:
            raise ValueError("fixture request is exactly leverage one")
        original = world.intents[0]
        document = plain_object(intent_copy(original))
        document["leverage_request"] = requested_leverage
        world = replace(world, intents=(parse_intent_json(canonical_json(document)),))
    runtime = ExecutionStoreRuntime(
        ManualClock(world.inputs.now_utc_ns), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    )
    try:
        runtime.open_writer(
            core_database_settings(tmp_path, busy_timeout_ms=500), wait_for_dead_holder=True
        )
        durable = DurableRiskPublication(
            runtime.journal.owner,
            states=(world.state,),
            ledgers=(empty_ledger(RiskBook.LIVE),),
            clock_config=clock_config(world),
        )
        repository = durable.repository
        before = repository.read(RiskBook.LIVE)
        assert before is not None
        # A declared clean fixture baseline through the original native transition.
        transition = establish_restored(
            world.state,
            ledger=world.state.ledger,
            day=world.state.day,
            now_ns=world.inputs.now_utc_ns,
            reconciled=True,
        )
        unit = PreparedStateEvents(
            before.stamp,
            (transition.state,),
            transition_records(
                transition, at_utc_ns=world.inputs.now_utc_ns, prev_hash=before.stamp.audit_head
            ),
        )
        result = repository.commit_state_events(unit)
        assert isinstance(result, StateEventsCommitted)
        asyncio.run(repository.clock_source().probe_once())
        engine = RiskEngine(repository, HandoffSource(world, repository), release_sha256=RELEASE)
        yield HandoffRig(runtime, durable, engine, world)
    finally:
        runtime.close()


def approve(current: HandoffRig) -> bytes:
    answer = asyncio.run(current.engine.evaluate(current.world.intents[0]))
    assert answer.approval is not None
    answer.approval.verify()
    return current.durable.repository.financial_snapshot()


def test_real_engine_commits_full_native_receipt_ledger_cash_context_and_records(
    tmp_path: Path,
) -> None:
    with handoff_rig(tmp_path) as current:
        data = approve(current)
        snapshot = decode_state(data)
        assert snapshot.receipts
        receipt = current.durable.repository.lookup(EvaluationRequest(current.world.intents[0]))
        assert receipt is not None
        assert receipt.context is not None
        assert receipt.cash is not None
        assert snapshot.books[0].cash_holds
        assert snapshot.books[0].ledger == receipt.ledger_after
        stored = RiskPublicationRepository(current.runtime.journal.owner).load()
        assert stored is not None
        assert stored.snapshot == data
        assert current.durable.is_durable() is True
        assert type(current.durable.repository) is DurableRiskRepository
        assert current.durable.repository.is_durable() is True
        rows = current.runtime.journal.owner.call(
            lambda writer: writer.query("SELECT check_id FROM risk_check")
        )
        assert len(rows) == 1


def test_restart_restores_same_native_financial_graph_and_exact_original_answer(
    tmp_path: Path,
) -> None:
    with handoff_rig(tmp_path) as current:
        data = approve(current)
        before = current.durable.repository.lookup(EvaluationRequest(current.world.intents[0]))
        current.runtime.close()
        later = ExecutionStoreRuntime(
            ManualClock(current.world.inputs.now_utc_ns),
            journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        try:
            later.open_writer(
                core_database_settings(tmp_path, busy_timeout_ms=500), wait_for_dead_holder=True
            )
            restored = DurableRiskPublication(
                later.journal.owner,
                states=(current.world.state,),
                ledgers=(empty_ledger(RiskBook.LIVE),),
                clock_config=clock_config(current.world),
            )
            assert restored.repository.financial_snapshot() == data
            assert restored.repository.lookup(EvaluationRequest(current.world.intents[0])) == before
            assert RepositoryClock(restored.repository).now_utc_ns() is None
            source = HandoffSource(current.world, restored.repository)
            engine = RiskEngine(restored.repository, source, release_sha256=RELEASE)
            again = asyncio.run(engine.evaluate(current.world.intents[0]))
            assert before is not None
            assert again == before.answer
            assert not source.calls
            assert restored.repository.financial_snapshot() == data
            assert restored.is_durable() is True
        finally:
            later.close()


def test_dispatch_fill_terminal_and_exact_retry_publish_one_durable_lifecycle_each(
    tmp_path: Path,
) -> None:
    with handoff_rig(tmp_path) as current:
        approve(current)
        repository = current.durable.repository
        original = repository.read(RiskBook.LIVE)
        assert original is not None
        item = original.ledger.items[0].spec.original
        binding = OrderBinding(item.book, item.key, item.trade_ref, "synthetic-owned-cid")
        units = Fraction(item.quantity) / 4
        events = (
            Dispatch(
                item.reservation_id,
                ReservationEvent(
                    ReservationEventKind.DISPATCH, "fixture-dispatch", binding, None, "a" * 64
                ),
            ),
            Fill(
                item.reservation_id,
                ReservationEvent(
                    ReservationEventKind.FILL, "fixture-fill", binding, units, "b" * 64
                ),
            ),
            Terminal(
                item.reservation_id,
                ReservationEvent(
                    ReservationEventKind.TERMINAL, "fixture-terminal", binding, units, "c" * 64
                ),
            ),
        )
        for event in events:
            before = repository.read(RiskBook.LIVE)
            assert before is not None
            first = repository.apply_lifecycle(RiskBook.LIVE, before.stamp, event)
            assert isinstance(first, LifecycleApplied)
            assert not first.duplicate
            publication = RiskPublicationRepository(current.runtime.journal.owner).load()
            assert publication is not None
            again = repository.apply_lifecycle(RiskBook.LIVE, before.stamp, event)
            assert isinstance(again, LifecycleApplied)
            assert again.duplicate
            assert RiskPublicationRepository(current.runtime.journal.owner).load() == publication
            assert decode_state(publication.snapshot).books[0].ledger == first.ledger
        after = repository.read(RiskBook.LIVE)
        assert after is not None
        assert after.ledger.items[0].retained_units == units
        assert after.cash_holds == original.cash_holds
        assert current.durable.is_durable() is True


@pytest.mark.parametrize("operation", ["revoke", "expiry", "unknown"])
def test_native_release_expiry_and_unknown_keep_exact_durable_financial_state(
    tmp_path: Path, operation: str
) -> None:
    with handoff_rig(tmp_path) as current:
        approve(current)
        repository = current.durable.repository
        before = repository.read(RiskBook.LIVE)
        assert before is not None
        item = before.ledger.items[0].spec.original
        binding = OrderBinding(item.book, item.key, item.trade_ref, "synthetic-owned-cid")
        result: object
        if operation == "revoke":
            result = repository.apply_lifecycle(
                RiskBook.LIVE,
                before.stamp,
                Revoke(item.reservation_id, item.valid_until_utc_ns - 1),
            )
        elif operation == "expiry":
            result = repository.expire_due(RiskBook.LIVE, item.valid_until_utc_ns)
        else:
            dispatch = ReservationEvent(
                ReservationEventKind.DISPATCH, "fixture-before-unknown", binding, None, "e" * 64
            )
            repository.apply_lifecycle(
                RiskBook.LIVE, before.stamp, Dispatch(item.reservation_id, dispatch)
            )
            sent = repository.read(RiskBook.LIVE)
            assert sent is not None
            event = ReservationEvent(
                ReservationEventKind.UNKNOWN, "fixture-unknown", binding, None, "d" * 64
            )
            result = repository.apply_lifecycle(
                RiskBook.LIVE, sent.stamp, Unknown(item.reservation_id, event)
            )
        assert isinstance(result, LifecycleApplied)
        stored = RiskPublicationRepository(current.runtime.journal.owner).load()
        assert stored is not None
        assert decode_state(stored.snapshot).books[0].ledger == result.ledger
        assert current.durable.is_durable() is True


def test_failed_sql_publication_rolls_back_records_ledger_audit_and_memory_swap(
    tmp_path: Path,
) -> None:
    with handoff_rig(tmp_path) as current:
        repository = current.durable.repository
        before = repository.financial_snapshot()
        owner = current.runtime.journal.owner
        audit = owner.call(lambda writer: AuditLog(writer, owner.clock).verify())
        owner.call(
            lambda writer: writer.execute(
                "CREATE TRIGGER synthetic_fail_publication BEFORE INSERT ON risk_publication "
                "BEGIN SELECT RAISE(ABORT, 'synthetic publication failure'); END"
            )
        )
        try:
            result = asyncio.run(current.engine.evaluate(current.world.intents[0]))
            assert result.approval is None
            assert current.engine.audit_failures > 0
            assert repository.financial_snapshot() == before
            retained = RiskPublicationRepository(owner).load()
            assert retained is not None
            assert retained.snapshot == before
            assert owner.call(lambda writer: writer.query("SELECT check_id FROM risk_check")) == []
            assert owner.call(lambda writer: AuditLog(writer, owner.clock).verify()) == audit
        finally:
            owner.call(lambda writer: writer.execute("DROP TRIGGER synthetic_fail_publication"))
        assert approve(current) != before


def test_stale_financial_root_cannot_overwrite_a_committed_decision(tmp_path: Path) -> None:
    with handoff_rig(tmp_path) as current:
        old = current.durable.repository.financial_digest()
        data = approve(current)
        store = RiskPublicationRepository(current.runtime.journal.owner)
        # A well-formed step on the superseded head: refused by the CAS before any content.
        stale = canonical_bytes(
            {
                "head": "0" * 64,
                "ledger_items": [],
                "ledger_revision": 0,
                "parent": old,
                "receipts": [],
                "records": [],
                "revision": 1,
                "states": None,
                "step": 1,
            }
        )
        with pytest.raises(AuditWriteError, match="DB_FINANCIAL_CAS_LOST"):
            store.publish(old, stale)
        stored = store.load()
        assert stored is not None
        assert stored.snapshot == data


@pytest.mark.parametrize("fault", ["cash", "context", "request", "extra"])
def test_closed_financial_restore_refuses_dropped_or_changed_native_evidence(
    tmp_path: Path, fault: str
) -> None:
    with handoff_rig(tmp_path) as current:
        value = json.loads(approve(current))
        if fault == "cash":
            value["books"][0]["cash_holds"] = []
        elif fault == "context":
            value["contexts"] = []
        elif fault == "request":
            value["receipts"][0][1]["request_content"] += "changed"
        else:
            value["foreign"] = True
        if fault == "extra":
            with pytest.raises(ValidationError) as refused:
                decode_state(canonical_bytes(value))
            assert [(error["loc"], error["type"]) for error in refused.value.errors()] == [
                (("foreign",), "unexpected_keyword_argument")
            ]
        else:
            reason = {
                "cash": "financial cash hold index changed",
                "context": "financial context index changed",
                "request": "financial request identity changed",
            }[fault]
            with pytest.raises(InvalidCommit, match="^" + reason + "$"):
                decode_state(canonical_bytes(value))


def test_append_only_financial_rows_cannot_be_updated_or_deleted(tmp_path: Path) -> None:
    with handoff_rig(tmp_path) as current:
        approve(current)
        owner = current.runtime.journal.owner
        for statement in (
            "UPDATE risk_publication SET snapshot_json='changed'",
            "DELETE FROM risk_publication",
        ):

            def attempt(writer: WriterConnection, sql: str = statement) -> None:
                writer.execute(sql)

            with pytest.raises(sqlite3.Error, match="append-only"):
                owner.call(attempt)
        assert current.durable.is_durable() is True


def test_writer_hot_path_verifies_only_rows_after_its_verified_head(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Finding E4-3: a decision's publication work never re-hashes an older snapshot nor
    re-walks the audit chain from genesis; the history it skips was verified in full by
    this writer, and a changed verified head falls back to the full verification."""
    with handoff_rig(tmp_path) as current:
        owner = current.runtime.journal.owner
        store = RiskPublicationRepository(owner)
        first = store.load()
        assert first is not None
        assert first.sequence >= 2
        hashed: list[bytes] = []
        walked: list[int] = []
        native_digest = risk_publication._digest
        native_after = AuditLog._verify_after

        def digest(data: bytes) -> str:
            hashed.append(data)
            return native_digest(data)

        def after(self: AuditLog, expected: AuditHead) -> AuditHead:
            walked.append(expected.sequence)
            return native_after(self, expected)

        monkeypatch.setattr(risk_publication, "_digest", digest)
        monkeypatch.setattr(AuditLog, "_verify_after", after)
        head = owner.call(lambda writer: AuditLog(writer, owner.clock).head())
        assert store.load() == first
        assert hashed == []
        assert walked == [head.sequence]
        walked.clear()
        data = approve(current)
        stored = store.load()
        assert stored is not None
        assert stored.snapshot == data
        assert stored.sequence > first.sequence
        new = {
            str(row[0]).encode("ascii")
            for row in owner.call(
                lambda writer: writer.query(
                    "SELECT snapshot_json FROM risk_publication WHERE seq>?", (first.sequence,)
                )
            )
        }
        assert hashed
        assert set(hashed) <= new  # Only the rows this decision appended were hashed.
        assert walked
        assert min(walked) >= head.sequence  # The audit chain was never re-walked from 0.

        def rewrite(writer: WriterConnection) -> None:
            writer.execute("DROP TRIGGER risk_publication_no_update")
            writer.execute(
                "UPDATE risk_publication SET snapshot_json=? WHERE seq=?",
                (first.snapshot.decode("ascii"), stored.sequence),
            )

        owner.call(rewrite)
        walked.clear()
        with pytest.raises(AuditWriteError, match="DB_FINANCIAL_BYTES_CHANGED"):
            store.load()
        assert 0 in walked  # The changed head forced the full verification from genesis.


def test_memory_owner_still_refuses_restored_durable_state() -> None:
    world = live_world()
    memory = MemoryRiskRepository(
        states=(world.state,),
        ledgers=(empty_ledger(RiskBook.LIVE),),
        clock_config=clock_config(world),
    )
    assert memory.is_durable() is False
    restored = establish_restored(
        world.state,
        ledger=world.state.ledger,
        day=world.state.day,
        now_ns=world.inputs.now_utc_ns,
        reconciled=True,
    ).state
    with pytest.raises(InvalidCommit, match="memory cannot establish a restored durable baseline"):
        MemoryRiskRepository(
            states=(restored,),
            ledgers=(empty_ledger(RiskBook.LIVE),),
            clock_config=clock_config(world),
        )


class DuckFinancialStore:
    def load_snapshot(self) -> bytes | None:
        return None

    def publish(self, _before: bytes | None, _after: bytes) -> None:
        return None

    def is_durable(self) -> bool:
        return True


@pytest.mark.parametrize("fake", [True, False, object(), DuckFinancialStore()])
def test_durable_owner_refuses_non_native_store_binding(fake: object) -> None:
    world = live_world()
    with pytest.raises(InvalidCommit, match="actual native FULL financial Store binding required"):
        DurableRiskRepository(
            fake,
            states=(world.state,),
            ledgers=(empty_ledger(RiskBook.LIVE),),
            clock_config=clock_config(world),
        )


def test_native_store_binding_cannot_be_constructed_with_a_foreign_seal() -> None:
    with pytest.raises(InvalidCommit, match="native financial Store binding refused"):
        NativeFinancialStore(
            lambda: None, lambda _before, _after: None, lambda: None, seal=object()
        )


def test_native_store_binding_detects_reflectively_replaced_operations(tmp_path: Path) -> None:
    with handoff_rig(tmp_path) as current:
        binding = RiskPublicationRepository(current.runtime.journal.owner).native_binding()
        object.__setattr__(binding, "_load", lambda: b"foreign")
        with pytest.raises(InvalidCommit, match="original operations changed"):
            binding.load_snapshot()


def test_new_store_cannot_bootstrap_a_callers_ready_state(tmp_path: Path) -> None:
    world = live_world()
    ready = establish_restored(
        world.state,
        ledger=world.state.ledger,
        day=world.state.day,
        now_ns=world.inputs.now_utc_ns,
        reconciled=True,
    ).state
    runtime = ExecutionStoreRuntime(
        ManualClock(world.inputs.now_utc_ns), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    )
    try:
        runtime.open_writer(
            core_database_settings(tmp_path, busy_timeout_ms=500), wait_for_dead_holder=True
        )
        store = RiskPublicationRepository(runtime.journal.owner)
        with pytest.raises(InvalidCommit, match="requires an UNRESTORED native baseline"):
            DurableRiskRepository(
                store.native_binding(),
                states=(ready,),
                ledgers=(empty_ledger(RiskBook.LIVE),),
                clock_config=clock_config(world),
            )
        assert store.load() is None
    finally:
        runtime.close()


def test_durable_observation_is_coherent_with_a_real_concurrent_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with handoff_rig(tmp_path) as current:
        approve(current)
        repository = current.durable.repository
        before = repository.read(RiskBook.LIVE)
        assert before is not None
        item = before.ledger.items[0].spec.original
        binding = OrderBinding(item.book, item.key, item.trade_ref, "synthetic-concurrent-cid")
        dispatch = Dispatch(
            item.reservation_id,
            ReservationEvent(
                ReservationEventKind.DISPATCH, "concurrent-dispatch", binding, None, "f" * 64
            ),
        )
        loaded, release, publishing = Event(), Event(), Event()
        observer_threads: list[int] = []
        original_result = Future.result

        def scheduled_result[T](future: Future[T], timeout: float | None = None) -> T:
            result = original_result(future, timeout)
            if (
                observer_threads
                and get_ident() == observer_threads[0]
                and type(result) is PublicationRow  # the bounded head observation
            ):
                loaded.set()
                if not release.wait(30):
                    raise TimeoutError("real Store observation was not released")
            return result

        monkeypatch.setattr(Future, "result", scheduled_result)

        def observe() -> bool:
            observer_threads.append(get_ident())
            return repository.is_durable()

        def publish() -> LifecycleApplied | object:
            publishing.set()
            return repository.apply_lifecycle(RiskBook.LIVE, before.stamp, dispatch)

        with ThreadPoolExecutor(max_workers=2) as pool:
            observation = pool.submit(observe)
            try:
                assert loaded.wait(30), "observer must read the actual FULL Store"
                # Scheduling only: with the fence held, release the observer first;
                # without it, finish the real commit inside the vulnerable gap.
                fenced = repository._publication.locked()
                publication = pool.submit(publish)
                assert publishing.wait(30)
                if not fenced:
                    assert isinstance(publication.result(timeout=30), LifecycleApplied)
                release.set()
                assert observation.result(timeout=30) is True
                applied = publication.result(timeout=30)
                assert isinstance(applied, LifecycleApplied)
                assert not applied.duplicate
            finally:
                release.set()
        stored = RiskPublicationRepository(current.runtime.journal.owner).load()
        assert stored is not None
        assert stored.snapshot == repository.financial_snapshot()
        assert decode_state(stored.snapshot).books[0].ledger == applied.ledger
        assert repository.is_durable() is True
