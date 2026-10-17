path = "C:/Users/NSDAA/CRYPTO/tests/unit/domain/test_order_book.py"
text = open(path, encoding="utf-8").read()


def sub(old, new, count=1):
    global text
    assert text.count(old) == count, (text.count(old), old[:80])
    text = text.replace(old, new)


# (a) join tables as plain data
sub(
    '''# Snapshot id L = 100. The buffered event (U, u, pu) either joins the snapshot or it does not.
JOINING_EVENTS = [
    pytest.param((98, 105, 90), id="U<L<u straddle"),
    pytest.param((100, 105, 90), id="U==L"),
    pytest.param((95, 100, 90), id="u==L"),
    pytest.param((100, 100, 90), id="U==u==L single id"),
    pytest.param((101, 110, 100), id="pu==L direct successor, no covering range"),
]
NON_JOINING_EVENTS = [
    pytest.param((101, 110, 99), id="pu<L<U: the snapshot is between two events"),
    pytest.param((105, 110, 102), id="U>L and pu>L: events were missed"),
    pytest.param((150, 160, 140), id="far newer than the snapshot"),
]
''',
    '''# Snapshot id L = 100. The buffered event (U, u, pu) either joins the snapshot or it does not.
JOINING: list[tuple[tuple[int, int, int], str]] = [
    ((98, 105, 90), "U<L<u straddle"),
    ((100, 105, 90), "U==L"),
    ((95, 100, 90), "u==L"),
    ((100, 100, 90), "U==u==L single id"),
    ((101, 110, 100), "pu==L, U==L+1"),
    ((105, 110, 100), "pu==L and the ids jump (U>L+1): no covering range"),
]
NON_JOINING: list[tuple[tuple[int, int, int], str]] = [
    ((101, 110, 99), "pu<L<U: the snapshot lies between two events"),
    ((105, 110, 102), "U>L and pu>L: events were missed"),
    ((150, 160, 140), "far newer than the snapshot"),
]
JOINING_EVENTS = [pytest.param(event, id=name) for event, name in JOINING]
NON_JOINING_EVENTS = [pytest.param(event, id=name) for event, name in NON_JOINING]
# What the Spot rule (first event with U <= L + 1 <= u) would not find: u == L and a pu jump.
SPOT_BLIND = {(95, 100, 90), (100, 100, 90), (105, 110, 100)}
''',
)

# (b) the Spot test
sub(
    '''def test_the_spot_form_of_the_first_event_rule_is_not_the_futures_rule() -> None:
    """``U <= L + 1 <= u`` accepts none of the equal-end, single-id and pu cases; ours accepts all."""
    for first, last, prev in (event.values[0] for event in JOINING_EVENTS):
        spot = first <= 100 + 1 <= last
        book = new_book()
        book.buffer(make_delta(first, last, prev))
        assert book.load_snapshot(base_snapshot(100)) is SyncOutcome.SYNCED
        if (first, last, prev) in {(95, 100, 90), (100, 100, 90)}:
            assert not spot  # the cases where the Spot rule would never find a starting event
''',
    '''def test_the_spot_form_of_the_first_event_rule_is_not_the_futures_rule() -> None:
    """``U <= L + 1 <= u`` finds no starting event in three of the six joining forms; ours joins."""
    blind = set()
    for (first, last, prev), _ in JOINING:
        book = new_book()
        book.buffer(make_delta(first, last, prev))
        assert book.load_snapshot(base_snapshot(100)) is SyncOutcome.SYNCED
        if not first <= 100 + 1 <= last:
            blind.add((first, last, prev))
    assert blind == SPOT_BLIND
''',
)

# (c) stale test comments
sub(
    '''    newer = base_snapshot(104)  # joins: pu 102 < 104 but ... the first event (105, 110, 102)?
    assert book.load_snapshot(newer) is SyncOutcome.NEEDS_NEW_SNAPSHOT  # pu 102 != 104, U > 104
    newest = base_snapshot(108)  # U 105 <= 108 <= u 110
    assert book.load_snapshot(newest) is SyncOutcome.SYNCED''',
    '''    # Snapshot 104 is still older than the first buffered event (105, 110, 102): U > 104, pu != 104.
    assert book.load_snapshot(base_snapshot(104)) is SyncOutcome.NEEDS_NEW_SNAPSHOT
    # Snapshot 108 lies inside that event (105 <= 108 <= 110), and the second event chains on it.
    assert book.load_snapshot(base_snapshot(108)) is SyncOutcome.SYNCED''',
)

# (d) quantities absolute test
sub(
    '''    view = book.view()
    assert view is not None
    assert view.bids[:3] == ((number("100"), number("9")), (number("99.5"), number("1")), view.bids[2])
    assert [price for price, _ in view.bids] == [number(p) for p in ("100", "99.5", "99", "98", "97")]
    assert [price for price, _ in view.asks] == [number(p) for p in ("100.5", "101", "102", "103", "104")]
''',
    '''    view = book.view()
    assert view is not None
    assert view.bids == tuple(
        (number(price), number(quantity))
        for price, quantity in (("100", "9"), ("99.5", "1"), ("99", "4"), ("98", "3"), ("97", "2"))
    )
    assert view.asks == tuple(
        (number(price), number(quantity))
        for price, quantity in (("100.5", "6"), ("101", "5"), ("102", "4"), ("103", "3"), ("104", "2"))
    )
''',
)

# (e) empty side / boundary tests
sub(
    '''def test_one_level_fewer_than_the_limit_is_complete_and_one_more_is_not() -> None:
    assert seeded_book(100, requested_limit=5).view() is not None
    complete = seeded_book(100, requested_limit=5).view()
    assert complete is not None and complete.complete_bid
    cut = seeded_book(100, requested_limit=4).view()
    assert cut is not None and not cut.complete_bid


def test_an_empty_side_is_complete() -> None:
    thin_ok = LocalOrderBook(TEST_SYMBOL, 10, 1)
    assert thin_ok.load_snapshot(make_snapshot(100, (("100", "1"),), (("101", "1"),), 10)) is (
        SyncOutcome.SEEDED
    )
''',
    '''def test_the_frontier_of_a_snapshot_side_depends_on_the_limit_and_the_count() -> None:
    levels = tuple((number(price), number(1)) for price in ("100", "99", "98"))
    assert order_book._snapshot_frontier(levels, 4) is None  # fewer than the limit: known entirely
    assert order_book._snapshot_frontier(levels, 3) == number("98")  # as many as the limit: cut off
    assert order_book._snapshot_frontier(levels, 2) == number("98")  # (a larger side than the limit)
    assert order_book._snapshot_frontier(levels, None) == number("98")  # unknown limit: cut off
    assert order_book._snapshot_frontier((), 5) is None  # an empty side is known to be empty
    assert order_book._snapshot_frontier((), None) is None
''',
)

# (f) bps expectations
sub(
    '''    assert view.known_depth_bps_ask == pytest.approx(300_000 / 101)  # (104 - 101) / 101''',
    '''    assert view.known_depth_bps_ask == pytest.approx(30_000 / 101)  # (104 - 101) / 101''',
)

sub(
    '''@pytest.mark.parametrize(
    ("bps", "quantity", "notional"),
    [
        (0, "5", "505"),
        (99, "5", "505"),  # edge 102.0099 < ... includes 101 and 102? 101 * 1.0099 = 102.0, see below
        (100, "9", "913"),
        (300, "14", "1430"),
    ],
)
def test_depth_within_on_the_ask_side(bps: int, quantity: str, notional: str) -> None:
    band = depth_within(_view(10), BookSide.ASK, bps)
    if bps == 99:  # 101 * (1 + 0.0099) = 102.0 - 0.0001: the 102 level is just out
        assert (band.quantity, band.notional) == (number("5"), number("505"))
    else:
        assert (band.quantity, band.notional) == (number(quantity), number(notional))
''',
    '''@pytest.mark.parametrize(
    ("bps", "quantity", "notional"),
    [
        (0, "5", "505"),
        (99, "5", "505"),  # edge 101 * 1.0099 = 101.9999: the 102 level is just out
        (100, "9", "913"),  # edge 102.01: 505 + 408
        (300, "14", "1430"),  # edge 104.03: everything
    ],
)
def test_depth_within_on_the_ask_side(bps: int, quantity: str, notional: str) -> None:
    band = depth_within(_view(10), BookSide.ASK, bps)
    assert (band.quantity, band.notional) == (number(quantity), number(notional))
''',
)
sub(
    '''        (99, "5", "500"),  # 99.01 is above 99.00 ... the edge is 99.01: only the touch''',
    '''        (99, "5", "500"),  # the edge is 99.01: only the touch''',
)

# (g) Counting decimal typing
for dunder in ("lt", "le", "gt", "ge"):
    sub(
        f"    def __{dunder}__(self, other: object) -> bool:",
        f"    def __{dunder}__(self, other: Any) -> bool:",
    )

# (h) last test
sub(
    '''    other = second.top()
    assert other is not None and other.bid_quantity == number("5")
    assert Path(SOURCE).exists()
''',
    '''    other = second.top()
    assert other is not None and other.bid_quantity == number("5")
''',
)
sub("from pathlib import Path\n", "")
open(path, "w", encoding="utf-8", newline="\n").write(text)
print("patched")
