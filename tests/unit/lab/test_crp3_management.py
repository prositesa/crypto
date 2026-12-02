"""Original economic exit projections feed bounded management steps.

These controls cover observation consumption only. The quantity/fill reference
are explicit synthetic caller DATA, not an accepted native entry or dispatch.
The native entry/risk/close integration controls belong to the same consumer.
"""

from decimal import Decimal

from tests.unit.lab.test_crp3_plan import composer_case
from tests.unit.plans.test_crp3_economics import append_frame, economics, selected_case
from trader_domain.candles import Timeframe
from trader_domain.manage_vocab import ManageAction, ManageReason
from trader_domain.plan_eval import Tri
from trader_domain.replay_facts import ReplayMarketFacts
from trader_lab.management import crp3_exit_steps

D = Decimal


def test_actual_closed_bar_channel_exit_preserves_close_then_owned_entry_cancel() -> None:
    case = selected_case(composer_case(), n_x=D(5))
    original = economics(case)
    fill_ns = case.clock.now_utc_ns()
    append_frame(case, low=D(98), high=D(101), close=D(100))
    for _ in range(5):
        append_frame(case, low=D(99), high=D(101), close=D(100))
    append_frame(case, low=D(98), high=D(101), close=D("98.5"))
    observed = original.exit_condition.observe(
        facts=case.facts,
        clock=case.clock,
        initial_fill_ref="synthetic-original-management-channel-fill",
        initial_fill_ns=fill_ns,
    )
    assert observed.channel is Tri.TRUE
    assert not observed.time_reached
    steps = crp3_exit_steps(observed, quantity=D("0.001"), entry_working=True)
    assert tuple(step.action for step in steps) == (ManageAction.CLOSE, ManageAction.CANCEL_ENTRY)
    assert all(step.reason is ManageReason.PLAN_INVALIDATED for step in steps)
    assert steps[0].quantity == D("0.001")
    assert steps[1].quantity is None


def test_actual_fill_anchored_time_exit_uses_native_closed_bars() -> None:
    case = selected_case(composer_case(timeframe=Timeframe.M15), hold_max_bars=D(20))
    original = economics(case)
    fill_ns = case.clock.now_utc_ns()
    for _ in range(original.exit_condition.hold_max_bars):
        append_frame(case, low=D(98), high=D(104), close=D(103))
    observed = original.exit_condition.observe(
        facts=case.facts,
        clock=case.clock,
        initial_fill_ref="synthetic-original-management-timed-fill",
        initial_fill_ns=fill_ns,
    )
    assert observed.channel is Tri.FALSE
    assert observed.time_reached
    (step,) = crp3_exit_steps(observed, quantity=D("0.001"), entry_working=False)
    assert step.action is ManageAction.CLOSE
    assert step.reason is ManageReason.TIME_STOP_HIT


def test_original_missing_channel_data_without_reached_time_produces_no_step() -> None:
    case = composer_case()
    original = economics(case)
    missing = ReplayMarketFacts(case.clock, bar_capacity=case.facts.bar_capacity)
    observed = original.exit_condition.observe(
        facts=missing,
        clock=case.clock,
        initial_fill_ref="synthetic-original-management-unknown-fill",
        initial_fill_ns=case.clock.now_utc_ns(),
    )
    assert observed.channel is Tri.UNKNOWN
    assert not observed.time_reached
    assert crp3_exit_steps(observed, quantity=D("0.001"), entry_working=False) == ()
