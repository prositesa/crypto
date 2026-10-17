"""T7 mutants: stream_names.py and parse_stream.py."""

NAMES = "src/trader/adapters/binance/stream_names.py"
PARSE = "src/trader/adapters/binance/parse_stream.py"
TESTS = [
    "tests/unit/binance_market/test_stream_names.py",
    "tests/unit/binance_market/test_parse_stream.py",
    "tests/unit/binance_market/test_parse_stream_rejections.py",
]


def n(mid, old, new, what, nth=None):
    return {"id": mid, "area": "T7", "file": NAMES, "old": old, "new": new, "what": what, "tests": TESTS, "nth": nth}


def p(mid, old, new, what, nth=None):
    return {"id": mid, "area": "T7", "file": PARSE, "old": old, "new": new, "what": what, "tests": TESTS, "nth": nth}


MUTANTS = [
    n("S01", "MAX_STREAMS_PER_CONNECTION: Final = 900", "MAX_STREAMS_PER_CONNECTION: Final = 1000", "stream cap 1000"),
    n("S02", "if len(items) > MAX_STREAMS_PER_CONNECTION:", "if len(items) >= MAX_STREAMS_PER_CONNECTION:", "stream cap off by one"),
    n("S03", "{100: \"@100ms\", 250: \"\", 500: \"@500ms\"}", "{100: \"@100ms\", 250: \"@250ms\", 500: \"@500ms\"}", "depth 250 gets a silent suffix"),
    n("S04", "MappingProxyType({1: \"@1s\", 3: \"\"})", "MappingProxyType({1: \"@1s\", 3: \"@3s\"})", "mark 3s gets a silent suffix"),
    n("S05", "        StreamKind.DEPTH,\n        StreamRoute.PUBLIC,", "        StreamKind.DEPTH,\n        StreamRoute.MARKET,", "depth on the market route"),
    n("S06", "        StreamKind.MARK_PRICE,\n        StreamRoute.MARKET,", "        StreamKind.MARK_PRICE,\n        StreamRoute.PUBLIC,", "mark price on the public route"),
    n("S07", "        StreamKind.KLINE,\n        StreamRoute.MARKET,", "        StreamKind.KLINE,\n        StreamRoute.PUBLIC,", "kline on the public route"),
    n("S08", "        StreamKind.TRADING_SESSION,\n        StreamRoute.MARKET,", "        StreamKind.TRADING_SESSION,\n        StreamRoute.PUBLIC,", "tradingSession on the public route"),
    n("S09", "        StreamKind.BOOK_TICKER,\n        StreamRoute.PUBLIC,", "        StreamKind.BOOK_TICKER,\n        StreamRoute.MARKET,", "bookTicker on the market route"),
    n("S10", "return self.build_depth(_required(reference_symbol), depth_speed_ms)", "return self.build_depth(_required(reference_symbol), mark_speed_s)", "dstream public canary uses the mark speed"),
    n("S11", "        if len(set(items)) != len(items):\n            raise ValueError(\"a stream name appears twice in one plan\")", "        if False:\n            raise ValueError(\"a stream name appears twice in one plan\")", "plan accepts a repeated name"),
    n("S12", "if not all(_usable_name(name) and kind_of(name) is not None for name in items):", "if not all(_usable_name(name) for name in items):", "plan accepts a name no template builds"),
    n("S13", "for start in range(0, len(items), MAX_PARAMS_PER_FRAME)", "for start in range(0, len(items), MAX_PARAMS_PER_FRAME - 1)", "plan frames overlap"),
    n("S14", "    if symbol != ascii_lower(symbol):\n        return None", "    if False:\n        return None", "kind_of accepts upper-case symbols"),
    n("S15", "and 0 < len(name) <= MAX_PARAM_CHARS\n        and name.isprintable()", "and 0 < len(name) < MAX_PARAM_CHARS\n        and name.isprintable()", "usable name length off by one"),
    n("S16", "len(symbol) > SYMBOL_MAX_LENGTH or not _SYMBOL.fullmatch(symbol):\n        raise ValueError(\"not a symbol that can name a stream\")", "len(symbol) >= SYMBOL_MAX_LENGTH or not _SYMBOL.fullmatch(symbol):\n        raise ValueError(\"not a symbol that can name a stream\")", "symbol length off by one"),
    n("S17", "return text.translate(_ASCII_LOWER)", "return text.lower()", "ascii_lower uses str.lower"),
    n("S18", "if type(speed) is not int or speed not in table:", "if not isinstance(speed, int) or speed not in table:", "a bool is a speed"),
    n("S19", "_SYMBOL: Final = re.compile(r\"\\w+\")", "_SYMBOL: Final = re.compile(r\"[A-Za-z0-9_]+\")", "symbols limited to ASCII"),
    n("S20", "return isinstance(names, list | tuple)", "return isinstance(names, list | tuple | str)", "plan accepts a bare string"),
    n("S21", "    if not separator or not _SYMBOL.fullmatch(symbol) or len(symbol) > SYMBOL_MAX_LENGTH:\n        return None", "    if not separator or not _SYMBOL.fullmatch(symbol):\n        return None", "kind_of: symbol length not bounded"),
    n("S22", "        if rule.kind is StreamKind.ALL_MARK_PRICES:\n            return self.build_all_mark_prices(mark_speed_s)", "        if rule.kind is StreamKind.ALL_MARK_PRICES:\n            return self.build_all_mark_prices(depth_speed_ms)", "fstream market canary uses the depth speed"),
    n("S23", "\"!markPrice@arr\"", "\"!markPrice@arr@1s\"", "all-mark base name has the speed baked in"),
    n("S24", "_KLINE: Final = \"kline_\"", "_KLINE: Final = \"kline\"", "kline prefix"),
    p("P01", "    if type(value) is not int or not 0 <= value <= MAX_INT64:\n        _reject(f\"{key} is not an integer in range\")", "    if not isinstance(value, int) or not 0 <= value <= MAX_INT64:\n        _reject(f\"{key} is not an integer in range\")", "_int accepts a bool"),
    p("P02", "    if type(value) is not int or not 0 <= value <= MAX_INT64:\n        _reject(f\"{key} is not an integer in range\")", "    if type(value) is not int or not 0 < value <= MAX_INT64:\n        _reject(f\"{key} is not an integer in range\")", "_int refuses zero (delivery T 0)"),
    p("P03", "    if type(value) is not int or not 0 <= value <= MAX_INT64:\n        _reject(f\"{key} is not an integer in range\")", "    if type(value) is not int or not 0 <= value < MAX_INT64:\n        _reject(f\"{key} is not an integer in range\")", "_int int64 boundary"),
    p("P04", "len(value) > MAX_DECIMAL_CHARS:", "len(value) >= MAX_DECIMAL_CHARS:", "decimal text length off by one"),
    p("P05", "if len(value) <= FAST_DECIMAL_CHARS and plain.fullmatch(value) is not None:", "if len(value) <= 90 and plain.fullmatch(value) is not None:", "fast path skips the range check for long numbers"),
    p("P06", "plain = _PLAIN_SIGNED_NUMBER if signed else _PLAIN_NUMBER", "plain = _PLAIN_SIGNED_NUMBER", "fast path accepts a sign everywhere"),
    p("P07", "_NUMBER: Final = re.compile(r\"[0-9]+(?:\\.[0-9]+)?(?:[eE][+-]?[0-9]{1,2})?\")", "_NUMBER: Final = re.compile(r\"[0-9]+(?:\\.[0-9]+)?(?:[eE][+-]?[0-9]{1,3})?\")", "exponent of 3 digits accepted"),
    p("P08", "or len(pair) != _LEVEL_FIELDS:", "or len(pair) < _LEVEL_FIELDS:", "a three-element level accepted"),
    p("P09", "prev_id=_int(data, \"pu\"),", "prev_id=_int(data, \"U\"),", "depth prev_id read from U"),
    p("P10", "next_funding_ms=_int(data, \"T\"),", "next_funding_ms=_int(data, \"E\"),", "next funding read from E"),
    p("P11", "funding_rate=_optional_price(data, \"r\", signed=True),", "funding_rate=_optional_price(data, \"r\"),", "a negative funding rate is refused"),
    p("P12", "        tx_ms=_int(data, \"T\"),\n        source=DataSource.STREAM,\n        venue_tag=_optional_tag(data),\n    )\n\n\ndef _book_event", "        tx_ms=_int(data, \"E\"),\n        source=DataSource.STREAM,\n        venue_tag=_optional_tag(data),\n    )\n\n\ndef _book_event", "book tx time read from E"),
    p("P13", "    if not stream.endswith(f\"@kline_{frame.value}\"):\n        _reject(\"the interval does not match the stream\")", "    if False:\n        _reject(\"the interval does not match the stream\")", "kline interval vs stream not checked"),
    p("P14", "    if \"s\" in body and body[\"s\"] != symbol:\n        _reject(\"k.s is not the symbol of the event\")", "    if False:\n        _reject(\"k.s is not the symbol of the event\")", "k.s vs s not checked"),
    p("P15", "    if type(closed) is not bool:\n        _reject(\"x is not a bool\")", "    if closed is None:\n        _reject(\"x is not a bool\")", "x may be an int"),
    p("P16", "        return _malformed(None, REASON_AMBIGUOUS, text)", "        return self._control_reply(document, text)", "ambiguous frame treated as reply"),
    p("P17", "            if \"error\" in document:\n                code, message", "            if \"error\" in document and \"result\" not in document:\n                code, message", "error next to result is no longer an error"),
    p("P18", "        return UNREADABLE_ERROR_CODE, \"\"\n    code = error.get(\"code\")", "        return 0, \"\"\n    code = error.get(\"code\")", "unreadable error code is 0"),
    p("P19", "    if type(value) is int and 0 <= value <= MAX_INT64:\n        return value", "    if isinstance(value, int) and 0 <= value <= MAX_INT64:\n        return value", "reply id accepts a bool"),
    p("P20", "        if event_type != _EVENT_OF_KIND.get(kind) or handler is None:", "        if handler is None:", "event type vs stream kind not checked"),
    p("P21", "        if kind in PER_SYMBOL_KINDS:\n            _check_symbol_matches_stream(stream, data)", "        if False:\n            _check_symbol_matches_stream(stream, data)", "symbol vs stream not checked"),
    p("P22", "        if kind is not StreamKind.ALL_MARK_PRICES:\n            _reject(REASON_ARRAY_SHAPE)", "        if False:\n            _reject(REASON_ARRAY_SHAPE)", "arrays accepted on any known stream"),
    p("P23", "if rejected > self._max_rejected_fraction * len(items):", "if rejected >= self._max_rejected_fraction * len(items):", "rejected fraction boundary"),
    p("P24", "if len(samples) < MAX_SAMPLES:", "if len(samples) <= MAX_SAMPLES:", "one sample too many kept"),
    p("P25", "if not 0.0 < max_rejected_fraction < 1.0:", "if not 0.0 < max_rejected_fraction <= 1.0:", "fraction 1.0 accepted"),
    p("P26", "        and 0 < len(stream) <= MAX_PARAM_CHARS\n        and stream.isprintable()", "        and 0 < len(stream) < MAX_PARAM_CHARS\n        and stream.isprintable()", "stream name length off by one"),
    p("P27", "type(name) is str and 0 < len(name) <= MAX_PARAM_CHARS for name in result", "type(name) is str for name in result", "listing names unbounded"),
    p("P28", "            if result is None:\n                return ControlReply(kind=ControlReplyKind.ACK, request_id=request_id)", "            if not result:\n                return ControlReply(kind=ControlReplyKind.ACK, request_id=request_id)", "empty listing is an ACK"),
    p("P29", "            if event_type not in _SESSION_GROUPS:\n                return UnknownEvent(stream=stream, event_type=_event_label(event_type))", "            if False:\n                return UnknownEvent(stream=stream, event_type=_event_label(event_type))", "unknown session group is not tolerated"),
    p("P30", "    if \"st\" not in obj:\n        return None", "    if True:\n        return None", "venue tag never read"),
    p("P31", "json.loads(text, parse_constant=_refuse_constant)", "json.loads(text)", "NaN accepted by the JSON layer"),
    p("P32", "    if type(document) is not dict:\n        return _malformed(None, REASON_NOT_OBJECT, text)", "    if type(document) not in (dict, list):\n        return _malformed(None, REASON_NOT_OBJECT, text)", "a JSON array frame is not malformed"),
    p("P33", "    if type(value) is not str:\n        _reject(f\"{key} is not text\")\n    return value\n\n\ndef _optional_tag", "    if value is None:\n        _reject(f\"{key} is not text\")\n    return value  # type: ignore[return-value]\n\n\ndef _optional_tag", "optional text may be a number"),
    p("P34", "if not isinstance(element, dict) or element.get(\"e\") != _MARK_EVENT:", "if not isinstance(element, dict):", "array row of another event type accepted"),
    p("P35", "    if type(symbol) is not str or ascii_lower(symbol) != stream.partition(\"@\")[0]:", "    if type(symbol) is not str:", "symbol comparison dropped"),
    p("P36", "bids=_levels(data.get(\"b\"), \"b\"),\n        asks=_levels(data.get(\"a\"), \"a\"),", "bids=_levels(data.get(\"a\"), \"a\"),\n        asks=_levels(data.get(\"b\"), \"b\"),", "bids and asks swapped"),
    p("P37", "        mark=_price(data, \"p\"),\n        index=_price(data, \"i\"),", "        mark=_price(data, \"i\"),\n        index=_price(data, \"p\"),", "mark and index swapped"),
    p("P38", "            if isinstance(data, list):\n                return self._array(name, data, text)", "            if isinstance(data, list):\n                return self._mark_array(name, data, text)", "arrays always read as mark arrays"),
    p("P39", "        bid=_price(data, \"b\"),\n        bid_qty=_price(data, \"B\"),\n        ask=_price(data, \"a\"),\n        ask_qty=_price(data, \"A\"),", "        bid=_price(data, \"a\"),\n        bid_qty=_price(data, \"A\"),\n        ask=_price(data, \"b\"),\n        ask_qty=_price(data, \"B\"),", "bookTicker sides swapped"),
    p("P40", "open_time_ms=_int(body, \"t\"),\n        close_time_ms=_int(body, \"T\"),", "open_time_ms=_int(body, \"T\"),\n        close_time_ms=_int(body, \"t\"),", "kline open/close swapped"),
]

MUTANTS += [
    p("P41", "    if key not in obj:\n        return None\n    return _decimal(obj[key], key, signed=signed)", "    if key not in obj or not isinstance(obj[key], str):\n        return None\n    return _decimal(obj[key], key, signed=signed)", "a wrongly typed optional number is treated as absent"),
    p("P42", "    if \"st\" not in obj:\n        return None\n    return _int(obj, \"st\")", "    if type(obj.get(\"st\")) is not int:\n        return None\n    return _int(obj, \"st\")", "a wrongly typed venue tag is treated as absent"),
    p("P43", "safe_sample(message) if type(message) is str else \"\"", "message if type(message) is str else \"\"", "error message kept unbounded"),
    p("P44", "    return MalformedFrame(stream=stream, reason=safe_sample(reason), sample=safe_sample(text))", "    return MalformedFrame(stream=stream, reason=safe_sample(reason), sample=text)", "malformed sample kept unbounded"),
    p("P45", "    except (ValueError, RecursionError):\n        return _malformed(None, REASON_NOT_JSON, text)", "    except ValueError:\n        return _malformed(None, REASON_NOT_JSON, text)", "deep nesting raises out of decode"),
    p("P46", "        start_ms=_int(data, \"t\"),\n        end_ms=_int(data, \"T\"),", "        start_ms=_int(data, \"T\"),\n        end_ms=_int(data, \"t\"),", "session start and end swapped"),
    p("P47", "MAX_REJECTED_FRACTION: Final = 0.5", "MAX_REJECTED_FRACTION: Final = 0.9", "default rejected fraction 0.9"),
    p("P48", "        symbol=_text(data, \"s\"),\n        bid=_price(data, \"b\"),", "        symbol=_text(data, \"s\"),\n        bid=_price(data, \"b\"),", "noop-guard"),
    n("S25", "{StreamKind.BOOK_TICKER, StreamKind.DEPTH, StreamKind.MARK_PRICE, StreamKind.KLINE}", "{StreamKind.BOOK_TICKER, StreamKind.DEPTH, StreamKind.MARK_PRICE}", "kline events skip the symbol check"),
    p("P49", "        source=DataSource.STREAM,\n        venue_tag=_optional_tag(data),\n    )\n\n\ndef _book_event", "        source=DataSource.REST,\n        venue_tag=_optional_tag(data),\n    )\n\n\ndef _book_event", "book top source REST"),
    p("P50", "    if kind is None:\n            return UnknownEvent(stream=stream, event_type=_event_label(event_type))", "    if kind is None:\n            _reject(REASON_NO_EVENT_TYPE)", "unknown stream is malformed"),
]
MUTANTS = [x for x in MUTANTS if x["id"] != "P48"]
