"""Pure GO LIVE deployment checklist and drill record model (Phase 20 FN35).

This model opens nothing. It holds only facts reported by their owners (no credential, no
secret text, no I/O, no clock, no provider or router call) and says which plan items are still
missing. Its best verdict is READY_FOR_HARDENING: V20 comes next, then the section 7 hardening
round and the user's own approval. LIVE is never opened, authorized or implied by this module,
and a READY_FOR_HARDENING result is DATA, not permission.

The seven items are the plan's GO LIVE deployment checklist (P17 PLAN, FN35), in plan order:

1. 0.3.x in both containers: the image version of the core (trader-vps) container and of the
   brain container, each a strict ``major.minor.patch`` string (the grammar of
   ``deploy/router/release_manifest.py`` ``image_version``, re-stated here because L0 never
   imports deploy code); each must be on the 0.3 line. The plan asks for 0.3.x in both, so two
   different 0.3 patch levels satisfy it and any other line in either container blocks.
2. The router scripts installed AND the test e-mails received from the router AND from core.
3. One off-router export downloaded AND one restore drill passed.
4. RS8 done or explicitly declined (Q2): ``wizard_model.PeerRecreationState``; PENDING never
   satisfies.
5. RS7 taken.
6. NTP synchronized.
7. The active release hash equals the approved one: both are required, each exactly 64
   lowercase hex characters, compared by exact equality.

The drill record holds DR-1..DR-8 and the D1-D6 deployment drills (FN35: "He runs DR-1..DR-8
and the D1-D6 deployment drills; the results are recorded"). The codes are closed. The plan
names D4-D6 only inside "D1-D6 deployment drills", so no meaning is attached to any drill code
here. Every drill appears exactly once; NOT_RUN and FAILED both block.

DR-9 (his explicit yes, his act) is not a member and is never recorded or requested here.
"""

from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from trader_domain.wizard_model import PeerRecreationState

RELEASE_LINE: Final = (0, 3)
"""The ``(major, minor)`` both containers must run: the plan's "0.3.x"."""

HASH_HEX_LENGTH: Final = 64
_HEX: Final = frozenset("0123456789abcdef")
_DIGITS: Final = frozenset("0123456789")
_VERSION_PARTS: Final = 3
_VERSION_PART_MAX_DIGITS: Final = 5


class ChecklistItem(StrEnum):
    """The seven GO LIVE deployment checklist items; fixed codes, no free text."""

    RELEASE_0_3_IN_BOTH_CONTAINERS = "RELEASE_0_3_IN_BOTH_CONTAINERS"
    ROUTER_SCRIPTS_AND_TEST_EMAILS = "ROUTER_SCRIPTS_AND_TEST_EMAILS"
    OFF_ROUTER_EXPORT_AND_RESTORE_DRILL = "OFF_ROUTER_EXPORT_AND_RESTORE_DRILL"
    RS8_DONE_OR_DECLINED = "RS8_DONE_OR_DECLINED"
    RS7_TAKEN = "RS7_TAKEN"
    NTP_SYNCHRONIZED = "NTP_SYNCHRONIZED"
    ACTIVE_HASH_IS_APPROVED = "ACTIVE_HASH_IS_APPROVED"


CHECKLIST_ORDER: Final[tuple[ChecklistItem, ...]] = (
    ChecklistItem.RELEASE_0_3_IN_BOTH_CONTAINERS,
    ChecklistItem.ROUTER_SCRIPTS_AND_TEST_EMAILS,
    ChecklistItem.OFF_ROUTER_EXPORT_AND_RESTORE_DRILL,
    ChecklistItem.RS8_DONE_OR_DECLINED,
    ChecklistItem.RS7_TAKEN,
    ChecklistItem.NTP_SYNCHRONIZED,
    ChecklistItem.ACTIVE_HASH_IS_APPROVED,
)


class DrillCode(StrEnum):
    """DR-1..DR-8 and the D1-D6 deployment drills; closed codes without attached meaning."""

    DR_1 = "DR-1"
    DR_2 = "DR-2"
    DR_3 = "DR-3"
    DR_4 = "DR-4"
    DR_5 = "DR-5"
    DR_6 = "DR-6"
    DR_7 = "DR-7"
    DR_8 = "DR-8"
    D1 = "D1"
    D2 = "D2"
    D3 = "D3"
    D4 = "D4"
    D5 = "D5"
    D6 = "D6"


DRILL_ORDER: Final[tuple[DrillCode, ...]] = (
    DrillCode.DR_1,
    DrillCode.DR_2,
    DrillCode.DR_3,
    DrillCode.DR_4,
    DrillCode.DR_5,
    DrillCode.DR_6,
    DrillCode.DR_7,
    DrillCode.DR_8,
    DrillCode.D1,
    DrillCode.D2,
    DrillCode.D3,
    DrillCode.D4,
    DrillCode.D5,
    DrillCode.D6,
)


class DrillOutcome(StrEnum):
    """Only PASSED satisfies; a drill that was not run is not a passed drill."""

    NOT_RUN = "NOT_RUN"
    PASSED = "PASSED"
    FAILED = "FAILED"


class ChecklistVerdict(StrEnum):
    """No member opens LIVE; READY_FOR_HARDENING is the most this model can say."""

    BLOCKED = "BLOCKED"
    READY_FOR_HARDENING = "READY_FOR_HARDENING"
    LIVE_OPEN = "LIVE_OPEN"


class ChecklistRefusalCode(StrEnum):
    VERSION_GRAMMAR = "VERSION_GRAMMAR"
    HASH_GRAMMAR = "HASH_GRAMMAR"
    DRILL_DUPLICATE = "DRILL_DUPLICATE"
    DRILL_MISSING = "DRILL_MISSING"
    RESULT_INCONSISTENT = "RESULT_INCONSISTENT"


class ChecklistRefusalError(ValueError):
    """A fixed refusal code; the refused value is never copied into the error."""

    def __init__(self, code: ChecklistRefusalCode) -> None:
        self.code = code
        super().__init__(code.value)


def _version_part(text: str) -> bool:
    if not 0 < len(text) <= _VERSION_PART_MAX_DIGITS:
        return False
    if any(char not in _DIGITS for char in text):
        return False
    return text == "0" or text[0] != "0"


def _version(value: object, what: str) -> tuple[int, int, int]:
    if type(value) is not str:
        raise TypeError(f"{what} must be a native str")
    parts = value.split(".")
    if len(parts) != _VERSION_PARTS or not all(_version_part(part) for part in parts):
        raise ChecklistRefusalError(ChecklistRefusalCode.VERSION_GRAMMAR)
    return int(parts[0]), int(parts[1]), int(parts[2])


def _release_hash(value: object, what: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{what} must be a native str")
    if len(value) != HASH_HEX_LENGTH or any(char not in _HEX for char in value):
        raise ChecklistRefusalError(ChecklistRefusalCode.HASH_GRAMMAR)
    return value


@dataclass(frozen=True, slots=True, kw_only=True)
class DeployChecklistFacts:
    """The checklist facts; every one is a required keyword, so none is ever assumed."""

    core_container_version: str
    brain_container_version: str
    router_scripts_installed: bool
    router_test_email_received: bool
    core_test_email_received: bool
    off_router_export_downloaded: bool
    restore_drill_passed: bool
    peer_recreation: PeerRecreationState
    rs7_taken: bool
    ntp_synchronized: bool
    active_release_hash: str
    approved_release_hash: str

    def __post_init__(self) -> None:
        for name in _VERSION_FIELDS:
            _version(getattr(self, name), name)
        for name in _BOOL_FIELDS:
            if type(getattr(self, name)) is not bool:
                raise TypeError(f"{name} must be a native bool")
        if type(self.peer_recreation) is not PeerRecreationState:
            raise TypeError("peer_recreation must be a PeerRecreationState")
        for name in _HASH_FIELDS:
            _release_hash(getattr(self, name), name)


_VERSION_FIELDS: Final = ("core_container_version", "brain_container_version")
_BOOL_FIELDS: Final = (
    "router_scripts_installed",
    "router_test_email_received",
    "core_test_email_received",
    "off_router_export_downloaded",
    "restore_drill_passed",
    "rs7_taken",
    "ntp_synchronized",
)
_HASH_FIELDS: Final = ("active_release_hash", "approved_release_hash")


@dataclass(frozen=True, slots=True)
class DrillResult:
    drill: DrillCode
    outcome: DrillOutcome

    def __post_init__(self) -> None:
        if type(self.drill) is not DrillCode:
            raise TypeError("drill must be a DrillCode")
        if type(self.outcome) is not DrillOutcome:
            raise TypeError("outcome must be a DrillOutcome")


@dataclass(frozen=True, slots=True)
class DrillRecord:
    """One result per drill: every DrillCode exactly once, in any order."""

    results: tuple[DrillResult, ...]

    def __post_init__(self) -> None:
        if type(self.results) is not tuple:
            raise TypeError("results must be a native tuple")
        if any(type(result) is not DrillResult for result in self.results):
            raise TypeError("results must hold DrillResult values")
        drills = [result.drill for result in self.results]
        if len(set(drills)) != len(drills):
            raise ChecklistRefusalError(ChecklistRefusalCode.DRILL_DUPLICATE)
        if set(drills) != set(DRILL_ORDER):
            raise ChecklistRefusalError(ChecklistRefusalCode.DRILL_MISSING)

    def outcome_of(self, drill: DrillCode) -> DrillOutcome:
        if type(drill) is not DrillCode:
            raise TypeError("drill must be a DrillCode")
        return next(result.outcome for result in self.results if result.drill is drill)

    def blocking(self) -> tuple[DrillResult, ...]:
        """The drills that are not PASSED, in DRILL_ORDER, each with its recorded outcome."""
        return tuple(
            DrillResult(drill, self.outcome_of(drill))
            for drill in DRILL_ORDER
            if self.outcome_of(drill) is not DrillOutcome.PASSED
        )


@dataclass(frozen=True, slots=True)
class DeployChecklistResult:
    """What is still missing. READY_FOR_HARDENING is DATA: it grants and opens nothing."""

    verdict: ChecklistVerdict
    missing_items: tuple[ChecklistItem, ...]
    blocking_drills: tuple[DrillResult, ...]

    def __post_init__(self) -> None:
        if type(self.verdict) is not ChecklistVerdict:
            raise TypeError("verdict must be a ChecklistVerdict")
        if type(self.missing_items) is not tuple or any(
            type(item) is not ChecklistItem for item in self.missing_items
        ):
            raise TypeError("missing_items must be a native tuple of ChecklistItem")
        if type(self.blocking_drills) is not tuple or any(
            type(result) is not DrillResult for result in self.blocking_drills
        ):
            raise TypeError("blocking_drills must be a native tuple of DrillResult")
        if any(result.outcome is DrillOutcome.PASSED for result in self.blocking_drills):
            raise ChecklistRefusalError(ChecklistRefusalCode.RESULT_INCONSISTENT)
        clear = not self.missing_items and not self.blocking_drills
        if clear is not (self.verdict is ChecklistVerdict.READY_FOR_HARDENING):
            raise ChecklistRefusalError(ChecklistRefusalCode.RESULT_INCONSISTENT)


def _on_release_line(text: str) -> bool:
    return _version(text, "version")[:2] == RELEASE_LINE


def _release_in_both(facts: DeployChecklistFacts) -> bool:
    return _on_release_line(facts.core_container_version) and _on_release_line(
        facts.brain_container_version
    )


def _scripts_and_emails(facts: DeployChecklistFacts) -> bool:
    return (
        facts.router_scripts_installed
        and facts.router_test_email_received
        and facts.core_test_email_received
    )


def _export_and_restore(facts: DeployChecklistFacts) -> bool:
    return facts.off_router_export_downloaded and facts.restore_drill_passed


def _rs8(facts: DeployChecklistFacts) -> bool:
    return facts.peer_recreation is not PeerRecreationState.PENDING


def _rs7(facts: DeployChecklistFacts) -> bool:
    return facts.rs7_taken


def _ntp(facts: DeployChecklistFacts) -> bool:
    return facts.ntp_synchronized


def _hash_approved(facts: DeployChecklistFacts) -> bool:
    return facts.active_release_hash == facts.approved_release_hash


_CHECKS: Final = MappingProxyType(
    {
        ChecklistItem.RELEASE_0_3_IN_BOTH_CONTAINERS: _release_in_both,
        ChecklistItem.ROUTER_SCRIPTS_AND_TEST_EMAILS: _scripts_and_emails,
        ChecklistItem.OFF_ROUTER_EXPORT_AND_RESTORE_DRILL: _export_and_restore,
        ChecklistItem.RS8_DONE_OR_DECLINED: _rs8,
        ChecklistItem.RS7_TAKEN: _rs7,
        ChecklistItem.NTP_SYNCHRONIZED: _ntp,
        ChecklistItem.ACTIVE_HASH_IS_APPROVED: _hash_approved,
    }
)


def evaluate(facts: DeployChecklistFacts, drills: DrillRecord) -> DeployChecklistResult:
    """Report the missing checklist items and the drills that are not PASSED.

    The verdict is at most READY_FOR_HARDENING: V20, then the section 7 hardening round and
    the user's approval follow. This function never opens LIVE and its result is no approval.
    """
    if type(facts) is not DeployChecklistFacts:
        raise TypeError("facts must be a DeployChecklistFacts")
    if type(drills) is not DrillRecord:
        raise TypeError("drills must be a DrillRecord")
    missing = tuple(item for item in CHECKLIST_ORDER if not _CHECKS[item](facts))
    blocking = drills.blocking()
    verdict = (
        ChecklistVerdict.BLOCKED if missing or blocking else ChecklistVerdict.READY_FOR_HARDENING
    )
    return DeployChecklistResult(verdict, missing, blocking)
