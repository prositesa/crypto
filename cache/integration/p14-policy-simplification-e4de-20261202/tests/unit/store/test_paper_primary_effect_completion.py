"""Native PAPER PRIMARY effect completion: closed codec, discharge rules and replay check.

Every event here is produced by the ORIGINAL E2/H1 calculation
(``prepare_native_paper_observed`` over the original P4 MODEL root of
``_model_sent_prefix``); the surrounding publication coordinates are explicit MODEL hashes.
This is DATA: no Source, Saved, Writer or FULL is issued, and nothing here is native
acceptance. The real-Writer controls live in
``tests/unit/service/test_native_paper_primary_effect_receiver.py``.

Measured on the original producers (asserted below, not assumed):

* every STREAM step of a non-terminal order carries a trailing VERIFY_ORDER
  (``trader_domain/exec_machine.py``, ``_native_step``), so NO debt the original STREAM
  producer emits is reservation-only; with VERIFY_ORDER refused, no real debt completes;
* a terminal STREAM event WITHOUT a native quantity emits KEEP_RESERVATION while H1 commits
  a TERMINAL reservation fact in the same publication (``_primary_observed_terminal``).

Each control names the mutant of its subject that turns it RED (lesson 81).
"""

from __future__ import annotations

import re
from contextlib import contextmanager
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from hashlib import sha256
from typing import TYPE_CHECKING, Any

import pytest
from pydantic import TypeAdapter, ValidationError

from tests.unit.execution.oms_normal_inputs import stream_event
from tests.unit.service.test_native_paper_primary_observed import _model_sent_prefix
from trader.risk.native_paper import decode_paper_step, prepare_native_paper_observed
from trader.store.audit_db import AuditIntegrityError
from trader.store.repos import paper_risk as defining
from trader.store.repos.events import OutboxEvent
from trader.store.repos.paper_risk import (
    PAPER_PRIMARY_EFFECT_COMPLETION_KIND,
    PAPER_RISK_EVENT_KIND,
    PaperPrimaryEffectCompletion,
    PaperPrimaryEffectRefusedError,
    PaperRiskEvent,
    check_primary_effect_completion,
    check_primary_effect_completions,
    derive_primary_effect_completion,
    primary_effect_debt,
)
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.exchange_models import OrderStatus
from trader_domain.exec_journal import note_payload
from trader_domain.exec_machine import (
    EffectKind,
    EvidenceSource,
    OrderEffect,
    OrderEvidence,
    OrderRecord,
    OrderState,
    apply_evidence,
)
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import (
    ReservationEventKind,
    ReservationPhase,
    confirm_terminal,
)

if TYPE_CHECKING:
    from collections.abc import Iterator

    from trader.risk.memory_store import _Root
    from trader.risk.native_paper import NativePaperMachineSnapshot, PaperObservedCalculation
    from trader_domain.exec_journal import DispatchRecord
    from trader_domain.user_events import OrderEvent

_EVENT_ID = "9" * 64
_DIGEST = re.compile(r"[0-9a-f]{64}")
_Model = tuple["_Root", "NativePaperMachineSnapshot", "DispatchRecord", OrderRecord]
_VERIFY = OrderEffect(EffectKind.VERIFY_ORDER)
# The PRODUCT configuration, captured at import before any test can patch it.
_PRODUCT_DISCHARGE = defining._primary_effect_discharge
_PRODUCT_ROW_KINDS = defining._COMPLETION_ROW_KINDS
_OWNER = (
    "PAPER_PRIMARY_EFFECT_COMPLETION",
    "PAPER",
    "paper.risk",
    "paper.db",
    "SYSTEM",
    None,
)


@contextmanager
def synthetic_verify_order_discharge(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """TEST-ONLY SYNTHETIC stand-in, never a product capability or native acceptance.

    The original STREAM producer attaches VERIFY_ORDER to every debt and the product
    refuses VERIFY_ORDER, so no real debt can complete. To exercise the durable row on the
    REAL Writer at all, this stand-in discharges VERIFY_ORDER with a visibly synthetic row.
    It replaces exactly two names: the discharge function (every other kind still runs the
    ORIGINAL rule) and the codec's row-kind set ``_COMPLETION_ROW_KINDS`` (a VERIFY row is
    otherwise not a valid completion). The discharge table ``_RESERVATION_EFFECTS`` /
    ``_UNAVAILABLE_EFFECTS`` is never touched. Every row made under it is UNQUALIFIED
    synthetic evidence, blocked on Root's VERIFY_ORDER decision, never product acceptance;
    the PRODUCT-configuration positive is ``test_product_configuration_*`` below (no patch).
    Leaving the context restores both exact originals (asserted here), under which such a
    row no longer re-verifies (asserted where it is used).
    """
    original = defining._primary_effect_discharge
    original_kinds = defining._COMPLETION_ROW_KINDS
    table = (defining._RESERVATION_EFFECTS, defining._UNAVAILABLE_EFFECTS)

    def stand_in(
        event_id: str,
        value: PaperRiskEvent,
        origin: dict[str, Any],
        index: int,
        effect: OrderEffect,
    ) -> dict[str, object]:
        if effect.kind is EffectKind.VERIFY_ORDER:
            return {
                "rule": "H1_UNKNOWN_IN_PUBLICATION",
                "reservation_id": "SYNTHETIC-TEST-STAND-IN",
                "reservation_event_id": event_id,
                "units": None,
            }
        return original(event_id, value, origin, index, effect)

    with monkeypatch.context() as patch:
        patch.setattr(defining, "_primary_effect_discharge", stand_in)
        patch.setattr(defining, "_COMPLETION_ROW_KINDS", original_kinds | {EffectKind.VERIFY_ORDER})
        assert table == (defining._RESERVATION_EFFECTS, defining._UNAVAILABLE_EFFECTS)
        yield
    assert defining._primary_effect_discharge is original
    assert defining._COMPLETION_ROW_KINDS is original_kinds
    assert table == (defining._RESERVATION_EFFECTS, defining._UNAVAILABLE_EFFECTS)


@pytest.fixture(scope="module")
def model() -> _Model:
    return _model_sent_prefix()


def _order_json(order: OrderRecord) -> str:
    return canonical_bytes(loads_strict(TypeAdapter(OrderRecord).dump_json(order))).decode("ascii")


def _observe(
    model: _Model,
    event: OrderEvent,
    *,
    disposition: str = "APPLIED",
    published_effects: tuple[OrderEffect, ...] | None = None,
) -> tuple[PaperObservedCalculation, PaperRiskEvent]:
    """One ORIGINAL E2/H1 calculation wrapped in explicit MODEL publication coordinates.

    ``published_effects`` replaces ONLY the effect list of the published origin, after the
    original calculation accepted the real one: visibly synthetic MODEL DATA for a debt
    shape the original STREAM producer never emits (its replay would refuse it).
    """
    root, machine, record, order = model
    assert record.client_id is not None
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
    fills = () if event.trade_id is None else (event.trade_id,)
    dispatch = canonical_bytes(record.body()).decode("ascii")
    evidence_json = canonical_bytes(note["evidence"]).decode("ascii")
    origin = {
        "format": "trader.native-paper-primary-observed.v1",
        "economic_publication_id": "a" * 64,
        "economic_event_id": "b" * 64,
        "economic_audit_sequence": 1,
        "economic_cut_sha256": "c" * 64,
        "transition_event_id": "d" * 64,
        "transition_audit_sequence": 2,
        "transition_sha256": "e" * 64,
        "dispatch_json": dispatch,
        "saved_sequence": 1,
        "event_ordinal": 0,
        "event_count": 2,
        "events_sha256": "f" * 64,
        "previous_observation_id": None,
        "evidence_json": evidence_json,
        "effects_json": canonical_bytes(
            loads_strict(TypeAdapter(tuple[OrderEffect, ...]).dump_json(effects))
        ).decode("ascii"),
        "fill_ids_json": canonical_bytes(fills).decode("ascii"),
        "disposition": disposition,
    }
    origin_json = canonical_bytes(origin).decode("ascii")
    calculation = prepare_native_paper_observed(
        root, machine, record, evidence, origin_json, parent=machine.risk_digest
    )
    assert calculation.effects == effects
    if published_effects is not None:
        origin["effects_json"] = canonical_bytes(
            loads_strict(TypeAdapter(tuple[OrderEffect, ...]).dump_json(published_effects))
        ).decode("ascii")
        origin_json = canonical_bytes(origin).decode("ascii")
    step = calculation.step
    previous = dict(machine.orders)[record.key]
    value = PaperRiskEvent(
        format="trader.paper-risk-publication.v2",
        operation="JOURNAL",
        parent_publication_id="1" * 64,
        policy_sha256="2" * 64,
        economic_event_id="b" * 64,
        economic_audit_sequence=1,
        economic_cut_sha256="c" * 64,
        risk_codec="UNCHANGED" if step is None else "STEP",
        risk_json=None if step is None else step.decode("ascii"),
        risk_payload_sha256=None if step is None else sha256(step).hexdigest(),
        risk_audit_sequences=(),
        dispatch_previous_sha256=sha256(dispatch.encode("ascii")).hexdigest(),
        dispatch_json=dispatch,
        effects={},
        order_previous_sha256=sha256(previous.encode("ascii")).hexdigest(),
        order_json=_order_json(calculation.order),
        order_evidence_json=evidence_json,
        plan_origin_json=origin_json,
    )
    return calculation, PaperRiskEvent.from_bytes(value.to_bytes())


def _acked(model: _Model) -> tuple[PaperObservedCalculation, PaperRiskEvent]:
    return _observe(model, stream_event(model[3], OrderStatus.NEW, Decimal(0)))


def _canceled(model: _Model) -> tuple[PaperObservedCalculation, PaperRiskEvent]:
    return _observe(model, stream_event(model[3], OrderStatus.CANCELED, Decimal(0)))


def _reservation_only(model: _Model) -> tuple[PaperObservedCalculation, PaperRiskEvent]:
    """The ORIGINAL cancel calculation published with its RELEASE_UNFILLED effect only."""
    quantity = model[3].quantity
    return _observe(
        model,
        stream_event(model[3], OrderStatus.CANCELED, Decimal(0)),
        published_effects=(OrderEffect(EffectKind.RELEASE_UNFILLED, quantity),),
    )


def _canceled_without_quantity(model: _Model) -> tuple[PaperObservedCalculation, PaperRiskEvent]:
    return _observe(model, stream_event(model[3], OrderStatus.CANCELED, None))


def _unknown(
    model: _Model, *, disposition: str = "APPLIED"
) -> tuple[PaperObservedCalculation, PaperRiskEvent]:
    return _observe(
        model, stream_event(model[3], OrderStatus.UNKNOWN, Decimal(0)), disposition=disposition
    )


def _partial(model: _Model) -> tuple[PaperObservedCalculation, PaperRiskEvent]:
    order, record = model[3], model[2]
    half = order.quantity / 2
    return _observe(
        model,
        stream_event(
            order,
            OrderStatus.PARTIALLY_FILLED,
            half,
            side=record.side,
            last_quantity=half,
            last_price=Decimal(100),
            trade_id="MODEL-fill-0",
        ),
    )


def _item(calculation: PaperObservedCalculation) -> Any:
    assert calculation.after is not None
    items = calculation.after.books[RiskBook.PAPER].ledger.items
    assert len(items) == 1
    return items[0]


def _refusal(value: PaperRiskEvent) -> PaperPrimaryEffectRefusedError:
    with pytest.raises(PaperPrimaryEffectRefusedError) as caught:
        derive_primary_effect_completion(_EVENT_ID, 7, value)
    return caught.value


def _rule_inputs(value: PaperRiskEvent, model: _Model) -> tuple[OrderRecord, Any, Any]:
    assert value.order_json is not None
    order = TypeAdapter(OrderRecord).validate_json(value.order_json, strict=True)
    item = defining._step_reservation(value, model[2], order)
    assert item is not None
    return order, item, defining._committed_lifecycle(value, model[2], item)


def test_measured_original_stream_debts_are_never_reservation_only(model: _Model) -> None:
    """MEASUREMENT of the original E2/H1 producers, the facts the discharge table rests on.

    Mutant: drop the trailing STREAM VERIFY_ORDER in ``_native_step`` and the exact tuples
    below and the final all-debts assertion go RED.
    """
    quantity = model[3].quantity
    acked, _ = _acked(model)
    assert acked.effects == (_VERIFY,)
    assert acked.step is None
    assert acked.order.state is OrderState.ACKED

    canceled, _ = _canceled(model)
    assert canceled.effects == (OrderEffect(EffectKind.RELEASE_UNFILLED, quantity), _VERIFY)
    assert canceled.step is not None
    assert _item(canceled).phase is ReservationPhase.RELEASED

    # The review finding, measured: KEEP_RESERVATION is emitted, yet H1 commits TERMINAL.
    blind, _ = _canceled_without_quantity(model)
    assert blind.effects == (OrderEffect(EffectKind.KEEP_RESERVATION), _VERIFY, _VERIFY)
    assert blind.step is not None
    assert [event.kind for event in _item(blind).events][-1] is ReservationEventKind.TERMINAL
    assert _item(blind).phase is ReservationPhase.RELEASED

    unknown, _ = _unknown(model)
    assert unknown.effects == (
        OrderEffect(EffectKind.FREEZE_ENTRY),
        OrderEffect(EffectKind.KEEP_RESERVATION),
        _VERIFY,
    )
    assert unknown.step is not None
    assert _item(unknown).phase is ReservationPhase.UNKNOWN
    assert all(event.kind is not ReservationEventKind.TERMINAL for event in _item(unknown).events)

    partial, _ = _partial(model)
    assert partial.effects == (OrderEffect(EffectKind.PROTECT_FILL, quantity / 2), _VERIFY)

    for calculation in (acked, canceled, blind, unknown, partial):
        assert any(
            effect.kind not in defining._RESERVATION_EFFECTS for effect in calculation.effects
        ), "the original STREAM producer emitted a reservation-only debt"


def test_closed_table_covers_every_effect_kind_exactly_once() -> None:
    """Mutant: remove any kind from either closed set and this partition goes RED."""
    reservation, unavailable = defining._RESERVATION_EFFECTS, defining._UNAVAILABLE_EFFECTS
    assert reservation == {
        EffectKind.RELEASE_UNFILLED,
        EffectKind.KEEP_RESERVATION,
        EffectKind.RELEASE_RESERVATION,
    }
    assert not reservation & unavailable
    assert reservation | unavailable == set(EffectKind)


@pytest.mark.parametrize("kind", sorted(defining._UNAVAILABLE_EFFECTS))
def test_every_unavailable_kind_is_refused_before_any_fact_is_read(
    model: _Model, kind: EffectKind
) -> None:
    """Mutant: return a row instead of raising for ``_UNAVAILABLE_EFFECTS`` and each case is RED."""
    _calculation, value = _canceled(model)
    assert value.plan_origin_json is not None
    origin = loads_strict(value.plan_origin_json.encode("ascii"))
    assert isinstance(origin, dict)
    with pytest.raises(PaperPrimaryEffectRefusedError) as caught:
        defining._primary_effect_discharge(_EVENT_ID, value, origin, 3, OrderEffect(kind))
    refusal = caught.value
    assert (refusal.code, refusal.publication_id, refusal.effect_index, refusal.kind) == (
        "PAPER_PRIMARY_EFFECT_EXECUTOR_UNAVAILABLE",
        _EVENT_ID,
        3,
        kind,
    )


def test_real_verify_order_and_protect_fill_debts_are_refused_and_stay_debt(model: _Model) -> None:
    """The debts the original producer really emits: each is refused, none completes.

    Mutant: add VERIFY_ORDER or PROTECT_FILL to the discharged kinds and a completion is
    returned instead of the typed refusal.
    """
    _calculation, acked = _acked(model)
    debt = primary_effect_debt(_EVENT_ID, acked)
    assert debt is not None
    assert debt.effects == (_VERIFY,)
    refusal = _refusal(acked)
    assert (refusal.code, refusal.effect_index, refusal.kind) == (
        "PAPER_PRIMARY_EFFECT_EXECUTOR_UNAVAILABLE",
        0,
        EffectKind.VERIFY_ORDER,
    )

    _calculation, partial = _partial(model)
    refusal = _refusal(partial)
    assert (refusal.code, refusal.effect_index, refusal.kind) == (
        "PAPER_PRIMARY_EFFECT_EXECUTOR_UNAVAILABLE",
        0,
        EffectKind.PROTECT_FILL,
    )

    # The reservation part of the cancel debt IS discharged by its own STEP, but the debt is
    # completed only when EVERY effect is: the trailing VERIFY_ORDER (index 1) refuses it.
    _calculation, canceled = _canceled(model)
    refusal = _refusal(canceled)
    assert (refusal.code, refusal.effect_index, refusal.kind) == (
        "PAPER_PRIMARY_EFFECT_EXECUTOR_UNAVAILABLE",
        1,
        EffectKind.VERIFY_ORDER,
    )


def test_product_configuration_reaches_the_first_refusal_of_every_real_debt_shape(
    model: _Model,
) -> None:
    """PRODUCT configuration (asserted unpatched) over every debt shape the original
    STREAM producer emits: the write derivation runs each effect in order and stops at the
    first refusal with the exact index, kind and code; no shape completes.

    Mutants: discharge FREEZE_ENTRY, accept KEEP after a committed TERMINAL, or discharge
    VERIFY_ORDER -> the matching tuple goes RED.
    """
    assert defining._primary_effect_discharge is _PRODUCT_DISCHARGE
    assert defining._COMPLETION_ROW_KINDS is _PRODUCT_ROW_KINDS
    assert defining._COMPLETION_ROW_KINDS == defining._RESERVATION_EFFECTS
    shapes = (
        (_acked, 0, EffectKind.VERIFY_ORDER, "PAPER_PRIMARY_EFFECT_EXECUTOR_UNAVAILABLE"),
        (_canceled, 1, EffectKind.VERIFY_ORDER, "PAPER_PRIMARY_EFFECT_EXECUTOR_UNAVAILABLE"),
        (
            _canceled_without_quantity,
            0,
            EffectKind.KEEP_RESERVATION,
            "PAPER_PRIMARY_EFFECT_KEEP_RESERVATION_TERMINAL_COMMITTED",
        ),
        (_unknown, 0, EffectKind.FREEZE_ENTRY, "PAPER_PRIMARY_EFFECT_EXECUTOR_UNAVAILABLE"),
        (_partial, 0, EffectKind.PROTECT_FILL, "PAPER_PRIMARY_EFFECT_EXECUTOR_UNAVAILABLE"),
    )
    for build, index, kind, code in shapes:
        _calculation, value = build(model)
        refusal = _refusal(value)
        assert (refusal.effect_index, refusal.kind, refusal.code) == (index, kind, code), build


def test_release_unfilled_is_discharged_only_by_the_terminal_fact_of_its_own_step(
    model: _Model,
) -> None:
    """Mutants: accept any quantity, or accept a lifecycle with no terminal fact -> RED.

    This test calls the rule with hand-assembled facts; the cause join, the order state,
    the unfilled units, the conflicts, the client binding and the cumulative are each
    controlled through the ORIGINAL derivation in the ``test_discharge_refuses_*`` and
    ``test_keep_discharge_refuses_*`` tests below (mutants M1-M7).
    """
    calculation, value = _canceled(model)
    order, item, facts = _rule_inputs(value, model)
    quantity = model[3].quantity
    assert order.state is OrderState.CANCELED
    assert [event.kind for event in facts.terminal] == [ReservationEventKind.TERMINAL]
    assert facts.terminal[0].units == Fraction(0)
    assert item == _item(calculation)
    effect = OrderEffect(EffectKind.RELEASE_UNFILLED, quantity)
    assert defining._reservation_discharge(effect, order, item, facts) == (
        "H1_TERMINAL_IN_PUBLICATION",
        Fraction(0),
    )
    # One field changed at a time from the complete valid input (refusal controls).
    code = "PAPER_PRIMARY_EFFECT_RELEASE_UNFILLED_NOT_COMMITTED"
    wrong_quantity = OrderEffect(EffectKind.RELEASE_UNFILLED, quantity / 2)
    assert defining._reservation_discharge(wrong_quantity, order, item, facts) == code
    missing_quantity = OrderEffect(EffectKind.RELEASE_UNFILLED)
    assert defining._reservation_discharge(missing_quantity, order, item, facts) == code
    foreign = defining._CommittedLifecycle("0" * 64, (), ())
    assert defining._reservation_discharge(effect, order, item, foreign) == code
    # RELEASE_RESERVATION shares the terminal fact; a zero-fill release is its own rule.
    release = OrderEffect(EffectKind.RELEASE_RESERVATION)
    assert defining._reservation_discharge(release, order, item, facts) == (
        "H1_TERMINAL_IN_PUBLICATION",
        Fraction(0),
    )
    assert (
        defining._reservation_discharge(release, order, item, foreign)
        == "PAPER_PRIMARY_EFFECT_RELEASE_RESERVATION_NOT_COMMITTED"
    )
    # A kind outside the reservation rules is never discharged by falling through.
    assert defining._reservation_discharge(_VERIFY, order, item, facts) == (
        "PAPER_PRIMARY_EFFECT_KIND_UNSUPPORTED"
    )


def test_keep_reservation_follows_the_committed_lifecycle_not_the_effect_name(
    model: _Model,
) -> None:
    """Review finding. Mutant: 'KEEP is always applied in publication' -> first assert RED."""
    keep = OrderEffect(EffectKind.KEEP_RESERVATION)
    _calculation, blind = _canceled_without_quantity(model)
    order, item, facts = _rule_inputs(blind, model)
    assert order.state is OrderState.CANCELED
    assert defining._reservation_discharge(keep, order, item, facts) == (
        "PAPER_PRIMARY_EFFECT_KEEP_RESERVATION_TERMINAL_COMMITTED"
    )

    _calculation, unknown = _unknown(model)
    order, item, facts = _rule_inputs(unknown, model)
    assert order.state is OrderState.UNKNOWN
    assert [event.kind for event in facts.unknown] == [ReservationEventKind.UNKNOWN]
    assert defining._reservation_discharge(keep, order, item, facts) == (
        "H1_UNKNOWN_IN_PUBLICATION",
        None,
    )
    foreign = defining._CommittedLifecycle("0" * 64, (), ())
    assert (
        defining._reservation_discharge(keep, order, item, foreign)
        == "PAPER_PRIMARY_EFFECT_KEEP_RESERVATION_NOT_COMMITTED"
    )


def _origin(value: PaperRiskEvent) -> dict[str, Any]:
    assert value.plan_origin_json is not None
    origin = loads_strict(value.plan_origin_json.encode("ascii"))
    assert isinstance(origin, dict)
    return origin


def _discharge(value: PaperRiskEvent, index: int, effect: OrderEffect) -> dict[str, object] | str:
    """The ORIGINAL composed per-effect rule: its row, or the typed refusal code."""
    try:
        return defining._primary_effect_discharge(_EVENT_ID, value, _origin(value), index, effect)
    except PaperPrimaryEffectRefusedError as refusal:
        return refusal.code


def _with_order(value: PaperRiskEvent, order: OrderRecord) -> PaperRiskEvent:
    """The publication with ONE changed fact: its committed order record."""
    return value.model_copy(update={"order_json": _order_json(order)})


def _other_client(client_id: str) -> str:
    """Another valid own client id (the last Crockford character changed)."""
    return client_id[:-1] + ("1" if client_id[-1] == "0" else "0")


# Review round 1, finding 6: one fact changed at a time from the complete valid input. Each
# case goes through the ORIGINAL ``_primary_effect_discharge`` (STEP decode,
# ``_step_reservation``, ``_committed_lifecycle``, ``_reservation_discharge``) unless the
# guard cannot be isolated on that composed path, which its test then says. The mutants,
# each applied alone to paper_risk.py, and the test each turns RED:
# M1 ``_committed_lifecycle`` ignores the cause join (``mine = tuple(item.events)``) and
# M2 drop ``order.state in _RELEASED_ORDER_STATES`` and
# M5 ``_step_reservation`` ignores the ``client_order_id`` binding
#    -> test_discharge_refuses_a_foreign_cause_state_or_client;
# M3 drop ``item.unfilled_units == 0`` and
# M7 RELEASE_RESERVATION drops ``cumulative != 0``
#    -> test_discharge_refuses_working_units_and_filled_reservation_release;
# M4 ``_step_reservation`` ignores ``matches[0].conflicts``
#    -> test_discharge_refuses_a_conflicted_step_item;
# M6 ``_keep_discharge`` drops ``order.state is not OrderState.UNKNOWN``
#    -> test_keep_discharge_refuses_a_non_unknown_committed_order.
_RELEASE_NOT_COMMITTED = "PAPER_PRIMARY_EFFECT_RELEASE_UNFILLED_NOT_COMMITTED"


def _healthy_cancel(
    model: _Model,
) -> tuple[PaperRiskEvent, OrderEffect, dict[str, object]]:
    _calculation, canceled = _canceled(model)
    release = OrderEffect(EffectKind.RELEASE_UNFILLED, model[3].quantity)
    healthy = _discharge(canceled, 0, release)
    assert isinstance(healthy, dict)
    assert (healthy["rule"], healthy["units"]) == ("H1_TERMINAL_IN_PUBLICATION", "0/1")
    return canceled, release, healthy


def test_discharge_refuses_a_foreign_cause_state_or_client(model: _Model) -> None:
    """M1, M2 and M5 above, each on the composed original path."""
    canceled, release, _healthy = _healthy_cancel(model)
    order, item, facts = _rule_inputs(canceled, model)
    not_committed = _RELEASE_NOT_COMMITTED

    # M1: the STEP's terminal fact was committed by ANOTHER publication's evidence.
    for donor_build in (_canceled_without_quantity, _acked):
        _donor_calculation, donor = donor_build(model)
        assert donor.order_evidence_json != canceled.order_evidence_json
        foreign = canceled.model_copy(update={"order_evidence_json": donor.order_evidence_json})
        _order, foreign_item, foreign_facts = _rule_inputs(foreign, model)
        assert foreign_item == item
        assert foreign_facts.cause != facts.cause
        assert (foreign_facts.terminal, foreign_facts.unknown) == ((), ())
        assert any(event.kind is ReservationEventKind.TERMINAL for event in item.events)
        assert _discharge(foreign, 0, release) == not_committed, donor_build

    # M2: an otherwise released item under a non-terminal committed order state.
    for state in (OrderState.ACKED, OrderState.UNKNOWN):
        assert _discharge(_with_order(canceled, replace(order, state=state)), 0, release) == (
            not_committed
        ), state

    # M5: the committed order names another own client id than the STEP item's binding.
    other = replace(order, client_id=_other_client(order.client_id))
    assert other.client_id != order.client_id
    assert _discharge(_with_order(canceled, other), 0, release) == (
        "PAPER_PRIMARY_EFFECT_RESERVATION_STEP_REQUIRED"
    )


def test_discharge_refuses_working_units_and_filled_reservation_release(model: _Model) -> None:
    """M3 and M7 above, at the rule boundary with facts the ORIGINAL producers made.

    M3 is isolated only at ``_reservation_discharge``: on the composed path the
    cause-filtered terminal fact is itself an event of the item, so ``unfilled_units`` is
    0 there and M3 is equivalent to M1's guard (lesson 46).
    """
    canceled, release, _healthy = _healthy_cancel(model)
    order, _item_canceled, facts = _rule_inputs(canceled, model)
    quantity = model[3].quantity

    # M3: a working item (a fill, no terminal) with the cancel's own terminal facts.
    partial_calculation, _partial_value = _partial(model)
    working = _item(partial_calculation)
    assert working.unfilled_units != 0
    assert defining._reservation_discharge(release, order, working, facts) == (
        _RELEASE_NOT_COMMITTED
    )

    # M7: a terminal fact with filled units, committed by the ORIGINAL H1 producer onto the
    # partially filled item (the cancel's own terminal event, its units = the fill).
    terminal = facts.terminal[0]
    assert partial_calculation.after is not None
    half = quantity / 2
    final = replace(terminal, units=Fraction(half))
    filled = confirm_terminal(
        partial_calculation.after.books[RiskBook.PAPER].ledger,
        working.spec.original.reservation_id,
        final,
    )
    assert filled.changed
    assert not filled.faults
    (filled_item,) = filled.ledger.items
    assert filled_item.unfilled_units == 0
    filled_facts = defining._committed_lifecycle(canceled, model[2], filled_item)
    assert filled_facts.terminal == (final,)
    filled_order = replace(order, cumulative_quantity=half)
    assert defining._reservation_discharge(
        OrderEffect(EffectKind.RELEASE_UNFILLED, quantity - half),
        filled_order,
        filled_item,
        filled_facts,
    ) == ("H1_TERMINAL_IN_PUBLICATION", Fraction(half))
    assert (
        defining._reservation_discharge(
            OrderEffect(EffectKind.RELEASE_RESERVATION), filled_order, filled_item, filled_facts
        )
        == "PAPER_PRIMARY_EFFECT_RELEASE_RESERVATION_NOT_COMMITTED"
    )


def test_discharge_refuses_a_conflicted_step_item(
    model: _Model, monkeypatch: pytest.MonkeyPatch
) -> None:
    """M4 above. The conflict is made by the ORIGINAL H1 producer (the same terminal fact
    replayed with other units -> CONTENT_CONFLICT); only the decoded STEP item changes."""
    canceled, release, healthy = _healthy_cancel(model)
    _order, item, facts = _rule_inputs(canceled, model)
    calculation, _value = _canceled(model)
    terminal = facts.terminal[0]
    assert calculation.after is not None
    assert terminal.units is not None
    transition = confirm_terminal(
        calculation.after.books[RiskBook.PAPER].ledger,
        item.spec.original.reservation_id,
        replace(terminal, units=terminal.units + 1),
    )
    assert transition.changed
    assert transition.faults
    (conflicted,) = transition.ledger.items
    assert conflicted.conflicts
    assert (conflicted.spec, conflicted.binding, conflicted.events) == (
        item.spec,
        item.binding,
        item.events,
    )
    original_decode = decode_paper_step
    assert vars(defining)["decode_paper_step"] is original_decode

    def decode_with_conflict(data: bytes) -> Any:
        step = original_decode(data)
        replaced = tuple(
            (index, conflicted if entry == item else entry) for index, entry in step.ledger_items
        )
        assert sum(entry is conflicted for _index, entry in replaced) == 1
        return replace(step, ledger_items=replaced)

    with monkeypatch.context() as patch:
        patch.setattr(defining, "decode_paper_step", decode_with_conflict)
        assert _discharge(canceled, 0, release) == "PAPER_PRIMARY_EFFECT_RESERVATION_STEP_REQUIRED"
    assert vars(defining)["decode_paper_step"] is original_decode
    assert _discharge(canceled, 0, release) == healthy


def test_keep_discharge_refuses_a_non_unknown_committed_order(model: _Model) -> None:
    """M6 above: KEEP on an UNKNOWN lifecycle whose committed order is not UNKNOWN."""
    _calculation, canceled = _canceled(model)
    _order, item, _facts = _rule_inputs(canceled, model)
    _unknown_calculation, unknown = _unknown(model)
    keep = OrderEffect(EffectKind.KEEP_RESERVATION)
    assert _discharge(unknown, 1, keep) == {
        "rule": "H1_UNKNOWN_IN_PUBLICATION",
        "reservation_id": item.spec.original.reservation_id,
        "reservation_event_id": _rule_inputs(unknown, model)[2].cause,
        "units": None,
    }
    assert unknown.order_json is not None
    unknown_order = TypeAdapter(OrderRecord).validate_json(unknown.order_json, strict=True)
    assert _discharge(
        _with_order(unknown, replace(unknown_order, state=OrderState.ACKED)), 1, keep
    ) == ("PAPER_PRIMARY_EFFECT_KEEP_RESERVATION_NOT_COMMITTED")


def test_reservation_effect_needs_its_own_applied_step(
    model: _Model, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Head-vs-event and DUPLICATE findings.

    Mutants: read the reservation from any other state when the publication has no STEP, or
    let a DUPLICATE delivery discharge -> the matching refusal below goes RED.
    """
    _calculation, canceled = _canceled(model)
    assert canceled.plan_origin_json is not None
    origin = loads_strict(canceled.plan_origin_json.encode("ascii"))
    assert isinstance(origin, dict)
    effect = OrderEffect(EffectKind.RELEASE_UNFILLED, model[3].quantity)
    row = defining._primary_effect_discharge(_EVENT_ID, canceled, origin, 0, effect)
    assert row["rule"] == "H1_TERMINAL_IN_PUBLICATION"
    assert row["units"] == "0/1"

    stripped = canceled.model_copy(
        update={"risk_codec": "UNCHANGED", "risk_json": None, "risk_payload_sha256": None}
    )
    with pytest.raises(PaperPrimaryEffectRefusedError) as caught:
        defining._primary_effect_discharge(_EVENT_ID, stripped, origin, 0, effect)
    assert caught.value.code == "PAPER_PRIMARY_EFFECT_RESERVATION_STEP_REQUIRED"

    with pytest.raises(PaperPrimaryEffectRefusedError) as caught:
        defining._primary_effect_discharge(
            _EVENT_ID, canceled, origin | {"disposition": "DUPLICATE"}, 0, effect
        )
    assert caught.value.code == "PAPER_PRIMARY_EFFECT_DUPLICATE_COMMITTED_NO_LIFECYCLE"

    # A genuine DUPLICATE delivery from the original producer commits no lifecycle STEP and
    # still owes its own debt; even with the synthetic VERIFY stand-in it never discharges.
    calculation, duplicate = _unknown(model, disposition="DUPLICATE")
    assert calculation.step is None
    assert primary_effect_debt(_EVENT_ID, duplicate) is not None
    with synthetic_verify_order_discharge(monkeypatch):
        refusal = _refusal(duplicate)
    assert refusal.kind is EffectKind.FREEZE_ENTRY
    assert duplicate.plan_origin_json is not None
    duplicate_origin = loads_strict(duplicate.plan_origin_json.encode("ascii"))
    assert isinstance(duplicate_origin, dict)
    with pytest.raises(PaperPrimaryEffectRefusedError) as caught:
        defining._primary_effect_discharge(
            _EVENT_ID, duplicate, duplicate_origin, 1, OrderEffect(EffectKind.KEEP_RESERVATION)
        )
    assert caught.value.code == "PAPER_PRIMARY_EFFECT_DUPLICATE_COMMITTED_NO_LIFECYCLE"


def _synthetic_completion(
    model: _Model, monkeypatch: pytest.MonkeyPatch
) -> tuple[PaperRiskEvent, PaperPrimaryEffectCompletion]:
    _calculation, canceled = _canceled(model)
    with synthetic_verify_order_discharge(monkeypatch):
        return canceled, derive_primary_effect_completion(_EVENT_ID, 7, canceled)


def _product_completion(model: _Model) -> tuple[PaperRiskEvent, PaperPrimaryEffectCompletion]:
    """PRODUCT configuration (asserted unpatched) over the reservation-only MODEL shape."""
    assert defining._primary_effect_discharge is _PRODUCT_DISCHARGE
    assert defining._COMPLETION_ROW_KINDS is _PRODUCT_ROW_KINDS
    _calculation, value = _reservation_only(model)
    return value, derive_primary_effect_completion(_EVENT_ID, 7, value)


def test_product_configuration_completes_a_reservation_only_debt_shape(model: _Model) -> None:
    """PRODUCT write derivation and closed codec, no stand-in, over MODEL DATA.

    The debt shape (RELEASE_UNFILLED only) is never emitted by the original STREAM producer
    (measured above), so this is DATA evidence of the product rule and codec, never native
    acceptance. The discharge row is the ORIGINAL rule over the ORIGINAL H1 STEP.

    Mutants: drop the canonical-bytes check, allow an extra field, accept an empty or a
    VERIFY row in the codec, or discharge with any other quantity -> the matching refusal
    or equality goes RED.
    """
    value, completion = _product_completion(model)
    record = model[2]
    assert completion.publication_id == _EVENT_ID
    assert completion.publication_audit_sequence == 7
    assert completion.key() == record.key
    assert (completion.saved_sequence, completion.event_ordinal) == (1, 0)
    assert value.plan_origin_json is not None
    origin = loads_strict(value.plan_origin_json.encode("ascii"))
    assert isinstance(origin, dict)
    assert completion.effects_json == origin["effects_json"]
    rows = loads_strict(completion.discharges_json.encode("ascii"))
    assert isinstance(rows, list)
    assert len(rows) == 1
    assert rows[0]["rule"] == "H1_TERMINAL_IN_PUBLICATION"
    assert rows[0]["units"] == "0/1"
    assert _DIGEST.fullmatch(rows[0]["reservation_event_id"]) is not None
    raw = completion.to_bytes()
    assert PaperPrimaryEffectCompletion.from_bytes(raw) == completion
    with pytest.raises(ValueError, match="PAPER_PRIMARY_EFFECT_COMPLETION_CANONICAL_BYTES"):
        PaperPrimaryEffectCompletion.from_bytes(raw.replace(b'{"', b'{ "', 1))
    plain = loads_strict(raw)
    assert isinstance(plain, dict)
    with pytest.raises(ValidationError):
        PaperPrimaryEffectCompletion.from_bytes(canonical_bytes(plain | {"verdict": "DONE"}))
    for wrong_rows in ("[]", canonical_bytes([rows[0], rows[0]]).decode("ascii")):
        with pytest.raises(ValidationError, match="PAPER_PRIMARY_EFFECT_COMPLETION_ROWS_CHANGED"):
            PaperPrimaryEffectCompletion.from_bytes(
                canonical_bytes(plain | {"discharges_json": wrong_rows})
            )
    verify_effects = canonical_bytes(
        loads_strict(TypeAdapter(tuple[OrderEffect, ...]).dump_json((_VERIFY,)))
    ).decode("ascii")
    with pytest.raises(ValidationError, match="PAPER_PRIMARY_EFFECT_COMPLETION_ROWS_CHANGED"):
        PaperPrimaryEffectCompletion.from_bytes(
            canonical_bytes(plain | {"effects_json": verify_effects})
        )


def test_synthetic_stand_in_rows_are_not_product_completions(
    model: _Model, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The stand-in row the real-Writer test commits is invalid under the product codec.

    Mutant: let the codec accept VERIFY_ORDER rows -> the final refusal goes RED.
    """
    _canceled_value, completion = _synthetic_completion(model, monkeypatch)
    rows = loads_strict(completion.discharges_json.encode("ascii"))
    assert isinstance(rows, list)
    assert [row["rule"] for row in rows] == [
        "H1_TERMINAL_IN_PUBLICATION",
        "H1_UNKNOWN_IN_PUBLICATION",
    ]
    assert rows[1]["reservation_id"] == "SYNTHETIC-TEST-STAND-IN"
    with synthetic_verify_order_discharge(monkeypatch):
        raw = completion.to_bytes()
        assert PaperPrimaryEffectCompletion.from_bytes(raw) == completion
    with pytest.raises(ValidationError, match="PAPER_PRIMARY_EFFECT_COMPLETION_ROWS_CHANGED"):
        PaperPrimaryEffectCompletion.from_bytes(raw)


def _rows(
    debt_value: PaperRiskEvent, completion: PaperPrimaryEffectCompletion
) -> tuple[OutboxEvent, OutboxEvent]:
    debt_payload = loads_strict(debt_value.to_bytes())
    row_payload = loads_strict(completion.to_bytes())
    assert isinstance(debt_payload, dict)
    assert isinstance(row_payload, dict)
    debt = OutboxEvent(5, _EVENT_ID, PAPER_RISK_EVENT_KIND, debt_payload, 7)
    row = OutboxEvent(9, "8" * 64, PAPER_PRIMARY_EFFECT_COMPLETION_KIND, row_payload, 11)
    return row, debt


def test_pure_replay_check_is_as_strong_as_the_write(
    model: _Model, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Replay-weaker-than-write and self-ACK findings, PRODUCT configuration, DATA rows.

    One fact changed at a time from the complete valid input. Mutants: skip the exact
    audit owner tuple (or compare it without types), the audit payload join, the order
    check, the head bound, the kind check or the re-derivation in
    ``check_primary_effect_completion`` -> the matching refusal goes RED. A row with a
    right label and a wrong witness is refused (re-derived, never trusted).
    """
    value, completion = _product_completion(model)
    row, debt = _rows(value, completion)
    assert defining._COMPLETION_AUDIT_OWNER == _OWNER
    head = debt.sequence
    assert (
        check_primary_effect_completion(row, debt, _OWNER, row.payload, head_sequence=head)
        == completion
    )

    def refused(
        changed: OutboxEvent,
        origin: OutboxEvent,
        audit: object,
        code: str,
        *,
        anchor: object = _OWNER,
        head_sequence: int = head,
    ) -> None:
        with pytest.raises(AuditIntegrityError, match=code):
            check_primary_effect_completion(
                changed, origin, anchor, audit, head_sequence=head_sequence
            )

    # The exact audit owner: every anchor column, a missing row and a non-tuple shape.
    owner_code = "PAPER_PRIMARY_EFFECT_COMPLETION_AUDIT_OWNER_CHANGED"
    for position, wrong_column in (
        (0, "PAPER_RISK_PUBLICATION"),
        (1, "LIVE"),
        (2, "paper.other"),
        (3, "core.db"),
        (4, "HUMAN"),
        (5, "0" * 64),
    ):
        anchor = (*_OWNER[:position], wrong_column, *_OWNER[position + 1 :])
        refused(row, debt, row.payload, owner_code, anchor=anchor)
    for wrong_anchor in (None, list(_OWNER), _OWNER[:-1], (*_OWNER, None)):
        refused(row, debt, row.payload, owner_code, anchor=wrong_anchor)
    refused(row, debt, row.payload, owner_code, anchor=(*_OWNER[:5], ""))

    rows = loads_strict(completion.discharges_json.encode("ascii"))
    assert isinstance(rows, list)
    for field, wrong in (
        ("units", "1/1"),
        ("reservation_event_id", "0" * 64),
        ("reservation_id", "another-reservation"),
        ("rule", "H1_UNKNOWN_IN_PUBLICATION"),
    ):
        forged = canonical_bytes([rows[0] | {field: wrong}]).decode("ascii")
        payload = row.payload | {"discharges_json": forged}
        changed = OutboxEvent(row.sequence, row.event_id, row.kind, payload, 11)
        refused(changed, debt, payload, "PAPER_PRIMARY_EFFECT_COMPLETION_CHANGED")
    for field, wrong_value in (
        ("saved_sequence", 2),
        ("event_ordinal", 1),
        ("publication_audit_sequence", 6),
        ("publication_id", "7" * 64),
    ):
        payload = row.payload | {field: wrong_value}
        changed = OutboxEvent(row.sequence, row.event_id, row.kind, payload, 11)
        refused(changed, debt, payload, "PAPER_PRIMARY_EFFECT_COMPLETION_CHANGED")
    # The outbox row and its audit payload must be the same bytes.
    refused(row, debt, row.payload | {"saved_sequence": 2}, "COMPLETION_OUTBOX_CHANGED")
    early = OutboxEvent(5, row.event_id, row.kind, row.payload, 11)
    refused(early, debt, row.payload, "PAPER_PRIMARY_EFFECT_COMPLETION_ORDER_CHANGED")
    early_audit = OutboxEvent(9, row.event_id, row.kind, row.payload, 7)
    refused(early_audit, debt, row.payload, "PAPER_PRIMARY_EFFECT_COMPLETION_ORDER_CHANGED")
    beyond = "PAPER_PRIMARY_EFFECT_COMPLETION_BEYOND_VERIFIED_HEAD"
    refused(row, debt, row.payload, beyond, head_sequence=debt.sequence - 1)
    wrong_kind = OutboxEvent(9, row.event_id, PAPER_RISK_EVENT_KIND, row.payload, 11)
    refused(wrong_kind, debt, row.payload, "PAPER_PRIMARY_EFFECT_COMPLETION_OUTBOX_CHANGED")
    foreign_debt = OutboxEvent(5, _EVENT_ID, row.kind, debt.payload, 7)
    refused(row, foreign_debt, row.payload, "PAPER_PRIMARY_EFFECT_COMPLETION_OUTBOX_CHANGED")
    # The completion names another publication's bytes: an ACKED event owes VERIFY only, so
    # its own derivation refuses and the row RAISES as unverified (never a refusal DATA).
    _calculation, acked = _acked(model)
    acked_payload = loads_strict(acked.to_bytes())
    assert isinstance(acked_payload, dict)
    other = OutboxEvent(5, _EVENT_ID, PAPER_RISK_EVENT_KIND, acked_payload, 7)
    refused(row, other, row.payload, "PAPER_PRIMARY_EFFECT_COMPLETION_UNVERIFIED")
    # The same real cancel publication WITH its VERIFY_ORDER: the reservation-only row does
    # not re-derive (that debt owes more than the row discharges).
    _calculation, canceled = _canceled(model)
    canceled_payload = loads_strict(canceled.to_bytes())
    assert isinstance(canceled_payload, dict)
    whole = OutboxEvent(5, _EVENT_ID, PAPER_RISK_EVENT_KIND, canceled_payload, 7)
    refused(row, whole, row.payload, "PAPER_PRIMARY_EFFECT_COMPLETION_UNVERIFIED")
    # A stand-in row RAISES under the product codec; it is never skipped.
    synthetic_value, synthetic = _synthetic_completion(model, monkeypatch)
    with synthetic_verify_order_discharge(monkeypatch):
        synthetic_row, synthetic_debt = _rows(synthetic_value, synthetic)
    refused(
        synthetic_row,
        synthetic_debt,
        synthetic_row.payload,
        "PAPER_PRIMARY_EFFECT_COMPLETION_UNVERIFIED",
    )


def test_pure_replay_set_check_refuses_a_second_row_for_one_publication(model: _Model) -> None:
    """The shared set check the enumerator calls.

    Mutants: drop the duplicate check -> the second case returns one entry instead of
    raising; skip a non-verifying row -> the mixed case returns instead of raising.
    """
    value, completion = _product_completion(model)
    row, debt = _rows(value, completion)
    entry: tuple[OutboxEvent, OutboxEvent, object, object] = (row, debt, _OWNER, row.payload)
    assert check_primary_effect_completions((entry,), head_sequence=debt.sequence) == {
        _EVENT_ID: (row, completion)
    }
    assert check_primary_effect_completions((), head_sequence=debt.sequence) == {}
    second = OutboxEvent(10, "6" * 64, row.kind, row.payload, 12)
    with pytest.raises(AuditIntegrityError, match="PAPER_PRIMARY_EFFECT_COMPLETION_DUPLICATED"):
        check_primary_effect_completions(
            (entry, (second, debt, _OWNER, row.payload)), head_sequence=debt.sequence
        )
    # One bad row among good ones raises; it never shortens the result.
    with pytest.raises(AuditIntegrityError, match="AUDIT_OWNER_CHANGED"):
        check_primary_effect_completions(
            (entry, (second, debt, None, row.payload)), head_sequence=debt.sequence
        )
    malformed: object
    for malformed in ([entry], (entry[:3],)):
        with pytest.raises(AuditIntegrityError, match="COMPLETION_OUTBOX_CHANGED"):
            check_primary_effect_completions(
                malformed,  # type: ignore[arg-type]
                head_sequence=debt.sequence,
            )


def test_financial_wire_literals_are_independently_pinned() -> None:
    """Keep financial fixture and verdict oracles independent of subject constants."""
    assert PAPER_RISK_EVENT_KIND == "PAPER_RISK_PUBLICATION_V2"
    assert RiskBook.PAPER.value == "PAPER"
    assert ReservationEventKind.TERMINAL.value == "TERMINAL"
    assert ReservationEventKind.UNKNOWN.value == "UNKNOWN"
