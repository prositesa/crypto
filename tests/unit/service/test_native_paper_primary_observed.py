"""Actual MANUAL PRIMARY receptions and scalar paper.db FULL accounting.

The original controlled peer provides declared market DATA. Native P4, settings,
TX1/TX2, venue reception and financial FULL producers remain original. Nonempty
effects are deliberately pending debt; these cases never claim protected/ACTIVE
recovery or effect-owner completion.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, replace
from decimal import Decimal
from fractions import Fraction
from hashlib import sha256
from itertools import pairwise
from typing import TYPE_CHECKING, Any, cast

import pytest
from pydantic import TypeAdapter

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.oms_normal_inputs import stream_event
from tests.unit.risk.test_native_paper_journal_kernel import _journal_data
from tests.unit.service import test_native_paper_order_records as actor_cases
from tests.unit.service import test_native_paper_read_data as read_cases
from tests.unit.service import test_native_paper_system_journal as system_cases
from trader.execution.engine import ExecStatus
from trader.execution.settings_writes import SettingsVerdict
from trader.risk.memory_store import InvalidCommit
from trader.risk.native_paper import (
    _primary_observed_data,
    encode_paper_root,
    prepare_native_paper_journal,
    prepare_native_paper_observed,
    replay_paper_step,
)
from trader.store.audit_db import AuditIntegrityError
from trader.sys.service import paper_financial_source as defining_source
from trader.sys.service.paper_financial_source import NativePaperFinancialUnavailableError
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.exchange_models import OrderStatus
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_journal import note_payload
from trader_domain.exec_machine import (
    EvidenceSource,
    LocalAction,
    LocalEvidence,
    OrderEffect,
    OrderEvidence,
    OrderState,
    apply_evidence,
)
from trader_domain.paper_financial import encode_financial
from trader_domain.paper_ports import encode_transition
from trader_domain.risk_intent import IntentOrigin, RiskBook
from trader_domain.risk_records import canonical_json
from trader_domain.venue_models import OrderRequest, VenueOrder, VenueResult

if TYPE_CHECKING:
    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from trader.risk.memory_store import _Root
    from trader.risk.native_paper import NativePaperMachineSnapshot, PaperPrimaryEffectDebt
    from trader.store.connection import WriterConnection
    from trader.store.repos.paper_risk import PaperRiskEvent
    from trader_domain.exec_journal import DispatchRecord
    from trader_domain.exec_machine import OrderRecord
    from trader_domain.paper_financial import PaperFinancialCut
    from trader_domain.paper_ports import PaperSaved

initial_inputs = system_cases.initial_inputs
__all__ = ["initial_inputs"]


@dataclass(frozen=True)
class _CompletedPrimary:
    saved: PaperSaved
    financial: bytes
    root: bytes
    machine: NativePaperMachineSnapshot
    debts: tuple[PaperPrimaryEffectDebt, ...]


def _completed_primary(
    saved: PaperSaved,
    financial: PaperFinancialCut | None,
    root: bytes,
    machine: NativePaperMachineSnapshot,
    debts: tuple[PaperPrimaryEffectDebt, ...],
    digest: str,
) -> _CompletedPrimary:
    assert financial is not None
    assert machine.risk_digest == digest
    return _CompletedPrimary(saved, encode_financial(financial), root, machine, debts)


def _assert_authoritative_core_projection(
    events: tuple[tuple[str, PaperRiskEvent], ...], record: DispatchRecord, saved: PaperSaved
) -> None:
    entries = tuple(
        value
        for _identity, value in events
        if value.operation == "ENTRY"
        and value.dispatch_json == canonical_bytes(record.body()).decode("ascii")
    )
    assert len(entries) == 1
    assert entries[0].plan_origin_json is not None
    origin = loads_strict(entries[0].plan_origin_json.encode("ascii"))
    assert isinstance(origin, dict)
    full = OrderRequest.model_validate_json(origin["request_json"], strict=True)
    assert full.envelope is not None
    expected = full.model_dump(mode="python")
    expected["envelope"] = None
    projected = OrderRequest.model_validate(expected, strict=True)
    rows = tuple(
        row
        for engine in saved.transition.state.engines
        for row in engine.orders
        if row.request.dispatch_key == record.key
    )
    assert len(rows) == 1
    assert rows[0].request.envelope is None
    assert rows[0].status is OrderStatus.NEW
    assert rows[0].request == projected
    assert rows[0].request.model_dump(mode="python") == expected
    assert (
        saved.transition.input_digest
        == sha256(
            canonical_json(("SUBMIT_ORDER", origin["request_json"])).encode("ascii")
        ).hexdigest()
    )
    assert origin["record_json"] == canonical_bytes(record.body()).decode("ascii")


def _assert_completed_proof_is_not_transferable(
    actual: system_cases._ActualSettingChain,
    monkeypatch: pytest.MonkeyPatch,
    record: DispatchRecord,
) -> None:
    source = actual.original.active.case.financial
    _origin, binding = defining_source._economic_bound(source)
    economic = binding.economic
    assert economic is not None
    proof = economic.primary_outcomes[record.key]
    assert record.client_id is not None
    assert type(proof.result) is VenueResult
    assert type(proof.result.snapshot) is VenueOrder
    evidence = OrderEvidence(
        EvidenceSource.REST,
        record.scope,
        record.instrument,
        record.family,
        record.client_id,
        actual.original.active.case.paper.owner.clock.monotonic_ns(),
        result=cast("VenueResult[VenueOrder]", proof.result),
    )
    assert source.primary_observed_state(actual.records, record, evidence) is OrderState.ACKED
    copied = replace(proof)
    with monkeypatch.context() as patch:
        patch.setitem(economic.primary_outcomes, record.key, copied)
        with pytest.raises(
            NativePaperFinancialUnavailableError, match="PAPER_PRIMARY_COMPLETED_STATE_CHANGED"
        ):
            source.primary_observed_state(actual.records, record, evidence)
    calls: list[None] = []

    def donor(_value: object) -> object:
        calls.append(None)
        raise AssertionError("completed proof property must not execute")

    with monkeypatch.context() as patch:
        patch.setattr(type(proof), "machine", property(donor))
        with pytest.raises(NativePaperFinancialUnavailableError, match=r"ORIGINAL|SURFACE|CHANGED"):
            source.primary_observed_state(actual.records, record, evidence)
        assert calls == []
    assert source.primary_observed_state(actual.records, record, evidence) is OrderState.ACKED


def _assert_scalar_shape_refuses_bool_and_extra(origin: dict[str, Any]) -> None:
    for field in ("saved_sequence", "event_ordinal", "event_count"):
        bad = origin | {field: True}
        with pytest.raises(InvalidCommit, match="PAPER_PRIMARY_ORIGIN_FIELDS_CHANGED"):
            _primary_observed_data(canonical_bytes(bad).decode("ascii"))
    with pytest.raises(InvalidCommit, match="PAPER_PRIMARY_ORIGIN_FIELDS_CHANGED"):
        _primary_observed_data(canonical_bytes(origin | {"unissued": True}).decode("ascii"))


async def _assert_original_writer_rejects_tampered_scalar(
    actual: system_cases._ActualSettingChain, value: PaperRiskEvent, saved: PaperSaved
) -> None:
    paper = actual.original.active.case.paper
    assert value.plan_origin_json is not None
    origin = _primary_observed_data(value.plan_origin_json)

    def validate(writer: WriterConnection) -> None:
        journal, cut = paper._risk, paper._financial_cut
        assert journal is not None
        assert cut is not None
        before = paper._fingerprint(writer)
        for field in ("transition_sha256", "economic_publication_id"):
            assert origin[field] != "0" * 64
            changed = origin | {field: "0" * 64}
            bad = value.model_copy(
                update={"plan_origin_json": canonical_bytes(changed).decode("ascii")}
            )
            with pytest.raises(AuditIntegrityError, match=r"PAPER_PRIMARY_|PAPER_RISK_REFERENCED_"):
                journal._check_primary_observed_economic(writer, bad, cut, saved, saved)
            assert paper._fingerprint(writer) == before

    await paper.owner.run(validate)
    _assert_scalar_shape_refuses_bool_and_extra(origin)


def _assert_scalar_history(
    events: tuple[tuple[str, PaperRiskEvent], ...],
    before: tuple[tuple[str, PaperRiskEvent], ...],
    record: DispatchRecord,
) -> tuple[tuple[str, PaperRiskEvent, dict[str, Any]], ...]:
    scalar = tuple(
        (event_id, value, _primary_observed_data(value.plan_origin_json))
        for event_id, value in events[len(before) :]
        if value.plan_origin_json is not None
        and "trader.native-paper-primary-observed.v1" in value.plan_origin_json
    )
    assert scalar
    assert all(
        value.operation == "JOURNAL" and value.effects == {} for _event_id, value, _origin in scalar
    )
    assert all(
        origin["dispatch_json"] == canonical_bytes(record.body()).decode("ascii")
        for _event_id, _value, origin in scalar
    )
    assert scalar[0][2]["previous_observation_id"] is None
    for previous, current in pairwise(scalar):
        assert current[2]["previous_observation_id"] == previous[0]
        assert current[2]["event_ordinal"] > previous[2]["event_ordinal"]
    return scalar


def _assert_effect_debts(
    debts: tuple[PaperPrimaryEffectDebt, ...],
    scalar: tuple[tuple[str, PaperRiskEvent, dict[str, Any]], ...],
    key: DispatchKey,
) -> None:
    expected = tuple(
        (
            event_id,
            TypeAdapter(tuple[OrderEffect, ...]).validate_json(origin["effects_json"], strict=True),
        )
        for event_id, _value, origin in scalar
        if loads_strict(origin["effects_json"].encode("ascii"))
    )
    assert tuple((debt.publication_id, debt.effects) for debt in debts) == expected
    assert debts, "real NEW verification effects must remain honest unconsumed debt"
    assert all(debt.dispatch_key == key for debt in debts)


async def _assert_repeat_is_readonly(
    actual: system_cases._ActualSettingChain,
    deadline: int,
    machine: NativePaperMachineSnapshot,
    events: tuple[tuple[str, PaperRiskEvent], ...],
    debts: tuple[PaperPrimaryEffectDebt, ...],
) -> None:
    original, case, active = actual.original, actual.original.active.case, actual.original.active
    repeated = await actual.engine.submit(original.intent, deadline_ns=deadline)
    assert repeated.status is ExecStatus.DUPLICATE
    assert case.owner.machine_snapshot() is machine
    assert await actor_cases._actual_paper_risk_events(active) == events
    assert await actual.records.pending_primary_effects(deadline_ns=deadline) == debts


async def _assert_primary_authority_joins(
    actual: system_cases._ActualSettingChain,
    monkeypatch: pytest.MonkeyPatch,
    events: tuple[tuple[str, PaperRiskEvent], ...],
    scalar: tuple[tuple[str, PaperRiskEvent, dict[str, Any]], ...],
    record: DispatchRecord,
    saved: PaperSaved,
) -> None:
    _assert_authoritative_core_projection(events, record, saved)
    _assert_completed_proof_is_not_transferable(actual, monkeypatch, record)
    await _assert_original_writer_rejects_tampered_scalar(actual, scalar[-1][1], saved)


async def _actual_primary_scenario(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> _CompletedPrimary:
    async with (
        read_cases._active_case(initial_inputs, monkeypatch) as active,
        system_cases._actual_setting_chain(active, initial_inputs) as actual,
    ):
        original = actual.original
        case = active.case
        assert original.intent.origin is IntentOrigin.MANUAL
        deadline = case.paper.owner.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
        intake = await original.intake.evaluate(
            original.intent,
            actor_cases._ActualPaperOccupancy(actual.records).occupied(original.intent),
        )
        assert intake.answer is not None, ("BEFORE_PRIMARY_P4", intake.refusal)
        approval = intake.answer.approval
        assert approval is not None, ("BEFORE_PRIMARY_APPROVAL", intake.answer.verdict)
        approval.verify()
        settings = await actual.coordinator.prepare(original.intent, deadline_ns=deadline)
        assert settings.verdict is SettingsVerdict.READY
        before = await actor_cases._actual_paper_risk_events(active)
        report = await actual.engine.submit(original.intent, deadline_ns=deadline)
        assert report.status is ExecStatus.RECORDED, (report.status, report.code)
        assert report.order_state is OrderState.ACKED
        key = DispatchKey(original.intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)
        record, order = actual.records.record(key), actual.records.order(key)
        assert record is not None
        assert order is not None
        assert record.origin.value == "MANUAL"
        assert order.state is OrderState.ACKED
        assert order.cumulative_quantity == 0
        assert actual.records.dispatch_state(key) == "SENT"
        events = await actor_cases._actual_paper_risk_events(active)
        assert events[: len(before)] == before
        scalar = _assert_scalar_history(events, before, record)
        history = await case.paper.native_flat_history()
        assert len(history.latest) == 1
        saved = history.latest[0]
        assert saved is not None
        assert saved.transition.operation == "SUBMIT_ORDER"
        assert saved.transition.fills == ()
        await _assert_primary_authority_joins(actual, monkeypatch, events, scalar, record, saved)
        assert scalar[-1][2]["transition_event_id"] == saved.event_id
        assert (
            scalar[-1][2]["transition_sha256"]
            == sha256(encode_transition(saved.transition)).hexdigest()
        )
        debts = await actual.records.pending_primary_effects(deadline_ns=deadline)
        _assert_effect_debts(debts, scalar, key)
        ledger = case.owner._capture_root().books[RiskBook.PAPER].ledger
        reservations = tuple(
            item for item in ledger.items if item.spec.original.intent_id == key.intent_id
        )
        assert len(reservations) == 1
        assert reservations[0].known_filled_units == order.cumulative_quantity
        machine = case.owner.machine_snapshot()
        assert not case.owner._works
        assert not case.paper._native_commits
        await _assert_repeat_is_readonly(actual, deadline, machine, events, debts)
        return _completed_primary(
            saved,
            history.financial,
            encode_paper_root(case.owner._capture_root()),
            machine,
            debts,
            case.owner._digest,
        )


async def _assert_primary_reopen(
    inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch, completed: _CompletedPrimary
) -> None:
    async with system_cases._reopen_actual_economic_case(
        inputs,
        monkeypatch,
        expected_saved=completed.saved,
        expected_operation="SUBMIT_ORDER",
    ) as case:
        history = await case.paper.native_flat_history()
        assert history.latest == (completed.saved,)
        assert history.financial is not None
        assert encode_financial(history.financial) == completed.financial
        assert encode_paper_root(case.owner._capture_root()) == completed.root
        machine = case.owner.machine_snapshot()
        assert machine == completed.machine
        debts = await case.paper.owner.run(
            lambda writer: case.paper._native_primary_effects(writer, machine)
        )
        assert debts == completed.debts
        assert debts
        assert not case.owner._works
        assert not case.paper._native_commits
        with pytest.raises(
            NativePaperFinancialUnavailableError,
            match="PAPER_FINANCIAL_ENTRY_RESTORE_ADAPTER_UNAVAILABLE",
        ):
            await case.runtime.restore_initial_risk()
        assert encode_paper_root(case.owner._capture_root()) == completed.root
        assert case.owner.machine_snapshot() is machine


def test_actual_manual_primary_new_receptions_publish_scalar_full_and_retain_effect_debt(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    completed = asyncio.run(_actual_primary_scenario(initial_inputs, monkeypatch))
    with system_cases._same_actual_sqlite_store(initial_inputs) as reopened:
        asyncio.run(_assert_primary_reopen(reopened, monkeypatch, completed))


@pytest.mark.parametrize("holder", ["_PrimaryCompletion", "_PrimaryReception"])
def test_real_source_refuses_unissued_primary_holder_before_fields(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch, holder: str
) -> None:
    async def scenario() -> None:
        async with read_cases._active_case(initial_inputs, monkeypatch) as active:
            source = active.case.financial
            kind = vars(defining_source)[holder]
            shell = object.__new__(kind)
            checker = (
                source._check_primary_completion
                if holder == "_PrimaryCompletion"
                else source._check_primary_reception
            )
            with pytest.raises(NativePaperFinancialUnavailableError, match=r"UNISSUED|CHANGED"):
                checker(shell)
            assert active.case.owner.machine_snapshot().dispatches == ()
            assert not active.case.owner._works

    asyncio.run(scenario())


@pytest.mark.parametrize(
    ("holder", "field"),
    [
        ("_PrimaryProgress", "window"),
        ("_PrimaryCompletion", "saved"),
        ("_PrimaryReception", "event"),
        ("_PrimaryObservedOutcome", "result"),
    ],
)
@pytest.mark.parametrize("mutation", ["property", "binding"])
def test_real_source_primary_holder_definition_refuses_before_donor(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    holder: str,
    field: str,
    mutation: str,
) -> None:
    async def scenario() -> None:
        async with read_cases._active_case(initial_inputs, monkeypatch) as active:
            source = active.case.financial
            source._economic_metadata_check()
            kind = vars(defining_source)[holder]
            calls: list[None] = []

            def donor(*_args: object, **_kwargs: object) -> object:
                calls.append(None)
                raise AssertionError("changed primary holder must never execute")

            with monkeypatch.context() as patch:
                if mutation == "property":
                    patch.setattr(kind, field, property(donor))
                else:
                    patch.setitem(vars(defining_source), holder, donor)
                with pytest.raises(
                    NativePaperFinancialUnavailableError, match=r"ORIGINAL|SURFACE|CHANGED"
                ):
                    source._economic_metadata_check()
                assert calls == []
            source._economic_metadata_check()
            assert vars(defining_source)[holder] is kind
            assert active.case.owner.machine_snapshot().dispatches == ()

    asyncio.run(scenario())


def _model_sent_prefix() -> tuple[_Root, NativePaperMachineSnapshot, DispatchRecord, OrderRecord]:
    root, machine, record, _order = _journal_data()
    local = LocalEvidence(LocalAction.TX2_COMMITTED, 1, 1, record.horizon_local_ns)
    sent = prepare_native_paper_journal(root, machine, record, local, parent=machine.risk_digest)
    assert sent.after is None
    assert sent.step is None
    machine = replace(
        machine,
        orders=(
            (
                record.key,
                canonical_bytes(
                    loads_strict(TypeAdapter(type(sent.order)).dump_json(sent.order))
                ).decode("ascii"),
            ),
        ),
        dispatch_states=((record.key, "SENT"),),
    )
    return root, machine, record, sent.order


def _model_received_scalar(
    machine: NativePaperMachineSnapshot,
    record: DispatchRecord,
    order: OrderRecord,
    cumulative: Decimal,
    last: Decimal,
    ordinal: int,
) -> tuple[OrderEvidence, str]:
    assert record.client_id is not None
    event = stream_event(
        order,
        OrderStatus.FILLED if cumulative == order.quantity else OrderStatus.PARTIALLY_FILLED,
        cumulative,
        side=record.side,
        last_quantity=last,
        last_price=Decimal(100),
        trade_id=f"MODEL-fill-{ordinal}",
    )
    evidence = OrderEvidence(
        EvidenceSource.STREAM,
        record.scope,
        record.instrument,
        record.family,
        record.client_id,
        event.stamp.received_mono_ns,
        event=event,
    )
    note = loads_strict(note_payload(record.key, evidence))
    assert isinstance(note, dict)
    _changed, effects = apply_evidence(order, evidence)
    # Explicit MODEL hashes are DATA only; no Source, Saved, Writer or FULL is issued.
    origin = {
        "format": "trader.native-paper-primary-observed.v1",
        "economic_publication_id": "a" * 64,
        "economic_event_id": "b" * 64,
        "economic_audit_sequence": 1,
        "economic_cut_sha256": "c" * 64,
        "transition_event_id": "d" * 64,
        "transition_audit_sequence": 2,
        "transition_sha256": "e" * 64,
        "dispatch_json": canonical_bytes(record.body()).decode("ascii"),
        "saved_sequence": 1,
        "event_ordinal": ordinal,
        "event_count": 2,
        "events_sha256": "f" * 64,
        "previous_observation_id": None if ordinal == 0 else machine.publication_id,
        "evidence_json": canonical_bytes(note["evidence"]).decode("ascii"),
        "effects_json": canonical_bytes(
            loads_strict(TypeAdapter(tuple[OrderEffect, ...]).dump_json(effects))
        ).decode("ascii"),
        "fill_ids_json": canonical_bytes((event.trade_id,)).decode("ascii"),
        "disposition": "APPLIED",
    }
    return evidence, canonical_bytes(origin).decode("ascii")


def test_model_original_partial_then_terminal_fill_replays_monotone_h1_prefix() -> None:
    root, machine, record, order = _model_sent_prefix()
    half = order.quantity / 2
    evidence, origin = _model_received_scalar(machine, record, order, half, half, 0)
    first = prepare_native_paper_observed(
        root, machine, record, evidence, origin, parent=machine.risk_digest
    )
    assert first.after is not None
    assert first.step is not None
    assert first.order.state is OrderState.PARTIALLY_FILLED
    assert first.after.books[RiskBook.PAPER].ledger.items[0].known_filled_units == Fraction(half)
    assert first.after.records is root.records
    assert first.after.receipts is root.receipts
    assert encode_paper_root(replay_paper_step(root, first.step, machine.risk_digest)) == (
        encode_paper_root(first.after)
    )
    next_machine = replace(
        machine,
        publication_id="1" * 64,
        risk_digest=sha256(first.step).hexdigest(),
        orders=(
            (
                record.key,
                canonical_bytes(
                    loads_strict(TypeAdapter(type(first.order)).dump_json(first.order))
                ).decode("ascii"),
            ),
        ),
    )
    evidence, origin = _model_received_scalar(
        next_machine, record, first.order, order.quantity, half, 1
    )
    final = prepare_native_paper_observed(
        first.after, next_machine, record, evidence, origin, parent=next_machine.risk_digest
    )
    assert final.after is not None
    assert final.step is not None
    assert final.order.state is OrderState.FILLED
    assert final.after.books[RiskBook.PAPER].ledger.items[0].known_filled_units == Fraction(
        order.quantity
    )
    assert final.after.records is root.records
    assert final.after.receipts is root.receipts
    assert encode_paper_root(
        replay_paper_step(first.after, final.step, next_machine.risk_digest)
    ) == (encode_paper_root(final.after))
    assert root.books[RiskBook.PAPER].ledger.items[0].known_filled_units == 0
    assert order.state is OrderState.SENT
