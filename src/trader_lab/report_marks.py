"""Capture original report mark operands without selecting prices or judging risk.

The owner calls these ports at the actual decision, order-ready or native
conditional-trigger cut. Publication, sample, frame and replay times keep their
original domains. Missing marks are report DATA, never a native-close refusal.
Matcher decision/arrival prices are not substituted for mark observations.
"""

from collections.abc import Callable
from enum import StrEnum
from typing import TYPE_CHECKING, Literal

from pydantic import StrictStr, TypeAdapter

from trader_domain.lab_input import RiskSourcePublication
from trader_domain.lab_vocab import LabModel, Nanoseconds, RawDecimal, Ref
from trader_domain.latency_model import Profile
from trader_domain.native_wire import native_wire
from trader_domain.replay_merge import OrderKey
from trader_domain.risk_inputs import MarkSample
from trader_domain.risk_intent import TradeIntent
from trader_domain.venue_core import CoreAlgo, CoreOrder, MarketFrame

if TYPE_CHECKING:
    from trader_lab.finance import ReferenceFinancialBoundary
    from trader_lab.risk_source import NativeRiskSnapshot

_INTENT = TypeAdapter(TradeIntent)
_PUBLICATION = TypeAdapter(RiskSourcePublication)
_ORDER = TypeAdapter(CoreOrder)
_FRAME = TypeAdapter(MarketFrame)
_ALGO = TypeAdapter(CoreAlgo)


class ReportMarkMissing(StrEnum):
    MARKET_UNAVAILABLE = "ORIGINAL_MARKET_UNAVAILABLE"
    MARK_UNAVAILABLE = "ORIGINAL_MARK_UNAVAILABLE"
    NATIVE_FRAME_UNAVAILABLE = "ORIGINAL_NATIVE_FRAME_UNAVAILABLE"


class ReportDecisionMark(LabModel):
    format: Literal["P12_REPORT_DECISION_MARK_V1"] = "P12_REPORT_DECISION_MARK_V1"
    profile: Profile
    intent: TradeIntent
    boundary: OrderKey
    query_utc_ns: Nanoseconds
    risk_publication: RiskSourcePublication
    mark: MarkSample | None
    missing: tuple[ReportMarkMissing, ...]


class _NativeOrderMark(LabModel):
    profile: Profile
    order_id: Ref
    intent_id: Ref
    ready_utc_ns: Nanoseconds
    captured_utc_ns: Nanoseconds
    original_order_json: StrictStr
    original_frame_json: StrictStr | None
    original_boundary_json: StrictStr
    mark_price: RawDecimal | None
    mark_as_of_utc_ns: Nanoseconds | None
    missing: tuple[ReportMarkMissing, ...]


class ReportArrivalMark(_NativeOrderMark):
    format: Literal["P12_REPORT_ARRIVAL_MARK_V1"] = "P12_REPORT_ARRIVAL_MARK_V1"


class ReportExitMark(_NativeOrderMark):
    format: Literal["P12_REPORT_EXIT_MARK_V1"] = "P12_REPORT_EXIT_MARK_V1"
    algo_id: Ref
    child_order_id: Ref
    decision_utc_ns: Nanoseconds
    original_algo_json: StrictStr


class _CaptureBudget:
    def __init__(self, maximum: int, checkpoint: Callable[[], None]) -> None:
        if type(maximum) is not int or maximum <= 0:
            raise ValueError("REPORT_MARK_POSITIVE_BYTE_ALLOCATION_REQUIRED")
        self.maximum, self.remaining, self.checkpoint = maximum, maximum, checkpoint
        checkpoint()

    def encode[T](self, adapter: TypeAdapter[T], value: T) -> str:
        self.checkpoint()
        text = native_wire(adapter, value)
        self.remaining -= len(text.encode("ascii"))
        if self.remaining < 0:
            raise ValueError("REPORT_MARK_ORIGINAL_DOCUMENT_BYTE_ALLOCATION_EXHAUSTED")
        self.checkpoint()
        return text

    def finish[T: LabModel](self, source: T) -> T:
        self.checkpoint()
        size = len(source.canonical_bytes())
        if size > self.maximum:
            raise ValueError("REPORT_MARK_OUTPUT_BYTE_ALLOCATION_EXHAUSTED")
        self.checkpoint()
        return source


def _order_sources(
    order: CoreOrder,
    frame: MarketFrame | None,
    boundary: "ReferenceFinancialBoundary",
    budget: _CaptureBudget,
) -> tuple[str, str | None, str]:
    original_order = budget.encode(_ORDER, order)
    original_frame = None if frame is None else budget.encode(_FRAME, frame)
    original_boundary = budget.encode(TypeAdapter(type(boundary)), boundary)
    return original_order, original_frame, original_boundary


def capture_decision_mark(
    intent: TradeIntent,
    snapshot: "NativeRiskSnapshot",
    *,
    profile: Profile,
    boundary: OrderKey,
    query_utc_ns: int,
    max_source_bytes: int,
    checkpoint: Callable[[], None],
) -> ReportDecisionMark:
    """Copy the owner's selected native publication and its unchanged mark sample.

    This also supports an actual management intent with no market operands.
    Query/sample/publication coordinates expose future or old DATA without a
    new freshness answer or timestamp renewal.
    """
    budget = _CaptureBudget(max_source_bytes, checkpoint)
    budget.encode(_INTENT, intent)
    budget.encode(_PUBLICATION, snapshot.publication)
    market = snapshot.inputs.market(intent.instrument_key)
    mark = None if market is None else market.mark
    missing: tuple[ReportMarkMissing, ...] = ()
    if market is None:
        missing = (ReportMarkMissing.MARKET_UNAVAILABLE,)
    elif mark is None:
        missing = (ReportMarkMissing.MARK_UNAVAILABLE,)
    return budget.finish(
        ReportDecisionMark(
            profile=profile,
            intent=intent,
            boundary=boundary,
            query_utc_ns=query_utc_ns,
            risk_publication=snapshot.publication,
            mark=mark,
            missing=missing,
        )
    )


def capture_arrival_mark(
    order: CoreOrder,
    frame: MarketFrame | None,
    *,
    profile: Profile,
    boundary: "ReferenceFinancialBoundary",
    max_source_bytes: int,
    checkpoint: Callable[[], None],
) -> ReportArrivalMark:
    """Capture the actual native ready cut; a later maker fill is not arrival.

    The owner supplies the frame actually held at this cut, including its old
    UTC when no newer frame exists. Boundary availability stays the original
    replay fact, including None; it is not a manufactured book receipt.
    """
    budget = _CaptureBudget(max_source_bytes, checkpoint)
    original_order, original_frame, original_boundary = _order_sources(
        order, frame, boundary, budget
    )
    return budget.finish(
        ReportArrivalMark(
            profile=profile,
            order_id=order.order_id,
            intent_id=order.request.dispatch_key.intent_id,
            ready_utc_ns=order.ready_ns,
            captured_utc_ns=boundary.processed_ns,
            original_order_json=original_order,
            original_frame_json=original_frame,
            original_boundary_json=original_boundary,
            mark_price=None if frame is None else frame.mark_price,
            mark_as_of_utc_ns=None if frame is None else frame.utc_ns,
            missing=() if frame is not None else (ReportMarkMissing.NATIVE_FRAME_UNAVAILABLE,),
        )
    )


def capture_trigger_mark(
    algo: CoreAlgo,
    child: CoreOrder,
    frame: MarketFrame | None,
    *,
    profile: Profile,
    boundary: "ReferenceFinancialBoundary",
    max_source_bytes: int,
    checkpoint: Callable[[], None],
) -> ReportExitMark:
    """Retain the frame used by the owner's actual native conditional trigger.

    Call at the original trigger/child operation, before a later frame can
    replace its operands. No stop price, child fill or matcher price supplies a
    missing mark, and this capture does not authorize or reevaluate an exit.
    """
    budget = _CaptureBudget(max_source_bytes, checkpoint)
    original_algo = budget.encode(_ALGO, algo)
    original_order, original_frame, original_boundary = _order_sources(
        child, frame, boundary, budget
    )
    return budget.finish(
        ReportExitMark(
            profile=profile,
            order_id=child.order_id,
            intent_id=child.request.dispatch_key.intent_id,
            ready_utc_ns=child.ready_ns,
            captured_utc_ns=boundary.processed_ns,
            original_order_json=original_order,
            original_frame_json=original_frame,
            original_boundary_json=original_boundary,
            mark_price=None if frame is None else frame.mark_price,
            mark_as_of_utc_ns=None if frame is None else frame.utc_ns,
            missing=() if frame is not None else (ReportMarkMissing.NATIVE_FRAME_UNAVAILABLE,),
            algo_id=algo.algo_id,
            child_order_id=child.order_id,
            decision_utc_ns=algo.updated_ns,
            original_algo_json=original_algo,
        )
    )
