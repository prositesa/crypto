import sys
from decimal import Decimal
sys.path.insert(0, ".")
from tests.unit.domain.market_support import book_top, make_record, mark_tick
from tests.unit.domain.quality_support import NOW, POLICY as P, S
from trader_domain.market_quality import VerdictHysteresis, evaluate_price
rec = make_record()
tick = mark_tick(mark=Decimal("10000.0"), index=Decimal("10000.0"))
cases = {
  "empty bid side + ask 12000 (band)": book_top(bid=Decimal(0), bid_qty=Decimal(0), ask=Decimal("12000.0"), ask_qty=Decimal(1)),
  "bid>ask both far from mark": book_top(bid=Decimal("12000.1"), ask=Decimal("12000.0"), bid_qty=Decimal(1), ask_qty=Decimal(1)),
  "bid>ask near the mark (no deviation)": book_top(bid=Decimal("10000.1"), ask=Decimal("10000.0"), bid_qty=Decimal(1), ask_qty=Decimal(1)),
}
for name, top in cases.items():
    raw = evaluate_price(rec, top, tick, P)
    h = VerdictHysteresis(P)
    shown = [h.apply("s", raw, NOW + i * S).state.value for i in range(5)]
    print(f"{name}: raw {raw.state.value} hold {raw.enter_hold_ms} {[r.name for r in raw.reasons]} -> shown over 5 s {shown}")
