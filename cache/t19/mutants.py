"""The mutants of task T19: one textual edit of one file each (see mut.py)."""

SCOPE = "tests/architecture/rules/scope.py"
UT_SCOPE = "tests/unit/boundary/test_scope_rule.py"
POLICY = "src/trader/adapters/base/transport/stream_policy.py"
WS = "src/trader/adapters/base/transport/ws_transport.py"
SUP = "src/trader/marketdata/supervisor.py"
REC = "src/trader/marketdata/reconcile.py"
BOOK = "src/trader_domain/order_book.py"
MQ = "src/trader_domain/market_quality.py"
CONS = "src/trader/config/consistency.py"
CLIENT = "src/trader/adapters/binance/client.py"
MCLIENT = "src/trader/adapters/binance/market_client.py"
MQ_TESTS = [
    "tests/unit/domain/test_market_quality.py",
    "tests/unit/domain/test_market_quality_aggregation.py",
    "tests/unit/domain/test_market_quality_hardening.py",
    "tests/unit/domain/test_market_quality_rules.py",
]
BOOK_TESTS = [
    "tests/unit/domain/test_order_book.py",
    "tests/unit/domain/test_order_book_edges.py",
    "tests/unit/domain/test_order_book_hardening.py",
    "tests/unit/domain/test_order_book_join.py",
]
WS_TESTS = ["tests/contract/stream/test_ws_transport.py"]


def m(mid, desc, file, old, new, targets):
    return {"id": mid, "desc": desc, "file": file, "old": old, "new": new, "targets": targets}


MUTANTS = [
    m("S01", "scope: selectors dropped from the network modules", SCOPE, '"trio", "selectors", ', '"trio", ', [UT_SCOPE]),
    m("S02", "scope: match-class keyword attributes ignored", SCOPE, "        found.extend(node.kwd_attrs)\n", "        pass\n", [UT_SCOPE]),
    m(
        "P01",
        "policy: a subclass of StreamTarget passes the type check",
        POLICY,
        "if type(target) is not StreamTarget:",
        "if not isinstance(target, StreamTarget):",
        ["tests/unit/transport/test_stream_policy.py"],
    ),
    m(
        "P02",
        "policy: any route object passes",
        POLICY,
        "if not isinstance(route, StreamRoute):",
        "if False:",
        ["tests/unit/transport/test_stream_policy.py"],
    ),
    m(
        "W01",
        "ws: settings are not re-validated",
        WS,
        "StreamSettings.model_validate(settings.model_dump())",
        "settings",
        WS_TESTS,
    ),
    m(
        "W02",
        "ws: the library logger is not pinned",
        WS,
        "logger=library_logger(),  # a level of its own: the frames never reach a log",
        "logger=None,",
        ["tests/contract/stream/test_ws_transport_live.py"],
    ),
    m(
        "W05",
        "ws logger: the level is not pinned",
        "src/trader/adapters/base/transport/ws_logger.py",
        "    logger.setLevel(LIBRARY_LOG_LEVEL)\n",
        "",
        ["tests/contract/stream/test_ws_transport_live.py"],
    ),
    m("W03", "ws: a second receive is not refused", WS, "        if self._reading:\n", "        if False:\n", WS_TESTS),
    m(
        "W04",
        "ws: aclose does not cancel a connect in flight",
        WS,
        "            connecting.cancel()\n",
        "            pass\n",
        WS_TESTS,
    ),
    m(
        "C01",
        "client: no refund when the transport is closed",
        CLIENT,
        "            budget.refund(ticket)\n            raise\n",
        "            raise\n",
        ["tests/unit/binance_read", "tests/unit/binance_market/test_market_client_failures.py"],
    ),
    m(
        "C02",
        "market client: an endpoint outside the table is served",
        MCLIENT,
        "if not any(endpoint is row for row in MARKET_ENDPOINTS.values()):",
        "if False:",
        ["tests/unit/binance_market"],
    ),
    m(
        "C03",
        "market client: budgets of another client are accepted",
        MCLIENT,
        "budgets[host] is not read_client.budgets[host] for host in budgets",
        "False for host in budgets",
        ["tests/unit/binance_market"],
    ),
    m(
        "K01",
        "config: equal book lifetime and cadence accepted",
        CONS,
        "    if worst_age_ms < lifetime * MS_PER_S:\n",
        "    if worst_age_ms <= lifetime * MS_PER_S:\n",
        ["tests/unit/config/test_hub_keys.py"],
    ),
    m(
        "K02",
        "config: the verdict period is left out of the book lifetime rule",
        CONS,
        "interval * MS_PER_S + round_trip_ms + VERDICT_PERIOD_MS",
        "interval * MS_PER_S + round_trip_ms",
        ["tests/unit/config/test_hub_keys.py"],
    ),
    m(
        "K03",
        "config: the round trip limit is left out of the book lifetime rule",
        CONS,
        "interval * MS_PER_S + round_trip_ms + VERDICT_PERIOD_MS",
        "interval * MS_PER_S + VERDICT_PERIOD_MS",
        ["tests/unit/config/test_hub_keys.py"],
    ),
    m(
        "Q01",
        "quality: the throttled grace is left out of the proof cadence rule",
        MQ,
        '        + values["verify_grace_throttled_ms"]\n        + values["rest_rtt_fail_ms"]\n',
        '        + values["rest_rtt_fail_ms"]\n',
        MQ_TESTS,
    ),
    m(
        "Q02",
        "quality: equal cadence and max age accepted",
        MQ,
        'if worst_age_ms >= values["verify_max_age_s"] * MS_PER_S:',
        'if worst_age_ms > values["verify_max_age_s"] * MS_PER_S:',
        MQ_TESTS,
    ),
    m(
        "Q03",
        "quality: a proof older than the silence start covers it",
        MQ,
        "        proof.verified_at_mono_ns >= silence_start_ns\n    )",
        "        True\n    )",
        MQ_TESTS,
    ),
    m(
        "Q04",
        "quality: a proof exactly at max age no longer covers",
        MQ,
        "return age_ns <= policy.verify_max_age_s * NS_PER_S and (",
        "return age_ns < policy.verify_max_age_s * NS_PER_S and (",
        MQ_TESTS,
    ),
    m(
        "Q05",
        "quality: one measured reason is enough for STALE_MARKET_DATA",
        MQ,
        "_UNMEASURED_REASONS.issuperset(reasons)",
        "_UNMEASURED_REASONS.intersection(reasons)",
        MQ_TESTS,
    ),
    m(
        "Q06",
        "quality: every verdict claims a judged book",
        MQ,
        "return replace(finished, book_judged=requirements.book)",
        "return replace(finished, book_judged=True)",
        MQ_TESTS,
    ),
    m(
        "B01",
        "book: an event is not asked for its own fault",
        BOOK,
        "        malformed = delta.fault()\n",
        "        malformed = None\n",
        BOOK_TESTS,
    ),
    m(
        "B02",
        "book: a snapshot is not asked for its own fault",
        BOOK,
        "    malformed = snapshot.fault()\n",
        "    malformed = None\n",
        BOOK_TESTS,
    ),
    m(
        "M01",
        "model: the default frame cap is 4 MiB",
        "src/trader/adapters/base/transport/stream_model.py",
        "DEFAULT_MAX_FRAME_BYTES: Final = 1024 * 1024",
        "DEFAULT_MAX_FRAME_BYTES: Final = 4 * 1024 * 1024",
        ["tests/unit/transport", "tests/unit/domain/test_stream_seam_bounds.py"],
    ),
    m(
        "M02",
        "model: the frame cap ceiling is 64 MiB",
        "src/trader/adapters/base/transport/stream_model.py",
        "MAX_FRAME_BYTES_CEILING: Final = 8 * 1024 * 1024",
        "MAX_FRAME_BYTES_CEILING: Final = 64 * 1024 * 1024",
        ["tests/unit/transport", "tests/unit/domain/test_stream_seam_bounds.py"],
    ),
    m(
        "D01",
        "family: the exponent bound is not checked",
        "src/trader_domain/contract_family.py",
        "        and abs(value.adjusted()) <= DECIMAL_MAX_EXPONENT\n",
        "",
        ["tests/unit/domain/test_contract_family.py"],
    ),
    m(
        "R01",
        "reconcile: a batch read across an invalidation is kept",
        REC,
        "        if self._store.epoch != epoch:\n",
        "        if False:\n",
        ["tests/unit/marketdata/test_reconcile.py"],
    ),
    m(
        "H01",
        "supervisor: the hand-over does not wake the serving loop",
        SUP,
        "        self._signal.set()\n        cycle.handover_ready()\n",
        "        cycle.handover_ready()\n",
        ["tests/unit/marketdata/test_supervisor_rotation.py"],
    ),
    m(
        "U01",
        "key audit: a docstring counts as a reader",
        "tests/unit/config/test_phase3_keys_used.py",
        "        and id(node) not in docstrings\n",
        "",
        ["tests/unit/config/test_phase3_keys_used.py"],
    ),
    m(
        "U02",
        "key audit: the configuration package counts as a reader",
        "tests/unit/config/test_phase3_keys_used.py",
        "if path.relative_to(base).parts[: len(CONFIG_PACKAGE)] != CONFIG_PACKAGE",
        "if True",
        ["tests/unit/config/test_phase3_keys_used.py"],
    ),
]
