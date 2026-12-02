"""SI6 review fixes: B1/B4 never duplicate, FAILED retries, partial fills, UNRESTORED, freshness
from the stream only for the state it updates, E_v^day at 00:00, and the Kraken 6.D inputs.

Owner document: .cache/si-design/PLAN.md section 4.5 (B1 "ONE confirming read", "no firing while a
whole-position reduce-only close of sbox is in flight", the U8 rule; B4 on two reads 10 s apart;
G3 "two full reads of THAT venue at least 10 s apart" and "Freshness may come from the venue's
private stream"; GV-0 rule 5), section 6.D (the Unified Wallet rule, G6K, G15's maker-protection
hold, the PnL preference) and task SI6 (mutations "stale facts reported fresh", "B1 resends the
same closePosition form", "a deposit counted as PnL").
"""

import json
from decimal import Decimal

from tests.safebox import guard_support as gs
from tests.safebox.guard import support
from tests.safebox.guard.test_backstops import T0, b4_item, position, tracked
from trader_safebox.codes import GuardCode
from trader_safebox.guard.backstops import (
    B1_GRACE_NS,
    Action,
    Answer,
    ConfirmRead,
    Form,
    Trigger,
    b4_read,
)
from trader_safebox.guard.money import Side
from trader_safebox.guard.rules import Action as RuleAction
from trader_safebox.guard.rules import Pending
from trader_safebox.guard.staleness import freshness_refusal
from trader_safebox.guard.view import (
    DAY_NS,
    NoticeKind,
    OrderRecord,
    VenueRuntime,
    parse_equity,
    parse_positions,
)
from trader_safebox.wire import Venue

S = 1_000_000_000
D = Decimal
SYM = gs.SYMBOL


# --- B1: one confirming read, one close, one stop ------------------------------------------------


def test_b1_asks_no_second_read_while_one_is_pending() -> None:
    b1, _, key = tracked()
    reads = [b1.mark(key, D("98.9"), T0 + at * S) for at in (0, 15, 16, 17)]
    assert [r.trigger for r in reads if r is not None] == [Trigger.B1_C]  # ONE read, not three


def test_b1_sends_no_second_close_before_the_first_is_answered() -> None:
    b1, _, key = tracked()
    b1.mark(key, D("98.9"), T0)
    b1.mark(key, D("98.9"), T0 + 15 * S)
    first = b1.confirmed(key, position(mark="98.9"), T0 + 15 * S)
    assert [a.form for a in first] == [Form.CLOSE_MARKET]
    item = b1.get(key)
    assert item is not None
    item.pending = Trigger.B1_C  # another read lands before any ACK
    assert b1.confirmed(key, position(mark="98.9"), T0 + 16 * S) == ()
    assert b1.mark(key, D("98.9"), T0 + 17 * S) is None  # and no new read is asked for


def test_b1_would_trigger_answered_twice_sends_one_close() -> None:
    b1, _, key = tracked(venue=Venue.BYBIT, stops=())
    b1.poll(T0 + B1_GRACE_NS)
    stop = b1.confirmed(key, position(stops=()), T0 + B1_GRACE_NS)[0]
    first = b1.answered(key, stop, Answer.WOULD_TRIGGER, T0 + B1_GRACE_NS)
    second = b1.answered(key, stop, Answer.WOULD_TRIGGER, T0 + B1_GRACE_NS + S // 10)
    closes = [a for a in (*first, *second) if isinstance(a, Action)]
    assert [a.form for a in closes] == [Form.CLOSE_MARKET]


def test_b1_sends_no_second_stop_while_one_is_in_flight() -> None:
    b1, _, key = tracked(venue=Venue.OKX, stops=())
    b1.poll(T0 + B1_GRACE_NS)
    assert len(b1.confirmed(key, position(stops=()), T0 + B1_GRACE_NS)) == 1
    item = b1.get(key)
    assert item is not None
    item.pending = Trigger.B1_A  # a second read before the venue answered the first stop
    assert b1.confirmed(key, position(stops=()), T0 + B1_GRACE_NS + S) == ()


def test_after_failed_the_next_read_places_the_same_form_again() -> None:
    b1, _, key = tracked(venue=Venue.BYBIT, stops=())
    b1.poll(T0 + B1_GRACE_NS)
    stop = b1.confirmed(key, position(stops=()), T0 + B1_GRACE_NS)[0]
    assert b1.answered(key, stop, Answer.FAILED, T0 + B1_GRACE_NS) == ()
    reads = b1.poll(T0 + 20 * S)
    assert [r.trigger for r in reads] == [Trigger.B1_A]
    again = b1.confirmed(key, position(stops=()), T0 + 20 * S)
    assert [(a.form, a.qty) for a in again] == [(Form.STOP_QUANTITY, D(1))]


def test_a_refused_close_is_no_longer_in_flight() -> None:
    b1, _, key = tracked()
    b1.mark(key, D("98.9"), T0)
    b1.mark(key, D("98.9"), T0 + 15 * S)
    close = b1.confirmed(key, position(mark="98.9"), T0 + 15 * S)[0]
    b1.answered(key, close, Answer.FAILED, T0 + 15 * S)
    assert b1.mark(key, D("98.9"), T0 + 16 * S) is not None  # the next read may close again


def test_unknown_keeps_the_stop_in_flight_until_its_deadline() -> None:
    b1, _, key = tracked(venue=Venue.KRAKEN, stops=())
    b1.poll(T0 + B1_GRACE_NS)
    stop = b1.confirmed(key, position(stops=()), T0 + B1_GRACE_NS)[0]
    b1.answered(key, stop, Answer.UNKNOWN, T0 + B1_GRACE_NS)
    item = b1.get(key)
    assert item is not None
    item.pending = Trigger.B1_A
    assert b1.confirmed(key, position(stops=()), T0 + B1_GRACE_NS + S) == ()
    item.pending = Trigger.B1_A
    assert b1.confirmed(key, position(stops=()), T0 + B1_GRACE_NS + 6 * S)  # past 5 s


# --- B4: one action until its answer -------------------------------------------------------------


def test_b4_three_breached_reads_give_exactly_one_action() -> None:
    b1, locks, key = tracked()
    item = b1.get(key)
    assert item is not None
    fresh = b4_item()
    item.position, item.signed_leverage, item.venue_leverage = fresh.position, 20, 20
    b1.set_star(key, D(98))
    actions = [
        b1.b4(key, liquidation_price=D("96.5"), buffer_mult=3, now_ns=T0 + at * S)
        for at in (0, 10, 20, 30)
    ]
    fired = [a for a in actions if a is not None]
    assert len(fired) == 1
    assert locks.holder(key, T0 + 11 * S) == "B4"
    b1.b4_answered(key, fired[0], Answer.ACKED, T0 + 31 * S)
    assert b1.star(key) == fired[0].price  # S*_pos moved to S'
    later = [
        b1.b4(key, liquidation_price=D("96.5"), buffer_mult=3, now_ns=T0 + at * S)
        for at in (40, 50, 60)
    ]
    assert later == [None, None, None]  # S' keeps the buffer: no new breach


def test_b4_read_alone_never_fires_twice_without_an_answer() -> None:
    item = b4_item()
    calls = [
        b4_read(item, liquidation_price=D("96.5"), buffer_mult=3, now_ns=T0 + at * S, star=D(98))
        for at in (0, 10, 20, 30, 40)
    ]
    assert sum(1 for c in calls if c is not None) == 1


# --- partial fills keep the remainder pending ----------------------------------------------------


def _pending(w: str = "10") -> Pending:
    return Pending(symbol=SYM, side=Side.LONG, pool_id="BINANCE.USDT", w_usd=D(w),
                   f_next_usd=D(1), notional_usd=D(100), leverage=10, arming=False,
                   declared_stop=D(99), inverse=False)  # fmt: skip


def _trade(client: str, state: str, filled: str, qty: str = "1") -> str:
    return json.dumps(
        {"e": "ORDER_TRADE_UPDATE", "E": 1, "T": 1,
         "o": {"s": SYM, "c": client, "S": "BUY", "o": "LIMIT", "X": state, "x": "TRADE",
               "R": False, "q": qty, "z": filled}}
    )  # fmt: skip


def test_a_partial_fill_keeps_the_unfilled_remainder_pending() -> None:
    rig = support.rig()
    item = rig.runtime.venues[Venue.BINANCE]
    cid = "entL01" + "E" * 26
    item.entry_signed(cid, _pending())
    rig.runtime.binance_event(_trade(cid, "PARTIALLY_FILLED", "0.1"), rig.clock.now_ns)
    assert SYM in item.ours
    assert list(item.pending) == [cid]
    assert item.pending[cid].w_usd == D("9.0")  # 90% of W still rests
    assert item.pending[cid].notional_usd == D("90.0")
    view = rig.runtime.view(SYM, Venue.BINANCE).venues[Venue.BINANCE]
    assert [p.w_usd for p in view.pending] == [D("9.0")]  # A_v, G8 and the gap count it
    rig.runtime.binance_event(_trade(cid, "PARTIALLY_FILLED", "0.6"), rig.clock.now_ns)
    assert item.pending[cid].w_usd == D("4.0")
    rig.runtime.binance_event(_trade(cid, "FILLED", "1"), rig.clock.now_ns)
    assert item.pending == {}
    notices = rig.runtime.drain()
    assert [n.kind for n in notices] == [NoticeKind.GREW] * 3


def test_a_cancel_after_a_partial_fill_drops_the_remainder() -> None:
    rig = support.rig()
    item = rig.runtime.venues[Venue.BINANCE]
    cid = "entL01" + "F" * 26
    item.entry_signed(cid, _pending())
    rig.runtime.binance_event(_trade(cid, "PARTIALLY_FILLED", "0.5"), rig.clock.now_ns)
    item.order_state(
        cid, OrderRecord(symbol=SYM, state="CANCELED", risk_increasing_entry=True,
                         reduce_only=False)
    )  # fmt: skip
    assert item.pending == {}


# --- freshness: the stream counts only for the state it updates -----------------------------------


def _held_rig() -> support.Rig:
    rig = support.rig()
    rig.fakes[Venue.BINANCE].open(SYM, "0.5", "100", leverage=10, liq="90")
    item = rig.runtime.venues[Venue.BINANCE]
    item.filled("ent-1", SYM, grew=True, at_ns=rig.clock.now_ns - 20 * S)
    item.declared[SYM] = D(99)
    item.stops[SYM] = (gs.stop_order(trigger="99"),)
    rig.read_all()
    return rig


def test_mutation_a_live_stream_without_account_update_is_stale_while_exposed() -> None:
    rig = _held_rig()
    frame = '{"e":"listenKeyExpired","E":1}'
    for _ in range(15):
        rig.clock.advance(1)
        rig.feed_marks()
        rig.runtime.binance_event(frame, rig.clock.now_ns)  # the connection lives
    view = rig.runtime.view(SYM, Venue.BINANCE).venues[Venue.BINANCE]
    assert freshness_refusal(Venue.BINANCE, view.freshness) is GuardCode.VIEW_STALE
    assert not view.fresh


def test_an_account_update_refreshes_balances_and_positions_from_its_own_push() -> None:
    rig = _held_rig()
    item = rig.runtime.venues[Venue.BINANCE]
    rig.clock.advance(15)
    rig.feed_marks()
    push = {
        "e": "ACCOUNT_UPDATE", "E": 1, "T": 1,
        "a": {"m": "ORDER",
              "B": [{"a": "USDT", "wb": "180", "cw": "180", "bc": "0"}],
              "P": [{"s": SYM, "pa": "0.7", "ep": "100", "up": "0", "mt": "isolated",
                     "iw": "7", "ps": "BOTH"}]},
    }  # fmt: skip
    rig.runtime.binance_event(json.dumps(push), rig.clock.now_ns)
    assert [p.wallet_usd for p in item.pools] == [D(180)]
    assert item.positions[SYM].qty == D("0.7")
    assert item.positions[SYM].liquidation == D(90)  # kept from the read (not in the push)
    assert item.equity_at_ns == item.positions_at_ns == rig.clock.now_ns
    assert item.stream_state_at_ns == rig.clock.now_ns


def test_an_algo_update_ends_our_stop_and_tells_b1() -> None:
    rig = _held_rig()
    item = rig.runtime.venues[Venue.BINANCE]
    client = item.stops[SYM][0].client_id
    push = {"e": "ALGO_UPDATE", "E": 1, "T": 1,
            "o": {"caid": client, "s": SYM, "X": "EXPIRED"}}  # fmt: skip
    rig.runtime.binance_event(json.dumps(push), rig.clock.now_ns)
    assert item.stops[SYM] == ()
    notices = rig.runtime.drain()
    assert [(n.kind, n.client_id, n.status) for n in notices] == [
        (NoticeKind.STOP_ENDED, client, "EXPIRED")
    ]
    foreign = {"e": "ALGO_UPDATE", "o": {"caid": "his-app", "s": SYM, "X": "CANCELED"}}
    rig.runtime.binance_event(json.dumps(foreign), rig.clock.now_ns)
    assert rig.runtime.drain() == ()


def _state(item: VenueRuntime) -> tuple[bool, Decimal | None]:
    return item.day_unbuilt, item.day_start_usd


def _clear(item: VenueRuntime) -> bool:
    return item.unified_wallet_clear


# --- E_v^day at 00:00 ----------------------------------------------------------------------------


def _day_runtime(at_ns: int) -> tuple[VenueRuntime, support.TestClock]:
    clock = support.TestClock(now_ns=at_ns)
    return VenueRuntime(venue=Venue.BINANCE, unrestored=False), clock


def _read(item: VenueRuntime, balance: str, at_ns: int) -> None:
    body = json.dumps(
        {"assets": [{"asset": "USDT", "walletBalance": balance, "marginBalance": balance}]}
    )
    item.equity_read(parse_equity(Venue.BINANCE, body), at_ns)
    item.positions_read(parse_positions(Venue.BINANCE, "[]"), at_ns)


def test_a_deposit_held_across_midnight_is_neither_a_loss_nor_counted_twice() -> None:
    midnight = (gs.NOW_NS // DAY_NS + 1) * DAY_NS
    item, _ = _day_runtime(midnight - 60 * S)
    _read(item, "200", midnight - 60 * S)
    item.flows.unclassified("dep-1", D(100))  # lands before the ledger classifies it
    _read(item, "300", midnight - 30 * S)
    _read(item, "300", midnight + 30 * S)  # the first read of the new day (fresh across 00:00)
    assert item.day_start_usd == D(200)  # never 300: the held deposit is not today's base
    assert item.equity_basis() - item.flows.held_usd - item.day_start_usd == 0  # no loss
    item.flow(item.flows.classified("dep-1", D(100), was_held=True))
    assert item.day_start_usd == D(300)  # booked once, at its classification
    assert item.equity_basis() - item.flows.held_usd - item.day_start_usd == 0


def test_a_venue_stale_at_midnight_waits_for_the_ledger_rebuild() -> None:
    midnight = (gs.NOW_NS // DAY_NS + 1) * DAY_NS
    item, _ = _day_runtime(midnight - 600 * S)
    _read(item, "200", midnight - 600 * S)  # 10 min before 00:00: not fresh at 00:00
    _read(item, "150", midnight + 600 * S)
    assert _state(item) == (True, None)  # never the post-gap equity
    item.day_rebuilt(midnight // DAY_NS, D(190))  # the ledger's E_v at 00:00 by time window
    assert _state(item) == (False, D(190))


def test_next_observed_midnight_uses_last_fresh_read_after_an_unbuilt_day() -> None:
    first_midnight = (gs.NOW_NS // DAY_NS + 1) * DAY_NS
    next_midnight = first_midnight + DAY_NS
    item, _ = _day_runtime(first_midnight - 600 * S)
    _read(item, "200", first_midnight - 600 * S)
    _read(item, "190", first_midnight + 600 * S)
    assert _state(item) == (True, None)

    _read(item, "185", next_midnight - 30 * S)
    assert _state(item) == (True, None)
    _read(item, "180", next_midnight + 30 * S)
    assert _state(item) == (False, D(185))
    assert item.equity_basis() == D(180)
    assert item.day_index == next_midnight // DAY_NS


def test_an_unbuilt_day_blocks_entries_as_not_restored() -> None:
    rig = support.rig()
    item = rig.runtime.venues[Venue.BINANCE]
    item.day_unbuilt = True
    view = rig.runtime.view(SYM, Venue.BINANCE).venues[Venue.BINANCE]
    assert freshness_refusal(Venue.BINANCE, view.freshness) is GuardCode.UNRESTORED
    assert not view.fresh


# --- the Kraken 6.D inputs: strict until sbox's own reads say otherwise ---------------------------


def test_kraken_inputs_are_strict_until_sboxs_own_reads_land() -> None:
    item = VenueRuntime(venue=Venue.KRAKEN)
    assert not item.unified_wallet_clear
    assert item.maker_protected_busy(gs.NOW_NS)
    item.kraken_balances('{"feed":"balances","flex_futures":{"unified_balances":false}}')
    item.kraken_instruments_read(
        '{"instruments":[{"symbol":"PF_XBTUSD","makerProtectionMillis":20},'
        '{"symbol":"PF_ETHUSD","makerProtectionMillis":0}]}'
    )
    assert _clear(item)
    assert not item.maker_protected_busy(gs.NOW_NS)
    item.kraken_balances('{"feed":"balances","unified_balances":true}')
    assert not _clear(item)


def test_a_spot_side_account_log_row_trips_the_unified_wallet_rule() -> None:
    item = VenueRuntime(venue=Venue.KRAKEN, unified_balances=False)
    body = json.dumps({"logs": [
        {"id": 7, "info": "futures trade", "margin_account": "flex", "asset": "usd",
         "old_balance": "100", "new_balance": "99"},
        {"id": 8, "info": "spot trade", "margin_account": "flex", "asset": "usdt",
         "old_balance": "0", "new_balance": "5"},
    ]})  # fmt: skip
    assert _clear(item)
    assert item.kraken_log_read(body) == 2
    assert not _clear(item)
    assert item.flows.held_usd == D(5)  # a positive SPOT-SIDE row is held back
    assert item.ledger_last_id == 8
    assert item.kraken_log_read(body) == 0  # never booked twice


def test_maker_protection_holds_kr_w4_while_an_own_request_is_unresolved_and_150ms_after() -> None:
    item = VenueRuntime(venue=Venue.KRAKEN)
    item.kraken_instruments_read(
        '{"instruments":[{"symbol":"PF_XBTUSD","makerProtectionMillis":20}]}'
    )
    item.unresolved["entL01" + "G" * 26] = "PF_XBTUSD"
    assert item.maker_protected_busy(gs.NOW_NS)
    item.request_resolved("entL01" + "G" * 26, gs.NOW_NS)
    assert item.maker_protected_busy(gs.NOW_NS + 149_000_000)
    assert not item.maker_protected_busy(gs.NOW_NS + 150_000_000)


def test_a_non_usd_pnl_preference_refuses_kraken_entries_until_kr_w5() -> None:
    from dataclasses import replace  # noqa: PLC0415

    item = gs.kraken_venue(fee_sample="0.0005")
    assert item.kraken is not None
    not_usd = replace(item, kraken=replace(item.kraken, pnl_usd_symbols=frozenset()))
    entry = gs.entry(v=Venue.KRAKEN, size="0.5")
    assert gs.run(entry, gs.view(not_usd)).code is GuardCode.VIEW_STALE
    assert gs.run(entry, gs.view(item)).code is None  # after sbox's one KR-W5 (USD)
    stop = replace(entry, action=RuleAction.CONDITIONAL, reduce_only=True)
    assert gs.run(stop, gs.view(not_usd)).code is not GuardCode.VIEW_STALE  # never a close


def test_the_pnl_preference_comes_from_sboxs_own_read_and_its_kr_w5() -> None:
    rig = support.rig(Venue.KRAKEN)
    fake = rig.fakes[Venue.KRAKEN]
    item = rig.runtime.venues[Venue.KRAKEN]
    fake.pnl[SYM] = "USDT"  # the account default, not USD
    rig.read_all()
    view = rig.runtime.view(SYM, Venue.KRAKEN).venues[Venue.KRAKEN]
    assert view.kraken is not None
    assert SYM not in view.kraken.pnl_usd_symbols
    item.kraken_pnl_acked(SYM)  # sbox's one KR-W5 while flat
    view = rig.runtime.view(SYM, Venue.KRAKEN).venues[Venue.KRAKEN]
    assert view.kraken is not None
    assert SYM in view.kraken.pnl_usd_symbols


def test_confirm_reads_are_one_per_position() -> None:
    b1, _, key = tracked(stops=())
    reads = b1.poll(T0 + B1_GRACE_NS)
    assert reads == (ConfirmRead(venue=key[0], symbol=key[1], trigger=Trigger.B1_A),)
    assert b1.poll(T0 + B1_GRACE_NS + S) == ()
