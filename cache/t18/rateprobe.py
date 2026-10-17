import sys
sys.path.insert(0, ".")
from tests.integration.marketdata.matrix import clean_run, verdict_input
from trader_domain.market_quality import InputKind
r = clean_run("weekend", 30000)
for sec in (5000, 9000, 15000, 25000, 29000):
    for sym in ("NVDAUSDT", "BTCUSD_PERP", "ETHUSDT", "NAVERUSDT"):
        v = r.trace.symbols[sec][sym]
        item = verdict_input(v, InputKind.BOOK_TOP)
        print(sec, sym, item.state.value, dict(item.evidence))
