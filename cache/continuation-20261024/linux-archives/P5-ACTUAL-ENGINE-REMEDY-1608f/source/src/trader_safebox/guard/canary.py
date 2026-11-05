"""The canary state, the drill set's slot, the PASS evidence and release_suspect (SI6).

Owner document: .cache/si-design/PLAN.md section 4.13 ("Canary": the evidence venue, G16's
    limits, the DRILL SET at canary start (N = 3, 5 for EXEC_QUALITY, 4 for PROTECTION; real
    lifecycles that complete first count), PASS from sbox's own records (the drill set, at least
    1 h, the kind counters, zero categorical refusals, zero release-attributable backstop
    firings, zero HUMAN-only trips, a venue 4xx rate of at most 2%, a healthy heartbeat),
    VOID_MARKET
    for a HUMAN-only trip from a MARKET_BACKSTOP liquidation, USER_ABORTED; rollback trigger S1
    published as release_suspect, C30), section 4.5 (G16; "Attribution": MARKET_BACKSTOP and
    GUARD_MODEL_DRIFT are never SUSPECT or S1) and task SI6 ("canary state, the drill-set slot
    and evidence; a categorical refusal marks the release SUSPECT").
Filled in: task SI6 of the SAFE BOX plan.

Pure: time is an input. ``CanaryBook.state()`` is the rules' CanaryState and ``suspect`` the
ReleaseSuspect of GuardFacts.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from trader_safebox.codes import GuardCode, RefusalKind, kind_of
from trader_safebox.guard.backstops import Attribution
from trader_safebox.guard.rules import CANARY_POSITIONS, CanaryPolicy, CanaryState
from trader_safebox.wire import ReleaseSuspect, Venue

NS_PER_SECOND: Final = 1_000_000_000
MIN_CANARY_NS: Final = 3_600 * NS_PER_SECOND
MAX_4XX_RATE: Final = Decimal("0.02")
RECON_PASSES: Final = 12
RISK_DECISIONS: Final = 50
EXEC_FILLS_PER_LIFECYCLE: Final = 2
PROTECTION_PLACEMENTS_PER_LIFECYCLE: Final = 3
HTTP_4XX_LOW: Final = 400
HTTP_5XX_LOW: Final = 500


class ChangeKind(StrEnum):
    """The kind of the CORE change under canary (it sets N and the counters)."""

    RISK_LOGIC = "RISK_LOGIC"
    RECON = "RECON"
    EXEC_QUALITY = "EXEC_QUALITY"
    PROTECTION = "PROTECTION"
    OTHER = "OTHER"


DRILL_N: Final[Mapping[ChangeKind, int]] = MappingProxyType(
    {
        ChangeKind.RISK_LOGIC: 3,
        ChangeKind.RECON: 3,
        ChangeKind.EXEC_QUALITY: 5,
        ChangeKind.PROTECTION: 4,
        ChangeKind.OTHER: 3,
    }
)


class Verdict(StrEnum):
    """Where a canary stands."""

    RUNNING = "RUNNING"
    PASS = "PASS"  # noqa: S105 - the verdict word of 4.13, not a password
    FAILED = "FAILED"
    VOID_MARKET = "VOID_MARKET"
    USER_ABORTED = "USER_ABORTED"


@dataclass(slots=True)
class _Evidence:
    lifecycles: int = 0
    fills: int = 0
    placements: int = 0
    decisions: int = 0
    recon_passes: int = 0
    recon_full: int = 0
    requests: int = 0
    rejections_4xx: int = 0
    categorical: int = 0
    s1_firings: int = 0
    market_backstops: int = 0
    human_trips: int = 0


@dataclass(slots=True)
class CanaryBook:
    """One CORE release in CANARY at a time, and the release_suspect of the active release."""

    other_venues: CanaryPolicy = CanaryPolicy.TRADE_AT_CAP
    release_id: str | None = None
    kind: ChangeKind = ChangeKind.OTHER
    evidence_venue: Venue | None = None
    started_ns: int | None = None
    drill_slot_reserved: bool = False
    opened: dict[Venue, int] = field(default_factory=dict)
    evidence: _Evidence = field(default_factory=_Evidence)
    verdict: Verdict | None = None
    suspect: ReleaseSuspect | None = None
    active_release: str | None = None
    heartbeat_ok: bool = True

    # --- life cycle ------------------------------------------------------------------------------

    def activate(self, release_id: str) -> None:
        """A release became active (any class): release_suspect starts empty for it."""
        self.active_release, self.suspect = release_id, None

    def start(self, release_id: str, kind: ChangeKind, evidence_venue: Venue, at_ns: int) -> None:
        """The sbgk CANARY token: G16 applies and the drill set's slot is reserved."""
        self.activate(release_id)
        self.release_id, self.kind, self.evidence_venue = release_id, kind, evidence_venue
        self.started_ns, self.drill_slot_reserved = at_ns, True
        self.opened, self.evidence, self.verdict = {}, _Evidence(), Verdict.RUNNING

    def end(self, verdict: Verdict) -> None:
        """PROMOTE (PASS) lifts G16 with no restart; every other end too."""
        self.verdict = verdict
        self.release_id, self.evidence_venue, self.started_ns = None, None, None
        self.drill_slot_reserved = False

    def user_abort(self) -> None:
        """His rollback during a canary: USER_ABORTED, re-queued, not failed."""
        if self.release_id is not None:
            self.end(Verdict.USER_ABORTED)

    @property
    def active(self) -> bool:
        return self.release_id is not None

    def state(self) -> CanaryState:
        return CanaryState(
            active=self.active,
            evidence_venue=self.evidence_venue,
            drill_slot_reserved=self.drill_slot_reserved,
            other_venues=self.other_venues,
            opened=MappingProxyType(dict(self.opened)),
        )

    # --- records -------------------------------------------------------------------------------

    def opened_position(self, venue: Venue, *, drill: bool, manual: bool) -> None:
        """A position opened under the canary (MANUAL does not count, G16)."""
        if not self.active or manual:
            return
        self.opened[venue] = self.opened.get(venue, 0) + 1
        if drill and venue is self.evidence_venue:
            self.drill_slot_reserved = False

    def lifecycle(self, *, fills: int, placements: int, stop_verified: bool) -> None:
        """A drill or real lifecycle completed (MV29 D2-D8), with its exchange stop verified
        within protect.verify_deadline_ms or not."""
        if not self.active or not stop_verified:
            return
        self.evidence.lifecycles += 1
        self.evidence.fills += fills
        self.evidence.placements += placements
        if self.evidence.lifecycles >= DRILL_N[self.kind]:
            self.drill_slot_reserved = False

    def decision(self) -> None:
        self.evidence.decisions += 1

    def recon_pass(self, *, full: bool) -> None:
        self.evidence.recon_passes += 1
        self.evidence.recon_full += int(full)

    def venue_answer(self, status: int) -> None:
        self.evidence.requests += 1
        if HTTP_4XX_LOW <= status < HTTP_5XX_LOW:
            self.evidence.rejections_4xx += 1

    def refusal(self, code: GuardCode, at_ns: int) -> None:
        """A guard refusal of core. A categorical one (classified by the snapshot rule) marks
        the active release SUSPECT (rollback trigger S1) and fails PASS; a race one does not."""
        if kind_of(code) is not RefusalKind.CATEGORICAL:
            return
        self.evidence.categorical += 1
        self._suspect("CATEGORICAL_REFUSAL:" + code.value, at_ns)

    def backstop(self, attribution: Attribution, at_ns: int) -> None:
        """A backstop firing: only S1 counts against the release (QR2-07)."""
        if attribution is Attribution.S1:
            self.evidence.s1_firings += 1
            self._suspect("BACKSTOP_S1", at_ns)
        elif attribution is Attribution.MARKET_BACKSTOP:
            self.evidence.market_backstops += 1

    def human_trip(self, *, market_backstop_liquidation: bool, at_ns: int) -> None:
        """A HUMAN-only trip: from a MARKET_BACKSTOP liquidation it voids the canary
        (VOID_MARKET, re-queued); any other fails PASS and is S1."""
        if market_backstop_liquidation:
            if self.active:
                self.end(Verdict.VOID_MARKET)
            return
        self.evidence.human_trips += 1
        self._suspect("HUMAN_ONLY_TRIP", at_ns)

    def mark_suspect(self, trigger: str, at_ns: int) -> None:
        """Any other S1 trigger sbox evaluates (C30)."""
        self._suspect(trigger, at_ns)

    def _suspect(self, trigger: str, at_ns: int) -> None:
        if self.active_release is None or self.suspect is not None:
            return
        self.suspect = ReleaseSuspect(release_id=self.active_release, trigger=trigger, at_ns=at_ns)

    # --- PASS ----------------------------------------------------------------------------------

    def _counters(self) -> bool:
        evidence, kind = self.evidence, self.kind
        if kind is ChangeKind.RISK_LOGIC:
            return evidence.decisions >= RISK_DECISIONS
        if kind is ChangeKind.RECON:
            return evidence.recon_passes >= RECON_PASSES and evidence.recon_full >= 1
        if kind is ChangeKind.EXEC_QUALITY:
            return evidence.fills >= DRILL_N[kind] * EXEC_FILLS_PER_LIFECYCLE
        if kind is ChangeKind.PROTECTION:
            return evidence.placements >= DRILL_N[kind] * PROTECTION_PLACEMENTS_PER_LIFECYCLE
        return True

    def judge(self, now_ns: int) -> Verdict | None:
        """PASS from sbox's own records, FAILED on a release-attributable fault, else RUNNING."""
        if not self.active or self.started_ns is None:
            return self.verdict
        evidence = self.evidence
        if evidence.categorical or evidence.s1_firings or evidence.human_trips:
            self.end(Verdict.FAILED)
            return Verdict.FAILED
        rate_ok = (
            evidence.requests == 0
            or Decimal(evidence.rejections_4xx) / Decimal(evidence.requests) <= MAX_4XX_RATE
        )
        ready = (
            evidence.lifecycles >= DRILL_N[self.kind]
            and now_ns - self.started_ns >= MIN_CANARY_NS
            and self._counters()
            and rate_ok
            and self.heartbeat_ok
        )
        if ready:
            self.end(Verdict.PASS)
            return Verdict.PASS
        return Verdict.RUNNING

    def max_positions(self) -> int:
        return CANARY_POSITIONS
