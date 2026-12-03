"""Plan lifecycle tests use labelled test ports, never native financial evidence."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.plans.test_plan_intent import NOW_NS, execution_request, intent_case
from tests.unit.risk.support import make_verdict
from trader.plans.book import PlanBook, PlanBookLimits, PlanBusyError
from trader.store import core_database_settings
from trader.store.migrate import paper_database_settings
from trader.store.repos.plans import PlanConflictError, PlanRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterClosedError
from trader_domain.clock import ManualClock
from trader_domain.plan_eval import (
    INITIAL_STATE,
    Decision,
    DecisionKind,
    Evaluation,
    PlanState,
    PlanStatus,
)
from trader_domain.plan_records import (
    ExecutionPlanRecord,
    ExecutionPlanRequest,
    ExecutionPlanStatus,
    PendingPlanFire,
)
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.risk_ports import GateAnswer, RiskGate

if TYPE_CHECKING:
    from pathlib import Path

    from trader.store.connection import WriterConnection
    from trader_domain.plan_intent import PlanAuthority, PlanIntentInputs


class RecordingJournal:
    """Explicit test double for CAS order/failure; not a durable Store."""

    def __init__(self) -> None:
        self.rows: list[ExecutionPlanRecord] = []
        self.fail = False

    async def compare_and_append(
        self, previous_revision: int | None, record: ExecutionPlanRecord
    ) -> None:
        if self.fail:
            raise OSError("test publication failure")
        old = next((r for r in reversed(self.rows) if r.plan_id == record.plan_id), None)
        assert previous_revision == (None if old is None else old.revision)
        self.rows.append(record)

    def commit_batch(self, pending: PendingPlanFire) -> None:
        """Unit simulation only; the actual SQLite test proves transaction rollback."""
        latest = {r.plan_id: r for r in self.rows}
        for transition in pending.transitions:
            assert latest[transition.record.plan_id].revision == transition.previous_revision
        self.rows.extend(t.record for t in pending.transitions)

    async def load(self, *, max_records: int) -> tuple[ExecutionPlanRecord, ...]:
        latest = {r.plan_id: r for r in self.rows}
        assert len(latest) <= max_records
        return tuple(latest.values())


class AuthorityReader:
    def __init__(self, authority: PlanAuthority) -> None:
        self.value: PlanAuthority | None = authority

    def current(self, request: ExecutionPlanRequest, *, now_utc_ns: int) -> PlanAuthority | None:
        assert request.plan.activated_at_ms * 1_000_000 <= now_utc_ns
        return self.value


class ResourceReader:
    def __init__(self) -> None:
        self.available = True
        self.problem: str | None = None
        self.flat = False
        self.pins: set[str] = set()

    async def capacity(self, request: ExecutionPlanRequest, *, now_utc_ns: int) -> bool:
        assert request.template.book is RiskBook.PAPER
        assert now_utc_ns >= 0
        return self.available

    async def pin(self, request: ExecutionPlanRequest) -> None:
        self.pins.add(request.admitted.plan_id)

    async def unpin(self, request: ExecutionPlanRequest) -> None:
        self.pins.discard(request.admitted.plan_id)

    async def readiness(self, request: ExecutionPlanRequest, *, now_utc_ns: int) -> str | None:
        assert request.template.book is RiskBook.PAPER
        assert now_utc_ns >= 0
        return self.problem

    async def is_flat(self, request: ExecutionPlanRequest, *, now_utc_ns: int) -> bool:
        assert request.template.book is RiskBook.PAPER
        assert now_utc_ns >= 0
        return self.flat


class PreviewRisk:
    """Only dry-run fixture answers; no evaluate/reservation capability exists."""

    def __init__(self) -> None:
        self.calls: list[TradeIntent] = []

    async def dry_run(self, intent: TradeIntent) -> GateAnswer:
        self.calls.append(intent)
        verdict = make_verdict(
            intent_id=intent.intent_id,
            book=RiskBook.PAPER,
            venue=intent.venue,
            dry_run=True,
            reservation_id=None,
        )
        return GateAnswer(verdict=verdict, approval=None)


def book_case() -> tuple[
    PlanBook, RecordingJournal, AuthorityReader, ResourceReader, PreviewRisk, PlanIntentInputs
]:
    _plan, authority, inputs, _ids = intent_case()
    journal, authorities, resources, risk = (
        RecordingJournal(),
        AuthorityReader(authority),
        ResourceReader(),
        PreviewRisk(),
    )
    book = PlanBook(
        journal=journal,
        authorities=authorities,
        risk=cast("RiskGate", risk),
        resources=resources,
        limits=PlanBookLimits(max_records=20, max_live=5, max_per_symbol=2, max_per_lineage=5),
        current_utc_ns=lambda: inputs.now_utc_ns,
    )
    return book, journal, authorities, resources, risk, inputs


def test_admission_publishes_before_exposure_and_never_reserves() -> None:
    async def scenario() -> None:
        book, journal, _authority, resources, risk, inputs = book_case()
        record = await book.admit(execution_request(), inputs=inputs)
        assert [r.status.value for r in journal.rows] == ["CREATED", "ADMITTED"]
        assert [r.revision for r in journal.rows] == [0, 1]
        assert record.status is ExecutionPlanStatus.ADMITTED
        assert len(risk.calls) == 1
        assert resources.pins == {record.plan_id}
        assert record.not_after_utc_ns < record.request.plan.valid_until_ms * 1_000_000
        await book.close()
        assert resources.pins == set()

    asyncio.run(scenario())


def test_refused_capacity_and_unknown_authority_do_not_reach_risk() -> None:
    async def scenario() -> None:
        for absent in (False, True):
            book, _journal, authority, resources, risk, inputs = book_case()
            if absent:
                authority.value = None
            else:
                resources.available = False
            result = await book.admit(execution_request(), inputs=inputs)
            assert result.status is ExecutionPlanStatus.REFUSED
            assert risk.calls == []
            assert resources.pins == set()
            await book.close()

    asyncio.run(scenario())


def test_failed_created_publication_exposes_nothing() -> None:
    async def scenario() -> None:
        book, journal, _authority, resources, risk, inputs = book_case()
        journal.fail = True
        with pytest.raises(OSError, match="publication"):
            await book.admit(execution_request(), inputs=inputs)
        assert book.records() == ()
        assert resources.pins == set()
        assert risk.calls == []
        with pytest.raises(BaseExceptionGroup, match="publication"):
            await book.close()

    asyncio.run(scenario())


def test_retry_rechecks_disarm_without_renewing_original_deadline() -> None:
    async def scenario() -> None:
        book, _journal, authority, _resources, risk, inputs = book_case()
        request = execution_request()
        first = await book.admit(request, inputs=inputs)
        replay = await book.admit(
            request, inputs=inputs.model_copy(update={"now_utc_ns": NOW_NS + 1})
        )
        assert replay == first
        authority.value = None
        refused = await book.admit(request, inputs=inputs)
        assert refused.status is ExecutionPlanStatus.INVALIDATED
        assert refused.not_after_utc_ns == first.not_after_utc_ns
        assert len(risk.calls) == 1
        await book.close()

    asyncio.run(scenario())


def test_same_plan_changed_financial_template_is_conflict() -> None:
    async def scenario() -> None:
        book, _journal, _authority, _resources, _risk, inputs = book_case()
        request = execution_request()
        await book.admit(request, inputs=inputs)
        fields = request.template.model_dump(mode="json")
        fields["entry_price"] = "2001"
        template = TradeIntent(**fields)
        changed = ExecutionPlanRequest(
            plan=request.plan,
            template=template,
            ids=request.ids,
            family=request.family,
            cluster=request.cluster,
            adapt_set_id=request.adapt_set_id,
        )
        with pytest.raises(ValueError, match="conflicting"):
            await book.admit(changed, inputs=inputs.model_copy(update={"template": template}))
        with pytest.raises(BaseExceptionGroup):
            await book.close()

    asyncio.run(scenario())


def test_arm_requires_real_readiness_and_current_registered_authority() -> None:
    async def scenario() -> None:
        book, _journal, authority, resources, _risk, inputs = book_case()
        record = await book.admit(execution_request(), inputs=inputs)
        resources.problem = "STRICT_TOP_UNAVAILABLE"
        held = await book.arm(record.plan_id, now_utc_ns=NOW_NS)
        assert held.status is ExecutionPlanStatus.SUSPENDED
        resources.problem = None
        armed = await book.arm(record.plan_id, now_utc_ns=NOW_NS)
        assert armed.status is ExecutionPlanStatus.ARMED
        authority.value = None
        refused = await book.refresh(record.plan_id, now_utc_ns=NOW_NS)
        assert refused.status is ExecutionPlanStatus.INVALIDATED
        await book.close()

    asyncio.run(scenario())


@pytest.mark.parametrize(
    ("gap", "now_delta", "status"),
    [(120_000, 0, "SUSPENDED"), (120_001, 0, "INVALIDATED"), (0, 240_000_000_000, "EXPIRED")],
)
def test_restore_is_held_or_terminal_and_never_admits(
    gap: int, now_delta: int, status: str
) -> None:
    async def scenario() -> None:
        book, journal, authority, resources, risk, inputs = book_case()
        await book.admit(execution_request(), inputs=inputs)
        await book.close()
        restored = PlanBook(
            journal=journal,
            authorities=authority,
            risk=cast("RiskGate", risk),
            resources=resources,
            limits=PlanBookLimits(max_records=20, max_live=5, max_per_symbol=2, max_per_lineage=5),
            current_utc_ns=lambda: NOW_NS + now_delta,
        )
        before = len(risk.calls)
        await restored.restore(now_utc_ns=NOW_NS + now_delta, restart_gap_ms=gap)
        assert restored.records()[0].status.value == status
        assert len(risk.calls) == before
        assert resources.pins == set()
        await restored.close()

    asyncio.run(scenario())


def test_fire_is_prepared_without_append_and_confirmed_only_by_actual_readback() -> None:
    async def scenario() -> None:
        book, journal, _authority, _resources, _risk, inputs = book_case()
        record = await book.admit(execution_request(), inputs=inputs)
        await book.arm(record.plan_id, now_utc_ns=NOW_NS)
        decision = Decision(
            7,
            record.plan_id,
            DecisionKind.FIRE,
            rv=record.request.plan.rv,
            adapt_set_id=inputs.adapt_set_id,
        )
        evaluation = Evaluation(PlanState(status=PlanStatus.FIRED, entries=1), (decision,))
        before = tuple(journal.rows)
        pending = await book.evaluated(record.plan_id, evaluation, inputs=inputs)
        assert isinstance(pending, PendingPlanFire)
        assert pending.intent.trigger_ref == record.plan_id + "#7"
        assert tuple(journal.rows) == before
        assert book.get(record.plan_id).status is ExecutionPlanStatus.ARMED
        assert await book.reconcile_fire(pending) is None
        assert book.pending_fires() == (pending,)
        with pytest.raises(PlanBusyError, match="pending TX1"):
            await book.refresh(record.plan_id, now_utc_ns=NOW_NS)
        journal.commit_batch(pending)
        actual = await book.reconcile_fire(pending)
        assert actual == tuple(t.record for t in pending.transitions)
        assert book.get(record.plan_id).status is ExecutionPlanStatus.TRIGGERED
        assert book.pending_fires() == ()
        assert sum(r.status is ExecutionPlanStatus.TRIGGERED for r in journal.rows) == 1
        await book.close()

    asyncio.run(scenario())


def test_original_full_store_cas_and_plan_history_survive_close_and_reopen(tmp_path: Path) -> None:
    async def scenario() -> None:
        clock = ManualClock(NOW_NS)
        settings = core_database_settings(tmp_path)
        first = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        second = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        request = execution_request()

        created = ExecutionPlanRecord(
            request=request,
            revision=0,
            status=ExecutionPlanStatus.CREATED,
            observed_utc_ns=NOW_NS,
            authority=None,
            not_after_utc_ns=request.plan.valid_until_ms * 1_000_000,
            evaluator_state=INITIAL_STATE,
            fire_seq=None,
            intent=None,
            reason=None,
        )
        fields = {name: getattr(created, name) for name in type(created).model_fields}
        fields.update(
            revision=1, status=ExecutionPlanStatus.REFUSED, reason="NO_REGISTERED_AUTHORITY"
        )
        refused = ExecutionPlanRecord(**fields)
        try:
            first.open_writer(settings, wait_for_dead_holder=True)
            with pytest.raises(WriterClosedError, match="PAPER_STORE_NOT_OPEN"):
                _ = first.plans
            first.open_paper(
                paper_database_settings(tmp_path, busy_timeout_ms=settings.busy_timeout_ms)
            )
            original_paper = first.open_paper_repository()
            repo = first.plans
            assert repo.owner is original_paper.owner
            assert repo.owner is not first.core_writer
            assert repo.owner.call(lambda w: w.query("PRAGMA synchronous")) == [(2,)]
            await repo.compare_and_append(None, created)
            await repo.compare_and_append(0, refused)
            await repo.compare_and_append(0, refused)
            rows = repo.owner.call(
                lambda w: w.query('SELECT revision,status FROM "plan_event" ORDER BY revision')
            )
            assert rows == [(0, "CREATED"), (1, "REFUSED")]
            fields.update(revision=2)
            with pytest.raises(PlanConflictError, match="CAS"):
                await repo.compare_and_append(0, ExecutionPlanRecord(**fields))
            first.close()
            second.open_writer(settings, wait_for_dead_holder=True)
            second.open_paper(
                paper_database_settings(tmp_path, busy_timeout_ms=settings.busy_timeout_ms)
            )
            restored = await second.plans.load(max_records=1)
            assert restored == (refused,)
        finally:
            first.close()
            second.close()

    asyncio.run(scenario())


def test_original_store_pending_fire_write_rolls_back_with_its_transaction(tmp_path: Path) -> None:
    async def scenario() -> None:

        clock = ManualClock(NOW_NS)
        runtime = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        request = execution_request()
        created = ExecutionPlanRecord(
            request=request,
            revision=0,
            status=ExecutionPlanStatus.CREATED,
            observed_utc_ns=NOW_NS,
            authority=None,
            not_after_utc_ns=request.plan.valid_until_ms * 1_000_000,
            evaluator_state=INITIAL_STATE,
            fire_seq=None,
            intent=None,
            reason=None,
        )
        try:
            settings = core_database_settings(tmp_path)
            runtime.open_writer(settings, wait_for_dead_holder=True)
            runtime.open_paper(
                paper_database_settings(tmp_path, busy_timeout_ms=settings.busy_timeout_ms)
            )

            def aborted(writer: WriterConnection) -> None:
                with writer.transaction():
                    PlanRepository.append_pending(writer, None, created)
                    raise RuntimeError("abort actual transaction")

            with pytest.raises(RuntimeError, match="abort actual"):
                await runtime.plans.owner.run(aborted)
            assert await runtime.plans.load(max_records=1) == ()
            assert (
                runtime.core_writer.call(lambda w: w.query('SELECT revision FROM "plan_event"'))
                == []
            )
        finally:
            runtime.close()

    asyncio.run(scenario())


async def prepare_two_plan_fire(book: PlanBook, inputs: PlanIntentInputs) -> PendingPlanFire:
    primary = execution_request()
    peer = ExecutionPlanRequest(
        plan=replace(primary.plan, lineage_id="lin_peer"),
        template=primary.template,
        ids=primary.ids,
        family=primary.family,
        cluster=primary.cluster,
        adapt_set_id=primary.adapt_set_id,
    )
    for request in (primary, peer):
        record = await book.admit(request, inputs=inputs)
        await book.arm(record.plan_id, now_utc_ns=NOW_NS)
    fire = Decision(
        7,
        primary.admitted.plan_id,
        DecisionKind.FIRE,
        rv=primary.plan.rv,
        adapt_set_id=inputs.adapt_set_id,
    )
    result = Evaluation(PlanState(status=PlanStatus.FIRED, entries=1), (fire,))
    pending = await book.evaluated(primary.admitted.plan_id, result, inputs=inputs)
    assert isinstance(pending, PendingPlanFire)
    return pending


def test_oco_batch_is_prepared_without_a_peer_or_fire_append() -> None:
    async def scenario() -> None:
        book, journal, _authority, _resources, _risk, inputs = book_case()
        pending = await prepare_two_plan_fire(book, inputs)
        assert [t.record.status.value for t in pending.transitions] == ["TRIGGERED", "SUSPENDED"]
        assert pending.transitions[1].record.reason == "OCO_UNTIL_FLAT"
        assert all(
            r.status is ExecutionPlanStatus.ARMED for r in await journal.load(max_records=20)
        )
        assert all(r.status is ExecutionPlanStatus.ARMED for r in book.records())
        assert await book.reconcile_fire(pending) is None
        assert len(book.pending_member_ids()) == len(pending.transitions)
        journal.commit_batch(pending)
        assert await book.reconcile_fire(pending) == tuple(t.record for t in pending.transitions)
        assert (
            book.get(pending.transitions[1].record.plan_id).status is ExecutionPlanStatus.SUSPENDED
        )
        await book.close()

    asyncio.run(scenario())


def test_conflicting_actual_readback_never_confirms_or_releases_a_pending_batch() -> None:
    async def scenario() -> None:
        book, journal, _authority, resources, _risk, inputs = book_case()
        pending = await prepare_two_plan_fire(book, inputs)
        peer = pending.transitions[1]
        old = book.get(peer.record.plan_id)
        fields = {name: getattr(old, name) for name in type(old).model_fields}
        fields.update(
            revision=old.revision + 1,
            status=ExecutionPlanStatus.INVALIDATED,
            reason="CONCURRENT_CHANGE",
        )
        await journal.compare_and_append(old.revision, ExecutionPlanRecord(**fields))
        with pytest.raises(ValueError, match="conflicting or incomplete"):
            await book.reconcile_fire(pending)
        assert book.pending_fires() == (pending,)
        assert book.get(pending.plan_id).status is ExecutionPlanStatus.ARMED
        with pytest.raises(PlanBusyError, match="retain"):
            await book.close()
        assert resources.pins == book.pending_member_ids()

    asyncio.run(scenario())


def test_real_paper_full_transaction_commits_or_rolls_back_the_entire_fire_and_oco_batch(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        _plan, authority, inputs, _ids = intent_case()
        clock = ManualClock(NOW_NS)
        settings = core_database_settings(tmp_path)
        runtime = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        book: PlanBook | None = None
        try:
            runtime.open_writer(settings, wait_for_dead_holder=True)
            runtime.open_paper(
                paper_database_settings(tmp_path, busy_timeout_ms=settings.busy_timeout_ms)
            )
            original = runtime.open_paper_repository()
            repo = runtime.plans
            assert repo.owner is original.owner
            risk = PreviewRisk()
            book = PlanBook(
                journal=repo,
                authorities=AuthorityReader(authority),
                risk=cast("RiskGate", risk),
                resources=ResourceReader(),
                limits=PlanBookLimits(
                    max_records=20, max_live=5, max_per_symbol=2, max_per_lineage=5
                ),
                current_utc_ns=lambda: NOW_NS,
            )
            pending = await prepare_two_plan_fire(book, inputs)
            before = await repo.load(max_records=20)
            assert all(row.status is ExecutionPlanStatus.ARMED for row in before)

            def tx(writer: WriterConnection, *, abort: bool) -> None:
                with writer.transaction():
                    for transition in pending.transitions:
                        PlanRepository.append_pending(
                            writer, transition.previous_revision, transition.record
                        )
                    if abort:
                        raise RuntimeError("abort whole original PAPER TX1")

            with pytest.raises(RuntimeError, match="abort whole"):
                await repo.owner.run(lambda w: tx(w, abort=True))
            assert await repo.load(max_records=20) == before
            assert await book.reconcile_fire(pending) is None
            await repo.owner.run(lambda w: tx(w, abort=False))
            actual = await book.reconcile_fire(pending)
            assert actual == tuple(t.record for t in pending.transitions)
            assert await repo.load(max_records=20) == tuple(
                sorted(actual, key=lambda row: row.plan_id)
            )
        finally:
            try:
                if book is not None:
                    for pending in book.pending_fires():
                        await book.cancel_pending_fire(
                            pending, reason="TEST_CLEANUP", now_utc_ns=NOW_NS
                        )
                    await book.close()
            finally:
                runtime.close()

    asyncio.run(scenario())
