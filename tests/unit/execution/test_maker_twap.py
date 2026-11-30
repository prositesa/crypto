"""Maker tool contracts; real Engine/SimExchange, explicitly synthetic settlement spy."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field, replace
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from tests.unit.execution import test_execution_tools as cases
from tests.unit.execution import test_plan as plans
from tests.unit.risk.input_support import make_spec
from trader.execution import tools
from trader.execution.engine import ExecEngineError
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_plan import DispatchPlan, plan_dispatch
from trader_domain.risk_intent import RiskBook, TimeInForce
from trader_domain.venue_models import Tif

if TYPE_CHECKING:
    from trader.execution.engine import ExecEngine
    from trader_domain.exec_journal import DispatchRecord

D = Decimal
TOUCH = cases.ENTRY + D("0.1")
MAKER_DEPTH = ((TOUCH, D("0.05")), (TOUCH + D("0.1"), D(1000)))


def test_maker_twap_sizes_at_touch_without_changing_post_only_limit_or_live_scope() -> None:
    approved = cases.sealed(1501, time_in_force=TimeInForce.GTX)
    facts = replace(plans.facts(approved), best_opposite=TOUCH)
    schedule = tools.plan_twap(approved, make_spec(), facts, MAKER_DEPTH, cases.CONFIG)
    assert isinstance(schedule, tuple)
    assert [item.quantity for item in schedule] == [D("0.005")] * 6
    assert len({item.key for item in schedule}) == 6
    assert sum((item.quantity for item in schedule), D(0)) == approved.quantity
    planned = plan_dispatch(approved, make_spec(), facts)
    assert isinstance(planned, DispatchPlan)
    assert planned.request.tif is Tif.GTX
    assert planned.request.price == cases.ENTRY < TOUCH
    assert planned.entry_cancel_due_mono_ns == facts.now_mono_ns + facts.gtx_ttl_s * 10**9
    live = cases.sealed(1502, book=RiskBook.LIVE, time_in_force=TimeInForce.GTX)
    assert tools.plan_twap(live, make_spec(), plans.facts(live), MAKER_DEPTH, cases.CONFIG) is None


def test_maker_without_native_settlement_preserves_the_original_whole_order() -> None:
    rig = cases.rig(asks=((str(TOUCH), "10"),))
    rig.plans.overrides = {"best_opposite": TOUCH}
    twap = cases.Twap(depth=cases.Depth(MAKER_DEPTH))
    intent, answer = cases.answered(1503, time_in_force=TimeInForce.GTX)
    engine = rig.engine(intent, answer, twap=twap)
    asyncio.run(engine.submit(intent, deadline_ns=rig.clock.monotonic_ns() + cases.HANDOFF))
    assert twap.runs == []
    assert len(rig.capture.requests) == 1
    assert rig.capture.requests[0].tif is Tif.GTX
    assert answer.approval is not None
    assert rig.capture.requests[0].quantity == answer.approval.quantity


@dataclass
class UnsettledMaker:
    calls: list[tuple[DispatchRecord, int]] = field(default_factory=list)

    async def settled_maker_fill(
        self, record: DispatchRecord, *, handoff_ns: int,
    ) -> Decimal | None:
        self.calls.append((record, handoff_ns))
        return None  # A resting child is never represented as a terminal zero fill.


def test_maker_never_sends_next_child_without_terminal_and_protection_evidence() -> None:
    rig = cases.rig(asks=((str(TOUCH), "10"),))
    rig.plans.overrides = {"best_opposite": TOUCH}
    maker = UnsettledMaker()
    twap = cases.Twap(depth=cases.Depth(MAKER_DEPTH), maker=maker)
    intent, answer = cases.answered(1504, time_in_force=TimeInForce.GTX)
    engine = rig.engine(intent, answer, twap=twap)
    asyncio.run(engine.submit(intent, deadline_ns=rig.clock.monotonic_ns() + cases.HANDOFF))
    assert twap.run.end is tools.TwapEnd.UNRESOLVED
    assert len(maker.calls) == len(rig.capture.requests) == 1
    record, handoff_ns = maker.calls[0]
    assert record.key == DispatchKey(intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)
    assert handoff_ns == cases.HANDOFF
    assert rig.capture.requests[0].tif is Tif.GTX
    assert twap.cover.covered == []
    assert rig.reservation().spec.original.quantity == answer.approval.quantity


def test_maker_recheck_counts_its_exact_unsent_allowance_once() -> None:
    rig = cases.rig()
    original = cases.sealed(1506, time_in_force=TimeInForce.GTX)
    candidate = cases.sealed(1506, time_in_force=TimeInForce.GTX, quantity=D("0.015"))
    facts = replace(plans.facts(original), best_opposite=TOUCH)
    schedule = tools.plan_twap(original, make_spec(), facts, MAKER_DEPTH, cases.CONFIG)
    assert isinstance(schedule, tuple)
    twap = cases.Twap(gate=cases.Gate(answers={1: candidate}), maker=UnsettledMaker())
    intent, answer = cases.answered(1506, time_in_force=TimeInForce.GTX)
    rig.engine(intent, answer, twap=twap)
    assert twap.built is not None
    previous = tuple((item.key, item.quantity) for item in schedule[:3])
    progress = tools.TwapRun(original.intent_id, original.quantity, schedule, sent=previous)
    rechecked, quantity = asyncio.run(twap.built._next(progress, original, schedule[3]))
    assert rechecked is candidate
    assert quantity == D("0.005")
    assert progress.sent_quantity + quantity <= original.quantity
    assert rig.capture.requests == []


def test_maker_recheck_cannot_switch_the_next_child_to_taker() -> None:
    rig = cases.rig()
    original = cases.sealed(1507, time_in_force=TimeInForce.GTX)
    taker = cases.sealed(1507, time_in_force=TimeInForce.IOC)
    facts = replace(plans.facts(original), best_opposite=TOUCH)
    schedule = tools.plan_twap(original, make_spec(), facts, MAKER_DEPTH, cases.CONFIG)
    assert isinstance(schedule, tuple)
    twap = cases.Twap(gate=cases.Gate(answers={1: taker}), maker=UnsettledMaker())
    intent, answer = cases.answered(1507, time_in_force=TimeInForce.GTX)
    rig.engine(intent, answer, twap=twap)
    assert twap.built is not None
    progress = tools.TwapRun(original.intent_id, original.quantity, schedule)
    with pytest.raises(tools.ToolError, match="E14_RECHECK_BINDING_REFUSED"):
        asyncio.run(twap.built._next(progress, original, schedule[1]))
    assert rig.capture.requests == []


def test_nested_slice_actor_releases_only_its_child_loan_on_error() -> None:
    rig, twap = cases.rig(), cases.Twap()
    intent, answer = cases.answered(1505)
    engine = rig.engine(intent, answer, twap=twap)
    key = DispatchKey(intent.intent_id, DispatchPurpose.PRIMARY, 0, 1)
    calls = []

    class Actor:
        def check_available(self) -> None:
            return None

        def enter_primary(self, _engine: ExecEngine) -> None:
            raise AssertionError("a child must retain the existing primary lease")

        def leave(self, _engine: ExecEngine) -> None:
            raise AssertionError("the outer primary owns its own release")

        def enter_slice(self, actual: ExecEngine, child: DispatchKey) -> None:
            calls.append(("ENTER", actual, child))

        def leave_slice(self, actual: ExecEngine, child: DispatchKey) -> None:
            calls.append(("LEAVE", actual, child))

    engine._settlement = Actor()
    assert answer.approval is not None
    with pytest.raises(ExecEngineError, match="EXEC_SLICE_NOT_ADMITTED"):
        asyncio.run(engine.dispatch_slice(
            answer.approval, key, D("0.005"), deadline_ns=rig.clock.monotonic_ns() + cases.HANDOFF,
        ))
    assert calls == [("ENTER", engine, key), ("LEAVE", engine, key)]
    assert rig.capture.requests == []
