"""Independent venue loss budgets, high-water retention and closed-result ownership."""

from dataclasses import replace
from decimal import Decimal
from types import MappingProxyType

import pytest

from tests.safebox import guard_support as gs
from tests.safebox.guard import support
from trader_safebox.codes import GuardCode
from trader_safebox.guard.accounting import daily_headroom, venue_total_headroom
from trader_safebox.guard.latches import Fired, LatchKind, LatchMachine, VenueCondition
from trader_safebox.guard.nav import NavLedger
from trader_safebox.guard.steps import StopScope
from trader_safebox.guard.view import DAY_NS, RealizedClose, ViewError
from trader_safebox.wire import CeilingKey, Ladder, Venue

D = Decimal
BN = Venue.BINANCE
BY = Venue.BYBIT
NS = 1_000_000_000


def condition(*, total: str = "1", dd: str = "1", flat: bool = False) -> VenueCondition:
    return VenueCondition(
        daily_headroom=D(1),
        drawdown_headroom=D(dd),
        fast_headroom=D(1),
        total_headroom=D(total),
        fresh=True,
        estimated=False,
        flat=flat,
    )


def observe(
    machine: LatchMachine, conditions: dict[Venue, VenueCondition], now: int
) -> tuple[LatchMachine, tuple[Fired, ...]]:
    return machine.observe(
        conditions=conditions,
        total_headroom=D(0),  # Old aggregate fields have no authority over a venue.
        fast_total_headroom=D(0),
        every_venue_fresh=False,
        any_without_snapshot=True,
        now_ns=now,
        rest_s=86_400,
    )


def test_total_high_survives_drawdown_rebase_and_adjusts_only_by_flows() -> None:
    high = NavLedger.activate(D(100)).read(D(200))
    rebased = high.rebase(D(150))
    assert rebased.hwm_equity() == D(150)
    assert rebased.total_hwm_equity() == D(200)
    room = venue_total_headroom(
        equity=D(119), high_equity=rebased.total_hwm_equity(), total_loss=D("0.40")
    )
    assert room == D(-1)
    deposited = rebased.flow(D(150), D(150))
    assert deposited.total_hwm_nav == rebased.total_hwm_nav
    assert deposited.total_hwm_equity() == D(400)
    assert deposited.drawdown(D(300)) == D(0)
    assert deposited.resume_total(D(300)).total_hwm_equity() == D(300)
    total_resumed = high.resume_total(D(150))
    assert total_resumed.total_hwm_equity() == D(150)
    assert total_resumed.hwm_equity() == D(200)


def test_daily_budget_uses_closed_net_and_cannot_be_offset_by_open_profit() -> None:
    assert daily_headroom(step=D("0.20"), day_start=D(100), realized_net=D(-21)) == D(-1)
    assert daily_headroom(step=D("0.20"), day_start=D(100), realized_net=D(0)) == D(20)
    rich_open = replace(gs.venue(equity="1000"), day_start_usd=D(100), realized_day_net_usd=D(-21))
    assert gs.run(gs.entry(size="0.01"), gs.view(rich_open)).code is GuardCode.HEADROOM_DAILY


def test_a_tighter_human_daily_limit_stays_latched_after_same_day_recovery() -> None:
    rig = support.rig()
    runtime, item = rig.runtime, rig.runtime.venues[BN]
    values = {**runtime.ceilings.values, CeilingKey("DAILY_LOSS"): D("0.10")}
    runtime.ceilings = replace(runtime.ceilings, values=MappingProxyType(values))
    item.record_realized_close(
        RealizedClose(row_id="loss", closed_ns=rig.clock.now_ns, net_usd=D(-20))
    )
    rig.fakes[BN].balance = D(180)
    rig.read_all()
    breached = rig.publish().facts.venues[BN]
    assert breached.headroom_daily_usd == D(0)
    assert breached.daily_latch
    item.record_realized_close(
        RealizedClose(row_id="profit", closed_ns=rig.clock.now_ns, net_usd=D(2))
    )
    rig.fakes[BN].balance = D(182)
    rig.read_all()
    recovered = rig.publish().facts.venues[BN]
    assert recovered.headroom_daily_usd == D(2)
    assert recovered.daily_latch
    assert recovered.entry_blocked


def test_total_loss_blocks_only_its_venue_and_never_requests_a_flatten() -> None:
    machine, fired = observe(
        LatchMachine.clear((BN, BY)), {BN: condition(total="0"), BY: condition()}, gs.NOW_NS
    )
    assert [(event.kind, event.venue, event.reset, event.flatten) for event in fired] == [
        (LatchKind.TOTAL, BN, StopScope.VENUE, False)
    ]
    assert machine.blocks(BN, arming=False)
    assert not machine.blocks(BY, arming=False)
    assert machine.expire(gs.clock(gs.NOW_NS + DAY_NS))[0].blocks(BN, arming=False)
    cleared, accepted = machine.clear_total(gs.clock(), venue=BN)
    assert accepted
    assert not cleared.blocks(BN, arming=False)


def test_selected_hwm_floor_cannot_be_subsidized_by_another_venue() -> None:
    own = replace(gs.venue(), nav=NavLedger(units=D(200), hwm_nav=D(1), total_hwm_nav=D(2)))
    decision = gs.run(gs.entry(size="0.01"), gs.view(own, gs.venue(BY, equity="100000")))
    assert decision.code is GuardCode.HEADROOM_TOTAL
    stopped = replace(gs.venue(BY), nav=NavLedger(units=D(200), hwm_nav=D(1), total_hwm_nav=D(2)))
    assert gs.run(gs.entry(size="0.01"), gs.view(gs.venue(), stopped)).code is None


def test_drawdown_recovers_with_open_positions_and_rest_starts_when_flat() -> None:
    machine, fired = observe(LatchMachine.clear((BN,)), {BN: condition(dd="0")}, gs.NOW_NS)
    assert fired
    assert not fired[0].flatten
    recovered, _ = observe(machine, {BN: condition(dd="1")}, gs.NOW_NS + NS)
    assert not recovered.blocks(BN, arming=False)
    flat_at = gs.NOW_NS + 23 * 3600 * NS
    flat = {BN: condition(dd="0", flat=True)}
    machine, _ = observe(machine, flat, flat_at)
    before, rebased = machine.expire(gs.clock(flat_at + DAY_NS - 1), conditions=flat)
    assert not rebased
    assert before.blocks(BN, arming=False)
    after, rebased = machine.expire(gs.clock(flat_at + DAY_NS), conditions=flat)
    assert rebased == (BN,)
    assert not after.blocks(BN, arming=False)


def test_legacy_aggregate_hold_clears_only_the_named_venue() -> None:
    machine = replace(LatchMachine.clear((BN, BY)), total=True)
    cleared, accepted = machine.clear_total(gs.clock(), venue=BN)
    assert accepted
    assert not cleared.blocks(BN, arming=False)
    assert cleared.blocks(BY, arming=False)


def test_default_thresholds_and_fast_progression_are_independent_per_venue() -> None:
    state = gs.steps_at((BN, BY), fast="0.04")
    assert state.step(BN, Ladder.DAILY_LOSS) == D("0.20")
    assert state.step(BN, Ladder.DRAWDOWN) == D("0.25")
    reset = state.reset(StopScope.FAST, BN, {}, gs.NOW_NS)
    assert reset.step(BN, Ladder.FAST) == D("0.02")
    assert reset.step(BY, Ladder.FAST) == D("0.04")


def test_actual_facts_publish_own_fast_step_and_human_clamp_without_foreign_reset() -> None:
    rig = support.rig(BN, BY)
    runtime = rig.runtime
    runtime.steps = gs.steps_at((BN, BY), fast="0.04")
    values = {**runtime.ceilings.values, CeilingKey("FAST_DAILY_LOSS"): D("0.03")}
    runtime.ceilings = replace(runtime.ceilings, values=MappingProxyType(values))
    before = rig.publish().facts
    assert before.venues[BN].fast_step == D("0.03")
    assert before.venues[BN].headroom_fast_usd == D(6)
    runtime.steps = runtime.steps.reset(StopScope.FAST, BY, {}, rig.clock.now_ns)
    foreign_reset = rig.publish().facts
    assert foreign_reset.venues[BN].fast_step == D("0.03")
    assert foreign_reset.venues[BN].headroom_fast_usd == D(6)
    assert foreign_reset.venues[BY].fast_step == D("0.02")
    assert foreign_reset.venues[BY].headroom_fast_usd == D(4)
    runtime.steps = runtime.steps.reset(StopScope.FAST, BN, {}, rig.clock.now_ns)
    own_reset = rig.publish().facts
    assert own_reset.venues[BN].fast_step == D("0.02")
    assert own_reset.venues[BN].headroom_fast_usd == D(4)


def test_realized_history_requires_complete_owned_rows_and_preserves_newer_exits() -> None:
    rig = support.rig()
    item = rig.runtime.venues[BN]
    item.realized_day_net_usd = None
    now, day = rig.clock.now_ns, rig.clock.now_ns // DAY_NS
    partial = RealizedClose(row_id="own-partial-1", closed_ns=now - 2 * NS, net_usd=D(-5))
    item.record_realized_close(partial)
    assert item.realized_day_net_usd is None
    with pytest.raises(ViewError, match="omitted"):
        item.restore_realized_day(day, (), covered_through_ns=now)
    newer = RealizedClose(row_id="own-partial-2", closed_ns=now, net_usd=D(-7))
    item.record_realized_close(newer)
    item.restore_realized_day(day, (partial,), covered_through_ns=now - NS)
    assert item.realized_day_net_usd == D(-12)
    item.record_realized_close(newer)
    assert item.realized_day_net_usd == D(-12)
    with pytest.raises(ViewError, match="identity changed"):
        item.record_realized_close(replace(newer, net_usd=D(100)))
    assert item.realized_day_net_usd == D(-12)


def test_closed_history_does_not_replace_fast_costs_of_positions_still_open() -> None:
    rig = support.rig()
    item = rig.runtime.venues[BN]
    before = replace(item.arming_day, fees_usd=D(5), funding_usd=D(-2))
    item.arming_day = before
    item.record_realized_close(
        RealizedClose(row_id="closed-default", closed_ns=rig.clock.now_ns, net_usd=D(3))
    )
    assert item.realized_day_net_usd == D(3)
    assert item.arming_day == before


def test_facts_publish_selected_totals_and_unknown_daily_history_refuses_entries() -> None:
    rig = support.rig(BN, BY)
    item = rig.runtime.venues[BN]
    assert item.nav is not None
    item.nav = replace(item.nav, total_hwm_nav=D(2))
    first = rig.publish().facts
    assert first.venues[BN].total_latch
    assert first.venues[BN].entry_blocked
    assert not first.venues[BY].total_latch
    assert not first.venues[BY].entry_blocked
    assert first.venues[BN].headroom_total_usd == D(-40)
    assert first.venues[BY].headroom_total_usd == D(80)
    item = rig.runtime.venues[BY]
    item.realized_day_net_usd = None
    unknown = rig.publish().facts.venues[BY]
    assert unknown.realized_day_net_usd is None
    assert unknown.entry_blocked
    assert GuardCode.VIEW_STALE in unknown.block_reasons
