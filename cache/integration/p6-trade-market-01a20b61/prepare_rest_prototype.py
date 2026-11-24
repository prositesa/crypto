"""Build CACHE-only unsigned REST extensions against exact source pins."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent


def source(relative: str) -> str:
    return (ROOT / "source-pins" / relative).read_text(encoding="utf-8")


def write(relative: str, content: str) -> None:
    target = ROOT / "prototype" / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8", newline="\n")


def once(content: str, old: str, new: str) -> str:
    if content.count(old) != 1:
        raise ValueError(f"Expected one source anchor: {old[:70]}")
    return content.replace(old, new)


relative = "src/trader/adapters/binance/market_endpoints.py"
text = source(relative)
rows = '''COIN_M_TRADE_TICKERS_24H: Final = _row(
    "coin_m_trade_tickers_24h", "/dapi/v1/ticker/24hr",
    host=HostKind.COIN_M, weight=1, weight_without_symbol=40,
    source="Official Binance COIN-M rolling 24h statistics DOC 2026-11-24; single1/all40",
)

USD_M_TRADE_OPEN_INTEREST: Final = _row(
    "usdm_trade_open_interest", "/fapi/v1/openInterest",
    host=HostKind.FUTURES, weight=1,
    source="Official Binance USD-M present open interest DOC 2026-11-24; public IPweight1",
)

COIN_M_TRADE_OPEN_INTEREST: Final = _row(
    "coin_m_trade_open_interest", "/dapi/v1/openInterest",
    host=HostKind.COIN_M, weight=1,
    source="Official Binance COIN-M present open interest DOC 2026-11-24; public IPweight1",
)


'''
text = once(text, 'MARKET_ENDPOINTS: Final = MappingProxyType(\n',
            rows + 'MARKET_ENDPOINTS: Final = MappingProxyType(\n')
text = once(text, '            USD_M_QUOTE_STATISTICS_24H,\n',
            '            USD_M_QUOTE_STATISTICS_24H,\n'
            '            COIN_M_TRADE_TICKERS_24H,\n'
            '            USD_M_TRADE_OPEN_INTEREST,\n'
            '            COIN_M_TRADE_OPEN_INTEREST,\n')
text += '''

def trade_ticker24h_endpoint(venue: ContractVenue) -> ReadEndpoint:
    """The actual segment's rolling statistics row; omitting symbol charges40."""
    host = _host_of(venue)
    return USD_M_QUOTE_STATISTICS_24H if host is HostKind.FUTURES else COIN_M_TRADE_TICKERS_24H


def trade_open_interest_endpoint(venue: ContractVenue) -> ReadEndpoint:
    """The actual segment's present open-interest row, public weight1."""
    host = _host_of(venue)
    return USD_M_TRADE_OPEN_INTEREST if host is HostKind.FUTURES else COIN_M_TRADE_OPEN_INTEREST
'''
write(relative, text)

relative = "src/trader/adapters/binance/parse_market_rest.py"
text = once(source(relative), 'from trader_domain.venues import require_binance_segment\n',
            'from trader_domain.venues import require_binance_segment\n'
            'from trader_domain.trade_display import TradeOpenInterest, TradeTicker24h, TradeVolumeUnit\n')
text += '''

def _trade_ticker24h(venue: ContractVenue, raw: object) -> TradeTicker24h:
    where = "trade_tickers_24h"
    row = as_object(raw, where)
    opened, closed = _field_integer(row, "openTime", where), _field_integer(row, "closeTime", where)
    if closed < opened:
        raise ParseFailure(where, "reversed_window")
    coin_m = venue is ContractVenue.COIN_M
    return TradeTicker24h(
        symbol=_field_text(row, "symbol", where), venue=venue, event_ms=None,
        price_change=_field_decimal(row, "priceChange", where, signed=True),
        price_change_percent=_field_decimal(row, "priceChangePercent", where, signed=True),
        weighted_average_price=_field_decimal(row, "weightedAvgPrice", where),
        last_price=_field_decimal(row, "lastPrice", where),
        last_quantity=_field_decimal(row, "lastQty", where),
        open_price=_field_decimal(row, "openPrice", where),
        high_price=_field_decimal(row, "highPrice", where),
        low_price=_field_decimal(row, "lowPrice", where),
        volume=_field_decimal(row, "volume", where),
        counter_volume=_field_decimal(row, "baseVolume" if coin_m else "quoteVolume", where),
        volume_unit=TradeVolumeUnit.CONTRACT_BASE if coin_m else TradeVolumeUnit.BASE_QUOTE,
        open_time_ms=opened, close_time_ms=closed,
        first_trade_id=_field_integer(row, "firstId", where),
        last_trade_id=_field_integer(row, "lastId", where),
        trade_count=_field_integer(row, "count", where),
        pair=_field_text(row, "pair", where) if coin_m else None,
        venue_tag=2 if coin_m else 1,
    )


def parse_trade_tickers_24h(
    venue: ContractVenue, body: object
) -> Parsed[tuple[TradeTicker24h, ...]]:
    """Actual all-symbol response; count unusable/duplicate rows without inventing replacements."""
    require_binance_segment(venue)
    ticks: list[TradeTicker24h] = []
    seen: set[str] = set()
    rejections = _Rejections()
    for index, raw in enumerate(as_array(body, "trade_tickers_24h")):
        try:
            tick = _trade_ticker24h(venue, raw)
        except ParseFailure as failure:
            rejections.note(_row_name(raw, index), failure)
            continue
        if tick.symbol in seen:
            rejections.note(tick.symbol, ParseFailure("trade_tickers_24h", "duplicate_symbol"))
            continue
        seen.add(tick.symbol)
        ticks.append(tick)
    if not ticks:
        raise ParseFailure("trade_tickers_24h", "none_parsed")
    return rejections.result(tuple(ticks))


def parse_trade_open_interest(
    venue: ContractVenue, body: object, *, symbol: str
) -> TradeOpenInterest:
    """A symbol-correlated real current quantity, preserving segment units."""
    require_binance_segment(venue)
    where = "trade_open_interest"
    row = as_object(body, where)
    named = _field_text(row, "symbol", where)
    if named != symbol:
        raise ParseFailure(where, "unexpected_symbol")
    return TradeOpenInterest(
        symbol=named, venue=venue, exchange_ms=_field_integer(row, "time", where),
        quantity=_field_decimal(row, "openInterest", where),
    )
'''
write(relative, text)

relative = "src/trader/adapters/binance/market_client.py"
text = source(relative)
text = once(text, '    premium_index_endpoint,\n',
            '    premium_index_endpoint,\n    trade_ticker24h_endpoint,\n'
            '    trade_open_interest_endpoint,\n')
text = once(text, '    parse_trading_schedule,\n',
            '    parse_trading_schedule,\n    parse_trade_tickers_24h,\n'
            '    parse_trade_open_interest,\n')
text = once(text, 'from trader_domain.usdm_funding_history import (\n',
            'from trader_domain.trade_display import Ticker24hPageRead, OpenInterestRead\n'
            'from trader_domain.usdm_funding_history import (\n')
methods = '''    async def fetch_trade_tickers_24h(self, *, venue: ContractVenue) -> Ticker24hPageRead:
        """One actual all-symbol public seed through the existing shared ReadClient/budget."""
        endpoint = self._local("trade_tickers_24h", lambda: trade_ticker24h_endpoint(venue))
        observed = await self._get_observed(endpoint, ())
        ticks = self._rows(endpoint, lambda: parse_trade_tickers_24h(venue, observed.payload))
        return Ticker24hPageRead(
            venue=venue, ticks=ticks, body_available_mono_ns=observed.body_available_mono_ns
        )

    async def fetch_trade_open_interest(
        self, *, venue: ContractVenue, symbol: str
    ) -> OpenInterestRead:
        """One bounded selected-symbol public read with the original body receipt."""
        endpoint = self._local("trade_open_interest", lambda: trade_open_interest_endpoint(venue))
        name = self._local(endpoint.name, lambda: _checked_symbol(symbol))
        observed = await self._get_observed(endpoint, ((SYMBOL_PARAM, name),))
        interest = self._whole(
            endpoint, lambda: parse_trade_open_interest(venue, observed.payload, symbol=name)
        )
        return OpenInterestRead(
            interest=interest, body_available_mono_ns=observed.body_available_mono_ns
        )

'''
text = once(text, '    async def fetch_usdm_quote_statistics_24h_observed(\n',
            methods + '    async def fetch_usdm_quote_statistics_24h_observed(\n')
write(relative, text)
