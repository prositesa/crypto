"""SI6 wired: the guard shell's reads, streams, GuardFacts and backstops end to end on the fakes.

Owner document: .cache/si-design/PLAN.md section 4.5 ("Backstops", the per-position protection
lock QR2-08, G14 (6)'s bridge and cancel-first, G18's GUARD and BACKSTOP lanes), 4.4 (the journal
row before any signature; rule 5 listen after protect) and task SI6 ("Behaviour"; tests "backstops
on all four fakes", "the replace race ... on FakeBinance with the uniqueness rule enforced and B1
ON", "MV29 D4 passes with the bridge and with cancel-first").

The gate-level cases use SI5's real GateWrite and Journal (Linux: the journal opens with
O_NOFOLLOW); the shell-only cases use a journal double that keeps the row order.
"""

import json
import threading
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import pytest

from tests.safebox import guard_support as gs
from tests.safebox.allowlist_samples import enabled_kraken
from tests.safebox.gate.fakes import Events, FakeClock, known_clocks, make_gate, own_id
from tests.safebox.gate.fakes import write_request as gate_request
from tests.safebox.guard import support
from tests.safebox.guard.fakes import U8_TEST_CODE, FakeExchange, FakeGuardReader
from trader_safebox import venues, wire
from trader_safebox.gate.journal import WriteAction, WriteKey, WriteState
from trader_safebox.gate.relay import Relay, ScopedFrame
from trader_safebox.gate.server import Delivered, ProtectError, protect
from trader_safebox.gate.verbs import ReplaceStop
from trader_safebox.gate.weight import WeightBook
from trader_safebox.guard.accounting import Leg, w_exact_legs
from trader_safebox.guard.backstops import (
    Action,
    Answer,
    Attribution,
    B1Engine,
    B2Flatten,
    Backstop,
    ConfirmRead,
    Form,
    MemoryStars,
    ProtectionLocks,
    SqliteStars,
    Trigger,
)
from trader_safebox.guard.money import Side
from trader_safebox.guard.rules import Role
from trader_safebox.guard.shell import (
    ANSWER_CODES,
    BackstopWriter,
    GuardProtectSteps,
    GuardShell,
    _native_retention_start,
    backstop_request,
    classify_answer,
    mint_client_id,
)
from trader_safebox.guard.view import GuardLane, ReadKind, ReadSchedule
from trader_safebox.wire import GateEffect, GateOutcomeKind, Venue

S = 1_000_000_000
D = Decimal
SYM = support.SYMBOL
BN = Venue.BINANCE
CODES = {
    venue: {**ANSWER_CODES[venue], U8_TEST_CODE: Answer.UNIQUENESS} if venue is BN
    else ANSWER_CODES[venue]
    for venue in Venue
}  # fmt: skip


@pytest.mark.parametrize(
    ("venue", "observed", "expected"),
    [
        (Venue.BINANCE, (2025, 5, 31), (2025, 2, 28)),
        (Venue.BINANCE, (2024, 5, 31), (2024, 2, 29)),
        (Venue.BINANCE, (2025, 1, 31), (2024, 10, 31)),
        (Venue.BYBIT, (2024, 2, 29), (2022, 2, 28)),
        (Venue.OKX, (2024, 5, 31), (2024, 2, 29)),
    ],
)
def test_native_retention_calendar_months_at_utc_boundaries(
    venue: Venue, observed: tuple[int, int, int], expected: tuple[int, int, int]
) -> None:
    epoch = datetime(1970, 1, 1, tzinfo=UTC)

    def utc_ns(day: tuple[int, int, int]) -> int:
        delta = datetime(*day, 17, 43, 21, 123456, tzinfo=UTC) - epoch
        return (delta.days * 86400 + delta.seconds) * 1_000_000_000 + delta.microseconds * 1000

    assert _native_retention_start(venue, utc_ns(observed)) == utc_ns(expected)


@dataclass
class JournalDouble:
    """The journal's record() as BackstopWriter calls it, keeping every row in order."""

    rows: list[tuple[str, str, WriteAction]] = field(default_factory=list)

    def placement_exists(self, client_id: str) -> bool:
        return any(cid == client_id and action is WriteAction.PLACE for cid, _, action in self.rows)

    def record(self, key: WriteKey, request_id: str, state: WriteState, **kw: object) -> None:
        del request_id
        action = kw.get("action", WriteAction.PLACE)
        assert isinstance(action, WriteAction)
        self.rows.append((key.client_id, state.value, action))

    def states(self, client_id: str) -> list[str]:
        return [state for cid, state, _ in self.rows if cid == client_id]


@dataclass
class World:
    rig: support.Rig
    shell: GuardShell
    exchange: FakeExchange
    reader: FakeGuardReader
    journal: object
    events: Events
    b1: B1Engine


@pytest.mark.parametrize("first_sends", [True, False])
def test_backstop_writer_never_resends_a_colliding_client_id(
    tmp_path: Path, first_sends: bool
) -> None:
    gate = make_gate(tmp_path / "journal")
    w = world(journal=gate.journal)
    clock = FakeClock()
    client_id = own_id("gps", 77)
    writer = BackstopWriter(
        journal=gate.journal,
        dispatcher=w.exchange,
        clocks=known_clocks(clock),
        weights=WeightBook(),
        events=Events(),
        clock=clock,
        codes=CODES,
        mint=lambda _role: client_id,
    )
    action = Action(
        backstop=Backstop.B1,
        trigger=Trigger.START,
        role=Role.GPS,
        venue=BN,
        symbol=SYM,
        closes=Side.LONG,
        form=Form.STOP_CLOSE_POSITION,
        qty=None,
        price=D(99),
        attribution=Attribution.MARKET_BACKSTOP,
    )
    try:
        first, _ = writer.place(action, authorize=lambda: first_sends)
        second, _ = writer.place(action, authorize=lambda: True)
        assert first is (Answer.ACKED if first_sends else Answer.FAILED)
        assert second is Answer.FAILED
        assert len(w.exchange.algo_posts()) == int(first_sends)
    finally:
        gate.journal.close()
    reopened = make_gate(tmp_path / "journal")
    try:
        after_restart = BackstopWriter(
            journal=reopened.journal,
            dispatcher=w.exchange,
            clocks=known_clocks(clock),
            weights=WeightBook(),
            events=Events(),
            clock=clock,
            codes=CODES,
            mint=lambda _role: client_id,
        )
        answer, _ = after_restart.place(action, authorize=lambda: True)
        assert answer is Answer.FAILED
        assert len(w.exchange.algo_posts()) == int(first_sends)
    finally:
        reopened.journal.close()


def test_backstop_client_id_claim_excludes_a_concurrent_collision(tmp_path: Path) -> None:
    gate = make_gate(tmp_path / "journal")
    w = world(journal=gate.journal)
    clock = FakeClock()
    client_id = own_id("gps", 78)
    entered, release, other_done = threading.Event(), threading.Event(), threading.Event()

    def hold(_request: object, _params: dict[str, str]) -> None:
        entered.set()
        release.wait(10)

    w.exchange.before_send = hold
    writer = BackstopWriter(
        journal=gate.journal,
        dispatcher=w.exchange,
        clocks=known_clocks(clock),
        weights=WeightBook(),
        events=Events(),
        clock=clock,
        codes=CODES,
        mint=lambda _role: client_id,
    )
    action = Action(
        backstop=Backstop.B1,
        trigger=Trigger.START,
        role=Role.GPS,
        venue=BN,
        symbol=SYM,
        closes=Side.LONG,
        form=Form.STOP_CLOSE_POSITION,
        qty=None,
        price=D(99),
        attribution=Attribution.MARKET_BACKSTOP,
    )
    outcomes: list[Answer] = []
    first = threading.Thread(target=lambda: outcomes.append(writer.place(action)[0]))

    def collide() -> None:
        outcomes.append(writer.place(action)[0])
        other_done.set()

    second = threading.Thread(target=collide)
    try:
        first.start()
        assert entered.wait(5)
        second.start()
        assert other_done.wait(5)  # the claim lock is not held across the first send
        release.set()
        first.join(10)
        second.join(10)
        assert not first.is_alive()
        assert not second.is_alive()
        assert sorted(outcomes) == sorted([Answer.FAILED, Answer.ACKED])
        assert len(w.exchange.algo_posts()) == 1
    finally:
        release.set()
        first.join(10)
        if second.ident is not None:
            second.join(10)
        gate.journal.close()


def world(
    *,
    journal: object | None = None,
    stars: object | None = None,
    stream: list[str] | None = None,
    **exchange: object,
) -> World:
    rig = support.rig(BN)
    account = rig.fakes[BN]
    venue_exchange = FakeExchange(account=account, **exchange)  # type: ignore[arg-type]
    the_journal = journal or JournalDouble()
    clock = FakeClock()
    events = Events()
    writer = BackstopWriter(
        journal=the_journal,  # type: ignore[arg-type]
        dispatcher=venue_exchange,
        clocks=known_clocks(clock),
        weights=WeightBook(),
        events=events,
        clock=clock,
        codes=CODES,
    )
    b1 = B1Engine(stars or MemoryStars(), ProtectionLocks())  # type: ignore[arg-type]
    reader = FakeGuardReader(account)
    frames = stream if stream is not None else []

    class Feed:
        def drain(self) -> list[str | None]:
            found: list[str | None] = list(frames)
            frames.clear()
            return found

    shell = GuardShell(
        runtime=rig.runtime,
        publisher=rig.publisher,
        schedule=ReadSchedule(GuardLane(), dict.fromkeys(ReadKind, 5)),
        b1=b1,
        b2=B2Flatten(),
        reader=reader,
        writer=writer,
        streams={BN: Feed()},
        events=events,
        uniqueness_codes={BN: frozenset({U8_TEST_CODE})},
    )
    return World(rig, shell, venue_exchange, reader, the_journal, events, b1)


def _held(w: World, *, stops: bool = False, star: str | None = None) -> str:
    """One position of OURS on FakeBinance (declared stop 99), filled 20 s ago."""
    account = w.rig.fakes[BN]
    account.open(SYM, "0.5", "100", leverage=10, liq="90")
    item = w.rig.runtime.venues[BN]
    item.filled("ent-1", SYM, grew=True, at_ns=w.rig.clock.now_ns - 20 * S)
    item.declared[SYM] = D(99)
    old = own_id("stp", 1)
    if stops:
        account.open_stops.append(
            {"clientAlgoId": old, "symbol": SYM, "side": "SELL", "orderType": "STOP_MARKET",
             "triggerPrice": "99", "workingType": "MARK_PRICE", "closePosition": True,
             "reduceOnly": True, "quantity": "0", "priceProtect": False, "positionSide": "BOTH",
             "algoId": 11, "algoStatus": "NEW", "actualOrderId": "", "timeInForce": "GTC"}
        )  # fmt: skip
    w.shell.tick()
    if star is not None:
        w.b1.set_star((BN, SYM), D(star))
    return old


def _advance(w: World, seconds: float) -> None:
    w.rig.clock.advance(seconds)
    w.rig.feed_marks()


# --- reads, streams and GuardFacts --------------------------------------------------------------


def test_the_shell_reads_what_is_due_and_publishes_guard_facts_every_tick() -> None:
    w = world()
    first = w.shell.tick()
    assert w.reader.paths.count("/fapi/v3/account") == 1
    assert "/fapi/v1/openAlgoOrders" in w.reader.paths
    _advance(w, 1)
    second = w.shell.tick()
    assert second.facts.facts_seq == first.facts.facts_seq + 1  # every 1 s
    assert w.reader.paths.count("/fapi/v3/account") == 1  # flat: 30 s cadence, not every tick
    _advance(w, 30)
    w.shell.tick()
    assert w.reader.paths.count("/fapi/v3/account") == 2
    assert w.rig.runtime.cited(second.sha256, second.facts.facts_seq) is not None


def test_a_failed_read_is_asked_for_again_and_the_view_ages() -> None:
    w = world()
    w.reader.failing = True
    w.shell.tick()
    _advance(w, 200)
    facts = w.shell.tick().facts.venues[BN]
    assert facts.stale  # G3 fails closed: no read landed for 200 s
    assert w.shell.state.failed_reads > 0


def test_sboxs_own_user_stream_feeds_the_event_view() -> None:
    frames: list[str] = []
    w = world(stream=frames)
    w.rig.fakes[BN].open(SYM, "0.5", "100", leverage=10, liq="90")  # the fill on the venue
    item = w.rig.runtime.venues[BN]
    cid = "entL01" + "J" * 26
    from trader_safebox.guard.rules import Pending  # noqa: PLC0415

    item.entry_signed(cid, Pending(symbol=SYM, side=Side.LONG, pool_id="BINANCE.USDT",
                                   w_usd=D(1), f_next_usd=D(0), notional_usd=D(50), leverage=10,
                                   arming=False, declared_stop=D(99), inverse=False))  # fmt: skip
    frames.append(json.dumps(
        {"e": "ORDER_TRADE_UPDATE", "E": 1, "T": 1,
         "o": {"s": SYM, "c": cid, "S": "BUY", "o": "LIMIT", "X": "FILLED", "x": "TRADE",
               "R": False, "q": "0.5", "z": "0.5"}}
    ))  # fmt: skip
    w.shell.tick()
    assert SYM in item.ours
    assert item.pending == {}


def test_relay_session_status_does_not_refresh_guard_stream_data() -> None:
    w = world()
    relay = Relay()
    subscription = relay.attach(BN)
    w.shell.streams[BN] = subscription
    state = w.rig.runtime.venues[BN]
    original = state.stream_at_ns, state.stream_state_at_ns
    relay.observe_session(subscription, "USD_M")
    relay.gap(BN)
    w.shell._drain_streams(w.rig.clock.now_ns)
    assert (state.stream_at_ns, state.stream_state_at_ns) == original
    relay.publish(BN, "{}")
    w.shell._drain_streams(w.rig.clock.now_ns)
    assert state.stream_at_ns == w.rig.clock.now_ns
    assert state.stream_state_at_ns == original[1]
    relay.detach(subscription)


def test_scoped_relay_metadata_does_not_refresh_guard_stream_data() -> None:
    w = world()
    relay = Relay()
    subscription = relay.attach(BN)
    w.shell.streams[BN] = subscription
    state = w.rig.runtime.venues[BN]
    original = state.stream_at_ns, state.stream_state_at_ns
    subscription._enqueue(ScopedFrame("USD_M", 1, "{}"))
    w.shell._drain_streams(w.rig.clock.now_ns)
    assert (state.stream_at_ns, state.stream_state_at_ns) == original
    relay.detach(subscription)


# --- B1 end to end: journal first, BACKSTOP lane, role client ids --------------------------------


def test_b1_places_a_close_position_stop_journal_first_and_never_twice() -> None:
    w = world()
    journal = w.journal
    assert isinstance(journal, JournalDouble)

    def journal_first(request: object, params: dict[str, str]) -> None:
        del request
        cid = params.get("clientAlgoId") or params.get("newClientOrderId") or ""
        assert journal.states(cid) == ["INTENT"]  # the row exists before any byte leaves

    w.exchange.before_send = journal_first
    _held(w)
    for _ in range(12):  # 10 s after growth B1 fires; the read then shows the stop
        _advance(w, 1)
        w.shell.tick()
    posts = w.exchange.algo_posts()
    assert len(posts) == 1
    assert posts[0]["closePosition"] == "true"
    assert posts[0]["triggerPrice"] == "99"
    cid = posts[0]["clientAlgoId"]
    assert cid.startswith("gps")
    assert journal.states(cid) == ["INTENT", "SENT"]
    assert "BACKSTOP_SENT" in w.events.kinds()


def test_close_position_refused_with_4137_falls_back_to_the_quantity_form() -> None:
    w = world(refuse_close_position=-4137)
    _held(w)
    for _ in range(11):
        _advance(w, 1)
        w.shell.tick()
    posts = w.exchange.algo_posts()
    assert [p.get("closePosition") for p in posts] == ["true", None]
    assert posts[1]["reduceOnly"] == "true"
    assert posts[1]["quantity"] == "0.5"  # abs(positionAmt)


def test_the_mark_through_s_star_closes_once_with_a_gfl_market_order() -> None:
    w = world()
    _held(w, stops=True)
    for _ in range(17):
        _advance(w, 1)
        w.rig.feed_marks(mark="98.5")
        w.exchange.mark = D("98.5")
        w.shell.tick()
    orders = [p for m, path, p in w.exchange.seen if path == "/fapi/v1/order"]
    assert len(orders) == 1  # one close, never one per tick
    assert orders[0]["type"] == "MARKET"
    assert orders[0]["reduceOnly"] == "true"
    assert orders[0]["newClientOrderId"].startswith("gfl")


def test_a_foreign_position_is_never_touched_by_the_shell() -> None:
    w = world()
    w.rig.fakes[BN].open(SYM, "0.5", "100", leverage=10)  # his own app's position
    for _ in range(15):
        _advance(w, 1)
        w.shell.tick()
    assert w.exchange.seen == []


# --- the replace race through SI5's ReplaceStop (Linux: the real journal) -----------------------


@dataclass
class Lease:
    role: str = "core"


def _replace(w: World, tmp_path: Path, trigger: str, old: str) -> dict[str, object]:
    gate = make_gate(
        tmp_path / "j", guard=w.rig.runtime, view=w.rig.runtime,
        dispatcher=w.exchange,  # type: ignore[arg-type] # one FakeBinance for core and sbox
        two_stops=w.shell,  # sbx composes the shell as the gate's pinned two-stops refusal
    )  # fmt: skip
    gate.journal.record(
        WriteKey("BINANCE", "USD_M", SYM, old), "p", WriteState.SENT,
        action=WriteAction.PLACE, status=200, body="{}",
    )  # fmt: skip
    verb = ReplaceStop(
        gate.pipeline, w.rig.runtime, locks=w.b1.locks, observer=w.shell,
        now_ns=w.shell.now_ns, bridge=w.shell,
    )  # fmt: skip
    new = own_id("stp", 2)
    params = {
        "algoType": "CONDITIONAL", "symbol": SYM, "side": "SELL", "type": "STOP_MARKET",
        "triggerPrice": trigger, "workingType": "MARK_PRICE", "priceProtect": "FALSE",
        "closePosition": "true", "clientAlgoId": new,
    }  # fmt: skip
    request = gate_request("BN-UM-ALGO-NEW", params, client_id=new, request_id="MV1")
    payload = {
        "request_id": "MV1", "venue": "BINANCE", "cancel_client_id": old,
        "new_stop": json.loads(wire.encode(request)),
    }  # fmt: skip
    answer = verb(Lease(), payload)  # type: ignore[arg-type]
    assert answer is not None
    return dict(answer)


def test_mv29_d4_tighten_the_stop_where_two_stops_coexist(tmp_path: Path) -> None:
    w = world(two_close_position_stops=True)
    old = _held(w, stops=True)
    answer = _replace(w, tmp_path, "99.5", old)
    assert answer["result"] == "MOVED"
    assert w.exchange.steps() == ["place", "cancel"]
    assert w.b1.star((BN, SYM)) == D("99.5")  # S*_pos ends at the new price
    assert not [p for m, p, _ in w.exchange.seen if p == "/fapi/v1/order"]  # no MARKET close


def test_mv29_d4_with_the_zero_gap_bridge(tmp_path: Path) -> None:
    w = world()  # uniqueness enforced; a quantity stop may stand beside closePosition
    old = _held(w, stops=True)
    answer = _replace(w, tmp_path, "99.5", old)
    assert answer["result"] == "MOVED"
    assert w.exchange.steps() == ["place", "place", "cancel", "place", "cancel"]
    bridge = w.exchange.algo_posts()[1]
    assert bridge["clientAlgoId"].startswith("gps")
    assert (bridge["reduceOnly"], bridge["quantity"], bridge["triggerPrice"]) == (
        "true", "0.5", "99.5",
    )  # fmt: skip
    stops = w.rig.fakes[BN].open_stops
    assert [s["triggerPrice"] for s in stops] == ["99.5"]  # the new stop alone
    assert w.b1.star((BN, SYM)) == D("99.5")


def test_mv29_d4_with_cancel_first(tmp_path: Path) -> None:
    w = world(quantity_beside_close_position=False)
    w.shell.quantity_stop_coexists = frozenset()  # U8: no quantity stop beside closePosition
    old = _held(w, stops=True)
    answer = _replace(w, tmp_path, "99.5", old)
    assert answer["result"] == "MOVED"
    assert w.exchange.steps() == ["place", "cancel", "place"]
    assert [s["triggerPrice"] for s in w.rig.fakes[BN].open_stops] == ["99.5"]


def test_b1s_stop_winning_the_race_is_adopted_and_no_market_close_is_sent(tmp_path: Path) -> None:
    w = world(quantity_beside_close_position=False)
    w.shell.quantity_stop_coexists = frozenset()
    old = _held(w, stops=True)
    gps = own_id("gps", 3)  # B1's own closePosition stop already holds the side
    w.rig.fakes[BN].open_stops.append(
        {"clientAlgoId": gps, "symbol": SYM, "side": "SELL", "orderType": "STOP_MARKET",
         "triggerPrice": "99.5", "workingType": "MARK_PRICE", "closePosition": True,
         "reduceOnly": True, "quantity": "0", "priceProtect": False, "positionSide": "BOTH",
         "algoId": 12, "algoStatus": "NEW", "actualOrderId": "", "timeInForce": "GTC"}
    )  # fmt: skip
    answer = _replace(w, tmp_path, "99.5", old)
    assert answer["result"] == "MOVE_NOT_APPLIED"  # adopted, no retry
    assert not [p for m, p, _ in w.exchange.seen if p == "/fapi/v1/order"]


def test_a_replacement_failing_with_2021_sends_the_gfl_close(tmp_path: Path) -> None:
    w = world(two_close_position_stops=True)
    old = _held(w, stops=True)
    w.exchange.mark = D("99.4")  # the venue's mark moved past the guard's own (100) meanwhile
    answer = _replace(w, tmp_path, "99.5", old)  # tighter by the guard; -2021 at the venue
    assert answer["result"] == "NOT_MOVED"
    orders = [p for m, path, p in w.exchange.seen if path == "/fapi/v1/order"]
    assert len(orders) == 1
    assert orders[0]["newClientOrderId"].startswith("gfl")


def test_a_replace_finds_b1s_lock_and_is_refused_as_a_race(tmp_path: Path) -> None:
    w = world(two_close_position_stops=True)
    old = _held(w, stops=True)
    assert w.b1.locks.acquire((BN, SYM), "B1", w.shell.now_ns(), hold_ns=5 * S)
    answer = _replace(w, tmp_path, "99.5", old)
    assert answer["result"] == "REFUSED"
    place = answer["place"]
    assert isinstance(place, dict)
    assert place["refusal"]["code"] == "GUARD.RATE"
    assert w.exchange.seen == []


# --- the gate books an entry before it signs it (Linux: the real journal) -------------------------


def test_the_gate_books_the_entry_pending_before_signing_and_drops_it_when_refused(
    tmp_path: Path,
) -> None:
    w = world(entry_status=400)
    item = w.rig.runtime.venues[BN]
    cid = own_id("ent", 4)
    seen_pending: list[bool] = []

    def pending_first(request: object, params: dict[str, str]) -> None:
        del request, params
        seen_pending.append(cid in item.pending)

    w.exchange.before_send = pending_first
    gate = make_gate(
        tmp_path / "j", guard=w.rig.runtime, view=w.rig.runtime,
        dispatcher=w.exchange,  # type: ignore[arg-type]
        entries=w.rig.runtime,  # sbx composes the runtime as SignedEntries
    )  # fmt: skip
    w.rig.publish()
    params = {
        "symbol": SYM, "side": "BUY", "type": "LIMIT", "timeInForce": "GTC", "quantity": "0.1",
        "price": "100", "newClientOrderId": cid, "selfTradePreventionMode": "EXPIRE_MAKER",
    }  # fmt: skip
    request = gate_request("BN-UM-ORDER-NEW", params, client_id=cid, envelope=w.rig.envelope())
    outcome = gate.pipeline.handle(request, role="core")
    assert outcome.outcome is GateOutcomeKind.SENT
    assert seen_pending == [True]  # A_v held the entry before the signature
    assert cid not in item.pending  # the venue refused it: no resting remainder
    assert item.since.w_usd > 0  # GV-0 "since" keeps what was signed


# --- listen after protect at start (Linux: the real journal) --------------------------------------


def test_cover_refuses_open_own_fill_without_a_registered_stop() -> None:
    w = world()
    w.rig.fakes[BN].open(SYM, "0.5", "100", leverage=10, liq="90")
    item = w.rig.runtime.venues[BN]
    item.filled("ent-1", SYM, grew=True, at_ns=w.rig.clock.now_ns)
    assert w.shell.read_kind(BN, ReadKind.POSITIONS, w.shell.now_ns())
    assert SYM in item.ours
    assert SYM in item.positions
    assert not GuardProtectSteps(w.shell).cover(BN)
    assert w.b1.get((BN, SYM)) is None


def test_cover_rechecks_owned_positions_after_the_confirming_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    w = world()
    _held(w, stops=True)
    original = GuardShell.protect_now
    new_symbol = "ETHUSDT" if SYM != "ETHUSDT" else "BTCUSDT"

    def landed(shell: GuardShell, read: ConfirmRead, now: int) -> None:
        original(shell, read, now)
        w.rig.fakes[BN].open(new_symbol, "1", "100", leverage=10, liq="90")
        item = w.rig.runtime.venues[BN]
        item.filled("ent-2", new_symbol, grew=True, at_ns=now)
        item.declared[new_symbol] = D(99)
        assert shell.read_kind(BN, ReadKind.POSITIONS, now)

    monkeypatch.setattr(GuardShell, "protect_now", landed)
    assert not GuardProtectSteps(w.shell).cover(BN)
    assert new_symbol in w.rig.runtime.venues[BN].positions
    assert w.b1.get((BN, new_symbol)) is None


def test_retired_proof_keeps_recovery_on_hold_and_actual_covered_position_owned(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = tmp_path / "sbox.db"
    reader = SqliteStars(path)
    reader.declare(BN, SYM, D(99))
    writer = SqliteStars(path)
    try:
        w = world(stars=reader)
        w.rig.fakes[BN].open(SYM, "0.5", "100", leverage=10, liq="90")
        original = GuardShell.read_kind

        def landed(shell: GuardShell, venue: Venue, kind: ReadKind, now: int) -> bool:
            result = original(shell, venue, kind, now)
            if kind is ReadKind.PROTECT:
                writer.refresh(venue, SYM)
                writer.drop(venue, SYM)
            return result

        monkeypatch.setattr(GuardShell, "read_kind", landed)
        gate = make_gate(tmp_path / "journal")
        # The competing retirement happens on the later confirmation read, after restore.
        # The gate therefore reports uncovered rather than restore's earlier ownership error.
        with pytest.raises(ProtectError, match="a position is uncovered"):
            protect(gate.journal, GuardProtectSteps(w.shell))
        item = w.rig.runtime.venues[BN]
        assert SYM in item.positions
        assert SYM in item.ours
        assert item.positions[SYM].side is Side.LONG
        assert item.positions[SYM].qty == D("0.5")
        assert writer.refresh(BN, SYM).declared is None
        assert item.economic_pending
        assert item.economic_source_pending
        (post,) = w.exchange.algo_posts()
        (observed,) = item.stops[SYM]
        assert observed.exchange_id
        assert observed.acknowledged
        assert observed.reduce_only
        assert observed.whole
        assert observed.closes is Side.LONG
        assert observed.client_id == post["clientAlgoId"]
        assert observed.trigger == D(post["triggerPrice"])
    finally:
        reader.close()
        writer.close()


def test_restore_waits_for_actual_b1_placement_ack(tmp_path: Path) -> None:
    gate = make_gate(tmp_path / "j")
    stars = MemoryStars()
    stars.declare(BN, SYM, D(99))
    w = world(journal=gate.journal, stars=stars)
    w.rig.fakes[BN].open(SYM, "0.5", "100", leverage=10, liq="90")
    steps = GuardProtectSteps(w.shell)
    before_ack: list[bool] = []

    def pending(_request: object, _params: dict[str, str]) -> None:
        assert not w.exchange.account.open_stops
        before_ack.append(steps.cover(BN))

    w.exchange.before_send = pending
    protect(gate.journal, steps)
    assert before_ack == [False]
    assert len(w.exchange.algo_posts()) == 1
    assert steps.cover(BN)


def test_unknown_b1_placement_needs_confirmed_venue_cover(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    gate = make_gate(tmp_path / "j")
    stars = MemoryStars()
    stars.declare(BN, SYM, D(99))
    w = world(journal=gate.journal, stars=stars)
    w.rig.fakes[BN].open(SYM, "0.5", "100", leverage=10, liq="90")
    steps = GuardProtectSteps(w.shell)
    apply_stop = FakeExchange._stop

    def unknown(_exchange: FakeExchange, _params: dict[str, str]) -> Delivered:
        return Delivered(503, {}, b"{}")

    monkeypatch.setattr(FakeExchange, "_stop", unknown)
    with pytest.raises(ProtectError, match="a position is uncovered"):
        protect(gate.journal, steps)
    assert not steps.cover(BN)
    (placement,) = w.exchange.algo_posts()
    assert not w.exchange.account.open_stops
    assert apply_stop(w.exchange, placement).status == 200
    assert steps.cover(BN)
    assert w.exchange.algo_posts() == [placement]


@pytest.mark.parametrize("retire", [False, True])
def test_cover_rechecks_physical_stop_and_ownership_after_dispatch(
    tmp_path: Path, retire: bool
) -> None:
    path = tmp_path / "sbox.db"
    reader = SqliteStars(path)
    reader.declare(BN, SYM, D(99))
    writer = SqliteStars(path)
    try:
        w = world(stars=reader)
        w.exchange.account.open(SYM, "0.5", "100", leverage=10, liq="90")
        steps = GuardProtectSteps(w.shell)
        steps.restore(BN)
        declared = reader.declared(BN, SYM)

        def changed(_request: object, _params: dict[str, str]) -> None:
            writer.refresh(BN, SYM)
            if retire:
                writer.drop(BN, SYM)
            else:
                writer.put(BN, SYM, D("99.5"))

        w.exchange.before_send = changed
        assert not steps.cover(BN)
        assert not steps.cover(BN)
        assert len(w.exchange.algo_posts()) == 1
        assert reader.proof(BN, SYM) == writer.refresh(BN, SYM)
        assert reader.declared(BN, SYM) == (None if retire else declared)
    finally:
        reader.close()
        writer.close()


def test_fixed_quantity_ack_does_not_cover_growth_during_dispatch() -> None:
    stars = MemoryStars()
    stars.declare(BN, SYM, D(99))
    w = world(stars=stars, refuse_close_position=-4137)
    w.exchange.account.open(SYM, "0.5", "100", leverage=10, liq="90")
    steps = GuardProtectSteps(w.shell)
    steps.restore(BN)

    def grew(_request: object, params: dict[str, str]) -> None:
        if "quantity" in params:
            w.exchange.account.open(SYM, "0.75", "100", leverage=10, liq="90")
            assert w.shell.read_kind(BN, ReadKind.POSITIONS, w.shell.now_ns())

    w.exchange.before_send = grew
    assert not steps.cover(BN)
    assert not steps.cover(BN)
    assert [p.get("quantity") for p in w.exchange.algo_posts()] == [None, "0.5"]


@pytest.mark.parametrize("before_ack", [False, True])
def test_terminal_stop_event_invalidates_unobserved_ack(
    monkeypatch: pytest.MonkeyPatch, before_ack: bool
) -> None:
    stars = MemoryStars()
    stars.declare(BN, SYM, D(99))
    w = world(stars=stars)
    w.exchange.account.open(SYM, "0.5", "100", leverage=10, liq="90")
    steps = GuardProtectSteps(w.shell)
    steps.restore(BN)

    def terminal(cid: str) -> None:
        payload = {"e": "ALGO_UPDATE", "o": {"caid": cid, "s": SYM, "X": "CANCELED"}}
        w.rig.runtime.binance_event(json.dumps(payload), w.shell.now_ns())

    def accepted(_exchange: FakeExchange, params: dict[str, str]) -> Delivered:
        if before_ack:
            terminal(params["clientAlgoId"])
        return Delivered(200, {}, b'{"algoStatus":"NEW"}')

    monkeypatch.setattr(FakeExchange, "_stop", accepted)
    assert steps.cover(BN) is not before_ack
    (placed,) = w.exchange.algo_posts()
    if not before_ack:
        terminal(placed["clientAlgoId"])
    assert not steps.cover(BN)
    assert w.rig.runtime.venues[BN].orders[placed["clientAlgoId"]].state == "CANCELED"
    assert w.exchange.algo_posts() == [placed]


@pytest.mark.parametrize("status", [200, 503])
def test_whole_close_counts_only_after_dispatch_and_for_its_original_deadline(
    monkeypatch: pytest.MonkeyPatch, status: int
) -> None:
    stars = MemoryStars()
    stars.declare(BN, SYM, D(99))
    w = world(stars=stars)
    w.exchange.account.open(SYM, "0.5", "100", leverage=10, liq="90")
    steps = GuardProtectSteps(w.shell)
    steps.restore(BN)
    w.shell.sync(w.shell.now_ns())

    def pending(_exchange: FakeExchange, _params: dict[str, str]) -> Delivered:
        assert not steps.cover(BN)
        assert not w.shell.close_whole(BN, SYM)
        return Delivered(status, {}, b"{}")

    monkeypatch.setattr(FakeExchange, "_order", pending)
    assert w.shell.close_whole(BN, SYM) == (status == 200)
    tracked = w.shell.b1.get((BN, SYM))
    assert tracked is not None
    deadline = tracked.close_until_ns
    assert deadline is not None
    assert deadline > w.shell.now_ns()
    assert not w.exchange.account.open_stops
    assert steps.cover(BN) is (status == 200)
    assert w.shell.close_whole(BN, SYM) == (status == 200)
    assert len(w.exchange.seen) == 1
    assert tracked.close_until_ns == deadline
    _advance(w, 6)
    position = w.shell.held_positions(BN)[SYM]
    assert not w.shell.covered((BN, SYM), w.shell.now_ns(), position)
    assert len(w.exchange.seen) == 1


@pytest.mark.parametrize(
    ("venue", "body", "answer"),
    [
        (BN, b'{"algoStatus":"NEW","clientAlgoId":"the-request"}', Answer.ACKED),
        (BN, b'{"code":-2021}', Answer.WOULD_TRIGGER),
        (BN, b'{"code":-1013}', Answer.UNCONFIRMED),
        (BN, b'{"algoStatus":"CANCELED"}', Answer.UNCONFIRMED),
        (BN, b'{"clientOrderId":"another-request"}', Answer.UNCONFIRMED),
        (BN, b"not JSON", Answer.UNCONFIRMED),
        (Venue.BYBIT, b'{"retCode":0,"result":{"orderLinkId":"the-request"}}', Answer.ACKED),
        (Venue.BYBIT, b'{"retCode":10001}', Answer.UNCONFIRMED),
        (Venue.BYBIT, b'{"retCode":false}', Answer.UNCONFIRMED),
        (Venue.BYBIT, b'{"retCode":10001,"retCode":0}', Answer.UNCONFIRMED),
        (Venue.OKX, b'{"code":"0","data":[{"sCode":"0","clOrdId":"the-request"}]}', Answer.ACKED),
        (Venue.OKX, b'{"code":"0","data":[{"sCode":"51008"}]}', Answer.UNCONFIRMED),
        (Venue.OKX, b'{"code":"1","data":[{"sCode":"51008"}]}', Answer.UNCONFIRMED),
        (Venue.OKX, b'{"code":"0","data":[]}', Answer.UNCONFIRMED),
        (Venue.KRAKEN, b'{"sendStatus":{"status":"placed"}}', Answer.ACKED),
    ],
)
def test_backstop_requires_the_venue_placement_ack(
    venue: Venue, body: bytes, answer: Answer
) -> None:
    assert classify_answer(venue, Delivered(200, {}, body), client_id="the-request") is answer


def test_unconfirmed_application_response_keeps_the_close_watchdog_without_asserting_cover(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stars = MemoryStars()
    stars.declare(BN, SYM, D(99))
    w = world(stars=stars)
    w.exchange.account.open(SYM, "0.5", "100", leverage=10, liq="90")
    steps = GuardProtectSteps(w.shell)
    steps.restore(BN)
    w.shell.sync(w.shell.now_ns())

    def rejected(_exchange: FakeExchange, _params: dict[str, str]) -> Delivered:
        return Delivered(200, {}, b'{"code":-1013}')

    monkeypatch.setattr(FakeExchange, "_order", rejected)
    assert not w.shell.close_whole(BN, SYM)
    assert not steps.cover(BN)
    assert not w.shell.close_whole(BN, SYM)
    assert len(w.exchange.seen) == 1


def test_after_restart_unlinked_star_gets_risk_bounded_temporary_cover(tmp_path: Path) -> None:
    stars = SqliteStars(tmp_path / "sbox.db")
    stars.declare(BN, SYM, D(99))
    stars.put(BN, SYM, D("99.5"))
    try:
        w = world(stars=stars)
        w.rig.fakes[BN].open(SYM, "0.5", "100", leverage=10, liq="90")
        gate = make_gate(tmp_path / "j")
        protect(gate.journal, GuardProtectSteps(w.shell))
        (post,) = w.exchange.algo_posts()
        item = w.rig.runtime.venues[BN]
        position = item.positions[SYM]
        stop = D(post["triggerPrice"])
        terms = item.protection_terms[SYM]
        assert position.side is Side.LONG
        assert position.qty == D("0.5")
        assert post["side"] == "SELL"
        assert post["workingType"] == "MARK_PRICE"
        assert post["closePosition"] == "true"
        assert position.mark is not None
        assert stop < position.mark
        assert stop % terms.tick == 0
        assert stop != D("99.5")
        # This fixture opens exactly one leg; use accounting directly to check its bound.
        risk = w_exact_legs(
            (
                Leg(
                    price=position.entry,
                    size=position.qty * terms.quantity_multiplier,
                    contract_size=None,
                ),
            ),
            stop=stop,
            f_v=w.rig.runtime.ceilings.f_v[BN],
            a=w.rig.runtime.ceilings.slippage_allowance,
        )
        records = [fields for kind, fields in w.events.rows if kind == "GUARD_TEMP_STOP_RISK"]
        assert records
        assert risk <= Fraction(str(records[-1]["known_budget_usd"]))
        assert records[-1]["within_known_budget"] == "UNKNOWN"
        assert "initial_r" not in records[-1]
        assert "initialR" not in records[-1]
        assert item.economic_pending
        assert item.economic_source_pending
        assert "GUARD_TEMP_STOP_W_UNKNOWN" in w.events.kinds()
        assert len(w.exchange.account.open_stops) == 1
        assert not [
            path
            for method, path, _ in w.exchange.seen
            if method == "POST" and path.endswith("/order")
        ]
    finally:
        stars.close()


def test_the_protect_phase_stops_when_a_position_cannot_be_covered(tmp_path: Path) -> None:
    stars = SqliteStars(tmp_path / "sbox.db")
    stars.declare(BN, SYM, D(99))
    try:
        w = world(stars=stars, refuse_all=-1001)
        w.rig.fakes[BN].open(SYM, "0.5", "100", leverage=10, liq="90")
        gate = make_gate(tmp_path / "j")
        with pytest.raises(ProtectError):
            protect(gate.journal, GuardProtectSteps(w.shell))
    finally:
        stars.close()


def test_listen_after_protect_stands_down_when_a_stop_already_covers(tmp_path: Path) -> None:
    stars = SqliteStars(tmp_path / "sbox.db")
    stars.declare(BN, SYM, D(99))
    try:
        w = world(stars=stars)
        account = w.rig.fakes[BN]
        account.open(SYM, "0.5", "100", leverage=10, liq="90")
        account.open_stops.append(
            {"clientAlgoId": own_id("stp", 5), "symbol": SYM, "side": "SELL",
             "orderType": "STOP_MARKET", "triggerPrice": "99", "workingType": "MARK_PRICE",
             "closePosition": True, "reduceOnly": True, "quantity": "0",
             "priceProtect": False, "positionSide": "BOTH", "algoId": 13,
             "algoStatus": "NEW", "actualOrderId": "", "timeInForce": "GTC"}
        )  # fmt: skip
        gate = make_gate(tmp_path / "j")
        protect(gate.journal, GuardProtectSteps(w.shell))
        assert w.exchange.seen == []
    finally:
        stars.close()


def test_effect_names_stay_the_wire_names() -> None:
    assert GateEffect.RISK_REDUCING.value == "RISK_REDUCING"
    assert gs.SYMBOL == SYM


# --- every venue's backstop forms build through the real allow-list (role client ids) ------------

FORMS_BY_VENUE = [
    (Venue.BINANCE, "BTCUSDT"),
    (Venue.BINANCE, "BTCUSD_PERP"),
    (Venue.BYBIT, "BTCUSDT"),
    (Venue.OKX, "BTC-USDT-SWAP"),
]


@pytest.mark.parametrize(("venue", "symbol"), FORMS_BY_VENUE)
def test_every_backstop_form_is_an_allow_listed_guard_row(venue: Venue, symbol: str) -> None:
    forms = [(Form.STOP_QUANTITY, Role.GPS), (Form.CLOSE_IOC, Role.GFL),
             (Form.CLOSE_MARKET, Role.GFL)]  # fmt: skip
    if venue is Venue.BINANCE:
        forms.append((Form.STOP_CLOSE_POSITION, Role.GPS))
    for form, role in forms:
        action = Action(
            backstop=Backstop.B1, trigger=Trigger.B1_A, role=role, venue=venue, symbol=symbol,
            closes=Side.LONG, form=form,
            qty=None if form is Form.STOP_CLOSE_POSITION else D(2),
            price=None if form is Form.CLOSE_MARKET else D(59000),
            attribution=Attribution.S1,
        )  # fmt: skip
        cid = mint_client_id(role.value.lower())
        segment, row, params = backstop_request(action, cid)
        canonical = venues.build(venue, segment, row, params, minter=venues.Minter.GUARD)
        assert canonical.row_id == row
        assert params.get("reduceOnly") == "true" or params.get("closePosition") == "true"
        with pytest.raises(venues.AllowlistRefusedError):  # core may never mint a guard role
            venues.build(venue, segment, row, params, minter=venues.Minter.CORE)


def test_kraken_backstop_forms_wait_for_kr15_like_every_kraken_write() -> None:
    action = Action(
        backstop=Backstop.B1, trigger=Trigger.B1_A, role=Role.GPS, venue=Venue.KRAKEN,
        symbol="PF_XBTUSD", closes=Side.LONG, form=Form.STOP_QUANTITY, qty=D(1),
        price=D(59000), attribution=Attribution.S1,
    )  # fmt: skip
    segment, row, params = backstop_request(action, "gpsL01" + "K" * 26)
    with pytest.raises(venues.AllowlistRefusedError):  # the shipped table keeps KR-W1 off
        venues.build(Venue.KRAKEN, segment, row, params, minter=venues.Minter.GUARD)
    built = enabled_kraken().build(segment, row, params, minter=venues.Minter.GUARD)
    assert built.row_id == row  # the form KR15 will switch on
