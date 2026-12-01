"""Closed native PAPER inputs; these controls grant no installed issuer authority."""

from dataclasses import replace
from hashlib import sha256
from types import MappingProxyType

import pytest
from pydantic import TypeAdapter, ValidationError

from tests.unit.execution.test_journal_model import make_record
from tests.unit.risk.engine_support import entry_case, on_book
from tests.unit.risk.test_memory_store import _case, _repo
from tests.unit.risk.test_paper_native_context import (
    anchors,
    native_context,
    paper_native_case,
    pending_native_source,
)
from tests.unit.risk.test_paper_native_inputs import native_source
from trader.risk.cash import opening_cash_requirement_from_context
from trader.risk.memory_store import (
    AdmissionStamp,
    Committed,
    ContextBinding,
    EvaluationRequest,
    InvalidCommit,
    PreparedDecision,
    _Book,
    _Root,
)
from trader.risk.native_paper import (
    PaperRiskGraph,
    decode_paper_root,
    decode_paper_step,
    encode_native_paper_genesis,
    encode_paper_root,
    encode_paper_step,
    prepare_native_paper_decision,
    prepare_native_paper_expiry,
    replay_paper_step,
)
from trader.risk.reservations import reservation_spec_from_context
from trader.store.audit_db import AuditIntegrityError
from trader.store.repos.paper_risk import PaperRiskEvent, _next_machine, _PaperMachineState
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.exchange_models import OrderKind
from trader_domain.exec_ids import BookLetter, ClientIdRole, DispatchPurpose, client_id
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_machine import (
    LocalAction,
    LocalEvidence,
    OrderRecord,
    OrderState,
    apply_evidence,
)
from trader_domain.paper_financial import encode_financial, native_paper_projection
from trader_domain.risk_ceilings import (
    native_guard_from_record,
    native_guard_record,
    native_paper_guard_facts,
)
from trader_domain.risk_inputs import NativePaperRecheckData, NativePaperSourceV2, RiskInputs
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_records import plain_object
from trader_domain.risk_reservations import (
    ReservationLedger,
    empty_ledger,
    expire,
    reservation_views,
    reserve,
    revoke,
)
from trader_domain.risk_state import RiskState, StateStatus, establish_restored
from trader_domain.risk_verify import _guard_snapshot_sha256
from trader_domain.venue_models import VenueScope


def _source() -> NativePaperSourceV2:
    economic = native_source()
    ledger = native_paper_projection(economic).reservation_ledger
    raw = canonical_bytes(loads_strict(TypeAdapter(ReservationLedger).dump_json(ledger)))
    return NativePaperSourceV2(
        version=2,
        economic_source=economic,
        economic_event_id="a" * 64,
        economic_audit_sequence=1,
        risk_publication_id="b" * 64,
        risk_revision=0,
        risk_audit_head="0" * 64,
        risk_ledger_json=raw.decode("ascii"),
    )


def test_combined_source_preserves_economic_bytes_money_time_and_original_guard() -> None:
    source = _source()
    old = native_paper_projection(source.economic_source)
    combined = native_paper_projection(source)
    assert encode_financial(combined.cut) == encode_financial(old.cut)
    assert combined.cut.inputs.utc_ns == old.cut.inputs.utc_ns
    assert combined.reference_equity == old.reference_equity
    assert combined.reservation_ledger == old.reservation_ledger
    for actual, original in zip(combined.accounts, old.accounts, strict=True):
        assert actual.model_copy(update={"source_sha256": original.source_sha256}) == original
        assert actual.source_sha256 == source.sha256
    old_guard = native_paper_guard_facts(source.economic_source, None)
    guard = native_paper_guard_facts(source, None)
    assert guard.headroom_total_usd == old_guard.headroom_total_usd
    assert guard.headroom_fast_total_usd == old_guard.headroom_fast_total_usd
    assert guard.as_of_ns == old_guard.as_of_ns
    assert native_guard_record(old_guard)["version"] == 1
    record = native_guard_record(guard)
    assert record["version"] == 2
    assert native_guard_record(native_guard_from_record(record)) == record
    assert NativePaperSourceV2.model_validate_json(source.model_dump_json(), strict=True) == source


@pytest.mark.parametrize("changed", [True, "2", 1, 3])
def test_combined_source_refuses_nonliteral_version(changed: object) -> None:
    body = _source().model_dump()
    body["version"] = changed
    with pytest.raises(ValidationError):
        NativePaperSourceV2.model_validate(body, strict=True)


def test_combined_source_refuses_normalized_or_foreign_original_ledger() -> None:
    source = _source()
    body = source.model_dump()
    body["risk_ledger_json"] = source.risk_ledger_json + " "
    with pytest.raises(ValidationError):
        NativePaperSourceV2.model_validate(body, strict=True)
    ledger = replace(source.reservation_ledger, book=RiskBook.LIVE)
    body["risk_ledger_json"] = canonical_bytes(
        loads_strict(TypeAdapter(ReservationLedger).dump_json(ledger))
    ).decode("ascii")
    with pytest.raises(ValidationError):
        NativePaperSourceV2.model_validate(body, strict=True)


def test_native_paper_root_does_not_adopt_original_memory_owner() -> None:
    repository = _repo(_case())
    original = repository._capture_root()
    with pytest.raises(InvalidCommit):
        encode_paper_root(original)
    assert repository._capture_root() is original


def test_combined_event_rejects_unknown_effects_and_changed_risk_bytes() -> None:
    raw = canonical_bytes({"public": "DATA"})
    event = PaperRiskEvent(
        format="trader.paper-risk-publication.v2",
        operation="GENESIS",
        parent_publication_id=None,
        policy_sha256="a" * 64,
        economic_event_id="b" * 64,
        economic_audit_sequence=1,
        economic_cut_sha256="c" * 64,
        risk_codec="ROOT",
        risk_json=raw.decode("ascii"),
        risk_payload_sha256=sha256(raw).hexdigest(),
        risk_audit_sequences=(),
        dispatch_previous_sha256=None,
        dispatch_json=None,
        order_previous_sha256=None,
        order_json=None,
        order_evidence_json=None,
        plan_origin_json=None,
        effects={},
    )
    assert PaperRiskEvent.from_bytes(event.to_bytes()) == event
    changed = event.model_dump(mode="json")
    changed["risk_json"] = '{"public":"CHANGED"}'
    with pytest.raises(ValidationError, match="PAPER_RISK_PAYLOAD_HASH_CHANGED"):
        PaperRiskEvent.from_bytes(canonical_bytes(changed))
    changed = event.model_dump(mode="json")
    changed["effects"] = {"unexpected": "DATA"}
    with pytest.raises(ValidationError, match="effects"):
        PaperRiskEvent.from_bytes(canonical_bytes(changed))
    assert event.effects == {}
    assert PaperRiskEvent.from_bytes(event.to_bytes()) == event


def test_coincident_roots_replay_original_entry_and_cash_math_without_revaluation() -> None:
    source = _source()
    original_case = paper_native_case(source.economic_source)
    projection = native_paper_projection(source)
    inputs = original_case[1].model_copy(
        update={"native_paper": source, "accounts": projection.accounts}
    )
    inputs = RiskInputs.model_validate_json(canonical_bytes(plain_object(inputs)), strict=True)
    policy = replace(original_case[5], guard=native_paper_guard_facts(source, None))
    combined_case = (*original_case[:1], inputs, *original_case[2:5], policy)
    original = native_context(original_case)
    combined = native_context(combined_case)
    old_cash = opening_cash_requirement_from_context(original.to_bytes(), **anchors(original))
    new_cash = opening_cash_requirement_from_context(combined.to_bytes(), **anchors(combined))
    assert new_cash.reservation_spec == old_cash.reservation_spec
    assert new_cash.paying_pool == old_cash.paying_pool
    assert new_cash.native_amount == old_cash.native_amount
    assert new_cash.e_usd == old_cash.e_usd
    assert new_cash.v_usd == old_cash.v_usd
    assert new_cash.collateral_usd_price == old_cash.collateral_usd_price
    assert combined.context_hash != original.context_hash
    assert combined.payload.native_paper == source
    assert (
        combined.payload.decision.inputs.now_utc_ns == original.payload.decision.inputs.now_utc_ns
    )


def _publication_v2(**changes: object) -> PaperRiskEvent:
    raw = canonical_bytes({"public": "DATA"})
    values: dict[str, object] = {
        "format": "trader.paper-risk-publication.v2",
        "operation": "GENESIS",
        "parent_publication_id": None,
        "policy_sha256": "a" * 64,
        "economic_event_id": "b" * 64,
        "economic_audit_sequence": 1,
        "economic_cut_sha256": "c" * 64,
        "risk_codec": "ROOT",
        "risk_json": raw.decode("ascii"),
        "risk_payload_sha256": sha256(raw).hexdigest(),
        "risk_audit_sequences": (),
        "dispatch_previous_sha256": None,
        "dispatch_json": None,
        "effects": {},
        "order_previous_sha256": None,
        "order_json": None,
        "order_evidence_json": None,
        "plan_origin_json": None,
    }
    values.update(changes)
    return PaperRiskEvent.model_validate(values, strict=True)


def test_publication_v2_requires_exact_eighteen_fields_and_refuses_legacy_upgrade() -> None:
    value = _publication_v2()
    raw = value.to_bytes()
    assert PaperRiskEvent.from_bytes(raw) == value
    with pytest.raises(ValueError, match="PAPER_RISK_EVENT_CANONICAL_BYTES_REQUIRED"):
        PaperRiskEvent.from_bytes(raw + b"\n")
    document = loads_strict(raw)
    assert isinstance(document, dict)
    assert len(document) == 18
    assert document["order_json"] is None
    assert document["order_evidence_json"] is None
    assert document["plan_origin_json"] is None
    old = dict(document)
    old["format"] = "trader.paper-risk-publication.v1"
    for name in ("order_previous_sha256", "order_json", "order_evidence_json", "plan_origin_json"):
        del old[name]
    with pytest.raises(ValidationError):
        PaperRiskEvent.from_bytes(canonical_bytes(old))
    wrong_type = {**document, "economic_audit_sequence": "1"}
    with pytest.raises(ValidationError):
        PaperRiskEvent.from_bytes(canonical_bytes(wrong_type))
    wrong_hash = {**document, "risk_json": '{"public":"CHANGED"}'}
    with pytest.raises(ValidationError):
        PaperRiskEvent.from_bytes(canonical_bytes(wrong_hash))
    document["created_mono_ns"] = 1
    with pytest.raises(ValidationError):
        PaperRiskEvent.from_bytes(canonical_bytes(document))


def _paper_dispatch_record(
    *,
    purpose: DispatchPurpose = DispatchPurpose.PRIMARY,
    slice_number: int = 0,
    kind: OrderKind | None = OrderKind.ORDER,
) -> DispatchRecord:
    """Joint original DATA construction; an OWN-shaped ID never grants native authority."""
    template = make_record()
    scope = VenueScope(
        book=RiskBook.PAPER, venue_id=template.scope.venue_id, segment=template.scope.segment
    )
    key = replace(template.key, purpose=purpose, slice=slice_number)
    placement = client_id(key, ClientIdRole.ENT, BookLetter.PAPER, scope.segment, revision=0)
    return make_record(scope=scope, key=key, client_id=placement, kind=kind)


@pytest.mark.parametrize("slice_number", [0, 1, 7])
def test_every_primary_slice_requires_its_own_original_plan(slice_number: int) -> None:
    record = _paper_dispatch_record(slice_number=slice_number)
    with pytest.raises(ValidationError, match="PAPER_RISK_NEW_PRIMARY_ORIGIN_REQUIRED"):
        _publication_v2(
            operation="JOURNAL",
            parent_publication_id="d" * 64,
            risk_codec="UNCHANGED",
            risk_json=None,
            risk_payload_sha256=None,
            dispatch_json=canonical_bytes(record.body()).decode("ascii"),
        )


@pytest.mark.parametrize(
    "field", ["order_previous_sha256", "order_evidence_json", "plan_origin_json"]
)
def test_publication_does_not_accept_detached_order_metadata(field: str) -> None:
    value = "e" * 64 if field == "order_previous_sha256" else "{}"
    with pytest.raises(ValidationError):
        _publication_v2(**{field: value})


def _system_publication() -> tuple[DispatchRecord, PaperRiskEvent]:
    record = _paper_dispatch_record(purpose=DispatchPurpose.SETTING_LEVERAGE, kind=None)
    value = _publication_v2(
        operation="JOURNAL",
        parent_publication_id="d" * 64,
        risk_codec="UNCHANGED",
        risk_json=None,
        risk_payload_sha256=None,
        dispatch_json=canonical_bytes(record.body()).decode("ascii"),
    )
    return record, value


def _evidence_text(evidence: LocalEvidence) -> str:
    return canonical_bytes(loads_strict(TypeAdapter(LocalEvidence).dump_json(evidence))).decode(
        "ascii"
    )


def test_system_native_replay_keeps_sent_debt_and_refuses_never_sent_cleanup() -> None:
    record, first = _system_publication()
    created = _next_machine(first, _PaperMachineState())
    assert dict(created.dispatch_states)[record.key] == "CREATED"
    evidence = LocalEvidence(LocalAction.TX2_COMMITTED, 10, 20, 50)
    sent_event = PaperRiskEvent.model_validate(
        first.model_dump()
        | {
            "dispatch_previous_sha256": sha256(first.dispatch_json.encode("ascii")).hexdigest()
            if first.dispatch_json
            else None,
            "order_evidence_json": _evidence_text(evidence),
        },
        strict=True,
    )
    sent = _next_machine(sent_event, created)
    assert dict(sent.dispatch_states)[record.key] == "SENT"
    refused = PaperRiskEvent.model_validate(
        sent_event.model_dump()
        | {"order_evidence_json": _evidence_text(LocalEvidence(LocalAction.NOT_SENT, 30))},
        strict=True,
    )
    with pytest.raises(AuditIntegrityError, match="PAPER_NATIVE_O2_FROM_STATE_REFUSED"):
        _next_machine(refused, sent)
    assert dict(sent.dispatch_states)[record.key] == "SENT"
    assert created.orders == sent.orders == ()


def test_native_order_replay_uses_original_evidence_and_independent_predecessor() -> None:
    record, first = _system_publication()
    assert record.client_id is not None
    assert record.quantity is not None
    order = OrderRecord(
        record.scope,
        record.instrument,
        record.family,
        record.client_id,
        record.quantity,
        1_000_000_000,
        None,
        None,
        state=OrderState.CREATED,
    )
    order_text = canonical_bytes(loads_strict(TypeAdapter(OrderRecord).dump_json(order))).decode(
        "ascii"
    )
    seeded_event = PaperRiskEvent.model_validate(
        first.model_dump() | {"order_json": order_text}, strict=True
    )
    seeded = _next_machine(seeded_event, _PaperMachineState())
    evidence = LocalEvidence(LocalAction.TX2_COMMITTED, 10, 20, 50)
    successor, _ = apply_evidence(order, evidence)
    successor_text = canonical_bytes(
        loads_strict(TypeAdapter(OrderRecord).dump_json(successor))
    ).decode("ascii")
    changed = seeded_event.model_dump() | {
        "dispatch_previous_sha256": sha256(canonical_bytes(record.body())).hexdigest(),
        "order_previous_sha256": sha256(order_text.encode("ascii")).hexdigest(),
        "order_json": successor_text,
        "order_evidence_json": _evidence_text(evidence),
    }
    event = PaperRiskEvent.model_validate(changed, strict=True)
    actual = _next_machine(event, seeded)
    assert dict(actual.orders)[record.key] == successor_text
    assert successor.sent_mono_ns == 10
    assert successor.acceptance_horizon_mono_ns == 50
    changed["order_previous_sha256"] = "f" * 64
    stale = PaperRiskEvent.model_validate(changed, strict=True)
    with pytest.raises(AuditIntegrityError, match="PAPER_NATIVE_ORDER_PREDECESSOR_CHANGED"):
        _next_machine(stale, seeded)
    assert dict(seeded.orders)[record.key] == order_text


def _paper_graph_data() -> _Root:
    # Explicit pure graph DATA, never an installed repository/restoration producer.
    original = _repo(_case())._capture_root()
    supplied = paper_native_case()[3]
    state = RiskState.start(
        book=RiskBook.PAPER,
        scope=supplied.scope,
        equity=supplied.ledger.equity,
        durable=True,
        now_ns=supplied.last_observed_ns,
    )
    assert state.status is StateStatus.UNRESTORED
    book = _Book(0, (state,), empty_ledger(RiskBook.PAPER), (), None)
    return replace(original, books=MappingProxyType({RiskBook.PAPER: book}))


def test_paper_step_reuses_bounded_original_graph_and_preserves_source_time() -> None:
    before = _paper_graph_data()
    old = before.books[RiskBook.PAPER]
    after = replace(before, books=MappingProxyType({RiskBook.PAPER: replace(old, revision=1)}))
    parent = sha256(encode_paper_root(before)).hexdigest()
    raw = encode_paper_step(before, after, parent)
    step = decode_paper_step(raw)
    assert step.parent == parent
    assert step.records == ()
    assert step.receipts == ()
    assert step.states is None
    replayed = replay_paper_step(before, raw, parent)
    assert encode_paper_root(replayed) == encode_paper_root(after)
    assert replayed.clock is before.clock
    assert replayed.market is before.market
    assert replayed.records == before.records
    with pytest.raises(InvalidCommit, match="parent changed"):
        replay_paper_step(before, raw, "f" * 64)
    assert before.books[RiskBook.PAPER].revision == 0


def test_paper_step_refuses_live_or_virtual_graph_and_wrong_successor() -> None:
    live = _repo(on_book(entry_case(), RiskBook.LIVE))._capture_root()
    with pytest.raises(InvalidCommit, match="PAPER-only"):
        encode_paper_step(live, live, "a" * 64)
    before = _paper_graph_data()
    wrong_successor = replace(
        before,
        books=MappingProxyType({RiskBook.PAPER: replace(before.books[RiskBook.PAPER], revision=2)}),
    )
    with pytest.raises(InvalidCommit, match="successor"):
        encode_paper_step(before, wrong_successor, "a" * 64)
    with pytest.raises(InvalidCommit, match="parent digest"):
        encode_paper_step(before, before, "not-a-digest")


def test_original_graph_metadata_advances_only_the_checked_paper_step() -> None:
    before = _paper_graph_data()
    root_bytes = encode_paper_root(before)
    old = before.books[RiskBook.PAPER]
    after = replace(before, books=MappingProxyType({RiskBook.PAPER: replace(old, revision=1)}))
    graph = PaperRiskGraph(root_bytes)
    raw = encode_paper_step(before, after, graph.digest)
    prepared = graph.prepare(raw)
    assert graph.revision == 0
    assert graph.snapshot() == root_bytes
    assert graph.ledger() == old.ledger
    graph.commit(prepared, raw)
    assert graph.revision == 1
    assert graph.snapshot() == encode_paper_root(after)
    assert graph.digest == sha256(raw).hexdigest()
    with pytest.raises(InvalidCommit, match="parent changed"):
        graph.prepare(raw)
    assert graph.revision == 1


def _recheck_data() -> tuple[NativePaperSourceV2, NativePaperRecheckData]:
    source = _source()
    case = paper_native_case(source.economic_source)
    context = native_context(case)
    prior = context.replay(**anchors(context)).answer
    spec = reservation_spec_from_context(context.to_bytes(), **anchors(context))
    ledger = reserve(empty_ledger(RiskBook.PAPER), spec).ledger
    source = NativePaperSourceV2.model_validate(
        source.model_dump()
        | {
            "risk_revision": 1,
            "risk_audit_head": context.cited_record().record_hash,
            "risk_ledger_json": canonical_bytes(
                loads_strict(TypeAdapter(ReservationLedger).dump_json(ledger))
            ).decode("ascii"),
        },
        strict=True,
    )
    view = NativePaperRecheckData(
        prior_answer_json=canonical_bytes(
            loads_strict(TypeAdapter(GateAnswer).dump_json(prior))
        ).decode("ascii"),
        prior_record_json=context.cited_record().to_json(),
        evaluation_utc_ns=case[1].now_utc_ns,
    )
    return source, view


def test_explicit_recheck_preserves_current_root_and_original_expired_retry() -> None:
    base, view = _recheck_data()
    old_bytes = canonical_bytes(base.model_dump(mode="json"))
    assert "recheck" not in base.model_dump()
    assert (
        NativePaperSourceV2.model_validate(
            base.model_dump() | {"recheck": None}, strict=True
        ).sha256
        == base.sha256
    )
    combined = NativePaperSourceV2.model_validate(
        base.model_dump() | {"recheck": view}, strict=True
    )
    approval = view.prior_answer.approval
    assert approval is not None
    assert approval.reservation_id is not None
    original = base.reservation_ledger
    expected = revoke(original, approval.reservation_id, view.evaluation_utc_ns)
    assert combined.reservation_ledger == original
    assert combined.risk_ledger_json == base.risk_ledger_json
    assert combined.evaluation_ledger == expected.ledger
    assert expected.changed
    assert not expected.duplicate
    assert combined.economic_source == base.economic_source
    assert canonical_bytes(base.model_dump(mode="json")) == old_bytes
    expired = NativePaperSourceV2.model_validate(
        base.model_dump()
        | {
            "risk_revision": 2,
            "risk_ledger_json": canonical_bytes(
                loads_strict(TypeAdapter(ReservationLedger).dump_json(expected.ledger))
            ).decode("ascii"),
            "recheck": view,
        },
        strict=True,
    )
    duplicate = revoke(expired.reservation_ledger, approval.reservation_id, view.evaluation_utc_ns)
    assert duplicate.duplicate
    assert not duplicate.changed
    assert expired.evaluation_ledger == expired.reservation_ledger


@pytest.mark.parametrize("unknown", [False, True])
def test_recheck_does_not_release_dispatched_or_unknown_original_work(unknown: bool) -> None:
    economic, _retained, context = pending_native_source(unknown=unknown)
    ledger = native_paper_projection(economic).reservation_ledger
    prior = context.replay(**anchors(context)).answer
    view = NativePaperRecheckData(
        prior_answer_json=canonical_bytes(
            loads_strict(TypeAdapter(GateAnswer).dump_json(prior))
        ).decode("ascii"),
        prior_record_json=context.cited_record().to_json(),
        evaluation_utc_ns=context.payload.decision.inputs.now_utc_ns,
    )
    base = _source().model_dump() | {
        "economic_source": economic,
        "risk_ledger_json": canonical_bytes(
            loads_strict(TypeAdapter(ReservationLedger).dump_json(ledger))
        ).decode("ascii"),
        "recheck": view,
    }
    with pytest.raises(ValidationError, match="never-dispatched"):
        NativePaperSourceV2.model_validate(base, strict=True)
    assert ledger == native_paper_projection(economic).reservation_ledger


def test_recheck_original_seal_is_checked_and_cannot_be_an_exclusion_flag() -> None:
    base, view = _recheck_data()
    altered = loads_strict(view.prior_answer_json.encode("ascii"))
    assert isinstance(altered, dict)
    approval = altered["approval"]
    assert isinstance(approval, dict)
    approval["approval_hash"] = "f" * 64
    with pytest.raises(ValidationError):
        NativePaperRecheckData.model_validate(
            view.model_dump()
            | {
                "prior_answer_json": canonical_bytes(altered).decode("ascii"),
            },
            strict=True,
        )
    with pytest.raises(ValidationError):
        NativePaperRecheckData.model_validate(
            view.model_dump() | {"excluded_id": "caller-data"}, strict=True
        )
    assert "recheck" not in base.model_dump()


def _native_decision_calculation_data() -> tuple[_Root, PreparedDecision, NativePaperSourceV2]:
    """Pure DATA, not a native owner or a durable prepared-entry lease."""
    before = _paper_graph_data()
    initial = before.books[RiskBook.PAPER].states[0]
    # Original transition with declared clean-reconciliation DATA ONLY. This is
    # not an installed native owner or a production S9/restoration receipt.
    restored = establish_restored(
        initial,
        ledger=initial.ledger,
        day=initial.day,
        now_ns=initial.last_observed_ns,
        reconciled=True,
    ).state
    before = replace(
        before,
        books=MappingProxyType(
            {RiskBook.PAPER: replace(before.books[RiskBook.PAPER], states=(restored,))}
        ),
    )
    source = _source()
    supplied = paper_native_case(source.economic_source)
    projection = native_paper_projection(source)
    inputs = RiskInputs.model_validate(
        supplied[1].model_dump()
        | {
            "native_paper": source,
            "accounts": projection.accounts,
            "reservations": reservation_views(projection.reservation_ledger).views,
        },
        strict=True,
    )
    guard = native_paper_guard_facts(source, None)
    original_origin = supplied[5].guard_origin
    assert original_origin is not None
    assert original_origin.virtual_account_hash == guard.virtual_account_hash
    policy = replace(supplied[5], guard=guard)
    context = native_context((supplied[0], inputs, supplied[2], restored, supplied[4], policy))
    answer = context.replay(**anchors(context)).answer
    record = context.cited_record()
    spec = reservation_spec_from_context(context.to_bytes(), **anchors(context))
    ledger = reserve(before.books[RiskBook.PAPER].ledger, spec).ledger
    unit = PreparedDecision(
        EvaluationRequest(supplied[0]),
        AdmissionStamp(RiskBook.PAPER, 0, before.head),
        answer,
        (),
        (record,),
        ContextBinding(
            context.to_bytes(),
            context.context_hash,
            context.payload.release_sha256,
            record.record_hash,
        ),
        spec,
        ledger,
    )
    return before, unit, source


def test_native_paper_calculation_uses_original_context_cash_and_bounded_step_only() -> None:
    before, unit, source = _native_decision_calculation_data()
    parent = sha256(encode_paper_root(before)).hexdigest()
    calculated = prepare_native_paper_decision(before, unit, source, parent=parent)
    assert calculated.before is before
    assert isinstance(calculated.result, Committed)
    assert calculated.after is not None
    assert calculated.step is not None
    assert before.books[RiskBook.PAPER].revision == 0
    assert calculated.after.books[RiskBook.PAPER].revision == 1
    assert calculated.result.receipt.cash is not None
    assert calculated.result.receipt.context is not None
    assert calculated.result.receipt.answer == unit.answer
    replayed = replay_paper_step(before, calculated.step, parent)
    assert encode_paper_root(replayed) == encode_paper_root(calculated.after)
    assert replayed.clock is before.clock
    assert replayed.market is before.market


@pytest.mark.parametrize("changed", ["revision", "head", "book", "memory"])
def test_native_paper_calculation_refuses_foreign_root_or_current_source(changed: str) -> None:
    before, unit, source = _native_decision_calculation_data()
    if changed == "revision":
        source = NativePaperSourceV2.model_validate(
            source.model_dump() | {"risk_revision": 1}, strict=True
        )
    elif changed == "head":
        source = NativePaperSourceV2.model_validate(
            source.model_dump() | {"risk_audit_head": "f" * 64}, strict=True
        )
    elif changed == "book":
        unit = replace(unit, expected=replace(unit.expected, book=RiskBook.LIVE))
    else:
        before = _repo(_case())._capture_root()
    with pytest.raises(InvalidCommit):
        prepare_native_paper_decision(before, unit, source, parent="a" * 64)


def test_independent_guard_hash_preserves_source1_and_matches_explicit_source2() -> None:
    source = _source()
    for actual in (source.economic_source, source):
        guard = native_paper_guard_facts(actual, None)
        record = native_guard_record(guard)
        assert record["version"] == actual.version
        assert _guard_snapshot_sha256(guard) == sha256(canonical_bytes(record)).hexdigest()
    old = native_paper_guard_facts(source.economic_source, None)
    expected = {"version": 1, "source": source.economic_source.model_dump(), "canary": None}
    assert _guard_snapshot_sha256(old) == sha256(canonical_bytes(expected)).hexdigest()


def test_native_genesis_uses_original_gr1_capital_and_stays_unrestored() -> None:
    source = native_source()
    original = source.model_dump_json()
    projection = native_paper_projection(source)
    raw = encode_native_paper_genesis(source)
    root = decode_paper_root(raw)
    book = root.financial.books[0]
    assert book.book is RiskBook.PAPER
    assert book.revision == 0
    assert book.ledger == projection.cut.inputs.reservation_ledger
    assert root.financial.records == ()
    assert root.financial.receipts == ()
    assert root.financial.contexts == ()
    assert all(state.durable and state.status is StateStatus.UNRESTORED for state in book.states)
    assert all(state.last_observed_ns == projection.cut.inputs.utc_ns for state in book.states)
    assert len(book.states) == len({row.venue for row in projection.policy.pools}) + 1
    assert source.model_dump_json() == original


@pytest.mark.parametrize("unknown", [False, True])
def test_native_genesis_never_reconstructs_original_pending_or_unknown_work(unknown: bool) -> None:
    source, _retained, _context = pending_native_source(unknown=unknown)
    before = source.model_dump_json()
    with pytest.raises(InvalidCommit, match="existing financial work"):
        encode_native_paper_genesis(source)
    assert source.model_dump_json() == before


def test_native_expiry_reuses_original_transition_without_new_decision_records() -> None:
    before, unit, source = _native_decision_calculation_data()
    calculated = prepare_native_paper_decision(
        before, unit, source, parent=sha256(encode_paper_root(before)).hexdigest()
    )
    base = calculated.after
    assert base is not None
    now = 2**62
    expected = expire(base.books[RiskBook.PAPER].ledger, now)
    assert expected.changed
    parent = sha256(encode_paper_root(base)).hexdigest()
    expiry = prepare_native_paper_expiry(base, now, parent=parent)
    assert expiry.result is not None
    assert expiry.after is not None
    assert expiry.step is not None
    assert expiry.result.ledger == expected.ledger
    assert expiry.after.books[RiskBook.PAPER].revision == base.books[RiskBook.PAPER].revision + 1
    assert expiry.after.records is base.records
    assert expiry.after.head == base.head
    assert expiry.after.receipts is base.receipts
    assert expiry.after.contexts is base.contexts
    assert expiry.after.clock is base.clock
    assert expiry.after.market is base.market
    replayed = replay_paper_step(base, expiry.step, parent)
    assert encode_paper_root(replayed) == encode_paper_root(expiry.after)
    duplicate = prepare_native_paper_expiry(
        expiry.after, now, parent=sha256(expiry.step).hexdigest()
    )
    assert duplicate.after is None
    assert duplicate.result is None
    assert duplicate.step is None


@pytest.mark.parametrize("unknown", [False, True])
def test_native_expiry_keeps_original_dispatched_and_unknown_holds(unknown: bool) -> None:
    economic, _retained, _context = pending_native_source(unknown=unknown)
    ledger = native_paper_projection(economic).reservation_ledger
    base = _paper_graph_data()
    base = replace(
        base,
        books=MappingProxyType(
            {RiskBook.PAPER: replace(base.books[RiskBook.PAPER], ledger=ledger)}
        ),
    )
    result = prepare_native_paper_expiry(base, 2**62, parent="a" * 64)
    assert result.before is base
    assert result.after is None
    assert result.result is None
    assert result.step is None
    assert base.books[RiskBook.PAPER].ledger is ledger
    assert expire(ledger, 2**62).ledger == ledger


def test_financial_wire_literals_are_independently_pinned() -> None:
    """Keep financial fixture and verdict oracles independent of subject constants."""
    assert RiskBook.PAPER.value == "PAPER"
