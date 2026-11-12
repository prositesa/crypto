"""Pure composition of the outcome after a restart or an UPDATE_HOLD (Phase 19 FN25 S12/S14, C9).

Owner document: .cache/p17-design/PLAN.md task FN25 (S12 OutageRecord and its recovery-done
e-mail, S14 resume or WAITING_FOR_YOU with an urgent e-mail every 6 h, UPDATE_HOLD leaves through
the same predicate), section 3 C1 (the resume predicate and his notice), C9 (updates while LIVE),
FN12 (events and classes) and HX3 (UPDATE_HOLD abused to resume after a HUMAN-only stop).

This module decides nothing new. It combines what the L0 models already decided and edits none:

- ``resume_model.evaluate_resume``: the C1 predicate, supplied as its ``ResumeDecision``;
- ``release_model.resume_path``: how the FN31 activation lets entries come back while LIVE is in
  UPDATE_HOLD, read from the supplied ``ReleaseProgress`` and never restated here;
- ``resume_model.next_urgent_reminder``: the S14 schedule (first at once, then every 6 h; a clock
  that went back is refused);
- ``notify_model``: ``EventKind``, ``rule_for`` (urgency), ``delivery_key`` and ``sanitize_fields``.

Every input of ``compose_resume_outcome`` is a required keyword; no default can waive a fact. A
restart without a previous alive record is the explicit ``RESTART_UNKNOWN`` marker, never an
invented outage, and ``None`` is never read as that marker.

The outcome state:

- the hold path WAIT gives UPDATE_HOLD: nothing resumes while the release gates run, even when the
  predicate holds, and no urgent intent is produced;
- the hold path HUMAN (STUCK_SAFE, or a HUMAN-only stop recorded during the activation) gives
  WAITING_FOR_YOU with the HUMAN reason ``UPDATE_HOLD_HUMAN`` and never LIVE_RESUMED, even when the
  predicate holds (HX3);
- the hold path PREDICATE, or no hold at all, follows the decision: allowed gives LIVE_RESUMED,
  otherwise WAITING_FOR_YOU.

The notify intents (closed ``NotifyIntent`` rows; urgency is read through ``rule_for``):

- RECOVERY_DONE once per outage, when an OutageRecord has ``recovered_ms``: its key and its fields
  depend on the record only (the outage identity ``outage-<start_ms>-<end_ms>`` of its window);
- AUTOMATIC_RESUME on LIVE_RESUMED (C1: he gets a notice);
- on WAITING_FOR_YOU, when ``next_urgent_reminder`` says due: one RECOVERY_FAILED for the
  non-HUMAN predicate reasons (their ResumeBlock values joined by "."), one HUMAN_STOP per pending
  HumanResumeKind (reason_code its value) and one HUMAN_STOP ``UPDATE_HOLD_HUMAN`` for the HUMAN
  hold path.

The "if the router dies now" table (C19) is an input of the FN12/FN28 renderer, which reads it
beside the outage record; it is not a field here. No delivery, clock, file or settings access:
every time is a supplied Unix millisecond. This is a bounded L0 component, not FN25 acceptance:
the runtime src/trader/sys/control/resume.py that will consume it stays BLOCKED.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass, replace
from enum import StrEnum
from typing import Final

from trader_domain.guard_wire import HumanResumeKind
from trader_domain.notify_model import EventKind, Urgency, delivery_key, rule_for, sanitize_fields
from trader_domain.outage_model import OutageRecord
from trader_domain.release_model import ReleaseProgress, ResumePath, resume_path
from trader_domain.resume_model import ResumeBlock, ResumeDecision, next_urgent_reminder

MAX_UTC_MS: Final = 2**63 - 1
"""The largest accepted millisecond time (19 digits): every identity built from it stays inside
the 128-character bound of ``notify_model.delivery_key``."""

UPDATE_HOLD_HUMAN: Final = "UPDATE_HOLD_HUMAN"
"""The HUMAN reason of the hold path HUMAN: STUCK_SAFE or a recorded HUMAN-only stop."""

_NS_PER_MS: Final = 1_000_000
_REASON_SEPARATOR: Final = "."
_RESTART_UNKNOWN_ID: Final = "restart-unknown"
_OUTAGE_ID: Final = re.compile(r"outage-(0|[1-9][0-9]{0,18})-(0|[1-9][0-9]{0,18})")


class OutageEvidence(StrEnum):
    """What is known about the outage when no OutageRecord exists."""

    RESTART_UNKNOWN = "RESTART_UNKNOWN"


RESTART_UNKNOWN: Final = OutageEvidence.RESTART_UNKNOWN
"""No previous alive record exists: the restart is known, its outage window is not."""


class ResumeState(StrEnum):
    LIVE_RESUMED = "LIVE_RESUMED"
    WAITING_FOR_YOU = "WAITING_FOR_YOU"
    UPDATE_HOLD = "UPDATE_HOLD"


_RESUMING_PATHS: Final[frozenset[ResumePath | None]] = frozenset({None, ResumePath.PREDICATE})


def _bool(value: object, what: str) -> bool:
    if type(value) is not bool:
        raise TypeError(f"{what} must be a native bool")
    return value


def _utc_ms(value: object, what: str) -> int:
    if type(value) is not int or not 0 <= value <= MAX_UTC_MS:
        raise ValueError(f"{what} must be a native integer from 0 to MAX_UTC_MS")
    return value


@dataclass(frozen=True, slots=True, kw_only=True)
class NotifyIntent:
    """One notification to enqueue: its event, its dedupe key and its never-secret fields.

    ``key`` is ``delivery_key(event, identity)``. ``fields`` is a fixed point of
    ``sanitize_fields(..., include_amounts=include_amounts)``, so an amounts-off intent holds no
    money field; the renderer applies the same ``include_amounts`` to anything it adds.
    """

    event: EventKind
    identity: str
    key: str
    fields: Mapping[str, object]
    include_amounts: bool

    def __post_init__(self) -> None:
        if type(self.event) is not EventKind:
            raise TypeError("event must be a native notification EventKind")
        _bool(self.include_amounts, "include_amounts")
        if self.key != delivery_key(self.event, self.identity):
            raise ValueError("key must be delivery_key(event, identity)")
        safe = sanitize_fields(self.fields, include_amounts=self.include_amounts)
        if dict(safe) != dict(self.fields):
            raise ValueError("fields must already pass sanitize_fields under include_amounts")
        object.__setattr__(self, "fields", safe)

    @property
    def urgency(self) -> Urgency:
        return rule_for(self.event).urgency

    @property
    def template_id(self) -> str:
        return rule_for(self.event).template_id


def notify_intent(
    event: EventKind, identity: str, fields: Mapping[str, object], *, include_amounts: bool
) -> NotifyIntent:
    """Build one intent through ``delivery_key`` and ``sanitize_fields``; free text is refused."""
    return NotifyIntent(
        event=event,
        identity=identity,
        key=delivery_key(event, identity),
        fields=sanitize_fields(fields, include_amounts=include_amounts),
        include_amounts=include_amounts,
    )


def outage_identity(record: OutageRecord) -> str:
    """The deterministic, bounded identity of one outage, from its window alone."""
    if type(record) is not OutageRecord:
        raise TypeError("record must be an OutageRecord")
    start = _utc_ms(record.window.start_ms, "start_ms")
    end = _utc_ms(record.window.end_ms, "end_ms")
    return f"outage-{start}-{end}"


@dataclass(frozen=True, slots=True, kw_only=True)
class ResumeOutcome:
    """The closed outcome of one evaluation after a restart or an UPDATE_HOLD.

    ``blocks`` are the decision's non-HUMAN reasons and ``human_stops`` its pending HUMAN-only
    stops; ``hold_path`` is ``resume_path`` of the UPDATE_HOLD activation, None outside one.
    ``next_urgent_due_utc_ms`` is set on WAITING_FOR_YOU only. ``outage_id`` is None for
    RESTART_UNKNOWN.
    """

    state: ResumeState
    hold_path: ResumePath | None
    blocks: tuple[ResumeBlock, ...]
    human_stops: tuple[HumanResumeKind, ...]
    outage_id: str | None
    intents: tuple[NotifyIntent, ...]
    next_urgent_due_utc_ms: int | None

    def __post_init__(self) -> None:
        self._validate_types()
        self._validate_state()
        self._validate_intents()

    @property
    def hold_human(self) -> bool:
        """The UPDATE_HOLD hold path needs his act (STUCK_SAFE or a HUMAN-only stop)."""
        return self.hold_path is ResumePath.HUMAN

    def _validate_types(self) -> None:
        if type(self.state) is not ResumeState:
            raise TypeError("state must be a ResumeState")
        if self.hold_path is not None and type(self.hold_path) is not ResumePath:
            raise TypeError("hold_path must be a ResumePath or None")
        if type(self.blocks) is not tuple or any(
            type(block) is not ResumeBlock or block is ResumeBlock.HUMAN_TRIP
            for block in self.blocks
        ):
            raise TypeError("blocks must be a tuple of non-HUMAN ResumeBlock rows")
        if len(set(self.blocks)) != len(self.blocks):
            raise ValueError("blocks must not repeat")
        if type(self.human_stops) is not tuple or any(
            type(kind) is not HumanResumeKind for kind in self.human_stops
        ):
            raise TypeError("human_stops must be a tuple of HumanResumeKind rows")
        if self.human_stops != tuple(kind for kind in HumanResumeKind if kind in self.human_stops):
            raise ValueError("human_stops must be unique and in HumanResumeKind order")
        if self.outage_id is not None and (
            type(self.outage_id) is not str or _OUTAGE_ID.fullmatch(self.outage_id) is None
        ):
            raise ValueError("outage_id must be outage-<start_ms>-<end_ms> or None")
        if type(self.intents) is not tuple or any(
            type(intent) is not NotifyIntent for intent in self.intents
        ):
            raise TypeError("intents must be a tuple of NotifyIntent rows")
        if self.next_urgent_due_utc_ms is not None:
            _utc_ms_unbounded(self.next_urgent_due_utc_ms)

    def _validate_state(self) -> None:
        waiting_reason = bool(self.blocks or self.human_stops) or self.hold_human
        if self.state is ResumeState.LIVE_RESUMED:
            if waiting_reason or self.hold_path not in _RESUMING_PATHS:
                raise ValueError("LIVE_RESUMED needs a clean predicate and no WAIT or HUMAN path")
        elif self.state is ResumeState.UPDATE_HOLD:
            if self.hold_path is not ResumePath.WAIT:
                raise ValueError("UPDATE_HOLD is the WAIT hold path only")
        elif self.hold_path is ResumePath.WAIT or not waiting_reason:
            raise ValueError("WAITING_FOR_YOU needs a reason and is never the WAIT hold path")
        if (self.next_urgent_due_utc_ms is None) == (self.state is ResumeState.WAITING_FOR_YOU):
            raise ValueError("only WAITING_FOR_YOU has a next urgent reminder")

    def _validate_intents(self) -> None:
        keys = [intent.key for intent in self.intents]
        if len(set(keys)) != len(keys):
            raise ValueError("intent keys must not repeat")
        if len({intent.include_amounts for intent in self.intents}) > 1:
            raise ValueError("intents must share one include_amounts policy")
        waiting = self.state is ResumeState.WAITING_FOR_YOU
        if not waiting and any(intent.urgency is Urgency.URGENT for intent in self.intents):
            raise ValueError("only WAITING_FOR_YOU carries URGENT intents")
        resumed = any(intent.event is EventKind.AUTOMATIC_RESUME for intent in self.intents)
        if resumed != (self.state is ResumeState.LIVE_RESUMED):
            raise ValueError("AUTOMATIC_RESUME is the notice of LIVE_RESUMED only")
        for intent in self.intents:
            if intent.event is EventKind.RECOVERY_DONE and intent.identity != self.outage_id:
                raise ValueError("RECOVERY_DONE belongs to the outage_id of this outcome")


def _utc_ms_unbounded(value: object) -> None:
    """The next reminder may lie past MAX_UTC_MS (now + 6 h); it is never part of a key."""
    if type(value) is not int or value < 0:
        raise ValueError("next_urgent_due_utc_ms must be a non-negative native integer")


@dataclass(frozen=True, slots=True)
class _Episode:
    """The identity and shared fields of every intent of one evaluation."""

    identity: str
    fields: Mapping[str, object]
    now_utc_ms: int
    include_amounts: bool

    def intent(self, event: EventKind, state: ResumeState, reason: str | None) -> NotifyIntent:
        """An intent keyed by this episode and now; a HUMAN_STOP key also names its reason."""
        middle = f"-{reason}" if event is EventKind.HUMAN_STOP else ""
        fields: dict[str, object] = {
            **self.fields,
            "recovery_state": state.value,
            "occurred_utc_ns": self.now_utc_ms * _NS_PER_MS,
        }
        if reason is not None:
            fields["reason_code"] = reason
        identity = f"{self.identity}{middle}-at-{self.now_utc_ms}"
        return notify_intent(event, identity, fields, include_amounts=self.include_amounts)


def _outage_record(value: object) -> OutageRecord | None:
    if value is OutageEvidence.RESTART_UNKNOWN:
        return None
    if type(value) is not OutageRecord:
        raise TypeError("outage must be an OutageRecord or RESTART_UNKNOWN; None is never unknown")
    record = replace(value)
    outage_identity(record)
    return record


def _decision(value: object) -> ResumeDecision:
    if type(value) is not ResumeDecision:
        raise TypeError("decision must be the ResumeDecision of evaluate_resume")
    return replace(value)


def _hold(value: object) -> ReleaseProgress | None:
    if value is None:
        return None
    if type(value) is not ReleaseProgress:
        raise TypeError("hold must be the FN31 ReleaseProgress of the UPDATE_HOLD, or None")
    progress = replace(value)
    if not progress.update_hold:
        raise ValueError("a ReleaseProgress without update_hold is not an UPDATE_HOLD context")
    return progress


def _not_before_record(record: OutageRecord, now_utc_ms: int) -> None:
    moments = (record.window.end_ms, record.protected_ms, record.recovered_ms)
    if now_utc_ms < max(moment for moment in moments if moment is not None):
        raise ValueError("now_utc_ms precedes the outage record: the clock went backwards")


def _state(path: ResumePath | None, decision: ResumeDecision) -> ResumeState:
    """The hold path from ``resume_path`` first, then the C1 decision."""
    if path is None or path is ResumePath.PREDICATE:
        return ResumeState.LIVE_RESUMED if decision.allowed else ResumeState.WAITING_FOR_YOU
    if path is ResumePath.HUMAN:
        return ResumeState.WAITING_FOR_YOU
    return ResumeState.UPDATE_HOLD


def _blocks(decision: ResumeDecision) -> tuple[ResumeBlock, ...]:
    return tuple(reason for reason in decision.reasons if reason is not ResumeBlock.HUMAN_TRIP)


def _episode(
    record: OutageRecord | None,
    progress: ReleaseProgress | None,
    now_utc_ms: int,
    *,
    include_amounts: bool,
) -> _Episode:
    fields: dict[str, object]
    if record is None:
        identity = _RESTART_UNKNOWN_ID
        fields = {"status": OutageEvidence.RESTART_UNKNOWN.value}
    else:
        identity = outage_identity(record)
        fields = {"outage_id": identity, "status": record.boot_class.value}
    if progress is not None:
        fields["update_result"] = progress.state.value
    return _Episode(identity, fields, now_utc_ms, include_amounts)


def _recovery_done(
    record: OutageRecord | None, *, include_amounts: bool
) -> tuple[NotifyIntent, ...]:
    """Once per outage: the key and the fields depend on the record alone."""
    if record is None or record.recovered_ms is None:
        return ()
    identity = outage_identity(record)
    fields: dict[str, object] = {
        "outage_id": identity,
        "status": record.boot_class.value,
        "occurred_utc_ns": record.recovered_ms * _NS_PER_MS,
    }
    return (
        notify_intent(EventKind.RECOVERY_DONE, identity, fields, include_amounts=include_amounts),
    )


def _waiting_intents(
    episode: _Episode, decision: ResumeDecision, *, hold_human: bool
) -> tuple[NotifyIntent, ...]:
    """The urgent WAITING_FOR_YOU intents; each one is URGENT through ``rule_for``."""
    state = ResumeState.WAITING_FOR_YOU
    intents: list[NotifyIntent] = []
    blocks = _blocks(decision)
    if blocks:
        reason = _REASON_SEPARATOR.join(block.value for block in blocks)
        intents.append(episode.intent(EventKind.RECOVERY_FAILED, state, reason))
    intents.extend(
        episode.intent(EventKind.HUMAN_STOP, state, kind.value) for kind in decision.human_trips
    )
    if hold_human:
        intents.append(episode.intent(EventKind.HUMAN_STOP, state, UPDATE_HOLD_HUMAN))
    if any(intent.urgency is not Urgency.URGENT for intent in intents):
        raise ValueError("the WAITING_FOR_YOU reminder schedule is for URGENT events only")
    return tuple(intents)


def compose_resume_outcome(
    *,
    outage: OutageRecord | OutageEvidence,
    decision: ResumeDecision,
    hold: ReleaseProgress | None,
    now_utc_ms: int,
    last_urgent_utc_ms: int | None,
    include_amounts: bool,
) -> ResumeOutcome:
    """Combine the S12 record, the C1 decision and the C9 hold path into one closed outcome.

    ``last_urgent_utc_ms`` is the time of the last urgent e-mail of this WAITING_FOR_YOU episode,
    or None. It is checked by ``next_urgent_reminder`` on every evaluation, so a clock that went
    back is refused whatever the state.
    """
    record = _outage_record(outage)
    checked = _decision(decision)
    progress = _hold(hold)
    amounts = _bool(include_amounts, "include_amounts")
    now = _utc_ms(now_utc_ms, "now_utc_ms")
    if last_urgent_utc_ms is not None:
        _utc_ms(last_urgent_utc_ms, "last_urgent_utc_ms")
    reminder = next_urgent_reminder(last_urgent_utc_ms, now)
    if record is not None:
        _not_before_record(record, now)
    path = None if progress is None else resume_path(progress)
    state = _state(path, checked)
    episode = _episode(record, progress, now, include_amounts=amounts)
    intents = list(_recovery_done(record, include_amounts=amounts))
    next_due: int | None = None
    if state is ResumeState.LIVE_RESUMED:
        intents.append(episode.intent(EventKind.AUTOMATIC_RESUME, state, None))
    elif state is ResumeState.WAITING_FOR_YOU:
        next_due = reminder.next_due_utc_ms
        if reminder.due:
            intents.extend(_waiting_intents(episode, checked, hold_human=path is ResumePath.HUMAN))
    return ResumeOutcome(
        state=state,
        hold_path=path,
        blocks=_blocks(checked),
        human_stops=checked.human_trips,
        outage_id=None if record is None else outage_identity(record),
        intents=tuple(intents),
        next_urgent_due_utc_ms=next_due,
    )
