from pathlib import Path

# ---- config: market data keys -------------------------------------------------------------------
p = Path("tests/unit/config/test_market_data_keys.py")
s = p.read_text(encoding="utf-8")


def rep(old: str, new: str) -> None:
    global s
    assert s.count(old) == 1, (s.count(old), old[:90])
    s = s.replace(old, new, 1)


rep(
    '''def default_of(key: Any) -> int:
    value = key.default.value
    assert isinstance(value, int)
    return value
''',
    '''def default_of(key: Any) -> int:
    value = key.default.value
    assert isinstance(value, int)
    return value


# T9 review F5: a proof must stay usable between two proofs, so the verify interval has to leave
# room below the proof lifetime: 8 s throttled grace + 4 s REST round trip + 1 s verdict period.
CADENCE_ROOM_S = {"data.verify_interval_s": 13}


def room_of(key: Any) -> int:
    return CADENCE_ROOM_S.get(key.name, 0)
''',
)
rep(
    '''    below = build_settings(valid_bootstrap(), [int_row(low, default_of(high) - 1)])
    assert below.values[low.name] == default_of(high) - 1
''',
    '''    accepted = default_of(high) - 1 - room_of(low)
    below = build_settings(valid_bootstrap(), [int_row(low, accepted)])
    assert below.values[low.name] == accepted
''',
)
rep(
    '''    rows = [int_row(low, default_of(high) + 10), int_row(high, default_of(high) + 20)]
    settings = build_settings(valid_bootstrap(), rows)
    assert settings.values[low.name] == default_of(high) + 10
''',
    '''    rows = [
        int_row(low, default_of(high) + 10),
        int_row(high, default_of(high) + 20 + room_of(low)),
    ]
    settings = build_settings(valid_bootstrap(), rows)
    assert settings.values[low.name] == default_of(high) + 10
''',
)
rep(
    '''def test_the_throttled_grace_must_fit_inside_the_proof_lifetime() -> None:
    rows = [int_row(k.DATA_VERIFY_GRACE_THROTTLED_MS, 180_000)]
    assert refused(rows).kinds == {IssueKind.CONTRADICTION}
    fits = [int_row(k.DATA_VERIFY_GRACE_THROTTLED_MS, 179_999)]
    assert (
        build_settings(valid_bootstrap(), fits).values["data.verify_grace_throttled_ms"] == 179_999
    )
''',
    '''def test_the_throttled_grace_must_fit_inside_the_proof_lifetime_with_the_cadence() -> None:
    rows = [int_row(k.DATA_VERIFY_GRACE_THROTTLED_MS, 180_000)]
    assert refused(rows).kinds == {IssueKind.CONTRADICTION}
    # 60 s interval + grace + 4 s round trip + 1 s verdict period must stay below 180 s: 114,999 fits
    fits = [int_row(k.DATA_VERIFY_GRACE_THROTTLED_MS, 114_999)]
    assert (
        build_settings(valid_bootstrap(), fits).values["data.verify_grace_throttled_ms"] == 114_999
    )
    too_late = [int_row(k.DATA_VERIFY_GRACE_THROTTLED_MS, 115_000)]
    assert refused(too_late).kinds == {IssueKind.CONTRADICTION}


# --- the proof cadence (T9 review F5) ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("interval", "accepted"), [(166, True), (167, False), (179, False), (100, True)]
)
def test_the_verify_interval_leaves_room_for_the_grace_the_round_trip_and_the_verdict_period(
    interval: int, accepted: bool
) -> None:
    """A proof would be too old before the next is usable when 179 s sits under 180 s (finding)."""
    rows = [int_row(k.DATA_VERIFY_INTERVAL_S, interval)]
    if accepted:
        assert build_settings(valid_bootstrap(), rows).values["data.verify_interval_s"] == interval
    else:
        error = refused(rows)
        assert error.kinds == {IssueKind.CONTRADICTION}
        assert {issue.key for issue in error.issues} == {"data.verify_interval_s"}


def test_a_longer_proof_lifetime_makes_room_again() -> None:
    rows = [int_row(k.DATA_VERIFY_INTERVAL_S, 179), int_row(k.DATA_VERIFY_MAX_AGE_S, 200)]
    assert build_settings(valid_bootstrap(), rows).values["data.verify_interval_s"] == 179


def test_the_round_trip_limit_counts_in_the_cadence() -> None:
    near = [
        int_row(k.DATA_VERIFY_INTERVAL_S, 160),
        int_row(k.DATA_REST_RTT_FAIL_MS, 4000),
    ]
    assert build_settings(valid_bootstrap(), near).values["data.verify_interval_s"] == 160
    slow = [int_row(k.DATA_VERIFY_INTERVAL_S, 160), int_row(k.DATA_REST_RTT_FAIL_MS, 12_000)]
    assert refused(slow).kinds == {IssueKind.CONTRADICTION}
''',
)
p.write_text(s, encoding="utf-8", newline="\n")

# ---- domain: market quality ---------------------------------------------------------------------
p = Path("tests/unit/domain/test_market_quality.py")
s = p.read_text(encoding="utf-8")
rep(
    '''    assert getattr(make_policy(**{low: high_value - 1}), low) == high_value - 1
''',
    '''    accepted = high_value - 1 - CADENCE_ROOM_S.get(low, 0)
    assert getattr(make_policy(**{low: accepted}), low) == accepted
''',
)
rep(
    '''STRICT_ORDERINGS = [''',
    '''# T9 review F5: the verify interval leaves room below the proof lifetime for the throttled grace
# (8 s), the REST round trip limit (4 s) and one verdict period (1 s) of the defaults.
CADENCE_ROOM_S = {"verify_interval_s": 13}

STRICT_ORDERINGS = [''',
)
rep(
    '''def test_the_throttled_grace_must_fit_inside_the_proof_lifetime() -> None:
    assert make_policy(verify_grace_throttled_ms=179_999).verify_grace_throttled_ms == 179_999
    with pytest.raises(ValueError, match="must be below"):
        make_policy(verify_grace_throttled_ms=180_000)
''',
    '''def test_the_throttled_grace_must_fit_inside_the_proof_lifetime_with_the_cadence() -> None:
    assert make_policy(verify_grace_throttled_ms=114_999).verify_grace_throttled_ms == 114_999
    with pytest.raises(ValueError, match="must be below"):
        make_policy(verify_grace_throttled_ms=115_000)  # the cadence rule
    with pytest.raises(ValueError, match="must be below"):
        make_policy(verify_grace_throttled_ms=180_000)  # the ordering rule
''',
)
p.write_text(s, encoding="utf-8", newline="\n")
