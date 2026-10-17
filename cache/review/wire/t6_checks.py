import collections, glob, json, os, sys, datetime
from decimal import Decimal
from fractions import Fraction
D = "C:/Users/NSDAA/CRYPTO/.cache/design"
from trader_domain.market_models import KlineBar, KlinePage
from trader_domain.contract_family import ContractVenue
from trader_domain.candles import *
import trader_domain.candles as C

def bar_of(r):
    return KlineBar(open_time_ms=r[0], close_time_ms=r[6], open=Decimal(r[1]), high=Decimal(r[2]), low=Decimal(r[3]),
                    close=Decimal(r[4]), volume=Decimal(r[5]), quote_volume=Decimal(r[7]), trades=r[8],
                    taker_buy_volume=Decimal(r[9]), taker_buy_quote_volume=Decimal(r[10]))

# 1. every captured kline page -> KlineBar
tot = ok = 0; fails = collections.Counter(); fail_ex = {}
lenmap = {"1m": 60000, "1h": 3600000, "1d": 86400000}
for f in sorted(glob.glob(f"{D}/**/*.json", recursive=True)):
    try: o = json.load(open(f, encoding="utf-8"))
    except Exception: continue
    if not (isinstance(o, list) and o and isinstance(o[0], list) and len(o[0]) == 12): continue
    for r in o:
        tot += 1
        try: bar_of(r); ok += 1
        except Exception as exc:
            key = (os.path.basename(f), str(exc)[:70]); fails[key] += 1; fail_ex.setdefault(key, r)
print(f"KlineBar from REST rows: {ok}/{tot} ok")
for k, v in fails.items(): print("  FAIL", k, v, "example", fail_ex[k][:5])

# 2. closed-bar split on the l499 page (fetched 08:00:31 UTC per log)
rows = json.load(open(f"{D}/usdm-rest/out/05_klines_btc_1m_l499.json"))
log = [json.loads(l) for l in open(f"{D}/usdm-rest/log.jsonl", encoding="utf-8")]
entry = next(e for e in log if e.get("n") == 5)
print("log entry n=5 date header:", entry.get("date"))
import email.utils
fetch_ms = int(email.utils.parsedate_to_datetime(entry["date"]).timestamp() * 1000)
bars = [bar_of(r) for r in rows]
for unc in (0, 147, 2000):
    split = drop_forming_bar(bars, fetch_ms, unc)
    print(f"  uncertainty {unc}: closed {len(split.closed)} forming {len(split.forming)} (last open {datetime.datetime.fromtimestamp(bars[-1].open_time_ms/1000, datetime.UTC):%H:%M:%S}, close {bars[-1].close_time_ms}, now {fetch_ms})")
split = drop_forming_bar(bars, fetch_ms, 147)
page = KlinePage(venue=ContractVenue.USD_M, symbol="BTCUSDT", interval="1m", bars=split.closed, forming_dropped=split.forming_dropped, requested_limit=499, end_ms=None, fetched_utc_ns=fetch_ms*10**6)
print("  page_ends_history (498 closed + forming of 499 asked):", page_ends_history(page), "history_is_complete(499,499):", history_is_complete(499, 499))
# 3. contiguity of the captured 1m series
opens = [b.open_time_ms for b in bars]
print("  contiguous 1m opens:", all(b - a == 60000 for a, b in zip(opens, opens[1:])), " close=open+59999:", all(b.close_time_ms == b.open_time_ms + 59999 for b in bars))
# Candle build
cs = [Candle.from_bar(symbol="BTCUSDT", timeframe=Timeframe.M1, kind=CandleKind.TRADE, source=CandleSource.REST, bar=b, closed=True) for b in split.closed]
print("  find_gaps on closed series:", find_gaps(cs, Timeframe.M1))
holed = cs[:100] + cs[103:]
print("  find_gaps with 3 removed:", find_gaps(holed, Timeframe.M1))

# 4. aggregation vs an independent Fraction oracle straight from the raw rows
raw = {r[0]: r for r in rows[:-1]}
def oracle(tf_ms, minutes):
    out = {}
    for open_ms in sorted(raw):
        b = open_ms - open_ms % tf_ms
        out.setdefault(b, []).append(open_ms)
    res = {}
    for b, members in out.items():
        if len(members) != minutes: continue
        rr = [raw[m] for m in sorted(members)]
        res[b] = (rr[0][1], max(Decimal(x[2]) for x in rr), min(Decimal(x[3]) for x in rr), rr[-1][4],
                  sum(Decimal(x[5]) for x in rr), sum(Decimal(x[7]) for x in rr), sum(x[8] for x in rr),
                  sum(Decimal(x[9]) for x in rr), sum(Decimal(x[10]) for x in rr))
    return res
for tf in (Timeframe.M3, Timeframe.M5, Timeframe.M15, Timeframe.M30, Timeframe.H1, Timeframe.H4):
    res = aggregate_candles(cs, tf)
    want = oracle(tf.milliseconds, tf.one_minute_bars)
    got = {c.open_time_ms: c for c in res.candles}
    same = set(got) == set(want)
    bad = 0
    for b, c in got.items():
        w = want.get(b)
        if w is None: bad += 1; continue
        if (c.open, c.high, c.low, c.close, c.volume, c.quote_volume, c.trades, c.taker_buy_volume, c.taker_buy_quote_volume) != (Decimal(w[0]), w[1], w[2], Decimal(w[3]), w[4], w[5], w[6], w[7], w[8]):
            bad += 1
    print(f"  aggregate {tf.value}: closed {len(res.candles)} partial {len(res.partial)} buckets equal oracle: {same} mismatching: {bad}; first partial: {res.partial[0].present if res.partial else None}/{res.partial[0].expected if res.partial else None}")

# 5. merge on the real stream/REST pair (BTCUSD_PERP 1m @ 1791619740000)
rest_row = json.load(open(f"{D}/architect-module-plan/dapi_klines.json"))[0]
print("  REST row 0 open", rest_row[0])
# closed stream message from live-shapes c3 line 587
sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/.cache/review/wire"); import frames
for fr in frames.all_frames():
    if fr.src == "live-shapes/c3" and fr.idx == 587:
        k = json.loads(fr.text)["data"]["k"]
        break
stream_row = [k["t"], k["o"], k["h"], k["l"], k["c"], k["v"], k["T"], k["q"], k["n"], k["V"], k["Q"], k["B"]]
a = Candle.from_bar(symbol="BTCUSD_PERP", timeframe=Timeframe.M1, kind=CandleKind.TRADE, source=CandleSource.REST, bar=bar_of(rest_row), closed=True)
b = Candle.from_bar(symbol="BTCUSD_PERP", timeframe=Timeframe.M1, kind=CandleKind.TRADE, source=CandleSource.STREAM, bar=bar_of(stream_row), closed=True)
print("  stream vs REST same open", a.open_time_ms == b.open_time_ms, "differ:", candles_differ(a, b, tick_size=Decimal("0.1"), volume_tolerance=Decimal("0.001")), "merge:", merge_candles([a], [b], tick_size=Decimal("0.1"), volume_tolerance=Decimal("0.001")).unchanged)

# 6. premium klines
prem = json.load(open(f"{D}/usdm-rest/out/23_premKl_xau_1h_l101.json"))
neg = [r for r in prem if Decimal(r[1]) < 0 or Decimal(r[4]) < 0 or Decimal(r[2]) < 0 or Decimal(r[3]) < 0]
print("premium rows", len(prem), "negative rows", len(neg), "example", neg[0][:5] if neg else None)
try:
    bar_of(neg[0]); print("premium KlineBar built")
except Exception as exc:
    print("  KlineBar refuses the captured premium bar:", exc)
try:
    Candle(symbol="XAUUSDT", timeframe=Timeframe.H1, kind=CandleKind.PREMIUM, source=CandleSource.REST, open_time_ms=neg[0][0], close_time_ms=neg[0][6],
           open=Decimal(neg[0][1]), high=Decimal(neg[0][2]), low=Decimal(neg[0][3]), close=Decimal(neg[0][4]), volume=Decimal(0), quote_volume=Decimal(0), trades=0,
           taker_buy_volume=Decimal(0), taker_buy_quote_volume=Decimal(0), closed=True)
    print("  Candle(PREMIUM) direct constructor accepts it")
except Exception as exc:
    print("  Candle PREMIUM refuses:", exc)
