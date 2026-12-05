"""Controlled fake-port facts through the ACTUAL native Binance clock bundle.

This fixture preserves marketdata's virtual REST world and one actual meter. The meter is the
native ``BinanceClockBundle.metered_rest``: an exact ``MeteredRest`` over an exact
``BinanceMarketClient`` over an exact ``ReadClient``, exactly as the composition root builds it,
so every original owner, binding and custody check of the clock provider stays in force. Only the
HTTP seam below the read client is scripted: ``RestFactsTransport`` answers each public read from
the scripted ``MarketRest`` facts (``hubrig.FakeMarketRest`` or a replay) as the JSON body the
exchange sends, so the original read pipeline and parsers turn it back into the same values.

It is not the native Binance bootstrap proof: no donor API or fake round/report is introduced, and
native construction identities are tested in ctl separately.
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import Final

from tests.unit.binance_read.scripted import response
from trader.adapters.base.transport import Deadlines, HttpRequest, HttpResponse
from trader.adapters.binance import BinanceReadSettings
from trader.adapters.binance.adapter import default_budgets
from trader.adapters.binance.endpoints import SERVER_TIME, SYMBOL_PARAM
from trader.adapters.binance.market_endpoints import (
    END_TIME_PARAM,
    INTERVAL_PARAM,
    LIMIT_PARAM,
    TRADING_SCHEDULE,
    book_ticker_endpoint,
    depth_endpoint,
    exchange_info_endpoint,
    klines_endpoint,
    premium_index_endpoint,
)
from trader.admin.ctl.clock_service import BinanceClockBundle
from trader.marketdata.restmeter import MeteredRest
from trader.risk.memory_store import MemoryRiskRepository, OwnedClockController
from trader_domain.candles import Timeframe, bucket_open_ms
from trader_domain.clock import NS_PER_MS, ClockOffsetPolicy, ManualClock
from trader_domain.clock_service import OwnedClockService
from trader_domain.contract_family import ContractRecord, ContractVenue
from trader_domain.market_models import (
    BookTopBatch,
    KlineBar,
    KlinePage,
    Listing,
    MarkPriceBatch,
    TradingSchedule,
)
from trader_domain.market_ports import MarketRest
from trader_domain.market_quality import RestRttWindow
from trader_domain.order_book import DepthSnapshot, Level
from trader_domain.risk_reservations import ReservationLedger
from trader_domain.risk_state import RiskState

FUTURES_ORIGIN: Final = "https://controlled-clock.example.invalid"
COIN_M_ORIGIN: Final = "https://controlled-clock-coinm.example.invalid"
_VENUES: Final = (ContractVenue("USD_M"), ContractVenue("COIN_M"))
_ROUTES: Final[dict[str, tuple[str, ContractVenue | None]]] = {
    **{exchange_info_endpoint(venue).path: ("listing", venue) for venue in _VENUES},
    **{depth_endpoint(venue, 1000).path: ("depth", venue) for venue in _VENUES},
    **{klines_endpoint(venue, 499).path: ("klines", venue) for venue in _VENUES},
    **{book_ticker_endpoint(venue).path: ("book_tickers", venue) for venue in _VENUES},
    **{premium_index_endpoint(venue).path: ("mark_prices", venue) for venue in _VENUES},
    TRADING_SCHEDULE.path: ("schedule", None),
    SERVER_TIME.path: ("time", None),
}
"""The public read paths of both hosts, taken from the original endpoint table."""
_STATUS_KEYS: Final = {ContractVenue("USD_M"): "status", ContractVenue("COIN_M"): "contractStatus"}
"""The status key of each host's listing (decision D22)."""


def _plain(value: Decimal) -> str:
    """The plain number text of the wire (no exponent), as the strict parsers require."""
    return format(value, "f")


def _levels(levels: tuple[Level, ...]) -> list[list[str]]:
    return [[_plain(price), _plain(quantity)] for price, quantity in levels]


def _record_row(record: ContractRecord) -> dict[str, object]:
    """One ``exchangeInfo`` symbol entry carrying exactly the facts of ``record``."""
    filters: list[dict[str, object]] = [
        {
            "filterType": "PRICE_FILTER",
            "tickSize": str(record.tick_size),
            "minPrice": str(record.min_price),
            "maxPrice": str(record.max_price),
        },
        {"filterType": "LOT_SIZE", "stepSize": str(record.step_size)},
    ]
    if record.percent_price_up is not None and record.percent_price_down is not None:
        filters.append(
            {
                "filterType": "PERCENT_PRICE",
                "multiplierUp": str(record.percent_price_up),
                "multiplierDown": str(record.percent_price_down),
            }
        )
    if record.min_notional is not None:
        filters.append({"filterType": "MIN_NOTIONAL", "notional": str(record.min_notional)})
    row: dict[str, object] = {
        "symbol": record.symbol,
        "pair": record.pair,
        "contractType": record.contract_type_raw,
        _STATUS_KEYS[record.venue]: record.status_raw,
        "underlyingType": record.underlying_raw,
        "baseAsset": record.base_asset,
        "quoteAsset": record.quote_asset,
        "marginAsset": record.margin_asset,
        "filters": filters,
    }
    if record.contract_size is not None:
        row["contractSize"] = str(record.contract_size)
    if record.delivery_ms is not None:
        row["deliveryDate"] = record.delivery_ms
    if record.onboard_ms is not None:
        row["onboardDate"] = record.onboard_ms
    return row


def _listing_body(listing: Listing) -> dict[str, object]:
    return {"symbols": [_record_row(record) for record in listing.records]}


def _depth_body(snapshot: DepthSnapshot) -> dict[str, object]:
    return {
        "lastUpdateId": snapshot.last_update_id,
        "E": snapshot.event_ms,
        "T": snapshot.tx_ms,
        "bids": _levels(snapshot.bids),
        "asks": _levels(snapshot.asks),
    }


def _kline_row(bar: KlineBar) -> list[object]:
    return [
        bar.open_time_ms,
        _plain(bar.open),
        _plain(bar.high),
        _plain(bar.low),
        _plain(bar.close),
        _plain(bar.volume),
        bar.close_time_ms,
        _plain(bar.quote_volume),
        bar.trades,
        _plain(bar.taker_buy_volume),
        _plain(bar.taker_buy_quote_volume),
        "0",
    ]


def _klines_body(page: KlinePage) -> list[list[object]]:
    """The exchange answer whose client cut is ``page``.

    A page whose forming bar was left out came from an answer that ENDED in that bar: the
    exchange sends it (flat at the last price, no trade) and the original client cuts it again.
    """
    rows = [_kline_row(bar) for bar in page.bars]
    if page.forming_dropped:
        timeframe = Timeframe(page.interval)
        opened = bucket_open_ms(page.fetched_utc_ns // NS_PER_MS, timeframe)
        price = _plain(page.bars[-1].close) if page.bars else "0"
        rows.append(
            [
                opened,
                price,
                price,
                price,
                price,
                "0",
                opened + timeframe.milliseconds - 1,
                "0",
                0,
                "0",
                "0",
                "0",
            ]
        )
    return rows


def _book_tickers_body(batch: BookTopBatch) -> list[dict[str, object]]:
    return [
        {
            "symbol": top.symbol,
            "bidPrice": _plain(top.bid),
            "bidQty": _plain(top.bid_qty),
            "askPrice": _plain(top.ask),
            "askQty": _plain(top.ask_qty),
            "lastUpdateId": top.update_id,
            "time": top.event_ms,
        }
        for top in batch.tops
    ]


def _mark_prices_body(batch: MarkPriceBatch) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for tick in batch.ticks:
        row: dict[str, object] = {
            "symbol": tick.symbol,
            "markPrice": _plain(tick.mark),
            "indexPrice": _plain(tick.index),
            "nextFundingTime": tick.next_funding_ms,
            "time": tick.event_ms,
        }
        if tick.estimated_settle is not None:
            row["estimatedSettlePrice"] = _plain(tick.estimated_settle)
        if tick.funding_rate is not None:
            row["lastFundingRate"] = _plain(tick.funding_rate)
        rows.append(row)
    return rows


def _schedule_body(schedule: TradingSchedule) -> dict[str, object]:
    groups: dict[str, list[dict[str, object]]] = {}
    for session in schedule.sessions:
        groups.setdefault(session.group.value, []).append(
            {
                "type": session.session_type.value,
                "startTime": session.start_ms,
                "endTime": session.end_ms,
            }
        )
    body: dict[str, object] = {
        "marketSchedules": {key: {"sessions": rows} for key, rows in groups.items()}
    }
    if schedule.update_ms is not None:
        body["updateTime"] = schedule.update_ms
    return body


class RestFactsTransport:
    """An in-memory ``HttpTransport`` that answers the public reads from scripted port facts.

    Each request is answered by the matching read of ``rest`` (so its call log, virtual round
    trip, failures and in-flight counters stay exactly as the tests script them) and encoded as
    the exchange's JSON body. A scripted ``MarketRestError`` is raised at this seam unchanged:
    the facts say what the port answered, and the read pipeline's own translation of HTTP
    failures is tested with the binance_read fakes. Nothing here is a clock or an authority.
    """

    def __init__(self, rest: MarketRest) -> None:
        """Answer from ``rest``; nothing is sent before the first request."""
        self.rest = rest
        self.closed = False

    async def send(self, request: HttpRequest, deadlines: Deadlines) -> HttpResponse:
        """Answer ``request`` from the facts (``deadlines`` are not modelled)."""
        del deadlines
        route = _ROUTES.get(request.path)
        if route is None:
            raise AssertionError(f"no public read is routed for {request.path}")
        kind, venue = route
        query = dict(request.query)
        rest = self.rest
        payload: object
        if kind == "time":
            payload = {"serverTime": await rest.fetch_server_time()}
        elif kind == "schedule":
            payload = _schedule_body(await rest.fetch_trading_schedule())
        else:
            assert venue is not None
            if kind == "listing":
                payload = _listing_body(await rest.fetch_listing(venue))
            elif kind == "depth":
                limit = int(str(query[LIMIT_PARAM]))
                symbol = str(query[SYMBOL_PARAM])
                payload = _depth_body(await rest.fetch_depth(venue, symbol, limit))
            elif kind == "klines":
                end = query.get(END_TIME_PARAM)
                page = await rest.fetch_klines(
                    venue,
                    str(query[SYMBOL_PARAM]),
                    str(query[INTERVAL_PARAM]),
                    int(str(query[LIMIT_PARAM])),
                    None if end is None else int(str(end)),
                )
                payload = _klines_body(page)
            elif kind == "book_tickers":
                payload = _book_tickers_body(await rest.fetch_book_tickers(venue))
            else:
                payload = _mark_prices_body(await rest.fetch_mark_prices(venue))
        return response(payload)

    async def aclose(self) -> None:
        """Mark the transport closed."""
        self.closed = True


@dataclass(frozen=True)
class OwnedTestClock:
    """Actual production graph with explicitly controlled typed REST inputs."""

    repository: MemoryRiskRepository
    owner: OwnedClockController
    service: OwnedClockService
    metered: MeteredRest
    window: RestRttWindow


def owned_test_clock(
    rest: MarketRest,
    clock: ManualClock,
    policy: ClockOffsetPolicy,
    *,
    states: tuple[RiskState, ...] = (),
    ledgers: tuple[ReservationLedger, ...] = (),
) -> OwnedTestClock:
    """Use the actual native bundle; the scripted REST remains facts, not a fake authority."""
    settings = BinanceReadSettings(
        futures_origin=FUTURES_ORIGIN,
        coin_m_origin=COIN_M_ORIGIN,
        clock_policy=policy,
        sync_clock_on_connect=False,
    )
    bundle = BinanceClockBundle(
        settings=settings,
        transport=RestFactsTransport(rest),
        clock=clock,
        budgets=default_budgets(settings, clock),
        states=states,
        ledgers=ledgers,
    )
    repository = bundle.repository
    return OwnedTestClock(
        repository,
        repository.clock_source(),
        bundle.service,
        bundle.metered_rest,
        bundle.rtt_window,
    )
