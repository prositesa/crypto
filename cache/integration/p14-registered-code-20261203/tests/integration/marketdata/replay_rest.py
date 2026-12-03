"""The REST side of a replay (Phase 3, task T18): captured bodies and the truth, through the real
parsers.

``ReplayRest`` is the ``MarketRest`` port of the hub over a recording. It extends the fake of the
hub tests (``FakeMarketRest``: virtual round trips, scripted failures, call records) and answers the
reads from CAPTURED bodies:

* ``fetch_listing``: the captured ``exchangeInfo`` bodies of both hosts through the real
  ``parse_listing`` (the USD-M body holds the rows of the symbols of the recording, the COIN-M body
  is the whole captured answer);
* ``fetch_trading_schedule``: the captured ``tradingSchedule`` body through the real parser;
* ``fetch_depth``: the CAPTURED snapshot of a symbol the first time it is read, delivered when its
  answer arrived in the capture (so the events that were buffered before it are the captured
  ones); later reads (a resync, a refresh) get the book of the exchange at that moment, derived by
  ``Truth`` from the unfaulted recording; the body is cut to the requested ``limit`` like the
  exchange's;
* ``fetch_book_tickers`` and ``fetch_mark_prices``: bodies built by ``Truth`` in the shape of the
  captured ones (the two expired delivery contracts of each host included) through the real parsers;
* ``fetch_server_time``: the exchange clock at the middle of the round trip.

The exchange time of an answer is the host time at the start of the call plus half the round trip
plus ``offset_ns`` (zero: the clocks agree, so the lag of a frame is its captured arrival minus its
event time).
"""

from collections.abc import Mapping
from typing import Any, Final

from tests.integration.marketdata.recording import (
    CapturedSnapshot,
    Recording,
    dapi_info_body,
    fapi_info_body,
    schedule_body,
)
from tests.integration.marketdata.truth import Truth
from tests.unit.marketdata.hubkit import VirtualWaiter
from tests.unit.marketdata.hubrig import FakeMarketRest
from trader.adapters.binance.parse_market_rest import (
    parse_book_tickers_all,
    parse_depth_snapshot,
    parse_listing,
    parse_mark_prices,
    parse_trading_schedule,
)
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import (
    BookTopBatch,
    Listing,
    MarkPriceBatch,
)
from trader_domain.order_book import DepthSnapshot

LATE_ANSWER_MS: Final = 1_500
"""A captured snapshot is served only if its answer was due not more than this long ago."""


def trimmed(body: Mapping[str, Any], limit: int) -> dict[str, Any]:
    """A captured depth body cut to the best ``limit`` levels a side (what ``limit=N`` answers)."""
    return {**body, "bids": list(body["bids"])[:limit], "asks": list(body["asks"])[:limit]}


class ReplayRest(FakeMarketRest):
    """The ``MarketRest`` port of a replay (see the module docstring)."""

    def __init__(
        self,
        clock: ManualClock,
        waiter: VirtualWaiter,
        recording: Recording,
        round_trip_ns: int = 200 * NS_PER_MS,
    ) -> None:
        """Build the port over ``recording``; the clock is the clock of the hub."""
        super().__init__(clock, waiter, round_trip_ns)
        self.recording = recording
        fetched = recording.origin_utc_ms * NS_PER_MS
        self.listings = {
            venue: self._listed(parse_listing(venue, body, fetched).value, recording)
            for venue, body in (
                (ContractVenue.USD_M, fapi_info_body()),
                (ContractVenue.COIN_M, dapi_info_body()),
            )
        }
        self.schedule = parse_trading_schedule(schedule_body(), fetched).value
        records = {
            record.symbol: record
            for listing in self.listings.values()
            for record in listing.records
        }
        self.truth = Truth(recording, records)
        self._consumed: set[tuple[str, int]] = set()
        self.captured_served: list[tuple[str, int]] = []
        """Captured snapshots that were served: (symbol, moment of the answer on the axis)."""
        self.derived_served: list[tuple[str, int]] = []
        """Snapshots derived from the truth: (symbol, moment on the replay axis)."""

    @staticmethod
    def _listed(listing: Listing, recording: Recording) -> Listing:
        """The listing, reduced to the symbols of the recording when it is a restricted one."""
        if recording.universe is None:
            return listing
        return Listing(
            venue=listing.venue,
            records=tuple(r for r in listing.records if r.symbol in recording.universe),
            fetched_utc_ns=listing.fetched_utc_ns,
        )

    # -- time ---------------------------------------------------------------------------------

    def replay_ms(self) -> int:
        """The host time on the replay axis (milliseconds after the origin)."""
        return self.clock.now_utc_ns() // NS_PER_MS - self.recording.origin_utc_ms

    def exchange_ms(self, started_utc_ns: int) -> int:
        """The exchange time (UTC ms) at which a call that began at ``started_utc_ns`` was read."""
        return (started_utc_ns + self.round_trip_ns // 2 + self.offset_ns) // NS_PER_MS

    # -- the reads ----------------------------------------------------------------------------

    async def fetch_server_time(self) -> int:
        started = self.clock.now_utc_ns()
        await self._enter("time")
        return self.exchange_ms(started)

    async def fetch_book_tickers(self, venue: ContractVenue) -> BookTopBatch:
        started = self.clock.now_utc_ns()
        await self._enter("book_tickers", venue)
        body = self.truth.book_tickers_body(venue, self.exchange_ms(started))
        return parse_book_tickers_all(venue, body, self.clock.now_utc_ns()).value

    async def fetch_mark_prices(self, venue: ContractVenue) -> MarkPriceBatch:
        started = self.clock.now_utc_ns()
        await self._enter("mark_prices", venue)
        body = self.truth.premium_body(venue, self.exchange_ms(started))
        return parse_mark_prices(venue, body, self.clock.now_utc_ns()).value

    async def fetch_depth(self, venue: ContractVenue, symbol: str, limit: int) -> DepthSnapshot:
        self.depth_in_flight += 1
        self.depth_high_water = max(self.depth_high_water, self.depth_in_flight)
        try:
            started = self.clock.now_utc_ns()
            await self._enter("depth", (venue, symbol, limit))
            body = await self._depth_body(symbol, limit, started)
        finally:
            self.depth_in_flight -= 1
        return parse_depth_snapshot(body, symbol=symbol, requested_limit=limit)

    async def _depth_body(self, symbol: str, limit: int, started_utc_ns: int) -> dict[str, Any]:
        captured = self._take_captured(symbol)
        if captured is None:
            at_ms = self.exchange_ms(started_utc_ns)
            self.derived_served.append((symbol, at_ms - self.recording.origin_utc_ms))
            return self.truth.depth_body(symbol, at_ms, limit)
        if limit > captured.limit:
            raise AssertionError(
                f"{symbol}: the capture holds {captured.limit} levels, not {limit}"
            )
        due_ns = (self.recording.origin_utc_ms + captured.response_ms) * NS_PER_MS
        wait_ns = due_ns - self.clock.now_utc_ns()
        if wait_ns > 0:
            await self.waiter.wait_until(self.clock.monotonic_ns() + wait_ns)
        self.captured_served.append((symbol, captured.response_ms))
        return trimmed(captured.body, limit)

    def _take_captured(self, symbol: str) -> CapturedSnapshot | None:
        """The next captured snapshot of ``symbol`` that is still due (each is served once)."""
        now = self.replay_ms()
        for item in sorted(self.recording.snapshots, key=lambda s: s.response_ms):
            key = (item.symbol, item.response_ms)
            if item.symbol != symbol or key in self._consumed:
                continue
            if item.response_ms < now - LATE_ANSWER_MS:
                continue
            self._consumed.add(key)
            return item
        return None
