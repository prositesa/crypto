"""Current Binance stream attribution from the existing market listing owner.

This is a read projection only. It starts no market reader and conveys no
account custody, stream liveness, entry authority, or completed reconciliation.
"""

from collections.abc import Mapping

from trader.adapters.binance.user_stream import Attribution, BinanceUserStream
from trader.marketdata.session import MarketHub
from trader_domain.contract_family import ContractVenue
from trader_domain.venues import InstrumentKey


class CurrentBinanceAttribution:
    """Read both current listings from one already-running MarketHub."""

    def __init__(self, hub: MarketHub) -> None:
        self._hub = hub

    def __call__(self) -> Attribution | None:
        hub = self._hub
        if not hub.running:
            return None
        tracker = hub._tracker  # noqa: SLF001 -- The original hub owns the listing and freshness.
        now = hub._clock.monotonic_ns()  # noqa: SLF001 -- The same owner's clock as its listing reads.
        venues = (ContractVenue.USD_M, ContractVenue.COIN_M)
        listings = tuple(hub.listing(venue) for venue in venues)
        if any(listing is None for listing in listings):
            return None
        for venue in venues:
            age = tracker.listing_age_ns(venue, now)
            if age is None or age > tracker.listing_max_age_ns:
                return None
        known = tuple(listing for listing in listings if listing is not None)
        skipped = {symbol for listing in known for symbol in listing.skipped_symbols}
        return Attribution.from_listing(
            InstrumentKey(record.venue, record.symbol)
            for listing in known
            for record in listing.records
            if record.symbol not in skipped
        )


class NativeAttributionRecheck:
    """Check the actual scoped streams without adding an event or data owner."""

    def __init__(
        self,
        streams: Mapping[ContractVenue, BinanceUserStream],
        *,
        required: frozenset[ContractVenue],
    ) -> None:
        self._streams = dict(streams)
        self._required = required

    def __call__(self, key: InstrumentKey | None) -> bool:
        segments = self._required if key is None else frozenset({key.segment})
        if not segments or not segments <= self._required:
            return False
        # Evaluate every required segment so each actual stream notices a change.
        results = tuple(
            (stream is not None and stream.attribution_current(key))
            for segment in segments
            for stream in (self._streams.get(segment),)
        )
        return all(results)
