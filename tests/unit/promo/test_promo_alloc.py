"""Allocation share, handover and the loss-event raise kernel (learning plan LE13g).

Synthetic cases with known answers; every expected share is spelled here with
fractions.Fraction, never with the product helpers. The LR 8.3 template (1.00, 1.00, 0.5), the
LR-45 share of each stage (c = 1 off the live tiers), the LR-A6 handover product, each raise and
each non-raise of LR-47 (a demotion never raises), the loss-event hold with every RK-28 flag
alone and the persistence count kept, the share in force during and after an event, the
challenger cap, the summed live-share bound at its boundary, the fail-closed policy
(SYS.POLICY_INCOMPLETE per key) and a static scan of the module's imports and names.
"""

import ast
from collections.abc import Mapping
from dataclasses import fields, replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any, Final

import pytest

from tests.architecture.rules.scope import LATER_PHASE_CLASSES
from trader_domain import promo_alloc
from trader_domain.promo_alloc import (
    ALLOC_POLICY_KEYS,
    KEY_CAP_CONTROLLED_LIVE,
    KEY_CAP_FULL_LIVE,
    KEY_CHAMPION_SHARE,
    LIVE_TIERS,
    AllocPolicy,
    LossEventFlags,
    Placement,
    ShareView,
    Stage,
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

D = Decimal
STEP: Final = D("0.000000000001")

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


def _staged(controlled: str = "0.10", full: str = "1.00", share: str = "0.5") -> AllocPolicy:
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
        (KEY_CAP_CONTROLLED_LIVE, 1.0),
        (KEY_CAP_CONTROLLED_LIVE, 1),
        (KEY_CAP_CONTROLLED_LIVE, "1.00"),
        (KEY_CAP_CONTROLLED_LIVE, D(0)),
        (KEY_CAP_CONTROLLED_LIVE, D("-0.1")),
        (KEY_CAP_CONTROLLED_LIVE, D(1) + STEP),
        (KEY_CAP_CONTROLLED_LIVE, D("NaN")),
        (KEY_CAP_FULL_LIVE, D(0)),
        (KEY_CAP_FULL_LIVE, D(1) + STEP),
        (KEY_CAP_FULL_LIVE, D("Infinity")),
        (KEY_CAP_FULL_LIVE, None),
        (KEY_CHAMPION_SHARE, D(0)),
        (KEY_CHAMPION_SHARE, D(1) + STEP),
        (KEY_CHAMPION_SHARE, 0.5),
        (KEY_MAX_CHALLENGERS, 0),
        (KEY_MAX_CHALLENGERS, -1),
        (KEY_MAX_CHALLENGERS, True),
        (KEY_MAX_CHALLENGERS, D(2)),
        (KEY_MAX_CHALLENGERS, 2.0),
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
        (Stage.FULL_LIVE, False, Fraction(4, 5)),
        (Stage.FULL_LIVE, True, Fraction(4, 5) * Fraction(3, 10)),
    ],
)
def test_a_staged_policy_share_is_the_cap_and_the_handover_product(
    stage: Stage, handover: bool, expected: Fraction
) -> None:
    policy = _staged(controlled="0.10", full="0.8", share="0.3")
    assert Fraction(effective_share(policy, Placement(stage, handover))) == expected


@pytest.mark.parametrize("stage", [stage for stage in Stage if stage is not Stage.FULL_LIVE])
def test_a_handover_off_full_live_is_refused(stage: Stage) -> None:
    with pytest.raises(PromoGateError) as error:
        Placement(stage, handover=True)
    assert error.value.code is GateRefusal.INPUT


def test_only_the_two_live_tiers_are_live() -> None:
    assert frozenset({Stage.CONTROLLED_LIVE, Stage.FULL_LIVE}) == LIVE_TIERS


def test_an_inexact_handover_product_is_refused() -> None:
    long = D("0." + "3" * 3000)
    policy = _policy(**{KEY_CAP_FULL_LIVE: long, KEY_CHAMPION_SHARE: long})
    with pytest.raises(PromoGateError) as error:
        effective_share(policy, Placement(Stage.FULL_LIVE, handover=True))
    assert error.value.code is GateRefusal.INEXACT


# --- raises -------------------------------------------------------------------------------------

TPL: Final = _policy()
STAGED: Final = _staged()


@pytest.mark.parametrize(
    ("before", "after"),
    [
        # promotion into a live tier, even when c does not change (template: c = 1 everywhere)
        (_view(TPL, Stage.SHADOW), _view(TPL, Stage.CONTROLLED_LIVE)),
        (_view(TPL, Stage.PAPER), _view(TPL, Stage.CONTROLLED_LIVE)),
        (_view(TPL, Stage.SHADOW), _view(TPL, Stage.FULL_LIVE)),
        (_view(TPL, Stage.CONTROLLED_LIVE), _view(TPL, Stage.FULL_LIVE)),
        (_view(STAGED, Stage.CONTROLLED_LIVE), _view(STAGED, Stage.FULL_LIVE)),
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
        # demotions are never held as raises (their stage applies at once), even into a tier
        # whose cap is larger; the c they get inside a loss event is clamped by share_in_force
        (_view(TPL, Stage.FULL_LIVE), _view(TPL, Stage.CONTROLLED_LIVE)),
        (_view(TPL, Stage.FULL_LIVE, handover=True), _view(TPL, Stage.CONTROLLED_LIVE)),
        (
            _view(_staged("1", "0.5"), Stage.FULL_LIVE),
            _view(_staged("1", "0.5"), Stage.CONTROLLED_LIVE),
        ),
        (
            _view(_staged("1", "0.5"), Stage.FULL_LIVE, handover=True),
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
        # a raised cap of another tier does not reach this version
        (_view(STAGED, Stage.FULL_LIVE), _view(_staged("0.5"), Stage.FULL_LIVE)),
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


@pytest.mark.parametrize("flag", FLAG_NAMES)
def test_the_share_in_force_keeps_the_earlier_c_while_a_raise_is_held(flag: str) -> None:
    before = _view(_staged(full="0.5"), Stage.FULL_LIVE)
    after = _view(_staged(full="0.8"), Stage.FULL_LIVE)
    assert Fraction(share_in_force(before, after, _event(flag))) == Fraction(1, 2)
    assert Fraction(share_in_force(before, after, NO_EVENT)) == Fraction(4, 5)


@pytest.mark.parametrize("flag", FLAG_NAMES)
def test_the_end_of_a_handover_waits_for_the_release(flag: str) -> None:
    before = _view(TPL, Stage.FULL_LIVE, handover=True)
    after = _view(TPL, Stage.FULL_LIVE)
    assert Fraction(share_in_force(before, after, _event(flag))) == Fraction(1, 2)
    assert Fraction(share_in_force(before, after, NO_EVENT)) == Fraction(1)


@pytest.mark.parametrize("flag", FLAG_NAMES)
def test_a_lower_c_applies_at_once_inside_a_loss_event(flag: str) -> None:
    flags = _event(flag)
    demoted = share_in_force(
        _view(_staged("0.10", "0.8"), Stage.FULL_LIVE),
        _view(_staged("0.10", "0.8"), Stage.CONTROLLED_LIVE),
        flags,
    )
    assert Fraction(demoted) == Fraction(1, 10)
    tightened = share_in_force(
        _view(_staged(full="0.8"), Stage.FULL_LIVE),
        _view(_staged(full="0.4"), Stage.FULL_LIVE),
        flags,
    )
    assert Fraction(tightened) == Fraction(2, 5)
    handover = share_in_force(
        _view(TPL, Stage.FULL_LIVE), _view(TPL, Stage.FULL_LIVE, handover=True), flags
    )
    assert Fraction(handover) == Fraction(1, 2)


@pytest.mark.parametrize("flag", FLAG_NAMES)
def test_a_demotion_never_raises_c_inside_a_loss_event(flag: str) -> None:
    # Template 1.00 / 1.00 / 0.5: the Champion in handover has c = 1/2; its demotion to
    # CONTROLLED_LIVE (cap 1) applies at once as a stage but keeps c = 1/2 until the release.
    before = _view(TPL, Stage.FULL_LIVE, handover=True)
    after = _view(TPL, Stage.CONTROLLED_LIVE)
    assert raises_share(before, after) is False
    assert Fraction(share_in_force(before, after, _event(flag))) == Fraction(1, 2)
    assert Fraction(share_in_force(before, after, NO_EVENT)) == Fraction(1)
    staged_before = _view(_staged("1", "0.5"), Stage.FULL_LIVE)
    staged_after = _view(_staged("1", "0.5"), Stage.CONTROLLED_LIVE)
    assert Fraction(share_in_force(staged_before, staged_after, _event(flag))) == Fraction(1, 2)
    # the summed live share does not rise through the demotion inside the event
    challenger = D(1)
    before_sum = live_share_sum([before.share, challenger])
    after_sum = live_share_sum([share_in_force(before, after, _event(flag)), challenger])
    assert after_sum <= before_sum
    assert Fraction(after_sum) == Fraction(3, 2)


@pytest.mark.parametrize("flag", FLAG_NAMES)
def test_a_demotion_off_the_live_tiers_takes_the_non_live_share(flag: str) -> None:
    before = _view(TPL, Stage.FULL_LIVE, handover=True)
    after = _view(TPL, Stage.SHADOW)
    assert Fraction(share_in_force(before, after, _event(flag))) == Fraction(1)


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


# --- static: a pure L0 module -------------------------------------------------------------------

MODULE: Final = Path(promo_alloc.__file__)
ALLOWED_IMPORTS: Final = frozenset(
    {"collections.abc", "dataclasses", "decimal", "enum", "typing", "trader_domain.promo_gate"}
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
        ("from . import promo_gate\n", ["from ."]),
        ("x = 0.5\n", ["float literal"]),
        ("x = float('1')\n", ["name float"]),
        ("class RiskEngine:\n    pass\n", ["class RiskEngine"]),
        ("x = 1  # type: ignore\n", ["suppression"]),
        ("from trader_domain.promo_gate import Verdict\n", []),
    ],
)
def test_the_static_scan_finds_each_planted_breach(source: str, expected: list[str]) -> None:
    assert _static_findings(source) == expected


def test_the_module_is_pure_decimal_code_that_never_sizes() -> None:
    assert MODULE.name == "promo_alloc.py"
    assert MODULE.parent.name == "trader_domain"
    source = MODULE.read_text(encoding="utf-8")
    assert "def effective_share(" in source
    assert _static_findings(source) == []
