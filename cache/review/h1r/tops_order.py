"""H1: ordering of book-top update ids when !bookTicker and <sym>@bookTicker share a symbol."""

from __future__ import annotations

import collections
import json
import sys

sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/.cache/review/h1r")
from loader import all_timed  # noqa: E402

# per capture: which streams exist
streams_by_src: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
rows_by_src: dict[str, list[tuple[int, str, str, int, int]]] = collections.defaultdict(list)  # (idx, stream, sym, u, r_ns)

for fr in all_timed():
    if '"e":"bookTicker"' not in fr.text:
        continue
    try:
        doc = json.loads(fr.text)
    except ValueError:
        continue
    if "stream" in doc:
        stream = doc["stream"]
        data = doc["data"]
    else:
        stream = "<raw>"
        data = doc
    if data.get("e") != "bookTicker":
        continue
    streams_by_src[fr.src][("ALL" if stream == "!bookTicker" else "SYM" if stream != "<raw>" else "RAW")] += 1
    rows_by_src[fr.src].append((fr.idx, stream, data["s"], data["u"], fr.r_ns, data["E"]))

for src in sorted(streams_by_src):
    kinds = streams_by_src[src]
    print(src, dict(kinds))

print()
print("== sources with both ALL and SYM (or RAW) bookTicker")
for src in sorted(streams_by_src):
    kinds = streams_by_src[src]
    if kinds["ALL"] and (kinds["SYM"] or kinds["RAW"]):
        rows = rows_by_src[src]
        best: dict[str, int] = {}
        seen_sym_sources: dict[str, set[str]] = collections.defaultdict(set)
        stats = collections.Counter()
        worst_back: dict[str, int] = {}
        examples = []
        for idx, stream, sym, u, r_ns, e in rows:
            kind = "ALL" if stream == "!bookTicker" else "SYM"
            seen_sym_sources[sym].add(kind)
        both = {s for s, k in seen_sym_sources.items() if len(k) == 2}
        for idx, stream, sym, u, r_ns, e in rows:
            if sym not in both:
                continue
            kind = "ALL" if stream == "!bookTicker" else "SYM"
            last = best.get(sym)
            if last is not None and u <= last:
                stats[f"{kind}:{'dup' if u == last else 'regress'}"] += 1
                if u < last:
                    worst_back[sym] = max(worst_back.get(sym, 0), last - u)
                    if len(examples) < 4:
                        examples.append((idx, kind, sym, u, last))
            else:
                stats[f"{kind}:advance"] += 1
            best[sym] = max(best.get(sym, 0), u)
        print(src, "symbols with both:", sorted(both)[:8], len(both), dict(stats), "examples", examples[:3])
