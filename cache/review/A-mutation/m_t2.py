"""T2 mutants: trader_domain/stream_seam.py."""

F = "src/trader_domain/stream_seam.py"
TESTS = ["tests/unit/domain/test_stream_seam.py", "tests/contract/stream/test_fake_transport.py"]


def q(mid, old, new, what, nth=None):
    return {"id": mid, "area": "T2", "file": F, "old": old, "new": new, "what": what, "tests": TESTS, "nth": nth}


MUTANTS = [
    q("Q01", "if not 1 <= len(name) <= MAX_PARAM_CHARS:", "if not 1 <= len(name) < MAX_PARAM_CHARS:", "param length off by one"),
    q("Q02", "if not 1 <= len(self.params) <= MAX_PARAMS_PER_FRAME:", "if not 1 <= len(self.params) < MAX_PARAMS_PER_FRAME:", "50 params refused"),
    q("Q03", "if not 1 <= len(self.params) <= MAX_PARAMS_PER_FRAME:", "if not 0 <= len(self.params) <= MAX_PARAMS_PER_FRAME:", "empty SUBSCRIBE accepted"),
    q("Q04", "if not 1 <= len(self.params) <= MAX_PARAMS_PER_FRAME:", "if not 1 <= len(self.params) <= MAX_PARAMS_PER_FRAME + 1:", "51 params accepted"),
    q("Q05", "_FORBIDDEN_PARAM_CATEGORIES: Final = frozenset({\"C\", \"Z\"})", "_FORBIDDEN_PARAM_CATEGORIES: Final = frozenset({\"C\"})", "separators allowed in a name"),
    q("Q06", "_FORBIDDEN_PARAM_CATEGORIES: Final = frozenset({\"C\", \"Z\"})", "_FORBIDDEN_PARAM_CATEGORIES: Final = frozenset({\"Z\"})", "control characters allowed in a name"),
    q("Q07", "_FORBIDDEN_PARAM_CHARS: Final = frozenset({'\"', \"\\\\\"})", "_FORBIDDEN_PARAM_CHARS: Final = frozenset({'\"'})", "backslash allowed in a name"),
    q("Q08", "_FORBIDDEN_PARAM_CHARS: Final = frozenset({'\"', \"\\\\\"})", "_FORBIDDEN_PARAM_CHARS: Final = frozenset({\"\\\\\"})", "double quote allowed in a name"),
    q("Q09", "return json.dumps(payload, ensure_ascii=False, separators=(\",\", \":\"))", "return json.dumps(payload, ensure_ascii=True, separators=(\",\", \":\"))", "non-ASCII escaped on the wire"),
    q("Q10", "return json.dumps(payload, ensure_ascii=False, separators=(\",\", \":\"))", "return json.dumps(payload, ensure_ascii=False)", "wire text not compact"),
    q("Q11", "while self._grants and now - self._grants[0] >= NS_PER_S:", "while self._grants and now - self._grants[0] > NS_PER_S:", "a grant counts one more nanosecond"),
    q("Q12", "if len(self._grants) >= self._max:\n            return False", "if len(self._grants) > self._max:\n            return False", "limiter allows one more than the limit"),
    q("Q13", "_require_int(max_per_second, \"max_per_second\", 1, MAX_CONTROL_FRAMES_PER_SECOND)", "_require_int(max_per_second, \"max_per_second\", 1, MAX_CONTROL_FRAMES_PER_SECOND + 1)", "limiter above the exchange limit accepted"),
    q("Q14", "_require_int(max_per_second, \"max_per_second\", 1, MAX_CONTROL_FRAMES_PER_SECOND)", "_require_int(max_per_second, \"max_per_second\", 0, MAX_CONTROL_FRAMES_PER_SECOND)", "limiter of zero accepted"),
    q("Q15", "    if port == 0:\n        raise ValueError(\"origin port 0 is not a port\")", "    if False:\n        raise ValueError(\"origin port 0 is not a port\")", "origin port 0 accepted"),
    q("Q16", "        or parts.netloc.endswith(\":\")", "", "origin with an empty port accepted"),
    q("Q17", "    suffix = \"\" if port is None or port == DEFAULT_STREAM_PORTS[scheme] else f\":{port}\"", "    suffix = \"\" if port is None else f\":{port}\"", "default port kept in the canonical origin"),
    q("Q18", "        or parts.username\n        or parts.password\n", "        or parts.password\n", "origin user name accepted"),
    q("Q19", "        or parts.password\n", "", "origin password accepted"),
    q("Q20", "        parts.path not in (\"\", \"/\")\n", "        False\n", "origin path accepted"),
    q("Q21", "    if scheme not in DEFAULT_STREAM_PORTS:", "    if False:", "any scheme accepted"),
    q("Q22", "if not text or len(text) > MAX_ORIGIN_CHARS or _FORBIDDEN_ORIGIN_CHARS.search(text):", "if not text or len(text) > MAX_ORIGIN_CHARS:", "forbidden origin characters accepted"),
    q("Q23", "if not text or len(text) > MAX_ORIGIN_CHARS or _FORBIDDEN_ORIGIN_CHARS.search(text):", "if not text or len(text) >= MAX_ORIGIN_CHARS or _FORBIDDEN_ORIGIN_CHARS.search(text):", "origin length off by one"),
    q("Q24", "        if not _IPV6_LITERAL.fullmatch(host):\n            raise ValueError(\"origin host is not a valid IPv6 literal\")", "        if False:\n            raise ValueError(\"origin host is not a valid IPv6 literal\")", "bad IPv6 literal accepted"),
    q("Q25", "    elif not _HOST.fullmatch(host):\n        raise ValueError(\"origin host is not a valid host name\")", "    elif False:\n        raise ValueError(\"origin host is not a valid host name\")", "bad host name accepted"),
    q("Q26", "        if len(self.text.encode(\"utf-8\")) != self.size_bytes:", "        if len(self.text) != self.size_bytes:", "frame size counted in characters"),
    q("Q27", "        _require_int(self.sequence, \"sequence\", 1)", "        _require_int(self.sequence, \"sequence\", 0)", "sequence 0 accepted"),
    q("Q28", "        if rule is None or fault_class is not rule.fault_class or phase not in rule.phases:", "        if rule is None or fault_class is not rule.fault_class:", "fault phase unchecked"),
    q("Q29", "        if rule is None or fault_class is not rule.fault_class or phase not in rule.phases:", "        if rule is None or phase not in rule.phases:", "fault class unchecked"),
    q("Q30", "            if rule.needs_close_code:\n                raise ValueError(f\"{reason.value} carries a close code\")", "            if False:\n                raise ValueError(f\"{reason.value} carries a close code\")", "server close without a code"),
    q("Q31", "            if rule.needs_http_status:\n                raise ValueError(f\"{reason.value} carries an HTTP status\")", "            if False:\n                raise ValueError(f\"{reason.value} carries an HTTP status\")", "http fault without a status"),
    q("Q32", "MIN_REDIRECT_STATUS <= http_status <= MAX_REDIRECT_STATUS", "MIN_REDIRECT_STATUS <= http_status < MAX_REDIRECT_STATUS", "redirect 399 not a redirect"),
    q("Q33", "MIN_REDIRECT_STATUS <= http_status <= MAX_REDIRECT_STATUS", "MIN_REDIRECT_STATUS < http_status <= MAX_REDIRECT_STATUS", "redirect 300 not a redirect"),
    q("Q34", "            if http_status is None:\n                raise ValueError(\"Retry-After belongs to an HTTP answer\")", "            if False:\n                raise ValueError(\"Retry-After belongs to an HTTP answer\")", "Retry-After without a status"),
    q("Q35", "            _require_int(retry_after_s, \"retry_after_s\", 0)", "            _require_int(retry_after_s, \"retry_after_s\", 1)", "Retry-After 0 refused"),
    q("Q36", "        for character in text[:MAX_DETAIL_CHARS]", "        for character in text", "fault detail unbounded"),
    q("Q37", "_PRINTABLE_ASCII_LAST: Final = 0x7E", "_PRINTABLE_ASCII_LAST: Final = 0x7F", "DEL kept in fault text"),
    q("Q38", "        if not isinstance(route, StreamRoute):\n            raise TypeError(\"route must be a StreamRoute member, never a path string\")", "        if False:\n            raise TypeError(\"route must be a StreamRoute member, never a path string\")", "path string accepted as a route"),
    q("Q39", "{StreamRoute.PUBLIC: \"/public/stream\", StreamRoute.MARKET: \"/market/stream\"}", "{StreamRoute.PUBLIC: \"/market/stream\", StreamRoute.MARKET: \"/public/stream\"}", "routes swapped"),
    q("Q40", "        if self.clean and self.code is None:\n            raise ValueError(\"a clean close has a close code\")", "        if False:\n            raise ValueError(\"a clean close has a close code\")", "clean close without a code"),
    q("Q41", "MIN_DEADLINE_MS: Final = 100", "MIN_DEADLINE_MS: Final = 1", "tiny deadline accepted"),
    q("Q42", "MAX_DEADLINE_MS: Final = 120_000", "MAX_DEADLINE_MS: Final = 1_200_000", "huge deadline accepted"),
    q("Q43", "        if self.method is ControlMethod.LIST_SUBSCRIPTIONS:\n            if self.params:\n                raise ValueError(\"LIST_SUBSCRIPTIONS carries no parameters\")", "        if self.method is ControlMethod.LIST_SUBSCRIPTIONS:\n            if False:\n                raise ValueError(\"LIST_SUBSCRIPTIONS carries no parameters\")", "LIST with params"),
    q("Q44", "    if control.method is not ControlMethod.LIST_SUBSCRIPTIONS:\n        payload[\"params\"] = list(control.params)", "    if True:\n        payload[\"params\"] = list(control.params)", "LIST carries a params key"),
    q("Q45", "    if type(value) is not int:\n        raise ValueError(f\"{name} must be an int\")", "    if not isinstance(value, int):\n        raise ValueError(f\"{name} must be an int\")", "a bool is an int in the seam"),
    q("Q46", "MAX_REQUEST_ID: Final = 2**53 - 1", "MAX_REQUEST_ID: Final = 2**63 - 1", "request id above JSON exactness"),
    q("Q47", "        _require_int(self.request_id, \"request_id\", MIN_REQUEST_ID, MAX_REQUEST_ID)", "        _require_int(self.request_id, \"request_id\", 0, MAX_REQUEST_ID)", "request id 0 accepted"),
    q("Q48", "        if type(params) is not tuple:\n            raise ValueError(\"params must be a tuple of stream names\")", "        if False:\n            raise ValueError(\"params must be a tuple of stream names\")", "params may be a list"),
    q("Q49", "CONTROL_FRAMES_PER_SECOND: Final = 4", "CONTROL_FRAMES_PER_SECOND: Final = 5", "default control rate 5"),
    q("Q50", "MAX_CONTROL_FRAMES_PER_SECOND: Final = 10", "MAX_CONTROL_FRAMES_PER_SECOND: Final = 20", "exchange limit 20"),
    q("Q51", "        if code is not None:", "        if code is not None:", "noop"),
    q("Q52", "        if self.code is not None:\n            _require_int(self.code, \"code\", MIN_CLOSE_CODE, MAX_CLOSE_CODE)", "        if self.code is not None:\n            _require_int(self.code, \"code\", MIN_CLOSE_CODE, MAX_CLOSE_CODE + 1)", "close code 5000 accepted"),
    q("Q53", "        _require_int(self.connect_ms, \"connect_ms\", MIN_DEADLINE_MS, MAX_DEADLINE_MS)", "        _require_int(self.connect_ms, \"connect_ms\", MIN_DEADLINE_MS, MAX_DEADLINE_MS + 1)", "connect deadline above the maximum"),
    q("Q54", "        _require_int(self.close_ms, \"close_ms\", MIN_DEADLINE_MS, MAX_DEADLINE_MS)", "        _require_int(self.close_ms, \"close_ms\", MIN_DEADLINE_MS - 1, MAX_DEADLINE_MS)", "close deadline below the minimum"),
]
MUTANTS = [x for x in MUTANTS if x["id"] != "Q51"]
