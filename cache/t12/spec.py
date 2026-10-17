import json

BS = "src/trader/marketdata/book_sync.py"
TC = "src/trader/marketdata/topcheck.py"
RS = "src/trader/marketdata/resync.py"
SN = "src/trader/marketdata/snapshots.py"
IN = "src/trader/marketdata/ingest.py"
SU = "src/trader/marketdata/supervisor.py"
ST = "src/trader/marketdata/settings.py"
CO = "src/trader/config/consistency.py"
OB = "src/trader_domain/order_book.py"
D = "tests/unit/marketdata/"
ALL = [
    D + f
    for f in (
        "test_topcheck.py",
        "test_resync.py",
        "test_book_sync_core.py",
        "test_book_sync_generations.py",
        "test_book_sync_replay.py",
        "test_snapshots.py",
        "test_book_sync_hub.py",
        "test_book_hooks.py",
        "test_settings.py",
    )
] + ["tests/unit/domain/test_order_book_withdraw.py", "tests/unit/config/test_hub_keys.py"]
M = []


def m(label, path, old, new, tests=None):
    M.append(dict(label=label, path=path, old=old, new=new, tests=tests or ALL))


# --- the mutations named by the plan (T12) ---
m("P1 link not live ignored", BS, "if not generation.live or now < build.fetch_after_ns:", "if now < build.fetch_after_ns:")
m("P1b snapshot requested without an event or quiet time", BS, "ready = build.book.buffered_events > 0 or (", "ready = True or (")
m("P2 unlimited snapshots in flight", SN, "self._slots = asyncio.Semaphore(max_in_flight)", "self._slots = asyncio.Semaphore(1000)")
m("P3 resync cap removed", RS, "if len(window) >= allowed:", "if False:")
m("P4 no rebuild after reconnect", BS, "        self._counters.links_lost += 1\n        self._drop_link(link)", "        self._counters.links_lost += 1")
m("P5 top check without u alignment", TC, "cover = self._covering(entry.update_id)", "cover = tickers[-1]")
m("P6 top check immediate, not late-binding", TC, "while pending and pending[0].update_id < newest:", "while pending and pending[0].update_id <= newest:")
m("P7 refusal turned into a retry loop", BS, "build.fetch_after_ns = now + wait", "build.fetch_after_ns = now")
m("P8 SEEDED never leaving (stuck check off)", BS, "and entry.seeded_ignored > 0", "and False")
# --- additional ones ---
m("A1 refusal wait ignored", BS, "wait = max(wait, outcome.retry_after_ns or REFUSAL_DEFAULT_WAIT_NS)", "wait = wait")
m("A2 quiet seed time zero", BS, "QUIET_SEED_NS: Final = 5 * NS_PER_S", "QUIET_SEED_NS: Final = 0 * NS_PER_S")
m("A3 ignored streak >= to >", BS, "elif entry.ignored_streak >= MAX_CONSECUTIVE_IGNORED:", "elif entry.ignored_streak > MAX_CONSECUTIVE_IGNORED:")
m("A4 ignored streak not reset", BS, "            entry.ignored_streak = 0\n            entry.seeded_since_ns = None", "            entry.seeded_since_ns = None")
m("A5 stale loads >= to >", BS, "if build.stale_loads >= MAX_SNAPSHOT_ATTEMPTS:", "if build.stale_loads > MAX_SNAPSHOT_ATTEMPTS:")
m("A6 seeded deadline > to >=", BS, "and now - entry.seeded_since_ns > self._align_deadline_ns", "and now - entry.seeded_since_ns >= self._align_deadline_ns")
m("A7 withdrawn book keeps serving", BS, 'serving.mark_desync(f"withdrawn: {reason.value}")', "pass")
m("A8 common cause reported more than once", BS, "        if generation.fault_reported:\n            return\n", "")
m("A9 resync counter not told to the store", BS, "        self._store.note_resync(entry.target.symbol)\n", "")
m("A10 limited_until not kept", BS, "            entry.limited_until_ns = decision.start_at_ns\n", "")
m("A11 top mismatch limit >= to >", BS, "if entry.topcheck.streak >= TOPCHECK_MISMATCH_LIMIT:", "if entry.topcheck.streak > TOPCHECK_MISMATCH_LIMIT:")
m("A12 throttled tickers used for the check", BS, "if event.stream in source.throttled:\n            return", "if False:\n            return")
m("A13 complete side refreshed too", BS, "return (len(view.bids) < need and not view.complete_bid) or (", "return (len(view.bids) < need) or (")
m("A14 refresh interval ignored", BS, "if last is not None and now - last < REFRESH_MIN_INTERVAL_NS:", "if False:")
m("A15 failed refresh escalates", BS, "if build.purpose is BuildPurpose.REFRESH and serving is not None and serving.is_usable:", "if False:")
m("A16 old generation kept after commit", BS, "        for key in [key for key in self._generations if key[0] == link and key[1] != generation]:\n            self._drop_generation(self._generations.pop(key))\n", "")
m("A17 stale generation admitted", BS, "if active is not None and number < active:", "if False:")
m("A18 requested limit not filled in", BS, "snapshot = replace(snapshot, requested_limit=request.limit)", "pass")
m("A19 overflow charged as an anomaly", BS, "if overflows > build.overflows_seen:", "if False:")
m("A20 abandon > to >=", BS, "if now - build.ticket_issued_ns > ABANDON_FACTOR * self._align_deadline_ns:", "if now - build.ticket_issued_ns >= ABANDON_FACTOR * self._align_deadline_ns:")
m("A21 venue tag not checked", BS, "if event.venue_tag is not None and event.venue_tag != _VENUE_TAGS[entry.target.venue]:", "if False:")
m("A22 facts without the resync count", BS, "            resyncs_in_window=self._resync.in_window(symbol, now_mono_ns),\n        )\n\n    def health", "            resyncs_in_window=0,\n        )\n\n    def health")
m("A23 finished build not verified", BS, "        entry.verified_ns = now\n        entry.ignored_streak = 0\n        entry.rebuild_at_ns = None", "        entry.ignored_streak = 0\n        entry.rebuild_at_ns = None")
m("A24 fetch deadline restart always", BS, "        if build.loads == 0:\n            build.first_request_ns = None", "        if True:\n            build.first_request_ns = None")
m("A25 generation ready when any book usable", BS, "usable = all(", "usable = any(")
m("A26 first erosion look immediate", BS, "        entry.last_refresh_check_ns = now  # the first look at erosion is a check interval away\n", "")
m("A27 note_verified accepts a withdrawn book", BS, "        if entry is None or entry.serving is None or not entry.serving.is_usable:\n            return False\n        entry.verified_ns = now_mono_ns", "        if entry is None or entry.serving is None:\n            return False\n        entry.verified_ns = now_mono_ns")
m("A28 serving fed while withdrawn", BS, "            if serving.is_usable:\n                self._apply_serving(entry, serving, delta, now)", "            if True:\n                self._apply_serving(entry, serving, delta, now)")
m("A29 rebuild at once removed", BS, "        elif decision.start_at_ns <= now:\n            entry.rebuild_at_ns = None\n            self._start_build(entry, BuildPurpose.RESYNC, now)  # repaired at once: lose no event\n        else:", "        else:")
m("A30 limited book not marked", BS, "                entry.serving.mark_resync_limited()\n", "")
m("A31 quiet timer not set at link_live", BS, "            if build is not None and build.quiet_at_ns is None:\n                build.quiet_at_ns = now + QUIET_SEED_NS\n\n    def link_lost", "            pass\n\n    def link_lost")
m("A32 buffered events not counted as ready", BS, "ready = build.book.buffered_events > 0 or (", "ready = False or (")
# topcheck
m("T1 covering <= to <", TC, "if ticker.update_id <= update_id:", "if ticker.update_id < update_id:")
m("T2 streak not reset by a match", TC, "                self._matched += 1\n                self._streak = 0\n", "                self._matched += 1\n")
m("T3 expiry > to >=", TC, "while pending and now_mono_ns - pending[0].recorded_ns > self._grace_ns:", "while pending and now_mono_ns - pending[0].recorded_ns >= self._grace_ns:")
m("T4 ticker regression not checked", TC, "if tickers and top.update_id <= tickers[-1].update_id:", "if False:")
m("T5 book regression not checked", TC, "if self._pending and update_id <= self._pending[-1].update_id:", "if False:")
m("T6 history never pruned by age", TC, "while len(tickers) > 1 and tickers[0].received_ns < horizon:", "while False:")
m("T7 pending not bounded", TC, "if len(self._pending) >= self._max_pending:", "if False:")
m("T8 uncovered counted as a match", TC, "            if cover is None:\n                self._uncovered += 1\n                results.append(CheckResult.UNCOVERED)", "            if cover is None:\n                self._uncovered += 1\n                self._matched += 1\n                self._streak = 0\n                results.append(CheckResult.MATCH)")
m("T9 bid quantity not compared", TC, "quote = _Quote(top.bid, top.bid_quantity, top.ask, top.ask_quantity)", "quote = _Quote(top.bid, Decimal(0), top.ask, top.ask_quantity)")
# resync
m("R1 backoff exponent off by one", RS, "BACKOFF_INITIAL_NS << (len(window) - 1)", "BACKOFF_INITIAL_NS << len(window)")
m("R2 refund removes one entry only", RS, "                window.pop()\n                self._refunded += 1", "                window.pop()\n                self._refunded += 1\n                break")
m("R3 limited_until without the slide", RS, "window[len(window) - allowed] + HOUR_NS", "0")
m("R4 common threshold without the floor", RS, "threshold = max(MIN_COMMON_BOOKS, math.ceil(self._settings.common_fraction * books_on_link))", "threshold = math.ceil(self._settings.common_fraction * books_on_link)")
m("R5 bursts pooled across links", RS, "return tuple(sorted({item.symbol for item in bursts if item.link == link}))", "return tuple(sorted({item.symbol for item in bursts}))")
m("R6 window prune <= to <", RS, "while window and window[0] <= horizon:", "while window and window[0] < horizon:")
m("R7 backoff cap removed", RS, "min(BACKOFF_MAX_NS, BACKOFF_INITIAL_NS << (len(window) - 1))", "BACKOFF_INITIAL_NS << (len(window) - 1)")
m("R8 cooloff ignored", RS, "now_ns + self._settings.cooloff_ns,", "now_ns,")
# snapshots
m("S1 no spacing", SN, "self._next_start_ns = now + self._spacing_ns", "self._next_start_ns = now")
m("S2 refusal does not block", SN, "            self._blocked_until_ns = max(self._blocked_until_ns, now + wait)\n", "")
m("S3 unwanted request still sent", SN, "            if not wanted(request):\n                self._skipped += 1\n                return None\n", "")
m("S4 pace ignores the block", SN, "earliest = max(self._next_start_ns, self._blocked_until_ns)", "earliest = self._next_start_ns")
m("S5 tasks not cancelled at stop", SN, "            for task in running:\n                task.cancel()\n", "")
m("S6 prepare always true", SN, "        return state is GenerationState.READY\n", "        return True\n")
m("S7 default wait not applied", SN, "            wait = wait or REFUSAL_DEFAULT_WAIT_NS\n", "")
m("S8 crash in serve not counted", SN, 'self._crashes.record(f"serve: {type(error).__name__}")', "pass")
# ingest / supervisor / order book / config
m("I1 sink only for real-time rows", IN, "            self._book_top_sink(event, receipt, source)", "            if not throttled:\n                self._book_top_sink(event, receipt, source)")
m("I2 restart ignores the generation", SU, "if current is None or current.generation != generation or current.session is None:", "if current is None or current.session is None:")
m("I3 restart without a session", SU, "if current is None or current.generation != generation or current.session is None:", "if current is None or current.generation != generation:")
m("I4 supervisor drops the book top sink", SU, "FrameIngest(parts.decoder, parts.store, parts.depth_sink, parts.book_top_sink)", "FrameIngest(parts.decoder, parts.store, parts.depth_sink)")
m("O1 mark_desync does nothing", OB, "        self._desync(reason[:_ANOMALY_CHARS])", "        pass")
m("C1 limit rule < to <=", CO, "limit < MIN_LEVELS_FACTOR * levels", "limit <= MIN_LEVELS_FACTOR * levels")
m("C2 watch rule > to >=", CO, "if len(set(named)) > most:", "if len(set(named)) >= most:")
m("C3 settings limit rule < to <=", ST, "if self.book_snapshot_limit < MIN_LEVELS_FACTOR * self.book_min_levels:", "if self.book_snapshot_limit <= MIN_LEVELS_FACTOR * self.book_min_levels:")
m("C4 settings allows duplicates", ST, "if len(set(self.book_watch_symbols)) != len(self.book_watch_symbols):", "if False:")
json.dump(M, open("C:/Users/NSDAA/CRYPTO/.cache/t12/spec.json", "w", encoding="utf-8"), indent=1)
print(len(M))
