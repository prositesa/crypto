import json, pathlib
D = "tests/unit/marketdata/"
ALL = [D + n for n in ("test_reconcile.py", "test_publisher.py", "test_clock_sync.py", "test_refresh.py",
       "test_restmeter.py", "test_events.py", "test_session.py", "test_hub_startup.py",
       "test_hub_verdicts.py", "test_hub_api.py")]
M = "src/trader/marketdata/"
spec = []
def add(label, f, old, new, tests=None, timeout=240):
    spec.append(dict(label=label, rel=M + f, old=old, new=new, tests=tests or ALL, timeout=timeout))
add("M31 REST equal to local is treated as ahead", "reconcile.py", "top_ahead=local is not None and rest_id > local,", "top_ahead=local is not None and rest_id >= local,")
add("M32 REST older than local is treated as ahead", "reconcile.py", "top_ahead=local is not None and rest_id > local,", "top_ahead=local is not None and rest_id != local,")
add("M33 REST equal to book id is treated as book behind", "reconcile.py", "book_behind=book_id is not None and rest_id > book_id,", "book_behind=book_id is not None and rest_id >= book_id,")
add("M34 publisher scores symbols that are not admitted", "publisher.py", "if admission is not Admission.SCORED:", "if False:")
add("M35 mismatch demands no resync", "reconcile.py", "            self._counters.mismatches += 1\n            if self._books.has_target(symbol) and", "            self._counters.mismatches += 1\n            if False and")
add("M36 symbols without a top are not seeded", "reconcile.py", "        if snapshot.top is None:\n            self._reseed(top, now)", "        if False:\n            self._reseed(top, now)")
add("M37 resubscribe not rationed", "session.py", "if last is not None and now - last < RESUBSCRIBE_MIN_INTERVAL_NS:", "if False:")
add("M38 no patience for the second listing", "session.py", "patient = first is not None and now_mono_ns - first >= STREAM_START_PATIENCE_NS", "patient = first is not None")
add("M39 wait_until_ready returns at once", "session.py", "if state.ready or now >= deadline:", "if True:")
add("M40 clock sync retries without backoff", "clock_sync.py", "exponent = min(self._failures - 1, RETRY_MAX_EXPONENT)", "exponent = 0")
add("M41 clock sync single probes removed", "clock_sync.py", "self._last_measure_ns is None or now - self._last_measure_ns >= self._probe_interval_ns", "False")
add("M42 trading schedule read only once", "refresh.py", "SCHEDULE_REFRESH_NS: Final = 30 * 60 * NS_PER_S", "SCHEDULE_REFRESH_NS: Final = 10**6 * NS_PER_S")
add("M43 resume tracker ignores a new epoch", "publisher.py", "        if epoch != self._epoch:\n            self._epoch = epoch", "        if False:\n            self._epoch = epoch")
add("M44 repair does not need a fresh REST proof", "session.py", "if proof is None or proof < since_mono_ns:", "if False:")
add("M45 replan ignores paused symbols", "session.py", "watched = tuple(s for s in self._tracker.watched if s not in self._paused)", "watched = self._tracker.watched")
add("M46 paused symbols are never resumed", "session.py", "        if due:\n            self._replan()", "        if False:\n            self._replan()")
add("M47 many broken books do not restart the link", "session.py", "        self._supervisor.restart_link(link, generation, f\"{len(symbols)} books broke together\")", "        pass")
add("M48 failed round does not back off", "clock_sync.py", "        self._failures += 1\n        exponent", "        exponent")
pathlib.Path(".cache/scratch/spec3.json").write_text(json.dumps(spec), encoding="utf-8")
print(len(spec))
