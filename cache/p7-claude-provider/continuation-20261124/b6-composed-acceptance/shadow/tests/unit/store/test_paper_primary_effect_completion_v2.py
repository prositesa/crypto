"""R6 V2 pure DATA/business-math controls; no SQL, Writer, Source or debt ACK.

Original E2/H1 and native VenueCore computations produce the model records below.
The surrounding outbox/Saved/audit coordinates are explicitly MODEL DATA, never
an authentic verified index, durability, operating readiness or phase acceptance.
PROTECT_FILL remains unavailable until the original same-FULL checker is wired.
"""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from hashlib import sha256
from typing import TYPE_CHECKING, Any

import pytest
from pydantic import TypeAdapter, ValidationError

from tests.unit.execution.oms_normal_inputs import stream_event
from tests.unit.risk.test_paper_native_inputs import native_source
from tests.unit.service.test_native_paper_primary_observed import _model_sent_prefix
from tests.unit.store.test_paper_primary_effect_completion import _canceled, _observe, _partial
from trader.risk.memory_store import InvalidCommit
from trader.risk.native_paper import prepare_native_paper_query
from trader.store.audit_db import AuditIntegrityError
from trader.store.repos import paper_risk as defining
from trader.store.repos.events import OutboxEvent
from trader.store.repos.paper_risk import (
    PAPER_PRIMARY_EFFECT_COMPLETION_V2_KIND,
    PAPER_RISK_EVENT_KIND,
    PaperPrimaryEffectCompletion,
    PaperPrimaryEffectCompletionV2,
    PaperPrimaryEffectRefusedError,
    PaperRiskEvent,
    VerifiedPrimaryQuery,
    check_primary_effect_completion_v2,
    derive_primary_effect_completion,
    derive_primary_effect_completion_v2,
    primary_effect_debt,
)
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import ManualClock
from trader_domain.exchange_models import OrderStatus, TimeInForce
from trader_domain.exec_journal import note_payload
from trader_domain.exec_machine import (
    EffectKind,
    EvidenceSource,
    OrderEffect,
    OrderEvidence,
    OrderRecord,
    OrderState,
    PendingOp,
    apply_evidence,
)
from trader_domain.outcomes import classify_read_outcome
from trader_domain.paper_financial import decode_financial
from trader_domain.paper_ports import (
    PaperEngineRecord,
    PaperIntentContext,
    PaperSaved,
    PaperState,
    PaperTransition,
    encode_transition,
    native_facts,
    project_order,
)
from trader_domain.risk_intent import OrderKind, RiskBook
from trader_domain.risk_records import plain_object
from trader_domain.venue_core import VenueCore
from trader_domain.venue_models import OrderRequest, RespType, StpMode, VenueResult

if TYPE_CHECKING:
    from trader.risk.memory_store import _Root
    from trader.risk.native_paper import NativePaperMachineSnapshot
    from trader_domain.exec_journal import DispatchRecord
    from trader_domain.venue_models import VenueOrder

    type Model = tuple[_Root, NativePaperMachineSnapshot, DispatchRecord, OrderRecord]

_OWNER = ("PAPER_PRIMARY_EFFECT_COMPLETION_V2", "PAPER", "paper.risk", "paper.db", "SYSTEM", None)


def _row(value: PaperRiskEvent, sequence: int, *, event_id: str | None = None) -> OutboxEvent:
    return OutboxEvent(
        sequence,
        f"{sequence:064x}" if event_id is None else event_id,
        PAPER_RISK_EVENT_KIND,
        plain_object(loads_strict(value.to_bytes())),
        sequence + 100,
    )


def _order_json(order: OrderRecord) -> str:
    return canonical_bytes(loads_strict(TypeAdapter(OrderRecord).dump_json(order))).decode("ascii")


def _next_model(model: Model, calculation: Any, publication_id: str) -> Model:
    root, machine, record, _previous = model
    machine = replace(
        machine,
        publication_id=publication_id,
        risk_digest=machine.risk_digest
        if calculation.step is None
        else sha256(calculation.step).hexdigest(),
        orders=((record.key, _order_json(calculation.order)),),
    )
    return (
        root if calculation.after is None else calculation.after,
        machine,
        record,
        calculation.order,
    )


def _native_saved(model: Model, *, canceled: bool) -> tuple[PaperSaved, VenueOrder]:
    """Original pure VenueCore -> full transition -> original projection; MODEL coords."""
    record = model[2]
    assert record.client_id is not None
    assert record.quantity is not None
    assert record.side is not None
    cut = decode_financial(native_source().cut_json.encode("ascii"))
    template = cut.states[0]
    original = template.engines[0]
    profile = original.profile
    assert profile.key == record.instrument
    assert profile.capabilities.scope == record.scope
    clock = ManualClock(cut.inputs.utc_ns)
    engine = VenueCore(
        profile,
        clock,
        wallet=original.wallet,
        isolated_collateral=original.collateral,
        leverage=original.leverage,
    )
    request_data = OrderRequest(
        scope=record.scope,
        key=record.instrument,
        dispatch_key=record.key,
        envelope=None,
        client_id=record.client_id,
        side=record.side,
        stp=StpMode.NONE,
        resp_type=RespType.RESULT,
        order_type=OrderKind.LIMIT,
        quantity=record.quantity,
        price=Decimal(100),
        tif=TimeInForce.GTC,
        good_till_date_ms=None,
        reduce_only=False,
    )
    order = engine.accept(request_data)
    if canceled:
        order = engine.cancel(order.order_id)
    snapshot = engine.export_state()
    state_engine = PaperEngineRecord.model_validate(
        {
            **{name: getattr(original, name) for name in PaperEngineRecord.model_fields},
            **{
                name: getattr(snapshot, name)
                for name in (
                    "wallet",
                    "collateral",
                    "leverage",
                    "quantity",
                    "entry_price",
                    "frame",
                    "orders",
                    "algos",
                    "fills",
                    "income",
                    "funding_ids",
                    "serial",
                    "last_time_ns",
                )
            },
            "budget": (),
            "captured_utc_ns": clock.now_utc_ns(),
        },
        strict=True,
    )
    context = PaperIntentContext(
        dispatch_key=record.key,
        origin="MANUAL",
        limit_set_hash=None,
        verdict_id=None,
        reservation_id=None,
        strategy_version_id=None,
        decision_id=None,
    )
    state = PaperState.model_validate(
        {
            **{name: getattr(template, name) for name in PaperState.model_fields},
            "engines": (state_engine,),
            "contexts": (context,),
        },
        strict=True,
    )
    orders, fills = native_facts(state)
    transition = PaperTransition(
        format_version=state.format_version,
        scope=state.scope,
        operation_id="MODEL-V2-NATIVE",
        operation="CANCEL_ORDER" if canceled else "SUBMIT_ORDER",
        input_digest="a" * 64,
        expected_revision=0,
        utc_ns=clock.now_utc_ns(),
        state=state,
        orders=orders,
        fills=fills,
        events=(),
        wire_fault="NONE",
        reply_kind="ORDER",
        reply_json="null",
    )
    saved = PaperSaved(
        transition=transition, revision=1, sequence=1, audit_sequence=1, event_id="b" * 64
    )
    native = project_order(profile, order)
    assert saved.transition.orders[0].normal == native
    return saved, native


def _query(
    model: Model,
    sequence: int,
    *,
    saved_native: tuple[PaperSaved, VenueOrder] | None = None,
    canceled: bool = False,
) -> tuple[Any, PaperRiskEvent, VerifiedPrimaryQuery]:
    root, machine, record, previous = model
    served, native = (
        _native_saved(model, canceled=canceled) if saved_native is None else saved_native
    )
    evidence = OrderEvidence(
        EvidenceSource.QUERY,
        record.scope,
        record.instrument,
        record.family,
        previous.client_id,
        sequence * 1_000_000,
        result=VenueResult(classify_read_outcome(http_status=200), native),
    )
    note = loads_strict(note_payload(record.key, evidence))
    assert type(note) is dict
    _changed, effects = apply_evidence(previous, evidence)
    dispatch_json = canonical_bytes(record.body()).decode("ascii")
    evidence_json = canonical_bytes(note["evidence"]).decode("ascii")
    origin = {
        "format": "trader.native-paper-primary-query.v1",
        "head_publication_id": machine.publication_id,
        "served_event_id": served.event_id,
        "served_audit_sequence": served.audit_sequence,
        "served_sequence": served.sequence,
        "served_revision": served.revision,
        "served_transition_sha256": sha256(encode_transition(served.transition)).hexdigest(),
        "dispatch_json": dispatch_json,
        "evidence_json": evidence_json,
        "effects_json": canonical_bytes(
            loads_strict(TypeAdapter(tuple[OrderEffect, ...]).dump_json(effects))
        ).decode("ascii"),
        "fills_json": "[]",
        "projection": "trader_domain.paper_ports.project_order.v1",
        "observed_boot_id": "11111111-2222-3333-4444-555555555555",
    }
    origin_json = canonical_bytes(origin).decode("ascii")
    calculation = prepare_native_paper_query(
        root,
        machine,
        record,
        evidence,
        origin_json,
        served,
        parent=machine.risk_digest,
    )
    assert calculation.effects == effects
    step = calculation.step
    value = PaperRiskEvent(
        format="trader.paper-risk-publication.v2",
        operation="JOURNAL",
        parent_publication_id=machine.publication_id,
        policy_sha256="2" * 64,
        economic_event_id="3" * 64,
        economic_audit_sequence=1,
        economic_cut_sha256="4" * 64,
        risk_codec="UNCHANGED" if step is None else "STEP",
        risk_json=None if step is None else step.decode("ascii"),
        risk_payload_sha256=None if step is None else sha256(step).hexdigest(),
        risk_audit_sequences=(),
        dispatch_previous_sha256=sha256(dispatch_json.encode("ascii")).hexdigest(),
        dispatch_json=dispatch_json,
        effects={},
        order_previous_sha256=sha256(_order_json(previous).encode("ascii")).hexdigest(),
        order_json=_order_json(calculation.order),
        order_evidence_json=evidence_json,
        plan_origin_json=origin_json,
    )
    row = _row(value, sequence)
    return calculation, value, VerifiedPrimaryQuery(row, value.to_bytes(), record.key)


def _acked(model: Model) -> tuple[Any, PaperRiskEvent]:
    _served, native = _native_saved(model, canceled=False)
    return _observe(
        model,
        stream_event(
            model[3], OrderStatus.NEW, Decimal(0), order_id=native.order_id, side=model[2].side
        ),
    )


def _unknown(model: Model) -> tuple[Any, PaperRiskEvent]:
    _served, native = _native_saved(model, canceled=False)
    return _observe(
        model,
        stream_event(
            model[3], OrderStatus.UNKNOWN, Decimal(0), order_id=native.order_id, side=model[2].side
        ),
    )


def _derive(
    debt: OutboxEvent, queries: tuple[VerifiedPrimaryQuery, ...]
) -> PaperPrimaryEffectCompletionV2:
    return derive_primary_effect_completion_v2(
        debt.event_id,
        debt.audit_sequence,
        PaperRiskEvent.from_bytes(canonical_bytes(debt.payload)),
        debt=debt,
        queries=queries,
        protection=None,
    )


def _completion_row(value: PaperPrimaryEffectCompletionV2, sequence: int = 50) -> OutboxEvent:
    return OutboxEvent(
        sequence,
        "f" * 64,
        PAPER_PRIMARY_EFFECT_COMPLETION_V2_KIND,
        plain_object(loads_strict(value.to_bytes())),
        sequence + 100,
    )


def _changed_effects(value: PaperRiskEvent, effects: tuple[OrderEffect, ...]) -> PaperRiskEvent:
    """Explicit hostile MODEL debt grammar only; never a valid replayed publication."""
    assert value.plan_origin_json is not None
    origin = loads_strict(value.plan_origin_json.encode("ascii"))
    assert type(origin) is dict
    origin["effects_json"] = canonical_bytes(
        loads_strict(TypeAdapter(tuple[OrderEffect, ...]).dump_json(effects))
    ).decode("ascii")
    return value.model_copy(update={"plan_origin_json": canonical_bytes(origin).decode("ascii")})


def test_original_stream_verify_debt_uses_later_original_query_and_v2_replay() -> None:
    model = _model_sent_prefix()
    calculation, value = _acked(model)
    debt = _row(value, 10)
    next_model = _next_model(model, calculation, debt.event_id)
    _q, _qvalue, query = _query(next_model, 20)
    pending = primary_effect_debt(debt.event_id, value)
    assert pending is not None
    assert pending.effects == (OrderEffect(EffectKind.VERIFY_ORDER),)
    completion = _derive(debt, (query,))
    assert loads_strict(completion.discharges_json.encode("ascii")) == [
        {"rule": "E2_QUERY_JOURNAL", "query_publication_id": query.event.event_id}
    ]
    row = _completion_row(completion)
    assert (
        check_primary_effect_completion_v2(
            row, debt, _OWNER, row.payload, queries=(query,), protection=None, head_sequence=20
        )
        == completion
    )
    # A later verified publication is not allowed to change a historical result.
    later_model = _next_model(next_model, _q, query.event.event_id)
    _later, _later_value, later = _query(later_model, 60)
    assert (
        check_primary_effect_completion_v2(
            row,
            debt,
            _OWNER,
            row.payload,
            queries=(query, later),
            protection=None,
            head_sequence=60,
        )
        == completion
    )
    # The original V1 cannot acquire E2 merely because V2 now exists.
    with pytest.raises(PaperPrimaryEffectRefusedError):
        derive_primary_effect_completion(debt.event_id, debt.audit_sequence, value)


def test_original_query_terminal_h1_uses_v2_and_original_own_step() -> None:
    model = _model_sent_prefix()
    calculation, value, query = _query(model, 20, canceled=True)
    assert calculation.step is not None
    assert tuple(effect.kind for effect in calculation.effects) == (EffectKind.RELEASE_UNFILLED,)
    completion = _derive(query.event, (query,))
    rows = loads_strict(completion.discharges_json.encode("ascii"))
    assert type(rows) is list
    row = rows[0]
    assert row["rule"] == "H1_TERMINAL_IN_PUBLICATION"
    assert row["units"] == "0/1"
    assert PaperPrimaryEffectCompletionV2.from_bytes(completion.to_bytes()) == completion
    # Removing the original own STEP cannot borrow the reservation from elsewhere.
    changed = value.model_copy(
        update={"risk_codec": "UNCHANGED", "risk_json": None, "risk_payload_sha256": None}
    )
    with pytest.raises(PaperPrimaryEffectRefusedError, match="RESERVATION_STEP_REQUIRED"):
        _derive(_row(changed, 20), ())
    with pytest.raises(InvalidCommit, match=r"^PAPER_PRIMARY_ORIGIN_FIELDS_CHANGED$") as refusal:
        derive_primary_effect_completion(query.event.event_id, query.event.audit_sequence, value)
    assert type(refusal.value) is InvalidCommit


def test_observed_h1_v1_bytes_are_retained_and_not_reencoded_as_v2() -> None:
    # Original cancel yields H1+VERIFY. Removing VERIFY is explicitly MODEL grammar
    # to check version selection; the original H1 fact and old V1 function are real.
    _calculation, value = _canceled(_model_sent_prefix())
    pending = primary_effect_debt("1" * 64, value)
    assert pending is not None
    effects = pending.effects
    reservation = _changed_effects(value, effects[:1])
    debt = _row(reservation, 10)
    old = derive_primary_effect_completion(debt.event_id, debt.audit_sequence, reservation)
    raw = old.to_bytes()
    assert PaperPrimaryEffectCompletion.from_bytes(raw).to_bytes() == raw
    with pytest.raises(AuditIntegrityError, match="OBSERVED_V1_REQUIRED"):
        _derive(debt, ())
    assert (
        derive_primary_effect_completion(debt.event_id, debt.audit_sequence, reservation).to_bytes()
        == raw
    )


def test_original_unknown_adoption_requires_two_equal_full_queries_and_empty_second_effects() -> (
    None
):
    model = _model_sent_prefix()
    unknown, unknown_value = _unknown(model)
    model = _next_model(model, unknown, "9" * 64)
    assert model[3].state is OrderState.UNKNOWN
    saved_native = _native_saved(model, canceled=False)
    first, value, qa = _query(model, 20, saved_native=saved_native)
    assert {effect.kind for effect in first.effects} == {
        EffectKind.ADOPT,
        EffectKind.TWO_STABLE_READS,
    }
    model = _next_model(model, first, qa.event.event_id)
    second, _value, qb = _query(model, 30, saved_native=saved_native)
    assert second.effects == ()
    completion = _derive(qa.event, (qa, qb))
    rows = loads_strict(completion.discharges_json.encode("ascii"))
    assert (
        rows
        == [
            {
                "rule": "E2_QUERY_STABLE",
                "first_query_id": qa.event.event_id,
                "second_query_id": qb.event.event_id,
            }
        ]
        * 2
    )
    # This completes no actual debt and does not reconcile the original UNKNOWN reservation.
    assert model[0].books[RiskBook.PAPER].ledger.items[0].phase.value == "UNKNOWN"
    assert unknown_value.plan_origin_json is not None
    assert value.plan_origin_json is not None
    # Original UNKNOWN carries FREEZE+KEEP+VERIFY. The first Q still requests
    # ADOPT/STABLE; only the original empty second Q resolves FREEZE/VERIFY.
    original_unknown = _row(unknown_value, 10, event_id="9" * 64)
    pending = primary_effect_debt(original_unknown.event_id, unknown_value)
    assert pending is not None
    assert EffectKind.FREEZE_ENTRY in {effect.kind for effect in pending.effects}
    resolved = _derive(original_unknown, (qa, qb))
    resolved_rows = loads_strict(resolved.discharges_json.encode("ascii"))
    assert type(resolved_rows) is list
    assert {row["rule"] for row in resolved_rows} == {
        "H1_UNKNOWN_IN_PUBLICATION",
        "E2_QUERY_RESOLVED",
        "E2_QUERY_JOURNAL",
    }
    assert all(
        row.get("query_publication_id", qb.event.event_id) == qb.event.event_id
        for row in resolved_rows
    )
    with pytest.raises(PaperPrimaryEffectRefusedError):
        _derive(original_unknown, (qa,))
    with pytest.raises(PaperPrimaryEffectRefusedError):
        _derive(qa.event, (qa,))
    # Equal state/quantity/order-id is insufficient if any whole native snapshot field differs.
    served, native = saved_native
    changed_native = native.model_copy(update={"price": Decimal(101)})
    _other, _other_value, changed = _query(model, 30, saved_native=(served, changed_native))
    with pytest.raises(PaperPrimaryEffectRefusedError):
        _derive(qa.event, (qa, changed))
    changed_value = _changed_effects(_value, (OrderEffect(EffectKind.VERIFY_ORDER),))
    nonempty = replace(qb, event=_row(changed_value, 30), payload_json=changed_value.to_bytes())
    with pytest.raises(PaperPrimaryEffectRefusedError):
        _derive(qa.event, (qa, nonempty))


def test_original_protect_fill_debt_and_closed_checkpoint_data_still_need_executor() -> None:
    calculation, value = _partial(_model_sent_prefix())
    assert calculation.effects[0].kind is EffectKind.PROTECT_FILL
    debt = _row(value, 10)
    with pytest.raises(PaperPrimaryEffectRefusedError) as caught:
        _derive(debt, ())
    assert caught.value.kind is EffectKind.PROTECT_FILL
    # Codec DATA alone conveys no checkpoint authority; its exact allowed fields
    # are useful now, but neither parsing nor checking may discharge PROTECT_FILL.
    key = calculation.record.key
    codec = PaperPrimaryEffectCompletionV2(
        format="trader.native-paper-primary-effect-completion.v2",
        publication_id=debt.event_id,
        publication_audit_sequence=debt.audit_sequence,
        dispatch_key=(key.intent_id, key.purpose.value, key.attempt, key.slice),
        saved_sequence=1,
        event_ordinal=0,
        effects_json=canonical_bytes(
            loads_strict(TypeAdapter(tuple[OrderEffect, ...]).dump_json((calculation.effects[0],)))
        ).decode("ascii"),
        discharges_json=canonical_bytes(
            [
                {
                    "rule": "PROTECTION_CHECKPOINT_VERIFIED",
                    "checkpoint_event_id": "a" * 64,
                    "saved_event_id": "b" * 64,
                }
            ]
        ).decode("ascii"),
    )
    assert PaperPrimaryEffectCompletionV2.from_bytes(codec.to_bytes()) == codec
    row = _completion_row(codec)
    with pytest.raises(AuditIntegrityError):
        check_primary_effect_completion_v2(
            row, debt, _OWNER, row.payload, queries=(), protection=codec, head_sequence=10
        )


@pytest.mark.parametrize(
    "mutation",
    ["not_later", "audit_before_debt", "wrong_key", "source_bytes", "projection", "effects"],
)
def test_query_witness_joins_and_unresolved_effects_are_not_substitutable(mutation: str) -> None:
    model = _model_sent_prefix()
    calculation, value = _acked(model)
    debt = _row(value, 10)
    _q, qvalue, query = _query(_next_model(model, calculation, debt.event_id), 20)
    if mutation == "not_later":
        query = replace(query, event=replace(query.event, sequence=10))
    elif mutation == "audit_before_debt":
        query = replace(query, event=replace(query.event, audit_sequence=100))
    elif mutation == "wrong_key":
        query = replace(query, dispatch_key=replace(query.dispatch_key, attempt=1))
    elif mutation == "source_bytes":
        query = replace(query, payload_json=query.payload_json + b" ")
    elif mutation == "projection":
        assert qvalue.order_json is not None
        order = TypeAdapter(OrderRecord).validate_json(qvalue.order_json, strict=True)
        changed = qvalue.model_copy(
            update={"order_json": _order_json(replace(order, order_id="OTHER"))}
        )
        query = replace(query, event=_row(changed, 20), payload_json=changed.to_bytes())
    else:
        changed = _changed_effects(qvalue, (OrderEffect(EffectKind.VERIFY_ORDER),))
        query = replace(query, event=_row(changed, 20), payload_json=changed.to_bytes())
    with pytest.raises((AuditIntegrityError, PaperPrimaryEffectRefusedError)):
        _derive(debt, (query,))


@pytest.mark.parametrize("mutation", ["event_id", "audit", "payload", "sequence_bool"])
def test_required_original_debt_data_is_joined_before_using_outbox_sequence(mutation: str) -> None:
    _calculation, value = _acked(_model_sent_prefix())
    debt = _row(value, 10)
    if mutation == "event_id":
        args = ("a" * 64, debt.audit_sequence, value)
    elif mutation == "audit":
        args = (debt.event_id, debt.audit_sequence + 1, value)
    elif mutation == "payload":
        args = (
            debt.event_id,
            debt.audit_sequence,
            value.model_copy(update={"policy_sha256": "a" * 64}),
        )
    else:
        args = (debt.event_id, debt.audit_sequence, value)
        debt = replace(debt, sequence=True)
    with pytest.raises(AuditIntegrityError):
        derive_primary_effect_completion_v2(*args, debt=debt, queries=(), protection=None)


@pytest.mark.parametrize(
    "kind",
    [
        EffectKind.PROTECT_FILL,
        EffectKind.INCIDENT,
        EffectKind.CHECK_EXCESS,
        EffectKind.QUARANTINE_ENTRY,
        EffectKind.CLOCK_RESYNC,
        EffectKind.INTENT_FAILED,
        EffectKind.HOLD_SYMBOL_LOCK,
    ],
)
def test_closed_unavailable_executors_refuse_without_consuming_caller_protection(
    kind: EffectKind,
) -> None:
    _calculation, value = _acked(_model_sent_prefix())
    value = _changed_effects(value, (OrderEffect(kind),))
    debt = _row(value, 10)
    getters: list[str] = []

    class Donor:
        def __getattr__(self, name: str) -> object:
            getters.append(name)
            raise AssertionError("caller protection getter ran")

    with pytest.raises(PaperPrimaryEffectRefusedError) as caught:
        derive_primary_effect_completion_v2(
            debt.event_id, debt.audit_sequence, value, debt=debt, queries=(), protection=Donor()
        )
    assert (caught.value.code, caught.value.kind, caught.value.effect_index) == (
        "PAPER_PRIMARY_EFFECT_EXECUTOR_UNAVAILABLE",
        kind,
        0,
    )
    assert getters == []


@pytest.mark.parametrize(
    "mutation", ["owner", "audit_payload", "row_order", "future_query", "head", "changed_result"]
)
def test_v2_replay_rederives_original_owner_chronology_head_and_whole_completion(
    mutation: str,
) -> None:
    model = _model_sent_prefix()
    calculation, value = _acked(model)
    debt = _row(value, 10)
    _q, _qvalue, query = _query(_next_model(model, calculation, debt.event_id), 20)
    row = _completion_row(_derive(debt, (query,)))
    owner: object = _OWNER
    payload: object = row.payload
    head = 20
    if mutation == "owner":
        owner = ("PAPER_PRIMARY_EFFECT_COMPLETION", *_OWNER[1:])
    elif mutation == "audit_payload":
        payload = {}
    elif mutation == "row_order":
        row = replace(row, sequence=10)
    elif mutation == "future_query":
        query = replace(query, event=replace(query.event, sequence=60, audit_sequence=160))
        head = 60
    elif mutation == "head":
        head = 19
    else:
        changed = dict(row.payload)
        changed["saved_sequence"] = 999
        row = replace(row, payload=changed)
        payload = row.payload
    with pytest.raises(AuditIntegrityError):
        check_primary_effect_completion_v2(
            row, debt, owner, payload, queries=(query,), protection=None, head_sequence=head
        )


@pytest.mark.parametrize(
    "mutation",
    ["extra", "missing", "rule", "wrong_shape", "noncanonical", "boolean", "orphan_adopt"],
)
def test_v2_codec_is_closed_per_effect_and_canonical(mutation: str) -> None:
    model = _model_sent_prefix()
    calculation, value = _acked(model)
    debt = _row(value, 10)
    _q, _qvalue, query = _query(_next_model(model, calculation, debt.event_id), 20)
    completion = _derive(debt, (query,))
    data = plain_object(loads_strict(completion.to_bytes()))
    if mutation == "extra":
        data["checked"] = True
    elif mutation == "missing":
        del data["publication_id"]
    elif mutation == "rule":
        data["discharges_json"] = canonical_bytes(
            [{"rule": "E2_QUERY_RESOLVED", "query_publication_id": query.event.event_id}]
        ).decode("ascii")
    elif mutation == "wrong_shape":
        data["discharges_json"] = canonical_bytes(
            [
                {
                    "rule": "E2_QUERY_JOURNAL",
                    "first_query_id": query.event.event_id,
                    "second_query_id": "b" * 64,
                }
            ]
        ).decode("ascii")
    elif mutation == "noncanonical":
        data["discharges_json"] = (
            '[ {"rule":"E2_QUERY_JOURNAL","query_publication_id":"' + query.event.event_id + '"} ]'
        )
    elif mutation == "boolean":
        data["saved_sequence"] = True
    else:
        data["effects_json"] = canonical_bytes(
            loads_strict(
                TypeAdapter(tuple[OrderEffect, ...]).dump_json((OrderEffect(EffectKind.ADOPT),))
            )
        ).decode("ascii")
        data["discharges_json"] = canonical_bytes(
            [{"rule": "E2_QUERY_STABLE", "first_query_id": "a" * 64, "second_query_id": "b" * 64}]
        ).decode("ascii")
    with pytest.raises((ValueError, ValidationError)):
        PaperPrimaryEffectCompletionV2.from_bytes(canonical_bytes(data))


def test_hostile_data_freeze_unknown_guard_is_independent_of_query_effect_filter() -> None:
    """Predicate DATA only: mutant removes FREEZE's resulting-state check.

    Original E2 emits unresolved effects for UNKNOWN. An empty-effects UNKNOWN
    query therefore cannot be issued by that original producer; whole-derive
    testing would mask this guard behind the effects/projection checks. This
    deliberately inconsistent private DATA exercises ONLY the accepted predicate,
    without claiming a verified index, original UNKNOWN producer or SQL completion.
    """
    model = _model_sent_prefix()
    _unknown_calculation, value = _unknown(model)
    debt = _row(value, 10)
    pending = primary_effect_debt(debt.event_id, value)
    assert pending is not None
    assert value.plan_origin_json is not None
    origin = loads_strict(value.plan_origin_json.encode("ascii"))
    assert type(origin) is dict
    _calculation, _value, query = _query(model, 20)
    checked = defining._completion_v2_queries((query,), model[2])
    assert len(checked) == 1
    original = checked[0]
    assert original.effects == ()
    assert original.order.state is OrderState.ACKED
    hostile = replace(original, order=replace(original.order, state=OrderState.UNKNOWN))
    freeze_index = next(
        index
        for index, effect in enumerate(pending.effects)
        if effect.kind is EffectKind.FREEZE_ENTRY
    )
    verify_index = next(
        index
        for index, effect in enumerate(pending.effects)
        if effect.kind is EffectKind.VERIFY_ORDER
    )
    # Empty effects passes the other filter. VERIFY permits this state in the
    # exact R6 table; FREEZE must independently reject it.
    assert defining._primary_effect_discharge_v2(
        debt.event_id,
        value,
        origin,
        verify_index,
        pending.effects[verify_index],
        debt,
        (hostile,),
    ) == {"rule": "E2_QUERY_JOURNAL", "query_publication_id": query.event.event_id}
    with pytest.raises(PaperPrimaryEffectRefusedError) as caught:
        defining._primary_effect_discharge_v2(
            debt.event_id,
            value,
            origin,
            freeze_index,
            pending.effects[freeze_index],
            debt,
            (hostile,),
        )
    assert caught.value.kind is EffectKind.FREEZE_ENTRY
    assert caught.value.code == "PAPER_PRIMARY_EFFECT_EXECUTOR_UNAVAILABLE"
    assert defining._primary_effect_discharge_v2(
        debt.event_id,
        value,
        origin,
        freeze_index,
        pending.effects[freeze_index],
        debt,
        (original,),
    ) == {"rule": "E2_QUERY_RESOLVED", "query_publication_id": query.event.event_id}


def test_hostile_data_stable_pair_requires_pending_op_even_with_identical_native_snapshot() -> None:
    """Predicate DATA only: mutant omits pending_op from the stable-pair key.

    Both original model QUERY rows carry the same complete VenueOrder and empty
    effects. Replacing only the resulting pending_op is labelled hostile DATA;
    this is not a new producer or a claim that replay accepts the replacement.
    """
    model = _model_sent_prefix()
    saved_native = _native_saved(model, canceled=False)
    calculation, _value, qa = _query(model, 20, saved_native=saved_native)
    model = _next_model(model, calculation, qa.event.event_id)
    _second, _second_value, qb = _query(model, 30, saved_native=saved_native)
    first, second = defining._completion_v2_queries((qa, qb), model[2])
    assert first.snapshot_json == second.snapshot_json
    assert first.effects == ()
    assert second.effects == ()
    assert first.order.state is OrderState.ACKED
    assert first.order.pending_op is PendingOp.NONE
    assert second.order.pending_op is PendingOp.NONE
    assert defining._completion_v2_stable_pair((first, second), qa.event) == (first, second)
    hostile = replace(second, order=replace(second.order, pending_op=PendingOp.CANCEL))
    assert hostile.snapshot_json == first.snapshot_json
    assert (hostile.order.state, hostile.order.cumulative_quantity, hostile.order.order_id) == (
        first.order.state,
        first.order.cumulative_quantity,
        first.order.order_id,
    )
    assert hostile.order.pending_op is not first.order.pending_op
    assert defining._completion_v2_stable_pair((first, hostile), qa.event) is None
    assert defining._completion_v2_stable_pair((first, second), qa.event) == (first, second)


def test_financial_wire_literals_are_independently_pinned() -> None:
    """Keep financial fixture and verdict oracles independent of subject constants."""
    assert PAPER_RISK_EVENT_KIND == "PAPER_RISK_PUBLICATION_V2"
    assert RiskBook.PAPER.value == "PAPER"
