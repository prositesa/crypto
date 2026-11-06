"""MV23 two-leg coordinator on scripted venues (.cache/mv-design/PLAN.md section 4.7, task MV23).

Each test names the section 4.7 bullet it holds. The scripted venues (two_leg_support) record every
write with its client id, so the tests read what reached each venue, not what the coordinator
believes. The fake-venue scenarios (FakeBinance SL-C2, FakeBybit plus FakeOKX SL-C7) are in
tests/contract/venue/test_two_leg_fakes.py; the mutations M23-1..M23-3 in
test_two_leg_mutations.py run the ``scenario_*`` functions of this module.
"""

import asyncio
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
    fills,
    not_sent,
    rig,
    unknown,
)
from trader.execution.two_leg import (
    AlertCode,
    ExitReason,
    FundingTerms,
    LegOutcome,
    LegPlan,
    LegState,
    PairPhase,
    PairPlan,
    PairReport,
    TwoLegError,
    TwoLegKeys,
    VenueHealth,
    WriteKind,
    leg_client_id,
    leg_intent_id,
)
from trader_domain.exchange_models import Side
from trader_domain.exec_ids import OWN_CLIENT_ID_RE
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import VenueId

FUNDING_8H = FundingTerms(28_800, Decimal("0.0075"))
FUNDING_4H = FundingTerms(14_400, Decimal("0.0075"))


def _open(r: Rig, plan: PairPlan) -> PairReport:
    """Open with the rig's live coordinator (``_poll`` keeps using it)."""
    r.main = r.coordinator()
    return asyncio.run(r.main.open(plan))


def _states(report: PairReport) -> tuple[LegState, LegState]:
    first, second = report.legs
    return first.state, second.state


def _opened(*, okx_first: bool = False) -> tuple[Rig, PairPlan, PairReport]:
    r = rig()
    if okx_first:
        r.venues[VenueId.OKX].books[OKX_BTC].depth = Decimal(2)
    plan = carry_plan()
    report = _open(r, plan)
    assert report.phase is PairPhase.OPEN
    assert _states(report) == (LegState.PROTECTED, LegState.PROTECTED)
    return r, plan, report


def _poll(r: Rig, plan: PairPlan) -> PairReport:
    assert r.main is not None
    return asyncio.run(r.main.poll(plan.trade_ref))


def _writes(r: Rig) -> list[tuple[str, str]]:
    """Every write that reached a venue, in order (queries left out)."""
    return [(call.method, call.client_id) for call in r.sequence if call.method != "resolve"]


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


def test_a_lapsed_authority_mid_legging_unwinds_without_waiting_for_a_brain() -> None:
    scenario_unwind_without_a_brain()


# -- timeout and a venue down mid-legging --------------------------------------------------------


def test_a_second_leg_past_the_timeout_is_never_sent() -> None:
    """4.7: the second leg within two_leg.leg_timeout_ms of the first leg's send, or never."""
    r = rig()
    bybit = r.venues[VenueId.BYBIT]
    bybit.before["protect"] = lambda _: r.clock.advance_ns(2_001 * NS_PER_MS)
    report = _open(r, carry_plan())
    assert not r.venues[VenueId.OKX].sent("enter")
    assert [call.quantity for call in bybit.sent("reduce")] == [Decimal(1)]
    assert bybit.position(BYBIT_BTC) == 0
    assert (report.phase, report.reason) == (PairPhase.DONE, ExitReason.SHORTFALL)


def test_an_unanswered_second_leg_is_queried_until_the_timeout_then_reconciled() -> None:
    """The second leg's answer is lost: queried (never resent) up to the window, the first leg
    unwound at the window; when the lost entry later shows a fill, that fill is unwound too."""
    r = rig()
    okx, bybit = r.venues[VenueId.OKX], r.venues[VenueId.BYBIT]
    okx.script(OKX_BTC, unknown("1"))
    okx.resolve_blind = True
    plan = carry_plan()
    report = _open(r, plan)
    assert r.pause.waited >= TwoLegKeys().leg_timeout_ms * NS_PER_MS
    assert len(okx.sent("enter")) == 1
    assert len(okx.sent("resolve")) >= 2
    assert [call.quantity for call in bybit.sent("reduce")] == [Decimal(1)]
    assert report.phase is PairPhase.LEGGING
    assert report.legs[1].state is LegState.SENT
    okx.resolve_blind = False
    report = _poll(r, plan)
    assert [(call.quantity, call.role, call.client_id) for call in okx.sent("reduce")] == [
        (Decimal(1), "lgu", leg_client_id(plan, 1, WriteKind.UNWIND, 0))
    ]
    assert okx.position(OKX_BTC) == 0
    assert bybit.position(BYBIT_BTC) == 0
    assert (report.phase, report.reason) == (PairPhase.DONE, ExitReason.SHORTFALL)
    assert len(okx.sent("enter")) == 1


def test_a_venue_down_mid_legging_unwinds_the_first_leg() -> None:
    r = rig()
    okx, bybit = r.venues[VenueId.OKX], r.venues[VenueId.BYBIT]

    def down(_: object) -> None:
        okx.health = VenueHealth.UNKNOWN

    bybit.before["protect"] = down
    plan = carry_plan()
    report = _open(r, plan)
    attempts = okx.sent("enter")
    assert len(attempts) >= 2
    assert len({call.client_id for call in attempts}) == len(attempts)
    assert attempts[0].client_id == leg_client_id(plan, 1, WriteKind.ENTRY, 0)
    assert okx.position(OKX_BTC) == 0
    assert bybit.position(BYBIT_BTC) == 0
    assert (report.phase, report.reason) == (PairPhase.DONE, ExitReason.SHORTFALL)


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


def test_an_unverified_stop_is_placed_again_then_both_close() -> None:
    """INV-01: a stop not resting within stop_verify_ms is placed again; a second failure
    closes both legs (UNPROTECTED)."""
    r = rig()
    okx = r.venues[VenueId.OKX]
    accepted_not_resting = Answer(LegOutcome.KNOWN, Decimal(0), None)
    okx.stop_answers.extend((accepted_not_resting, accepted_not_resting))
    plan = carry_plan()
    report = _open(r, plan)
    assert report.phase is PairPhase.OPEN
    assert _states(report) == (LegState.PROTECTED, LegState.OPEN)
    r.clock.advance_ns(5 * NS_PER_S)
    _poll(r, plan)
    assert [call.client_id for call in okx.sent("protect")] == [
        leg_client_id(plan, 1, WriteKind.STOP, attempt) for attempt in (0, 1)
    ]
    r.clock.advance_ns(5 * NS_PER_S)
    report = _poll(r, plan)
    assert (report.phase, report.reason) == (PairPhase.DONE, ExitReason.UNPROTECTED)
    assert (okx.position(OKX_BTC), r.venues[VenueId.BYBIT].position(BYBIT_BTC)) == (
        Decimal(0),
        Decimal(0),
    )


def test_a_vanished_stop_is_placed_again() -> None:
    r, plan, _ = _opened()
    okx = r.venues[VenueId.OKX]
    okx.drop_stops(OKX_BTC)
    _poll(r, plan)
    report = _poll(r, plan)
    assert len(okx.sent("protect")) == 2
    assert report.phase is PairPhase.OPEN
    assert report.legs[1].state is LegState.PROTECTED


# -- identities, books, restart replay ---------------------------------------------------------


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
    assert leg_intent_id(plan.trade_ref, 0) != leg_intent_id(plan.trade_ref, 1)
    assert leg_client_id(plan, 0, WriteKind.UNWIND, 0).startswith("lgu" + letter)


def test_a_backtest_book_and_malformed_pairs_are_refused() -> None:
    plan = carry_plan()
    with pytest.raises(TwoLegError):
        PairPlan(trade_ref="x", book=RiskBook.BACKTEST, legs=plan.legs)
    with pytest.raises(TwoLegError):
        PairPlan(trade_ref="x", book=RiskBook.PAPER, legs=(plan.legs[0], plan.legs[0]))
    with pytest.raises(TwoLegError):
        LegPlan(
            instrument=BYBIT_BTC,
            side=Side.BUY,
            quantity=Decimal(1),
            cap_price=Decimal(100),
            stop_price=Decimal(101),
        )
    short = plan.legs[1]
    with pytest.raises(TwoLegError):
        PairPlan(
            trade_ref="x",
            book=RiskBook.PAPER,
            legs=(
                plan.legs[0],
                LegPlan(
                    instrument=short.instrument,
                    side=short.side,
                    quantity=Decimal(2),
                    cap_price=short.cap_price,
                    stop_price=short.stop_price,
                ),
            ),
        )


def test_a_duplicate_open_sends_nothing_again() -> None:
    r, plan, report = _opened()
    calls = len(r.all_calls())
    second = r.coordinator()
    assert asyncio.run(second.open(plan)) == report
    assert len(r.all_calls()) == calls
    assert asyncio.run(second.poll(plan.trade_ref)).phase is PairPhase.OPEN


def test_restart_replay_of_an_open_pair_sends_nothing() -> None:
    r, _, report = _opened()
    writes = _writes(r)
    assert asyncio.run(r.coordinator().restore()) == (report,)
    assert _writes(r) == writes


def _crash_on_second_entry(r: Rig) -> PairPlan:
    okx = r.venues[VenueId.OKX]
    plan = carry_plan()
    with pytest.raises(PowerCutError):
        _open(r, plan)
    assert r.journal.kinds()[-1] == "sent"
    okx.crash_after.clear()
    okx.before.clear()
    return plan


def test_restart_after_a_crash_before_the_second_entry_left() -> None:
    """The second leg's sent row exists, the venue never got it: the query says NOT_SENT and the
    restart decides again under the NEXT attempt (a new client id), inside the window."""
    r = rig()
    okx = r.venues[VenueId.OKX]

    def power_cut(_: object) -> None:
        raise PowerCutError

    okx.before["enter"] = power_cut
    plan = _crash_on_second_entry(r)
    report = asyncio.run(r.coordinator().restore())[0]
    assert [call.client_id for call in okx.sent("enter")] == [
        leg_client_id(plan, 1, WriteKind.ENTRY, 1)
    ]
    assert leg_client_id(plan, 1, WriteKind.ENTRY, 0) not in okx.received
    assert okx.position(OKX_BTC) == Decimal(-1)
    assert len(r.venues[VenueId.BYBIT].sent("enter")) == 1
    assert report.phase is PairPhase.OPEN


def test_restart_after_a_crash_once_the_second_entry_filled() -> None:
    """The venue took and filled the second entry before the crash: the restart learns it by a
    query of the SAME client id and never sends the entry again."""
    r = rig()
    okx = r.venues[VenueId.OKX]
    okx.crash_after.add("enter")
    plan = _crash_on_second_entry(r)
    report = asyncio.run(r.coordinator().restore())[0]
    assert [call.client_id for call in okx.sent("enter")] == [
        leg_client_id(plan, 1, WriteKind.ENTRY, 0)
    ]
    assert okx.sent("resolve")[0].client_id == leg_client_id(plan, 1, WriteKind.ENTRY, 0)
    assert report.phase is PairPhase.OPEN
    assert not any(call.method == "reduce" for call in r.all_calls())


def test_restart_after_the_window_unwinds_the_first_leg() -> None:
    r = rig()
    okx = r.venues[VenueId.OKX]

    def power_cut(_: object) -> None:
        raise PowerCutError

    okx.before["enter"] = power_cut
    _crash_on_second_entry(r)
    r.clock.advance_ns(3 * NS_PER_S)
    report = asyncio.run(r.coordinator().restore())[0]
    assert not okx.sent("enter")  # the lost attempt never arrived; none is sent after the window
    assert r.venues[VenueId.BYBIT].position(BYBIT_BTC) == 0
    assert (report.phase, report.reason) == (PairPhase.DONE, ExitReason.SHORTFALL)


def test_a_tampered_journal_row_is_refused() -> None:
    r, plan, _ = _opened()
    action, text = r.journal.rows[1]
    r.journal.rows[1] = (action, text.replace(plan.trade_ref, "other-ref"))
    with pytest.raises(TwoLegError):
        asyncio.run(r.coordinator().restore())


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
