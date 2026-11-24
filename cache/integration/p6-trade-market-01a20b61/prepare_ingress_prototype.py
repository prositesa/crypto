"""Build CACHE-only ingress changes against the pinned P5 source, without importing it."""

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
        raise ValueError(f"Expected exactly one source anchor: {old[:70]}")
    return content.replace(old, new)


relative = "src/trader_domain/market_models.py"
text = once(source(relative), '    KLINE = "KLINE"\n',
            '    KLINE = "KLINE"\n    ALL_TICKERS = "ALL_TICKERS"\n'
            '    AGGREGATE_TRADE = "AGGREGATE_TRADE"\n')
write(relative, text)

relative = "src/trader_domain/market_ports.py"
text = once(source(relative), 'from trader_domain.stream_seam import MAX_PARAM_CHARS, StreamRoute\n',
            'from trader_domain.stream_seam import MAX_PARAM_CHARS, StreamRoute\n'
            'from trader_domain.trade_display import AggregateTradeEvent, Ticker24hEvents\n')
text = once(text, '    | SessionEvent\n', '    | SessionEvent\n    | Ticker24hEvents\n'
            '    | AggregateTradeEvent\n')
text = once(text, '    def build_depth(self, symbol: str, speed_ms: int) -> str:\n',
            '    def build_all_tickers(self) -> str:\n'
            '        """``!ticker@arr``, merged UM/CM rolling 24h statistics."""\n        ...\n\n'
            '    def build_aggregate_trade(self, symbol: str) -> str:\n'
            '        """``<symbol>@aggTrade``, selected-symbol aggregate prints."""\n        ...\n\n'
            '    def build_depth(self, symbol: str, speed_ms: int) -> str:\n')
text = text.replace('(aggTrade, forceOrder, ...)', '(forceOrder, ...)')
write(relative, text)

relative = "src/trader/adapters/binance/stream_names.py"
text = once(source(relative), '_ALL_BOOK: Final = "!bookTicker"\n',
            '_ALL_BOOK: Final = "!bookTicker"\n_ALL_TICKERS: Final = "!ticker@arr"\n'
            '_AGGREGATE_TRADE: Final = "aggTrade"\n')
text = once(text, 'ROUTE_RULES: Final = (\n',
            'ROUTE_RULES: Final = (\n'
            '    RouteRule(StreamKind.ALL_TICKERS, StreamRoute.MARKET, "2026-11-24",\n'
            '              "Official Binance merged UM+CM !ticker@arr on fstream/market/stream"),\n'
            '    RouteRule(StreamKind.AGGREGATE_TRADE, StreamRoute.MARKET, "2026-11-24",\n'
            '              "Official Binance selected symbol aggTrade on market route"),\n')
text = once(text, 'found: dict[str, StreamKind] = {_BOOK: StreamKind.BOOK_TICKER}',
            'found: dict[str, StreamKind] = {\n        _BOOK: StreamKind.BOOK_TICKER,\n'
            '        _AGGREGATE_TRADE: StreamKind.AGGREGATE_TRADE,\n    }')
text = once(text, '        _ALL_BOOK: StreamKind.ALL_BOOK_TICKERS,\n',
            '        _ALL_BOOK: StreamKind.ALL_BOOK_TICKERS,\n'
            '        _ALL_TICKERS: StreamKind.ALL_TICKERS,\n')
text = once(text, '{StreamKind.BOOK_TICKER, StreamKind.DEPTH, StreamKind.MARK_PRICE, StreamKind.KLINE}',
            '{StreamKind.BOOK_TICKER, StreamKind.DEPTH, StreamKind.MARK_PRICE, StreamKind.KLINE,\n'
            '     StreamKind.AGGREGATE_TRADE}')
text = once(text, '    def build_depth(self, symbol: str, speed_ms: int) -> str:\n',
            '    def build_all_tickers(self) -> str:\n'
            '        """``!ticker@arr`` on the existing MARKET route."""\n'
            '        return _ALL_TICKERS\n\n'
            '    def build_aggregate_trade(self, symbol: str) -> str:\n'
            '        """``<symbol>@aggTrade`` for an actually selected symbol."""\n'
            '        return f"{_checked_symbol(symbol)}@{_AGGREGATE_TRADE}"\n\n'
            '    def build_depth(self, symbol: str, speed_ms: int) -> str:\n')
text = text.replace('``aggTrade`` and every name', 'every name')
write(relative, text)

relative = "src/trader/adapters/binance/parse_stream.py"
text = once(source(relative), 'from trader_domain.stream_seam import MAX_PARAM_CHARS\n',
            'from trader_domain.stream_seam import MAX_PARAM_CHARS\n'
            'from trader_domain.trade_display import (\n    AggregateTrade, AggregateTradeEvent,\n'
            '    Ticker24hEvents, Ticker24hTick,\n)\n')
text = once(text, '_KLINE_EVENT: Final = "kline"\n',
            '_KLINE_EVENT: Final = "kline"\n_TICKER_EVENT: Final = "24hrTicker"\n'
            '_AGGREGATE_EVENT: Final = "aggTrade"\n')
text = once(text, '        StreamKind.KLINE: _KLINE_EVENT,\n',
            '        StreamKind.KLINE: _KLINE_EVENT,\n'
            '        StreamKind.ALL_TICKERS: _TICKER_EVENT,\n'
            '        StreamKind.AGGREGATE_TRADE: _AGGREGATE_EVENT,\n')
functions = '''def _ticker_tick(data: Mapping[str, object]) -> Ticker24hTick:
    opened, closed = _int(data, "O"), _int(data, "C")
    if closed < opened:
        _reject("24h window closes before it opens")
    return Ticker24hTick(
        symbol=_text(data, "s"), event_ms=_int(data, "E"),
        price_change=_price(data, "p", signed=True),
        price_change_percent=_price(data, "P", signed=True),
        weighted_average_price=_price(data, "w"), last_price=_price(data, "c"),
        last_quantity=_price(data, "Q"), open_price=_price(data, "o"),
        high_price=_price(data, "h"), low_price=_price(data, "l"),
        volume=_price(data, "v"), counter_volume=_price(data, "q"),
        open_time_ms=opened, close_time_ms=closed,
        first_trade_id=_int(data, "F"), last_trade_id=_int(data, "L"),
        trade_count=_int(data, "n"), pair=_optional_text(data, "ps"),
        venue_tag=_optional_tag(data),
    )


def _aggregate_event(stream: str, data: Mapping[str, object]) -> DecodedFrame:
    maker = data.get("m")
    if type(maker) is not bool:
        _reject("m is not a bool")
    first, last = _int(data, "f"), _int(data, "l")
    if last < first:
        _reject("aggregate trade ids are reversed")
    trade = AggregateTrade(
        symbol=_text(data, "s"), event_ms=_int(data, "E"), trade_ms=_int(data, "T"),
        aggregate_id=_int(data, "a"), price=_price(data, "p"), quantity=_price(data, "q"),
        first_trade_id=first, last_trade_id=last, buyer_maker=maker,
        normal_quantity=_optional_price(data, "nq"), venue_tag=_optional_tag(data),
    )
    return AggregateTradeEvent(stream=stream, trade=trade)


'''
text = once(text, 'def _session_event(stream: str, data: Mapping[str, object]) -> DecodedFrame:\n',
            functions + 'def _session_event(stream: str, data: Mapping[str, object]) -> DecodedFrame:\n')
text = once(text, '        _KLINE_EVENT: _kline_event,\n',
            '        _KLINE_EVENT: _kline_event,\n        _AGGREGATE_EVENT: _aggregate_event,\n')
text = once(text, '        if kind is StreamKind.TRADING_SESSION:\n',
            '        if kind is StreamKind.ALL_TICKERS:\n'
            '            _reject("all-market ticker payload is not an array")\n'
            '        if kind is StreamKind.TRADING_SESSION:\n')
text = once(text, '        if kind is not StreamKind.ALL_MARK_PRICES:\n',
            '        if kind is StreamKind.ALL_TICKERS:\n'
            '            return self._ticker_array(stream, items, text)\n'
            '        if kind is not StreamKind.ALL_MARK_PRICES:\n')
text += '''

    def _ticker_array(self, stream: str, items: list[object], text: str) -> DecodedFrame:
        ticks: list[Ticker24hTick] = []
        seen: set[str] = set()
        samples: list[str] = []
        rejected = 0
        for element in items:
            try:
                if not isinstance(element, dict) or element.get("e") != _TICKER_EVENT:
                    _reject("row is not a rolling 24h ticker")
                tick = _ticker_tick(element)
                if tick.symbol in seen:
                    _reject("duplicate ticker symbol")
                seen.add(tick.symbol)
                ticks.append(tick)
            except ValueError as problem:
                rejected += 1
                if len(samples) < MAX_SAMPLES:
                    samples.append(safe_sample(f"{problem}: {_row_label(element)}"))
        if rejected > self._max_rejected_fraction * len(items):
            return _malformed(stream, REASON_TOO_MANY_REJECTED, text)
        return Ticker24hEvents(stream=stream, ticks=tuple(ticks),
                              rejected=rejected, samples=tuple(samples))
'''
text = text.replace('(``aggTrade``, ``forceOrder``,', '(``forceOrder``,')
write(relative, text)
