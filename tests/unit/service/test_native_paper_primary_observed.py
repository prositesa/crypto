"""Actual MANUAL PRIMARY receptions and scalar paper.db FULL accounting.

The original controlled peer provides declared market DATA. Native P4, settings,
TX1/TX2, venue reception and financial FULL producers remain original. Nonempty
effects remain visible in their scalar observations. The native QUERY and its
audited FULL discharge the original zero-fill acknowledgement.
"""

from __future__ import annotations

import asyncio
import sys
from contextlib import contextmanager
from dataclasses import dataclass, replace
from decimal import Decimal
from fractions import Fraction
from functools import partial
from hashlib import sha256
from itertools import pairwise
from typing import TYPE_CHECKING, Any, cast

import pytest
from pydantic import TypeAdapter

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.oms_normal_inputs import stream_event
from tests.unit.risk.test_native_paper_journal_kernel import _journal_data
from tests.unit.service import test_native_paper_fresh_bootstrap as original_bootstrap
from tests.unit.service import test_native_paper_order_records as actor_cases
from tests.unit.service import test_native_paper_read_data as read_cases
from tests.unit.service import test_native_paper_system_journal as system_cases
from tests.unit.service.native_paper_ack_proof import assert_ack_query_full
from trader.execution.engine import ExecStatus
from trader.execution.settings_writes import SettingsVerdict
from trader.risk.engine import retry_observation
from trader.risk.inputs import RiskCollector
from trader.risk.memory_store import EvaluationRequest, InvalidCommit, RecheckRequest
from trader.risk.native_paper import (
    NativePaperMachineSnapshot,
    NativePaperRiskRepository,
    _primary_observed_data,
    encode_paper_root,
    prepare_native_paper_journal,
    prepare_native_paper_observed,
    replay_paper_step,
)
from trader.store.audit_db import AuditIntegrityError
from trader.store.repos import paper as defining_store
from trader.store.repos.paper import PaperRepository
from trader.store.repos.paper_risk import PaperRiskPublication
from trader.sys.service import paper_financial_source as defining_source
from trader.sys.service.paper_financial_source import NativePaperFinancialUnavailableError
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.exchange_models import OrderStatus
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_journal import note_payload
from trader_domain.exec_machine import (
    EffectKind,
    EvidenceSource,
    LocalAction,
    LocalEvidence,
    OrderEffect,
    OrderEvidence,
    OrderRecord,
    OrderState,
    apply_evidence,
)
from trader_domain.paper_financial import encode_financial
from trader_domain.paper_ports import encode_transition
from trader_domain.risk_inputs import NativePaperSourceV2
from trader_domain.risk_intent import IntentOrigin, RiskBook
from trader_domain.risk_records import canonical_json
from trader_domain.risk_reservations import ReservationPhase, reservation_views
from trader_domain.user_events import OrderEvent
from trader_domain.venue_models import OrderRequest, VenueOrder, VenueResult
from trader_domain.venues import InstrumentKey, VenueId

if TYPE_CHECKING:
    from collections.abc import Iterator
    from types import CodeType

    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from trader.execution.engine import ExecutionReport
    from trader.risk.memory_store import _Root
    from trader.risk.native_paper import PaperPrimaryEffectDebt
    from trader.store.connection import WriterConnection
    from trader.store.repos.paper_risk import PaperRiskEvent
    from trader_domain.exec_journal import DispatchRecord
    from trader_domain.paper_ports import PaperSaved
    from trader_domain.risk_reservations import ReservationItem
    from trader_domain.risk_verdict import ApprovedOrderIntent

initial_inputs = system_cases.initial_inputs
__all__ = ["initial_inputs"]


@dataclass(frozen=True)
class _CompletedPrimary:
    key: DispatchKey
    ack_receipts: tuple[bytes, ...]
    saved: PaperSaved
    financial: bytes
    root: bytes
    machine: NativePaperMachineSnapshot
    debts: tuple[PaperPrimaryEffectDebt, ...]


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
    rows = tuple(
        row
        for engine in saved.transition.state.engines
        for row in engine.orders
        if row.request.dispatch_key == record.key
    )
    assert len(rows) == 1
    assert rows[0].request.envelope is None
    assert rows[0].status is OrderStatus.NEW
    assert rows[0].ready_ns > saved.transition.utc_ns
    actual = rows[0].request
    assert type(actual.key) is InstrumentKey
    assert type(actual.dispatch_key) is DispatchKey
    for name in OrderRequest.model_fields:
        if name != "envelope":
            assert type(getattr(actual, name)) is type(getattr(full, name))
            assert getattr(actual, name) == getattr(full, name)
    expected_json = loads_strict(full.model_dump_json().encode("ascii"))
    assert isinstance(expected_json, dict)
    expected_json["envelope"] = None
    assert loads_strict(actual.model_dump_json().encode("ascii")) == expected_json
    assert (
        saved.transition.input_digest
        == sha256(
            canonical_json(("SUBMIT_ORDER", origin["request_json"])).encode("ascii")
        ).hexdigest()
    )
    assert origin["record_json"] == canonical_bytes(record.body()).decode("ascii")


def _assert_completed_proof_state(
    actual: system_cases._ActualSettingChain, record: DispatchRecord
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
    events: tuple[tuple[str, PaperRiskEvent], ...],
    scalar: tuple[tuple[str, PaperRiskEvent, dict[str, Any]], ...],
    record: DispatchRecord,
    saved: PaperSaved,
) -> None:
    _assert_authoritative_core_projection(events, record, saved)
    _assert_completed_proof_state(actual, record)
    await _assert_original_writer_rejects_tampered_scalar(actual, scalar[-1][1], saved)


def _assert_real_economic_receipt_refusals(
    paper: PaperRepository, receipt: object
) -> tuple[str, str, str, str]:
    verify = PaperRepository.verify_economic_commit
    values = verify(paper, receipt)
    assert len(values) == 8
    assert type(receipt) is defining_store._NativeEconomicCommit
    prior, graph, source, prior_machine, machine = (
        values[1],
        values[2],
        values[3],
        values[4],
        values[5],
    )
    assert type(prior) is str
    assert type(graph) is str
    assert type(source) is NativePaperSourceV2
    assert type(prior_machine) is NativePaperMachineSnapshot
    assert type(machine) is NativePaperMachineSnapshot
    assert prior == graph == prior_machine.risk_digest == machine.risk_digest
    assert source.risk_publication_id == machine.publication_id
    assert prior_machine.publication_id != machine.publication_id
    publication = receipt.publication
    assert type(publication) is PaperRiskPublication
    assert verify(paper, receipt) == values
    return prior, prior_machine.publication_id, graph, machine.publication_id


@contextmanager
def _exercise_original_economic_identity_account(
    actual: system_cases._ActualSettingChain,
) -> Iterator[list[tuple[str, str, str, str]]]:
    original = NativePaperRiskRepository._account_economic_physical
    code = original.__code__
    tool = next(index for index in range(6) if sys.monitoring.get_tool(index) is None)
    seen: list[tuple[str, str, str, str]] = []
    case = actual.original.active.case

    def started(frame_code: CodeType, offset: int) -> None:
        del offset
        if frame_code is not code or seen:
            return
        completed = defining_store._ECONOMIC_COMMITS.get(case.paper)
        assert completed is not None
        assert len(completed) == 1
        receipt = next(iter(completed.values()))[1]
        # Actual original Store registry exists only AFTER the real transaction FULL.
        # Observe real committed coordinates without changing the receipt before accounting.
        seen.append(_assert_real_economic_receipt_refusals(case.paper, receipt))

    sys.monitoring.use_tool_id(tool, "actual-economic-graph-publication-identity")
    try:
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, started)
        sys.monitoring.set_local_events(tool, code, sys.monitoring.events.PY_START)
        yield seen
    finally:
        sys.monitoring.set_local_events(tool, code, 0)
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, None)
        sys.monitoring.free_tool_id(tool)
        assert sys.monitoring.get_tool(tool) is None


async def _complete_original_setting_with_identity_oracles(
    actual: system_cases._ActualSettingChain, deadline: int
) -> None:
    case = actual.original.active.case
    before = (case.owner._digest, case.owner.machine_snapshot().publication_id)
    with _exercise_original_economic_identity_account(actual) as seen:
        settings = await actual.coordinator.prepare(actual.original.intent, deadline_ns=deadline)
    assert settings.verdict is SettingsVerdict.READY
    assert len(seen) == 1
    graph0, _pub0, graph1, _pub1 = seen[0]
    assert graph0 == graph1 == before[0]
    await _assert_setting_graph_and_publication(actual, before, deadline)


async def _assert_setting_graph_and_publication(
    actual: system_cases._ActualSettingChain, before: tuple[str, str], deadline: int
) -> None:
    case = actual.original.active.case
    machine = case.owner.machine_snapshot()
    graph_before, publication_before = before
    assert case.owner._digest == graph_before
    assert machine.risk_digest == graph_before
    assert machine.publication_id != publication_before
    events = await actor_cases._actual_paper_risk_events(actual.original.active)
    assert machine.publication_id == events[-1][0]
    expected = case.owner.read(RiskBook.PAPER)
    assert expected is not None
    observed = await case.owner.capture_source_async(expected.stamp, deadline_ns=deadline)
    assert observed.risk_publication_id == machine.publication_id
    assert case.owner._digest == graph_before
    assert case.owner.machine_snapshot().risk_digest == graph_before
    assert case.owner.machine_snapshot().publication_id == machine.publication_id


@contextmanager
def _defer_zero_fill_primary_query(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Test-only fault: leave one genuine zero-fill ACK debt for a later receiver.

    This does not prove successful production delivery. The original method is restored
    before the receiver is used, and all other deliveries retain their original behavior.
    """
    original = defining_source.NativePaperFinancialSource._verify_protected_primary_delivery
    deferred: list[PaperPrimaryEffectDebt] = []

    async def verify(
        source: defining_source.NativePaperFinancialSource,
        completed: defining_source._PrimaryCompletion,
        key: DispatchKey,
        publication_id: str,
    ) -> None:
        received = completed.progress.pending
        event = None if received is None else received.event
        if (
            not deferred
            and isinstance(event, OrderEvent)
            and event.execution_type == "NEW"
            and event.status is OrderStatus.NEW
            and event.cumulative_quantity == 0
            and event.trade_id is None
        ):
            assert received is not None
            machine = completed.operation.binding.owners.repository.machine_snapshot()
            assert machine.publication_id == publication_id
            order = TypeAdapter(OrderRecord).validate_json(dict(machine.orders)[key], strict=True)
            assert order.state is OrderState.ACKED
            assert order.cumulative_quantity == 0
            debts = await source.primary_effect_debts(
                completed.operation.actor, deadline_ns=completed.deadline_ns
            )
            matching = tuple(
                debt
                for debt in debts
                if debt.publication_id == publication_id
                and debt.dispatch_key == key
                and debt.saved_sequence == received.saved.sequence
                and debt.event_ordinal == received.ordinal
            )
            assert len(matching) == 1
            assert any(effect.kind is EffectKind.VERIFY_ORDER for effect in matching[0].effects)
            assert all(effect.kind is not EffectKind.PROTECT_FILL for effect in matching[0].effects)
            deferred.append(matching[0])
            return
        await original(source, completed, key, publication_id)

    with monkeypatch.context() as patch:
        patch.setattr(
            defining_source.NativePaperFinancialSource, "_verify_protected_primary_delivery", verify
        )
        yield
    assert len(deferred) == 1, "the original zero-fill ACK query was not deferred"


async def _submit_primary_after_setting_as_production(
    actual: system_cases._ActualSettingChain,
) -> tuple[ExecutionReport, int]:
    """One separate functional submit, with the original production observation boundary."""
    original, case = actual.original, actual.original.active.case
    deadline = case.paper.owner.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
    latest: dict[str, object] = {}
    await actor_cases._observe_market_as_production(original, deadline, latest)
    with retry_observation(
        partial(actor_cases._observe_market_as_production, original, deadline, latest),
        before_tx1=partial(
            actor_cases._observe_market_unless_current_as_production,
            original,
            deadline,
            latest,
        ),
    ):
        replayed = await original.intake.evaluate(
            original.intent,
            actor_cases._ActualPaperOccupancy(actual.records).occupied(original.intent),
        )
        assert replayed.replayed
        await actor_cases._observe_market_as_production(original, deadline, latest)
        report = await actual.engine.submit(original.intent, deadline_ns=deadline)
    return report, deadline


def _assert_revoked_primary_reservation(item: ReservationItem, at_utc_ns: int) -> None:
    assert item.phase is ReservationPhase.EXPIRED
    assert item.expired_at_ns == at_utc_ns
    assert item.retained_units == 0
    assert item.binding is None
    assert not item.events
    assert not item.conflicts


def _assert_primary_reservation_lineage(
    actual: system_cases._ActualSettingChain,
    initial: ApprovedOrderIntent,
    record: DispatchRecord,
    order: OrderRecord,
) -> tuple[ReservationItem, ...]:
    """Only the committed successor holds units; its revoked predecessors remain history."""
    original, case = actual.original, actual.original.active.case
    ledger = case.owner._capture_root().books[RiskBook.PAPER].ledger
    items = tuple(
        item for item in ledger.items if item.spec.original.intent_id == record.key.intent_id
    )
    receipt = case.owner.lookup(EvaluationRequest(original.intent))
    assert receipt is not None
    assert receipt.answer.approval == initial
    lineage = [receipt]
    for _item in items:
        successor = case.owner.lookup(
            RecheckRequest(original.intent, lineage[-1].records[-1].record_hash)
        )
        if successor is None:
            break
        lineage.append(successor)
    approvals = tuple(row.answer.approval for row in lineage)
    assert all(row is not None and row.reservation_id is not None for row in approvals)
    identifiers = tuple(row.reservation_id for row in approvals if row is not None)
    assert len(set(identifiers)) == len(lineage)
    by_id = {item.spec.original.reservation_id: item for item in items}
    assert set(by_id) == set(identifiers)
    for prior, successor in pairwise(lineage):
        approval = prior.answer.approval
        assert approval is not None
        assert approval.reservation_id is not None
        _assert_revoked_primary_reservation(
            by_id[approval.reservation_id], successor.records[-1].at_utc_ns
        )
    latest = original.intake.latest(original.intent)
    assert latest is not None
    assert latest.answer == lineage[-1].answer
    current = lineage[-1].answer.approval
    assert current is not None
    assert current.reservation_id is not None
    active = by_id[current.reservation_id]
    assert active.phase is ReservationPhase.DISPATCHED
    assert active.expired_at_ns is None
    assert not active.conflicts
    assert active.binding is not None
    assert active.binding.client_order_id == record.client_id
    assert active.binding.book is record.scope.book
    assert active.binding.key == record.instrument
    assert active.binding.trade_ref == record.trade_id
    (held,) = reservation_views(ledger).views
    assert held.reservation_id == current.reservation_id
    assert held.dispatched
    assert held.quantity == current.quantity == order.quantity
    assert held.margin == active.spec.original.margin
    assert active.retained_units == Fraction(order.quantity)
    return (active,)


async def _actual_primary_scenario(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> _CompletedPrimary:
    async with (
        read_cases._active_case(initial_inputs, monkeypatch) as active,
        system_cases._actual_setting_chain(active, initial_inputs) as actual,
        system_cases._live_setting_peer(actual),
    ):
        original = actual.original
        case = active.case
        assert original.intent.origin is IntentOrigin.MANUAL
        deadline = case.paper.owner.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
        await actor_cases._observe_market_as_production(original, deadline)
        intake = await original.intake.evaluate(
            original.intent,
            actor_cases._ActualPaperOccupancy(actual.records).occupied(original.intent),
        )
        assert intake.answer is not None, ("BEFORE_PRIMARY_P4", intake.refusal)
        approval = intake.answer.approval
        assert approval is not None, ("BEFORE_PRIMARY_APPROVAL", intake.answer.verdict)
        approval.verify()
        await _complete_original_setting_with_identity_oracles(actual, deadline)
        before = await actor_cases._actual_paper_risk_events(active)
        report, deadline = await _submit_primary_after_setting_as_production(actual)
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
        await _assert_primary_authority_joins(actual, events, scalar, record, saved)
        assert scalar[-1][2]["transition_event_id"] == saved.event_id
        assert (
            scalar[-1][2]["transition_sha256"]
            == sha256(encode_transition(saved.transition)).hexdigest()
        )
        debts = await actual.records.pending_primary_effects(deadline_ns=deadline)
        assert debts == ()
        completions = await assert_ack_query_full(case.paper, key)
        assert tuple((row.publication_id, row.effects_json) for row in completions) == tuple(
            (event_id, origin["effects_json"])
            for event_id, _event, origin in scalar
            if loads_strict(origin["effects_json"].encode("ascii"))
        )
        reservations = _assert_primary_reservation_lineage(actual, approval, record, order)
        assert reservations[0].known_filled_units == order.cumulative_quantity
        machine = case.owner.machine_snapshot()
        assert not case.owner._works
        assert not case.paper._native_commits
        assert not case.paper._native_journal_sources
        assert case.owner._source.risk_publication_id == machine.publication_id, (
            "the genuine final PRIMARY observation must install its own post-FULL source"
        )
        await _assert_repeat_is_readonly(actual, deadline, machine, events, debts)
        assert history.financial is not None
        assert machine.risk_digest == case.owner._digest
        return _CompletedPrimary(
            key,
            tuple(receipt.to_bytes() for receipt in completions),
            saved,
            encode_financial(history.financial),
            encode_paper_root(case.owner._capture_root()),
            machine,
            debts,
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
        assert debts == completed.debts == ()
        completions = await assert_ack_query_full(case.paper, completed.key)
        assert tuple(receipt.to_bytes() for receipt in completions) == completed.ack_receipts
        assert not case.owner._works
        assert not case.paper._native_commits
        before_market = case.public_source._controller._repository._capture_root().market
        assert before_market is not None
        before_snapshot = before_market.observations.instruments[original_bootstrap.BTC].snapshot
        before_mark = before_snapshot.mark_received_mono_ns
        prior_quiet, prior_emitting = case.peer_quiet[0], case.peer_emitting[0]
        case.peer_quiet[0], case.peer_emitting[0] = False, True
        try:
            # Bootstrap paused synthetic mark DATA; this independent restore needs
            # a new genuine published reception, with the peer live through its read.
            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                while True:
                    market = case.public_source._controller._repository._capture_root().market
                    assert market is not None
                    snapshot = market.observations.instruments[original_bootstrap.BTC].snapshot
                    received = snapshot.mark_received_mono_ns
                    if received is not None and (before_mark is None or received > before_mark):
                        _mark, joined_received = original_bootstrap._actual_native_mark(
                            case.public_source
                        )
                        assert joined_received >= received
                        break
                    await asyncio.sleep(0.02)
                with pytest.raises(
                    NativePaperFinancialUnavailableError,
                    match=r"^PAPER_FINANCIAL_ENTRY_RESTORE_ADAPTER_UNAVAILABLE$",
                ):
                    await case.runtime.restore_initial_risk()
        finally:
            case.peer_quiet[0], case.peer_emitting[0] = prior_quiet, prior_emitting
        assert encode_paper_root(case.owner._capture_root()) == completed.root
        assert case.owner.machine_snapshot() is machine


def test_actual_manual_primary_new_receptions_publish_scalar_query_full_and_reopen(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    completed = asyncio.run(_actual_primary_scenario(initial_inputs, monkeypatch))
    with system_cases._same_actual_sqlite_store(initial_inputs) as reopened:
        asyncio.run(_assert_primary_reopen(reopened, monkeypatch, completed))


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


def test_model_replayed_fill_keeps_zero_delta_and_original_fill_guards() -> None:
    root, machine, record, order = _model_sent_prefix()
    evidence, origin = _model_received_scalar(
        machine, record, order, order.quantity, order.quantity, 0
    )
    missing = _primary_observed_data(origin)
    missing["fill_ids_json"] = "[]"
    with pytest.raises(InvalidCommit) as missing_fill:
        prepare_native_paper_observed(
            root,
            machine,
            record,
            evidence,
            canonical_bytes(missing).decode("ascii"),
            parent=machine.risk_digest,
        )
    assert missing_fill.value.args == ("PAPER_PRIMARY_ORIGINAL_NATIVE_FILL_FACTS_REQUIRED",)
    filled = prepare_native_paper_observed(
        root, machine, record, evidence, origin, parent=machine.risk_digest
    )
    assert filled.after is not None
    assert filled.step is not None
    filled_machine = replace(
        machine,
        publication_id="1" * 64,
        risk_digest=sha256(filled.step).hexdigest(),
        orders=(
            (
                record.key,
                canonical_bytes(
                    loads_strict(TypeAdapter(type(filled.order)).dump_json(filled.order))
                ).decode("ascii"),
            ),
        ),
    )
    repeated, repeated_origin = _model_received_scalar(
        filled_machine, record, filled.order, order.quantity, order.quantity, 1
    )
    with pytest.raises(InvalidCommit) as repeated_fill:
        prepare_native_paper_observed(
            filled.after,
            filled_machine,
            record,
            repeated,
            repeated_origin,
            parent=filled_machine.risk_digest,
        )
    assert repeated_fill.value.args == ("PAPER_PRIMARY_FILL_WITHOUT_ORIGINAL_DELTA",)
    replay = _primary_observed_data(repeated_origin)
    replay["fill_ids_json"] = "[]"
    settled = prepare_native_paper_observed(
        filled.after,
        filled_machine,
        record,
        repeated,
        canonical_bytes(replay).decode("ascii"),
        parent=filled_machine.risk_digest,
    )
    after = filled.after if settled.after is None else settled.after
    before_book, after_book = filled.after.books[RiskBook.PAPER], after.books[RiskBook.PAPER]
    assert settled.order.cumulative_quantity == filled.order.cumulative_quantity
    assert after_book.ledger.items[0].known_filled_units == Fraction(order.quantity)
    assert after_book.ledger.items[0].retained_units == before_book.ledger.items[0].retained_units
    assert after_book.cash_holds == before_book.cash_holds
    assert root.books[RiskBook.PAPER].ledger.items[0].known_filled_units == 0


async def _prepare_original_primary_for_source_error(
    actual: system_cases._ActualSettingChain,
) -> int:
    original = actual.original
    case = original.active.case
    deadline = case.paper.owner.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
    from tests.unit.service import test_native_paper_primary_effect_receiver as diagnostics  # noqa: PLC0415 -- Runtime-only reverse test dependency; existing diagnostic only.
    from tests.unit.service.test_native_paper_initial_state import physical_census  # noqa: PLC0415 -- Exact one-function fixture lease; original read-only helper.

    with diagnostics._original_preparation_timeline(
        case.paper.owner.clock.monotonic_ns, scope="E2_PREPARE_PRIMARY"
    ) as timeline:
        assert not case.owner._works
        assert await case.paper.owner.run(lambda writer: not writer.transaction_active)
        before = await physical_census(case)
        financial_before = case.owner._capture_root()
        await actor_cases._refresh_reads_as_production(original, deadline)
        timeline.mark("fresh_helper_return")
        assert not case.owner._works
        assert await case.paper.owner.run(lambda writer: not writer.transaction_active)
        assert await physical_census(case) == before
        financial_after = case.owner._capture_root()
        assert (
            financial_after.head,
            financial_after.books,
            financial_after.receipts,
            financial_after.contexts,
            financial_after.records,
        ) == (
            financial_before.head,
            financial_before.books,
            financial_before.receipts,
            financial_before.contexts,
            financial_before.records,
        )
        timeline.mark("conservation_return")
        await _observe_original_first_flat_market(actual, deadline)
        with (
            diagnostics._observe_original_evaluate_fault(
                timeline=timeline, expected=(original.risk, original.intent, case.owner)
            ),
            retry_observation(
                partial(actor_cases._observe_market_as_production, original, deadline)
            ),
        ):
            timeline.mark("before_intake")
            intake = await original.intake.evaluate(
                original.intent,
                actor_cases._ActualPaperOccupancy(actual.records).occupied(original.intent),
            )
            timeline.mark("intake_return")
        assert intake.answer is not None, ("BEFORE_PRIMARY_P4", intake.refusal)
        assert intake.answer.approval is not None, (
            "BEFORE_PRIMARY_APPROVAL",
            intake.answer.verdict,
        )
        intake.answer.approval.verify()
        await _complete_original_setting_with_identity_oracles(actual, deadline)
        return deadline


def test_genuine_primary_tx2_post_full_source_error_keeps_sent_and_retires_original_work(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A source-capture error cannot erase its genuine TX2 or invent a successful source."""
    initial_inputs = system_cases._functional_system_source_error_inputs(initial_inputs)

    async def scenario() -> None:
        async with (
            read_cases._active_case(initial_inputs, monkeypatch) as active,
            system_cases._actual_setting_chain(active, initial_inputs) as actual,
            system_cases._live_setting_peer(actual),
        ):
            await _prepare_original_primary_for_source_error(actual)
            with system_cases._fail_actual_post_full_source(active.case, "journal") as observed:
                with pytest.raises(system_cases._PostFullSourceError) as caught:
                    await _submit_primary_after_setting_as_production(actual)
                await system_cases._assert_failed_full_retirement(observed, caught.value)
            key = DispatchKey(actual.original.intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)
            machine = active.case.owner.machine_snapshot()
            assert dict(machine.dispatch_states)[key] == "SENT"
            order = TypeAdapter(OrderRecord).validate_json(dict(machine.orders)[key], strict=True)
            assert order.state is OrderState.SENT
            assert order.cumulative_quantity == 0
            events = await actor_cases._actual_paper_risk_events(active)
            assert machine.publication_id == events[-1][0]
            last = events[-1][1]
            assert last.operation == "JOURNAL"
            assert last.order_evidence_json is not None
            evidence = TypeAdapter(LocalEvidence).validate_json(
                last.order_evidence_json, strict=True
            )
            assert evidence.action is LocalAction.TX2_COMMITTED

    asyncio.run(scenario())


async def _exercise_primary_reception_source_error(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    completed: list[system_cases._PostFullSourceObservation],
) -> None:
    async with (
        read_cases._active_case(initial_inputs, monkeypatch) as active,
        system_cases._actual_setting_chain(active, initial_inputs) as actual,
        system_cases._live_setting_peer(actual),
    ):
        await _prepare_original_primary_for_source_error(actual)
        _origin, binding = defining_source._economic_bound(active.case.financial)
        economic = binding.economic
        assert economic is not None
        with system_cases._fail_actual_post_full_source(
            active.case, "primary_observed"
        ) as observed:
            # Dispatch classifies the uncertain write as INDETERMINATE; its subsequent
            # settlement read refuses the closed runtime. The exact original source
            # error remains in runtime/economic custody, not the public wrapper.
            with pytest.raises(RuntimeError, match=r"^PAPER_RUNTIME_LIFETIME_CHANGED$"):
                await _submit_primary_after_setting_as_production(actual)
            assert active.case.runtime._failure is observed.error
            assert economic.failures[-1] is observed.error
            await system_cases._assert_failed_full_retirement(observed, observed.error)
        key = DispatchKey(actual.original.intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)
        machine = active.case.owner.machine_snapshot()
        assert dict(machine.dispatch_states)[key] == "SENT"
        order = TypeAdapter(OrderRecord).validate_json(dict(machine.orders)[key], strict=True)
        assert order.state is OrderState.ACKED
        assert order.cumulative_quantity == 0
        assert len(economic.operations) == 1
        operation = next(iter(economic.operations.values()))
        assert type(operation) is defining_source._EconomicOperation
        completion = operation.phase.primary
        assert completion is not None
        assert completion.progress.pending is not None
        assert completion.progress.finished is False
        assert economic.primary_results[id(operation)] is completion
        assert economic.failures[-1] is observed.error
        assert economic.issued[id(operation)][0] is operation
        events = await actor_cases._actual_paper_risk_events(active)
        assert machine.publication_id == events[-1][0]
        assert events[-1][1].plan_origin_json is not None
        origin = _primary_observed_data(events[-1][1].plan_origin_json)
        assert origin["dispatch_json"] == dict(machine.dispatches)[key]
        completed.append(observed)


def test_genuine_primary_reception_source_error_keeps_committed_order_and_cursor_debt(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Native work retires; the SAME failed economic cursor remains honest debt."""
    initial_inputs = system_cases._functional_system_source_error_inputs(initial_inputs)
    completed: list[system_cases._PostFullSourceObservation] = []
    with pytest.raises(
        NativePaperFinancialUnavailableError, match=r"^PAPER_ECONOMIC_UNRETIRED_OPERATION_DEBT$"
    ):
        asyncio.run(
            _exercise_primary_reception_source_error(initial_inputs, monkeypatch, completed)
        )
    assert len(completed) == 1
    assert completed[0].accounted == completed[0].retired == 1


async def _observe_original_first_flat_market(
    actual: system_cases._ActualSettingChain, deadline_ns: int
) -> None:
    """A real financial MARKET publication, before the original first admission."""
    case = actual.original.active.case
    source = case.financial
    venue = actual.original.plans._owned().venue
    before = venue._saved
    machine = case.owner.machine_snapshot()
    assert before is not None
    assert not machine.orders
    assert not machine.dispatches
    assert not machine.dispatch_states
    saved = await source.observe_flat_market(case.runtime, deadline_ns=deadline_ns)
    assert saved is venue._saved
    assert saved.transition.operation == "MARKET"
    assert saved.revision == before.revision + 1
    assert saved.transition.expected_revision == before.revision
    assert saved.transition.utc_ns >= before.transition.utc_ns
    installed = case.owner.machine_snapshot()
    assert installed.publication_id != machine.publication_id
    assert installed.orders == machine.orders
    assert installed.dispatches == machine.dispatches
    assert installed.dispatch_states == machine.dispatch_states
    assert not case.owner._works
    assert not venue._lock.locked()
    _origin, binding = defining_source._economic_bound(source)
    assert binding.economic is not None
    assert not binding.economic.market_pending
    assert not binding.economic.operations
    assert not binding.economic.issued
    assert not binding.economic.failures


async def _observe_again_as_production(
    actual: system_cases._ActualSettingChain, deadline_ns: int
) -> None:
    """FRESH-FACTS-AT-RECHECK-20261121, as NativePaperExecution._submit: a Stale increase
    commit decides again only after a fresh production observation (its retry hook).

    Production's collector also refreshes the funding, the 24h statistics and the depth at
    every collection; this chain's test DATA port (_NativeHubReads) cannot refresh itself, so
    the same refresh runs here, first, exactly as this preparation's first observation did.
    Measured DIAG-PATHNEXT-56c4cca0-B/3bc54c61-B: without it the retry's funding read saw a
    mark received 3889-4155 ms earlier (max 3000 ms) and the collection failed."""
    from tests.unit.service import test_native_paper_primary_effect_receiver as diagnostics  # noqa: PLC0415 -- Runtime-only reverse test dependency; existing helpers only.

    original = actual.original
    case = original.active.case
    await diagnostics._fresh_actual_manual_funding(actual, case)
    collector = original.risk._source
    assert type(collector) is RiskCollector
    reads = collector._venues[VenueId.BINANCE].funding
    assert type(reads) is actor_cases._NativeHubReads
    await actor_cases._refresh_actual_manual_depth(reads, original.intent.instrument_key)
    await _observe_original_first_flat_market(actual, deadline_ns)


def test_financial_wire_literals_are_independently_pinned() -> None:
    """Keep financial fixture and verdict oracles independent of subject constants."""
    assert RiskBook.PAPER.value == "PAPER"
