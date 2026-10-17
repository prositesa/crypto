D = "tests/unit/marketdata/"
T10 = [D + n for n in (
    "test_settings.py", "test_feeds.py", "test_health.py", "test_loopmon.py", "test_universe.py",
    "test_state_tops.py", "test_state_marks.py", "test_state_listing.py", "test_state_unproven.py",
    "test_state_books.py", "test_view.py", "test_support.py",
)]
ST = "src/trader/marketdata/state.py"
UN = "src/trader/marketdata/universe.py"
FD = "src/trader/marketdata/feeds.py"
LM = "src/trader/marketdata/loopmon.py"
HL = "src/trader/marketdata/health.py"


def m(id, file, old, new, what, tests=T10, **kw):
    d = {"id": id, "area": "T10", "file": file, "old": old, "new": new, "what": what, "tests": tests}
    d.update(kw)
    return d


MUTANTS = [
    m("T10-01", ST, "        if min(top.bid, top.ask, top.bid_qty, top.ask_qty) <= 0:", "        if min(top.bid, top.ask, top.bid_qty, top.ask_qty) < 0:", "zero quote no longer counted"),
    m("T10-02", ST, "        if last is not None and top.update_id <= last:\n            if top.update_id < last:", "        if last is not None and top.update_id < last:\n            if top.update_id < last:", "duplicate top (same id) stored again"),
    m("T10-03", ST, "            if top.update_id < last:\n                self._counters.id_regressions += 1", "            if top.update_id <= last:\n                self._counters.id_regressions += 1", "duplicate counted as regression"),
    m("T10-04", ST, "        if last is not None and tick.event_ms < last:", "        if last is not None and tick.event_ms <= last:", "equal mark event time refused"),
    m("T10-05", ST, "        meta.activity.observe(receipt.mono_ns)\n", "", "activity rate never observes a change"),
    m("T10-06", ST, "            top_throttled=source_class is SourceClass.THROTTLED,", "            top_throttled=source_class is SourceClass.REALTIME,", "throttled flag inverted"),
    m("T10-07", ST, "        if top.source is DataSource.STREAM and self._is_overage(receipt, top.event_ms, sample=True):", "        if self._is_overage(receipt, top.event_ms, sample=True):", "REST rows are age checked"),
    m("T10-08", ST, "        if venue_tag is not None and venue_tag != _VENUE_TAGS[record.venue]:", "        if venue_tag is not None and venue_tag == _VENUE_TAGS[record.venue]:", "venue tag check inverted"),
    m("T10-09", ST, "            self._counters.age_unchecked += 1\n            return False", "            self._counters.age_unchecked += 1\n            return True", "element without clock estimate dropped as overage"),
    m("T10-10", ST, "                tick, receipt, connection, sample=not sampled", "                tick, receipt, connection, sample=True", "every array element samples the lag"),
    m("T10-11", ST, "            meta.top_connection = None\n            meta.last_top_id = None", "            meta.top_connection = None", "id guard of the top not reset after a link loss"),
    m("T10-12", ST, "            meta.mark_connection = None\n            meta.last_mark_event_ms = None", "            meta.mark_connection = None", "id guard of the mark not reset after a link loss"),
    m("T10-13", ST, "        if connection is None:\n            meta.tracked_since_ns = self._clock.monotonic_ns()", "        if connection is None:\n            pass", "tracked-since not restarted by invalidate_all"),
    m("T10-14", ST, "        self._epoch += 1\n", "", "invalidation epoch never advances"),
    m("T10-15", ST, "        self._verdicts.clear()\n        self._global = None", "        self._global = None", "published symbol verdicts survive an invalidation"),
    m("T10-16", ST, "        self._verdicts.clear()\n        self._global = None", "        self._verdicts.clear()", "published global verdict survives an invalidation"),
    m("T10-17", ST, "            if record.venue is listing.venue and symbol not in fresh", "            if symbol not in fresh", "set_listing removes the other host's symbols"),
    m("T10-18", ST, "            elif existing.record != record:", "            elif existing.record == record:", "changed records never updated"),
    m("T10-19", ST, "        if stored is not None and now - stored.as_of_mono_ns <= self._verdict_max_age_ns:\n            return stored\n        return aggregate_symbol(", "        if stored is not None and now - stored.as_of_mono_ns < self._verdict_max_age_ns:\n            return stored\n        return aggregate_symbol(", "verdict age limit exclusive"),
    m("T10-20", ST, "VERDICT_MAX_AGE_NS: Final = 5 * NS_PER_S", "VERDICT_MAX_AGE_NS: Final = 500 * NS_PER_S", "stale published verdicts served for 500 s"),
    m("T10-21", ST, "        if stored is not None and now - stored.as_of_mono_ns <= self._verdict_max_age_ns:\n            return stored\n        return aggregate_global(", "        if stored is not None:\n            return stored\n        return aggregate_global(", "global verdict never expires"),
    m("T10-22", ST, "        self._set_book_fields(symbol, book.state, book.last_update_id if book.is_usable else None)", "        self._set_book_fields(symbol, book.state, book.last_update_id)", "unusable book still publishes its last update id"),
    m("T10-23", ST, "        self._counters.klines_seen += 1\n", "", "klines never counted"),
    m("T10-24", ST, "        self._counters.overflow_resyncs += 1\n        self.note_resync(symbol)", "        self._counters.overflow_resyncs += 1", "overflow resync not counted as a resync"),
    m("T10-25", ST, "        for symbol in members:\n            self._snapshots[symbol] = replace(\n                self._snapshots[symbol], session=state, session_received_mono_ns=receipt.mono_ns\n            )", "        for symbol in []:\n            self._snapshots[symbol] = replace(\n                self._snapshots[symbol], session=state, session_received_mono_ns=receipt.mono_ns\n            )", "session never reaches the members of its group"),
    m("T10-26", ST, "        if record is None:\n            self._counters.ghost_rows += 1\n            self._ghosts.record(symbol)\n            return ApplyResult.GHOST", "        if record is None:\n            self._ghosts.record(symbol)\n            return ApplyResult.GHOST", "ghost rows not counted"),
    m("T10-27", ST, "            self._counters.st_mismatches += 1\n", "", "st mismatches not counted"),
    m("T10-28", ST, "        if not record.is_trading:\n            return excluded_verdict(\n                symbol,\n                now,\n                family=record.family,", "        if False:\n            return excluded_verdict(\n                symbol,\n                now,\n                family=record.family,", "non-trading symbol not excluded by the view"),
    m("T10-29", UN, "ROLLOVER_WINDOW_MS: Final = 600_000", "ROLLOVER_WINDOW_MS: Final = 60_000", "rollover window 1 min not 10"),
    m("T10-30", UN, "        return any(abs(moment - now_ms) <= ROLLOVER_WINDOW_MS for moment in self._delivery_ms)", "        return any(abs(moment - now_ms) < ROLLOVER_WINDOW_MS for moment in self._delivery_ms)", "rollover window exclusive"),
    m("T10-31", UN, "        return min(base, ROLLOVER_REFRESH_S) if self.rollover_active(now_utc_ns) else base", "        return max(base, ROLLOVER_REFRESH_S) if self.rollover_active(now_utc_ns) else base", "rollover refresh uses max"),
    m("T10-32", UN, "        return now_mono_ns - fetched >= self.refresh_interval_s(now_utc_ns) * NS_PER_S", "        return now_mono_ns - fetched > self.refresh_interval_s(now_utc_ns) * NS_PER_S", "refresh due exclusive"),
    m("T10-33", UN, "LISTING_MAX_AGE_FACTOR: Final = 3", "LISTING_MAX_AGE_FACTOR: Final = 2", "listing max age twice the refresh"),
    m("T10-34", UN, "            elif len(self._watched) >= self._max_watched:", "            elif len(self._watched) > self._max_watched:", "watch set may exceed its limit by one"),
    m("T10-35", UN, "            moment for moment in self._delivery_ms if moment >= fetched_ms - ROLLOVER_WINDOW_MS", "            moment for moment in self._delivery_ms", "past delivery dates never forgotten"),
    m("T10-36", UN, "            elif not record.is_trading:\n                not_trading.append(symbol)", "            elif False:\n                not_trading.append(symbol)", "a non-trading symbol can be watched"),
    m("T10-37", UN, "            if before.contract_type_raw != after.contract_type_raw:", "            if before.contract_type_raw == after.contract_type_raw:", "relabel detection inverted"),
    m("T10-38", UN, "        for symbol in unwatched:\n            del self._watched[symbol]", "        for symbol in []:\n            del self._watched[symbol]", "removed symbols stay in the watch set"),
    m("T10-39", UN, "        if len(matches) == 1:\n            resolved.append((role, matches[0]))", "        if len(matches) >= 1:\n            resolved.append((role, matches[0]))", "ambiguous reference role resolved"),
    m("T10-40", UN, "            record.is_trading\n            and record.family is self.family", "            record.family is self.family", "non-trading record fills a reference role"),
    m("T10-41", UN, "            for item in listing.records\n            if item.is_delivery and item.delivery_ms is not None", "            for item in listing.records\n            if item.is_delivery or item.delivery_ms is not None", "non-delivery contracts feed the rollover dates"),
    m("T10-42", UN, "MAX_CHANGE_LOG: Final = 200", "MAX_CHANGE_LOG: Final = 20", "change log bound 20"),
    m("T10-43", FD, "        if len(self._latest) >= self._maxlen:\n            del self._latest[next(iter(self._latest))]", "        if len(self._latest) > self._maxlen:\n            del self._latest[next(iter(self._latest))]", "conflating feed exceeds maxlen by one"),
    m("T10-44", FD, "        if len(self._fifo) >= self._maxlen:\n            self._fifo.popleft()", "        if len(self._fifo) > self._maxlen:\n            self._fifo.popleft()", "drop-oldest feed exceeds maxlen by one"),
    m("T10-45", FD, "        if len(self._fifo) >= self._maxlen:\n            self._rejected += 1", "        if len(self._fifo) > self._maxlen:\n            self._rejected += 1", "never-drop feed exceeds maxlen by one"),
    m("T10-46", FD, "            self._latest[key] = item\n            self._conflated += 1", "            self._latest[key] = item", "conflated items not counted"),
    m("T10-47", FD, "            self._fifo.popleft()\n            self._dropped += 1", "            self._fifo.popleft()", "dropped items not counted"),
    m("T10-48", FD, "        self._high_water = max(self._high_water, len(self))", "        self._high_water = len(self)", "high water is not a running maximum"),
    m("T10-49", FD, "            del self._latest[key]\n            self._latest[key] = item", "            self._latest[key] = item", "conflated key keeps its old position"),
    m("T10-50", FD, "        if outcome is not PublishOutcome.REJECTED_INCOMPLETE:\n            self._wake_one()", "        self._wake_one()", "a rejected item wakes a getter"),
    m("T10-51", FD, "            self._rejected += 1\n            self._incomplete.add(key)", "            self._rejected += 1", "rejected series not marked incomplete"),
    m("T10-52", FD, "        high_water=max((item.high_water for item in items), default=0),", "        high_water=sum(item.high_water for item in items),", "summed high water"),
    m("T10-53", FD, "        if type(maxlen) is not int or maxlen < 1:", "        if type(maxlen) is not int or maxlen < 0:", "maxlen 0 accepted"),
    m("T10-54", FD, "                if len(self) and not waiter.cancelled():\n                    self._wake_one()", "                if False:\n                    self._wake_one()", "cancelled getter swallows a wake-up"),
    m("T10-55", FD, "            item = self._fifo.popleft()\n        self._delivered += 1", "            item = self._fifo.pop()\n        self._delivered += 1", "feed delivers newest first"),
    m("T10-56", LM, "        delay_ms = max(0, woke_mono_ns - expected_mono_ns) / NS_PER_MS", "        delay_ms = (woke_mono_ns - expected_mono_ns) / NS_PER_MS", "loop delay may be negative"),
    m("T10-57", LM, "                expected = woke + self._period_ns", "                expected += self._period_ns", "catch-up ramp after a stall"),
    m("T10-58", LM, "LOOP_TICK_NS: Final = 100 * NS_PER_MS", "LOOP_TICK_NS: Final = 10 * NS_PER_MS", "tick period 10 ms"),
    m("T10-59", LM, "        if estimate is None or estimate.offset_ns is None or uncertainty is None:\n            self._offset_ns = None", "        if estimate is None:\n            self._offset_ns = None", "an unusable estimate keeps the old offset"),
    m("T10-60", LM, "        self._tracker.add(received_mono_ns, lag)\n        return lag", "        return lag", "lag sample never recorded"),
    m("T10-61", LM, "            self.unmeasured += 1\n            return None", "            return None", "unmeasured samples not counted"),
    m("T10-62", HL, "        if len(self._samples) < self._limit:\n            text = safe_sample", "        if len(self._samples) <= self._limit:\n            text = safe_sample", "tally keeps one sample too many"),
    m("T10-63", HL, "            if text not in self._samples:\n                self._samples.append(text)", "            self._samples.append(text)", "tally keeps repeated samples"),
    m("T10-64", HL, "sorted(((symbol, count) for symbol, count in resyncs.items() if count > 0), key=_by_count)", "sorted(((symbol, count) for symbol, count in resyncs.items() if count > 0), key=lambda e: e[0])", "resync table not most-first"),
]
