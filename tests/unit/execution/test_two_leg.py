"""MV23 two-leg coordinator on scripted venues (.cache/mv-design/PLAN.md section 4.7, task MV23).

Each test names the section 4.7 bullet or the P5 PLAN rule it holds (O9/O16/O17 lines 684-692,
N1-N13 lines 795-811, line 453, line 937, E12 lines 1516-1517, Close All step 4 line 934). The
scripted venues (two_leg_support) record every write with its client id, DispatchKey and
deadline, so the tests read what reached each venue, not what the coordinator believes. The
fake-venue scenarios (FakeBinance SL-C2, FakeBybit plus FakeOKX SL-C7) are in
tests/contract/venue/test_two_leg_fakes.py; the mutations M23-1..M23-5 in test_two_leg_mutations.py
run the ``scenario_*`` functions of this module; the production-sized journal read is in
test_two_leg_journal.py.
"""

import asyncio
import json
from decimal import Decimal

import pytest

from tests.unit.execution.two_leg_support import (
    BINANCE_PERP,
    BINANCE_QUARTER,
    BYBIT_BTC,
    NS_PER_MS,
    NS_PER_S,
    OKX_BTC,
    Answer,
    Authority,
    PowerCutError,
    Review,
    Rig,
    calendar_plan,
    carry_plan,
    check_ports,
    fills,
    not_sent,
    rig,
    unknown,
)
from trader.execution.two_leg import (
    AlertCode,
    ExecKeys,
    ExitReason,
    FundingTerms,
    LegOutcome,
    LegPlan,
    LegState,
    PairPhase,
    PairPlan,
    PairReport,
    TwoLegCoordinator,
    TwoLegError,
    VenueHealth,
    WriteKind,
    cleanup_key,
    leg_client_id,
    leg_dispatch_key,
)
from trader_domain.exchange_models import Side
from trader_domain.exec_ids import (
    OWN_CLIENT_ID_RE,
    BookLetter,
    ClientIdRole,
    DispatchKey,
    DispatchPurpose,
    client_id,
)
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import VenueId

FUNDING_8H = FundingTerms(28_800, Decimal("0.0075"))
FUNDING_4H = FundingTerms(14_400, Decimal("0.0075"))
ACCEPTED_NOT_RESTING = Answer(LegOutcome.KNOWN, Decimal(0), None)


def _coordinator(r: Rig) -> TwoLegCoordinator:
    """The rig's live coordinator, restored first (the start sequence)."""
    r.main = r.coordinator()
    asyncio.run(r.main.restore())
    return r.main


def _open(r: Rig, plan: PairPlan) -> PairReport:
    """Open with the rig's live coordinator (``_poll`` keeps using it)."""
    report = asyncio.run(_coordinator(r).open(plan))
    check_ports(r.venues)
    assert report.fault is None
    return report


def _states(report: PairReport) -> tuple[LegState, LegState]:
    first, second = report.legs
    return first.state, second.state


def _opened(
    *, okx_first: bool = False, authority: Authority | None = None
) -> tuple[Rig, PairPlan, PairReport]:
    r = rig(authority=authority)
    if okx_first:
        r.venues[VenueId.OKX].books[OKX_BTC].depth = Decimal(2)
    plan = carry_plan()
    report = _open(r, plan)
    assert report.phase is PairPhase.OPEN
    assert _states(report) == (LegState.PROTECTED, LegState.PROTECTED)
    return r, plan, report


def _poll(r: Rig, plan: PairPlan) -> PairReport:
    assert r.main is not None
    report = asyncio.run(r.main.poll(plan.trade_ref))
    check_ports(r.venues)
    assert report.fault is None
    return report


def _writes(r: Rig) -> list[tuple[str, str]]:
    """Every write that reached a venue, in order (queries left out)."""
    return [(call.method, call.client_id) for call in r.sequence if call.method != "resolve"]


def _no_stop_rests(r: Rig) -> None:
    """Close All step 4: once the pair is DONE no stop of it rests on any venue."""
    for venue in r.venues.values():
        for instrument in venue.books:
            assert venue.resting(instrument) == []


def _power_cut(_: object) -> None:
    raise PowerCutError


# -- legging: thinner first, exact second leg, shortfall unwound -------------------------------


def test_the_thinner_leg_goes_first_and_both_legs_end_protected() -> None:
    """4.7: the thinner venue's leg first as a capped IOC; each leg its own verified stop."""
    r, plan, report = _opened(okx_first=True)
    okx, bybit = r.venues[VenueId.OKX], r.venues[VenueId.BYBIT]
    assert report.first == 1
    assert [(call.method, call.instrument) for call in r.sequence] == [
        ("enter", OKX_BTC),
        ("protect", OKX_BTC),
        ("enter", BYBIT_BTC),
        ("protect", BYBIT_BTC),
    ]
    entry = okx.sent("enter")[0]
    assert (entry.origin, entry.role, entry.reduce_only) == ("AI", "ent", False)
    assert entry.cap_price == plan.legs[1].cap_price
    assert okx.position(OKX_BTC) == Decimal(-1)
    assert bybit.position(BYBIT_BTC) == Decimal(1)
    stops = [okx.sent("protect")[0], bybit.sent("protect")[0]]
    assert [stop.role for stop in stops] == ["stp", "stp"]


def test_the_first_leg_goes_first_on_a_tie_and_when_the_other_is_thinner() -> None:
    r = rig()
    report = _open(r, carry_plan())
    assert report.first == 0
    r = rig()
    r.venues[VenueId.BYBIT].books[BYBIT_BTC].depth = Decimal(1)
    assert _open(r, carry_plan()).first == 0


def scenario_second_leg_sized_by_the_fill() -> None:
    """M23-3's killing scenario: a partial first leg sizes the second leg EXACTLY."""
    r = rig()
    r.venues[VenueId.BYBIT].script(BYBIT_BTC, fills("0.4"))
    plan = carry_plan()
    report = _open(r, plan)
    okx, bybit = r.venues[VenueId.OKX], r.venues[VenueId.BYBIT]
    assert [call.quantity for call in okx.sent("enter")] == [Decimal("0.4")]
    assert not okx.sent("reduce")
    assert not bybit.sent("reduce")
    assert okx.position(OKX_BTC) == Decimal("-0.4")
    assert bybit.position(BYBIT_BTC) == Decimal("0.4")
    assert report.phase is PairPhase.OPEN
    assert [leg.open for leg in report.legs] == [Decimal("0.4"), Decimal("0.4")]


def test_the_second_leg_follows_for_exactly_the_filled_quantity() -> None:
    scenario_second_leg_sized_by_the_fill()


def test_a_second_leg_shortfall_is_unwound_at_once_by_lgu() -> None:
    """4.7: any shortfall is unwound at once (role lgu, reduce-only, SYSTEM, never capped)."""
    r = rig()
    r.venues[VenueId.OKX].script(OKX_BTC, fills("0.3"))
    plan = carry_plan()
    report = _open(r, plan)
    bybit = r.venues[VenueId.BYBIT]
    reduces = bybit.sent("reduce")
    assert len(reduces) == 1
    unwind = reduces[0]
    assert unwind.quantity == Decimal("0.7")
    assert (unwind.role, unwind.origin, unwind.reduce_only, unwind.cap_price) == (
        "lgu",
        "SYSTEM",
        True,
        None,
    )
    assert unwind.client_id == leg_client_id(plan, 0, WriteKind.UNWIND, 0)
    assert bybit.position(BYBIT_BTC) == Decimal("0.3")
    assert r.venues[VenueId.OKX].position(OKX_BTC) == Decimal("-0.3")
    assert report.phase is PairPhase.OPEN
    assert report.legs[0].unwound == Decimal("0.7")


def test_no_fill_on_the_first_leg_sends_nothing_else() -> None:
    r = rig()
    r.venues[VenueId.BYBIT].script(BYBIT_BTC, fills("0"))
    report = _open(r, carry_plan())
    assert (report.phase, report.reason) == (PairPhase.DONE, ExitReason.NO_FILL)
    assert not r.venues[VenueId.OKX].calls
    assert [call.method for call in r.venues[VenueId.BYBIT].calls] == ["enter"]
    assert _states(report) == (LegState.FLAT, LegState.FLAT)


def test_no_entry_without_the_two_leg_authority_or_a_depth() -> None:
    """Nothing trades without the brains (readme :151): no authority, no write at all."""
    r = rig(authority=Authority(valid_for=0))
    report = _open(r, carry_plan())
    assert (report.phase, report.reason) == (PairPhase.DONE, ExitReason.REFUSED)
    assert not r.all_calls()
    r = rig()
    r.venues[VenueId.OKX].depth_unknown = True
    report = _open(r, carry_plan())
    assert (report.phase, report.reason) == (PairPhase.DONE, ExitReason.REFUSED)
    assert not r.all_calls()


def scenario_unwind_without_a_brain() -> None:
    """M23-1's killing scenario: the brains go away after the first leg (the TWO_LEG authority
    lapses); the second leg is not sent and the first is unwound at once, asking no one."""
    authority = Authority(valid_for=2)
    r = rig(authority=authority)
    report = _open(r, carry_plan())
    okx, bybit = r.venues[VenueId.OKX], r.venues[VenueId.BYBIT]
    assert not okx.sent("enter")
    reduces = bybit.sent("reduce")
    assert [(call.role, call.origin, call.quantity) for call in reduces] == [
        ("lgu", "SYSTEM", Decimal(1))
    ]
    assert bybit.position(BYBIT_BTC) == 0
    assert authority.calls == 3
    assert (report.phase, report.reason) == (PairPhase.DONE, ExitReason.SHORTFALL)
    _no_stop_rests(r)


def test_a_lapsed_authority_mid_legging_unwinds_without_waiting_for_a_brain() -> None:
    scenario_unwind_without_a_brain()


# -- timeout, UNKNOWN and a venue down mid-legging (O9/O16/O17, N3) ----------------------------


def test_a_second_leg_past_the_timeout_is_never_sent() -> None:
    """4.7: the second leg within two_leg.leg_timeout_ms of the first leg's send, or never."""
    r = rig()
    bybit = r.venues[VenueId.BYBIT]
    bybit.before["enter"] = lambda _: r.clock.advance_ns(2_001 * NS_PER_MS)
    report = _open(r, carry_plan())
    assert not r.venues[VenueId.OKX].sent("enter")
    assert [call.quantity for call in bybit.sent("reduce")] == [Decimal(1)]
    assert bybit.position(BYBIT_BTC) == 0
    assert (report.phase, report.reason) == (PairPhase.DONE, ExitReason.SHORTFALL)
    _no_stop_rests(r)


def _unknown_second_leg() -> tuple[Rig, PairPlan, PairReport]:
    """The second leg's answer is lost and its queries stay blind past the window."""
    r = rig()
    okx, bybit = r.venues[VenueId.OKX], r.venues[VenueId.BYBIT]
    okx.script(OKX_BTC, unknown("1"))
    okx.resolve_blind = True
    plan = carry_plan()
    report = _open(r, plan)
    assert len(okx.sent("enter")) == 1  # queried by client id, never sent again
    assert len(okx.sent("resolve")) >= 1
    # O9/H5-03: the UNKNOWN entry counts as filled; the hedge is not unwound under it.
    assert not bybit.sent("reduce")
    assert (bybit.position(BYBIT_BTC), okx.position(OKX_BTC)) == (Decimal(1), Decimal(-1))
    # N5: the possibly filled quantity gets its own reduce-only stop at once.
    stops = [(call.quantity, call.reduce_only, call.client_id) for call in okx.sent("protect")]
    assert stops == [(Decimal(1), True, leg_client_id(plan, 1, WriteKind.STOP, 0))]
    assert okx.resting(OKX_BTC)
    assert bybit.resting(BYBIT_BTC)
    assert report.phase is PairPhase.LEGGING
    assert report.legs[1].state is LegState.SENT
    assert report.legs[1].exposure == Decimal(1)
    assert report.legs[0].state is LegState.PROTECTED
    return r, plan, report


def scenario_unknown_second_leg_keeps_the_hedge() -> None:
    """M23-5's killing scenario: an UNKNOWN second leg never unwinds the first."""
    _unknown_second_leg()


def test_an_unknown_second_leg_keeps_the_hedge_under_stops_and_is_held() -> None:
    """O9/O16, H5-03, N5: the first leg keeps its verified stop, the possibly filled leg gets one,
    the unknown_hold_s timer alerts him once, and a late KNOWN answer completes the pair."""
    r, plan, _ = _unknown_second_leg()
    okx = r.venues[VenueId.OKX]
    r.clock.advance_ns(899 * NS_PER_S)
    assert not _poll(r, plan).alerted
    assert not r.alerts.codes
    r.clock.advance_ns(NS_PER_S)
    assert _poll(r, plan).alerted
    _poll(r, plan)
    assert r.alerts.codes == [AlertCode.UNKNOWN_HOLD]
    okx.resolve_blind = False
    report = _poll(r, plan)
    assert report.phase is PairPhase.OPEN
    assert _states(report) == (LegState.PROTECTED, LegState.PROTECTED)
    assert not any(call.method == "reduce" for call in r.all_calls())
    assert len(okx.sent("enter")) == 1


def test_an_unknown_second_leg_found_absent_is_a_shortfall_and_its_stops_are_cancelled() -> None:
    """O17: the query's NOT_SENT is ABSENT; the first leg is unwound and every stop is cancelled
    by its client id (CLEANUP) before the pair is DONE."""
    r = rig()
    okx, bybit = r.venues[VenueId.OKX], r.venues[VenueId.BYBIT]
    okx.script(OKX_BTC, unknown(None))
    okx.resolve_blind = True
    plan = carry_plan()
    assert _open(r, plan).phase is PairPhase.LEGGING
    okx.resolve_blind = False
    report = _poll(r, plan)
    assert [call.quantity for call in bybit.sent("reduce")] == [Decimal(1)]
    assert (report.phase, report.reason) == (PairPhase.DONE, ExitReason.SHORTFALL)
    _no_stop_rests(r)
    assert [call.key for call in okx.sent("cancel")] == [cleanup_key(plan, 1, 0, 0)]
    assert [call.client_id for call in okx.sent("cancel")] == [
        leg_client_id(plan, 1, WriteKind.STOP, 0)
    ]


def test_a_venue_down_mid_legging_sends_one_entry_and_unwinds_the_first_leg() -> None:
    """N3: an entry is never retried (exec.retry.entry_attempts 0); NOT_SENT is a shortfall."""
    r = rig()
    okx, bybit = r.venues[VenueId.OKX], r.venues[VenueId.BYBIT]

    def down(_: object) -> None:
        okx.health = VenueHealth.UNKNOWN

    bybit.before["protect"] = down
    plan = carry_plan()
    report = _open(r, plan)
    assert [call.client_id for call in okx.sent("enter")] == [
        leg_client_id(plan, 1, WriteKind.ENTRY, 0)
    ]
    assert okx.position(OKX_BTC) == 0
    assert bybit.position(BYBIT_BTC) == 0
    assert (report.phase, report.reason) == (PairPhase.DONE, ExitReason.SHORTFALL)
    _no_stop_rests(r)


def test_an_answer_for_another_client_id_is_never_adopted() -> None:
    """A venue answer naming another client id counts as UNKNOWN (BINDING alert); the query of
    the journaled id then tells the truth and the pair completes."""
    r = rig()
    okx = r.venues[VenueId.OKX]
    okx.answer_as = "entP00" + "0" * 26
    plan = carry_plan()
    report = _open(r, plan)
    assert AlertCode.BINDING in r.alerts.codes
    assert report.phase is PairPhase.OPEN
    assert [call.client_id for call in okx.sent("resolve")] == [
        leg_client_id(plan, 1, WriteKind.ENTRY, 0)
    ]
    assert not any(call.method == "reduce" for call in r.all_calls())


# -- the exits -----------------------------------------------------------------------------------


def scenario_coupled_close_after_adl() -> None:
    """M23-2's killing scenario: ADL on one leg closes the other leg at once."""
    r, plan, _ = _opened()
    okx, bybit = r.venues[VenueId.OKX], r.venues[VenueId.BYBIT]
    okx.adl(OKX_BTC, "1")
    report = _poll(r, plan)
    closes = [(c.quantity, c.role, c.origin, c.client_id) for c in bybit.sent("reduce")]
    assert closes == [(Decimal(1), "lgu", "SYSTEM", leg_client_id(plan, 0, WriteKind.EXIT, 0))]
    assert bybit.position(BYBIT_BTC) == 0
    assert not okx.sent("reduce")
    assert (report.phase, report.reason) == (PairPhase.DONE, ExitReason.COUPLED)


def test_adl_on_one_leg_closes_the_other_at_once() -> None:
    scenario_coupled_close_after_adl()


def test_no_stop_rests_once_the_pair_is_done() -> None:
    """Close All step 4: both stops cancelled by client id, purpose CLEANUP, slice = the stop's
    attempt; a restart sends no cancel again."""
    r, plan, _ = _opened()
    okx, bybit = r.venues[VenueId.OKX], r.venues[VenueId.BYBIT]
    okx.adl(OKX_BTC, "1")
    assert _poll(r, plan).phase is PairPhase.DONE
    _no_stop_rests(r)
    for index, venue in ((0, bybit), (1, okx)):
        (cancel,) = venue.sent("cancel")
        assert cancel.key == cleanup_key(plan, index, 0, 0)
        assert cancel.key.purpose is DispatchPurpose.CLEANUP
        assert cancel.client_id == leg_client_id(plan, index, WriteKind.STOP, 0)
    writes = _writes(r)
    _, reports = r.restart()
    assert reports == ()
    assert _writes(r) == writes


def test_a_crash_during_the_cleanup_finishes_it_after_the_restart() -> None:
    """The cancel's row is journaled first: after a crash inside it the restart asks the cancel
    again under its next attempt and leaves the answered one alone."""
    r, plan, _ = _opened()
    okx, bybit = r.venues[VenueId.OKX], r.venues[VenueId.BYBIT]
    okx.adl(OKX_BTC, "1")
    okx.before["cancel"] = _power_cut
    assert r.main is not None
    with pytest.raises(PowerCutError):
        asyncio.run(r.main.poll(plan.trade_ref))
    okx.before.clear()
    (report,) = r.restart()[1]
    assert (report.phase, report.reason) == (PairPhase.DONE, ExitReason.COUPLED)
    _no_stop_rests(r)
    assert len(bybit.sent("cancel")) == 1
    assert [call.key for call in okx.sent("cancel")] == [
        cleanup_key(plan, 1, 0, attempt) for attempt in (0, 1)
    ]


def test_a_partial_adl_closes_both_legs() -> None:
    r, plan, _ = _opened()
    okx, bybit = r.venues[VenueId.OKX], r.venues[VenueId.BYBIT]
    okx.adl(OKX_BTC, "0.4")
    report = _poll(r, plan)
    assert [call.quantity for call in okx.sent("reduce")] == [Decimal("0.6")]
    assert [call.quantity for call in bybit.sent("reduce")] == [Decimal(1)]
    assert (okx.position(OKX_BTC), bybit.position(BYBIT_BTC)) == (Decimal(0), Decimal(0))
    assert (report.phase, report.reason) == (PairPhase.DONE, ExitReason.COUPLED)


def test_a_fired_stop_closes_the_other_leg() -> None:
    r, plan, _ = _opened()
    okx, bybit = r.venues[VenueId.OKX], r.venues[VenueId.BYBIT]
    bybit.fire_stop(BYBIT_BTC)
    report = _poll(r, plan)
    assert [call.quantity for call in okx.sent("reduce")] == [Decimal(1)]
    assert okx.position(OKX_BTC) == 0
    assert (report.phase, report.reason) == (PairPhase.DONE, ExitReason.COUPLED)
    _no_stop_rests(r)


def test_both_legs_close_at_once() -> None:
    """The two closes go to their venues concurrently: a hung close on one venue never delays
    the other's; it is bounded by its deadline and finished after a query of its client id."""
    r, plan, _ = _opened()
    okx, bybit = r.venues[VenueId.OKX], r.venues[VenueId.BYBIT]
    bybit.hang.add("reduce")
    okx.books[OKX_BTC].mark = Decimal(81100)
    report = _poll(r, plan)
    (bybit_close,) = [row for row in bybit.deadlines if row[0] == "reduce"]
    (okx_close,) = [row for row in okx.deadlines if row[0] == "reduce"]
    assert bybit_close[2] == okx_close[2]  # both sent at the same monotonic time
    assert okx.position(OKX_BTC) == 0
    assert report.phase is PairPhase.EXITING
    bybit.hang.clear()
    report = _poll(r, plan)
    assert [call.client_id for call in bybit.sent("reduce")] == [
        leg_client_id(plan, 0, WriteKind.EXIT, attempt) for attempt in (0, 1)
    ]
    assert (report.phase, report.reason) == (PairPhase.DONE, ExitReason.DIVERGENCE)
    assert bybit.position(BYBIT_BTC) == 0


@pytest.mark.parametrize(("okx_mark", "exits"), [("81100", True), ("81200", False)])
def test_divergence_closes_both(okx_mark: str, exits: bool) -> None:
    """4.7: |P_L / P_S - 1| >= two_leg.max_divergence (0.01) closes both (82000/81100 - 1 =
    0.0111; 82000/81200 - 1 = 0.0099)."""
    r, plan, _ = _opened()
    r.venues[VenueId.OKX].books[OKX_BTC].mark = Decimal(okx_mark)
    report = _poll(r, plan)
    if exits:
        assert (report.phase, report.reason) == (PairPhase.DONE, ExitReason.DIVERGENCE)
        assert len(r.venues[VenueId.BYBIT].sent("reduce")) == 1
        assert len(r.venues[VenueId.OKX].sent("reduce")) == 1
    else:
        assert report.phase is PairPhase.OPEN
        assert not any(call.method == "reduce" for call in r.all_calls())


@pytest.mark.parametrize(("ratio", "exits"), [("1.99", True), ("2", False)])
def test_margin_below_twice_the_maintenance_closes_both(ratio: str, exits: bool) -> None:
    r, plan, _ = _opened()
    r.venues[VenueId.BYBIT].books[BYBIT_BTC].margin_ratio = Decimal(ratio)
    report = _poll(r, plan)
    assert (report.phase is PairPhase.DONE) is exits
    if exits:
        assert report.reason is ExitReason.MARGIN
        assert (
            r.venues[VenueId.OKX].position(OKX_BTC),
            r.venues[VenueId.BYBIT].position(BYBIT_BTC),
        ) == (Decimal(0), Decimal(0))


EXIT_TRIGGERS = ("coupled", "divergence", "margin", "unprotected")
_EXIT_REASONS = {
    "coupled": ExitReason.COUPLED,
    "divergence": ExitReason.DIVERGENCE,
    "margin": ExitReason.MARGIN,
    "unprotected": ExitReason.UNPROTECTED,
}


def _exit_without_a_brain(trigger: str) -> None:
    """The brains are gone once the pair is OPEN (the TWO_LEG authority answered its three
    entry checks, then lapsed): every exit still sends its lgu SYSTEM closes."""
    authority = Authority(valid_for=3)
    r, plan, _ = _opened(authority=authority)
    okx, bybit = r.venues[VenueId.OKX], r.venues[VenueId.BYBIT]
    if trigger == "coupled":
        okx.adl(OKX_BTC, "1")
    elif trigger == "divergence":
        okx.books[OKX_BTC].mark = Decimal(81100)
    elif trigger == "margin":
        bybit.books[BYBIT_BTC].margin_ratio = Decimal("1.5")
    else:
        okx.stop_answers.extend([ACCEPTED_NOT_RESTING] * 4)
        okx.drop_stops(OKX_BTC)
        _poll(r, plan)
        r.clock.advance_ns(ExecKeys().verify_deadline_ms * NS_PER_MS)
    report = _poll(r, plan)
    assert (report.phase, report.reason) == (PairPhase.DONE, _EXIT_REASONS[trigger])
    closes = [call for call in r.all_calls() if call.method == "reduce"]
    assert closes
    assert all(
        (call.role, call.origin, call.reduce_only) == ("lgu", "SYSTEM", True) for call in closes
    )
    assert (okx.position(OKX_BTC), bybit.position(BYBIT_BTC)) == (Decimal(0), Decimal(0))
    assert authority.calls == 3
    _no_stop_rests(r)


def scenario_exits_without_a_brain() -> None:
    """M23-4's killing scenario: every exit kind with the TWO_LEG authority lapsed."""
    for trigger in EXIT_TRIGGERS:
        _exit_without_a_brain(trigger)


@pytest.mark.parametrize("trigger", EXIT_TRIGGERS)
def test_an_exit_never_waits_for_a_brain(trigger: str) -> None:
    _exit_without_a_brain(trigger)


# -- the UNKNOWN hold (4.7; P5 line 937) ----------------------------------------------------------


def test_an_unknown_venue_holds_the_healthy_leg_then_alerts_once() -> None:
    """4.7: the healthy leg is held up to two_leg.unknown_hold_s (900), then he is alerted."""
    r, plan, _ = _opened()
    okx = r.venues[VenueId.OKX]
    okx.health = VenueHealth.UNKNOWN
    writes_before = _writes(r)
    assert _poll(r, plan).phase is PairPhase.HOLDING
    r.clock.advance_ns(899 * NS_PER_S)
    assert not _poll(r, plan).alerted
    assert not r.alerts.codes
    r.clock.advance_ns(NS_PER_S)
    assert _poll(r, plan).alerted
    _poll(r, plan)
    assert r.alerts.codes == [AlertCode.UNKNOWN_HOLD]
    assert _writes(r) == writes_before
    okx.health = VenueHealth.CONNECTED
    report = _poll(r, plan)
    assert report.phase is PairPhase.OPEN
    assert r.venues[VenueId.BYBIT].position(BYBIT_BTC) == Decimal(1)


def test_a_held_pair_still_places_a_vanished_stop_again() -> None:
    """P5 line 937: held means not closed, never unprotected (A7: re-placed at once)."""
    r, plan, _ = _opened()
    okx, bybit = r.venues[VenueId.OKX], r.venues[VenueId.BYBIT]
    okx.health = VenueHealth.UNKNOWN
    bybit.drop_stops(BYBIT_BTC)
    assert _poll(r, plan).phase is PairPhase.HOLDING
    assert [call.client_id for call in bybit.sent("protect")] == [
        leg_client_id(plan, 0, WriteKind.STOP, attempt) for attempt in (0, 1)
    ]
    report = _poll(r, plan)
    assert report.phase is PairPhase.HOLDING
    assert report.legs[0].state is LegState.PROTECTED
    assert not any(call.method == "reduce" for call in r.all_calls())


def test_a_margin_breach_while_held_closes_the_healthy_leg() -> None:
    """The healthy leg closes on its margin; the UNKNOWN leg waits under the hold timer and
    closes when its venue answers again."""
    r, plan, _ = _opened()
    okx, bybit = r.venues[VenueId.OKX], r.venues[VenueId.BYBIT]
    okx.health = VenueHealth.UNKNOWN
    bybit.books[BYBIT_BTC].margin_ratio = Decimal("1.1")
    report = _poll(r, plan)
    assert (report.phase, report.reason) == (PairPhase.EXITING, ExitReason.MARGIN)
    assert bybit.position(BYBIT_BTC) == 0
    r.clock.advance_ns(900 * NS_PER_S)
    assert _poll(r, plan).alerted
    assert r.alerts.codes == [AlertCode.UNKNOWN_HOLD]
    okx.health = VenueHealth.CONNECTED
    report = _poll(r, plan)
    assert (report.phase, report.reason) == (PairPhase.DONE, ExitReason.MARGIN)
    assert okx.position(OKX_BTC) == 0
    _no_stop_rests(r)


@pytest.mark.parametrize(("verdict", "phase"), [(False, PairPhase.DONE), (True, PairPhase.OPEN)])
def test_a_funding_change_is_re_evaluated_at_the_next_funding_time(
    verdict: bool, phase: PairPhase
) -> None:
    review = Review(verdict)
    r = rig(review=review)
    for venue, key in ((VenueId.BYBIT, BYBIT_BTC), (VenueId.OKX, OKX_BTC)):
        r.venues[venue].books[key].funding = FUNDING_8H
    plan = carry_plan()
    assert _open(r, plan).phase is PairPhase.OPEN
    okx_book = r.venues[VenueId.OKX].books[OKX_BTC]
    okx_book.funding = FUNDING_4H
    okx_book.next_funding_utc_ns = r.clock.now_utc_ns() + 3_600 * NS_PER_S
    _poll(r, plan)
    r.clock.advance_ns(3_599 * NS_PER_S)
    _poll(r, plan)
    assert not review.calls
    r.clock.advance_ns(NS_PER_S)
    report = _poll(r, plan)
    assert review.calls == [(FUNDING_8H, FUNDING_4H)]
    assert report.phase is phase
    if not verdict:
        assert report.reason is ExitReason.FUNDING
    _poll(r, plan)
    assert len(review.calls) == 1


# -- protection (INV-01, E12, N4/N5) ---------------------------------------------------------------


def test_an_unverified_stop_closes_both_at_the_verify_deadline() -> None:
    """E12: a stop accepted but not verified AT protect.verify_deadline_ms (10000) of the leg's
    first fill closes both; an accepted stop is waited for, never doubled inside the deadline."""
    r = rig()
    okx = r.venues[VenueId.OKX]
    okx.stop_answers.append(ACCEPTED_NOT_RESTING)
    plan = carry_plan()
    report = _open(r, plan)
    assert report.phase is PairPhase.OPEN
    assert _states(report) == (LegState.PROTECTED, LegState.OPEN)
    r.clock.advance_ns(ExecKeys().verify_deadline_ms * NS_PER_MS - 1)
    assert _poll(r, plan).phase is PairPhase.OPEN
    assert len(okx.sent("protect")) == 1
    r.clock.advance_ns(1)
    report = _poll(r, plan)
    assert (report.phase, report.reason) == (PairPhase.DONE, ExitReason.UNPROTECTED)
    assert (okx.position(OKX_BTC), r.venues[VenueId.BYBIT].position(BYBIT_BTC)) == (
        Decimal(0),
        Decimal(0),
    )
    _no_stop_rests(r)


def test_a_stop_answered_not_sent_is_placed_again_inside_the_deadline() -> None:
    """N4/N5: the next attempt after exec.retry.backoff_ms[0], verified inside the deadline."""
    r = rig()
    okx = r.venues[VenueId.OKX]
    okx.stop_answers.append(not_sent())
    plan = carry_plan()
    _open(r, plan)
    assert [call.client_id for call in okx.sent("protect")] == [
        leg_client_id(plan, 1, WriteKind.STOP, attempt) for attempt in (0, 1)
    ]
    report = _poll(r, plan)
    assert report.phase is PairPhase.OPEN
    assert report.legs[1].state is LegState.PROTECTED
    assert r.waiter.waited < ExecKeys().verify_deadline_ms * NS_PER_MS


def test_a_vanished_stop_is_placed_again() -> None:
    r, plan, _ = _opened()
    okx = r.venues[VenueId.OKX]
    okx.drop_stops(OKX_BTC)
    _poll(r, plan)
    report = _poll(r, plan)
    assert len(okx.sent("protect")) == 2
    assert report.phase is PairPhase.OPEN
    assert report.legs[1].state is LegState.PROTECTED


def test_closes_get_three_more_attempts_each_after_a_query_and_its_backoff() -> None:
    """N4/N13: attempts 0..exec.retry.reduce_only_attempts, each retry after a by-id query of
    the previous one and exec.retry.backoff_ms [200, 400, 800]; then one ATTEMPTS alert, which a
    restart remembers."""
    r, plan, _ = _opened()
    okx, bybit = r.venues[VenueId.OKX], r.venues[VenueId.BYBIT]
    bybit.refuse.add("reduce")
    okx.adl(OKX_BTC, "1")
    start = r.clock.monotonic_ns()
    report = _poll(r, plan)
    assert [call.client_id for call in bybit.sent("reduce")] == [
        leg_client_id(plan, 0, WriteKind.EXIT, attempt) for attempt in range(4)
    ]
    assert [call.client_id for call in bybit.sent("resolve")] == [
        leg_client_id(plan, 0, WriteKind.EXIT, attempt) for attempt in range(3)
    ]
    assert r.clock.monotonic_ns() - start == (200 + 400 + 800) * NS_PER_MS
    assert r.alerts.codes == [AlertCode.ATTEMPTS]
    assert report.phase is PairPhase.EXITING
    r.restart()
    assert r.alerts.codes == [AlertCode.ATTEMPTS]
    assert len(bybit.sent("reduce")) == 4


# -- identities, books ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("book", "letter"),
    [(RiskBook.SIMULATION, "S"), (RiskBook.PAPER, "P"), (RiskBook.LIVE, "L")],
)
def test_ids_are_deterministic_in_each_book(book: RiskBook, letter: str) -> None:
    first, second = rig(), rig()
    plan = carry_plan(book=book)
    _open(first, plan)
    _open(second, plan)
    ids = [call.client_id for call in first.all_calls()]
    assert ids == [call.client_id for call in second.all_calls()]
    assert all(OWN_CLIENT_ID_RE.fullmatch(cid) and cid[3] == letter for cid in ids)
    assert leg_client_id(plan, 0, WriteKind.UNWIND, 0).startswith("lgu" + letter)


def test_entry_and_system_ids_are_the_execution_engine_s_own() -> None:
    """The entry's key is ExecEngine.submit's DispatchKey(intent_id, PRIMARY, 0, 0) and its
    client id exec_plan.plan_dispatch's client_id(key, ent, book, segment, revision 0); a SYSTEM
    write's client id is client_id(key, role, book, segment, attempt), as protection.py and
    Recon N13 mint it (submit_system sends the request's own key and client id). An entry has
    attempt 0 only (N3)."""
    r = rig()
    plan = carry_plan()
    _open(r, plan)
    for index, venue in ((0, r.venues[VenueId.BYBIT]), (1, r.venues[VenueId.OKX])):
        intent = plan.legs[index].intent_id
        segment = plan.legs[index].instrument.segment
        (entry,) = venue.sent("enter")
        assert entry.key == DispatchKey(intent, DispatchPurpose.PRIMARY, 0, 0)
        assert entry.client_id == client_id(
            entry.key, ClientIdRole.ENT, BookLetter.PAPER, segment, 0
        )
        (stop,) = venue.sent("protect")
        assert stop.key == DispatchKey(intent, DispatchPurpose.PROTECT_STOP, 0, 0)
        assert stop.client_id == client_id(stop.key, ClientIdRole.STP, BookLetter.PAPER, segment, 0)
        for attempt in range(4):
            key = DispatchKey(intent, DispatchPurpose.EMERGENCY, attempt, 3)
            assert leg_dispatch_key(plan, index, WriteKind.EXIT, attempt) == key
            assert leg_client_id(plan, index, WriteKind.EXIT, attempt) == client_id(
                key, ClientIdRole.LGU, BookLetter.PAPER, segment, attempt
            )
    with pytest.raises(TwoLegError):
        leg_client_id(plan, 0, WriteKind.ENTRY, 1)


def test_a_backtest_book_and_malformed_pairs_are_refused() -> None:
    plan = carry_plan()
    long, short = plan.legs
    with pytest.raises(TwoLegError):
        PairPlan(trade_ref="x", book=RiskBook.BACKTEST, legs=plan.legs)
    with pytest.raises(TwoLegError):
        PairPlan(trade_ref="x", book=RiskBook.PAPER, legs=(long, long))
    with pytest.raises(TwoLegError):
        LegPlan(
            intent_id=long.intent_id,
            instrument=BYBIT_BTC,
            side=Side.BUY,
            quantity=Decimal(1),
            cap_price=Decimal(100),
            stop_price=Decimal(101),
        )
    with pytest.raises(TwoLegError):
        LegPlan(
            intent_id="ti_not-an-id",
            instrument=BYBIT_BTC,
            side=Side.BUY,
            quantity=Decimal(1),
            cap_price=Decimal(100),
            stop_price=Decimal(99),
        )

    def short_with(*, quantity: Decimal, intent: str) -> LegPlan:
        return LegPlan(
            intent_id=intent,
            instrument=short.instrument,
            side=short.side,
            quantity=quantity,
            cap_price=short.cap_price,
            stop_price=short.stop_price,
        )

    for other in (
        short_with(quantity=Decimal(2), intent=short.intent_id),
        short_with(quantity=short.quantity, intent=long.intent_id),
    ):
        with pytest.raises(TwoLegError):
            PairPlan(trade_ref="x", book=RiskBook.PAPER, legs=(long, other))
    with pytest.raises(TwoLegError):
        ExecKeys(entry_attempts=1)
    with pytest.raises(TwoLegError):
        ExecKeys(backoff_ms=(200, 400))


# -- restart replay ------------------------------------------------------------------------------


def test_open_requires_the_restore_and_a_duplicate_sends_nothing_again() -> None:
    r, plan, report = _opened()
    calls = len(r.all_calls())
    second = r.coordinator()
    with pytest.raises(TwoLegError, match="RESTORE_FIRST"):
        asyncio.run(second.open(plan))
    asyncio.run(second.restore())
    assert asyncio.run(second.open(plan)) == report
    assert len(r.all_calls()) == calls
    assert asyncio.run(second.poll(plan.trade_ref)).phase is PairPhase.OPEN


def test_restart_replay_of_an_open_pair_sends_nothing() -> None:
    r, _, report = _opened()
    writes = _writes(r)
    assert r.restart()[1] == (report,)
    assert _writes(r) == writes


def _crash_on_second_entry(r: Rig) -> PairPlan:
    """The process dies inside the second leg's entry: its sent row has no result row."""
    okx = r.venues[VenueId.OKX]
    plan = carry_plan()
    with pytest.raises(PowerCutError):
        _open(r, plan)
    entries = [row for row in r.journal.payloads("sent") if row["kind"] == "ENTRY"]
    answers = [row for row in r.journal.payloads("result") if row["kind"] == "ENTRY"]
    assert [row["leg"] for row in entries] == [0, 1]
    assert [row["leg"] for row in answers] == [0]
    okx.crash_after.clear()
    okx.before.clear()
    return plan


def test_restart_after_a_crash_before_the_second_entry_left_is_a_shortfall() -> None:
    """The second leg's sent row exists, the venue never got it: the query answers NOT_SENT
    (O17 ABSENT), and since an entry is never retried (N3) the first leg is unwound."""
    r = rig()
    okx, bybit = r.venues[VenueId.OKX], r.venues[VenueId.BYBIT]
    okx.before["enter"] = _power_cut
    plan = _crash_on_second_entry(r)
    (report,) = r.restart()[1]
    assert not okx.sent("enter")
    assert [call.client_id for call in okx.sent("resolve")] == [
        leg_client_id(plan, 1, WriteKind.ENTRY, 0)
    ]
    assert [call.quantity for call in bybit.sent("reduce")] == [Decimal(1)]
    assert (okx.position(OKX_BTC), bybit.position(BYBIT_BTC)) == (Decimal(0), Decimal(0))
    assert (report.phase, report.reason) == (PairPhase.DONE, ExitReason.SHORTFALL)
    _no_stop_rests(r)


def test_restart_after_a_crash_once_the_second_entry_filled() -> None:
    """The venue took and filled the second entry before the crash: the restart learns it by a
    query of the SAME client id and never sends the entry again."""
    r = rig()
    okx = r.venues[VenueId.OKX]
    okx.crash_after.add("enter")
    plan = _crash_on_second_entry(r)
    (report,) = r.restart()[1]
    assert [call.client_id for call in okx.sent("enter")] == [
        leg_client_id(plan, 1, WriteKind.ENTRY, 0)
    ]
    assert okx.sent("resolve")[0].client_id == leg_client_id(plan, 1, WriteKind.ENTRY, 0)
    assert report.phase is PairPhase.OPEN
    assert not any(call.method == "reduce" for call in r.all_calls())


def test_restart_after_the_window_unwinds_the_first_leg() -> None:
    r = rig()
    okx = r.venues[VenueId.OKX]
    okx.before["enter"] = _power_cut
    _crash_on_second_entry(r)
    r.clock.advance_ns(3 * NS_PER_S)
    (report,) = r.restart()[1]
    assert not okx.sent("enter")
    assert r.venues[VenueId.BYBIT].position(BYBIT_BTC) == 0
    assert (report.phase, report.reason) == (PairPhase.DONE, ExitReason.SHORTFALL)


def test_a_tampered_pair_is_refused_alone_and_the_others_restart() -> None:
    """One malformed pair never stops the restore of the others (FAULT alert; its trade_ref is
    refused for good)."""
    r, plan, _ = _opened()
    assert r.main is not None
    asyncio.run(r.main.open(carry_plan(trade_ref="carry-2")))
    action, text = r.journal.rows[1]
    assert action.startswith(f"two_leg.{plan.trade_ref}.")
    r.journal.rows[1] = (action, text.replace(plan.trade_ref, "other-ref"))
    coordinator, reports = r.restart()
    assert [report.trade_ref for report in reports] == ["carry-2"]
    assert coordinator.refused == {plan.trade_ref}
    assert AlertCode.FAULT in r.alerts.codes
    with pytest.raises(TwoLegError):
        asyncio.run(coordinator.open(plan))


def _first_result(r: Rig, kind: WriteKind) -> int:
    for position, (action, text) in enumerate(r.journal.rows):
        if action.endswith(".result") and json.loads(text)["kind"] == kind.value:
            return position
    raise AssertionError(kind)


@pytest.mark.parametrize(
    ("kind", "edit"),
    [
        (WriteKind.ENTRY, {"filled": "2"}),
        (WriteKind.ENTRY, {"filled": "-1"}),
        (WriteKind.ENTRY, {"outcome": "UNKNOWN"}),
        (WriteKind.STOP, {"filled": "1"}),
    ],
)
def test_a_tampered_result_row_is_refused(kind: WriteKind, edit: dict[str, str]) -> None:
    """Replay holds the live invariants: no negative or oversized fill, no fill on a stop and
    none on an answer that is not KNOWN."""
    r, plan, _ = _opened()
    position = _first_result(r, kind)
    action, text = r.journal.rows[position]
    payload = json.loads(text)
    payload.update(edit)
    r.journal.rows[position] = (action, json.dumps(payload, sort_keys=True))
    coordinator, reports = r.restart()
    assert reports == ()
    assert coordinator.refused == {plan.trade_ref}


# -- ports that hang or raise, a failing journal (P5 line 453) ----------------------------------


def test_a_port_that_hangs_is_bounded_by_its_deadline() -> None:
    """The second leg's entry hangs: it is cut at its deadline (the window's end) and counted
    UNKNOWN; its possible fill is protected and held; its query then decides the shortfall."""
    r = rig()
    okx, bybit = r.venues[VenueId.OKX], r.venues[VenueId.BYBIT]
    okx.hang.add("enter")
    plan = carry_plan()
    report = _open(r, plan)
    (entry,) = [row for row in okx.deadlines if row[0] == "enter"]
    assert entry[1] == entry[2] + 2_000 * NS_PER_MS  # the window's end
    assert report.phase is PairPhase.LEGGING
    assert report.legs[1].exposure == Decimal(1)
    assert okx.resting(OKX_BTC)
    assert not bybit.sent("reduce")
    okx.hang.clear()
    report = _poll(r, plan)
    assert [call.quantity for call in bybit.sent("reduce")] == [Decimal(1)]
    assert (report.phase, report.reason) == (PairPhase.DONE, ExitReason.SHORTFALL)
    _no_stop_rests(r)


def test_a_port_that_raises_is_an_unknown_answer() -> None:
    r = rig()
    okx, bybit = r.venues[VenueId.OKX], r.venues[VenueId.BYBIT]
    okx.fail.add("enter")
    plan = carry_plan()
    report = _open(r, plan)
    assert report.fault is None
    assert [call.quantity for call in bybit.sent("reduce")] == [Decimal(1)]
    assert (report.phase, report.reason) == (PairPhase.DONE, ExitReason.SHORTFALL)
    r, plan, _ = _opened()
    r.venues[VenueId.BYBIT].fail.add("observe")
    assert _poll(r, plan).phase is PairPhase.HOLDING


def test_a_failing_journal_ends_the_pass_of_that_pair_only() -> None:
    """Write-ahead: no venue write follows a row that could not be journaled; the pass ends with
    a fault and one FAULT alert, and the next pass goes on."""
    r, plan, _ = _opened()
    okx, bybit = r.venues[VenueId.OKX], r.venues[VenueId.BYBIT]
    okx.adl(OKX_BTC, "1")
    r.journal.fail_on = f"{plan.trade_ref}."
    assert r.main is not None
    report = asyncio.run(r.main.poll(plan.trade_ref))
    assert report.fault == "OSError"
    assert r.alerts.codes == [AlertCode.FAULT]
    assert not bybit.sent("reduce")
    r.journal.fail_on = None
    report = _poll(r, plan)
    assert (report.phase, report.reason) == (PairPhase.DONE, ExitReason.COUPLED)


def test_sl_c2_perpetual_against_the_quarter_on_one_venue() -> None:
    """SL-C2: both legs on the one Binance account (scripted here; FakeBinance in the contract
    suite)."""
    r = rig()
    plan = calendar_plan()
    report = _open(r, plan)
    binance = r.venues[VenueId.BINANCE]
    assert report.phase is PairPhase.OPEN
    assert binance.position(BINANCE_PERP) == Decimal("0.5")
    assert binance.position(BINANCE_QUARTER) == Decimal("-0.5")
    assert len(binance.sent("protect")) == 2


def test_a_first_leg_not_sent_ends_the_pair_with_nothing_exposed() -> None:
    r = rig()
    r.venues[VenueId.BYBIT].script(BYBIT_BTC, not_sent())
    report = _open(r, carry_plan())
    assert (report.phase, report.reason) == (PairPhase.DONE, ExitReason.NO_FILL)
    assert not r.venues[VenueId.OKX].calls
