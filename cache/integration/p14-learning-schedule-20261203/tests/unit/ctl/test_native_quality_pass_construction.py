"""Construction-time invariants of the native quality pass (validate once, OQ1).

The genuine native producer supplies the positive pass. Each negative builds a NEW
publication from those real values with dataclasses.replace, so no frozen value is
forged after construction: the pass checks its evaluation time, its clock binding and
its instrument keys once, when it is built.
"""

from dataclasses import replace
from typing import Any

import pytest

from tests.unit.ctl import test_stage_a_wiring as stage_a
from trader_domain.clock import ClockOffsetState
from trader_domain.market_quality import SymbolVerdict
from trader_domain.quality_publication import (
    NativeQualityPassPublication,
    copy_native_quality_pass,
)

_EVALUATION = "native quality original evaluation differs"


def _produced() -> NativeQualityPassPublication:
    world = stage_a._world(history=False)
    publication = world.source.produce_native_quality()
    assert publication is not None
    assert type(publication) is NativeQualityPassPublication
    return publication


def _later(verdict: SymbolVerdict) -> SymbolVerdict:
    return replace(verdict, as_of_mono_ns=verdict.as_of_mono_ns + 1)


def _broken_pass(original: NativeQualityPassPublication, case: str) -> dict[str, Any]:
    """New construction input from real values that breaks exactly one pass invariant."""
    rows = original.rows
    first = rows[0]
    cases: dict[str, dict[str, Any]] = {
        "repeated-row": {"rows": (*rows, first)},
        "row-final-time": {"rows": (replace(first, final=_later(first.final)), *rows[1:])},
        "row-provisional-time": {
            "rows": (replace(first, provisional=_later(first.provisional)), *rows[1:])
        },
        "global-time": {
            "global_verdict": replace(
                original.global_verdict, as_of_mono_ns=original.global_verdict.as_of_mono_ns + 1
            )
        },
        "rows-list": {"rows": list(rows)},
    }
    return cases[case]


def test_construction_from_the_unchanged_native_fields_rebuilds_an_equal_pass() -> None:
    original = _produced()
    assert len(original.rows) > 1
    rebuilt = NativeQualityPassPublication(original.time, original.rows, original.global_verdict)
    assert rebuilt == original
    assert copy_native_quality_pass(rebuilt) is rebuilt


@pytest.mark.parametrize(
    ("case", "error", "message"),
    [
        ("repeated-row", ValueError, "native quality instrument repeats"),
        ("row-final-time", ValueError, _EVALUATION),
        ("row-provisional-time", ValueError, _EVALUATION),
        ("global-time", ValueError, _EVALUATION),
        ("rows-list", TypeError, "an exact tuple is required"),
    ],
)
def test_construction_refuses_a_native_pass_that_breaks_one_invariant(
    case: str, error: type[Exception], message: str
) -> None:
    original = _produced()
    changes = _broken_pass(original, case)
    with pytest.raises(error, match=message):
        replace(original, **changes)


@pytest.mark.parametrize("state", [None, *ClockOffsetState])
def test_construction_binds_the_native_global_clock_state_to_the_plan_estimate(
    state: ClockOffsetState | None,
) -> None:
    original = _produced()
    verdict = replace(original.global_verdict, clock_state=state)
    if state is original.time.estimate.state:
        assert replace(original, global_verdict=verdict) == original
    else:
        with pytest.raises(ValueError, match=_EVALUATION):
            replace(original, global_verdict=verdict)
