Q = [
    "tests/unit/domain/test_market_quality.py",
    "tests/unit/domain/test_market_quality_rules.py",
    "tests/unit/domain/test_market_quality_aggregation.py",
    "tests/unit/domain/test_market_quality_properties.py",
]
MQ = "src/trader_domain/market_quality.py"


def m(id, old, new, what):
    return {"id": id, "area": "T9", "file": MQ, "old": old, "new": new, "what": what, "tests": Q}


MUTANTS = [
    m("R4-01", "    return _make(kind, DataState.UNKNOWN, (Reason.INPUT_MISSING,), since=now_mono_ns)", "    return _make(kind, DataState.FRESH, since=now_mono_ns)", "a missing input is FRESH"),
    m("R4-02", "        return _make(InputKind.BOOK_TOP, DataState.UNKNOWN, (Reason.AWAITING_FIRST_ROW,))", "        return _make(InputKind.BOOK_TOP, DataState.FRESH)", "no book top yet is FRESH"),
    m("R4-03", "    if phase is LinkPhase.CONNECTING:\n        return _make(InputKind.CONNECTION, DataState.UNKNOWN, (Reason.LINK_NOT_LIVE,))", "    if phase is LinkPhase.CONNECTING:\n        return _make(InputKind.CONNECTION, DataState.FRESH)", "a link that never was live is FRESH"),
    m("R4-04", "    return _make(InputKind.CONNECTION, DataState.UNKNOWN, (reason,), since=acked, evidence=evidence)", "    return _make(InputKind.CONNECTION, DataState.FRESH, (reason,), since=acked, evidence=evidence)", "a link awaiting its first frame is FRESH"),
    m("R4-05", "        found.append(_Finding(DataState.UNKNOWN, Reason.BOOK_SYNCING))", "        found.append(_Finding(DataState.FRESH, Reason.BOOK_SYNCING))", "a book that is syncing is FRESH"),
    m("R4-06", "        return [_Finding(DataState.UNKNOWN, Reason.CANDLES_MISSING)]", "        return [_Finding(DataState.FRESH, Reason.CANDLES_MISSING)]", "a frame with no closed bar is FRESH"),
    m("R4-07", "            DataState.UNKNOWN,\n            (Reason.LAG_SAMPLES_INSUFFICIENT,),", "            DataState.FRESH,\n            (Reason.LAG_SAMPLES_INSUFFICIENT,),", "too few lag samples are FRESH"),
    m("R4-08", "        return _make(InputKind.REST_RTT, DataState.UNKNOWN, (Reason.REST_RTT_UNMEASURED,))", "        return _make(InputKind.REST_RTT, DataState.FRESH)", "an unmeasured REST path is FRESH"),
    m("R4-09", "            InputKind.LOOP_LAG,\n            DataState.UNKNOWN,\n            (Reason.LOOP_LAG_UNMEASURED,),", "            InputKind.LOOP_LAG,\n            DataState.FRESH,\n            (Reason.LOOP_LAG_UNMEASURED,),", "an unmeasured loop is FRESH"),
    m("R4-10", "        return _make(InputKind.RESUME, DataState.UNKNOWN, tuple(dict.fromkeys(reasons)))", "        return _make(InputKind.RESUME, DataState.FRESH, tuple(dict.fromkeys(reasons)))", "a pending resume is FRESH"),
    m("R4-11", "        return _make(InputKind.BREADTH, DataState.UNKNOWN, (Reason.BREADTH_NO_SYMBOLS,))", "        return _make(InputKind.BREADTH, DataState.FRESH)", "no scored symbol is FRESH breadth"),
    m("R4-12", "        return Admission.LISTING_UNKNOWN\n    if not record.is_trading:", "        return Admission.SCORED\n    if not record.is_trading:", "a stale listing admits symbols"),
    m("R4-13", "        return _make(InputKind.PRICE, DataState.UNKNOWN, (Reason.NO_PRICE_YET,))", "        return _make(InputKind.PRICE, DataState.FRESH)", "no price yet is FRESH"),
    m("R4-14", "    if connection is DataState.UNKNOWN:\n        return _make(InputKind.MARK, DataState.UNKNOWN, (Reason.DEPENDENCY_UNKNOWN,))", "    if connection is DataState.UNKNOWN:\n        return None", "a mark on an unproven link is judged alone"),
    m("R4-15", "    if connection is DataState.UNKNOWN:\n        return _make(\n            InputKind.BOOK_TOP, DataState.UNKNOWN, (Reason.DEPENDENCY_UNKNOWN,), since=since\n        )", "    if connection is DataState.UNKNOWN:\n        return None", "a book top on an unproven link is judged alone"),
    m("R4-16", "            (Reason.HEARTBEAT_MISSING,),\n            evidence=(\"limit_ms\", limit_ms),", "            (Reason.HEARTBEAT_MISSING,),\n            evidence=(\"limit_ms\", limit_ms),", "placeholder"),
    m("R4-17", "    if listing_age_ns is None or listing_age_ns > listing_max_age_ns:\n        return Admission.LISTING_UNKNOWN", "    if listing_age_ns is None:\n        return Admission.LISTING_UNKNOWN", "an old listing still admits"),
    m("R4-18", "        unknown = _make(\n            InputKind.CONNECTION, DataState.UNKNOWN, (Reason.LISTING_STALE,), since=now_mono_ns\n        )", "        unknown = _make(\n            InputKind.CONNECTION, DataState.FRESH, (Reason.LISTING_STALE,), since=now_mono_ns\n        )", "a stale-listing symbol is FRESH"),
]
MUTANTS = [x for x in MUTANTS if x["what"] != "placeholder"]
