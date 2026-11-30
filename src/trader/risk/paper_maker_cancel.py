"""Closed additive maker-child cancel origin; zero-fill cancel v1 is unchanged."""

from __future__ import annotations

from typing import Any

from pydantic import TypeAdapter

from trader.risk.memory_store import InvalidCommit
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_machine import OrderRecord, OrderState
from trader_domain.exec_plan import DispatchPlan, PlanFacts, plan_dispatch, slice_request
from trader_domain.guard_wire import GateOrigin, WriteRequest, decode
from trader_domain.risk_inputs import InstrumentRiskSpec
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_verdict import ApprovedOrderIntent
from trader_domain.venue_models import CancelRequest, OrderRequest, OrderStore, Tif

MAKER_CANCEL_FORMAT = "trader.native-paper-maker-cancel-origin.v1"
SLICE_PLAN_FORMAT = "trader.native-paper-slice-plan-origin.v1"


def original_plan(text: str) -> dict[str, Any]:
    raw = text.encode("ascii")
    value = loads_strict(raw)
    if not isinstance(value, dict) or canonical_bytes(value) != raw:
        raise InvalidCommit("PAPER_MAKER_CANONICAL_ORIGINAL_PLAN_REQUIRED")
    if value.get("format") == SLICE_PLAN_FORMAT:
        if set(value) != {"format", "plan_origin_json", "continuation_json"}:
            raise InvalidCommit("PAPER_SLICE_CLOSED_ORIGINAL_PLAN_REQUIRED")
        value = loads_strict(value["plan_origin_json"].encode("ascii"))
    if not isinstance(value, dict) or value.get("format") != "trader.native-plan-origin.v1":
        raise InvalidCommit("PAPER_MAKER_ORIGINAL_PLAN_REQUIRED")
    return value


def maker_cancel_due(text: str, record: DispatchRecord) -> int:
    """Replay the genuine DispatchPlan, including its original immutable maker TTL."""
    plan = original_plan(text)
    approved = TypeAdapter(ApprovedOrderIntent).validate_json(plan["approval_json"], strict=True)
    spec = TypeAdapter(InstrumentRiskSpec).validate_json(plan["spec_json"], strict=True)
    facts = TypeAdapter(PlanFacts).validate_json(plan["facts_json"], strict=True)
    request = TypeAdapter(OrderRequest).validate_json(plan["request_json"], strict=True)
    dispatched = plan_dispatch(approved, spec, facts)
    if type(dispatched) is not DispatchPlan or record.quantity is None:
        raise InvalidCommit("PAPER_MAKER_ORIGINAL_DISPATCH_PLAN_REQUIRED")
    child = slice_request(dispatched.request, record.quantity, spec, market=False)
    if (
        child != request
        or plan["record_json"] != canonical_bytes(record.body()).decode("ascii")
        or request.tif is not Tif.GTX
        or dispatched.entry_cancel_due_mono_ns is None
    ):
        raise InvalidCommit("PAPER_MAKER_ORIGINAL_DISPATCH_TTL_CHANGED")
    return dispatched.entry_cancel_due_mono_ns


def native_maker_cancel_data(
    text: str,
) -> tuple[dict[str, Any], DispatchRecord, OrderRecord, OrderRecord, CancelRequest, DispatchRecord]:
    raw = text.encode("ascii")
    value = loads_strict(raw)
    fields = {
        "format",
        "phase",
        "primary_json",
        "initial_order_json",
        "current_order_json",
        "request_json",
        "record_json",
        "outcome_json",
        "maker_plan_json",
        "reason",
    }
    if (
        not isinstance(value, dict)
        or set(value) != fields
        or canonical_bytes(value) != raw
        or value["format"] != MAKER_CANCEL_FORMAT
        or value["phase"] not in {"TX1", "TX2", "O2", "PROTECTION_OUTCOME"}
        or value["reason"] not in {"TTL", "STOP"}
        or any(type(value[field]) is not str for field in fields - {"outcome_json"})
        or ((value["phase"] == "PROTECTION_OUTCOME") != (value["outcome_json"] is not None))
    ):
        raise InvalidCommit("PAPER_MAKER_CANCEL_CLOSED_ORIGIN_REQUIRED")
    primary = DispatchRecord.from_body(loads_strict(value["primary_json"].encode("ascii")))
    initial = TypeAdapter(OrderRecord).validate_json(value["initial_order_json"], strict=True)
    current = TypeAdapter(OrderRecord).validate_json(value["current_order_json"], strict=True)
    request = TypeAdapter(CancelRequest).validate_json(value["request_json"], strict=True)
    record = DispatchRecord.from_body(loads_strict(value["record_json"].encode("ascii")))
    plan = original_plan(value["maker_plan_json"])
    facts = TypeAdapter(PlanFacts).validate_json(plan["facts_json"], strict=True)
    planned = TypeAdapter(OrderRequest).validate_json(plan["request_json"], strict=True)

    def identities(order: OrderRecord) -> tuple[object, ...]:
        return (
            order.scope,
            order.key,
            order.family,
            order.client_id,
            order.order_id,
            order.quantity,
            order.cumulative_quantity,
        )

    working = {OrderState.ACKED, OrderState.PARTIALLY_FILLED}
    if (
        primary.key.purpose is not DispatchPurpose.PRIMARY
        or primary.scope.book is not RiskBook.PAPER
        or primary.reduce_only
        or primary.safety_exit
        or primary.client_id != initial.client_id
        or primary.quantity != initial.quantity
        or initial.scope != primary.scope
        or initial.key != primary.instrument
        or initial.family != primary.family
        or initial.state not in working
        or initial.order_id is None
        or not 0 <= initial.cumulative_quantity < initial.quantity
        or identities(current) != identities(initial)
        or (
            current.state is not OrderState.CANCELED
            if value["phase"] == "PROTECTION_OUTCOME"
            else current.state not in working
        )
        or plan["record_json"] != value["primary_json"]
        or facts.dispatch_key != primary.key
        or facts.scope != primary.scope
        or planned.dispatch_key != primary.key
        or planned.client_id != primary.client_id
        or planned.quantity != primary.quantity
        or planned.tif is not Tif.GTX
        or record.key
        != DispatchKey(primary.key.intent_id, DispatchPurpose.CANCEL_ENTRY, 0, primary.key.slice)
        or record.scope != primary.scope
        or record.instrument != primary.instrument
        or record.family != primary.family
        or record.origin is not GateOrigin.SYSTEM
        or record.trade_id is not None
        or not record.safety_exit
        or record.reduce_only
        or any(
            item is not None
            for item in (record.kind, record.client_id, record.side, record.quantity)
        )
        or request.dispatch_key != record.key
        or request.scope != primary.scope
        or request.key != primary.instrument
        or request.store is not OrderStore.ORDER
        or request.client_id != primary.client_id
        or request.venue_order_id is not None
    ):
        raise InvalidCommit("PAPER_MAKER_CANCEL_EXACT_OWN_CHILD_REQUIRED")
    wire = decode(WriteRequest, record.canonical_request)
    if (
        wire.params.get("origClientOrderId") != primary.client_id
        or wire.params.get("symbol") != primary.instrument.symbol
        or "orderId" in wire.params
        or wire.envelope is not None
    ):
        raise InvalidCommit("PAPER_MAKER_CANCEL_CANONICAL_WIRE_REQUIRED")
    if value["phase"] == "PROTECTION_OUTCOME":
        outcome = loads_strict(value["outcome_json"].encode("ascii"))
        if (
            not isinstance(outcome, dict)
            or set(outcome)
            != {
                "publication_id",
                "saved_event_id",
                "saved_sequence",
                "transition_sha256",
                "primary_order_json",
            }
            or canonical_bytes(outcome).decode("ascii") != value["outcome_json"]
            or type(outcome["saved_sequence"]) is not int
            or outcome["saved_sequence"] < 0
            or outcome["primary_order_json"] != value["current_order_json"]
            or any(
                type(outcome[name]) is not str
                for name in ("publication_id", "saved_event_id", "transition_sha256")
            )
        ):
            raise InvalidCommit("PAPER_MAKER_CANCEL_ORIGINAL_OUTCOME_REQUIRED")
    return value, primary, initial, current, request, record
