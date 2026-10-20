"""The reconciler (Phase 3, task T13): REST proofs of the streams, and what a late stream costs.

Every ``data.verify_interval_s`` one all-symbol ``bookTicker`` per host is compared with the local
state of each tracked TRADING symbol. A row is judged only after the grace of decision D12 (2 s for
a real-time stream, 8 s for the throttled one) and one publisher period; REST newer than the local
state is a GAP (reseed, resubscribe or resync), the same id with another top is a DESYNC, REST older
is fine. A failed read is not a proof. The tests use the real store, the captured listings and a
fake REST port on virtual time; the books and the resubscription are recorded fakes.
"""

import asyncio
from dataclasses import dataclass, field, replace
from decimal import Decimal
from typing import Any

import pytest

import trader.marketdata.reconcile as reconcile_module
from tests.unit.marketdata.hubrig import (
    ASK_QTY,
    BID_QTY,
    FIRST_ID,
    RestWorld,
    S,
    ask_of,
    bid_of,
    drive,
    make_rest_world,
    snapshot_of,
)
from tests.unit.marketdata.support import (
    RecordingMarketSourceWriter,
    estimate,
    make_policy,
    make_settings,
    run_async,
)
from trader.marketdata.book_sync import SyncReason
from trader.marketdata.loopmon import LagMonitor
from trader.marketdata.reconcile import (
    BAN_DEFAULT_WAIT_NS,
    EARLY_PROOF_SPACING_NS,
    EARLY_PROOF_WAIT_NS,
    FAILURE_RETRY_NS,
    FOLLOW_UP_SLACK_NS,
    RECOVERY_WINDOW_NS,
    ROWS_PER_SYMBOL,
    THROTTLE_DEFAULT_WAIT_NS,
    ProofLedger,
    Reconciler,
    ReconcileSettings,
    RestRow,
    Standing,
    rows_for,
    same_top,
    standing_of,
)
from trader.marketdata.state import MarketStateStore, Receipt, SourceClass
from trader.marketdata.universe import UniverseTracker
from trader_domain.clock import NS_PER_MS
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import BookTop, DataSource
from trader_domain.market_ports import BookTopEvent, MarketRestError, MarketRestFault
from trader_domain.order_book import BookState, LocalOrderBook

USD = ContractVenue.USD_M
COIN = ContractVenue.COIN_M
MS = NS_PER_MS
SYMBOL = "ETHUSDT"
OTHER = "BTCUSDT"


@dataclass
class FakeBooks:
    """The order books as the reconciler sees them, recording every call."""

    targets: set[str] = field(default_factory=set)
    demanded: list[tuple[str, SyncReason]] = field(default_factory=list)
    verified: list[str] = field(default_factory=list)
    demand_result: bool = True

    def has_target(self, symbol: str) -> bool:
        return symbol in self.targets

    def demand_resync(self, symbol: str, reason: SyncReason) -> bool:
        self.demanded.append((symbol, reason))
        return self.demand_result

    def note_verified(self, symbol: str, now_mono_ns: int) -> bool:
        del now_mono_ns
        self.verified.append(symbol)
        return True


@dataclass
class Rig:
    world: RestWorld
    store: MarketStateStore
    tracker: UniverseTracker
    books: FakeBooks
    reconciler: Reconciler
    resubscribed: list[str] = field(default_factory=list)
    resubscribe_result: bool = True
    answered_at: int = 0

    @property
    def now(self) -> int:
        return self.world.clock.monotonic_ns()

    def hook(self, symbol: str) -> bool:
        self.resubscribed.append(symbol)
        return self.resubscribe_result

    async def read(self, venue: ContractVenue = USD) -> bool:
        """One read of a host, one second of virtual time; ``answered_at`` is when it ended."""

        async def call() -> bool:
            answered = await self.reconciler.reconcile_once(venue)
            self.answered_at = self.now
            return answered

        return await drive(self.world.driver, call(), 1)

    def advance(self, seconds: float) -> None:
        self.world.clock.advance_ns(round(seconds * S))

    def at(self, seconds_after_answer: float) -> None:
        """Move the clock to ``seconds`` after the last answer (it must not be in the past)."""
        target = self.answered_at + round(seconds_after_answer * S)
        assert target >= self.now, "the moment has passed"
        self.world.clock.advance_ns(target - self.now)

    def put_top(
        self,
        symbol: str,
        update_id: int,
        *,
        source_class: SourceClass = SourceClass.REALTIME,
        shift_ticks: int = 0,
    ) -> None:
        """Give the store a stream book top of ``symbol`` (the standard top, shifted)."""
        record = self.world.rest.record_of(symbol)
        shift = record.tick_size * shift_ticks
        now_ms = self.world.clock.now_utc_ns() // MS
        top = BookTop(
            symbol=symbol,
            bid=bid_of(record) + shift,
            bid_qty=BID_QTY,
            ask=ask_of(record) + shift,
            ask_qty=ASK_QTY,
            update_id=update_id,
            event_ms=now_ms,
            tx_ms=now_ms,
            source=DataSource.STREAM,
            venue_tag=1 if record.venue is USD else 2,
        )
        receipt = Receipt(mono_ns=self.now, utc_ns=self.world.clock.now_utc_ns())
        self.store.apply_book_top(
            BookTopEvent(stream=f"{symbol.lower()}@bookTicker", top=top),
            receipt,
            source_class=source_class,
            connection="fstream/public",
        )

    def put_book(self, symbol: str, last_update_id: int) -> LocalOrderBook:
        """Attach a SEEDED local book of ``symbol`` whose last update id is ``last_update_id``."""
        record = self.world.rest.record_of(symbol)
        book = LocalOrderBook(symbol, 100, 3)
        book.load_snapshot(snapshot_of(record, last_update_id))
        assert book.state is BookState.SEEDED
        self.store.attach_book(symbol, book, "fstream/public")
        self.books.targets.add(symbol)
        return book

    def top_id(self, symbol: str) -> int | None:
        snapshot = self.store.snapshot(symbol)
        assert snapshot is not None
        return None if snapshot.top is None else snapshot.top.update_id


def make_rig(*, max_recoveries: int = 6) -> Rig:
    world = make_rest_world(round_trip_s=0.1)
    policy = make_policy()
    lag = LagMonitor(policy)
    lag.set_estimate(estimate())
    store = MarketStateStore(world.clock, policy, lag, source_writer=RecordingMarketSourceWriter())
    tracker = UniverseTracker(make_settings(), max_watched=25)
    for venue in (USD, COIN):
        listing = world.rest.listings[venue]
        store.set_listing(listing)
        tracker.update(listing, world.clock.monotonic_ns())
    books = FakeBooks()
    settings = ReconcileSettings.from_policy(policy, max_recoveries)
    reconciler = Reconciler(world.rest, world.clock, world.waiter, store, tracker, books, settings)
    rig = Rig(world, store, tracker, books, reconciler)
    reconciler.set_resubscribe(rig.hook)
    return rig


def error(fault: MarketRestFault, retry_after_s: float | None = None) -> MarketRestError:
    wait = None if retry_after_s is None else round(retry_after_s * S)
    return MarketRestError(fault, "scripted", retry_after_ns=wait)


def row(
    symbol: str, update_id: int, *, shift_ticks: int = 0, bid_qty: Decimal = BID_QTY
) -> BookTop:
    return BookTop(
        symbol=symbol,
        bid=Decimal(100) + shift_ticks,
        bid_qty=bid_qty,
        ask=Decimal(101) + shift_ticks,
        ask_qty=ASK_QTY,
        update_id=update_id,
        event_ms=1,
        tx_ms=1,
        source=DataSource.REST,
    )


# --- the comparison ----------------------------------------------------------------------------


def snapshot_with(rig: Rig, symbol: str, top_id: int, book_id: int | None = None) -> Any:
    rig.put_top(symbol, top_id)
    if book_id is not None:
        rig.put_book(symbol, book_id)
    snapshot = rig.store.snapshot(symbol)
    assert snapshot is not None
    return snapshot


def rest_row(rig: Rig, symbol: str, update_id: int, *, shift_ticks: int = 0) -> BookTop:
    return rig.world.rest.row(symbol, update_id, shift_ticks=shift_ticks)


def test_a_row_older_than_the_local_state_is_current() -> None:
    rig = make_rig()
    snapshot = snapshot_with(rig, SYMBOL, 500)
    standing = standing_of(snapshot, None, rest_row(rig, SYMBOL, 400))
    assert standing == Standing(top_ahead=False, book_behind=False, mismatch=False)
    assert standing.current


def test_the_same_id_and_the_same_top_is_current() -> None:
    rig = make_rig()
    snapshot = snapshot_with(rig, SYMBOL, 500)
    assert standing_of(snapshot, None, rest_row(rig, SYMBOL, 500)).current


def test_a_newer_row_means_the_top_is_behind() -> None:
    rig = make_rig()
    snapshot = snapshot_with(rig, SYMBOL, 500)
    standing = standing_of(snapshot, None, rest_row(rig, SYMBOL, 501))
    assert standing.top_ahead
    assert not standing.current


def test_the_same_id_with_another_top_is_a_mismatch_and_other_quantities_count() -> None:
    rig = make_rig()
    snapshot = snapshot_with(rig, SYMBOL, 500)
    assert standing_of(snapshot, None, rest_row(rig, SYMBOL, 500, shift_ticks=1)).mismatch
    differing_quantity = BookTop(
        symbol=SYMBOL,
        bid=bid_of(rig.world.rest.record_of(SYMBOL)),
        bid_qty=BID_QTY + 1,
        ask=ask_of(rig.world.rest.record_of(SYMBOL)),
        ask_qty=ASK_QTY,
        update_id=500,
        event_ms=1,
        tx_ms=1,
        source=DataSource.REST,
    )
    assert standing_of(snapshot, None, differing_quantity).mismatch


def test_a_top_at_another_id_is_not_compared() -> None:
    rig = make_rig()
    snapshot = snapshot_with(rig, SYMBOL, 500)
    # REST is older and its prices differ: nobody can say the stream is wrong
    assert standing_of(snapshot, None, rest_row(rig, SYMBOL, 400, shift_ticks=5)).current


def test_the_book_is_behind_when_the_row_is_newer_than_the_book_but_not_than_the_top() -> None:
    rig = make_rig()
    snapshot = snapshot_with(rig, SYMBOL, 900, book_id=500)
    standing = standing_of(snapshot, rig.store.book_view(SYMBOL, 1), rest_row(rig, SYMBOL, 800))
    assert standing.book_behind
    assert not standing.top_ahead  # the local id is the larger of the two, 900


def test_a_book_at_the_row_id_with_another_touch_is_a_mismatch() -> None:
    rig = make_rig()
    snapshot = snapshot_with(rig, SYMBOL, 100, book_id=500)
    view = rig.store.book_view(SYMBOL, 1)
    assert view is not None
    assert standing_of(snapshot, view, rest_row(rig, SYMBOL, 500, shift_ticks=2)).mismatch
    assert not standing_of(snapshot, view, rest_row(rig, SYMBOL, 500)).mismatch
    assert standing_of(snapshot, view, rest_row(rig, SYMBOL, 500)).current  # as new as the book
    assert standing_of(snapshot, view, rest_row(rig, SYMBOL, 499)).current  # older than the book
    assert standing_of(snapshot, view, rest_row(rig, SYMBOL, 501)).book_behind


def test_a_symbol_without_a_top_has_nothing_to_be_behind() -> None:
    rig = make_rig()
    snapshot = rig.store.snapshot(SYMBOL)
    assert snapshot is not None
    assert standing_of(snapshot, None, rest_row(rig, SYMBOL, 5)).current


def test_two_tops_are_the_same_when_prices_and_quantities_are_equal() -> None:
    first = row("X", 1)
    assert same_top(first, row("X", 99))  # the ids and the times are not compared
    assert not same_top(first, row("X", 1, shift_ticks=1))
    assert not same_top(first, row("X", 1, bid_qty=BID_QTY + 1))


# --- the ledger --------------------------------------------------------------------------------


def test_the_ledger_keeps_the_newest_rows_of_each_symbol() -> None:
    ledger = ProofLedger(2)
    for second in (1, 2, 3):
        ledger.add("X", RestRow(top=row("X", second), verified_at_mono_ns=second * S))
    rows = ledger.rows("X")
    assert [item.verified_at_mono_ns for item in rows] == [2 * S, 3 * S]
    assert len(ledger) == 1
    assert ledger.latest("X") is rows[1]
    assert ledger.latest("Y") is None
    assert ledger.rows("Y") == ()


def test_the_ledger_expires_rows_older_than_the_limit_and_keeps_the_boundary() -> None:
    ledger = ProofLedger()
    ledger.add("X", RestRow(top=row("X", 1), verified_at_mono_ns=100 * S))
    ledger.add("Y", RestRow(top=row("Y", 1), verified_at_mono_ns=100 * S))
    ledger.add("Y", RestRow(top=row("Y", 2), verified_at_mono_ns=250 * S))
    assert ledger.expire(280 * S, 180 * S) == 0  # X is 180 s old: exactly the limit, kept...
    assert ledger.rows("X")
    assert ledger.expire(281 * S, 180 * S) == 1  # ...and gone one second later
    assert ledger.rows("X") == ()
    assert [item.verified_at_mono_ns for item in ledger.rows("Y")] == [250 * S]


def test_the_ledger_forgets_and_clears() -> None:
    ledger = ProofLedger()
    for symbol in ("X", "Y", "Z"):
        ledger.add(symbol, RestRow(top=row(symbol, 1), verified_at_mono_ns=1))
    ledger.forget(["X"])
    assert len(ledger) == 2
    ledger.clear()
    assert len(ledger) == 0


def test_the_ledger_keeps_at_least_one_row_per_symbol() -> None:
    with pytest.raises(ValueError, match="rows_per_symbol"):
        ProofLedger(0)


@pytest.mark.parametrize(
    "overrides",
    [
        {"interval_ns": 0},
        {"max_age_ns": -1},
        {"grace_ns": 1.5},
        {"grace_throttled_ns": True},
        {"max_recoveries_per_hour": 0},
        {"interval_ns": 180 * S, "max_age_ns": 180 * S},
    ],
)
def test_the_settings_are_refused_when_no_configuration_could_hold_them(
    overrides: dict[str, Any],
) -> None:
    base: dict[str, Any] = {
        "interval_ns": 60 * S,
        "max_age_ns": 180 * S,
        "grace_ns": 2 * S,
        "grace_throttled_ns": 8 * S,
        "max_recoveries_per_hour": 6,
    }
    with pytest.raises(ValueError, match=r"at least 1|outlive"):
        ReconcileSettings(**{**base, **overrides})


def test_the_settings_follow_the_policy() -> None:
    settings = ReconcileSettings.from_policy(make_policy(), 6)
    assert settings.interval_ns == 60 * S
    assert settings.max_age_ns == 180 * S
    assert settings.grace_ns == 2 * S
    assert settings.grace_throttled_ns == 30 * S
    assert settings.max_recoveries_per_hour == 6


# --- reading a host ----------------------------------------------------------------------------


def test_a_read_takes_a_row_for_every_trading_symbol_and_counts_the_others() -> None:
    rig = make_rig()
    extra = rig.world.rest.row("BTCUSDT", 5)
    expired = BookTop(
        symbol="BTCUSDT_260925",
        bid=Decimal(0),
        bid_qty=Decimal(0),
        ask=Decimal(0),
        ask_qty=Decimal(0),
        update_id=1,
        event_ms=1,
        tx_ms=1,
        source=DataSource.REST,
    )
    rig.world.rest.extra_tops[USD] = [expired]
    del extra

    async def main() -> None:
        assert await rig.read(USD)

    run_async(main())
    counters = rig.reconciler.counters
    trading = [r for r in rig.world.rest.records(USD) if r.is_trading]
    not_trading = [r for r in rig.world.rest.records(USD) if not r.is_trading]
    assert counters.rows == len(trading)
    assert counters.rows_not_trading == len(not_trading)
    assert counters.rows_unlisted == 1
    assert rig.reconciler.unlisted_samples == ("BTCUSDT_260925",)
    assert counters.passes == 1
    assert rig.reconciler.proven(USD)
    assert not rig.reconciler.proven(COIN)
    assert rig.reconciler.proofs("OMGUSDT") == ()  # SETTLING: no proof
    assert rig.reconciler.proofs("BTCUSDT_260925") == ()


def test_a_row_of_the_other_host_is_unlisted_for_this_one() -> None:
    rig = make_rig()
    rig.world.rest.extra_tops[USD] = [rig.world.rest.row("BTCUSD_PERP", 5)]

    async def main() -> None:
        await rig.read(USD)

    run_async(main())
    assert rig.reconciler.counters.rows_unlisted == 1
    assert rig.reconciler.unlisted_samples == ("BTCUSD_PERP",)


def test_the_next_read_of_a_host_is_one_interval_after_the_answer() -> None:
    rig = make_rig()

    async def main() -> None:
        await rig.read(USD)

    run_async(main())
    done = rig.reconciler.last_success_mono_ns(USD)
    assert done is not None
    assert rig.reconciler.next_pass_mono_ns(USD) == done + 60 * S
    assert rig.reconciler.next_pass_mono_ns(COIN) == 0


def test_a_symbol_without_a_top_is_seeded_from_its_row_and_a_symbol_with_one_is_not() -> None:
    rig = make_rig()
    rig.put_top(SYMBOL, 5_000)

    async def main() -> None:
        await rig.read(USD)

    run_async(main())
    assert rig.top_id(OTHER) == FIRST_ID  # seeded from REST
    snapshot = rig.store.snapshot(OTHER)
    assert snapshot is not None
    assert snapshot.top is not None
    assert snapshot.top.source is DataSource.REST
    assert snapshot.top_received_mono_ns is not None
    assert snapshot.top_throttled  # not watched: only the throttled !bookTicker will feed it
    assert rig.top_id(SYMBOL) == 5_000  # the stream top stays
    seeded = len([r for r in rig.world.rest.records(USD) if r.is_trading]) - 1
    assert rig.reconciler.counters.seeded == seeded


def test_the_proofs_carry_the_ids_and_whether_the_tops_agree() -> None:
    rig = make_rig()
    rig.put_top(SYMBOL, 700)
    rig.world.rest.set_top(SYMBOL, 700, shift_ticks=3)  # the same id, another top
    rig.world.rest.set_top(OTHER, 300)
    rig.put_top(OTHER, 400)

    async def main() -> None:
        await rig.read(USD)

    run_async(main())
    (mismatching,) = rig.reconciler.proofs(SYMBOL)
    assert mismatching.rest_update_id == 700
    assert not mismatching.top_matches
    (older,) = rig.reconciler.proofs(OTHER)
    assert older.rest_update_id == 300
    assert older.top_matches
    assert older.verified_at_mono_ns == rig.reconciler.last_success_mono_ns(USD)


# --- a stream that is behind -------------------------------------------------------------------


async def behind(rig: Rig, rest_id: int = 900, local_id: int = 500, **kwargs: Any) -> None:
    rig.put_top(SYMBOL, local_id, **kwargs)
    rig.world.rest.set_top(SYMBOL, rest_id)
    await rig.read(USD)


def test_nothing_is_done_before_the_grace_and_the_slack_have_passed() -> None:
    rig = make_rig()

    async def main() -> None:
        await behind(rig)

    run_async(main())
    assert rig.reconciler.pending == 1
    rig.at(2.9)  # 2 s of grace and 1 s of slack, less 0.1 s
    assert rig.reconciler.follow_up(rig.now) == 0
    assert rig.top_id(SYMBOL) == 500
    assert rig.reconciler.counters.gaps == 0


def test_after_the_grace_a_gap_reseeds_the_top_from_the_row() -> None:
    rig = make_rig()

    async def main() -> None:
        await behind(rig)

    run_async(main())
    rig.at(3)
    assert rig.reconciler.follow_up(rig.now) == 1
    assert rig.top_id(SYMBOL) == 900
    snapshot = rig.store.snapshot(SYMBOL)
    assert snapshot is not None
    assert snapshot.top is not None
    assert snapshot.top.source is DataSource.REST
    counters = rig.reconciler.counters
    assert (counters.gaps, counters.reseeds) == (1, 1)
    assert rig.resubscribed == []  # the symbol keeps no book


def test_a_throttled_stream_gets_the_longer_grace() -> None:
    rig = make_rig()

    async def main() -> None:
        await behind(rig, source_class=SourceClass.THROTTLED)

    run_async(main())
    rig.at(30.9)
    assert rig.reconciler.follow_up(rig.now) == 0  # 2 s would have been enough for a real-time one
    rig.at(31)  # 30 s of grace (the captured catch-up took up to 14.4 s) and 1 s of slack
    assert rig.reconciler.follow_up(rig.now) == 1
    assert rig.top_id(SYMBOL) == 900


def test_the_slack_is_one_publisher_period() -> None:
    assert FOLLOW_UP_SLACK_NS == S


def test_a_stream_that_catches_up_in_time_is_not_a_gap() -> None:
    rig = make_rig()

    async def main() -> None:
        await behind(rig)

    run_async(main())
    rig.advance(1)
    rig.put_top(SYMBOL, 950)  # the stream delivered something newer than the row
    rig.advance(2)
    assert rig.reconciler.follow_up(rig.now) == 1
    counters = rig.reconciler.counters
    assert counters.gaps == 0
    assert rig.top_id(SYMBOL) == 950
    assert rig.reconciler.pending == 0


def test_a_gap_of_a_watched_symbol_asks_the_hub_to_resubscribe_it() -> None:
    rig = make_rig()
    rig.put_book(SYMBOL, 2_000)

    async def main() -> None:
        await behind(rig, rest_id=3_000, local_id=2_500)

    run_async(main())
    rig.at(3)
    rig.reconciler.follow_up(rig.now)
    assert rig.resubscribed == [SYMBOL]
    assert rig.books.demanded == []
    assert rig.reconciler.counters.resubscribes == 1


def test_when_the_hub_cannot_resubscribe_the_book_is_rebuilt() -> None:
    rig = make_rig()
    rig.resubscribe_result = False
    rig.put_book(SYMBOL, 2_000)

    async def main() -> None:
        await behind(rig, rest_id=3_000, local_id=2_500)

    run_async(main())
    rig.at(3)
    rig.reconciler.follow_up(rig.now)
    assert rig.books.demanded == [(SYMBOL, SyncReason.REST_AHEAD)]
    assert rig.reconciler.counters.resyncs_demanded == 1
    assert rig.reconciler.counters.resubscribes == 0


def test_a_book_that_is_behind_while_the_top_is_current_is_a_dead_depth_stream() -> None:
    rig = make_rig()
    rig.put_book(SYMBOL, 500)

    async def main() -> None:
        rig.put_top(SYMBOL, 900)  # the bookTicker stream is alive
        rig.world.rest.set_top(SYMBOL, 900)
        await rig.read(USD)

    run_async(main())
    assert rig.reconciler.pending == 1
    rig.advance(3)
    rig.reconciler.follow_up(rig.now)
    counters = rig.reconciler.counters
    assert counters.books_behind == 1
    assert counters.gaps == 0  # the top was never behind
    assert rig.resubscribed == [SYMBOL]


def test_a_book_that_is_not_behind_is_verified_by_the_row() -> None:
    rig = make_rig()
    rig.put_book(SYMBOL, 2_000)

    async def main() -> None:
        rig.put_top(SYMBOL, 1_500)
        rig.world.rest.set_top(SYMBOL, 1_000)  # older than the book
        await rig.read(USD)

    run_async(main())
    assert rig.books.verified == [SYMBOL]
    assert rig.reconciler.pending == 0


def test_a_symbol_without_a_book_is_never_verified_as_a_book() -> None:
    rig = make_rig()

    async def main() -> None:
        rig.put_top(SYMBOL, 1_500)
        await rig.read(USD)

    run_async(main())
    assert rig.books.verified == []


def test_the_same_id_with_another_top_demands_a_resync_of_the_book() -> None:
    rig = make_rig()
    rig.put_book(SYMBOL, 800)

    async def main() -> None:
        rig.put_top(SYMBOL, 700)
        rig.world.rest.set_top(SYMBOL, 700, shift_ticks=2)
        await rig.read(USD)

    run_async(main())
    rig.at(3)
    rig.reconciler.follow_up(rig.now)
    counters = rig.reconciler.counters
    assert counters.mismatches == 1
    assert rig.books.demanded == [(SYMBOL, SyncReason.TOP_MISMATCH)]
    assert counters.resyncs_demanded == 1
    assert rig.resubscribed == []  # a mismatch is not a missing stream


def test_a_mismatch_of_a_symbol_without_a_book_is_counted_and_nothing_else() -> None:
    rig = make_rig()

    async def main() -> None:
        rig.put_top(SYMBOL, 700)
        rig.world.rest.set_top(SYMBOL, 700, shift_ticks=2)
        await rig.read(USD)

    run_async(main())
    rig.at(3)
    rig.reconciler.follow_up(rig.now)
    assert rig.reconciler.counters.mismatches == 1
    assert rig.books.demanded == []


def test_a_newer_row_replaces_the_pending_look_at_an_older_one() -> None:
    rig = make_rig()

    async def main() -> None:
        await behind(rig, rest_id=900)
        rig.advance(30)
        rig.world.rest.set_top(SYMBOL, 950)
        await rig.read(USD)  # the next pass before the first look was taken

    run_async(main())
    rig.at(60)
    assert rig.reconciler.pending == 2
    assert (
        rig.reconciler.follow_up(rig.now) == 1
    )  # the old row was replaced: only the new one is judged
    assert rig.reconciler.counters.gaps == 1
    assert rig.top_id(SYMBOL) == 950


def test_the_waits_and_bounds_of_the_reconciler_are_the_planned_numbers() -> None:
    """Review B-13 (T13-19 to T13-24): the tests above take their numbers from the constants."""
    assert FAILURE_RETRY_NS == 10 * S
    assert THROTTLE_DEFAULT_WAIT_NS == 30 * S
    assert BAN_DEFAULT_WAIT_NS == 120 * S
    assert reconcile_module.MAX_PENDING == 4096
    assert RECOVERY_WINDOW_NS == 3600 * S
    assert FOLLOW_UP_SLACK_NS == 1 * S


@pytest.mark.parametrize(
    ("fault", "retry_after_s", "wait_s"),
    [
        (MarketRestFault.THROTTLED, None, 30),
        (MarketRestFault.BUDGET_REFUSED, None, 30),
        (MarketRestFault.BANNED, None, 120),
        (MarketRestFault.SERVER_ERROR, None, 10),
        (MarketRestFault.TIMEOUT, 99, 10),  # a plain failure ignores a wait it was not owed
        (MarketRestFault.THROTTLED, 7, 7),
    ],
)
def test_the_wait_after_a_failed_read_in_seconds(
    fault: MarketRestFault, retry_after_s: float | None, wait_s: int
) -> None:
    rig = make_rig()
    rig.world.rest.failures["book_tickers"] = [error(fault, retry_after_s)]

    async def main() -> None:
        assert not await rig.read(USD)

    run_async(main())
    assert rig.reconciler.next_pass_mono_ns(USD) == rig.answered_at + wait_s * S


def test_ten_rows_that_are_behind_are_all_followed_up() -> None:
    """Review B-13 (T13-23): the follow-up list is not a handful; none loses its treatment."""
    rig = make_rig()
    symbols = [record.symbol for record in rig.world.rest.records(USD) if record.is_trading][:10]
    assert len(symbols) == 10

    async def main() -> None:
        for symbol in symbols:
            rig.put_top(symbol, 100)
            rig.world.rest.set_top(symbol, 900)
        await rig.read(USD)

    run_async(main())
    assert rig.reconciler.pending == 10
    assert rig.reconciler.counters.pending_overflow == 0
    rig.at(3)
    assert rig.reconciler.follow_up(rig.now) == 10
    counters = rig.reconciler.counters
    assert (counters.followed_up, counters.gaps, counters.reseeds) == (10, 10, 10)
    assert all(rig.top_id(symbol) == 900 for symbol in symbols)


def test_the_recovery_allowance_is_per_hour_and_not_per_six_minutes() -> None:
    """Review B-13 (T13-24): a recovery 361 s after the second is refused, an hour later allowed."""
    rig = make_rig(max_recoveries=2)
    rig.books.targets.add(SYMBOL)  # watched: its reseeded top stays real-time (grace 2 s)

    async def one_gap(rest_id: int) -> None:
        rig.world.rest.set_top(SYMBOL, rest_id)
        await rig.read(USD)
        rig.advance(4)
        rig.reconciler.follow_up(rig.now)

    async def main() -> None:
        rig.put_top(SYMBOL, 100)
        await one_gap(1_000)
        await one_gap(2_000)
        rig.advance(361)  # the first recovery is 365 s old, the second 361 s
        await one_gap(3_000)
        assert rig.reconciler.counters.gaps == 2
        assert rig.reconciler.counters.recoveries_limited == 1
        rig.advance(3600 - 361 - 8)  # now the first one is 3600 s and some old
        await one_gap(4_000)
        assert rig.reconciler.counters.gaps == 3

    run_async(main())


def test_two_tops_that_differ_only_in_one_quantity_are_not_the_same() -> None:
    """Review B-14 (T13-29): all four numbers count, the ask quantity too."""
    first = row("X", 1)
    assert same_top(first, replace(first, ask_qty=first.ask_qty + 1)) is False
    assert not same_top(first, replace(first, bid_qty=first.bid_qty + 1))
    assert not same_top(first, replace(first, ask=first.ask + 1))
    assert not same_top(first, replace(first, bid=first.bid - 1))
    assert same_top(first, replace(first, update_id=2, event_ms=9, tx_ms=9))


def test_the_same_id_with_another_ask_quantity_is_a_mismatch() -> None:
    rig = make_rig()
    snapshot = snapshot_with(rig, SYMBOL, 500)
    other = replace(rest_row(rig, SYMBOL, 500), ask_qty=ASK_QTY + 1)
    assert standing_of(snapshot, None, other).mismatch


def test_a_row_with_the_id_of_the_book_verifies_the_book_of_a_quiet_symbol() -> None:
    """Review B-14 (T13-30): LIVE showed the REST id equal to the stream id for quiet symbols."""
    rig = make_rig()
    rig.put_book(SYMBOL, 2_000)

    async def main() -> None:
        rig.put_top(SYMBOL, 2_000)
        rig.world.rest.set_top(SYMBOL, 2_000)  # the very same id and the very same top
        await rig.read(USD)

    run_async(main())
    assert rig.books.verified == [SYMBOL]
    assert rig.reconciler.pending == 0
    assert rig.reconciler.counters.current >= 1


# --- the allowance -----------------------------------------------------------------------------


def test_the_recoveries_of_a_symbol_are_limited_per_hour_and_the_hour_slides() -> None:
    rig = make_rig(max_recoveries=2)
    rig.books.targets.add(SYMBOL)  # watched: its reseeded top stays real-time (grace 2 s)

    async def one_gap(rest_id: int) -> None:
        rig.world.rest.set_top(SYMBOL, rest_id)
        await rig.read(USD)
        rig.advance(4)
        rig.reconciler.follow_up(rig.now)

    async def main() -> None:
        rig.put_top(SYMBOL, 100)
        await one_gap(1_000)
        await one_gap(2_000)
        assert rig.reconciler.counters.gaps == 2
        await one_gap(3_000)  # the third inside the hour
        assert rig.reconciler.counters.gaps == 2
        assert rig.reconciler.counters.recoveries_limited == 1
        assert rig.top_id(SYMBOL) == 2_000  # no reseed
        rig.advance(RECOVERY_WINDOW_NS / S)
        await one_gap(4_000)
        assert rig.reconciler.counters.gaps == 3

    run_async(main())


# --- failures ----------------------------------------------------------------------------------


def test_a_failed_read_is_not_a_proof_and_the_next_try_is_in_10_seconds() -> None:
    rig = make_rig()
    rig.world.rest.failures["book_tickers"] = [error(MarketRestFault.TIMEOUT)]

    async def main() -> None:
        assert not await rig.read(USD)

    run_async(main())
    assert rig.reconciler.proofs(OTHER) == ()
    assert not rig.reconciler.proven(USD)
    assert rig.reconciler.next_pass_mono_ns(USD) == rig.answered_at + FAILURE_RETRY_NS
    counters = rig.reconciler.counters
    assert counters.passes_failed == 1
    assert counters.failures == {"TIMEOUT": 1}
    assert rig.reconciler.failure_samples == ("USD_M TIMEOUT",)
    assert rig.top_id(OTHER) is None  # nothing was seeded either


@pytest.mark.parametrize(
    ("fault", "retry_after_s", "expected_ns"),
    [
        (MarketRestFault.THROTTLED, 45, 45 * S),
        (MarketRestFault.THROTTLED, None, THROTTLE_DEFAULT_WAIT_NS),
        (MarketRestFault.BUDGET_REFUSED, None, THROTTLE_DEFAULT_WAIT_NS),
        (MarketRestFault.BANNED, None, BAN_DEFAULT_WAIT_NS),
        (MarketRestFault.BANNED, 600, 600 * S),
    ],
)
def test_a_429_a_418_or_a_refusal_stops_both_hosts_for_the_time_the_answer_names(
    fault: MarketRestFault, retry_after_s: float | None, expected_ns: int
) -> None:
    rig = make_rig()
    rig.world.rest.failures["book_tickers"] = [error(fault, retry_after_s)]

    async def main() -> None:
        assert not await rig.read(USD)

    run_async(main())
    for venue in (USD, COIN):  # one pool pays for both hosts
        assert rig.reconciler.next_pass_mono_ns(venue) == rig.answered_at + expected_ns
    assert rig.reconciler.counters.throttled == 1


def test_a_rejected_read_is_not_repeated_before_the_next_interval() -> None:
    rig = make_rig()
    rig.world.rest.failures["book_tickers"] = [error(MarketRestFault.REJECTED)]

    async def main() -> None:
        await rig.read(USD)

    run_async(main())
    assert rig.reconciler.next_pass_mono_ns(USD) == rig.answered_at + 60 * S


def test_the_loop_reads_every_interval_and_the_proofs_age_out_when_the_reads_fail() -> None:
    rig = make_rig()

    async def main() -> None:
        task = asyncio.create_task(rig.reconciler.run())
        await rig.world.driver.seconds(2)
        assert len(rig.world.rest.calls_of("book_tickers")) == 2  # both hosts at once
        await rig.world.driver.seconds(60)
        assert len(rig.world.rest.calls_of("book_tickers")) == 4
        assert rig.reconciler.proofs(OTHER)
        rig.world.rest.broken["book_tickers"] = error(MarketRestFault.SERVER_ERROR)
        await rig.world.driver.seconds(185)  # 180 s after the last good read
        assert rig.reconciler.proofs(OTHER) == ()  # the proofs expired: QUIET symbols turn STALE
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    run_async(main())


def test_a_host_without_a_listing_is_not_read() -> None:
    rig = make_rig()
    empty = Reconciler(
        rig.world.rest,
        rig.world.clock,
        rig.world.waiter,
        rig.store,
        UniverseTracker(make_settings(), max_watched=25),  # no listing at all
        rig.books,
        ReconcileSettings.from_policy(make_policy(), 6),
    )

    async def main() -> None:
        await drive(rig.world.driver, empty.step(rig.now), 1)

    run_async(main())
    assert rig.world.rest.calls_of("book_tickers") == []


# --- reset, forget, bounds ---------------------------------------------------------------------


def test_reset_drops_every_proof_and_asks_for_new_ones_at_once() -> None:
    rig = make_rig()

    async def main() -> None:
        rig.put_top(SYMBOL, 500)
        await behind(rig)
        await rig.read(COIN)

    run_async(main())
    rig.reconciler.reset()
    assert rig.reconciler.proofs(SYMBOL) == ()
    assert rig.reconciler.pending == 0
    assert not rig.reconciler.proven(USD)
    assert rig.reconciler.next_pass_mono_ns(USD) == 0


def test_forget_drops_the_proofs_of_a_symbol_that_left_the_universe() -> None:
    rig = make_rig()

    async def main() -> None:
        await rig.read(USD)

    run_async(main())
    assert rig.reconciler.proofs(OTHER)
    rig.reconciler.forget([OTHER])
    assert rig.reconciler.proofs(OTHER) == ()
    assert rig.reconciler.proofs(SYMBOL)


def test_the_follow_ups_are_bounded_and_the_overflow_is_counted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(reconcile_module, "MAX_PENDING", 2)
    rig = make_rig()

    async def main() -> None:
        for symbol in (SYMBOL, OTHER, "BTCUSDT_261225"):
            rig.put_top(symbol, 100)
            rig.world.rest.set_top(symbol, 900)
        await rig.read(USD)

    run_async(main())
    assert rig.reconciler.pending == 2
    assert rig.reconciler.counters.pending_overflow == 1


def test_a_follow_up_of_a_symbol_that_is_gone_is_dropped() -> None:
    rig = make_rig()

    async def main() -> None:
        await behind(rig)

    run_async(main())
    rig.reconciler.forget([SYMBOL])
    rig.advance(3)
    assert rig.reconciler.follow_up(rig.now) == 0
    assert rig.reconciler.pending == 0


def test_a_pass_only_reads_the_book_ticker_of_a_host() -> None:
    rig = make_rig()

    async def main() -> None:
        await rig.read(USD)
        await rig.read(COIN)

    run_async(main())
    assert {call.name for call in rig.world.rest.calls} == {"book_tickers"}
    assert [call.argument for call in rig.world.rest.calls] == [USD, COIN]


def test_without_a_resubscribe_hook_the_book_of_a_late_stream_is_rebuilt() -> None:
    rig = make_rig()
    rig.reconciler.set_resubscribe(None)

    async def main() -> None:
        rig.put_book(SYMBOL, 100)
        await behind(rig, rest_id=900, local_id=500)

    run_async(main())
    rig.at(3)
    rig.reconciler.follow_up(rig.now)
    assert rig.resubscribed == []
    assert rig.books.demanded == [(SYMBOL, SyncReason.REST_AHEAD)]


# --- a read that was in flight when the store was invalidated is not a proof (review F3) ----------


def invalidate_during_the_next_read(rig: Rig) -> None:
    """The next ``bookTicker`` read of the fake REST invalidates the store before it answers."""
    original = rig.world.rest.fetch_book_tickers

    async def stalled(venue: ContractVenue) -> Any:
        batch = await original(venue)
        rig.store.invalidate_all("test: the PC resumed while the read was in flight")
        return batch

    rig.world.rest.fetch_book_tickers = stalled  # type: ignore[method-assign]


def test_a_batch_that_arrives_after_an_invalidation_is_dropped_and_counted() -> None:
    rig = make_rig()
    rig.put_top(SYMBOL, 500)
    rig.world.rest.set_top(SYMBOL, 777)
    invalidate_during_the_next_read(rig)

    async def main() -> bool:
        return await rig.read(USD)

    assert run_async(main()) is False
    assert rig.reconciler.counters.stale_epoch_batches == 1
    assert rig.reconciler.counters.passes == 0
    assert rig.reconciler.tracked == 0  # no proof row was recorded
    assert rig.reconciler.proven(USD) is False  # and the read does not count as a success
    assert rig.top_id(SYMBOL) is None  # the cleared top was not reseeded from pre-stall data


def test_the_next_read_after_the_drop_is_a_proof_again() -> None:
    rig = make_rig()
    rig.put_top(SYMBOL, 500)
    rig.world.rest.set_top(SYMBOL, 500)
    invalidate_during_the_next_read(rig)

    async def main() -> tuple[bool, bool]:
        dropped = await rig.read(USD)
        rig.world.rest.fetch_book_tickers = type(rig.world.rest).fetch_book_tickers.__get__(  # type: ignore[method-assign]
            rig.world.rest
        )
        return dropped, await rig.read(USD)

    dropped, taken = run_async(main())
    assert (dropped, taken) == (False, True)
    assert rig.reconciler.proven(USD) is True
    assert rig.reconciler.counters.stale_epoch_batches == 1


def test_a_failed_read_after_an_invalidation_is_a_failure_and_not_a_stale_batch() -> None:
    rig = make_rig()
    rig.world.rest.failures["book_tickers"] = [error(MarketRestFault.TIMEOUT)]

    async def main() -> bool:
        return await rig.read(USD)

    assert run_async(main()) is False
    assert rig.reconciler.counters.stale_epoch_batches == 0
    assert rig.reconciler.counters.passes_failed == 1


# --- the class of a seeded top, early proofs, rows past a newer one (hardening H1-01, H4-F1/F2) --


def test_a_watched_symbol_is_seeded_real_time_and_any_other_throttled() -> None:
    """Hardening finding H4-F2: a REST row stored as REALTIME gave a !bookTicker-only symbol the
    2 s grace (and a false GAP when the throttled stream caught up after 3 s)."""
    rig = make_rig()
    rig.books.targets.add(SYMBOL)

    async def main() -> None:
        await rig.read(USD)

    run_async(main())
    watched, other = rig.store.snapshot(SYMBOL), rig.store.snapshot(OTHER)
    assert watched is not None
    assert other is not None
    assert watched.top is not None
    assert other.top is not None
    assert (watched.top_throttled, other.top_throttled) == (False, True)


def test_a_reseeded_top_takes_the_class_of_the_stream_that_feeds_the_symbol() -> None:
    rig = make_rig()

    async def main() -> None:
        await behind(rig, source_class=SourceClass.REALTIME)  # a top stored real-time, not watched

    run_async(main())
    rig.at(3)
    assert rig.reconciler.follow_up(rig.now) == 1
    snapshot = rig.store.snapshot(SYMBOL)
    assert snapshot is not None
    assert snapshot.top_throttled  # reseeded as THROTTLED: the next row gets the 30 s grace


def test_rows_enough_for_the_longer_grace_are_kept() -> None:
    settings = ReconcileSettings.from_policy(make_policy(), 6)
    assert rows_for(settings) == 5  # 30 s of grace, a read every 10 s: one row past the grace
    assert rows_for(replace(settings, grace_throttled_ns=8 * S)) == 3  # one spacing and a spare
    assert rows_for(replace(settings, grace_throttled_ns=S, grace_ns=S)) == 3
    assert rows_for(replace(settings, grace_throttled_ns=31 * S)) == 6
    assert rows_for(settings) >= ROWS_PER_SYMBOL


def test_a_due_row_is_judged_while_a_newer_one_is_still_inside_its_grace() -> None:
    """With early proofs every 10 s and a 30 s throttled grace the newest row is never past its
    grace; judging only the newest would never repair a throttled stream that is really behind."""
    rig = make_rig()

    first: list[int] = []

    async def main() -> None:
        await behind(rig, rest_id=900, source_class=SourceClass.THROTTLED)
        first.append(rig.answered_at)
        for _ in range(3):  # early proofs every 10 s: three newer rows, all still 900
            rig.advance(9)
            await rig.read(USD)

    run_async(main())
    rig.world.clock.advance_ns(first[0] + 31 * S - rig.now)  # the first row's look is due
    graced = [
        proof
        for proof in rig.reconciler.proofs(SYMBOL)
        if rig.now - proof.verified_at_mono_ns >= 30 * S
    ]
    assert graced  # the model still holds a row past the throttled grace (rows_for keeps it)
    assert rig.reconciler.follow_up(rig.now) == 1
    assert rig.reconciler.counters.gaps == 1
    assert rig.top_id(SYMBOL) == 900


def test_an_early_proof_is_read_at_once_or_ten_seconds_after_the_last_read() -> None:
    """Hardening finding H4-F1 (decision D10): a silent real-time top asks for a proof."""
    rig = make_rig()
    assert rig.reconciler.ask_proof(USD, rig.now)  # never read: due at once
    assert rig.reconciler.next_pass_mono_ns(USD) <= rig.now

    async def main() -> None:
        await rig.read(USD)

    run_async(main())
    assert rig.reconciler.next_pass_mono_ns(USD) == rig.answered_at + 60 * S
    rig.at(2)
    started = rig.answered_at - round(0.1 * S)  # the read began a round trip before its answer
    assert rig.reconciler.ask_proof(USD, rig.now)
    due = rig.reconciler.next_pass_mono_ns(USD)
    assert started + EARLY_PROOF_SPACING_NS - S <= due <= started + EARLY_PROOF_SPACING_NS
    rig.at(2 + EARLY_PROOF_WAIT_NS / S)
    assert rig.reconciler.ask_proof(USD, rig.now)  # still on its way, at the very bound
    rig.advance(0.001)
    assert not rig.reconciler.ask_proof(USD, rig.now)  # overdue: the silence is STALE after all
    counters = rig.reconciler.counters
    assert (counters.early_proofs_asked, counters.early_proofs_refused) == (2, 0)


def test_a_read_that_began_after_the_ask_answers_it() -> None:
    rig = make_rig()

    async def main() -> None:
        assert rig.reconciler.ask_proof(USD, rig.now)
        await rig.read(USD)
        assert rig.reconciler.ask_proof(USD, rig.now)  # a new ask: the old one was answered
        assert rig.reconciler.counters.early_proofs_asked == 2

    run_async(main())


def test_a_read_that_was_already_under_way_does_not_answer_a_later_ask() -> None:
    """The ask stays on its way until a read that BEGAN after it ends: the rows of a read sent
    before the silence was found were not asked for it (and the next read is the one due)."""
    rig = make_rig()

    async def main() -> None:
        await rig.read(USD)
        rig.advance(EARLY_PROOF_SPACING_NS / S)  # the next early read may come at once
        under_way = asyncio.ensure_future(rig.reconciler.reconcile_once(USD))
        await rig.world.driver.seconds(0.05)  # half the round trip of 0.1 s: the read is out
        asked_at = rig.now
        assert rig.reconciler.ask_proof(USD, asked_at)
        await rig.world.driver.seconds(0.1)
        assert await under_way
        assert rig.reconciler.ask_proof(USD, rig.now)  # the same ask, still on its way
        assert rig.reconciler.counters.early_proofs_asked == 1
        # and the read that answers it is not pushed back to the regular interval
        assert rig.reconciler.next_pass_mono_ns(USD) <= asked_at + EARLY_PROOF_SPACING_NS

    run_async(main())


def test_an_ask_made_while_a_read_was_out_ends_when_that_read_fails() -> None:
    """Fail closed: no early proof comes from a host whose read just failed."""
    rig = make_rig()
    rig.world.rest.failures["book_tickers"] = [error(MarketRestFault.TIMEOUT)]

    async def main() -> None:
        under_way = asyncio.ensure_future(rig.reconciler.reconcile_once(USD))
        await rig.world.driver.seconds(0.05)
        assert rig.reconciler.ask_proof(USD, rig.now)
        await rig.world.driver.seconds(0.1)
        assert not await under_way
        assert not rig.reconciler.ask_proof(USD, rig.now)

    run_async(main())
    assert rig.reconciler.counters.early_proofs_refused == 1


def test_no_early_proof_after_a_failed_read_or_inside_a_rate_limit_wait() -> None:
    """A REST outage must not keep a silence FRESH by asking again and again: fail closed."""
    rig = make_rig()
    rig.world.rest.failures["book_tickers"] = [
        error(MarketRestFault.TIMEOUT),
        error(MarketRestFault.THROTTLED, 45),
    ]

    async def main() -> None:
        assert rig.reconciler.ask_proof(USD, rig.now)
        assert not await rig.read(USD)
        assert not rig.reconciler.ask_proof(USD, rig.now)  # the last read failed
        rig.advance(10)
        assert not await rig.read(USD)  # 429 with a wait of 45 s
        assert not rig.reconciler.ask_proof(USD, rig.now)
        assert not rig.reconciler.ask_proof(COIN, rig.now)  # one pool: both hosts wait
        rig.advance(45)
        assert await rig.read(USD)
        assert rig.reconciler.ask_proof(USD, rig.now)  # a success opens it again

    run_async(main())
    assert rig.reconciler.counters.early_proofs_refused == 3


def test_no_early_proof_for_a_host_without_a_listing() -> None:
    rig = make_rig()
    empty = Reconciler(
        rig.world.rest,
        rig.world.clock,
        rig.world.waiter,
        rig.store,
        _NoListings(),
        rig.books,
        ReconcileSettings.from_policy(make_policy(), 6),
    )
    assert not empty.ask_proof(USD, rig.now)
    assert empty.counters.early_proofs_refused == 1


class _NoListings:
    """A ``ListingSource`` that has read nothing yet."""

    def listing(self, venue: ContractVenue) -> None:
        del venue

    def record(self, symbol: str) -> None:
        del symbol

    def fetched_mono_ns(self, venue: ContractVenue) -> None:
        del venue
