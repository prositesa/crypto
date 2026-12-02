"""Plan lifecycle tests use labelled test ports, never native financial evidence."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.plans.test_plan_intent import NOW_NS, execution_request, intent_case
from tests.unit.risk.support import make_verdict
from trader.plans.book import PlanBook, PlanBookLimits
from trader.store import core_database_settings
from trader.store.repos.plans import PlanConflictError, PlanRepository
from trader.store.runtime import ExecutionStoreRuntime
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


def test_fire_is_journaled_once_and_expiry_never_revives() -> None:
    async def scenario() -> None:
        book, journal, _authority, _resources, _risk, inputs = book_case()
        record = await book.admit(execution_request(), inputs=inputs)
        await book.arm(record.plan_id, now_utc_ns=NOW_NS)
        decision = Decision(
            7,
            record.plan_id,
            DecisionKind.FIRE,
            rv=record.request.plan.rv,
            adapt_set_id="ads_01JC0000000000000000000000",
        )
        evaluation = Evaluation(PlanState(status=PlanStatus.FIRED, entries=1), (decision,))
        fired = await book.evaluated(record.plan_id, evaluation, inputs=inputs)
        assert fired.status is ExecutionPlanStatus.TRIGGERED
        assert fired.intent is not None
        assert fired.intent.trigger_ref == record.plan_id + "#7"
        assert await book.evaluated(record.plan_id, evaluation, inputs=inputs) == fired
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
            repo = first.plans
            assert repo.owner is first.core_writer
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
            runtime.open_writer(core_database_settings(tmp_path), wait_for_dead_holder=True)

            def aborted(writer: WriterConnection) -> None:
                with writer.transaction():
                    PlanRepository.append_pending(writer, None, created)
                    raise RuntimeError("abort actual transaction")

            with pytest.raises(RuntimeError, match="abort actual"):
                await runtime.core_writer.run(aborted)
            assert await runtime.plans.load(max_records=1) == ()
            assert (
                runtime.core_writer.call(lambda w: w.query('SELECT revision FROM "plan_event"'))
                == []
            )
        finally:
            runtime.close()

    asyncio.run(scenario())
