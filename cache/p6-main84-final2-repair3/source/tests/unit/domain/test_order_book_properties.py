"""Property tests of the local order book against a model exchange (task T4; first of three files).

A model exchange evolves a book with random updates under ONE global, non-contiguous id counter
(ids belong to every symbol, so a symbol sees gaps between its own ids). Updates are batched into
depth events the way the 100 ms stream batches them: an event carries the final quantity of each
price its updates touched, ``U`` and ``u`` are the first and last update id of the batch and ``pu``
is the previous event's ``u``. A REST snapshot is the model state after ANY update, so its id may be
a batch's last id, an id inside a batch, or the id the next batch's ``pu`` names. The random
delivery is: the stream is attached late, some events arrive before the snapshot response, the rest
after. The oracle below states, from the rules alone, which outcome each step must have and what the
book must hold afterwards; the invariants (bids strictly descending, asks strictly ascending, all
quantities positive, best bid below best ask) are checked on every usable view.
"""

import random
from dataclasses import dataclass
from decimal import Decimal
from typing import Final

from hypothesis import event as label
from hypothesis import given
from hypothesis import strategies as st

from tests.unit.domain.order_book_support import (
    TEST_SYMBOL,
    known_levels,
    state_of,
)
from trader_domain.order_book import (
    ApplyOutcome,
    BookState,
    DepthDelta,
    DepthSnapshot,
    Level,
    LocalOrderBook,
    SyncOutcome,
)

BID_LOW: Final = 900
BID_HIGH: Final = 999
ASK_LOW: Final = 1001
ASK_HIGH: Final = 1100
MODEL_FLOOR: Final = 4
"""The model never removes a level from a side that holds this many or fewer (no empty book)."""

DEFAULT_SNAPSHOT_LIMIT: Final = 1_000
BUFFER_LIMIT: Final = 1_000
SEED_LIMIT: Final = 2**32 - 1
HALF: Final = 0.5
REMOVE_SHARE: Final = 0.3
EXISTING_PRICE_SHARE: Final = 0.6
NEAR_TOUCH_SHARE: Final = 0.4

type ModelState = tuple[dict[Decimal, Decimal], dict[Decimal, Decimal]]
type Frontiers = tuple[Decimal | None, Decimal | None]
type Sides = tuple[list[Level], list[Level]]


@dataclass(frozen=True)
class World:
    """A model exchange's history: states after every update and the events that batch them."""

    base_id: int
    initial: ModelState
    update_ids: tuple[int, ...]
    states: tuple[ModelState, ...]
    events: tuple[DepthDelta, ...]
    event_last_update: tuple[int, ...]
    """Index of the last update of each event."""

    def state_after_event(self, index: int) -> ModelState:
        return self.states[self.event_last_update[index]]

    def event_of_update(self, update_index: int) -> int:
        """The index of the event that holds update ``update_index`` (-1 for the initial state)."""
        if update_index < 0:
            return -1
        return next(i for i, last in enumerate(self.event_last_update) if last >= update_index)


def build_world(seed: int, update_count: int, max_group: int) -> World:
    rng = random.Random(seed)  # noqa: S311 - a model exchange, not a secret
    bids = {
        Decimal(price): Decimal(rng.randint(1, 50))
        for price in rng.sample(range(BID_LOW, BID_HIGH + 1), rng.randint(8, 40))
    }
    asks = {
        Decimal(price): Decimal(rng.randint(1, 50))
        for price in rng.sample(range(ASK_LOW, ASK_HIGH + 1), rng.randint(8, 40))
    }
    initial: ModelState = (dict(bids), dict(asks))
    counter = base_id = rng.randint(10**6, 10**9)
    update_ids: list[int] = []
    states: list[ModelState] = []
    touched: list[tuple[bool, Decimal]] = []
    for _ in range(update_count):
        counter += rng.randint(1, 30)  # ids of other symbols fall in between
        is_bid = rng.random() < HALF
        side = bids if is_bid else asks
        low, high = (BID_LOW, BID_HIGH) if is_bid else (ASK_LOW, ASK_HIGH)
        if side and rng.random() < NEAR_TOUCH_SHARE:
            price = rng.choice(
                sorted(side, reverse=is_bid)[:3]
            )  # activity concentrates at the touch
        elif side and rng.random() < EXISTING_PRICE_SHARE:
            price = rng.choice(sorted(side))
        else:
            price = Decimal(rng.randint(low, high))
        remove = rng.random() < REMOVE_SHARE
        if remove and (price not in side or len(side) > MODEL_FLOOR):
            side.pop(price, None)  # removing a level that is not there is normal
        else:
            side[price] = Decimal(rng.randint(1, 50))
        update_ids.append(counter)
        states.append((dict(bids), dict(asks)))
        touched.append((is_bid, price))

    events: list[DepthDelta] = []
    last_updates: list[int] = []
    previous_last = base_id
    index = 0
    while index < update_count:
        end = min(update_count - 1, index + rng.randint(0, max_group - 1))
        final_bids, final_asks = states[end]
        group = touched[index : end + 1]
        bid_prices = list(dict.fromkeys(price for is_bid, price in group if is_bid))
        ask_prices = list(dict.fromkeys(price for is_bid, price in group if not is_bid))
        rng.shuffle(bid_prices)
        rng.shuffle(ask_prices)
        events.append(
            DepthDelta(
                symbol=TEST_SYMBOL,
                first_id=update_ids[index],
                last_id=update_ids[end],
                prev_id=previous_last,
                event_ms=1,
                tx_ms=1,
                bids=tuple((price, final_bids.get(price, Decimal(0))) for price in bid_prices),
                asks=tuple((price, final_asks.get(price, Decimal(0))) for price in ask_prices),
            )
        )
        last_updates.append(end)
        previous_last = update_ids[end]
        index = end + 1
    return World(
        base_id, initial, tuple(update_ids), tuple(states), tuple(events), tuple(last_updates)
    )


def snapshot_of(world: World, update_index: int, limit: int | None) -> DepthSnapshot:
    """The REST depth answer after update ``update_index`` (-1: before any), cut to ``limit``."""
    bids, asks = world.initial if update_index < 0 else world.states[update_index]
    snapshot_id = world.base_id if update_index < 0 else world.update_ids[update_index]
    bid_levels = tuple(sorted(bids.items(), reverse=True))
    ask_levels = tuple(sorted(asks.items()))
    if limit is not None:
        bid_levels, ask_levels = bid_levels[:limit], ask_levels[:limit]
    return DepthSnapshot(
        snapshot_id,
        1,
        1,
        bid_levels,
        ask_levels,
        DEFAULT_SNAPSHOT_LIMIT if limit is None else limit,
    )


def frontiers_of(snapshot: DepthSnapshot) -> Frontiers:
    """The farthest known price per side: a side with as many levels as the limit is cut off."""
    limit = snapshot.requested_limit or DEFAULT_SNAPSHOT_LIMIT
    bid = snapshot.bids[-1][0] if len(snapshot.bids) >= limit else None
    ask = snapshot.asks[-1][0] if len(snapshot.asks) >= limit else None
    return bid, ask


def restricted(state: ModelState, frontiers: Frontiers) -> Sides:
    """The model state seen through a snapshot's range, best first."""
    bid_frontier, ask_frontier = frontiers
    bids = sorted(
        ((p, q) for p, q in state[0].items() if bid_frontier is None or p >= bid_frontier),
        reverse=True,
    )
    asks = sorted((p, q) for p, q in state[1].items() if ask_frontier is None or p <= ask_frontier)
    return bids, asks


def covers(delta: DepthDelta, snapshot_id: int) -> bool:
    return delta.first_id <= snapshot_id <= delta.last_id or delta.prev_id == snapshot_id


def view_sides(book: LocalOrderBook) -> Sides:
    """Every level of a usable book, best first, after checking the invariants of a view."""
    view = book.view(None)
    assert view is not None
    bid_prices = [price for price, _ in view.bids]
    ask_prices = [price for price, _ in view.asks]
    assert bid_prices == sorted(set(bid_prices), reverse=True)
    assert ask_prices == sorted(set(ask_prices))
    assert all(quantity > 0 for _, quantity in view.bids + view.asks)
    assert bid_prices[0] < ask_prices[0]
    top = book.top()
    assert top is not None
    assert (top.bid, top.ask) == (bid_prices[0], ask_prices[0])
    return list(view.bids), list(view.asks)


# --- the oracle: what each step must do ---------------------------------------------------------


@dataclass
class Expected:
    load: SyncOutcome
    state_after_load: BookState
    applies: list[ApplyOutcome]
    state: BookState
    last_applied: int | None
    """Index of the last event that changed the book (None: the book is still the snapshot)."""
    remaining: int = 0
    """Events that stay buffered after a stale snapshot."""


def expected_trace(
    world: World, start: int, position: int, snapshot: DepthSnapshot, min_levels: int
) -> Expected:
    """Predict the outcomes of: buffer ``events[start:position]``, load, apply the rest."""
    events = world.events
    snapshot_id = snapshot.last_update_id
    frontiers = frontiers_of(snapshot)

    def thin(index: int) -> bool:
        bids, asks = restricted(world.state_after_event(index), frontiers)
        return len(bids) < min_levels or len(asks) < min_levels

    remaining = [k for k in range(start, position) if events[k].last_id >= snapshot_id]
    if remaining and not covers(events[remaining[0]], snapshot_id):
        return Expected(
            SyncOutcome.NEEDS_NEW_SNAPSHOT,
            BookState.STALE_SNAPSHOT,
            [],
            BookState.STALE_SNAPSHOT,
            None,
            len(remaining),
        )
    load = SyncOutcome.SYNCED if remaining else SyncOutcome.SEEDED
    state = BookState.SYNCED if remaining else BookState.SEEDED
    last_applied: int | None = None
    for index in remaining:
        if thin(index):
            load, state = SyncOutcome.INVALID, BookState.DESYNC
            break
        last_applied = index
    state_after_load = state
    applies: list[ApplyOutcome] = []
    for index in range(position, len(events)):
        event = events[index]
        if state is BookState.DESYNC:
            applies.append(ApplyOutcome.NOT_SYNCED)
        elif state is BookState.SEEDED and event.last_id < snapshot_id:
            applies.append(ApplyOutcome.IGNORED_OLD)
        elif state is BookState.SEEDED and not covers(event, snapshot_id):
            applies.append(ApplyOutcome.GAP)
            state = BookState.DESYNC
        elif thin(index):
            applies.append(ApplyOutcome.THIN)
            state = BookState.DESYNC
        else:
            applies.append(ApplyOutcome.APPLIED)
            state = BookState.SYNCED
            last_applied = index
    return Expected(load, state_after_load, applies, state, last_applied)


# --- strategies -------------------------------------------------------------------------------

seeds = st.integers(min_value=0, max_value=SEED_LIMIT)
update_counts = st.integers(min_value=4, max_value=60)
group_sizes = st.integers(min_value=1, max_value=4)
raw_choice = st.integers(min_value=0, max_value=10**6)
offsets = st.integers(min_value=-4, max_value=3)
limits = st.sampled_from([None, None, 3, 4, 6, 10, 25])
min_levels_choices = st.sampled_from([1, 2, 3])


@dataclass(frozen=True)
class Delivery:
    """One random delivery: which events are seen, when the snapshot response arrives."""

    world: World
    update_index: int
    """The snapshot is the model state after this update (-1: before any)."""
    start: int
    """The stream is attached before event ``start``: earlier events are never seen."""
    position: int
    """Events ``start .. position - 1`` arrive before the snapshot response, the rest after."""
    limit: int | None
    min_levels: int


@st.composite
def deliveries(draw: st.DrawFn) -> Delivery:
    update_count = draw(update_counts)
    world = build_world(draw(seeds), update_count, draw(group_sizes))
    event_count = len(world.events)
    update_index = draw(raw_choice) % (update_count + 1) - 1
    start = min(max(world.event_of_update(update_index) + draw(offsets), 0), event_count)
    arrival = draw(st.sampled_from(["none", "few", "few", "any"]))
    if arrival == "none":
        position = start
    elif arrival == "few":
        position = min(event_count, start + draw(st.integers(min_value=1, max_value=3)))
    else:
        position = start + draw(raw_choice) % (event_count - start + 1)
    return Delivery(world, update_index, start, position, draw(limits), draw(min_levels_choices))


@given(delivery=deliveries())
def test_any_snapshot_moment_and_any_prefix_gives_the_model_book_or_a_loud_refusal(
    delivery: Delivery,
) -> None:
    world, start, position = delivery.world, delivery.start, delivery.position
    event_count = len(world.events)
    min_levels = delivery.min_levels
    snapshot = snapshot_of(world, delivery.update_index, delivery.limit)
    frontiers = frontiers_of(snapshot)
    expected = expected_trace(world, start, position, snapshot, min_levels)
    label(f"load {expected.load.value}")
    label(f"final {expected.state.value}")
    label(f"thin: {ApplyOutcome.THIN in expected.applies or expected.load is SyncOutcome.INVALID}")
    label(f"buffered before the snapshot: {'some' if position > start else 'none'}")

    book = LocalOrderBook(TEST_SYMBOL, BUFFER_LIMIT, min_levels)
    for event in world.events[start:position]:
        assert book.buffer(event) is BookState.BUFFERING
    assert book.load_snapshot(snapshot) is expected.load
    assert state_of(book) is expected.state_after_load
    assert book.buffered_events == expected.remaining

    if expected.state is BookState.STALE_SNAPSHOT:
        # The snapshot is older than the buffer: events keep arriving into the buffer.
        for event in world.events[position:]:
            assert book.buffer(event) is BookState.STALE_SNAPSHOT
        assert book.buffered_events == expected.remaining + event_count - position
        assert book.top() is None
        assert book.view(None) is None
        return

    outcomes: list[ApplyOutcome] = []
    for index in range(position, event_count):
        outcome = book.apply(world.events[index])
        outcomes.append(outcome)
        if outcome is ApplyOutcome.APPLIED:
            assert view_sides(book) == restricted(world.state_after_event(index), frontiers)
    assert outcomes == expected.applies
    assert state_of(book) is expected.state

    if expected.state in {BookState.SYNCED, BookState.SEEDED}:
        if expected.last_applied is None:
            assert book.last_update_id == snapshot.last_update_id
            assert view_sides(book) == (list(snapshot.bids), list(snapshot.asks))
        else:
            last = world.events[expected.last_applied]
            assert book.last_update_id == last.last_id
            expected_sides = restricted(world.state_after_event(expected.last_applied), frontiers)
            assert view_sides(book) == expected_sides
    else:
        assert book.view(None) is None
        assert book.top() is None
    counters = book.counters
    assert counters.crossed == 0
    assert counters.invalid_events == 0


@given(
    seed=seeds,
    update_count=st.integers(min_value=6, max_value=40),
    max_group=group_sizes,
    kind=st.sampled_from(["drop", "reorder", "duplicate", "replay"]),
    where=raw_choice,
    earlier=raw_choice,
)
def test_one_lost_repeated_or_swapped_event_is_always_reported(
    seed: int, update_count: int, max_group: int, kind: str, where: int, earlier: int
) -> None:
    """After a clean join, a hole or a swap is a GAP; a repeat or an old replay changes nothing."""
    label(f"fault {kind}")
    world = build_world(seed, update_count, max_group)
    events = world.events
    assert len(events) >= 2
    book = LocalOrderBook(TEST_SYMBOL, BUFFER_LIMIT, 3)
    assert book.load_snapshot(snapshot_of(world, -1, None)) is SyncOutcome.SEEDED
    fault_at = where % (len(events) - 1)  # 0 .. n-2: there is always an event after it
    for index in range(fault_at):
        assert book.apply(events[index]) is ApplyOutcome.APPLIED
    levels, last_id, version = known_levels(book), book.last_update_id, book.version

    if kind in {"drop", "reorder"}:
        # "drop": event fault_at is lost. "reorder": it arrives after its successor.
        assert book.apply(events[fault_at + 1]) is ApplyOutcome.GAP
        assert state_of(book) is BookState.DESYNC
        assert (known_levels(book), book.last_update_id, book.version) == (levels, last_id, version)
        assert book.view(None) is None
        late = events[fault_at + 2 :] if kind == "drop" else events[fault_at:]
        for event in late:
            assert book.apply(event) is ApplyOutcome.NOT_SYNCED
        assert book.counters.gaps == 1
        return

    assert book.apply(events[fault_at]) is ApplyOutcome.APPLIED
    levels, last_id, version = known_levels(book), book.last_update_id, book.version
    repeated = events[fault_at] if kind == "duplicate" else events[earlier % (fault_at + 1)]
    assert book.apply(repeated) is ApplyOutcome.IGNORED_OLD
    assert (known_levels(book), book.last_update_id, book.version) == (levels, last_id, version)
    assert state_of(book) is BookState.SYNCED
    for event in events[fault_at + 1 :]:
        assert book.apply(event) is ApplyOutcome.APPLIED
    final_bids, final_asks = restricted(world.state_after_event(len(events) - 1), (None, None))
    assert known_levels(book) == (dict(final_bids), dict(final_asks))
    assert book.counters.events_ignored_old == 1
    assert book.counters.gaps == 0


# --- robustness: arbitrary events never raise and never leave a quiet inconsistency ---------------

price_ticks = st.integers(min_value=1, max_value=12)
quantity_ticks = st.integers(min_value=0, max_value=4)
level_lists = st.lists(
    st.tuples(price_ticks, quantity_ticks), max_size=5, unique_by=lambda level: level[0]
)
arbitrary_events = st.tuples(
    st.integers(min_value=0, max_value=6),  # how far the event's U lies after the last u
    st.integers(min_value=0, max_value=3),  # span
    st.sampled_from(["chain", "chain", "chain", "gap", "old"]),
    level_lists,
    level_lists,
)


@given(events=st.lists(arbitrary_events, min_size=1, max_size=25))
def test_arbitrary_events_never_raise_and_every_outcome_matches_the_state(
    events: list[tuple[int, int, str, list[tuple[int, int]], list[tuple[int, int]]]],
) -> None:
    book = LocalOrderBook(TEST_SYMBOL, BUFFER_LIMIT, 2)
    snapshot = DepthSnapshot(
        1_000,
        1,
        1,
        tuple((Decimal(price), Decimal(1)) for price in (6, 5, 4, 3, 2)),
        tuple((Decimal(price), Decimal(1)) for price in (8, 9, 10, 11, 12)),
        100,
    )
    assert book.load_snapshot(snapshot) is SyncOutcome.SEEDED
    last = 1_000
    for jump, span, kind, bids, asks in events:
        if kind == "old":
            first = max(1, last - 3 - jump)
            end = min(last, first + span)
            prev = first - 1
        else:
            first = last + 1 + jump
            end = first + span
            prev = last if kind == "chain" else last + 1
        if prev >= first:
            continue
        delta = DepthDelta(
            TEST_SYMBOL,
            first,
            end,
            prev,
            1,
            1,
            tuple((Decimal(price), Decimal(quantity)) for price, quantity in bids),
            tuple((Decimal(price), Decimal(quantity)) for price, quantity in asks),
        )
        before = state_of(book)
        outcome = book.apply(delta)
        after = state_of(book)
        if outcome is ApplyOutcome.APPLIED:
            last = max(last, end)
            assert after is BookState.SYNCED
        elif outcome is ApplyOutcome.IGNORED_OLD:
            assert after is before
        elif outcome is ApplyOutcome.NOT_SYNCED:
            assert before not in {BookState.SEEDED, BookState.SYNCED}
        else:
            assert outcome in {ApplyOutcome.GAP, ApplyOutcome.CROSSED, ApplyOutcome.THIN}
            assert after is BookState.DESYNC
        if after in {BookState.SEEDED, BookState.SYNCED}:
            view_sides(book)
        else:
            assert book.view(None) is None
            assert book.top() is None
