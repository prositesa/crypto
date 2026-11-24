"""CACHE-only direct test updates for the two newly supported actual public streams."""

import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = Path(r"C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO")
BASE = "6b09955d0baa8c5b7ca8f21f6a10afcd3f44bc5b"
PATHS = [
    "tests/unit/binance_market/test_parse_stream.py",
    "tests/unit/binance_market/test_parse_stream_rejections.py",
    "tests/unit/binance_market/test_stream_names.py",
    "tests/unit/domain/test_market_ports.py",
]
pins = []
sources = {}
for relative in PATHS:
    data = subprocess.check_output(["git", "show", BASE + ":" + relative], cwd=REPO)
    target = ROOT / "test-pins" / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    pins.append({"path": relative, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)})
    sources[relative] = data.decode("utf-8")
(ROOT / "direct-test-pins-v1.json").write_text(
    json.dumps({"source": BASE, "pins": pins}, indent=2) + "\n", encoding="utf-8"
)


def once(text: str, old: str, new: str) -> str:
    if text.count(old) != 1:
        raise ValueError(old)
    return text.replace(old, new)


def write(relative: str, text: str) -> None:
    target = ROOT / "prototype" / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8", newline="\n")


relative = PATHS[0]
text = sources[relative]
text = once(text, 'from trader_domain.market_models import (\n',
            'from trader_domain.trade_display import AggregateTradeEvent\nfrom trader_domain.market_models import (\n')
text = once(text, '        ("unknown_agg_trade_usdm", "btcusdt@aggTrade", "aggTrade"),\n', '')
text = once(text, '        ("unknown_agg_trade_coinm", "btcusd_perp@aggTrade", "aggTrade"),\n', '')
text += '''

@pytest.mark.parametrize(
    ("sample_id", "symbol"),
    [("unknown_agg_trade_usdm", "BTCUSDT"), ("unknown_agg_trade_coinm", "BTCUSD_PERP")],
)
def test_captured_aggregate_print_is_now_a_readonly_display_input(sample_id: str, symbol: str) -> None:
    event = decode(sample_id)
    assert isinstance(event, AggregateTradeEvent)
    assert event.trade.symbol == symbol
    assert event.trade.aggregate_id >= 0
    assert event.trade.price > 0
    assert event.trade.quantity > 0
'''
write(relative, text)

relative = PATHS[1]
text = once(sources[relative], '("btcusdt@aggTrade", "btcusdt@depth5@500ms", "BTCUSDT@bookTicker", "btcusdt@x")',
            '("btcusdt@depth5@500ms", "BTCUSDT@bookTicker", "btcusdt@x")')
write(relative, text)

relative = PATHS[2]
text = sources[relative]
if text.count('        "btcusdt@aggTrade",\n') != 2:
    raise ValueError("actual two old unknown-template controls changed")
text = text.replace('        "btcusdt@aggTrade",\n', '')
text = once(text, '        "!bookTicker": StreamKind.ALL_BOOK_TICKERS,\n',
            '        "!bookTicker": StreamKind.ALL_BOOK_TICKERS,\n'
            '        "!ticker@arr": StreamKind.ALL_TICKERS,\n'
            '        "btcusdt@aggTrade": StreamKind.AGGREGATE_TRADE,\n')
text = once(text, '    StreamKind.ALL_MARK_PRICES: StreamRoute.MARKET,\n',
            '    StreamKind.ALL_MARK_PRICES: StreamRoute.MARKET,\n'
            '    StreamKind.ALL_TICKERS: StreamRoute.MARKET,\n'
            '    StreamKind.AGGREGATE_TRADE: StreamRoute.MARKET,\n')
text = once(text, '        assert datetime.date.fromisoformat(rule.verified_on) == day\n',
            '        expected_day = (datetime.date(2026, 11, 24) if rule.kind in {\n'
            '            StreamKind.ALL_TICKERS, StreamKind.AGGREGATE_TRADE\n'
            '        } else day)\n'
            '        assert datetime.date.fromisoformat(rule.verified_on) == expected_day\n')
text += '''

def test_readonly_display_names_plan_on_existing_market_route() -> None:
    ticker = CATALOG.build_all_tickers()
    trade = CATALOG.build_aggregate_trade("BTCUSDT")
    assert ticker == "!ticker@arr"
    assert trade == "btcusdt@aggTrade"
    assert CATALOG.plan_frames((ticker, trade)) == ((ticker, trade),)
    for host in StreamHost:
        assert CATALOG.route_for(host, StreamKind.ALL_TICKERS) is StreamRoute.MARKET
        assert CATALOG.route_for(host, StreamKind.AGGREGATE_TRADE) is StreamRoute.MARKET
'''
write(relative, text)

relative = PATHS[3]
text = once(sources[relative], '    def build_all_book_tickers(self) -> str:\n        return "!bookTicker"\n',
            '    def build_all_book_tickers(self) -> str:\n        return "!bookTicker"\n\n'
            '    def build_all_tickers(self) -> str:\n        return "!ticker@arr"\n\n'
            '    def build_aggregate_trade(self, symbol: str) -> str:\n'
            '        return f"{symbol.lower()}@aggTrade"\n')
write(relative, text)

relative = "tests/unit/binance_market/test_trade_display_gap.py"
text = (ROOT / "baseline-tests" / relative).read_text(encoding="utf-8")
text = text.replace('"symbol,venue_tag",', '("symbol", "venue_tag"),')
write(relative, text)
