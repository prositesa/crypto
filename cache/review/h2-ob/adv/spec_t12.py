"""The T12 mutation table (the engineer's .cache/t12/spec.json, 75 rows, the plan's eight first),
re-run on the finished tree, plus H2 additions (B*, X*) on book_sync/topcheck."""

import json
import os

MUT = "C:/Users/NSDAA/CRYPTO/.cache/review/h2-ob/work_mut"
_spec = json.load(open("C:/Users/NSDAA/CRYPTO/.cache/t12/spec.json", encoding="utf-8"))
TESTS = [t for t in _spec[0]["tests"] if os.path.exists(os.path.join(MUT, t))]
MISSING = [t for t in _spec[0]["tests"] if not os.path.exists(os.path.join(MUT, t))]
TIMEOUT = 900
BS = "src/trader/marketdata/book_sync.py"
TC = "src/trader/marketdata/topcheck.py"
MUTANTS = [(m["label"], m["path"], m["old"], m["new"], TESTS) for m in _spec]
_H2 = [
    ("B01 top check never fed by applied events", BS, "                entry.topcheck.record_book(delta.last_id, top, now)", "                pass"),
    ("B02 stuck limit unreachable", BS, "MAX_CONSECUTIVE_IGNORED: Final = 20", "MAX_CONSECUTIVE_IGNORED: Final = 10**9"),
    ("B03 NEEDS_NEW_SNAPSHOT never refetched", BS, "                build.fetch_after_ns = now\n        elif result is SyncOutcome.GAP:", "                build.fetch_after_ns = now + 10**15\n        elif result is SyncOutcome.GAP:"),
    ("B04 a newer generation at link_live keeps the old books", BS, "        if active is not None and active < generation:\n            self._drop_link(link)", "        if False:\n            self._drop_link(link)"),
    ("B05 builds not fed while a book serves", BS, "        build = entry.build\n        if build is not None:\n            self._feed_build(entry, build, delta, now)", "        build = entry.build\n        if build is not None and serving is None:\n            self._feed_build(entry, build, delta, now)"),
    ("B06 demand_resync withdraws nothing", BS, "        self._pull_book(entry, reason, self._clock.monotonic_ns())\n        return True", "        return True"),
    ("B07 sink failure ignored", BS, "        self.demand_resync(symbol, SyncReason.INVALID)", "        pass"),
    ("B08 old top check kept across a rebuild", BS, "        entry.topcheck = TopCrossCheck(self._grace_ns)", "        entry.topcheck = entry.topcheck or TopCrossCheck(self._grace_ns)"),
    ("B09 erosion floor without the factor", BS, "        need = REFRESH_LEVELS_FACTOR * self._settings.book_min_levels", "        need = self._settings.book_min_levels"),
    ("B10 an answer for another ticket is loaded", BS, "        if entry is None or build is None or build.ticket != request.ticket:", "        if entry is None or build is None:"),
    ("B11 every request stays wanted", BS, "            entry is not None and entry.build is not None and entry.build.ticket == request.ticket", "            True"),
    ("B12 restart_books rebuilds nothing", BS, "                self._start_build(entry, BuildPurpose.INITIAL, now)\n                restarted += 1", "                restarted += 1"),
    ("B13 stuck streak counted in SEEDED as SYNCED", BS, "            if serving.state is BookState.SEEDED:\n                entry.seeded_ignored += 1\n            elif", "            if False:\n                entry.seeded_ignored += 1\n            elif"),
    ("B14 GAP while building counted as INVALID", BS, "        elif result is SyncOutcome.GAP:\n            self._build_failed(entry, SyncReason.GAP, now)", "        elif result is SyncOutcome.GAP:\n            self._build_failed(entry, SyncReason.INVALID, now)"),
    ("B15 store not refreshed after an applied event", BS, "                entry.topcheck.record_book(delta.last_id, top, now)\n            self._refresh_store(entry)", "                entry.topcheck.record_book(delta.last_id, top, now)"),
    ("B16 a common cause is never reported", BS, "        if decision.common_cause:\n            self._report_common_cause(generation, decision.common_symbols)", "        if False:\n            self._report_common_cause(generation, decision.common_symbols)"),
    ("B17 discard_generation drops the active one", BS, "        if found is None or self._active.get(link) == generation:\n            return False", "        if found is None:\n            return False"),
    ("X01 ticker history may become empty", TC, "while len(tickers) > 1 and tickers[0].received_ns < horizon:", "while tickers and tickers[0].received_ns < horizon:"),
    ("X02 ask quantity not compared", TC, "        quote = _Quote(top.bid, top.bid_quantity, top.ask, top.ask_quantity)", "        quote = _Quote(top.bid, top.bid_quantity, top.ask, Decimal(0))"),
    ("X03 a mismatch does not count", TC, "                self._mismatched += 1\n                self._streak += 1", "                self._mismatched += 1"),
    ("X04 newest ticker used as cover when none older", TC, "            if ticker.update_id <= update_id:\n                return ticker\n        return None", "            if ticker.update_id <= update_id:\n                return ticker\n        return self._tickers[0] if self._tickers else None"),
]
MUTANTS += [(label, path, old, new, TESTS) for label, path, old, new in _H2]
