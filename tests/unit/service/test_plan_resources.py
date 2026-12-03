"""Real Hub leases and original PAPER read DATA at the PlanResources boundary.

Model fixtures test the resource adapter, not native issuance. The factory control
uses the actual service/native READ path; no Windows or runtime pass is claimed.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, replace
from hashlib import sha256
from threading import Lock
from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

import pytest
from pydantic import TypeAdapter

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.marketdata.hubrig import make_hub, run_hub
from tests.unit.marketdata.test_tier_attachment import tier_rig
from tests.unit.paper.test_financial_root import financial_rig, open_position
from tests.unit.plans.test_plan_intent import execution_request
from tests.unit.risk.engine_support import entry_case
from tests.unit.risk.test_native_paper_journal_kernel import _journal_data
from tests.unit.risk.test_paper_native_inputs import native_source
from tests.unit.service.test_native_paper_inputs import _count_original_reads, _factory_case
from trader.marketdata.session import HubWatchLease
from trader.marketdata.watch import WatchPriority
from trader.risk.memory_store import AdmissionStamp, MemoryRiskRepository
from trader.risk.native_paper import (
    NativePaperMachineSnapshot,
    NativePaperRiskRepository,
    NativePaperSourceRead,
    encode_paper_root,
    prepare_native_paper_journal,
)
from trader.sys.service import paper_inputs
from trader.sys.service.plan_resources import (
    NativePlanResources,
    PlanResourceBudget,
    PlanResourceRead,
    PlanResourceReadCell,
    PlanResourceReadError,
    PlanResourceUnavailableError,
)
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_MS, NS_PER_S, ManualClock, SystemClock
from trader_domain.exec_machine import LocalAction, LocalEvidence, OrderRecord
from trader_domain.paper_financial import encode_financial, native_paper_projection
from trader_domain.plan_records import ExecutionPlanRequest
from trader_domain.risk_evaluate import evaluate_minimum
from trader_domain.risk_inputs import NativePaperSource, NativePaperSourceV2
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.risk_reservations import ReservationLedger, empty_ledger
from trader_domain.risk_verdict import FeasibilityAnswer

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from trader.plans.book import PlanResources
    from trader.risk.memory_store import _Root
    from trader.sys.service.paper_service import NativePaperService

    def _protocol_contract(value: NativePlanResources) -> PlanResources:
        return value


_FUNCTIONAL_NS = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
_BUDGET = PlanResourceBudget(
    max_pins=2,
    max_reads=4,
    max_receipts=100,
    max_accounts=2,
    max_positions=10,
    max_machine_rows=100,
    processing_ns=_FUNCTIONAL_NS,
    max_source_age_ns=10 * NS_PER_S,
)


def _request(symbol: str = "BTCUSDT") -> ExecutionPlanRequest:
    original = execution_request()
    fields = original.template.model_dump(mode="json")
    fields["symbol"] = fields["reference_symbol"] = symbol
    scope = fields["authority_scope"]
    assert isinstance(scope, dict)
    scope["symbols"] = [symbol]
    return ExecutionPlanRequest(
        plan=replace(original.plan, symbol=symbol),
        template=TradeIntent.model_validate(fields),
        ids=original.ids,
        family=original.family,
        cluster=original.cluster,
        adapt_set_id=original.adapt_set_id,
    )


def _source(
    economic: NativePaperSource,
    ledger: ReservationLedger,
    stamp: AdmissionStamp,
    publication: str,
) -> NativePaperSourceV2:
    return NativePaperSourceV2(
        version=2,
        economic_source=economic,
        economic_event_id="a" * 64,
        economic_audit_sequence=1,
        risk_publication_id=publication,
        risk_revision=stamp.revision,
        risk_audit_head=stamp.audit_head,
        risk_ledger_json=canonical_bytes(
            loads_strict(TypeAdapter(ReservationLedger).dump_json(ledger))
        ).decode("ascii"),
    )


def _flat_data(economic: NativePaperSource | None = None) -> NativePaperSourceRead:
    stamp = AdmissionStamp(RiskBook.PAPER, 0, "0" * 64)
    machine = NativePaperMachineSnapshot("b" * 64, "c" * 64, (), (), ())
    source = _source(
        native_source() if economic is None else economic,
        empty_ledger(RiskBook.PAPER),
        stamp,
        machine.publication_id,
    )
    return NativePaperSourceRead(source, stamp, machine.risk_digest, machine, None)


def _machine_data(*, terminal: bool) -> tuple[_Root, NativePaperSourceRead]:
    root, machine, record, _order = _journal_data()
    if terminal:
        calculated = prepare_native_paper_journal(
            root,
            machine,
            record,
            LocalEvidence(LocalAction.NOT_SENT, 1),
            parent=machine.risk_digest,
        )
        assert calculated.after is not None
        root = calculated.after
        digest = sha256(encode_paper_root(root)).hexdigest()
        raw = canonical_bytes(
            loads_strict(TypeAdapter(OrderRecord).dump_json(calculated.order))
        ).decode("ascii")
        machine = replace(
            machine,
            risk_digest=digest,
            orders=((record.key, raw),),
            dispatch_states=((record.key, "NOT_SENT"),),
        )
    stamp = MemoryRiskRepository._current(root, RiskBook.PAPER)
    source = _source(
        native_source(), root.books[RiskBook.PAPER].ledger, stamp, machine.publication_id
    )
    return root, NativePaperSourceRead(source, stamp, machine.risk_digest, machine, ())


@dataclass
class _PreviewBoundary:
    """Declared port DATA, not an implementation of native/P4 authentication."""

    captured: NativePaperSourceRead
    answer: FeasibilityAnswer
    current: bool = True
    calls: int = 0
    state_calls: int = 0
    observed_deadline: int | None = None
    observed_intent: TradeIntent | None = None
    entered: asyncio.Event | None = None
    release: asyncio.Event | None = None
    fail: BaseException | None = None
    now: int | None = None

    def __post_init__(self) -> None:
        self.now = native_paper_projection(self.captured.source).accounts[0].as_of_utc_ns

    async def _result(
        self, deadline_ns: int, retain: Callable[[PlanResourceRead], None]
    ) -> PlanResourceRead:
        self.observed_deadline = deadline_ns
        completed = PlanResourceRead(self.captured, None, None, None, deadline_ns)
        retain(completed)
        if self.entered is not None:
            self.entered.set()
        if self.release is not None:
            await self.release.wait()
        if self.fail is not None:
            raise self.fail
        result = replace(completed, answer=self.answer)
        retain(result)
        return result

    async def plan_feasibility_read(
        self,
        intent: TradeIntent,
        *,
        max_receipts: int,
        deadline_ns: int,
        retain: Callable[[PlanResourceRead], None],
    ) -> PlanResourceRead:
        assert max_receipts == _BUDGET.max_receipts
        self.calls += 1
        self.observed_intent = intent
        return await self._result(deadline_ns, retain)

    async def plan_state_read(
        self,
        *,
        max_receipts: int,
        deadline_ns: int,
        retain: Callable[[PlanResourceRead], None],
    ) -> PlanResourceRead:
        assert max_receipts == _BUDGET.max_receipts
        self.state_calls += 1
        return await self._result(deadline_ns, retain)

    def plan_read_current(self, _captured: NativePaperSourceRead) -> bool:
        return self.current

    def plan_now_utc_ns(self) -> int | None:
        return self.now


def _preview(captured: NativePaperSourceRead | None = None) -> _PreviewBoundary:
    # Use the original numerical kernel, not a fabricated feasibility flag.
    answer = FeasibilityAnswer.of(evaluate_minimum(*entry_case()).verdict)
    return _PreviewBoundary(_flat_data() if captured is None else captured, answer)


def _adapter(
    preview: _PreviewBoundary, hub: object, *, budget: PlanResourceBudget = _BUDGET
) -> NativePlanResources:
    service = SimpleNamespace(preview_inputs=preview, market_runtime=SimpleNamespace(hub=hub))
    return NativePlanResources(
        cast("NativePaperService", service),
        clock=ManualClock(0, 1),
        budget=budget,
        owner="P10 plan resource unit",
    )


def test_owned_plan_pin_uses_real_hub_lease_and_preserves_held_owner() -> None:
    rig, _additions = tier_rig()
    resources = _adapter(_preview(), rig.hub)
    request = _request("ETHUSDT")

    async def scenario() -> None:
        await rig.hold(12)
        control = rig.hub.watch_control
        assert control is not None
        held = control.watch("ETHUSDT", WatchPriority.PIN_HELD, "position", owner="PAPER")
        assert isinstance(held, HubWatchLease)
        await resources.pin(request)
        await resources.pin(request)
        acquired = resources.pinned
        assert acquired == (request.admitted.plan_id,)
        await resources.unpin(request)
        released = resources.pinned
        assert released == ()
        assert held.active
        assert held.priority is WatchPriority.PIN_HELD
        held.unpin()
        await resources.close()

    run_hub(rig, scenario)


def test_capacity_reuses_one_original_minimum_result_and_original_task_deadline() -> None:
    rig, _additions = tier_rig()
    preview = _preview()
    resources = _adapter(preview, rig.hub)
    request = _request()

    async def scenario() -> None:
        assert await resources.capacity(request, now_utc_ns=0) is preview.answer.feasible
        assert preview.calls == 1
        assert preview.state_calls == 0
        assert preview.observed_intent == request.template
        assert preview.observed_deadline == 1 + _BUDGET.processing_ns
        retained = resources.retained(request.admitted.plan_id)
        assert retained is not None
        assert retained.captured == preview.captured
        assert retained.answer == preview.answer
        await resources.close()

    asyncio.run(scenario())


@pytest.mark.parametrize("unknown", ["changed", "stale", "future", "no-clock"])
def test_flat_never_uses_stale_changed_or_unavailable_current_source(unknown: str) -> None:
    preview = _preview()
    assert preview.now is not None
    if unknown == "changed":
        preview.current = False
    elif unknown == "stale":
        preview.now += _BUDGET.max_source_age_ns + 1
    elif unknown == "future":
        preview.now -= 1
    else:
        preview.now = None
    resources = _adapter(preview, None)

    async def scenario() -> None:
        assert not await resources.is_flat(_request(), now_utc_ns=0)
        assert preview.state_calls == 1
        assert preview.calls == 0

    asyncio.run(scenario())


@pytest.mark.parametrize("terminal", [False, True])
def test_flat_uses_actual_machine_terminal_transition_not_receipt_count(terminal: bool) -> None:
    _root, captured = _machine_data(terminal=terminal)
    preview = _preview(captured)
    resources = _adapter(preview, None)

    async def scenario() -> None:
        assert await resources.is_flat(_request(), now_utc_ns=0) is terminal
        assert captured.receipts == ()
        assert preview.state_calls == 1
        assert preview.calls == 0

    asyncio.run(scenario())


def test_current_position_remains_nonflat_with_no_journal_receipts(tmp_path: Path) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "actual-open-position") as rig:
            await open_position(rig)
            cut = rig.account().capture()
            economic = NativePaperSource(
                version=1,
                cut_json=encode_financial(cut).decode("utf-8"),
                policy_json=encode_financial(rig.policy).decode("utf-8"),
            )
            captured = _flat_data(economic)
            accounts = native_paper_projection(captured.source).accounts
            assert accounts[0].positions
            assert captured.receipts is None
            resources = _adapter(_preview(captured), None)
            assert not await resources.is_flat(_request(), now_utc_ns=0)

    asyncio.run(scenario())


def test_cancellation_retains_actual_completed_capture_and_same_deadline() -> None:
    async def scenario() -> None:
        preview = _preview()
        preview.entered, preview.release = asyncio.Event(), asyncio.Event()
        resources = _adapter(preview, None)
        request = _request()
        subject = asyncio.create_task(resources.is_flat(request, now_utc_ns=0))
        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            await preview.entered.wait()
        subject.cancel()
        with pytest.raises(asyncio.CancelledError):
            await subject
        retained = resources.retained(request.admitted.plan_id)
        assert retained is not None
        assert retained.captured == preview.captured
        assert isinstance(retained.error, asyncio.CancelledError)
        assert retained.deadline_ns == preview.observed_deadline == 1 + _BUDGET.processing_ns
        assert preview.state_calls == 1
        await resources.close()

    asyncio.run(scenario())


def test_retention_failure_keeps_completed_read_on_original_visible_error() -> None:
    captured = _flat_data()
    failure = RuntimeError("actual in-memory retention failure")

    def retain(_read: PlanResourceRead) -> None:
        raise failure

    cell = PlanResourceReadCell(_FUNCTIONAL_NS, 100, retain, captured=captured)
    with pytest.raises(PlanResourceReadError) as caught:
        cell.publish()
    assert caught.value.read.captured == captured
    assert caught.value.cause is failure


def test_absent_hot_policy_never_manufactures_capacity_or_a_pin() -> None:
    rig = make_hub()
    preview = _preview()
    resources = _adapter(preview, rig.hub)
    request = _request()

    async def scenario() -> None:
        assert rig.hub.watch_control is None
        assert not await resources.capacity(request, now_utc_ns=0)
        with pytest.raises(PlanResourceUnavailableError, match="HOT_POLICY_UNAVAILABLE"):
            await resources.pin(request)
        assert await resources.readiness(request, now_utc_ns=0) == "PLAN_PIN_UNAVAILABLE"
        assert preview.calls == preview.state_calls == 0
        assert resources.pinned == ()

    asyncio.run(scenario())


def test_retained_read_allocation_refuses_second_plan_without_another_native_read() -> None:
    preview = _preview()
    resources = _adapter(preview, None, budget=replace(_BUDGET, max_reads=1))
    first = _request()
    second = first.model_copy(
        update={"plan": replace(first.plan, valid_until_ms=first.plan.valid_until_ms - 1)}
    )
    assert first.admitted.plan_id != second.admitted.plan_id

    async def scenario() -> None:
        assert await resources.is_flat(first, now_utc_ns=0)
        with pytest.raises(PlanResourceUnavailableError, match="READ_ALLOCATION_EXHAUSTED"):
            await resources.is_flat(second, now_utc_ns=0)
        assert preview.state_calls == 1
        assert resources.retained(first.admitted.plan_id) is not None

    asyncio.run(scenario())


def test_error_after_capture_stays_visible_with_completed_operand() -> None:
    preview = _preview()
    failure = RuntimeError("actual original READ failure after completed source")
    preview.fail = failure
    resources = _adapter(preview, None)
    request = _request()

    async def scenario() -> None:
        with pytest.raises(RuntimeError) as caught:
            await resources.is_flat(request, now_utc_ns=0)
        assert caught.value is failure
        read = resources.retained(request.admitted.plan_id)
        assert read is not None
        assert read.captured == preview.captured
        assert read.error is failure
        assert preview.state_calls == 1

    asyncio.run(scenario())


def test_current_native_join_accepts_copied_data_and_rejects_changed_publication() -> None:
    root, captured = _machine_data(terminal=False)
    checker = SimpleNamespace(
        _publication=Lock(),
        _closed=False,
        _root=root,
        _digest=captured.risk_digest,
        _current=MemoryRiskRepository._current,
        _coordinate_locked=lambda: (captured.risk_digest, captured.machine.publication_id),
    )
    repository = cast("NativePaperRiskRepository", checker)
    assert NativePaperRiskRepository.source_read_current(repository, replace(captured))
    changed = replace(captured.machine, publication_id="d" * 64)
    assert not NativePaperRiskRepository.source_read_current(
        repository, replace(captured, machine=changed)
    )


def test_real_native_service_read_retains_same_capture_and_current_coordinate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _factory_case(tmp_path, monkeypatch) as service:
            preview = service.preview_inputs
            assert preview is not None
            retained: list[PlanResourceRead] = []
            deadline = SystemClock().monotonic_ns() + _FUNCTIONAL_NS
            read = await preview.plan_state_read(
                max_receipts=_BUDGET.max_receipts, deadline_ns=deadline, retain=retained.append
            )
            assert read.captured is not None
            assert read.captured.source.risk_publication_id == read.captured.machine.publication_id
            assert preview.plan_read_current(read.captured)
            assert read.deadline_ns == deadline
            assert retained == [read]
            assert read.error is None

    asyncio.run(scenario())


def test_real_p4_preview_retains_same_native_capture_and_packet_without_second_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _factory_case(tmp_path, monkeypatch, ready_quotes=True) as service:
            preview = service.preview_inputs
            assert preview is not None
            retained: list[PlanResourceRead] = []
            deadline = SystemClock().monotonic_ns() + _FUNCTIONAL_NS
            with _count_original_reads() as rows:
                read = await preview.plan_feasibility_read(
                    entry_case()[0],
                    max_receipts=_BUDGET.max_receipts,
                    deadline_ns=deadline,
                    retain=retained.append,
                )
            assert rows.count(paper_inputs._RefreshingCollector._capture_native_paper.__code__) == 1
            assert read.captured is not None
            assert read.answer is not None
            assert retained[-1] == read
            assert all(row.deadline_ns == deadline for row in retained)
            assert retained[0].captured == read.captured
            if read.packet is not None:
                assert read.packet.expected == read.captured.stamp
                assert read.packet.inputs.native_paper == read.captured.source
            else:
                # Original collector failure stays visible alongside its completed
                # source and the engine's genuine fault answer; no healthy default.
                assert read.error is not None
                assert not read.answer.feasible

    asyncio.run(scenario())
