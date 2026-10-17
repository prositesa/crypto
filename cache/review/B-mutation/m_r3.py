D = "tests/unit/marketdata/"
REC = [D + "test_reconcile.py", D + "test_publisher.py", D + "test_hub_verdicts.py"]
BK = [D + n for n in ("test_book_sync_core.py", "test_book_sync_generations.py", "test_book_hooks.py",
                      "test_book_sync_hub.py", "test_snapshots.py")]
RF = [D + "test_refresh.py", D + "test_hub_startup.py", D + "test_state_listing.py", D + "test_view.py"]
RC = "src/trader/marketdata/reconcile.py"
BS = "src/trader/marketdata/book_sync.py"
RE = "src/trader/marketdata/refresh.py"
ST = "src/trader/marketdata/state.py"


def m(id, file, old, new, what, tests, area="R3"):
    return {"id": id, "area": area, "file": file, "old": old, "new": new, "what": what, "tests": tests}


MUTANTS = [
    m("R3-01", RC, "            elif not record.is_trading:\n                counters.rows_not_trading += 1", "            elif False:\n                counters.rows_not_trading += 1", "REST rows of non-trading symbols become proofs", REC, "T13"),
    m("R3-02", RE, "            elif not record.is_trading:\n                self._counters.rows_not_trading += 1", "            elif False:\n                self._counters.rows_not_trading += 1", "REST mark rows of non-trading symbols are stored", RF, "T13"),
    m("R3-03", BS, "        if record is None or not record.is_trading:\n            continue\n        host = stream_host_for", "        if record is None:\n            continue\n        host = stream_host_for", "a non-trading symbol gets a book target", BK, "T12"),
    m("R3-04", ST, "        return record is None or not record.is_trading", "        return record is None", "a non-trading symbol is not excluded", RF, "T10"),
    m("R3-05", BS, "        self._drop_link(link)\n\n    def link_stopped", "\n    def link_stopped", "a lost link keeps its books", BK, "T12"),
    m("R3-06", BS, "        found.standby = False\n        found.live = True\n        self._active[link] = generation", "        found.live = True\n        self._active[link] = generation", "a committed generation stays standby", BK, "T12"),
    m("R3-07", BS, "        if found is None or self._active.get(link) == generation:\n            return False", "        if found is None or self._active.get(link) != generation:\n            return False", "the active generation can be discarded", BK, "T12"),
    m("R3-08", BS, "        if not entry.generation.standby:\n            self._attach(entry.target, build.book)\n            self._refresh_store(entry)", "        if True:\n            self._attach(entry.target, build.book)\n            self._refresh_store(entry)", "a standby build is shown in the store", BK, "T12"),
    m("R3-09", BS, "        if entry.serving is None and not generation.standby:\n            self._attach(entry.target, book)", "        if entry.serving is None:\n            self._attach(entry.target, book)", "a standby book replaces the active one at once", BK, "T12"),
    m("R3-10", BS, "    def _refresh_store(self, entry: _Entry) -> None:\n        if not entry.generation.standby:", "    def _refresh_store(self, entry: _Entry) -> None:\n        if True:", "a standby book writes into the store", BK, "T12"),
    m("R3-11", RC, "        if snapshot.top is None:\n            self._reseed(top, now)", "        if snapshot.top is not None:\n            self._reseed(top, now)", "seed and compare swapped", REC, "T13"),
    m("R3-12", RC, "            (now + grace + FOLLOW_UP_SLACK_NS, self._sequence, _Followup(symbol, now)),", "            (now + FOLLOW_UP_SLACK_NS, self._sequence, _Followup(symbol, now)),", "D12 grace dropped from the follow-up time", REC, "T13"),
    m("R3-13", RC, "        elif standing.top_ahead:\n            self._counters.gaps += 1", "        elif standing.book_behind:\n            self._counters.gaps += 1", "gap and book-behind swapped", REC, "T13"),
    m("R3-14", RC, "                top_matches=not standing_of(snapshot, book, row.top).mismatch,", "                top_matches=True,", "a mismatch never reaches the model", REC, "T13"),
    m("R3-15", RC, "    differs = top is not None and top.update_id == rest_id and not same_top(top, row)", "    differs = top is not None and not same_top(top, row)", "tops at different ids compared", REC, "T13"),
    m("R3-16", RC, "            grace_ns=policy.verify_grace_ms * NS_PER_MS,", "            grace_ns=policy.verify_grace_throttled_ms * NS_PER_MS,", "real-time grace takes the throttled value", REC, "T13"),
    m("R3-17", RC, "            if now_mono_ns >= self._next_at.get(venue, 0) and self._listings.listing(venue):", "            if now_mono_ns > self._next_at.get(venue, 0) and self._listings.listing(venue):", "read due boundary", REC, "T13"),
]
