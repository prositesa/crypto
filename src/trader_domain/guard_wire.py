"""The L0 mirror of the safe-box wire: the frame schemas v1 that core codes against (L0).

Owner document: .cache/si-design/PLAN.md conflict C28 ("nothing in trader* imports
    trader_safebox ... The wire schema is mirrored in L0 (trader_domain/guard_wire.py) and pinned
    by a parity test in tests/safebox"), sections 4.4, 4.5 and 4.7, section 6.A (P4 AMENDMENT 8
    section 2: the exact fields of CeilingView and GuardFacts that Phase 4 consumes) and task SI0.
Filled in: task SI0 of the SAFE BOX plan, before Phase 4 task R8 (P4 AMENDMENT 8: "R8 starts only
    after task SI0 of that plan has landed") and Phase 5 task E0.

This module is the MIRROR of ``trader_safebox.wire`` and ``trader_safebox.codes``; it never
imports them (contract AR-SB-02). tests/safebox/test_wire_parity.py keeps the two equal in both
directions: the same records with the same fields in the same order and the same types, the same
enum values, the same GUARD codes with the same kinds, and the same canonical bytes for the same
value. Where the safe box has a venue (``Venue``) or a contract family (``Family``) of its own,
this mirror uses the L0 enums ``venues.VenueId`` and ``contract_family.ContractFamily``, whose
values the parity test requires to be equal. Kraken (si-design C25 and 6.D) is a member of both
since Kraken task KR0; the per-venue maps are keyed by ``VenueId``.

The codec writes with ``canonical_json.canonical_bytes`` and reads with
``canonical_json.loads_strict`` (one canonical encoder for the program, GL 4.1), and refuses
exactly what ``trader_safebox.wire`` refuses: a float, NaN, an infinity, an out-of-bounds Decimal,
a lone surrogate, a duplicate key, a missing or unknown field, a value of the wrong type, an
unknown enum value, a top-level type that is not a wire record, and bytes that are not exactly the
canonical form of the value they decode to.

Types and codecs only: no I/O, no clock, no rule of the guard.
"""

import types
import typing
from collections.abc import Callable, Mapping
from dataclasses import dataclass, is_dataclass
from decimal import Decimal, InvalidOperation
from enum import Enum, StrEnum
from functools import cache
from typing import Final

from trader_domain.canonical_json import (
    MAX_NESTING,
    CanonicalJsonError,
    canonical_bytes,
    loads_strict,
)
from trader_domain.contract_family import ContractFamily, decimal_text
from trader_domain.venues import VenueId

__all__ = [
    "GUARD_CODE_KINDS",
    "MAX_ANSWER_BYTES",
    "MAX_NESTING",
    "RECORD_TYPES",
    "AttestFrame",
    "AuthorityKind",
    "AuthoritySide",
    "AuthorityStatementV1",
    "B3Steps",
    "BandToleranceRule",
    "CallKind",
    "CanaryFacts",
    "CeilingKey",
    "CeilingView",
    "ContractFamily",
    "FaultPhase",
    "GateEffect",
    "GateEnvelope",
    "GateOrigin",
    "GateOutcome",
    "GateOutcomeKind",
    "GateRefusal",
    "GlobalSteps",
    "GuardCode",
    "GuardFacts",
    "HumanResume",
    "HumanResumeKind",
    "Ladder",
    "LadderScope",
    "LadderStep",
    "LiquidityLimits",
    "MarginMode",
    "NotReadyReason",
    "PermissionState",
    "PositionFact",
    "RefusalKind",
    "RegisteredAuthority",
    "ReleaseSuspect",
    "SentAnswer",
    "StepsPending",
    "VenueGuardFacts",
    "VenueId",
    "VenueSteps",
    "VenueSwitch",
    "VenueSwitchState",
    "WireError",
    "WriteRequest",
    "decode",
    "encode",
    "kind_of",
]

MAX_ANSWER_BYTES: Final = 64 * 1024
"""si-design 4.7: the attest frame carries ``answer_bytes`` of at most 64 KiB."""

_NONE_TYPE: Final = type(None)


class WireError(ValueError):
    """A value has no wire form, or bytes are not one canonical wire record."""


class RefusalKind(StrEnum):
    """Whether a refusal counts against the requesting release (si-design 4.5, 6.A R8)."""

    CATEGORICAL = "CATEGORICAL"
    RACE = "RACE"


class GuardCode(StrEnum):
    """Every refusal code of the ceiling guard (si-design 4.5 and 6.D). Append-only."""

    # --- categorical (6.A R8: the kinds that trip GUARD_DISAGREE) ---
    ALLOWLIST = "GUARD.ALLOWLIST"
    ENVELOPE_MISMATCH = "GUARD.ENVELOPE_MISMATCH"
    FORM = "GUARD.FORM"
    ISOLATED_ONLY = "GUARD.ISOLATED_ONLY"
    STOP_SIDE = "GUARD.STOP_SIDE"
    NO_BRAIN_AUTHORITY = "GUARD.NO_BRAIN_AUTHORITY"
    AUTHORITY_UNATTESTED = "GUARD.AUTHORITY_UNATTESTED"
    AUTHORITY_VETOED = "GUARD.AUTHORITY_VETOED"
    AUTHORITY_REUSED = "GUARD.AUTHORITY_REUSED"
    RISK_PER_TRADE = "GUARD.RISK_PER_TRADE"
    LEVERAGE = "GUARD.LEVERAGE"
    LIQUIDATION_BUFFER = "GUARD.LIQUIDATION_BUFFER"
    PROTECTION_FLOOR = "GUARD.PROTECTION_FLOOR"
    SETTING = "GUARD.SETTING"
    CANCEL_UNKNOWN = "GUARD.CANCEL_UNKNOWN"
    # --- the _RACE twins of the snapshot rule (4.5: "<CODE>_RACE") ---
    STOP_SIDE_RACE = "GUARD.STOP_SIDE_RACE"
    NO_BRAIN_AUTHORITY_RACE = "GUARD.NO_BRAIN_AUTHORITY_RACE"
    AUTHORITY_UNATTESTED_RACE = "GUARD.AUTHORITY_UNATTESTED_RACE"
    AUTHORITY_VETOED_RACE = "GUARD.AUTHORITY_VETOED_RACE"
    RISK_PER_TRADE_RACE = "GUARD.RISK_PER_TRADE_RACE"
    LEVERAGE_RACE = "GUARD.LEVERAGE_RACE"
    LIQUIDATION_BUFFER_RACE = "GUARD.LIQUIDATION_BUFFER_RACE"
    PROTECTION_FLOOR_RACE = "GUARD.PROTECTION_FLOOR_RACE"
    SETTING_RACE = "GUARD.SETTING_RACE"
    # --- race kinds (6.A R8: "Race kinds never count") ---
    VIEW_STALE = "GUARD.VIEW_STALE"
    UNRESTORED = "GUARD.UNRESTORED"
    RATE = "GUARD.RATE"
    WEIGHT = "GUARD.WEIGHT"
    CANCEL_TERMINAL = "GUARD.CANCEL_TERMINAL"
    FEE_ABOVE_CEILING = "GUARD.FEE_ABOVE_CEILING"
    HEADROOM_DAILY = "GUARD.HEADROOM_DAILY"
    HEADROOM_DRAWDOWN = "GUARD.HEADROOM_DRAWDOWN"
    HEADROOM_TOTAL = "GUARD.HEADROOM_TOTAL"
    HEADROOM_GAP = "GUARD.HEADROOM_GAP"
    FAST_BUDGET = "GUARD.FAST_BUDGET"
    FUNDING_RESERVE = "GUARD.FUNDING_RESERVE"
    LATCHED = "GUARD.LATCHED"
    OPEN_POSITIONS = "GUARD.OPEN_POSITIONS"
    PRICE_BAND = "GUARD.PRICE_BAND"
    LIQUIDITY = "GUARD.LIQUIDITY"
    CANARY = "GUARD.CANARY"
    CLIMB_STEP = "GUARD.CLIMB_STEP"
    LIVE_OFF = "GUARD.LIVE_OFF"
    HALT = "GUARD.HALT"
    VENUE_STOPPED = "GUARD.VENUE_STOPPED"
    PERMISSION = "GUARD.PERMISSION"
    STOP_SIDE_MARK = "GUARD.STOP_SIDE_MARK"
    AUTHORITY_EXPIRED = "GUARD.AUTHORITY_EXPIRED"
    SETTING_NOT_FLAT = "GUARD.SETTING_NOT_FLAT"
    LEVERAGE_UNKNOWN = "GUARD.LEVERAGE_UNKNOWN"
    LEVERAGE_CHANGED = "GUARD.LEVERAGE_CHANGED"
    BRACKET_CHANGED = "GUARD.BRACKET_CHANGED"
    ENVELOPE_STALE = "GUARD.ENVELOPE_STALE"
    VIEW_UNEXPECTED_COLLATERAL = "GUARD.VIEW_UNEXPECTED_COLLATERAL"


_CATEGORICAL: Final = frozenset(
    {
        GuardCode.ALLOWLIST,
        GuardCode.ENVELOPE_MISMATCH,
        GuardCode.FORM,
        GuardCode.ISOLATED_ONLY,
        GuardCode.STOP_SIDE,
        GuardCode.NO_BRAIN_AUTHORITY,
        GuardCode.AUTHORITY_UNATTESTED,
        GuardCode.AUTHORITY_VETOED,
        GuardCode.AUTHORITY_REUSED,
        GuardCode.RISK_PER_TRADE,
        GuardCode.LEVERAGE,
        GuardCode.LIQUIDATION_BUFFER,
        GuardCode.PROTECTION_FLOOR,
        GuardCode.SETTING,
        GuardCode.CANCEL_UNKNOWN,
    }
)

GUARD_CODE_KINDS: Final = types.MappingProxyType(
    {
        code: RefusalKind.CATEGORICAL if code in _CATEGORICAL else RefusalKind.RACE
        for code in GuardCode
    }
)
"""The kind of every code: the 14 categorical codes of 6.A R8 (plus AUTHORITY_REUSED, a
registration refusal of 4.7 rule 8) are CATEGORICAL; every other code, the _RACE twins included,
is RACE."""


def kind_of(code: GuardCode) -> RefusalKind:
    """The kind of ``code`` (``GUARD_CODE_KINDS``)."""
    return GUARD_CODE_KINDS[code]


class CeilingKey(StrEnum):
    """His ceilings (6.A section 2: a closed StrEnum of exactly these ten)."""

    RISK_PER_TRADE = "RISK_PER_TRADE"
    DAILY_LOSS = "DAILY_LOSS"
    DRAWDOWN_FLATTEN = "DRAWDOWN_FLATTEN"
    DRAWDOWN_REST_S = "DRAWDOWN_REST_S"
    TOTAL_LOSS = "TOTAL_LOSS"
    LEVERAGE = "LEVERAGE"
    LIQ_BUFFER_MULT = "LIQ_BUFFER_MULT"
    FAST_DAILY_LOSS = "FAST_DAILY_LOSS"
    OPEN_POSITIONS = "OPEN_POSITIONS"
    MARGIN_MODE = "MARGIN_MODE"


class MarginMode(StrEnum):
    """A margin mode as the wire names it (the ceiling is ISOLATED; G15)."""

    ISOLATED = "ISOLATED"
    CROSSED = "CROSSED"


class Ladder(StrEnum):
    """The climb ladders of G17: three per venue, the fast ladder global (C8)."""

    RISK_PER_TRADE = "RISK_PER_TRADE"
    DAILY_LOSS = "DAILY_LOSS"
    DRAWDOWN = "DRAWDOWN"
    FAST = "FAST"


class LadderScope(StrEnum):
    """The scope of a ladder that belongs to no venue."""

    GLOBAL = "GLOBAL"


class AuthorityKind(StrEnum):
    """The kinds of AuthorityStatement v1 (4.7 rule 6)."""

    PLAN = "PLAN"
    ARMING = "ARMING"
    TWO_LEG = "TWO_LEG"
    DRILL = "DRILL"


class AuthoritySide(StrEnum):
    """A side an authority covers (FINAL's ENTER_LONG or ENTER_SHORT, 4.7 rule 2)."""

    LONG = "LONG"
    SHORT = "SHORT"


class PermissionState(StrEnum):
    """The permission state of a venue (4.5 "Permission states")."""

    NOT_CONNECTED = "NOT_CONNECTED"
    OFF = "OFF"
    ON = "ON"
    UNKNOWN = "UNKNOWN"


class VenueSwitchState(StrEnum):
    """The venue switch (STARTED or STOPPED; never HALT, C15)."""

    STARTED = "STARTED"
    STOPPED = "STOPPED"


class HumanResumeKind(StrEnum):
    """What one of his acts on the safe-box page resumed (4.5 G2; 6.A M3, M4)."""

    WITHDRAW_PERMISSION_OTHERS = "WITHDRAW_PERMISSION_OTHERS"
    STOP_LIVE = "STOP_LIVE"
    ENGINE_FAULT = "ENGINE_FAULT"
    RECON_UNRESOLVED = "RECON_UNRESOLVED"
    LIQUIDATION = "LIQUIDATION"
    WITHDRAWALS_ENABLED = "WITHDRAWALS_ENABLED"
    KEY_OR_ACCOUNT_CHANGE = "KEY_OR_ACCOUNT_CHANGE"
    TOTAL_LOSS = "TOTAL_LOSS"


class CallKind(StrEnum):
    """The decision calls attestd attests (4.7)."""

    FINAL = "FINAL"
    RISK = "RISK"
    BULL = "BULL"
    BEAR = "BEAR"
    ARMING = "ARMING"
    DRILL_CONSENT = "DRILL_CONSENT"
    CODE_REVIEW = "CODE_REVIEW"


class GateOrigin(StrEnum):
    """Whose decision a gate request carries (4.5: a SYSTEM-origin request is never
    RISK_INCREASING; MANUAL needs a manual session)."""

    AI = "AI"
    MANUAL = "MANUAL"
    SYSTEM = "SYSTEM"


class GateEffect(StrEnum):
    """The effect core declares; the guard classifies itself and refuses a mismatch (4.5)."""

    RISK_INCREASING = "RISK_INCREASING"
    RISK_REDUCING = "RISK_REDUCING"
    SETTING = "SETTING"


class GateOutcomeKind(StrEnum):
    """The answers of gate.write (4.4)."""

    SENT = "SENT"
    REFUSED = "REFUSED"
    NOT_READY = "NOT_READY"
    FAULT = "FAULT"


class FaultPhase(StrEnum):
    """Where a FAULT happened (4.4; CONNECT is NOT_SENT, WRITE and READ are INDETERMINATE)."""

    CONNECT = "CONNECT"
    WRITE = "WRITE"
    READ = "READ"


class NotReadyReason(StrEnum):
    """Why nothing was signed, retryable (4.5 fail-closed table)."""

    CLOCK = "CLOCK"
    KEY_MISSING = "KEY_MISSING"


# ---------------------------------------------------------------------------------------------
# The records of the ceilings and the ladders
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class LadderStep:
    """The step in force of one venue's ladder, including FAST."""

    scope: VenueId | LadderScope
    ladder: Ladder
    step: Decimal

    def __post_init__(self) -> None:
        scope: object = self.scope
        if not isinstance(scope, VenueId) and not (
            scope is LadderScope.GLOBAL and self.ladder is Ladder.FAST
        ):
            raise WireError("every risk ladder belongs to one venue")


@dataclass(frozen=True, slots=True, kw_only=True)
class LiquidityLimits:
    """His AMENDMENT 1 liquidity limits, held by the safe box (6.A section 2)."""

    min_quote_volume_24h: Decimal
    max_notional_share_of_volume_24h: Decimal
    new_listing_cooldown_hours: int
    max_spread_bps: Mapping[ContractFamily, Decimal]


_BAND_MIN_BPS: Final = 5
_BAND_MIN_TICKS: Final = 2


@dataclass(frozen=True, slots=True, kw_only=True)
class BandToleranceRule:
    """The symbolic G12 floor of five basis points and two instrument ticks.

    Instrument/reference binding is required before resolving the tick term.
    This record does not itself grant source or signing authority.
    """

    min_bps: Decimal
    min_ticks: int

    def __post_init__(self) -> None:
        if (
            type(self.min_bps) is not Decimal
            or not self.min_bps.is_finite()
            or self.min_bps != _BAND_MIN_BPS
            or type(self.min_ticks) is not int
            or self.min_ticks != _BAND_MIN_TICKS
        ):
            raise WireError("BandToleranceRule requires native finite Decimal5 and native int2")


@dataclass(frozen=True, slots=True, kw_only=True)
class CeilingView:
    """His ceilings and his other class-H numbers, as the safe box holds them (6.A section 2)."""

    values: Mapping[CeilingKey, Decimal | MarginMode]
    liquidity: LiquidityLimits
    max_slippage_bps: Mapping[ContractFamily, Decimal]
    allowed_families: tuple[ContractFamily, ...]
    gap_budget_on: bool
    f_v: Mapping[VenueId, Decimal]
    slippage_allowance: Decimal
    m_min: Decimal
    band_tol_bps: Decimal | BandToleranceRule
    version: int
    sha256: str
    as_of_ns: int

    def __post_init__(self) -> None:
        if set(self.values) != set(CeilingKey):
            raise WireError("CeilingView.values holds exactly one value per CeilingKey")
        for key, value in self.values.items():
            if (key is CeilingKey.MARGIN_MODE) != isinstance(value, MarginMode):
                raise WireError("MARGIN_MODE holds a MarginMode and every other key a Decimal")


# ---------------------------------------------------------------------------------------------
# The records of GuardFacts
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class VenueSwitch:
    """The venue switch and why it is in that state."""

    state: VenueSwitchState
    reason: str | None


@dataclass(frozen=True, slots=True, kw_only=True)
class VenueSteps:
    """The guard steps of one venue (G17) and when one last went up."""

    risk_per_trade: Decimal
    daily_loss: Decimal
    drawdown: Decimal
    last_up_ns: int | None


@dataclass(frozen=True, slots=True, kw_only=True)
class StepsPending:
    """The reset floor k of the daily and drawdown ladders while RESET_PENDING (G17), else None."""

    daily: Decimal | None
    drawdown: Decimal | None


@dataclass(frozen=True, slots=True, kw_only=True)
class B3Steps:
    """The daily and drawdown steps B3 judges with (4.5 B3)."""

    daily_loss: Decimal
    drawdown: Decimal


@dataclass(frozen=True, slots=True, kw_only=True)
class PositionFact:
    """One open position as the guard sees it (6.A section 2)."""

    symbol: str
    s_star: Decimal
    whole_cover: bool
    x_pos_usd: Decimal
    f_next_usd: Decimal


@dataclass(frozen=True, slots=True, kw_only=True)
class CanaryFacts:
    """The canary block (G16)."""

    active: bool
    evidence_venue: VenueId | None
    risk_cap_fraction: Decimal | None
    max_positions_per_venue: int


@dataclass(frozen=True, slots=True, kw_only=True)
class VenueGuardFacts:
    """The guard's facts of one venue (6.A section 2, "GuardFacts, per venue")."""

    entry_blocked: bool
    block_reasons: tuple[GuardCode, ...]
    unrestored: bool
    stale: bool
    equity_guard_usd: Decimal
    day_start_equity_usd: Decimal
    hwm_nav: Decimal
    nav_units: Decimal
    open_at_risk_usd: Decimal
    pending_entries: int
    headroom_daily_usd: Decimal
    headroom_drawdown_usd: Decimal
    daily_latch: bool
    drawdown_rest_until_ns: int | None
    fast_latch: bool
    headroom_fast_usd: Decimal
    withdrawal_permission: PermissionState
    permission_read_at_ns: int | None
    venue_switch: VenueSwitch
    steps: VenueSteps
    steps_pending: StepsPending
    b3_steps: B3Steps
    positions: tuple[PositionFact, ...]
    funding_reserve_usd: Decimal
    leverage_in_force: Mapping[str, int]
    canary: CanaryFacts
    state_age_ms: int
    total_hwm_nav: Decimal | None = None
    total_latch: bool = False
    headroom_total_usd: Decimal | None = None
    open_count: int | None = None
    gap_exposure_usd: Decimal | None = None
    headroom_gap_usd: Decimal | None = None
    realized_day_net_usd: Decimal | None = None
    fast_step: Decimal | None = None

    def __post_init__(self) -> None:
        step = typing.cast("object", self.fast_step)
        if step is not None and (
            not isinstance(step, Decimal)
            or not step.is_finite()
            or not 0 < step <= 1
        ):
            raise WireError("a known venue FAST step lies in (0, 1]")


_VENUE_FINANCIAL_FIELDS: Final = frozenset(
    {
        "total_hwm_nav",
        "total_latch",
        "headroom_total_usd",
        "open_count",
        "gap_exposure_usd",
        "headroom_gap_usd",
        "realized_day_net_usd",
    }
)


@dataclass(frozen=True, slots=True, kw_only=True)
class GlobalSteps:
    """The global fast ladder step (G17) and when it last went up."""

    fast: Decimal
    last_up_ns: int | None


@dataclass(frozen=True, slots=True, kw_only=True)
class HumanResume:
    """One of his resumes on the safe-box page (actor HUMAN_SAFEBOX)."""

    resume_id: str
    kind: HumanResumeKind
    scope: tuple[VenueId, ...]
    at_ns: int


@dataclass(frozen=True, slots=True, kw_only=True)
class RegisteredAuthority:
    """One registered, attested brain authority (4.7; 6.A M2)."""

    kind: AuthorityKind
    symbols: tuple[str, ...]
    families: tuple[ContractFamily, ...]
    excluded_symbols: tuple[str, ...]
    exclude_venues: tuple[VenueId, ...]
    sides: tuple[AuthoritySide, ...]
    size_factor: Decimal
    valid_until_utc_ns: int


@dataclass(frozen=True, slots=True, kw_only=True)
class ReleaseSuspect:
    """sbox's rollback decision (C30)."""

    release_id: str
    trigger: str
    at_ns: int


@dataclass(frozen=True, slots=True, kw_only=True)
class GuardFacts:
    """Everything the guard publishes every 1 s and on every change (6.A section 2)."""

    venues: Mapping[VenueId, VenueGuardFacts]
    live_on: bool
    halt: bool
    total_latch: bool
    headroom_total_usd: Decimal
    fast_latch_total: bool
    headroom_fast_total_usd: Decimal
    sbox_unstable: bool
    open_count: int
    open_count_max: int
    steps: GlobalSteps
    human_resumes: tuple[HumanResume, ...]
    registered_authorities: Mapping[str, RegisteredAuthority]
    gap_exposure_usd: Decimal
    headroom_gap_usd: Decimal
    gap_budget_on: bool
    release_suspect: ReleaseSuspect | None
    ceiling_set_sha256: str
    consent_id: str | None
    facts_seq: int
    as_of_ns: int


# ---------------------------------------------------------------------------------------------
# The records of the gate
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class GateEnvelope:
    """What core declares with a request (6.A R9: the ApprovedOrderIntent fields; 4.5)."""

    origin: GateOrigin
    effect: GateEffect
    reference_symbol: str
    authority_ref: str | None
    authority_kind: AuthorityKind | None
    declared_stop: Decimal | None
    worst_entry_price: Decimal | None
    target_leverage: int | None
    margin_type: MarginMode | None
    ceiling_set_sha256: str
    guard_facts_sha256: str | None
    facts_seq: int | None
    mark_event_ms: int | None
    bracket_sha256: str | None


@dataclass(frozen=True, slots=True, kw_only=True)
class WriteRequest:
    """A structured gate.write request (C4); sbox builds the canonical bytes itself."""

    request_id: str
    venue: VenueId
    segment: str
    endpoint_id: str
    params: Mapping[str, str]
    client_id: str
    intent_id: str | None
    envelope: GateEnvelope | None


@dataclass(frozen=True, slots=True, kw_only=True)
class GateRefusal:
    """REFUSED {GUARD code, kind, retry_after_ms for race kinds} (4.4); zero bytes were sent."""

    code: GuardCode
    kind: RefusalKind
    retry_after_ms: int | None

    def __post_init__(self) -> None:
        if self.kind is not kind_of(self.code):
            raise WireError("a refusal carries the kind of its code")
        if self.retry_after_ms is not None and self.kind is not RefusalKind.RACE:
            raise WireError("only a race refusal carries retry_after_ms")


@dataclass(frozen=True, slots=True, kw_only=True)
class SentAnswer:
    """SENT {status, rate headers, body, sign_ts} (4.4)."""

    status: int
    rate_headers: Mapping[str, str]
    body: str
    sign_ts: int


@dataclass(frozen=True, slots=True, kw_only=True)
class GateOutcome:
    """The answer to one gate.write: exactly the part of its kind is present (4.4)."""

    request_id: str
    outcome: GateOutcomeKind
    sent: SentAnswer | None
    refusal: GateRefusal | None
    not_ready: NotReadyReason | None
    fault_phase: FaultPhase | None

    def __post_init__(self) -> None:
        present = {
            GateOutcomeKind.SENT: self.sent is not None,
            GateOutcomeKind.REFUSED: self.refusal is not None,
            GateOutcomeKind.NOT_READY: self.not_ready is not None,
            GateOutcomeKind.FAULT: self.fault_phase is not None,
        }
        if {kind for kind, here in present.items() if here} != {self.outcome}:
            raise WireError("a gate outcome carries exactly the part of its kind")


# ---------------------------------------------------------------------------------------------
# The records of authority and attestation
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthorityStatementV1:
    """The frozen AuthorityStatement v1 sub-object of FINAL's answer (4.7 rule 6)."""

    kind: AuthorityKind
    symbols: tuple[str, ...]
    families: tuple[ContractFamily, ...]
    excluded_symbols: tuple[str, ...]
    exclude_venues: tuple[VenueId, ...]
    sides: tuple[AuthoritySide, ...]
    size_factor: Decimal
    valid_until_utc_ms: int


@dataclass(frozen=True, slots=True, kw_only=True)
class AttestFrame:
    """One attest frame from attestd (4.7); ``answer_bytes`` is the answer text it read."""

    provider_id: str
    call_id: str
    episode_id: str
    call_kind: CallKind
    role: str
    model: str
    cli_version: str
    charter_core_sha256: str
    system_sha256: str
    prompt_sha256: str
    answer_sha256: str
    answer_bytes: str
    t_start_ns: int
    t_end_ns: int

    def __post_init__(self) -> None:
        if len(_text(self.answer_bytes).encode("utf-8")) > MAX_ANSWER_BYTES:
            raise WireError("an attested answer is at most 64 KiB")


RECORD_TYPES: Final = (
    LadderStep,
    LiquidityLimits,
    BandToleranceRule,
    CeilingView,
    VenueSwitch,
    VenueSteps,
    StepsPending,
    B3Steps,
    PositionFact,
    CanaryFacts,
    VenueGuardFacts,
    GlobalSteps,
    HumanResume,
    RegisteredAuthority,
    ReleaseSuspect,
    GuardFacts,
    GateEnvelope,
    WriteRequest,
    GateRefusal,
    SentAnswer,
    GateOutcome,
    AuthorityStatementV1,
    AttestFrame,
)
"""Every wire record, in definition order: the only types ``encode`` and ``decode`` accept."""


# ---------------------------------------------------------------------------------------------
# The codec: writing
# ---------------------------------------------------------------------------------------------


def _text(value: str) -> str:
    plain = str.__str__(value)
    try:
        plain.encode("utf-8")
    except UnicodeEncodeError:
        raise WireError("text holds a lone surrogate: it is not Unicode") from None
    return plain


@cache
def _hints(record_type: type) -> Mapping[str, object]:
    return types.MappingProxyType(typing.get_type_hints(record_type))


def _union_arms(hint: object) -> tuple[object, ...] | None:
    origin = typing.get_origin(hint)
    if origin is typing.Union or origin is types.UnionType:
        return typing.get_args(hint)
    return None


def _is_record_type(hint: object) -> bool:
    return isinstance(hint, type) and is_dataclass(hint)


def _fits(value: object, hint: object) -> bool:
    """True if ``value`` is a value of the non-union type ``hint``."""
    origin = typing.get_origin(hint)
    if origin is tuple:
        return isinstance(value, tuple)
    if origin is Mapping:
        return isinstance(value, Mapping)
    if hint is _NONE_TYPE:
        return value is None
    if hint is int:
        return isinstance(value, int) and not isinstance(value, bool)
    if _is_record_type(hint):
        return type(value) is hint
    return isinstance(hint, type) and isinstance(value, hint)


def _key_text(key: object, hint: object) -> str:
    if not _fits(key, hint) or not isinstance(key, str):
        raise WireError("a mapping key of the wrong type")
    return _text(key.value if isinstance(key, Enum) else key)


def _plain_scalar(value: object, hint: object) -> object:
    if not _fits(value, hint):
        raise WireError(f"a value of type {type(value).__name__} where {hint!r} is expected")
    if isinstance(value, Enum):
        return _text(str(value.value))
    if isinstance(value, Decimal):
        return value
    if isinstance(value, str):
        return _text(value)
    return value


def _plain(value: object, hint: object, depth: int) -> object:
    """``value`` (of type ``hint``) as plain JSON-ready Python, checked against the type."""
    if depth > MAX_NESTING:
        raise WireError(f"nested deeper than {MAX_NESTING} levels")
    arms = _union_arms(hint)
    if arms is not None:
        matching = [arm for arm in arms if _fits(value, arm)]
        if len(matching) != 1:
            raise WireError(f"a value of type {type(value).__name__} fits no single arm")
        return _plain(value, matching[0], depth)
    origin = typing.get_origin(hint)
    if origin is tuple:
        if not isinstance(value, tuple):
            raise WireError("a sequence field holds a tuple")
        (item_hint, _) = typing.get_args(hint)
        return [_plain(item, item_hint, depth + 1) for item in value]
    if origin is Mapping:
        if not isinstance(value, Mapping):
            raise WireError("a mapping field holds a Mapping")
        key_hint, value_hint = typing.get_args(hint)
        return {
            _key_text(key, key_hint): _plain(item, value_hint, depth + 1)
            for key, item in value.items()
        }
    if _is_record_type(hint):
        if type(value) is not hint:
            raise WireError(f"a {type(value).__name__} where a {hint!r} is expected")
        legacy = (
            isinstance(value, VenueGuardFacts)
            and not value.total_latch
            and all(
                getattr(value, name) is None for name in _VENUE_FINANCIAL_FIELDS - {"total_latch"}
            )
        )
        return {
            name: _plain(getattr(value, name), field_hint, depth + 1)
            for name, field_hint in _hints(typing.cast("type", hint)).items()
            if not (legacy and name in _VENUE_FINANCIAL_FIELDS)
            and not (
                isinstance(value, VenueGuardFacts)
                and name == "fast_step"
                and value.fast_step is None
            )
        }
    return _plain_scalar(value, hint)


def encode(record: object) -> bytes:
    """The canonical JSON bytes of one wire record (ASCII, therefore also UTF-8).

    Raises:
        WireError: ``record`` is not an instance of a type of ``RECORD_TYPES``, or holds a value
            with no wire form (a float, NaN, an out-of-bounds Decimal, a lone surrogate, a value
            of the wrong type).
    """
    if not any(type(record) is record_type for record_type in RECORD_TYPES):
        raise WireError(f"{type(record).__name__} is not a wire record")
    plain = _plain(record, type(record), 0)
    try:
        return canonical_bytes(plain)
    except CanonicalJsonError as exc:
        raise WireError(str(exc)) from None


# ---------------------------------------------------------------------------------------------
# The codec: reading
# ---------------------------------------------------------------------------------------------


def _loads_strict(data: bytes) -> object:
    try:
        return loads_strict(data)
    except CanonicalJsonError as exc:
        raise WireError(str(exc)) from None


def _decimal_from(plain: object) -> Decimal:
    if not isinstance(plain, str):
        raise WireError("a Decimal is a JSON string")
    try:
        value = Decimal(plain)
    except InvalidOperation:
        raise WireError("not a decimal number") from None
    if not value.is_finite() or decimal_text(value) != plain:
        raise WireError("a Decimal is written in its canonical text")
    return value


def _int_from(plain: object) -> int:
    if not isinstance(plain, int) or isinstance(plain, bool):
        raise WireError("an integer is expected")
    return plain


def _bool_from(plain: object) -> bool:
    if not isinstance(plain, bool):
        raise WireError("true or false is expected")
    return plain


def _str_from(plain: object) -> str:
    if not isinstance(plain, str):
        raise WireError("a string is expected")
    return plain


def _none_from(plain: object) -> None:
    if plain is not None:
        raise WireError("null is expected")


_SCALARS: Final[Mapping[object, Callable[[object], object]]] = types.MappingProxyType(
    {
        Decimal: _decimal_from,
        int: _int_from,
        bool: _bool_from,
        str: _str_from,
        _NONE_TYPE: _none_from,
    }
)


def _scalar_from(plain: object, hint: object) -> object:
    reader = _SCALARS.get(hint)
    if reader is not None:
        return reader(plain)
    if isinstance(hint, type) and issubclass(hint, Enum) and isinstance(plain, str):
        try:
            return hint(plain)
        except ValueError:
            raise WireError(f"{plain[:32]!r} is not a value of {hint.__name__}") from None
    raise WireError(f"no reader for {hint!r}")


def _record_from(plain: object, record_type: type, depth: int) -> object:
    if not isinstance(plain, dict):
        raise WireError(f"a {record_type.__name__} is a JSON object")
    hints = _hints(record_type)
    financial_fields = set(hints) - {"fast_step"}
    compatible = record_type is VenueGuardFacts and (
        set(plain) - {"fast_step"} in (financial_fields, financial_fields - _VENUE_FINANCIAL_FIELDS)
        and set(plain) <= set(hints)
    )
    if set(plain) != set(hints) and not compatible:
        raise WireError(f"the fields of {record_type.__name__} are exactly its schema")
    values = {
        name: _build(plain[name], hint, depth + 1) for name, hint in hints.items() if name in plain
    }
    constructor: Callable[..., object] = record_type
    try:
        return constructor(**values)
    except (ValueError, TypeError) as exc:
        raise WireError(f"{record_type.__name__}: {exc}") from None


def _union_from(plain: object, arms: tuple[object, ...], depth: int) -> object:
    built: list[object] = []
    for arm in arms:
        try:
            built.append(_build(plain, arm, depth))
        except WireError:
            continue
    if len(built) != 1:
        raise WireError("a value fits no single arm of its type")
    return built[0]


def _build(plain: object, hint: object, depth: int) -> object:
    """The value of type ``hint`` that ``plain`` (parsed JSON) stands for, checked."""
    if depth > MAX_NESTING:
        raise WireError(f"nested deeper than {MAX_NESTING} levels")
    arms = _union_arms(hint)
    if arms is not None:
        return _union_from(plain, arms, depth)
    origin = typing.get_origin(hint)
    if origin is tuple:
        if not isinstance(plain, list):
            raise WireError("a sequence is a JSON array")
        (item_hint, _) = typing.get_args(hint)
        return tuple(_build(item, item_hint, depth + 1) for item in plain)
    if origin is Mapping:
        if not isinstance(plain, dict):
            raise WireError("a mapping is a JSON object")
        key_hint, value_hint = typing.get_args(hint)
        return types.MappingProxyType(
            {
                _scalar_from(key, key_hint): _build(item, value_hint, depth + 1)
                for key, item in plain.items()
            }
        )
    if isinstance(hint, type) and _is_record_type(hint):
        return _record_from(plain, hint, depth)
    return _scalar_from(plain, hint)


def decode[RecordT](record_type: type[RecordT], data: bytes) -> RecordT:
    """The wire record of type ``record_type`` that ``data`` holds.

    Raises:
        WireError: ``record_type`` is not a type of ``RECORD_TYPES``; ``data`` is not strict JSON
            (a byte order mark, not UTF-8, too deep, a fraction, an exponent, NaN, Infinity, a
            duplicate key); a field is missing, unknown or of the wrong type; or ``data`` is not
            exactly the canonical form of the record it decodes to.
    """
    if not any(record_type is known for known in RECORD_TYPES):
        raise WireError(f"{getattr(record_type, '__name__', record_type)!r} is not a wire record")
    value = _record_from(_loads_strict(data), record_type, 0)
    if not isinstance(value, record_type):
        raise WireError("the decoded value is not of the requested type")
    if encode(value) != data:
        raise WireError("the bytes are not the canonical form of the record")
    return value
