"""Classify full exchangeInfo bodies (live and captured) through the L0 code; independent oracle too."""
import collections, json, sys
from decimal import Decimal
sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/tests/unit/domain")
from trader_domain.contract_family import (ContractFamily, ContractRecord, ContractVenue, classify_contract)
from trader_domain.market_models import Listing

D = "C:/Users/NSDAA/CRYPTO/.cache/design"
SOURCES = [
    ("LIVE fapi 14:19Z", "C:/Users/NSDAA/CRYPTO/.cache/review/wire/live/fapi_exchangeInfo_live.json", ContractVenue.USD_M),
    ("LIVE dapi 14:19Z", "C:/Users/NSDAA/CRYPTO/.cache/review/wire/live/dapi_exchangeInfo_live.json", ContractVenue.COIN_M),
    ("captured arch fapi", f"{D}/architect-module-plan/fapi_exchange_info.json", ContractVenue.USD_M),
    ("captured arch dapi", f"{D}/architect-module-plan/dapi_exchange_info.json", ContractVenue.COIN_M),
    ("captured usdm-rest 02", f"{D}/usdm-rest/out/02_exchangeInfo.json", ContractVenue.USD_M),
    ("captured dq fapi", f"{D}/dq-rules/fapi_exchangeInfo.json", ContractVenue.USD_M),
    ("captured dq dapi", f"{D}/dq-rules/dapi_exchangeInfo.json", ContractVenue.COIN_M),
    ("captured coinm", f"{D}/coinm/dapi_exchangeInfo.json", ContractVenue.COIN_M),
]

def flt(row, name):
    for f in row.get("filters", []):
        if f["filterType"] == name: return f
    return None

def oracle(venue, row):
    """Independent family oracle from the raw fields only."""
    ct, ut = row.get("contractType"), row.get("underlyingType")
    if venue is ContractVenue.USD_M:
        if ct == "PERPETUAL" and ut in ("COIN", "INDEX"): return "CRYPTO_PERPETUAL"
        if ct == "TRADIFI_PERPETUAL": return "TRADIFI_PERPETUAL"
        if ct in ("CURRENT_QUARTER", "NEXT_QUARTER"): return "QUARTERLY_DELIVERY"
    else:
        if ct == "PERPETUAL": return "COIN_M_PERPETUAL"
        if ct in ("CURRENT_QUARTER", "NEXT_QUARTER"): return "COIN_M_DELIVERY"
    return "UNKNOWN"

for label, path, venue in SOURCES:
    body = json.load(open(path, encoding="utf-8"))
    rows = body["symbols"]
    print(f"\n=== {label}: {len(rows)} symbols; serverTime {body.get('serverTime')}")
    fam = collections.Counter(); bytype = collections.Counter(); by_status = collections.Counter()
    under = collections.Counter(); quote_trading = collections.Counter(); dis = []
    unk = []
    for row in rows:
        status = row.get("status", row.get("contractStatus"))
        f = classify_contract(venue, row["contractType"], row.get("underlyingType"), row["symbol"], row.get("pair"))
        o = oracle(venue, row)
        if f.value != o: dis.append((row["symbol"], f.value, o))
        fam[f.value] += 1
        bytype[(row["contractType"], status)] += 1
        under[(f.value, row.get("underlyingType"))] += 1
        if f is ContractFamily.UNKNOWN: unk.append(row["symbol"])
        if status == "TRADING":
            quote_trading[(f.value, row["quoteAsset"], row["marginAsset"])] += 1
    print(" families:", dict(fam))
    print(" contractType x status:", dict(sorted(bytype.items())))
    print(" underlying per family:", dict(sorted(under.items())))
    print(" oracle disagreements:", dis[:10], "UNKNOWN:", unk[:10])
    if venue is ContractVenue.USD_M:
        perp_trading = collections.Counter(k[1] for k, v in [((k, k[1]), v) for k, v in quote_trading.items()] if k[0][0] == "CRYPTO_PERPETUAL" for _ in range(v))
        print(" TRADING CRYPTO_PERPETUAL quote asset:", dict(collections.Counter({k[1] + "/" + k[2]: v for k, v in quote_trading.items() if k[0] == "CRYPTO_PERPETUAL"})))
        tr = {k[1] + "/" + k[2]: v for k, v in quote_trading.items() if k[0] == "TRADIFI_PERPETUAL"}
        print(" TRADING TRADIFI quote/margin:", tr)
        print(" TRADING totals per family:", dict(collections.Counter({k[0]: 0 for k in quote_trading}) ), {f: sum(v for k, v in quote_trading.items() if k[0] == f) for f in {k[0] for k in quote_trading}})
    # Build real ContractRecords for ALL rows and re-count through the record API
    recs = []; failed = []
    for row in rows:
        try:
            pr, lot, notional, pct = flt(row, "PRICE_FILTER"), flt(row, "LOT_SIZE"), flt(row, "MIN_NOTIONAL"), flt(row, "PERCENT_PRICE")
            cs = row.get("contractSize")
            recs.append(ContractRecord(
                symbol=row["symbol"], pair=row["pair"], venue=venue, contract_type_raw=row["contractType"],
                status_raw=row.get("status", row.get("contractStatus")), underlying_raw=row["underlyingType"],
                base_asset=row["baseAsset"], quote_asset=row["quoteAsset"], margin_asset=row["marginAsset"],
                tick_size=pr["tickSize"], step_size=lot["stepSize"], min_price=pr["minPrice"], max_price=pr["maxPrice"],
                contract_size=None if cs is None else Decimal(str(cs)), delivery_ms=row.get("deliveryDate"), onboard_ms=row.get("onboardDate"),
                percent_price_up=None if pct is None else pct["multiplierUp"], percent_price_down=None if pct is None else pct["multiplierDown"],
                min_notional=None if notional is None else notional.get("notional")))
        except Exception as exc:
            failed.append((row["symbol"], type(exc).__name__, str(exc)[:160]))
    print(f" ContractRecord built: {len(recs)} failed: {len(failed)} {failed[:5]}")
    lst = Listing(venue=venue, records=tuple(recs), fetched_utc_ns=1_791_619_800_000_000_000)
    print(" Listing.counts():", {f"{k[0].value}|{k[1]}": v for k, v in sorted(lst.counts().items(), key=lambda kv: str(kv[0]))})
    print(" trading():", len(lst.trading()), "by family:", {f.value: sum(1 for r in lst.trading() if r.family is f) for f in ContractFamily})
    if venue is ContractVenue.COIN_M:
        sizes = collections.Counter((r.base_asset, str(r.contract_size)) for r in recs)
        print(" contract sizes:", dict(sizes))
        print(" margin/base:", collections.Counter((r.margin_asset == r.base_asset, r.quote_asset) for r in recs))
