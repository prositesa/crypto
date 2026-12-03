"""Original retained-method metadata with pure ENTRY kernel DATA.

The approved DATA comes from the existing pure kernel fixture. No native loan,
Store FULL, CoreAudit receipt, financial permission or successful order is issued.
Controlled receiver results are DATA markers, not StoredEntryUsed proof.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, replace
from hashlib import sha256
from typing import TYPE_CHECKING

import pytest
from pydantic import ValidationError

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.risk.test_native_paper_entry_kernel import _entry_data
from tests.unit.store.test_paper_entry_models import inputs as original_entry_models
from trader.risk.native_paper import prepare_native_paper_entry
from trader.store.repos.paper_risk import PaperRiskEvent
from trader.sys.service.paper_entry_used import (
    EntryUsedCell,
    EntryUsedCompletion,
    EntryUsedReplayNeeded,
    EntryUsedUnavailableError,
    current_entry_used,
    record_entry_used,
)
from trader.sys.service.paper_execution import NativePaperExecution
from trader.sys.service.paper_service import NativePaperService, NativePaperServiceUnavailableError
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.contract_family import ContractVenue
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueScope
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from trader.risk.prepared import EntryCommitted
    from trader_domain.exec_journal import DispatchRecord
    from trader_domain.risk_intent import TradeIntent
    from trader_domain.risk_records import RiskCheckRecord
    from trader_domain.risk_verdict import ApprovedOrderIntent, RiskVerdict

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
OWNER_DEADLINE_NS = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
ORIGIN = b"unit original origin bytes; no native provenance claim"


class ReceiverError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class ReceiverData:
    check_locator: str


class ControlledReceiver:
    def __init__(self, *, hold: bool = False, fail: bool = False) -> None:
        self.entered, self.release = asyncio.Event(), asyncio.Event()
        if not hold:
            self.release.set()
        self.fail = fail
        self.failure = ReceiverError("UNIT_AUXILIARY_RETENTION_FAILED")
        self.calls: list[dict[str, object]] = []
        self.tasks: list[asyncio.Task[object] | None] = []

    async def retain(
        self,
        *,
        intent: TradeIntent,
        verdict: RiskVerdict,
        approval: ApprovedOrderIntent,
        risk_record: RiskCheckRecord,
        dispatch: DispatchRecord,
        origin_json: bytes,
        deadline_ns: int,
    ) -> ReceiverData:
        self.tasks.append(asyncio.current_task())
        self.calls.append(
            {
                "intent": intent,
                "verdict": verdict,
                "approval": approval,
                "risk_record": risk_record,
                "dispatch": dispatch,
                "origin_json": origin_json,
                "deadline_ns": deadline_ns,
            }
        )
        self.entered.set()
        await self.release.wait()
        if self.fail:
            raise self.failure
        return ReceiverData(risk_record.record_hash)


def completion_data() -> EntryCommitted:
    before, known, dispatch, event, source, parent = _entry_data()
    return prepare_native_paper_entry(before, known, dispatch, event, source, parent=parent).result


class CloseBoundary:
    def __init__(self) -> None:
        self.calls = 0

    def close(self) -> None:
        self.calls += 1


class FinancialBoundary:
    def __init__(self) -> None:
        self.calls = 0

    async def quiesce_economic(self) -> None:
        self.calls += 1


def retained_owner(
    receiver: ControlledReceiver | None, monkeypatch: pytest.MonkeyPatch
) -> tuple[NativePaperExecution, FinancialBoundary]:
    """Labelled original-method boundary; it cannot start/admit/execute PAPER."""
    owner = NativePaperExecution.__new__(NativePaperExecution)
    values: dict[str, object] = {
        "_loop": asyncio.get_running_loop(),
        "_clock": ManualClock(0),
        "_requests": set(),
        "_entry_used_receiver": receiver,
        "_entry_used_replay_needed": None
        if receiver is None
        else EntryUsedReplayNeeded(
            VenueScope(book=RiskBook.PAPER, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M),
            None,
        ),
        "_wake": asyncio.Event(),
        "_subscription": None,
        "_startup": None,
        "_recovery": None,
        "_events": None,
        "_market": None,
        "_admission": CloseBoundary(),
        "_settings": CloseBoundary(),
        "_prices": CloseBoundary(),
    }
    financial = FinancialBoundary()
    values["_financial"] = financial
    for name, value in values.items():
        monkeypatch.setattr(owner, name, value, raising=False)
    return owner, financial


async def owned_result(
    owner: NativePaperExecution,
) -> tuple[asyncio.Task[object], EntryUsedCell[object]]:
    (task,) = owner._requests
    result = await asyncio.wait_for(asyncio.shield(task), WAIT_S)
    assert isinstance(result, EntryUsedCell)
    return task, result


async def release_owned_request(
    owner: NativePaperExecution, receiver: ControlledReceiver
) -> tuple[asyncio.Task[object], EntryUsedCell[object]]:
    await asyncio.wait_for(receiver.entered.wait(), WAIT_S)
    (task,) = owner._requests
    receiver.release.set()
    result = await asyncio.wait_for(asyncio.shield(task), WAIT_S)
    assert isinstance(result, EntryUsedCell)
    return task, result


def test_held_auxiliary_cannot_delay_financial_result_or_move_entry_to_another_task(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        receiver = ControlledReceiver(hold=True)
        owner, financial = retained_owner(receiver, monkeypatch)
        committed, marker = completion_data(), object()
        operation_tasks: list[asyncio.Task[object] | None] = []

        async def operation() -> object:
            operation_tasks.append(asyncio.current_task())
            record_entry_used(ORIGIN, committed, deadline_ns=OWNER_DEADLINE_NS)
            assert current_entry_used() == EntryUsedCompletion(ORIGIN, committed, OWNER_DEADLINE_NS)
            return marker

        try:
            result = await asyncio.wait_for(owner._retain(operation()), WAIT_S)
            assert result is marker
            await asyncio.wait_for(receiver.entered.wait(), WAIT_S)
            (task,) = owner._requests
            assert not task.done()
            assert operation_tasks == [task]
            assert receiver.tasks == [task]
            assert financial.calls == 0
            call = receiver.calls[0]
            assert call["origin_json"] is ORIGIN
            assert call["deadline_ns"] == OWNER_DEADLINE_NS
            assert call["risk_record"] is committed.receipt.records[-1]
        finally:
            receiver.release.set()
            tasks = tuple(owner._requests)
            if tasks:
                await asyncio.wait_for(asyncio.gather(*tasks), WAIT_S)
            await owner._close(owner._requests)
        assert owner._requests == set()
        assert financial.calls == 1

    asyncio.run(scenario())


def test_auxiliary_failure_is_retained_as_debt_without_replacing_financial_success(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        receiver = ControlledReceiver(hold=True, fail=True)
        owner, _financial = retained_owner(receiver, monkeypatch)
        committed, marker = completion_data(), object()

        async def operation() -> object:
            record_entry_used(ORIGIN, committed, deadline_ns=OWNER_DEADLINE_NS)
            return marker

        assert await asyncio.wait_for(owner._retain(operation()), WAIT_S) is marker
        task, cell = await release_owned_request(owner, receiver)
        assert cell.financial.result() is marker
        assert cell.error is receiver.failure
        assert (cell.debt, cell.receipt) == (True, None)
        assert cell.completion is not None
        assert cell.completion.committed is committed
        assert cell.completion.check_locator == committed.receipt.records[-1].record_hash
        # The same original receiver's idempotent close replay may return its
        # actual result. No new deadline, financial operation or query is made.
        assert task not in owner._requests
        frontier = owner.entry_used_replay_needed
        assert frontier is not None
        assert frontier.full_replay_needed
        assert frontier.oldest_source_coordinate is None
        assert frontier.last_error is receiver.failure
        errors = await owner._close(owner._requests)
        assert receiver.failure in errors
        assert owner._requests == set()
        assert [call["deadline_ns"] for call in receiver.calls] == [OWNER_DEADLINE_NS]
        assert cell.financial.result() is marker

    asyncio.run(scenario())


def test_auxiliary_failures_coalesce_without_retaining_a_task_per_observed_entry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        receiver = ControlledReceiver(hold=True, fail=True)
        owner, financial = retained_owner(receiver, monkeypatch)
        committed = completion_data()

        async def operation() -> str:
            record_entry_used(ORIGIN, committed, deadline_ns=OWNER_DEADLINE_NS)
            return "original financial result"

        assert await owner._retain(operation()) == "original financial result"
        task, cell = await release_owned_request(owner, receiver)
        assert owner._requests == set()
        assert (cell.debt, cell.receipt) == (True, None)
        frontier = owner.entry_used_replay_needed
        assert frontier is not None
        assert frontier.last_error is receiver.failure
        receiver.fail = False
        assert await owner._retain(operation()) == "original financial result"
        tasks = tuple(owner._requests)
        if tasks:
            await asyncio.wait_for(asyncio.gather(*tasks), WAIT_S)
        assert owner._requests == set()
        assert owner.entry_used_replay_needed is frontier
        assert task.done()
        errors = await owner._close(owner._requests)
        assert receiver.failure in errors
        assert financial.calls == 1
        assert owner._requests == set()

    asyncio.run(scenario())


def test_cancelled_financial_observer_keeps_same_request_and_completed_result(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        receiver = ControlledReceiver()
        owner, _financial = retained_owner(receiver, monkeypatch)
        committed, marker = completion_data(), object()
        entered, release = asyncio.Event(), asyncio.Event()

        async def operation() -> object:
            entered.set()
            await release.wait()
            record_entry_used(ORIGIN, committed, deadline_ns=OWNER_DEADLINE_NS)
            return marker

        observer = asyncio.create_task(owner._retain(operation()))
        try:
            await asyncio.wait_for(entered.wait(), WAIT_S)
            (original,) = owner._requests
            observer.cancel()
            with pytest.raises(asyncio.CancelledError):
                await observer
            assert not original.done()
            release.set()
            task, cell = await owned_result(owner)
            assert task is original
            assert cell.financial.result() is marker
            assert not cell.observed
            assert task in owner._requests
        finally:
            release.set()
            await asyncio.wait_for(asyncio.gather(observer, return_exceptions=True), WAIT_S)
            await owner._close(owner._requests)
        assert owner._requests == set()

    asyncio.run(scenario())


def test_missing_dispatch_is_typed_unknown_and_never_fabricated_for_the_receiver(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        receiver = ControlledReceiver()
        owner, _financial = retained_owner(receiver, monkeypatch)
        # EntryCommitted explicitly permits None; it is not promoted to a
        # dispatched-entry claim and no synthetic DispatchRecord is supplied.
        committed = replace(completion_data(), dispatch=None)
        operation_tasks: list[asyncio.Task[object]] = []

        async def operation() -> str:
            task = asyncio.current_task()
            assert task is not None
            operation_tasks.append(task)
            record_entry_used(ORIGIN, committed, deadline_ns=OWNER_DEADLINE_NS)
            return "financial result preserved"

        assert await owner._retain(operation()) == "financial result preserved"
        (task,) = operation_tasks
        cell = await asyncio.wait_for(asyncio.shield(task), WAIT_S)
        assert isinstance(cell, EntryUsedCell)
        assert isinstance(cell.error, EntryUsedUnavailableError)
        assert str(cell.error) == "ENTRY_USED_DISPATCH_UNAVAILABLE"
        assert receiver.calls == []
        assert (cell.debt, cell.receipt) == (True, None)
        await owner._close(owner._requests)
        assert owner._requests == set()
        assert owner.entry_used_replay_needed is not None
        assert owner.entry_used_replay_needed.last_error is cell.error
        assert receiver.calls == []
        # No physical owner or CoreAudit job exists in this method-boundary rig.

    asyncio.run(scenario())


def test_copied_valid_completion_data_keeps_the_original_check_and_origin(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        receiver = ControlledReceiver()
        owner, _financial = retained_owner(receiver, monkeypatch)
        original = completion_data()
        copied = replace(original, receipt=replace(original.receipt))

        async def operation() -> object:
            record_entry_used(ORIGIN, copied, deadline_ns=OWNER_DEADLINE_NS)
            return copied

        assert await owner._retain(operation()) is copied
        await asyncio.wait_for(receiver.entered.wait(), WAIT_S)
        tasks = tuple(owner._requests)
        if tasks:
            await asyncio.wait_for(asyncio.gather(*tasks), WAIT_S)
        assert receiver.calls[0]["risk_record"] == original.receipt.records[-1]
        assert receiver.calls[0]["origin_json"] == ORIGIN
        await owner._close(owner._requests)

    asyncio.run(scenario())


def test_legacy_none_receiver_preserves_original_task_results_and_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        owner, _financial = retained_owner(None, monkeypatch)
        marker, failure = object(), ReceiverError("UNIT_ORIGINAL_OPERATION_ERROR")

        async def success() -> object:
            assert current_entry_used() is None
            return marker

        async def failed() -> object:
            raise failure

        assert await owner._retain(success()) is marker
        assert owner._requests == set()
        with pytest.raises(ReceiverError) as error:
            await owner._retain(failed())
        assert error.value is failure
        assert owner._requests == set()
        await owner._close(owner._requests)

    asyncio.run(scenario())


def entry_event_data() -> dict[str, object]:
    """Original external plan DTOs only; no native loan/FULL claim is made."""
    original = original_entry_models()
    risk_step = b"{}"
    return {
        "format": "trader.paper-risk-publication.v2",
        "operation": "ENTRY",
        "parent_publication_id": "1" * 64,
        "policy_sha256": "2" * 64,
        "economic_event_id": "3" * 64,
        "economic_audit_sequence": 1,
        "economic_cut_sha256": "4" * 64,
        "risk_codec": "STEP",
        "risk_json": risk_step.decode("ascii"),
        "risk_payload_sha256": sha256(risk_step).hexdigest(),
        "risk_audit_sequences": (),
        "dispatch_previous_sha256": None,
        "dispatch_json": canonical_bytes(original.dispatch.body()).decode("ascii"),
        "effects": {},
        "order_previous_sha256": None,
        "order_json": None,
        "order_evidence_json": None,
        "plan_origin_json": canonical_bytes(original.origin).decode("ascii"),
    }


def test_optional_entry_locator_preserves_legacy_none_bytes_and_original_dispatch() -> None:
    legacy = entry_event_data()
    original_bytes = canonical_bytes(legacy)
    original = PaperRiskEvent.from_bytes(original_bytes)
    assert original.entry_risk_record_hash is None
    assert original.to_bytes() == original_bytes
    explicit_none = PaperRiskEvent.model_validate({**legacy, "entry_risk_record_hash": None})
    assert explicit_none.to_bytes() == original_bytes
    check = completion_data().receipt.records[-1]
    current = PaperRiskEvent.model_validate({**legacy, "entry_risk_record_hash": check.record_hash})
    encoded = loads_strict(current.to_bytes())
    assert isinstance(encoded, dict)
    assert encoded.pop("entry_risk_record_hash") == check.record_hash
    assert canonical_bytes(encoded) == original_bytes
    assert current.dispatch_json == original.dispatch_json
    assert current.plan_origin_json == original.plan_origin_json
    assert current.risk_audit_sequences == ()
    assert PaperRiskEvent.from_bytes(current.to_bytes()) == current


def test_sealed_entry_locator_is_refused_on_an_ordinary_non_entry_publication() -> None:
    legacy = entry_event_data()
    lifecycle = {**legacy, "operation": "LIFECYCLE"}
    assert PaperRiskEvent.model_validate(lifecycle).entry_risk_record_hash is None
    with pytest.raises(ValidationError, match="ENTRY_CHECK_LOCATOR_ONLY_ON_ENTRY"):
        PaperRiskEvent.model_validate(
            {
                **lifecycle,
                "entry_risk_record_hash": completion_data().receipt.records[-1].record_hash,
            }
        )


@pytest.mark.parametrize("locator", ["", "a" * 63, "A" * 64, "g" * 64])
def test_external_entry_locator_requires_an_actual_lowercase_sha256(locator: str) -> None:
    with pytest.raises(ValidationError, match="entry_risk_record_hash"):
        PaperRiskEvent.model_validate({**entry_event_data(), "entry_risk_record_hash": locator})


def test_public_service_debt_is_unavailable_without_actor_and_tracks_the_same_actor(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        # Only the public metadata getter is exercised. This labelled boundary
        # cannot create a transport, startup, grant or executable PAPER owner.
        service = NativePaperService.__new__(NativePaperService)
        monkeypatch.setattr(service, "_current", lambda: None)
        monkeypatch.setattr(service, "_execution", None, raising=False)
        with pytest.raises(NativePaperServiceUnavailableError, match="EXECUTION_REQUIRED"):
            _ = service.entry_used_replay_needed
        receiver = ControlledReceiver()
        owner, _financial = retained_owner(receiver, monkeypatch)
        monkeypatch.setattr(service, "_execution", owner)
        assert service.entry_used_replay_needed is owner.entry_used_replay_needed
        owner._record_entry_used_debt(receiver.failure)
        assert service.entry_used_replay_needed is owner.entry_used_replay_needed
        assert service.entry_used_replay_needed is not None
        assert service.entry_used_replay_needed.last_error is receiver.failure
        await owner._close(owner._requests)

    asyncio.run(scenario())


def test_owner_horizon_expires_a_cooperative_held_receiver_without_holding_financial_result(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        receiver = ControlledReceiver(hold=True)
        owner, _financial = retained_owner(receiver, monkeypatch)
        clock = ManualClock(0, start_monotonic_ns=OWNER_DEADLINE_NS - 1)
        monkeypatch.setattr(owner, "_clock", clock)
        committed, marker = completion_data(), object()
        operations: list[asyncio.Task[object]] = []

        async def operation() -> object:
            task = asyncio.current_task()
            assert task is not None
            operations.append(task)
            record_entry_used(ORIGIN, committed, deadline_ns=OWNER_DEADLINE_NS)
            return marker

        assert await asyncio.wait_for(owner._retain(operation()), WAIT_S) is marker
        await asyncio.wait_for(receiver.entered.wait(), WAIT_S)
        clock.advance_ns(1)  # Exact original deadline boundary, no new duration.
        (task,) = operations
        cell = await asyncio.wait_for(asyncio.shield(task), WAIT_S)
        assert isinstance(cell, EntryUsedCell)
        assert isinstance(cell.error, TimeoutError)
        assert not receiver.release.is_set()
        assert receiver.tasks == operations  # SAME financial request Task.
        assert len(receiver.calls) == 1
        assert receiver.calls[0]["deadline_ns"] == OWNER_DEADLINE_NS
        assert cell.financial.result() is marker
        assert cell.completion == EntryUsedCompletion(ORIGIN, committed, OWNER_DEADLINE_NS)
        assert cell.debt
        assert owner._requests == set()
        assert owner.entry_used_replay_needed is not None
        assert owner.entry_used_replay_needed.last_error is cell.error
        errors = await asyncio.wait_for(owner._close(owner._requests), WAIT_S)
        assert cell.error in errors
        assert cell.financial.result() is marker

    asyncio.run(scenario())


def test_already_expired_owner_horizon_never_starts_the_auxiliary_receiver(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        receiver = ControlledReceiver(hold=True)
        owner, _financial = retained_owner(receiver, monkeypatch)
        monkeypatch.setattr(owner, "_clock", ManualClock(0, start_monotonic_ns=OWNER_DEADLINE_NS))
        committed, marker = completion_data(), object()
        operations: list[asyncio.Task[object]] = []

        async def operation() -> object:
            task = asyncio.current_task()
            assert task is not None
            operations.append(task)
            record_entry_used(ORIGIN, committed, deadline_ns=OWNER_DEADLINE_NS)
            return marker

        assert await asyncio.wait_for(owner._retain(operation()), WAIT_S) is marker
        (task,) = operations
        cell = await asyncio.wait_for(asyncio.shield(task), WAIT_S)
        assert isinstance(cell, EntryUsedCell)
        assert isinstance(cell.error, TimeoutError)
        assert str(cell.error) == "ENTRY_USED_ORIGINAL_DEADLINE_EXPIRED"
        assert receiver.calls == []
        assert not receiver.entered.is_set()
        assert cell.financial.result() is marker
        assert cell.completion == EntryUsedCompletion(ORIGIN, committed, OWNER_DEADLINE_NS)
        assert cell.debt
        assert owner._requests == set()
        assert owner.entry_used_replay_needed is not None
        assert owner.entry_used_replay_needed.last_error is cell.error
        errors = await asyncio.wait_for(owner._close(owner._requests), WAIT_S)
        assert cell.error in errors
        assert cell.financial.result() is marker

    asyncio.run(scenario())
