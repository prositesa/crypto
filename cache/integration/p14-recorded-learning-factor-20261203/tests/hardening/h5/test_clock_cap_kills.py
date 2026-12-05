"""P5 H5 area 'exec': killing tests for the two K3 clock-cap checks of the ExecEngine entry path.

PLAN.md:820 (K3): no entry is stored or sent while the exchange-clock uncertainty is untrusted
or above its bounded cap. Since PR101 the engine checks the cap at two places:

* ``ExecEngine._stored``, the ONE stored-request step of a whole entry and of every later TWAP
  slice (``_dispatch_slice`` -> ``_stored``). On the slice path it is the only cap check; on a
  whole entry the TX1-boundary check below refuses the same uncertainty again, so
  test_engine.py::test_refusals_before_tx1_store_and_send_nothing no longer kills its removal
  (row NEW-E11-CF-06).
* The synchronous TX1 boundary of ``ExecEngine._submit``, after the awaited plan, source and
  TWAP steps. The existing cap test sets the uncertainty before the submit, so ``_stored``
  refuses first and that check is never reached (row NEW-E11-CF-06b).

Both tests run the real ExecEngine on the in-memory TWAP rig of test_execution_tools.py (a
MemoryJournal sink: no Core writer wait is involved). The rig's engine holds e11_support's
Uncertainty; each test changes its value at the step it names. A rig that is not bound as
expected raises LookupError/TypeError (never an assertion), so it is never kill credit.
Written by a non-author of the guards.
"""

import asyncio
from typing import TYPE_CHECKING, Final

from tests.unit.execution.e11_support import Uncertainty
from tests.unit.execution.test_execution_tools import (
    HANDOFF,
    Clocked,
    Plans,
    Twap,
    answered,
    twap_case,
)
from tests.unit.execution.test_execution_tools import rig as tool_rig_of
from trader.execution import tools
from trader.execution.engine import ExecEngine, ExecStatus, ExecutionReport
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.risk_codes import RiskCode

if TYPE_CHECKING:
    from trader_domain.clock import ManualClock
    from trader_domain.exec_plan import PlanFacts
    from trader_domain.risk_inputs import InstrumentRiskSpec
    from trader_domain.risk_verdict import ApprovedOrderIntent

SERIAL_SLICE: Final = 7231
SERIAL_TX1: Final = 7232
TWAP_SLICES: Final = 6
AT_THE_CAP: Final = 1
"""The interval wait before slice 1 sets the uncertainty exactly to the cap (still allowed)."""
ABOVE_THE_CAP: Final = 2
"""The interval wait before slice 2 sets it one nanosecond above the cap (refused)."""


def _uncertainty_of(engine: ExecEngine) -> Uncertainty:
    """The rig engine's clock-uncertainty port; another port is a rig error, never a kill."""
    held = engine._uncertainty
    if not isinstance(held, Uncertainty):
        raise TypeError("the rig engine holds another clock-uncertainty port")
    return held


class SkewingWaits(Clocked):
    """The run's interval wait on the rig clock; wait n (which precedes slice n) then sets the
    engine's clock uncertainty to ``values[n]`` when it names one."""

    def __init__(self, clock: "ManualClock") -> None:
        super().__init__(clock)
        self.values: dict[int, int] = {}
        self.uncertainty: Uncertainty | None = None

    def bind(self, engine: ExecEngine) -> None:
        cap = engine.bounds.clock_uncertainty_ns
        self.uncertainty = _uncertainty_of(engine)
        self.values = {AT_THE_CAP: cap, ABOVE_THE_CAP: cap + 1}

    async def until(self, mono_ns: int) -> None:
        await super().until(mono_ns)
        if self.uncertainty is None:
            raise LookupError("the skewing wait was never bound to the engine")
        if self.calls in self.values:
            self.uncertainty.value = self.values[self.calls]


class SkewingPlans(Plans):
    """Plan inputs that raise the engine's clock uncertainty one nanosecond above its cap while
    the entry is planned: after ``_stored``'s own K3 check, before the TX1 boundary."""

    def __init__(self, clock: "ManualClock") -> None:
        super().__init__(clock)
        self.uncertainty: Uncertainty | None = None
        self.above = 0
        self.calls = 0

    def bind(self, engine: ExecEngine) -> None:
        self.uncertainty = _uncertainty_of(engine)
        self.above = engine.bounds.clock_uncertainty_ns + 1

    async def inputs(
        self, approved: "ApprovedOrderIntent", key: DispatchKey, *, deadline_ns: int
    ) -> "tuple[InstrumentRiskSpec, PlanFacts] | None":
        self.calls += 1
        if self.uncertainty is None:
            raise LookupError("the skewing plans were never bound to the engine")
        planned = await super().inputs(approved, key, deadline_ns=deadline_ns)
        self.uncertainty.value = self.above
        return planned


# --- NEW-E11-CF-06 (ExecEngine._stored on the TWAP slice path) ---------------------------------
def test_new_e11_cf_06_a_later_slice_above_the_clock_cap_is_refused_and_never_stored() -> None:
    """A later TWAP slice is stored only under a trusted clock within the cap: slice 1 at
    exactly the cap is sent; slice 2, one nanosecond above it, is refused CLOCK_SKEW before its
    row is stored, and the schedule ends there with nothing more stored or sent."""
    tool_rig = tool_rig_of()
    _, slices = twap_case(SERIAL_SLICE, tool_rig)
    assert len(slices) == TWAP_SLICES
    waits = SkewingWaits(tool_rig.clock)
    twap = Twap(waiter=waits)
    intent, answer = answered(SERIAL_SLICE)
    engine = tool_rig.engine(intent, answer, twap=twap)
    waits.bind(engine)
    report = asyncio.run(engine.submit(intent, deadline_ns=tool_rig.clock.monotonic_ns() + HANDOFF))
    assert type(report) is ExecutionReport
    run = twap.run
    assert (run.end, run.code) == (tools.TwapEnd.REFUSED, RiskCode.CLOCK_SKEW)
    refused = run.reports[-1]
    assert (refused.status, refused.code) == (ExecStatus.REFUSED, RiskCode.CLOCK_SKEW)
    assert waits.calls == ABOVE_THE_CAP
    sent = [item.key for item in slices[:ABOVE_THE_CAP]]
    assert [key for key, _ in run.sent] == sent
    assert [request.dispatch_key for request in tool_rig.capture.requests] == sent
    assert len(tool_rig.submits()) == len(set(tool_rig.submits())) == ABOVE_THE_CAP
    for item in slices[ABOVE_THE_CAP:]:
        assert tool_rig.sink.record(item.key) is None
        assert tool_rig.sink.dispatch_state(item.key) is None
        assert tool_rig.events.of(item.key) == []


# --- NEW-E11-CF-06b (the K3 recheck at the synchronous TX1 boundary of ExecEngine._submit) -----
def test_new_e11_cf_06b_a_clock_cap_crossed_while_planning_is_refused_at_tx1() -> None:
    """The uncertainty is within the cap when the entry's request is stored and rises one
    nanosecond above it while the entry is planned: the TX1 boundary refuses CLOCK_SKEW, and
    no row is stored and nothing is sent."""
    tool_rig = tool_rig_of()
    plans = SkewingPlans(tool_rig.clock)
    tool_rig.plans = plans
    intent, answer = answered(SERIAL_TX1)
    engine = tool_rig.engine(intent, answer)
    plans.bind(engine)
    within = _uncertainty_of(engine).value
    assert within is not None
    assert within <= engine.bounds.clock_uncertainty_ns
    report = asyncio.run(engine.submit(intent, deadline_ns=tool_rig.clock.monotonic_ns() + HANDOFF))
    assert plans.calls == 1
    assert (report.status, report.code) == (ExecStatus.REFUSED, RiskCode.CLOCK_SKEW)
    key = DispatchKey(intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)
    assert tool_rig.sink.record(key) is None
    assert tool_rig.sink.dispatch_state(key) is None
    assert tool_rig.events.of(key) == []
    assert tool_rig.capture.requests == []
    assert tool_rig.submits() == []
