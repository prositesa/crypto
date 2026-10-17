"""T2 shared behavioural suite: mutants of the FAKE transport (tests/contract/stream/fakes.py).

The suite must fail for an implementation that breaks the behavioural contract; the fake is one
implementation, so each mutant below is a contract violation the suite should catch.
"""

F = "tests/contract/stream/fakes.py"
TESTS = ["tests/contract/stream/test_fake_transport.py"]


def k(mid, old, new, what, nth=None):
    return {"id": mid, "area": "T2-suite", "file": F, "old": old, "new": new, "what": what, "tests": TESTS, "nth": nth}


MUTANTS = [
    k("K01", "        if self._fault is not None:\n            raise _replay(self._fault)\n        item = await", "        item = await", "fake: a peer-side fault is not sticky"),
    k("K02", "        frame = StreamFrame(text, mono_ns, utc_ns, self._frames + 1, size)", "        frame = StreamFrame(text, mono_ns, utc_ns, self._frames + 2, size)", "fake: sequence skips a number"),
    k("K03", "        if not self._limiter.try_acquire():\n            raise StreamRefusedError(REFUSED_CONTROL_RATE, \"control frame rate exceeded\")\n", "", "fake: no control rate limit"),
    k("K04", "        if self.ended:\n            raise StreamClosedError(\"the session has ended\")\n        if not self._limiter", "        if not self._limiter", "fake: send on an ended session works"),
    k("K05", "return self._end_by_caller(CloseInfo(CLOSE_CODE_NORMAL, CloseInitiator.LOCAL, clean=True))", "return self._end_by_caller(CloseInfo(CLOSE_CODE_NORMAL, CloseInitiator.LOCAL, clean=False))", "fake: a caller close is not clean"),
    k("K06", "        self._info = info\n        self._closed_by_caller = True\n        self._peer.closed = True", "        self._info = info\n        self._peer.closed = True", "fake: caller close does not mark the session"),
    k("K07", "    def abort(self) -> None:\n        if self._info is not None:\n            return\n", "    def abort(self) -> None:\n", "fake: abort not idempotent"),
    k("K08", "        if len(self._live) >= self._max_sessions:", "        if len(self._live) > self._max_sessions:", "fake: ceiling off by one"),
    k("K09", "        size = len(text.encode(\"utf-8\"))\n        frame = StreamFrame", "        size = len(text.encode(\"utf-8\"))\n        self._bytes += 1\n        frame = StreamFrame", "fake: byte counter drifts"),
    k("K10", "        endpoint = self._endpoints.get(target)\n        if endpoint is None:\n            raise StreamRefusedError(REFUSED_ORIGIN, \"no endpoint is scripted for this target\")", "        endpoint = self.endpoint(target)", "fake: an unlisted origin connects"),
    k("K11", "        self._fault = fault\n        self._info = info\n        self._peer.closed = True\n        self._transport.forget(self)", "        self._fault = fault\n        self._info = info\n        self._peer.closed = True", "fake: a faulted session still counts as live"),
    k("K12", "        if self._closed_by_caller:\n            raise StreamClosedError(\"the session was closed\")\n        if self._fault is not None:\n            raise _replay", "        if self._fault is not None:\n            raise _replay", "fake: receive after close is not refused"),
    k("K13", "        self._frames += 1\n        self._bytes += size\n        return frame", "        self._bytes += size\n        return frame", "fake: frame counter not advanced"),
    k("K14", "        self.controls.append(control)\n        self.wire.append(text)", "        self.controls.append(control)", "fake: the wire text is not recorded"),
    k("K15", "            self._info = _terminal_info(terminal)\n            self._transport.forget(self)\n            return self._info\n        return self._end_by_caller", "            self._info = CloseInfo(None, CloseInitiator.LOCAL, clean=False)\n            self._transport.forget(self)\n            return self._info\n        return self._end_by_caller", "fake: close after a peer close loses the peer code"),
    k("K16", "        mono_ns = self._transport.clock.monotonic_ns()\n        utc_ns = self._transport.clock.now_utc_ns()", "        mono_ns = self._transport.clock.monotonic_ns()\n        utc_ns = mono_ns", "fake: both stamps from one reading"),
]
