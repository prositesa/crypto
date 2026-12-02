"""LE12 study plan codec: the canonical bytes of a pre-registered plan and their strict reader.

Owner document: .cache/learning-design/PLAN.md:1384-1399 and :1788 (pre-registered, pinned
trials); .cache/p12-design/PLAN.md:372 and :966 (the pre-registration is chained BEFORE the job).

Every plan comes from the real producers: ``plan_retune_study`` at the literal instants of the
plan test (2026-01-04T01:00:00Z = 1_767_488_400 s, a TRADES slot, and the Wednesday after it for a
THROTTLE), or the ``RetuneStudyPlan`` record for what that producer never forms (a THROTTLE
without a slot, the largest grid plan, a roster padded to the byte bound). No clock is read and
nothing sleeps. Each refusal is compared with its exact class, message and chained cause, so a
refusal by a later unrelated guard does not pass.

Each control has at least one mutant (lesson 81): an in-memory copy of the real module text with
one anchored replacement, executed into a throwaway module object (the file is never touched).
The control holds on the real module and on an unchanged copy, and fails with an AssertionError
on its mutant. A missing or repeated anchor is a ``MutantNotAppliedError``, never a kill.
"""

import ast
import hashlib
import json
import sys
from collections.abc import Callable
from dataclasses import fields, replace
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from functools import partial
from pathlib import Path
from types import ModuleType
from typing import Final, NamedTuple

import pytest

from trader_domain import lab_retune_plan_codec
from trader_domain.canonical_json import (
    CanonicalJsonError,
    canonical_bytes,
    content_id,
    crockford_base32,
    loads_strict,
)
from trader_domain.clock import NS_PER_S, utc_datetime_from_ns
from trader_domain.lab_retune_design import (
    RETUNE_STUDY_DESIGN,
    RetuneDesignError,
    RetuneStudyDesign,
)
from trader_domain.lab_retune_grid import RETUNE_GRID_POLICY, RetuneAxis, retune_grid
from trader_domain.lab_retune_plan import (
    RetuneNotDue,
    RetuneStudyPlan,
    RetuneStudyPlanError,
    plan_retune_study,
)
from trader_domain.lab_retune_schedule import (
    MAX_TS_UTC_NS,
    NS_PER_DAY,
    NS_PER_HOUR,
    SUNDAY,
    RetuneReason,
    RetuneSchedulePolicy,
)

type ModuleControl = Callable[[ModuleType], None]
type TextControl = Callable[[str], None]

SOURCE: Final = Path(str(lab_retune_plan_codec.__file__))
MUTANT_NAME: Final = "lab_retune_plan_codec_mutant"
# A mutant may fail in any of these ways; the control then sees an outcome it does not expect.
_REFUSALS: Final = (TypeError, ValueError, ArithmeticError, AttributeError, LookupError)

THROTTLE: Final = RetuneReason.THROTTLE
TRADES: Final = RetuneReason.TRADES
QUIET_DAYS: Final = RetuneReason.QUIET_DAYS
NOT_SLOT: Final = RetuneReason.NOT_SLOT
SLOT_ALREADY_RUN: Final = RetuneReason.SLOT_ALREADY_RUN
NOT_ENOUGH: Final = RetuneReason.NOT_ENOUGH

POLICY: Final = RetuneSchedulePolicy()
DESIGN: Final = RETUNE_STUDY_DESIGN
# 2026-01-04T01:00:00Z, the first Sunday 01:00 UTC of 2026 (the plan test's anchor).
SLOT_NS: Final = 1_767_488_400 * NS_PER_S
# 2025-12-30T09:00:00Z, a Tuesday before SLOT_NS (a run in the previous slot's week).
EARLIER_RUN_NS: Final = SLOT_NS - 4 * NS_PER_DAY - 16 * NS_PER_HOUR
# 2026-01-07T12:00:00Z, a Wednesday inside the week of SLOT_NS.
WEDNESDAY_NS: Final = SLOT_NS + 3 * NS_PER_DAY + 11 * NS_PER_HOUR
# This week's slot already run: five ns after its start.
USED_RUN_NS: Final = SLOT_NS + 5
LINEAGE: Final = "crp1_pump_follow"

BOUND: Final = 8 * 1024
# The bytes of LARGEST_PLAN: 81 grid ids of 30 characters, a 40-character lineage, QUIET_DAYS,
# every instant at the year-9999 bound and the widest design values.
LARGEST_PLAN_BYTES: Final = 3_103
NESTING_REFUSAL: Final = "nested deeper than 32 levels"
BOUNDS_REFUSAL: Final = "Decimal out of the exchange bounds (GL 0.5 engineering bound)"
SURROGATE_REFUSAL: Final = "text holds a lone surrogate: it is not Unicode"
CANONICAL_REFUSAL: Final = "the bytes are not the canonical form of the plan they hold"
PLAN_KEY_PREFIX: Final = "the study plan must have exactly its keys: missing"

PINNED_PLAN_KEYS: Final = frozenset(
    {
        "candidate_ids",
        "design",
        "lineage_id",
        "reason",
        "slot_start_ns",
        "status_quo_id",
        "window_end_ns",
        "window_start_ns",
    }
)
PINNED_DESIGN_KEYS: Final = frozenset(
    {
        "cpcv_groups",
        "cpcv_test_groups",
        "cscv_blocks",
        "max_candidates",
        "stress_multiple",
        "window_days",
    }
)
INT_DESIGN_KEYS: Final = PINNED_DESIGN_KEYS - {"stress_multiple"}

# The slice rule: the codec reads only the plan and its siblings, never the gate or the kernels.
FORBIDDEN_IMPORT_WORDS: Final = (
    "lab_retune_gate",
    "lab_retune_study",
    "lab_stats",
    "lab_splits",
    "learn_",
)
ALLOWED_IMPORTS: Final = frozenset(
    {
        "collections.abc",
        "dataclasses",
        "decimal",
        "typing",
        "trader_domain.canonical_json",
        "trader_domain.lab_retune_design",
        "trader_domain.lab_retune_plan",
        "trader_domain.lab_retune_schedule",
    }
)
IMPURE_MODULES: Final = frozenset(
    {"random", "secrets", "uuid", "time", "datetime", "os", "io", "pathlib", "trader_domain.clock"}
)


def _axis(name: str, current: str, step: str, lower: str, upper: str) -> RetuneAxis:
    return RetuneAxis(name, Decimal(current), Decimal(step), Decimal(lower), Decimal(upper))


# The plan test's whole 3 x 3 grid, and two more axes for a whole 3**4 grid.
AXES: Final = (_axis("a", "10", "1", "0", "100"), _axis("b", "50", "10", "0", "1000"))
FOUR_AXES: Final = (*AXES, _axis("c", "5", "1", "0", "10"), _axis("d", "3", "1", "0", "9"))
GRID: Final = retune_grid(AXES)
GRID_IDS: Final = tuple(candidate.candidate_id for candidate in GRID.candidates)
STATUS_QUO_ID: Final = GRID.status_quo.candidate_id
FOUR_GRID: Final = retune_grid(FOUR_AXES)


def _produced(
    *,
    at_ns: int = SLOT_NS,
    last_run_ns: int | None = EARLIER_RUN_NS,
    new_trades: int = 100,
    throttle: bool = False,
) -> RetuneStudyPlan:
    """The plan ``plan_retune_study`` forms for these schedule facts over AXES."""
    answer = plan_retune_study(
        lineage_id=LINEAGE,
        at_ns=at_ns,
        last_run_ns=last_run_ns,
        new_trades=new_trades,
        throttle=throttle,
        axes=AXES,
        design=DESIGN,
        schedule_policy=POLICY,
        grid_policy=RETUNE_GRID_POLICY,
    )
    assert type(answer) is RetuneStudyPlan, answer
    return answer


# A due TRADES slot; a THROTTLE on the Wednesday after it (its slot already run).
TRADES_PLAN: Final = _produced()
THROTTLE_PLAN: Final = _produced(
    at_ns=WEDNESDAY_NS, last_run_ns=USED_RUN_NS, new_trades=0, throttle=True
)
# A THROTTLE without a slot: the record accepts one, plan_retune_study never forms one.
UNSLOTTED_PLAN: Final = RetuneStudyPlan(
    lineage_id=LINEAGE,
    reason=THROTTLE,
    slot_start_ns=None,
    window_end_ns=WEDNESDAY_NS,
    design=DESIGN,
    candidate_ids=GRID_IDS,
    status_quo_id=STATUS_QUO_ID,
)
PLANS: Final = (TRADES_PLAN, THROTTLE_PLAN, UNSLOTTED_PLAN)
# The widest values the design accepts: 4 digits, 2 digits each and a 40-digit decimal.
LARGEST_DESIGN: Final = RetuneStudyDesign(
    window_days=3_650,
    cpcv_groups=64,
    cpcv_test_groups=63,
    cscv_blocks=14,
    max_candidates=81,
    stress_multiple=Decimal("9." + "9" * 39),
)
LARGEST_PLAN: Final = RetuneStudyPlan(
    lineage_id="a" * 40,
    reason=QUIET_DAYS,
    slot_start_ns=MAX_TS_UTC_NS,
    window_end_ns=MAX_TS_UTC_NS,
    design=LARGEST_DESIGN,
    candidate_ids=tuple(candidate.candidate_id for candidate in FOUR_GRID.candidates),
    status_quo_id=FOUR_GRID.status_quo.candidate_id,
)


class Refused(NamedTuple):
    """The refusal a call raised: its exact class, its message and its chained cause, if any."""

    error: type[BaseException]
    message: str
    cause: type[BaseException] | None
    cause_message: str | None


class MutantNotAppliedError(LookupError):
    """An anchor that is missing or repeated; never an AssertionError, so never a kill."""


def _outcome(call: Callable[[], object]) -> object:
    """The value of ``call()``, or the refusal it raised with its chained cause."""
    try:
        value = call()
    except _REFUSALS as error:
        cause = error.__cause__
        if cause is None:
            return Refused(type(error), str(error), None, None)
        return Refused(type(error), str(error), type(cause), str(cause))
    return value


def _decode(module: ModuleType, data: object, study_id: object) -> object:
    """``decode_study_plan`` of ``module``: the plan, or the refusal it raised."""
    return _outcome(partial(module.decode_study_plan, data, study_id=study_id))


def _write(module: ModuleType, plan: object) -> object:
    """``study_plan_bytes`` of ``module``: the bytes, or the refusal it raised."""
    return _outcome(partial(module.study_plan_bytes, plan))


def _refused(
    module: ModuleType,
    message: str,
    cause: type[BaseException] | None = None,
    cause_message: str | None = None,
) -> Refused:
    """A ``RetunePlanCodecError`` of ``module`` with ``message``, chained to ``cause``."""
    return Refused(module.RetunePlanCodecError, message, cause, cause_message)


def _payload(plan: RetuneStudyPlan, **changes: object) -> dict[str, object]:
    """The payload of ``plan`` with ``changes`` at its top level."""
    return {**plan.to_payload(), **changes}


def _design_of(payload: dict[str, object]) -> dict[str, object]:
    design = payload["design"]
    assert type(design) is dict
    return design


def _with_design(plan: RetuneStudyPlan, **changes: object) -> dict[str, object]:
    """The payload of ``plan`` with ``changes`` in its design object."""
    payload = plan.to_payload()
    return {**payload, "design": {**_design_of(payload), **changes}}


def _without(mapping: dict[str, object], name: str) -> dict[str, object]:
    return {key: value for key, value in mapping.items() if key != name}


def _decode_own(module: ModuleType, payload: dict[str, object]) -> object:
    """The canonical bytes of ``payload`` decoded under the id those very bytes give.

    So a refusal is never the id check's: the id matches whatever else the bytes do.
    """
    return _decode(module, canonical_bytes(payload), content_id("rts_", payload))


def _once(data: bytes, old: bytes, new: bytes) -> bytes:
    """``data`` with its one occurrence of ``old`` replaced by ``new``."""
    assert data.count(old) == 1, old
    return data.replace(old, new)


def _padded(total: int) -> RetuneStudyPlan:
    """The TRADES plan with its first candidate id padded so that its bytes are ``total`` long."""
    bare = replace(TRADES_PLAN, candidate_ids=("rtc_", *GRID_IDS[1:]))
    pad = total - len(canonical_bytes(bare.to_payload()))
    plan = replace(TRADES_PLAN, candidate_ids=("rtc_" + "Q" * pad, *GRID_IDS[1:]))
    assert len(canonical_bytes(plan.to_payload())) == total
    return plan


def _source() -> str:
    return SOURCE.read_text(encoding="utf-8")


def _replace_once(text: str, anchor: str, replacement: str) -> str:
    if text.count(anchor) != 1:
        raise MutantNotAppliedError(anchor)
    return text.replace(anchor, replacement)


def _execute(monkeypatch: pytest.MonkeyPatch, text: str) -> ModuleType:
    """``text`` executed into a throwaway module object under the real module's file name."""
    module = ModuleType(MUTANT_NAME)
    module.__file__ = str(SOURCE)
    monkeypatch.setitem(sys.modules, MUTANT_NAME, module)
    exec(compile(text, str(SOURCE), "exec"), module.__dict__)  # noqa: S102 - the in-memory mutant
    return module


def _mutant(monkeypatch: pytest.MonkeyPatch, anchor: str, replacement: str) -> ModuleType:
    """An executed in-memory copy of the real module text with one anchored replacement."""
    return _execute(monkeypatch, _replace_once(_source(), anchor, replacement))


def _round_trip(module: ModuleType, plan: RetuneStudyPlan) -> bytes:
    """The bytes ``module`` writes for ``plan``, after checking they read back as ``plan``."""
    data = _write(module, plan)
    assert type(data) is bytes, data
    assert data == canonical_bytes(plan.to_payload())
    # The bytes are the pre-image of the study id: content_id hashes exactly them (GLOSSARY 2.13).
    assert plan.study_id == "rts_" + crockford_base32(hashlib.sha256(data).digest())[:26]
    decoded = _decode(module, data, plan.study_id)
    assert type(decoded) is RetuneStudyPlan, decoded
    assert decoded == plan
    assert decoded.study_id == plan.study_id
    return data


# --- module controls: each runs the subject of ``module`` on concrete input ----------------------


def a_trades_plan_round_trips(module: ModuleType) -> None:
    """A due TRADES slot from plan_retune_study: its bytes read back as the same plan and id."""
    plan = TRADES_PLAN
    assert (plan.reason, plan.slot_start_ns, plan.window_end_ns) == (TRADES, SLOT_NS, SLOT_NS)
    data = _round_trip(module, plan)
    assert data.startswith(b'{"candidate_ids":["rtc_')
    assert f'"reason":"TRADES","slot_start_ns":{SLOT_NS},'.encode("ascii") in data


def a_throttle_plan_without_a_slot_round_trips(module: ModuleType) -> None:
    """A THROTTLE record with no slot: null is written and read back as no slot."""
    plan = UNSLOTTED_PLAN
    assert (plan.reason, plan.slot_start_ns, plan.window_end_ns) == (THROTTLE, None, WEDNESDAY_NS)
    data = _round_trip(module, plan)
    assert b'"reason":"THROTTLE","slot_start_ns":null,' in data


def a_throttle_plan_with_a_slot_round_trips(module: ModuleType) -> None:
    """A THROTTLE from plan_retune_study: its slot start is not its window end, both read back."""
    plan = THROTTLE_PLAN
    assert (plan.reason, plan.slot_start_ns, plan.window_end_ns) == (
        THROTTLE,
        SLOT_NS,
        WEDNESDAY_NS,
    )
    data = _round_trip(module, plan)
    assert f'"slot_start_ns":{SLOT_NS},'.encode("ascii") in data
    assert f'"window_end_ns":{WEDNESDAY_NS},'.encode("ascii") in data


def the_default_stress_multiple_is_written_as_2(module: ModuleType) -> None:
    """Decision 2: Decimal("2.0") is written "2" and read back as an equal plan with the same id."""
    assert DESIGN.stress_multiple.as_tuple() == Decimal("2.0").as_tuple()
    data = _write(module, TRADES_PLAN)
    assert type(data) is bytes, data
    assert b'"stress_multiple":"2",' in data
    assert b'"2.0"' not in data
    decoded = _decode(module, data, TRADES_PLAN.study_id)
    assert type(decoded) is RetuneStudyPlan, decoded
    assert decoded.design.stress_multiple == Decimal("2.0")
    assert decoded.design.stress_multiple.as_tuple() == Decimal(2).as_tuple()
    assert decoded == TRADES_PLAN
    assert decoded.study_id == TRADES_PLAN.study_id


def a_non_due_reason_is_refused(module: ModuleType) -> None:
    """A reason is read through RetuneReason, and the record refuses one that is not due."""
    for reason in (NOT_ENOUGH, SLOT_ALREADY_RUN, NOT_SLOT):
        record = f"a study plan needs a due reason, not {reason.value}"
        assert _decode_own(module, _payload(TRADES_PLAN, reason=reason.value)) == _refused(
            module,
            f"the study plan record refuses the bytes: {record}",
            RetuneStudyPlanError,
            record,
        )
    unknown = _decode_own(module, _payload(TRADES_PLAN, reason="SOMETIMES"))
    assert isinstance(unknown, Refused)
    assert unknown[:3] == (
        module.RetunePlanCodecError,
        "not a re-tune reason: 'SOMETIMES'",
        ValueError,
    )
    # The adjacent due reasons: TRADES is the plan, a THROTTLE at the slot is another plan.
    assert _decode_own(module, _payload(TRADES_PLAN, reason="TRADES")) == TRADES_PLAN
    assert _decode_own(module, _payload(TRADES_PLAN, reason="THROTTLE")) == replace(
        TRADES_PLAN, reason=THROTTLE
    )


def a_forged_window_start_is_refused(module: ModuleType) -> None:
    """Decision 3: a forged window start is named, even under the id the forged bytes give."""
    for plan in PLANS:
        real = plan.window_start_ns
        refusal = _refused(
            module,
            f"window_start_ns is not the plan's {real}: its window end minus design.window_ns",
        )
        for forged in (real - 1, real + 1, 0, plan.window_end_ns):
            assert _decode_own(module, _payload(plan, window_start_ns=forged)) == refusal
        # The adjacent value: the true start is the plan.
        assert _decode_own(module, _payload(plan, window_start_ns=real)) == plan


def a_missing_or_extra_key_is_refused(module: ModuleType) -> None:
    """Exactly the eight plan keys, and exactly the design's field names in the design."""
    payload = TRADES_PLAN.to_payload()
    design = _design_of(payload)
    for name in sorted(PINNED_DESIGN_KEYS):
        short = {**payload, "design": _without(design, name)}
        assert _decode_own(module, short) == _refused(
            module, f"design must have exactly its keys: missing 1 ({name!r}); extra 0"
        )
    longer = {**payload, "design": {**design, "lookback_days": 30}}
    assert _decode_own(module, longer) == _refused(
        module, "design must have exactly its keys: missing 0; extra 1 ('lookback_days')"
    )
    for name in sorted(PINNED_PLAN_KEYS):
        assert _decode_own(module, _without(payload, name)) == _refused(
            module, f"{PLAN_KEY_PREFIX} 1 ({name!r}); extra 0"
        )
    assert _decode_own(module, {**payload, "seed": 7}) == _refused(
        module, f"{PLAN_KEY_PREFIX} 0; extra 1 ('seed')"
    )
    # The adjacent value: exactly the keys is the plan.
    assert _decode_own(module, {**payload, "design": dict(design)}) == TRADES_PLAN


def the_keys_are_the_payload_and_the_design_fields(module: ModuleType) -> None:
    """The design keys are dataclasses.fields(RetuneStudyDesign); the plan keys are to_payload's."""
    names = frozenset(field.name for field in fields(RetuneStudyDesign))
    assert module.DESIGN_KEYS == names == PINNED_DESIGN_KEYS
    assert module.DECIMAL_DESIGN_KEYS == PINNED_DESIGN_KEYS - INT_DESIGN_KEYS
    assert {name: type(getattr(DESIGN, name)) for name in names} == {
        **dict.fromkeys(INT_DESIGN_KEYS, int),
        "stress_multiple": Decimal,
    }
    for plan in PLANS:
        payload = plan.to_payload()
        assert module.PLAN_KEYS == frozenset(payload) == PINNED_PLAN_KEYS
        assert frozenset(_design_of(payload)) == names


def a_bool_is_never_an_int(module: ModuleType) -> None:
    """JSON true and false are refused wherever an int is read; so is a number written as text."""
    for plan in (TRADES_PLAN, THROTTLE_PLAN):
        for name in ("slot_start_ns", "window_end_ns", "window_start_ns"):
            for flag in (True, False):
                assert _decode_own(module, _payload(plan, **{name: flag})) == _refused(
                    module, f"{name} must be a JSON integer, not bool"
                )
    for name in sorted(INT_DESIGN_KEYS):
        for flag in (True, False):
            assert _decode_own(module, _with_design(TRADES_PLAN, **{name: flag})) == _refused(
                module, f"design.{name} must be a JSON integer, not bool"
            )
        as_text = str(getattr(DESIGN, name))
        assert _decode_own(module, _with_design(TRADES_PLAN, **{name: as_text})) == _refused(
            module, f"design.{name} must be a JSON integer, not str"
        )
    # The adjacent value: the ints themselves are the plan.
    assert _decode_own(module, _payload(TRADES_PLAN, window_end_ns=SLOT_NS)) == TRADES_PLAN


def non_canonical_text_is_refused(module: ModuleType) -> None:
    """Bytes that strict JSON reads as the plan but that are not its canonical bytes."""
    data = canonical_bytes(TRADES_PLAN.to_payload())
    plain = loads_strict(data)
    assert type(plain) is dict
    reordered = json.dumps(
        {key: plain[key] for key in sorted(plain, reverse=True)},
        separators=(",", ":"),
        ensure_ascii=True,
    ).encode("ascii")
    variants = (
        _once(data, b'{"candidate_ids":', b'{ "candidate_ids":'),
        _once(data, b'"reason":"TRADES"', b'"reason": "TRADES"'),
        data + b"\n",
        _once(data, b'"stress_multiple":"2"', b'"stress_multiple":"2.0"'),
        _once(data, b'"stress_multiple":"2"', b'"stress_multiple":"2e0"'),
        _once(data, b'"lineage_id":"crp1', b'"lineage_id":"\\u0063rp1'),
        reordered,
    )
    for variant in variants:
        assert variant != data
        assert _decode(module, variant, TRADES_PLAN.study_id) == _refused(module, CANONICAL_REFUSAL)
    # The adjacent value: the canonical bytes are the plan.
    assert _decode(module, data, TRADES_PLAN.study_id) == TRADES_PLAN


def a_reordered_roster_is_another_study(module: ModuleType) -> None:
    """The same trials in another order are another study: refused under the planned id."""
    for plan in PLANS:
        reversed_ids = tuple(reversed(plan.candidate_ids))
        payload = _payload(plan, candidate_ids=list(reversed_ids))
        other = content_id("rts_", payload)
        assert other != plan.study_id
        data = canonical_bytes(payload)
        assert _decode(module, data, plan.study_id) == _refused(
            module, f"the bytes hold study {other}, not {plan.study_id!r}"
        )
        # The adjacent value: under its own id the bytes are a plan, the other study.
        decoded = _decode(module, data, other)
        assert type(decoded) is RetuneStudyPlan, decoded
        assert decoded.candidate_ids == reversed_ids
        assert decoded.study_id == other


def a_wrong_study_id_is_refused(module: ModuleType) -> None:
    """The bytes must hold the study the caller pre-registered; a refusal cuts a long id."""
    data = canonical_bytes(TRADES_PLAN.to_payload())
    real = TRADES_PLAN.study_id
    last = "1" if real.endswith("0") else "0"
    long_id = "rts_" + "Q" * 60
    for wrong in (THROTTLE_PLAN.study_id, real[:-1] + last, real[:-1], real + "0", "", long_id):
        assert wrong != real
        assert _decode(module, data, wrong) == _refused(
            module, f"the bytes hold study {real}, not {wrong[:40]!r}"
        )
    assert _decode(module, data, real) == TRADES_PLAN


def the_byte_bound_is_checked_before_parsing(module: ModuleType) -> None:
    """Decision 1: a plan of exactly the bound is read and written; one byte more is refused."""
    assert module.MAX_STUDY_PLAN_BYTES == BOUND
    at_bound = _padded(BOUND)
    data = _write(module, at_bound)
    assert type(data) is bytes, data
    assert len(data) == BOUND
    assert _decode(module, data, at_bound.study_id) == at_bound
    over = _padded(BOUND + 1)
    too_long = _refused(module, f"a study plan is at most {BOUND} bytes, not {BOUND + 1}")
    assert _decode(module, canonical_bytes(over.to_payload()), over.study_id) == too_long
    assert _write(module, over) == too_long
    # Before parsing: one byte over the bound is refused by the bound, not by the reader.
    assert _decode(module, b"[" * (BOUND + 1), over.study_id) == too_long
    assert _decode(module, b"[" * BOUND, over.study_id) == _refused(
        module,
        f"the bytes are not strict JSON: {NESTING_REFUSAL}",
        CanonicalJsonError,
        NESTING_REFUSAL,
    )


def the_largest_grid_plan_fits_the_bound(module: ModuleType) -> None:
    """Decision 1: the largest plan of grid ids is 3,103 bytes, within the bound."""
    data = _round_trip(module, LARGEST_PLAN)
    assert len(data) == LARGEST_PLAN_BYTES
    assert LARGEST_PLAN_BYTES <= module.MAX_STUDY_PLAN_BYTES


def wrong_argument_types_are_type_errors(module: ModuleType) -> None:
    """Exactly bytes and exactly a str, checked before the bound; exactly a plan to write."""
    data = canonical_bytes(TRADES_PLAN.to_payload())
    for given, name in (
        (bytearray(data), "bytearray"),
        (memoryview(data), "memoryview"),
        (data.decode("ascii"), "str"),
        (None, "NoneType"),
        (bytearray(BOUND + 1), "bytearray"),
    ):
        assert _decode(module, given, TRADES_PLAN.study_id) == Refused(
            TypeError, f"data must be bytes, not {name}", None, None
        )
    for study_id, name in ((None, "NoneType"), (TRADES_PLAN.study_id.encode("ascii"), "bytes")):
        assert _decode(module, data, study_id) == Refused(
            TypeError, f"study_id must be a str, not {name}", None, None
        )
    not_a_plan = Refused(TypeError, "plan must be a RetuneStudyPlan", None, None)
    for value in (
        None,
        TRADES_PLAN.to_payload(),
        data,
        RetuneNotDue(reason=NOT_ENOUGH, slot_start_ns=SLOT_NS),
    ):
        assert _write(module, value) == not_a_plan


def bytes_that_are_not_strict_json_are_refused(module: ModuleType) -> None:
    """The strict reader's refusal is chained; a JSON value that is no object is refused too."""
    data = canonical_bytes(TRADES_PLAN.to_payload())
    cases = (
        (b"", "not JSON: JSONDecodeError"),
        (b"\xef\xbb\xbf" + data, "a byte order mark is refused"),
        (b"\xff" + data, "the bytes are not UTF-8"),
        (
            _once(data, b'"window_days":365', b'"window_days":365.0'),
            "a number with a fraction or exponent is refused: 365.0",
        ),
        (_once(data, b'"window_days":365', b'"window_days":NaN'), "NaN is refused"),
        (
            _once(data, b'"lineage_id":', b'"lineage_id":"x","lineage_id":'),
            "a key occurs twice in one object",
        ),
    )
    for variant, cause in cases:
        assert _decode(module, variant, TRADES_PLAN.study_id) == _refused(
            module, f"the bytes are not strict JSON: {cause}", CanonicalJsonError, cause
        )
    for text, kind in ((b"[]", "list"), (b'"plan"', "str"), (b"7", "int"), (b"null", "NoneType")):
        assert _decode(module, text, TRADES_PLAN.study_id) == _refused(
            module, f"the study plan must be a JSON object, not {kind}"
        )


def a_plan_without_a_canonical_form_is_refused(module: ModuleType) -> None:
    """A lone surrogate, or a decimal of more than 40 digits: the record holds it, no bytes can."""
    data = canonical_bytes(TRADES_PLAN.to_payload())
    surrogate = _once(data, GRID_IDS[0].encode("ascii"), b"rtc_\\ud800")
    assert _decode(module, surrogate, TRADES_PLAN.study_id) == _refused(
        module,
        f"the plan the bytes hold has no canonical form: {SURROGATE_REFUSAL}",
        CanonicalJsonError,
        SURROGATE_REFUSAL,
    )
    digits = "2." + "0" * 39 + "1"
    too_precise = _once(
        data, b'"stress_multiple":"2"', b'"stress_multiple":"' + digits.encode("ascii") + b'"'
    )
    assert _decode(module, too_precise, TRADES_PLAN.study_id) == _refused(
        module,
        f"the plan the bytes hold has no canonical form: {BOUNDS_REFUSAL}",
        CanonicalJsonError,
        BOUNDS_REFUSAL,
    )
    # The writer gives that plan's own canonical refusal, which its study_id gives too.
    hand = replace(TRADES_PLAN, design=RetuneStudyDesign(stress_multiple=Decimal(digits)))
    assert _write(module, hand) == Refused(CanonicalJsonError, BOUNDS_REFUSAL, None, None)
    # The adjacent value: 40 digits are written and read back.
    forty = replace(
        TRADES_PLAN, design=RetuneStudyDesign(stress_multiple=Decimal("2." + "0" * 38 + "1"))
    )
    _round_trip(module, forty)


def every_value_has_its_json_type(module: ModuleType) -> None:
    """Strings, arrays, objects and decimal text where the payload has them; nothing else."""
    cases: tuple[tuple[dict[str, object], str], ...] = (
        ({"candidate_ids": "rtc_A"}, "candidate_ids must be a JSON array, not str"),
        ({"candidate_ids": {"rtc_A": 1}}, "candidate_ids must be a JSON array, not dict"),
        ({"candidate_ids": [*GRID_IDS, 7]}, "a candidate id must be a JSON string, not int"),
        (
            {"candidate_ids": [*GRID_IDS, None]},
            "a candidate id must be a JSON string, not NoneType",
        ),
        ({"lineage_id": 7}, "lineage_id must be a JSON string, not int"),
        ({"reason": 1}, "reason must be a JSON string, not int"),
        ({"reason": None}, "reason must be a JSON string, not NoneType"),
        ({"status_quo_id": None}, "status_quo_id must be a JSON string, not NoneType"),
        ({"status_quo_id": [STATUS_QUO_ID]}, "status_quo_id must be a JSON string, not list"),
        ({"slot_start_ns": str(SLOT_NS)}, "slot_start_ns must be a JSON integer, not str"),
        ({"window_end_ns": None}, "window_end_ns must be a JSON integer, not NoneType"),
        ({"window_start_ns": [1]}, "window_start_ns must be a JSON integer, not list"),
        ({"design": [1]}, "design must be a JSON object, not list"),
        ({"design": None}, "design must be a JSON object, not NoneType"),
    )
    for changes, message in cases:
        assert _decode_own(module, _payload(TRADES_PLAN, **changes)) == _refused(module, message)
    for value, kind in ((2, "int"), (None, "NoneType"), (True, "bool")):
        assert _decode_own(module, _with_design(TRADES_PLAN, stress_multiple=value)) == _refused(
            module, f"design.stress_multiple must be a JSON string, not {kind}"
        )
    for text, shown in (("abc", "abc"), ("", ""), ("2,0", "2,0"), ("x" * 60, "x" * 40)):
        outcome = _decode_own(module, _with_design(TRADES_PLAN, stress_multiple=text))
        assert isinstance(outcome, Refused), outcome
        assert outcome[:2] == (
            module.RetunePlanCodecError,
            f"design.stress_multiple is not a decimal: {shown!r}",
        )
        assert outcome.cause is not None
        assert issubclass(outcome.cause, InvalidOperation)


def a_design_its_record_refuses_is_refused(module: ModuleType) -> None:
    """The design is built through RetuneStudyDesign, so its own rules refuse, chained."""
    cases: tuple[tuple[dict[str, object], str], ...] = (
        ({"window_days": 0}, "window_days must be in 1..3650, not 0"),
        ({"cscv_blocks": 13}, "cscv_blocks must be even, not 13"),
        ({"max_candidates": 80}, "max_candidates must be 3**k for k in 1..4, not 80"),
        ({"stress_multiple": "1.9"}, "stress_multiple must be finite with 2 <= m <= 10, not 1.9"),
        ({"stress_multiple": "NaN"}, "stress_multiple must be finite with 2 <= m <= 10, not NaN"),
    )
    for changes, cause in cases:
        assert _decode_own(module, _with_design(TRADES_PLAN, **changes)) == _refused(
            module, f"the study design refuses the bytes: {cause}", RetuneDesignError, cause
        )
    # The adjacent value: the plan's own window of 365 days is the plan.
    assert _decode_own(module, _with_design(TRADES_PLAN, window_days=365)) == TRADES_PLAN


def a_key_refusal_names_a_bounded_list(module: ModuleType) -> None:
    """At most 10 foreign keys are named, each cut to 40 characters; the count is all of them."""
    payload = TRADES_PLAN.to_payload()
    ten = dict.fromkeys((f"x{index:02d}" for index in range(10)), 0)
    shown = ", ".join(repr(name) for name in sorted(ten))
    assert _decode_own(module, {**payload, **ten}) == _refused(
        module, f"{PLAN_KEY_PREFIX} 0; extra 10 ({shown})"
    )
    assert _decode_own(module, {**payload, **ten, "x10": 0}) == _refused(
        module, f"{PLAN_KEY_PREFIX} 0; extra 11 ({shown} and 1 more)"
    )
    cut = "k" * 40
    assert _decode_own(module, {**payload, "k" * 96: 0}) == _refused(
        module, f"{PLAN_KEY_PREFIX} 0; extra 1 ({cut!r})"
    )
    both = {**_without(payload, "reason"), "x00": 0}
    assert _decode_own(module, both) == _refused(
        module, f"{PLAN_KEY_PREFIX} 1 ('reason'); extra 1 ('x00')"
    )


MODULE_CONTROLS: Final[tuple[ModuleControl, ...]] = (
    a_trades_plan_round_trips,
    a_throttle_plan_without_a_slot_round_trips,
    a_throttle_plan_with_a_slot_round_trips,
    the_default_stress_multiple_is_written_as_2,
    a_non_due_reason_is_refused,
    a_forged_window_start_is_refused,
    a_missing_or_extra_key_is_refused,
    the_keys_are_the_payload_and_the_design_fields,
    a_bool_is_never_an_int,
    non_canonical_text_is_refused,
    a_reordered_roster_is_another_study,
    a_wrong_study_id_is_refused,
    the_byte_bound_is_checked_before_parsing,
    the_largest_grid_plan_fits_the_bound,
    wrong_argument_types_are_type_errors,
    bytes_that_are_not_strict_json_are_refused,
    a_plan_without_a_canonical_form_is_refused,
    every_value_has_its_json_type,
    a_design_its_record_refuses_is_refused,
    a_key_refusal_names_a_bounded_list,
)

_BOUND_LINE: Final = "MAX_STUDY_PLAN_BYTES: Final = 8 * 1024"
_BOUND_CHECK: Final = "if len(data) > MAX_STUDY_PLAN_BYTES:"
_ID_CHECK: Final = "if plan.study_id != study_id:"
_PLAN_EXCEPT: Final = "except RetuneStudyPlanError as error:"
_PLAN_RAISE: Final = (
    'raise RetunePlanCodecError(f"the study plan record refuses the bytes: {error}") from error'
)
_PARSE_EXCEPT: Final = "return loads_strict(data)\n    except CanonicalJsonError as error:"
_PARSE_RAISE: Final = (
    'raise RetunePlanCodecError(f"the bytes are not strict JSON: {error}") from error'
)
_CANONICAL_EXCEPT: Final = (
    "expected = canonical_bytes(plan.to_payload())\n    except CanonicalJsonError as error:"
)
_DESIGN_RAISE: Final = (
    'raise RetunePlanCodecError(f"the study design refuses the bytes: {error}") from error'
)

MODULE_MUTANTS: Final = (
    pytest.param(
        a_trades_plan_round_trips,
        'return tuple(_str("a candidate id", item) for item in value)',
        'return tuple(reversed([_str("a candidate id", item) for item in value]))',
        id="trades-roster_reversed",
    ),
    pytest.param(
        a_throttle_plan_without_a_slot_round_trips,
        'return None if value is None else _int("slot_start_ns", value)',
        'return 0 if value is None else _int("slot_start_ns", value)',
        id="unslotted-null_read_as_0",
    ),
    pytest.param(
        a_throttle_plan_with_a_slot_round_trips,
        "slot_start_ns=slot_start_ns,",
        "slot_start_ns=slot_start_ns and window_end_ns,",
        id="throttle-slot_read_as_window_end",
    ),
    pytest.param(
        the_default_stress_multiple_is_written_as_2,
        "return Decimal(text)",
        "return Decimal(text) + 1",
        id="stress-decimal_misread",
    ),
    pytest.param(
        a_non_due_reason_is_refused,
        _PLAN_EXCEPT,
        "except RetuneDesignError as error:",
        id="reason-record_refusal_escapes",
    ),
    pytest.param(
        a_non_due_reason_is_refused,
        _PLAN_RAISE,
        _PLAN_RAISE.replace("from error", "from None"),
        id="reason-record_refusal_unchained",
    ),
    pytest.param(
        a_non_due_reason_is_refused,
        "return RetuneReason(text)",
        "return RetuneReason.TRADES",
        id="reason-not_read",
    ),
    pytest.param(
        a_forged_window_start_is_refused,
        "if window_start_ns != plan.window_start_ns:",
        "if False:",
        id="window_start-unchecked",
    ),
    pytest.param(
        a_missing_or_extra_key_is_refused,
        "missing = keys - value.keys()",
        "missing = frozenset()",
        id="keys-missing_accepted",
    ),
    pytest.param(
        a_missing_or_extra_key_is_refused,
        "extra = value.keys() - keys",
        "extra = set()",
        id="keys-extra_accepted",
    ),
    pytest.param(
        the_keys_are_the_payload_and_the_design_fields,
        "frozenset(field.name for field in fields(RetuneStudyDesign))",
        "frozenset(field.name for field in fields(RetuneStudyDesign)[1:])",
        id="keys-design_field_dropped",
    ),
    pytest.param(
        the_keys_are_the_payload_and_the_design_fields,
        '        "window_start_ns",\n',
        "",
        id="keys-plan_key_dropped",
    ),
    pytest.param(
        a_bool_is_never_an_int,
        "if type(value) is not int:",
        "if not isinstance(value, int):",
        id="int-bool_accepted",
    ),
    pytest.param(
        non_canonical_text_is_refused,
        "if expected != data:",
        "if False:",
        id="canonical-unchecked",
    ),
    pytest.param(
        a_reordered_roster_is_another_study,
        _ID_CHECK,
        "if False:",
        id="id-unchecked",
    ),
    pytest.param(
        a_wrong_study_id_is_refused,
        _ID_CHECK,
        "if plan.study_id[:-1] != study_id[:-1]:",
        id="id-last_character_ignored",
    ),
    pytest.param(
        the_byte_bound_is_checked_before_parsing,
        _BOUND_CHECK,
        "if len(data) > MAX_STUDY_PLAN_BYTES + 1:",
        id="bound-one_byte_over_accepted",
    ),
    pytest.param(
        the_byte_bound_is_checked_before_parsing,
        _BOUND_CHECK,
        "if len(data) >= MAX_STUDY_PLAN_BYTES:",
        id="bound-at_bound_refused",
    ),
    pytest.param(
        the_byte_bound_is_checked_before_parsing,
        "    _require_within_bound(data)\n",
        "",
        id="bound-reader_unchecked",
    ),
    pytest.param(
        the_byte_bound_is_checked_before_parsing,
        "    _require_within_bound(written)\n",
        "",
        id="bound-writer_unchecked",
    ),
    pytest.param(
        the_largest_grid_plan_fits_the_bound,
        _BOUND_LINE,
        "MAX_STUDY_PLAN_BYTES: Final = 3 * 1024",
        id="bound-below_the_largest_plan",
    ),
    pytest.param(
        wrong_argument_types_are_type_errors,
        "if type(data) is not bytes:",
        "if data is None:",
        id="types-data_not_exact",
    ),
    pytest.param(
        wrong_argument_types_are_type_errors,
        "if type(study_id) is not str:",
        "if study_id is None:",
        id="types-study_id_not_exact",
    ),
    pytest.param(
        wrong_argument_types_are_type_errors,
        "if type(plan) is not RetuneStudyPlan:",
        "if plan is None:",
        id="types-plan_not_exact",
    ),
    pytest.param(
        bytes_that_are_not_strict_json_are_refused,
        _PARSE_EXCEPT,
        "return loads_strict(data)\n    except RetunePlanCodecError as error:",
        id="json-refusal_escapes",
    ),
    pytest.param(
        bytes_that_are_not_strict_json_are_refused,
        _PARSE_RAISE,
        _PARSE_RAISE.replace("from error", "from None"),
        id="json-refusal_unchained",
    ),
    pytest.param(
        bytes_that_are_not_strict_json_are_refused,
        "if type(value) is not dict:",
        "if value is None:",
        id="json-array_as_object",
    ),
    pytest.param(
        a_plan_without_a_canonical_form_is_refused,
        _CANONICAL_EXCEPT,
        "expected = canonical_bytes(plan.to_payload())\n    except RetunePlanCodecError as error:",
        id="canonical-refusal_escapes",
    ),
    pytest.param(
        every_value_has_its_json_type,
        "if type(value) is not list:",
        "if value is None:",
        id="types-text_as_array",
    ),
    pytest.param(
        every_value_has_its_json_type,
        "if type(value) is not str:",
        "if value is None:",
        id="types-int_as_text",
    ),
    pytest.param(
        every_value_has_its_json_type,
        "except InvalidOperation as error:",
        "except ZeroDivisionError as error:",
        id="types-decimal_refusal_escapes",
    ),
    pytest.param(
        a_design_its_record_refuses_is_refused,
        "except RetuneDesignError as error:",
        "except RetuneStudyPlanError as error:",
        id="design-record_refusal_escapes",
    ),
    pytest.param(
        a_design_its_record_refuses_is_refused,
        _DESIGN_RAISE,
        _DESIGN_RAISE.replace("from error", "from None"),
        id="design-record_refusal_unchained",
    ),
    pytest.param(
        a_key_refusal_names_a_bounded_list,
        "ordered[:NAMED_IDS_MAX]",
        "ordered[: NAMED_IDS_MAX + 1]",
        id="named-eleven_named",
    ),
    pytest.param(
        a_key_refusal_names_a_bounded_list,
        "name[:ID_TEXT_MAX]",
        "name[: ID_TEXT_MAX + 1]",
        id="named-key_cut",
    ),
    pytest.param(
        a_key_refusal_names_a_bounded_list,
        'more = f" and {rest} more" if rest > 0 else ""',
        'more = f" and {rest} more" if rest > 1 else ""',
        id="named-one_more_unsaid",
    ),
)


# --- text controls: each reads the real source ---------------------------------------------------


def _imports(text: str) -> dict[str, set[str]]:
    """Each imported module of ``text`` and the names taken from it (empty for ``import m``)."""
    found: dict[str, set[str]] = {}
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.setdefault(alias.name, set())
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0
            found.setdefault(node.module or "", set()).update(alias.name for alias in node.names)
    return found


def imports_only_its_suppliers(text: str) -> None:
    """The slice rule: the stdlib, the canonical JSON reader and writer, the re-tune siblings."""
    imported = _imports(text)
    assert set(imported) == ALLOWED_IMPORTS
    assert imported["trader_domain.canonical_json"] == {
        "CanonicalJsonError",
        "canonical_bytes",
        "loads_strict",
    }
    for name in imported:
        assert not any(word in name for word in FORBIDDEN_IMPORT_WORDS), name


def exact_and_pure(text: str) -> None:
    """No float literal, no true division, no clock, no randomness, no file or OS access."""
    tree = ast.parse(text)
    for node in ast.walk(tree):
        assert not (isinstance(node, ast.Constant) and type(node.value) is float), node.lineno
        assert not isinstance(node, ast.Div)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            assert node.func.id not in {"open", "eval", "exec", "__import__"}
    assert IMPURE_MODULES.isdisjoint(_imports(text))


TEXT_CONTROLS: Final[tuple[TextControl, ...]] = (imports_only_its_suppliers, exact_and_pure)

_SCHEDULE_IMPORT: Final = "from trader_domain.lab_retune_schedule import RetuneReason\n"
_CANONICAL_IMPORT: Final = (
    "from trader_domain.canonical_json import CanonicalJsonError, canonical_bytes, loads_strict\n"
)

TEXT_MUTANTS: Final = (
    pytest.param(
        imports_only_its_suppliers,
        _SCHEDULE_IMPORT,
        _SCHEDULE_IMPORT + "from trader_domain import lab_stats\n",
        id="imports-p12_kernel",
    ),
    pytest.param(
        imports_only_its_suppliers,
        _SCHEDULE_IMPORT,
        _SCHEDULE_IMPORT + "from trader_domain.lab_retune_gate import RetuneGatePolicy\n",
        id="imports-gate",
    ),
    pytest.param(
        imports_only_its_suppliers,
        _CANONICAL_IMPORT,
        _CANONICAL_IMPORT.replace("canonical_bytes,", "canonical_bytes, content_id,"),
        id="imports-more_than_the_reader_and_writer",
    ),
    pytest.param(
        exact_and_pure,
        _BOUND_LINE,
        "MAX_STUDY_PLAN_BYTES: Final = 8 * 1024.0",
        id="pure-float_constant",
    ),
    pytest.param(
        exact_and_pure,
        "rest = len(ordered) - NAMED_IDS_MAX",
        "rest = int(len(ordered) / 1) - NAMED_IDS_MAX",
        id="pure-true_division",
    ),
    pytest.param(
        exact_and_pure,
        "from typing import Any, Final\n",
        "from typing import Any, Final\nimport random\n",
        id="pure-randomness",
    ),
)


# --- the tests ----------------------------------------------------------------------------------


def _control_id(control: object) -> str:
    return str(getattr(control, "__name__", control))


def test_the_literal_instants_are_the_utc_dates_they_claim() -> None:
    slot = utc_datetime_from_ns(SLOT_NS)
    assert slot == datetime(2026, 1, 4, 1, tzinfo=UTC)
    assert slot.weekday() == SUNDAY
    assert utc_datetime_from_ns(WEDNESDAY_NS) == datetime(2026, 1, 7, 12, tzinfo=UTC)
    assert utc_datetime_from_ns(EARLIER_RUN_NS) == datetime(2025, 12, 30, 9, tzinfo=UTC)


def test_the_fixture_plans_are_what_the_controls_assume() -> None:
    assert len(GRID_IDS) == len(set(GRID_IDS)) == 9
    assert GRID_IDS[4] == STATUS_QUO_ID
    assert GRID_IDS[0] != STATUS_QUO_ID
    assert (TRADES_PLAN.candidate_ids, TRADES_PLAN.status_quo_id) == (GRID_IDS, STATUS_QUO_ID)
    assert (THROTTLE_PLAN.candidate_ids, THROTTLE_PLAN.status_quo_id) == (GRID_IDS, STATUS_QUO_ID)
    assert len({plan.study_id for plan in PLANS}) == len(PLANS)
    assert len(LARGEST_PLAN.candidate_ids) == 81
    assert {len(candidate_id) for candidate_id in LARGEST_PLAN.candidate_ids} == {30}
    assert LARGEST_PLAN.window_start_ns == 253_086_940_799_999_999_999
    assert len(Decimal("9." + "9" * 39).as_tuple().digits) == 40


@pytest.mark.parametrize("control", MODULE_CONTROLS, ids=_control_id)
def test_the_control_holds_on_the_real_module(control: ModuleControl) -> None:
    control(lab_retune_plan_codec)


@pytest.mark.parametrize("control", TEXT_CONTROLS, ids=_control_id)
def test_the_text_control_holds_on_the_real_source(control: TextControl) -> None:
    control(_source())


@pytest.mark.parametrize(("control", "anchor", "replacement"), MODULE_MUTANTS)
def test_the_control_kills_its_mutant(
    monkeypatch: pytest.MonkeyPatch, control: ModuleControl, anchor: str, replacement: str
) -> None:
    control(lab_retune_plan_codec)
    mutant = _mutant(monkeypatch, anchor, replacement)
    with pytest.raises(AssertionError):
        control(mutant)


@pytest.mark.parametrize(("control", "anchor", "replacement"), TEXT_MUTANTS)
def test_the_text_control_kills_its_mutant(
    control: TextControl, anchor: str, replacement: str
) -> None:
    control(_source())
    mutated = _replace_once(_source(), anchor, replacement)
    with pytest.raises(AssertionError):
        control(mutated)


def test_every_control_has_a_mutant() -> None:
    assert {row.values[0] for row in MODULE_MUTANTS} == set(MODULE_CONTROLS)
    assert {row.values[0] for row in TEXT_MUTANTS} == set(TEXT_CONTROLS)


_LAST_LINE: Final = "    return plan\n"


def test_an_unchanged_copy_passes_every_control(monkeypatch: pytest.MonkeyPatch) -> None:
    # The executed copy behaves as the real module, so a kill above is the replacement's doing.
    copy = _mutant(monkeypatch, _LAST_LINE, _LAST_LINE)
    assert copy is not lab_retune_plan_codec
    assert copy.RetunePlanCodecError is not lab_retune_plan_codec.RetunePlanCodecError
    for control in MODULE_CONTROLS:
        control(copy)


def test_a_missing_or_repeated_anchor_is_never_a_kill(monkeypatch: pytest.MonkeyPatch) -> None:
    assert SOURCE.name == "lab_retune_plan_codec.py"
    assert SOURCE.is_file()
    with pytest.raises(MutantNotAppliedError):
        _mutant(monkeypatch, "no such text in the module", "x")
    with pytest.raises(MutantNotAppliedError):
        _mutant(monkeypatch, "RetunePlanCodecError", "x")


@pytest.mark.parametrize("reference", ["learn-event-a", "e" * 160])
def test_original_event_reference_round_trips_within_the_existing_byte_bound(
    reference: str,
) -> None:
    plan = replace(THROTTLE_PLAN, source_event_ref=reference)
    data = lab_retune_plan_codec.study_plan_bytes(plan)
    assert len(data) <= 8_192
    assert lab_retune_plan_codec.decode_study_plan(data, study_id=plan.study_id) == plan
    payload = loads_strict(data)
    assert isinstance(payload, dict)
    assert payload["source_event_ref"] == reference


@pytest.mark.parametrize("value", [True, 17, [], {}, "", "e" * 161])
def test_external_event_reference_must_obey_the_record_contract(value: object) -> None:
    payload = {**THROTTLE_PLAN.to_payload(), "source_event_ref": value}
    with pytest.raises(lab_retune_plan_codec.RetunePlanCodecError, match="source_event_ref"):
        lab_retune_plan_codec.decode_study_plan(
            canonical_bytes(payload), study_id=THROTTLE_PLAN.study_id
        )


def test_absent_event_reference_keeps_legacy_bytes_and_explicit_null_is_noncanonical() -> None:
    for plan in PLANS:
        old_payload = {name: plan.to_payload()[name] for name in PINNED_PLAN_KEYS}
        data = canonical_bytes(old_payload)
        assert lab_retune_plan_codec.study_plan_bytes(plan) == data
        assert lab_retune_plan_codec.decode_study_plan(data, study_id=plan.study_id) == plan
    with pytest.raises(lab_retune_plan_codec.RetunePlanCodecError, match=CANONICAL_REFUSAL):
        lab_retune_plan_codec.decode_study_plan(
            canonical_bytes({**THROTTLE_PLAN.to_payload(), "source_event_ref": None}),
            study_id=THROTTLE_PLAN.study_id,
        )
