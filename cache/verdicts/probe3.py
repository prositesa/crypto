from tests.unit.exchange_core.support import (
    AS_OF_NS, SYNTHETIC_TIME_MS, make_book, make_instrument, make_book_ticker,
)
from trader.adapters.base.interface import ReadDiagnostics, UnknownValue
from trader.sys.preflight import checks
from trader.sys.preflight.facts import PublicFacts
from trader_domain.exchange_models import ExchangeInfo, BookTickers

def info(*specs):
    return ExchangeInfo(server_time_ms=SYNTHETIC_TIME_MS, symbols=tuple(specs), as_of_utc_ns=AS_OF_NS)

def pf(i, b, *, t=SYNTHETIC_TIME_MS, diag=None):
    return PublicFacts(server_time_ms=t, offset=None, exchange_info=i, book_tickers=b, diagnostics=diag or ReadDiagnostics())

def show(name, facts):
    r = checks.check_ping_info(facts)
    print(f"{name:46s} {r.status.value:8s} | {r.observed[:110]}")

btc = make_instrument(symbol="BTCUSDT")
eth = make_instrument(symbol="ETHUSDT", pair="ETHUSDT", base_asset="ETH")
settling = make_instrument(symbol="OLDUSDT", pair="OLDUSDT", base_asset="OLD", status="SETTLING")
halt = make_instrument(symbol="HALTUSDT", pair="HALTUSDT", base_asset="HALT", status="TRADING_HALT")
unk = make_instrument(symbol="WEIRDUSDT", pair="WEIRDUSDT", base_asset="WEIRD", status="WHATEVER")
break_ = make_instrument(symbol="BRKUSDT", pair="BRKUSDT", base_asset="BRK", status="BREAK")

show("normal", pf(info(btc, eth), make_book("BTCUSDT","ETHUSDT")))
show("ZERO TRADING (all SETTLING), tiny book", pf(info(settling), make_book("OLDUSDT")))
show("ZERO TRADING, book rows only 1 listed", pf(info(settling), make_book("OLDUSDT")))
show("all status UNKNOWN (new enum), book has row", pf(info(unk), make_book("WEIRDUSDT")))
show("TRADING_HALT w/ row", pf(info(btc, halt), make_book("BTCUSDT","HALTUSDT")))
show("TRADING w/o row", pf(info(btc, eth), make_book("BTCUSDT")))
show("row not listed", pf(info(btc), make_book("BTCUSDT","NEWUSDT")))
show("expired delivery row", pf(info(btc), make_book("BTCUSDT","BTCUSDT_260925")))
show("future delivery unlisted row", pf(info(btc), make_book("BTCUSDT","BTCUSDT_261225")))
show("expired row, no exchange time", pf(info(btc), make_book("BTCUSDT","BTCUSDT_260925"), t=None))
show("normal, no exchange time", pf(info(btc), make_book("BTCUSDT"), t=None))
show("delivery date == today (unlisted)", pf(info(btc), make_book("BTCUSDT","BTCUSDT_261009"), t=1791590400000))
# book has exactly the 1 row, listing has 1000 TRADING
many = [make_instrument(symbol=f"A{i}USDT", pair=f"A{i}USDT", base_asset=f"A{i}") for i in range(300)]
show("300 TRADING, book has only 1", pf(info(*many), make_book("A0USDT")))
show("fake: skipped hides unlisted row", pf(info(btc), make_book("BTCUSDT","GHOSTUSDT"), diag=ReadDiagnostics(skipped_symbols=("GHOSTUSDT",))))
# 'quiet'
show("book old 11 min", pf(info(btc), make_book("BTCUSDT", time_ms=SYNTHETIC_TIME_MS-11*60000)))
# row time in future / far
show("book time far future", pf(info(btc), make_book("BTCUSDT", time_ms=SYNTHETIC_TIME_MS+10**9)))
# very old book (a stale copy of book!) - e.g. 3 days
r = checks.check_ping_info(pf(info(btc, eth), make_book("BTCUSDT","ETHUSDT", time_ms=SYNTHETIC_TIME_MS-3*86400*1000)))
print("stale book 3 days:", r.status.value, "|", r.detail[:200])
