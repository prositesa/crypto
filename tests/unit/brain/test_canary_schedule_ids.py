"""Pure deterministic scheduling DATA; no clock, permission or market cycle."""

import pytest

from trader_domain.brain_canary_schedule import (
    CanaryTrigger,
    backoff_ns,
    due_after,
    scheduled_canary_scope_id_of,
)
from trader_domain.brain_ids import MAX_INT64, canary_scope_id_of, signin_canary_scope_id_of
from trader_domain.clock import NS_PER_S


@pytest.mark.parametrize(
    ("trigger", "golden"),
    [
        (CanaryTrigger.BACKOFF, "cyc_DA2W0ZPMCAK1KZ98DPRKW3PSWX"),
        (CanaryTrigger.QUOTA_RESET, "cyc_3SF5ZWYWPE1RHSRF1JZJF1QKGA"),
        (CanaryTrigger.IDLE24H, "cyc_16G0EEA75QX9NKF3SJ3B00N3HS"),
    ],
)
def test_schedule_scope_is_literal_content_id_of_exact_native_source(
    trigger: CanaryTrigger, golden: str
) -> None:
    assert scheduled_canary_scope_id_of(trigger, "0" * 64) == golden
    assert scheduled_canary_scope_id_of(trigger, "0" * 64) == golden
    assert scheduled_canary_scope_id_of(trigger, "1" * 64) != golden
    assert canary_scope_id_of("0" * 64) != golden
    assert signin_canary_scope_id_of("0" * 64) != golden


@pytest.mark.parametrize("value", [None, True, 1, "", "A" * 64, "0" * 63, "0" * 65])
def test_source_hash_never_coerces_or_accepts_undefined_identity(value: object) -> None:
    with pytest.raises(ValueError, match="CANARY_SOURCE_HASH_REQUIRED"):
        scheduled_canary_scope_id_of(CanaryTrigger.BACKOFF, value)  # type: ignore[arg-type]


def test_trigger_string_is_not_native_closed_trigger() -> None:
    with pytest.raises(TypeError, match="NATIVE_CANARY_TRIGGER_REQUIRED"):
        scheduled_canary_scope_id_of("BACKOFF", "0" * 64)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("failures", "minutes"), [(1, 15), (2, 30), (3, 60), (4, 120), (5, 240), (6, 360), (99, 360)]
)
def test_failures_have_bounded_nondecreasing_engineering_delays(
    failures: int, minutes: int
) -> None:
    assert backoff_ns(failures) == minutes * 60 * NS_PER_S


@pytest.mark.parametrize("value", [None, True, 0, -1, 1.0, "1"])
def test_failure_count_is_native_positive_integer(value: object) -> None:
    with pytest.raises(ValueError, match="CANARY_FAILURE_COUNT_REQUIRED"):
        backoff_ns(value)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("at", "duration"), [(True, 1), (-1, 0), (0, -1), (MAX_INT64, 1), (1.0, 1), (0, True)]
)
def test_due_arithmetic_refuses_overflow_and_coercion(at: int, duration: int) -> None:
    with pytest.raises(ValueError, match="CANARY_TIME_REFUSED"):
        due_after(at, duration)


def test_due_arithmetic_keeps_exact_closed_int64_boundary() -> None:
    assert due_after(MAX_INT64 - 1, 1) == MAX_INT64
    assert due_after(0, 0) == 0


def test_canary_schedule_ids_pins_its_subject_constants() -> None:
    assert CanaryTrigger.BACKOFF.value == "BACKOFF"
    assert CanaryTrigger.IDLE24H.value == "IDLE24H"
    assert CanaryTrigger.QUOTA_RESET.value == "QUOTA_RESET"
    assert MAX_INT64 == 9223372036854775807
    assert NS_PER_S == 1000000000
