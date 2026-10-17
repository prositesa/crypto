"""H1r: book-top update-id order per symbol across streams on one connection (review scratch).

For every timed capture, every bookTicker row (per-symbol stream or !bookTicker) is taken in arrival
order and compared with the last row of the same symbol on the same connection. A row whose u is
below (regression) or equal to (duplicate) the last one is counted with the pair of streams.
Run: python -I -X utf8 top_order.py
"""

from __future__ import annotations

import collections
import json
import sys

sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/.cache/review/h1r")
from loader import all_timed  # noqa: E402


def main() -> None:
    last: dict[tuple[str, str], tuple[int, str, int]] = {}
    pairs: collections.Counter[tuple[str, str, str, str]] = collections.Counter()
    gaps_ms: dict[tuple[str, str], list[int]] = collections.defaultdict(list)
    examples: list[str] = []
    both: collections.Counter[str] = collections.Counter()
    for fr in all_timed():
        text = fr.text
        if '"bookTicker"' not in text or not text.startswith('{"stream"'):
            continue
        doc = json.loads(text)
        data = doc.get("data")
        if not isinstance(data, dict) or data.get("e") != "bookTicker":
            continue
        stream = doc["stream"]
        kind = "all" if stream == "!bookTicker" else "sym"
        key = (fr.src, data["s"])
        u = data["u"]
        prev = last.get(key)
        if prev is not None:
            pu, pkind, pr = prev
            if pkind != kind:
                both[fr.src] += 1
            if u < pu:
                pairs[(fr.src, pkind, kind, "REGRESSION")] += 1
                gaps_ms[(fr.src, "regr")].append((fr.r_ns - pr) // 1_000_000)
                if len(examples) < 12:
                    examples.append(f"{fr.src} {data['s']} prev {pkind} u={pu} now {kind} u={u} dt={(fr.r_ns - pr) / 1e6:.1f}ms")
            elif u == pu:
                pairs[(fr.src, pkind, kind, "DUPLICATE")] += 1
            else:
                pairs[(fr.src, pkind, kind, "newer")] += 1
        last[key] = (max(u, prev[0]) if prev else u, kind, fr.r_ns)
    for key, value in sorted(pairs.items()):
        print(key, value)
    print("examples:")
    for line in examples:
        print("  ", line)
    for key, values in gaps_ms.items():
        print(key, "n", len(values), "max ms", max(values))


if __name__ == "__main__":
    main()
