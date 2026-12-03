"""Compile original retained economic operands without creating report authority.

Native financial rows remain the source of fill prices, fees, funding and cash.
Decision and arrival marks must come from their retained original observations;
this module never substitutes a fill, a midpoint or a later market observation.
"""

from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal

from pydantic import TypeAdapter

from trader_domain.exchange_models import PositionDirection, Side
from trader_domain.lab_financial_document import LabFinancialEpisodeDocument
from trader_domain.learn_records import CashEvent, EntryLeg, ExitLeg, ShortfallInput
from trader_domain.native_wire import decode_native_wire
from trader_domain.paper_cash import scalar400_exact
from trader_domain.replay_events import event_order_key
from trader_domain.replay_merge import OrderKey
from trader_domain.risk_intent import TradeIntent
from trader_domain.risk_records import content_hash
from trader_domain.venue_core import CoreAlgo, CoreOrder
from trader_domain.venue_data import core_request_data
from trader_domain.venue_models import OrderRequest
from trader_domain.venues import margin_model_of
from trader_lab.episode_source import EpisodeAcceptedSource
from trader_lab.finance import ReferenceFinanceSnapshot
from trader_lab.report_marks import ReportArrivalMark, ReportDecisionMark, ReportExitMark
from trader_lab.report_source import (
    ReportShortfallSource,
    native_fee_ref,
    report_shortfall_source,
)


@dataclass(frozen=True, slots=True)
class CapturedShortfall:
    """Completed local DATA, or explicit missing operands; never a report or risk grant.

    The caller retains this object before its next checkpoint or observer. A
    completed source must not be recomputed after a processing lifetime ends.
    """

    source: ReportShortfallSource | None
    missing: tuple[str, ...]


def _original_order(mark: ReportArrivalMark | ReportExitMark, actual: CoreOrder) -> bool:
    original = decode_native_wire(TypeAdapter(CoreOrder), mark.original_order_json)
    return (
        original.order_id == actual.order_id
        and original.request == actual.request
        and original.ready_ns == actual.ready_ns
    )


def _decision_price(
    snapshot: ReferenceFinanceSnapshot,
    intent: TradeIntent,
    *,
    query_ns: int,
    boundary: OrderKey | None,
) -> tuple[Decimal | None, str | None]:
    rows = tuple(
        row
        for row in snapshot.report_marks
        if isinstance(row, ReportDecisionMark)
        and row.profile is snapshot.profile
        and row.intent == intent
    )
    if len(rows) != 1:
        return None, "ORIGINAL_DECISION_MARK_UNAVAILABLE_OR_AMBIGUOUS"
    (source,) = rows
    mark = source.mark
    if mark is None or source.missing:
        return None, "ORIGINAL_DECISION_MARK_UNAVAILABLE"
    if (
        source.query_utc_ns != query_ns
        or (boundary is not None and source.boundary != boundary)
        or source.risk_publication.available_ns > query_ns
    ):
        return None, "ORIGINAL_DECISION_MARK_BOUNDARY_UNAVAILABLE"
    if mark.as_of_utc_ns > query_ns:
        return None, "ORIGINAL_DECISION_MARK_NOT_YET_CAUSAL"
    return mark.mark_price, None


def _arrival_price(
    snapshot: ReferenceFinanceSnapshot, order: CoreOrder
) -> tuple[Decimal | None, str | None]:
    rows = tuple(
        row
        for row in snapshot.report_marks
        if isinstance(row, ReportArrivalMark)
        and row.profile is snapshot.profile
        and row.order_id == order.order_id
        and row.intent_id == order.request.dispatch_key.intent_id
    )
    if len(rows) != 1:
        return None, "ORIGINAL_ARRIVAL_MARK_UNAVAILABLE_OR_AMBIGUOUS"
    (source,) = rows
    if (
        source.missing
        or source.mark_price is None
        or source.mark_as_of_utc_ns is None
        or source.original_frame_json is None
    ):
        return None, "ORIGINAL_ARRIVAL_MARK_UNAVAILABLE"
    if not _original_order(source, order) or source.ready_utc_ns != order.ready_ns:
        return None, "ORIGINAL_ARRIVAL_MARK_BOUNDARY_UNAVAILABLE"
    return source.mark_price, None


def _exit_price(
    document: LabFinancialEpisodeDocument,
    snapshot: ReferenceFinanceSnapshot,
    order: CoreOrder,
) -> tuple[Decimal | None, str | None]:
    original = document.original_risk
    managed = tuple(
        row
        for row in snapshot.management_executions
        if row.error_type is None
        and row.native_order is not None
        and row.native_order.order_id == order.order_id
        and isinstance(row.request, OrderRequest)
        and core_request_data(row.request) == order.request
        and row.decision.produced.state.profile is snapshot.profile
        and row.decision.produced.state.entry_order_id == original.order_id
        and row.decision.produced.state.entry.intent.intent_id == original.original.intent_id
    )
    if managed:
        if len(managed) != 1:
            return None, "ORIGINAL_MANAGEMENT_MARK_JOIN_AMBIGUOUS"
        (execution,) = managed
        decision = execution.decision
        return _decision_price(
            snapshot,
            decision.produced.intent,
            query_ns=decision.inputs.now_utc_ns,
            boundary=event_order_key(decision.event),
        )
    rows = tuple(
        row
        for row in snapshot.report_marks
        if isinstance(row, ReportExitMark)
        and row.profile is snapshot.profile
        and row.order_id == order.order_id
        and row.child_order_id == order.order_id
        and row.intent_id == order.request.dispatch_key.intent_id
    )
    if len(rows) != 1:
        return None, "ORIGINAL_TRIGGER_MARK_UNAVAILABLE_OR_AMBIGUOUS"
    (source,) = rows
    if (
        source.missing
        or source.mark_price is None
        or source.mark_as_of_utc_ns is None
        or source.original_frame_json is None
    ):
        return None, "ORIGINAL_TRIGGER_MARK_UNAVAILABLE"
    algos = tuple(
        row
        for row in snapshot.engine.algos
        if row.algo_id == source.algo_id and row.child_order_id == order.order_id
    )
    recorded = decode_native_wire(TypeAdapter(CoreAlgo), source.original_algo_json)
    if (
        len(algos) != 1
        or recorded.request != algos[0].request
        or recorded.child_order_id != order.order_id
        or recorded.updated_ns != source.decision_utc_ns
        or not _original_order(source, order)
        or source.ready_utc_ns != order.ready_ns
    ):
        return None, "ORIGINAL_TRIGGER_MARK_BOUNDARY_UNAVAILABLE"
    return source.mark_price, None


def _execution_operands(
    document: LabFinancialEpisodeDocument,
    snapshot: ReferenceFinanceSnapshot,
    native: dict[str, CoreOrder],
    entry: CoreOrder,
    intent: TradeIntent,
    decision: EpisodeAcceptedSource | None,
) -> tuple[ShortfallInput | None, tuple[str, ...]]:
    """Select the same original mark operands, keeping missing facts in native leg order."""
    missing: list[str] = []
    decision_price, unavailable = _decision_price(
        snapshot,
        intent,
        query_ns=document.original_risk.original.decision_ns,
        boundary=None if decision is None else decision.decision.replay_boundary,
    )
    if unavailable is not None:
        missing.append(unavailable)
    fills = {row.source_fill_index: row for row in document.fills}
    arrivals: list[Decimal] = []
    exits: list[Decimal] = []
    for index in document.entry_fill_indices:
        fill = fills[index]
        if fill.order_id != entry.order_id:
            missing.append("ORIGINAL_ENTRY_FILL_ORDER_UNAVAILABLE")
            continue
        value, unavailable = _arrival_price(snapshot, entry)
        if value is not None:
            arrivals.append(value)
        if unavailable is not None:
            missing.append(unavailable)
    for index in document.exit_fill_indices:
        fill = fills[index]
        order = native.get(fill.order_id)
        if order is None:
            missing.append("ORIGINAL_EXIT_FILL_ORDER_UNAVAILABLE")
            continue
        value, unavailable = _exit_price(document, snapshot, order)
        if value is not None:
            exits.append(value)
        if unavailable is not None:
            missing.append(unavailable)
    if missing or decision_price is None:
        return None, tuple(dict.fromkeys(missing))
    return (
        _native_execution(
            document,
            decision_mark=decision_price,
            arrival_marks=tuple(arrivals),
            exit_marks=tuple(exits),
        ),
        (),
    )


def compile_report_shortfall(
    document: LabFinancialEpisodeDocument,
    snapshot: ReferenceFinanceSnapshot,
    *,
    decision: EpisodeAcceptedSource | None,
    max_source_bytes: int,
    checkpoint: Callable[[], None],
) -> CapturedShortfall:
    """Join real retained observations and call the original economic kernel once.

    A native cash closure remains valid DATA when an economic operand is absent.
    No fill/current mark, matcher price, LP5.2 label or FX rate fills that gap.
    The caller retains the completed return before its next checkpoint.
    """
    checkpoint()
    if type(max_source_bytes) is not int or max_source_bytes <= 0:
        raise ValueError("SHORTFALL_POSITIVE_SOURCE_BYTE_ALLOCATION_REQUIRED")
    original = document.original_risk.original
    missing: list[str] = []
    if document.commission_asset != original.settlement_asset:
        missing.append("ORIGINAL_COMMISSION_CONVERSION_UNAVAILABLE")
    if document.cash_settlement_currency != original.settlement_asset:
        missing.append("ORIGINAL_FUNDING_CONVERSION_UNAVAILABLE")
    if snapshot.profile is not document.profile:
        missing.append("ORIGINAL_FINANCIAL_PROFILE_UNAVAILABLE")
    accepted = tuple(
        row
        for row in snapshot.accepted
        if row.intent.intent_id == original.intent_id
        and content_hash(row.intent) == original.intent_sha256
        and row.approval.approval_hash == original.approval_hash
        and row.verdict.verdict_hash == original.verdict_hash
    )
    native = {row.order_id: row for row in snapshot.engine.orders}
    entry = native.get(document.original_risk.order_id)
    if len(accepted) != 1 or entry is None:
        missing.append("ORIGINAL_ACCEPTED_ENTRY_MARK_JOIN_UNAVAILABLE")
    if missing or entry is None:
        return CapturedShortfall(None, tuple(missing))
    execution, missing_marks = _execution_operands(
        document, snapshot, native, entry, accepted[0].intent, decision
    )
    if execution is None:
        return CapturedShortfall(None, missing_marks)
    completed = report_shortfall_source(
        document,
        execution,
        decision=decision,
        max_source_bytes=max_source_bytes,
        checkpoint=checkpoint,
    )
    # No observer or checkpoint can discard this already-computed source here.
    return CapturedShortfall(completed, ())


def _native_execution(
    document: LabFinancialEpisodeDocument,
    *,
    decision_mark: Decimal,
    arrival_marks: tuple[Decimal, ...],
    exit_marks: tuple[Decimal, ...],
) -> ShortfallInput:
    """Assemble the original kernel input after its observation joins are complete.

    This private constructor does not select or authenticate mark observations.
    Its caller binds those original records before invoking it. In particular,
    ExactRatio.display is not used to round an original observed cash operand.
    """
    original = document.original_risk.original
    fills = {row.source_fill_index: row for row in document.fills}
    entries = tuple(fills[index] for index in document.entry_fill_indices)
    exits = tuple(fills[index] for index in document.exit_fill_indices)
    if len(arrival_marks) != len(entries) or len(exit_marks) != len(exits):
        raise ValueError("SHORTFALL_ORIGINAL_MARK_OPERAND_PER_NATIVE_LEG_REQUIRED")
    return ShortfallInput(
        margin_model=margin_model_of(original.key.segment),
        side=PositionDirection.LONG if original.side is Side.BUY else PositionDirection.SHORT,
        settlement_asset=original.settlement_asset,
        contract_multiplier=original.contract_multiplier,
        planned_entry=original.planned_entry,
        planned_stop=original.initial_stop,
        decision_mark=decision_mark,
        entries=tuple(
            EntryLeg(
                quantity=fill.quantity,
                fill_price=fill.price,
                arrival_mark=mark,
                exchange_ns=fill.exchange_ns,
            )
            for fill, mark in zip(entries, arrival_marks, strict=True)
        ),
        exits=tuple(
            ExitLeg(
                quantity=fill.quantity,
                fill_price=fill.price,
                decision_mark=mark,
                exchange_ns=fill.exchange_ns,
            )
            for fill, mark in zip(exits, exit_marks, strict=True)
        ),
        fees=tuple(
            CashEvent(
                event_ref=native_fee_ref(fill),
                asset=document.commission_asset,
                amount=fill.commission,
                at_ns=fill.exchange_ns,
                liquidity="MAKER" if fill.maker else "TAKER",
            )
            for fill in document.fills
        ),
        funding=tuple(
            CashEvent(
                event_ref=income.transaction_id,
                asset=document.cash_settlement_currency,
                amount=income.amount,
                at_ns=income.exchange_ns,
                liquidity="FUNDING",
            )
            for income in document.funding
        ),
        observed_net_pnl=scalar400_exact(document.native_cash_change.fraction()),
        observed_ledger_ref=document.original_risk.snapshot_sha256,
    )
