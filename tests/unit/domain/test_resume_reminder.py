"""S14 reminder projection preserves the recorded deadline through UTC corrections."""

import pytest

from trader_domain.resume_model import UrgentReminder, next_urgent_reminder


def test_first_notice_is_due_and_uses_the_explicit_six_hour_period() -> None:
    assert next_urgent_reminder(None, 1_000) == UrgentReminder(due=True, next_due_utc_ms=21_601_000)


@pytest.mark.parametrize("now", [0, 999, 1_000, 21_600_999])
def test_clock_correction_and_early_reads_keep_the_original_due_timestamp(now: int) -> None:
    assert next_urgent_reminder(1_000, now) == UrgentReminder(due=False, next_due_utc_ms=21_601_000)


@pytest.mark.parametrize("now", [21_601_000, 21_601_001])
def test_a_due_notice_schedules_from_its_actual_send_time(now: int) -> None:
    assert next_urgent_reminder(1_000, now) == UrgentReminder(
        due=True, next_due_utc_ms=now + 21_600_000
    )


@pytest.mark.parametrize("value", [-1, True, False, 1.5, "1000"])
def test_clock_corrections_do_not_waive_timestamp_type_validation(value: object) -> None:
    with pytest.raises(ValueError, match="now_utc_ms"):
        next_urgent_reminder(1_000, value)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="last_sent_utc_ms"):
        next_urgent_reminder(value, 1_000)  # type: ignore[arg-type]
