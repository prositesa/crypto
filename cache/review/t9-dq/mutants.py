"""The mutants of the T9 review (each is one textual edit of one file of the work copy)."""

MQ = "src/trader_domain/market_quality.py"
KEYS = "src/trader/config/keys.py"
CONS = "src/trader/config/consistency.py"

MUTANTS: list[dict] = []


def mq(mid: str, desc: str, old: str, new: str, file: str = MQ, targets: list[str] | None = None) -> None:
    entry = {"id": mid, "desc": desc, "file": file, "old": old, "new": new}
    if targets:
        entry["targets"] = targets
    MUTANTS.append(entry)


# ---- plan list: "Mutations to kill" ------------------------------------------------------------
mq("P01", "conn silence > to >=", "if silence_ns > policy.conn_silence_ms * NS_PER_MS:",
   "if silence_ns >= policy.conn_silence_ms * NS_PER_MS:")
mq("P02", "mark age > to >=", "if age_ns > limit_ms * NS_PER_MS:", "if age_ns >= limit_ms * NS_PER_MS:")
mq("P03", "book top silence <= to <", "if silence_ns <= limit_ms * NS_PER_MS:",
   "if silence_ns < limit_ms * NS_PER_MS:")
mq("P04", "proof age <= to <", "return age_ns <= policy.verify_max_age_s * NS_PER_S and (",
   "return age_ns < policy.verify_max_age_s * NS_PER_S and (")
mq("P05", "default mark age 4000 -> 7000", '"data.max_age_ms.mark",\n    default=4000,',
   '"data.max_age_ms.mark",\n    default=7000,', file=KEYS)
mq("P06", "QUIET granted without a proof", "if _proof_covers(proof, since, policy, now_mono_ns):",
   "if True:")
mq("P07", "proof age ignored", "return age_ns <= policy.verify_max_age_s * NS_PER_S and (",
   "return True and (")
mq("P08", "grace ignored (D12)", "grace_ns = _grace_ns(facts, policy)", "grace_ns = 0")
mq("P09", "throttled silence floor replaced by realtime floor",
   "floor_ms = policy.max_age_book_top_throttled_ms if throttled else policy.max_age_book_top_ms",
   "floor_ms = policy.max_age_book_top_ms")
mq("P10", "session NO_TRADING turns STALE into QUIET",
   "if _proof_covers(proof, since, policy, now_mono_ns):",
   "if facts.session_no_trading or _proof_covers(proof, since, policy, now_mono_ns):")
mq("P11", "UNKNOWN status mapped to PASS",
   "    if state is DataState.UNKNOWN:\n        return VerdictStatus.UNKNOWN\n    return VerdictStatus.FAIL",
   "    if state is DataState.UNKNOWN:\n        return VerdictStatus.PASS\n    return VerdictStatus.FAIL")
mq("P12", "EXCLUDED symbol scored", "    if not record.is_trading:\n        return Admission.EXCLUDED",
   "    if False:\n        return Admission.EXCLUDED")
mq("P13", "hysteresis clear hold removed",
   "if now - track.clearing_since_ns < self._policy.clear_hold_ns * factor:", "if False:")
mq("P14", "deviation computed against the index", "    mark = mark_price.mark\n    if _band_breached",
   "    mark = mark_price.index\n    if _band_breached")
mq("P15", "absolute latency without uncertainty", "worst_ms = p95 + uncertainty_ms", "worst_ms = p95")
mq("P16", "breadth counts QUIET in the denominator",
   "counted = [item for item in scored if item.own_state is not DataState.QUIET]",
   "counted = list(scored)")
mq("P17", "tick check applied to the mark price",
   "    if mark is not None and not _is_positive(mark.mark):\n        found.append(_Finding(DataState.INVALID, Reason.PRICE_NOT_POSITIVE))\n",
   "    if mark is not None and not _is_positive(mark.mark):\n        found.append(_Finding(DataState.INVALID, Reason.PRICE_NOT_POSITIVE))\n    if mark is not None and _is_positive(mark.mark):\n        found.extend(_book_price_findings(record, mark.mark))\n")
mq("P18", "THROTTLED grace replaced by realtime grace",
   "grace_ms = policy.verify_grace_throttled_ms if facts.throttled else policy.verify_grace_ms",
   "grace_ms = policy.verify_grace_ms")

# ---- thresholds: > to >= ------------------------------------------------------------------------
mq("T01", "grace elapsed >= to >", "if now_mono_ns - proof.verified_at_mono_ns >= grace_ns",
   "if now_mono_ns - proof.verified_at_mono_ns > grace_ns")
mq("T02", "REST ahead > to >=", "if proof.rest_update_id > local_id:", "if proof.rest_update_id >= local_id:")
mq("T03", "lag above max > to >=", "if worst_ms > policy.max_lag_ms:", "if worst_ms >= policy.max_lag_ms:")
mq("T04", "lag above warn > to >=", "elif worst_ms > policy.lag_warn_ms:", "elif worst_ms >= policy.lag_warn_ms:")
mq("T05", "excess fail > to >=", "if excess > policy.lag_excess_fail_ms:", "if excess >= policy.lag_excess_fail_ms:")
mq("T06", "excess warn > to >=", "elif excess > policy.lag_excess_warn_ms:", "elif excess >= policy.lag_excess_warn_ms:")
mq("T07", "rest rtt fail > to >=", "if median > policy.rest_rtt_fail_ms:", "if median >= policy.rest_rtt_fail_ms:")
mq("T08", "rest rtt warn > to >=", "elif median > policy.rest_rtt_warn_ms:", "elif median >= policy.rest_rtt_warn_ms:")
mq("T09", "loop lag fail > to >=", "if p99 > policy.loop_lag_fail_ms:", "if p99 >= policy.loop_lag_fail_ms:")
mq("T10", "loop lag warn > to >=", "if p99 > policy.loop_lag_warn_ms:", "if p99 >= policy.loop_lag_warn_ms:")
mq("T11", "reconnect storm >= to >", "if count >= policy.reconnect_storm_n:", "if count > policy.reconnect_storm_n:")
mq("T12", "reconnect burst >= to >", "if count >= policy.reconnect_warn_n:", "if count > policy.reconnect_warn_n:")
mq("T13", "breadth fault >= to >", "if share >= policy.global_stale_frac:", "if share > policy.global_stale_frac:")
mq("T14", "breadth degraded >= to >", "if share >= policy.global_warn_frac:", "if share > policy.global_warn_frac:")
mq("T15", "deviation fail > to >=", "if deviation > Decimal(policy.max_dev_bps):", "if deviation >= Decimal(policy.max_dev_bps):")
mq("T16", "deviation warn > to >=", "elif deviation > Decimal(policy.warn_dev_bps):", "elif deviation >= Decimal(policy.warn_dev_bps):")
mq("T17", "hole deadline > to >=", "if hole_ns > policy.backfill_deadline_s * NS_PER_S:",
   "if hole_ns >= policy.backfill_deadline_s * NS_PER_S:")
mq("T18", "book resync storm > to >=", "facts.resyncs_in_window > policy.max_resyncs_per_hour",
   "facts.resyncs_in_window >= policy.max_resyncs_per_hour")
mq("T19", "book verify age > to >=", "verify_age_ns is None or verify_age_ns > policy.verify_max_age_s * NS_PER_S",
   "verify_age_ns is None or verify_age_ns >= policy.verify_max_age_s * NS_PER_S")
mq("T20", "listing age > to >=", "if listing_age_ns is None or listing_age_ns > listing_max_age_ns:",
   "if listing_age_ns is None or listing_age_ns >= listing_max_age_ns:")
mq("T21", "overage > to >=", "return lag_ms > policy.max_msg_age_ms", "return lag_ms >= policy.max_msg_age_ms")
mq("T22", "clock step > to >=", "return abs(wall_delta_ns - mono_delta_ns) > allowance_ns",
   "return abs(wall_delta_ns - mono_delta_ns) >= allowance_ns")
mq("T23", "first-frame deadline > to >=", "and waited_ns is not None and waited_ns > deadline_ns",
   "and waited_ns is not None and waited_ns >= deadline_ns")
mq("T24", "min price bound < to <=", "if price < record.min_price or", "if price <= record.min_price or")
mq("T25", "band breach > to >=", "if (high is not None and price > high)", "if (high is not None and price >= high)")
mq("T26", "band low breach < to <=", "or (low is not None and price < low):", "or (low is not None and price <= low):")
mq("T27", "mark age rest limit replaced by stream limit", "        limit_ms = policy.max_age_mark_rest_ms\n",
   "        limit_ms = policy.max_age_mark_ms\n")
mq("T28", "tracker samples minimum", "if stats.n < MIN_LAG_SAMPLES or p95 is None or excess is None:",
   "if stats.n < 1 or p95 is None or excess is None:")
mq("T29", "loop lag minimum", "if stats.n < MIN_LAG_SAMPLES or p99 is None:", "if stats.n < 1 or p99 is None:")
mq("T30", "sample window horizon < to <=", "while self._samples and self._samples[0][0] < horizon:",
   "while self._samples and self._samples[0][0] <= horizon:")

# ---- proof logic ---------------------------------------------------------------------------------
mq("R01", "proof need not be after the silence began",
   "        proof.verified_at_mono_ns >= silence_start_ns\n    )", "        True\n    )")
mq("R02", "REST-vs-local mismatch no longer DESYNC",
   "if proof.rest_update_id == local_id and not proof.top_matches:",
   "if proof.rest_update_id == local_id and False:")
mq("R03", "proof fault ignored", "    if fault is not None:\n        return _decide(InputKind.BOOK_TOP",
   "    if False:\n        return _decide(InputKind.BOOK_TOP")
mq("R04", "silence measured from last change only (tracking start ignored)",
   "since = max(last_change, facts.tracking_since_mono_ns)", "since = last_change")
mq("R05", "oldest graced proof used instead of the newest",
   "return max(ready, key=lambda proof: proof.verified_at_mono_ns, default=None)",
   "return min(ready, key=lambda proof: proof.verified_at_mono_ns, default=None)")
mq("R06", "heartbeat ignored", "    if not heartbeat_ok:\n        return _make(InputKind.BOOK_TOP, DataState.STALE",
   "    if False:\n        return _make(InputKind.BOOK_TOP, DataState.STALE")
mq("R07", "dead link ignored by the book top",
   "    if connection is DataState.DISCONNECTED:\n        return _make(\n            InputKind.BOOK_TOP,",
   "    if False:\n        return _make(\n            InputKind.BOOK_TOP,")
mq("R08", "unproven link ignored by the book top",
   "    if connection is DataState.UNKNOWN:\n        return _make(\n            InputKind.BOOK_TOP, DataState.UNKNOWN",
   "    if False:\n        return _make(\n            InputKind.BOOK_TOP, DataState.UNKNOWN")
mq("R09", "silence limit uses floor division", "wanted_ms = math.ceil(policy.silence_k / effective_rate * MS_PER_S)",
   "wanted_ms = math.floor(policy.silence_k / effective_rate * MS_PER_S)")
mq("R10", "silence limit rate floor max -> min", "effective_rate = max(rate_per_s, 1 / policy.silence_cap_s)",
   "effective_rate = min(rate_per_s, 1 / policy.silence_cap_s)")
mq("R11", "no first row is FRESH instead of UNKNOWN",
   "return _make(InputKind.BOOK_TOP, DataState.UNKNOWN, (Reason.AWAITING_FIRST_ROW,))",
   "return _make(InputKind.BOOK_TOP, DataState.FRESH)")

# ---- price sanity --------------------------------------------------------------------------------
mq("S01", "crossed top not detected", "    elif top.is_crossed:\n", "    elif False:\n")
mq("S02", "empty side not detected", "        if price == 0 and qty == 0:\n            empty_side = True",
   "        if False:\n            empty_side = True")
mq("S03", "off-tick not detected", "off_tick = not remainder.is_zero()", "off_tick = False")
mq("S04", "max price bound ignored", "(record.max_price > 0 and price > record.max_price)", "False")
mq("S05", "percent band disabled", "    if up is None or down is None:\n        return False\n    high",
   "    if True:\n        return False\n    high")
mq("S06", "zero quantity allowed", "        elif not _is_positive(qty):\n", "        elif False:\n")
mq("S07", "deviation fail hold removed", "_Finding(\n                    DataState.INVALID, _deviation_reason(mid, mark_price), policy.enter_hold_dev_ms\n                )",
   "_Finding(\n                    DataState.INVALID, _deviation_reason(mid, mark_price), 0\n                )")
mq("S08", "band breach hold removed",
   "_Finding(DataState.INVALID, Reason.OUTSIDE_PERCENT_BAND, policy.enter_hold_dev_ms)",
   "_Finding(DataState.INVALID, Reason.OUTSIDE_PERCENT_BAND, 0)")
mq("S09", "no price at all is FRESH", "return _make(InputKind.PRICE, DataState.UNKNOWN, (Reason.NO_PRICE_YET,))",
   "return _make(InputKind.PRICE, DataState.FRESH)")

# ---- latency / rtt / reconnects / resume / breadth ---------------------------------------------------
mq("L01", "excess baseline uses the max instead of the min", "        floor = min(\n", "        floor = max(\n")
mq("L02", "unusable clock treated as zero uncertainty",
   "    found: list[_Finding] = []\n    evidence: list[tuple[str, int]] = [\n        (\"samples\", stats.n),\n        (\"lag_p95_ms\", round(p95)),",
   "    uncertainty_ms = 0.0 if uncertainty_ms is None else uncertainty_ms\n    found: list[_Finding] = []\n    evidence: list[tuple[str, int]] = [\n        (\"samples\", stats.n),\n        (\"lag_p95_ms\", round(p95)),")
mq("L03", "uncertainty of an unusable estimate is reported", "    if not estimate.usable_for_signing or estimate.uncertainty_ns is None:\n        return None",
   "    if estimate.uncertainty_ns is None:\n        return None")
mq("L04", "lag sign convention flipped", "return (received_utc_ns + offset_ns - event_ms * NS_PER_MS) / NS_PER_MS",
   "return (received_utc_ns - offset_ns - event_ms * NS_PER_MS) / NS_PER_MS")
mq("L05", "nearest rank floors", "return -(-percent * count // PERCENT_FULL)", "return percent * count // PERCENT_FULL")
mq("L06", "rest rtt ignores sample age", "median = window.median_ms(host, now_mono_ns, max_age_ns)",
   "median = window.median_ms(host, now_mono_ns, 10**30)")
mq("L07", "rest rtt host without fresh sample is ignored",
   "            found.append(_Finding(DataState.UNKNOWN, Reason.REST_RTT_UNMEASURED))\n            continue",
   "            continue")
mq("L08", "no REST host at all is FRESH",
   "return _make(InputKind.REST_RTT, DataState.UNKNOWN, (Reason.REST_RTT_UNMEASURED,))",
   "return _make(InputKind.REST_RTT, DataState.FRESH)")
mq("L09", "rest rtt median replaced by p95", "return nearest_rank_percentile([rtt for stamp, rtt in samples if stamp >= horizon], P50)",
   "return nearest_rank_percentile([rtt for stamp, rtt in samples if stamp >= horizon], P95)")
mq("L10", "reconnects outside the window counted", "count = sum(1 for stamp in reconnect_mono_ns if stamp >= horizon)",
   "count = sum(1 for stamp in reconnect_mono_ns)")
mq("L11", "resume ignores the estimator reasons",
   "    if estimator is not None:\n        reasons.extend(", "    if False:\n        reasons.extend")
mq("L12", "no scored symbol is FRESH for breadth",
   "return _make(InputKind.BREADTH, DataState.UNKNOWN, (Reason.BREADTH_NO_SYMBOLS,))",
   "return _make(InputKind.BREADTH, DataState.FRESH)")
mq("L13", "breadth counts excluded symbols", "scored = [item for item in verdicts if not item.excluded]",
   "scored = list(verdicts)")
mq("L14", "breadth uses the shown state, not own_state", "bad = sum(1 for item in counted if item.own_state in _BREADTH_STATES)",
   "bad = sum(1 for item in counted if item.state in _BREADTH_STATES)")
mq("L15", "activity rate never decays", "return self._weight * math.exp(-elapsed / self._tau_ns), now_mono_ns",
   "return self._weight, now_mono_ns")
mq("L16", "baseline points never expire", "(median for stamp, median in self._points if stamp >= horizon)",
   "(median for stamp, median in self._points)")
mq("L17", "latency minimum point step removed", "if kept and recv_mono_ns >= self._next_point_ns:",
   "if kept and True:")

# ---- candles / book / connection / admission -----------------------------------------------------
mq("C01", "due bar < to <=", "if due_open is not None and latest < due_open:", "if due_open is not None and latest <= due_open:")
mq("C02", "missing bar after the look-up is LAGGING, not STALE",
   "found.append(_Finding(DataState.STALE, Reason.BAR_MISSING))", "found.append(_Finding(DataState.LAGGING, Reason.BAR_MISSING))")
mq("C03", "unusable clock does not make candles UNKNOWN",
   "        found.append(_Finding(DataState.UNKNOWN, Reason.CLOCK_UNUSABLE))\n    else:\n        due_open",
   "        pass\n    else:\n        due_open")
mq("C04", "missing frame ignored", "        if fact is None:\n            found.append(_Finding(DataState.UNKNOWN, Reason.CANDLES_MISSING))\n        else:",
   "        if fact is None:\n            pass\n        else:")
mq("C05", "no closed bar held is FRESH", "        return [_Finding(DataState.UNKNOWN, Reason.CANDLES_MISSING)]",
   "        return []")
mq("B01", "top mismatch limit 2 -> 3", "TOPCHECK_MISMATCH_LIMIT: Final = 2", "TOPCHECK_MISMATCH_LIMIT: Final = 3")
mq("B02", "never-verified book is trusted",
   "verify_age_ns is None or verify_age_ns > policy.verify_max_age_s * NS_PER_S",
   "verify_age_ns is not None and verify_age_ns > policy.verify_max_age_s * NS_PER_S")
mq("B03", "syncing book is FRESH", "    elif state in _BOOK_SYNCING:\n        found.append(_Finding(DataState.UNKNOWN, Reason.BOOK_SYNCING))",
   "    elif state in _BOOK_SYNCING:\n        pass")
mq("B04", "RESYNC_LIMITED not a storm", "if state is BookState.RESYNC_LIMITED or facts.resyncs_in_window",
   "if facts.resyncs_in_window")
mq("N01", "reconnecting link not DISCONNECTED", "phase in (LinkPhase.RECONNECTING, LinkPhase.CLOSED) or (",
   "phase in (LinkPhase.CLOSED,) or (")
mq("N02", "first-time CONNECTING not UNKNOWN", "    if phase is LinkPhase.CONNECTING:\n        return _make(InputKind.CONNECTION, DataState.UNKNOWN, (Reason.LINK_NOT_LIVE,))",
   "    if phase is LinkPhase.CONNECTING:\n        return _make(InputKind.CONNECTION, DataState.FRESH)")
mq("N03", "SUBSCRIBING link may pass", "if phase is LinkPhase.SUBSCRIBING or facts.last_frame_mono_ns is None:",
   "if facts.last_frame_mono_ns is None:")
mq("N04", "mark: dead link ignored", "    if connection is DataState.DISCONNECTED:\n        return _make(InputKind.MARK, DataState.DISCONNECTED",
   "    if False:\n        return _make(InputKind.MARK, DataState.DISCONNECTED")
mq("N05", "REST mark is FRESH, not LAGGING", "        fresh_state = DataState.LAGGING\n", "        fresh_state = DataState.FRESH\n")
mq("N06", "missing mark row is not STALE",
   "    if age_ns is None:\n        return _make(\n            InputKind.MARK,\n            DataState.STALE,",
   "    if age_ns is None:\n        return _make(\n            InputKind.MARK,\n            DataState.LAGGING,")

# ---- aggregation / gate / codes -----------------------------------------------------------------
mq("A01", "global UNKNOWN does not close the gate", "        GlobalState.DEGRADED,\n    )\n\n\ndef aggregate_global",
   "        GlobalState.DEGRADED,\n        GlobalState.UNKNOWN,\n    )\n\n\ndef aggregate_global")
mq("A02", "gate rank <= LAGGING -> <= STALE", "return state.rank <= DataState.LAGGING.rank and global_state in (",
   "return state.rank <= DataState.STALE.rank and global_state in (")
mq("A03", "allows_entries lets UNKNOWN through", "return self.state in (GlobalState.OK, GlobalState.DEGRADED)",
   "return self.state is not GlobalState.NO_TRADE")
mq("A04", "BOOK failure raises the stale code", "    if kind is InputKind.BOOK:\n        return NoTradeCode.MISSING_ORDER_BOOK",
   "    if kind is InputKind.BOOK:\n        return NoTradeCode.STALE_MARKET_DATA")
mq("A05", "DESYNC/CROSSED raise the stale code", "    if state in _LONG_CLEAR_STATES:\n        return NoTradeCode.MISSING_ORDER_BOOK",
   "    if state in _LONG_CLEAR_STATES:\n        return NoTradeCode.STALE_MARKET_DATA")
mq("A06", "latency kinds raise the stale code", "    if kind in _LATENCY_KINDS:\n        return NoTradeCode.ABNORMAL_LATENCY",
   "    if False:\n        return NoTradeCode.ABNORMAL_LATENCY")
mq("A07", "INVALID raises the stale code", "    if state is DataState.INVALID:\n        return NoTradeCode.INVALID_PRICE",
   "    if False:\n        return NoTradeCode.INVALID_PRICE")
mq("A08", "missing global input counts as FRESH",
   "ordered = tuple(by_kind.get(kind) or _missing(kind, now_mono_ns) for kind in GLOBAL_KINDS)",
   "ordered = tuple(by_kind.get(kind) or _make(kind, DataState.FRESH) for kind in GLOBAL_KINDS)")
mq("A09", "missing critical symbol input counts as FRESH",
   "by_kind.get(kind) or _missing(kind, now_mono_ns) for kind in _required_kinds(requirements)",
   "by_kind.get(kind) or _make(kind, DataState.FRESH) for kind in _required_kinds(requirements)")
mq("A10", "no UNKNOWN symbol floor", "    if state is GlobalState.UNKNOWN:\n        reasons = tuple(",
   "    if False:\n        reasons = tuple(")
mq("A11", "global state is the best, not the worst", "state = max((_GLOBAL_OF_STATUS[item.status] for item in ordered), key=lambda item: item.rank)",
   "state = min((_GLOBAL_OF_STATUS[item.status] for item in ordered), key=lambda item: item.rank)")
mq("A12", "UNKNOWN global inputs raise no code",
   "        if item.status in (VerdictStatus.FAIL, VerdictStatus.UNKNOWN)\n        if (code := ntc_code_for(item.kind, item.state)) is not None\n    )\n    latency",
   "        if item.status in (VerdictStatus.FAIL,)\n        if (code := ntc_code_for(item.kind, item.state)) is not None\n    )\n    latency")
mq("A13", "global codes not added when the feed closes the gate", "        if not global_verdict.allows_entries:\n            codes.update(global_verdict.ntc_codes)",
   "        if False:\n            codes.update(global_verdict.ntc_codes)")
mq("A14", "provisional verdict has an open gate", "    gate = False\n    if global_verdict is not None:", "    gate = True\n    if global_verdict is not None:")
mq("A15", "symbol floor not applied", "        state = worse_state(own_state, global_verdict.symbol_floor)",
   "        state = own_state")
mq("A16", "own_state is the best critical input", "own_state = max((item.state for item in critical), key=lambda state: state.rank)",
   "own_state = min((item.state for item in critical), key=lambda state: state.rank)")
mq("A17", "non-critical book counted when not required", "    if requirements.book:\n        kinds.append(InputKind.BOOK)",
   "    if True:\n        kinds.append(InputKind.BOOK)")
mq("A18", "critical candles ignored", "    if requirements.candles:\n        kinds.append(InputKind.CANDLES)",
   "    if False:\n        kinds.append(InputKind.CANDLES)")
mq("A19", "stale listing is not UNKNOWN", "        unknown = _make(\n            InputKind.CONNECTION, DataState.UNKNOWN, (Reason.LISTING_STALE,), since=now_mono_ns\n        )",
   "        unknown = _make(\n            InputKind.CONNECTION, DataState.FRESH, since=now_mono_ns\n        )")
mq("A20", "worst finding chosen as the mildest", "ordered = sorted(findings, key=lambda found: -found.state.rank)",
   "ordered = sorted(findings, key=lambda found: found.state.rank)")
mq("A21", "hold of the worst state is the max", "hold = min(found.hold_ms for found in ordered if found.state is worst)",
   "hold = max(found.hold_ms for found in ordered if found.state is worst)")

# ---- hysteresis ------------------------------------------------------------------------------------
mq("H01", "structural states clear as fast as the others", "factor = STRUCTURAL_CLEAR_FACTOR if track.long_clear else 1",
   "factor = 1")
mq("H02", "entry hold removed", "hold_ns = raw.enter_hold_ms * NS_PER_MS", "hold_ns = 0")
mq("H03", "step down shows the latest raw, not the worst", "lowered = track.clearing_worst", "lowered = raw")
mq("H04", "clearing never restarts", "        track.pending_since_ns = None\n        track.clearing_since_ns = None\n        track.clearing_worst = None\n        track.effective = replace",
   "        track.pending_since_ns = None\n        track.effective = replace")
mq("H05", "worse verdict needs the clear hold too", "if shown is None or raw.state.rank > shown.state.rank:",
   "if shown is None:")
mq("H06", "pending fallback never worse-protects", "        if shown is not None and shown.state.rank >= DataState.LAGGING.rank:\n            return shown",
   "        if False:\n            return shown")
mq("H07", "long clear flag never set", "        if verdict.state in _LONG_CLEAR_STATES:\n            track.long_clear = True",
   "        if False:\n            track.long_clear = True")
mq("H08", "long clear flag never reset", "        elif verdict.state.rank <= DataState.LAGGING.rank:\n            track.long_clear = False",
   "        elif False:\n            track.long_clear = False")
mq("H09", "backward clock not clamped", "        if now < track.last_ns:\n            self.backward_steps += 1\n            now = track.last_ns",
   "        if now < track.last_ns:\n            self.backward_steps += 1")
mq("H10", "forget keeps the memory", "        for key in [key for key in self._tracks if key[0] == subject]:\n            del self._tracks[key]",
   "        pass")
mq("H11", "subject not part of the key", "        key = (subject, raw.kind)\n        track = self._tracks.get(key)",
   "        key = ('x', raw.kind)\n        track = self._tracks.get(key)")
mq("H12", "refresh restarts when shown (since lost)", "track.effective = replace(raw, since_mono_ns=shown.since_mono_ns, enter_hold_ms=0)",
   "track.effective = replace(raw, since_mono_ns=raw.since_mono_ns, enter_hold_ms=0)")

# ---- config: consistency rules ----------------------------------------------------------------------
cfg = ["tests/unit/config/test_market_data_keys.py"]
mq("K01", "strict ordering allows equality", "broken = low >= high if rule.strict else low > high",
   "broken = low > high if rule.strict else low > high", targets=cfg)
mq("K02", "non-strict ordering becomes strict", "broken = low >= high if rule.strict else low > high",
   "broken = low >= high", targets=cfg)
mq("K03", "ordering lag warn/max dropped", '    _Ordering("lag_warn_ms", "max_lag_ms"),\n', "", targets=cfg)
mq("K04", "ordering verify interval/max age dropped", '    _Ordering("verify_interval_s", "verify_max_age_s"),\n', "", targets=cfg)
mq("K05", "ordering conn silence/first msg dropped", '    _Ordering("conn_silence_ms", "first_msg_deadline_ms"),\n', "", targets=cfg)
mq("K06", "ordering warn dev/max dev dropped", '    _Ordering("warn_dev_bps", "max_dev_bps"),\n', "", targets=cfg)
mq("K07", "scale of the throttled grace ordering lost",
   '_Ordering("verify_grace_throttled_ms", "verify_max_age_s", high_scale=MS_PER_S)',
   '_Ordering("verify_grace_throttled_ms", "verify_max_age_s")', targets=cfg)
mq("K08", "slow push mark minimum 7000 -> 6000", "MARK_AGE_MIN_FOR_3S_PUSH_MS: Final = 7000",
   "MARK_AGE_MIN_FOR_3S_PUSH_MS: Final = 6000", targets=cfg)
mq("K09", "slow push silence minimum 3500 -> 3000", "SLOW_PUSH_MIN_SILENCE_MS: Final = 3500",
   "SLOW_PUSH_MIN_SILENCE_MS: Final = 3000", targets=cfg)
mq("K10", "default lag max 3000 -> 1500 (equals warn)", '"data.max_lag_ms",\n    default=3000,',
   '"data.max_lag_ms",\n    default=1500,', file=KEYS, targets=cfg)
mq("K11", "default verify grace throttled 8000 -> 2000", '"data.verify_grace_throttled_ms",\n    default=8000,',
   '"data.verify_grace_throttled_ms",\n    default=2000,', file=KEYS, targets=cfg)
mq("K12", "default silence cap 180 -> 120", '"data.silence_cap_s",\n    default=180,',
   '"data.silence_cap_s",\n    default=120,', file=KEYS, targets=cfg)
mq("K13", "default global stale frac 0.5 -> 0.6", '"data.global_stale_frac",\n    default=0.5,',
   '"data.global_stale_frac",\n    default=0.6,', file=KEYS, targets=cfg)
