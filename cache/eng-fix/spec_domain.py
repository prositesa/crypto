OB = "src/trader_domain/order_book.py"
CA = "src/trader_domain/candles.py"
MM = "src/trader_domain/market_models.py"
SS = "src/trader_domain/stream_seam.py"
FA = "src/trader/adapters/base/transport/faults.py"
WS = "src/trader/adapters/base/transport/ws_transport.py"

T_OB = ["tests/unit/domain/test_order_book.py"]
T_CA = ["tests/unit/domain/test_candles.py"]
T_MM = ["tests/unit/domain/test_market_models.py"]
T_SS = ["tests/unit/domain/test_stream_seam.py"]
T_WS = ["tests/contract/stream/test_ws_transport.py"]
T_POLICY = ["tests/unit/transport/test_stream_policy.py"]
T_LIVE = ["tests/contract/stream/test_ws_transport_live.py"]
T_CANCEL = ["tests/contract/stream/test_ws_transport_cancel.py"]

SNAPSHOT_CAP = (
    '    if len(levels) > MAX_LEVELS_PER_SIDE:\n'
    '        return f"{name} holds more than {MAX_LEVELS_PER_SIDE} levels"\n'
    '    previous: Decimal | None = None\n'
)
DELTA_CAP = (
    '    if len(levels) > MAX_LEVELS_PER_SIDE:\n'
    '        return f"{name} holds more than {MAX_LEVELS_PER_SIDE} levels"\n'
    '    seen: set[Decimal] = set()\n'
)

MUTANTS = [
    ("O63 view frontier: > levels + 1", OB, "len(side.prices) > levels:", "len(side.prices) > levels + 1:", T_OB),
    ("O42 view frontier: >= levels", OB, "len(side.prices) > levels:", "len(side.prices) >= levels:", T_OB),
    ("O65 snapshot cap removed", OB, SNAPSHOT_CAP, SNAPSHOT_CAP.replace("if len(levels) > MAX_LEVELS_PER_SIDE:", "if False:"), T_OB),
    ("O35 snapshot cap: >=", OB, SNAPSHOT_CAP, SNAPSHOT_CAP.replace("> MAX_LEVELS_PER_SIDE", ">= MAX_LEVELS_PER_SIDE"), T_OB),
    ("O59 delta cap: >=", OB, DELTA_CAP, DELTA_CAP.replace("> MAX_LEVELS_PER_SIDE", ">= MAX_LEVELS_PER_SIDE"), T_OB),
    ("O60 delta cap removed", OB, DELTA_CAP, DELTA_CAP.replace("if len(levels) > MAX_LEVELS_PER_SIDE:", "if False:"), T_OB),
    ("O70 touch for bps: from the snapshot touch", OB, "known_depth_bps_ask=_distance_bps(asks[0][0], ask_frontier)", "known_depth_bps_ask=_distance_bps(asks[-1][0], ask_frontier)", T_OB),
    ("C49 from_bar closed=True", CA, "            closed=closed,\n        )", "            closed=True,\n        )", T_CA),
    ("C13 grid check minute only", CA, "if self.open_time_ms % length != 0:", "if self.open_time_ms % 60_000 != 0:", T_CA),
    ("M31 two-sided without the bid price", MM, "return self.bid > 0 and self.ask > 0 and self.bid_qty > 0 and self.ask_qty > 0", "return self.ask > 0 and self.bid_qty > 0 and self.ask_qty > 0", T_MM),
    ("M32 two-sided without the ask price", MM, "return self.bid > 0 and self.ask > 0 and self.bid_qty > 0 and self.ask_qty > 0", "return self.bid > 0 and self.bid_qty > 0 and self.ask_qty > 0", T_MM),
    ("M33 two-sided without the bid quantity", MM, "return self.bid > 0 and self.ask > 0 and self.bid_qty > 0 and self.ask_qty > 0", "return self.bid > 0 and self.ask > 0 and self.ask_qty > 0", T_MM),
    ("M34 two-sided without the ask quantity", MM, "return self.bid > 0 and self.ask > 0 and self.bid_qty > 0 and self.ask_qty > 0", "return self.bid > 0 and self.ask > 0 and self.bid_qty > 0", T_MM),
    ("M40 crossed without the ask price", MM, "return self.bid > 0 and self.ask > 0 and self.bid >= self.ask", "return self.bid > 0 and self.bid >= self.ask", T_MM),
    ("M41 crossed without the bid price", MM, "return self.bid > 0 and self.ask > 0 and self.bid >= self.ask", "return self.ask > 0 and self.bid >= self.ask", T_MM),
    ("Q35 retry_after minimum 1", SS, '_require_int(retry_after_s, "retry_after_s", 0)', '_require_int(retry_after_s, "retry_after_s", 1)', T_SS),
    ("Q35b same, through the real transport", SS, '_require_int(retry_after_s, "retry_after_s", 0)', '_require_int(retry_after_s, "retry_after_s", 1)', T_WS),
    ("FA04 classify the top exception only", FA, "    for item in exception_chain(exc):\n        for kind, fault_class, reason, text in _STREAM_OPEN_RULES:", "    for item in [exc]:\n        for kind, fault_class, reason, text in _STREAM_OPEN_RULES:", T_POLICY),
    ("W14 no prune at connect", WS, "        self._sessions = [s for s in self._sessions if s.alive]\n        check_session_ceiling", "        check_session_ceiling", T_LIVE),
    ("W48 alive is always true", WS, "        return self._connection.protocol.state is not State.CLOSED", "        return True", T_LIVE),
    ("W49 no prune at aclose", WS, "        self._sessions = [s for s in self._sessions if s.alive]\n\n    def _is_closed", "\n    def _is_closed", T_LIVE),
    ("WA1 happy eyeballs 0.25", WS, "happy_eyeballs_delay=None,", "happy_eyeballs_delay=0.25,", T_CANCEL),
    ("WA2 happy eyeballs 0.25, pin test alone", WS, "happy_eyeballs_delay=None,", "happy_eyeballs_delay=0.25,", T_CANCEL + ["-k", "tried_in_turn"]),
    ("WA3 no proto: TCP_NODELAY (name host)", WS, "                proto=TCP_PROTOCOL_NUMBER,\n", "", T_WS),
]
