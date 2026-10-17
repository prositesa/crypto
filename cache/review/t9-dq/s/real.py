"""Captured exchangeInfo / bookTicker / premiumIndex through admission and price sanity (pristine copy)."""

import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, ".")

from tests.unit.domain.quality_support import NOW, POLICY, S, verdict
from trader.adapters.binance.parse_market_rest import (
    parse_book_tickers_all,
    parse_listing,
    parse_mark_prices,
)
from trader.adapters.binance.parsing import decode_json
from trader_domain.contract_family import ContractVenue
from trader_domain.market_quality import (
    Admission,
    DataState,
    InputKind,
    SymbolRequirements,
    VerdictHysteresis,
    aggregate_symbol,
    evaluate_admission,
    evaluate_price,
    excluded_verdict,
)
from tests.unit.domain.quality_support import make_global

DQ = Path(r"C:/Users/NSDAA/CRYPTO/.cache/design/dq-rules")
P = POLICY
FETCHED = 1_791_619_800_000_000_000


def load(name: str):
    return decode_json((DQ / name).read_bytes())


out = {}
for label, venue, info, book, mark in (
    ("fapi", ContractVenue.USD_M, "fapi_exchangeInfo.json", "fapi_bookTicker.json", "fapi_premiumIndex.json"),
    ("dapi", ContractVenue.COIN_M, "dapi_exchangeInfo.json", "dapi_bookTicker.json", "dapi_premiumIndex.json"),
):
    listing = parse_listing(venue, load(info), FETCHED).value
    tops = {t.symbol: t for t in parse_book_tickers_all(venue, load(book), FETCHED).value.tops}
    marks = {t.symbol: t for t in parse_mark_prices(venue, load(mark), FETCHED).value.ticks}
    statuses = Counter(r.status_raw for r in listing.records)
    admissions = Counter()
    per_state = Counter()
    reasons = Counter()
    non_trading_scored = []
    gv = make_global()
    open_gates = 0
    scored = 0
    for r in listing.records:
        adm = evaluate_admission(r, listing_age_ns=0, listing_max_age_ns=900 * S)
        admissions[(r.status_raw, adm.value)] += 1
        if adm is Admission.SCORED and r.status_raw != "TRADING":
            non_trading_scored.append(r.symbol)
        if adm is not Admission.SCORED:
            sv = aggregate_symbol(r, adm, [], SymbolRequirements(book=False, candles=False), gv, NOW)
            assert sv.excluded and not sv.gate_open and not sv.ntc_codes, r.symbol
            continue
        scored += 1
        top = tops.get(r.symbol)
        tick = marks.get(r.symbol)
        pv = evaluate_price(r, top, tick, P)
        per_state[pv.state.value] += 1
        for reason in pv.reasons:
            reasons[(pv.state.value, reason.name)] += 1
        others = [verdict(k) for k in (InputKind.CONNECTION, InputKind.MARK, InputKind.BOOK_TOP)]
        sv = aggregate_symbol(r, adm, [*others, pv], SymbolRequirements(book=False, candles=False), gv, NOW)
        open_gates += int(sv.gate_open)
    nonascii = [r.symbol for r in listing.records if not r.symbol.isascii()]
    print(f"== {label}: {len(listing.records)} records, statuses {dict(statuses)}")
    print("   admission:", dict(admissions))
    print("   TRADING symbols without a REST top:", sum(1 for r in listing.records if r.is_trading and r.symbol not in tops),
          "without mark:", sum(1 for r in listing.records if r.is_trading and r.symbol not in marks))
    print("   price verdicts over", scored, "scored:", dict(per_state), dict(reasons))
    print("   non-TRADING scored:", non_trading_scored, "| open gates (all other inputs FRESH):", open_gates)
    print("   non-ASCII symbols:", [(s.encode("unicode_escape").decode(), next(r.status_raw for r in listing.records if r.symbol == s)) for s in nonascii])
    # expired / ghost rows
    ghosts_top = sorted(set(tops) - {r.symbol for r in listing.records})
    ghosts_mark = sorted(set(marks) - {r.symbol for r in listing.records})
    print("   REST rows not in the listing: tops", ghosts_top, "marks", ghosts_mark)
    for s in ghosts_top[:5]:
        t = tops[s]
        print("     ghost top", s, "bid", t.bid, "ask", t.ask, "two_sided", t.is_two_sided)
    out[label] = (listing, tops, marks, nonascii)

# Chinese symbols through the whole chain: aggregate + hysteresis + excluded + connection ids unaffected
print("== Chinese-named symbols through aggregate_symbol, hysteresis, excluded_verdict")
listing, tops, marks, nonascii = out["fapi"]
h = VerdictHysteresis(P)
for s in nonascii:
    rec = next(r for r in listing.records if r.symbol == s)
    adm = evaluate_admission(rec, listing_age_ns=0, listing_max_age_ns=900 * S)
    inputs = [verdict(k) for k in (InputKind.CONNECTION, InputKind.MARK, InputKind.BOOK_TOP, InputKind.PRICE)]
    shown = h.apply_all(s, inputs, NOW)
    sv = aggregate_symbol(rec, adm, list(shown), SymbolRequirements(book=False, candles=False), make_global(), NOW)
    ex = excluded_verdict(s, NOW)
    pv = evaluate_price(rec, tops.get(s), marks.get(s), P)
    print("  ", s.encode("unicode_escape").decode(), rec.status_raw, rec.family.value, "admission", adm.value, "->", sv.state.value, "gate", sv.gate_open, "| price", pv.state.value, "| excluded ok", ex.excluded)
    h.forget(s)
print("hysteresis memory after forget:", len(h))
