"""Every Binance-only path refuses a Bybit, OKX or Kraken segment before any I/O (multi-venue task
MV0; Kraken task KR0 of .cache/kr-design/PLAN.md: "The guard tests are parametrized over EVERY
non-Binance segment: KRAKEN_PF raises ValueError on each Binance-only site of MV K1").

The plan's check K1 found 14 binary branches ``X if venue is USD_M else Y`` (or ``is COIN_M``) in
Binance-only code; with the two members appended they would have sent BYBIT_LINEAR and OKX_SWAP to
the COIN-M host, path or unit without a word. Each now calls ``require_binance_segment`` first, and
so do the lookups of the Binance-scoped tables and the public entries that feed them. One test per
site, each with every non-Binance segment; tests/architecture/test_venue_static.py keeps the set
closed.
Every USD-M and COIN-M answer of the same functions is pinned by its own Phase 3 or Phase 4 test,
unchanged.
"""

import asyncio
from collections.abc import Awaitable, Callable
from decimal import Decimal
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any, Final, cast

import pytest

from tests.unit.binance_market.rest_support import scripted_market
from tests.unit.domain.market_support import make_record
from trader.adapters.binance import market_endpoints as endpoints
from trader.adapters.binance import parse_instrument_risk as risk_parser
from trader.adapters.binance import parse_market_rest as rest_parser
from trader.admin.ctl import market_render_observe as observe
from trader.admin.ctl.market_render_history import candles_lines
from trader.marketdata.book_sync import BookTarget
from trader.marketdata.restmeter import MeteredRest, host_name
from trader.marketdata.state import MarketStateStore
from trader.sys.marketcheck.checks_listing import check_listing_cross
from trader.sys.marketcheck.facts import MarketFacts
from trader_domain.clock import ManualClock
from trader_domain.contract_family import ContractRecord, ContractVenue
from trader_domain.market_models import Listing, StreamHost, stream_host_for
from trader_domain.market_ports import MarketRest, MarketRestError, MarketRestFault
from trader_domain.market_quality import RestRttWindow
from trader_domain.venues import BINANCE_SEGMENTS

if TYPE_CHECKING:
    from trader.admin.ctl.market_checks import CandlesFacts

OTHER_SEGMENTS: Final = tuple(
    segment for segment in ContractVenue if segment not in BINANCE_SEGMENTS
)
"""Every segment of another venue than Binance, in member order (Kraken task KR0: derived, so a
segment appended later is refused by every site below without a new row here)."""
REFUSED: Final = "not to Binance"
EXCHANGE_INFO_ROW: Final = {
    "symbol": "BTCUSDT",
    "pair": "BTCUSDT",
    "contractType": "PERPETUAL",
    "status": "TRADING",
    "underlyingType": "COIN",
    "baseAsset": "BTC",
    "quoteAsset": "USDT",
    "marginAsset": "USDT",
    "filters": [],
}
"""A row of the shape the two Binance parsers read; never read here (the guard comes first)."""

pytestmark = pytest.mark.parametrize("segment", OTHER_SEGMENTS, ids=lambda s: s.value)


def record_of(segment: ContractVenue) -> ContractRecord:
    """A listed contract of ``segment`` (the OKX one with its contract value)."""
    if segment is ContractVenue.OKX_SWAP:
        return make_record(
            venue=segment,
            symbol="BTC-USDT-SWAP",
            pair="BTC-USDT-SWAP",
            contract_value=Decimal("0.01"),
            min_notional=None,
        )
    return make_record(venue=segment)


def refused(call: Callable[[], object]) -> None:
    with pytest.raises(ValueError, match=REFUSED):
        call()


def test_the_other_segments_are_every_segment_of_another_venue(segment: ContractVenue) -> None:
    assert segment not in BINANCE_SEGMENTS
    assert OTHER_SEGMENTS == (
        ContractVenue.BYBIT_LINEAR,
        ContractVenue.OKX_SWAP,
        ContractVenue.KRAKEN_PF,
    )


# --- the adapter: the endpoint table of the two Binance hosts (K1: market_endpoints.py) ----------


def test_the_host_of_a_segment(segment: ContractVenue) -> None:
    refused(lambda: endpoints._host_of(segment))


def test_the_depth_and_klines_rows(segment: ContractVenue) -> None:
    refused(lambda: endpoints.depth_endpoint(segment, 5))
    refused(lambda: endpoints.klines_endpoint(segment, 499))


def test_the_exchange_info_row(segment: ContractVenue) -> None:
    refused(lambda: endpoints.exchange_info_endpoint(segment))


def test_the_book_ticker_row(segment: ContractVenue) -> None:
    refused(lambda: endpoints.book_ticker_endpoint(segment))


def test_the_premium_index_row(segment: ContractVenue) -> None:
    refused(lambda: endpoints.premium_index_endpoint(segment))


# --- the adapter: the two parsers of exchangeInfo (K1: parse_instrument_risk, parse_market_rest) -


def test_the_instrument_risk_parser_and_its_row_and_status_readers(segment: ContractVenue) -> None:
    body = {"symbols": [EXCHANGE_INFO_ROW]}
    refused(lambda: risk_parser.parse_instrument_risk(segment, body, 1))
    refused(lambda: risk_parser._spec(segment, EXCHANGE_INFO_ROW, 0, 1))
    refused(lambda: risk_parser._status_text(segment, EXCHANGE_INFO_ROW, "symbols[0]"))


def test_the_listing_parser_and_its_row_and_status_readers(segment: ContractVenue) -> None:
    body = {"symbols": [EXCHANGE_INFO_ROW]}
    refused(lambda: rest_parser.parse_listing(segment, body, 1))
    refused(lambda: rest_parser._contract_record(segment, EXCHANGE_INFO_ROW, 0))
    refused(lambda: rest_parser._status_text(segment, EXCHANGE_INFO_ROW))


def test_the_book_ticker_and_mark_price_parsers(segment: ContractVenue) -> None:
    refused(lambda: rest_parser.parse_book_tickers_all(segment, [], 1))
    refused(lambda: rest_parser.parse_mark_prices(segment, [], 1))


def test_the_market_client_sends_nothing_for_another_venue(segment: ContractVenue) -> None:
    """The client turns the refusal of its endpoint table into a local REJECTED: nothing is sent
    and no weight is charged."""
    rig = scripted_market()
    calls: tuple[Callable[[], Awaitable[object]], ...] = (
        lambda: rig.client.fetch_listing(segment),
        lambda: rig.client.fetch_depth(segment, "BTCUSDT", 5),
        lambda: rig.client.fetch_klines(segment, "BTCUSDT", "1m", 499, None),
        lambda: rig.client.fetch_book_tickers(segment),
        lambda: rig.client.fetch_mark_prices(segment),
        lambda: rig.client.fetch_instrument_risk(segment),
    )
    for call in calls:
        with pytest.raises(MarketRestError) as caught:
            asyncio.run(_awaited(call))
        assert caught.value.fault is MarketRestFault.REJECTED
    assert rig.scripted.requests == []
    assert rig.used() == 0


async def _awaited(call: Callable[[], Awaitable[object]]) -> object:
    return await call()


# --- L0: the stream host of a segment (K1: market_models.py) -------------------------------------


def test_the_stream_host_of_a_segment(segment: ContractVenue) -> None:
    refused(lambda: stream_host_for(segment, StreamHost.DSTREAM))
    refused(lambda: stream_host_for(segment, StreamHost.FSTREAM))


# --- the Binance hub (K1: restmeter.py; the tables of book_sync.py and state.py) -----------------


class _Inner:
    """A MarketRest that counts the reads it is asked for."""

    def __init__(self) -> None:
        self.asked: list[str] = []

    def __getattr__(self, name: str) -> Callable[..., Awaitable[object]]:
        async def read(*_args: object) -> object:
            self.asked.append(name)
            return None

        return read


def test_the_metered_reads_refuse_before_reading(segment: ContractVenue) -> None:
    inner = _Inner()
    meter = MeteredRest(cast("MarketRest", inner), ManualClock(start_utc_ns=1), RestRttWindow())
    reads: tuple[Callable[[], Awaitable[object]], ...] = (
        lambda: meter.fetch_listing(segment),
        lambda: meter.fetch_depth(segment, "BTCUSDT", 5),
        lambda: meter.fetch_klines(segment, "BTCUSDT", "1m", 499, None),
        lambda: meter.fetch_book_tickers(segment),
        lambda: meter.fetch_mark_prices(segment),
    )
    for read in reads:
        with pytest.raises(ValueError, match=REFUSED):
            asyncio.run(_awaited(read))
    assert inner.asked == []
    assert meter.samples == 0
    refused(lambda: host_name(segment))


def test_a_book_target_names_a_binance_segment(segment: ContractVenue) -> None:
    refused(lambda: BookTarget(symbol="BTCUSDT", venue=segment, link="fstream/public"))


def test_the_state_store_takes_no_listing_of_another_venue(segment: ContractVenue) -> None:
    listing = Listing(venue=segment, records=(record_of(segment),), fetched_utc_ns=1)
    store = cast("MarketStateStore", SimpleNamespace())  # the guard runs before any state is read
    refused(lambda: MarketStateStore.set_listing(store, listing))


# --- the market check (K1: facts.py, checks_listing.py) ------------------------------------------


def test_the_listing_and_the_book_of_a_segment(segment: ContractVenue) -> None:
    facts = cast("MarketFacts", SimpleNamespace(usdm_listing=None, coinm_listing=None))
    refused(lambda: MarketFacts.listing_of(facts, segment))
    refused(lambda: MarketFacts.book_of(facts, segment))


def test_the_listing_cross_check(segment: ContractVenue) -> None:
    refused(lambda: check_listing_cross(cast("MarketFacts", SimpleNamespace()), segment))


# --- the command line renderers (K1: market_render_history.py, market_render_observe.py) ---------


def test_the_candles_block(segment: ContractVenue) -> None:
    facts = cast("CandlesFacts", SimpleNamespace(symbol="BTCUSDT", record=record_of(segment)))
    refused(lambda: candles_lines(facts))


def test_the_depth_lines_and_the_book_head(segment: ContractVenue) -> None:
    record = record_of(segment)
    view: Any = None
    refused(lambda: observe._depth_lines(view, record))
    refused(
        lambda: observe._book_head(
            record.symbol, record, None, snapshot_limit=100, seconds=10, listings_read=True
        )
    )
