"""Pure release status view, planned-activation health policy and STUCK_SAFE restore action (FN31).

P17 PLAN FN31 (Rollback, "During a planned activation", "Brain-target releases"): the portal shows
where an activation stands, /healthz answers 200 until the current gate's deadline so the router
watchdog stays quiet, the brain-target fast path disarms and the portal says so, and after
STUCK_SAFE "restore the pre-update snapshot becomes a typed portal action".

This module only models those three things from the public API of ``release_model`` and the
constants of ``release_gates``. It does no I/O, reads no clock, wires no verb and writes no audit;
it grants no activation, no resumption and no restore. Every refusal is a ``ReleaseStatusError``
with a fixed ``ReleaseStatusBlock`` code and no copied payload text.

1. ``ReleaseStatus``: the view of one ``ReleaseProgress``. ``to_payload``/``from_payload`` are a
   closed, versioned plain dict in one fixed key order; ``to_bytes``/``from_bytes`` carry it as
   canonical JSON (``trader_domain.canonical_json``). A payload is refused when a key is unknown or
   missing, a value has the wrong native type or enum value, or the rows contradict each other or
   the release state machine.
2. ``healthz_during_activation``: 200 while ACTIVATING or HEALTH_WAIT and strictly before the
   current gate's deadline (``ReleaseGate.deadline_s``, the same edge as ``release_gates.judge``:
   at exactly the deadline the gate has failed); otherwise the ordinary answer the caller passes.
   Gate G7 itself must judge the ordinary answer, never this policy answer.
3. ``RestorePreUpdateSnapshot``: the typed portal action. ``restore_offer`` offers it only in
   STUCK_SAFE, bound to the pre-activation snapshot id and the two release hashes;
   ``authorize_restore`` accepts a request only in STUCK_SAFE, for exactly the offered snapshot and
   releases, with exactly the offer's confirmation phrase.

This module was first written from FN31 :1522-1553 before P17 AMENDMENT 3 FN31 (:1941,
si-design :3008) and FN32 (:1942) were checked. FN31 :1941 is now checked: G0 "safe box READY",
the stage from the sbgk token, the G8 refinement for SI releases, the si peer, staged activation
at his START and the pending/tries rule are deferred to SI22 in ``release_model`` (its module
docstring), so this view shows none of them before SI22. FN32 :1942 is question Q2 below.

Item 3 follows FN31 as worded at P17 :1542, a typed PORTAL action. Where his act happens is open
owner question Q2 below; until it is answered, ``RestorePreUpdateSnapshot`` and ``restore_offer``
stay DATA as written, and no verb, page or caller is wired to them.

(Q2) Does P17 AMENDMENT 3 FN32 (:1942), "a restore runs only through `trader-safebox restore`
and his act on the safe-box page", cover only sbox's own sealed export, or every restore? If
only that export, a `.tbk1` stays on the root wrapper ``trader-vault backup restore`` (P17 :556,
:1551). If every restore, the `.tbk1` restore, restore_plan's typed confirmation and
release_status's STUCK_SAFE "restore the pre-update snapshot" typed portal action (P17 :1542)
also need his act on the safe-box page. Compare P17 AMENDMENT 3 FN4 (:1933), which moved GO
LIVE, resumes and START there, and C19 (si-design :233), which keeps the one-confirmation parent
rollback on the portal too. web.sock (si-design :519-527) lists no restore verb today; its
nearest act is release.rollback_parent (:522), and adding a verb is LOCKED (:517).
"""

import re
from dataclasses import dataclass
from enum import StrEnum
from typing import Final, Self

from trader_domain.canonical_json import CanonicalJsonError, canonical_bytes, loads_strict
from trader_domain.release_gates import HEALTHZ_OK, NS_PER_S
from trader_domain.release_model import (
    ReleaseGate,
    ReleaseProgress,
    ReleaseState,
    ResumePath,
    resume_path,
)

PAYLOAD_VERSION: Final = 1
RESTORE_PHRASE_PREFIX: Final = "RESTORE SNAPSHOT "
"""The typed confirmation is this prefix followed by the exact snapshot id."""

_SNAPSHOT_ID: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}")
"""The bounded snapshot identifier grammar of ``backup_model.Snapshot``."""
_SHA256_HEX: Final = re.compile(r"[0-9a-f]{64}")
_HTTP_STATUS_MIN: Final = 100
_HTTP_STATUS_MAX: Final = 599

_PLANNED_STATES: Final = frozenset({ReleaseState.ACTIVATING, ReleaseState.HEALTH_WAIT})


class ReleaseStatusBlock(StrEnum):
    NOT_A_PROGRESS = "NOT_A_PROGRESS"
    NOT_JSON = "NOT_JSON"
    NONCANONICAL = "NONCANONICAL"
    NOT_AN_OBJECT = "NOT_AN_OBJECT"
    KEYS = "KEYS"
    VERSION = "VERSION"
    NATIVE_TYPE = "NATIVE_TYPE"
    ENUM_VALUE = "ENUM_VALUE"
    FIELD_TYPE = "FIELD_TYPE"
    GATES = "GATES"
    ROLLBACK = "ROLLBACK"
    STUCK_SAFE = "STUCK_SAFE"
    FAST_PATH = "FAST_PATH"
    RESUME_PATH = "RESUME_PATH"
    TIME = "TIME"
    HTTP_STATUS = "HTTP_STATUS"
    NOT_STUCK_SAFE = "NOT_STUCK_SAFE"
    SNAPSHOT_ID = "SNAPSHOT_ID"
    RELEASE_HASH = "RELEASE_HASH"
    NOT_AN_OFFER = "NOT_AN_OFFER"
    SNAPSHOT_MISMATCH = "SNAPSHOT_MISMATCH"
    RELEASE_MISMATCH = "RELEASE_MISMATCH"
    CONFIRMATION = "CONFIRMATION"


class ReleaseStatusError(ValueError):
    """A fixed refusal code; no payload text is copied into the error."""

    def __init__(self, code: ReleaseStatusBlock) -> None:
        self.code = code
        super().__init__(code.value)


_TOP_KEYS: Final = (
    "v",
    "state",
    "current_gate",
    "gates_passed",
    "failed_gate",
    "rollback_gates_passed",
    "rollback_failed_gate",
    "rollback",
    "stuck_safe",
    "human_stop",
    "resume_path",
    "brain_release",
    "fast_path_disarmed",
)


@dataclass(frozen=True, slots=True, kw_only=True)
class ReleaseStatus:
    """Where one activation stands, as the portal shows it.

    ``current_gate`` is the gate being judged (of the parent while ROLLING_BACK). ``rollback`` says
    the parent release was started after a failure of the new one; a STUCK_SAFE from the schema
    refusal never started it. ``fast_path_disarmed`` is true exactly for a brain-target release
    whose fast path is disarmed (FN31: "the portal says so").
    """

    state: ReleaseState
    current_gate: ReleaseGate | None
    gates_passed: tuple[ReleaseGate, ...]
    failed_gate: ReleaseGate | None
    rollback_gates_passed: tuple[ReleaseGate, ...]
    rollback_failed_gate: ReleaseGate | None
    rollback: bool
    stuck_safe: bool
    human_stop: bool
    resume_path: ResumePath
    brain_release: bool
    fast_path_disarmed: bool

    def __post_init__(self) -> None:
        self._check_types()
        if self.brain_release:
            if self.state is not ReleaseState.INSTALLED and not self.fast_path_disarmed:
                raise ReleaseStatusError(ReleaseStatusBlock.FAST_PATH)
        elif self.fast_path_disarmed:
            raise ReleaseStatusError(ReleaseStatusBlock.FAST_PATH)
        probe = self._probe()
        if self.stuck_safe is not (self.state is ReleaseState.STUCK_SAFE):
            raise ReleaseStatusError(ReleaseStatusBlock.STUCK_SAFE)
        if self.rollback is not _parent_started(probe):
            raise ReleaseStatusError(ReleaseStatusBlock.ROLLBACK)
        if self.resume_path is not resume_path(probe):
            raise ReleaseStatusError(ReleaseStatusBlock.RESUME_PATH)

    def _check_types(self) -> None:
        if not (
            _is(self.state, ReleaseState)
            and _gate_or_none(self.current_gate)
            and _tuple_of(self.gates_passed, ReleaseGate)
            and _gate_or_none(self.failed_gate)
            and _tuple_of(self.rollback_gates_passed, ReleaseGate)
            and _gate_or_none(self.rollback_failed_gate)
            and _is(self.rollback, bool)
            and _is(self.stuck_safe, bool)
            and _is(self.human_stop, bool)
            and _is(self.resume_path, ResumePath)
            and _is(self.brain_release, bool)
            and _is(self.fast_path_disarmed, bool)
        ):
            raise ReleaseStatusError(ReleaseStatusBlock.FIELD_TYPE)

    def _probe(self) -> ReleaseProgress:
        """The gate rows checked by ``ReleaseProgress`` itself, never re-typed here.

        The view does not carry the lva_ facts, so the probe uses the one combination every gate
        state accepts (lva_ read at start, UPDATE_HOLD on); the probe is never returned or used
        for anything but these structural checks and ``resume_path``.
        """
        try:
            return ReleaseProgress(
                state=self.state,
                next_gate=self.current_gate,
                lva_at_start=True,
                update_hold=True,
                brain_release=self.brain_release,
                brain_disarmed=self.fast_path_disarmed,
                human_stop=self.human_stop,
                history=self.gates_passed,
                failed_gate=self.failed_gate,
                rollback_history=self.rollback_gates_passed,
                rollback_failed_gate=self.rollback_failed_gate,
            )
        except (TypeError, ValueError):
            raise ReleaseStatusError(ReleaseStatusBlock.GATES) from None

    @classmethod
    def from_progress(cls, progress: ReleaseProgress) -> Self:
        """The view of ``progress`` now; only its public fields and ``resume_path`` are read."""
        if type(progress) is not ReleaseProgress:
            raise ReleaseStatusError(ReleaseStatusBlock.NOT_A_PROGRESS)
        return cls(
            state=progress.state,
            current_gate=progress.next_gate,
            gates_passed=progress.history,
            failed_gate=progress.failed_gate,
            rollback_gates_passed=progress.rollback_history,
            rollback_failed_gate=progress.rollback_failed_gate,
            rollback=_parent_started(progress),
            stuck_safe=progress.state is ReleaseState.STUCK_SAFE,
            human_stop=progress.human_stop,
            resume_path=resume_path(progress),
            brain_release=progress.brain_release,
            fast_path_disarmed=progress.brain_release and progress.brain_disarmed,
        )

    def to_payload(self) -> dict[str, object]:
        """A closed-key plain dict (bool, int, str, list, None only) in one fixed key order."""
        return {
            "v": PAYLOAD_VERSION,
            "state": self.state.value,
            "current_gate": _gate_text(self.current_gate),
            "gates_passed": [gate.value for gate in self.gates_passed],
            "failed_gate": _gate_text(self.failed_gate),
            "rollback_gates_passed": [gate.value for gate in self.rollback_gates_passed],
            "rollback_failed_gate": _gate_text(self.rollback_failed_gate),
            "rollback": self.rollback,
            "stuck_safe": self.stuck_safe,
            "human_stop": self.human_stop,
            "resume_path": self.resume_path.value,
            "brain_release": self.brain_release,
            "fast_path_disarmed": self.fast_path_disarmed,
        }

    def to_bytes(self) -> bytes:
        return canonical_bytes(self.to_payload())

    @classmethod
    def from_payload(cls, payload: object) -> Self:
        """Strict reader of ``to_payload()``; every refusal is a fixed code."""
        top = _closed(payload, _TOP_KEYS)
        version = top["v"]
        if type(version) is not int:
            raise ReleaseStatusError(ReleaseStatusBlock.NATIVE_TYPE)
        if version != PAYLOAD_VERSION:
            raise ReleaseStatusError(ReleaseStatusBlock.VERSION)
        return cls(
            state=ReleaseState(_member(ReleaseState, top["state"])),
            current_gate=_optional_gate(top["current_gate"]),
            gates_passed=_gates(top["gates_passed"]),
            failed_gate=_optional_gate(top["failed_gate"]),
            rollback_gates_passed=_gates(top["rollback_gates_passed"]),
            rollback_failed_gate=_optional_gate(top["rollback_failed_gate"]),
            rollback=_bool(top["rollback"]),
            stuck_safe=_bool(top["stuck_safe"]),
            human_stop=_bool(top["human_stop"]),
            resume_path=ResumePath(_member(ResumePath, top["resume_path"])),
            brain_release=_bool(top["brain_release"]),
            fast_path_disarmed=_bool(top["fast_path_disarmed"]),
        )

    @classmethod
    def from_bytes(cls, data: object) -> Self:
        """Strict reader of ``to_bytes()``: canonical JSON bytes only."""
        if type(data) is not bytes:
            raise ReleaseStatusError(ReleaseStatusBlock.NOT_JSON)
        try:
            parsed = loads_strict(data)
            canonical = canonical_bytes(parsed)
        except CanonicalJsonError:
            raise ReleaseStatusError(ReleaseStatusBlock.NOT_JSON) from None
        if canonical != data:
            raise ReleaseStatusError(ReleaseStatusBlock.NONCANONICAL)
        return cls.from_payload(parsed)


def _parent_started(progress: ReleaseProgress) -> bool:
    """The parent release was started after a failure; the schema refusal never starts it."""
    if progress.state in (ReleaseState.ROLLING_BACK, ReleaseState.ROLLED_BACK):
        return True
    return progress.state is ReleaseState.STUCK_SAFE and (
        bool(progress.rollback_history) or progress.rollback_failed_gate is not None
    )


def healthz_during_activation(
    progress: ReleaseProgress, started_mono_ns: int, now_mono_ns: int, *, ordinary: int
) -> int:
    """The /healthz answer during a planned activation (FN31: the router watchdog stays quiet).

    ``started_mono_ns`` is when the current gate started and ``now_mono_ns`` is now, both of the
    caller's ONE monotonic clock. While ACTIVATING or HEALTH_WAIT and strictly before the current
    gate's deadline the answer is 200; at or after the deadline, in any other state (a rollback
    included) the answer is ``ordinary``, the health answer without this policy.
    """
    if type(progress) is not ReleaseProgress:
        raise ReleaseStatusError(ReleaseStatusBlock.NOT_A_PROGRESS)
    if (
        type(started_mono_ns) is not int
        or type(now_mono_ns) is not int
        or started_mono_ns < 0
        or now_mono_ns < started_mono_ns
    ):
        raise ReleaseStatusError(ReleaseStatusBlock.TIME)
    if type(ordinary) is not int or not _HTTP_STATUS_MIN <= ordinary <= _HTTP_STATUS_MAX:
        raise ReleaseStatusError(ReleaseStatusBlock.HTTP_STATUS)
    gate = progress.next_gate
    if progress.state not in _PLANNED_STATES or gate is None:
        return ordinary
    elapsed_ns = now_mono_ns - started_mono_ns
    deadline_ns = gate.deadline_s * NS_PER_S
    if elapsed_ns < deadline_ns:
        return HEALTHZ_OK
    return ordinary


@dataclass(frozen=True, slots=True, kw_only=True)
class RestoreOffer:
    """The restore the portal offers in STUCK_SAFE; only ``restore_offer`` builds a valid one.

    ``new_release_sha256`` is the release whose activation failed and ``parent_release_sha256`` the
    release it was activated from; the snapshot is the pre-activation snapshot.
    """

    snapshot_id: str
    new_release_sha256: str
    parent_release_sha256: str

    def __post_init__(self) -> None:
        _check_binding(self.snapshot_id, self.new_release_sha256, self.parent_release_sha256)

    @property
    def confirmation_phrase(self) -> str:
        return RESTORE_PHRASE_PREFIX + self.snapshot_id


@dataclass(frozen=True, slots=True, kw_only=True)
class RestorePreUpdateSnapshot:
    """The typed portal action "restore the pre-update snapshot"; ``typed`` is what he typed.

    FN31 (P17 :1542) as worded; whether his act moves to the safe-box page is owner question Q2
    in the module docstring.
    """

    snapshot_id: str
    new_release_sha256: str
    parent_release_sha256: str
    typed: str

    def __post_init__(self) -> None:
        _check_binding(self.snapshot_id, self.new_release_sha256, self.parent_release_sha256)
        if type(self.typed) is not str:
            raise ReleaseStatusError(ReleaseStatusBlock.FIELD_TYPE)


def restore_offer(
    progress: ReleaseProgress,
    *,
    snapshot_id: str,
    new_release_sha256: str,
    parent_release_sha256: str,
) -> RestoreOffer:
    """Offer the restore action; refused unless the activation is STUCK_SAFE.

    Where the offer is shown, the portal (FN31, P17 :1542) or the safe-box page, is owner
    question Q2 in the module docstring.
    """
    if type(progress) is not ReleaseProgress:
        raise ReleaseStatusError(ReleaseStatusBlock.NOT_A_PROGRESS)
    if progress.state is not ReleaseState.STUCK_SAFE:
        raise ReleaseStatusError(ReleaseStatusBlock.NOT_STUCK_SAFE)
    return RestoreOffer(
        snapshot_id=snapshot_id,
        new_release_sha256=new_release_sha256,
        parent_release_sha256=parent_release_sha256,
    )


def authorize_restore(
    progress: ReleaseProgress, offer: RestoreOffer, request: RestorePreUpdateSnapshot
) -> RestorePreUpdateSnapshot:
    """Accept ``request`` only in STUCK_SAFE, for the offered snapshot and releases, exactly typed.

    The state is checked again here: an offer made earlier never outlives STUCK_SAFE. Acceptance is
    only this check; the restore itself, its audit and its verb are elsewhere.
    """
    if type(progress) is not ReleaseProgress:
        raise ReleaseStatusError(ReleaseStatusBlock.NOT_A_PROGRESS)
    if progress.state is not ReleaseState.STUCK_SAFE:
        raise ReleaseStatusError(ReleaseStatusBlock.NOT_STUCK_SAFE)
    if type(offer) is not RestoreOffer:
        raise ReleaseStatusError(ReleaseStatusBlock.NOT_AN_OFFER)
    if type(request) is not RestorePreUpdateSnapshot:
        raise ReleaseStatusError(ReleaseStatusBlock.FIELD_TYPE)
    if request.snapshot_id != offer.snapshot_id:
        raise ReleaseStatusError(ReleaseStatusBlock.SNAPSHOT_MISMATCH)
    if (
        request.new_release_sha256 != offer.new_release_sha256
        or request.parent_release_sha256 != offer.parent_release_sha256
    ):
        raise ReleaseStatusError(ReleaseStatusBlock.RELEASE_MISMATCH)
    if request.typed != offer.confirmation_phrase:
        raise ReleaseStatusError(ReleaseStatusBlock.CONFIRMATION)
    return request


def _check_binding(snapshot_id: object, new_sha: object, parent_sha: object) -> None:
    if type(snapshot_id) is not str or _SNAPSHOT_ID.fullmatch(snapshot_id) is None:
        raise ReleaseStatusError(ReleaseStatusBlock.SNAPSHOT_ID)
    for sha in (new_sha, parent_sha):
        if type(sha) is not str or _SHA256_HEX.fullmatch(sha) is None:
            raise ReleaseStatusError(ReleaseStatusBlock.RELEASE_HASH)


def _is(value: object, kind: type) -> bool:
    """Exact native type: a bool is not an int and a plain value is not its enum member."""
    return type(value) is kind


def _gate_or_none(value: object) -> bool:
    return value is None or _is(value, ReleaseGate)


def _tuple_of(value: object, kind: type) -> bool:
    return type(value) is tuple and all(_is(item, kind) for item in value)


def _gate_text(gate: ReleaseGate | None) -> str | None:
    return None if gate is None else gate.value


def _closed(value: object, keys: tuple[str, ...]) -> dict[str, object]:
    if type(value) is not dict:
        raise ReleaseStatusError(ReleaseStatusBlock.NOT_AN_OBJECT)
    if len(value) != len(keys) or any(key not in value for key in keys):
        raise ReleaseStatusError(ReleaseStatusBlock.KEYS)
    return {key: value[key] for key in keys}


def _bool(value: object) -> bool:
    if type(value) is not bool:
        raise ReleaseStatusError(ReleaseStatusBlock.NATIVE_TYPE)
    return value


def _member(kind: type[StrEnum], value: object) -> str:
    if type(value) is not str:
        raise ReleaseStatusError(ReleaseStatusBlock.NATIVE_TYPE)
    if value not in {member.value for member in kind}:
        raise ReleaseStatusError(ReleaseStatusBlock.ENUM_VALUE)
    return value


def _optional_gate(value: object) -> ReleaseGate | None:
    if value is None:
        return None
    return ReleaseGate(_member(ReleaseGate, value))


def _gates(value: object) -> tuple[ReleaseGate, ...]:
    if type(value) is not list:
        raise ReleaseStatusError(ReleaseStatusBlock.NATIVE_TYPE)
    return tuple(ReleaseGate(_member(ReleaseGate, item)) for item in value)
