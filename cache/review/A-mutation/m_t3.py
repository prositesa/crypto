"""T3 mutants: ws_transport.py, stream_policy.py, stream_model.py, faults.py (stream part)."""

BASE = "src/trader/adapters/base/transport/"
WS = BASE + "ws_transport.py"
POL = BASE + "stream_policy.py"
MOD = BASE + "stream_model.py"
FLT = BASE + "faults.py"
TESTS = [
    "tests/unit/transport/test_stream_policy.py",
    "tests/contract/stream/test_ws_transport.py",
    "tests/contract/stream/test_ws_transport_live.py",
    "tests/unit/transport/test_surface.py",
]


def mk(file, mid, old, new, what, nth=None):
    return {"id": mid, "area": "T3", "file": file, "old": old, "new": new, "what": what, "tests": TESTS, "nth": nth}


def w(*a, **k):
    return mk(WS, *a, **k)


def p(*a, **k):
    return mk(POL, *a, **k)


def md(*a, **k):
    return mk(MOD, *a, **k)


def fl(*a, **k):
    return mk(FLT, *a, **k)


MUTANTS = [
    w("W01", "                ping_interval=None,", "                ping_interval=20,", "library keepalive ping switched on"),
    w("W02", "                ping_timeout=None,", "                ping_timeout=10,", "library ping timeout switched on"),
    w("W03", "                proxy=None,\n", "", "proxy left to the library (environment is read)"),
    w("W04", "                max_size=settings.max_frame_bytes,", "                max_size=None,", "no frame size cap"),
    w("W05", "                max_queue=(MAX_QUEUE_HIGH, MAX_QUEUE_LOW),", "                max_queue=None,", "unbounded library queue"),
    w("W06", "                proto=TCP_PROTOCOL_NUMBER,\n", "", "TCP_NODELAY proto dropped"),
    w("W07", "            return await _NoRedirectConnect(", "            return await connect(", "redirects followed"),
    w("W08", "                compression=COMPRESSION_DEFLATE if settings.compression else None,", "                compression=COMPRESSION_DEFLATE,", "compression always offered"),
    w("W09", "                open_timeout=deadlines.connect_ms / MS_PER_S,", "                open_timeout=None,", "no connect deadline"),
    w("W10", "        checked = check_target(target, self._settings)", "        checked = target", "allow-list check dropped"),
    w("W11", "        check_session_ceiling(self.live_session_count, self._settings)", "        pass", "session ceiling dropped"),
    w("W12", "        self._opening += 1\n        try:", "        try:", "connects under way not counted"),
    w("W13", "        return sum(1 for session in self._sessions if not session.closed) + self._opening", "        return sum(1 for session in self._sessions if session.closed) + self._opening", "live count counts the closed"),
    w("W14", "        self._sessions = [s for s in self._sessions if s.alive]\n        check_session_ceiling", "        check_session_ceiling", "dead sessions never forgotten"),
    w("W15", "        if self._is_closed():  # aclose ran while the handshake was under way\n            session.abort()\n            await session.wait_closed()\n            raise StreamClosedError(\"the transport is closed\")\n", "", "aclose during a handshake leaves a session"),
    w("W16", "        tls = self._tls_options() if is_secure(checked) else {}", "        tls = {}", "wss without the project TLS context"),
    w("W17", "        checked = require_control(control)\n        if self.ended:", "        checked = control\n        if self.ended:", "raw text accepted as a control"),
    w("W18", "        if self.ended:\n            raise StreamClosedError(\"the session has ended\")\n        if not self._limiter.try_acquire():", "        if not self._limiter.try_acquire():", "send on an ended session not refused"),
    w("W19", "        if not self._limiter.try_acquire():\n            raise StreamRefusedError(REFUSED_CONTROL_RATE, \"control frame rate exceeded\")\n", "", "control rate limit dropped"),
    w("W20", "        if self._closed_by_caller:\n            raise StreamClosedError(\"the session was closed\")\n        if self._fault is not None:", "        if self._fault is not None:", "receive after close not refused"),
    w("W21", "        if self._fault is not None:\n            raise self._faults.replay(self._fault)\n        try:", "        try:", "fault not sticky"),
    w("W22", "        if isinstance(message, bytes):", "        if False:", "binary frames pass as text"),
    w("W23", "        size = len(message.encode(\"utf-8\"))", "        size = len(message)", "size counted in characters"),
    w("W24", "        frame = StreamFrame(message, mono_ns, utc_ns, self._frames + 1, size)", "        frame = StreamFrame(message, mono_ns, utc_ns, self._frames, size or 1)", "sequence starts at 0"),
    w("W25", "        mono_ns = self._clock.monotonic_ns()\n        utc_ns = self._clock.now_utc_ns()", "        utc_ns = self._clock.now_utc_ns()\n        mono_ns = self._clock.monotonic_ns()", "clock readings swapped in order"),
    w("W26", "                close_code=int(exc.rcvd.code),", "                close_code=CLOSE_CODE_ABNORMAL,", "server close code lost"),
    w("W27", "        elif isinstance(parser_exc, PayloadTooBig):", "        elif False:", "oversize message not FRAME_TOO_LARGE"),
    w("W28", "        elif sent is not None and sent.code == CloseCode.INVALID_DATA:", "        elif False:", "invalid UTF-8 not BAD_FRAME"),
    w("W29", "                    if is_peer_reset(exc)\n                    else StreamFaultReason.PEER_EOF", "                    if False\n                    else StreamFaultReason.PEER_EOF", "a reset is reported as EOF"),
    w("W30", "                    await self._connection.close(CloseCode.NORMAL_CLOSURE)", "                    await self._connection.close(CloseCode.GOING_AWAY)", "close code 1001"),
    w("W31", "                async with asyncio.timeout(self._close_s):", "                async with asyncio.timeout(None):", "close waits forever"),
    w("W32", "            finally:\n                if self._info is None:\n                    self._info = self._info_after_caller_end()\n                self._abort_transport()", "            finally:\n                if self._info is None:\n                    self._info = self._info_after_caller_end()", "close does not abort the socket"),
    w("W33", "            return CloseInfo(int(received.code), initiator, clean=sent is not None)", "            return CloseInfo(int(received.code), initiator, clean=True)", "peer close always clean"),
    w("W34", "            initiator = CloseInitiator.PEER if peer_closed_first else CloseInitiator.LOCAL", "            initiator = CloseInitiator.LOCAL if peer_closed_first else CloseInitiator.PEER", "close initiator inverted"),
    w("W35", "            else:\n                self._closed_by_caller = True\n                self._info = CloseInfo(None, CloseInitiator.LOCAL, clean=False)", "            else:\n                self._info = CloseInfo(None, CloseInitiator.LOCAL, clean=False)", "abort does not mark the session as closed by the caller"),
    w("W36", "        self._closed = True\n        sessions = tuple(self._sessions)", "        sessions = tuple(self._sessions)", "aclose does not refuse later connects"),
    w("W37", "            redirect = MIN_REDIRECT_STATUS <= status <= MAX_REDIRECT_STATUS", "            redirect = MIN_REDIRECT_STATUS < status <= MAX_REDIRECT_STATUS", "300 is not a redirect"),
    w("W38", "            redirect = MIN_REDIRECT_STATUS <= status <= MAX_REDIRECT_STATUS", "            redirect = MIN_REDIRECT_STATUS <= status < MAX_REDIRECT_STATUS", "399 is not a redirect"),
    w("W39", "                retry_after_s=parse_retry_after(exc.response.headers.get(RETRY_AFTER_HEADER)),", "                retry_after_s=None,", "Retry-After dropped"),
    w("W40", "        if isinstance(exc, TimeoutError):\n            return build(\n                StreamFaultPhase.CONNECT,\n                StreamFaultClass.TIMEOUT,", "        if False:\n            return build(\n                StreamFaultPhase.CONNECT,\n                StreamFaultClass.TIMEOUT,", "timeout not an OPEN_TIMEOUT"),
    w("W41", "MAX_QUEUE_HIGH: Final = 64", "MAX_QUEUE_HIGH: Final = 16", "queue high mark 16"),
    w("W42", "            extension.name == PERMESSAGE_DEFLATE for extension in connection.protocol.extensions", "            True for extension in connection.protocol.extensions", "compression reported for any extension"),
    w("W43", "            ControlRateLimiter(self._clock, self._settings.control_rate_per_second),", "            ControlRateLimiter(self._clock, 10),", "rate limit fixed at the exchange limit"),
    w("W44", "            deadlines.close_ms / MS_PER_S,\n        )\n        if self._is_closed()", "            2.0,\n        )\n        if self._is_closed()", "session close bound ignores the deadlines"),
    w("W45", "                user_agent_header=settings.user_agent,", "                user_agent_header=None,", "default user agent"),
    w("W46", "            if self._info is not None:\n                return self._info\n            if self._peer_ended():", "            if self._peer_ended():", "close not idempotent"),
    w("W47", "        sessions = tuple(self._sessions)\n        for session in sessions:\n            session.abort()", "        sessions = tuple(self._sessions)\n        for session in sessions:\n            pass", "aclose does not abort sessions"),
    w("W48", "        return self._connection.protocol.state is not State.CLOSED", "        return True", "sessions never forgotten"),
    w("W49", "            or self._connection.protocol.state is not State.OPEN", "", "ended ignores the library state"),
    w("W50", "        return self._info is not None\n\n    @property\n    def alive", "        return self._info is None\n\n    @property\n    def alive", "closed inverted"),
    p("SP01", "    if canonical != target.origin or canonical not in settings.allowed_origins:", "    if canonical != target.origin and canonical not in settings.allowed_origins:", "forged origin passes when listed"),
    p("SP02", "    if canonical != target.origin or canonical not in settings.allowed_origins:", "    if canonical not in settings.allowed_origins:", "non-canonical origin not refused"),
    p("SP03", "        settings.allow_plaintext_loopback and origin_host(canonical) in LOOPBACK_HOSTS", "        settings.allow_plaintext_loopback or origin_host(canonical) in LOOPBACK_HOSTS", "plaintext allowed by either condition"),
    p("SP04", "    if open_sessions >= settings.max_sessions:", "    if open_sessions > settings.max_sessions:", "ceiling off by one"),
    p("SP05", "    return target.origin.startswith(f\"{STREAM_SCHEME_WSS}://\")", "    return target.origin.startswith(f\"{STREAM_SCHEME_WS}://\")", "is_secure true for ws"),
    p("SP06", "    if not isinstance(route, StreamRoute):\n        raise StreamRefusedError(REFUSED_ROUTE, \"the route is not a StreamRoute member\")", "    if False:\n        raise StreamRefusedError(REFUSED_ROUTE, \"the route is not a StreamRoute member\")", "route type unchecked"),
    p("SP07", "    if not isinstance(control, StreamControl):\n        raise StreamRefusedError(REFUSED_CONTROL_TYPE, \"a StreamControl is required\")", "    if False:\n        raise StreamRefusedError(REFUSED_CONTROL_TYPE, \"a StreamControl is required\")", "control type unchecked"),
    p("SP08", "    text = value.strip()", "    text = value", "Retry-After whitespace not stripped"),
    p("SP09", "MAX_RETRY_AFTER_DIGITS: Final = 9", "MAX_RETRY_AFTER_DIGITS: Final = 10", "Retry-After digits 10"),
    p("SP10", "    if not isinstance(target, StreamTarget):\n        raise StreamRefusedError(REFUSED_TARGET, \"a StreamTarget is required\")", "    if False:\n        raise StreamRefusedError(REFUSED_TARGET, \"a StreamTarget is required\")", "target type unchecked"),
    p("SP11", "    return int(text) if _RETRY_AFTER_SECONDS.fullmatch(text) else None", "    return int(text) if _RETRY_AFTER_SECONDS.match(text) else None", "Retry-After prefix match"),
    md("SM01", "    max_frame_bytes: int = Field(default=DEFAULT_MAX_FRAME_BYTES, gt=0, le=MAX_FRAME_BYTES_CEILING)", "    max_frame_bytes: int = Field(default=DEFAULT_MAX_FRAME_BYTES, gt=0, le=MAX_FRAME_BYTES_CEILING * 2)", "frame cap ceiling doubled"),
    md("SM02", "    max_sessions: int = Field(default=MAX_SESSIONS_CEILING, gt=0, le=MAX_SESSIONS_CEILING)", "    max_sessions: int = Field(default=MAX_SESSIONS_CEILING, gt=0, le=MAX_SESSIONS_CEILING + 1)", "session ceiling above the constant"),
    md("SM03", "        default=CONTROL_FRAMES_PER_SECOND, ge=1, le=CONTROL_FRAMES_PER_SECOND", "        default=CONTROL_FRAMES_PER_SECOND, ge=1, le=10", "control rate above 4 allowed"),
    md("SM04", "    compression: bool = True", "    compression: bool = False", "compression off by default"),
    md("SM05", "        if len(set(normalised)) != len(normalised):\n            raise ValueError(\"an origin is listed twice (two spellings of one origin)\")", "        if False:\n            raise ValueError(\"an origin is listed twice (two spellings of one origin)\")", "two spellings merged silently"),
    md("SM06", "DEFAULT_MAX_FRAME_BYTES: Final = 4 * 1024 * 1024", "DEFAULT_MAX_FRAME_BYTES: Final = 64 * 1024", "default frame cap 64 KiB"),
    md("SM07", "            if origin.startswith(f\"{STREAM_SCHEME_WS}://\") and not (\n                self.allow_plaintext_loopback and origin_host(origin) in LOOPBACK_HOSTS\n            ):", "            if origin.startswith(f\"{STREAM_SCHEME_WS}://\") and not (\n                self.allow_plaintext_loopback or origin_host(origin) in LOOPBACK_HOSTS\n            ):", "settings accept a plaintext origin by either condition"),
    md("SM08", "    allow_plaintext_loopback: bool = False", "    allow_plaintext_loopback: bool = True", "plaintext loopback on by default"),
    md("SM09", "    return f\"[{host}]\" if \":\" in host else host", "    return host", "IPv6 brackets dropped"),
    md("SM10", "_STRICT: Final = ConfigDict(frozen=True, extra=\"forbid\", strict=True, arbitrary_types_allowed=True)", "_STRICT: Final = ConfigDict(frozen=True, extra=\"ignore\", strict=True, arbitrary_types_allowed=True)", "unknown settings fields ignored"),
    md("SM11", "_STRICT: Final = ConfigDict(frozen=True, extra=\"forbid\", strict=True, arbitrary_types_allowed=True)", "_STRICT: Final = ConfigDict(frozen=False, extra=\"forbid\", strict=True, arbitrary_types_allowed=True)", "settings mutable"),
    fl("FA01", "    (ssl.SSLCertVerificationError, StreamFaultClass.TLS, StreamFaultReason.TLS_VERIFY, \"TLS certificate rejected\"),", "", "noop"),
    fl("FA02", "        StreamFaultReason.TCP_REFUSED,\n        \"connection refused\",", "        StreamFaultReason.PEER_RESET,\n        \"connection refused\",", "refused connection reported as reset"),
    fl("FA03", "_RESET_TYPES: Final = (ConnectionResetError, ConnectionAbortedError)", "_RESET_TYPES: Final = (ConnectionResetError,)", "an aborted connection is not a reset"),
    fl("FA04", "    for item in exception_chain(exc):\n        for kind, fault_class, reason, text in _STREAM_OPEN_RULES:", "    for item in (exc,):\n        for kind, fault_class, reason, text in _STREAM_OPEN_RULES:", "stream open classification ignores the cause chain"),
    fl("FA05", "    return any(isinstance(item, _RESET_TYPES) for item in exception_chain(exc))", "    return isinstance(exc, _RESET_TYPES)", "peer reset ignores the cause chain"),
    fl("FA06", "    (\n        ssl.SSLCertVerificationError,\n        StreamFaultClass.TLS,\n        StreamFaultReason.TLS_VERIFY,\n        \"TLS certificate rejected\",\n    ),\n    (ssl.SSLEOFError,", "    (ssl.SSLEOFError,", "the certificate rule (and its text) is dropped from the open rules"),
]
MUTANTS = [x for x in MUTANTS if x["id"] != "FA01"]
