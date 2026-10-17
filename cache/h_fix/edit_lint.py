import pathlib


def sub(path: str, old: str, new: str, count: int = 1) -> None:
    p = pathlib.Path(path)
    s = p.read_text(encoding="utf-8")
    assert s.count(old) == count, (path, old[:70], s.count(old))
    s = s.replace(old, new)
    p.write_bytes(s.encode("utf-8"))


sub(
    "src/trader/marketdata/book_sync.py",
    """it; LIVE 2026-10-10 the depth batch follows its ticker by at most 501 ms). The serving book is withdrawn (DESYNC) and rebuilt after the wait the policy gives.
A rebuild is a second book""",
    """it; LIVE 2026-10-10 the depth batch follows its ticker by at most 501 ms). The serving book is
withdrawn (DESYNC) and rebuilt after the wait the policy gives. A rebuild is a second book""",
)
sub(
    "src/trader/marketdata/book_sync.py",
    """        self.ahead: deque[tuple[int, int]] = deque()
        \"\"\"``(update id, receipt)`` of the real-time tickers ahead of the serving book, oldest first.\"\"\"
""",
    """        self.ahead: deque[tuple[int, int]] = deque()
        \"\"\"``(update id, receipt)`` of the real-time tickers ahead of the serving book, oldest
        first.\"\"\"
""",
)
sub(
    "tests/integration/marketdata/test_replay_faults.py",
    """\"\"\"A proof every 30 s: the one before the silence is the only regular one for 17 s after it began.\"\"\"""",
    """\"\"\"A proof every 30 s: the one before the silence is the only regular one for 17 s after it
began.\"\"\"""",
)
sub(
    "tests/unit/domain/test_market_quality_rules.py",
    """    \"\"\"Hardening finding H4-F1: a silence beyond the limit asks for a proof (decision D10); while
    it is on its way the top stays FRESH (with the evidence), never QUIET, and a fault still wins.\"\"\"""",
    """    \"\"\"Hardening finding H4-F1: a silence beyond the limit asks for a proof (decision D10);
    while it is on its way the top stays FRESH (with the evidence), never QUIET, and a fault still
    wins.\"\"\"""",
)
sub(
    "tests/unit/marketdata/test_ingest.py",
    """    def broken(stream: str, receipt: object, src: object) -> None:
        raise RuntimeError(stream)""",
    """    def broken(stream: str, receipt: object, src: object) -> None:
        del receipt, src
        raise RuntimeError(stream)""",
)
sub(
    "tests/unit/ctl/test_market_listing_unread.py",
    """    for key in ALL_KEYS:
        endpoint: FakeEndpoint = wiring.rig.transport.endpoint(target_of(key))
        endpoint.fail_connect(REFUSED, times=None)""",
    """    for key in ALL_KEYS:
        wiring.rig.transport.endpoint(target_of(key)).fail_connect(REFUSED, times=None)""",
)
sub(
    "tests/unit/ctl/test_market_listing_unread.py",
    """from tests.contract.stream.fakes import FakeEndpoint
""",
    "",
)
# evaluate_book_top: the silence part as a helper (ruff PLR0911)
sub(
    "src/trader_domain/market_quality.py",
    """    if silence_ns <= limit_ms * NS_PER_MS:
        return _make(InputKind.BOOK_TOP, DataState.FRESH, since=since, evidence=tuple(evidence))
    cover = _covering_proof(facts.proofs, local_id, since, policy, now_mono_ns)
    if cover is not None:
        evidence.append(("cover_age_ms", (now_mono_ns - cover.verified_at_mono_ns) // NS_PER_MS))
        reason = Reason.SESSION_CLOSED if facts.session_no_trading else Reason.CONFIRMED_UNCHANGED
        return _make(
            InputKind.BOOK_TOP, DataState.QUIET, (reason,), since=since, evidence=tuple(evidence)
        )
    if facts.proof_pending:
        evidence.append(("proof_pending", 1))
        return _make(InputKind.BOOK_TOP, DataState.FRESH, since=since, evidence=tuple(evidence))
    return _make(
        InputKind.BOOK_TOP,
        DataState.STALE,
        (Reason.UNVERIFIED_SILENCE,),
        since=since,
        evidence=tuple(evidence),
    )
""",
    """    if silence_ns <= limit_ms * NS_PER_MS:
        return _make(InputKind.BOOK_TOP, DataState.FRESH, since=since, evidence=tuple(evidence))
    return _long_silence(facts, local_id, since, evidence, policy, now_mono_ns)


def _long_silence(  # noqa: PLR0913 - the parts of one verdict, kept apart for its steps 4 and 5
    facts: TopFacts,
    local_id: int,
    since: int,
    evidence: list[tuple[str, int]],
    policy: QualityPolicy,
    now_mono_ns: int,
) -> InputVerdict:
    \"\"\"Steps 4 and 5 of ``evaluate_book_top``: a silence beyond its limit, proven or not.\"\"\"
    cover = _covering_proof(facts.proofs, local_id, since, policy, now_mono_ns)
    if cover is not None:
        evidence.append(("cover_age_ms", (now_mono_ns - cover.verified_at_mono_ns) // NS_PER_MS))
        reason = Reason.SESSION_CLOSED if facts.session_no_trading else Reason.CONFIRMED_UNCHANGED
        return _make(
            InputKind.BOOK_TOP, DataState.QUIET, (reason,), since=since, evidence=tuple(evidence)
        )
    if facts.proof_pending:
        evidence.append(("proof_pending", 1))
        return _make(InputKind.BOOK_TOP, DataState.FRESH, since=since, evidence=tuple(evidence))
    return _make(
        InputKind.BOOK_TOP,
        DataState.STALE,
        (Reason.UNVERIFIED_SILENCE,),
        since=since,
        evidence=tuple(evidence),
    )
""",
)
print("ok")
