D = "tests/unit/marketdata/"
FAST = [D + n for n in (
    "test_publisher.py", "test_reconcile.py", "test_refresh.py", "test_clock_sync.py",
    "test_restmeter.py", "test_events.py",
)]
SESS = [D + n for n in ("test_session.py", "test_hub_startup.py", "test_hub_api.py", "test_hub_verdicts.py")]
ALL = FAST + SESS
PB = "src/trader/marketdata/publisher.py"
RC = "src/trader/marketdata/reconcile.py"
RF = "src/trader/marketdata/refresh.py"
CS = "src/trader/marketdata/clock_sync.py"
RM = "src/trader/marketdata/restmeter.py"
EV = "src/trader/marketdata/events.py"
SE = "src/trader/marketdata/session.py"


def m(id, file, old, new, what, tests=FAST, **kw):
    d = {"id": id, "area": "T13", "file": file, "old": old, "new": new, "what": what, "tests": tests}
    d.update(kw)
    return d


MUTANTS = [
    m("T13-01", PB, "    return top.update_id if book is None else max(top.update_id, book)", "    return top.update_id", "a silent depth stream hides behind a lively top"),
    m("T13-02", PB, "            if raw.state.rank > DataState.QUIET.rank and not raw.enter_hold_ms:", "            if raw.state.rank > DataState.LAGGING.rank and not raw.enter_hold_ms:", "an input that was never good enters the hysteresis in LAGGING"),
    m("T13-03", PB, "    return session is not None and session.is_no_trading and session.contains(context.present_ms)", "    return session is not None and session.is_no_trading", "an ended session still annotates"),
    m("T13-04", PB, "            heartbeat_ok=mark.state.rank <= DataState.LAGGING.rank,", "            heartbeat_ok=mark.state.rank < DataState.LAGGING.rank,", "a LAGGING (REST) mark is no heartbeat"),
    m("T13-05", PB, "candles=series is not None)", "candles=True)", "candles always critical"),
    m("T13-06", PB, "        exchange_now_ms = None if offset is None else host_ms + offset // NS_PER_MS", "        exchange_now_ms = None if offset is None else host_ms - offset // NS_PER_MS", "exchange time subtracts the offset"),
    m("T13-07", PB, "    if not scored or any(item.own_state is not DataState.UNKNOWN for item in scored):\n        return None", "    if not scored or all(item.own_state is not DataState.UNKNOWN for item in scored):\n        return None", "nothing-proven rule inverted"),
    m("T13-08", PB, "        if epoch != self._epoch:\n            self._epoch = epoch\n            self._since = now_mono_ns", "        if epoch < 0:\n            self._epoch = epoch\n            self._since = now_mono_ns", "a new epoch never starts a repair"),
    m("T13-09", PB, "            scored=len(stored) - unknown,", "            scored=len(stored),", "scored counts the unknown listings"),
    m("T13-10", PB, "            key = (verdict.state, verdict.gate_open)\n            if self._shown.get(symbol) != key:", "            key = (verdict.state, True)\n            if self._shown.get(symbol) != key:", "a gate change is no change"),
    m("T13-11", PB, "            tracking_since_mono_ns=context.now if since is None else since,", "            tracking_since_mono_ns=context.now,", "tracking start always now"),
    m("T13-12", PB, "        if book_link is not None:\n            dependencies.append(book_link)", "        if False:\n            dependencies.append(book_link)", "the book link does not feed the connection verdict"),
    m("T13-13", PB, "    return max(verdicts, key=_rank_of)", "    return min(verdicts, key=_rank_of)", "worst input is the best"),
    m("T13-14", PB, "                resync_pending=self._resume(now), estimator=estimate, step_detected=False", "                resync_pending=False, estimator=estimate, step_detected=False", "pending resume never reaches the verdict"),
    m("T13-15", PB, "        top_link = UNIVERSE_TOP_LINK if links is None or links.top is None else links.top", "        top_link = UNIVERSE_TOP_LINK", "a symbol's top link is always the universe link"),
    m("T13-16", PB, "requirements = SymbolRequirements(book=record.symbol in watched,", "requirements = SymbolRequirements(book=False,", "the book is never critical"),
    m("T13-17", PB, "            if self._shown.get(symbol) != key:\n                changed.append(symbol)", "            if False:\n                changed.append(symbol)", "changes never reported"),
    m("T13-18", PB, "        if since is not None and repaired_since(since):\n            self._since = None", "        if since is not None and not repaired_since(since):\n            self._since = None", "repair test inverted"),
    m("T13-19", RC, "FAILURE_RETRY_NS: Final = 10 * NS_PER_S", "FAILURE_RETRY_NS: Final = 1 * NS_PER_S", "failed read retried after 1 s"),
    m("T13-20", RC, "THROTTLE_DEFAULT_WAIT_NS: Final = 30 * NS_PER_S", "THROTTLE_DEFAULT_WAIT_NS: Final = 3 * NS_PER_S", "reconcile throttle default 3 s"),
    m("T13-21", RC, "BAN_DEFAULT_WAIT_NS: Final = 120 * NS_PER_S", "BAN_DEFAULT_WAIT_NS: Final = 12 * NS_PER_S", "reconcile ban default 12 s"),
    m("T13-22", RC, "FOLLOW_UP_SLACK_NS: Final = NS_PER_S", "FOLLOW_UP_SLACK_NS: Final = 0", "no slack after the grace"),
    m("T13-23", RC, "MAX_PENDING: Final = 4096", "MAX_PENDING: Final = 4", "pending follow-ups bound 4"),
    m("T13-24", RC, "RECOVERY_WINDOW_NS: Final = 3600 * NS_PER_S", "RECOVERY_WINDOW_NS: Final = 360 * NS_PER_S", "recovery window 6 minutes"),
    m("T13-25", RC, "ROWS_PER_SYMBOL: Final = 2", "ROWS_PER_SYMBOL: Final = 1", "one proof row per symbol"),
    m("T13-26", RC, "        top_ahead=local is not None and rest_id > local,", "        top_ahead=local is not None and rest_id >= local,", "an equal REST id is ahead"),
    m("T13-27", RC, "        book_behind=book_id is not None and rest_id > book_id,", "        book_behind=book_id is not None and rest_id >= book_id,", "an equal REST id is ahead of the book"),
    m("T13-28", RC, "    if book is None or book.last_update_id != row.update_id or not book.bids or not book.asks:", "    if book is None or book.last_update_id == row.update_id or not book.bids or not book.asks:", "book compared at the wrong id"),
    m("T13-29", RC, "        and first.ask_qty == second.ask_qty\n", "", "ask quantity not compared"),
    m("T13-30", RC, "        if book_id is not None and row.update_id <= book_id and self._books.has_target(symbol):", "        if book_id is not None and row.update_id < book_id and self._books.has_target(symbol):", "a REST row equal to the book id does not verify it"),
    m("T13-31", RC, "        while times and now - times[0] >= RECOVERY_WINDOW_NS:", "        while times and now - times[0] > RECOVERY_WINDOW_NS:", "recovery window boundary"),
    m("T13-32", RC, "        if len(times) >= self._settings.max_recoveries_per_hour:\n            return False", "        if len(times) > self._settings.max_recoveries_per_hour:\n            return False", "one recovery too many per hour"),
    m("T13-33", RC, "            for each in VENUES:  # one pool pays for both hosts\n                self._next_at[each] = max(self._next_at.get(each, 0), now + wait)", "            self._next_at[venue] = max(self._next_at.get(venue, 0), now + wait)", "a pool refusal stops only one host"),
    m("T13-34", RC, "        elif fault is MarketRestFault.REJECTED:\n            self._next_at[venue] = now + self._settings.interval_ns", "        elif fault is MarketRestFault.REJECTED:\n            self._next_at[venue] = now + FAILURE_RETRY_NS", "a rejected read retried like a transient one"),
    m("T13-35", RC, "            while rows and rows[0].verified_at_mono_ns < horizon:", "            while rows and rows[0].verified_at_mono_ns <= horizon:", "proof expiry boundary"),
    m("T13-36", RC, "        self._next_at[venue] = now + self._settings.interval_ns\n        self._counters.passes += 1", "        self._next_at[venue] = now\n        self._counters.passes += 1", "no wait after a successful read"),
    m("T13-37", RC, "            if record is None or record.venue is not venue:", "            if record is None:", "rows of the other host accepted"),
    m("T13-38", RC, "                or row.verified_at_mono_ns != item.verified_at_mono_ns", "                or row.verified_at_mono_ns == item.verified_at_mono_ns", "follow-up of a replaced row"),
    m("T13-39", RC, "            self._settings.grace_throttled_ns if snapshot.top_throttled else self._settings.grace_ns", "            self._settings.grace_ns if snapshot.top_throttled else self._settings.grace_throttled_ns", "follow-up graces swapped"),
    m("T13-40", RC, "            source_class=SourceClass.REALTIME,\n            connection=None,", "            source_class=SourceClass.THROTTLED,\n            connection=None,", "reseeded top labelled throttled"),
    m("T13-41", RC, "            self._reseed(row, now)\n            self._counters.reseeds += 1", "            self._counters.reseeds += 1", "a stream that is behind is not reseeded"),
    m("T13-42", RC, "        if self.interval_ns >= self.max_age_ns:", "        if self.interval_ns > self.max_age_ns:", "a proof that expires with the next one"),
    m("T13-43", RC, "        elif not self._recovery_allowed(symbol, now):\n            self._counters.recoveries_limited += 1", "        elif False:\n            self._counters.recoveries_limited += 1", "recoveries not rationed"),
    m("T13-44", RF, "SCHEDULE_REFRESH_NS: Final = 30 * 60 * NS_PER_S", "SCHEDULE_REFRESH_NS: Final = 3 * 60 * NS_PER_S", "schedule read every 3 minutes"),
    m("T13-45", RF, "SESSION_FRESH_NS: Final = 120 * NS_PER_S", "SESSION_FRESH_NS: Final = 12 * NS_PER_S", "stream session fresh for 12 s only"),
    m("T13-46", RF, "FALLBACK_PERIOD_NS: Final = 10 * NS_PER_S", "FALLBACK_PERIOD_NS: Final = 1 * NS_PER_S", "mark fallback every second"),
    m("T13-47", RF, "RETRY_INITIAL_NS: Final = 5 * NS_PER_S", "RETRY_INITIAL_NS: Final = 500 * NS_PER_MS", "refresh retry starts at 0.5 s"),
    m("T13-48", RF, "RETRY_MAX_NS: Final = 60 * NS_PER_S", "RETRY_MAX_NS: Final = 6 * NS_PER_S", "refresh retry cap 6 s"),
    m("T13-49", RF, "RETRY_MAX_EXPONENT: Final = 4", "RETRY_MAX_EXPONENT: Final = 1", "refresh retry stops doubling after 1"),
    m("T13-50", RF, "        return BAN_DEFAULT_WAIT_NS if banned else THROTTLE_DEFAULT_WAIT_NS", "        return THROTTLE_DEFAULT_WAIT_NS if banned else BAN_DEFAULT_WAIT_NS", "ban and throttle defaults swapped"),
    m("T13-51", RF, "        if held is not None and now - held[1] <= SESSION_FRESH_NS:", "        if held is not None and now - held[1] < SESSION_FRESH_NS:", "session freshness boundary"),
    m("T13-52", RF, "        if now_mono_ns - self._dead_since < self._dead_after_ns or now_mono_ns < self._next_poll:", "        if now_mono_ns - self._dead_since <= self._dead_after_ns or now_mono_ns < self._next_poll:", "fallback dead-after boundary"),
    m("T13-53", RF, "        if self._alive():\n            self._dead_since = None\n            return", "        if self._alive():\n            return", "a recovered heartbeat does not end the fallback"),
    m("T13-54", RF, "            waiting = now_mono_ns < self._retry_at.get(venue, 0)", "            waiting = now_mono_ns <= self._retry_at.get(venue, 0)", "retry wait boundary"),
    m("T13-55", RF, "        self._next_poll = max(self._next_poll, self._clock.monotonic_ns() + FALLBACK_PERIOD_NS)", "        self._next_poll = self._clock.monotonic_ns()", "fallback not paced"),
    m("T13-56", CS, "RETRY_INITIAL_NS: Final = 5 * NS_PER_S", "RETRY_INITIAL_NS: Final = NS_PER_S // 2", "clock retry starts at 0.5 s"),
    m("T13-57", CS, "RETRY_MAX_NS: Final = 60 * NS_PER_S", "RETRY_MAX_NS: Final = 6 * NS_PER_S", "clock retry cap 6 s"),
    m("T13-58", CS, "RETRY_MAX_EXPONENT: Final = 4", "RETRY_MAX_EXPONENT: Final = 1", "clock retry stops doubling after 1"),
    m("T13-59", CS, "        self._lag.set_estimate(None)\n        self._last_round_ns = None", "        self._last_round_ns = None", "the lag monitor keeps the old offset after an invalidation"),
    m("T13-60", CS, "        if last_round is None or not usable or now - last_round >= interval_ns:", "        if last_round is None or now - last_round >= interval_ns:", "an unusable estimate does not trigger a round"),
    m("T13-61", CS, "        if last_round is None or not usable or now - last_round >= interval_ns:", "        if last_round is None or not usable or now - last_round > interval_ns:", "resync interval boundary"),
    m("T13-62", CS, "                abort_round=error.fault in _ABORTING_FAULTS,", "                abort_round=False,", "a throttle does not abort the clock round"),
    m("T13-63", CS, "        self._next_attempt_ns = now + min(RETRY_MAX_NS, RETRY_INITIAL_NS << exponent)", "        self._next_attempt_ns = now + RETRY_INITIAL_NS", "clock retry never backs off"),
    m("T13-64", RM, "        if self._window.add(host, now, max(0, now - began_mono_ns) / NS_PER_MS):", "        if self._window.add(host, now, (now - began_mono_ns) / NS_PER_MS * 2):", "round trip doubled"),
    m("T13-65", RM, "        if venue is ContractVenue.COIN_M:\n            self._note(HOST_DAPI, began)\n        return batch\n\n    async def fetch_mark_prices", "        self._note(HOST_DAPI, began)\n        return batch\n\n    async def fetch_mark_prices", "a large fapi body counted as a round trip"),
    m("T13-66", RM, "        listing = None", "        listing = None", "placeholder"),
    m("T13-67", EV, "MAX_SUBSCRIPTIONS: Final = 64", "MAX_SUBSCRIPTIONS: Final = 4", "subscription bound 4"),
    m("T13-68", EV, "MAX_EVENT_QUEUE: Final = 100_000", "MAX_EVENT_QUEUE: Final = 100", "queue bound 100"),
    m("T13-69", EV, "        if len(self._subscriptions) >= self._max:", "        if len(self._subscriptions) > self._max:", "one subscription too many"),
    m("T13-70", EV, "        return self._feed.publish(event, (event.kind, event.symbol))", "        return self._feed.publish(event, event.kind)", "events conflate across symbols"),
    m("T13-71", EV, "        return self._symbols is None or event.symbol is None or event.symbol in self._symbols", "        return self._symbols is None or event.symbol in self._symbols", "global events dropped by a symbol filter"),
    m("T13-72", SE, "RESTART_DELAY_NS: Final = 5 * NS_PER_S", "RESTART_DELAY_NS: Final = 50 * NS_PER_MS", "crashed job restarts after 50 ms", tests=ALL),
    m("T13-73", SE, "STOP_WAIT_S: Final = 40", "STOP_WAIT_S: Final = 4", "stop waits 4 s", tests=ALL),
    m("T13-74", SE, "STREAM_START_PATIENCE_NS: Final = 10 * NS_PER_S", "STREAM_START_PATIENCE_NS: Final = 1 * NS_PER_S", "streams start 1 s after the first listing", tests=ALL),
    m("T13-75", SE, "RESUBSCRIBE_PAUSE_NS: Final = 5 * NS_PER_S", "RESUBSCRIBE_PAUSE_NS: Final = 500 * NS_PER_MS", "resubscribe pause 0.5 s", tests=ALL),
    m("T13-76", SE, "RESUBSCRIBE_MIN_INTERVAL_NS: Final = 60 * NS_PER_S", "RESUBSCRIBE_MIN_INTERVAL_NS: Final = 6 * NS_PER_S", "resubscribe interval 6 s", tests=ALL),
    m("T13-77", SE, "        patient = first is not None and now_mono_ns - first >= STREAM_START_PATIENCE_NS", "        patient = first is not None and now_mono_ns - first > STREAM_START_PATIENCE_NS", "patience boundary", tests=ALL),
    m("T13-78", SE, "            if item.phase is not LinkPhase.LIVE or stamp is None or stamp < since_mono_ns:", "            if item.phase is not LinkPhase.LIVE or stamp is None or stamp <= since_mono_ns:", "repair stamp boundary", tests=ALL),
    m("T13-79", SE, "            if proof is None or proof < since_mono_ns:", "            if proof is None or proof <= since_mono_ns:", "repair proof boundary", tests=ALL),
    m("T13-80", SE, "        if last is not None and now - last < RESUBSCRIBE_MIN_INTERVAL_NS:", "        if last is not None and now - last <= RESUBSCRIBE_MIN_INTERVAL_NS:", "resubscribe interval boundary", tests=ALL),
    m("T13-81", SE, "        due = [symbol for symbol, until in self._paused.items() if now >= until]", "        due = [symbol for symbol, until in self._paused.items() if now > until]", "pause end boundary", tests=ALL),
    m("T13-82", SE, "            uncertainty_ms=-(-estimate.uncertainty_ns // NS_PER_MS),", "            uncertainty_ms=estimate.uncertainty_ns // NS_PER_MS,", "uncertainty rounded down", tests=ALL),
    m("T13-83", SE, "        self._reconciler.reset()\n        self._clock_sync.invalidate()", "        self._clock_sync.invalidate()", "proofs survive an invalidation", tests=ALL),
    m("T13-84", SE, "        self._reconciler.reset()\n        self._clock_sync.invalidate()", "        self._reconciler.reset()", "clock offset survives an invalidation", tests=ALL),
    m("T13-85", SE, "        facts = self._supervisor.link_facts().get(UNIVERSE_MARK_LINK)\n        if facts is None:\n            return False", "        facts = self._supervisor.link_facts().get(UNIVERSE_MARK_LINK)\n        if facts is None:\n            return True", "an absent mark link counts as a live heartbeat", tests=ALL),
    m("T13-86", SE, "            if state.ready or now >= deadline:", "            if state.ready or now > deadline:", "readiness deadline boundary", tests=ALL),
    m("T13-87", SE, "        names = self._settings.book_watch_symbols or self._tracker.reference_symbols().symbols", "        names = self._tracker.reference_symbols().symbols or self._settings.book_watch_symbols", "user's watch list ignored", tests=ALL),
    m("T13-88", SE, "        if self._store.counters.marks_applied == 0:\n            missing.append(\"mark_heartbeat\")", "        if False:\n            missing.append(\"mark_heartbeat\")", "ready without a mark heartbeat", tests=ALL),
    m("T13-89", SE, "        if self._streaming:\n            return\n        held = ", "        held = ", "streaming can start twice", tests=ALL),
    m("T13-90", SE, "        if last is not None and now - last < RESUBSCRIBE_MIN_INTERVAL_NS:\n            return False\n        self._paused[symbol] = now + RESUBSCRIBE_PAUSE_NS", "        if last is not None and now - last < RESUBSCRIBE_MIN_INTERVAL_NS:\n            return False\n        self._paused[symbol] = now", "paused symbol resumes at once", tests=ALL),
]
MUTANTS = [x for x in MUTANTS if x["id"] != "T13-66"]
