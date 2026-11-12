"""FN32/FN33 pure ops alert policy: watch escalation, backup reminders and vault rotation.

Every control takes the module under test, so the same control runs on the real module and on an
in-memory mutant of its source (one rule changed); the mutant must turn its control RED (lesson 81).
"""

import ast
from collections.abc import Callable
from types import ModuleType
from typing import Any, Final

import pytest

import trader_domain.ops_alerts as real
from tests.conftest import PROJECT_ROOT

_SOURCE: Final = PROJECT_ROOT / "src" / "trader_domain" / "ops_alerts.py"
S: Final = 1_000_000_000
MINUTE: Final = 60 * S
BASE_NS: Final = 7_000 * S
DAY: Final = 86_400
T0: Final = 1_800_000_000  # a UTC epoch second
_ALL_GOOD: Final = {
    "nvme1": True,
    "container_running": True,
    "healthz": True,
    "brain_running": True,
    "ups": True,
    "sbox_healthy": True,
}


def _observation(m: Any, **bad: bool) -> Any:
    return m.WatchObservation(**{**_ALL_GOOD, **bad})


def _run(m: Any, pattern: str, field: str = "healthz") -> list[tuple[int, str, int]]:
    """Feed one observation per minute ('B' bad, 'G' good) to one check; return the alerts as
    (minute number starting at 1, kind, bad_minutes)."""
    state = m.WatchState()
    seen: list[tuple[int, str, int]] = []
    for index, mark in enumerate(pattern, start=1):
        observation = _observation(m, **{field: mark == "G"})
        state, alerts = m.watch_step(state, observation, BASE_NS + index * MINUTE)
        for alert in alerts:
            assert alert.at_ns == BASE_NS + index * MINUTE
            seen.append((index, alert.kind.value, alert.bad_minutes))
    return seen


# --- controls: each runs its subject on a concrete input -----------------------------------------


def control_two_bad_minutes_are_silent(m: Any) -> None:
    assert _run(m, "BB") == []
    assert _run(m, "BBG") == []
    assert _run(m, "BBGBBG") == []


def control_critical_at_three(m: Any) -> None:
    assert _run(m, "BBB") == [(3, "CRITICAL", 3)]
    assert _run(m, "BBBG") == [(3, "CRITICAL", 3), (4, "RECOVERED", 3)]


def control_no_repeat_at_seventeen(m: Any) -> None:
    assert _run(m, "B" * 17) == [(3, "CRITICAL", 3)]
    assert _run(m, "B" * 17 + "G") == [(3, "CRITICAL", 3), (18, "RECOVERED", 17)]


def control_repeat_at_eighteen(m: Any) -> None:
    assert _run(m, "B" * 18) == [(3, "CRITICAL", 3), (18, "CRITICAL", 18)]
    assert _run(m, "B" * 33) == [(3, "CRITICAL", 3), (18, "CRITICAL", 18), (33, "CRITICAL", 33)]
    assert _run(m, "B" * 18 + "G") == [
        (3, "CRITICAL", 3),
        (18, "CRITICAL", 18),
        (19, "RECOVERED", 18),
    ]


def control_recovered_only_after_critical(m: Any) -> None:
    assert _run(m, "GGG") == []
    assert _run(m, "BG") == []
    assert _run(m, "BBBGG") == [(3, "CRITICAL", 3), (4, "RECOVERED", 3)]


# P17 AMENDMENT 3 FN33: "CRITICAL repeats every 15 min for the first hour, then every 6 h". The
# first CRITICAL is at minute 3; the first hour is inclusive (minute 63 is 60 minutes after it).
_FIRST_HOUR: Final = [(n, "CRITICAL", n) for n in (3, 18, 33, 48, 63)]


def control_repeats_through_the_first_hour(m: Any) -> None:
    assert _run(m, "B" * 62) == _FIRST_HOUR[:4]
    assert _run(m, "B" * 63) == _FIRST_HOUR


def control_no_repeat_after_the_first_hour(m: Any) -> None:
    assert _run(m, "B" * 78) == _FIRST_HOUR
    assert _run(m, "B" * 422) == _FIRST_HOUR


def control_six_hours_after_the_first_hour(m: Any) -> None:
    assert _run(m, "B" * 423) == [*_FIRST_HOUR, (423, "CRITICAL", 423)]


def control_export_age_boundary(m: Any) -> None:
    def remind(now: int) -> Any:
        return m.backup_reminder(
            vault_created_utc_s=T0 - 100 * DAY,
            last_export_utc_s=T0,
            last_reminder_utc_s=None,
            now_utc_s=now,
        )

    assert remind(T0 + 7 * DAY) is None
    assert remind(T0 + 7 * DAY + 1) == m.BackupReminder(
        export_age_s=7 * DAY + 1, never_exported=False
    )


def control_reminder_interval_boundary(m: Any) -> None:
    def remind(now: int) -> Any:
        return m.backup_reminder(
            vault_created_utc_s=T0 - 100 * DAY,
            last_export_utc_s=T0 - 30 * DAY,
            last_reminder_utc_s=T0,
            now_utc_s=now,
        )

    assert remind(T0 + 7 * DAY - 1) is None
    assert remind(T0 + 7 * DAY) == m.BackupReminder(export_age_s=37 * DAY, never_exported=False)


def control_old_key_needs_fresh_export(m: Any) -> None:
    status = m.rotation_status(rotated_utc_s=T0, last_export_utc_s=None, now_utc_s=T0 + 31 * DAY)
    assert status == m.RotationStatus(export_required=True, old_key=m.OldKeyDisposition.KEEP)
    stale = m.rotation_status(rotated_utc_s=T0, last_export_utc_s=T0, now_utc_s=T0 + 31 * DAY)
    assert stale == m.RotationStatus(export_required=True, old_key=m.OldKeyDisposition.KEEP)


def control_old_key_kept_thirty_days(m: Any) -> None:
    def status(now: int) -> Any:
        return m.rotation_status(rotated_utc_s=T0, last_export_utc_s=T0 + 1, now_utc_s=now)

    keep = m.RotationStatus(export_required=False, old_key=m.OldKeyDisposition.KEEP)
    assert status(T0 + 30 * DAY - 1) == keep
    removable = m.RotationStatus(export_required=False, old_key=m.OldKeyDisposition.REMOVABLE)
    assert status(T0 + 30 * DAY) == removable


_CONTROLS: Final[tuple[Callable[[Any], None], ...]] = (
    control_two_bad_minutes_are_silent,
    control_critical_at_three,
    control_no_repeat_at_seventeen,
    control_repeat_at_eighteen,
    control_recovered_only_after_critical,
    control_repeats_through_the_first_hour,
    control_no_repeat_after_the_first_hour,
    control_six_hours_after_the_first_hour,
    control_export_age_boundary,
    control_reminder_interval_boundary,
    control_old_key_needs_fresh_export,
    control_old_key_kept_thirty_days,
)


@pytest.mark.parametrize("control", _CONTROLS, ids=[c.__name__ for c in _CONTROLS])
def test_control_on_real_module(control: Callable[[Any], None]) -> None:
    control(real)


# --- watch: every check, every phase --------------------------------------------------------------


@pytest.mark.parametrize("field", sorted(_ALL_GOOD))
@pytest.mark.parametrize(
    ("pattern", "expected"),
    [
        ("BBG", []),
        ("BBBG", [(3, "CRITICAL", 3), (4, "RECOVERED", 3)]),
        ("B" * 17 + "G", [(3, "CRITICAL", 3), (18, "RECOVERED", 17)]),
        ("B" * 18 + "G", [(3, "CRITICAL", 3), (18, "CRITICAL", 18), (19, "RECOVERED", 18)]),
        ("BBBGBBB", [(3, "CRITICAL", 3), (4, "RECOVERED", 3), (7, "CRITICAL", 3)]),
        ("B" * 64 + "G", [*_FIRST_HOUR, (65, "RECOVERED", 64)]),
    ],
)
def test_each_check_escalates_and_recovers(
    field: str, pattern: str, expected: list[tuple[int, str, int]]
) -> None:
    assert _run(real, pattern, field) == expected


def test_checks_are_independent_and_alerts_follow_check_order() -> None:
    state = real.WatchState()
    alerts: tuple[Any, ...] = ()
    for minute in range(1, 4):
        state, alerts = real.watch_step(
            state, _observation(real, ups=False, nvme1=False), BASE_NS + minute * MINUTE
        )
    assert [(a.kind, a.check) for a in alerts] == [
        (real.AlertKind.CRITICAL, real.WatchCheck.NVME1),
        (real.AlertKind.CRITICAL, real.WatchCheck.UPS),
    ]
    state, alerts = real.watch_step(state, _observation(real, ups=False), BASE_NS + 4 * MINUTE)
    assert [(a.kind, a.check) for a in alerts] == [
        (real.AlertKind.RECOVERED, real.WatchCheck.NVME1)
    ]
    by_check = {row.check: row for row in state.checks}
    assert by_check[real.WatchCheck.UPS] == real.CheckState(
        check=real.WatchCheck.UPS,
        bad_minutes=4,
        first_critical_ns=BASE_NS + 3 * MINUTE,
        last_critical_ns=BASE_NS + 3 * MINUTE,
    )
    assert by_check[real.WatchCheck.NVME1] == real.CheckState(check=real.WatchCheck.NVME1)


def test_repeat_is_timed_on_the_monotonic_clock() -> None:
    state = real.WatchState()
    times = [BASE_NS + n * MINUTE for n in (1, 2, 3)]
    for now in times:
        state, alerts = real.watch_step(state, _observation(real, healthz=False), now)
    # A late observation 15 minutes after the CRITICAL repeats it even if minutes were skipped.
    state, alerts = real.watch_step(
        state, _observation(real, healthz=False), times[-1] + 15 * MINUTE - 1
    )
    assert alerts == ()
    state, alerts = real.watch_step(
        state, _observation(real, healthz=False), times[-1] + 15 * MINUTE
    )
    assert [a.kind for a in alerts] == [real.AlertKind.CRITICAL]


def test_late_observation_after_the_first_hour_uses_the_six_hour_cadence() -> None:
    state = real.WatchState()
    sent: list[int] = []
    # Every minute up to 48, then the minutes 49-63 are not observed; the next is at minute 64.
    for minute in [*range(1, 49), 64, 48 + 6 * 60 - 1, 48 + 6 * 60]:
        now = BASE_NS + minute * MINUTE
        state, alerts = real.watch_step(state, _observation(real, ups=False), now)
        if alerts:
            (alert,) = alerts
            assert (alert.kind, alert.check, alert.at_ns) == (
                real.AlertKind.CRITICAL,
                real.WatchCheck.UPS,
                now,
            )
            sent.append(minute)
    # Minute 64 is 61 minutes after the first CRITICAL: the 15-minute repeat no longer applies, and
    # the next CRITICAL is 6 h after the last one (minute 48), not 15 minutes after it.
    assert sent == [3, 18, 33, 48, 48 + 6 * 60]
    assert {row.check: row for row in state.checks}[real.WatchCheck.UPS] == real.CheckState(
        check=real.WatchCheck.UPS,
        bad_minutes=51,  # the streak counts observations: 48 + minutes 64, 407 and 408
        first_critical_ns=BASE_NS + 3 * MINUTE,
        last_critical_ns=BASE_NS + (48 + 6 * 60) * MINUTE,
    )


def test_recovery_ends_the_incident_and_a_new_one_has_its_own_first_hour() -> None:
    assert _run(real, "B" * 70 + "G" + "B" * 20) == [
        *_FIRST_HOUR,
        (71, "RECOVERED", 70),
        (74, "CRITICAL", 3),
        (89, "CRITICAL", 18),
    ]


# --- backup reminder ------------------------------------------------------------------------------


def test_no_reminder_without_a_vault() -> None:
    assert (
        real.backup_reminder(
            vault_created_utc_s=None,
            last_export_utc_s=None,
            last_reminder_utc_s=None,
            now_utc_s=T0 + 1000 * DAY,
        )
        is None
    )


def test_never_exported_vault_ages_from_creation() -> None:
    def remind(now: int) -> Any:
        return real.backup_reminder(
            vault_created_utc_s=T0, last_export_utc_s=None, last_reminder_utc_s=None, now_utc_s=now
        )

    assert remind(T0 + 7 * DAY) is None
    assert remind(T0 + 7 * DAY + 1) == real.BackupReminder(
        export_age_s=7 * DAY + 1, never_exported=True
    )


def test_fresh_export_after_reminder_silences_it() -> None:
    assert (
        real.backup_reminder(
            vault_created_utc_s=T0 - 100 * DAY,
            last_export_utc_s=T0 + 8 * DAY,
            last_reminder_utc_s=T0,
            now_utc_s=T0 + 9 * DAY,
        )
        is None
    )


# --- refusals -------------------------------------------------------------------------------------

_BAD_TIMES: Final = (True, 1.0, "1", -1)


@pytest.mark.parametrize("bad", _BAD_TIMES)
def test_non_native_times_are_refused(bad: Any) -> None:
    builders: tuple[Callable[[], object], ...] = (
        lambda: real.watch_step(real.WatchState(), _observation(real), bad),
        lambda: real.WatchState(last_now_ns=bad),
        lambda: real.backup_reminder(
            vault_created_utc_s=bad, last_export_utc_s=None, last_reminder_utc_s=None, now_utc_s=T0
        ),
        lambda: real.backup_reminder(
            vault_created_utc_s=T0, last_export_utc_s=bad, last_reminder_utc_s=None, now_utc_s=T0
        ),
        lambda: real.backup_reminder(
            vault_created_utc_s=T0, last_export_utc_s=None, last_reminder_utc_s=bad, now_utc_s=T0
        ),
        lambda: real.backup_reminder(
            vault_created_utc_s=0, last_export_utc_s=None, last_reminder_utc_s=None, now_utc_s=bad
        ),
        lambda: real.rotation_status(rotated_utc_s=bad, last_export_utc_s=None, now_utc_s=T0),
        lambda: real.rotation_status(rotated_utc_s=0, last_export_utc_s=bad, now_utc_s=T0),
        lambda: real.rotation_status(rotated_utc_s=0, last_export_utc_s=None, now_utc_s=bad),
    )
    for build in builders:
        with pytest.raises(ValueError, match=r"non-negative native integer$"):
            build()


def test_watch_time_must_advance() -> None:
    state, _ = real.watch_step(real.WatchState(), _observation(real), BASE_NS)
    for now in (BASE_NS, BASE_NS - 1):
        with pytest.raises(ValueError, match=r"^time went backwards"):
            real.watch_step(state, _observation(real), now)


def test_backwards_utc_time_is_refused() -> None:
    refused: tuple[Callable[[], object], ...] = (
        lambda: real.backup_reminder(
            vault_created_utc_s=T0 + 1,
            last_export_utc_s=None,
            last_reminder_utc_s=None,
            now_utc_s=T0,
        ),
        lambda: real.backup_reminder(
            vault_created_utc_s=0, last_export_utc_s=T0 + 1, last_reminder_utc_s=None, now_utc_s=T0
        ),
        lambda: real.backup_reminder(
            vault_created_utc_s=0, last_export_utc_s=None, last_reminder_utc_s=T0 + 1, now_utc_s=T0
        ),
        lambda: real.rotation_status(rotated_utc_s=T0 + 1, last_export_utc_s=None, now_utc_s=T0),
        lambda: real.rotation_status(rotated_utc_s=0, last_export_utc_s=T0 + 1, now_utc_s=T0),
    )
    for build in refused:
        with pytest.raises(ValueError, match=r"^time went backwards"):
            build()


def test_export_or_reminder_without_vault_is_refused() -> None:
    for exported, reminded in ((T0, None), (None, T0)):
        with pytest.raises(ValueError, match=r"without a vault"):
            real.backup_reminder(
                vault_created_utc_s=None,
                last_export_utc_s=exported,
                last_reminder_utc_s=reminded,
                now_utc_s=T0,
            )


@pytest.mark.parametrize("bad", [1, 0, None, "True"])
def test_observation_needs_native_bools(bad: Any) -> None:
    for field in _ALL_GOOD:
        with pytest.raises(TypeError, match=r" must be a native bool$"):
            real.WatchObservation(**{**_ALL_GOOD, field: bad})


def test_type_and_invariant_refusals() -> None:
    with pytest.raises(TypeError, match=r"^state must be a WatchState$"):
        real.watch_step(None, _observation(real), BASE_NS)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match=r"^observation must be a WatchObservation$"):
        real.watch_step(real.WatchState(), _ALL_GOOD, BASE_NS)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match=r"^check must be a WatchCheck$"):
        _observation(real).good("HEALTHZ")
    with pytest.raises(ValueError, match=r"one row per WatchCheck"):
        real.WatchState(checks=real.WatchState().checks[:-1])
    with pytest.raises(ValueError, match=r"one row per WatchCheck"):
        real.WatchState(checks=tuple(reversed(real.WatchState().checks)))
    with pytest.raises(TypeError, match=r"^checks must be a tuple$"):
        real.WatchState(checks=list(real.WatchState().checks))  # type: ignore[arg-type]
    with pytest.raises(ValueError, match=r"only after the bad-minute threshold"):
        real.CheckState(
            check=real.WatchCheck.UPS,
            bad_minutes=2,
            first_critical_ns=BASE_NS,
            last_critical_ns=BASE_NS,
        )
    half_set: tuple[tuple[int | None, int | None], ...] = ((BASE_NS, None), (None, BASE_NS))
    for first, last in half_set:
        with pytest.raises(ValueError, match=r"^first_critical_ns and last_critical_ns are set"):
            real.CheckState(
                check=real.WatchCheck.UPS,
                bad_minutes=3,
                first_critical_ns=first,
                last_critical_ns=last,
            )
    with pytest.raises(ValueError, match=r"^the first CRITICAL cannot be after the last one$"):
        real.CheckState(
            check=real.WatchCheck.UPS,
            bad_minutes=3,
            first_critical_ns=BASE_NS + 1,
            last_critical_ns=BASE_NS,
        )
    for bad in (-1, True):
        with pytest.raises(ValueError, match=r"^first_critical_ns must be a non-negative"):
            real.CheckState(
                check=real.WatchCheck.UPS,
                bad_minutes=3,
                first_critical_ns=bad,
                last_critical_ns=BASE_NS,
            )
    rows = tuple(
        real.CheckState(
            check=c, bad_minutes=3, first_critical_ns=BASE_NS, last_critical_ns=BASE_NS + 1
        )
        for c in real.WatchCheck
    )
    with pytest.raises(ValueError, match=r"after the last observation"):
        real.WatchState(checks=rows, last_now_ns=BASE_NS)
    with pytest.raises(ValueError, match=r"at least the bad-minute threshold"):
        real.WatchAlert(
            kind=real.AlertKind.CRITICAL, check=real.WatchCheck.UPS, at_ns=0, bad_minutes=2
        )
    with pytest.raises(ValueError, match=r"older than the maximum age"):
        real.BackupReminder(export_age_s=7 * DAY, never_exported=False)
    with pytest.raises(ValueError, match=r"never removable before a fresh export"):
        real.RotationStatus(export_required=True, old_key=real.OldKeyDisposition.REMOVABLE)
    with pytest.raises(TypeError, match=r"OldKeyDisposition"):
        real.RotationStatus(export_required=False, old_key="KEEP")  # type: ignore[arg-type]


# --- mutants: one rule changed, its control must go RED -------------------------------------------

# (name, the exact source edits (old, new) applied in order, control, how the control goes RED)
_MUTANTS: Final[
    tuple[tuple[str, tuple[tuple[str, str], ...], Callable[[Any], None], type[BaseException]], ...]
] = (
    (
        "> 3 instead of >= 3",
        (
            (
                "        if not streak >= CRITICAL_AFTER_BAD_MINUTES:\n",
                "        if not streak > CRITICAL_AFTER_BAD_MINUTES:\n",
            ),
        ),
        control_critical_at_three,
        AssertionError,
    ),
    (
        "threshold 2",
        (("CRITICAL_AFTER_BAD_MINUTES: Final = 3\n", "CRITICAL_AFTER_BAD_MINUTES: Final = 2\n"),),
        control_two_bad_minutes_are_silent,
        AssertionError,
    ),
    (
        "repeat every 14 instead of 15 minutes",
        (("REPEAT_EVERY_MINUTES: Final = 15\n", "REPEAT_EVERY_MINUTES: Final = 14\n"),),
        control_no_repeat_at_seventeen,
        AssertionError,
    ),
    (
        "repeat > instead of >=",
        (
            (
                "        return now_ns - last_ns >= REPEAT_EVERY_NS\n",
                "        return now_ns - last_ns > REPEAT_EVERY_NS\n",
            ),
        ),
        control_repeat_at_eighteen,
        AssertionError,
    ),
    (
        "first hour < instead of <= (no repeat at minute 63)",
        (
            (
                "    if now_ns - first_ns <= FIRST_HOUR_NS:\n",
                "    if now_ns - first_ns < FIRST_HOUR_NS:\n",
            ),
        ),
        control_repeats_through_the_first_hour,
        AssertionError,
    ),
    (
        "first hour measured from monotonic zero instead of the first CRITICAL",
        (("        first = now_ns\n", "        first = 0\n"),),
        control_repeats_through_the_first_hour,
        AssertionError,
    ),
    (
        "15-minute repeats forever (no 6 h cadence after the first hour)",
        (
            (
                "    return now_ns - last_ns >= LATER_REPEAT_EVERY_NS\n",
                "    return now_ns - last_ns >= REPEAT_EVERY_NS\n",
            ),
        ),
        control_no_repeat_after_the_first_hour,
        AssertionError,
    ),
    (
        "the first CRITICAL renewed on every repeat (the first hour never ends)",
        (
            (
                "first_critical_ns=first, last_critical_ns=now_ns\n",
                "first_critical_ns=now_ns, last_critical_ns=now_ns\n",
            ),
        ),
        control_no_repeat_after_the_first_hour,
        AssertionError,
    ),
    (
        "6 h timed from the first CRITICAL instead of the last",
        (
            (
                "    return now_ns - last_ns >= LATER_REPEAT_EVERY_NS\n",
                "    return now_ns - first_ns >= LATER_REPEAT_EVERY_NS\n",
            ),
        ),
        control_no_repeat_after_the_first_hour,
        AssertionError,
    ),
    (
        "later repeat every 5 h instead of 6 h",
        (
            (
                "LATER_REPEAT_EVERY_MINUTES: Final = 6 * 60\n",
                "LATER_REPEAT_EVERY_MINUTES: Final = 5 * 60\n",
            ),
        ),
        control_no_repeat_after_the_first_hour,
        AssertionError,
    ),
    (
        "6 h repeat > instead of >=",
        (
            (
                "    return now_ns - last_ns >= LATER_REPEAT_EVERY_NS\n",
                "    return now_ns - last_ns > LATER_REPEAT_EVERY_NS\n",
            ),
        ),
        control_six_hours_after_the_first_hour,
        AssertionError,
    ),
    (
        "RECOVERED without a prior CRITICAL",
        (("        if row.last_critical_ns is not None:\n", "        if True:\n"),),
        control_recovered_only_after_critical,
        ValueError,  # the RECOVERED intent of a 0/1-minute streak is refused by WatchAlert
    ),
    (
        "RECOVERED without a prior CRITICAL (alert invariant removed too)",
        (
            ("        if row.last_critical_ns is not None:\n", "        if True:\n"),
            (
                '        if _time(self.bad_minutes, "bad_minutes") < CRITICAL_AFTER_BAD_MINUTES:\n',
                "        if False:\n",
            ),
        ),
        control_recovered_only_after_critical,
        AssertionError,
    ),
    (
        "export age >= instead of > (7 days)",
        (("    if not age > EXPORT_MAX_AGE_S:\n", "    if not age >= EXPORT_MAX_AGE_S:\n"),),
        control_export_age_boundary,
        ValueError,  # the 7-day-old reminder is refused by BackupReminder
    ),
    (
        "export age >= instead of > (reminder invariant moved too)",
        (
            ("    if not age > EXPORT_MAX_AGE_S:\n", "    if not age >= EXPORT_MAX_AGE_S:\n"),
            (
                '        if _time(self.export_age_s, "export_age_s") <= EXPORT_MAX_AGE_S:\n',
                '        if _time(self.export_age_s, "export_age_s") < EXPORT_MAX_AGE_S:\n',
            ),
        ),
        control_export_age_boundary,
        AssertionError,
    ),
    (
        "reminder interval > instead of >= (7 days)",
        (
            (
                "    if reminded is not None and not now - reminded >= REMINDER_INTERVAL_S:\n",
                "    if reminded is not None and not now - reminded > REMINDER_INTERVAL_S:\n",
            ),
        ),
        control_reminder_interval_boundary,
        AssertionError,
    ),
    (
        "old key removable before the fresh export",
        (
            (
                "    removable = fresh_export and retention_over\n",
                "    removable = retention_over\n",
            ),
        ),
        control_old_key_needs_fresh_export,
        ValueError,  # RotationStatus refuses REMOVABLE while the export is owed
    ),
    (
        "old key removable before the fresh export (RotationStatus invariant removed too)",
        (
            (
                "    removable = fresh_export and retention_over\n",
                "    removable = retention_over\n",
            ),
            (
                "if self.export_required and self.old_key is OldKeyDisposition.REMOVABLE:\n",
                "if False:\n",
            ),
        ),
        control_old_key_needs_fresh_export,
        AssertionError,  # export_required stays True; only old_key=REMOVABLE differs from KEEP
    ),
    (
        "export at the rotation second counts as fresh",
        (
            (
                "    fresh_export = exported is not None and exported > rotated\n",
                "    fresh_export = exported is not None and exported >= rotated\n",
            ),
        ),
        control_old_key_needs_fresh_export,
        AssertionError,
    ),
    (
        "old key retention > instead of >=",
        (
            (
                "    retention_over = now - rotated >= OLD_KEY_RETENTION_S\n",
                "    retention_over = now - rotated > OLD_KEY_RETENTION_S\n",
            ),
        ),
        control_old_key_kept_thirty_days,
        AssertionError,
    ),
)


def _mutant(*edits: tuple[str, str]) -> ModuleType:
    """Compile the module source with ``edits`` applied, each to exactly one occurrence."""
    source = _SOURCE.read_text(encoding="utf-8")
    for old, new in edits:
        assert source.count(old) == 1, old
        source = source.replace(old, new)
    module = ModuleType("ops_alerts_mutant")
    code = compile(source, str(_SOURCE), "exec")
    exec(code, module.__dict__)  # noqa: S102 - the in-memory mutant
    return module


@pytest.mark.parametrize(
    ("edits", "control", "red"),
    [row[1:] for row in _MUTANTS],
    ids=[row[0] for row in _MUTANTS],
)
def test_mutant_turns_its_control_red(
    edits: tuple[tuple[str, str], ...],
    control: Callable[[Any], None],
    red: type[BaseException],
) -> None:
    assert edits
    assert all(old != new for old, new in edits)
    control(real)
    # Built outside pytest.raises: a missing anchor is an AssertionError of the rig, never a RED.
    mutant = _mutant(*edits)
    with pytest.raises(red):
        control(mutant)


def test_unmutated_copy_passes_every_control() -> None:
    """The mutant loader itself changes nothing: an identical copy is GREEN on every control."""
    copy = _mutant(("def watch_step(", "def watch_step("))
    assert copy is not real
    for control in _CONTROLS:
        control(copy)


# --- constants, closed sets and purity ------------------------------------------------------------


def test_plan_constants() -> None:
    assert real.CRITICAL_AFTER_BAD_MINUTES == 3
    assert real.REPEAT_EVERY_MINUTES == 15
    assert real.REPEAT_EVERY_NS == 15 * MINUTE
    assert real.FIRST_HOUR_MINUTES == 60
    assert real.FIRST_HOUR_NS == 60 * MINUTE
    assert real.LATER_REPEAT_EVERY_MINUTES == 6 * 60
    assert real.LATER_REPEAT_EVERY_NS == 6 * 60 * MINUTE
    assert real.EXPORT_MAX_AGE_S == 7 * DAY
    assert real.REMINDER_INTERVAL_S == 7 * DAY
    assert real.OLD_KEY_RETENTION_S == 30 * DAY


def test_closed_sets() -> None:
    assert [m.value for m in real.WatchCheck] == [
        "NVME1",
        "CONTAINER_RUNNING",
        "HEALTHZ",
        "BRAIN_RUNNING",
        "UPS",
        "SBOX_HEALTHY",
    ]
    assert [m.value for m in real.AlertKind] == ["CRITICAL", "RECOVERED"]
    assert [m.value for m in real.OldKeyDisposition] == ["KEEP", "REMOVABLE"]
    assert {c.value.lower() for c in real.WatchCheck} == set(_ALL_GOOD)


def test_intents_are_frozen() -> None:
    _, alerts = real.watch_step(real.WatchState(), _observation(real), BASE_NS)
    assert alerts == ()
    reminder = real.BackupReminder(export_age_s=8 * DAY, never_exported=True)
    with pytest.raises(AttributeError):
        reminder.export_age_s = 0  # type: ignore[misc]


def test_ops_alerts_is_pure() -> None:
    tree = ast.parse(_SOURCE.read_bytes(), filename=str(_SOURCE))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".", 1)[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".", 1)[0])
    assert imported == {"dataclasses", "enum", "typing"}
    names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    assert not names & {"open", "time", "datetime", "print", "input", "smtplib"}
