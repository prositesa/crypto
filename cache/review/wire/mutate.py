"""Wire-fact mutations on the WORK COPY only (never the real tree)."""

import os
import pathlib
import subprocess
import sys

W = pathlib.Path("C:/Users/NSDAA/CRYPTO/.cache/review/wire/work")
PY = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe"
TESTS = [
    "tests/unit/binance_market",
    "tests/unit/domain/test_contract_family.py",
    "tests/unit/domain/test_market_models.py",
    "tests/unit/domain/test_market_ports.py",
    "tests/unit/domain/test_candles.py",
    "tests/unit/domain/test_candles_properties.py",
]
P = "src/trader/adapters/binance/parse_stream.py"
S = "src/trader/adapters/binance/stream_names.py"
C = "src/trader_domain/contract_family.py"
K = "src/trader_domain/candles.py"
MUTS = [
    ("book B/A qty swapped", P, 'bid_qty=_price(data, "B"),\n        ask=_price(data, "a"),\n        ask_qty=_price(data, "A"),', 'bid_qty=_price(data, "A"),\n        ask=_price(data, "a"),\n        ask_qty=_price(data, "B"),'),
    ("mark P<->i swapped", P, 'index=_price(data, "i"),', 'index=_price(data, "P"),'),
    ("mark estimated_settle from i", P, 'estimated_settle=_optional_price(data, "P"),', 'estimated_settle=_optional_price(data, "i"),'),
    ("mark E<->T swapped", P, 'next_funding_ms=_int(data, "T"),\n        event_ms=_int(data, "E"),', 'next_funding_ms=_int(data, "E"),\n        event_ms=_int(data, "T"),'),
    ("kline V<->Q swapped", P, 'taker_buy_volume=_price(body, "V"),\n        taker_buy_quote_volume=_price(body, "Q"),', 'taker_buy_volume=_price(body, "Q"),\n        taker_buy_quote_volume=_price(body, "V"),'),
    ("kline v<->q swapped", P, 'volume=_price(body, "v"),\n        quote_volume=_price(body, "q"),', 'volume=_price(body, "q"),\n        quote_volume=_price(body, "v"),'),
    ("kline n from L", P, 'trades=_int(body, "n"),', 'trades=_int(body, "L"),'),
    ("depth bids/asks swapped", P, 'bids=_levels(data.get("b"), "b"),\n        asks=_levels(data.get("a"), "a"),', 'bids=_levels(data.get("a"), "a"),\n        asks=_levels(data.get("b"), "b"),'),
    ("depth first_id from pu", P, 'first_id=_int(data, "U"),', 'first_id=_int(data, "pu"),'),
    ("session t<->T swapped", P, 'start_ms=_int(data, "t"),\n        end_ms=_int(data, "T"),', 'start_ms=_int(data, "T"),\n        end_ms=_int(data, "t"),'),
    ("session KR<->HK group", P, '"KR_EquityUpdate": SessionGroup.KR_EQUITY,\n        "HK_EquityUpdate": SessionGroup.HK_EQUITY,', '"KR_EquityUpdate": SessionGroup.HK_EQUITY,\n        "HK_EquityUpdate": SessionGroup.KR_EQUITY,'),
    ("book venue_tag dropped", P, 'venue_tag=_optional_tag(data),\n    )\n\n\ndef _book_event', 'venue_tag=None,\n    )\n\n\ndef _book_event'),
    ("depth venue_tag dropped", P, 'pair=_optional_text(data, "ps"),\n        venue_tag=_optional_tag(data),\n    )\n\n\ndef _mark_tick', 'pair=_optional_text(data, "ps"),\n        venue_tag=None,\n    )\n\n\ndef _mark_tick'),
    ("mark funding rate unsigned", P, 'funding_rate=_optional_price(data, "r", signed=True),', 'funding_rate=_optional_price(data, "r"),'),
    ("closed flag inverted", P, "closed=closed,\n        event_ms", "closed=not closed,\n        event_ms"),
    ("route: session on PUBLIC", S, "StreamKind.TRADING_SESSION,\n        StreamRoute.MARKET,", "StreamKind.TRADING_SESSION,\n        StreamRoute.PUBLIC,"),
    ("route: kline on PUBLIC", S, "StreamKind.KLINE,\n        StreamRoute.MARKET,", "StreamKind.KLINE,\n        StreamRoute.PUBLIC,"),
    ("route: depth on MARKET", S, "StreamKind.DEPTH,\n        StreamRoute.PUBLIC,", "StreamKind.DEPTH,\n        StreamRoute.MARKET,"),
    ("route: !markPrice@arr on PUBLIC", S, "StreamKind.ALL_MARK_PRICES,\n        StreamRoute.MARKET,", "StreamKind.ALL_MARK_PRICES,\n        StreamRoute.PUBLIC,"),
    ("canary dstream/market -> depth", S, "(StreamHost.DSTREAM, StreamRoute.MARKET): CanaryRule(\n            StreamKind.MARK_PRICE,", "(StreamHost.DSTREAM, StreamRoute.MARKET): CanaryRule(\n            StreamKind.DEPTH,"),
    ("canary fstream/public -> per-symbol bookTicker", S, "(StreamHost.FSTREAM, StreamRoute.PUBLIC): CanaryRule(\n            StreamKind.ALL_BOOK_TICKERS,", "(StreamHost.FSTREAM, StreamRoute.PUBLIC): CanaryRule(\n            StreamKind.BOOK_TICKER,"),
    ("depth 250 gets @250ms", S, '{100: "@100ms", 250: "", 500: "@500ms"}', '{100: "@100ms", 250: "@250ms", 500: "@500ms"}'),
    ("mark 3 gets @3s", S, '{1: "@1s", 3: ""}', '{1: "@1s", 3: "@3s"}'),
    ("900 -> 1000 streams", S, "MAX_STREAMS_PER_CONNECTION: Final = 900", "MAX_STREAMS_PER_CONNECTION: Final = 1000"),
    ("ascii_lower -> str.lower", S, "return text.translate(_ASCII_LOWER)", "return text.lower()"),
    ("coin_value truncation -> half-up", C, "return quotient.quantize(COIN_VALUE_QUANTUM, rounding=ROUND_DOWN, context=_ARITHMETIC)", "return quotient.quantize(COIN_VALUE_QUANTUM, rounding=ROUND_HALF_UP, context=_ARITHMETIC)"),
    ("COIN-M notional ignores contract size", C, "return _ARITHMETIC.multiply(qty, self.contract_size)", "return _ARITHMETIC.multiply(price, qty)"),
    ("COIN-M inverse flag false", C, "return self.venue is ContractVenue.COIN_M", "return False"),
    ("PREMARKET -> EQUITY schedule group", C, "UnderlyingKind.EQUITY: SessionGroup.EQUITY,", "UnderlyingKind.EQUITY: SessionGroup.EQUITY,\n        UnderlyingKind.PREMARKET: SessionGroup.EQUITY,"),
    ("INDEX not a crypto underlying", C, "_CRYPTO_UNDERLYINGS: Final = frozenset({UnderlyingKind.COIN, UnderlyingKind.INDEX})", "_CRYPTO_UNDERLYINGS: Final = frozenset({UnderlyingKind.COIN})"),
    ("kline weight boundary 99 -> 100", K, "_KLINE_WEIGHT_TIERS: Final = ((99, 1), (499, 2), (1_000, 5))", "_KLINE_WEIGHT_TIERS: Final = ((100, 1), (499, 2), (1_000, 5))"),
    ("kline weight boundary 499 -> 500", K, "_KLINE_WEIGHT_TIERS: Final = ((99, 1), (499, 2), (1_000, 5))", "_KLINE_WEIGHT_TIERS: Final = ((99, 1), (500, 2), (1_000, 5))"),
    ("PAGE_LIMIT 500", K, "PAGE_LIMIT: Final = 499", "PAGE_LIMIT: Final = 500"),
    ("closed test < instead of <=", K, ' <= _require_int(\n        "exchange_now_ms", exchange_now_ms\n    ) - _require_int("uncertainty_ms", uncertainty_ms)', ' < _require_int(\n        "exchange_now_ms", exchange_now_ms\n    ) - _require_int("uncertainty_ms", uncertainty_ms)'),
    ("1d bucket shifted by 3 h", K, "return moment - moment % length", "return moment - (moment + 10_800_000) % length"),
    ("universe scope adds 15m", K, "HistoryScope.UNIVERSE: (Timeframe.H1, Timeframe.H4, Timeframe.D1),", "HistoryScope.UNIVERSE: (Timeframe.M15, Timeframe.H1, Timeframe.H4, Timeframe.D1),"),
    ("newest page ends at the forming bar", K, "newest_end[timeframe] = bar_close_ms(newest, timeframe)", "newest_end[timeframe] = bar_close_ms(newest + timeframe.milliseconds, timeframe)"),
]


def main() -> None:
    only = sys.argv[1:]
    results = []
    for i, (name, rel, old, new) in enumerate(MUTS):
        if only and str(i) not in only:
            continue
        path = W / rel
        orig = path.read_text(encoding="utf-8")
        if old not in orig:
            results.append((i, name, "NOT-APPLIED", ""))
            print(i, name, "NOT APPLIED", flush=True)
            continue
        path.write_text(orig.replace(old, new, 1), encoding="utf-8")
        try:
            env = dict(os.environ, PYTHONPATH=str(W / "src"), PYTHONDONTWRITEBYTECODE="1")
            r = subprocess.run(
                [PY, "-m", "pytest", *TESTS, "-p", "no:cacheprovider", "-q", "-x", "--no-header"],
                cwd=W, env=env, capture_output=True, text=True, encoding="utf-8", timeout=300, check=False,
            )
            tail = r.stdout.strip().splitlines()
            verdict = "KILLED" if r.returncode != 0 else "SURVIVED"
            failing = next((line for line in tail if line.startswith(("FAILED", "ERROR"))), "")
            results.append((i, name, verdict, failing[:150]))
            print(i, name, verdict, failing[:150], flush=True)
        finally:
            path.write_text(orig, encoding="utf-8")
    print()
    print("SURVIVORS / NOT APPLIED:", [(i, n, v) for i, n, v, _ in results if v != "KILLED"])


main()
