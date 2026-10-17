Q = [
    "tests/unit/domain/test_market_quality.py",
    "tests/unit/domain/test_market_quality_rules.py",
    "tests/unit/domain/test_market_quality_aggregation.py",
    "tests/unit/domain/test_market_quality_properties.py",
]
CFG = [
    "tests/unit/config/test_market_data_keys.py", "tests/unit/config/test_hub_keys.py",
    "tests/unit/config/test_history_keys.py", "tests/unit/config/test_defaults.py",
    "tests/unit/config/test_properties.py",
]
T8 = [
    "tests/unit/binance_market/test_market_client.py",
    "tests/unit/binance_market/test_market_client_failures.py",
    "tests/unit/binance_market/test_exchange_now.py",
    "tests/unit/binance_market/test_shared_budgets.py",
]
SET = ["tests/unit/marketdata/test_settings.py", "tests/unit/config/test_hub_keys.py"]
MQ = "src/trader_domain/market_quality.py"
CO = "src/trader/config/consistency.py"
KE = "src/trader/config/keys.py"
MC = "src/trader/adapters/binance/market_client.py"
SE = "src/trader/marketdata/settings.py"


def m(id, file, old, new, what, tests, area="R2", **kw):
    d = {"id": id, "area": area, "file": file, "old": old, "new": new, "what": what, "tests": tests}
    d.update(kw)
    return d


MUTANTS = [
    m("R2-01", MQ, "        return weight / (self._tau_ns / NS_PER_S)", "        return weight", "activity rate not per second", Q, "T9"),
    m("R2-02", MQ, "        return self._weight * math.exp(-elapsed / self._tau_ns), now_mono_ns", "        return self._weight * math.exp(elapsed / self._tau_ns), now_mono_ns", "activity rate grows with time", Q, "T9"),
    m("R2-03", MQ, "    hold = min(found.hold_ms for found in ordered if found.state is worst)", "    hold = max(found.hold_ms for found in ordered if found.state is worst)", "the longest hold wins among equal findings", Q, "T9"),
    m("R2-04", MQ, "    if state is DataState.LAGGING:\n        return VerdictStatus.WARN", "    if state is DataState.LAGGING:\n        return VerdictStatus.PASS", "LAGGING is a PASS", Q, "T9"),
    m("R2-05", MQ, "    _Ordering(\"verify_interval_s\", \"verify_max_age_s\"),\n", "", "no rule between verify interval and max age", Q + CFG, "T9"),
    m("R2-06", MQ, "    wanted_ms = math.ceil(policy.silence_k / effective_rate * MS_PER_S)", "    wanted_ms = int(policy.silence_k / effective_rate * MS_PER_S)", "silence limit rounds down", Q, "T9"),
    m("R2-07", MQ, "                _ARITHMETIC.subtract(price, record.min_price), record.tick_size", "                price, record.tick_size", "tick measured from zero, not from the minimum price", Q, "T9"),
    m("R2-08", MQ, "        if item.status in (VerdictStatus.FAIL, VerdictStatus.UNKNOWN)\n        if (code := ntc_code_for(item.kind, item.state)) is not None\n    )\n    latency", "        if item.status in (VerdictStatus.FAIL,)\n        if (code := ntc_code_for(item.kind, item.state)) is not None\n    )\n    latency", "UNKNOWN global input raises no NTC code", Q, "T9"),
    m("R2-09", MQ, "        return DataState.UNKNOWN, reasons", "        return DataState.STALE, reasons", "UNKNOWN feed floors symbols at STALE", Q, "T9"),
    m("R2-10", MQ, "        state = worse_state(own_state, global_verdict.symbol_floor)", "        state = own_state", "global floor never applied", Q, "T9"),
    m("R2-11", MQ, "        provisional=False,\n        inputs=(),\n        reasons=(reason,),\n        gate_open=False,", "        provisional=False,\n        inputs=(),\n        reasons=(reason,),\n        gate_open=True,", "excluded symbol has an open gate", Q, "T9"),
    m("R2-12", MQ, "            excess_p50=window.p50 - floor,", "            excess_p50=floor,", "excess is the floor", Q, "T9"),
    m("R2-13", MQ, "_Fraction = Annotated[float, Field(strict=True, gt=0, le=1, allow_inf_nan=False)]", "_Fraction = Annotated[float, Field(strict=True, gt=0, le=2, allow_inf_nan=False)]", "fraction above 1 accepted", Q + CFG, "T9"),
    m("R2-14", MQ, "        if now < track.last_ns:\n            self.backward_steps += 1\n            now = track.last_ns", "        if now < track.last_ns:\n            self.backward_steps += 1", "hysteresis time may go backwards", Q, "T9"),
    m("R2-15", MQ, "    share = bad / len(counted) if counted else 0.0", "    share = bad / len(scored) if counted else 0.0", "breadth share over all scored symbols", Q, "T9"),
    m("R2-16", MQ, "        track.clearing_since_ns = None\n        track.clearing_worst = None\n        hold_ns = raw.enter_hold_ms * NS_PER_MS", "        hold_ns = raw.enter_hold_ms * NS_PER_MS", "a worse verdict does not restart the clearing wait", Q, "T9"),
    m("R2-17", MQ, "        if self._samples and mono_ns < self._samples[-1][0]:", "        if self._samples and mono_ns <= self._samples[-1][0]:", "equal sample times counted as reordered", Q, "T9"),
    m("R2-18", MQ, "    if uncertainty_ms is None:\n        found.append(_Finding(DataState.UNKNOWN, Reason.CLOCK_UNUSABLE))", "    if uncertainty_ms is None:\n        found.append(_Finding(DataState.LAGGING, Reason.CLOCK_UNUSABLE))", "unusable clock is only LAGGING", Q, "T9"),
    m("R2-19", MQ, "    if not estimate.usable_for_signing or estimate.uncertainty_ns is None:\n        return None", "    if estimate.uncertainty_ns is None:\n        return None", "unusable estimate gives an uncertainty", Q, "T9"),
    m("R2-20", CO, "    if isinstance(age, int) and age < MARK_AGE_MIN_FOR_3S_PUSH_MS:", "    if isinstance(age, int) and age <= MARK_AGE_MIN_FOR_3S_PUSH_MS:", "7000 refused for the 3 s push", CFG, "T9"),
    m("R2-21", CO, "    if isinstance(silence, int) and silence < SLOW_PUSH_MIN_SILENCE_MS:", "    if isinstance(silence, int) and silence <= SLOW_PUSH_MIN_SILENCE_MS:", "3500 refused for the 3 s push", CFG, "T9"),
    m("R2-22", CO, "        and abort * MS_PER_S <= silence", "        and abort * MS_PER_S < silence", "abort equal to the silence limit accepted", CFG, "T11"),
    m("R2-23", CO, "        and initial > longest\n", "        and initial >= longest\n", "equal backoff bounds refused", CFG, "T11"),
    m("R2-24", CO, "    if limit is not None and levels is not None and limit < MIN_LEVELS_FACTOR * levels:", "    if limit is not None and levels is not None and limit <= MIN_LEVELS_FACTOR * levels:", "snapshot limit equal to twice the levels refused", CFG, "T12"),
    m("R2-25", CO, "        if len(set(named)) > most:", "        if len(set(named)) >= most:", "watch list equal to the maximum refused", CFG, "T12"),
    m("R2-26", CO, "    if speed is None or str(getattr(speed, \"value\", speed)) != SLOW_PUSH_SPEED:\n        return []", "    if speed is None:\n        return []", "slow push rule applies to every speed", CFG, "T9"),
    m("R2-27", KE, "    default=300,\n    ge=60,\n    le=3600,", "    default=300,\n    ge=60,\n    le=36000,", "exchange info refresh up to 10 hours", CFG, "T10"),
    m("R2-28", KE, "    default=23,\n    ge=1,\n    le=24,", "    default=23,\n    ge=1,\n    le=48,", "rotation after up to 48 hours", CFG, "T11"),
    m("R2-29", KE, "    default=25,\n    ge=1,\n    le=100,", "    default=25,\n    ge=1,\n    le=1000,", "book symbols up to 1000", CFG, "T12"),
    m("R2-30", KE, "    default=10,\n    le=1000,", "    default=10,\n    le=100000,", "book min levels up to 100000", CFG, "T12"),
    m("R2-31", KE, "    default=\"\",\n    max_length=512,", "    default=\"\",\n    max_length=51200,", "watch symbols text up to 51200 characters", CFG, "T12"),
    m("R2-32", MC, "drop_forming_bar(parse_klines(payload), now.now_ms, now.uncertainty_ms)", "drop_forming_bar(parse_klines(payload), now.now_ms, 0)", "uncertainty ignored in the forming cut", T8, "T8"),
    m("R2-33", MC, "        params = [(SYMBOL_PARAM, name), (INTERVAL_PARAM, frame), (LIMIT_PARAM, str(limit))]", "        params = [(SYMBOL_PARAM, name), (INTERVAL_PARAM, str(timeframe)), (LIMIT_PARAM, str(limit))]", "interval sent as given", T8, "T8"),
    m("R2-34", MC, "        checked = _SYMBOL.validate_python(symbol, strict=True)", "        checked = _SYMBOL.validate_python(symbol, strict=False)", "symbol validation not strict", T8, "T8"),
    m("R2-35", MC, "            if fault in _WAITING_FAULTS\n            else None", "            if True\n            else None", "every fault carries a wait", T8, "T8"),
    m("R2-36", MC, "        now_ns = clock.now_utc_ns() + estimate.offset_ns", "        now_ns = clock.now_utc_ns() - estimate.offset_ns", "exchange time subtracts the offset", T8, "T8"),
    m("R2-37", MC, "    if outcome_class is OutcomeClass.RATE_LIMITED:\n        return MarketRestFault.THROTTLED", "    if False:\n        return MarketRestFault.THROTTLED", "RATE_LIMITED outcome not THROTTLED", T8, "T8"),
    m("R2-38", MC, "        self._samples.append(safe_sample(text))", "        self._samples.append(text)", "samples not made printable and short", T8, "T8"),
    m("R2-39", SE, "DEPTH_SPEEDS_MS: Final = frozenset({100, 250, 500})", "DEPTH_SPEEDS_MS: Final = frozenset({100, 250})", "depth speed 500 refused", SET, "T11"),
    m("R2-40", SE, "        if self.backoff_initial_ms > self.backoff_max_ms:", "        if self.backoff_initial_ms >= self.backoff_max_ms:", "equal backoff refused", SET, "T11"),
    m("R2-41", SE, "_MAX_ROTATE_AFTER_H: Final = 24", "_MAX_ROTATE_AFTER_H: Final = 48", "rotation up to 48 h", SET, "T11"),
    m("R2-42", SE, "_MAX_BOOK_SYMBOLS: Final = 100", "_MAX_BOOK_SYMBOLS: Final = 1000", "book symbols up to 1000", SET, "T12"),
    m("R2-43", SE, "_MAX_BOOK_LEVELS: Final = 1000", "_MAX_BOOK_LEVELS: Final = 100000", "book levels up to 100000", SET, "T12"),
]
