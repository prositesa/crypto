SEAM = "src/trader_domain/stream_seam.py"
POL = "src/trader/adapters/base/transport/stream_policy.py"
MOD = "src/trader/adapters/base/transport/stream_model.py"
WS = "src/trader/adapters/base/transport/ws_transport.py"
PURE = ["tests/unit/domain/test_stream_seam.py", "tests/unit/transport/test_stream_policy.py"]
REAL = ["tests/unit/transport/test_stream_policy.py", "tests/contract/stream"]


def m(name, rel, old, new, targets):
    return dict(name=name, targets=targets, edits=[("sub", rel, old, new)])


SCENARIOS = [
    m("P01 CONTROL_FRAMES_PER_SECOND 4->5", SEAM, "CONTROL_FRAMES_PER_SECOND: Final = 4", "CONTROL_FRAMES_PER_SECOND: Final = 5", PURE),
    m("P02 limiter refuses on > not >=", SEAM, "if len(self._grants) >= self._max:", "if len(self._grants) > self._max:", PURE),
    m("P03 limiter window boundary >= -> >", SEAM, "now - self._grants[0] >= NS_PER_S", "now - self._grants[0] > NS_PER_S", PURE),
    m("P04 MAX_PARAMS_PER_FRAME 50->51", SEAM, "MAX_PARAMS_PER_FRAME: Final = 50", "MAX_PARAMS_PER_FRAME: Final = 51", PURE),
    m("P05 space allowed in a param (Z category dropped)", SEAM, '_FORBIDDEN_PARAM_CATEGORIES: Final = frozenset({"C", "Z"})', '_FORBIDDEN_PARAM_CATEGORIES: Final = frozenset({"C"})', PURE),
    m("P06 control chars allowed in a param (C category dropped)", SEAM, '_FORBIDDEN_PARAM_CATEGORIES: Final = frozenset({"C", "Z"})', '_FORBIDDEN_PARAM_CATEGORIES: Final = frozenset({"Z"})', PURE),
    m("P07 empty SUBSCRIBE allowed", SEAM, "if not 1 <= len(self.params) <= MAX_PARAMS_PER_FRAME:", "if not 0 <= len(self.params) <= MAX_PARAMS_PER_FRAME:", PURE),
    m("P08 LIST gets a params key", SEAM, "    if control.method is not ControlMethod.LIST_SUBSCRIPTIONS:\n        payload[\"params\"]", "    if True:\n        payload[\"params\"]", PURE),
    m("P09 ControlMethod gains GET_PROPERTY", SEAM, '    LIST_SUBSCRIPTIONS = "LIST_SUBSCRIPTIONS"\n', '    LIST_SUBSCRIPTIONS = "LIST_SUBSCRIPTIONS"\n    GET_PROPERTY = "GET_PROPERTY"\n', PURE),
    m("P10 StreamRoute gains member (bare)", SEAM, '    MARKET = "MARKET"\n\n    @property\n    def path', '    MARKET = "MARKET"\n    OTHER = "OTHER"\n\n    @property\n    def path', PURE),
    m("P11 request_id accepts bool", SEAM, "    if type(value) is not int:\n        raise ValueError(f\"{name} must be an int\")", "    if not isinstance(value, int):\n        raise ValueError(f\"{name} must be an int\")", PURE),
    m("P12 MIN_REQUEST_ID 1->0", SEAM, "MIN_REQUEST_ID: Final = 1", "MIN_REQUEST_ID: Final = 0", PURE),
    m("P13 double quote allowed", SEAM, "frozenset({'\"', \"\\\\\"})", "frozenset({\"\\\\\"})", PURE),
    m("P14 backslash allowed", SEAM, "frozenset({'\"', \"\\\\\"})", "frozenset({'\"'})", PURE),
    m("P16 origin path allowed", SEAM, "        parts.path not in (\"\", \"/\")\n        or parts.username", "        parts.username", PURE),
    m("P18 origin host syntax unchecked", SEAM, "    elif not _HOST.fullmatch(host):", "    elif False:", PURE),
    m("P19 origin scheme unchecked", SEAM, "    if scheme not in DEFAULT_STREAM_PORTS:", "    if False:", PURE),
    m("P20 StreamTarget accepts a string route", SEAM, "        if not isinstance(route, StreamRoute):\n            raise TypeError(\"route must be a StreamRoute member, never a path string\")", "        if False:\n            raise TypeError(\"route must be a StreamRoute member, never a path string\")", PURE),
    m("P21 MAX_CONTROL_FRAMES_PER_SECOND 10->11", SEAM, "MAX_CONTROL_FRAMES_PER_SECOND: Final = 10", "MAX_CONTROL_FRAMES_PER_SECOND: Final = 11", PURE),
    m("Q01 check_target ignores non-canonical origin", POL, "if canonical != target.origin or canonical not in settings.allowed_origins:", "if canonical not in settings.allowed_origins:", PURE),
    m("Q02 check_target ignores the allow-list", POL, "if canonical != target.origin or canonical not in settings.allowed_origins:", "if canonical != target.origin:", PURE),
    m("Q03 check_target ignores plaintext", POL, '    if canonical.startswith(f"{STREAM_SCHEME_WS}://") and not (', "    if False and not (", PURE),
    m("Q04 plaintext allowed on any host when the switch is on", POL, "settings.allow_plaintext_loopback and origin_host(canonical) in LOOPBACK_HOSTS", "settings.allow_plaintext_loopback", PURE),
    m("Q05 check_target ignores the route type", POL, "    if not isinstance(route, StreamRoute):\n        raise StreamRefusedError(REFUSED_ROUTE", "    if False:\n        raise StreamRefusedError(REFUSED_ROUTE", PURE),
    m("Q06 check_target ignores the target type", POL, "    if not isinstance(target, StreamTarget):\n        raise StreamRefusedError(REFUSED_TARGET", "    if False:\n        raise StreamRefusedError(REFUSED_TARGET", PURE),
    m("Q07 ceiling off by one", POL, "if open_sessions >= settings.max_sessions:", "if open_sessions > settings.max_sessions:", PURE),
    m("Q08 require_control lets any object through", POL, "    if not isinstance(control, StreamControl):\n        raise StreamRefusedError(REFUSED_CONTROL_TYPE", "    if False:\n        raise StreamRefusedError(REFUSED_CONTROL_TYPE", PURE),
    m("Q09 Retry-After digits unbounded", POL, 'rf"^[0-9]{{1,{MAX_RETRY_AFTER_DIGITS}}}$"', 'r"^[0-9]+$"', PURE),
    m("Q10 is_secure always False", POL, "    return target.origin.startswith(f\"{STREAM_SCHEME_WSS}://\")", "    return False", PURE),
    m("R01 control rate le 10", MOD, "default=CONTROL_FRAMES_PER_SECOND, ge=1, le=CONTROL_FRAMES_PER_SECOND", "default=CONTROL_FRAMES_PER_SECOND, ge=1, le=10", PURE),
    m("R02 max_sessions le 100", MOD, "max_sessions: int = Field(default=MAX_SESSIONS_CEILING, gt=0, le=MAX_SESSIONS_CEILING)", "max_sessions: int = Field(default=MAX_SESSIONS_CEILING, gt=0, le=100)", PURE),
    m("R03 settings allow any plaintext origin", MOD, '            if origin.startswith(f"{STREAM_SCHEME_WS}://") and not (', "            if False and not (", PURE),
    m("R04 duplicate origin spellings merged silently", MOD, "if len(set(normalised)) != len(normalised):", "if False:", PURE),
    m("R05 user agent may hold a newline", MOD, '_HEADER_VALUE: Final = re.compile(r"^[\\x20-\\x7e\\t]*$")', '_HEADER_VALUE: Final = re.compile(r"(?s)^.*$")', PURE),
    m("R06 settings ignore unknown fields", MOD, 'extra="forbid"', 'extra="ignore"', PURE),
    m("W01 proxy=None removed", WS, "                proxy=None,\n", "", REAL),
    m("W02 redirect override removed", WS, "await _NoRedirectConnect(", "await connect(", REAL),
    m("W03 proto=6 removed", WS, "                proto=TCP_PROTOCOL_NUMBER,\n", "", REAL),
    m("W04 max_size removed", WS, "                max_size=settings.max_frame_bytes,\n", "", REAL),
    m("W05 compression always on", WS, "compression=COMPRESSION_DEFLATE if settings.compression else None,", "compression=COMPRESSION_DEFLATE,", REAL),
    m("W06 rate limiter skipped", WS, "        if not self._limiter.try_acquire():\n            raise StreamRefusedError(REFUSED_CONTROL_RATE, \"control frame rate exceeded\")\n", "", REAL),
    m("W07 require_control skipped", WS, "        checked = require_control(control)", "        checked = control", REAL),
    m("W08 check_target skipped", WS, "        checked = check_target(target, self._settings)", "        checked = target", REAL),
    m("W09 ceiling skipped", WS, "        check_session_ceiling(self.live_session_count, self._settings)\n", "", REAL),
    m("W10 keepalive on (ping options removed)", WS, "                ping_interval=None,\n                ping_timeout=None,\n", "", REAL),
    m("W11 max_queue removed", WS, "                max_queue=(MAX_QUEUE_HIGH, MAX_QUEUE_LOW),\n", "", REAL),
    m("W12 user_agent_header removed", WS, "                user_agent_header=settings.user_agent,\n", "", REAL),
    m("W13 tls options not passed", WS, "                **tls,\n", "", REAL),
    m("W14 abort removed from close finally", WS, "                if self._info is None:\n                    self._info = self._info_after_caller_end()\n                self._abort_transport()\n", "                if self._info is None:\n                    self._info = self._info_after_caller_end()\n", REAL),
    m("W15 bytes treated as text", WS, "        if isinstance(message, bytes):", "        if False:", REAL),
    m("W17 open_timeout removed", WS, "                open_timeout=deadlines.connect_ms / MS_PER_S,\n", "", REAL),
    m("W18 happy_eyeballs removed", WS, "                happy_eyeballs_delay=HAPPY_EYEBALLS_DELAY_S,\n", "", REAL),
    m("W21 redirect classified as plain HTTP status", WS, "redirect = MIN_REDIRECT_STATUS <= status <= MAX_REDIRECT_STATUS", "redirect = False", REAL),
    m("W22 sequence starts at 2", WS, "StreamFrame(message, mono_ns, utc_ns, self._frames + 1, size)", "StreamFrame(message, mono_ns, utc_ns, self._frames + 2, size)", REAL),
    m("W23 aclose does not refuse later connects", WS, "        self._closed = True\n        sessions = tuple(self._sessions)", "        sessions = tuple(self._sessions)", REAL),
    m("W24 close_timeout removed", WS, "                close_timeout=deadlines.close_ms / MS_PER_S,\n", "", REAL),
    m("W26 wss connects without our TLS context", WS, "        tls = self._tls_options() if is_secure(checked) else {}", "        tls = {}", REAL),
]
