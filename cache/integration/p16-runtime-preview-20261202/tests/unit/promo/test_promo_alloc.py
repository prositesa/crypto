"""Allocation share, handover and the loss-event raise kernel (learning plan LE13g).

Synthetic cases with known answers; every expected share is spelled here with
fractions.Fraction, never with the product helpers. The LR 8.3 template (1.00, 1.00, 0.5), the
LR-45 share of each rung (c = 1 off the live tiers, RETIRED refused), the LR-A6 handover product,
each raise and each non-raise of LR-47 (a demotion never raises), the loss-event hold with every
RK-28 flag alone and the persistence count kept, the placement and c in force during and after an
event with the applied c persisted by the caller (it never rises inside the event: not after a
demotion, not after a held raise; with the old policy kept in ``before``, the desk's flow, every
evaluation inside the event is HOLD with the row FAILED, and with the raised policy put there by
a caller error the row is PASSED while c stays clamped), the clamp and hold
record (the row FAILED only on a hold, as promo_gate grades it, and the clamp boundary), a
TIGHTEN put into ``before`` refused, the challenger cap, the summed live-share bound at its
boundary, the fail-closed policy (SYS.POLICY_INCOMPLETE per key), a static scan of the module's
imports and names, and one guard control per mutant that runs the real kernel and turns RED on a
source mutant (lesson 81).

One strategy LIVE rung accepts both historical labels. Both policy caps stay mandatory and
the tighter cap governs either label, including canonical handover and every loss-event clamp.
Linux execution is UNRUN-PENDING-LINUX; static preparation is not a passing receipt.
"""

import ast
import sys
import types
from collections.abc import Callable, Mapping
from dataclasses import fields, replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any, Final

import pytest

from tests.architecture.rules.scope import LATER_PHASE_CLASSES
from trader_domain import promo_alloc, promo_stage
from trader_domain.promo_alloc import (
    ALLOC_POLICY_KEYS,
    KEY_CAP_CONTROLLED_LIVE,
    KEY_CAP_FULL_LIVE,
    KEY_CHAMPION_SHARE,
    AllocPolicy,
    LossEventFlags,
    Placement,
    ShareInForce,
    ShareView,
    alloc_policy_from_values,
    challenger_admission,
    effective_share,
    live_share_sum,
    loss_event_hold,
    raises_share,
    share_in_force,
    within_live_share_bound,
)
from trader_domain.promo_gate import (
    KEY_MAX_CHALLENGERS,
    Criterion,
    GateRefusal,
    PromoGateError,
    RowOutcome,
    Verdict,
)
from trader_domain.promo_stage import LIVE_TIERS, Stage

D = Decimal
STEP: Final = D("0.000000000001")
MODULE: Final = Path(promo_alloc.__file__)
RUNGS: Final = tuple(stage for stage in Stage if stage is not Stage.RETIRED)

TEMPLATE: Final[Mapping[str, object]] = {
    "promo.alloc.CONTROLLED_LIVE.cap_fraction": D("1.00"),
    "promo.alloc.FULL_LIVE.cap_fraction": D("1.00"),
    "promo.handover.champion_share": D("0.5"),
    "promo.max_concurrent_challengers": 2,
}
"""LR 8.3 template as amended by the USER DEPARTURE of 2026-10-09, spelled independently."""

NO_EVENT: Final = LossEventFlags(
    daily_latch=False,
    weekly_latch=False,
    breach_grace=False,
    breach_action=False,
    loss_state=False,
    warn_zone=False,
)
FLAG_NAMES: Final = tuple(field.name for field in fields(LossEventFlags))


def _policy(**changed: object) -> AllocPolicy:
    return alloc_policy_from_values({**TEMPLATE, **changed})


def _staged(controlled: str = "1.00", full: str = "1.00", share: str = "0.5") -> AllocPolicy:
    return _policy(
        **{
            KEY_CAP_CONTROLLED_LIVE: D(controlled),
            KEY_CAP_FULL_LIVE: D(full),
            KEY_CHAMPION_SHARE: D(share),
        }
    )


def _view(policy: AllocPolicy, stage: Stage, *, handover: bool = False) -> ShareView:
    return ShareView(policy, Placement(stage, handover))


def _refusal(error: pytest.ExceptionInfo[PromoGateError]) -> tuple[str, str | None]:
    return error.value.code.value, error.value.key


def _event(name: str) -> LossEventFlags:
    return replace(NO_EVENT, **{name: True})


def _in_force(
    before: ShareView, after: ShareView, flags: LossEventFlags, applied: Decimal | None = None
) -> ShareInForce:
    """One evaluation. Without ``applied`` the c in force is the c of ``before``: the first
    evaluation of a version that no earlier loss event clamped."""
    return share_in_force(
        before, after, applied=before.share if applied is None else applied, flags=flags
    )


# --- the policy ---------------------------------------------------------------------------------


def test_the_template_builds_with_its_values() -> None:
    policy = _policy()
    assert Fraction(policy.controlled_live_cap) == Fraction(1)
    assert Fraction(policy.full_live_cap) == Fraction(1)
    assert Fraction(policy.champion_share) == Fraction(1, 2)
    assert policy.max_concurrent_challengers == 2
    assert set(ALLOC_POLICY_KEYS) == set(TEMPLATE)


@pytest.mark.parametrize("key", sorted(TEMPLATE))
def test_a_missing_key_is_policy_incomplete(key: str) -> None:
    values = {name: value for name, value in TEMPLATE.items() if name != key}
    with pytest.raises(PromoGateError) as error:
        alloc_policy_from_values(values)
    assert _refusal(error) == ("SYS.POLICY_INCOMPLETE", key)


@pytest.mark.parametrize(
    ("key", "bad"),
    [
        ("promo.alloc.CONTROLLED_LIVE.cap_fraction", 1.0),
        ("promo.alloc.CONTROLLED_LIVE.cap_fraction", 1),
        ("promo.alloc.CONTROLLED_LIVE.cap_fraction", "1.00"),
        ("promo.alloc.CONTROLLED_LIVE.cap_fraction", D(0)),
        ("promo.alloc.CONTROLLED_LIVE.cap_fraction", D("-0.1")),
        ("promo.alloc.CONTROLLED_LIVE.cap_fraction", D(1) + STEP),
        ("promo.alloc.CONTROLLED_LIVE.cap_fraction", D("NaN")),
        ("promo.alloc.FULL_LIVE.cap_fraction", D(0)),
        ("promo.alloc.FULL_LIVE.cap_fraction", D(1) + STEP),
        ("promo.alloc.FULL_LIVE.cap_fraction", D("Infinity")),
        ("promo.alloc.FULL_LIVE.cap_fraction", None),
        (KEY_CHAMPION_SHARE, D(0)),
        (KEY_CHAMPION_SHARE, D(1) + STEP),
        (KEY_CHAMPION_SHARE, 0.5),
        ("promo.max_concurrent_challengers", 0),
        ("promo.max_concurrent_challengers", -1),
        ("promo.max_concurrent_challengers", True),
        ("promo.max_concurrent_challengers", D(2)),
        ("promo.max_concurrent_challengers", 2.0),
    ],
)
def test_an_out_of_domain_value_is_policy_incomplete(key: str, bad: object) -> None:
    with pytest.raises(PromoGateError) as error:
        _policy(**{key: bad})
    assert _refusal(error) == ("SYS.POLICY_INCOMPLETE", key)


def test_the_domain_boundaries_are_accepted() -> None:
    edge = _policy(
        **{
            KEY_CAP_CONTROLLED_LIVE: STEP,
            KEY_CAP_FULL_LIVE: D(1),
            KEY_CHAMPION_SHARE: D(1),
            KEY_MAX_CHALLENGERS: 1,
        }
    )
    assert Fraction(edge.controlled_live_cap) == Fraction(1, 10**12)
    assert edge.max_concurrent_challengers == 1


def test_other_keys_are_ignored() -> None:
    assert _policy(**{"promo.tail_q": D("0.05")}) == _policy()


# --- the share ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("stage", "handover", "expected"),
    [
        (Stage.LAB, False, Fraction(1)),
        (Stage.OBSERVE, False, Fraction(1)),
        (Stage.PAPER, False, Fraction(1)),
        (Stage.SHADOW, False, Fraction(1)),
        (Stage.CONTROLLED_LIVE, False, Fraction(1)),
        (Stage.CONTROLLED_LIVE, True, Fraction(1, 2)),
        (Stage.FULL_LIVE, False, Fraction(1)),
        (Stage.FULL_LIVE, True, Fraction(1, 2)),
    ],
)
def test_the_template_share_of_each_stage(stage: Stage, handover: bool, expected: Fraction) -> None:
    assert Fraction(effective_share(_policy(), Placement(stage, handover))) == expected


@pytest.mark.parametrize(
    ("stage", "handover", "expected"),
    [
        (Stage.PAPER, False, Fraction(1)),
        (Stage.SHADOW, False, Fraction(1)),
        (Stage.CONTROLLED_LIVE, False, Fraction(1, 10)),
        (Stage.FULL_LIVE, False, Fraction(1, 10)),
        (Stage.CONTROLLED_LIVE, True, Fraction(1, 10) * Fraction(3, 10)),
        (Stage.FULL_LIVE, True, Fraction(1, 10) * Fraction(3, 10)),
    ],
)
def test_the_tighter_legacy_cap_governs_both_live_labels_and_handover(
    stage: Stage, handover: bool, expected: Fraction
) -> None:
    policy = _staged(controlled="0.10", full="0.8", share="0.3")
    assert Fraction(effective_share(policy, Placement(stage, handover))) == expected


@pytest.mark.parametrize("stage", [stage for stage in Stage if stage not in LIVE_TIERS])
def test_a_handover_off_the_single_live_rung_is_refused(stage: Stage) -> None:
    with pytest.raises(PromoGateError) as error:
        Placement(stage, handover=True)
    assert error.value.code is GateRefusal.INPUT


@pytest.mark.parametrize("handover", [False, True])
def test_a_retired_placement_is_refused(handover: bool) -> None:
    # LR-45 gives c only for the rungs; RETIRED is terminal and not a rung (promo_stage)
    with pytest.raises(PromoGateError) as error:
        Placement(Stage.RETIRED, handover)
    assert error.value.code is GateRefusal.INPUT


@pytest.mark.parametrize("stage", RUNGS)
def test_every_rung_is_a_placement(stage: Stage) -> None:
    expected = Stage.CONTROLLED_LIVE if stage in LIVE_TIERS else stage
    assert Placement(stage).stage is expected


@pytest.mark.parametrize(
    ("controlled", "full", "expected"), [("0.2", "0.8", "0.2"), ("0.8", "0.2", "0.2")]
)
def test_relabeling_legacy_live_cannot_escape_the_tighter_cap(
    controlled: str, full: str, expected: str
) -> None:
    policy = _staged(controlled, full)
    canonical = _view(policy, Stage.CONTROLLED_LIVE)
    legacy = _view(policy, Stage.FULL_LIVE)
    assert canonical == legacy
    assert canonical.share == D(expected)
    assert raises_share(canonical, legacy) is False
    assert raises_share(legacy, canonical) is False


@pytest.mark.parametrize("flag", FLAG_NAMES)
def test_canonical_live_handover_and_legacy_label_share_one_loss_hold(flag: str) -> None:
    policy = _staged("0.8", "0.4", "0.5")
    before = _view(policy, Stage.CONTROLLED_LIVE, handover=True)
    after = _view(policy, Stage.FULL_LIVE)
    held = _in_force(before, after, _event(flag))
    assert held.placement == Placement(Stage.CONTROLLED_LIVE, handover=True)
    assert (held.share, held.held, held.clamped) == (D("0.2"), True, False)
    assert held.row.outcome is RowOutcome.FAILED
    released = _in_force(before, after, NO_EVENT)
    assert (released.stage, released.share, released.held) == (
        Stage.CONTROLLED_LIVE,
        D("0.4"),
        False,
    )


@pytest.mark.parametrize("bad", ["FULL_LIVE", None, 5])
def test_a_stage_that_is_not_a_promo_stage_stage_is_refused(bad: Any) -> None:
    with pytest.raises(PromoGateError) as error:
        Placement(bad)
    assert error.value.code is GateRefusal.INPUT


def _module_names(source: str) -> tuple[set[str], set[str]]:
    """The classes the module defines and the module-level names it assigns."""
    tree = ast.parse(source)
    classes = {node.name for node in ast.walk(tree) if isinstance(node, ast.ClassDef)}
    assigned: set[str] = set()
    for node in tree.body:
        targets: list[ast.expr] = node.targets if isinstance(node, ast.Assign) else []
        if isinstance(node, ast.AnnAssign):
            targets = [node.target]
        assigned |= {target.id for target in targets if isinstance(target, ast.Name)}
    return classes, assigned


def test_the_stage_and_the_live_tiers_are_promo_stage_s_own() -> None:
    namespace = vars(promo_alloc)
    assert namespace["Stage"] is promo_stage.Stage
    assert namespace["LIVE_TIERS"] is promo_stage.LIVE_TIERS
    assert LIVE_TIERS == (Stage.CONTROLLED_LIVE, Stage.FULL_LIVE)
    classes, assigned = _module_names(MODULE.read_text(encoding="utf-8"))
    assert "Stage" not in classes
    assert "LIVE_TIERS" not in assigned
    # the scan finds a copy when one is planted
    copied = "class Stage:\n    pass\nLIVE_TIERS: int = 1\n"
    assert _module_names(copied) == ({"Stage"}, {"LIVE_TIERS"})


def test_an_inexact_handover_product_is_refused() -> None:
    long = D("0." + "3" * 3000)
    policy = _policy(**{KEY_CAP_FULL_LIVE: long, KEY_CHAMPION_SHARE: long})
    with pytest.raises(PromoGateError) as error:
        effective_share(policy, Placement(Stage.FULL_LIVE, handover=True))
    assert error.value.code is GateRefusal.INEXACT


# --- raises -------------------------------------------------------------------------------------

TPL: Final = _policy()
STAGED: Final = _staged("0.10")


@pytest.mark.parametrize(
    ("before", "after"),
    [
        # promotion into a live tier, even when c does not change (template: c = 1 everywhere)
        (_view(TPL, Stage.SHADOW), _view(TPL, Stage.CONTROLLED_LIVE)),
        (_view(TPL, Stage.PAPER), _view(TPL, Stage.CONTROLLED_LIVE)),
        (_view(TPL, Stage.SHADOW), _view(TPL, Stage.FULL_LIVE)),
        # the end of a handover, even when the share is already the whole cap
        (_view(TPL, Stage.FULL_LIVE, handover=True), _view(TPL, Stage.FULL_LIVE)),
        (
            _view(_staged(share="1"), Stage.FULL_LIVE, handover=True),
            _view(_staged(share="1"), Stage.FULL_LIVE),
        ),
        # a raised cap fraction or champion share reaching a live version
        (_view(STAGED, Stage.CONTROLLED_LIVE), _view(_staged("0.2"), Stage.CONTROLLED_LIVE)),
        (_view(_staged(full="0.5"), Stage.FULL_LIVE), _view(_staged(full="0.6"), Stage.FULL_LIVE)),
        (
            _view(_staged(share="0.5"), Stage.FULL_LIVE, handover=True),
            _view(_staged(share="0.6"), Stage.FULL_LIVE, handover=True),
        ),
        (
            _view(_staged(full="0.5"), Stage.FULL_LIVE, handover=True),
            _view(_staged(full="0.7"), Stage.FULL_LIVE, handover=True),
        ),
    ],
)
def test_each_raise(before: ShareView, after: ShareView) -> None:
    assert raises_share(before, after) is True


@pytest.mark.parametrize(
    ("before", "after"),
    [
        # nothing changes
        (_view(TPL, Stage.FULL_LIVE), _view(TPL, Stage.FULL_LIVE)),
        (_view(STAGED, Stage.CONTROLLED_LIVE), _view(STAGED, Stage.CONTROLLED_LIVE)),
        # legacy/canonical LIVE labels describe the same placement and share
        (_view(TPL, Stage.FULL_LIVE), _view(TPL, Stage.CONTROLLED_LIVE)),
        (
            _view(_staged("1", "0.5"), Stage.FULL_LIVE),
            _view(_staged("1", "0.5"), Stage.CONTROLLED_LIVE),
        ),
        (_view(TPL, Stage.FULL_LIVE), _view(TPL, Stage.SHADOW)),
        (_view(STAGED, Stage.CONTROLLED_LIVE), _view(STAGED, Stage.PAPER)),
        # the start of a handover and a lowered cap or share
        (_view(TPL, Stage.FULL_LIVE), _view(TPL, Stage.FULL_LIVE, handover=True)),
        (_view(_staged(full="0.6"), Stage.FULL_LIVE), _view(_staged(full="0.5"), Stage.FULL_LIVE)),
        (
            _view(_staged(share="0.6"), Stage.FULL_LIVE, handover=True),
            _view(_staged(share="0.5"), Stage.FULL_LIVE, handover=True),
        ),
        # moves that stay off the live tiers (c = 1 throughout)
        (_view(TPL, Stage.PAPER), _view(TPL, Stage.SHADOW)),
        (_view(TPL, Stage.LAB), _view(TPL, Stage.PAPER)),
        (_view(STAGED, Stage.SHADOW), _view(_staged("0.5"), Stage.SHADOW)),
        # raising the looser compatibility cap does not change the effective live bound
        (
            _view(_staged("0.1", "0.5"), Stage.FULL_LIVE),
            _view(_staged("0.1", "0.8"), Stage.FULL_LIVE),
        ),
        # a raised champion share while no handover runs does not change c
        (
            _view(_staged(share="0.5"), Stage.FULL_LIVE),
            _view(_staged(share="0.6"), Stage.FULL_LIVE),
        ),
    ],
)
def test_each_non_raise(before: ShareView, after: ShareView) -> None:
    assert raises_share(before, after) is False


def test_a_cap_raise_by_the_smallest_step_raises_and_an_equal_cap_does_not() -> None:
    before = _view(_staged(full="0.5"), Stage.FULL_LIVE)
    stepped = _view(_staged(full=str(D("0.5") + STEP)), Stage.FULL_LIVE)
    same = _view(_staged(full="0.50"), Stage.FULL_LIVE)
    assert raises_share(before, stepped) is True
    assert raises_share(before, same) is False


@pytest.mark.parametrize("bad", [None, Placement(Stage.PAPER), "FULL_LIVE"])
def test_raises_share_refuses_a_malformed_view(bad: Any) -> None:
    with pytest.raises(PromoGateError) as error:
        raises_share(bad, _view(TPL, Stage.FULL_LIVE))
    assert error.value.code is GateRefusal.INPUT


# --- the loss-event hold ------------------------------------------------------------------------


@pytest.mark.parametrize("flag", FLAG_NAMES)
def test_a_raise_inside_any_loss_event_is_held(flag: str) -> None:
    flags = _event(flag)
    snapshot = replace(flags)
    hold = loss_event_hold(raises=True, flags=flags, persistence_count=2)
    assert hold.verdict is Verdict.HOLD
    assert hold.held is True
    assert hold.row.criterion is Criterion.LOSS_EVENT_INACTIVE
    assert hold.row.criterion.value == "loss_event_inactive"
    assert hold.row.outcome is RowOutcome.FAILED
    assert hold.persistence_count == 2
    assert flags == snapshot


def test_a_raise_without_a_loss_event_passes_the_criterion() -> None:
    hold = loss_event_hold(raises=True, flags=NO_EVENT, persistence_count=3)
    assert hold.verdict is None
    assert hold.held is False
    assert hold.row.criterion is Criterion.LOSS_EVENT_INACTIVE
    assert hold.row.outcome is RowOutcome.PASSED
    assert hold.persistence_count == 3


def test_a_non_raise_is_never_held_even_with_every_flag_set() -> None:
    every = LossEventFlags(*(True for _ in FLAG_NAMES))
    hold = loss_event_hold(raises=False, flags=every, persistence_count=1)
    assert hold.verdict is None
    assert hold.row.outcome is RowOutcome.PASSED
    assert hold.persistence_count == 1


@pytest.mark.parametrize(
    ("raises", "count"), [(1, 0), (None, 0), (True, -1), (True, True), (True, D(1))]
)
def test_loss_event_hold_refuses_malformed_inputs(raises: Any, count: Any) -> None:
    with pytest.raises(PromoGateError) as error:
        loss_event_hold(raises=raises, flags=NO_EVENT, persistence_count=count)
    assert error.value.code is GateRefusal.INPUT


@pytest.mark.parametrize("flag", FLAG_NAMES)
def test_a_flag_that_is_not_a_bool_is_refused(flag: str) -> None:
    values: dict[str, Any] = dict.fromkeys(FLAG_NAMES, False)
    values[flag] = 1
    with pytest.raises(PromoGateError) as error:
        LossEventFlags(**values)
    assert error.value.code is GateRefusal.INPUT


# --- the placement and the c in force -----------------------------------------------------------


@pytest.mark.parametrize("flag", FLAG_NAMES)
def test_the_share_in_force_keeps_the_earlier_c_while_a_raise_is_held(flag: str) -> None:
    before = _view(_staged(full="0.5"), Stage.FULL_LIVE)
    after = _view(_staged(full="0.8"), Stage.FULL_LIVE)
    held = _in_force(before, after, _event(flag))
    assert Fraction(held.share) == Fraction(1, 2)
    assert held.held is True
    assert held.stage is Stage.CONTROLLED_LIVE
    assert Fraction(_in_force(before, after, NO_EVENT).share) == Fraction(4, 5)


@pytest.mark.parametrize("flag", FLAG_NAMES)
def test_the_end_of_a_handover_waits_for_the_release(flag: str) -> None:
    before = _view(TPL, Stage.FULL_LIVE, handover=True)
    after = _view(TPL, Stage.FULL_LIVE)
    held = _in_force(before, after, _event(flag))
    assert Fraction(held.share) == Fraction(1, 2)
    assert held.placement == Placement(Stage.FULL_LIVE, handover=True)
    released = _in_force(before, after, NO_EVENT)
    assert Fraction(released.share) == Fraction(1)
    assert released.placement == Placement(Stage.FULL_LIVE)


@pytest.mark.parametrize("flag", FLAG_NAMES)
def test_a_lower_c_applies_at_once_inside_a_loss_event(flag: str) -> None:
    flags = _event(flag)
    tightened_cap = _in_force(
        _view(_staged("0.8", "0.8"), Stage.FULL_LIVE),
        _view(_staged("0.10", "0.8"), Stage.CONTROLLED_LIVE),
        flags,
    )
    assert Fraction(tightened_cap.share) == Fraction(1, 10)
    assert tightened_cap.stage is Stage.CONTROLLED_LIVE
    tightened = _in_force(
        _view(_staged(full="0.8"), Stage.FULL_LIVE),
        _view(_staged(full="0.4"), Stage.FULL_LIVE),
        flags,
    )
    assert Fraction(tightened.share) == Fraction(2, 5)
    handover = _in_force(
        _view(TPL, Stage.FULL_LIVE), _view(TPL, Stage.FULL_LIVE, handover=True), flags
    )
    assert Fraction(handover.share) == Fraction(1, 2)
    for lowered in (tightened_cap, tightened, handover):
        assert lowered.held is False
        assert lowered.clamped is False
        assert lowered.row.outcome is RowOutcome.PASSED


@pytest.mark.parametrize("flags", [NO_EVENT, _event("daily_latch")], ids=["no-event", "event"])
def test_a_tighten_put_into_before_with_the_old_c_is_refused(flags: LossEventFlags) -> None:
    """Review p16 r3c MINOR 3: ``before`` is the view of the previous evaluation, under the policy
    in force then, and a newly installed TIGHTEN goes only in ``after`` (the tightened case
    above). With the TIGHTEN (FULL_LIVE cap 0.4) put into ``before`` and the persisted old c 0.8
    as ``applied``, the call is refused with INPUT; the same move with the old policy in
    ``before`` applies c 0.4 at once.

    Mutant: M8-applied-check-removed (control M8b in GUARDS: the stale 0.8 is accepted).
    """
    old = _view(_staged(full="0.8"), Stage.FULL_LIVE)
    new = _view(_staged(full="0.4"), Stage.FULL_LIVE)
    applied = old.share
    at_once = share_in_force(old, new, applied=applied, flags=flags)
    assert (Fraction(applied), Fraction(at_once.share)) == (Fraction(4, 5), Fraction(2, 5))
    assert (at_once.held, at_once.clamped) == (False, False)
    with pytest.raises(PromoGateError) as error:
        share_in_force(new, new, applied=applied, flags=flags)
    assert _refusal(error) == ("INPUT", None)


@pytest.mark.parametrize("flag", FLAG_NAMES)
def test_relabeling_a_handover_does_not_end_the_loss_hold(flag: str) -> None:
    # The legacy label is not a demotion. Ending handover still raises c and must wait.
    before = _view(TPL, Stage.FULL_LIVE, handover=True)
    after = _view(TPL, Stage.CONTROLLED_LIVE)
    assert raises_share(before, after) is True
    inside = _in_force(before, after, _event(flag))
    assert inside.stage is Stage.CONTROLLED_LIVE
    assert Fraction(inside.share) == Fraction(1, 2)
    assert Fraction(inside.unclamped_share) == Fraction(1, 2)
    assert inside.held is True
    assert inside.placement.handover is True
    assert Fraction(_in_force(before, after, NO_EVENT).share) == Fraction(1)
    # The summed live share does not rise through the held handover end.
    challenger = D(1)
    before_sum = live_share_sum([before.share, challenger])
    after_sum = live_share_sum([inside.share, challenger])
    assert after_sum <= before_sum
    assert Fraction(after_sum) == Fraction(3, 2)


@pytest.mark.parametrize("flag", FLAG_NAMES)
def test_the_applied_c_stays_in_force_at_every_evaluation_of_the_event(flag: str) -> None:
    # A persisted smaller live c cannot rise merely because the same event is evaluated again.
    flags = _event(flag)
    held = _in_force(
        _view(TPL, Stage.FULL_LIVE, handover=True), _view(TPL, Stage.CONTROLLED_LIVE), flags
    )
    assert (held.stage, Fraction(held.share)) == (Stage.CONTROLLED_LIVE, Fraction(1, 2))
    here = _view(TPL, Stage.CONTROLLED_LIVE)
    applied = held.share
    for _ in range(3):
        again = share_in_force(here, here, applied=applied, flags=flags)
        assert (again.stage, Fraction(again.share)) == (Stage.CONTROLLED_LIVE, Fraction(1, 2))
        assert Fraction(again.unclamped_share) == Fraction(1)
        assert again.held is False
        assert again.clamped is True
        applied = again.share
    released = share_in_force(here, here, applied=applied, flags=NO_EVENT)
    assert (released.stage, Fraction(released.share)) == (Stage.CONTROLLED_LIVE, Fraction(1))
    assert released.clamped is False
    assert released.row.outcome is RowOutcome.PASSED


@pytest.mark.parametrize(
    ("old", "new", "stage", "handover", "held_c", "new_c"),
    [
        # a raised FULL_LIVE cap fraction
        (
            _staged(full="0.5"),
            _staged(full="0.8"),
            Stage.FULL_LIVE,
            False,
            Fraction(1, 2),
            Fraction(4, 5),
        ),
        # a raised champion share during a handover (FULL_LIVE cap 1)
        (
            _staged(share="0.5"),
            _staged(share="0.6"),
            Stage.FULL_LIVE,
            True,
            Fraction(1, 2),
            Fraction(3, 5),
        ),
        # a raised CONTROLLED_LIVE cap fraction reaching a CONTROLLED_LIVE version
        (
            _staged("0.10"),
            _staged("0.2"),
            Stage.CONTROLLED_LIVE,
            False,
            Fraction(1, 10),
            Fraction(1, 5),
        ),
    ],
)
@pytest.mark.parametrize("flag", FLAG_NAMES)
def test_an_installed_raise_waits_for_the_release(
    old: AllocPolicy,
    new: AllocPolicy,
    stage: Stage,
    handover: bool,
    held_c: Fraction,
    new_c: Fraction,
    flag: str,
) -> None:
    """The caller-error flow, not the desk's (review p16 r4c MINOR 1): after the held raise the
    caller puts the raised policy into ``before`` while the raise still waits. ``share_in_force``
    cannot detect that (``applied`` is at most the c of such a ``before``) and the move is then
    no raise: the row is PASSED and the verdict None, while c stays clamped at the old value and
    the new c applies only after the release. The desk keeps the old policy in ``before`` until
    the raise applies (HOLD with the row FAILED at every evaluation of the event: the next test).

    Mutant: M6-c-recomputed-from-the-installed-policy (GUARDS: c recomputed from such a
    ``before`` rises to the new c inside the event).
    """
    flags = _event(flag)
    held = _in_force(
        _view(old, stage, handover=handover), _view(new, stage, handover=handover), flags
    )
    assert held.held is True
    assert held.verdict is Verdict.HOLD
    assert Fraction(held.share) == held_c
    # the caller error: the raised policy put into ``before`` while the raise waits; the next
    # evaluation is then no raise of the view
    installed = _view(new, stage, handover=handover)
    assert raises_share(installed, installed) is False
    again = share_in_force(installed, installed, applied=held.share, flags=flags)
    assert again.held is False
    assert again.clamped is True
    # clamped but not held: the row keeps promo_gate's meaning (FAILED only on a HOLD)
    assert again.row.outcome is RowOutcome.PASSED
    assert Fraction(again.unclamped_share) == new_c
    assert Fraction(again.share) == held_c
    released = share_in_force(installed, installed, applied=again.share, flags=NO_EVENT)
    assert Fraction(released.share) == new_c
    assert released.clamped is False


@pytest.mark.parametrize(
    ("old", "new", "stage", "handover", "held_c", "new_c"),
    [
        # a raised FULL_LIVE cap fraction
        (
            _staged(full="0.5"),
            _staged(full="0.8"),
            Stage.FULL_LIVE,
            False,
            Fraction(1, 2),
            Fraction(4, 5),
        ),
        # a raised champion share during a handover (FULL_LIVE cap 1)
        (
            _staged(share="0.5"),
            _staged(share="0.6"),
            Stage.FULL_LIVE,
            True,
            Fraction(1, 2),
            Fraction(3, 5),
        ),
        # a raised CONTROLLED_LIVE cap fraction reaching a CONTROLLED_LIVE version
        (
            _staged("0.10"),
            _staged("0.2"),
            Stage.CONTROLLED_LIVE,
            False,
            Fraction(1, 10),
            Fraction(1, 5),
        ),
    ],
)
@pytest.mark.parametrize("flag", FLAG_NAMES)
def test_a_held_raise_with_the_old_policy_in_before_is_hold_at_every_evaluation_of_the_event(
    old: AllocPolicy,
    new: AllocPolicy,
    stage: Stage,
    handover: bool,
    held_c: Fraction,
    new_c: Fraction,
    flag: str,
) -> None:
    """The desk's flow (review p16 r4c MINOR 1; LR-47, docs/LEARNING_RESEARCH.md:256): a raise
    held by a loss event is not in force, so the caller keeps the OLD policy in ``before`` until
    the raise applies and passes the persisted c back as ``applied``. Each of three consecutive
    evaluations inside the event is HOLD with ``loss_event_inactive`` FAILED, keeps the earlier
    placement and the old c (clamped below the new c); the first evaluation after the release
    applies the new c with the row PASSED and no verdict.

    Mutant: M11-larger-c-not-a-raise (GUARDS: ``raises_share`` no longer counts a larger c, so
    the evaluations inside the event are not held and their row is PASSED).
    """
    flags = _event(flag)
    before = _view(old, stage, handover=handover)
    after = _view(new, stage, handover=handover)
    applied = before.share
    assert Fraction(applied) == held_c
    for _ in range(3):
        inside = share_in_force(before, after, applied=applied, flags=flags)
        assert (inside.held, inside.verdict) == (True, Verdict.HOLD)
        assert inside.row.criterion is Criterion.LOSS_EVENT_INACTIVE
        assert inside.row.outcome is RowOutcome.FAILED
        assert inside.placement == Placement(stage, handover)
        assert (Fraction(inside.share), Fraction(inside.unclamped_share)) == (held_c, new_c)
        assert inside.clamped is True
        applied = inside.share
    released = share_in_force(before, after, applied=applied, flags=NO_EVENT)
    assert (released.held, released.verdict, released.clamped) == (False, None, False)
    assert released.row.outcome is RowOutcome.PASSED
    assert released.placement == Placement(stage, handover)
    assert Fraction(released.share) == new_c


@pytest.mark.parametrize(
    ("policy", "before", "after", "c_before", "c_after"),
    [
        (TPL, Stage.SHADOW, Stage.CONTROLLED_LIVE, Fraction(1), Fraction(1)),
        (TPL, Stage.SHADOW, Stage.FULL_LIVE, Fraction(1), Fraction(1)),
        (STAGED, Stage.PAPER, Stage.CONTROLLED_LIVE, Fraction(1), Fraction(1, 10)),
    ],
)
@pytest.mark.parametrize("flag", FLAG_NAMES)
def test_a_held_promotion_keeps_the_stage_in_force(
    policy: AllocPolicy,
    before: Stage,
    after: Stage,
    c_before: Fraction,
    c_after: Fraction,
    flag: str,
) -> None:
    # the stage in force comes with its c, so a caller cannot pair the requested live stage
    # with the c of the stage it has not reached (the non-live c = 1 among them)
    held = _in_force(_view(policy, before), _view(policy, after), _event(flag))
    assert (held.stage, Fraction(held.share), held.verdict) == (before, c_before, Verdict.HOLD)
    assert held.placement == Placement(before)
    released = _in_force(_view(policy, before), _view(policy, after), NO_EVENT)
    canonical_after = Stage.CONTROLLED_LIVE if after in LIVE_TIERS else after
    assert (released.stage, Fraction(released.share), released.verdict) == (
        canonical_after,
        c_after,
        None,
    )


@pytest.mark.parametrize("flag", FLAG_NAMES)
def test_a_demotion_off_the_live_tiers_takes_the_non_live_share(flag: str) -> None:
    before = _view(TPL, Stage.FULL_LIVE, handover=True)
    after = _view(TPL, Stage.SHADOW)
    result = _in_force(before, after, _event(flag))
    assert (result.stage, Fraction(result.share)) == (Stage.SHADOW, Fraction(1))
    assert result.clamped is False
    assert result.held is False


@pytest.mark.parametrize(
    ("before", "after", "flags", "held", "clamped"),
    [
        # a handover end remains a held raise after normalizing legacy LIVE
        (
            _view(TPL, Stage.FULL_LIVE, handover=True),
            _view(TPL, Stage.CONTROLLED_LIVE),
            _event("daily_latch"),
            True,
            False,
        ),
        # a held promotion with the same c: held, not clamped
        (
            _view(TPL, Stage.SHADOW),
            _view(TPL, Stage.CONTROLLED_LIVE),
            _event("loss_state"),
            True,
            False,
        ),
        # a held cap raise: held, and c kept below the new cap
        (
            _view(_staged(full="0.5"), Stage.FULL_LIVE),
            _view(_staged(full="0.8"), Stage.FULL_LIVE),
            _event("warn_zone"),
            True,
            True,
        ),
        # a lower c inside the event and any move without one: neither
        (
            _view(TPL, Stage.FULL_LIVE),
            _view(TPL, Stage.FULL_LIVE, handover=True),
            _event("weekly_latch"),
            False,
            False,
        ),
        (_view(TPL, Stage.SHADOW), _view(TPL, Stage.CONTROLLED_LIVE), NO_EVENT, False, False),
        (
            _view(TPL, Stage.FULL_LIVE, handover=True),
            _view(TPL, Stage.CONTROLLED_LIVE),
            NO_EVENT,
            False,
            False,
        ),
        # A held SHADOW-to-LIVE promotion keeps the non-live c 1, equal to applied.
        (
            _view(STAGED, Stage.SHADOW),
            _view(STAGED, Stage.FULL_LIVE),
            _event("breach_grace"),
            True,
            False,
        ),
        # a template no-op at FULL_LIVE with applied 1 inside the event: neither, row PASSED
        (
            _view(TPL, Stage.FULL_LIVE),
            _view(TPL, Stage.FULL_LIVE),
            _event("breach_action"),
            False,
            False,
        ),
    ],
)
def test_the_hold_and_the_clamp_are_recorded(
    before: ShareView, after: ShareView, flags: LossEventFlags, held: bool, clamped: bool
) -> None:
    """The row is FAILED only when the move is held, promo_gate's meaning; a clamp is recorded
    by ``clamped`` and ``unclamped_share`` (mutant M7: failed = held or clamped). At the clamp
    boundary unclamped c equals applied and nothing is clamped (mutant M10: ``>=``)."""
    result = _in_force(before, after, flags)
    assert (result.held, result.clamped) == (held, clamped)
    assert result.verdict is (Verdict.HOLD if held else None)
    assert result.row.criterion is Criterion.LOSS_EVENT_INACTIVE
    assert result.row.outcome is (RowOutcome.FAILED if held else RowOutcome.PASSED)
    assert (result.row.observed, result.row.bound) == (None, None)
    assert (result.share < result.unclamped_share) is clamped


@pytest.mark.parametrize(
    ("before", "applied"),
    [
        # above the c of a live placement: not a c that can be in force there
        (_view(_staged(full="0.5"), Stage.FULL_LIVE), D("0.5") + STEP),
        (_view(STAGED, Stage.CONTROLLED_LIVE), D(1)),
        (_view(TPL, Stage.FULL_LIVE, handover=True), D(1)),
        # off the live tiers c is 1 (LR-45)
        (_view(TPL, Stage.SHADOW), D("0.5")),
        (_view(TPL, Stage.PAPER), D(1) - STEP),
        # not a share in (0, 1]
        (_view(TPL, Stage.FULL_LIVE), D(0)),
        (_view(TPL, Stage.FULL_LIVE), D("-0.5")),
        (_view(TPL, Stage.FULL_LIVE), D(1) + STEP),
        (_view(TPL, Stage.FULL_LIVE), D("NaN")),
        (_view(TPL, Stage.FULL_LIVE), 0.5),
        (_view(TPL, Stage.FULL_LIVE), "0.5"),
        (_view(TPL, Stage.FULL_LIVE), 1),
        (_view(TPL, Stage.FULL_LIVE), None),
    ],
)
@pytest.mark.parametrize("flags", [NO_EVENT, _event("daily_latch")])
def test_an_applied_c_that_cannot_be_in_force_is_refused(
    before: ShareView, applied: Any, flags: LossEventFlags
) -> None:
    with pytest.raises(PromoGateError) as error:
        share_in_force(before, before, applied=applied, flags=flags)
    assert error.value.code is GateRefusal.INPUT


def test_the_applied_c_boundaries_are_accepted() -> None:
    live = _view(_staged(full="0.5"), Stage.FULL_LIVE)
    at_the_c = share_in_force(live, live, applied=D("0.50"), flags=_event("daily_latch"))
    assert Fraction(at_the_c.share) == Fraction(1, 2)
    smallest = share_in_force(live, live, applied=STEP, flags=_event("daily_latch"))
    assert Fraction(smallest.share) == Fraction(1, 10**12)
    assert smallest.clamped is True
    off = share_in_force(
        _view(TPL, Stage.SHADOW), _view(TPL, Stage.SHADOW), applied=D("1.0"), flags=NO_EVENT
    )
    assert Fraction(off.share) == Fraction(1)


@pytest.mark.parametrize(
    ("before", "after", "flags"),
    [
        (None, _view(TPL, Stage.FULL_LIVE), NO_EVENT),
        (_view(TPL, Stage.FULL_LIVE), Placement(Stage.FULL_LIVE), NO_EVENT),
        (_view(TPL, Stage.FULL_LIVE), _view(TPL, Stage.FULL_LIVE), None),
        (_view(TPL, Stage.FULL_LIVE), _view(TPL, Stage.FULL_LIVE), True),
    ],
)
def test_share_in_force_refuses_malformed_inputs(before: Any, after: Any, flags: Any) -> None:
    with pytest.raises(PromoGateError) as error:
        share_in_force(before, after, applied=D(1), flags=flags)
    assert error.value.code is GateRefusal.INPUT


# --- challengers --------------------------------------------------------------------------------


@pytest.mark.parametrize(("cap", "active"), [(1, 0), (2, 0), (2, 1), (3, 2)])
def test_a_challenger_below_the_cap_is_admitted(cap: int, active: int) -> None:
    assert challenger_admission(active, _policy(**{KEY_MAX_CHALLENGERS: cap})) == active + 1


@pytest.mark.parametrize(("cap", "active"), [(1, 1), (2, 2), (2, 3), (3, 3)])
def test_a_challenger_at_the_cap_is_refused(cap: int, active: int) -> None:
    with pytest.raises(PromoGateError) as error:
        challenger_admission(active, _policy(**{KEY_MAX_CHALLENGERS: cap}))
    assert error.value.code is GateRefusal.CAP


@pytest.mark.parametrize("bad", [-1, True, None, D(1)])
def test_challenger_admission_refuses_a_malformed_count(bad: Any) -> None:
    with pytest.raises(PromoGateError) as error:
        challenger_admission(bad, _policy())
    assert error.value.code is GateRefusal.INPUT


# --- the summed live share ----------------------------------------------------------------------


def test_the_summed_live_share_is_exact() -> None:
    shares = [D("0.1"), D("0.2"), D("0.5")]
    assert Fraction(live_share_sum(shares)) == Fraction(4, 5)
    assert Fraction(live_share_sum([])) == Fraction(0)


def test_the_summed_live_share_bound_at_its_boundary() -> None:
    shares = [D("0.5"), D("1.00")]  # a template handover: the Champion at 0.5, the Challenger at 1
    assert within_live_share_bound(shares, D("1.5")) is True
    assert within_live_share_bound(shares, D("1.5") - STEP) is False
    assert within_live_share_bound(shares, D("1.5") + STEP) is True


@pytest.mark.parametrize("bad", [D(0), D("-0.1"), D(1) + STEP, D("NaN"), 0.5, 1])
def test_a_live_share_outside_its_domain_is_refused(bad: Any) -> None:
    with pytest.raises(PromoGateError) as error:
        live_share_sum([D("0.5"), bad])
    assert error.value.code is GateRefusal.INPUT


@pytest.mark.parametrize("bad", [D(-1), D("NaN"), D("Infinity"), 1, None])
def test_a_malformed_bound_is_refused(bad: Any) -> None:
    with pytest.raises(PromoGateError) as error:
        within_live_share_bound([D("0.5")], bad)
    assert error.value.code is GateRefusal.INPUT


def test_an_inexact_sum_is_refused() -> None:
    with pytest.raises(PromoGateError) as error:
        live_share_sum([D(1), D("1E-5000")])
    assert error.value.code is GateRefusal.INEXACT


# --- guard controls and their mutants (lesson 81) -----------------------------------------------
#
# Each control builds its inputs from the module it is given and runs that module's kernel. It is
# True on the imported module and on a copy built from the unchanged source, and False on the copy
# whose source carries the control's mutant. The mutants are the r2d probe's M1 to M5 (the clamp
# removed, flags.active dropped, the live-tier scope dropped, the loss hold removed, a demotion
# counted as a raise), the plan's LE13 mutation "the loss hold removed" (LM), the r3c mutants
# of the applied c, the stage in force and the RETIRED refusal, and the round 4 mutants of the
# r3c review: the row FAILED on a clamp alone (M7, "failed = held or clamped"), the applied-c
# check removed under a TIGHTEN put into ``before`` (M8b) and the clamp at equality (M10), and
# the round 5 mutant of the r4c review: a larger c not counted as a raise (M11), against the
# held raise with the old policy kept in ``before``.

LATCH: Final = "daily_latch"


def _m_policy(module: types.ModuleType, **changed: object) -> Any:
    return module.alloc_policy_from_values({**TEMPLATE, **changed})


def _m_view(module: types.ModuleType, policy: Any, stage: Stage, *, handover: bool = False) -> Any:
    return module.ShareView(policy, module.Placement(stage, handover))


def _m_flags(module: types.ModuleType, *, active: bool) -> Any:
    values: dict[str, Any] = dict.fromkeys(FLAG_NAMES, False)
    values[LATCH] = active
    return module.LossEventFlags(**values)


def _m_persisted_clamp(module: types.ModuleType) -> Any:
    """The persisted smaller LIVE c survives another evaluation of the active loss event."""
    tpl = _m_policy(module)
    return module.share_in_force(
        _m_view(module, tpl, Stage.FULL_LIVE),
        _m_view(module, tpl, Stage.CONTROLLED_LIVE),
        applied=D("0.5"),
        flags=_m_flags(module, active=True),
    )


def _persisted_c_stays_clamped(module: types.ModuleType) -> bool:
    """Persisted c 1/2 survives both this and the next evaluation of the active event."""
    first = _m_persisted_clamp(module)
    here = _m_view(module, _m_policy(module), Stage.CONTROLLED_LIVE)
    again = module.share_in_force(
        here, here, applied=first.share, flags=_m_flags(module, active=True)
    )
    observed = (first.stage, Fraction(first.share), Fraction(again.share))
    return observed == (Stage.CONTROLLED_LIVE, Fraction(1, 2), Fraction(1, 2))


def _installed_policy_waits_for_the_release(module: types.ModuleType) -> bool:
    """A held FULL_LIVE cap raise 0.5 to 0.8, then the new policy put into ``before`` while the
    raise waits (the caller-error flow ``share_in_force`` cannot detect): c stays 1/2 inside the
    event and is 4/5 at the first evaluation after the release."""
    old = _m_policy(module, **{KEY_CAP_FULL_LIVE: D("0.5")})
    new = _m_policy(module, **{KEY_CAP_FULL_LIVE: D("0.8")})
    event = _m_flags(module, active=True)
    held = module.share_in_force(
        _m_view(module, old, Stage.FULL_LIVE),
        _m_view(module, new, Stage.FULL_LIVE),
        applied=D("0.5"),
        flags=event,
    )
    installed = _m_view(module, new, Stage.FULL_LIVE)
    again = module.share_in_force(installed, installed, applied=held.share, flags=event)
    released = module.share_in_force(
        installed, installed, applied=again.share, flags=_m_flags(module, active=False)
    )
    observed = (Fraction(held.share), Fraction(again.share), Fraction(released.share))
    return observed == (Fraction(1, 2), Fraction(1, 2), Fraction(4, 5))


def _held_raise_is_hold_at_every_evaluation(module: types.ModuleType) -> bool:
    """The desk's flow: a held FULL_LIVE cap raise 0.5 to 0.8 with the old policy kept in
    ``before`` is HOLD with the row FAILED and c 1/2 at three consecutive evaluations inside the
    event, then c 4/5 with the row PASSED and no verdict at the first one after the release."""
    old = _m_view(module, _m_policy(module, **{KEY_CAP_FULL_LIVE: D("0.5")}), Stage.FULL_LIVE)
    new = _m_view(module, _m_policy(module, **{KEY_CAP_FULL_LIVE: D("0.8")}), Stage.FULL_LIVE)
    event = _m_flags(module, active=True)
    applied = D("0.5")
    inside: list[tuple[Any, Any, Fraction]] = []
    for _ in range(3):
        result = module.share_in_force(old, new, applied=applied, flags=event)
        inside.append((result.verdict, result.row.outcome, Fraction(result.share)))
        applied = result.share
    released = module.share_in_force(
        old, new, applied=applied, flags=_m_flags(module, active=False)
    )
    observed = (inside, released.verdict, released.row.outcome, Fraction(released.share))
    expected = (
        [(Verdict.HOLD, RowOutcome.FAILED, Fraction(1, 2))] * 3,
        None,
        RowOutcome.PASSED,
        Fraction(4, 5),
    )
    return observed == expected


def _clamp_alone_leaves_the_row_passed(module: types.ModuleType) -> bool:
    """An unchanged placement is not held: its persisted clamp is recorded by ``clamped`` and
    ``unclamped_share`` and its ``loss_event_inactive`` row is PASSED, promo_gate's meaning; a
    held cap raise in the same event still has the row FAILED."""
    first = _m_persisted_clamp(module)
    observed = (
        first.held,
        first.clamped,
        Fraction(first.share),
        Fraction(first.unclamped_share),
        first.row.criterion,
        first.row.outcome,
    )
    expected = (
        False,
        True,
        Fraction(1, 2),
        Fraction(1),
        Criterion.LOSS_EVENT_INACTIVE,
        RowOutcome.PASSED,
    )
    raised = module.share_in_force(
        _m_view(module, _m_policy(module, **{KEY_CAP_FULL_LIVE: D("0.5")}), Stage.FULL_LIVE),
        _m_view(module, _m_policy(module, **{KEY_CAP_FULL_LIVE: D("0.8")}), Stage.FULL_LIVE),
        applied=D("0.5"),
        flags=_m_flags(module, active=True),
    )
    held = (raised.held, raised.row.outcome) == (True, RowOutcome.FAILED)
    return observed == expected and held


def _clamp_is_strict_at_equality(module: types.ModuleType) -> bool:
    """Equal c is no clamp, for a LIVE no-op and for a held SHADOW-to-LIVE move."""
    event = _m_flags(module, active=True)
    live = _m_view(module, _m_policy(module), Stage.FULL_LIVE)
    noop = module.share_in_force(live, live, applied=D(1), flags=event)
    staged = _m_policy(module, **{KEY_CAP_CONTROLLED_LIVE: D("0.10")})
    promoted = module.share_in_force(
        _m_view(module, staged, Stage.SHADOW),
        _m_view(module, staged, Stage.FULL_LIVE),
        applied=D(1),
        flags=event,
    )
    observed = (noop.clamped, noop.row.outcome, promoted.held, promoted.clamped)
    return observed == (False, RowOutcome.PASSED, True, False)


def _tighten_in_before_is_refused(module: types.ModuleType) -> bool:
    """A FULL_LIVE TIGHTEN 0.8 -> 0.4 put into ``before`` with the persisted old c 0.8 is
    refused; the same move with the old policy in ``before`` applies c 0.4 at once."""
    event = _m_flags(module, active=True)
    old = _m_view(module, _m_policy(module, **{KEY_CAP_FULL_LIVE: D("0.8")}), Stage.FULL_LIVE)
    new = _m_view(module, _m_policy(module, **{KEY_CAP_FULL_LIVE: D("0.4")}), Stage.FULL_LIVE)
    at_once = module.share_in_force(old, new, applied=D("0.8"), flags=event)
    if Fraction(at_once.share) != Fraction(2, 5):
        return False
    try:
        module.share_in_force(new, new, applied=D("0.8"), flags=event)
    except PromoGateError as error:
        return error.code is GateRefusal.INPUT
    return False


def _release_applies_the_new_c(module: types.ModuleType) -> bool:
    """After the release, CONTROLLED_LIVE (cap 1) with an applied c of 1/2 gets c 1."""
    here = _m_view(module, _m_policy(module), Stage.CONTROLLED_LIVE)
    released = module.share_in_force(
        here, here, applied=D("0.5"), flags=_m_flags(module, active=False)
    )
    return (Fraction(released.share), released.clamped) == (Fraction(1), False)


def _non_live_demotion_takes_c_one(module: types.ModuleType) -> bool:
    """FULL_LIVE in handover (c 1/2) demoted to SHADOW inside the event has the non-live c 1."""
    tpl = _m_policy(module)
    result = module.share_in_force(
        _m_view(module, tpl, Stage.FULL_LIVE, handover=True),
        _m_view(module, tpl, Stage.SHADOW),
        applied=D("0.5"),
        flags=_m_flags(module, active=True),
    )
    return (result.stage, Fraction(result.share), result.clamped) == (
        Stage.SHADOW,
        Fraction(1),
        False,
    )


def _held_promotion_keeps_its_stage(module: types.ModuleType) -> bool:
    """SHADOW to CONTROLLED_LIVE inside the event is HOLD and stays at SHADOW with c 1."""
    tpl = _m_policy(module)
    result = module.share_in_force(
        _m_view(module, tpl, Stage.SHADOW),
        _m_view(module, tpl, Stage.CONTROLLED_LIVE),
        applied=D(1),
        flags=_m_flags(module, active=True),
    )
    return (result.stage, Fraction(result.share), result.verdict) == (
        Stage.SHADOW,
        Fraction(1),
        Verdict.HOLD,
    )


def _a_raise_in_an_event_is_held(module: types.ModuleType) -> bool:
    """LE13 'the loss hold removed': the kernel holds a raise inside the event."""
    hold = module.loss_event_hold(
        raises=True, flags=_m_flags(module, active=True), persistence_count=2
    )
    observed = (hold.verdict, hold.row.criterion, hold.row.outcome, hold.persistence_count)
    expected = (Verdict.HOLD, Criterion.LOSS_EVENT_INACTIVE, RowOutcome.FAILED, 2)
    return observed == expected and _held_promotion_keeps_its_stage(module)


def _a_raise_without_an_event_applies(module: types.ModuleType) -> bool:
    """SHADOW to CONTROLLED_LIVE (cap 0.10) without an event is at CONTROLLED_LIVE with c 1/10."""
    staged = _m_policy(module, **{KEY_CAP_CONTROLLED_LIVE: D("0.10")})
    result = module.share_in_force(
        _m_view(module, staged, Stage.SHADOW),
        _m_view(module, staged, Stage.CONTROLLED_LIVE),
        applied=D(1),
        flags=_m_flags(module, active=False),
    )
    return (result.stage, Fraction(result.share), result.held) == (
        Stage.CONTROLLED_LIVE,
        Fraction(1, 10),
        False,
    )


def _applied_above_before_is_refused(module: types.ModuleType) -> bool:
    """CONTROLLED_LIVE at cap 0.10 with the non-live c 1 passed as applied is refused."""
    staged = _m_policy(module, **{KEY_CAP_CONTROLLED_LIVE: D("0.10")})
    here = _m_view(module, staged, Stage.CONTROLLED_LIVE)
    try:
        module.share_in_force(here, here, applied=D(1), flags=_m_flags(module, active=False))
    except PromoGateError as error:
        return error.code is GateRefusal.INPUT
    return False


def _retired_is_refused(module: types.ModuleType) -> bool:
    """A RETIRED placement is refused (LR-45 gives c only for the rungs)."""
    try:
        module.Placement(Stage.RETIRED)
    except PromoGateError as error:
        return error.code is GateRefusal.INPUT
    return False


def _legacy_live_uses_the_tighter_cap(module: types.ModuleType) -> bool:
    """Neither label may escape either independently tighter historical cap."""
    for controlled, full in (("0.2", "0.8"), ("0.8", "0.2")):
        policy = _m_policy(
            module, **{KEY_CAP_CONTROLLED_LIVE: D(controlled), KEY_CAP_FULL_LIVE: D(full)}
        )
        for stage in LIVE_TIERS:
            placement = module.Placement(stage)
            if placement.stage is not Stage.CONTROLLED_LIVE:
                return False
            if Fraction(module.effective_share(policy, placement)) != Fraction(1, 5):
                return False
    return True


CLAMP_LINE: Final = (
    "    clamped = flags.active and placement.stage in LIVE_TIERS and unclamped > applied\n"
)
SHARE_LINE: Final = "    share = applied if clamped else unclamped\n"
FAILED_LINE: Final = "    failed = hold.held\n"
APPLIED_CHECK: Final = (
    "    if type(flags) is not LossEventFlags or not _applied_matches(before, applied):\n"
)
HOLD_LINE: Final = "    held = raises and flags.active\n"
RECOMPUTED: Final = (
    "    clamped = flags.active and placement.stage in LIVE_TIERS and unclamped > before.share\n"
    "    share = before.share if clamped else unclamped\n"
)
RETIRED_REFUSAL: Final = (
    "        if self.stage is Stage.RETIRED:  # LR-45 gives c only for the rungs\n"
    "            _refuse(GateRefusal.INPUT)\n"
)
LARGER_C_RAISES: Final = "    return after.share > before.share\n"

GUARDS: Final[list[tuple[str, Callable[[types.ModuleType], bool], str, str]]] = [
    ("M1-clamp-removed", _persisted_c_stays_clamped, SHARE_LINE, "    share = unclamped\n"),
    (
        "M2-flags-active-dropped-from-the-clamp",
        _release_applies_the_new_c,
        CLAMP_LINE,
        "    clamped = placement.stage in LIVE_TIERS and unclamped > applied\n",
    ),
    (
        "M2b-flags-active-dropped-from-the-hold",
        _a_raise_without_an_event_applies,
        HOLD_LINE,
        "    held = raises\n",
    ),
    (
        "M3-live-tier-scope-dropped",
        _non_live_demotion_takes_c_one,
        CLAMP_LINE,
        "    clamped = flags.active and unclamped > applied\n",
    ),
    (
        "M4-loss-hold-removed-from-the-placement",
        _held_promotion_keeps_its_stage,
        "    placement = before.placement if hold.held else after.placement\n",
        "    placement = after.placement\n",
    ),
    ("LM-loss-hold-removed", _a_raise_in_an_event_is_held, HOLD_LINE, "    held = False\n"),
    # M5's former LIVE-to-LIVE demotion no longer exists: both labels are one rung.
    # The real LIVE-to-SHADOW demotion remains covered by M3 and its ordinary test.
    (
        "M6-c-recomputed-from-the-placement",
        _persisted_c_stays_clamped,
        CLAMP_LINE + SHARE_LINE,
        RECOMPUTED,
    ),
    (
        "M6-c-recomputed-from-the-installed-policy",
        _installed_policy_waits_for_the_release,
        CLAMP_LINE + SHARE_LINE,
        RECOMPUTED,
    ),
    (
        # review p16 r3c MINOR 2: the row keeps promo_gate's meaning, FAILED only on a HOLD
        "M7-failed-is-held-or-clamped",
        _clamp_alone_leaves_the_row_passed,
        FAILED_LINE,
        "    failed = hold.held or clamped\n",
    ),
    (
        "M8-applied-check-removed",
        _applied_above_before_is_refused,
        APPLIED_CHECK,
        "    if type(flags) is not LossEventFlags:\n",
    ),
    (
        # review p16 r3c MINOR 3: a newly installed TIGHTEN goes only in ``after``
        "M8b-applied-check-removed-tighten-in-before",
        _tighten_in_before_is_refused,
        APPLIED_CHECK,
        "    if type(flags) is not LossEventFlags:\n",
    ),
    ("M9-retired-given-a-share", _retired_is_refused, RETIRED_REFUSAL, ""),
    (
        # review p16 r3c MINOR 1: the clamp boundary, unclamped c equal to applied
        "M10-clamp-at-equality",
        _clamp_is_strict_at_equality,
        CLAMP_LINE,
        "    clamped = flags.active and placement.stage in LIVE_TIERS and unclamped >= applied\n",
    ),
    (
        # review p16 r4c MINOR 1: the old policy stays in ``before`` while the raise is held
        "M11-larger-c-not-a-raise",
        _held_raise_is_hold_at_every_evaluation,
        LARGER_C_RAISES,
        "    return False\n",
    ),
    (
        "M12-legacy-cap-escape",
        _legacy_live_uses_the_tighter_cap,
        "        cap = min(policy.controlled_live_cap, policy.full_live_cap)\n",
        "        cap = max(policy.controlled_live_cap, policy.full_live_cap)\n",
    ),
    (
        "M13-legacy-stage-not-normalized",
        _legacy_live_uses_the_tighter_cap,
        '        object.__setattr__(self, "stage", canonical_stage(self.stage))\n',
        "",
    ),
]


def _module_from(source: str, name: str, monkeypatch: pytest.MonkeyPatch) -> types.ModuleType:
    module = types.ModuleType(name)
    module.__file__ = str(MODULE)
    monkeypatch.setitem(sys.modules, name, module)
    exec(compile(source, str(MODULE), "exec"), module.__dict__)  # noqa: S102
    return module


@pytest.mark.parametrize(
    ("name", "control"), [(guard[0], guard[1]) for guard in GUARDS], ids=[g[0] for g in GUARDS]
)
def test_each_guard_control_holds_on_the_real_kernel(
    name: str, control: Callable[[types.ModuleType], bool]
) -> None:
    assert control(promo_alloc) is True, name


@pytest.mark.parametrize(
    ("name", "control", "snippet", "mutated"), GUARDS, ids=[g[0] for g in GUARDS]
)
def test_each_guard_control_goes_red_under_its_mutant(
    name: str,
    control: Callable[[types.ModuleType], bool],
    snippet: str,
    mutated: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = MODULE.read_text(encoding="utf-8")
    assert source.count(snippet) == 1, name
    original = _module_from(source, "promo_alloc_original_copy", monkeypatch)
    mutant = _module_from(source.replace(snippet, mutated), "promo_alloc_mutant", monkeypatch)
    assert control(original) is True, name
    assert control(mutant) is False, name


# --- static: a pure L0 module -------------------------------------------------------------------

ALLOWED_IMPORTS: Final = frozenset(
    {
        "collections.abc",
        "dataclasses",
        "decimal",
        "typing",
        "trader_domain.promo_gate",
        "trader_domain.promo_stage",
    }
)
FORBIDDEN_NAMES: Final = frozenset({"float", "math", "random", "uuid", "time"})


def _static_findings(source: str) -> list[str]:
    findings: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            findings += [f"import {alias.name}" for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            if node.level or node.module not in ALLOWED_IMPORTS:
                findings.append(f"from {'.' * node.level}{node.module or ''}")
        elif isinstance(node, ast.Name) and node.id in FORBIDDEN_NAMES:
            findings.append(f"name {node.id}")
        elif isinstance(node, ast.Constant) and type(node.value) is float:
            findings.append("float literal")
        elif isinstance(node, ast.ClassDef) and node.name in LATER_PHASE_CLASSES:
            findings.append(f"class {node.name}")
    if "noqa" in source or "type: ignore" in source:
        findings.append("suppression")
    return sorted(findings)


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("import math\n", ["import math"]),
        ("from time import monotonic\n", ["from time"]),
        ("from trader.config import keys\n", ["from trader.config"]),
        ("from trader_domain.risk_sizing import x\n", ["from trader_domain.risk_sizing"]),
        ("from enum import StrEnum\n", ["from enum"]),
        ("from . import promo_gate\n", ["from ."]),
        ("x = 0.5\n", ["float literal"]),
        ("x = float('1')\n", ["name float"]),
        ("class RiskEngine:\n    pass\n", ["class RiskEngine"]),
        ("x = 1  # type: ignore\n", ["suppression"]),
        ("from trader_domain.promo_gate import Verdict\n", []),
        ("from trader_domain.promo_stage import Stage\n", []),
    ],
)
def test_the_static_scan_finds_each_planted_breach(source: str, expected: list[str]) -> None:
    assert _static_findings(source) == expected


def test_the_module_is_pure_decimal_code_that_never_sizes() -> None:
    assert MODULE.name == "promo_alloc.py"
    assert MODULE.parent.name == "trader_domain"
    source = MODULE.read_text(encoding="utf-8")
    assert "def effective_share(" in source
    assert "def share_in_force(" in source
    assert _static_findings(source) == []
