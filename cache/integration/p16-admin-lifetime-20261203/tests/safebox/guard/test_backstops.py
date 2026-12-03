"""SI6 backstops: B1-B4, the per-position protection lock, S*_pos and the attribution rule.

Owner document: .cache/si-design/PLAN.md section 4.5 "Backstops" (QR-17, QR2-07, QR2-08, QR2-09)
and task SI6 (tests "backstops on all four fakes", "B1 at S*_pos", "the replace race",
"attribution"; mutations of B1, B2, B3 and B4). Every expected number is written from the plan.
"""

from decimal import Decimal
from pathlib import Path

import pytest

from tests.safebox import guard_support as gs
from trader_safebox.guard.accounting import PoolTerms, TrimCandidate
from trader_safebox.guard.backstops import (
    B1_GRACE_NS,
    Action,
    Answer,
    Attribution,
    B1Engine,
    B2Flatten,
    Backstop,
    CoreStop,
    Form,
    MemoryStars,
    Open,
    Protected,
    ProtectionLocks,
    ReplaceEnd,
    SqliteStars,
    StarProofConflictError,
    StopStatus,
    Trigger,
    b3_actions,
    b4_read,
    band_edge,
    replace_holder,
)
from trader_safebox.guard.cover import HeldPosition
from trader_safebox.guard.money import Side
from trader_safebox.guard.rules import Role
from trader_safebox.wire import MarginMode, Venue

S = 1_000_000_000
T0 = gs.NOW_NS
D = Decimal
SYM = gs.SYMBOL
FOUR = (Venue.BINANCE, Venue.BYBIT, Venue.OKX, Venue.KRAKEN)


def engine(
    stars: dict[tuple[Venue, str], Decimal] | None = None,
) -> tuple[B1Engine, ProtectionLocks]:
    locks = ProtectionLocks()
    return B1Engine(MemoryStars(stars), locks), locks


def position(**kw: object) -> HeldPosition:
    base: dict[str, object] = {"grew_at_ns": T0}
    base.update(kw)
    return gs.held(**base)  # type: ignore[arg-type]


def tracked(
    venue: Venue = Venue.BINANCE,
    stars: dict[tuple[Venue, str], Decimal] | None = None,
    **kw: object,
) -> tuple[B1Engine, ProtectionLocks, tuple[Venue, str]]:
    b1, locks = engine(stars)
    b1.track(Protected(venue=venue, position=position(**kw), tick=D("0.01")))
    return b1, locks, (venue, SYM)


def is_reducing(action: Action, held: HeldPosition) -> bool:
    """Every backstop order is a VALID_STOP or a reduce-only order of our position, never above
    its quantity (mutation: B1 opening a position)."""
    within = action.qty is None or action.qty <= held.qty
    return action.closes is held.side and within and action.role in {Role.GPS, Role.GFL, Role.GFD}


# --- B1 (a): 10 s after growth ---------------------------------------------------------------


@pytest.mark.parametrize("venue", FOUR)
def test_b1_does_not_fire_at_9_9s_and_fires_at_10s(venue: Venue) -> None:
    b1, _, key = tracked(venue, stops=())
    assert b1.poll(T0 + B1_GRACE_NS - S // 10) == ()
    reads = b1.poll(T0 + B1_GRACE_NS)
    assert [r.trigger for r in reads] == [Trigger.B1_A]
    actions = b1.confirmed(key, position(stops=()), T0 + B1_GRACE_NS)
    assert len(actions) == 1
    assert actions[0].backstop is Backstop.B1
    assert actions[0].role is Role.GPS
    assert actions[0].price == D(99)
    assert is_reducing(actions[0], position())


def test_b1_fires_after_exactly_one_confirming_read() -> None:
    b1, _, key = tracked(stops=())
    assert len(b1.poll(T0 + B1_GRACE_NS)) == 1
    assert b1.poll(T0 + B1_GRACE_NS + S) == ()  # one read pending, never a second
    assert b1.confirmed(key, position(stops=()), T0 + B1_GRACE_NS + S)  # fires on that read


@pytest.mark.parametrize("venue", FOUR)
def test_an_expired_stop_event_fires_b1_after_one_confirm_read(venue: Venue) -> None:
    b1, _, key = tracked(venue)
    read = b1.stop_event(key, "stop-1", StopStatus.EXPIRED, T0 + S)
    assert read is not None
    assert read.trigger is Trigger.B1_B
    actions = b1.confirmed(key, position(stops=()), T0 + S)
    assert [a.role for a in actions] == [Role.GPS]


@pytest.mark.parametrize("venue", [Venue.BYBIT, Venue.OKX, Venue.KRAKEN])
def test_a_60_percent_cover_after_an_add_fires_b1_for_the_remaining_40(venue: Venue) -> None:
    partial = (gs.stop_order(trigger="99", quantity="0.6"),)
    b1, _, key = tracked(venue, stops=partial)
    assert b1.poll(T0 + B1_GRACE_NS)
    actions = b1.confirmed(key, position(stops=partial), T0 + B1_GRACE_NS)
    assert actions[0].form is Form.STOP_QUANTITY
    assert actions[0].qty == D("0.4")


def test_binance_covers_with_close_position_then_the_quantity_form_on_4137() -> None:
    b1, _, key = tracked(stops=())
    b1.poll(T0 + B1_GRACE_NS)
    first = b1.confirmed(key, position(stops=()), T0 + B1_GRACE_NS)[0]
    assert first.form is Form.STOP_CLOSE_POSITION
    assert first.qty is None
    follow = b1.answered(key, first, Answer.CLOSE_POSITION_REFUSED, T0 + B1_GRACE_NS)
    assert isinstance(follow[0], Action)
    assert follow[0].form is Form.STOP_QUANTITY
    assert follow[0].qty == D(1)  # reduceOnly=true with quantity = abs(positionAmt)


def test_a_whole_position_close_in_flight_means_no_fire() -> None:
    b1, _, key = tracked(stops=())
    b1.close_sent(key, T0 + 9 * S)
    assert b1.poll(T0 + B1_GRACE_NS) == ()
    held = position(stops=(), in_flight=True)
    b1.get(key).pending = Trigger.B1_A  # type: ignore[union-attr]
    assert b1.confirmed(key, held, T0 + 20 * S) == ()


def test_the_mark_through_s_star_for_15s_gives_a_reduce_only_close() -> None:
    b1, _, key = tracked()
    assert b1.mark(key, D("98.9"), T0) is None
    assert b1.mark(key, D("98.9"), T0 + 14 * S) is None
    read = b1.mark(key, D("98.9"), T0 + 15 * S)
    assert read is not None
    assert read.trigger is Trigger.B1_C
    actions = b1.confirmed(key, position(mark="98.9"), T0 + 15 * S)
    assert actions[0].form is Form.CLOSE_MARKET
    assert actions[0].qty == D(1)
    assert actions[0].role is Role.GFL
    assert actions[0].attribution is Attribution.MARKET_BACKSTOP  # whole cover existed


def test_kraken_b1_close_is_the_ioc_never_mkt() -> None:
    b1, _, key = tracked(Venue.KRAKEN)
    b1.mark(key, D("98"), T0)
    b1.mark(key, D("98"), T0 + 15 * S)
    actions = b1.confirmed(key, position(mark="98"), T0 + 15 * S)
    assert actions[0].form is Form.CLOSE_IOC


# --- B1 at S*_pos (QR2-09) -------------------------------------------------------------------


@pytest.mark.parametrize("venue", FOUR)
def test_a_break_even_stop_cancelled_by_the_venue_gives_gps_at_the_entry(venue: Venue) -> None:
    at_entry = (gs.stop_order(trigger="100"),)
    b1, _, key = tracked(
        venue, stars={(venue, SYM): D(100)}, stops=at_entry, s_star="100", mark="101"
    )
    assert b1.stop_event(key, "stop-1", StopStatus.CANCELED, T0 + S) is not None
    actions = b1.confirmed(key, position(stops=(), s_star="100", mark="101"), T0 + S)
    assert actions[0].price == D(100)  # S*_pos, not the declared stop 99


@pytest.mark.parametrize("venue", FOUR)
def test_a_trailing_stop_expiring_with_the_mark_through_s_star_closes_at_once(
    venue: Venue,
) -> None:
    star = {(venue, SYM): D("101.5")}
    b1, _, key = tracked(
        venue, stars=star, stops=(gs.stop_order(trigger="101.5"),), s_star="101.5", mark="102"
    )
    assert b1.stop_event(key, "stop-1", StopStatus.EXPIRED, T0 + S) is not None
    actions = b1.confirmed(key, position(stops=(), s_star="101.5", mark="101.4"), T0 + S)
    assert actions[0].form in {Form.CLOSE_MARKET, Form.CLOSE_IOC}
    assert actions[0].price is None


def test_star_refresh_observes_one_committed_snapshot(tmp_path: Path) -> None:
    path = tmp_path / "sbox.db"
    key = Venue.BINANCE, SYM
    writer = SqliteStars(path)
    try:
        before = writer.change(*key, writer.proof(*key), price=D("98"), declared=D("95"))
        reader = SqliteStars(path)
        try:

            def advance_during_read(statement: str) -> None:
                if "FROM own_position" in statement:
                    writer.change(*key, before, price=D("99"), declared=D("96"))

            reader._db.set_trace_callback(advance_during_read)
            observed = reader.refresh(*key)
            after = writer.proof(*key)
            assert after.revision == before.revision + 1
            assert observed in (before, after)
        finally:
            reader.close()
    finally:
        writer.close()


def test_unchanged_star_request_refuses_newer_durable_revision(tmp_path: Path) -> None:
    path = tmp_path / "sbox.db"
    key = Venue.BINANCE, SYM
    reader = SqliteStars(path)
    writer = SqliteStars(path)
    try:
        original = reader.proof(*key)
        committed = writer.change(*key, original, price=D("99"), declared=D("96"))
        with pytest.raises(StarProofConflictError):
            reader.change(*key, original, price=original.price, declared=original.declared)
        assert reader.proof(*key) == committed
    finally:
        reader.close()
        writer.close()


@pytest.mark.parametrize("venue", FOUR)
def test_after_a_restart_with_an_s_star_row_listen_after_protect_places_at_s_star(
    venue: Venue, tmp_path: Path
) -> None:
    stars = SqliteStars(tmp_path / "sbox.db")
    stars.put(venue, SYM, D("99.5"))
    stars.close()
    reopened = SqliteStars(tmp_path / "sbox.db")
    try:
        b1 = B1Engine(reopened, ProtectionLocks())
        b1.track(Protected(venue=venue, position=position(stops=()), tick=D("0.01")))
        key = (venue, SYM)
        read = b1.listen_after_protect(key)
        assert read.trigger is Trigger.START
        actions = b1.confirmed(key, position(stops=()), T0 + S)
        assert actions[0].price == D("99.5")
    finally:
        reopened.close()


def test_mutation_b1_uses_s_star_not_the_declared_stop_when_s_star_is_tighter() -> None:
    b1, _, key = tracked(stars={(Venue.BYBIT, SYM): D("99.8")}, venue=Venue.BYBIT, stops=())
    b1.poll(T0 + B1_GRACE_NS)
    actions = b1.confirmed(key, position(stops=(), s_star="99.8"), T0 + B1_GRACE_NS)
    assert actions[0].price == D("99.8")


def test_without_an_s_star_row_b1_uses_the_declared_stop() -> None:
    b1, _, key = tracked(venue=Venue.OKX, stops=())
    b1.poll(T0 + B1_GRACE_NS)
    actions = b1.confirmed(key, position(stops=()), T0 + B1_GRACE_NS)
    assert actions[0].price == D(99)


# --- the replace race (QR2-08) ----------------------------------------------------------------


def test_replace_race_canceled_push_before_rest_and_b1_read_before_placement() -> None:
    b1, locks, key = tracked(stops=(gs.stop_order(client_id="old", trigger="99"),))
    start = T0 + B1_GRACE_NS - S // 2
    assert locks.acquire(key, replace_holder("old"), start)
    # The CANCELED push of the replace's own cancel_client_id arrives first: no trigger (b).
    assert b1.stop_event(key, "old", StopStatus.CANCELED, start + S // 10) is None
    # B1's poll fires (a) and its read is served before the new placement: no action under lock.
    reads = b1.poll(T0 + B1_GRACE_NS)
    assert reads
    assert b1.confirmed(key, position(stops=()), T0 + B1_GRACE_NS) == ()
    new = gs.stop_order(client_id="new", trigger="99.5")
    done = T0 + B1_GRACE_NS + S // 2
    follow = b1.replace_finished(
        key, cancel_client_id="old", end=ReplaceEnd.NEW_ACKED, new_stop=new, now_ns=done
    )
    assert [type(f).__name__ for f in follow] == ["ConfirmRead"]
    after = b1.confirmed(key, position(stops=(new,), s_star="99.5"), done)
    assert after == ()  # no firing, no S1, no MARKET close
    assert b1.star(key) == D("99.5")  # S*_pos ends at the new price


def test_b1_stop_winning_the_race_is_adopted_and_no_market_close_is_sent() -> None:
    b1, locks, key = tracked(stops=())
    locks.acquire(key, replace_holder("old"), T0)
    b1_stop = gs.stop_order(client_id="gps-1", trigger="99")
    follow = b1.replace_finished(
        key, cancel_client_id="old", end=ReplaceEnd.ADOPTED, new_stop=b1_stop, now_ns=T0 + S
    )
    assert all(not isinstance(f, Action) for f in follow)
    assert b1.confirmed(key, position(stops=(b1_stop,)), T0 + S) == ()


def test_a_replacement_failing_with_2021_sends_the_gfl_close() -> None:
    b1, locks, key = tracked()
    locks.acquire(key, replace_holder("old"), T0)
    follow = b1.replace_finished(
        key, cancel_client_id="old", end=ReplaceEnd.WOULD_TRIGGER, new_stop=None, now_ns=T0 + S
    )
    assert len(follow) == 1
    assert isinstance(follow[0], Action)
    assert follow[0].role is Role.GFL
    assert follow[0].form is Form.CLOSE_MARKET


def test_mutation_b1_still_fires_on_expired_under_the_replace_lock() -> None:
    other = gs.stop_order(client_id="other", trigger="99")
    b1, locks, key = tracked(stops=(other,))
    locks.acquire(key, replace_holder("old"), T0)
    assert b1.stop_event(key, "other", StopStatus.EXPIRED, T0 + S) is not None


def test_mutation_b1_never_resends_the_same_form_after_a_uniqueness_error() -> None:
    b1, _, key = tracked(stops=())
    b1.poll(T0 + B1_GRACE_NS)
    first = b1.confirmed(key, position(stops=()), T0 + B1_GRACE_NS)[0]
    follow = b1.answered(key, first, Answer.UNIQUENESS, T0 + B1_GRACE_NS)
    assert [type(f).__name__ for f in follow] == ["ConfirmRead"]
    # The read shows no whole cover: the quantity form, never closePosition again.
    second = b1.confirmed(key, position(stops=()), T0 + B1_GRACE_NS + S)
    assert second[0].form is Form.STOP_QUANTITY
    b1.answered(key, second[0], Answer.UNIQUENESS, T0 + 12 * S)
    assert b1.confirmed(key, position(stops=()), T0 + 13 * S) == ()


def test_a_uniqueness_read_with_whole_cover_stands_down() -> None:
    b1, _, key = tracked(stops=())
    b1.poll(T0 + B1_GRACE_NS)
    first = b1.confirmed(key, position(stops=()), T0 + B1_GRACE_NS)[0]
    b1.answered(key, first, Answer.UNIQUENESS, T0 + B1_GRACE_NS)
    assert b1.confirmed(key, position(), T0 + B1_GRACE_NS + S) == ()


def test_would_trigger_at_once_sends_the_close() -> None:
    b1, _, key = tracked(venue=Venue.BYBIT, stops=())
    b1.poll(T0 + B1_GRACE_NS)
    first = b1.confirmed(key, position(stops=()), T0 + B1_GRACE_NS)[0]
    follow = b1.answered(key, first, Answer.WOULD_TRIGGER, T0 + B1_GRACE_NS)
    assert isinstance(follow[0], Action)
    assert follow[0].form is Form.CLOSE_MARKET


# --- attribution (QR2-07) ----------------------------------------------------------------------


def test_b1_a_with_no_core_stop_request_is_s1() -> None:
    b1, _, key = tracked(stops=())
    b1.poll(T0 + B1_GRACE_NS)
    assert b1.confirmed(key, position(stops=()), T0 + B1_GRACE_NS)[0].attribution is Attribution.S1


def test_b1_a_after_core_sent_a_stop_the_venue_rejected_is_market_backstop() -> None:
    b1, _, key = tracked(stops=())
    b1.core_stop(key, CoreStop.VENUE_REJECTED)
    b1.poll(T0 + B1_GRACE_NS)
    action = b1.confirmed(key, position(stops=()), T0 + B1_GRACE_NS)[0]
    assert action.attribution is Attribution.MARKET_BACKSTOP


def test_b1_a_after_a_categorical_refusal_of_core_stop_is_s1() -> None:
    b1, _, key = tracked(stops=())
    b1.core_stop(key, CoreStop.REFUSED_CATEGORICAL)
    b1.poll(T0 + B1_GRACE_NS)
    assert b1.confirmed(key, position(stops=()), T0 + B1_GRACE_NS)[0].attribution is Attribution.S1


def test_b1_b_after_core_touched_the_stop_is_s1_and_triggered_not_filled_is_market() -> None:
    b1, _, key = tracked()
    b1.core_stop(key, CoreStop.NONE, client_id="stop-1")
    b1.stop_event(key, "stop-1", StopStatus.CANCELED, T0 + S)
    assert b1.confirmed(key, position(stops=()), T0 + S)[0].attribution is Attribution.S1
    kraken, _, kkey = tracked(Venue.KRAKEN)
    kraken.stop_event(kkey, "stop-1", StopStatus.TRIGGERED_NOT_FILLED, T0 + S)
    action = kraken.confirmed(kkey, position(stops=()), T0 + S)[0]
    assert action.attribution is Attribution.MARKET_BACKSTOP  # a Kraken IOC remainder


def test_mutation_every_firing_is_not_s1() -> None:
    b1, _, key = tracked()
    b1.stop_event(key, "stop-1", StopStatus.CANCELED, T0 + S)  # the venue cancelled it alone
    assert b1.confirmed(key, position(stops=()), T0 + S)[0].attribution is (
        Attribution.MARKET_BACKSTOP
    )


# --- B2 FLATTEN --------------------------------------------------------------------------------


def opens(venue: Venue = Venue.BINANCE) -> tuple[Open, ...]:
    return (
        Open(venue=venue, symbol="A", side=Side.LONG, qty=D(1), notional_usd=D(50),
             mark=D(100), tick=D("0.1")),
        Open(venue=venue, symbol="B", side=Side.SHORT, qty=D(2), notional_usd=D(80),
             mark=D(100), tick=D("0.1")),
    )  # fmt: skip


def test_b2_at_120s_ioc_then_market_largest_notional_first() -> None:
    b2 = B2Flatten()
    b2.latch(frozenset({Venue.BINANCE}), T0)
    assert b2.round(opens(), T0 + 119 * S, D(15)) == ()
    first = b2.round(opens(), T0 + 120 * S, D(15))
    assert [a.symbol for a in first] == ["B", "A"]
    assert {a.form for a in first} == {Form.CLOSE_IOC}
    assert first[0].price == band_edge(Side.SHORT, D(100), D(15), D("0.1"))
    assert b2.round(opens(), T0 + 124 * S, D(15)) == ()  # every 5 s
    second = b2.round(opens(), T0 + 125 * S, D(15))
    assert {a.form for a in second} == {Form.CLOSE_MARKET}
    assert all(
        a.qty == o.qty
        for a, o in zip(second, sorted(opens(), key=lambda o: -o.notional_usd), strict=True)
    )


def test_b2_on_kraken_is_an_ioc_on_every_attempt_repriced_from_the_fresh_mark() -> None:
    b2 = B2Flatten()
    b2.latch(frozenset({Venue.KRAKEN}), T0)
    thin = (Open(venue=Venue.KRAKEN, symbol="PF_XBTUSD", side=Side.LONG, qty=D(1),
                 notional_usd=D(100), mark=D(100), tick=D("0.5")),)  # fmt: skip
    first = b2.round(thin, T0 + 120 * S, D(100))
    assert first[0].form is Form.CLOSE_IOC
    remainder = (Open(venue=Venue.KRAKEN, symbol="PF_XBTUSD", side=Side.LONG, qty=D("0.4"),
                      notional_usd=D(38), mark=D(95), tick=D("0.5")),)  # fmt: skip
    second = b2.round(remainder, T0 + 125 * S, D(100))
    assert second[0].form is Form.CLOSE_IOC
    assert second[0].qty == D("0.4")
    assert second[0].price is not None
    assert first[0].price is not None
    assert second[0].price < first[0].price  # deeper, from the fresh mark


def test_mutation_b2_never_touches_a_foreign_position_or_another_venue() -> None:
    b2 = B2Flatten()
    b2.latch(frozenset({Venue.BINANCE}), T0)
    actions = b2.round((*opens(), *opens(Venue.OKX)), T0 + 120 * S, D(15))
    assert {a.venue for a in actions} == {Venue.BINANCE}


def test_b2_attribution_s1_unless_core_sent_a_reduce_only_close() -> None:
    b2 = B2Flatten()
    b2.latch(frozenset({Venue.BINANCE}), T0)
    b2.core_close((Venue.BINANCE, "A"))
    actions = {a.symbol: a.attribution for a in b2.round(opens(), T0 + 120 * S, D(15))}
    assert actions == {"A": Attribution.MARKET_BACKSTOP, "B": Attribution.S1}


# --- B3 FUNDING_GUARD -------------------------------------------------------------------------


def ten_positions() -> tuple[dict[str, Open], tuple[TrimCandidate, ...]]:
    positions, candidates = {}, []
    for index in range(10):
        key = f"S{index}"
        positions[key] = Open(venue=Venue.BINANCE, symbol=key, side=Side.LONG, qty=D(10),
                              notional_usd=D(100), mark=D(10), tick=D("0.001"))  # fmt: skip
        candidates.append(
            TrimCandidate(
                key=key,
                pool_id="BINANCE.USDT",
                qty=D(10),
                step=D("0.1"),
                min_qty=D("0.1"),
                unit_cost_usd=D(10),
                x_pos_usd=D("-0.05"),  # a 0.05% stop on 100 USD
                unrealized_usd=D(0),
                f_next_usd=D(2),  # a 2% funding rate on 100 USD
            )
        )
    return positions, tuple(candidates)


def test_b3_trims_ten_positions_by_the_smallest_quantities_never_closing_a_savable_one() -> None:
    positions, candidates = ten_positions()
    pools = (PoolTerms(pool_id="BINANCE.USDT", unrealized_usd=D(0), k_usd=D(0)),)
    actions, result = b3_actions(
        positions=positions,
        candidates=candidates,
        pools=pools,
        other_held=(),
        budget=D(15),
        f_v=D("0.0006"),
        a=D("0.002"),
        band_bps=D(15),
    )
    assert result is not None
    assert result.fits
    assert actions
    assert all(a.role is Role.GFD and a.form is Form.CLOSE_IOC for a in actions)
    assert all(a.attribution is Attribution.MARKET_BACKSTOP for a in actions)  # never S1
    assert not result.trims[-1].whole  # the last trim is the smallest cut that restores
    assert sum(t.qty for t in result.trims) < D(100)


def test_b3_one_partial_trim_restores_the_fit_rounded_up_to_the_step() -> None:
    positions, candidates = ten_positions()
    pools = (PoolTerms(pool_id="BINANCE.USDT", unrealized_usd=D(0), k_usd=D(0)),)
    _, result = b3_actions(
        positions=positions,
        candidates=candidates,
        pools=pools,
        other_held=(),
        budget=D(19),
        f_v=D("0.0006"),
        a=D("0.002"),
        band_bps=D(15),
    )
    assert result is not None
    assert result.fits
    assert len(result.trims) == 1
    trim = result.trims[0]
    assert not trim.whole  # mutation: B3 closes whole positions
    assert trim.qty < D(10)
    assert trim.qty % D("0.1") == 0


def test_b3_trims_shorts_under_negative_funding_before_t_f() -> None:
    from trader_safebox.guard.funding import next_payment_usd  # noqa: PLC0415
    from trader_safebox.guard.market import FundingRow  # noqa: PLC0415

    row = FundingRow(predicted=D("-0.01"), last=D("-0.001"), next_funding_ms=0,
                     interval_ms=28_800_000, event_ms=0, published_ms=None)  # fmt: skip
    f_next = next_payment_usd(Side.SHORT, D(100), row)
    assert f_next == D(1)  # phi_s = max(0, -(-1%), -(-0.1%)) = 1% (QR2-01)
    positions = {"S": Open(venue=Venue.BINANCE, symbol="S", side=Side.SHORT, qty=D(10),
                           notional_usd=D(100), mark=D(10), tick=D("0.001"))}  # fmt: skip
    candidate = TrimCandidate(key="S", pool_id="P", qty=D(10), step=D("0.1"), min_qty=D("0.1"),
                              unit_cost_usd=D(10), x_pos_usd=D(-2), unrealized_usd=D(0),
                              f_next_usd=f_next)  # fmt: skip
    actions, _ = b3_actions(
        positions=positions,
        candidates=(candidate,),
        pools=(PoolTerms(pool_id="P", unrealized_usd=D(0), k_usd=D(0)),),
        other_held=(),
        budget=D("2.5"),
        f_v=D("0.0006"),
        a=D("0.002"),
        band_bps=D(15),
    )
    assert actions
    assert actions[0].closes is Side.SHORT


def test_mutation_b3_disabled_is_a_switch_and_on_by_default() -> None:
    positions, candidates = ten_positions()
    pools = (PoolTerms(pool_id="BINANCE.USDT", unrealized_usd=D(0), k_usd=D(0)),)
    kwargs = {"positions": positions, "candidates": candidates, "pools": pools,
              "other_held": (), "budget": D(15), "f_v": D("0.0006"), "a": D("0.002"),
              "band_bps": D(15)}  # fmt: skip
    assert b3_actions(**kwargs)[0]  # type: ignore[arg-type]
    assert b3_actions(**kwargs, enabled=False) == ((), None)  # type: ignore[arg-type]


# --- B4 LIQ_BUFFER -----------------------------------------------------------------------------


def b4_item(venue: Venue = Venue.BINANCE, **kw: object) -> Protected:
    return Protected(
        venue=venue,
        position=position(entry_price="100", stop="98", **kw),
        tick=D("0.01"),
        signed_leverage=20,
        venue_leverage=20,
    )


def test_b4_fires_on_two_reads_10s_apart_with_4161_and_an_unchanged_liquidation_price() -> None:
    item = b4_item()
    # LP 96.5 lies 1.5 beyond S*_pos 98, less than B x 2 = 6: breached.
    assert b4_read(item, liquidation_price=D("96.5"), buffer_mult=3, now_ns=T0, star=D(98)) is None
    assert b4_read(item, liquidation_price=D("96.5"), buffer_mult=3, now_ns=T0 + 9 * S,
                   star=D(98)) is None  # fmt: skip
    # Core reduced 50% and Binance refused a leverage change (-4161): the LP did not move.
    item.position = position(entry_price="100", stop="98", qty="0.5")
    action = b4_read(item, liquidation_price=D("96.5"), buffer_mult=3, now_ns=T0 + 10 * S,
                     star=D(98))  # fmt: skip
    assert action is not None
    assert action.role is Role.GPS
    assert action.form is Form.STOP_QUANTITY
    assert action.price == D("99.13")  # 100 - 3.5 / 4 = 99.125, rounded toward the entry
    assert item.adds_blocked
    assert action.attribution is Attribution.GUARD_MODEL_DRIFT


def test_b4_never_fires_with_s_star_at_or_beyond_the_entry() -> None:
    item = b4_item(s_star="100")
    for at in (T0, T0 + 20 * S):
        assert b4_read(item, liquidation_price=D("99.9"), buffer_mult=3, now_ns=at,
                       star=D(100)) is None  # fmt: skip


def test_b4_is_s1_only_when_the_venue_leverage_differs_from_what_sbox_signed() -> None:
    item = b4_item()
    item.venue_leverage = 40
    b4_read(item, liquidation_price=D("96.5"), buffer_mult=3, now_ns=T0, star=D(98))
    action = b4_read(item, liquidation_price=D("96.5"), buffer_mult=3, now_ns=T0 + 10 * S,
                     star=D(98))  # fmt: skip
    assert action is not None
    assert action.attribution is Attribution.S1


def test_a_kraken_short_at_d_0_487_and_l_40_gives_guard_model_drift_not_s1() -> None:
    item = Protected(
        venue=Venue.KRAKEN,
        position=position(side=Side.SHORT, entry_price="100", stop="100.487",
                          stops=(gs.stop_order(closes=Side.SHORT, trigger="100.487"),)),
        tick=D("0.001"),
        signed_leverage=40,
        venue_leverage=40,
        signed_margin=MarginMode.ISOLATED,
        venue_margin=MarginMode.ISOLATED,
    )  # fmt: skip
    star = D("100.487")
    b4_read(item, liquidation_price=D("101.5"), buffer_mult=3, now_ns=T0, star=star)
    action = b4_read(item, liquidation_price=D("101.5"), buffer_mult=3, now_ns=T0 + 10 * S,
                     star=star)  # fmt: skip
    assert action is not None
    assert action.attribution is Attribution.GUARD_MODEL_DRIFT


def test_mutation_b4_never_adds_margin_or_changes_leverage() -> None:
    item = b4_item(mark="99.0")
    b4_read(item, liquidation_price=D("96.5"), buffer_mult=3, now_ns=T0, star=D(98))
    action = b4_read(item, liquidation_price=D("96.5"), buffer_mult=3, now_ns=T0 + 10 * S,
                     star=D(98))  # fmt: skip
    assert action is not None
    assert action.form in {Form.STOP_QUANTITY, Form.CLOSE_MARKET, Form.CLOSE_IOC}
    assert set(Form) == {
        Form.STOP_CLOSE_POSITION,
        Form.STOP_QUANTITY,
        Form.CLOSE_IOC,
        Form.CLOSE_MARKET,
    }  # no margin or leverage form exists


def test_b4_mark_through_s_prime_closes_reduce_only() -> None:
    item = b4_item(mark="99.1")
    b4_read(item, liquidation_price=D("96.5"), buffer_mult=3, now_ns=T0, star=D(98))
    action = b4_read(item, liquidation_price=D("96.5"), buffer_mult=3, now_ns=T0 + 10 * S,
                     star=D(98))  # fmt: skip
    assert action is not None
    assert action.form is Form.CLOSE_MARKET
    assert action.role is Role.GFL


# --- the lock and the remaining mutations -----------------------------------------------------


def test_the_protection_lock_is_one_per_position_and_expires() -> None:
    locks = ProtectionLocks()
    key = (Venue.BINANCE, SYM)
    assert locks.acquire(key, "B1", T0)
    assert not locks.acquire(key, replace_holder("x"), T0 + S)
    assert locks.acquire((Venue.BINANCE, "ETHUSDT"), "B4", T0)
    assert locks.acquire(key, replace_holder("x"), T0 + 3 * S)  # max_gap passed
    locks.release(key, replace_holder("x"))
    assert locks.holder(key, T0 + 3 * S) is None


def test_mutation_a_partial_cover_is_not_counted_as_covered() -> None:
    partial = (gs.stop_order(trigger="99", quantity="0.99"),)
    b1, _, _ = tracked(stops=partial)
    assert b1.poll(T0 + B1_GRACE_NS)


def test_mutation_b1_places_a_market_stop_never_a_limit_or_a_partial_stop() -> None:
    b1, _, key = tracked(venue=Venue.BYBIT, stops=())
    b1.poll(T0 + B1_GRACE_NS)
    action = b1.confirmed(key, position(stops=()), T0 + B1_GRACE_NS)[0]
    assert action.form is Form.STOP_QUANTITY
    assert action.qty == D(1)  # the whole uncovered quantity


def test_a_foreign_position_is_never_tracked_or_touched() -> None:
    b1, _ = engine()
    assert b1.poll(T0 + 60 * S) == ()
    assert b1.stop_event((Venue.BINANCE, "FOREIGN"), "x", StopStatus.EXPIRED, T0) is None
    assert b1.mark((Venue.BINANCE, "FOREIGN"), D(1), T0) is None


def test_switch_off_means_no_b1() -> None:
    b1, _, _ = tracked(stops=())
    b1.enabled = False
    assert b1.poll(T0 + B1_GRACE_NS) == ()
