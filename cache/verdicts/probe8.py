from tests.unit.exchange_core.support import AS_OF_NS, make_book, make_instrument, SYNTHETIC_TIME_MS
from trader.adapters.base.interface import ReadDiagnostics
from trader.sys.preflight import checks
from trader.sys.preflight.facts import PublicFacts
from trader_domain.exchange_models import ExchangeInfo

btc = make_instrument(symbol="BTCUSDT")
eth = make_instrument(symbol="ETHUSDT", pair="ETHUSDT", base_asset="ETH")
info = ExchangeInfo(server_time_ms=SYNTHETIC_TIME_MS, symbols=(btc, eth), as_of_utc_ns=AS_OF_NS)
# no exchange time; ETH has no row (WARN-class) AND an unlisted delivery-dated row exists (UNKNOWN-class)
f = PublicFacts(server_time_ms=None, offset=None, exchange_info=info,
                book_tickers=make_book("BTCUSDT", "XYZUSDT_260925"), diagnostics=ReadDiagnostics())
r = checks.check_ping_info(f)
print(r.status.value, "|", r.observed)
print(r.detail)
