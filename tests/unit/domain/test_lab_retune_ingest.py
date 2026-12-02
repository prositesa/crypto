"""LE12 study result ingest: a Lab result file checked against its producer (PLAN.md:1380-1410).

Every fixture comes from the real producers: the plan from ``plan_retune_study`` at the literal
instant of the plan test (2026-01-04T01:00:00Z = 1_767_488_400 s, a TRADES slot), the grid from
``retune_grid`` over three axes (27 candidates) and the genuine file from ``reduce_study`` and
``canonical_bytes``. Every forged file is the genuine file parsed with ``loads_strict``, changed in
one place and written again with ``canonical_bytes``, or the genuine bytes with one unique byte
sequence replaced. No clock is read and nothing sleeps.

Each control runs the real module on concrete bytes and names the exact refusal of the intended
guard (its class, its message and the class of its cause), so a refusal by a later guard does not
pass. The core's gate policy is the ``policy`` argument: POLICY unless a control names another.
Each control has at least one mutant (AGENTS.md lesson 81): an in-memory copy of the real module
text with one anchored replacement, executed into a throwaway module object (the file is never
touched). The control holds on the real module and on an unchanged copy, and fails with an
AssertionError on its mutant. A missing or repeated anchor is a ``MutantNotAppliedError``, never a
kill. Only the ingest is ever mutated: the producer (``lab_retune_study``) is the real one, so the
genuine file is the same for every module under test.
"""

import ast
import re
import sys
from collections.abc import Callable
from dataclasses import fields, replace
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from functools import cache, partial
from pathlib import Path
from types import ModuleType
from typing import Any, Final, NamedTuple

import pytest

from trader_domain import lab_retune_ingest
from trader_domain.canonical_json import (
    MAX_NESTING,
    CanonicalJsonError,
    canonical_bytes,
    content_id,
    loads_strict,
)
from trader_domain.clock import NS_PER_S, utc_datetime_from_ns
from trader_domain.lab_retune_design import RETUNE_STUDY_DESIGN, RetuneStudyDesign
from trader_domain.lab_retune_gate import (
    CandidateNumbers,
    LabJudgement,
    LabVerdict,
    RetuneGatePolicy,
    StudyNumbers,
    TrialVerdict,
)
from trader_domain.lab_retune_grid import (
    PLATEAU_SCORE_QUANTUM,
    RETUNE_GRID_POLICY,
    RetuneAxis,
    RetuneGrid,
    retune_grid,
)
from trader_domain.lab_retune_plan import (
    RetuneRosterError,
    RetuneStudyPlan,
    plan_retune_study,
    require_full_roster,
)
from trader_domain.lab_retune_schedule import NS_PER_DAY, NS_PER_HOUR, RetuneSchedulePolicy
from trader_domain.lab_retune_study import (
    CandidateEvaluation,
    EvaluationFailure,
    RetuneStudyError,
    RetuneStudyResult,
    reduce_study,
)

type ModuleControl = Callable[[ModuleType], None]
type TextControl = Callable[[str], None]

D = Decimal
SOURCE: Final = Path(str(lab_retune_ingest.__file__))
MUTANT_NAME: Final = "lab_retune_ingest_mutant"
_REFUSALS: Final = (TypeError, ValueError, ArithmeticError, AttributeError, LookupError)

# STUDY_RESULT_BYTES_MAX written as a literal (1 MiB), so a changed bound is a visible change.
BOUND: Final = 1_048_576
BOM: Final = bytes((0xEF, 0xBB, 0xBF))
NOT_THE_BYTES: Final = (
    "the study result file is not the canonical bytes of the result its inputs reproduce"
)
NOT_STRICT: Final = "the study result file is not strict JSON: "
BY_ITS_RECORD: Final = "a producer input is refused by its record: "
BY_THE_REDUCTION: Final = "the study reduction refuses the inputs: "

LINEAGE: Final = "crp1_pump_follow"
# 2026-01-04T01:00:00Z, the first Sunday 01:00 UTC of 2026 (the plan test's anchor).
SLOT_NS: Final = 1_767_488_400 * NS_PER_S
# 2025-12-30T09:00:00Z, a Tuesday in the previous slot's week (the last run).
EARLIER_RUN_NS: Final = SLOT_NS - 4 * NS_PER_DAY - 16 * NS_PER_HOUR


def _axis(name: str, current: str, step: str, lower: str, upper: str) -> RetuneAxis:
    return RetuneAxis(name, D(current), D(step), D(lower), D(upper))


# A whole 3 x 3 x 3 grid: no point leaves its bounds.
AXES: Final = (
    _axis("a", "10", "1", "0", "100"),
    _axis("b", "50", "10", "0", "1000"),
    _axis("c", "5", "1", "0", "10"),
)


def _due_plan(
    axes: tuple[RetuneAxis, ...], design: RetuneStudyDesign = RETUNE_STUDY_DESIGN
) -> RetuneStudyPlan:
    """The plan of a TRADES slot due at SLOT_NS (100 new trades, the last run the week before)."""
    plan = plan_retune_study(
        lineage_id=LINEAGE,
        at_ns=SLOT_NS,
        last_run_ns=EARLIER_RUN_NS,
        new_trades=100,
        throttle=False,
        axes=axes,
        design=design,
        schedule_policy=RetuneSchedulePolicy(),
        grid_policy=RETUNE_GRID_POLICY,
    )
    assert type(plan) is RetuneStudyPlan
    return plan


PLAN: Final = _due_plan(AXES)
GRID: Final = retune_grid(AXES)
IDS: Final = PLAN.candidate_ids
STATUS_QUO_ID: Final = PLAN.status_quo_id
# Grid index 9 * (a + 1) + 3 * (b + 1) + (c + 1) for the offsets (a, b, c).
FAILED_ID: Final = IDS[22]  # offsets (1, 0, 0)
# The same roster under a design at stress 3: another study id.
STRESS3_PLAN: Final = _due_plan(AXES, RetuneStudyDesign(stress_multiple=D(3)))
# A candidate id of another grid: foreign to the plan.
STRAY_ID: Final = retune_grid((_axis("z", "1", "1", "0", "2"),)).candidates[0].candidate_id

PASS_LAB: Final = LabJudgement(verdict=LabVerdict.PASS, reasons=())
FAIL_LAB: Final = LabJudgement(verdict=LabVerdict.FAIL, reasons=("DSR_FAMILY",))
# The plan values (LE12, P12 4.5 and BT13) written as literals.
POLICY: Final = RetuneGatePolicy(
    stress_multiple=D("2.0"), min_pbo_candidates=16, pbo_max=D("0.20"), paired_lcb_above=D("0")
)
STUDY: Final = StudyNumbers(
    pbo=D("0.10"), candidate_count=27, no_edge=False, cost_multiple=D("2.0")
)
FAILURE: Final = EvaluationFailure(candidate_id=FAILED_ID, code="CPCV_NOT_APPLICABLE")


def _evaluation(index: int, candidate_id: str) -> CandidateEvaluation:
    """J (index + 1) / 100, LCB 0.01 (none for the status quo), the stressed cost multiple 2.0, and
    a LAB FAIL for the first candidate and a PASS for every other one."""
    return CandidateEvaluation(
        candidate_id=candidate_id,
        j=D(f"0.{index + 1:02d}"),
        paired_lcb=None if candidate_id == STATUS_QUO_ID else D("0.01"),
        cost_multiple=D("2.0"),
        lab=FAIL_LAB if index == 0 else PASS_LAB,
    )


EVALUATIONS: Final = tuple(
    FAILURE if candidate_id == FAILED_ID else _evaluation(index, candidate_id)
    for index, candidate_id in enumerate(IDS)
)
# The genuine study: one failure, one LAB FAIL (a REJECTED outcome) and proposals.
RESULT: Final = reduce_study(PLAN, GRID, EVALUATIONS, STUDY, POLICY)
RESULT_ID: Final = RESULT.result_id
GENUINE: Final = canonical_bytes(RESULT.to_payload())
# The same study under another PBO limit: another genuine result, under another core policy.
OTHER_POLICY: Final = replace(POLICY, pbo_max=D("0.19"))
OTHER_RESULT: Final = reduce_study(PLAN, GRID, EVALUATIONS, STUDY, OTHER_POLICY)
# A self-consistent forgery: the real producer under a Lab's own policy (any PBO up to 1, over a
# single candidate), written canonically and named by its own content id.
FORGED_POLICY: Final = RetuneGatePolicy(
    stress_multiple=D(2), min_pbo_candidates=1, pbo_max=D(1), paired_lcb_above=D(0)
)
FORGED_STUDY: Final = StudyNumbers(
    pbo=D("0.9"), candidate_count=1, no_edge=False, cost_multiple=D("2.0")
)
FORGED_RESULT: Final = reduce_study(PLAN, GRID, EVALUATIONS, FORGED_STUDY, FORGED_POLICY)
FORGED: Final = canonical_bytes(FORGED_RESULT.to_payload())
FORGED_ID: Final = FORGED_RESULT.result_id
# The core's gate on the same numbers.
CORE_ON_FORGED: Final = reduce_study(PLAN, GRID, EVALUATIONS, FORGED_STUDY, POLICY)

# The largest planned result: 81 candidates on four axes, 32-character names, 40-digit values.
LONG_CURRENT: Final = D("1234567890123456789.012345678901234567891")
LONG_STEP: Final = D("1E-21")
LONG_UPPER: Final = D("10000000000000000000")
LONG_LCB: Final = D("0.1234567890123456789012345678901234567891")


class Refused(NamedTuple):
    """The refusal a call raised: its exact class, its message and the class of its cause."""

    error: type[BaseException]
    message: str
    cause: type[BaseException] | None


class MutantNotAppliedError(LookupError):
    """An anchor that is missing or repeated; never an AssertionError, so never a kill."""


class LooseGrid(RetuneGrid):
    """A grid subclass: not exactly the grid class."""


class LoosePolicy(RetuneGatePolicy):
    """A policy subclass: not exactly the policy class."""


@cache
def _largest() -> tuple[RetuneStudyPlan, RetuneGrid, RetuneStudyResult]:
    """The plan, grid and result of a study at the design cap, every candidate admitted."""
    axes = tuple(
        RetuneAxis(f"{letter}_{'p' * 30}", LONG_CURRENT, LONG_STEP, D(0), LONG_UPPER)
        for letter in "abcd"
    )
    plan = _due_plan(axes)
    grid = retune_grid(axes)
    evaluations = [
        CandidateEvaluation(
            candidate_id=candidate_id,
            j=D(f"0.{index + 1:02d}"),
            paired_lcb=None if candidate_id == plan.status_quo_id else LONG_LCB,
            cost_multiple=D("2.0"),
            lab=PASS_LAB,
        )
        for index, candidate_id in enumerate(plan.candidate_ids)
    ]
    study = StudyNumbers(pbo=D("0.10"), candidate_count=81, no_edge=False, cost_multiple=D("2.0"))
    return plan, grid, reduce_study(plan, grid, evaluations, study, POLICY)


def _outcome(call: Callable[[], object]) -> object:
    """The value of ``call()``, or the refusal it raised."""
    try:
        value = call()
    except _REFUSALS as error:
        cause = error.__cause__
        return Refused(type(error), str(error), None if cause is None else type(cause))
    return value


def _ingest(
    module: ModuleType,
    data: object,
    *,
    result_id: object = RESULT_ID,
    plan: object = PLAN,
    grid: object = GRID,
    policy: object = POLICY,
) -> object:
    """``ingest_study_result`` of ``module`` on ``data`` under the core ``policy``, or its
    refusal."""
    return _outcome(
        partial(module.ingest_study_result, plan, grid, data, result_id=result_id, policy=policy)
    )


def _refused(module: ModuleType, message: str, cause: type[BaseException] | None = None) -> Refused:
    """The ``RetuneIngestError`` of ``module`` with ``message`` and a cause of class ``cause``."""
    return Refused(module.RetuneIngestError, message, cause)


def _raised(call: Callable[[], object]) -> BaseException:
    """The refusal a supplier itself raises for ``call`` (the oracle of a chained refusal)."""
    try:
        call()
    except _REFUSALS as error:
        return error
    raise AssertionError("the oracle call was accepted")


def _payload() -> dict[str, Any]:
    """A fresh parse of the genuine file: decimals are their canonical strings."""
    parsed = loads_strict(GENUINE)
    assert type(parsed) is dict
    return parsed


def _written(payload: dict[str, Any]) -> bytes:
    """``payload`` written canonically; a forgery is never the genuine file."""
    data = canonical_bytes(payload)
    assert data != GENUINE
    return data


def _own_id(data: bytes) -> str:
    """The id a forger would give canonical ``data``: the content id of its own payload."""
    parsed = loads_strict(data)
    assert canonical_bytes(parsed) == data
    return content_id("rtr_", parsed)


def _text_of(value: Decimal) -> str:
    """The canonical text a file holds for ``value``."""
    text = loads_strict(canonical_bytes(value))
    assert type(text) is str
    return text


def _replace_unique(data: bytes, old: bytes, new: bytes) -> bytes:
    assert data.count(old) == 1, old
    return data.replace(old, new)


def _names(record: Any) -> frozenset[str]:
    return frozenset(field.name for field in fields(record))


def _keys_message(where: str, missing: list[str], unknown: list[str]) -> str:
    return f"{where} does not have exactly its keys: missing {missing}, unknown {unknown}"


def _policy_message(differing: list[str]) -> str:
    return f"the policy of the study result file is not the core's: it differs in {differing}"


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


# --- module controls: each runs the subject of ``module`` on concrete bytes ----------------------


def a_genuine_file_is_accepted_as_its_result(module: ModuleType) -> None:
    """The genuine file, with a failure, a LAB FAIL and proposals, gives back its own result."""
    payload = _payload()
    assert payload["failures"] == [{"candidate_id": FAILED_ID, "code": "CPCV_NOT_APPLICABLE"}]
    assert payload["candidates"][0]["lab"] == {"reasons": ["DSR_FAMILY"], "verdict": "FAIL"}
    assert payload["candidates"][22]["lab"] is None
    assert len(payload["proposals"]) >= 2
    ingested = _ingest(module, GENUINE)
    assert type(ingested) is RetuneStudyResult
    assert ingested == RESULT
    assert ingested.result_id == RESULT_ID
    assert canonical_bytes(ingested.to_payload()) == GENUINE
    assert ingested.failures == (FAILURE,)
    assert ingested.objectives == RESULT.objectives
    assert ingested.proposals == RESULT.proposals
    # The producer ran with the core's policy record itself, never the one read from the file.
    assert ingested.policy is POLICY
    respelled = RetuneGatePolicy(
        stress_multiple=D(2), min_pbo_candidates=16, pbo_max=D("0.2"), paired_lcb_above=D("0.00")
    )
    assert respelled == POLICY
    assert respelled is not POLICY
    held = _ingest(module, GENUINE, policy=respelled)
    assert type(held) is RetuneStudyResult
    assert held == RESULT
    assert held.policy is respelled
    # The adjacent value: another genuine file of the same study, under the core policy it was
    # judged with, is its own result and id.
    other = canonical_bytes(OTHER_RESULT.to_payload())
    assert other != GENUINE
    again = _ingest(module, other, result_id=OTHER_RESULT.result_id, policy=OTHER_POLICY)
    assert type(again) is RetuneStudyResult
    assert again == OTHER_RESULT
    assert again.policy is OTHER_POLICY
    assert again.result_id == OTHER_RESULT.result_id != RESULT_ID


def the_file_bytes_are_the_canonical_payload(module: ModuleType) -> None:
    """study_result_bytes is canonical_bytes of the payload, for exactly a result."""
    data = module.study_result_bytes(RESULT)
    assert type(data) is bytes
    assert data == canonical_bytes(RESULT.to_payload()) == GENUINE
    assert data.startswith(b'{"candidates":[{"candidate_id":"rtc_')
    assert data.isascii()
    assert _outcome(partial(module.study_result_bytes, RESULT.to_payload())) == Refused(
        TypeError, "result must be a RetuneStudyResult", None
    )


def the_key_sets_are_the_record_fields(module: ModuleType) -> None:
    """Each key set is exactly the field names of its record and the keys the producer writes."""
    assert _names(RetuneStudyResult) == module.RESULT_KEYS
    assert _names(CandidateNumbers) == module.CANDIDATE_KEYS
    assert _names(LabJudgement) == module.LAB_KEYS
    assert _names(EvaluationFailure) == module.FAILURE_KEYS
    assert _names(StudyNumbers) == module.STUDY_KEYS
    assert _names(RetuneGatePolicy) == module.POLICY_KEYS
    assert (len(module.RESULT_KEYS), len(module.CANDIDATE_KEYS)) == (9, 7)
    payload = _payload()
    assert frozenset(payload) == module.RESULT_KEYS
    for row in payload["candidates"]:
        assert frozenset(row) == module.CANDIDATE_KEYS
    assert frozenset(payload["candidates"][0]["lab"]) == module.LAB_KEYS
    assert frozenset(payload["failures"][0]) == module.FAILURE_KEYS
    assert frozenset(payload["study"]) == module.STUDY_KEYS
    assert frozenset(payload["policy"]) == module.POLICY_KEYS


def the_length_is_judged_before_parsing(module: ModuleType) -> None:
    """At most the bound; one byte more is refused before the parser sees it."""
    assert module.STUDY_RESULT_BYTES_MAX == BOUND
    over = f"a study result file has at most {BOUND} bytes, not {BOUND + 1}"
    # One byte over: the length refusal, never the nesting refusal the parser would give.
    assert _ingest(module, b"[" * (BOUND + 1)) == _refused(module, over)
    # Exactly the bound: the length passes and the parser refuses the nesting.
    assert _ingest(module, b"[" * BOUND) == _refused(
        module, NOT_STRICT + f"nested deeper than {MAX_NESTING} levels", CanonicalJsonError
    )
    # The genuine file padded with white space to the bound is parsed and read to the end.
    padded = GENUINE + b" " * (BOUND - len(GENUINE))
    assert len(padded) == BOUND
    assert _ingest(module, padded) == _refused(module, NOT_THE_BYTES)
    assert _ingest(module, padded + b" ") == _refused(module, over)


def the_largest_planned_result_fits_well_inside_the_bound(module: ModuleType) -> None:
    """A result at the design cap, with long names and values, is under a quarter of the bound."""
    plan, grid, result = _largest()
    assert plan.trial_count == 81
    assert len(result.proposals) == 80
    assert {len(axis.name) for axis in grid.axes} == {32}
    assert len(LONG_CURRENT.as_tuple().digits) == len(LONG_LCB.as_tuple().digits) == 40
    data = canonical_bytes(result.to_payload())
    assert 4 * len(data) <= module.STUDY_RESULT_BYTES_MAX
    ingested = _ingest(module, data, plan=plan, grid=grid, result_id=result.result_id)
    assert type(ingested) is RetuneStudyResult
    assert ingested == result


def a_byte_order_mark_is_refused(module: ModuleType) -> None:
    """The genuine file behind a UTF-8 byte order mark is refused by the strict reader."""
    assert _ingest(module, BOM + GENUINE) == _refused(
        module, NOT_STRICT + "a byte order mark is refused", CanonicalJsonError
    )
    # The adjacent value: the same bytes without the mark are accepted.
    assert type(_ingest(module, GENUINE)) is RetuneStudyResult


def a_duplicate_key_is_refused(module: ModuleType) -> None:
    """A key twice in one object is refused, even when its last value is the genuine one."""
    data = _replace_unique(GENUINE, b'"lineage_id":', b'"lineage_id":"crp1_other","lineage_id":')
    assert _ingest(module, data) == _refused(
        module, NOT_STRICT + "a key occurs twice in one object", CanonicalJsonError
    )


def a_number_with_a_fraction_or_exponent_is_refused(module: ModuleType) -> None:
    """A JSON number with a fraction or an exponent is refused by the strict reader."""
    fraction = _replace_unique(GENUINE, b'"pbo":"0.1"', b'"pbo":0.1')
    assert _ingest(module, fraction) == _refused(
        module,
        NOT_STRICT + "a number with a fraction or exponent is refused: 0.1",
        CanonicalJsonError,
    )
    exponent = _replace_unique(GENUINE, b'"candidate_count":27', b'"candidate_count":27e0')
    assert _ingest(module, exponent) == _refused(
        module,
        NOT_STRICT + "a number with a fraction or exponent is refused: 27e0",
        CanonicalJsonError,
    )


def objects_and_arrays_are_required(module: ModuleType) -> None:
    """A record that is not a JSON object, or a list that is not a JSON array, is refused."""
    assert _ingest(module, b"[]") == _refused(module, "the study result must be a JSON object")
    payload = _payload()
    payload["study"] = []
    assert _ingest(module, _written(payload)) == _refused(module, "study must be a JSON object")
    payload = _payload()
    payload["candidates"] = {}
    assert _ingest(module, _written(payload)) == _refused(module, "candidates must be a JSON array")
    payload = _payload()
    payload["objectives"] = {}
    assert _ingest(module, _written(payload)) == _refused(module, "objectives must be a JSON array")


def an_extra_key_is_refused(module: ModuleType) -> None:
    """A key that its record does not have is refused, at every level."""
    payload = _payload()
    payload["extra"] = None
    assert _ingest(module, _written(payload)) == _refused(
        module, _keys_message("the study result", [], ["extra"])
    )
    payload = _payload()
    payload["candidates"][0]["j"] = "0.01"
    assert _ingest(module, _written(payload)) == _refused(
        module, _keys_message("candidates[0]", [], ["j"])
    )
    payload = _payload()
    payload["candidates"][0]["lab"]["score"] = "1"
    assert _ingest(module, _written(payload)) == _refused(
        module, _keys_message("candidates[0].lab", [], ["score"])
    )
    payload = _payload()
    payload["failures"][0]["j"] = None
    assert _ingest(module, _written(payload)) == _refused(
        module, _keys_message("failures[0]", [], ["j"])
    )
    payload = _payload()
    payload["study"]["dsr"] = "0.95"
    assert _ingest(module, _written(payload)) == _refused(
        module, _keys_message("study", [], ["dsr"])
    )
    payload = _payload()
    payload["policy"]["dsr_min"] = "0.95"
    assert _ingest(module, _written(payload)) == _refused(
        module, _keys_message("policy", [], ["dsr_min"])
    )


def a_missing_key_is_refused(module: ModuleType) -> None:
    """A key that its record has and the file lacks is refused, at every level."""
    payload = _payload()
    del payload["proposals"]
    assert _ingest(module, _written(payload)) == _refused(
        module, _keys_message("the study result", ["proposals"], [])
    )
    payload = _payload()
    del payload["candidates"][0]["changes"]
    assert _ingest(module, _written(payload)) == _refused(
        module, _keys_message("candidates[0]", ["changes"], [])
    )
    payload = _payload()
    del payload["candidates"][0]["lab"]["reasons"]
    assert _ingest(module, _written(payload)) == _refused(
        module, _keys_message("candidates[0].lab", ["reasons"], [])
    )
    payload = _payload()
    del payload["failures"][0]["code"]
    assert _ingest(module, _written(payload)) == _refused(
        module, _keys_message("failures[0]", ["code"], [])
    )
    payload = _payload()
    del payload["study"]["no_edge"]
    assert _ingest(module, _written(payload)) == _refused(
        module, _keys_message("study", ["no_edge"], [])
    )
    payload = _payload()
    del payload["policy"]["pbo_max"]
    assert _ingest(module, _written(payload)) == _refused(
        module, _keys_message("policy", ["pbo_max"], [])
    )


def a_foreign_study_is_refused(module: ModuleType) -> None:
    """The file's study id must be the plan's: another study's id, or another plan, is refused."""
    payload = _payload()
    payload["study_id"] = STRESS3_PLAN.study_id
    assert _ingest(module, _written(payload)) == _refused(
        module,
        f"the study result is of the study {STRESS3_PLAN.study_id!r}, not of {PLAN.study_id}",
    )
    # The genuine file read for another plan of the same roster is foreign to that plan.
    assert _ingest(module, GENUINE, plan=STRESS3_PLAN) == _refused(
        module,
        f"the study result is of the study {PLAN.study_id!r}, not of {STRESS3_PLAN.study_id}",
    )


def a_foreign_lineage_is_refused(module: ModuleType) -> None:
    """The file's lineage must be the plan's."""
    payload = _payload()
    payload["lineage_id"] = "crp1_other"
    assert _ingest(module, _written(payload)) == _refused(
        module, f"the study result is of the lineage 'crp1_other', not of {LINEAGE}"
    )


def a_decimal_is_its_canonical_text(module: ModuleType) -> None:
    """Each decimal input is the canonical text of its number; any other spelling is refused."""
    cases: tuple[tuple[str, str, str], ...] = (
        ("policy", "pbo_max", "0.20"),
        ("policy", "stress_multiple", "2.0"),
        ("study", "cost_multiple", "1.50"),
        ("study", "pbo", "1E-1"),
        ("study", "pbo", " 0.1"),
        ("study", "pbo", "+0.1"),
        ("study", "pbo", "-0"),
    )
    for record, key, text in cases:
        payload = _payload()
        payload[record][key] = text
        assert _ingest(module, _written(payload)) == _refused(
            module, f"{record}.{key} is not the canonical text of its number: {text!r}"
        )
    payload = _payload()
    assert payload["objectives"][1] == "0.02"
    payload["objectives"][1] = "0.020"
    assert _ingest(module, _written(payload)) == _refused(
        module, "objectives[1] is not the canonical text of its number: '0.020'"
    )
    payload = _payload()
    assert payload["candidates"][0]["paired_lcb"] == "0.01"
    payload["candidates"][0]["paired_lcb"] = "0.010"
    assert _ingest(module, _written(payload)) == _refused(
        module, "candidates[0].paired_lcb is not the canonical text of its number: '0.010'"
    )
    payload = _payload()
    payload["objectives"][1] = "abc"
    assert _ingest(module, _written(payload)) == _refused(
        module, "objectives[1] is not a decimal: 'abc'", InvalidOperation
    )


def a_decimal_outside_the_canonical_bounds_is_refused_when_read(module: ModuleType) -> None:
    """A J the record could not write is refused when it is read, before the producer runs."""
    for text in ("1" + "0" * 31, "0." + "1234567890" * 4 + "1"):
        assert "E" not in text
        payload = _payload()
        payload["objectives"][0] = text
        oracle = _raised(partial(canonical_bytes, D(text)))
        assert type(oracle) is CanonicalJsonError
        assert _ingest(module, _written(payload)) == _refused(
            module, f"objectives[0] has no canonical form: {oracle}", CanonicalJsonError
        )


def json_types_are_exact(module: ModuleType) -> None:
    """true and false are never integers, 0 is never a flag, a decimal is never a JSON number."""
    cases: tuple[tuple[str, str, object, str], ...] = (
        ("study", "candidate_count", True, "study.candidate_count must be a JSON integer"),
        ("policy", "min_pbo_candidates", False, "policy.min_pbo_candidates must be a JSON integer"),
        ("study", "no_edge", 0, "study.no_edge must be true, false or null"),
        ("study", "pbo", 0, "study.pbo must be a decimal string or null"),
        ("policy", "stress_multiple", 2, "policy.stress_multiple must be a decimal string or null"),
    )
    for record, key, value, message in cases:
        payload = _payload()
        payload[record][key] = value
        assert _ingest(module, _written(payload)) == _refused(module, message)
    payload = _payload()
    payload["candidates"][0]["lab"]["verdict"] = 1
    assert _ingest(module, _written(payload)) == _refused(
        module, "candidates[0].lab.verdict must be a JSON string"
    )
    payload = _payload()
    payload["candidates"][3]["candidate_id"] = 7
    assert _ingest(module, _written(payload)) == _refused(
        module, "candidates[3].candidate_id must be a JSON string"
    )


def the_objectives_are_aligned_with_the_candidates(module: ModuleType) -> None:
    """One objective per candidate row: one more or one fewer is refused."""
    aligned = "the objectives are not aligned with the candidates"
    payload = _payload()
    payload["objectives"].append("0.5")
    assert _ingest(module, _written(payload)) == _refused(module, aligned)
    payload = _payload()
    payload["objectives"].pop()
    assert _ingest(module, _written(payload)) == _refused(module, aligned)


def a_failed_candidate_with_a_number_is_refused(module: ModuleType) -> None:
    """The row and the objective of a failed candidate carry no number (decision 3)."""
    carries = f"the failed candidate {FAILED_ID!r} carries a number"
    pass_lab = {"reasons": [], "verdict": LabVerdict.PASS.value}
    for key, value in (("cost_multiple", "2"), ("paired_lcb", "0.01"), ("lab", pass_lab)):
        payload = _payload()
        assert payload["candidates"][22][key] is None
        payload["candidates"][22][key] = value
        assert _ingest(module, _written(payload)) == _refused(module, carries)
    payload = _payload()
    assert payload["objectives"][22] is None
    payload["objectives"][22] = "0.23"
    assert _ingest(module, _written(payload)) == _refused(module, carries)


def a_changed_outcome_verdict_is_refused(module: ModuleType) -> None:
    """An outcome is the producer's answer: a changed verdict is not the canonical bytes."""
    payload = _payload()
    assert payload["outcomes"][0]["verdict"] == "REJECTED"
    payload["outcomes"][0]["verdict"] = "ADMITTED"
    data = _written(payload)
    for result_id in (RESULT_ID, _own_id(data)):
        assert _ingest(module, data, result_id=result_id) == _refused(module, NOT_THE_BYTES)


def swapped_proposal_ranks_are_refused(module: ModuleType) -> None:
    """The proposal order is the producer's: swapped ranks are not the canonical bytes."""
    payload = _payload()
    first, second = payload["proposals"][0], payload["proposals"][1]
    assert (first["rank"], second["rank"]) == (1, 2)
    first["rank"], second["rank"] = 2, 1
    data = _written(payload)
    for result_id in (RESULT_ID, _own_id(data)):
        assert _ingest(module, data, result_id=result_id) == _refused(module, NOT_THE_BYTES)


def an_edited_plateau_score_is_refused(module: ModuleType) -> None:
    """A quantized plateau score one quantum away, on a row or a proposal, is refused."""
    for record in ("candidates", "proposals"):
        payload = _payload()
        row = payload[record][0]
        row["plateau_score"] = _text_of(D(row["plateau_score"]) + PLATEAU_SCORE_QUANTUM)
        data = _written(payload)
        for result_id in (RESULT_ID, _own_id(data)):
            assert _ingest(module, data, result_id=result_id) == _refused(module, NOT_THE_BYTES)


def a_flipped_status_quo_flag_is_refused(module: ModuleType) -> None:
    """is_status_quo is the plan's: a flipped flag on a row or an outcome is refused."""
    for record, index in (("candidates", 13), ("candidates", 0), ("outcomes", 13)):
        payload = _payload()
        flag = payload[record][index]["is_status_quo"]
        assert flag is (index == 13)
        payload[record][index]["is_status_quo"] = not flag
        data = _written(payload)
        for result_id in (RESULT_ID, _own_id(data)):
            assert _ingest(module, data, result_id=result_id) == _refused(module, NOT_THE_BYTES)


def a_policy_that_is_not_the_cores_is_refused(module: ModuleType) -> None:
    """A file judged under a policy that is not the core's is refused before the producer runs,
    a self-consistent forgery under its own content id included (decision 6)."""
    # The forgery is the real producer's answer under the Lab's own policy: it admits.
    assert FORGED_RESULT.policy is FORGED_POLICY
    assert TrialVerdict.ADMITTED in {outcome.verdict for outcome in FORGED_RESULT.outcomes}
    assert len(FORGED_RESULT.proposals) >= 2
    assert _own_id(FORGED) == FORGED_ID
    # The core's gate admits none of the same numbers.
    assert CORE_ON_FORGED.proposals == ()
    assert TrialVerdict.ADMITTED not in {outcome.verdict for outcome in CORE_ON_FORGED.outcomes}
    assert _ingest(module, FORGED, result_id=FORGED_ID) == _refused(
        module, _policy_message(["min_pbo_candidates", "pbo_max"])
    )
    # A genuine result judged at a pbo_max of 0.19 is not under the core's policy either.
    other = canonical_bytes(OTHER_RESULT.to_payload())
    assert _ingest(module, other, result_id=OTHER_RESULT.result_id) == _refused(
        module, _policy_message(["pbo_max"])
    )
    # Every field is compared: each one changed alone in the genuine file is refused.
    cases: tuple[tuple[str, object], ...] = (
        ("stress_multiple", "3"),
        ("min_pbo_candidates", 15),
        ("pbo_max", None),
        ("paired_lcb_above", "0.001"),
    )
    for key, value in cases:
        payload = _payload()
        payload["policy"][key] = value
        assert _ingest(module, _written(payload)) == _refused(module, _policy_message([key]))
    # The adjacent value: the same forged bytes under a core that holds the forger's policy are
    # accepted, so the policy alone refused them above.
    accepted = _ingest(module, FORGED, result_id=FORGED_ID, policy=FORGED_POLICY)
    assert type(accepted) is RetuneStudyResult
    assert accepted == FORGED_RESULT


def a_wrong_result_id_is_refused(module: ModuleType) -> None:
    """The genuine bytes under any id other than their result's id are refused."""
    near = RESULT_ID[:-1] + ("1" if RESULT_ID.endswith("0") else "0")
    for wrong in (OTHER_RESULT.result_id, near, "", "rtr_"):
        assert wrong != RESULT_ID
        assert _ingest(module, GENUINE, result_id=wrong) == _refused(
            module, f"the study result is {RESULT_ID}, not {wrong!r}"
        )


def a_value_its_record_refuses_is_chained_to_that_refusal(module: ModuleType) -> None:
    """A value a record constructor refuses is a RetuneIngestError chained to that error."""
    cases: list[tuple[bytes, BaseException]] = []
    payload = _payload()
    payload["candidates"][0]["lab"]["verdict"] = "MAYBE"
    cases.append((_written(payload), _raised(partial(LabVerdict, "MAYBE"))))
    payload = _payload()
    payload["candidates"][1]["lab"] = {"reasons": ["DSR_FAMILY"], "verdict": LabVerdict.PASS.value}
    reasons = ("DSR_FAMILY",)
    cases.append((_written(payload), _raised(partial(LabJudgement, LabVerdict.PASS, reasons))))
    payload = _payload()
    payload["failures"][0]["code"] = " TIMEOUT"
    cases.append(
        (
            _written(payload),
            _raised(partial(EvaluationFailure, candidate_id=FAILED_ID, code=" TIMEOUT")),
        )
    )
    payload = _payload()
    payload["policy"]["pbo_max"] = "2"
    cases.append((_written(payload), _raised(partial(replace, POLICY, pbo_max=D(2)))))
    payload = _payload()
    payload["study"]["candidate_count"] = -1
    cases.append((_written(payload), _raised(partial(replace, STUDY, candidate_count=-1))))
    assert [type(oracle) for _, oracle in cases] == [
        ValueError,
        ValueError,
        RetuneStudyError,
        ValueError,
        ValueError,
    ]
    for data, oracle in cases:
        assert _ingest(module, data) == _refused(module, BY_ITS_RECORD + str(oracle), type(oracle))


def a_refusal_of_the_reduction_is_chained_to_it(module: ModuleType) -> None:
    """A refusal of reduce_study (grid, roster, stress) is a RetuneIngestError chained to it."""
    foreign_grid = retune_grid(AXES[:2])
    grid_refusal = _raised(partial(reduce_study, PLAN, foreign_grid, EVALUATIONS, STUDY, POLICY))
    assert type(grid_refusal) is RetuneStudyError
    assert _ingest(module, GENUINE, grid=foreign_grid) == _refused(
        module, BY_THE_REDUCTION + str(grid_refusal), RetuneStudyError
    )
    others = [candidate_id for candidate_id in IDS if candidate_id != FAILED_ID]
    for extra in (FAILED_ID, STRAY_ID):
        payload = _payload()
        payload["failures"].append({"candidate_id": extra, "code": "TIMEOUT"})
        roster = _raised(partial(require_full_roster, PLAN, [FAILED_ID, extra, *others]))
        assert type(roster) is RetuneRosterError
        assert _ingest(module, _written(payload)) == _refused(
            module, BY_THE_REDUCTION + str(roster), RetuneRosterError
        )
    # A core policy whose stress multiple is not the design's, written in the file as the core's.
    payload = _payload()
    payload["policy"]["stress_multiple"] = "3"
    stress_policy = replace(POLICY, stress_multiple=D(3))
    stress = _raised(partial(reduce_study, PLAN, GRID, EVALUATIONS, STUDY, stress_policy))
    assert type(stress) is RetuneStudyError
    assert _ingest(module, _written(payload), policy=stress_policy) == _refused(
        module, BY_THE_REDUCTION + str(stress), RetuneStudyError
    )


def wrong_argument_types_are_refused(module: ModuleType) -> None:
    """Exactly a RetuneStudyPlan, a RetuneGrid, bytes, a str and a RetuneGatePolicy; anything
    else is a TypeError."""
    loose = LooseGrid(axes=GRID.axes, candidates=GRID.candidates)
    loose_policy = LoosePolicy(
        stress_multiple=POLICY.stress_multiple,
        min_pbo_candidates=POLICY.min_pbo_candidates,
        pbo_max=POLICY.pbo_max,
        paired_lcb_above=POLICY.paired_lcb_above,
    )
    cases: tuple[tuple[dict[str, object], str], ...] = (
        ({"plan": object()}, "plan must be a RetuneStudyPlan"),
        ({"grid": loose}, "grid must be a RetuneGrid"),
        ({"data": bytearray(GENUINE)}, "data must be bytes, not bytearray"),
        ({"data": memoryview(GENUINE)}, "data must be bytes, not memoryview"),
        ({"data": GENUINE.decode("ascii")}, "data must be bytes, not str"),
        ({"result_id": None}, "result_id must be a str, not NoneType"),
        ({"result_id": RESULT_ID.encode("ascii")}, "result_id must be a str, not bytes"),
        ({"policy": loose_policy}, "policy must be a RetuneGatePolicy, not LoosePolicy"),
        ({"policy": None}, "policy must be a RetuneGatePolicy, not NoneType"),
        ({"policy": _payload()["policy"]}, "policy must be a RetuneGatePolicy, not dict"),
    )
    for changes, message in cases:
        call: dict[str, object] = {
            "plan": PLAN,
            "grid": GRID,
            "data": GENUINE,
            "result_id": RESULT_ID,
            "policy": POLICY,
            **changes,
        }
        assert _ingest(
            module,
            call["data"],
            plan=call["plan"],
            grid=call["grid"],
            result_id=call["result_id"],
            policy=call["policy"],
        ) == Refused(TypeError, message, None)
    # The adjacent value: the exact types are accepted.
    assert type(_ingest(module, GENUINE)) is RetuneStudyResult


def the_steps_run_in_their_order(module: ModuleType) -> None:
    """Length, strict JSON, keys, ids, inputs, policy, reduction, bytes, id: the first failing
    step wins."""
    # 2 before 3: an oversized file behind a byte order mark.
    assert _ingest(module, BOM + b"[" * BOUND) == _refused(
        module, f"a study result file has at most {BOUND} bytes, not {BOUND + 3}"
    )
    # 3 before 4: a duplicate key beside an unknown key.
    data = _replace_unique(GENUINE, b'"lineage_id":', b'"extra":0,"lineage_id":0,"lineage_id":')
    assert _ingest(module, data) == _refused(
        module, NOT_STRICT + "a key occurs twice in one object", CanonicalJsonError
    )
    # 4 before 5: an unknown key beside a foreign study id.
    payload = _payload()
    payload["extra"] = None
    payload["study_id"] = STRESS3_PLAN.study_id
    assert _ingest(module, _written(payload)) == _refused(
        module, _keys_message("the study result", [], ["extra"])
    )
    # 5 before 6: a foreign study id beside a decimal in another spelling.
    payload = _payload()
    payload["study_id"] = STRESS3_PLAN.study_id
    payload["policy"]["pbo_max"] = "0.20"
    assert _ingest(module, _written(payload)) == _refused(
        module,
        f"the study result is of the study {STRESS3_PLAN.study_id!r}, not of {PLAN.study_id}",
    )
    # 6 before 8: a decimal in another spelling under a grid that is not the plan's.
    payload = _payload()
    payload["policy"]["pbo_max"] = "0.20"
    assert _ingest(module, _written(payload), grid=retune_grid(AXES[:2])) == _refused(
        module, "policy.pbo_max is not the canonical text of its number: '0.20'"
    )
    # 6 before 7: a decimal in another spelling beside a policy that is not the core's.
    payload = _payload()
    payload["study"]["pbo"] = "0.10"
    payload["policy"]["pbo_max"] = "1"
    assert _ingest(module, _written(payload)) == _refused(
        module, "study.pbo is not the canonical text of its number: '0.10'"
    )
    # 7 before 8: a policy that is not the core's under a grid that is not the plan's.
    payload = _payload()
    payload["policy"]["pbo_max"] = "1"
    assert _ingest(module, _written(payload), grid=retune_grid(AXES[:2])) == _refused(
        module, _policy_message(["pbo_max"])
    )
    # 9: the bytes before the id: a changed verdict under a wrong id.
    payload = _payload()
    payload["outcomes"][0]["verdict"] = "ADMITTED"
    assert _ingest(module, _written(payload), result_id="") == _refused(module, NOT_THE_BYTES)


MODULE_CONTROLS: Final[tuple[ModuleControl, ...]] = (
    a_genuine_file_is_accepted_as_its_result,
    the_file_bytes_are_the_canonical_payload,
    the_key_sets_are_the_record_fields,
    the_length_is_judged_before_parsing,
    the_largest_planned_result_fits_well_inside_the_bound,
    a_byte_order_mark_is_refused,
    a_duplicate_key_is_refused,
    a_number_with_a_fraction_or_exponent_is_refused,
    objects_and_arrays_are_required,
    an_extra_key_is_refused,
    a_missing_key_is_refused,
    a_foreign_study_is_refused,
    a_foreign_lineage_is_refused,
    a_decimal_is_its_canonical_text,
    a_decimal_outside_the_canonical_bounds_is_refused_when_read,
    json_types_are_exact,
    the_objectives_are_aligned_with_the_candidates,
    a_failed_candidate_with_a_number_is_refused,
    a_changed_outcome_verdict_is_refused,
    swapped_proposal_ranks_are_refused,
    an_edited_plateau_score_is_refused,
    a_flipped_status_quo_flag_is_refused,
    a_policy_that_is_not_the_cores_is_refused,
    a_wrong_result_id_is_refused,
    a_value_its_record_refuses_is_chained_to_that_refusal,
    a_refusal_of_the_reduction_is_chained_to_it,
    wrong_argument_types_are_refused,
    the_steps_run_in_their_order,
)

_BYTES_CHECK: Final = (
    "    if study_result_bytes(rebuilt) != data:\n"
    "        raise RetuneIngestError(\n"
    '            "the study result file is not the canonical bytes of the result its inputs '
    'reproduce"\n'
    "        )\n"
)
_ID_CHECK: Final = (
    "    if rebuilt.result_id != result_id:\n"
    "        raise RetuneIngestError(\n"
    '            f"the study result is {rebuilt.result_id}, not {result_id[:_SHOWN_TEXT]!r}"\n'
    "        )\n"
)
_INPUTS_LINE: Final = "    evaluations, study, written_policy = _producer_inputs(shape)\n"
_IDS_LINE: Final = "    _check_ids(plan, shape.result)\n"
_POLICY_CHECK: Final = "    _check_policy(written_policy, policy)\n"
_REDUCTION_CALL: Final = "        rebuilt = reduce_study(plan, grid, evaluations, study, policy)\n"
_REDUCTION_BLOCK: Final = (
    "    try:\n"
    + _REDUCTION_CALL
    + "    except (ValueError, TypeError) as error:\n"
    + '        raise RetuneIngestError(f"the study reduction refuses the inputs: {error}") '
    + "from error\n"
)
_RECORD_WRAPPER: Final = (
    "    except (ValueError, TypeError) as error:\n"
    '        raise RetuneIngestError(f"a producer input is refused by its record: {error}")'
)
_REDUCTION_WRAPPER: Final = (
    "    except (ValueError, TypeError) as error:\n"
    '        raise RetuneIngestError(f"the study reduction refuses the inputs: {error}")'
)
_LOADS: Final = "        return loads_strict(data)\n"
_LENGTH: Final = "    if len(data) > STUDY_RESULT_BYTES_MAX:\n"
_BOUND_LINE: Final = "STUDY_RESULT_BYTES_MAX: Final = 1_048_576\n"
_KEYS_COMPARE: Final = "    if found != keys:\n"
_STUDY_KEYS_LINE: Final = (
    'STUDY_KEYS: Final = frozenset({"candidate_count", "cost_multiple", "no_edge", "pbo"})'
)
_DECIMAL_TYPE: Final = (
    "    if type(value) is not str:\n"
    '        raise RetuneIngestError(f"{where} must be a decimal string or null")\n'
)


def _drop_condition(line: str) -> tuple[str, str]:
    """An anchor that keeps one ``if`` line's indentation and makes its test always false."""
    indent = line[: len(line) - len(line.lstrip())]
    return (line, f"{indent}if False:\n")


MODULE_MUTANTS: Final = (
    pytest.param(
        a_genuine_file_is_accepted_as_its_result,
        '            j=_decimal(f"objectives[{index}]", objective),\n',
        "            j=None,\n",
        id="genuine-j_not_read",
    ),
    pytest.param(
        a_genuine_file_is_accepted_as_its_result,
        _REDUCTION_CALL,
        "        rebuilt = reduce_study(plan, grid, evaluations, study, written_policy)\n",
        id="genuine-reduced_with_the_written_policy",
    ),
    pytest.param(
        a_genuine_file_is_accepted_as_its_result,
        'paired_lcb=_decimal(f"candidates[{index}].paired_lcb", row["paired_lcb"]),',
        'paired_lcb=_decimal(f"candidates[{index}].paired_lcb", row["cost_multiple"]),',
        id="genuine-lcb_from_cost",
    ),
    pytest.param(
        a_genuine_file_is_accepted_as_its_result,
        'code=_text(f"failures[{index}].code", failure["code"]),',
        'code=_text(f"failures[{index}].code", failure["candidate_id"]),',
        id="genuine-failure_code_from_id",
    ),
    pytest.param(
        a_genuine_file_is_accepted_as_its_result,
        'pbo_max=_decimal("policy.pbo_max", raw["pbo_max"]),',
        'pbo_max=_decimal("policy.pbo_max", raw["paired_lcb_above"]),',
        id="genuine-pbo_max_from_lcb_floor",
    ),
    pytest.param(
        a_genuine_file_is_accepted_as_its_result,
        'no_edge=_optional_flag("study.no_edge", raw["no_edge"]),',
        "no_edge=None,",
        id="genuine-no_edge_dropped",
    ),
    pytest.param(
        the_file_bytes_are_the_canonical_payload,
        "    return canonical_bytes(result.to_payload())\n",
        '    return canonical_bytes(result.to_payload()) + b" "\n',
        id="bytes-trailing_space",
    ),
    pytest.param(
        the_file_bytes_are_the_canonical_payload,
        "    if type(result) is not RetuneStudyResult:\n",
        "    if result is None:\n",
        id="bytes-any_result",
    ),
    pytest.param(
        the_key_sets_are_the_record_fields,
        _STUDY_KEYS_LINE,
        'STUDY_KEYS: Final = frozenset({"candidate_count", "cost_multiple", "no_edge"})',
        id="keys-study_without_pbo",
    ),
    pytest.param(
        the_key_sets_are_the_record_fields,
        'LAB_KEYS: Final = frozenset({"reasons", "verdict"})',
        'LAB_KEYS: Final = frozenset({"reasons", "score", "verdict"})',
        id="keys-lab_with_score",
    ),
    pytest.param(
        the_key_sets_are_the_record_fields,
        '        "plateau_score",\n',
        "",
        id="keys-candidate_without_score",
    ),
    pytest.param(
        the_length_is_judged_before_parsing,
        _LENGTH,
        "    if len(data) >= STUDY_RESULT_BYTES_MAX:\n",
        id="length-bound_itself_refused",
    ),
    pytest.param(
        the_length_is_judged_before_parsing,
        *_drop_condition(_LENGTH),
        id="length-not_judged",
    ),
    pytest.param(
        the_length_is_judged_before_parsing,
        _BOUND_LINE,
        "STUDY_RESULT_BYTES_MAX: Final = 2_097_152\n",
        id="length-bound_doubled",
    ),
    pytest.param(
        the_largest_planned_result_fits_well_inside_the_bound,
        _BOUND_LINE,
        "STUDY_RESULT_BYTES_MAX: Final = 65_536\n",
        id="largest-bound_too_small",
    ),
    pytest.param(
        a_byte_order_mark_is_refused,
        _LOADS,
        "        return loads_strict(data.removeprefix(bytes((0xEF, 0xBB, 0xBF))))\n",
        id="bom-stripped",
    ),
    pytest.param(
        a_duplicate_key_is_refused,
        _LOADS,
        '        return __import__("json").loads(data)\n',
        id="duplicate-plain_json",
    ),
    pytest.param(
        a_number_with_a_fraction_or_exponent_is_refused,
        _LOADS,
        '        return __import__("json").loads(data)\n',
        id="fraction-plain_json",
    ),
    pytest.param(
        objects_and_arrays_are_required,
        "    if type(value) is not dict:\n",
        "    if value is None:\n",
        id="shape-any_object",
    ),
    pytest.param(
        objects_and_arrays_are_required,
        "    if type(value) is not list:\n",
        "    if not isinstance(value, list | dict):\n",
        id="shape-object_as_array",
    ),
    pytest.param(
        an_extra_key_is_refused,
        _KEYS_COMPARE,
        "    if not keys <= found:\n",
        id="keys-extra_allowed",
    ),
    pytest.param(
        a_missing_key_is_refused,
        _KEYS_COMPARE,
        "    if not found <= keys:\n",
        id="keys-missing_allowed",
    ),
    pytest.param(
        a_foreign_study_is_refused,
        *_drop_condition("    if study_id != plan.study_id:\n"),
        id="ids-study_not_compared",
    ),
    pytest.param(
        a_foreign_lineage_is_refused,
        *_drop_condition("    if lineage_id != plan.lineage_id:\n"),
        id="ids-lineage_not_compared",
    ),
    pytest.param(
        a_decimal_is_its_canonical_text,
        *_drop_condition("    if not canonical:\n"),
        id="decimal-any_spelling",
    ),
    pytest.param(
        a_decimal_outside_the_canonical_bounds_is_refused_when_read,
        "        canonical = canonical_bytes(number) == canonical_bytes(value)\n",
        "        canonical = True\n",
        id="decimal-bounds_not_read",
    ),
    pytest.param(
        json_types_are_exact,
        "    if type(value) is not int:\n",
        "    if not isinstance(value, int):\n",
        id="types-bool_as_integer",
    ),
    pytest.param(
        json_types_are_exact,
        "    if type(value) is not bool:\n",
        "    if not isinstance(value, int):\n",
        id="types-integer_as_flag",
    ),
    pytest.param(
        json_types_are_exact,
        _DECIMAL_TYPE,
        "",
        id="types-number_as_decimal",
    ),
    pytest.param(
        the_objectives_are_aligned_with_the_candidates,
        *_drop_condition("    if len(shape.objectives) != len(shape.rows):\n"),
        id="aligned-not_compared",
    ),
    pytest.param(
        a_failed_candidate_with_a_number_is_refused,
        "        elif any(\n",
        "        elif False and any(\n",
        id="failed-numbers_ignored",
    ),
    pytest.param(
        a_changed_outcome_verdict_is_refused,
        "    if study_result_bytes(rebuilt) != data:\n",
        "    if len(study_result_bytes(rebuilt)) != len(data):\n",
        id="verdict-length_only",
    ),
    pytest.param(
        swapped_proposal_ranks_are_refused,
        "    if study_result_bytes(rebuilt) != data:\n",
        "    if len(study_result_bytes(rebuilt)) != len(data):\n",
        id="ranks-length_only",
    ),
    pytest.param(
        an_edited_plateau_score_is_refused,
        *_drop_condition("    if study_result_bytes(rebuilt) != data:\n"),
        id="score-bytes_not_compared",
    ),
    pytest.param(
        a_flipped_status_quo_flag_is_refused,
        *_drop_condition("    if study_result_bytes(rebuilt) != data:\n"),
        id="flag-bytes_not_compared",
    ),
    pytest.param(
        a_policy_that_is_not_the_cores_is_refused,
        _POLICY_CHECK,
        "",
        id="policy-not_compared",
    ),
    pytest.param(
        a_policy_that_is_not_the_cores_is_refused,
        _POLICY_CHECK + "    try:\n" + _REDUCTION_CALL,
        "    try:\n        rebuilt = reduce_study(plan, grid, evaluations, study, written_policy)\n",
        id="policy-from_the_file",
    ),
    pytest.param(
        a_policy_that_is_not_the_cores_is_refused,
        "    if written != policy:\n",
        "    if written.pbo_max != policy.pbo_max:\n",
        id="policy-one_field_compared",
    ),
    pytest.param(
        a_wrong_result_id_is_refused,
        *_drop_condition("    if rebuilt.result_id != result_id:\n"),
        id="id-not_compared",
    ),
    pytest.param(
        a_value_its_record_refuses_is_chained_to_that_refusal,
        _RECORD_WRAPPER,
        "    except TypeError as error:\n"
        '        raise RetuneIngestError(f"a producer input is refused by its record: {error}")',
        id="record-value_error_escapes",
    ),
    pytest.param(
        a_refusal_of_the_reduction_is_chained_to_it,
        _REDUCTION_WRAPPER,
        "    except TypeError as error:\n"
        '        raise RetuneIngestError(f"the study reduction refuses the inputs: {error}")',
        id="reduction-value_error_escapes",
    ),
    pytest.param(
        wrong_argument_types_are_refused,
        "    if type(data) is not bytes:\n",
        "    if not isinstance(data, bytes | bytearray):\n",
        id="types-bytearray_data",
    ),
    pytest.param(
        wrong_argument_types_are_refused,
        "    if type(plan) is not RetuneStudyPlan:\n",
        "    if plan is None:\n",
        id="types-any_plan",
    ),
    pytest.param(
        wrong_argument_types_are_refused,
        *_drop_condition("    if type(result_id) is not str:\n"),
        id="types-any_result_id",
    ),
    pytest.param(
        wrong_argument_types_are_refused,
        "    if type(policy) is not RetuneGatePolicy:\n",
        "    if policy is None:\n",
        id="types-any_policy",
    ),
    pytest.param(
        the_steps_run_in_their_order,
        _IDS_LINE + _INPUTS_LINE,
        _INPUTS_LINE + _IDS_LINE,
        id="order-inputs_before_ids",
    ),
    pytest.param(
        the_steps_run_in_their_order,
        _POLICY_CHECK + _REDUCTION_BLOCK,
        _REDUCTION_BLOCK + _POLICY_CHECK,
        id="order-reduction_before_policy",
    ),
    pytest.param(
        the_steps_run_in_their_order,
        _BYTES_CHECK + _ID_CHECK,
        _ID_CHECK + _BYTES_CHECK,
        id="order-id_before_bytes",
    ),
)


# --- text controls: each reads the real source ---------------------------------------------------

ALLOWED_IMPORTS: Final = frozenset(
    {
        "dataclasses",
        "decimal",
        "typing",
        "trader_domain.canonical_json",
        "trader_domain.lab_retune_gate",
        "trader_domain.lab_retune_grid",
        "trader_domain.lab_retune_plan",
        "trader_domain.lab_retune_study",
    }
)
CANONICAL_NAMES: Final = frozenset({"CanonicalJsonError", "canonical_bytes", "loads_strict"})
RETUNE_MODULE: Final = re.compile(r"trader_domain\.lab_retune_[a-z0-9_]+")
IMPURE_MODULES: Final = frozenset(
    {"random", "secrets", "uuid", "time", "datetime", "os", "io", "pathlib", "trader_domain.clock"}
)
DYNAMIC_CALLS: Final = frozenset({"open", "eval", "exec", "compile", "__import__"})
INEXACT_NAMES: Final = frozenset({"float", "complex"})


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
    """The slice rule: the stdlib, three names of canonical_json and the lab_retune modules."""
    imported = _imports(text)
    assert set(imported) == ALLOWED_IMPORTS
    assert imported["trader_domain.canonical_json"] == CANONICAL_NAMES
    for name in imported:
        if name.partition(".")[0] == "trader_domain":
            assert name == "trader_domain.canonical_json" or RETUNE_MODULE.fullmatch(name), name


def exact_and_pure(text: str) -> None:
    """No float literal or name, no true division, no dynamic code, no clock, no randomness."""
    for node in ast.walk(ast.parse(text)):
        assert not (isinstance(node, ast.Constant) and type(node.value) is float), node.lineno
        assert not isinstance(node, ast.Div)
        assert not (isinstance(node, ast.Name) and node.id in INEXACT_NAMES)
        assert not (isinstance(node, ast.Attribute) and node.attr in INEXACT_NAMES)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            assert node.func.id not in DYNAMIC_CALLS
    assert IMPURE_MODULES.isdisjoint(_imports(text))


OLD_CLAIMS: Final = ("authenticated by running its producer again", "anything the gate decides")


def docstring_records_the_decisions(text: str) -> None:
    """The owner, the slice, DATA only, no authority, the lesson 31 rule, the length rule, what
    acceptance does and does not establish, the OPEN recompute and the core's policy."""
    doc = ast.get_docstring(ast.parse(text))
    assert doc is not None
    flat = " ".join(doc.split())
    assert "Owner document: .cache/learning-design/PLAN.md, task LE12" in flat
    assert "Filled in: Phase 15 (LE12)" in flat
    assert "What its output is: DATA only." in flat
    assert "carries NO authority" in flat
    assert "are never read as authority" in flat
    assert "This follows AGENTS.md lesson 31" in flat
    assert "is refused before it is parsed" in flat
    assert flat.startswith("The LE12 ingest of one Lab study result file, checked against its ")
    assert "This module does NOT do that recompute" in flat
    assert (
        "The core never takes the word of that file for the gate's answer: the outcomes, the "
        "proposals, and each row's plateau score, changes and ``is_status_quo``." in flat
    )
    assert (
        "What acceptance establishes: the bytes are the producer's canonical answer to the "
        "inputs they state themselves" in flat
    )
    assert "it names the bytes and proves no origin." in flat
    assert (
        "the numbers the file states are Lab-reported DATA that are NOT recomputed here." in flat
    )
    assert (
        "each candidate's J, paired LCB, cost multiple and LAB (DSR) judgement, and the study's "
        "PBO, NO_EDGE and candidate_count." in flat
    )
    assert (
        "The C8 / BundleIngest recompute of DSR and PBO on ingest stays OPEN and is owned by a "
        "later slice." in flat
    )
    assert (
        "no consumer (BundleIngest, LE10) may treat the admissions of an accepted file as "
        "core-verified statistics." in flat
    )
    assert "7. the policy written in the file must equal the core's ``policy`` argument" in flat
    assert "8. the original producer again, with the core's policy:" in flat
    assert "6. The gate policy is the core's:" in flat
    assert (
        "The Lab never chooses ``stress_multiple``, ``min_pbo_candidates``, ``pbo_max`` or "
        "``paired_lcb_above``." in flat
    )
    for claim in OLD_CLAIMS:
        assert claim not in flat, claim


TEXT_CONTROLS: Final[tuple[TextControl, ...]] = (
    imports_only_its_suppliers,
    exact_and_pure,
    docstring_records_the_decisions,
)

_CANONICAL_IMPORT: Final = (
    "from trader_domain.canonical_json import CanonicalJsonError, canonical_bytes, loads_strict\n"
)
_TYPING_IMPORT: Final = "from typing import Final\n"

TEXT_MUTANTS: Final = (
    pytest.param(
        imports_only_its_suppliers,
        _CANONICAL_IMPORT,
        "from trader_domain.canonical_json import (\n"
        "    CanonicalJsonError, canonical_bytes, content_id, loads_strict\n)\n",
        id="imports-more_than_three_names",
    ),
    pytest.param(
        imports_only_its_suppliers,
        _TYPING_IMPORT,
        _TYPING_IMPORT + "\nfrom trader_domain import clock\n",
        id="imports-a_whole_domain_module",
    ),
    pytest.param(
        exact_and_pure,
        "_SHOWN_KEYS: Final = 3\n",
        "_SHOWN_KEYS: Final = 3.0\n",
        id="pure-float_constant",
    ),
    pytest.param(
        exact_and_pure,
        "_SHOWN_KEYS: Final = 3\n",
        "_SHOWN_KEYS: Final = int(float(3))\n",
        id="pure-float_name",
    ),
    pytest.param(
        exact_and_pure,
        "_SHOWN_TEXT: Final = 40\n",
        "_SHOWN_TEXT: Final = int(80 / 2)\n",
        id="pure-true_division",
    ),
    pytest.param(
        exact_and_pure,
        _TYPING_IMPORT,
        _TYPING_IMPORT + "import random\n",
        id="pure-randomness",
    ),
    pytest.param(
        docstring_records_the_decisions,
        "Filled in: Phase 15 (LE12)",
        "Filled in: Phase 12",
        id="doc-filled_in",
    ),
    pytest.param(
        docstring_records_the_decisions,
        "What its output is: DATA only.",
        "What its output is: a permission.",
        id="doc-data_only",
    ),
    pytest.param(
        docstring_records_the_decisions,
        "carries NO authority",
        "carries the authority",
        id="doc-authority",
    ),
    pytest.param(
        docstring_records_the_decisions,
        "are never read as authority",
        "are read as authority",
        id="doc-derived_fields",
    ),
    pytest.param(
        docstring_records_the_decisions,
        "This follows AGENTS.md lesson 31",
        "This copies the file",
        id="doc-lesson_31",
    ),
    pytest.param(
        docstring_records_the_decisions,
        "is refused before it is parsed",
        "is refused after it is parsed",
        id="doc-length_first",
    ),
    pytest.param(
        docstring_records_the_decisions,
        "file, checked against its producer (L0).",
        "file, authenticated by running its producer again (L0).",
        id="doc-checked_not_authenticated",
    ),
    pytest.param(
        docstring_records_the_decisions,
        "This module does NOT do that recompute",
        "This module does that recompute",
        id="doc-no_recompute_here",
    ),
    pytest.param(
        docstring_records_the_decisions,
        "of that file for the gate's answer:",
        "of that file for anything the gate decides:",
        id="doc-gate_answer_only",
    ),
    pytest.param(
        docstring_records_the_decisions,
        "the bytes are the producer's canonical answer to the inputs they",
        "the numbers are the core's own verified statistics for the inputs they",
        id="doc-acceptance_establishes",
    ),
    pytest.param(
        docstring_records_the_decisions,
        "bytes and proves no origin.",
        "bytes and proves their origin.",
        id="doc-id_proves_no_origin",
    ),
    pytest.param(
        docstring_records_the_decisions,
        "are NOT recomputed here.",
        "are recomputed here.",
        id="doc-numbers_not_recomputed",
    ),
    pytest.param(
        docstring_records_the_decisions,
        "judgement, and the study's PBO, NO_EDGE and candidate_count.",
        "judgement.",
        id="doc-study_numbers_named",
    ),
    pytest.param(
        docstring_records_the_decisions,
        "PBO on ingest stays OPEN and is owned by a later slice.",
        "PBO on ingest is done here.",
        id="doc-recompute_open",
    ),
    pytest.param(
        docstring_records_the_decisions,
        "Until it is done, no consumer",
        "Until it is done, any consumer",
        id="doc-no_consumer_verified",
    ),
    pytest.param(
        docstring_records_the_decisions,
        "must equal the core's ``policy`` argument",
        "may differ from the core's ``policy`` argument",
        id="doc-step_policy_compared",
    ),
    pytest.param(
        docstring_records_the_decisions,
        "the original producer again, with the core's policy:",
        "the original producer again, with the file's policy:",
        id="doc-step_core_policy_reduced",
    ),
    pytest.param(
        docstring_records_the_decisions,
        "6. The gate policy is the core's:",
        "6. The gate policy is the Lab's:",
        id="doc-decision_core_policy",
    ),
    pytest.param(
        docstring_records_the_decisions,
        "The Lab never chooses",
        "The Lab chooses",
        id="doc-lab_never_chooses",
    ),
    pytest.param(
        docstring_records_the_decisions,
        "Filled in: Phase 15 (LE12), the study result ingest slice.",
        "Filled in: Phase 15 (LE12), the study result ingest slice, authenticated by running its "
        "producer again.",
        id="doc-old_claim_authenticated",
    ),
    pytest.param(
        docstring_records_the_decisions,
        "the core's own (decision 6). This module:",
        "the core's own (decision 6), nor for anything the gate decides. This module:",
        id="doc-old_claim_gate_decides",
    ),
)


# --- the tests ----------------------------------------------------------------------------------


def _control_id(control: object) -> str:
    return str(getattr(control, "__name__", control))


def test_the_fixture_is_what_the_controls_assume() -> None:
    assert utc_datetime_from_ns(SLOT_NS) == datetime(2026, 1, 4, 1, tzinfo=UTC)
    assert PLAN.trial_count == len(IDS) == len(set(IDS)) == 27
    assert GRID.candidates[13].offsets == (0, 0, 0)
    assert IDS[13] == STATUS_QUO_ID
    assert GRID.candidates[22].offsets == (1, 0, 0)
    assert STRESS3_PLAN.candidate_ids == IDS
    assert STRESS3_PLAN.study_id != PLAN.study_id
    assert STRAY_ID not in IDS
    assert lab_retune_ingest.STUDY_RESULT_BYTES_MAX == BOUND
    assert RESULT.failures == (FAILURE,)
    assert len(RESULT.proposals) >= 2
    assert OTHER_RESULT.result_id != RESULT_ID
    assert OTHER_POLICY != POLICY
    assert FORGED_POLICY != POLICY
    assert FORGED_RESULT.study_id == PLAN.study_id
    assert FORGED_ID not in {RESULT_ID, OTHER_RESULT.result_id}
    assert canonical_bytes(loads_strict(GENUINE)) == GENUINE
    assert len(GENUINE) < BOUND
    payload = _payload()
    assert payload["study_id"] == PLAN.study_id
    assert payload["lineage_id"] == LINEAGE
    assert payload["outcomes"][0]["verdict"] == "REJECTED"
    assert payload["candidates"][13]["is_status_quo"] is True
    assert payload["candidates"][0]["is_status_quo"] is False
    failed_row = payload["candidates"][22]
    assert failed_row["candidate_id"] == FAILED_ID
    assert (failed_row["paired_lcb"], failed_row["cost_multiple"], failed_row["lab"]) == (
        None,
        None,
        None,
    )
    assert payload["objectives"][22] is None
    assert payload["study"] == {
        "candidate_count": 27,
        "cost_multiple": "2",
        "no_edge": False,
        "pbo": "0.1",
    }
    assert payload["policy"] == {
        "min_pbo_candidates": 16,
        "paired_lcb_above": "0",
        "pbo_max": "0.2",
        "stress_multiple": "2",
    }
    assert payload["candidates"][0]["plateau_score"] is not None
    assert payload["proposals"][0]["plateau_score"] is not None


@pytest.mark.parametrize("control", MODULE_CONTROLS, ids=_control_id)
def test_the_control_holds_on_the_real_module(control: ModuleControl) -> None:
    control(lab_retune_ingest)


@pytest.mark.parametrize("control", TEXT_CONTROLS, ids=_control_id)
def test_the_text_control_holds_on_the_real_source(control: TextControl) -> None:
    control(_source())


@pytest.mark.parametrize(("control", "anchor", "replacement"), MODULE_MUTANTS)
def test_the_control_kills_its_mutant(
    monkeypatch: pytest.MonkeyPatch, control: ModuleControl, anchor: str, replacement: str
) -> None:
    control(lab_retune_ingest)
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


_LAST_LINE: Final = "    return rebuilt\n"


def test_an_unchanged_copy_passes_every_control(monkeypatch: pytest.MonkeyPatch) -> None:
    # The executed copy behaves as the real module, so a kill above is the replacement's doing.
    copy = _mutant(monkeypatch, _LAST_LINE, _LAST_LINE)
    assert copy is not lab_retune_ingest
    assert copy.RetuneIngestError is not lab_retune_ingest.RetuneIngestError
    for control in MODULE_CONTROLS:
        control(copy)


def test_a_missing_or_repeated_anchor_is_never_a_kill(monkeypatch: pytest.MonkeyPatch) -> None:
    assert SOURCE.name == "lab_retune_ingest.py"
    assert SOURCE.is_file()
    with pytest.raises(MutantNotAppliedError):
        _mutant(monkeypatch, "no such text in the module", "x")
    with pytest.raises(MutantNotAppliedError):
        _mutant(monkeypatch, "RetuneIngestError", "x")
