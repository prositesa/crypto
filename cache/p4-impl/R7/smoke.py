from decimal import Decimal
from tests.unit.risk.book_support import *
from trader_domain.exchange_models import MarginType
from tests.unit.risk.book_support import CLUSTERS
from trader_domain.risk_book import *
specs = [coin_spec(c) for c in ("BTC","ETH","SOL","AVAX","XRP")]
inputs = book_inputs(specs, positions=[held(s) for s in specs[:4]])
terms = make_terms()
print(CLUSTERS)
rows = book_exposures(inputs, terms)
for r in rows: print(r.kind, r.symbol, r.notional, r.delta, r.risk, r.stress, r.margin, r.cluster)
scope = RiskScope.of_venue(inputs.accounts[0].venue_id)
e = equity_for_sizing(inputs, scope, terms)
m = book_metrics(scope=scope, equity=e, exposures=rows)
print(e, m.gross, m.net, m.open_risk, m.clusters, m.position_count)
cand = cap_candidate(inputs, specs[4], terms, side=LONG, order_kind=__import__("trader_domain.risk_intent", fromlist=["OrderKind"]).OrderKind.LIMIT, entry_price=Decimal(100), unit_loss=Decimal(5), margin_type=MarginType.ISOLATED, leverage=5)
for h in cap_headroom(m, cand, LIMITS, base_equity=e): print(h)
print(tightest(cap_headroom(m, cand, LIMITS, base_equity=e)))
