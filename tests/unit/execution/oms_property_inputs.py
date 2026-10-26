"""Fresh OP2 native inputs without importing the unit plan/transport test graph.

These are the original deterministic PAPER input facts, never an expected
transition oracle. The separate equality witness binds every field/hash to the
original factories. Per-example producer calls and generated clocks remain real.
"""

from copy import deepcopy
from decimal import Decimal
from functools import lru_cache

from tests.unit.risk.support import make_approval, make_verdict
from trader_domain import exec_machine as machine
from trader_domain.exec_ids import BookLetter, ClientIdRole, DispatchKey, DispatchPurpose, client_id
from trader_domain.guard_wire import AuthorityKind, GateEffect, GateEnvelope, GateOrigin, MarginMode
from trader_domain.risk_intent import IntentOrigin, TimeInForce
from trader_domain.risk_verdict import ApprovalProvenance, ApprovedOrderIntent
from trader_domain.venue_models import OrderRequest, RespType, StpMode, Tif, VenueScope
from trader_domain.venues import venue_of


def _approval() -> ApprovedOrderIntent:
    native = make_approval(time_in_force=TimeInForce.IOC)
    assert native.entry_price is not None
    provenance = ApprovalProvenance(
        origin=IntentOrigin.MANUAL,
        reference_symbol="BTC",
        authority_ref=None,
        authority_kind=None,
        declared_stop=native.stop.trigger_price,
        worst_entry_price=native.entry_price,
        ceiling_set_sha256="a" * 64,
        guard_snapshot_sha256="b" * 64,
        guard_facts_seq=7,
        mark_event_ms=123,
        bracket_sha256="c" * 64,
    )
    return ApprovedOrderIntent.model_validate(
        native.model_copy(update={"provenance": provenance}), strict=True
    ).sealed()


@lru_cache(maxsize=1)
def _templates() -> tuple[machine.IntentRecord, machine.IntentDispatchEvidence]:
    native = _approval()
    verdict = make_verdict()
    scope = VenueScope(book=native.book, venue_id=venue_of(native.venue), segment=native.venue)
    created = native.valid_until_utc_ns - 5_000_000_000
    record = machine.IntentRecord(
        intent_id=native.intent_id,
        scope=scope,
        key=native.key,
        family=native.family,
        origin=GateOrigin.MANUAL,
        created_utc_ns=created,
        ttl_ns=60_000_000_000,
        state=machine.IntentState.APPROVED,
        verdict=verdict,
        approval=native,
        dispatch_keys=(),
        request=None,
        protected_quantity=Decimal(0),
    )
    provenance = native.provenance
    assert provenance is not None
    envelope = GateEnvelope(
        origin=GateOrigin(provenance.origin.value),
        effect=GateEffect.RISK_INCREASING,
        reference_symbol=provenance.reference_symbol,
        authority_ref=provenance.authority_ref,
        authority_kind=None
        if provenance.authority_kind is None
        else AuthorityKind(provenance.authority_kind.value),
        declared_stop=provenance.declared_stop,
        worst_entry_price=provenance.worst_entry_price,
        target_leverage=native.target_leverage,
        margin_type=MarginMode(native.target_margin_type.value),
        ceiling_set_sha256=provenance.ceiling_set_sha256,
        guard_facts_sha256=provenance.guard_snapshot_sha256,
        facts_seq=provenance.guard_facts_seq,
        mark_event_ms=provenance.mark_event_ms,
        bracket_sha256=provenance.bracket_sha256,
    )
    dispatch_key = DispatchKey(native.intent_id, DispatchPurpose.PRIMARY, 0, 0)
    # Original fixture is PAPER; native request validation refuses any mismatch.
    request = OrderRequest(
        scope=scope,
        key=native.key,
        dispatch_key=dispatch_key,
        envelope=envelope,
        client_id=client_id(dispatch_key, ClientIdRole.MAN, BookLetter.PAPER, native.venue, 0),
        side=native.side,
        stp=StpMode.EXPIRE_TAKER,
        resp_type=RespType.RESULT,
        order_type=native.order_kind,
        quantity=native.quantity,
        price=native.entry_price,
        tif=Tif.IOC,
        good_till_date_ms=None,
        reduce_only=False,
    )
    evidence = machine.IntentDispatchEvidence(
        created + 1, created + 1, 5_000_000_000, verdict, request
    )
    return record, evidence


def approved() -> machine.IntentRecord:
    """Fresh exact native copy; no cached producer result or shared mutable input."""
    return deepcopy(_templates()[0])


def tx(own: machine.IntentRecord, *, elapsed_ns: int = 1) -> machine.IntentDispatchEvidence:
    template = _templates()[1]
    return machine.IntentDispatchEvidence(
        own.created_utc_ns + elapsed_ns,
        own.created_utc_ns + elapsed_ns,
        template.max_verdict_age_ns,
        deepcopy(template.recheck),
        deepcopy(template.request),
    )
