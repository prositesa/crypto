"""Pure ops alert policy (Phase 20, P17 plan FN32 and FN33): watch escalation, backup reminders.

Three questions, each answered from caller-supplied facts and integers only:

1. Watch escalation, the reference oracle of ``watch.rsc`` (FN33, checked every minute): FN33's
   five checks (nvme1, trader-vps running, /healthz, brain running, UPS) plus P17 AMENDMENT 3
   FN33's sixth, trader-sbox running and healthy ("CRITICAL with the same 3-minute and 15-minute
   repeat rules"). A check that is bad for ``CRITICAL_AFTER_BAD_MINUTES`` consecutive observations
   emits CRITICAL, the first of an incident. While it stays bad the CRITICAL repeats on the
   cadence of P17 AMENDMENT 3 FN33 ("CRITICAL repeats every 15 min for the first hour, then every
   6 h"; the user's 2026-10-15 rule "Urgent items are re-sent until the condition clears (at most
   every 6 hours)"): every ``REPEAT_EVERY_MINUTES`` minutes while the observation is within
   ``FIRST_HOUR_MINUTES`` of the incident's first CRITICAL, then every
   ``LATER_REPEAT_EVERY_MINUTES`` minutes. The first good observation after a CRITICAL emits
   exactly one RECOVERED and ends the incident. A bad streak shorter than the threshold emits
   nothing, not even when it recovers. ``watch_step`` is the step function
   (state, observation, now) -> (state, alerts).
2. Backup export reminder (FN32): a weekly e-mail reminder when the last export is older than
   ``EXPORT_MAX_AGE_S``; at most one reminder per ``REMINDER_INTERVAL_S``; nothing when there was
   never a vault.
3. Vault rotation (FN32): after ``vault rotate`` a fresh export is required; the old key is kept
   ``OLD_KEY_RETENTION_S`` and is removable only once that time has passed AND a fresh export
   exists.

Items 2 and 3 (``backup_reminder``, whose intent reads "export the vault", and
``rotation_status``) were written from FN32 :1556-1558 before its P17 AMENDMENT 3 FN32 bullet
(:1942) was checked. Who owns them now is open owner question Q3 below. No sbox consumer may use
them (AR-SB-01), and no consumer is wired to them before the answer.

(Q3) Who owns the export reminders after P17 AMENDMENT 3? The vault travels only in sbox's sealed
export (P17 :1942, si-design :370). ``trader-vault``, rotate included, runs in trader-sbox
(si-design :376, :428), and the sender is sbox (P17 :1934). AR-SB-01
(tests/architecture/rules/contracts.py:416-426) forbids ``trader_safebox`` from importing
``trader_domain``. So who owns the reminder for the sbox export and the export owed after a vault
rotate (FN32 :1556-1558)? Does core keep a weekly reminder for the `.tbk1` alone, and what is its
never-exported anchor?

Decided boundaries (documented here, pinned by tests/unit/domain/test_ops_alerts.py):

- "older than 7 days" is STRICT: an export exactly 7 days old is not stale yet (``age > 7 d``).
  A vault that was never exported ages from its creation.
- "one reminder per 7 days" is INCLUSIVE: the next reminder may go exactly 7 days after the last
  one (``since >= 7 d``).
- A fresh export is one taken strictly after the rotation (an export of the same second may be the
  old key's); the old key becomes removable at exactly 30 days (``elapsed >= 30 d``).
- The watch streak counts observations: the caller observes once per minute, so the n-th bad
  observation is the n-th bad minute. Every repeat is timed on the caller's monotonic clock from
  the previous CRITICAL of that check: ``now - last >= 15 min`` while ``now - first <= 60 min``
  (the first hour is INCLUSIVE, so a CRITICAL first sent at minute 3 repeats at minutes 18, 33,
  48 and 63), otherwise ``now - last >= 6 h`` (the next one at minute 63 + 360 = 423). An
  observation that arrives after the first hour uses the 6 h cadence even when a 15-minute repeat
  was skipped. A RECOVERED ends the incident; the next CRITICAL of that check opens a new first
  hour.

This module does no I/O, sends no mail and reads no clock (AR-SB-03 forbids smtplib outside the
safe box): it returns typed intents that a caller turns into e-mail. Watch times are nanoseconds of
ONE monotonic clock (the caller's); backup and rotation times are UTC epoch seconds. Every time is a
non-negative native integer and a time before an earlier recorded one is refused with an
exception, never answered.

Not modelled here (left to a later slice; OPEN follow-up, see the lane's work board):

- trader-workshop's once-a-day WARN (P17 AMENDMENT 3 FN33; no threshold or recovery rule is
  stated);
- alert.rsc's mailbox-wide cap "at most 48 a day" (P17 AMENDMENT 3 FN33, from the sender
  mailbox's Gmail limit). It counts every mail of the shared sender mailbox, so it belongs to the
  sender (alert.rsc), not to one check's incident. The per-incident cadence above bounds one check
  to 8 CRITICALs in its first 24 h (minutes 3, 18, 33, 48, 63, 423, 783 and 1143).

Mapping RouterOS flags to good/bad, including P17-19's transitional flags that read as "not yet",
is the caller's.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import Final

NS_PER_S: Final = 1_000_000_000
SECONDS_PER_MINUTE: Final = 60
SECONDS_PER_DAY: Final = 86_400
NS_PER_MINUTE: Final = SECONDS_PER_MINUTE * NS_PER_S

CRITICAL_AFTER_BAD_MINUTES: Final = 3
"""FN33: CRITICAL after 3 bad minutes."""
REPEAT_EVERY_MINUTES: Final = 15
"""P17 AMENDMENT 3 FN33: the CRITICAL repeats every 15 minutes during the incident's first hour."""
REPEAT_EVERY_NS: Final = REPEAT_EVERY_MINUTES * NS_PER_MINUTE
FIRST_HOUR_MINUTES: Final = 60
"""P17 AMENDMENT 3 FN33: the 15-minute cadence holds while ``now - first CRITICAL <= 60 min``."""
FIRST_HOUR_NS: Final = FIRST_HOUR_MINUTES * NS_PER_MINUTE
LATER_REPEAT_EVERY_MINUTES: Final = 6 * 60
"""P17 AMENDMENT 3 FN33 and the user's 2026-10-15 rule: after the first hour, every 6 hours."""
LATER_REPEAT_EVERY_NS: Final = LATER_REPEAT_EVERY_MINUTES * NS_PER_MINUTE

EXPORT_MAX_AGE_S: Final = 7 * SECONDS_PER_DAY
"""FN32: a reminder when the last export is older than 7 days."""
REMINDER_INTERVAL_S: Final = 7 * SECONDS_PER_DAY
"""FN32: the reminder is weekly, at most one per 7 days."""
OLD_KEY_RETENTION_S: Final = 30 * SECONDS_PER_DAY
"""FN32: after vault rotate the old key is kept 30 days."""


class WatchCheck(StrEnum):
    """The watch checks in plan order: FN33's five, then AMENDMENT 3's trader-sbox check.

    Each member's lowercased value is its ``WatchObservation`` field; alerts of one step follow
    this order."""

    NVME1 = "NVME1"
    CONTAINER_RUNNING = "CONTAINER_RUNNING"  # trader-vps is running
    HEALTHZ = "HEALTHZ"
    BRAIN_RUNNING = "BRAIN_RUNNING"
    UPS = "UPS"
    SBOX_HEALTHY = "SBOX_HEALTHY"  # trader-sbox is running and healthy (P17 AMENDMENT 3 FN33)


class AlertKind(StrEnum):
    """The closed set of watch alert kinds."""

    CRITICAL = "CRITICAL"
    RECOVERED = "RECOVERED"


class OldKeyDisposition(StrEnum):
    KEEP = "KEEP"
    REMOVABLE = "REMOVABLE"


def _bool(value: object, what: str) -> bool:
    if type(value) is not bool:
        raise TypeError(f"{what} must be a native bool")
    return value


def _time(value: object, what: str) -> int:
    if type(value) is not int or value < 0:
        raise ValueError(f"{what} must be a non-negative native integer")
    return value


def _optional_time(value: object, what: str) -> int | None:
    return None if value is None else _time(value, what)


def _not_before(now: int, earlier: int | None, what: str) -> None:
    if earlier is not None and now < earlier:
        raise ValueError(f"time went backwards: now is before {what}")


# --- 1. watch escalation --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class WatchObservation:
    """One minute's results; True means the check is good."""

    nvme1: bool
    container_running: bool
    healthz: bool
    brain_running: bool
    ups: bool
    sbox_healthy: bool

    def __post_init__(self) -> None:
        for check in WatchCheck:
            _bool(getattr(self, check.value.lower()), check.value.lower())

    def good(self, check: WatchCheck) -> bool:
        if type(check) is not WatchCheck:
            raise TypeError("check must be a WatchCheck")
        result: bool = getattr(self, check.value.lower())
        return result


@dataclass(frozen=True, slots=True, kw_only=True)
class CheckState:
    """One check's streak. While the check is in CRITICAL, ``first_critical_ns`` is the incident's
    first CRITICAL and ``last_critical_ns`` its latest one; both are None otherwise."""

    check: WatchCheck
    bad_minutes: int = 0
    first_critical_ns: int | None = None
    last_critical_ns: int | None = None

    def __post_init__(self) -> None:
        if type(self.check) is not WatchCheck:
            raise TypeError("check must be a WatchCheck")
        _time(self.bad_minutes, "bad_minutes")
        first = _optional_time(self.first_critical_ns, "first_critical_ns")
        last = _optional_time(self.last_critical_ns, "last_critical_ns")
        if first is None or last is None:
            if first is not None or last is not None:
                raise ValueError("first_critical_ns and last_critical_ns are set together")
            return
        if first > last:
            raise ValueError("the first CRITICAL cannot be after the last one")
        if self.bad_minutes < CRITICAL_AFTER_BAD_MINUTES:
            raise ValueError("a check is CRITICAL only after the bad-minute threshold")


@dataclass(frozen=True, slots=True, kw_only=True)
class WatchState:
    checks: tuple[CheckState, ...] = tuple(CheckState(check=check) for check in WatchCheck)
    last_now_ns: int | None = None

    def __post_init__(self) -> None:
        if type(self.checks) is not tuple:
            raise TypeError("checks must be a tuple")
        for row in self.checks:
            if type(row) is not CheckState:
                raise TypeError("checks must contain only CheckState rows")
        if tuple(row.check for row in self.checks) != tuple(WatchCheck):
            raise ValueError("checks must hold one row per WatchCheck, in WatchCheck order")
        _optional_time(self.last_now_ns, "last_now_ns")
        for row in self.checks:
            if row.last_critical_ns is not None and (
                self.last_now_ns is None or row.last_critical_ns > self.last_now_ns
            ):
                raise ValueError("last_critical_ns cannot be after the last observation")


@dataclass(frozen=True, slots=True, kw_only=True)
class WatchAlert:
    """An e-mail intent: ``bad_minutes`` is the streak length at the alert."""

    kind: AlertKind
    check: WatchCheck
    at_ns: int
    bad_minutes: int

    def __post_init__(self) -> None:
        if type(self.kind) is not AlertKind:
            raise TypeError("kind must be an AlertKind")
        if type(self.check) is not WatchCheck:
            raise TypeError("check must be a WatchCheck")
        _time(self.at_ns, "at_ns")
        if _time(self.bad_minutes, "bad_minutes") < CRITICAL_AFTER_BAD_MINUTES:
            raise ValueError("an alert needs at least the bad-minute threshold")


def _repeat_due(first_ns: int, last_ns: int, now_ns: int) -> bool:
    """P17 AMENDMENT 3 FN33: every 15 min within the incident's first hour, then every 6 h."""
    if now_ns - first_ns <= FIRST_HOUR_NS:
        return now_ns - last_ns >= REPEAT_EVERY_NS
    return now_ns - last_ns >= LATER_REPEAT_EVERY_NS


def _step_check(
    row: CheckState, now_ns: int, *, good: bool
) -> tuple[CheckState, WatchAlert | None]:
    if good:
        recovered = None
        if row.last_critical_ns is not None:
            recovered = WatchAlert(
                kind=AlertKind.RECOVERED, check=row.check, at_ns=now_ns, bad_minutes=row.bad_minutes
            )
        return CheckState(check=row.check), recovered
    streak = row.bad_minutes + 1
    first = row.first_critical_ns
    last = row.last_critical_ns
    if first is None or last is None:
        if not streak >= CRITICAL_AFTER_BAD_MINUTES:
            return CheckState(check=row.check, bad_minutes=streak), None
        first = now_ns
    elif not _repeat_due(first, last, now_ns):
        silent = CheckState(
            check=row.check, bad_minutes=streak, first_critical_ns=first, last_critical_ns=last
        )
        return silent, None
    alert = WatchAlert(kind=AlertKind.CRITICAL, check=row.check, at_ns=now_ns, bad_minutes=streak)
    sent = CheckState(
        check=row.check, bad_minutes=streak, first_critical_ns=first, last_critical_ns=now_ns
    )
    return sent, alert


def watch_step(
    state: WatchState, observation: WatchObservation, now_ns: int
) -> tuple[WatchState, tuple[WatchAlert, ...]]:
    """Advance every check by one observation at ``now_ns``; return the new state and its alerts."""
    if type(state) is not WatchState:
        raise TypeError("state must be a WatchState")
    if type(observation) is not WatchObservation:
        raise TypeError("observation must be a WatchObservation")
    now = _time(now_ns, "now_ns")
    if state.last_now_ns is not None and now <= state.last_now_ns:
        raise ValueError("time went backwards: now_ns must advance past the last observation")
    rows: list[CheckState] = []
    alerts: list[WatchAlert] = []
    for row in state.checks:
        new_row, alert = _step_check(row, now, good=observation.good(row.check))
        rows.append(new_row)
        if alert is not None:
            alerts.append(alert)
    return WatchState(checks=tuple(rows), last_now_ns=now), tuple(alerts)


# --- 2. backup export reminder --------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class BackupReminder:
    """Intent: export the vault (``export_age_s`` counts from creation if never exported).

    Written from FN32 :1556 before P17 AMENDMENT 3 FN32 (:1942) was checked; its owner is open
    question Q3 in the module docstring.
    """

    export_age_s: int
    never_exported: bool

    def __post_init__(self) -> None:
        if _time(self.export_age_s, "export_age_s") <= EXPORT_MAX_AGE_S:
            raise ValueError("a reminder needs an export older than the maximum age")
        _bool(self.never_exported, "never_exported")


def backup_reminder(
    *,
    vault_created_utc_s: int | None,
    last_export_utc_s: int | None,
    last_reminder_utc_s: int | None,
    now_utc_s: int,
) -> BackupReminder | None:
    """The weekly export reminder due at ``now_utc_s``, or None.

    Written from FN32 :1556 before P17 AMENDMENT 3 FN32 (:1942) was checked; its owner and its
    never-exported anchor are open question Q3 in the module docstring.
    """
    created = _optional_time(vault_created_utc_s, "vault_created_utc_s")
    exported = _optional_time(last_export_utc_s, "last_export_utc_s")
    reminded = _optional_time(last_reminder_utc_s, "last_reminder_utc_s")
    now = _time(now_utc_s, "now_utc_s")
    if created is None and (exported is not None or reminded is not None):
        raise ValueError("an export or reminder without a vault is inconsistent")
    _not_before(now, created, "the vault creation")
    _not_before(now, exported, "the last export")
    _not_before(now, reminded, "the last reminder")
    if created is None:
        return None
    age = now - (created if exported is None else exported)
    if not age > EXPORT_MAX_AGE_S:
        return None
    if reminded is not None and not now - reminded >= REMINDER_INTERVAL_S:
        return None
    return BackupReminder(export_age_s=age, never_exported=exported is None)


# --- 3. vault rotation ----------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class RotationStatus:
    """After ``vault rotate``: whether an export is still owed and what to do with the old key.

    Written from FN32 :1558 before P17 AMENDMENT 3 FN32 (:1942) was checked; its owner is open
    question Q3 in the module docstring.
    """

    export_required: bool
    old_key: OldKeyDisposition

    def __post_init__(self) -> None:
        _bool(self.export_required, "export_required")
        if type(self.old_key) is not OldKeyDisposition:
            raise TypeError("old_key must be an OldKeyDisposition")
        if self.export_required and self.old_key is OldKeyDisposition.REMOVABLE:
            raise ValueError("the old key is never removable before a fresh export")


def rotation_status(
    *, rotated_utc_s: int, last_export_utc_s: int | None, now_utc_s: int
) -> RotationStatus:
    """What the rotation still owes at ``now_utc_s``.

    Written from FN32 :1558 before P17 AMENDMENT 3 FN32 (:1942) was checked; its owner is open
    question Q3 in the module docstring.
    """
    rotated = _time(rotated_utc_s, "rotated_utc_s")
    exported = _optional_time(last_export_utc_s, "last_export_utc_s")
    now = _time(now_utc_s, "now_utc_s")
    _not_before(now, rotated, "the rotation")
    _not_before(now, exported, "the last export")
    fresh_export = exported is not None and exported > rotated
    retention_over = now - rotated >= OLD_KEY_RETENTION_S
    removable = fresh_export and retention_over
    return RotationStatus(
        export_required=not fresh_export,
        old_key=OldKeyDisposition.REMOVABLE if removable else OldKeyDisposition.KEEP,
    )
