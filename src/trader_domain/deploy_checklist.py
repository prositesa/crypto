"""Pure GO LIVE deployment checklist and drill record model (Phase 20 FN35).

This model opens nothing. It holds only facts reported by their owners (no credential, no
secret text, no I/O, no clock, no provider or router call) and says which plan items are still
missing. Its best verdict is READY_FOR_HARDENING: V20 comes next, then the section 7 hardening
round and the user's own approval. LIVE is never opened, authorized or implied by this module,
and a READY_FOR_HARDENING result is DATA, not permission.

There are eight items. Items 1-7 are the plan's GO LIVE deployment checklist (P17 PLAN FN35
:1603-1610), in plan order, as the later P17 amendments change them. Item 8 is the paired-device
assertion of SI28-R (si-design :2537), appended after them so the seven FN35 items keep their
plan order. Items 3 and 8 follow the stricter, fail-closed reading; both wait for Root's
confirmation, and relaxing either needs his recorded decision.

1. 0.3.x in every container. The FN35 text says "both containers"; that two-container prose is
   historical where superseded (P17 PLAN, ROOT/Kimi note). M§79 keeps the separate vps, brain,
   sbox and workshop containers, so there is one image version fact per container: trader-vps,
   trader-brain, trader-sbox (the same image with ROLE=sbox, si-design) and trader-workshop
   (installed in the same router visit as the 0.3.0 image import, si-design visit 2 and Q1).
   Each is a strict ``major.minor.patch`` string (the grammar of
   ``deploy/router/release_manifest.py`` ``image_version``, re-stated here because L0 never
   imports deploy code) and every one must be on the 0.3 line. Different 0.3 patch levels
   satisfy it; any other line in any container blocks, and one container on 0.3 is not enough.
2. The router scripts installed AND the test e-mails received from the router AND from core.
   Since P17 AMENDMENT 3 (FN12) core holds no sender: its test e-mail travels through the
   sbox.sock verb ``mail.send`` to the recipient of sbox's mail identity, and core never sets an
   address (si-design mail identity and the core peer verbs). The core fact therefore means that
   the test message core asked sbox to send was received.
3. The off-router exports downloaded AND a restore drill passed for each of them. P17 AMENDMENT 3
   (FN32 :1942; si-design backup :370 and C18 :231) adds sbox's own sealed export beside the
   .tbk1 export. The two exports are different files with different keys and contents. A .tbk1
   is encrypted to sbox's X25519 backup public key (:1942; C18) and holds the daily snapshot
   (P17 :1554; never a CA key, :1942). The sbox sealed export is encrypted with HKDF(tvk1) and
   holds the vault, sbox.db, the journal heads, STATE, the pins, the high-water mark and the
   consumed ids (:1942, si-design :370). The vault leaves trader-vps at SI9 (si-design :374,
   V8 :2114) and travels only in sbox's sealed export, as ``restore_plan`` states. A drill that
   restores one export exercises neither the other's key nor its contents, so both
   ``tbk1_restore_drill_passed`` and ``sbox_restore_drill_passed`` are required.
   Both halves of this item are the stricter reading. FN35 says "one off-router export
   downloaded and one restore drill passed" (:1606), written when there was one export, and
   :1942 says only that the sbox export is "pulled like .tbk1"; it does not amend the FN35
   checklist. Requiring both exports downloaded and requiring one drill per export are the same
   fail-closed reading, pending Root's confirmation; relaxing either half needs his recorded
   decision.
   Routes are not the ground for this requirement. That the sbox export is restored only
   through ``trader-safebox restore`` plus his act on the safe-box page is plan text (:1942,
   si-design :370). Whether that route covers every restore, the .tbk1 included, or a .tbk1
   stays on the root wrapper ``trader-vault backup restore <file>`` (P17 :556, :1551; the
   ``trader-vault`` wrappers run in trader-sbox, si-design :376) is the open scope question of
   P17 :1942 ("a restore runs only through ``trader-safebox restore`` and his act on the
   safe-box page (PC2-02)") and of PC2-02 (si-design :3576, Rule SF-P :365, backup :370). This
   module settles neither reading; one drill per export holds under either answer, because the
   two exports differ whatever their route.
4. RS8 done or explicitly declined (Q2): ``wizard_model.PeerRecreationState``; PENDING never
   satisfies.
5. RS7 taken.
6. NTP synchronized.
7. The active release hash equals the approved one: both are required, each exactly 64
   lowercase hex characters, compared by exact equality.
8. The paired-device table holds only his phone: his phone present and nothing else. Two
   native facts carry it: ``his_phone_paired`` (a native bool) and ``other_paired_devices`` (a
   native int, at least 0; a bool is refused). The item holds only when his phone is paired AND
   no other device is, so an empty table and a table without his phone both block; a producer
   that counts only "no device other than his phone" cannot satisfy it. SI28-R (si-design
   :2537, ADV-12) approves and rejects one SAFE_BOX release on 844 with a test device paired
   through the root wrapper and then revoked, and says that "the checklist asserts that, before
   the hardening round, the paired-device table holds only his phone".
   si-design calls SI28's own record "the exit report" (:2528, written by SI-V :2552), never
   "the checklist". The checklist evaluated just before the hardening round is this FN35 one
   (V20 :1602, acceptance :1611), and FN35 runs together with SI28 (P17 AMENDMENT 3 :1951).
   So this model holds the fact and blocks while any other device, such as a leftover test
   device that could approve a SAFE_BOX release, is still paired. This fail-closed reading
   waits for Root's confirmation; if he moves the clause to the SI28 exit report, only this
   stricter fact is removed.

The drill record holds DR-1..DR-8 and the D1-D6 deployment drills (FN35 :1601: "He runs
DR-1..DR-8 and the D1-D6 deployment drills; the results are recorded"). The codes are closed.
The plan names D4-D6 only inside "D1-D6 deployment drills", so no meaning is attached to any
drill code here. Every drill appears exactly once; NOT_RUN and FAILED both block.

DR-9 is replaced by DR-9-V (P17 AMENDMENT 2 :1929, FN29; MV29). DR-9-V is not a member and is
never recorded or requested here. DrillCode D1-D6 are only FN35's "D1-D6 deployment drills":
DR-9-V's own steps D0-D8 (mv-design :1920-1929; P17 AMENDMENT 2 :1929) are neither recorded
nor accepted here, although their labels overlap. P17 AMENDMENT 4 (KRAKEN, kr-design
:2415-2434, which exists only in kr-design) adds "FN35: the rehearsal with four venues" and
"FN29: DR-9-V for Kraken"; they belong to the rehearsal and to FN29, and neither is a
checklist item or a drill code here. FN35 runs together with SI28 (P17 AMENDMENT 3 :1951);
SI28's drills are SI28's own record (its exit report), not members of this one.
"""

from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from trader_domain.wizard_model import PeerRecreationState

RELEASE_LINE: Final = (0, 3)
"""The ``(major, minor)`` every container must run: the plan's "0.3.x"."""

HASH_HEX_LENGTH: Final = 64
_HEX: Final = frozenset("0123456789abcdef")
_DIGITS: Final = frozenset("0123456789")
_VERSION_PARTS: Final = 3
_VERSION_PART_MAX_DIGITS: Final = 5


class ChecklistItem(StrEnum):
    """The eight checklist items: FN35's seven in plan order, then SI28-R's paired-device item.

    Fixed codes, no free text.
    """

    RELEASE_0_3_IN_EVERY_CONTAINER = "RELEASE_0_3_IN_EVERY_CONTAINER"
    ROUTER_SCRIPTS_AND_TEST_EMAILS = "ROUTER_SCRIPTS_AND_TEST_EMAILS"
    OFF_ROUTER_EXPORT_AND_RESTORE_DRILL = "OFF_ROUTER_EXPORT_AND_RESTORE_DRILL"
    RS8_DONE_OR_DECLINED = "RS8_DONE_OR_DECLINED"
    RS7_TAKEN = "RS7_TAKEN"
    NTP_SYNCHRONIZED = "NTP_SYNCHRONIZED"
    ACTIVE_HASH_IS_APPROVED = "ACTIVE_HASH_IS_APPROVED"
    PAIRED_DEVICES_ONLY_HIS_PHONE = "PAIRED_DEVICES_ONLY_HIS_PHONE"


CHECKLIST_ORDER: Final[tuple[ChecklistItem, ...]] = (
    ChecklistItem.RELEASE_0_3_IN_EVERY_CONTAINER,
    ChecklistItem.ROUTER_SCRIPTS_AND_TEST_EMAILS,
    ChecklistItem.OFF_ROUTER_EXPORT_AND_RESTORE_DRILL,
    ChecklistItem.RS8_DONE_OR_DECLINED,
    ChecklistItem.RS7_TAKEN,
    ChecklistItem.NTP_SYNCHRONIZED,
    ChecklistItem.ACTIVE_HASH_IS_APPROVED,
    ChecklistItem.PAIRED_DEVICES_ONLY_HIS_PHONE,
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


class ChecklistRefusalCode(StrEnum):
    VERSION_GRAMMAR = "VERSION_GRAMMAR"
    HASH_GRAMMAR = "HASH_GRAMMAR"
    PAIRED_DEVICE_COUNT = "PAIRED_DEVICE_COUNT"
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
    return text == "0" or not text.startswith("0")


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


def _device_count(value: object) -> int:
    """Item 8's count of paired devices other than his phone: a native int, at least 0."""
    if type(value) is not int:
        raise TypeError("other_paired_devices must be a native int")
    if value < 0:
        raise ChecklistRefusalError(ChecklistRefusalCode.PAIRED_DEVICE_COUNT)
    return value


@dataclass(frozen=True, slots=True, kw_only=True)
class DeployChecklistFacts:
    """The checklist facts; every one is a required keyword, so none is ever assumed."""

    vps_container_version: str
    brain_container_version: str
    sbox_container_version: str
    workshop_container_version: str
    router_scripts_installed: bool
    router_test_email_received: bool
    core_test_email_received: bool
    tbk1_export_downloaded: bool
    sbox_export_downloaded: bool
    tbk1_restore_drill_passed: bool
    sbox_restore_drill_passed: bool
    peer_recreation: PeerRecreationState
    rs7_taken: bool
    ntp_synchronized: bool
    active_release_hash: str
    approved_release_hash: str
    his_phone_paired: bool
    other_paired_devices: int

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
        _device_count(self.other_paired_devices)


_VERSION_FIELDS: Final = (
    "vps_container_version",
    "brain_container_version",
    "sbox_container_version",
    "workshop_container_version",
)
_BOOL_FIELDS: Final = (
    "router_scripts_installed",
    "router_test_email_received",
    "core_test_email_received",
    "tbk1_export_downloaded",
    "sbox_export_downloaded",
    "tbk1_restore_drill_passed",
    "sbox_restore_drill_passed",
    "rs7_taken",
    "ntp_synchronized",
    "his_phone_paired",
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
        # equality, not identity: the type check above is then the only refusal of a str code
        return next(result.outcome for result in self.results if result.drill == drill)

    def blocking(self) -> tuple[DrillResult, ...]:
        """The drills that are not PASSED, in DRILL_ORDER, each with its recorded outcome."""
        return tuple(
            DrillResult(drill, self.outcome_of(drill))
            for drill in DRILL_ORDER
            if self.outcome_of(drill) is not DrillOutcome.PASSED
        )


def _once_each_in_order(codes: tuple[object, ...], order: tuple[object, ...]) -> bool:
    """Every code at most once and in the fixed order: their positions strictly increase."""
    positions = [order.index(code) for code in codes]
    return positions == sorted(set(positions))


@dataclass(frozen=True, slots=True)
class DeployChecklistResult:
    """What is still missing. READY_FOR_HARDENING is DATA: it grants and opens nothing.

    The missing items follow CHECKLIST_ORDER and the blocking drills DRILL_ORDER, each code at
    most once, exactly as ``evaluate`` reports them; any other result is RESULT_INCONSISTENT.
    """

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
        if not _once_each_in_order(self.missing_items, CHECKLIST_ORDER):
            raise ChecklistRefusalError(ChecklistRefusalCode.RESULT_INCONSISTENT)
        blocking_codes = tuple(result.drill for result in self.blocking_drills)
        if not _once_each_in_order(blocking_codes, DRILL_ORDER):
            raise ChecklistRefusalError(ChecklistRefusalCode.RESULT_INCONSISTENT)
        if any(result.outcome is DrillOutcome.PASSED for result in self.blocking_drills):
            raise ChecklistRefusalError(ChecklistRefusalCode.RESULT_INCONSISTENT)
        clear = not self.missing_items and not self.blocking_drills
        if clear is not (self.verdict is ChecklistVerdict.READY_FOR_HARDENING):
            raise ChecklistRefusalError(ChecklistRefusalCode.RESULT_INCONSISTENT)


def _on_release_line(text: str) -> bool:
    return _version(text, "version")[:2] == RELEASE_LINE


def _container_versions(facts: DeployChecklistFacts) -> tuple[str, ...]:
    """One image version per container: trader-vps, trader-brain, trader-sbox, trader-workshop."""
    return (
        facts.vps_container_version,
        facts.brain_container_version,
        facts.sbox_container_version,
        facts.workshop_container_version,
    )


def _release_in_every_container(facts: DeployChecklistFacts) -> bool:
    return all(_on_release_line(version) for version in _container_versions(facts))


def _scripts_and_emails(facts: DeployChecklistFacts) -> bool:
    return (
        facts.router_scripts_installed
        and facts.router_test_email_received
        and facts.core_test_email_received
    )


def _exports_and_restore(facts: DeployChecklistFacts) -> bool:
    """Both exports downloaded and one passed restore drill per export (item 3)."""
    return (
        facts.tbk1_export_downloaded
        and facts.sbox_export_downloaded
        and facts.tbk1_restore_drill_passed
        and facts.sbox_restore_drill_passed
    )


def _rs8(facts: DeployChecklistFacts) -> bool:
    return facts.peer_recreation is not PeerRecreationState.PENDING


def _rs7(facts: DeployChecklistFacts) -> bool:
    return facts.rs7_taken


def _ntp(facts: DeployChecklistFacts) -> bool:
    return facts.ntp_synchronized


def _hash_approved(facts: DeployChecklistFacts) -> bool:
    return facts.active_release_hash == facts.approved_release_hash


def _paired_devices(facts: DeployChecklistFacts) -> bool:
    """Item 8: his phone present and nothing else; an empty table blocks."""
    return facts.his_phone_paired and facts.other_paired_devices == 0


_CHECKS: Final = MappingProxyType(
    {
        ChecklistItem.RELEASE_0_3_IN_EVERY_CONTAINER: _release_in_every_container,
        ChecklistItem.ROUTER_SCRIPTS_AND_TEST_EMAILS: _scripts_and_emails,
        ChecklistItem.OFF_ROUTER_EXPORT_AND_RESTORE_DRILL: _exports_and_restore,
        ChecklistItem.RS8_DONE_OR_DECLINED: _rs8,
        ChecklistItem.RS7_TAKEN: _rs7,
        ChecklistItem.NTP_SYNCHRONIZED: _ntp,
        ChecklistItem.ACTIVE_HASH_IS_APPROVED: _hash_approved,
        ChecklistItem.PAIRED_DEVICES_ONLY_HIS_PHONE: _paired_devices,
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
