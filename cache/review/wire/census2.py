import collections, json, sys
sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/.cache/review/wire")
from frames import all_frames
from decimal import Decimal
nonascii = collections.Counter()
longest = ""
syms = collections.Counter()
ghost = collections.defaultdict(list)
zero_rows = collections.Counter()
ex_zero = {}
arrays_first = {}
tops_zero = collections.Counter()
e_minus_t = collections.Counter()
streams_nonascii = collections.Counter()
for fr in all_frames():
    try: doc = json.loads(fr.text)
    except Exception: continue
    if not isinstance(doc, dict): continue
    data = doc.get("data")
    stream = doc.get("stream")
    rows = data if isinstance(data, list) else [data] if isinstance(data, dict) else []
    for row in rows:
        if not isinstance(row, dict): continue
        s = row.get("s")
        if isinstance(s, str):
            syms[s] += 1
            if not s.isascii(): nonascii[(s, row.get("e"), stream)] += 1
            if len(s) > len(longest): longest = s
        if isinstance(stream, str) and not stream.isascii():
            streams_nonascii[stream] += 1
        if row.get("e") == "markPriceUpdate" and isinstance(data, list):
            if Decimal(row["p"]) == 0 or Decimal(row["i"]) == 0:
                zero_rows[(s, row["p"], row["i"], row.get("P"), row.get("r"), row.get("st"))] += 1
        if row.get("e") == "bookTicker" and stream == "!bookTicker":
            d = row["E"] - row["T"]
            e_minus_t[d] += 1
            if Decimal(row["b"]) == 0 or Decimal(row["a"]) == 0 or Decimal(row["B"])==0 or Decimal(row["A"])==0:
                tops_zero[(s, row["b"], row["B"], row["a"], row["A"])] += 1
print("distinct symbols seen", len(syms))
print("non-ascii:", list(nonascii.items())[:20])
print("non-ascii streams:", list(streams_nonascii.items())[:10])
print("longest", longest, len(longest))
print("zero-valued mark rows:", list(zero_rows.items())[:20])
print("!bookTicker E-T:", sorted(e_minus_t.items()))
print("!bookTicker zero rows:", list(tops_zero.items())[:10])
