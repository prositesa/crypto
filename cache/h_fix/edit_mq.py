import pathlib


def sub(path: str, old: str, new: str, count: int = 1) -> None:
    p = pathlib.Path(path)
    s = p.read_text(encoding="utf-8")
    assert s.count(old) == count, (path, old[:70], s.count(old))
    s = s.replace(old, new)
    p.write_bytes(s.encode("utf-8"))


P = "src/trader_domain/market_quality.py"
sub(
    P,
    """    stream; ``rate_per_s`` comes from ``ActivityRate``; ``proofs`` are the recent REST comparisons.
    \"\"\"

    last_change_mono_ns: int | None
    tracking_since_mono_ns: int
    local_update_id: int | None
    throttled: bool
    rate_per_s: float
    session_no_trading: bool
    proofs: tuple[RestProof, ...]

    def __post_init__(self) -> None:
        \"\"\"Refuse facts that contradict each other.\"\"\"
        if (self.last_change_mono_ns is None) != (self.local_update_id is None):
            raise ValueError("a top has a last change and a local update id, or neither")""",
    """    stream; ``rate_per_s`` comes from ``ActivityRate``; ``proofs`` are the recent REST comparisons.
    ``proof_pending`` is True while a REST proof that the hub asked for EARLY, because this top's
    silence passed its limit with no proof to cover it, is on its way (the hub bounds the wait and
    rations the reads; decision D10 says a long silence triggers a proof, hardening finding H4-F1).
    \"\"\"

    last_change_mono_ns: int | None
    tracking_since_mono_ns: int
    local_update_id: int | None
    throttled: bool
    rate_per_s: float
    session_no_trading: bool
    proofs: tuple[RestProof, ...]
    proof_pending: bool = False

    def __post_init__(self) -> None:
        \"\"\"Refuse facts that contradict each other.\"\"\"
        if (self.last_change_mono_ns is None) != (self.local_update_id is None):
            raise ValueError("a top has a last change and a local update id, or neither")
        if type(self.proof_pending) is not bool:
            raise TypeError("proof_pending is a bool")""",
)
sub(
    P,
    """    3. Silence up to ``silence_limit_ms`` is FRESH.
    4. Longer silence is QUIET only if the newest graced proof is not older than
       ``data.verify_max_age_s``, was taken at or after the silence began, and is not ahead of the
       local state (``CONFIRMED_UNCHANGED``, or ``SESSION_CLOSED`` when the underlying market is
       closed); else it is STALE (``UNVERIFIED_SILENCE``), fail closed. A session never turns
       STALE into QUIET (decision D18).
    \"\"\"""",
    """    3. Silence up to ``silence_limit_ms`` is FRESH.
    4. Longer silence is QUIET only if a proof covers it: the newest proof that is not older than
       ``data.verify_max_age_s``, was taken at or after the silence began, is NOT ahead of the local
       state and matches its top (``CONFIRMED_UNCHANGED``, or ``SESSION_CLOSED`` when the
       underlying market is closed). Such a proof needs no grace: the grace of decision D12 waits
       for a stream that may legitimately lag a REST row that is AHEAD, and a row that is not
       ahead has nothing to wait for (hardening finding H1-01: with the throttled grace raised to
       30 s, waiting for it would have opened a STALE window on every quiet throttled symbol).
    5. Without a covering proof the silence is STALE (``UNVERIFIED_SILENCE``), fail closed, except
       while the early proof the hub asked for is on its way (``proof_pending``): then it stays
       FRESH, with the evidence ``proof_pending`` (hardening finding H4-F1: real-time tops arrive
       in bursts, so a silence beyond the Poisson limit is common, and a proof every 60 s left
       busy symbols STALE most of the time). A session never turns STALE into QUIET (D18).
    \"\"\"""",
)
sub(
    P,
    """    if silence_ns <= limit_ms * NS_PER_MS:
        return _make(InputKind.BOOK_TOP, DataState.FRESH, since=since, evidence=tuple(evidence))
    if _proof_covers(proof, since, policy, now_mono_ns):
        reason = Reason.SESSION_CLOSED if facts.session_no_trading else Reason.CONFIRMED_UNCHANGED
        return _make(
            InputKind.BOOK_TOP, DataState.QUIET, (reason,), since=since, evidence=tuple(evidence)
        )
    return _make(""",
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
    return _make(""",
)
sub(
    P,
    """def _proof_covers(
    proof: RestProof | None, silence_start_ns: int, policy: QualityPolicy, now_mono_ns: int
) -> bool:
    \"\"\"True when ``proof`` turns the silence into a proven QUIET (see ``evaluate_book_top``).\"\"\"
    if proof is None:
        return False
    age_ns = now_mono_ns - proof.verified_at_mono_ns
    return age_ns <= policy.verify_max_age_s * NS_PER_S and (
        proof.verified_at_mono_ns >= silence_start_ns
    )""",
    """def _covering_proof(
    proofs: Sequence[RestProof],
    local_id: int,
    silence_start_ns: int,
    policy: QualityPolicy,
    now_mono_ns: int,
) -> RestProof | None:
    \"\"\"The newest proof that turns the silence into a proven QUIET (see ``evaluate_book_top``).

    Taken at or after the silence began and not older than ``data.verify_max_age_s``, not ahead
    of the local state and with a matching top. Graced or not: a proof that is not ahead needs no
    grace (step 4 of ``evaluate_book_top``).
    \"\"\"
    max_age_ns = policy.verify_max_age_s * NS_PER_S
    covering = [
        proof
        for proof in proofs
        if proof.verified_at_mono_ns >= silence_start_ns
        and now_mono_ns - proof.verified_at_mono_ns <= max_age_ns
        and proof.rest_update_id <= local_id
        and proof.top_matches
    ]
    return max(covering, key=lambda proof: proof.verified_at_mono_ns, default=None)""",
)
print("ok")
