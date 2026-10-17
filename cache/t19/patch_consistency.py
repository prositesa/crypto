from pathlib import Path


def patch(path, pairs):
    p = Path(path)
    s = p.read_text(encoding="utf-8")
    for old, new in pairs:
        assert s.count(old) == 1, (path, s.count(old), old[:70])
        s = s.replace(old, new, 1)
    p.write_text(s, encoding="utf-8", newline="\n")


patch(
    "src/trader/config/consistency.py",
    [
        (
            '''    the ``book.*`` keys. Later phases add the rules between keys they introduce.''',
            '''    the ``book.*`` keys; the Phase 3 close-out (task T19) added the rule between
    ``book.verify_max_age_s`` and the REST proof cadence. Later phases add the rules between keys
    they introduce.''',
        ),
        (
            '''from trader_domain.market_quality import (
    MARK_AGE_MIN_FOR_3S_PUSH_MS,
    POLICY_KEYS,
    SLOW_PUSH_MIN_SILENCE_MS,
    policy_contradictions,
)''',
            '''from trader_domain.market_quality import (
    MARK_AGE_MIN_FOR_3S_PUSH_MS,
    POLICY_KEYS,
    SLOW_PUSH_MIN_SILENCE_MS,
    VERDICT_PERIOD_MS,
    policy_contradictions,
)''',
        ),
        (
            '''WATCH_SYMBOLS_KEY: Final = "book.watch_symbols"
''',
            '''WATCH_SYMBOLS_KEY: Final = "book.watch_symbols"
BOOK_VERIFY_KEY: Final = "book.verify_max_age_s"
''',
        ),
        (
            '''    * ``book.watch_symbols`` names at most ``book.max_symbols`` symbols.

    Each rule is evaluated only when all the keys it reads are present.
    """
    issues: list[ConfigIssue] = []''',
            '''    * ``book.watch_symbols`` names at most ``book.max_symbols`` symbols.
    * ``book.verify_max_age_s`` is longer than the time between two REST proofs: a quiet book is
      verified only by the proof of ``data.verify_interval_s`` (which arrives after a round trip,
      at worst ``data.rest_rtt_fail_ms``, and is read once per verdict period), so a shorter
      lifetime turns every quiet book UNKNOWN between two proofs although nothing is wrong (T9
      close-out audit: the key said "keep it longer" and nothing enforced it).

    Each rule is evaluated only when all the keys it reads are present.
    """
    issues: list[ConfigIssue] = []''',
        ),
        (
            '''    watch = values.get(WATCH_SYMBOLS_KEY)
    most = _as_int(values.get(MAX_SYMBOLS_KEY))''',
            '''    issues += _book_proof_cadence(values)
    watch = values.get(WATCH_SYMBOLS_KEY)
    most = _as_int(values.get(MAX_SYMBOLS_KEY))''',
        ),
        (
            '''def _book_keys(values: Mapping[str, object]) -> list[ConfigIssue]:''',
            '''def _book_proof_cadence(values: Mapping[str, object]) -> list[ConfigIssue]:
    """``book.verify_max_age_s`` against ``data.verify_interval_s`` and the round trip limit."""
    lifetime = _as_int(values.get(BOOK_VERIFY_KEY))
    interval = _as_int(values.get(keys.DATA_VERIFY_INTERVAL_S.name))
    round_trip_ms = _as_int(values.get(keys.DATA_REST_RTT_FAIL_MS.name))
    if lifetime is None or interval is None or round_trip_ms is None:
        return []
    worst_age_ms = interval * MS_PER_S + round_trip_ms + VERDICT_PERIOD_MS
    if worst_age_ms < lifetime * MS_PER_S:
        return []
    return [
        ConfigIssue(
            IssueKind.CONTRADICTION,
            BOOK_VERIFY_KEY,
            "book.verify_max_age_s must be longer than data.verify_interval_s plus "
            "data.rest_rtt_fail_ms and one verdict period: a quiet book is verified only by the "
            "REST proof, and would be UNKNOWN between two proofs",
        )
    ]


def _book_keys(values: Mapping[str, object]) -> list[ConfigIssue]:''',
        ),
    ],
)

patch(
    "tests/unit/config/test_hub_keys.py",
    [
        (
            '''def test_the_rule_between_the_limit_and_the_levels_waits_for_its_keys() -> None:''',
            '''def test_a_book_proof_lifetime_that_is_not_longer_than_the_proof_cadence_is_a_contradiction() -> None:
    """60 s interval + 4 s round trip limit + 1 s verdict period = 65 s: 65 is refused, 66 is not."""
    assert check_consistency(values_with()) == []
    for seconds in (1, 60, 65):
        issues = check_consistency(values_with(book__verify_max_age_s=seconds))
        assert [(issue.kind, issue.key) for issue in issues] == [
            (IssueKind.CONTRADICTION, "book.verify_max_age_s")
        ]
        assert "longer than data.verify_interval_s" in issues[0].detail
    assert check_consistency(values_with(book__verify_max_age_s=66)) == []
    assert refused([row(k.BOOK_VERIFY_MAX_AGE_S, "65")]).kinds == {IssueKind.CONTRADICTION}
    assert build_settings(valid_bootstrap(), [row(k.BOOK_VERIFY_MAX_AGE_S, "66")]).values[
        "book.verify_max_age_s"
    ] == 66


def test_a_slower_proof_interval_or_round_trip_limit_moves_the_book_lifetime_limit() -> None:
    slower = {"data__verify_interval_s": 100, "data__verify_max_age_s": 400}
    assert check_consistency(values_with(**slower, book__verify_max_age_s=106)) == []
    issues = check_consistency(values_with(**slower, book__verify_max_age_s=105))
    assert [issue.key for issue in issues] == ["book.verify_max_age_s"]
    slow_round_trip = {"data__rest_rtt_fail_ms": 10_000, "data__rest_rtt_warn_ms": 2_000}
    assert [
        issue.key for issue in check_consistency(values_with(**slow_round_trip, book__verify_max_age_s=71))
    ] == ["book.verify_max_age_s"]
    assert check_consistency(values_with(**slow_round_trip, book__verify_max_age_s=72)) == []


def test_the_rule_between_the_book_lifetime_and_the_proofs_waits_for_its_keys() -> None:
    assert check_consistency({"book.verify_max_age_s": 1}) == []
    assert check_consistency({"book.verify_max_age_s": 1, "data.verify_interval_s": 60}) == []
    assert check_consistency({"data.verify_interval_s": 600, "data.rest_rtt_fail_ms": 4000}) == []
    assert (
        check_consistency(
            {
                "book.verify_max_age_s": True,
                "data.verify_interval_s": 60,
                "data.rest_rtt_fail_ms": 4000,
            }
        )
        == []
    )


def test_the_rule_between_the_limit_and_the_levels_waits_for_its_keys() -> None:''',
        )
    ],
)
