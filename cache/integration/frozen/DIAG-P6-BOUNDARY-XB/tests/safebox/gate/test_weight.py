"""G13 buckets and G18 lanes with their state (SI5 gate/weight.py; QR2-10, PC2-01)."""

import pytest

from trader_safebox.codes import GuardCode
from trader_safebox.gate.weight import (
    G13_BUCKETS,
    OKX_BUCKETS,
    OKX_DOC,
    Bucket,
    Drawer,
    RateBook,
    WeightBook,
    WeightEvent,
    cancel_terminal,
    g13_pool,
)
from trader_safebox.guard.rules import Lane
from trader_safebox.wire import Venue

T0 = 1_000_000


def admit(
    book: WeightBook, venue: Venue, lane: Lane, cost: int, now: int, *, open_entry: bool = False
) -> tuple[GuardCode | None, int | None]:
    code, retry = book.check(venue, lane, cost, now_ms=now, open_entry_cancel=open_entry)
    if code is None:
        book.charge(venue, lane, cost, now_ms=now)
    return code, retry


def test_core_lane_stops_at_half_the_binance_pool() -> None:
    book = WeightBook()
    for _ in range(30):
        assert admit(book, Venue.BINANCE, Lane.CORE, 40, T0) == (None, None)
    assert admit(book, Venue.BINANCE, Lane.CORE, 40, T0) == (GuardCode.WEIGHT, 60_000)
    assert admit(book, Venue.BINANCE, Lane.CORE, 40, T0 + 60_000) == (None, None)


def test_the_used_weight_header_counts_when_it_is_higher() -> None:
    book = WeightBook()
    events = book.note_response(
        Venue.BINANCE, status=200, headers={"X-MBX-USED-WEIGHT-1M": "1199"}, now_ms=T0
    )
    assert events == ()
    assert admit(book, Venue.BINANCE, Lane.CORE, 2, T0)[0] is GuardCode.WEIGHT
    assert admit(book, Venue.BINANCE, Lane.CORE, 1, T0) == (None, None)


def test_core_reduce_has_its_own_300_and_open_entry_cancels_pass() -> None:
    book = WeightBook()
    for _ in range(300):
        assert admit(book, Venue.BINANCE, Lane.CORE_REDUCE, 1, T0) == (None, None)
    assert admit(book, Venue.BINANCE, Lane.CORE_REDUCE, 1, T0)[0] is GuardCode.WEIGHT
    assert admit(book, Venue.BINANCE, Lane.CORE_REDUCE, 1, T0, open_entry=True) == (None, None)
    # The CORE lane is not CORE_REDUCE's: it still has room.
    assert admit(book, Venue.BINANCE, Lane.CORE, 1, T0) == (None, None)


@pytest.mark.parametrize(
    ("headers", "hold_ms"),
    [({"Retry-After": "5"}, 15_000), ({}, 60_000), ({"Retry-After": "x"}, 60_000)],
)
def test_after_a_429_core_lanes_pause_and_backstops_continue(
    headers: dict[str, str], hold_ms: int
) -> None:
    book = WeightBook()
    events = book.note_response(Venue.BINANCE, status=429, headers=headers, now_ms=T0)
    assert events == (WeightEvent.HOLD_429,)
    assert admit(book, Venue.BINANCE, Lane.CORE, 1, T0 + 1) == (GuardCode.WEIGHT, hold_ms - 1)
    assert admit(book, Venue.BINANCE, Lane.CORE_REDUCE, 1, T0 + 1)[0] is GuardCode.WEIGHT
    assert admit(book, Venue.BINANCE, Lane.CORE_REDUCE, 1, T0 + 1, open_entry=True) == (None, None)
    assert admit(book, Venue.BINANCE, Lane.BACKSTOP, 5, T0 + 1) == (None, None)
    assert admit(book, Venue.BINANCE, Lane.GUARD, 5, T0 + 1) == (None, None)
    assert admit(book, Venue.BINANCE, Lane.CORE_REDUCE, 0, T0 + 1) == (None, None)  # weight 0
    assert admit(book, Venue.BINANCE, Lane.CORE, 1, T0 + hold_ms) == (None, None)


def test_418_and_bybit_403_alarm_and_kraken_blocks_hold_600_s() -> None:
    book = WeightBook()
    assert book.note_response(Venue.BINANCE, status=418, headers={}, now_ms=T0) == (
        WeightEvent.HOLD_429,
        WeightEvent.BANNED_418,
    )
    assert book.note_response(Venue.BINANCE, status=403, headers={}, now_ms=T0) == ()
    assert book.note_response(Venue.BYBIT, status=403, headers={}, now_ms=T0) == (
        WeightEvent.HOLD_429,
        WeightEvent.FORBIDDEN_403,
    )
    book.note_response(Venue.KRAKEN, status=429, headers={"Retry-After": "1"}, now_ms=T0)
    assert admit(book, Venue.KRAKEN, Lane.CORE, 10, T0 + 599_999)[0] is GuardCode.WEIGHT
    assert admit(book, Venue.KRAKEN, Lane.CORE, 10, T0 + 600_000) == (None, None)
    assert admit(book, Venue.KRAKEN, Lane.BACKSTOP, 10, T0 + 1) == (None, None)


@pytest.mark.parametrize("venue", [Venue.BINANCE, Venue.BYBIT])
def test_core_reduce_counts_a_whole_minute_on_every_pool(venue: Venue) -> None:
    """Bybit's pool sums 5 s; CORE_REDUCE's own frozen 300 still sums 60 s (G18)."""
    book = WeightBook()
    for _ in range(300):
        assert admit(book, venue, Lane.CORE_REDUCE, 1, T0) == (None, None)
    assert admit(book, venue, Lane.CORE_REDUCE, 1, T0 + 6_000) == (GuardCode.WEIGHT, 60_000)
    assert admit(book, venue, Lane.CORE_REDUCE, 1, T0 + 60_000) == (None, None)
    assert book.guard_room(venue, now_ms=T0 + 6_000) == 240


def test_bybit_core_lane_sums_its_five_second_pool() -> None:
    book = WeightBook()
    for _ in range(300):
        assert admit(book, Venue.BYBIT, Lane.CORE, 1, T0) == (None, None)
    assert admit(book, Venue.BYBIT, Lane.CORE, 1, T0 + 4_999)[0] is GuardCode.WEIGHT
    assert admit(book, Venue.BYBIT, Lane.CORE, 1, T0 + 5_000) == (None, None)


@pytest.mark.parametrize("venue", [Venue.KRAKEN, Venue.OKX])
def test_after_a_block_kraken_and_okx_hold_only_the_core_lane(venue: Venue) -> None:
    book = WeightBook()
    book.note_response(venue, status=429, headers={}, now_ms=T0)
    assert admit(book, venue, Lane.CORE, 10, T0 + 1)[0] is GuardCode.WEIGHT
    assert admit(book, venue, Lane.CORE_REDUCE, 10, T0 + 1) == (None, None)
    assert admit(book, venue, Lane.BACKSTOP, 10, T0 + 1) == (None, None)


def test_backstop_is_never_refused_but_its_cap_is_sbox_unstable() -> None:
    book = WeightBook()
    for _ in range(120):
        assert book.check(Venue.BINANCE, Lane.BACKSTOP, 1, now_ms=T0, open_entry_cancel=False) == (
            None,
            None,
        )
        assert book.charge(Venue.BINANCE, Lane.BACKSTOP, 1, now_ms=T0) == ()
    assert book.charge(Venue.BINANCE, Lane.BACKSTOP, 1, now_ms=T0) == (WeightEvent.BACKSTOP_OVER,)
    assert book.guard_room(Venue.BINANCE, now_ms=T0) == 240
    book.charge(Venue.BINANCE, Lane.GUARD, 200, now_ms=T0)
    assert book.guard_room(Venue.BINANCE, now_ms=T0) == 40


def rate(
    book: RateBook, row: str, *, drawer: Drawer, increasing: bool, now: int = T0, cost: int = 1
) -> GuardCode | None:
    code, _ = book.check(row, cost, drawer=drawer, risk_increasing=increasing, now_ms=now)
    if code is None:
        book.charge(row, cost, drawer=drawer, now_ms=now)
    return code


def test_binance_orders_tiers_core_35_50_and_the_sbox_tier() -> None:
    book = RateBook()
    admitted = sum(
        rate(book, "BN-UM-ORDER-NEW", drawer=Drawer.CORE, increasing=True) is None
        for _ in range(200)
    )
    assert admitted == 105  # 35% of 300 per 10 s
    reducing = sum(
        rate(book, "BN-CM-ORDER-NEW", drawer=Drawer.CORE, increasing=False) is None
        for _ in range(200)
    )
    assert reducing == 45  # the last 15% (fapi and dapi placements share ORDERS)
    guard = sum(
        rate(book, "BN-UM-ALGO-NEW", drawer=Drawer.GUARD, increasing=False) is None
        for _ in range(200)
    )
    assert guard == 60  # the SBOX tier, 20%
    assert all(
        rate(book, "BN-UM-ALGO-NEW", drawer=Drawer.BACKSTOP, increasing=False) is None
        for _ in range(50)
    )  # B1-B4 never refused by G13
    assert (
        rate(book, "BN-UM-ORDER-NEW", drawer=Drawer.CORE, increasing=False, now=T0 + 10_000) is None
    )


def test_backstops_draw_the_sbox_tier_never_cores() -> None:
    book = RateBook()
    for _ in range(100):
        assert rate(book, "BN-UM-ALGO-NEW", drawer=Drawer.BACKSTOP, increasing=False) is None
    assert rate(book, "BN-UM-ORDER-NEW", drawer=Drawer.CORE, increasing=True) is None


def test_kraken_derivatives_pool_and_unpinned_rows() -> None:
    book = RateBook()
    increasing = sum(
        rate(book, "KR-W1", drawer=Drawer.CORE, increasing=True, cost=10) is None for _ in range(40)
    )
    assert increasing == 17  # 175 of 500 per 10 s at cost 10
    assert rate(book, "KR-W3", drawer=Drawer.CORE, increasing=False, cost=10) is None
    assert rate(book, "OK-ORDER", drawer=Drawer.CORE, increasing=False) is GuardCode.RATE
    assert rate(book, "BY-SET-LEVERAGE", drawer=Drawer.CORE, increasing=False) is GuardCode.RATE
    assert rate(book, "BN-UM-ORDER-CANCEL", drawer=Drawer.CORE, increasing=False) is None


def test_okx_buckets_are_the_doc_values_per_instrument() -> None:
    assert dict(OKX_BUCKETS) == {
        "OK-ORDER": (Bucket(60, 2_000),),
        "OK-AMEND": (Bucket(60, 2_000),),
        "OK-CANCEL": (Bucket(60, 2_000),),
        "OK-ALGO": (Bucket(20, 2_000),),
        "OK-CANCEL-ALGOS": (Bucket(20, 2_000),),
    }
    assert OKX_DOC.endswith("bb863fc767303c52d6029a004b8b6ed9cbb8c82f3f1598d86e466f2456aaffbe")
    book = RateBook()
    btc = g13_pool("OK-ORDER", {"instId": "BTC-USDT-SWAP"})
    eth = g13_pool("OK-ORDER", {"instId": "ETH-USDT-SWAP"})
    assert btc is not None
    assert eth is not None

    def okx(pool: tuple[str, tuple[Bucket, ...]], *, increasing: bool, now: int = T0) -> bool:
        code, _ = book.check(
            "OK-ORDER", 1, drawer=Drawer.CORE, risk_increasing=increasing, now_ms=now, pool=pool
        )
        if code is None:
            book.charge("OK-ORDER", 1, drawer=Drawer.CORE, now_ms=now, pool=pool)
        return code is None

    assert sum(okx(btc, increasing=True) for _ in range(40)) == 21  # 35% of 60 per 2 s
    assert sum(okx(btc, increasing=False) for _ in range(40)) == 9  # risk-reducing up to 50%
    assert okx(eth, increasing=True)  # another instrument: its own counter
    assert okx(btc, increasing=False, now=T0 + 2_000)
    algo = g13_pool("OK-ALGO", {"instId": "BTC-USDT-SWAP"})
    assert algo is not None
    assert algo[1] == (Bucket(20, 2_000),)
    assert g13_pool("OK-ORDER", {}) is None  # no instrument, no bucket: GUARD.RATE
    assert g13_pool("BN-UM-ORDER-NEW", {"instId": "x"}) == G13_BUCKETS["BN-UM-ORDER-NEW"]


def test_three_cancels_per_client_id_a_minute_and_the_rate_storm() -> None:
    book = RateBook()
    for _ in range(3):
        assert book.check_cancel_rate(Venue.BINANCE, "cid", now_ms=T0) == (None, None)
        book.charge(
            "BN-UM-ORDER-CANCEL", 1, drawer=Drawer.CORE, now_ms=T0, cancel_of=(Venue.BINANCE, "cid")
        )
    assert book.check_cancel_rate(Venue.BINANCE, "cid", now_ms=T0) == (GuardCode.RATE, 60_000)
    assert book.check_cancel_rate(Venue.BINANCE, "other", now_ms=T0) == (None, None)
    assert book.check_cancel_rate(Venue.BINANCE, "cid", now_ms=T0 + 60_000) == (None, None)
    storms = [book.note_core_refusal(Venue.BINANCE, now_ms=T0) for _ in range(25)]
    assert storms[19] == ()
    assert storms[20] == (WeightEvent.RATE_STORM,)
    assert all(each == () for each in storms[21:])


@pytest.mark.parametrize(
    ("state", "algo", "terminal"),
    [
        ("FILLED", False, True),
        ("EXPIRED_IN_MATCH", False, True),
        ("NEW", False, False),
        ("FINISHED", True, True),
        ("FINISHED", False, False),
        ("TRIGGERING", True, False),
        ("TRIGGERED", True, False),
        (None, False, False),
    ],
)
def test_cancel_terminal_states(state: str | None, algo: bool, terminal: bool) -> None:
    assert cancel_terminal(state, algo=algo) is terminal
