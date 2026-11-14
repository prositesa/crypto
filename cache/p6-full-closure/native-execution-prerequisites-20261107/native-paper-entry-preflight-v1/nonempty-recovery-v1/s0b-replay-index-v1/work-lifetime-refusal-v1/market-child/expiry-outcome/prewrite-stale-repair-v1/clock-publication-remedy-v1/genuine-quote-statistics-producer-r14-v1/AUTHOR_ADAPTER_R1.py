from pathlib import Path
import json,hashlib
E=Path(__file__).parent
logical='src/trader/adapters/binance/market_endpoints.py';t=(E/'adapter-original'/logical).read_text(encoding='utf-8')
row='''USD_M_QUOTE_STATISTICS_24H: Final = _row(
    "usdm_quote_statistics_24h",
    "/fapi/v1/ticker/24hr",
    host=HostKind.FUTURES,
    weight=1,
    weight_without_symbol=40,
    source=(
        "Binance USD-M 24hr Ticker Price Change Statistics, official DOC 2026-11-14: "
        "https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/"
        "rest-api/24hr-Ticker-Price-Change-Statistics; single symbol1/all symbols40"
    ),
)


'''
needle='MARKET_ENDPOINTS: Final = MappingProxyType(';assert t.count(needle)==1;t=t.replace(needle,row+needle,1)
t=t.replace('            USD_M_FUNDING_HISTORY,\n','            USD_M_FUNDING_HISTORY,\n            USD_M_QUOTE_STATISTICS_24H,\n',1)
t=t.replace('    "USD_M_FUNDING_HISTORY",\n','    "USD_M_FUNDING_HISTORY",\n    "USD_M_QUOTE_STATISTICS_24H",\n',1)
(E/'adapter-candidate'/logical).write_text(t,encoding='utf-8',newline='\n')
logical='src/trader/adapters/binance/parse_market_rest.py';t=(E/'adapter-original'/logical).read_text(encoding='utf-8')
t=t.replace('    TradingSchedule,\n','    TradingSchedule,\n    UsdMQuoteStatistics24h,\n',1)
t+='''

def parse_usdm_quote_statistics_24h(body: object, *, symbol: str) -> UsdMQuoteStatistics24h:
    """One requested USD-M rolling-window object, with original exchange times only."""
    where = "usdm_quote_statistics_24h"
    if type(body) is not dict or any(type(key) is not str for key in body):
        raise ParseFailure(where, "expected native object and text keys")
    row = cast("dict[str, object]", body)
    requested = _text(symbol, where + ".requested_symbol")
    named = _field_text(row, "symbol", where)
    if named != requested:
        raise ParseFailure(where + ".symbol", "is_not_the_requested_symbol")
    try:
        return UsdMQuoteStatistics24h(
            symbol=named,
            venue=ContractVenue.USD_M,
            quote_volume=_field_decimal(row, "quoteVolume", where),
            last_price=_field_decimal(row, "lastPrice", where),
            open_ms=_field_integer(row, "openTime", where),
            close_ms=_field_integer(row, "closeTime", where),
        )
    except ValueError:
        raise ParseFailure(where, "invalid_statistics") from None
'''
(E/'adapter-candidate'/logical).write_text(t,encoding='utf-8',newline='\n')
print(json.dumps({'status':'ADAPTER_WIP_ENDPOINT_PARSER_ONLY_CLOCK_CUSTODY_METHOD_AND_CONTROLS_PENDING','files':{p:hashlib.sha256((E/'adapter-candidate'/p).read_bytes()).hexdigest()for p in('src/trader/adapters/binance/market_endpoints.py','src/trader/adapters/binance/parse_market_rest.py')}},indent=2))
