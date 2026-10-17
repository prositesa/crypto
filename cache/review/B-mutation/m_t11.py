D = "tests/unit/marketdata/"
PURE = [D + n for n in ("test_link.py", "test_subscriptions.py", "test_rotation.py", "test_ingest.py")]
SUP = [D + n for n in (
    "test_supervisor_core.py", "test_supervisor_reconnect.py", "test_supervisor_watchdog.py",
    "test_supervisor_lifecycle.py", "test_supervisor_rotation.py",
)]
ALL = PURE + SUP
LK = "src/trader/marketdata/link.py"
SB = "src/trader/marketdata/subscriptions.py"
RT = "src/trader/marketdata/rotation.py"
IG = "src/trader/marketdata/ingest.py"
SV = "src/trader/marketdata/supervisor.py"


def m(id, file, old, new, what, tests=ALL, **kw):
    d = {"id": id, "area": "T11", "file": file, "old": old, "new": new, "what": what, "tests": tests}
    d.update(kw)
    return d


MUTANTS = [
    m("T11-01", LK, "BACKOFF_FACTOR: Final = 2", "BACKOFF_FACTOR: Final = 3", "backoff tripled"),
    m("T11-02", LK, "JITTER_FLOOR: Final = 0.5", "JITTER_FLOOR: Final = 0.25", "jitter floor 0.25"),
    m("T11-03", LK, "            and now_mono_ns - self._live_since >= BACKOFF_RESET_AFTER_NS", "            and now_mono_ns - self._live_since > BACKOFF_RESET_AFTER_NS", "backoff reset after exactly 60 s inclusive"),
    m("T11-04", LK, "BACKOFF_RESET_AFTER_NS: Final = 60 * NS_PER_S", "BACKOFF_RESET_AFTER_NS: Final = 6 * NS_PER_S", "backoff resets after 6 s of uptime"),
    m("T11-05", LK, "HARD_FAULT_WAIT_NS: Final = 300 * NS_PER_S", "HARD_FAULT_WAIT_NS: Final = 30 * NS_PER_S", "hard fault wait 30 s"),
    m("T11-06", LK, "THROTTLE_DEFAULT_WAIT_NS: Final = 30 * NS_PER_S", "THROTTLE_DEFAULT_WAIT_NS: Final = 3 * NS_PER_S", "throttle default wait 3 s"),
    m("T11-07", LK, "BAN_DEFAULT_WAIT_NS: Final = 120 * NS_PER_S", "BAN_DEFAULT_WAIT_NS: Final = 12 * NS_PER_S", "ban default wait 12 s"),
    m("T11-08", LK, "    return min(retry_after_s, MAX_RETRY_AFTER_S) * NS_PER_S", "    return retry_after_s * NS_PER_S", "Retry-After not clamped to 3 days"),
    m("T11-09", LK, "    if retry_after_s is None or retry_after_s <= 0:", "    if retry_after_s is None or retry_after_s < 0:", "Retry-After of 0 honoured"),
    m("T11-10", LK, "            delay = max(_retry_after_ns(failure.retry_after_s, default), ordinary)", "            delay = _retry_after_ns(failure.retry_after_s, default)", "throttle wait may undercut the backoff"),
    m("T11-11", LK, "    if status is not None and status >= HTTP_SERVER_ERROR_FLOOR:", "    if status is not None and status > HTTP_SERVER_ERROR_FLOOR:", "HTTP 500 handshake is not a server error"),
    m("T11-12", LK, "    if not math.isfinite(number):\n        return 1.0", "    if not math.isfinite(number):\n        return 0.0", "non-finite jitter reads as the shortest wait"),
    m("T11-13", LK, "        if self.silence_abort_ns <= self.conn_silence_ns:", "        if self.silence_abort_ns < self.conn_silence_ns:", "abort limit equal to the silence limit accepted"),
    m("T11-14", LK, "        if self.backoff_initial_ns > self.backoff_max_ns:", "        if self.backoff_initial_ns >= self.backoff_max_ns:", "initial backoff equal to max refused"),
    m("T11-15", LK, "            and now_mono_ns - pending_since_ns > self._settings.first_msg_deadline_ns", "            and now_mono_ns - pending_since_ns >= self._settings.first_msg_deadline_ns", "reply deadline inclusive"),
    m("T11-16", LK, "            if now_mono_ns - self._last_canary > self._settings.silence_abort_ns:", "            if now_mono_ns - self._last_canary >= self._settings.silence_abort_ns:", "silence abort inclusive"),
    m("T11-17", LK, "        anchor = self._acked if self._acked is not None else self._live_since", "        anchor = self._live_since", "first canary deadline measured from LIVE not from the acknowledgement"),
    m("T11-18", LK, "            and now_mono_ns - since >= self._settings.rotate_after_ns", "            and now_mono_ns - since > self._settings.rotate_after_ns", "rotation due exclusive"),
    m("T11-19", LK, "        if len(counted) >= self._max:", "        if len(counted) > self._max:", "hourly attempt cap allows one more"),
    m("T11-20", LK, "            return AttemptSlot(max(start, counted[len(counted) - self._max] + HOUR_NS), capped=True)", "            return AttemptSlot(max(start, counted[0] + HOUR_NS), capped=True)", "capped wait ends at the oldest not the n-th attempt"),
    m("T11-21", LK, "        while window and window[0] <= horizon:", "        while window and window[0] < horizon:", "attempt window boundary"),
    m("T11-22", LK, "        return sum(1 for stamp in self._attempts.get(host, ()) if stamp > horizon)", "        return sum(1 for stamp in self._attempts.get(host, ()) if stamp >= horizon)", "attempts-in-hour boundary"),
    m("T11-23", LK, "        return tuple(stamp for stamp in self._reconnects if stamp > horizon)", "        return tuple(stamp for stamp in self._reconnects if stamp >= horizon)", "reconnect times boundary"),
    m("T11-24", LK, "        self._blocked_until = max(self._blocked_until, until_mono_ns)", "        self._blocked_until = until_mono_ns", "an IP ban can be shortened"),
    m("T11-25", LK, "        if mono_delta > self._tick_ns + self._late_ns:", "        if mono_delta >= self._tick_ns + self._late_ns:", "late tick inclusive"),
    m("T11-26", LK, "LATE_TICK_ALLOWANCE_NS: Final = 5 * NS_PER_S", "LATE_TICK_ALLOWANCE_NS: Final = 0", "no late-tick allowance"),
    m("T11-27", LK, "MAX_RECONNECT_LOG: Final = 512", "MAX_RECONNECT_LOG: Final = 8", "reconnect log bound 8"),
    m("T11-28", LK, "        self._reconnects.append(now_mono_ns)\n", "", "reconnects never recorded"),
    m("T11-29", LK, "        self._ever_live = True\n        self._live_since = now_mono_ns\n        self._flags.clear()", "        self._ever_live = True\n        self._live_since = now_mono_ns", "flags survive a LIVE link"),
    m("T11-30", LK, "            ban_all_hosts=retry_class is RetryClass.BANNED,", "            ban_all_hosts=retry_class is RetryClass.THROTTLED,", "429 bans all hosts, 418 does not"),
    m("T11-31", SB, "CONTROL_SPACING_NS: Final = NS_PER_S // CONTROL_FRAMES_PER_SECOND", "CONTROL_SPACING_NS: Final = NS_PER_S // (CONTROL_FRAMES_PER_SECOND * 2)", "control messages 8 per second"),
    m("T11-32", SB, "        if echoed == head.expected:", "        if echoed >= head.expected:", "a LIST echo with extra streams accepted"),
    m("T11-33", SB, "        if reply.request_id != head.request_id:\n            return _failed(LinkFailureKind.CONTROL_MISMATCH, \"a reply out of sequence\")", "        if False:\n            return _failed(LinkFailureKind.CONTROL_MISMATCH, \"a reply out of sequence\")", "out of sequence reply accepted"),
    m("T11-34", SB, "        if listing != (reply.kind is ControlReplyKind.LISTING):", "        if False:", "reply of the wrong shape accepted"),
    m("T11-35", SB, "        self._next_id += 1\n", "", "control ids reused"),
    m("T11-36", SB, "        if not self.streams or self.streams[0] != self.canary:", "        if not self.streams:", "plan need not start with its canary"),
    m("T11-37", SB, "            throttled_streams=frozenset({catalog.build_all_book_tickers()}),", "            throttled_streams=frozenset(),", "no stream is throttled"),
    m("T11-38", SB, "        if record is None or not record.is_trading:\n            detail", "        if record is None:\n            detail", "a non-TRADING symbol gets streams"),
    m("T11-39", SB, "        return min(stamps) if stamps else None", "        return max(stamps) if stamps else None", "newest pending message dates the reply deadline"),
    m("T11-40", SB, "        role = PlanRole.UNIVERSE if key.host is StreamHost.FSTREAM else PlanRole.WATCH", "        role = PlanRole.WATCH if key.host is StreamHost.FSTREAM else PlanRole.UNIVERSE", "plan roles swapped"),
    m("T11-41", SB, "        streams = tuple(dict.fromkeys((canary, *names)))", "        streams = tuple(dict.fromkeys((*names, canary)))", "canary placed last"),
    m("T11-42", SB, "        error_code=None", "        error_code=None", "placeholder", tests=PURE),
    m("T11-43", RT, "ROTATION_RETRY_NS: Final = 300 * NS_PER_S", "ROTATION_RETRY_NS: Final = 30 * NS_PER_S", "rotation retry wait 30 s"),
    m("T11-44", RT, "ROTATION_DEADLINE_NS: Final = 120 * NS_PER_S", "ROTATION_DEADLINE_NS: Final = 12 * NS_PER_S", "rotation deadline 12 s"),
    m("T11-45", RT, "        return not self.finished and now_mono_ns - self._started_ns > ROTATION_DEADLINE_NS", "        return not self.finished and now_mono_ns - self._started_ns >= ROTATION_DEADLINE_NS", "rotation expiry inclusive"),
    m("T11-46", RT, "        return self._active is None and now_mono_ns >= self._not_before_ns", "        return self._active is None and now_mono_ns > self._not_before_ns", "retry wait exclusive"),
    m("T11-47", RT, "            self._not_before_ns = now_mono_ns + ROTATION_RETRY_NS\n", "", "no wait after an abandoned rotation"),
    m("T11-48", RT, "        if self._stage is not expected:", "        if False:", "rotation steps may be taken out of order"),
    m("T11-49", RT, "        if self._stage is RotationStage.DONE:\n            raise RotationOrderError(\"a finished rotation cannot be abandoned\")", "        if False:\n            raise RotationOrderError(\"a finished rotation cannot be abandoned\")", "a DONE rotation can be abandoned"),
    m("T11-50", RT, "        return self._stage is RotationStage.RETIRING", "        return self._stage is RotationStage.HANDOVER", "old connection retired before the new generation is ready"),
    m("T11-51", RT, "        if cycle is not self._active or not cycle.finished:", "        if cycle is not self._active:", "unfinished rotation recorded as finished"),
    m("T11-52", IG, "        if frame.sequence != source.last_sequence + 1:", "        if frame.sequence != source.last_sequence + 2:", "sequence gap test off by one"),
    m("T11-53", IG, "        counters.bytes_received += frame.size_bytes\n", "", "bytes never counted"),
    m("T11-54", IG, "    canary = stream == source.canary", "    canary = stream != source.canary", "canary test inverted"),
    m("T11-55", IG, "        throttled = event.stream in source.throttled", "        throttled = event.stream not in source.throttled", "throttled class inverted"),
    m("T11-56", IG, "        if self._book_top_sink is not None:\n            self._book_top_sink(event, receipt, source)", "        if False:\n            self._book_top_sink(event, receipt, source)", "book top sink never called"),
    m("T11-57", IG, "            source.counters.depth_unhandled += 1\n", "            pass\n", "unhandled depth not counted"),
    m("T11-58", IG, "                self._store.apply_mark(decoded, Receipt.from_frame(frame), connection=source.name)", "                self._store.apply_mark(decoded, Receipt.from_frame(frame), connection=None)", "mark rows not attributed to their link"),
    m("T11-59", SV, "SEND_TIMEOUT_S: Final = 5", "SEND_TIMEOUT_S: Final = 500", "control send bound 500 s", timeout=60),
    m("T11-60", SV, "STOP_ROUNDS: Final = 3", "STOP_ROUNDS: Final = 1", "stop gives up after one round"),
    m("T11-61", SV, "        if self._carried:\n            parts.store.mark_connection_down(self.name)", "        if False:\n            parts.store.mark_connection_down(self.name)", "data of a failed link stays in the store"),
    m("T11-62", SV, "            delay = max(delay, self._report_throttle(decision) * NS_PER_S)", "            delay = delay", "sink wait ignored after 429/418"),
    m("T11-63", SV, "        if decision.ban_all_hosts:\n            self._s.budget.block_all_until(now + delay)", "        if False:\n            self._s.budget.block_all_until(now + delay)", "418 does not block the other hosts"),
    m("T11-64", SV, "            if slot.at_mono_ns <= now:\n                budget.record(self.key.host, now)\n                return", "            if slot.at_mono_ns < now:\n                budget.record(self.key.host, now)\n                return", "attempt slot boundary"),
    m("T11-65", SV, "                self.policy.raise_flag(HealthFlag.RECONNECT_CAP)", "                pass", "reconnect cap raises no flag"),
    m("T11-66", SV, "        if self._current is not conn:\n            conn.watch.listed(now_mono_ns)", "        if self._current is conn:\n            conn.watch.listed(now_mono_ns)", "listed branches swapped"),
    m("T11-67", SV, "                if result.verdict is ReplyVerdict.LISTED and conn.ledger.settled(conn.desired):", "                if result.verdict is ReplyVerdict.LISTED:", "LIVE although the wish changed meanwhile"),
    m("T11-68", SV, "            await self._waiter.wait_until(conn.last_send_mono_ns + CONTROL_SPACING_NS)", "            pass", "control messages not paced"),
    m("T11-69", SV, "                and conn.watch.rotation_due(now)\n                and self.schedule.may_start(now)", "                and conn.watch.rotation_due(now)", "rotation wanted while the schedule forbids"),
    m("T11-70", SV, "            if slot.at_mono_ns > deadline:\n                if slot.capped:", "            if slot.at_mono_ns >= deadline:\n                if slot.capped:", "rotation slot deadline inclusive"),
    m("T11-71", SV, "        if not ready or old.done() or new.done():", "        if not ready or new.done():", "hand-over although the old link is lost"),
    m("T11-72", SV, "            self._leaked += len(self._tasks)", "            pass", "leaked tasks not counted"),
    m("T11-73", SV, "        self._parts.store.invalidate_all(reason)\n        failure", "        failure", "resume guard does not invalidate the store"),
    m("T11-74", SV, "        if current is None or current.generation != generation or current.session is None:", "        if current is None or current.generation == generation or current.session is None:", "restart_link hits the wrong generation"),
    m("T11-75", SV, "            if key.host not in self._config.origins:", "            if False:", "plan for a host without origin accepted"),
    m("T11-76", SV, "        self.policy.stop()\n        self._s.parts.store.mark_connection_down(self.name)", "        self.policy.stop()", "stopped link leaves its data in the store"),
    m("T11-77", SV, "            if self._running:\n                return\n            self._running = True", "            self._running = True", "start is not idempotent"),
    m("T11-78", SV, "            budget=ReconnectBudget(link_settings.reconnect_max_per_hour),", "            budget=ReconnectBudget(link_settings.reconnect_max_per_hour + 1),", "reconnect cap one higher"),
    m("T11-79", SV, "        bound_s = self._s.deadlines.connect_ms / MS_PER_S + CONNECT_GRACE_S", "        bound_s = self._s.deadlines.connect_ms / MS_PER_S + 500", "connect bound 500 s longer", timeout=60),
    m("T11-80", SV, "        if self._task is None or self._task.done():\n            self._next_attempt_ns = 0", "        if self._task is None:\n            self._next_attempt_ns = 0", "a finished link task cannot restart"),
]
MUTANTS = [x for x in MUTANTS if x["id"] != "T11-42"]
