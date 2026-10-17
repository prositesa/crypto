from tests.unit.exchange_core.support import AS_OF_NS, make_book, make_instrument, SYNTHETIC_TIME_MS
from trader.adapters.base.interface import ReadDiagnostics
from trader.sys.preflight import checks
from trader.sys.preflight.facts import PublicFacts
from trader_domain.exchange_models import ExchangeInfo
from trader_domain.clock import utc_datetime_from_ns

for ms in (10**11, 10**13, 10**14, 10**15, 10**16, 10**17, 10**18, 2**63-1):
    try:
        d = utc_datetime_from_ns(ms * 1_000_000)
        print(ms, "ok", d.year)
    except Exception as e:
        print(ms, type(e).__name__, str(e)[:60])

info = ExchangeInfo(server_time_ms=SYNTHETIC_TIME_MS, symbols=(make_instrument(),), as_of_utc_ns=AS_OF_NS)
for ms in (10**15, 10**16, 10**17, 10**18, 2**63-1, 2**70):
    f = PublicFacts(server_time_ms=ms, offset=None, exchange_info=info, book_tickers=make_book("BTCUSDT"), diagnostics=ReadDiagnostics())
    try:
        r = checks.check_ping_info(f)
        print("server_time", ms, r.status.value)
    except Exception as e:
        print("server_time", ms, "RAISES", type(e).__name__, str(e)[:80])
