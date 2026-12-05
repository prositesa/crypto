"""P5 E16 LiveGate (plan 4.2 with AMENDMENT 5): the per-dispatch licence of LIVE risk.

A LIVE risk-increasing dispatch needs ALL seven conditions:
  (1) live_lock_open(passed, phase.live_requires): phase_gate rows 1..19 passed;
  (2) a LiveAuthorization (lva_) held in this process, the venue's vau_ (C12) and
      GuardFacts.live_on;
  (3) CeilingView.sha256 == GuardFacts.ceiling_set_sha256 == the consent record's current
      ceiling_set_sha256 (AMENDMENT 5; replaces tighter_or_equal against a GO LIVE-time set);
  (4) no STOP LIVE and no EMERGENCY;
  (5) no NTC.WITHDRAWAL_PERMISSION_DETECTED;
  (6) the entry gate open;
  (7) for MANUAL origin, the user's own paired-device request.
Otherwise the intent is REJECTED with NTC.LIVE_NOT_AUTHORIZED or the specific code, and it is
never re-routed to another book. A risk-reducing intent and every non-LIVE book are not gated
here: protection and reductions of LIVE positions continue with live_authorized false (C-36,
D-15). A missing or failing phase producer counts as a closed lock (fail closed).
"""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Final, Protocol

from trader.config.phase_gate import live_lock_open
from trader.sys.control.authority import AuthorityState
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import IntentEffect, IntentOrigin, RiskBook
from trader_domain.venues import VenueId


class LiveGateError(ValueError):
    """Malformed gate input; the caller treats it as a refusal."""


class PassedPhaseSource(Protocol):
    """The recorded passed phase_gate rows, read again for every check; None is unknown."""

    async def passed_phases(self, *, deadline_ns: int) -> tuple[int, ...] | None: ...


class LiveCondition(StrEnum):
    """The seven conditions of plan 4.2, in order."""

    LOCK_OPEN = "LOCK_OPEN"
    AUTHORIZED = "AUTHORIZED"
    CEILINGS_ATTESTED = "CEILINGS_ATTESTED"
    NOT_STOPPED = "NOT_STOPPED"
    NO_WITHDRAWAL_PERMISSION = "NO_WITHDRAWAL_PERMISSION"
    ENTRY_GATE_OPEN = "ENTRY_GATE_OPEN"
    MANUAL_PAIRED = "MANUAL_PAIRED"


CONDITIONS: Final = tuple(LiveCondition)


@dataclass(frozen=True, slots=True, kw_only=True)
class LiveGateFacts:
    """The raw facts the seven conditions are computed from."""

    lock_open: bool
    live_authorized: bool
    venue_authorized: bool
    guard_live_on: bool
    ceiling_view_sha256: str | None
    guard_ceiling_set_sha256: str | None
    consent_ceiling_set_sha256: str | None
    stop_live: bool
    emergency: bool
    withdrawal_permission_detected: bool
    entry_gate_code: RiskCode | None
    origin: IntentOrigin
    paired_device_request: bool

    def __post_init__(self) -> None:
        flags = (
            self.lock_open,
            self.live_authorized,
            self.venue_authorized,
            self.guard_live_on,
            self.stop_live,
            self.emergency,
            self.withdrawal_permission_detected,
            self.paired_device_request,
        )
        if any(type(flag) is not bool for flag in flags):
            raise LiveGateError("LiveGate flags are native bools")
        if self.entry_gate_code is not None and type(self.entry_gate_code) is not RiskCode:
            raise LiveGateError("entry_gate_code is a RiskCode or None (open)")
        if type(self.origin) is not IntentOrigin:
            raise LiveGateError("origin must be an IntentOrigin")

    def conditions(self) -> Mapping[LiveCondition, bool]:
        attested = (
            self.ceiling_view_sha256 is not None
            and self.ceiling_view_sha256
            == self.guard_ceiling_set_sha256
            == self.consent_ceiling_set_sha256
        )
        return {
            LiveCondition.LOCK_OPEN: self.lock_open,
            LiveCondition.AUTHORIZED: (
                self.live_authorized and self.venue_authorized and self.guard_live_on
            ),
            LiveCondition.CEILINGS_ATTESTED: attested,
            LiveCondition.NOT_STOPPED: not self.stop_live and not self.emergency,
            LiveCondition.NO_WITHDRAWAL_PERMISSION: not self.withdrawal_permission_detected,
            LiveCondition.ENTRY_GATE_OPEN: self.entry_gate_code is None,
            LiveCondition.MANUAL_PAIRED: (
                self.origin is not IntentOrigin.MANUAL or self.paired_device_request
            ),
        }


@dataclass(frozen=True, slots=True, kw_only=True)
class LiveGateVerdict:
    """``licensed`` only when the intent is not gated or every condition holds."""

    licensed: bool
    gated: bool
    failed: tuple[LiveCondition, ...]
    code: RiskCode | None


_NOT_GATED: Final = LiveGateVerdict(licensed=True, gated=False, failed=(), code=None)


def _code(facts: LiveGateFacts, failed: tuple[LiveCondition, ...]) -> RiskCode:
    """The specific code where one exists, else NTC.LIVE_NOT_AUTHORIZED."""
    if LiveCondition.NOT_STOPPED in failed:
        return RiskCode.EMERGENCY_ACTIVE if facts.emergency else RiskCode.STOP_LIVE_ACTIVE
    if LiveCondition.NO_WITHDRAWAL_PERMISSION in failed:
        return RiskCode.WITHDRAWAL_PERMISSION_DETECTED
    if LiveCondition.ENTRY_GATE_OPEN in failed and facts.entry_gate_code is not None:
        return facts.entry_gate_code
    return RiskCode.LIVE_NOT_AUTHORIZED


def gated(book: RiskBook, effect: IntentEffect) -> bool:
    """Only a LIVE risk-increasing intent is gated; anything unrecognised is gated."""
    if type(book) is not RiskBook or type(effect) is not IntentEffect:
        return True
    return book is RiskBook.LIVE and effect is not IntentEffect.RISK_REDUCING


def evaluate(
    *, book: RiskBook, effect: IntentEffect, facts: LiveGateFacts | None
) -> LiveGateVerdict:
    """The pure decision: the licence only on the all-true row (LG-1)."""
    if not gated(book, effect):
        return _NOT_GATED
    if type(facts) is not LiveGateFacts:
        return LiveGateVerdict(
            licensed=False, gated=True, failed=CONDITIONS, code=RiskCode.LIVE_NOT_AUTHORIZED
        )
    held = facts.conditions()
    failed = tuple(condition for condition in CONDITIONS if not held[condition])
    if not failed:
        return LiveGateVerdict(licensed=True, gated=True, failed=(), code=None)
    return LiveGateVerdict(licensed=False, gated=True, failed=failed, code=_code(facts, failed))


@dataclass(frozen=True, slots=True, kw_only=True)
class DispatchContext:
    """What the dispatch asks: its book, effect, venue and origin."""

    book: RiskBook
    effect: IntentEffect
    venue: VenueId
    origin: IntentOrigin
    paired_device_request: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class OperatingView:
    """The guard and Phase 4 facts at dispatch; ``entry_gate_code`` None means open."""

    guard_live_on: bool
    guard_ceiling_set_sha256: str | None
    consent_ceiling_set_sha256: str | None
    ceiling_view_sha256: str | None
    withdrawal_permission_detected: bool
    entry_gate_code: RiskCode | None


class LiveGate:
    """Reads the phase producer and AuthorityState for every check; holds no licence."""

    def __init__(
        self, *, authority: AuthorityState, phases: PassedPhaseSource | None, live_requires: int
    ) -> None:
        if type(authority) is not AuthorityState:
            raise LiveGateError("LiveGate needs the AuthorityState")
        if type(live_requires) is not int:
            raise LiveGateError("live_requires must be a native int")
        self._authority = authority
        self._phases = phases
        self._live_requires = live_requires

    async def lock_open(self, *, deadline_ns: int) -> bool:
        """(1): a missing, failing or malformed producer is a closed lock."""
        if self._phases is None:
            return False
        try:
            passed = await self._phases.passed_phases(deadline_ns=deadline_ns)
        except Exception:  # noqa: BLE001 - an unreadable phase_gate is never an open lock
            return False
        if type(passed) is not tuple or any(type(phase) is not int for phase in passed):
            return False
        return live_lock_open(passed, self._live_requires)

    async def check(
        self, context: DispatchContext, view: OperatingView, *, deadline_ns: int
    ) -> LiveGateVerdict:
        if type(context) is not DispatchContext or type(view) is not OperatingView:
            return evaluate(book=RiskBook.LIVE, effect=IntentEffect.RISK_INCREASING, facts=None)
        if not gated(context.book, context.effect):
            return _NOT_GATED
        authority = self._authority
        authority.check_ceilings(
            ceiling_view_sha256=view.ceiling_view_sha256,
            guard_ceiling_set_sha256=view.guard_ceiling_set_sha256,
            consent_ceiling_set_sha256=view.consent_ceiling_set_sha256,
        )
        facts = LiveGateFacts(
            lock_open=await self.lock_open(deadline_ns=deadline_ns),
            live_authorized=authority.live_authorized,
            venue_authorized=authority.venue_authorized(context.venue),
            guard_live_on=view.guard_live_on is True,
            ceiling_view_sha256=view.ceiling_view_sha256,
            guard_ceiling_set_sha256=view.guard_ceiling_set_sha256,
            consent_ceiling_set_sha256=view.consent_ceiling_set_sha256,
            stop_live=authority.stop_live_active,
            emergency=authority.emergency_active,
            withdrawal_permission_detected=view.withdrawal_permission_detected is not False,
            entry_gate_code=view.entry_gate_code,
            origin=context.origin,
            paired_device_request=context.paired_device_request is True,
        )
        return evaluate(book=context.book, effect=context.effect, facts=facts)
