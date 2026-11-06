"""After activation: the canary verdict, the rollback triggers of the watch window and the
probation verdict on the pre-registered gain (L0).

Owner document: the self-improvement and safe-box plan (.cache/si-design/PLAN.md), task SI11
    ("from si_verdict and si_promotion: ...; canary_verdict; rollback_trigger;
    probation_verdict"; "any evidence shortfall gives NOT_EXERCISED or INCONCLUSIVE, never
    PASS"), section 4.13 (Canary PASS; the DRILL SET N per kind; Rollback triggers H1-R3, "The
    first trigger that matches acts"; Watch windows "CORE 7 days, then probation for 14 days or
    the pre-registered n"), conflict C11 (UNPROVEN at 24 h; the gain is measured in probation),
    4.10 F3 (MEASURED and UNMEASURED claims) and P11 (NO_GAIN is KEPT and marked, never rolled
    back).
Filled in: the self-improvement pipeline, task SI11 (after SI0; worktree-eligible). The canary
    PASS that counts is decided by sbox from its own records (SI23, guard/canary.py); the safe box
    keeps its own copies of these enums (SI12). sictl's watch and gain code (SI23) feeds
    ``rollback_trigger`` and ``probation_verdict``.

What is fixed here:

* ``canary_verdict`` (4.13): a categorical refusal, a release-attributable backstop firing or a
  HUMAN-only trip (other than one from a MARKET_BACKSTOP liquidation) is FAIL; then his rollback
  is USER_ABORTED and a HUMAN-only trip from a MARKET_BACKSTOP liquidation VOID_MARKET (both
  re-queued, not failed). PASS needs at least 1 h on the release, N completed lifecycles each
  with an exchange stop verified within protect.verify_deadline_ms (N = 3; 5 for EXEC_QUALITY
  with 2 fills each; 4 for PROTECTION with 3 placements each; drills and real lifecycles both
  count), the kind's counters (RISK_LOGIC at least 50 decisions; RECON at least 12 recon passes,
  at least 1 a periodic FULL), a venue 4xx rate of at most 2% and a healthy core heartbeat.
  Until then PENDING; at 24 h UNPROVEN (rolled back and re-queued). A MARKET_BACKSTOP neither
  fails PASS nor counts toward the counters: the caller leaves it out of every count.
* ``rollback_trigger`` (4.13): the first trigger of ``TRIGGER_ORDER`` that fires, or None. The
  evaluators' own facts arrive as booleans (H1-H3 trader-release; S1 sbox; S2 sictl and sbox;
  P9 and P10 the gain and guardrail tests; R1-R3); the thresholds of P1-P8 are computed here
  from the watch facts. R1 applies to IDENTITY kinds only. P11 never rolls back.
* "Above X for M minutes" arrives as ``Sustained(level, minutes)``: ``level`` is the lowest
  value over the trailing ``minutes``; the rule holds when ``minutes`` reach M and ``level`` is
  above X. A zero baseline makes any positive value "above k x baseline" (the formula as
  written; SI10 measures the baselines).
* ``probation_verdict`` (CORE probation; the same rule ends the gain window of any class at its
  pre-registered horizon, P11): a MEASURED claim ends at the pre-registered n events or at
  horizon_days_max, whichever comes first, PASS only with the n reached and the gain
  significant, otherwise NO_GAIN (kept and marked); an UNMEASURED claim (judged only for harm)
  ends UNMEASURED at 14 days; a change without a gain claim ends PASS at 14 days. Before the end
  PENDING. A significantly worse metric is P9, a rollback trigger, not a probation outcome.
* Decision taken: the literal property "an evidence shortfall gives NOT_EXERCISED or
  INCONCLUSIVE" is kept as "never PASS"; the canary's shortfall gives PENDING then UNPROVEN
  (4.13), a gain claim's NO_GAIN (P11).

Fail closed: a malformed value raises ``ValueError`` (a value of the wrong type ``TypeError``).
No I/O, no clock, no randomness, no float.
"""

from dataclasses import dataclass
from decimal import Context, Decimal, localcontext
from enum import StrEnum
from typing import Final

from trader_domain.si_model import ChangeMode, GainClaim, Outcome, ProposalKind

# ---------------------------------------------------------------------------------------------
# The canary: si-design 4.13 and conflict C11
# ---------------------------------------------------------------------------------------------

DRILL_N_DEFAULT: Final = 3
"""4.13: N = 3 by default ..."""
DRILL_N_EXEC_QUALITY: Final = 5
"""... 5 for EXEC_QUALITY (2 fills each) ..."""
DRILL_N_PROTECTION: Final = 4
"""... 4 for PROTECTION (3 placements each)."""
EXEC_QUALITY_FILLS: Final = 2
PROTECTION_PLACEMENTS: Final = 3
CANARY_MIN_H: Final = Decimal(1)
"""4.13: at least 1 h on the new release."""
CANARY_UNPROVEN_H: Final = Decimal(24)
"""4.13, C11: UNPROVEN rollback at 24 h."""
RISK_LOGIC_MIN_DECISIONS: Final = 50
"""4.13: RISK_LOGIC at least 50 decisions, live or replayed in the same window."""
RECON_MIN_PASSES: Final = 12
"""4.13: RECON at least 12 live recon passes of any kind ..."""
RECON_MIN_FULL_PASSES: Final = 1
"""... at least 1 of them a periodic FULL."""
VENUE_4XX_MAX: Final = Decimal("0.02")
"""4.13: a venue 4xx rate of at most 2%."""
_CONTEXT: Final = Context(prec=34)


class CanaryReason(StrEnum):
    """Why a canary is not PASS (every reason found is listed, in this order)."""

    CATEGORICAL_REFUSAL = "CATEGORICAL_REFUSAL"
    RELEASE_BACKSTOP = "RELEASE_BACKSTOP"
    HUMAN_ONLY_TRIP = "HUMAN_ONLY_TRIP"
    USER_ROLLBACK = "USER_ROLLBACK"
    MARKET_BACKSTOP_TRIP = "MARKET_BACKSTOP_TRIP"
    TOO_SHORT = "TOO_SHORT"
    LIFECYCLES = "LIFECYCLES"
    KIND_COUNTERS = "KIND_COUNTERS"
    VENUE_4XX = "VENUE_4XX"
    HEARTBEAT = "HEARTBEAT"


@dataclass(frozen=True, slots=True)
class CanaryVerdict:
    """A canary outcome and the reasons found (in ``CanaryReason`` order)."""

    outcome: Outcome
    reasons: tuple[CanaryReason, ...]


def _count(value: object, name: str) -> int:
    if type(value) is not int:
        raise TypeError(f"{name} is an int")
    if value < 0:
        raise ValueError(f"{name} is not negative")
    return value


def _amount(value: object, name: str) -> Decimal:
    if not isinstance(value, Decimal):
        raise TypeError(f"{name} is a Decimal")
    if not value.is_finite() or value < 0:
        raise ValueError(f"{name} is finite and not negative")
    return value


def _flag(value: object, name: str) -> bool:
    if type(value) is not bool:
        raise TypeError(f"{name} is a bool")
    return value


@dataclass(frozen=True, slots=True)
class CanaryLifecycle:
    """One completed canary lifecycle (a DRILL or a real one) on the evidence venue."""

    stop_verified: bool
    """The exchange stop was verified within protect.verify_deadline_ms."""
    fills: int
    placements: int

    def __post_init__(self) -> None:
        _flag(self.stop_verified, "stop_verified")
        _count(self.fills, "fills")
        _count(self.placements, "placements")


@dataclass(frozen=True, slots=True)
class CanaryEvidence:
    """What sbox's records show for the canary so far (4.13). No count includes a
    MARKET_BACKSTOP."""

    kind: ProposalKind
    hours: Decimal
    lifecycles: tuple[CanaryLifecycle, ...]
    risk_decisions: int
    recon_passes: int
    recon_full_passes: int
    categorical_refusals: int
    release_backstops: int
    human_only_trips: int
    """HUMAN-only trips other than one from a MARKET_BACKSTOP liquidation."""
    market_backstop_trip: bool
    """A HUMAN-only trip from a MARKET_BACKSTOP liquidation (QR2-07)."""
    venue_requests: int
    venue_4xx: int
    heartbeat_healthy: bool
    user_rollback: bool

    def __post_init__(self) -> None:
        if not isinstance(self.kind, ProposalKind):
            raise TypeError("kind is a ProposalKind")
        _amount(self.hours, "hours")
        items: object = self.lifecycles
        if not isinstance(items, tuple) or not all(
            isinstance(item, CanaryLifecycle) for item in items
        ):
            raise TypeError("lifecycles is a tuple of CanaryLifecycle")
        for name in (
            "risk_decisions",
            "recon_passes",
            "recon_full_passes",
            "categorical_refusals",
            "release_backstops",
            "human_only_trips",
            "venue_requests",
            "venue_4xx",
        ):
            _count(getattr(self, name), name)
        if self.recon_full_passes > self.recon_passes:
            raise ValueError("recon_full_passes counts recon passes")
        if self.venue_4xx > self.venue_requests:
            raise ValueError("venue_4xx counts venue requests")
        for name in ("market_backstop_trip", "heartbeat_healthy", "user_rollback"):
            _flag(getattr(self, name), name)


def drill_n(kind: ProposalKind) -> int:
    """4.13: the number of completed lifecycles the canary needs for ``kind``."""
    if not isinstance(kind, ProposalKind):
        raise TypeError("kind is a ProposalKind")
    if kind is ProposalKind.EXEC_QUALITY:
        return DRILL_N_EXEC_QUALITY
    if kind is ProposalKind.PROTECTION:
        return DRILL_N_PROTECTION
    return DRILL_N_DEFAULT


def _counts_for(kind: ProposalKind, lifecycle: CanaryLifecycle) -> bool:
    """A lifecycle counts toward N when its stop was verified and it holds the kind's fills or
    placements."""
    if not lifecycle.stop_verified:
        return False
    if kind is ProposalKind.EXEC_QUALITY:
        return lifecycle.fills >= EXEC_QUALITY_FILLS
    if kind is ProposalKind.PROTECTION:
        return lifecycle.placements >= PROTECTION_PLACEMENTS
    return True


def _kind_counters_met(evidence: CanaryEvidence) -> bool:
    if evidence.kind is ProposalKind.RISK_LOGIC:
        return evidence.risk_decisions >= RISK_LOGIC_MIN_DECISIONS
    if evidence.kind is ProposalKind.RECON:
        return (
            evidence.recon_passes >= RECON_MIN_PASSES
            and evidence.recon_full_passes >= RECON_MIN_FULL_PASSES
        )
    return True


def _canary_shortfalls(evidence: CanaryEvidence) -> set[CanaryReason]:
    found: set[CanaryReason] = set()
    if evidence.hours < CANARY_MIN_H:
        found.add(CanaryReason.TOO_SHORT)
    counted = sum(1 for item in evidence.lifecycles if _counts_for(evidence.kind, item))
    if counted < drill_n(evidence.kind):
        found.add(CanaryReason.LIFECYCLES)
    if not _kind_counters_met(evidence):
        found.add(CanaryReason.KIND_COUNTERS)
    with localcontext(_CONTEXT):
        if evidence.venue_4xx > VENUE_4XX_MAX * evidence.venue_requests:
            found.add(CanaryReason.VENUE_4XX)
    if not evidence.heartbeat_healthy:
        found.add(CanaryReason.HEARTBEAT)
    return found


def _ordered_canary(found: set[CanaryReason]) -> tuple[CanaryReason, ...]:
    return tuple(reason for reason in CanaryReason if reason in found)


def canary_verdict(evidence: CanaryEvidence) -> CanaryVerdict:
    """4.13 canary PASS: FAIL, then USER_ABORTED, then VOID_MARKET, then the evidence."""
    if not isinstance(evidence, CanaryEvidence):
        raise TypeError("canary_verdict takes a CanaryEvidence")
    failures: set[CanaryReason] = set()
    if evidence.categorical_refusals:
        failures.add(CanaryReason.CATEGORICAL_REFUSAL)
    if evidence.release_backstops:
        failures.add(CanaryReason.RELEASE_BACKSTOP)
    if evidence.human_only_trips:
        failures.add(CanaryReason.HUMAN_ONLY_TRIP)
    if failures:
        return CanaryVerdict(Outcome.FAIL, _ordered_canary(failures))
    if evidence.user_rollback:
        return CanaryVerdict(Outcome.USER_ABORTED, (CanaryReason.USER_ROLLBACK,))
    if evidence.market_backstop_trip:
        return CanaryVerdict(Outcome.VOID_MARKET, (CanaryReason.MARKET_BACKSTOP_TRIP,))
    shortfalls = _canary_shortfalls(evidence)
    if shortfalls:
        outcome = Outcome.UNPROVEN if evidence.hours >= CANARY_UNPROVEN_H else Outcome.PENDING
        return CanaryVerdict(outcome, _ordered_canary(shortfalls))
    return CanaryVerdict(Outcome.PASS, ())


# ---------------------------------------------------------------------------------------------
# The rollback triggers: si-design 4.13
# ---------------------------------------------------------------------------------------------


class RollbackTrigger(StrEnum):
    """4.13 rollback triggers, in the table's order. P11 never rolls back."""

    H1 = "H1"
    """An activation gate G1-G8 fails (trader-release)."""
    H2 = "H2"
    """An unexpected exit of a changed service in its watch window (trader-release)."""
    H3 = "H3"
    """A crash loop (3 in 10 min); a stale core.alive (trader-release)."""
    S1 = "S1"
    """sbox's release_suspect (a categorical refusal, an attributable backstop, ...)."""
    S2 = "S2"
    """CALC_FAILURE, ENGINE_FAULT, D2, D14; 3 or more UNKNOWN in 1 h; recon not clean."""
    P1 = "P1"
    """Loop lag p99 above max(1.5x baseline, 50 ms) for 15 min."""
    P2 = "P2"
    """Fire-to-wire p99 above 1.25x baseline over at least 200 fires."""
    P3 = "P3"
    """RSS or UM above 1.3x baseline; UM above 85% of memory-high for 5 min; memory.pressure
    full avg60 above 1%; an oom or oom_kill."""
    P4 = "P4"
    """CPU above 1.5x baseline for 30 min."""
    P5 = "P5"
    """REST weight above 1.3x baseline for 15 min, or any 418 or 429."""
    P6 = "P6"
    """WebSocket reconnects above 3x baseline."""
    P7 = "P7"
    """The error-signature rate above 3x its 7-day baseline."""
    P8 = "P8"
    """Slippage against the model worse by more than 3 bps over at least 50 fills, or above 1.5x
    the cost model over at least 20 fills."""
    P9 = "P9"
    """The primary metric significantly worse (UNMEASURED: an always-valid mSPRT for worse)."""
    P10 = "P10"
    """A guardrail beyond its tolerance."""
    P11 = "P11"
    """NO_GAIN at the pre-registered horizon: KEPT and marked, never a rollback."""
    R1 = "R1"
    """IDENTITY kinds only: live decisions differ from the R1 twin."""
    R2 = "R2"
    """The nightly run is RED in the changed area."""
    R3 = "R3"
    """His one tap."""


TRIGGER_ORDER: Final = tuple(
    trigger for trigger in RollbackTrigger if trigger is not RollbackTrigger.P11
)
"""4.13: "The first trigger that matches acts", in the table's order, P11 left out."""

P1_FACTOR: Final = Decimal("1.5")
P1_FLOOR_MS: Final = Decimal(50)
P1_MINUTES: Final = Decimal(15)
P2_FACTOR: Final = Decimal("1.25")
P2_MIN_FIRES: Final = 200
P3_FACTOR: Final = Decimal("1.3")
P3_UM_HIGH_SHARE: Final = Decimal("0.85")
P3_UM_HIGH_MINUTES: Final = Decimal(5)
P3_PRESSURE_FULL_PCT: Final = Decimal(1)
P4_FACTOR: Final = Decimal("1.5")
P4_MINUTES: Final = Decimal(30)
P5_FACTOR: Final = Decimal("1.3")
P5_MINUTES: Final = Decimal(15)
P6_FACTOR: Final = Decimal(3)
P7_FACTOR: Final = Decimal(3)
P8_WORSE_BPS: Final = Decimal(3)
P8_BPS_MIN_FILLS: Final = 50
P8_COST_FACTOR: Final = Decimal("1.5")
P8_COST_MIN_FILLS: Final = 20


@dataclass(frozen=True, slots=True)
class Sustained:
    """A metric over a trailing window: ``level`` is its LOWEST value over the last ``minutes``,
    so "above X for M minutes" is ``minutes >= M and level > X``."""

    level: Decimal
    minutes: Decimal

    def __post_init__(self) -> None:
        _amount(self.level, "level")
        _amount(self.minutes, "minutes")

    def above(self, threshold: Decimal, minutes: Decimal) -> bool:
        """True when the metric stayed above ``threshold`` for at least ``minutes``."""
        return self.minutes >= minutes and self.level > threshold


@dataclass(frozen=True, slots=True)
class PerfFacts:
    """sictl's watch-window facts for P1-P8 against the SI10 or pre-release baselines."""

    loop_lag_p99_ms: Sustained
    loop_lag_baseline_ms: Decimal
    fire_to_wire_p99_ms: Decimal
    fire_to_wire_fires: int
    fire_to_wire_baseline_ms: Decimal
    rss_mb: Decimal
    rss_baseline_mb: Decimal
    um_mb: Decimal
    um_baseline_mb: Decimal
    um_high_share: Sustained
    """UM as a share of trader-vps memory-high (0.85 is 85%)."""
    pressure_full_avg60_pct: Decimal
    oom_kills: int
    """The oom plus oom_kill count in the watch window (memory.events 'high' alone never
    fires)."""
    cpu_pct: Sustained
    cpu_baseline_pct: Decimal
    rest_weight: Sustained
    rest_weight_baseline: Decimal
    status_418_429: int
    ws_reconnects: Decimal
    ws_reconnects_baseline: Decimal
    error_signature_rate: Decimal
    error_signature_baseline_7d: Decimal
    slippage_fills: int
    slippage_worse_bps: Decimal
    """How much worse than the model the slippage was, in bps (0 when not worse)."""
    slippage_cost_ratio: Decimal
    """The slippage cost over the cost model's."""

    def __post_init__(self) -> None:
        for name in ("loop_lag_p99_ms", "um_high_share", "cpu_pct", "rest_weight"):
            if not isinstance(getattr(self, name), Sustained):
                raise TypeError(f"{name} is a Sustained")
        for name in ("fire_to_wire_fires", "oom_kills", "status_418_429", "slippage_fills"):
            _count(getattr(self, name), name)
        for name in (
            "loop_lag_baseline_ms",
            "fire_to_wire_p99_ms",
            "fire_to_wire_baseline_ms",
            "rss_mb",
            "rss_baseline_mb",
            "um_mb",
            "um_baseline_mb",
            "pressure_full_avg60_pct",
            "cpu_baseline_pct",
            "rest_weight_baseline",
            "ws_reconnects",
            "ws_reconnects_baseline",
            "error_signature_rate",
            "error_signature_baseline_7d",
            "slippage_worse_bps",
            "slippage_cost_ratio",
        ):
            _amount(getattr(self, name), name)


def perf_triggers(facts: PerfFacts) -> frozenset[RollbackTrigger]:
    """The P1-P8 triggers that fire on ``facts`` (4.13 thresholds)."""
    if not isinstance(facts, PerfFacts):
        raise TypeError("perf_triggers takes PerfFacts")
    fired: set[RollbackTrigger] = set()
    with localcontext(_CONTEXT):
        p1_limit = max(P1_FACTOR * facts.loop_lag_baseline_ms, P1_FLOOR_MS)
        if facts.loop_lag_p99_ms.above(p1_limit, P1_MINUTES):
            fired.add(RollbackTrigger.P1)
        if (
            facts.fire_to_wire_fires >= P2_MIN_FIRES
            and facts.fire_to_wire_p99_ms > P2_FACTOR * facts.fire_to_wire_baseline_ms
        ):
            fired.add(RollbackTrigger.P2)
        if (
            facts.rss_mb > P3_FACTOR * facts.rss_baseline_mb
            or facts.um_mb > P3_FACTOR * facts.um_baseline_mb
            or facts.um_high_share.above(P3_UM_HIGH_SHARE, P3_UM_HIGH_MINUTES)
            or facts.pressure_full_avg60_pct > P3_PRESSURE_FULL_PCT
            or facts.oom_kills > 0
        ):
            fired.add(RollbackTrigger.P3)
        if facts.cpu_pct.above(P4_FACTOR * facts.cpu_baseline_pct, P4_MINUTES):
            fired.add(RollbackTrigger.P4)
        if (
            facts.rest_weight.above(P5_FACTOR * facts.rest_weight_baseline, P5_MINUTES)
            or facts.status_418_429 > 0
        ):
            fired.add(RollbackTrigger.P5)
        if facts.ws_reconnects > P6_FACTOR * facts.ws_reconnects_baseline:
            fired.add(RollbackTrigger.P6)
        if facts.error_signature_rate > P7_FACTOR * facts.error_signature_baseline_7d:
            fired.add(RollbackTrigger.P7)
        if (
            facts.slippage_fills >= P8_BPS_MIN_FILLS and facts.slippage_worse_bps > P8_WORSE_BPS
        ) or (
            facts.slippage_fills >= P8_COST_MIN_FILLS and facts.slippage_cost_ratio > P8_COST_FACTOR
        ):
            fired.add(RollbackTrigger.P8)
    return frozenset(fired)


@dataclass(frozen=True, slots=True)
class WatchFacts:
    """Everything the watch window knows: the evaluators' own findings and the P1-P8 facts."""

    gate_failed: bool
    """H1."""
    changed_service_exit: bool
    """H2."""
    crash_loop: bool
    """H3."""
    sbox_release_suspect: bool
    """S1 (published by sbox as release_suspect)."""
    core_fault: bool
    """S2."""
    perf: PerfFacts
    primary_worse: bool
    """P9, from the pre-registered test (or the always-valid mSPRT for an UNMEASURED claim)."""
    guardrail_breach: bool
    """P10."""
    no_gain: bool
    """P11: never a rollback."""
    twin_diff: bool
    """R1."""
    nightly_red: bool
    """R2."""
    user_tap: bool
    """R3."""

    def __post_init__(self) -> None:
        if not isinstance(self.perf, PerfFacts):
            raise TypeError("perf is PerfFacts")
        for name in (
            "gate_failed",
            "changed_service_exit",
            "crash_loop",
            "sbox_release_suspect",
            "core_fault",
            "primary_worse",
            "guardrail_breach",
            "no_gain",
            "twin_diff",
            "nightly_red",
            "user_tap",
        ):
            _flag(getattr(self, name), name)


def fired_triggers(facts: WatchFacts, *, mode: ChangeMode) -> tuple[RollbackTrigger, ...]:
    """Every trigger that fires on ``facts``, in the table's order (P11 included when NO_GAIN;
    R1 only for IDENTITY kinds)."""
    if not isinstance(facts, WatchFacts):
        raise TypeError("fired_triggers takes WatchFacts")
    if not isinstance(mode, ChangeMode):
        raise TypeError("mode is a ChangeMode")
    fired = set(perf_triggers(facts.perf))
    for trigger, flag in (
        (RollbackTrigger.H1, facts.gate_failed),
        (RollbackTrigger.H2, facts.changed_service_exit),
        (RollbackTrigger.H3, facts.crash_loop),
        (RollbackTrigger.S1, facts.sbox_release_suspect),
        (RollbackTrigger.S2, facts.core_fault),
        (RollbackTrigger.P9, facts.primary_worse),
        (RollbackTrigger.P10, facts.guardrail_breach),
        (RollbackTrigger.P11, facts.no_gain),
        (RollbackTrigger.R1, facts.twin_diff and mode is ChangeMode.IDENTITY),
        (RollbackTrigger.R2, facts.nightly_red),
        (RollbackTrigger.R3, facts.user_tap),
    ):
        if flag:
            fired.add(trigger)
    return tuple(trigger for trigger in RollbackTrigger if trigger in fired)


def rollback_trigger(facts: WatchFacts, *, mode: ChangeMode) -> RollbackTrigger | None:
    """4.13: the first trigger in ``TRIGGER_ORDER`` that fires, or None. P11 never rolls back."""
    fired = fired_triggers(facts, mode=mode)
    return next((trigger for trigger in TRIGGER_ORDER if trigger in fired), None)


# ---------------------------------------------------------------------------------------------
# Probation: the 4.13 watch windows and P11
# ---------------------------------------------------------------------------------------------

PROBATION_DAYS: Final = Decimal(14)
"""4.13: "CORE 7 days, then probation for 14 days or the pre-registered n"."""


class ProbationReason(StrEnum):
    """Why a probation is not PASS (in this order)."""

    OPEN = "OPEN"
    """The window is still open."""
    N_NOT_REACHED = "N_NOT_REACHED"
    """horizon_days_max passed before the pre-registered n events."""
    NOT_SIGNIFICANT = "NOT_SIGNIFICANT"
    """The pre-registered test did not show the gain."""
    UNMEASURED_CLAIM = "UNMEASURED_CLAIM"
    """The claim was UNMEASURED: judged only for harm, no gain statistic."""


@dataclass(frozen=True, slots=True)
class Horizon:
    """The pre-registered horizon of a MEASURED claim (4.10.1 primary.horizon_events and
    horizon_days_max)."""

    events: int
    days_max: int

    def __post_init__(self) -> None:
        if _count(self.events, "horizon events") == 0 or _count(self.days_max, "days_max") == 0:
            raise ValueError("a horizon is positive")


@dataclass(frozen=True, slots=True)
class ProbationFacts:
    """The gain window so far: ``days`` since it opened, the primary metric's ``events``, the
    pre-registered horizon (a MEASURED claim only) and ``gain_significant``, the pre-registered
    test at alpha 0.05 in the pre-registered direction."""

    claim: GainClaim | None
    days: Decimal
    events: int
    horizon: Horizon | None
    gain_significant: bool

    def __post_init__(self) -> None:
        if self.claim is not None and not isinstance(self.claim, GainClaim):
            raise TypeError("claim is a GainClaim or None")
        _amount(self.days, "days")
        _count(self.events, "events")
        _flag(self.gain_significant, "gain_significant")
        if self.horizon is not None and not isinstance(self.horizon, Horizon):
            raise TypeError("horizon is a Horizon or None")
        if (self.claim is GainClaim.MEASURED) != (self.horizon is not None):
            raise ValueError("a MEASURED claim, and only one, has a pre-registered horizon")


@dataclass(frozen=True, slots=True)
class ProbationVerdict:
    """A probation outcome and the reasons found."""

    outcome: Outcome
    reasons: tuple[ProbationReason, ...]


def probation_verdict(facts: ProbationFacts) -> ProbationVerdict:
    """CORE probation and the gain window (P11): PENDING, PASS, NO_GAIN or UNMEASURED."""
    if not isinstance(facts, ProbationFacts):
        raise TypeError("probation_verdict takes ProbationFacts")
    horizon = facts.horizon
    if horizon is None:
        return _probation_without_horizon(facts)
    reached = facts.events >= horizon.events
    if not reached and facts.days < horizon.days_max:
        return ProbationVerdict(Outcome.PENDING, (ProbationReason.OPEN,))
    if reached and facts.gain_significant:
        return ProbationVerdict(Outcome.PASS, ())
    reason = ProbationReason.NOT_SIGNIFICANT if reached else ProbationReason.N_NOT_REACHED
    return ProbationVerdict(Outcome.NO_GAIN, (reason,))


def _probation_without_horizon(facts: ProbationFacts) -> ProbationVerdict:
    """An UNMEASURED claim or no gain claim: 14 days, then UNMEASURED or PASS."""
    if facts.days < PROBATION_DAYS:
        return ProbationVerdict(Outcome.PENDING, (ProbationReason.OPEN,))
    if facts.claim is GainClaim.UNMEASURED:
        return ProbationVerdict(Outcome.UNMEASURED, (ProbationReason.UNMEASURED_CLAIM,))
    return ProbationVerdict(Outcome.PASS, ())
