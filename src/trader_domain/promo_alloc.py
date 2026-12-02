"""Allocation share, handover and the loss-event raise kernel (L0; learning plan LE13g, Phase 16).

"Which equity share c does this version have, does a move raise it, is that raise held by an
active loss event, may one more challenger start, and does the sum of the live shares stay within
the account-wide bound the caller names?" A pure reducer over values the caller supplies. It
reads no clock and no file, calls nothing, stores nothing and registers no setting key. It only
computes c: the Risk Engine applies ``E_base = c x E_acct`` (RK-40); this module never sizes an
order.

* Policy (LR 8.3, fail closed). ``alloc_policy_from_values`` reads exactly the keys of
  ``ALLOC_POLICY_KEYS`` (other keys are ignored). A missing key, a value of another type or a
  value outside its domain is refused with ``SYS.POLICY_INCOMPLETE`` naming the key; no key has a
  default here. Domains: each ``promo.alloc.<tier>.cap_fraction`` and
  ``promo.handover.champion_share`` is a ``Decimal`` in ``(0, 1]``;
  ``promo.max_concurrent_challengers`` is an ``int`` of at least 1. The 8.3 template (as amended
  by the USER DEPARTURE of 2026-10-09) is 1.00, 1.00 and 0.5.
* Share (LR-45, RK-40). The stages and their canonical decoding belong to ``promo_stage``.
  FULL_LIVE is a legacy label of the one CONTROLLED_LIVE strategy rung. Both historical cap
  fields and required keys remain readable; the live strategy cap is their minimum, so label
  normalization cannot raise an existing bound. This is not the P4 account capital ladder;
  a version on a rung without a live tier (LAB, OBSERVE, PAPER, SHADOW) has ``c = 1``. RETIRED is
  not a rung and has no c: a RETIRED placement is refused (``INPUT``). Handover (LR-A6): while a
  Challenger is in LIVE probation, the Champion at that same canonical live rung has
  ``c = min(controlled_live_cap, full_live_cap) x champion_share``. A handover flag off the
  live rung is refused (``INPUT``).
* Raise (LR-47). ``raises_share(before, after)`` is true only when ``after`` is at a live tier and
  ``after`` is not a demotion, and one of: a promotion (into CONTROLLED_LIVE or FULL_LIVE), the
  end of a handover, or a larger c (a raised effective cap or champion share reaching the version).
  Relabeling a live record is no promotion and cannot by itself raise c.
  A demotion never raises; the start of a handover and a lowered cap never raise.
* Loss-event hold (LR-47). ``loss_event_hold(raises, flags, persistence_count)`` is HOLD with the
  criterion ``loss_event_inactive`` failed when the move raises and any RK-28 loss-event flag is
  set; the persistence count is returned unchanged in every case and the flags object is a
  read-only input, never computed here.
* In force (LR-47, INV-05). ``share_in_force(before, after, applied=..., flags=...)`` gives the
  placement and the c that apply after one evaluation. ``before`` is the view of the previous
  evaluation, under the policy in force then; a newly installed policy (a TIGHTEN or a raise)
  goes only in ``after``. A held raise is not in force: ``before`` keeps the old policy until
  the raise applies, so every evaluation inside the event is HOLD with ``loss_event_inactive``
  FAILED (LR-47); a ``before`` under the raised policy while the raise waits is a caller error
  this kernel cannot detect, which keeps c clamped and leaves the row PASSED. ``applied`` is the
  c in force before this evaluation, exactly as the caller persisted it from the previous one
  (``ShareInForce.share``); it is never recomputed from a placement. An ``applied`` that cannot
  be the c in force at ``before`` (not a ``Decimal`` in ``(0, 1]``, above the c of ``before``,
  or other than 1 off the live tiers) is refused (``INPUT``), so a ``before`` built under a
  newly installed TIGHTEN, whose c is below the persisted ``applied``, is refused rather than
  read as a stale higher c. The placement in force is the requested one, except that a held
  raise keeps the earlier one (a held promotion keeps its stage, a held handover end keeps the
  handover). Its c under the requested policy applies, except that while a loss event is active
  a version on a live tier keeps ``min(applied, that c)``: c never rises inside the event,
  whether through a held raise, a demotion into a tier with a larger cap or a later evaluation
  under a newly installed policy, and the new c applies only at the first evaluation after the
  release. A lower c (a demotion, a TIGHTEN, the start of a handover) applies at once and a
  demotion never waits. The result says whether the move was held (``held``, verdict HOLD) and
  whether the loss-event clamp kept c down (``clamped``, with ``unclamped_share``). The
  ``loss_event_inactive`` row is FAILED only when the move is held, which is ``promo_gate``'s
  own meaning of that criterion (``_graded(Criterion.LOSS_EVENT_INACTIVE, ok=not held)``): a
  clamp without a hold, such as a demotion inside the event, leaves the row PASSED and stays
  auditable through ``clamped`` and ``unclamped_share``.
* Challengers. ``challenger_admission`` refuses a new challenger (``CAP``) when the active count
  is already ``promo.max_concurrent_challengers``.
* Summed live share (LR-24, LR-A6). ``within_live_share_bound(shares, bound)`` checks the exact
  sum of the live versions' c against the account-wide bound the caller supplies.

Arithmetic is ``Decimal`` under ``_EXACT``, this module's own context, which traps Inexact and
Rounded: a product or sum is the exact number or the typed refusal ``INEXACT``. The refusals are
``promo_gate``'s ``PromoGateError`` codes and the hold row is its ``Criterion.LOSS_EVENT_INACTIVE``.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import (
    ROUND_HALF_EVEN,
    Context,
    Decimal,
    DecimalException,
    DivisionByZero,
    Inexact,
    InvalidOperation,
    Overflow,
    Rounded,
)
from typing import Final, NoReturn

from trader_domain.promo_gate import (
    KEY_MAX_CHALLENGERS,
    Criterion,
    CriterionRow,
    GateRefusal,
    PromoGateError,
    RowOutcome,
    Verdict,
)
from trader_domain.promo_stage import LIVE_TIERS, Stage, canonical_stage, rung_index

KEY_CAP_CONTROLLED_LIVE: Final = "promo.alloc.CONTROLLED_LIVE.cap_fraction"
KEY_CAP_FULL_LIVE: Final = "promo.alloc.FULL_LIVE.cap_fraction"
KEY_CHAMPION_SHARE: Final = "promo.handover.champion_share"

ALLOC_POLICY_KEYS: Final = (
    KEY_CAP_CONTROLLED_LIVE,
    KEY_CAP_FULL_LIVE,
    KEY_CHAMPION_SHARE,
    KEY_MAX_CHALLENGERS,
)
"""The closed set of policy keys this kernel consumes. None has a default here."""

_EXACT: Final = Context(
    prec=4096,
    rounding=ROUND_HALF_EVEN,
    traps=[InvalidOperation, DivisionByZero, Overflow, Inexact, Rounded],
)
"""Exact or refused: a sum or product that does not fit 4096 digits exactly raises."""
_ZERO: Final = Decimal(0)
_ONE: Final = Decimal(1)


def _refuse(code: GateRefusal, key: str | None = None) -> NoReturn:
    raise PromoGateError(code, key)


def _is_bool(value: object) -> bool:
    return type(value) is bool


def _is_share(value: object) -> bool:
    return type(value) is Decimal and value.is_finite() and _ZERO < value <= _ONE


def _times(left: Decimal, right: Decimal) -> Decimal:
    try:
        return _EXACT.multiply(left, right)
    except DecimalException:
        _refuse(GateRefusal.INEXACT)


def _plus(left: Decimal, right: Decimal) -> Decimal:
    try:
        return _EXACT.add(left, right)
    except DecimalException:
        _refuse(GateRefusal.INEXACT)


# --- the policy ---------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class AllocPolicy:
    """The allocation policy, retaining both historical caps without creating two live rungs.

    Both fields are required and validated; their minimum is the one live strategy cap.
    The original risk owner supplies the independent account capital rung when sizing.
    """

    controlled_live_cap: Decimal
    full_live_cap: Decimal
    champion_share: Decimal
    max_concurrent_challengers: int

    def __post_init__(self) -> None:
        if not _is_share(self.controlled_live_cap):
            _refuse(GateRefusal.POLICY_INCOMPLETE, KEY_CAP_CONTROLLED_LIVE)
        if not _is_share(self.full_live_cap):
            _refuse(GateRefusal.POLICY_INCOMPLETE, KEY_CAP_FULL_LIVE)
        if not _is_share(self.champion_share):
            _refuse(GateRefusal.POLICY_INCOMPLETE, KEY_CHAMPION_SHARE)
        count = self.max_concurrent_challengers
        if type(count) is not int or count < 1:
            _refuse(GateRefusal.POLICY_INCOMPLETE, KEY_MAX_CHALLENGERS)


def _number(values: Mapping[str, object], key: str) -> Decimal:
    value = values.get(key)
    if type(value) is not Decimal:
        _refuse(GateRefusal.POLICY_INCOMPLETE, key)
    return value


def _count(values: Mapping[str, object], key: str) -> int:
    value = values.get(key)
    if type(value) is not int:
        _refuse(GateRefusal.POLICY_INCOMPLETE, key)
    return value


def alloc_policy_from_values(values: Mapping[str, object]) -> AllocPolicy:
    """The allocation policy of ``values``, or ``SYS.POLICY_INCOMPLETE`` naming the bad key."""
    return AllocPolicy(
        controlled_live_cap=_number(values, KEY_CAP_CONTROLLED_LIVE),
        full_live_cap=_number(values, KEY_CAP_FULL_LIVE),
        champion_share=_number(values, KEY_CHAMPION_SHARE),
        max_concurrent_challengers=_count(values, KEY_MAX_CHALLENGERS),
    )


# --- the share ----------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Placement:
    """Where one version stands: its rung and whether a challenger is in its handover dwell."""

    stage: Stage
    handover: bool = False

    def __post_init__(self) -> None:
        if type(self.stage) is not Stage or type(self.handover) is not bool:
            _refuse(GateRefusal.INPUT)
        if self.stage is Stage.RETIRED:  # LR-45 gives c only for the rungs
            _refuse(GateRefusal.INPUT)
        object.__setattr__(self, "stage", canonical_stage(self.stage))
        if self.handover and self.stage is not Stage.CONTROLLED_LIVE:
            _refuse(GateRefusal.INPUT)


def effective_share(policy: AllocPolicy, placement: Placement) -> Decimal:
    """The equity share c of ``placement`` under ``policy`` (LR-45, LR-A6), exact."""
    if type(policy) is not AllocPolicy or type(placement) is not Placement:
        _refuse(GateRefusal.INPUT)
    if placement.stage in LIVE_TIERS:
        cap = min(policy.controlled_live_cap, policy.full_live_cap)
        if placement.handover:
            return _times(cap, policy.champion_share)
        return cap
    return _ONE


@dataclass(frozen=True, slots=True)
class ShareView:
    """One version's placement under the policy in force at that moment.

    As the ``before`` of ``share_in_force`` it is the view of the previous evaluation, under the
    policy in force then; a newly installed policy (a TIGHTEN or a raise) goes only in ``after``.
    A held raise is not in force: the caller keeps the OLD policy in ``before`` until the raise
    applies, so every evaluation inside the loss event is HOLD with ``loss_event_inactive``
    FAILED, as LR-47 reads it. A ``before`` built under the raised policy while the raise waits
    is a caller error that ``share_in_force`` cannot detect (``applied`` is at most the c of such
    a ``before``): c stays clamped either way and only the row differs (PASSED, the move then
    being no raise).
    """

    policy: AllocPolicy
    placement: Placement

    def __post_init__(self) -> None:
        if type(self.policy) is not AllocPolicy or type(self.placement) is not Placement:
            _refuse(GateRefusal.INPUT)

    @property
    def share(self) -> Decimal:
        """This view's c."""
        return effective_share(self.policy, self.placement)


def raises_share(before: ShareView, after: ShareView) -> bool:
    """Whether the move ``before`` -> ``after`` is a raise that LR-47 holds in a loss event."""
    if type(before) is not ShareView or type(after) is not ShareView:
        _refuse(GateRefusal.INPUT)
    old_rank = rung_index(before.placement.stage)
    new_rank = rung_index(after.placement.stage)
    if after.placement.stage not in LIVE_TIERS or new_rank < old_rank:
        return False
    if new_rank > old_rank:
        return True
    if before.placement.handover and not after.placement.handover:
        return True
    return after.share > before.share


# --- the loss-event hold ------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class LossEventFlags:
    """The RK-28 loss-event flags as ``risk_state`` reports them (read-only, never computed)."""

    daily_latch: bool
    weekly_latch: bool
    breach_grace: bool
    breach_action: bool
    loss_state: bool
    warn_zone: bool

    def __post_init__(self) -> None:
        flags = (
            self.daily_latch,
            self.weekly_latch,
            self.breach_grace,
            self.breach_action,
            self.loss_state,
            self.warn_zone,
        )
        if not all(type(flag) is bool for flag in flags):
            _refuse(GateRefusal.INPUT)

    @property
    def active(self) -> bool:
        """Whether any loss event is active."""
        return (
            self.daily_latch
            or self.weekly_latch
            or self.breach_grace
            or self.breach_action
            or self.loss_state
            or self.warn_zone
        )


@dataclass(frozen=True, slots=True)
class LossEventHold:
    """The hold outcome: HOLD or nothing, the criterion row and the unchanged persistence count."""

    verdict: Verdict | None
    row: CriterionRow
    persistence_count: int

    @property
    def held(self) -> bool:
        """Whether the move is held."""
        return self.verdict is Verdict.HOLD


def loss_event_hold(
    *, raises: bool, flags: LossEventFlags, persistence_count: int
) -> LossEventHold:
    """LR-47: a raise during an active loss event is HOLD with ``loss_event_inactive`` failed."""
    if not _is_bool(raises) or type(flags) is not LossEventFlags:
        _refuse(GateRefusal.INPUT)
    if type(persistence_count) is not int or persistence_count < 0:
        _refuse(GateRefusal.INPUT)
    held = raises and flags.active
    outcome = RowOutcome.FAILED if held else RowOutcome.PASSED
    return LossEventHold(
        Verdict.HOLD if held else None,
        CriterionRow(Criterion.LOSS_EVENT_INACTIVE, outcome),
        persistence_count,
    )


@dataclass(frozen=True, slots=True)
class ShareInForce:
    """What applies after one evaluation: the placement and the c in force, and why.

    ``placement`` is the requested one unless the raise is held, then the earlier one. ``share``
    is the c in force; the caller persists it and passes it back as ``applied`` at the next
    evaluation. ``unclamped_share`` is the c of ``placement`` under the requested policy before
    the loss-event clamp. ``held`` is the LR-47 hold of the move (verdict HOLD); ``clamped`` says
    that the active loss event kept c at ``applied``, below ``unclamped_share``. ``row`` is the
    ``loss_event_inactive`` criterion, FAILED only when the move is held: ``promo_gate``'s meaning
    (``_graded(Criterion.LOSS_EVENT_INACTIVE, ok=not held)``), so a clamped demotion inside an
    event, which LR-47 never holds, carries a PASSED row. The clamp is audited through
    ``clamped`` and ``unclamped_share``.
    """

    placement: Placement
    share: Decimal
    unclamped_share: Decimal
    held: bool
    clamped: bool
    row: CriterionRow

    @property
    def stage(self) -> Stage:
        """The stage in force: never the requested stage of a held promotion."""
        return self.placement.stage

    @property
    def verdict(self) -> Verdict | None:
        """HOLD when the move is held, else nothing."""
        return Verdict.HOLD if self.held else None


def _applied_matches(before: ShareView, applied: Decimal) -> bool:
    """Whether ``applied`` can be the c in force at ``before``: a share, at most the c of its
    placement, and exactly 1 off the live tiers (LR-45: a version without a live tier has c 1)."""
    if not _is_share(applied):
        return False
    if before.placement.stage not in LIVE_TIERS:
        return applied == _ONE
    return applied <= before.share


def share_in_force(
    before: ShareView, after: ShareView, *, applied: Decimal, flags: LossEventFlags
) -> ShareInForce:
    """The placement and c in force after the move ``before`` -> ``after`` (LR-47, INV-05).

    ``before`` is the view of the previous evaluation, under the policy in force then; a newly
    installed policy (a TIGHTEN or a raise) goes only in ``after``. A ``before`` built under a
    newly installed TIGHTEN that lowers this version's c, with the old c as ``applied``, is
    refused (``INPUT``): that ``applied`` is above the c of such a ``before``. A held raise is
    not in force: the caller keeps the OLD policy in ``before`` until the raise applies, so every
    evaluation inside the loss event is HOLD with ``loss_event_inactive`` FAILED, as LR-47 reads
    it, and the new c applies at the first evaluation after the release. A ``before`` built under
    the raised policy while the raise waits is a caller error this function cannot detect
    (``applied`` is at most the c of such a ``before``): c stays clamped either way and only the
    row differs (PASSED, the move then being no raise). ``applied`` is the c in force before this
    evaluation as the caller persisted it, never recomputed from ``before``. The row is FAILED
    only when the move is held. Template 1.00 / 1.00 / 0.5 with a daily latch: the Champion at
    FULL_LIVE in handover (c 0.5) demoted to CONTROLLED_LIVE (cap 1.00) is at CONTROLLED_LIVE at
    once with c 0.5, and every later evaluation inside the same event keeps c 0.5 because the
    caller passes 0.5 back as ``applied``; c 1.00 applies at the first evaluation after release.
    """
    if type(before) is not ShareView or type(after) is not ShareView:
        _refuse(GateRefusal.INPUT)
    if type(flags) is not LossEventFlags or not _applied_matches(before, applied):
        _refuse(GateRefusal.INPUT)
    hold = loss_event_hold(raises=raises_share(before, after), flags=flags, persistence_count=0)
    placement = before.placement if hold.held else after.placement
    unclamped = effective_share(after.policy, placement)
    clamped = flags.active and placement.stage in LIVE_TIERS and unclamped > applied
    share = applied if clamped else unclamped
    # FAILED only on a HOLD, as promo_gate grades it; a clamp alone is recorded by ``clamped``.
    failed = hold.held
    row = CriterionRow(
        Criterion.LOSS_EVENT_INACTIVE, RowOutcome.FAILED if failed else RowOutcome.PASSED
    )
    return ShareInForce(placement, share, unclamped, hold.held, clamped, row)


# --- challengers and the summed live share ------------------------------------------------------


def challenger_admission(active_challengers: int, policy: AllocPolicy) -> int:
    """The challenger count after admitting one more, or the refusal ``CAP`` at the policy cap."""
    if type(policy) is not AllocPolicy:
        _refuse(GateRefusal.INPUT)
    if type(active_challengers) is not int or active_challengers < 0:
        _refuse(GateRefusal.INPUT)
    if active_challengers >= policy.max_concurrent_challengers:
        _refuse(GateRefusal.CAP)
    return active_challengers + 1


def live_share_sum(shares: Sequence[Decimal]) -> Decimal:
    """The exact sum of the live versions' shares, each in ``(0, 1]``."""
    total = _ZERO
    for share in shares:
        if not _is_share(share):
            _refuse(GateRefusal.INPUT)
        total = _plus(total, share)
    return total


def within_live_share_bound(shares: Sequence[Decimal], bound: Decimal) -> bool:
    """Whether the summed live share is at most ``bound`` (the caller's account-wide bound)."""
    if type(bound) is not Decimal or not bound.is_finite() or bound < _ZERO:
        _refuse(GateRefusal.INPUT)
    return live_share_sum(shares) <= bound
