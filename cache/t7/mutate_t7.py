"""Throw-away mutation check for task T7: break the source on purpose, see that a test notices."""

import pathlib
import subprocess
import sys

ROOT = pathlib.Path("C:/Users/NSDAA/CRYPTO")
NAMES = "src/trader/adapters/binance/stream_names.py"
PARSE = "src/trader/adapters/binance/parse_stream.py"
PY = str(ROOT / ".venv/Scripts/python.exe")

MUTATIONS = [
    # ---- stream_names.py
    ("lower() on non-ASCII letters", NAMES,
     [("    return text.translate(_ASCII_LOWER)", "    return text.lower()")]),
    ("'@250ms' emitted for the default depth speed", NAMES,
     [('MappingProxyType({100: "@100ms", 250: "", 500: "@500ms"})', 'MappingProxyType({100: "@100ms", 250: "@250ms", 500: "@500ms"})')]),
    ("'@3s' emitted for the default mark price speed", NAMES,
     [('MappingProxyType({1: "@1s", 3: ""})', 'MappingProxyType({1: "@1s", 3: "@3s"})')]),
    ("kline '1s' accepted", NAMES,
     [('        frame = parse_timeframe(interval)\n',
       '        if interval == "1s":\n            return f"{_checked_symbol(symbol)}@{_KLINE}1s"\n        frame = parse_timeframe(interval)\n')]),
    ("symbol kept in upper case", NAMES,
     [("    return ascii_lower(symbol)\n\n\ndef _suffix", "    return symbol\n\n\ndef _suffix")]),
    ("tradingSession routed to PUBLIC", NAMES,
     [("        StreamKind.TRADING_SESSION,\n        StreamRoute.MARKET,", "        StreamKind.TRADING_SESSION,\n        StreamRoute.PUBLIC,")]),
    ("depth routed to MARKET", NAMES,
     [("        StreamKind.DEPTH,\n        StreamRoute.PUBLIC,", "        StreamKind.DEPTH,\n        StreamRoute.MARKET,")]),
    ("soft cap 900 -> 901", NAMES,
     [("MAX_STREAMS_PER_CONNECTION: Final = 900", "MAX_STREAMS_PER_CONNECTION: Final = 901")]),
    ("plan allows a name twice", NAMES,
     [('        if len(set(items)) != len(items):\n            raise ValueError("a stream name appears twice in one plan")\n', "")]),
    ("plan accepts any text as a name", NAMES,
     [("        if not all(_usable_name(name) and kind_of(name) is not None for name in items):", "        if False:")]),
    ("frames of 51 names", NAMES,
     [("range(0, len(items), MAX_PARAMS_PER_FRAME)", "range(0, len(items), MAX_PARAMS_PER_FRAME + 1)"),
      ("items[start : start + MAX_PARAMS_PER_FRAME]", "items[start : start + MAX_PARAMS_PER_FRAME + 1]")]),
    ("dstream PUBLIC canary is the mark price", NAMES,
     [("(StreamHost.DSTREAM, StreamRoute.PUBLIC): CanaryRule(\n            StreamKind.DEPTH,", "(StreamHost.DSTREAM, StreamRoute.PUBLIC): CanaryRule(\n            StreamKind.MARK_PRICE,")]),
    ("canary ignores the mark price speed", NAMES,
     [("            return self.build_all_mark_prices(mark_speed_s)", "            return self.build_all_mark_prices(1)")]),
    ("route_for accepts text for host and kind", NAMES,
     [('        _require_member(host, StreamHost, "host")\n        _require_member(kind, StreamKind, "kind")\n', "")]),
    ("kind_of accepts an upper-case symbol", NAMES,
     [("    if symbol != ascii_lower(symbol):\n        return None\n", "")]),
    ("a bool is a mark price speed", NAMES,
     [("    if type(speed) is not int or speed not in table:", "    if speed not in table:")]),
    ("symbol may hold '@' and '/'", NAMES,
     [('_SYMBOL: Final = re.compile(r"\\w+")', '_SYMBOL: Final = re.compile(r".+")')]),
    # ---- parse_stream.py
    ("mark price single object treated as an array", PARSE,
     [("ticks=(_mark_tick(data),), is_array=False)", "ticks=(_mark_tick(data),), is_array=True)")]),
    ("envelope required for control replies", PARSE,
     [("        if has_reply:\n            return self._control_reply(document, text)", "        if has_reply and has_stream:\n            return self._control_reply(document, text)")]),
    ("bool accepted as int", PARSE,
     [("    if type(value) is not int or not 0 <= value <= MAX_INT64:\n        _reject(f\"{key} is not an integer in range\")",
       "    if not isinstance(value, int) or not 0 <= value <= MAX_INT64:\n        _reject(f\"{key} is not an integer in range\")")]),
    ("NaN accepted in JSON", PARSE,
     [("json.loads(text, parse_constant=_refuse_constant)", "json.loads(text)")]),
    ("NaN accepted as a number text", PARSE,
     [('_PLAIN_NUMBER: Final = re.compile(r"[0-9]+(?:\\.[0-9]+)?")', '_PLAIN_NUMBER: Final = re.compile(r"[0-9]+(?:\\.[0-9]+)?|NaN")')]),
    ("E and T swapped for the mark price", PARSE,
     [('        next_funding_ms=_int(data, "T"),\n        event_ms=_int(data, "E"),', '        next_funding_ms=_int(data, "E"),\n        event_ms=_int(data, "T"),')]),
    ("error reply treated as success", PARSE,
     [("                    kind=ControlReplyKind.ERROR,", "                    kind=ControlReplyKind.ACK,")]),
    ("unreadable error member treated as no error", PARSE,
     [('            if "error" in document:\n                code, message', '            if "error" in document and isinstance(document["error"], dict):\n                code, message')]),
    ("qty 0.000 rejected", PARSE,
     [("        found.append((_decimal(pair[0], name), _decimal(pair[1], name)))",
       "        quantity = _decimal(pair[1], name)\n        if quantity == 0:\n            _reject(f\"{name} holds a zero quantity\")\n        found.append((_decimal(pair[0], name), quantity))")]),
    ("symbol versus stream check removed", PARSE,
     [("        if kind in PER_SYMBOL_KINDS:\n            _check_symbol_matches_stream(stream, data)", "        if False:\n            _check_symbol_matches_stream(stream, data)")]),
    ("event type versus stream check removed", PARSE,
     [("        if event_type != _EVENT_OF_KIND.get(kind) or handler is None:", "        if handler is None:")]),
    ("bare data frame gets the unrecognised reason", PARSE,
     [('        if "e" in document:\n            return _malformed(None, REASON_NO_ENVELOPE, text)\n', "")]),
    ("rejected share '>' -> '>='", PARSE,
     [("        if rejected > self._max_rejected_fraction * len(items):", "        if rejected >= self._max_rejected_fraction * len(items):")]),
    ("sample cap removed", PARSE,
     [("                if len(samples) < MAX_SAMPLES:", "                if True:")]),
    ("depth bids and asks swapped", PARSE,
     [('        bids=_levels(data.get("b"), "b"),\n        asks=_levels(data.get("a"), "a"),', '        bids=_levels(data.get("a"), "a"),\n        asks=_levels(data.get("b"), "b"),')]),
    ("depth U and pu swapped", PARSE,
     [('        first_id=_int(data, "U"),\n        last_id=_int(data, "u"),\n        prev_id=_int(data, "pu"),', '        first_id=_int(data, "pu"),\n        last_id=_int(data, "u"),\n        prev_id=_int(data, "U"),')]),
    ("kline closed flag always true", PARSE,
     [("        closed=closed,\n", "        closed=True,\n")]),
    ("venue tag required", PARSE,
     [('    if "st" not in obj:\n        return None', '    if False:\n        return None')]),
    ("stream gating removed (any stream decodes by event type)", PARSE,
     [("        if kind is None:\n            return UnknownEvent(stream=stream, event_type=_event_label(event_type))\n        if type(event_type) is not str:",
       "        if type(event_type) is not str:")]),
    ("reply id accepts a bool", PARSE,
     [("    if type(value) is int and 0 <= value <= MAX_INT64:\n        return value", "    if isinstance(value, int) and 0 <= value <= MAX_INT64:\n        return value")]),
    ("malformed sample not shortened", PARSE,
     [("sample=safe_sample(text))", "sample=text)")]),
    ("number exponent bound removed", PARSE,
     [("        or abs(number.adjusted()) > DECIMAL_MAX_EXPONENT\n    ):\n        _reject(f\"{name} is out of range\")", "    ):\n        _reject(f\"{name} is out of range\")")]),
    ("fast number path up to 64 characters", PARSE,
     [("FAST_DECIMAL_CHARS: Final = 30", "FAST_DECIMAL_CHARS: Final = 64")]),
    ("array on a per-symbol stream accepted as unknown", PARSE,
     [("        if kind is not StreamKind.ALL_MARK_PRICES:\n            _reject(REASON_ARRAY_SHAPE)", "        if False:\n            _reject(REASON_ARRAY_SHAPE)")]),
]

selected = sys.argv[1:]
survivors = []
for label, name, edits in MUTATIONS:
    if selected and not any(item in label for item in selected):
        continue
    path = ROOT / name
    original = path.read_bytes().decode("utf-8")
    mutated = original
    missing = False
    for old, new in edits:
        if mutated.count(old) != 1:
            print(f"SKIP (pattern count {mutated.count(old)}) {label}: {old[:60]!r}")
            missing = True
            break
        mutated = mutated.replace(old, new, 1)
    if missing:
        survivors.append(label + " [pattern]")
        continue
    path.write_bytes(mutated.encode("utf-8"))
    try:
        result = subprocess.run(
            [PY, "-m", "pytest", "tests/unit/binance_market", "-x", "-q", "--tb=no", "-rf",
             "-p", "no:cacheprovider"],
            cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=600, check=False,
        )
    finally:
        path.write_bytes(original.encode("utf-8"))
    failed = [line for line in result.stdout.splitlines() if line.startswith("FAILED ")]
    errors = [line for line in result.stdout.splitlines() if line.startswith("ERROR ")]
    if failed:
        print(f"KILLED   {label}\n         {failed[0][:230]}")
    elif errors:
        print(f"KILLED(error) {label}\n         {errors[0][:230]}")
    else:
        print(f"SURVIVED {label}")
        survivors.append(label)
print("SURVIVORS:", survivors)
