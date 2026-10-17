"""H4 boundary flips, part 2: candles (MD-13, MD-41), percent band (MD-22), listing age (MD-16)."""
from decimal import Decimal
from tests.unit.domain.market_support import book_top, make_record, mark_tick
from tests.unit.domain.quality_support import NOW, POLICY as P, S, MS, series_facts, bar_open_ms
from trader_domain.candles import Timeframe
from trader_domain.market_quality import (
    BarLookup, DataState, evaluate_candles, evaluate_price, evaluate_admission, Admission,
)

Q = 900_000
latest = bar_open_ms()          # newest closed 15m bar held
nxt_close = latest + 2 * Q - 1  # close of the bar after it
due = nxt_close + P.max_age_bar_close_ms

def candles(exch_ms, **kw):
    s = [series_facts(**kw)] + [series_facts(timeframe=tf, latest_closed_open_ms=10**13) for tf in ()]
    v = evaluate_candles(s, exch_ms, P, NOW, critical=(Timeframe.M15,))
    return f"{v.state.value}:{','.join(r.name for r in v.reasons)}"

print("MD-13 due (bar_close 8000)  ", candles(due - 1), "|", candles(due), "|", candles(due + 1))
dl = due + P.backfill_deadline_s * 1000
print("MD-13 deadline (30 s)       ", candles(dl - 1), "|", candles(dl), "|", candles(dl + 1))
hole = P.backfill_deadline_s * S
print("MD-41 hole (30 s)           ", *(candles(due - 10, hole_since_mono_ns=NOW - h) for h in (hole - 1, hole, hole + 1)))

rec = make_record()
mk = Decimal("100000.0")
def band(price):
    t = book_top(bid=price - Decimal("0.1"), ask=price)
    v = evaluate_price(rec, t, mark_tick(mark=mk, index=price), P)
    return f"{v.state.value}:{','.join(r.name for r in v.reasons)}:hold={v.enter_hold_ms}"
up = mk * rec.percent_price_up
print("MD-22 band up (1.05 x mark) ", band(up - Decimal('0.1')), "|", band(up), "|", band(up + Decimal('0.1')))

mx = 3 * 300 * S
print("MD-16 listing 3x refresh    ", *(evaluate_admission(rec, listing_age_ns=a, listing_max_age_ns=mx).value for a in (mx - 1, mx, mx + 1)))
