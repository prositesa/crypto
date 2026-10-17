import sys
sys.path.insert(0, "C:/Users/NSDAA/CRYPTO"); sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/src")
from tests.unit.ctl.market_support import make_wiring, run_market_ctl

wiring = make_wiring(candles=False, sessions=True)
log = []
def on_beat(rig, beat):
    d = rig.hub.diagnostics()
    links = {l.connection_id: l.phase.value for l in d.links}
    books = [(b.symbol, b.state.value, b.building, b.buffered_events) for b in d.books]
    log.append((beat, rig.hub.view.verdict("BTCUSDT").state.value if rig.hub.watched else None, links.get("fstream/public"), books))
wiring.on_beat = on_beat
result = run_market_ctl(["market", "book", "BTCUSDT", "--seconds", "14"], wiring)
for row in log:
    print(row)
