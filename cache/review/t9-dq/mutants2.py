"""Wave 2 of the mutants: evidence, bookkeeping, validation, ordering (subtle behaviour)."""

MQ = "src/trader_domain/market_quality.py"
MUTANTS: list[dict] = []


def mq(mid: str, desc: str, old: str, new: str, targets: list[str] | None = None) -> None:
    entry = {"id": mid, "desc": desc, "file": MQ, "old": old, "new": new}
    if targets:
        entry["targets"] = targets
    MUTANTS.append(entry)


# ---- evidence numbers and bookkeeping -----------------------------------------------------------
mq("E01", "connection evidence silence in seconds", '("silence_ms", silence_ns // NS_PER_MS),\n        ("limit_ms", policy.conn_silence_ms),',
   '("silence_ms", silence_ns // NS_PER_S),\n        ("limit_ms", policy.conn_silence_ms),')
mq("E02", "mark evidence age in seconds", '("age_ms", age_ns // NS_PER_MS), ("limit_ms", limit_ms))', '("age_ms", age_ns // NS_PER_S), ("limit_ms", limit_ms))')
mq("E03", "book top evidence rate_milli factor", '("rate_milli", int(facts.rate_per_s * MS_PER_S)),', '("rate_milli", int(facts.rate_per_s * 100)),')
mq("E04", "deviation evidence cbps factor", '(("deviation_cbps", int(deviation * CENTI)),)', '(("deviation_cbps", int(deviation * 10)),)')
mq("E05", "proof age evidence", '("proof_age_ms", (now_mono_ns - proof.verified_at_mono_ns) // NS_PER_MS)', '("proof_age_ms", (now_mono_ns - proof.verified_at_mono_ns) // NS_PER_S)')
mq("E06", "book verify age evidence", 'evidence.append(("verify_age_ms", verify_age_ns // NS_PER_MS))', 'evidence.append(("verify_age_ms", verify_age_ns // NS_PER_S))')
mq("E07", "book top since uses last change only for FRESH", "return _make(InputKind.BOOK_TOP, DataState.FRESH, since=since, evidence=tuple(evidence))",
   "return _make(InputKind.BOOK_TOP, DataState.FRESH, since=None, evidence=tuple(evidence))")
mq("E08", "connection FRESH since", "InputKind.CONNECTION, DataState.FRESH, since=facts.last_frame_mono_ns, evidence=evidence", "InputKind.CONNECTION, DataState.FRESH, since=None, evidence=evidence")
mq("E09", "mark STALE since dropped", "            DataState.STALE,\n            (Reason.HEARTBEAT_MISSING,),\n            since=received,\n            evidence=evidence,", "            DataState.STALE,\n            (Reason.HEARTBEAT_MISSING,),\n            since=None,\n            evidence=evidence,")
mq("E10", "reasons truncation removed in symbol verdict", "reasons=tuple(dict.fromkeys(reasons))[:MAX_REASONS],", "reasons=tuple(dict.fromkeys(reasons)),")
mq("E11", "reasons duplicates kept in _decide", "reasons = tuple(dict.fromkeys(found.reason for found in ordered))", "reasons = tuple(found.reason for found in ordered)")
mq("E12", "symbol reasons duplicates kept", "reasons=tuple(dict.fromkeys(reasons))[:MAX_REASONS],", "reasons=tuple(reasons)[:MAX_REASONS],")
mq("E13", "global reasons duplicates kept", "    reasons = tuple(\n        dict.fromkeys(\n            reason\n            for item in sorted(failing, key=lambda item: -item.state.rank)",
   "    reasons = tuple(\n        (\n            reason\n            for item in sorted(failing, key=lambda item: -item.state.rank)")
mq("E14", "global connections not sorted", "connections=tuple(sorted(connections, key=lambda item: item.connection_id)),", "connections=tuple(connections),")
mq("E15", "global inputs duplicate allowed", '        if verdict.kind in by_kind:\n            raise ValueError("a global input is given twice")', "        if False:\n            raise ValueError('x')")
mq("E16", "connection duplicate allowed", "    if len(set(ids)) != len(ids):", "    if False:")
mq("E17", "symbol input duplicate allowed", '        if verdict.kind in by_kind:\n            raise ValueError("a symbol input is given twice")', "        if False:\n            raise ValueError('x')")
mq("E18", "global kind allowed as symbol input", "        if verdict.kind not in SYMBOL_KINDS:\n            raise ValueError(\"a global input is not a symbol input\")", "        if False:\n            raise ValueError('x')")
mq("E19", "symbol kind allowed as global input", "        if verdict.kind not in GLOBAL_KINDS:\n            raise ValueError(\"a symbol input is not a global input\")", "        if False:\n            raise ValueError('x')")
mq("E20", "rest_state reports latency", "rest_state=rest.status,", "rest_state=latency.status,")
mq("E21", "ntc codes unordered", "    return tuple(code for code in NoTradeCode if code in chosen)", "    return tuple(chosen)")
mq("E22", "shown inputs not in display order", "key=lambda item: SYMBOL_KINDS.index(item.kind),", "key=lambda item: 0,")
mq("E23", "floor reasons not added", "        if state is not own_state:\n            reasons.extend(global_verdict.floor_reasons)", "        if False:\n            reasons.extend(global_verdict.floor_reasons)")
mq("E24", "excluded symbol carries a code", "        gate_open=False,\n        ntc_codes=(),\n        as_of_mono_ns=now_mono_ns,\n    )\n\n\ndef _required_kinds", "        gate_open=False,\n        ntc_codes=(NoTradeCode.STALE_MARKET_DATA,),\n        as_of_mono_ns=now_mono_ns,\n    )\n\n\ndef _required_kinds")
mq("E25", "LISTING_UNKNOWN keeps no code", "            [Reason.LISTING_STALE],\n            {NoTradeCode.STALE_MARKET_DATA},", "            [Reason.LISTING_STALE],\n            set(),")

# ---- validation of the policy and of verdicts -------------------------------------------------------
mq("V01", "policy fraction may be zero", "_Fraction = Annotated[float, Field(strict=True, gt=0, le=1, allow_inf_nan=False)]", "_Fraction = Annotated[float, Field(strict=True, ge=0, le=1, allow_inf_nan=False)]")
mq("V02", "policy fraction may exceed 1", "_Fraction = Annotated[float, Field(strict=True, gt=0, le=1, allow_inf_nan=False)]", "_Fraction = Annotated[float, Field(strict=True, gt=0, le=2, allow_inf_nan=False)]")
mq("V03", "policy ints may be zero", "_PositiveInt = Annotated[int, Field(strict=True, gt=0)]", "_PositiveInt = Annotated[int, Field(strict=True, ge=0)]")
mq("V04", "policy ints not strict", "_PositiveInt = Annotated[int, Field(strict=True, gt=0)]", "_PositiveInt = Annotated[int, Field(gt=0)]")
mq("V05", "policy not frozen", 'model_config = ConfigDict(frozen=True, extra="forbid", strict=True)\n\n    max_age_book_top_ms', 'model_config = ConfigDict(frozen=False, extra="forbid", strict=True)\n\n    max_age_book_top_ms')
mq("V06", "from_values accepts missing keys silently", '        missing = [key for key in POLICY_KEYS if key not in values]\n        if missing:', "        missing = []\n        if missing:")
mq("V07", "contradiction check disabled", "        broken = policy_contradictions(\n            {name: getattr(self, name) for name in type(self).model_fields}\n        )\n        if broken:", "        broken = ()\n        if broken:")
mq("V08", "reconnect warn rounds down", "return (self.reconnect_storm_n + 1) // 2", "return self.reconnect_storm_n // 2")
mq("V09", "clear_hold_ns in ms", "return self.clear_hold_s * NS_PER_S", "return self.clear_hold_s * NS_PER_MS")
mq("V10", "InputVerdict status mismatch allowed", '        if self.status is not status_of(self.state):\n            raise ValueError("status does not follow from the state")', "        if False:\n            raise ValueError('x')")
mq("V11", "non-PASS without reason allowed", '        if self.status is not VerdictStatus.PASS and not self.reasons:\n            raise ValueError("a verdict that is not PASS must carry a reason")', "        if False:\n            raise ValueError('x')")
mq("V12", "hold on passing verdict allowed", '        if self.enter_hold_ms and self.state.rank <= DataState.LAGGING.rank:\n            raise ValueError("only a FAIL or UNKNOWN verdict can have an entry hold")', "        if False:\n            raise ValueError('x')")
mq("V13", "evidence non-int allowed", "            or type(value) is not int\n        ):", "            or False\n        ):")
mq("V14", "evidence non-ASCII name allowed", "            or not name.isascii()\n", "")
mq("V15", "top facts contradiction allowed", '        if (self.last_change_mono_ns is None) != (self.local_update_id is None):\n            raise ValueError("a top has a last change and a local update id, or neither")', "        if False:\n            raise ValueError('x')")
mq("V16", "negative since allowed", "            type(self.since_mono_ns) is not int or self.since_mono_ns < 0", "            type(self.since_mono_ns) is not int")

# ---- statistics ----------------------------------------------------------------------------------------
mq("S01", "window keeps a reordered sample at its time", "            self.reordered += 1\n            mono_ns = self._samples[-1][0]", "            self.reordered += 1")
mq("S02", "window never drops at capacity", "        if len(self._samples) > self._max_samples:\n            self._samples.popleft()\n            self.dropped += 1", "        pass")
mq("S03", "window accepts NaN", "        if not math.isfinite(value):\n            self.rejected += 1\n            return False", "        if False:\n            return False")
mq("S04", "percentile rank uses 94", "p95=values[_rank(count, P95) - 1],", "p95=values[_rank(count, 94) - 1],")
mq("S05", "p99 equals p95", "p99=values[_rank(count, P99) - 1],", "p99=values[_rank(count, P95) - 1],")
mq("S06", "tracker point needs 1 sample", "            if current.n >= MIN_LAG_SAMPLES and current.p50 is not None:", "            if current.n >= 1 and current.p50 is not None:")
mq("S07", "tracker baseline may be below window", "        if baseline_ns < window_ns:\n            raise ValueError(\"baseline_ns must not be below window_ns\")", "        if False:\n            raise ValueError('x')")
mq("S08", "tracker excess may be negative", "            excess_p50=window.p50 - floor,", "            excess_p50=window.p50 - window.p50 + (floor - floor) - 1.0,")
mq("S09", "corrected lag in seconds", "return (received_utc_ns + offset_ns - event_ms * NS_PER_MS) / NS_PER_MS", "return (received_utc_ns + offset_ns - event_ms * NS_PER_MS) / NS_PER_S")
mq("S10", "uncertainty in seconds", "return estimate.uncertainty_ns / NS_PER_MS", "return estimate.uncertainty_ns / NS_PER_S")
mq("S11", "clock step ignores drift", "WALL_CLOCK_ALLOWANCE_NS + abs(mono_delta_ns) * DEFAULT_DRIFT_BOUND_PPM // PPM_DIVISOR", "WALL_CLOCK_ALLOWANCE_NS")
mq("S12", "clock step signed", "return abs(wall_delta_ns - mono_delta_ns) > allowance_ns", "return (wall_delta_ns - mono_delta_ns) > allowance_ns")
mq("S13", "activity rate window mis-scaled", "return weight / (self._tau_ns / NS_PER_S)", "return weight")
mq("S14", "activity backward not clamped", "        if now_mono_ns < self._last_ns:\n            self.backward_steps += 1\n            now_mono_ns = self._last_ns", "        if now_mono_ns < self._last_ns:\n            self.backward_steps += 1")
mq("S15", "activity count zero allowed", "        if count <= 0:\n            raise ValueError(\"count must be positive\")", "        if False:\n            raise ValueError('x')")
mq("S16", "rest rtt negative accepted", "        if not math.isfinite(rtt_ms) or rtt_ms < 0:\n            return False", "        if not math.isfinite(rtt_ms):\n            return False")
mq("S17", "rest rtt unlimited hosts", "            if len(self._hosts) >= MAX_REST_HOSTS:\n                raise ValueError(\"too many REST hosts\")", "            pass")
mq("S18", "rest rtt keeps all samples", "samples = self._hosts[host] = deque(maxlen=REST_RTT_SAMPLES)", "samples = self._hosts[host] = deque(maxlen=64)")
mq("S19", "rest rtt host validation off", "        if type(host) is not str or not host or len(host) > MAX_NAME_CHARS or not host.isalnum():\n            raise ValueError(\"host is a short alphanumeric name\")", "        pass")
mq("S20", "nearest rank empty list", "    if not values:\n        return None\n    return sorted(values)", "    return sorted(values)")

# ---- evaluators: second-order behaviour --------------------------------------------------------------------
mq("D01", "ntc LAGGING raises a code", "    if state.rank <= DataState.LAGGING.rank:\n        return None\n    if kind in _LATENCY_KINDS:", "    if state.rank < DataState.LAGGING.rank:\n        return None\n    if kind in _LATENCY_KINDS:")
mq("D02", "gate closes on LAGGING", "return state.rank <= DataState.LAGGING.rank and global_state in (", "return state.rank < DataState.LAGGING.rank and global_state in (")
mq("D03", "gate ignores global NO_TRADE", "    return state.rank <= DataState.LAGGING.rank and global_state in (\n        GlobalState.OK,\n        GlobalState.DEGRADED,\n    )", "    return state.rank <= DataState.LAGGING.rank")
mq("D04", "worse_state tie picks second", "    return second if second.rank > first.rank else first", "    return second if second.rank >= first.rank else first")
mq("D05", "floor LAGGING for latency FAIL dropped", "    if latency.status in (VerdictStatus.WARN, VerdictStatus.FAIL):\n        return DataState.LAGGING, latency.reasons", "    if latency.status in (VerdictStatus.FAIL,):\n        return DataState.LAGGING, latency.reasons")
mq("D06", "floor LAGGING for latency WARN dropped", "    if latency.status in (VerdictStatus.WARN, VerdictStatus.FAIL):\n        return DataState.LAGGING, latency.reasons", "    if latency.status in (VerdictStatus.WARN,):\n        return DataState.LAGGING, latency.reasons")
mq("D07", "empty-side check skipped when crossed", "    if empty_side:\n        found.append(_Finding(DataState.CROSSED, Reason.EMPTY_SIDE))\n    elif top.is_crossed:", "    if top.is_crossed:\n        found.append(_Finding(DataState.CROSSED, Reason.CROSSED_TOP))\n    elif empty_side:\n        found.append(_Finding(DataState.CROSSED, Reason.EMPTY_SIDE))\n    elif False:")
mq("D08", "deviation reason picks the wrong outlier", "    if mid_gap > mark_gap:\n        return Reason.DEVIATION_MID_OUTLIER", "    if mid_gap < mark_gap:\n        return Reason.DEVIATION_MID_OUTLIER")
mq("D09", "band skipped for zero multiplier guard", "    high = _ARITHMETIC.multiply(mark, up) if up > 0 else None", "    high = _ARITHMETIC.multiply(mark, up)")
mq("D10", "positive check allows zero price", "    return value.is_finite() and value > 0", "    return value.is_finite() and value >= 0")
mq("D11", "tick check skipped for zero tick guard", "    if record.tick_size > 0:\n        try:", "    if True:\n        try:")
mq("D12", "resume step detection ignored", "    if resync_pending or step_detected:", "    if resync_pending:")
mq("D13", "resume pending ignored", "    if resync_pending or step_detected:", "    if step_detected:")
mq("D14", "reconnect horizon in ms", "horizon = now_mono_ns - policy.reconnect_storm_window_s * NS_PER_S", "horizon = now_mono_ns - policy.reconnect_storm_window_s * NS_PER_MS")
mq("D15", "breadth with only quiet symbols is FAIL", "    share = bad / len(counted) if counted else 0.0", "    share = bad / len(counted) if counted else 1.0")
mq("D16", "candle UNKNOWN for hole ignored", "    if fact.hole_since_mono_ns is not None:\n        hole_ns", "    if False:\n        hole_ns")
mq("D17", "candle mismatch ignored", "    if fact.rest_mismatch:\n        found.append(", "    if False:\n        found.append(")
mq("D18", "candle filled late ignored", "        elif fact.lookup is BarLookup.FOUND:\n            found.append(_Finding(DataState.LAGGING, Reason.BAR_FILLED_LATE))", "        elif False:\n            found.append(_Finding(DataState.LAGGING, Reason.BAR_FILLED_LATE))")
mq("D19", "book mismatch streak needs 3 via >", "if facts.top_mismatch_streak >= TOPCHECK_MISMATCH_LIMIT:", "if facts.top_mismatch_streak > TOPCHECK_MISMATCH_LIMIT:")
mq("D20", "book DESYNC state ignored", "    if state is BookState.DESYNC:\n        found.append(_Finding(DataState.DESYNC, Reason.BOOK_DESYNC))\n    elif", "    if False:\n        found.append(_Finding(DataState.DESYNC, Reason.BOOK_DESYNC))\n    elif")
mq("D21", "connection phase CLOSED treated as UNKNOWN", "    if phase in (LinkPhase.RECONNECTING, LinkPhase.CLOSED) or (", "    if phase in (LinkPhase.RECONNECTING,) or (")
mq("D22", "SUBSCRIPTION_UNPROVEN reason lost", "    elif facts.phase is LinkPhase.SUBSCRIBING and facts.last_frame_mono_ns is not None:\n        reason = Reason.SUBSCRIPTION_UNPROVEN", "    elif False:\n        reason = Reason.SUBSCRIPTION_UNPROVEN")

# ---- hysteresis second order ----------------------------------------------------------------------------------
mq("Y01", "clearing worst keeps the first not the worst", "        elif raw.state.rank > track.clearing_worst.state.rank:\n            track.clearing_worst = raw", "        elif False:\n            track.clearing_worst = raw")
mq("Y02", "pending not reset after the hold", "        track.pending_since_ns = None\n        return self._set(track, raw, now)", "        return self._set(track, raw, now)")
mq("Y03", "HOLD_PENDING reason missing", "reasons=tuple(dict.fromkeys((*raw.reasons, Reason.HOLD_PENDING)))[:MAX_REASONS],", "reasons=raw.reasons,")
mq("Y04", "pending fallback keeps FAIL status", "            status=VerdictStatus.WARN,\n            reasons=tuple(dict.fromkeys((*raw.reasons, Reason.HOLD_PENDING)))", "            status=raw.status,\n            reasons=tuple(dict.fromkeys((*raw.reasons, Reason.HOLD_PENDING)))")
mq("Y05", "transitions counted on every set", "        if previous is None or previous.state is not verdict.state:\n            track.transitions += 1", "        track.transitions += 1")
mq("Y06", "clear restarts not on a worse-but-better raw", "        track.pending_since_ns = None\n        if track.clearing_since_ns is None or track.clearing_worst is None:", "        track.pending_since_ns = None\n        track.clearing_since_ns = None if False else track.clearing_since_ns\n        if track.clearing_since_ns is None or track.clearing_worst is None:")
mq("Y07", "enter leaves the clearing timer running", "        track.clearing_since_ns = None\n        track.clearing_worst = None\n        hold_ns = raw.enter_hold_ms * NS_PER_MS", "        hold_ns = raw.enter_hold_ms * NS_PER_MS")
mq("Y08", "first verdict hold ignored", "        if shown is None or raw.state.rank > shown.state.rank:\n            return self._enter(track, raw, now)", "        if shown is None:\n            return self._set(track, raw, now)\n        if raw.state.rank > shown.state.rank:\n            return self._enter(track, raw, now)")
mq("Y09", "apply_all drops verdicts", "return tuple(self.apply(subject, verdict, now_mono_ns) for verdict in verdicts)", "return tuple(self.apply(subject, verdict, now_mono_ns) for verdict in verdicts[:1])")
mq("Y10", "len counts subjects", "        return len(self._tracks)", "        return len({key[0] for key in self._tracks})")
mq("Y11", "transitions of unknown track", "        return 0 if track is None else track.transitions", "        return 1 if track is None else track.transitions")
