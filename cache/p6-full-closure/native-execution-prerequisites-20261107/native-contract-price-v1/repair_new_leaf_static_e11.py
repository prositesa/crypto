from __future__ import annotations

import ast
from pathlib import Path
import textwrap

W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-contract-price')

def replace(path: str, old: str, new: str) -> None:
    p = W / path
    text = p.read_text(encoding='utf-8')
    if text.count(old) != 1:
        raise ValueError((path, old[:90], text.count(old)))
    text = text.replace(old, new, 1)
    ast.parse(text)
    p.write_text(text, encoding='utf-8', newline='')

source = 'src/trader/admin/ctl/market_source.py'
replace(source, 'methods = tuple((name, vars(BinanceMarketSource)[name]) for name in source_names)', 'methods = tuple((name, cast(FunctionType, vars(BinanceMarketSource)[name])) for name in source_names)')
replace(source, '(name, globals()[name], globals()[name].__code__)', '(name, cast(FunctionType, globals()[name]), cast(FunctionType, globals()[name]).__code__)')
replace(source, 'if storage[kind] is not None:\n            raw = storage[kind].__get__(value, kind)', 'descriptor = storage[kind]\n        if descriptor is not None:\n            raw = descriptor.__get__(value, kind)')
replace(source, 'candles = hub_fields.get("_candle_store")\n        candle_fields', 'candles = hub_fields.get("_candle_store")\n        if type(candles) is not CandleStore:\n            raise ValueError("PAPER_CONTRACT_ORIGINAL_SOURCE_REQUIRED")\n        candle_fields')

path = W / 'src/trader/sys/service/paper_contract_prices.py'
text = path.read_text(encoding='utf-8')
tree = ast.parse(text)
kind = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'NativePaperContractPrices')
node = next(n for n in kind.body if isinstance(n, ast.FunctionDef) and n.name == 'latest')
assert node.end_lineno is not None
replacement = textwrap.indent(textwrap.dedent('''
def latest(self, key: InstrumentKey) -> PaperContractPrint | None:
    for name, operation, code, namespace in _READER_FUNCTIONS:
        if namespace.get(name) is not operation or operation.__code__ is not code or operation.__globals__ is not namespace:
            raise PaperContractPriceUnavailableError("PAPER_CONTRACT_ORIGINAL_OWNER_REQUIRED")
    origin = _require(self)
    if type(key) is not InstrumentKey:
        raise PaperContractPriceUnavailableError("PAPER_CONTRACT_EXACT_KEY_REQUIRED")
    context = _current(origin)
    read, code, namespace = _CONTRACT_CANDLE_PUBLISHED_ROLE
    if read.__code__ is not code or read.__globals__ is not namespace:
        raise PaperContractPriceUnavailableError("PAPER_CONTRACT_ORIGINAL_CANDLE_REQUIRED")
    witness = read(context.candles, key.symbol)
    if witness is None:
        return None
    price = witness[0]
    if not _price_scope(context.repository["_root"].market, key, price):
        return None
    final = _current(origin)
    if not _price_scope(final.repository["_root"].market, key, price) or read(final.candles, key.symbol) is not witness:
        return None
    return PaperContractPrint(key=key, price=price.price, event_ms=price.event_ms, received_mono_ns=price.received_mono_ns)
''').strip(), '    ')
lines = text.splitlines(keepends=True)
text = ''.join(lines[:node.lineno-1]) + replacement + '\n' + ''.join(lines[node.end_lineno:])
helper = textwrap.dedent('''
def _price_scope(market: _OwnedMarket | None, key: InstrumentKey, price: OwnedContractPrice) -> bool:
    if market is None or market.observations.series_source is not MarketSeriesSource.NATIVE or price.key != key or price.connection is None or price.generation is None:
        return False
    row = market.observations.series.get((key, Timeframe.M1))
    connection = market.observations.connections.get(price.connection)
    instrument = market.observations.instruments.get(key)
    if row is None or row.contract_price is not price or instrument is None or connection is None or connection.generation != price.generation or connection.facts.phase is not LinkPhase.LIVE:
        return False
    scopes = (
        (_SourceFamily.CANDLE_BINDING, ("SOURCE",)),
        (_SourceFamily.CANDLE_BINDING, ("HANDLER",)),
        (_SourceFamily.SERIES, (key.symbol, "CONTRACT_PRICE")),
        (_SourceFamily.INSTRUMENT, (key.symbol,)),
        (_SourceFamily.CONNECTION, (price.connection,)),
    )
    return not any(_blocked(market, family, scope) for family, scope in scopes)


''')
marker = 'class NativePaperContractPrices:'
assert text.count(marker) == 1
text = text.replace(marker, helper + marker, 1)
text = text.replace('# ruff: noqa: SLF001 -- Finite original Source/Hub/native PAPER clock joins.\n\n', '', 1)
text = text.replace('from typing import TYPE_CHECKING', 'from typing import TYPE_CHECKING, cast', 1)
text = text.replace('from trader.marketdata.candle_store import _CONTRACT_CANDLE_ROLES', 'from trader.marketdata.candle_store import _CONTRACT_CANDLE_PUBLISHED_ROLE', 1)
text = text.replace('from trader.sys.service.paper_clock import NativePaperClockBundle\n', '', 1)
text = text.replace('    from trader.admin.ctl.market_source import _ContractSourceContext', '    from trader.admin.ctl.market_source import _ContractSourceContext\n    from trader.risk.market_source import _OwnedMarket\n    from trader.sys.service.paper_clock import NativePaperClockBundle\n    from trader_domain.market_source import OwnedContractPrice', 1)
text = text.replace('    return operation(source)', '    return cast("_ContractSourceContext", operation(source))', 1)
text = text.replace('context.repository, values["_clock"]', 'context.repository, cast("SystemClock", values["_clock"])', 1)
text = text.replace('("_context", "_blocked", "_current", "_owner_class", "_require")', '("_context", "_blocked", "_price_scope", "_current", "_owner_class", "_require")', 1)
ast.parse(text)
path.write_text(text, encoding='utf-8', newline='')
print('New leaf static-only typing/readability preparation complete; no imports/native or old algorithm movement.')
