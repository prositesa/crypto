"""Closed protection journal DATA shared by native calculation and replay.

This codec has no Source, Store, actor, clock, lock or publication authority.
Its caller must join these bytes to the original committed PRIMARY obligation.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from fractions import Fraction
from typing import TYPE_CHECKING, Any

from pydantic import TypeAdapter

from trader_domain.binance_write import build_write_request, frame_sha256
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.exchange_models import OrderKind as JournalOrderKind
from trader_domain.exchange_models import OrderStatus
from trader_domain.exec_ids import DispatchPurpose, Ownership
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_machine import TradeRecord
from trader_domain.exec_plan import PlanFacts
from trader_domain.financial_job_scope import once_by_bytes
from trader_domain.guard_wire import GateEffect, GateOrigin, WriteRequest, decode, encode
from trader_domain.plan_fire import split_plan_origin
from trader_domain.risk_inputs import InstrumentRiskSpec
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_verdict import ApprovedOrderIntent
from trader_domain.user_events import OrderEvent
from trader_domain.venue_models import (
    AlgoRequest,
    CancelRequest,
    OrderRequest,
    OrderStore,
    OrderType,
)
from trader_domain.venue_write_binding import WriteOperation

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from trader_domain.paper_ports import PaperDelivery
    from trader_domain.venue_core import CoreOrder
    from trader_domain.venue_models import VenueFill

_PUBLICATION_HEX_LENGTH = 64


@dataclass(frozen=True, slots=True)
class PrimaryPlanFields:
    """Strictly decoded immutable PRIMARY plan DATA, never current origin authority."""

    approval: ApprovedOrderIntent
    spec: InstrumentRiskSpec
    facts: PlanFacts
    request: OrderRequest


@dataclass(slots=True)
class _LastPlanFields:
    text: str | None = None
    value: PrimaryPlanFields | None = None


def primary_plan_fields(text: str, build: Callable[[], PrimaryPlanFields]) -> PrimaryPlanFields:
    """Reuse only the last exact plan's immutable fields inside this owned job.

    One constant-key slot replaces its previous value, including during full
    recovery; it never retains every historical plan. Outside the existing
    financial job scope each call builds afresh. A failed build installs nothing.
    """
    last = once_by_bytes("paper_protection.primary_plan_fields_last", "", _LastPlanFields)
    if last.text == text and last.value is not None:
        return last.value
    value = build()
    last.text, last.value = text, value
    return value


@dataclass(frozen=True, slots=True)
class ProtectionJournalData:
    phase: str
    primary_publication_id: str
    event_ordinal: int
    plan_json: str
    boot_id: str
    cover_json: str
    request: AlgoRequest | OrderRequest | CancelRequest
    record: DispatchRecord
    outcome_json: str | None


def _document(raw: str) -> dict[str, Any]:
    if type(raw) is not str:
        raise ValueError("PAPER_PROTECTION_CANONICAL_JSON_REQUIRED")
    data = loads_strict(raw.encode("ascii"))
    if type(data) is not dict or canonical_bytes(data) != raw.encode("ascii"):
        raise ValueError("PAPER_PROTECTION_CANONICAL_OBJECT_REQUIRED")
    return data


def protection_journal_data(text: str) -> ProtectionJournalData:
    """Decode equal immutable protection DATA once inside this synchronous job."""
    return once_by_bytes(
        "paper_protection.protection_journal_data",
        text,
        lambda: _protection_journal_data_full(text),
    )


def _protection_journal_data_full(text: str) -> ProtectionJournalData:  # noqa: C901, PLR0912, PLR0915 -- One closed schema joins the original plan, cover and immutable SYSTEM wire.
    data = _document(text)
    fields = {
        "format",
        "phase",
        "primary_publication_id",
        "event_ordinal",
        "plan_json",
        "boot_id",
        "cover_json",
        "request_json",
        "record_json",
        "outcome_json",
    }
    if (
        set(data) != fields
        or data["format"] != "trader.native-paper-protection-origin.v1"
        or data["phase"] not in {"TX1", "TX2", "O2", "PROTECTION_OUTCOME"}
        or type(data["event_ordinal"]) is not int
        or data["event_ordinal"] < 0
        or any(type(data[name]) is not str for name in fields - {"event_ordinal", "outcome_json"})
        or len(data["primary_publication_id"]) != _PUBLICATION_HEX_LENGTH
        or any(c not in "0123456789abcdef" for c in data["primary_publication_id"])
        or not data["boot_id"]
        or ((data["phase"] == "PROTECTION_OUTCOME") != (data["outcome_json"] is not None))
        or (data["outcome_json"] is not None and type(data["outcome_json"]) is not str)
    ):
        raise ValueError("PAPER_PROTECTION_CLOSED_ORIGIN_FIELDS_REQUIRED")
    plan, cover = _document(data["plan_json"]), _document(data["cover_json"])
    if (
        set(plan)
        != {
            "format",
            "approval_json",
            "spec_json",
            "facts_json",
            "request_json",
            "record_json",
        }
        or plan["format"] != "trader.native-plan-origin.v1"
    ):
        raise ValueError("PAPER_PROTECTION_ORIGINAL_PLAN_REQUIRED")

    def build_plan() -> PrimaryPlanFields:
        approval = TypeAdapter(ApprovedOrderIntent).validate_json(
            plan["approval_json"], strict=True
        )
        spec = TypeAdapter(InstrumentRiskSpec).validate_json(plan["spec_json"], strict=True)
        facts = TypeAdapter(PlanFacts).validate_json(plan["facts_json"], strict=True)
        entry = TypeAdapter(OrderRequest).validate_json(plan["request_json"], strict=True)
        approval.verify()
        return PrimaryPlanFields(approval, spec, facts, entry)

    decoded_plan = primary_plan_fields(data["plan_json"], build_plan)
    approval, spec, facts, entry = (
        decoded_plan.approval,
        decoded_plan.spec,
        decoded_plan.facts,
        decoded_plan.request,
    )
    primary = DispatchRecord.from_body(_document(plan["record_json"]))
    record = DispatchRecord.from_body(_document(data["record_json"]))
    trade = TypeAdapter(TradeRecord).validate_json(canonical_bytes(cover["trade"]), strict=True)
    binding = cover["binding"]
    if type(binding) is not dict or entry.envelope is None:
        raise ValueError("PAPER_PROTECTION_ORIGINAL_COVER_BINDING_REQUIRED")
    original_trade = TypeAdapter(TradeRecord).validate_json(
        canonical_bytes(binding["trade"]), strict=True
    )
    if (
        primary.key.purpose is not DispatchPurpose.PRIMARY
        or primary.scope.book is not RiskBook.PAPER
        or primary.tx2_boot_id != data["boot_id"]
        or record.scope != primary.scope
        or record.instrument != primary.instrument
        or record.family != primary.family
        or record.key.intent_id != primary.key.intent_id
        or record.origin is not GateOrigin.SYSTEM
        or record.trade_id != trade.trade_id
        or trade.trade_id != "trd_" + primary.key.intent_id.removeprefix("ti_")
        or trade.scope != primary.scope
        or trade.key != primary.instrument
        or trade.family != primary.family
        or trade.stop != approval.stop
        or original_trade.stop != approval.stop
        or trade.entry_client_ids != (primary.client_id,)
        or original_trade.entry_client_ids != trade.entry_client_ids
        or trade.first_fill_mono_ns != original_trade.first_fill_mono_ns
        or trade.protection_deadline_mono_ns != original_trade.protection_deadline_mono_ns
        or cover["deadline_mono_ns"] != original_trade.protection_deadline_mono_ns
        or binding["intent_id"] != primary.key.intent_id
        or canonical_bytes(binding["spec"])
        != canonical_bytes(loads_strict(TypeAdapter(InstrumentRiskSpec).dump_json(spec)))
        or canonical_bytes(binding["capabilities"])
        != canonical_bytes(
            loads_strict(TypeAdapter(type(facts.capabilities)).dump_json(facts.capabilities))
        )
        or trade.reference_price != facts.reference_price
    ):
        raise ValueError("PAPER_PROTECTION_IMMUTABLE_PLAN_TRADE_CHANGED")
    envelope = replace(
        entry.envelope,
        origin=GateOrigin.SYSTEM,
        effect=GateEffect.RISK_REDUCING,
        authority_ref=None,
        authority_kind=None,
        worst_entry_price=None,
        target_leverage=None,
        margin_type=None,
    )
    request: AlgoRequest | OrderRequest | CancelRequest
    if record.key.purpose is DispatchPurpose.PROTECT_STOP:
        request = TypeAdapter(AlgoRequest).validate_json(data["request_json"], strict=True)
        algo = cover.get("algo")
        if (
            type(algo) is not dict
            or canonical_bytes(algo["request"]) != data["request_json"].encode("ascii")
            or request.envelope != envelope
            or record.kind is not JournalOrderKind.ALGO
            or not (request.reduce_only or request.close_position)
        ):
            raise ValueError("PAPER_PROTECTION_ORIGINAL_STOP_REQUEST_REQUIRED")
        verb = WriteOperation.ALGO_NEW
    elif record.key.purpose in {
        DispatchPurpose.EMERGENCY,
        DispatchPurpose.OUTAGE_CLOSE,
        DispatchPurpose.KILL_FLATTEN,
        DispatchPurpose.LIQ_REDUCE,
        DispatchPurpose.EXCESS_CLOSE,
    }:
        request = TypeAdapter(OrderRequest).validate_json(data["request_json"], strict=True)
        if (
            record.kind is not JournalOrderKind.ORDER
            or not record.safety_exit
            or not request.reduce_only
            or request.order_type is not OrderType.MARKET
            or request.envelope != envelope
            or request.side == entry.side
        ):
            raise ValueError("PAPER_PROTECTION_TRUE_REDUCING_MARKET_EXIT_REQUIRED")
        verb = WriteOperation.ORDER_NEW
    elif record.key.purpose in {DispatchPurpose.CLEANUP, DispatchPurpose.CANCEL_ENTRY}:
        request = TypeAdapter(CancelRequest).validate_json(data["request_json"], strict=True)
        own = set(trade.entry_client_ids)
        for algo in (cover.get("algo"), *cover.get("retired", ())):
            if algo is not None:
                own.add(algo["request"]["client_id"])
        own.update(client for _store, client in cover.get("extras", ()))
        if (
            record.kind is not None
            or record.reduce_only
            or request.client_id not in own
            or request.venue_order_id is not None
        ):
            raise ValueError("PAPER_PROTECTION_OWN_CANCEL_TARGET_REQUIRED")
        verb = (
            WriteOperation.ALGO_CANCEL
            if request.store is OrderStore.ALGO
            else WriteOperation.ORDER_CANCEL
        )
    else:
        raise ValueError("PAPER_PROTECTION_DISTINCT_SYSTEM_ROLE_REQUIRED")
    if (
        request.scope != record.scope
        or request.key != record.instrument
        or request.dispatch_key != record.key
    ):
        raise ValueError("PAPER_PROTECTION_EXACT_REQUEST_SCOPE_REQUIRED")
    wire = decode(WriteRequest, record.canonical_request)
    rebuilt = build_write_request(
        verb,
        request,
        endpoint_id=wire.endpoint_id,
        request_id=wire.request_id,
        client_id=wire.client_id,
        envelope=None if isinstance(request, CancelRequest) else envelope,
    )
    if (
        encode(rebuilt) != record.canonical_request
        or frame_sha256(wire) != record.request_hash
        or record.request_hash != record.gate_request_sha256
        or (
            isinstance(request, (AlgoRequest, OrderRequest))
            and (
                record.client_id != request.client_id
                or record.side != request.side
                or record.quantity != request.quantity
                or record.reduce_only != request.reduce_only
            )
        )
        or (
            isinstance(request, CancelRequest)
            and any(value is not None for value in (record.client_id, record.side, record.quantity))
        )
    ):
        raise ValueError("PAPER_PROTECTION_ORIGINAL_CANONICAL_FRAME_REQUIRED")
    return ProtectionJournalData(
        data["phase"],
        data["primary_publication_id"],
        data["event_ordinal"],
        data["plan_json"],
        data["boot_id"],
        data["cover_json"],
        request,
        record,
        data["outcome_json"],
    )


def _child_event_matches(event: OrderEvent, child: CoreOrder) -> bool:
    request = child.request
    return (
        (event.stamp.scope, event.key, event.order_id, event.client_id, event.side)
        == (request.scope, request.key, child.order_id, request.client_id, request.side)
        and event.original_quantity == request.quantity
        and event.reduce_only is True
    )


def _child_fill_index(
    event: OrderEvent, amounts: dict[str, tuple[int, Fraction, VenueFill]]
) -> int:
    if (
        event.status is OrderStatus.NEW
        and event.trade_id is None
        and event.cumulative_quantity == 0
    ):
        return 0
    point = None if event.trade_id is None else amounts.get(event.trade_id)
    if (
        point is None
        or event.cumulative_quantity is None
        or Fraction(event.cumulative_quantity) != point[1]
        or (event.last_quantity, event.last_price) != (point[2].quantity, point[2].price)
    ):
        raise ValueError("PAPER_PROTECTION_CHILD_PROGRESS_FILL_CHANGED")
    return point[0]


def _child_terminal_follows(
    child: CoreOrder,
    later: Iterable[PaperDelivery],
    amounts: dict[str, tuple[int, Fraction, VenueFill]],
    observed: int,
) -> bool:
    for delivery in later:
        row = delivery.event
        if not isinstance(row, OrderEvent) or row.order_id != child.order_id:
            continue
        if not _child_event_matches(row, child):
            raise ValueError("PAPER_PROTECTION_CHILD_PROGRESS_IDENTITY_REQUIRED")
        if row.trade_id is not None or row.status is OrderStatus.NEW:
            next_index = _child_fill_index(row, amounts)
            if not observed <= next_index <= observed + 1:
                raise ValueError("PAPER_PROTECTION_CHILD_PROGRESS_DELIVERY_GAP")
            observed = next_index
        if row.status is child.status:
            return observed == len(amounts) and row.cumulative_quantity == child.executed_quantity
    return False


def terminal_child_fill_prefix(
    event: OrderEvent,
    child: CoreOrder,
    fills: tuple[VenueFill, ...],
    later: Iterable[PaperDelivery],
) -> int:
    """Prove the received prefix and its remaining native events within the same Saved."""
    request = child.request
    identity = (request.scope, request.key, child.order_id, request.client_id, request.side)
    if (
        child.status not in {OrderStatus.FILLED, OrderStatus.CANCELED, OrderStatus.EXPIRED}
        or not request.reduce_only
        or event.status not in {OrderStatus.NEW, OrderStatus.PARTIALLY_FILLED}
        or child.ownership is not Ownership.OWN
        or not _child_event_matches(event, child)
    ):
        raise ValueError("PAPER_PROTECTION_CHILD_PROGRESS_IDENTITY_REQUIRED")
    total = Fraction(0)
    amounts: dict[str, tuple[int, Fraction, VenueFill]] = {}
    for index, fill in enumerate(fills, start=1):
        if (
            (fill.scope, fill.key, fill.order_id, fill.client_id, fill.side) != identity
            or fill.ownership is not Ownership.OWN
            or fill.trade_id in amounts
        ):
            raise ValueError("PAPER_PROTECTION_CHILD_PROGRESS_FILL_CHANGED")
        total += Fraction(fill.quantity)
        amounts[fill.trade_id] = index, total, fill
    if total != child.executed_quantity:
        raise ValueError("PAPER_PROTECTION_CHILD_PROGRESS_TOTAL_CHANGED")

    prefix = _child_fill_index(event, amounts)
    if not _child_terminal_follows(child, later, amounts, prefix):
        raise ValueError("PAPER_PROTECTION_CHILD_TERMINAL_DELIVERY_REQUIRED")
    return prefix


def primary_plan_document(text: str) -> dict[str, Any]:
    """Lossless reader view of v1/v2 inside an unchanged original v3 envelope.

    This only checks the original closed wire shape. Original financial models,
    seals, currentness and same-Writer admission remain with their validators.
    Callers keep text as their stored/cache/history coordinate, never this view.
    """
    legacy, _pending_fire = split_plan_origin(text.encode("ascii"))
    plan = _document(legacy.decode("ascii"))
    plan_fields = {
        "format",
        "approval_json",
        "spec_json",
        "facts_json",
        "request_json",
        "record_json",
    }
    if plan.get("format") == "trader.native-plan-origin.v2":
        plan_fields.add("management_entry_json")
        management_entry_json = plan.get("management_entry_json")
        if type(management_entry_json) is not str:
            raise ValueError("PAPER_PROTECTION_ORIGINAL_MANAGEMENT_ENTRY_REQUIRED")
        _document(management_entry_json)
    if set(plan) != plan_fields or plan.get("format") not in {
        "trader.native-plan-origin.v1",
        "trader.native-plan-origin.v2",
    }:
        raise ValueError("PAPER_PROTECTION_ORIGINAL_PLAN_REQUIRED")

    return plan
