"""Original retained-method metadata with pure ENTRY kernel DATA.

The approved DATA comes from the existing pure kernel fixture. No native loan,
Store FULL, CoreAudit receipt, financial permission or successful order is issued.
Controlled receiver results are DATA markers, not StoredEntryUsed proof.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, replace
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, cast
from uuid import uuid4

import pytest
from pydantic import ValidationError

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.risk.test_native_paper_entry_kernel import _entry_data
from tests.unit.store.test_paper_entry_models import inputs as original_entry_models
from trader.risk.native_paper import prepare_native_paper_entry
from trader.store.audit_db import AuditHead
from trader.store.repos.events import OutboxEvent
from trader.store.repos.paper_entry_used import EntryUsedNonEntry, EntryUsedSourcePage
from trader.store.repos.paper_risk import PaperRiskEvent
from trader.sys.service.paper_entry_used import (
    EntryUsedCell,
    EntryUsedCompletion,
    EntryUsedEmptyRecoveryCut,
    EntryUsedGenerationSnapshot,
    EntryUsedNonemptyRecoveryCut,
    EntryUsedRecoveryHeldError,
    EntryUsedReplayNeeded,
    EntryUsedUnavailableError,
    current_entry_used,
    record_entry_used,
)
from trader.sys.service.paper_execution import NativePaperExecution, NativePaperExecutionUnavailable
from trader.sys.service.paper_service import NativePaperService, NativePaperServiceUnavailableError
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.contract_family import ContractVenue
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueScope
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from trader.risk.prepared import EntryCommitted
    from trader.sys.service.paper_entry_used import EntryUsedCoreProgressPort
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
        "_closed": False,
        "_requests": set(),
        "_entry_used_receiver": receiver,
        "_entry_used_replay_needed": None
        if receiver is None
        else EntryUsedReplayNeeded(
            VenueScope(book=RiskBook.PAPER, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M),
            None,
            EntryUsedGenerationSnapshot(uuid4().hex, 0, "unit/paper.db"),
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
        newer = owner.entry_used_replay_needed
        assert newer is not None
        assert newer.last_error is frontier.last_error
        assert newer.full_replay_needed
        assert newer.generation.revision == frontier.generation.revision + 1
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


def recovery_data(*, empty: bool = False) -> tuple[EntryUsedSourcePage, SimpleNamespace]:
    """Declared producer-reference DATA for the pure resource join only.

    No Core checkpoint is written or authenticated by this unit boundary. The
    actual P14/Core/Source workflow and physical proof remain integration work.
    Core audit 701, PAPER audit 41 and outbox sequence 7 are separate coordinates.
    """
    after = None if empty else OutboxEvent(6, "6" * 64, "UNIT_SOURCE", {}, 40)
    head = None if empty else OutboxEvent(7, "7" * 64, "UNIT_SOURCE", {}, 41)
    page = EntryUsedSourcePage(
        Path("unit/paper.db"),
        0 if empty else 6,
        0 if empty else 7,
        head,
        after,
        () if head is None else (EntryUsedNonEntry(head),),
    )
    progress = SimpleNamespace(
        source_path="unit/paper.db",
        after=after,
        captured_head=head,
        through=head,
        held=None,
        request_sha256="e" * 64,
        audit=AuditHead("core.db", 701, "a" * 64),
    )
    return page, progress


def progress_port(value: SimpleNamespace) -> EntryUsedCoreProgressPort:
    # The concrete production object is P14's StoredEntrySourceProgress. Here
    # only a readonly structural boundary is supplied; it grants no durability.
    return cast("EntryUsedCoreProgressPort", value)


def test_copied_valid_generation_and_matched_refs_clear_only_the_current_prefix(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        owner, _financial = retained_owner(ControlledReceiver(), monkeypatch)
        token = owner.entry_used_generation_snapshot()
        copied = replace(token)
        assert copied == token
        assert copied is not token
        page, progress = recovery_data()
        cut = owner.clear_entry_used_replay(
            copied, page=page, progress=progress_port(progress), paper_ack=(7, 1)
        )
        assert isinstance(cut, EntryUsedNonemptyRecoveryCut)
        assert cut.source_head == (7, "7" * 64, "UNIT_SOURCE", 41)
        assert cut.core_audit == progress.audit
        assert cut.core_audit.sequence == 701
        assert cut.paper_ack == (7, 1)
        frontier = owner.entry_used_replay_needed
        assert frontier is not None
        assert not frontier.full_replay_needed
        assert frontier.last_clear == cut
        assert frontier.generation == token
        await owner._close(owner._requests)
        assert owner.entry_used_replay_needed == frontier

    asyncio.run(scenario())


def test_every_kept_completion_advances_generation_before_financial_result_and_invalidates_old_cut(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        receiver = ControlledReceiver()
        owner, _financial = retained_owner(receiver, monkeypatch)
        owner._record_entry_used_debt(receiver.failure)
        before = owner.entry_used_generation_snapshot()
        committed, marker = completion_data(), object()
        seen: list[EntryUsedGenerationSnapshot] = []

        async def operation() -> object:
            record_entry_used(ORIGIN, committed, deadline_ns=OWNER_DEADLINE_NS)
            seen.append(owner.entry_used_generation_snapshot())
            assert seen[-1].revision == before.revision + 1  # Still INSIDE the original operation.
            return marker

        assert await asyncio.wait_for(owner._retain(operation()), WAIT_S) is marker
        pending = tuple(owner._requests)
        if pending:
            await asyncio.wait_for(asyncio.gather(*pending), WAIT_S)
        assert receiver.calls
        frontier = owner.entry_used_replay_needed
        assert frontier is not None
        assert frontier.last_error is receiver.failure  # Success did not clear prior debt.
        assert frontier.full_replay_needed
        page, progress = recovery_data()
        with pytest.raises(EntryUsedRecoveryHeldError, match="GENERATION_CHANGED"):
            owner.clear_entry_used_replay(
                before, page=page, progress=progress_port(progress), paper_ack=(7, 1)
            )
        assert owner.entry_used_replay_needed is frontier
        await owner._close(owner._requests)
        assert owner.entry_used_replay_needed is frontier

    asyncio.run(scenario())


def test_a_previous_actor_epoch_cannot_clear_a_new_actor_at_the_same_path_and_revision(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        old, _old_financial = retained_owner(ControlledReceiver(), monkeypatch)
        current, _new_financial = retained_owner(ControlledReceiver(), monkeypatch)
        old_token = old.entry_used_generation_snapshot()
        current_token = current.entry_used_generation_snapshot()
        assert old_token.source_path == current_token.source_path
        assert old_token.revision == current_token.revision
        assert old_token.epoch != current_token.epoch
        page, progress = recovery_data()
        with pytest.raises(EntryUsedRecoveryHeldError, match="GENERATION_CHANGED"):
            current.clear_entry_used_replay(
                old_token, page=page, progress=progress_port(progress), paper_ack=(7, 1)
            )
        assert current.entry_used_replay_needed is not None
        assert current.entry_used_replay_needed.full_replay_needed
        await old._close(old._requests)
        await current._close(current._requests)

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "mismatch",
    [
        "page_path",
        "core_path",
        "after",
        "head",
        "through",
        "hole",
        "partial",
        "ack",
        "no_ack",
        "no_core",
    ],
)
def test_unmatched_or_incomplete_actual_prefix_refs_do_not_clear_debt(
    monkeypatch: pytest.MonkeyPatch,
    mismatch: str,
) -> None:
    async def scenario() -> None:
        owner, _financial = retained_owner(ControlledReceiver(), monkeypatch)
        token, frontier = owner.entry_used_generation_snapshot(), owner.entry_used_replay_needed
        page, progress = recovery_data()
        ack: tuple[int, int] | None = (7, 1)
        core: EntryUsedCoreProgressPort | None = progress_port(progress)
        if mismatch == "page_path":
            page = replace(page, database_path=Path("other/paper.db"))
        elif mismatch == "core_path":
            progress.source_path = "other/paper.db"
        elif mismatch == "after":
            progress.after = None
        elif mismatch == "head":
            progress.captured_head = page.after_event
        elif mismatch == "through":
            progress.through = page.after_event
        elif mismatch == "hole":
            progress.held = SimpleNamespace(event=page.source_head_event, reason="MISSING_LOCATOR")
        elif mismatch == "partial":
            later_head = OutboxEvent(8, "8" * 64, "UNIT_SOURCE", {}, 42)
            page = replace(page, source_head_event=later_head)
            progress.captured_head = later_head
            # A genuine bounded page stops at7 while its captured source head
            # is8; P14's retained prefix is partial rather than a full cut.
        elif mismatch == "ack":
            ack = (6, 1)
        elif mismatch == "no_ack":
            ack = None
        else:
            core = None
        with pytest.raises(EntryUsedRecoveryHeldError):
            owner.clear_entry_used_replay(token, page=page, progress=core, paper_ack=ack)
        assert owner.entry_used_replay_needed is frontier
        await owner._close(owner._requests)

    asyncio.run(scenario())


def test_verified_empty_prefix_has_a_typed_cut_with_no_fictional_paper_ack(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        owner, _financial = retained_owner(ControlledReceiver(), monkeypatch)
        token = owner.entry_used_generation_snapshot()
        page, progress = recovery_data(empty=True)
        with pytest.raises(EntryUsedRecoveryHeldError, match="CORE_PROGRESS_UNAVAILABLE"):
            owner.clear_entry_used_replay(token, page=page, progress=None, paper_ack=None)
        cut = owner.clear_entry_used_replay(
            replace(token), page=page, progress=progress_port(progress), paper_ack=None
        )
        assert isinstance(cut, EntryUsedEmptyRecoveryCut)
        assert cut.core_audit == progress.audit
        assert owner.entry_used_replay_needed is not None
        assert not owner.entry_used_replay_needed.full_replay_needed
        with pytest.raises(EntryUsedRecoveryHeldError, match="EMPTY_PREFIX_CHANGED"):
            owner.clear_entry_used_replay(
                token, page=page, progress=progress_port(progress), paper_ack=(0, 0)
            )
        # An untouched Core genesis head is not an actual progress FULL.
        progress.audit = AuditHead("core.db", 0, "0" * 64)
        with pytest.raises(EntryUsedRecoveryHeldError, match="CORE_AUDIT_UNAVAILABLE"):
            owner.clear_entry_used_replay(
                token, page=page, progress=progress_port(progress), paper_ack=None
            )
        await owner._close(owner._requests)

    asyncio.run(scenario())


def test_new_recovery_methods_require_active_configuration_without_hiding_old_closed_debt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        unconfigured, _old_financial = retained_owner(None, monkeypatch)
        assert unconfigured.entry_used_replay_needed is None  # Original ABI; no health proof.
        with pytest.raises(EntryUsedUnavailableError, match="NOT_CONFIGURED"):
            unconfigured.entry_used_generation_snapshot()
        receiver = ControlledReceiver()
        owner, _financial = retained_owner(receiver, monkeypatch)
        token = owner.entry_used_generation_snapshot()
        owner._record_entry_used_debt(receiver.failure)
        frontier = owner.entry_used_replay_needed
        monkeypatch.setattr(owner, "_closed", True)
        page, progress = recovery_data()
        with pytest.raises(EntryUsedUnavailableError, match="NOT_CONFIGURED"):
            unconfigured.clear_entry_used_replay(
                token, page=page, progress=progress_port(progress), paper_ack=(7, 1)
            )
        with pytest.raises(NativePaperExecutionUnavailable, match="CLOSED"):
            owner.entry_used_generation_snapshot()
        with pytest.raises(NativePaperExecutionUnavailable, match="CLOSED"):
            owner.clear_entry_used_replay(
                token, page=page, progress=progress_port(progress), paper_ack=(7, 1)
            )
        assert owner.entry_used_replay_needed is frontier
        assert frontier is not None
        assert frontier.last_error is receiver.failure
        await owner._close(owner._requests)
        assert owner.entry_used_replay_needed is frontier
        await unconfigured._close(unconfigured._requests)

    asyncio.run(scenario())


def test_public_service_generation_and_clear_delegate_to_the_same_actor(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        service = NativePaperService.__new__(NativePaperService)
        monkeypatch.setattr(service, "_current", lambda: None)
        monkeypatch.setattr(service, "_execution", None, raising=False)
        with pytest.raises(NativePaperServiceUnavailableError, match="EXECUTION_REQUIRED"):
            service.entry_used_generation_snapshot()
        owner, _financial = retained_owner(ControlledReceiver(), monkeypatch)
        monkeypatch.setattr(service, "_execution", owner)
        token = service.entry_used_generation_snapshot()
        assert token == owner.entry_used_generation_snapshot()
        page, progress = recovery_data()
        cut = service.clear_entry_used_replay(
            replace(token), page=page, progress=progress_port(progress), paper_ack=(7, 1)
        )
        assert owner.entry_used_replay_needed is not None
        assert owner.entry_used_replay_needed.last_clear == cut
        assert not owner.entry_used_replay_needed.full_replay_needed
        await owner._close(owner._requests)

    asyncio.run(scenario())
