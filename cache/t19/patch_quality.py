from pathlib import Path

p = Path("src/trader_domain/market_quality.py")
s = p.read_text(encoding="utf-8")


def rep(old: str, new: str) -> None:
    global s
    assert s.count(old) == 1, (s.count(old), old[:90])
    s = s.replace(old, new, 1)


# --- constants ------------------------------------------------------------------------------------
rep(
    '''REST_RTT_SAMPLES: Final = 8
"""Phase 3 rule MD-07: the median is taken over the last 8 small REST reads of a host."""
''',
    '''REST_RTT_SAMPLES: Final = 8
"""Phase 3 rule MD-07: the median is taken over the last 8 small REST reads of a host."""

VERDICT_PERIOD_MS: Final = 1000
"""Engineering bound, no document id: the verdict publisher runs once per second (plan T13), so a
proof can be up to this much older than its evaluation moment."""

NEGATIVE_LAG_MIN_TOLERANCE_MS: Final = 100
"""Engineering bound, no document id: a lag cannot be negative (an event is never received before it
happened); the clock estimate has an uncertainty, and ``data.lag_warn_ms`` / 10 or this much more
(the larger) is allowed on top of it before a negative p95 proves the offset estimate wrong."""
''',
)

# --- policy: the proof cadence rule ---------------------------------------------------------------
rep(
    '''    found: list[PolicyContradiction] = []
    for rule in _ORDERINGS:
        if rule.low not in values or rule.high not in values:
            continue
        low = values[rule.low] * rule.low_scale
        high = values[rule.high] * rule.high_scale
        broken = low >= high if rule.strict else low > high
        if broken:
            relation = "below" if rule.strict else "not above"
            found.append(
                PolicyContradiction(
                    _FIELD_KEYS[rule.low],
                    f"{_FIELD_KEYS[rule.low]} must be {relation} {_FIELD_KEYS[rule.high]}",
                )
            )
    return tuple(found)
''',
    '''    found: list[PolicyContradiction] = []
    for rule in _ORDERINGS:
        if rule.low not in values or rule.high not in values:
            continue
        low = values[rule.low] * rule.low_scale
        high = values[rule.high] * rule.high_scale
        broken = low >= high if rule.strict else low > high
        if broken:
            relation = "below" if rule.strict else "not above"
            found.append(
                PolicyContradiction(
                    _FIELD_KEYS[rule.low],
                    f"{_FIELD_KEYS[rule.low]} must be {relation} {_FIELD_KEYS[rule.high]}",
                )
            )
    cadence = _proof_cadence_contradiction(values)
    if cadence is not None:
        found.append(cadence)
    return tuple(found)


_CADENCE_FIELDS: Final = (
    "verify_interval_s",
    "verify_grace_throttled_ms",
    "rest_rtt_fail_ms",
    "verify_max_age_s",
)


def _proof_cadence_contradiction(values: Mapping[str, float]) -> PolicyContradiction | None:
    """The proofs must arrive often enough to keep a quiet symbol QUIET (T9 review F5).

    A proof is usable only after its grace (the throttled one is the longest), the next proof comes
    one ``data.verify_interval_s`` later after a REST round trip (at worst the FAIL limit
    ``data.rest_rtt_fail_ms``), and the verdict publisher looks once per ``VERDICT_PERIOD_MS``. If
    that total reaches ``data.verify_max_age_s``, every proof is already too old at the moment the
    next one becomes usable, and every silent symbol turns STALE between two proofs although the
    network is healthy (a policy of interval 179 and max age 180 was accepted before).
    """
    if any(name not in values for name in _CADENCE_FIELDS):
        return None
    worst_age_ms = (
        values["verify_interval_s"] * MS_PER_S
        + values["verify_grace_throttled_ms"]
        + values["rest_rtt_fail_ms"]
        + VERDICT_PERIOD_MS
    )
    if worst_age_ms >= values["verify_max_age_s"] * MS_PER_S:
        return PolicyContradiction(
            _FIELD_KEYS["verify_interval_s"],
            "data.verify_interval_s plus data.verify_grace_throttled_ms, data.rest_rtt_fail_ms and "
            "one verdict period must be below data.verify_max_age_s: a proof would be too old "
            "before the next one is usable",
        )
    return None
''',
)

# --- RestProof / _proof_fault ---------------------------------------------------------------------
rep(
    '''    ``verified_at_mono_ns`` is when the REST answer arrived, ``rest_update_id`` is the row's
    ``lastUpdateId`` (the same counter as the stream's ``u``, decision D12), and ``top_matches`` is
    True unless the ids were equal and the prices or quantities differed.
    """''',
    '''    ``verified_at_mono_ns`` is when the REST answer arrived, ``rest_update_id`` is the row's
    ``lastUpdateId`` (the same counter as the stream's ``u``, decision D12), and ``top_matches`` is
    True unless the ids were equal and the prices or quantities differed. The reconciler sets
    False only at equal ids; the evaluator reads False as a mismatch WHATEVER the ids (T9 review
    F4), so a proof built any other way cannot hide one.
    """''',
)
rep(
    '''    if proof.rest_update_id > local_id:
        return _Finding(DataState.GAP, Reason.REST_AHEAD)
    if proof.rest_update_id == local_id and not proof.top_matches:
        return _Finding(DataState.DESYNC, Reason.TOP_MISMATCH)
    return None
''',
    '''    if proof.rest_update_id > local_id:
        return _Finding(DataState.GAP, Reason.REST_AHEAD)
    if not proof.top_matches:
        return _Finding(DataState.DESYNC, Reason.TOP_MISMATCH)
    return None
''',
)
rep(
    '''    2. A graced REST proof that is ahead of the local state is a GAP (``REST_AHEAD``), one with the
       same id and a different top is DESYNC (``TOP_MISMATCH``).''',
    '''    2. A graced REST proof that is ahead of the local state is a GAP (``REST_AHEAD``), one whose
       top does not match (``top_matches`` False, whatever the ids) is DESYNC (``TOP_MISMATCH``).''',
)

# --- evaluate_latency -----------------------------------------------------------------------------
rep(
    '''    ABNORMAL_LATENCY by itself. Relative: the excess of the 30 s median over its 600 s minimum above
    ``data.lag_excess_warn_ms`` is LAGGING, above ``data.lag_excess_fail_ms`` FAIL; it does not
    depend on the clock offset. Fewer than ``MIN_LAG_SAMPLES`` samples is UNKNOWN.
    """
    p95, excess = stats.p95, stats.excess_p50
    if stats.n < MIN_LAG_SAMPLES or p95 is None or excess is None:
        return _make(
            InputKind.LATENCY,
            DataState.UNKNOWN,
            (Reason.LAG_SAMPLES_INSUFFICIENT,),
            evidence=(("samples", stats.n), ("minimum", MIN_LAG_SAMPLES)),
        )
    found: list[_Finding] = []
    evidence: list[tuple[str, int]] = [
        ("samples", stats.n),
        ("lag_p95_ms", round(p95)),
        ("excess_ms", round(excess)),
    ]
    if uncertainty_ms is None:
        found.append(_Finding(DataState.UNKNOWN, Reason.CLOCK_UNUSABLE))
    else:
        worst_ms = p95 + uncertainty_ms
''',
    '''    ABNORMAL_LATENCY by itself. Relative: the excess of the 30 s median over its 600 s minimum above
    ``data.lag_excess_warn_ms`` is LAGGING, above ``data.lag_excess_fail_ms`` FAIL; it does not
    depend on the clock offset. Fewer than ``MIN_LAG_SAMPLES`` samples is UNKNOWN.

    A p95 far BELOW zero is physically impossible (an event is never received before it happened):
    it proves the offset estimate wrong by more than its claimed uncertainty, so the absolute check
    is UNKNOWN (``CLOCK_UNUSABLE``), not FRESH (T9 review F6). A statistic or an uncertainty that is
    not a finite number is treated as missing (UNKNOWN), never raised (T9 review F7).
    """
    p95, excess = stats.p95, stats.excess_p50
    if (
        stats.n < MIN_LAG_SAMPLES
        or p95 is None
        or excess is None
        or not (math.isfinite(p95) and math.isfinite(excess))
    ):
        return _make(
            InputKind.LATENCY,
            DataState.UNKNOWN,
            (Reason.LAG_SAMPLES_INSUFFICIENT,),
            evidence=(("samples", stats.n), ("minimum", MIN_LAG_SAMPLES)),
        )
    if uncertainty_ms is not None and not (math.isfinite(uncertainty_ms) and uncertainty_ms >= 0):
        uncertainty_ms = None
    found: list[_Finding] = []
    evidence: list[tuple[str, int]] = [
        ("samples", stats.n),
        ("lag_p95_ms", round(p95)),
        ("excess_ms", round(excess)),
    ]
    tolerance_ms = max(policy.lag_warn_ms // NEGATIVE_LAG_TOLERANCE_DIVISOR, NEGATIVE_LAG_MIN_TOLERANCE_MS)
    if uncertainty_ms is None or p95 < -(uncertainty_ms + tolerance_ms):
        found.append(_Finding(DataState.UNKNOWN, Reason.CLOCK_UNUSABLE))
    else:
        worst_ms = p95 + uncertainty_ms
''',
)
rep(
    '''NEGATIVE_LAG_MIN_TOLERANCE_MS: Final = 100
''',
    '''NEGATIVE_LAG_TOLERANCE_DIVISOR: Final = 10
"""Engineering bound, no document id: the tolerance beside the uncertainty is a tenth of
``data.lag_warn_ms``, at least ``NEGATIVE_LAG_MIN_TOLERANCE_MS``."""

NEGATIVE_LAG_MIN_TOLERANCE_MS: Final = 100
''',
)

# --- evaluate_loop_lag ----------------------------------------------------------------------------
rep(
    '''    p99 = stats.p99
    if stats.n < MIN_LAG_SAMPLES or p99 is None:
        return _make(
            InputKind.LOOP_LAG,''',
    '''    p99 = stats.p99
    if stats.n < MIN_LAG_SAMPLES or p99 is None or not math.isfinite(p99):
        return _make(
            InputKind.LOOP_LAG,''',
)

# --- RestRttWindow: ascii host, forget -------------------------------------------------------------
rep(
    '''        if type(host) is not str or not host or len(host) > MAX_NAME_CHARS or not host.isalnum():
            raise ValueError("host is a short alphanumeric name")''',
    '''        if (
            type(host) is not str
            or not host
            or len(host) > MAX_NAME_CHARS
            or not host.isascii()
            or not host.isalnum()
        ):
            raise ValueError("host is a short ASCII alphanumeric name")''',
)
rep(
    '''    def hosts(self) -> tuple[str, ...]:
        """The hosts that ever reported a round trip, sorted."""
        return tuple(sorted(self._hosts))
''',
    '''    def hosts(self) -> tuple[str, ...]:
        """The hosts that ever reported a round trip, sorted."""
        return tuple(sorted(self._hosts))

    def forget(self, host: str) -> None:
        """Drop everything known about ``host`` (a family that left the universe, T9 review F8).

        A host that reported once and then went quiet makes the verdict UNKNOWN for everybody
        (``evaluate_rest_rtt``), so the hub forgets a host that it no longer uses.
        """
        self._hosts.pop(host, None)
''',
)
rep(
    '''    fresh sample, or no host at all, is UNKNOWN: a REST path that has gone quiet must not look fine
    from old numbers.
    """''',
    '''    fresh sample, or no host at all, is UNKNOWN: a REST path that has gone quiet must not look fine
    from old numbers. This is one GLOBAL input: a COIN-M REST outage makes it UNKNOWN for the USD-M
    symbols too (fail closed; judging each family on its own host is a Phase 4 decision, T9 review
    F8). A host the hub no longer uses is dropped with ``RestRttWindow.forget``.
    """''',
)

# --- SymbolVerdict.book_judged --------------------------------------------------------------------
rep(
    '''    ``ntc_codes`` are the codes of the failing critical inputs plus, while the global state closes
    the gate, the global codes.
    """

    symbol: str
    family: ContractFamily
    session_group: SessionGroup
    state: DataState
    own_state: DataState
    excluded: bool
    provisional: bool
    inputs: tuple[InputVerdict, ...]
    reasons: tuple[Reason, ...]
    gate_open: bool
    ntc_codes: tuple[NoTradeCode, ...]
    as_of_mono_ns: int
''',
    '''    ``ntc_codes`` are the codes of the failing critical inputs plus, while the global state closes
    the gate, the global codes.

    ``gate_open`` is NECESSARY for an entry and not sufficient. ``book_judged`` says whether the
    order book was one of the critical inputs: it is False for the symbols that keep no local book
    (about 800 of 819), whose verdict never looked at depth. M§55 makes a missing order book a NO
    TRADE condition, so an entry on such a symbol needs a snapshot taken on demand (the hub offers
    ``depth_snapshot``; Phase 4 decides how fresh it must be) on top of an open gate (T9 review
    F10).
    """

    symbol: str
    family: ContractFamily
    session_group: SessionGroup
    state: DataState
    own_state: DataState
    excluded: bool
    provisional: bool
    inputs: tuple[InputVerdict, ...]
    reasons: tuple[Reason, ...]
    gate_open: bool
    ntc_codes: tuple[NoTradeCode, ...]
    as_of_mono_ns: int
    book_judged: bool = False
''',
)
rep(
    '''def _finish_symbol(
    record: ContractRecord,
    critical: Sequence[InputVerdict],
    shown: tuple[InputVerdict, ...],
    reasons: list[Reason],
    codes: set[NoTradeCode],
    global_verdict: GlobalVerdict | None,
    now_mono_ns: int,
) -> SymbolVerdict:''',
    '''def _finish_symbol(  # noqa: PLR0913 - one verdict is built from exactly these parts
    record: ContractRecord,
    critical: Sequence[InputVerdict],
    shown: tuple[InputVerdict, ...],
    reasons: list[Reason],
    codes: set[NoTradeCode],
    global_verdict: GlobalVerdict | None,
    now_mono_ns: int,
    *,
    book_judged: bool,
) -> SymbolVerdict:''',
)
rep(
    '''        ntc_codes=_ordered_codes(codes),
        as_of_mono_ns=now_mono_ns,
    )


def aggregate_symbol(''',
    '''        ntc_codes=_ordered_codes(codes),
        as_of_mono_ns=now_mono_ns,
        book_judged=book_judged,
    )


def aggregate_symbol(''',
)
rep(
    '''            {NoTradeCode.STALE_MARKET_DATA},
            global_verdict,
            now_mono_ns,
        )''',
    '''            {NoTradeCode.STALE_MARKET_DATA},
            global_verdict,
            now_mono_ns,
            book_judged=False,
        )''',
)
rep(
    '''    return _finish_symbol(
        record, critical, shown, reasons, _failing_codes(critical), global_verdict, now_mono_ns
    )''',
    '''    return _finish_symbol(
        record,
        critical,
        shown,
        reasons,
        _failing_codes(critical),
        global_verdict,
        now_mono_ns,
        book_judged=requirements.book,
    )''',
)
rep(
    '''    its ``symbol_floor``, the global codes join while the feed closes the gate, and ``gate_open`` is
    ``entry_gate_open``; without one the verdict is ``provisional`` (own state only, gate closed).
''',
    '''    its ``symbol_floor``, the global codes join while the feed closes the gate, and ``gate_open`` is
    ``entry_gate_open``; without one the verdict is ``provisional`` (own state only, gate closed).
    ``book_judged`` is ``requirements.book``: a symbol without a required local book is never judged
    on depth, and its open gate is not a statement about depth (see ``SymbolVerdict``).
''',
)
rep(
    '''    (RISK_PORTFOLIO RK-11, RK-81, RK-92), which is why it takes no "purpose": there is nothing
    else to ask it.
    UNKNOWN (of the symbol or of the feed) closes it: UNKNOWN is never PASS.
    """''',
    '''    (RISK_PORTFOLIO RK-11, RK-81, RK-92), which is why it takes no "purpose": there is nothing
    else to ask it.
    UNKNOWN (of the symbol or of the feed) closes it: UNKNOWN is never PASS.

    An open gate is NECESSARY, not sufficient: it says nothing about depth for a symbol whose
    verdict has ``book_judged`` False (``SymbolVerdict``).
    """''',
)

p.write_text(s, encoding="utf-8", newline="\n")
