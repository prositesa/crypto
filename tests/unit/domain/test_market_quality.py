"""The data-quality vocabulary, the policy and the statistics (Phase 3, task T9; file 1 of 3).

The rules of the evaluators are in ``test_market_quality_rules.py``, the aggregation and the
hysteresis in ``test_market_quality_aggregation.py``, the properties in
``test_market_quality_properties.py``. Here: the ten states and their status, the four NTC codes,
what a verdict refuses to be, the policy (no defaults, one definition of the orderings between
thresholds), the percentile windows, the latency tracker, the activity rate and the REST round trip
window. Expected values are typed in from the Phase 3 design (task T9, Appendix A, decisions D9 to
D14), not read back from the code.
"""

import math
import random
from typing import Any

import pytest

from tests.unit.domain.quality_support import NOW, POLICY, REGISTRY_VALUES, S, make_policy, verdict
from trader.config.keys import PHASE_3_KEYS
from trader_domain.clock import NS_PER_MS, ClockOffsetEstimator, ManualClock, OffsetSample
from trader_domain.market_quality import (
    GLOBAL_KINDS,
    MIN_LAG_SAMPLES,
    POLICY_KEYS,
    SYMBOL_KINDS,
    ActivityRate,
    BookPolicy,
    DataState,
    Evidence,
    GlobalState,
    InputKind,
    InputVerdict,
    LatencyTracker,
    NoTradeCode,
    QualityPolicy,
    Reason,
    RestRttWindow,
    SampleWindow,
    VerdictStatus,
    corrected_lag_ms,
    is_overage_message,
    nearest_rank_percentile,
    ntc_code_for,
    policy_contradictions,
    silence_limit_ms,
    status_of,
    uncertainty_ms_of,
    worse_state,
)

STATES = list(DataState)
ALL_KINDS = list(InputKind)

# --- the ten states ------------------------------------------------------------------------------


def test_the_ten_states_are_in_the_planned_severity_order() -> None:
    assert [state.value for state in DataState] == [
        "FRESH",
        "QUIET",
        "LAGGING",
        "STALE",
        "GAP",
        "DESYNC",
        "CROSSED",
        "INVALID",
        "DISCONNECTED",
        "UNKNOWN",
    ]
    assert [state.rank for state in DataState] == list(range(10))
    assert "EXCLUDED" not in DataState.__members__  # a flag of a symbol verdict, not a state


@pytest.mark.parametrize(
    ("state", "status"),
    [
        (DataState.FRESH, VerdictStatus.PASS),
        (DataState.QUIET, VerdictStatus.PASS),
        (DataState.LAGGING, VerdictStatus.WARN),
        (DataState.STALE, VerdictStatus.FAIL),
        (DataState.GAP, VerdictStatus.FAIL),
        (DataState.DESYNC, VerdictStatus.FAIL),
        (DataState.CROSSED, VerdictStatus.FAIL),
        (DataState.INVALID, VerdictStatus.FAIL),
        (DataState.DISCONNECTED, VerdictStatus.FAIL),
        (DataState.UNKNOWN, VerdictStatus.UNKNOWN),
    ],
)
def test_every_state_maps_to_its_status(state: DataState, status: VerdictStatus) -> None:
    assert status_of(state) is status


def test_unknown_is_never_pass_and_only_fresh_and_quiet_pass() -> None:
    passing = {state for state in DataState if status_of(state) is VerdictStatus.PASS}
    assert passing == {DataState.FRESH, DataState.QUIET}
    assert status_of(DataState.UNKNOWN) is not VerdictStatus.PASS
    assert DataState.UNKNOWN.rank == max(state.rank for state in DataState)


def test_the_status_words_are_the_words_of_the_preflight_report() -> None:
    from trader.sys.preflight.model import CheckStatus  # noqa: PLC0415 - one test needs the layer above

    assert {status.value for status in VerdictStatus} == {status.value for status in CheckStatus}


@pytest.mark.parametrize("first", STATES)
@pytest.mark.parametrize("second", STATES)
def test_worse_state_is_the_maximum_by_rank(first: DataState, second: DataState) -> None:
    result = worse_state(first, second)
    assert result.rank == max(first.rank, second.rank)
    assert worse_state(second, first).rank == result.rank
    assert worse_state(first, first) is first


def test_the_global_states_are_ordered_and_unknown_is_the_highest() -> None:
    assert [state.value for state in GlobalState] == ["OK", "DEGRADED", "NO_TRADE", "UNKNOWN"]
    assert [state.rank for state in GlobalState] == [0, 1, 2, 3]


def test_the_input_kinds_are_six_of_a_symbol_and_six_of_everybody() -> None:
    assert [kind.value for kind in SYMBOL_KINDS] == [
        "CONNECTION",
        "MARK",
        "BOOK_TOP",
        "PRICE",
        "BOOK",
        "CANDLES",
    ]
    assert [kind.value for kind in GLOBAL_KINDS] == [
        "LATENCY",
        "REST_RTT",
        "LOOP_LAG",
        "RECONNECTS",
        "RESUME",
        "BREADTH",
    ]
    assert set(SYMBOL_KINDS) | set(GLOBAL_KINDS) == set(InputKind)
    assert not set(SYMBOL_KINDS) & set(GLOBAL_KINDS)


# --- the four NO_TRADE codes ---------------------------------------------------------------------


def test_there_are_exactly_the_four_codes_of_m55() -> None:
    assert {code.name: code.value for code in NoTradeCode} == {
        "STALE_MARKET_DATA": "NTC.STALE_MARKET_DATA",
        "INVALID_PRICE": "NTC.INVALID_PRICE",
        "MISSING_ORDER_BOOK": "NTC.MISSING_ORDER_BOOK",
        "ABNORMAL_LATENCY": "NTC.ABNORMAL_LATENCY",
    }


STALE_CODE = NoTradeCode.STALE_MARKET_DATA
BOOK_CODE = NoTradeCode.MISSING_ORDER_BOOK
PRICE_CODE = NoTradeCode.INVALID_PRICE
LATENCY_CODE = NoTradeCode.ABNORMAL_LATENCY


@pytest.mark.parametrize(
    ("kind", "state", "code"),
    [
        (InputKind.MARK, DataState.STALE, STALE_CODE),
        (InputKind.MARK, DataState.DISCONNECTED, STALE_CODE),
        (InputKind.CONNECTION, DataState.DISCONNECTED, STALE_CODE),
        (InputKind.CONNECTION, DataState.UNKNOWN, STALE_CODE),
        (InputKind.BOOK_TOP, DataState.GAP, STALE_CODE),
        (InputKind.BOOK_TOP, DataState.STALE, STALE_CODE),
        (InputKind.BOOK_TOP, DataState.DESYNC, BOOK_CODE),
        (InputKind.PRICE, DataState.CROSSED, BOOK_CODE),
        (InputKind.PRICE, DataState.INVALID, PRICE_CODE),
        (InputKind.PRICE, DataState.UNKNOWN, STALE_CODE),
        (InputKind.BOOK, DataState.DESYNC, BOOK_CODE),
        (InputKind.BOOK, DataState.UNKNOWN, BOOK_CODE),
        (InputKind.CANDLES, DataState.GAP, STALE_CODE),
        (InputKind.CANDLES, DataState.STALE, STALE_CODE),
        (InputKind.CANDLES, DataState.UNKNOWN, STALE_CODE),
        (InputKind.LATENCY, DataState.STALE, LATENCY_CODE),
        (InputKind.LATENCY, DataState.UNKNOWN, LATENCY_CODE),
        (InputKind.LOOP_LAG, DataState.STALE, LATENCY_CODE),
        (InputKind.REST_RTT, DataState.UNKNOWN, LATENCY_CODE),
        (InputKind.BREADTH, DataState.STALE, STALE_CODE),
        (InputKind.RECONNECTS, DataState.STALE, STALE_CODE),
        (InputKind.RESUME, DataState.UNKNOWN, STALE_CODE),
    ],
)
def test_each_failing_input_raises_the_code_of_its_class(
    kind: InputKind, state: DataState, code: NoTradeCode
) -> None:
    assert ntc_code_for(kind, state, ()) is code


@pytest.mark.parametrize("kind", ALL_KINDS)
@pytest.mark.parametrize("state", [DataState.FRESH, DataState.QUIET, DataState.LAGGING])
def test_a_passing_or_warning_input_raises_no_code(kind: InputKind, state: DataState) -> None:
    assert ntc_code_for(kind, state, ()) is None


@pytest.mark.parametrize("kind", ALL_KINDS)
@pytest.mark.parametrize("state", [state for state in STATES if state.rank > 2])
def test_every_failing_or_unknown_input_raises_exactly_one_of_the_four_codes(
    kind: InputKind, state: DataState
) -> None:
    assert ntc_code_for(kind, state, ()) in set(NoTradeCode)


LATENCY_KINDS = (InputKind.LATENCY, InputKind.REST_RTT, InputKind.LOOP_LAG)
UNMEASURED = (
    Reason.CLOCK_UNUSABLE,
    Reason.LAG_SAMPLES_INSUFFICIENT,
    Reason.REST_RTT_UNMEASURED,
    Reason.LOOP_LAG_UNMEASURED,
    Reason.INPUT_MISSING,
)
MEASURED = (
    Reason.LAG_ABOVE_MAX,
    Reason.LAG_EXCESS_FAIL,
    Reason.REST_RTT_FAIL,
    Reason.LOOP_LAG_FAIL,
)


@pytest.mark.parametrize("kind", LATENCY_KINDS)
@pytest.mark.parametrize("reason", UNMEASURED)
def test_a_latency_verdict_that_measured_nothing_cannot_prove_freshness_it_is_not_slow(
    kind: InputKind, reason: Reason
) -> None:
    """Review F3 (D13 against D16): UNKNOWN for a missing measurement is not ABNORMAL_LATENCY."""
    assert ntc_code_for(kind, DataState.UNKNOWN, (reason,)) is STALE_CODE
    assert ntc_code_for(kind, DataState.UNKNOWN, UNMEASURED) is STALE_CODE


@pytest.mark.parametrize("kind", LATENCY_KINDS)
@pytest.mark.parametrize("measured", MEASURED)
@pytest.mark.parametrize("unmeasured", UNMEASURED)
def test_a_measured_latency_fault_keeps_its_code_beside_a_missing_measurement(
    kind: InputKind, measured: Reason, unmeasured: Reason
) -> None:
    assert ntc_code_for(kind, DataState.UNKNOWN, (unmeasured, measured)) is LATENCY_CODE
    assert ntc_code_for(kind, DataState.UNKNOWN, (measured, unmeasured)) is LATENCY_CODE
    assert ntc_code_for(kind, DataState.STALE, (measured,)) is LATENCY_CODE
    assert ntc_code_for(kind, DataState.UNKNOWN, (measured,)) is LATENCY_CODE


@pytest.mark.parametrize("kind", LATENCY_KINDS)
def test_only_an_unknown_latency_verdict_can_be_unmeasured_a_failure_is_always_a_measurement(
    kind: InputKind,
) -> None:
    for state in (DataState.STALE, DataState.GAP, DataState.DISCONNECTED):
        assert ntc_code_for(kind, state, (Reason.CLOCK_UNUSABLE,)) is LATENCY_CODE


@pytest.mark.parametrize("reason", UNMEASURED)
def test_an_unmeasured_reason_changes_nothing_for_the_inputs_that_are_not_latency(
    reason: Reason,
) -> None:
    assert ntc_code_for(InputKind.BOOK, DataState.UNKNOWN, (reason,)) is BOOK_CODE
    assert ntc_code_for(InputKind.CANDLES, DataState.UNKNOWN, (reason,)) is STALE_CODE
    assert ntc_code_for(InputKind.PRICE, DataState.INVALID, (reason,)) is PRICE_CODE


def test_a_latency_verdict_with_a_reason_that_says_nothing_about_a_measurement_stays_abnormal() -> (
    None
):
    """Fail closed: only the five named reasons turn the code; any other UNKNOWN stays abnormal."""
    assert ntc_code_for(InputKind.LATENCY, DataState.UNKNOWN, (Reason.HEARTBEAT_MISSING,)) is (
        LATENCY_CODE
    )
    assert ntc_code_for(InputKind.LATENCY, DataState.UNKNOWN, ()) is LATENCY_CODE


# --- what a verdict refuses to be -----------------------------------------------------------------


def make(**fields: Any) -> InputVerdict:
    base: dict[str, Any] = {
        "kind": InputKind.MARK,
        "state": DataState.FRESH,
        "status": VerdictStatus.PASS,
    }
    base.update(fields)
    return InputVerdict(**base)


def test_a_verdict_holds_what_it_was_given() -> None:
    item = make(
        state=DataState.STALE,
        status=VerdictStatus.FAIL,
        reasons=(Reason.HEARTBEAT_MISSING,),
        since_mono_ns=5,
        evidence=(("age_ms", 4100), ("limit_ms", 4000)),
    )
    assert item.number("age_ms") == 4100
    assert item.number("limit_ms") == 4000
    assert item.number("other") is None


@pytest.mark.parametrize(
    "fields",
    [
        {"state": DataState.STALE, "status": VerdictStatus.PASS},  # status must follow the state
        {
            "state": DataState.UNKNOWN,
            "status": VerdictStatus.PASS,
            "reasons": (Reason.INPUT_MISSING,),
        },
        {"state": DataState.STALE, "status": VerdictStatus.FAIL},  # no reason
        {"state": DataState.LAGGING, "status": VerdictStatus.WARN},
        {"state": DataState.UNKNOWN, "status": VerdictStatus.UNKNOWN},
        {"since_mono_ns": -1},
        {"since_mono_ns": True},
        {"enter_hold_ms": -1},
        {"enter_hold_ms": 3000},  # a FRESH verdict cannot have an entry hold
        {"reasons": ("MD-01.CONNECTION_SILENT",)},  # a plain string is not a Reason
        {"reasons": [Reason.HEARTBEAT_MISSING]},
        {"reasons": (Reason.HEARTBEAT_MISSING,) * 17},
        {"kind": "MARK"},
        {"state": "FRESH"},
        {"evidence": [("age_ms", 1)]},
        {"evidence": (("age_ms", 1.5),)},
        {"evidence": (("age_ms", True),)},
        {"evidence": (("", 1),)},
        {"evidence": (("x" * 49, 1),)},
        {"evidence": (("\u00e9", 1),)},
        {"evidence": (("age ms\n", 1),)},
        {"evidence": (("a", 1, 2),)},
        {"evidence": tuple((f"n{index}", index) for index in range(17))},
    ],
)
def test_a_verdict_that_contradicts_itself_is_refused(fields: dict[str, Any]) -> None:
    with pytest.raises((ValueError, TypeError)):
        make(**fields)


def test_a_verdict_is_frozen_and_slotted() -> None:
    item = make()
    with pytest.raises(AttributeError):
        item.state = DataState.STALE  # type: ignore[misc]
    assert not hasattr(item, "__dict__")


def test_a_hold_is_allowed_only_on_a_failing_or_unknown_verdict() -> None:
    held = make(
        state=DataState.INVALID,
        status=VerdictStatus.FAIL,
        reasons=(Reason.OUTSIDE_PERCENT_BAND,),
        enter_hold_ms=3000,
    )
    assert held.enter_hold_ms == 3000
    with pytest.raises(ValueError, match="entry hold"):
        make(
            state=DataState.LAGGING,
            status=VerdictStatus.WARN,
            reasons=(Reason.LAG_ABOVE_WARN,),
            enter_hold_ms=1,
        )


def test_the_reasons_are_stable_printable_rule_ids() -> None:
    assert len({reason.value for reason in Reason}) == len(Reason)
    for reason in Reason:
        rule, _, name = reason.value.partition(".")
        assert rule.startswith("MD-"), reason
        assert name == reason.name, reason
        assert reason.value.isascii()
        assert reason.value.isprintable()


# --- the policy: no defaults, one definition of the orderings -------------------------------------


def test_the_policy_has_no_default_value_for_any_threshold() -> None:
    fields = QualityPolicy.model_fields
    assert len(fields) == 36
    assert all(field.is_required() for field in fields.values())
    assert all(field.is_required() for field in BookPolicy.model_fields.values())
    with pytest.raises(ValueError, match=r"[Ff]ield required"):
        QualityPolicy()  # type: ignore[call-arg]


def test_the_policy_is_built_from_the_registry_values_key_by_key() -> None:
    policy = QualityPolicy.from_values(REGISTRY_VALUES)
    assert set(POLICY_KEYS) == {key.name for key in PHASE_3_KEYS}
    assert set(POLICY_KEYS.values()) == set(QualityPolicy.model_fields)
    assert len(set(POLICY_KEYS.values())) == len(POLICY_KEYS)
    for key_name, field_name in POLICY_KEYS.items():
        assert getattr(policy, field_name) == REGISTRY_VALUES[key_name], key_name


def test_the_policy_carries_the_documented_numbers() -> None:
    policy = POLICY
    assert policy.max_age_book_top_ms == 2000
    assert policy.max_age_book_top_throttled_ms == 12_000
    assert policy.max_age_mark_ms == 4000
    assert policy.max_age_mark_rest_ms == 6000
    assert policy.max_age_bar_close_ms == 8000
    assert policy.conn_silence_ms == 3000
    assert policy.first_msg_deadline_ms == 10_000
    assert policy.lag_warn_ms == 1500
    assert policy.max_lag_ms == 3000
    assert policy.enter_hold_lag_ms == 5000
    assert policy.warn_dev_bps == 50
    assert policy.max_dev_bps == 100
    assert policy.enter_hold_dev_ms == 3000
    assert policy.silence_k == 12
    assert policy.silence_cap_s == 180
    assert policy.verify_max_age_s == 180
    assert policy.verify_grace_ms == 2000
    assert policy.verify_grace_throttled_ms == 30000
    assert policy.clear_hold_s == 30
    assert (policy.global_warn_frac, policy.global_stale_frac) == (0.2, 0.5)
    assert policy.clear_hold_ns == 30 * S


def test_a_missing_key_is_refused_and_named_never_defaulted() -> None:
    values = dict(REGISTRY_VALUES)
    del values["data.silence_k"]
    with pytest.raises(ValueError, match=r"data\.silence_k"):
        QualityPolicy.from_values(values)
    assert QualityPolicy.from_values({**REGISTRY_VALUES, "sec.isolation.level": "L1"}) == POLICY


@pytest.mark.parametrize(
    "fields",
    [
        {"max_lag_ms": 0},
        {"max_lag_ms": -5},
        {"max_lag_ms": 3000.0},
        {"max_lag_ms": True},
        {"max_lag_ms": "3000"},
        {"global_stale_frac": 0.0},
        {"global_stale_frac": 1.5},
        {"global_stale_frac": float("nan")},
        {"candle_vol_tol_frac": float("inf")},
    ],
)
def test_a_threshold_of_the_wrong_kind_or_range_is_refused(fields: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match="validation error"):
        make_policy(**fields)


def test_an_unknown_field_is_refused_and_the_policy_is_frozen() -> None:
    with pytest.raises(ValueError, match="validation error"):
        make_policy(invented_limit=1)
    with pytest.raises(ValueError, match="frozen"):
        POLICY.max_lag_ms = 1  # type: ignore[misc]


# T9 review F5: the verify interval leaves room below the proof lifetime for the throttled grace
# (30 s since the hardening findings H1-01 and H4-F2), the REST round trip limit (4 s) and one
# verdict period (1 s) of the defaults.
CADENCE_ROOM_S = {"verify_interval_s": 35}

STRICT_ORDERINGS = [
    ("lag_warn_ms", "max_lag_ms"),
    ("lag_excess_warn_ms", "lag_excess_fail_ms"),
    ("rest_rtt_warn_ms", "rest_rtt_fail_ms"),
    ("loop_lag_warn_ms", "loop_lag_fail_ms"),
    ("warn_dev_bps", "max_dev_bps"),
    ("verify_interval_s", "verify_max_age_s"),
    ("verify_grace_ms", "verify_grace_throttled_ms"),
    ("conn_silence_ms", "first_msg_deadline_ms"),
]


@pytest.mark.parametrize(("low", "high"), STRICT_ORDERINGS)
def test_a_strict_ordering_between_thresholds_is_enforced(low: str, high: str) -> None:
    high_value = getattr(POLICY, high)
    with pytest.raises(ValueError, match="must be below"):
        make_policy(**{low: high_value})  # equal is already a contradiction
    with pytest.raises(ValueError, match="must be below"):
        make_policy(**{low: high_value + 1})
    accepted = high_value - 1 - CADENCE_ROOM_S.get(low, 0)
    assert getattr(make_policy(**{low: accepted}), low) == accepted


def test_the_fractions_must_be_ordered() -> None:
    with pytest.raises(ValueError, match="must be below"):
        make_policy(global_warn_frac=0.5)
    with pytest.raises(ValueError, match="must be below"):
        make_policy(global_warn_frac=0.6)
    assert make_policy(global_warn_frac=0.49).global_warn_frac == 0.49


def test_the_realtime_floor_may_equal_but_not_exceed_the_throttled_floor() -> None:
    assert make_policy(max_age_book_top_ms=12_000).max_age_book_top_ms == 12_000
    with pytest.raises(ValueError, match="must be not above"):
        make_policy(max_age_book_top_ms=12_001)


def test_the_window_may_equal_but_not_exceed_the_baseline() -> None:
    assert make_policy(lag_window_s=600).lag_window_s == 600
    with pytest.raises(ValueError, match="must be not above"):
        make_policy(lag_window_s=601)


def test_the_throttled_grace_must_fit_inside_the_proof_lifetime_with_the_cadence() -> None:
    assert make_policy(verify_grace_throttled_ms=114_999).verify_grace_throttled_ms == 114_999
    with pytest.raises(ValueError, match="must be below"):
        make_policy(verify_grace_throttled_ms=115_000)  # the cadence rule
    with pytest.raises(ValueError, match="must be below"):
        make_policy(verify_grace_throttled_ms=180_000)  # the ordering rule


def test_the_throttled_floor_may_not_exceed_the_silence_cap() -> None:
    assert make_policy(max_age_book_top_throttled_ms=180_000).max_age_book_top_throttled_ms == (
        180_000
    )
    with pytest.raises(ValueError, match="must be not above"):
        make_policy(max_age_book_top_throttled_ms=180_001)


def test_the_contradiction_rules_name_the_registry_key_and_skip_missing_fields() -> None:
    found = policy_contradictions({"lag_warn_ms": 3000, "max_lag_ms": 3000})
    assert [(item.key, item.message) for item in found] == [
        ("data.lag_warn_ms", "data.lag_warn_ms must be below data.max_lag_ms")
    ]
    assert policy_contradictions({"lag_warn_ms": 99_999}) == ()  # the partner field is missing
    assert policy_contradictions({}) == ()
    assert policy_contradictions(POLICY.model_dump()) == ()


@pytest.mark.parametrize(
    ("storm_n", "warn_n"), [(1, 1), (2, 1), (3, 2), (4, 2), (5, 3), (6, 3), (10, 5)]
)
def test_the_reconnect_warning_is_half_the_storm_count_rounded_up(
    storm_n: int, warn_n: int
) -> None:
    assert make_policy(reconnect_storm_n=storm_n).reconnect_warn_n == warn_n


def test_the_book_policy_takes_the_two_book_thresholds() -> None:
    policy = BookPolicy(verify_max_age_s=180, max_resyncs_per_hour=6)
    assert (policy.verify_max_age_s, policy.max_resyncs_per_hour) == (180, 6)
    with pytest.raises(ValueError, match="validation error"):
        BookPolicy(verify_max_age_s=0, max_resyncs_per_hour=6)
    with pytest.raises(ValueError, match="validation error"):
        BookPolicy(verify_max_age_s=180)  # type: ignore[call-arg]


# --- percentiles ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("count", "percent", "expected"),
    [
        (100, 50, 50.0),
        (100, 95, 95.0),
        (100, 99, 99.0),
        (100, 100, 100.0),
        (20, 95, 19.0),
        (21, 95, 20.0),
        (3, 50, 2.0),
        (3, 95, 3.0),
        (1, 99, 1.0),
        (2, 50, 1.0),
    ],
)
def test_the_nearest_rank_percentile_is_exact_at_every_boundary(
    count: int, percent: int, expected: float
) -> None:
    values = [float(value) for value in range(1, count + 1)]
    random.Random(count).shuffle(values)  # noqa: S311 - a fixed shuffle for a test
    assert nearest_rank_percentile(values, percent) == expected


def test_an_empty_sample_has_no_percentile_and_a_bad_percent_is_refused() -> None:
    assert nearest_rank_percentile([], 50) is None
    for bad in (0, -1, 101):
        with pytest.raises(ValueError, match="percent"):
            nearest_rank_percentile([1.0], bad)


# --- the sample window ----------------------------------------------------------------------------


def test_a_sample_exactly_one_window_old_is_kept_and_an_older_one_is_not() -> None:
    window = SampleWindow(10 * S)
    for stamp in (0, 5 * S, 10 * S):
        assert window.add(stamp, float(stamp // S))
    assert window.stats(10 * S).n == 3  # the sample at 0 is exactly one window old
    assert window.stats(10 * S + 1).n == 2  # one nanosecond older: forgotten
    assert len(window) == 2


def test_the_window_reports_count_and_three_percentiles() -> None:
    window = SampleWindow(1000 * S)
    for index in range(1, 101):
        window.add(index * S, float(index))
    stats = window.stats(100 * S)
    assert (stats.n, stats.p50, stats.p95, stats.p99) == (100, 50.0, 95.0, 99.0)
    empty = SampleWindow(S).stats(0)
    assert (empty.n, empty.p50, empty.p95, empty.p99) == (0, None, None, None)


def test_the_window_refuses_non_finite_values_and_clamps_a_backward_reading() -> None:
    window = SampleWindow(10 * S)
    assert not window.add(1, math.nan)
    assert not window.add(2, math.inf)
    assert window.rejected == 2
    assert window.add(5 * S, 1.0)
    assert window.add(4 * S, 2.0)  # a reading that goes backwards is clamped, not lost
    assert window.reordered == 1
    assert window.stats(5 * S).n == 2


def test_the_window_is_bounded_and_counts_what_it_drops() -> None:
    window = SampleWindow(1000 * S, max_samples=3)
    for index in range(5):
        window.add(index, float(index))
    assert window.dropped == 2
    stats = window.stats(10)
    assert stats.n == 3
    assert stats.p50 == 3.0  # the oldest two (0 and 1) are gone


def test_a_window_needs_positive_bounds() -> None:
    for window_ns, limit in ((0, 5), (-1, 5), (S, 0)):
        with pytest.raises(ValueError, match="positive"):
            SampleWindow(window_ns, limit)


# --- the latency tracker --------------------------------------------------------------------------


def feed(
    tracker: LatencyTracker, start_s: float, seconds: float, lag_ms: float, per_s: int = 10
) -> None:
    """One sample every ``1 / per_s`` seconds for ``seconds`` seconds, all with the same lag."""
    steps = int(seconds * per_s)
    for step in range(steps):
        tracker.add(int((start_s + step / per_s) * S), lag_ms)


def reference_percentile(values: list[float], percent: int) -> float:
    """The nearest-rank percentile written from the definition (sorted list, ceil of p*n/100)."""
    ordered = sorted(values)
    return ordered[math.ceil(percent * len(ordered) / 100) - 1]


def test_the_tracker_percentiles_equal_a_brute_force_reference() -> None:
    generator = random.Random(7)  # noqa: S311 - a model world, not a secret
    tracker = LatencyTracker(30 * S, 600 * S)
    stamps_and_lags = [(index * S // 4, generator.uniform(50, 900)) for index in range(400)]
    for stamp, lag in stamps_and_lags:
        tracker.add(stamp, lag)
    now = stamps_and_lags[-1][0]
    inside = [lag for stamp, lag in stamps_and_lags if stamp >= now - 30 * S]
    stats = tracker.stats(now)
    assert stats.n == len(inside)
    assert stats.p50 == reference_percentile(inside, 50)
    assert stats.p95 == reference_percentile(inside, 95)
    assert stats.p99 == reference_percentile(inside, 99)


def test_an_empty_tracker_reports_nothing() -> None:
    stats = LatencyTracker(30 * S, 600 * S).stats(NOW)
    assert (stats.n, stats.p50, stats.trailing_min, stats.excess_p50) == (0, None, None, None)


def test_a_steady_lag_has_no_excess() -> None:
    tracker = LatencyTracker(30 * S, 600 * S)
    feed(tracker, 0, 120, 100.0)
    stats = tracker.stats(120 * S)
    assert (stats.p50, stats.p95, stats.p99) == (100.0, 100.0, 100.0)
    assert stats.trailing_min == 100.0
    assert stats.excess_p50 == 0.0


def test_a_rise_in_lag_shows_as_the_excess_of_the_median_over_its_baseline() -> None:
    tracker = LatencyTracker(30 * S, 600 * S)
    feed(tracker, 0, 100, 100.0)
    feed(tracker, 100, 60, 1000.0)  # the lag jumps by 900 ms and stays
    stats = tracker.stats(160 * S)
    assert stats.p50 == 1000.0
    assert stats.trailing_min == 100.0
    assert stats.excess_p50 == 900.0


def test_the_excess_does_not_depend_on_a_constant_error_of_the_clock_offset() -> None:
    plain = LatencyTracker(30 * S, 600 * S)
    shifted = LatencyTracker(30 * S, 600 * S)
    for tracker, error in ((plain, 0.0), (shifted, -4000.0)):  # the offset is wrong by 4 s
        feed(tracker, 0, 100, 100.0 + error)
        feed(tracker, 100, 60, 1000.0 + error)
    first, second = plain.stats(160 * S), shifted.stats(160 * S)
    assert second.p95 == (first.p95 or 0.0) - 4000.0  # the absolute lag is wrong ...
    assert second.excess_p50 == first.excess_p50 == 900.0  # ... the excess is not


def test_a_baseline_point_older_than_the_span_is_forgotten() -> None:
    tracker = LatencyTracker(30 * S, 600 * S)
    feed(tracker, 0, 100, 100.0)
    feed(tracker, 100, 700, 1000.0)  # 700 s of high lag: the low baseline falls out of the span
    stats = tracker.stats(800 * S)
    assert stats.trailing_min == 1000.0
    assert stats.excess_p50 == 0.0


def test_a_baseline_point_is_forgotten_by_age_when_traffic_is_sparse() -> None:
    """Review B-01: with ten points in 1000 s the point count never evicts, only the age does."""
    tracker = LatencyTracker(30 * S, 600 * S)
    for second in range(10):
        tracker.add(second * S, 100.0)
    for second in range(10):
        tracker.add((1000 + second) * S, 1000.0)
    stats = tracker.stats(1009 * S)  # the 100 ms points are 1000 s old: outside the 600 s span
    assert stats.p50 == 1000.0
    assert stats.trailing_min == 1000.0
    assert stats.excess_p50 == 0.0


def test_a_baseline_point_exactly_one_span_old_still_counts_and_one_nanosecond_older_does_not() -> (
    None
):
    tracker = LatencyTracker(30 * S, 600 * S)
    for second in range(10):
        tracker.add(second * S, 100.0)  # the last baseline point is recorded at 9 s
    for second in range(10):
        tracker.add((600 + second) * S, 1000.0)
    assert tracker.stats(609 * S).excess_p50 == 900.0  # the point is exactly 600 s old
    assert tracker.stats(609 * S + 1).excess_p50 == 0.0  # one nanosecond older: forgotten


def test_the_baseline_waits_for_enough_samples_and_is_never_above_the_median() -> None:
    tracker = LatencyTracker(30 * S, 600 * S)
    for index in range(MIN_LAG_SAMPLES - 1):
        tracker.add(index * S, 500.0)
    stats = tracker.stats((MIN_LAG_SAMPLES - 1) * S)
    assert stats.n == MIN_LAG_SAMPLES - 1
    assert stats.trailing_min == stats.p50  # no point was recorded: the median is its own floor
    assert stats.excess_p50 == 0.0
    tracker.add(MIN_LAG_SAMPLES * S, 100.0)
    later = tracker.stats(MIN_LAG_SAMPLES * S)
    assert later.trailing_min is not None
    assert later.p50 is not None
    assert later.trailing_min <= later.p50
    assert later.excess_p50 is not None
    assert later.excess_p50 >= 0.0


def test_the_tracker_refuses_a_non_finite_lag_and_a_baseline_shorter_than_the_window() -> None:
    tracker = LatencyTracker(30 * S, 600 * S)
    assert not tracker.add(0, math.nan)
    assert not tracker.add(0, -math.inf)
    assert tracker.rejected == 2
    assert tracker.stats(0).n == 0
    with pytest.raises(ValueError, match="baseline_ns"):
        LatencyTracker(30 * S, 29 * S)
    assert LatencyTracker(30 * S, 30 * S).stats(0).n == 0


# --- lag, uncertainty and the age of a message ----------------------------------------------------


@pytest.mark.parametrize(
    ("received_ms", "offset_ms", "event_ms", "lag_ms"),
    [
        (950, 100, 1000, 50.0),  # host 100 ms behind the exchange, 50 ms in flight
        (1050, 0, 1000, 50.0),
        (1000, 0, 1000, 0.0),
        (1000, -100, 1000, -100.0),  # offset error makes a negative lag: it is not hidden
        (5000, 147, 1000, 4147.0),
    ],
)
def test_the_lag_is_receipt_plus_offset_minus_event_time(
    received_ms: int, offset_ms: int, event_ms: int, lag_ms: float
) -> None:
    assert corrected_lag_ms(received_ms * NS_PER_MS, offset_ms * NS_PER_MS, event_ms) == lag_ms


def estimator_with(uncertainty_ns: int | None) -> ClockOffsetEstimator:
    clock = ManualClock(1_791_619_800_000_000_000, start_monotonic_ns=NOW)
    estimator = ClockOffsetEstimator(clock)
    if uncertainty_ns is not None:
        estimator.record(
            OffsetSample(
                offset_ns=-129 * NS_PER_MS,
                rtt_ns=2 * uncertainty_ns - NS_PER_MS,
                uncertainty_ns=uncertainty_ns,
                anchor_utc_ns=clock.now_utc_ns(),
                anchor_mono_ns=clock.monotonic_ns(),
                server_time_ms=1_791_619_800_000,
            )
        )
    return estimator


def test_the_uncertainty_of_a_usable_estimate_is_given_in_milliseconds() -> None:
    estimate = estimator_with(146 * NS_PER_MS).estimate()
    assert uncertainty_ms_of(estimate) == 146.0


def test_an_estimate_that_is_not_usable_has_no_uncertainty() -> None:
    assert uncertainty_ms_of(estimator_with(None).estimate()) is None
    too_wide = estimator_with(1000 * NS_PER_MS).estimate()  # at the cap: not usable for signing
    assert not too_wide.usable_for_signing
    assert uncertainty_ms_of(too_wide) is None


def test_a_message_is_overage_only_above_the_limit() -> None:
    assert not is_overage_message(10_000.0, POLICY)
    assert is_overage_message(10_000.001, POLICY)
    assert not is_overage_message(-250.0, POLICY)  # a negative lag is a clock error, not age


# --- the activity rate ----------------------------------------------------------------------------


def test_a_new_tracker_reads_zero() -> None:
    assert ActivityRate(300).rate_per_s(NOW) == 0.0


def test_a_steady_stream_is_read_back_as_its_rate() -> None:
    rate = ActivityRate(10)
    for step in range(300):  # 10 changes per second for 30 s (three time constants)
        rate.observe(NOW + step * S // 10)
    reading = rate.rate_per_s(NOW + 300 * S // 10)
    assert reading == pytest.approx(10.0, rel=0.06)


def test_the_rate_fades_with_the_time_constant() -> None:
    rate = ActivityRate(10)
    for step in range(400):
        rate.observe(NOW + step * S // 10)
    end = NOW + 400 * S // 10
    busy = rate.rate_per_s(end)
    assert rate.rate_per_s(end + 10 * S) == pytest.approx(busy / math.e, rel=1e-6)
    assert rate.rate_per_s(end + 100 * S) < busy * 1e-3


def test_one_change_decays_from_a_single_event() -> None:
    rate = ActivityRate(100)
    rate.observe(NOW)
    assert rate.rate_per_s(NOW) == pytest.approx(0.01)  # one event over a 100 s constant
    assert rate.rate_per_s(NOW + 100 * S) == pytest.approx(0.01 / math.e)


def test_a_count_adds_that_many_changes() -> None:
    once, thrice = ActivityRate(100), ActivityRate(100)
    once.observe(NOW)
    thrice.observe(NOW, count=3)
    assert thrice.rate_per_s(NOW) == pytest.approx(3 * once.rate_per_s(NOW))


def test_a_reading_that_goes_backwards_is_clamped_and_counted() -> None:
    rate = ActivityRate(100)
    rate.observe(NOW)
    rate.observe(NOW - S)
    assert rate.backward_steps == 1
    assert rate.rate_per_s(NOW - 5 * S) == rate.rate_per_s(NOW)
    assert rate.backward_steps == 2


def test_the_rate_refuses_a_bad_window_or_count() -> None:
    for window in (0, -3):
        with pytest.raises(ValueError, match="positive"):
            ActivityRate(window)
    with pytest.raises(ValueError, match="positive"):
        ActivityRate(10).observe(NOW, count=0)


# --- the silence limit of rule MD-11 --------------------------------------------------------------


@pytest.mark.parametrize(
    ("rate", "throttled", "limit_ms"),
    [
        (100.0, False, 2000),  # busy: the real-time floor
        (100.0, True, 12_000),  # busy but throttled: the throttled floor
        (10.0, False, 2000),
        (5.0, True, 12_000),  # 12 / 5 = 2.4 s is under the throttled floor
        (6.0, False, 2000),
        (1.0, False, 12_000),  # k / rate = 12 s
        (1.0, True, 12_000),
        (0.5, False, 24_000),
        (0.1, False, 120_000),
        (0.0666, False, 180_000),  # 12 / 0.0666 = 180.2 s: clamped to the cap
        (0.05, False, 180_000),
        (0.0, False, 180_000),
        (0.0, True, 180_000),
    ],
)
def test_the_silence_limit_follows_the_rate_between_the_floor_and_the_cap(
    rate: float, throttled: bool, limit_ms: int
) -> None:
    assert silence_limit_ms(rate, throttled=throttled, policy=POLICY) == limit_ms


def test_the_silence_limit_uses_the_policy_numbers_and_never_leaves_its_bounds() -> None:
    stricter = make_policy(silence_k=6)
    assert silence_limit_ms(0.5, throttled=False, policy=stricter) == 12_000
    wider = make_policy(silence_cap_s=300)
    assert silence_limit_ms(0.0, throttled=False, policy=wider) == 300_000
    assert silence_limit_ms(0.0, throttled=True, policy=make_policy(silence_cap_s=12)) == 12_000


@pytest.mark.parametrize("bad", [-0.1, math.nan, math.inf, -math.inf])
def test_the_silence_limit_refuses_a_rate_that_is_not_a_number_from_zero(bad: float) -> None:
    with pytest.raises(ValueError, match="rate_per_s"):
        silence_limit_ms(bad, throttled=False, policy=POLICY)


# --- the REST round trip window -------------------------------------------------------------------


def test_the_median_of_a_host_is_the_nearest_rank_of_its_last_eight() -> None:
    window = RestRttWindow()
    for index, rtt in enumerate([800, 100, 700, 200, 600, 300, 500, 400]):
        assert window.add("fapi", NOW + index, float(rtt))
    assert window.median_ms("fapi", NOW + 10, 60 * S) == 400.0  # the 4th of 8 sorted values
    assert window.median_ms("dapi", NOW, 60 * S) is None


def test_only_the_last_eight_samples_count() -> None:
    window = RestRttWindow()
    for index in range(20):
        window.add("fapi", NOW + index, 9000.0 if index < 12 else 100.0)
    assert window.median_ms("fapi", NOW + 30, 60 * S) == 100.0


def test_a_sample_older_than_the_limit_does_not_count() -> None:
    window = RestRttWindow()
    window.add("fapi", NOW, 292.0)
    assert window.median_ms("fapi", NOW + 60 * S, 60 * S) == 292.0  # exactly at the limit
    assert window.median_ms("fapi", NOW + 60 * S + 1, 60 * S) is None
    assert window.hosts() == ("fapi",)  # the host is still known, its numbers are old


def test_each_host_keeps_its_own_samples() -> None:
    window = RestRttWindow()
    window.add("fapi", NOW, 292.0)
    window.add("dapi", NOW, 185.0)
    assert window.hosts() == ("dapi", "fapi")
    assert window.median_ms("fapi", NOW, S) == 292.0
    assert window.median_ms("dapi", NOW, S) == 185.0


def test_the_window_refuses_odd_hosts_and_numbers_and_too_many_hosts() -> None:
    window = RestRttWindow()
    assert not window.add("fapi", NOW, math.nan)
    assert not window.add("fapi", NOW, -1.0)
    assert not window.add("fapi", NOW, math.inf)
    assert window.hosts() == ()
    for bad in ("", "f api", "x" * 49):
        with pytest.raises(ValueError, match="host"):
            window.add(bad, NOW, 1.0)
    for index in range(8):
        window.add(f"host{index}", NOW, 1.0)
    with pytest.raises(ValueError, match="too many"):
        window.add("host8", NOW, 1.0)
    assert window.add("host0", NOW, 2.0)  # a known host still takes samples


def test_the_evidence_type_is_a_tuple_of_name_and_number_pairs() -> None:
    sample: Evidence = (("age_ms", 1),)
    assert verdict().evidence == ()
    assert sample[0][0] == "age_ms"
