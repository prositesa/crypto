"""Pure original plan projection over ordinary external DATA; no native PAPER proof."""

from __future__ import annotations

from typing import TYPE_CHECKING, NamedTuple

import pytest
from pydantic import TypeAdapter

from tests.unit.execution import test_plan as plan_cases
from tests.unit.execution.test_journal_model import make_record
from tests.unit.plans.test_plan_fire_origin import _batch
from tests.unit.risk.input_support import make_spec
from trader.adapters.binance.trade_endpoints import row_for
from trader.store.repos.paper_risk import original_paper_plan_models
from trader_domain.binance_write import build_write_request, frame_sha256
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.exchange_models import OrderKind
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_plan import DispatchPlan, PlanFacts, plan_dispatch
from trader_domain.guard_wire import GateOrigin, WriteRequest, decode, encode
from trader_domain.paper_protection import primary_plan_document
from trader_domain.plan_fire import ORIGIN_V1, ORIGIN_V2, ORIGIN_V3, split_plan_origin
from trader_domain.risk_inputs import InstrumentRiskSpec
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.risk_verdict import ApprovedOrderIntent
from trader_domain.venue_models import OrderRequest
from trader_domain.venue_write_binding import WriteOperation

if TYPE_CHECKING:
    from typing import Literal


class OriginalInputs(NamedTuple):
    approval: ApprovedOrderIntent
    spec: InstrumentRiskSpec
    facts: PlanFacts
    request: OrderRequest
    dispatch: DispatchRecord
    origin: dict[str, object]


def encoded(value: object) -> str:
    return canonical_bytes(
        loads_strict(TypeAdapter(type(value)).dump_json(value, warnings="error"))
    ).decode("ascii")


def inputs() -> OriginalInputs:
    """Reuse sealed E2 operands and the original request/frame/record constructors."""
    approval = plan_cases.approval()
    spec, facts = make_spec(), plan_cases.facts(approval)
    planned = plan_dispatch(approval, spec, facts)
    assert isinstance(planned, DispatchPlan)
    request = planned.request
    wire = build_write_request(
        WriteOperation.ORDER_NEW,
        request,
        endpoint_id=row_for(request.scope.segment, WriteOperation.ORDER_NEW).endpoint_id,
        request_id="controlled-entry-models-data",
        client_id=request.client_id,
        envelope=request.envelope,
    )
    raw = encode(wire)
    dispatch = make_record(
        key=request.dispatch_key,
        scope=request.scope,
        instrument=request.key,
        family=approval.family,
        kind=OrderKind.ORDER,
        client_id=request.client_id,
        canonical_request=raw,
        request_hash=frame_sha256(wire),
        gate_request_sha256=frame_sha256(wire),
        side=request.side,
        quantity=request.quantity,
        reduce_only=request.reduce_only,
        origin=GateOrigin.MANUAL,
    )
    origin: dict[str, object] = {
        "format": ORIGIN_V1,
        "approval_json": encoded(approval),
        "spec_json": encoded(spec),
        "facts_json": encoded(facts),
        "request_json": encoded(request),
        "record_json": canonical_bytes(dispatch.body()).decode("ascii"),
    }
    return OriginalInputs(approval, spec, facts, request, dispatch, origin)


def document(origin: dict[str, object]) -> dict[str, object]:
    return primary_plan_document(canonical_bytes(origin).decode("ascii"))


def field_document(origin: dict[str, object], field: str) -> dict[str, object]:
    text = origin[field]
    assert isinstance(text, str)
    value = loads_strict(text.encode("ascii"))
    assert isinstance(value, dict)
    return value


def test_original_v1_projection_retains_sealed_models_and_dispatch_without_inventing_intent() -> (
    None
):
    original = inputs()
    models = original_paper_plan_models(document(original.origin))
    assert type(models.approval) is ApprovedOrderIntent
    assert type(models.spec) is InstrumentRiskSpec
    assert type(models.facts) is PlanFacts
    assert type(models.request) is OrderRequest
    assert type(models.dispatch) is DispatchRecord
    assert models.approval == original.approval
    assert models.spec == original.spec
    assert models.facts == original.facts
    assert models.request == original.request
    assert models.dispatch == original.dispatch
    assert models.approval.book is RiskBook.PAPER
    models.approval.verify()
    assert models.dispatch.canonical_request == original.dispatch.canonical_request
    wire = decode(WriteRequest, models.dispatch.canonical_request)
    assert wire.envelope == models.request.envelope
    assert wire.intent_id == models.approval.intent_id


@pytest.mark.parametrize("management", [False, True])
@pytest.mark.parametrize("fire", [False, True])
def test_closed_v1_v2_v3_views_keep_full_metadata_and_pending_intent_in_original_codecs(
    *, management: bool, fire: bool
) -> None:
    original = inputs()
    origin = dict(original.origin)
    origin["format"] = ORIGIN_V2 if management else ORIGIN_V1
    # This opaque historical metadata is deliberately no NativeManagementEntryOrigin.
    # The original Core decoder, not this financial projection, owns that contract.
    management_json = canonical_bytes({"retained": "historical-management-data"}).decode("ascii")
    if management:
        origin["management_entry_json"] = management_json
    pending = _batch()
    if fire:
        origin["format"] = ORIGIN_V3
        origin["pending_plan_fire_json"] = pending.canonical_bytes().decode("ascii")
    raw = canonical_bytes(origin)
    view = primary_plan_document(raw.decode("ascii"))
    models = original_paper_plan_models(view)
    assert models.dispatch == original.dispatch
    assert models.approval == original.approval
    assert ("management_entry_json" in view) is management
    if management:
        assert view["management_entry_json"] == management_json
    legacy, retained_fire = split_plan_origin(raw)
    assert primary_plan_document(legacy.decode("ascii")) == view
    assert canonical_bytes(origin) == raw
    if fire:
        assert retained_fire == pending
        assert retained_fire is not None
        assert retained_fire.intent == pending.intent
        assert isinstance(retained_fire.intent, TradeIntent)
    else:
        assert retained_fire is None


@pytest.mark.parametrize("field", ["approval_json", "spec_json", "facts_json", "request_json"])
def test_external_model_text_must_match_original_canonical_field_bytes(field: str) -> None:
    origin = inputs().origin
    external = dict(origin)
    assert isinstance(external[field], str)
    external[field] = str(external[field]) + " "
    with pytest.raises(ValueError, match="PAPER_RISK_PLAN_MODEL_NONCANONICAL"):
        original_paper_plan_models(document(external))


@pytest.mark.parametrize("invalid", ["missing", "extra", "nontext"])
def test_existing_closed_decoder_rejects_malformed_origin_before_projection(invalid: str) -> None:
    origin = inputs().origin
    external = dict(origin)
    if invalid == "missing":
        external.pop("facts_json")
    elif invalid == "extra":
        external["inferred_intent_json"] = "{}"
    else:
        external["approval_json"] = None
    with pytest.raises(ValueError, match="native plan origin"):
        document(external)


@pytest.mark.parametrize("field", ["spec", "facts", "request", "dispatch", "approval"])
def test_ordinary_external_models_cannot_rebind_the_original_dispatch(field: str) -> None:
    external = dict(inputs().origin)
    if field == "spec":
        value = field_document(external, "spec_json")
        value["symbol"] = "ETHUSDT"
        name = "spec_json"
    elif field == "facts":
        value = field_document(external, "facts_json")
        key = value["dispatch_key"]
        assert isinstance(key, dict)
        value["dispatch_key"] = key | {"intent_id": "ti_" + "1" * 26}
        name = "facts_json"
    elif field == "request":
        value = field_document(external, "request_json")
        value["quantity"] = "0.031"
        name = "request_json"
    elif field == "dispatch":
        value = field_document(external, "record_json")
        value["side"] = "SELL"
        name = "record_json"
    else:
        value = field_document(external, "approval_json")
        value["quantity"] = "0.031"
        name = "approval_json"
    external[name] = canonical_bytes(value).decode("ascii")
    expected = (
        "does not match its hash" if field == "approval" else "PAPER_RISK_PLAN_MODELS_DISAGREE"
    )
    with pytest.raises(ValueError, match=expected):
        original_paper_plan_models(document(external))


@pytest.mark.parametrize("wire_envelope", ["missing", "different"])
def test_external_wire_envelope_stays_bound_to_the_original_order_request(
    wire_envelope: Literal["missing", "different"],
) -> None:
    external = dict(inputs().origin)
    record = field_document(external, "record_json")
    request = record["request"]
    assert isinstance(request, dict)
    if wire_envelope == "missing":
        request["envelope"] = None
    else:
        envelope = request["envelope"]
        assert isinstance(envelope, dict)
        request["envelope"] = envelope | {"guard_facts_sha256": "d" * 64}
    wire = decode(WriteRequest, canonical_bytes(request))
    record["request"] = loads_strict(encode(wire))
    record["request_hash"] = frame_sha256(wire)
    external["record_json"] = canonical_bytes(record).decode("ascii")
    with pytest.raises(ValueError, match="PAPER_RISK_PLAN_MODELS_DISAGREE"):
        original_paper_plan_models(document(external))
