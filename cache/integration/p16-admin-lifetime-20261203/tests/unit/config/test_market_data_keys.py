"""The ``data.*`` keys of the data-quality model (Phase 3, task T9): documents, class, consistency.

The defaults themselves are pinned in ``test_defaults.py``. Here: every name is written in the two
documents that own it, every key is class H with AI reach NEVER, the orderings between thresholds
are refused at load (one definition, in ``trader_domain.market_quality``), the rule for a 3 s mark
price push is in force the day the stream key exists, and the policy of the layer below is built
from the loaded settings without a default of its own.
"""

from collections.abc import Sequence
from typing import Any, Final

import pytest

from tests.conftest import PROJECT_ROOT
from tests.unit.config.support import row, valid_bootstrap
from trader.config import ConfigError, ConfigRow, IssueKind, build_settings, default_registry
from trader.config import keys as k
from trader.config.consistency import MARKPRICE_SPEED_KEY, check_consistency
from trader.config.vocab import AiReach, KeyClass
from trader_domain.market_quality import POLICY_KEYS, QualityPolicy

DOCS: Final = PROJECT_ROOT / "docs"
NAMES: Final = [key.name for key in k.PHASE_3_KEYS]


def refused(rows: Sequence[ConfigRow]) -> ConfigError:
    with pytest.raises(ConfigError) as caught:
        build_settings(valid_bootstrap(), rows)
    return caught.value


def test_there_are_thirty_six_keys_and_they_are_registered_once() -> None:
    assert len(k.PHASE_3_KEYS) == 36
    assert len(set(NAMES)) == 36
    registered = {key.name for key in k.REGISTERED_KEYS}
    assert set(NAMES) <= registered
    assert not set(NAMES) & {key.name for key in k.PHASE_2_KEYS}
    assert not set(NAMES) & {key.name for key in k.STEP_1B_KEYS}
    assert all(name.startswith("data.") for name in NAMES)


@pytest.mark.parametrize("name", NAMES)
def test_every_data_key_is_class_h_and_never_reachable_by_an_ai(name: str) -> None:
    registry = default_registry()
    key = registry.resolve(name)
    rule = registry.rule_for(name)
    assert key.cls is KeyClass.H
    assert rule is not None
    assert rule.ai_reach is AiReach.NEVER
    assert rule.prefix == "data."


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("document", ["GLOSSARY.md", "MARKET_INTELLIGENCE.md"])
def test_every_data_key_is_named_in_the_documents_that_own_it(name: str, document: str) -> None:
    text = (DOCS / document).read_text(encoding="utf-8")
    assert f"`{name}`" in text, f"{name} is not in {document}"


def test_the_changed_defaults_are_listed_in_both_documents() -> None:
    for document in ("GLOSSARY.md", "MARKET_INTELLIGENCE.md"):
        text = (DOCS / document).read_text(encoding="utf-8")
        assert "Phase 3, task T9" in text
    glossary = (DOCS / "GLOSSARY.md").read_text(encoding="utf-8")
    assert "`data.max_age_ms.mark` 7000 to 4000" in glossary
    assert "`data.max_age_ms.bar_close` 5000 to 8000" in glossary
    assert "`data.max_dev_bps` 50 to 100" in glossary
    intel = (DOCS / "MARKET_INTELLIGENCE.md").read_text(encoding="utf-8")
    assert "`data.max_age_ms.mark` 4000 (was 7000" in intel
    assert "`data.max_age_ms.bar_close` 8000 (was 5000)" in intel
    assert "`data.max_dev_bps` 100 (was 50" in intel


def test_no_data_key_is_a_money_amount_or_a_secret_and_none_says_proposed() -> None:
    for key in k.PHASE_3_KEYS:
        assert "PROPOSED" not in key.source
        assert key.source.strip()
        assert not key.secret_reference


# --- the orderings between thresholds -------------------------------------------------------------


def int_row(key: Any, value: int) -> ConfigRow:
    return row(key, str(value))


STRICT_PAIRS = [
    (k.DATA_LAG_WARN_MS, k.DATA_MAX_LAG_MS),
    (k.DATA_LAG_EXCESS_WARN_MS, k.DATA_LAG_EXCESS_FAIL_MS),
    (k.DATA_REST_RTT_WARN_MS, k.DATA_REST_RTT_FAIL_MS),
    (k.DATA_LOOP_LAG_WARN_MS, k.DATA_LOOP_LAG_FAIL_MS),
    (k.DATA_WARN_DEV_BPS, k.DATA_MAX_DEV_BPS),
    (k.DATA_VERIFY_INTERVAL_S, k.DATA_VERIFY_MAX_AGE_S),
    (k.DATA_VERIFY_GRACE_MS, k.DATA_VERIFY_GRACE_THROTTLED_MS),
    (k.DATA_CONN_SILENCE_MS, k.DATA_FIRST_MSG_DEADLINE_MS),
]


def default_of(key: Any) -> int:
    value = key.default.value
    assert isinstance(value, int)
    return value


# T9 review F5: a proof must stay usable between two proofs, so the verify interval has to leave
# room below the proof lifetime: 30 s throttled grace (8 s until the hardening findings H1-01 and
# H4-F2) + 4 s REST round trip + 1 s verdict period.
CADENCE_ROOM_S = {"data.verify_interval_s": 35}


def room_of(key: Any) -> int:
    return CADENCE_ROOM_S.get(key.name, 0)


@pytest.mark.parametrize(("low", "high"), STRICT_PAIRS, ids=lambda key: key.name)
def test_a_low_threshold_at_or_above_its_partner_is_refused_at_load(low: Any, high: Any) -> None:
    equal = refused([int_row(low, default_of(high))])
    assert equal.kinds == {IssueKind.CONTRADICTION}
    assert equal.issues[0].key == low.name
    above = refused([int_row(low, default_of(high) + 1)])
    assert above.kinds == {IssueKind.CONTRADICTION}
    accepted = default_of(high) - 1 - room_of(low)
    below = build_settings(valid_bootstrap(), [int_row(low, accepted)])
    assert below.values[low.name] == accepted


@pytest.mark.parametrize(("low", "high"), STRICT_PAIRS, ids=lambda key: key.name)
def test_raising_the_high_threshold_with_the_low_one_is_accepted(low: Any, high: Any) -> None:
    rows = [
        int_row(low, default_of(high) + 10),
        int_row(high, default_of(high) + 20 + room_of(low)),
    ]
    if low is k.DATA_VERIFY_INTERVAL_S:  # a book lives longer than the proofs that verify it
        rows.append(int_row(k.BOOK_VERIFY_MAX_AGE_S, default_of(high) + 40 + room_of(low)))
    settings = build_settings(valid_bootstrap(), rows)
    assert settings.values[low.name] == default_of(high) + 10


def test_the_two_fractions_must_be_ordered() -> None:
    error = refused([row(k.DATA_GLOBAL_WARN_FRAC, "0.5")])
    assert error.kinds == {IssueKind.CONTRADICTION}
    assert error.issues[0].key == "data.global_warn_frac"
    assert refused([row(k.DATA_GLOBAL_WARN_FRAC, "0.6")]).kinds == {IssueKind.CONTRADICTION}
    ok = build_settings(valid_bootstrap(), [row(k.DATA_GLOBAL_WARN_FRAC, "0.49")])
    assert ok.values["data.global_warn_frac"] == 0.49


def test_the_realtime_floor_may_equal_the_throttled_floor_but_not_exceed_it() -> None:
    equal = build_settings(valid_bootstrap(), [int_row(k.DATA_MAX_AGE_BOOK_TOP_MS, 12_000)])
    assert equal.values["data.max_age_ms.book_top"] == 12_000
    assert refused([int_row(k.DATA_MAX_AGE_BOOK_TOP_MS, 12_001)]).kinds == {IssueKind.CONTRADICTION}


def test_the_lag_window_may_equal_the_baseline_but_not_exceed_it() -> None:
    equal = build_settings(valid_bootstrap(), [int_row(k.DATA_LAG_WINDOW_S, 600)])
    assert equal.values["data.lag_window_s"] == 600
    assert refused([int_row(k.DATA_LAG_WINDOW_S, 601)]).kinds == {IssueKind.CONTRADICTION}


def test_the_throttled_grace_must_fit_inside_the_proof_lifetime_with_the_cadence() -> None:
    rows = [int_row(k.DATA_VERIFY_GRACE_THROTTLED_MS, 180_000)]
    assert refused(rows).kinds == {IssueKind.CONTRADICTION}
    # 60 s interval + grace + 4 s round trip + 1 s verdict period stay below 180 s: 114,999 fits
    fits = [int_row(k.DATA_VERIFY_GRACE_THROTTLED_MS, 114_999)]
    assert (
        build_settings(valid_bootstrap(), fits).values["data.verify_grace_throttled_ms"] == 114_999
    )
    too_late = [int_row(k.DATA_VERIFY_GRACE_THROTTLED_MS, 115_000)]
    assert refused(too_late).kinds == {IssueKind.CONTRADICTION}


# --- the proof cadence (T9 review F5) -------------------------------------------------------


@pytest.mark.parametrize(
    ("interval", "accepted"), [(144, True), (145, False), (179, False), (100, True)]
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
        assert "data.verify_interval_s" in {issue.key for issue in error.issues}
        # the books outlive the proofs by the same measure: 179 s breaks that rule as well
        assert {issue.key for issue in error.issues} <= {
            "data.verify_interval_s",
            "book.verify_max_age_s",
        }


def test_a_longer_proof_lifetime_makes_room_again() -> None:
    rows = [
        int_row(k.DATA_VERIFY_INTERVAL_S, 179),
        int_row(k.DATA_VERIFY_MAX_AGE_S, 215),  # 179 + 30 + 4 + 1 = 214 s
        int_row(k.BOOK_VERIFY_MAX_AGE_S, 215),  # and the books outlive the proofs too
    ]
    assert build_settings(valid_bootstrap(), rows).values["data.verify_interval_s"] == 179


def test_the_round_trip_limit_counts_in_the_cadence() -> None:
    near = [
        int_row(k.DATA_VERIFY_INTERVAL_S, 140),
        int_row(k.DATA_REST_RTT_FAIL_MS, 4000),
    ]
    assert build_settings(valid_bootstrap(), near).values["data.verify_interval_s"] == 140
    slow = [int_row(k.DATA_VERIFY_INTERVAL_S, 140), int_row(k.DATA_REST_RTT_FAIL_MS, 12_000)]
    assert refused(slow).kinds == {IssueKind.CONTRADICTION}


def test_the_throttled_floor_may_not_exceed_the_silence_cap() -> None:
    rows = [int_row(k.DATA_MAX_AGE_BOOK_TOP_THROTTLED_MS, 180_001)]
    assert refused(rows).kinds == {IssueKind.CONTRADICTION}
    at_cap = build_settings(
        valid_bootstrap(), [int_row(k.DATA_MAX_AGE_BOOK_TOP_THROTTLED_MS, 180_000)]
    )
    assert at_cap.values["data.max_age_ms.book_top_throttled"] == 180_000


def test_several_contradictions_are_all_reported() -> None:
    error = refused([int_row(k.DATA_LAG_WARN_MS, 3000), int_row(k.DATA_WARN_DEV_BPS, 100)])
    assert {issue.key for issue in error.issues} == {"data.lag_warn_ms", "data.warn_dev_bps"}


def test_the_defaults_are_consistent() -> None:
    settings = build_settings(valid_bootstrap())
    assert check_consistency(dict(settings.values)) == []


# --- a 3 s mark price push needs the old 7000 -----------------------------------------------------


def values_with(speed: object, age: int, silence: int = 3500) -> dict[str, object]:
    return {
        **build_settings(valid_bootstrap()).values,
        MARKPRICE_SPEED_KEY: speed,
        k.DATA_MAX_AGE_MARK_MS.name: age,
        k.DATA_CONN_SILENCE_MS.name: silence,
    }


@pytest.mark.parametrize("speed", ["3", 3])
def test_a_three_second_push_with_less_than_7000_is_a_contradiction(speed: object) -> None:
    issues = check_consistency(values_with(speed, 6999))
    assert [(issue.kind, issue.key) for issue in issues] == [
        (IssueKind.CONTRADICTION, "data.max_age_ms.mark")
    ]
    assert "7000" in issues[0].detail


@pytest.mark.parametrize("speed", ["3", 3])
def test_a_three_second_push_with_7000_or_more_is_consistent(speed: object) -> None:
    assert check_consistency(values_with(speed, 7000)) == []
    assert check_consistency(values_with(speed, 9000)) == []


@pytest.mark.parametrize("speed", ["3", 3])
def test_a_three_second_push_needs_a_silence_limit_above_the_longest_canary_gap(
    speed: object,
) -> None:
    issues = check_consistency(values_with(speed, 7000, silence=3499))
    assert [(issue.kind, issue.key) for issue in issues] == [
        (IssueKind.CONTRADICTION, "data.conn_silence_ms")
    ]
    assert "3500" in issues[0].detail
    assert check_consistency(values_with(speed, 7000, silence=3500)) == []
    both = check_consistency(values_with(speed, 6999, silence=3000))
    assert {issue.key for issue in both} == {"data.max_age_ms.mark", "data.conn_silence_ms"}


def test_a_one_second_push_needs_no_more_than_the_defaults() -> None:
    assert check_consistency(values_with("1", 4000, silence=3000)) == []
    assert check_consistency(values_with(1, 1000, silence=1000)) == []


def test_the_rule_reads_the_value_of_an_enum_member() -> None:
    class Speed:
        value = "3"

    assert len(check_consistency(values_with(Speed(), 4000))) == 1


def test_the_rule_is_silent_while_the_stream_key_does_not_exist() -> None:
    values = {
        name: value
        for name, value in build_settings(valid_bootstrap()).values.items()
        if name != MARKPRICE_SPEED_KEY
    }
    assert MARKPRICE_SPEED_KEY not in values
    assert check_consistency(values) == []
    assert check_consistency({k.DATA_MAX_AGE_MARK_MS.name: 100}) == []


def test_the_defaults_of_the_registered_stream_key_trip_no_rule() -> None:
    values = dict(build_settings(valid_bootstrap()).values)
    assert str(values[MARKPRICE_SPEED_KEY]) == "1"  # task T11 registered the key (default 1 s)
    assert check_consistency(values) == []


# --- the policy of the layer below is built from the settings -------------------------------------


def test_the_policy_is_built_from_the_loaded_settings() -> None:
    settings = build_settings(valid_bootstrap(), [int_row(k.DATA_MAX_LAG_MS, 4000)])
    policy = QualityPolicy.from_values(settings.values)
    assert policy.max_lag_ms == 4000
    assert policy.lag_warn_ms == 1500
    assert set(POLICY_KEYS) == set(NAMES)


def test_a_policy_cannot_be_built_from_a_registry_that_lacks_a_data_key() -> None:
    values = {
        key: value
        for key, value in build_settings(valid_bootstrap()).values.items()
        if key != "data.silence_cap_s"
    }
    with pytest.raises(ValueError, match=r"data\.silence_cap_s"):
        QualityPolicy.from_values(values)
