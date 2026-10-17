"""H1: the real TopCrossCheck + LocalOrderBook driven in true arrival order over every capture that has a
snapshot, depth events and per-symbol bookTicker rows on one connection (review scratch)."""

from __future__ import annotations

import collections
import glob
import json
import sys
from decimal import Decimal

sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/.cache/review/h1r")
sys.path.insert(0, "C:/Users/NSDAA/CRYPTO")
import book_replay as br  # noqa: E402
from loader import DESIGN  # noqa: E402

from trader.marketdata.topcheck import CheckResult, TopCrossCheck  # noqa: E402
from trader_domain.market_models import BookTop, DataSource  # noqa: E402
from trader_domain.order_book import BookState, LocalOrderBook  # noqa: E402
from trader.adapters.binance.parse_market_rest import parse_depth_snapshot  # noqa: E402

GRACE_NS = 2_000_000_000


def dq_tickers(tickers):
    for path in sorted(glob.glob(f"{DESIGN}/dq-rules/ws_c*.jsonl")):
        src = "dq-rules/" + path.replace("\\", "/").split("/")[-1][:-6]
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                if '"bookTicker"' not in line:
                    continue
                row = json.loads(line)
                if row.get("kind") != "msg" or row.get("e") != "bookTicker" or "b" not in row:
                    continue
                if row.get("st", "").startswith("!"):
                    continue
                tickers[(src, row["s"])].append(
                    (row["rw"], row["u"], Decimal(row["b"]), Decimal(row["a"]), Decimal(row["B"]), Decimal(row["A"]))
                )


def main() -> None:
    events, tickers = br.build_events()
    dq_tickers(tickers)
    snaps = br.snapshots()
    totals = collections.Counter()
    for sym, label, t_ns, body, limit in snaps:
        snap = parse_depth_snapshot(body, symbol=sym, requested_limit=limit)
        for (src, symbol, stream), seq in events.items():
            if symbol != sym:
                continue
            if not (seq[0][0] - 5e9 <= t_ns <= seq[-1][0] + 5e9) or t_ns == 0:
                continue
            tk = tickers.get((src, sym))
            if not tk:
                continue
            # merged timeline
            timeline = [(r, 0, d) for r, d in seq] + [(t[0], 1, t) for t in tk]
            timeline.sort(key=lambda x: (x[0], x[1]))
            book = LocalOrderBook(sym, 1000, 10)
            check = TopCrossCheck(GRACE_NS)
            joined = False
            results = collections.Counter()
            mism_samples = []
            for r, kind, item in timeline:
                if kind == 0:
                    if not joined:
                        if r <= t_ns:
                            book.buffer(item)
                        else:
                            outcome = book.load_snapshot(snap)
                            joined = True
                            if book.state not in (BookState.SEEDED, BookState.SYNCED):
                                print("  join failed", outcome)
                                break
                            # fall through to apply this event
                            res = book.apply(item) if book.state is BookState.SEEDED or book.state is BookState.SYNCED else None
                            if res is not None and book.state is BookState.SYNCED and book.top() is not None:
                                for cr in check.record_book(item.last_id, book.top(), r):
                                    results[cr.value] += 1
                        continue
                    res = book.apply(item)
                    if book.state is BookState.SYNCED and book.top() is not None:
                        for cr in check.record_book(item.last_id, book.top(), r):
                            results[cr.value] += 1
                            if cr is CheckResult.MISMATCH and len(mism_samples) < 3:
                                mism_samples.append(check.samples)
                else:
                    t = item
                    top = BookTop(symbol=sym, bid=t[2], bid_qty=t[4], ask=t[3], ask_qty=t[5], update_id=t[1], event_ms=0, tx_ms=0, source=DataSource.STREAM)
                    if not joined:
                        continue
                    for cr in check.record_ticker(top, r):
                        results[cr.value] += 1
                        if cr is CheckResult.MISMATCH and len(mism_samples) < 3:
                            mism_samples.append(check.samples)
            if not joined:
                outcome = book.load_snapshot(snap)
            c = check.counters
            print(f"{label:34s} {sym:18s} {src:32s} tickers={len(tk):6d} depth={len(seq):5d} -> MATCH={results['MATCH']} MISMATCH={results['MISMATCH']} UNCOVERED={results['UNCOVERED']} expired={c.expired} overflow={c.overflowed} tkr_regress={c.ticker_regressions} book_regress={c.book_regressions} max_streak={c.max_streak} state={book.state.value} {mism_samples[:1]}")
            for k, v in results.items():
                totals[k] += v
    print(dict(totals))


if __name__ == "__main__":
    main()
