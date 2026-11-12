"""BT22a: the Phase 13 exit-key evaluator.

Every expectation is a literal (the key names and their order are spelled out here, not read from
the module), so a dropped, renamed or reordered key, an UNKNOWN treated as PASS, or a ``> 0`` turned
into ``>= 0`` is caught.

The mutation tests at the end recompile ONE real method of the module from its source text with
one textual change (tests/hardening/h2/mutants.py: a missing or ambiguous anchor is
``MutantNotAppliedError``, never a pass) and install it for that test only. Each named check first
passes on the real product, then must fail with an AssertionError on the mutant.
"""

from collections.abc import Callable
from dataclasses import replace
from functools import partial
from typing import Any, Final

import pytest

from tests.hardening.h2.mutants import assert_bites, install
from trader_domain.paper_readiness import ReadinessStatus
from trader_domain.phase13_exit import (
    ExitItemResult,
    ExitKey,
    ExitReason,
    Phase13ExitFacts,
    Phase13ExitVerdict,
    evaluate_exit,
)

PASS: Final = ReadinessStatus.PASS
FAIL: Final = ReadinessStatus.FAIL
UNKNOWN: Final = ReadinessStatus.UNKNOWN

_ORDER: Final = (
    "paper_non_get_requests",
    "shadow_order_creating_requests",
    "paper_to_account_paths",
    "twin_collisions",
    "gap_replay_goldens_green",
    "calibration_labels_present",
    "readiness_computed",
    "void_soak_absent",
)
_COUNT_KEYS: Final = _ORDER[:4]
_BOOL_KEYS: Final = ("gap_replay_goldens_green", "readiness_computed", "void_soak_absent")

_ALL_PASS: Final = Phase13ExitFacts(
    paper_non_get_requests=0,
    shadow_order_creating_requests=0,
    paper_to_account_paths=0,
    twin_collisions=0,
    gap_replay_goldens_green=True,
    readiness_computed=True,
    void_soak_absent=True,
    paper_rows_total=10,
    paper_rows_unlabelled=0,
)
_NONE: Final = Phase13ExitFacts(*([None] * 9))


def _with(field: str, *, value: object) -> Phase13ExitFacts:
    changes: dict[str, Any] = {field: value}
    return replace(_ALL_PASS, **changes)


def _statuses(facts: Phase13ExitFacts) -> dict[str, ReadinessStatus]:
    return {result.key.value: result.status for result in evaluate_exit(facts).items}


def _only(facts: Phase13ExitFacts, key: str) -> tuple[ReadinessStatus, ExitReason]:
    result = next(item for item in evaluate_exit(facts).items if item.key.value == key)
    return result.status, result.reason


def test_fixed_key_order() -> None:
    assert tuple(key.value for key in ExitKey) == _ORDER
    assert tuple(item.key.value for item in evaluate_exit(_ALL_PASS).items) == _ORDER
    assert tuple(item.key.value for item in evaluate_exit(_NONE).items) == _ORDER


def test_all_pass() -> None:
    verdict = evaluate_exit(_ALL_PASS)
    assert verdict.overall is PASS
    assert all(item.status is PASS and item.reason is ExitReason.MET for item in verdict.items)


@pytest.mark.parametrize("key", _COUNT_KEYS)
def test_count_boundary_zero_passes_one_fails(key: str) -> None:
    at_zero = _with(key, value=0)
    at_one = _with(key, value=1)
    assert _only(at_zero, key) == (PASS, ExitReason.MET)
    assert evaluate_exit(at_zero).overall is PASS
    assert _only(at_one, key) == (FAIL, ExitReason.NOT_MET)
    assert evaluate_exit(at_one).overall is FAIL
    assert sum(1 for status in _statuses(at_one).values() if status is not PASS) == 1


@pytest.mark.parametrize("key", _BOOL_KEYS)
def test_bool_keys(key: str) -> None:
    assert _only(_with(key, value=True), key) == (PASS, ExitReason.MET)
    failed = _with(key, value=False)
    assert _only(failed, key) == (FAIL, ExitReason.NOT_MET)
    assert evaluate_exit(failed).overall is FAIL


@pytest.mark.parametrize("key", [*_COUNT_KEYS, *_BOOL_KEYS])
def test_unknown_propagates_and_never_passes(key: str) -> None:
    facts = _with(key, value=None)
    assert _only(facts, key) == (UNKNOWN, ExitReason.NOT_MEASURED)
    assert evaluate_exit(facts).overall is UNKNOWN


def test_fail_wins_over_unknown() -> None:
    facts = replace(_ALL_PASS, twin_collisions=None, paper_to_account_paths=1)
    assert evaluate_exit(facts).overall is FAIL


def test_nothing_measured_is_unknown() -> None:
    verdict = evaluate_exit(_NONE)
    assert verdict.overall is UNKNOWN
    assert all(item.status is UNKNOWN for item in verdict.items)


def test_calibration_label_boundaries() -> None:
    key = "calibration_labels_present"
    assert _only(replace(_ALL_PASS, paper_rows_unlabelled=0), key) == (PASS, ExitReason.MET)
    one = replace(_ALL_PASS, paper_rows_unlabelled=1)
    assert _only(one, key) == (FAIL, ExitReason.NOT_MET)
    assert evaluate_exit(one).overall is FAIL
    # Every row unlabelled.
    assert _only(replace(_ALL_PASS, paper_rows_unlabelled=10), key)[0] is FAIL
    # A measured unlabelled row fails even when the total was not measured.
    assert _only(replace(_ALL_PASS, paper_rows_total=None, paper_rows_unlabelled=1), key)[0] is (
        FAIL
    )
    unknown_total = replace(_ALL_PASS, paper_rows_total=None)
    assert _only(unknown_total, key) == (UNKNOWN, ExitReason.NOT_MEASURED)
    assert evaluate_exit(unknown_total).overall is UNKNOWN
    unknown_rows = replace(_ALL_PASS, paper_rows_unlabelled=None)
    assert _only(unknown_rows, key) == (UNKNOWN, ExitReason.NOT_MEASURED)
    no_rows = replace(_ALL_PASS, paper_rows_total=0)
    assert _only(no_rows, key) == (UNKNOWN, ExitReason.NO_PAPER_ROWS)
    assert evaluate_exit(no_rows).overall is UNKNOWN
    assert _only(replace(_ALL_PASS, paper_rows_total=1), key) == (PASS, ExitReason.MET)


@pytest.mark.parametrize("field", [*_COUNT_KEYS, "paper_rows_total", "paper_rows_unlabelled"])
@pytest.mark.parametrize("value", [True, False, -1, 1.0, "0"])
def test_counts_refuse_bool_negative_and_non_int(field: str, value: object) -> None:
    with pytest.raises(ValueError, match=field):
        _with(field, value=value)


@pytest.mark.parametrize("field", _BOOL_KEYS)
@pytest.mark.parametrize("value", [0, 1, "True"])
def test_flags_refuse_non_bool(field: str, value: object) -> None:
    with pytest.raises(ValueError, match=field):
        _with(field, value=value)


def test_unlabelled_above_total_is_refused() -> None:
    with pytest.raises(ValueError, match="must not exceed"):
        replace(_ALL_PASS, paper_rows_total=1, paper_rows_unlabelled=2)


def test_evaluate_refuses_foreign_and_forged_facts() -> None:
    with pytest.raises(TypeError, match="Phase13ExitFacts"):
        evaluate_exit(object())  # type: ignore[arg-type]
    forged = replace(_ALL_PASS)
    object.__setattr__(forged, "twin_collisions", True)
    with pytest.raises(ValueError, match="twin_collisions"):
        evaluate_exit(forged)


def test_verdict_refuses_dropped_reordered_or_inconsistent_items() -> None:
    items = evaluate_exit(_ALL_PASS).items
    with pytest.raises(ValueError, match="every exit key once"):
        Phase13ExitVerdict(items=items[:-1], overall=PASS)
    with pytest.raises(ValueError, match="every exit key once"):
        Phase13ExitVerdict(items=(items[1], items[0], *items[2:]), overall=PASS)
    with pytest.raises(ValueError, match="overall verdict"):
        Phase13ExitVerdict(items=items, overall=FAIL)
    with pytest.raises(ValueError, match="reason does not belong"):
        ExitItemResult(key=ExitKey.PAPER_NON_GET_REQUESTS, status=PASS, reason=ExitReason.NOT_MET)
    with pytest.raises(ValueError, match="reason does not belong"):
        ExitItemResult(
            key=ExitKey.PAPER_NON_GET_REQUESTS, status=PASS, reason=ExitReason.NOT_MEASURED
        )


# --- typed items (each check runs the product on a concrete input; reused by the mutants) ------

_ITEM: Final[dict[str, Any]] = {
    "key": ExitKey.PAPER_NON_GET_REQUESTS,
    "status": PASS,
    "reason": ExitReason.MET,
}
# Each raw string compares equal to its enum member, so only an exact type check refuses it. The
# reason "MET" with the status "PASS" is a pair the reason rule accepts: the type check alone bites.
_RAW: Final = (
    ("key", "paper_non_get_requests", "key must be an ExitKey"),
    ("status", "PASS", "status must be a ReadinessStatus"),
    ("reason", "MET", "reason must be an ExitReason"),
)
_ALLOWED_PAIRS: Final = (
    (PASS, ExitReason.MET),
    (FAIL, ExitReason.NOT_MET),
    (UNKNOWN, ExitReason.NOT_MEASURED),
    (UNKNOWN, ExitReason.NO_PAPER_ROWS),
)


def _refused(call: Callable[[], object], text: str) -> bool:
    try:
        call()
    except ValueError as caught:
        return text in str(caught)
    return False


def _item(**changes: object) -> ExitItemResult:
    fields: dict[str, Any] = {**_ITEM, **changes}
    return ExitItemResult(**fields)


def _forged(field: str, value: object, *, index: int = 0) -> ExitItemResult:
    """A healthy item (the first by default) with one field changed outside its constructor."""
    forged = replace(evaluate_exit(_ALL_PASS).items[index])
    object.__setattr__(forged, field, value)
    return forged


def check_items_refuse_raw_strings() -> None:
    """A raw string equal to an enum value is refused for the key, the status and the reason."""
    assert _item() == ExitItemResult(**_ITEM)
    for field, raw, text in _RAW:
        assert raw == _ITEM[field]  # equal by value: only the exact type tells them apart
        changes: dict[str, Any] = {field: raw}
        assert _refused(partial(_item, **changes), text), field


def check_item_reason_belongs_to_its_status() -> None:
    for status in ReadinessStatus:
        for reason in ExitReason:
            build = partial(_item, status=status, reason=reason)
            if (status, reason) in _ALLOWED_PAIRS:
                assert build().reason is reason
            else:
                assert _refused(build, "reason does not belong"), (status, reason)


def check_verdict_revalidates_forged_items() -> None:
    """An item forged outside its constructor is refused by the verdict that would carry it."""
    items = evaluate_exit(_ALL_PASS).items
    assert Phase13ExitVerdict(items=items, overall=PASS).overall is PASS
    # An UNKNOWN reason under a PASS status: every status is still PASS, so only the item rule
    # can refuse it.
    unknown_as_pass = _forged("reason", ExitReason.NOT_MEASURED)
    verdict = partial(Phase13ExitVerdict, items=(unknown_as_pass, *items[1:]), overall=PASS)
    assert _refused(verdict, "reason does not belong")
    raw_status = _forged("status", "PASS")
    verdict = partial(Phase13ExitVerdict, items=(raw_status, *items[1:]), overall=PASS)
    assert _refused(verdict, "status must be a ReadinessStatus")
    raw_key = _forged("key", "paper_non_get_requests")
    verdict = partial(Phase13ExitVerdict, items=(raw_key, *items[1:]), overall=PASS)
    assert _refused(verdict, "key must be an ExitKey")
    # A LATER item forged too: the last key, an UNKNOWN reason under PASS. Every status is still
    # PASS, so a verdict that revalidated only its first item would carry it.
    last = _forged("reason", ExitReason.NOT_MEASURED, index=-1)
    assert last.key is ExitKey.VOID_SOAK_ABSENT
    assert last.status is PASS
    verdict = partial(Phase13ExitVerdict, items=(*items[:-1], last), overall=PASS)
    assert _refused(verdict, "reason does not belong")


_CHECKS: Final = (
    check_items_refuse_raw_strings,
    check_item_reason_belongs_to_its_status,
    check_verdict_revalidates_forged_items,
)


@pytest.mark.parametrize("check", _CHECKS, ids=[check.__name__ for check in _CHECKS])
def test_check_holds_on_the_product(check: Callable[[], None]) -> None:
    check()


def test_evaluate_builds_only_typed_items() -> None:
    for facts in (_ALL_PASS, _NONE, replace(_ALL_PASS, twin_collisions=1)):
        for item in evaluate_exit(facts).items:
            assert type(item.key) is ExitKey
            assert type(item.status) is ReadinessStatus
            assert type(item.reason) is ExitReason


# --- mutations ---------------------------------------------------------------------------------

_MUTANTS: Final = [
    pytest.param(
        ExitItemResult,
        "if type(self.key) is not ExitKey:",
        "if False:",
        check_items_refuse_raw_strings,
        id="raw-string-key-accepted",
    ),
    pytest.param(
        ExitItemResult,
        "if type(self.status) is not ReadinessStatus:",
        "if False:",
        check_items_refuse_raw_strings,
        id="raw-string-status-accepted",
    ),
    pytest.param(
        ExitItemResult,
        "if type(self.reason) is not ExitReason:",
        "if False:",
        check_items_refuse_raw_strings,
        id="raw-string-reason-accepted",
    ),
    pytest.param(
        ExitItemResult,
        "if allowed is None or self.reason not in allowed:",
        "if False:",
        check_item_reason_belongs_to_its_status,
        id="foreign-reason-accepted",
    ),
    pytest.param(
        Phase13ExitVerdict,
        "ExitItemResult.__post_init__(result)",
        "continue",
        check_verdict_revalidates_forged_items,
        id="verdict-trusts-forged-items",
    ),
    pytest.param(
        Phase13ExitVerdict,
        "for result in self.items:",
        "for result in self.items[:1]:",
        check_verdict_revalidates_forged_items,
        id="verdict-revalidates-only-its-first-item",
    ),
]


@pytest.mark.parametrize(("owner", "old", "new", "check"), _MUTANTS)
def test_mutant_is_caught(
    monkeypatch: pytest.MonkeyPatch,
    owner: type,
    old: str,
    new: str,
    check: Callable[[], None],
) -> None:
    check()
    install(monkeypatch, owner, "__post_init__", old, new)
    assert_bites(check)
