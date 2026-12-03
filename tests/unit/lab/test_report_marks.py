"""Capture native R cuts from declared synthetic source inputs, without report authority.

The original risk, matching and conditional paths create the orders and fills.
No approved fill, native close or mark is injected into their output. Captures
are DATA controls, not a successful report or physical recording claim.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

import pytest
from pydantic import TypeAdapter

from tests.unit.lab.test_reference_finance import finance_case, next_case, runner
from tests.unit.lab.test_reference_lifecycle import closed_source
from trader_domain.clock import NS_PER_MS, NS_PER_S
from trader_domain.exchange_models import AlgoStatus
from trader_domain.lab_input import RiskSourcePublication
from trader_domain.latency_model import Profile
from trader_domain.native_wire import decode_native_wire, native_wire
from trader_domain.replay_events import AggTradePrint, event_order_key
from trader_domain.risk_inputs import MarketFacts, MarkSample, RiskInputs
from trader_domain.venue_core import CoreAlgo, CoreOrder, MarketFrame
from trader_lab import report_marks as marks_module
from trader_lab.finance import ReferenceFinancialBoundary
from trader_lab.report_marks import (
    ReportArrivalMark,
    ReportDecisionMark,
    ReportExitMark,
    ReportMarkMissing,
    capture_arrival_mark,
    capture_decision_mark,
    capture_trigger_mark,
)
from trader_lab.risk_source import NativeRiskSnapshot
from trader_lab.runner import AddressedCase, KernelOperands

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader_domain.lab_vocab import LabModel

_SOURCE_BYTES = 1_048_576
type CaptureKind = Literal["decision", "arrival", "trigger"]


def risk_snapshot(
    event: AggTradePrint, operands: KernelOperands, inputs: RiskInputs
) -> NativeRiskSnapshot:
    assert operands.policy is not None
    publication = RiskSourcePublication.capture(
        before_event=event_order_key(event),
        source_ref=event.source_ref,
        available_ns=event.available_ns,
        inputs=inputs,
        policy=operands.policy,
        observation=operands.observation,
        derived=operands.derived,
        aggregate=operands.aggregate,
    )
    return NativeRiskSnapshot(
        publication=publication,
        inputs=inputs,
        policy=operands.policy,
        observation=operands.observation,
        derived=operands.derived,
        aggregate=operands.aggregate,
    )


@dataclass(frozen=True, slots=True)
class NativeArrival:
    order: CoreOrder
    frame: MarketFrame
    boundary: ReferenceFinancialBoundary


def native_arrival(profile: Profile) -> NativeArrival:
    job, event, operands, original = finance_case(stress_latency_ns=20 * NS_PER_MS)
    following, _ = next_case(event, operands)
    result = runner(job, operands, original).replay(
        ((event, following),), (AddressedCase(event_order_key(event), operands),)
    )
    snapshot = next(row for row in result.financial if row.profile is profile)
    accepted = snapshot.accepted[0]
    order = next(
        row
        for row in snapshot.engine.orders
        if row.request.dispatch_key.intent_id == accepted.intent.intent_id
        and not row.request.reduce_only
    )
    assert order.fills
    assert all(fill.utc_ns == order.ready_ns for fill in order.fills)
    boundary = next(
        row
        for row in snapshot.boundaries
        if row.processed_ns == order.ready_ns and row.kind in {"ENTRY_ACCEPT", "ORDER_ADVANCE"}
    )
    assert snapshot.engine.frame == original.books[0].frame
    return NativeArrival(order, original.books[0].frame, boundary)


@dataclass(frozen=True, slots=True)
class NativeTrigger:
    algo: CoreAlgo
    child: CoreOrder
    frame: MarketFrame
    boundary: ReferenceFinancialBoundary


def native_trigger(profile: Profile) -> NativeTrigger:
    _, _, snapshots = closed_source()
    snapshot = next(row for row in snapshots if row.profile is profile)
    algo = next(row for row in snapshot.engine.algos if row.status is AlgoStatus.TRIGGERED)
    child = next(row for row in snapshot.engine.orders if row.order_id == algo.child_order_id)
    frame = snapshot.engine.frame
    assert frame is not None
    assert frame.utc_ns == algo.updated_ns
    boundary = next(
        row
        for row in snapshot.boundaries
        if row.kind == "BOOK_BOUNDARY" and row.processed_ns == algo.updated_ns
    )
    assert child.request.reduce_only
    assert child.fills
    return NativeTrigger(algo, child, frame, boundary)


def test_decision_capture_retains_the_selected_original_publication_and_sample() -> None:
    _, event, operands, _ = finance_case()
    snapshot = risk_snapshot(event, operands, operands.inputs)
    source = capture_decision_mark(
        operands.intent,
        snapshot,
        profile=Profile.BASE,
        boundary=event_order_key(event),
        query_utc_ns=event.available_ns,
        max_source_bytes=_SOURCE_BYTES,
        checkpoint=lambda: None,
    )
    market = operands.inputs.market(operands.intent.instrument_key)
    assert market is not None
    assert market.mark is not None
    assert source.intent == operands.intent
    assert source.mark == market.mark
    assert source.risk_publication.canonical_bytes() == snapshot.publication.canonical_bytes()
    assert source.query_utc_ns == event.available_ns
    assert source.boundary == event_order_key(event)
    assert not source.missing
    assert ReportDecisionMark.from_bytes(source.canonical_bytes()) == source


@pytest.mark.parametrize("missing", ["market", "mark"])
def test_absent_original_market_operands_remain_explicit_report_data(missing: str) -> None:
    _, event, operands, _ = finance_case()
    market = operands.inputs.market(operands.intent.instrument_key)
    assert market is not None
    markets = () if missing == "market" else (MarketFacts(**(dict(market) | {"mark": None})),)
    inputs = RiskInputs(**(dict(operands.inputs) | {"markets": markets}))
    snapshot = risk_snapshot(event, operands, inputs)
    source = capture_decision_mark(
        operands.intent,
        snapshot,
        profile=Profile.BASE,
        boundary=event_order_key(event),
        query_utc_ns=event.available_ns,
        max_source_bytes=_SOURCE_BYTES,
        checkpoint=lambda: None,
    )
    assert source.mark is None
    expected = (
        ReportMarkMissing.MARKET_UNAVAILABLE
        if missing == "market"
        else ReportMarkMissing.MARK_UNAVAILABLE
    )
    assert source.missing == (expected,)
    assert source.risk_publication == snapshot.publication


@pytest.mark.parametrize("offset_ns", [-60 * NS_PER_S, NS_PER_S])
def test_old_and_future_native_samples_keep_all_original_time_coordinates(offset_ns: int) -> None:
    _, event, operands, _ = finance_case()
    market = operands.inputs.market(operands.intent.instrument_key)
    assert market is not None
    assert market.mark is not None
    observed = event.available_ns + offset_ns
    mark = MarkSample(**(dict(market.mark) | {"as_of_utc_ns": observed}))
    native_market = MarketFacts(**(dict(market) | {"mark": mark}))
    inputs = RiskInputs(**(dict(operands.inputs) | {"markets": (native_market,)}))
    snapshot = risk_snapshot(event, operands, inputs)
    source = capture_decision_mark(
        operands.intent,
        snapshot,
        profile=Profile.STRESS,
        boundary=event_order_key(event),
        query_utc_ns=event.available_ns,
        max_source_bytes=_SOURCE_BYTES,
        checkpoint=lambda: None,
    )
    assert source.mark is not None
    assert source.mark.as_of_utc_ns == observed
    assert source.query_utc_ns == event.available_ns
    assert source.risk_publication.available_ns == event.available_ns
    assert source.risk_publication == snapshot.publication
    assert not source.missing


@pytest.mark.parametrize("profile", [Profile.BASE, Profile.STRESS])
def test_actual_native_ready_capture_keeps_the_original_frame_and_dispatch(
    profile: Profile,
) -> None:
    native = native_arrival(profile)
    source = capture_arrival_mark(
        native.order,
        native.frame,
        profile=profile,
        boundary=native.boundary,
        max_source_bytes=_SOURCE_BYTES,
        checkpoint=lambda: None,
    )
    assert source.order_id == native.order.order_id
    assert source.intent_id == native.order.request.dispatch_key.intent_id
    assert source.profile is profile
    assert source.ready_utc_ns == native.order.ready_ns
    assert source.captured_utc_ns == native.boundary.processed_ns
    assert source.mark_price == native.frame.mark_price
    assert source.mark_as_of_utc_ns == native.frame.utc_ns
    if profile is Profile.STRESS:
        assert source.mark_as_of_utc_ns < source.ready_utc_ns
        assert native.boundary.available_ns is None
    assert decode_native_wire(TypeAdapter(CoreOrder), source.original_order_json) == native.order
    assert source.original_frame_json == native_wire(TypeAdapter(MarketFrame), native.frame)
    assert source.original_boundary_json == native_wire(
        TypeAdapter(ReferenceFinancialBoundary), native.boundary
    )
    assert not source.missing
    assert ReportArrivalMark.from_bytes(source.canonical_bytes()) == source


@pytest.mark.parametrize("profile", [Profile.BASE, Profile.STRESS])
def test_actual_native_stop_child_capture_keeps_its_trigger_frame(profile: Profile) -> None:
    native = native_trigger(profile)
    source = capture_trigger_mark(
        native.algo,
        native.child,
        native.frame,
        profile=profile,
        boundary=native.boundary,
        max_source_bytes=_SOURCE_BYTES,
        checkpoint=lambda: None,
    )
    assert source.algo_id == native.algo.algo_id
    assert source.child_order_id == native.algo.child_order_id
    assert source.intent_id == native.child.request.dispatch_key.intent_id
    assert source.decision_utc_ns == native.algo.updated_ns
    assert source.ready_utc_ns == native.child.ready_ns
    assert source.mark_price == native.frame.mark_price
    assert source.mark_as_of_utc_ns == native.frame.utc_ns
    assert source.original_algo_json == native_wire(TypeAdapter(CoreAlgo), native.algo)
    assert source.original_order_json == native_wire(TypeAdapter(CoreOrder), native.child)
    assert not source.missing
    assert ReportExitMark.from_bytes(source.canonical_bytes()) == source


def test_absent_native_frame_never_defaults_to_the_entry_or_child_fill() -> None:
    arrival = native_arrival(Profile.BASE)
    trigger = native_trigger(Profile.BASE)
    sources = (
        capture_arrival_mark(
            arrival.order,
            None,
            profile=Profile.BASE,
            boundary=arrival.boundary,
            max_source_bytes=_SOURCE_BYTES,
            checkpoint=lambda: None,
        ),
        capture_trigger_mark(
            trigger.algo,
            trigger.child,
            None,
            profile=Profile.BASE,
            boundary=trigger.boundary,
            max_source_bytes=_SOURCE_BYTES,
            checkpoint=lambda: None,
        ),
    )
    for source in sources:
        assert source.original_frame_json is None
        assert source.mark_price is None
        assert source.mark_as_of_utc_ns is None
        assert source.missing == (ReportMarkMissing.NATIVE_FRAME_UNAVAILABLE,)
    assert arrival.order.fills
    assert trigger.child.fills


def capture_kind(kind: CaptureKind, cap: int, checkpoint: Callable[[], None]) -> LabModel:
    if kind == "decision":
        _, event, operands, _ = finance_case()
        return capture_decision_mark(
            operands.intent,
            risk_snapshot(event, operands, operands.inputs),
            profile=Profile.BASE,
            boundary=event_order_key(event),
            query_utc_ns=event.available_ns,
            max_source_bytes=cap,
            checkpoint=checkpoint,
        )
    if kind == "arrival":
        arrival = native_arrival(Profile.BASE)
        return capture_arrival_mark(
            arrival.order,
            arrival.frame,
            profile=Profile.BASE,
            boundary=arrival.boundary,
            max_source_bytes=cap,
            checkpoint=checkpoint,
        )
    trigger = native_trigger(Profile.BASE)
    return capture_trigger_mark(
        trigger.algo,
        trigger.child,
        trigger.frame,
        profile=Profile.BASE,
        boundary=trigger.boundary,
        max_source_bytes=cap,
        checkpoint=checkpoint,
    )


@pytest.mark.parametrize("kind", ["decision", "arrival", "trigger"])
@pytest.mark.parametrize("cap", [0, -1, True, 1])
def test_every_capture_requires_its_independent_admitted_source_bytes(
    kind: CaptureKind, cap: int
) -> None:
    with pytest.raises(ValueError, match=r"REPORT_MARK_.*BYTE_ALLOCATION"):
        capture_kind(kind, cap, lambda: None)


def test_original_checkpoint_failure_after_native_encoding_is_visible(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    encoded: list[str] = []

    def observe[T](adapter: TypeAdapter[T], value: T) -> str:
        text = native_wire(adapter, value)
        encoded.append(text)
        return text

    def checkpoint() -> None:
        if encoded:
            raise RuntimeError("original capture lifetime ended")

    monkeypatch.setattr(marks_module, "native_wire", observe)
    with pytest.raises(RuntimeError, match="original capture lifetime ended"):
        capture_kind("decision", _SOURCE_BYTES, checkpoint)
