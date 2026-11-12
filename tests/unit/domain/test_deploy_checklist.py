"""FN35 GO LIVE deployment checklist and drill record model tests.

Every control runs the model on a concrete input and compares the actual output. Each guard has
one source mutant that must turn its control RED (AGENTS lesson 81): the mutant is the real
module source with exact text replacements, imported from a temporary file.

Each mutant row names the exact exception its control raises and that exception's first line:
the control's own assertion message, or the refusal helper's failure that names the refusal
code (AGENTS lesson 46). A single mutant that another guard refuses first keeps that RED as it
is, and a combined row that also removes the other guard proves the control's own assertion
still bites.
"""

import ast
import dataclasses
import importlib.util
import re
import sys
from collections.abc import Callable
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest

from tests.conftest import PROJECT_ROOT
from trader_domain import deploy_checklist
from trader_domain.deploy_checklist import DeployChecklistFacts
from trader_domain.wizard_model import PeerRecreationState

_SOURCE = PROJECT_ROOT / "src" / "trader_domain" / "deploy_checklist.py"
_HASH_A = "a1" * 32
_HASH_B = "b2" * 32
_RELEASE_ITEM = "RELEASE_0_3_IN_EVERY_CONTAINER"
_SCRIPTS_ITEM = "ROUTER_SCRIPTS_AND_TEST_EMAILS"
_EXPORT_ITEM = "OFF_ROUTER_EXPORT_AND_RESTORE_DRILL"
_PAIRED_ITEM = "PAIRED_DEVICES_ONLY_HIS_PHONE"
# trader-vps, trader-brain, trader-sbox and trader-workshop (M§79; P17 AMENDMENT 3)
_CONTAINER_FIELDS = (
    "vps_container_version",
    "brain_container_version",
    "sbox_container_version",
    "workshop_container_version",
)
# every native-bool fact in declaration order, with the one item it blocks when False
_BOOL_ITEMS = (
    ("router_scripts_installed", _SCRIPTS_ITEM),
    ("router_test_email_received", _SCRIPTS_ITEM),
    ("core_test_email_received", _SCRIPTS_ITEM),
    ("tbk1_export_downloaded", _EXPORT_ITEM),
    ("sbox_export_downloaded", _EXPORT_ITEM),
    ("tbk1_restore_drill_passed", _EXPORT_ITEM),
    ("sbox_restore_drill_passed", _EXPORT_ITEM),
    ("rs7_taken", "RS7_TAKEN"),
    ("ntp_synchronized", "NTP_SYNCHRONIZED"),
    ("his_phone_paired", _PAIRED_ITEM),
)

Control = Callable[[ModuleType], None]

# the exact exception a mutant row expects from its control
_ASSERTION = "AssertionError"  # the control's own assertion
_NOT_REFUSED = "Failed"  # pytest.fail in a refusal helper: the call was not refused
_REFUSAL = "ChecklistRefusalError"  # the mutant model's own refusal, raised through the control


class _Text(str):
    """A str subclass: not a native str."""

    __slots__ = ()


class _Count(int):
    """An int subclass: not a native int."""

    __slots__ = ()


def _facts(m: ModuleType, **changes: Any) -> Any:
    values: dict[str, Any] = {
        "vps_container_version": "0.3.0",
        "brain_container_version": "0.3.0",
        "sbox_container_version": "0.3.0",
        "workshop_container_version": "0.3.0",
        "router_scripts_installed": True,
        "router_test_email_received": True,
        "core_test_email_received": True,
        "tbk1_export_downloaded": True,
        "sbox_export_downloaded": True,
        "tbk1_restore_drill_passed": True,
        "sbox_restore_drill_passed": True,
        "peer_recreation": PeerRecreationState.DONE,
        "rs7_taken": True,
        "ntp_synchronized": True,
        "active_release_hash": _HASH_A,
        "approved_release_hash": _HASH_A,
        "his_phone_paired": True,
        "other_paired_devices": 0,
    }
    values.update(changes)
    return m.DeployChecklistFacts(**values)


def _results(m: ModuleType, changes: dict[str, str] | None = None) -> list[Any]:
    outcomes = {drill.value: "PASSED" for drill in m.DRILL_ORDER}
    outcomes.update(changes or {})
    return [
        m.DrillResult(m.DrillCode(drill), m.DrillOutcome(outcome))
        for drill, outcome in outcomes.items()
    ]


def _record(m: ModuleType, changes: dict[str, str] | None = None) -> Any:
    return m.DrillRecord(tuple(_results(m, changes)))


def _missing(m: ModuleType, **changes: Any) -> tuple[str, ...]:
    result = m.evaluate(_facts(m, **changes), _record(m))
    assert result.blocking_drills == (), "an item control: a drill blocks"
    assert (result.verdict is m.ChecklistVerdict.BLOCKED) is bool(result.missing_items), (
        "the verdict disagrees with the missing items"
    )
    return tuple(item.value for item in result.missing_items)


def _label(build: Callable[..., object], kwargs: dict[str, Any]) -> str:
    """The fields a call changes, or else the name of what it calls."""
    return " ".join(kwargs) or str(getattr(build, "__name__", "call"))


def _outcome(build: Callable[..., object], *args: Any, **kwargs: Any) -> Any:
    """The TypeError or ValueError the call raised, or None when it returned."""
    try:
        build(*args, **kwargs)
    except (TypeError, ValueError) as error:
        return error
    return None


def _refused(
    m: ModuleType, code: str, build: Callable[..., object], *args: Any, **kwargs: Any
) -> None:
    """The call is refused with exactly ``code``; a RED names the code and what was changed."""
    label = _label(build, kwargs)
    error = _outcome(build, *args, **kwargs)
    if error is None:
        pytest.fail(f"not refused: {code} {label}")
    assert type(error) is m.ChecklistRefusalError, (
        f"{code} {label}: refused as {type(error).__name__}"
    )
    assert error.code is m.ChecklistRefusalCode(code), f"{code} {label}: refused as {error.code}"
    assert str(error) == code, f"{code} {label}: refusal text"


def _type_refused(build: Callable[..., object], *args: Any, **kwargs: Any) -> None:
    """The call is refused with exactly TypeError; a RED names what was changed or called."""
    label = _label(build, kwargs)
    error = _outcome(build, *args, **kwargs)
    if error is None:
        pytest.fail(f"not refused as a type: {label}")
    assert type(error) is TypeError, f"{label}: refused as {type(error).__name__}, not a type"


# --- controls: checklist items -------------------------------------------------------------


def all_satisfied_is_ready_for_hardening(m: ModuleType) -> None:
    result = m.evaluate(_facts(m), _record(m))
    assert result.verdict is m.ChecklistVerdict.READY_FOR_HARDENING, "every fact holds: not ready"
    assert result.missing_items == (), "every fact holds: an item is missing"
    assert result.blocking_drills == (), "every drill passed: a drill blocks"


def _off_the_line_blocks(m: ModuleType, field: str) -> None:
    for version in ("0.2.9", "0.4.0", "1.3.0"):
        missing = _missing(m, **{field: version})
        assert missing == (_RELEASE_ITEM,), f"{field} {version}: not blocked"


def vps_container_off_the_0_3_line_blocks(m: ModuleType) -> None:
    _off_the_line_blocks(m, "vps_container_version")


def brain_container_off_the_0_3_line_blocks(m: ModuleType) -> None:
    _off_the_line_blocks(m, "brain_container_version")


def sbox_container_off_the_0_3_line_blocks(m: ModuleType) -> None:
    _off_the_line_blocks(m, "sbox_container_version")


def workshop_container_off_the_0_3_line_blocks(m: ModuleType) -> None:
    _off_the_line_blocks(m, "workshop_container_version")


def one_container_on_the_0_3_line_is_not_enough(m: ModuleType) -> None:
    for kept in _CONTAINER_FIELDS:
        others = {field: "0.2.9" for field in _CONTAINER_FIELDS if field != kept}
        assert _missing(m, **others) == (_RELEASE_ITEM,), f"only {kept} on 0.3: not blocked"
    every = dict.fromkeys(_CONTAINER_FIELDS, "0.4.0")
    assert _missing(m, **every) == (_RELEASE_ITEM,), "no container on 0.3: not blocked"


def any_0_3_patch_in_each_container_satisfies(m: ModuleType) -> None:
    patches = dict(zip(_CONTAINER_FIELDS, ("0.3.1", "0.3.12", "0.3.0", "0.3.7"), strict=True))
    assert _missing(m, **patches) == (), "0.3 patch levels: blocked"


def router_scripts_missing_blocks(m: ModuleType) -> None:
    missing = _missing(m, router_scripts_installed=False)
    assert missing == (_SCRIPTS_ITEM,), "router scripts missing: not blocked"


def router_test_email_missing_blocks(m: ModuleType) -> None:
    missing = _missing(m, router_test_email_received=False)
    assert missing == (_SCRIPTS_ITEM,), "router test e-mail missing: not blocked"


def core_test_email_missing_blocks(m: ModuleType) -> None:
    missing = _missing(m, core_test_email_received=False)
    assert missing == (_SCRIPTS_ITEM,), "core test e-mail missing: not blocked"


def tbk1_export_not_downloaded_blocks(m: ModuleType) -> None:
    missing = _missing(m, tbk1_export_downloaded=False)
    assert missing == (_EXPORT_ITEM,), "tbk1 export not downloaded: not blocked"


def sbox_export_not_downloaded_blocks(m: ModuleType) -> None:
    missing = _missing(m, sbox_export_downloaded=False)
    assert missing == (_EXPORT_ITEM,), "sbox export not downloaded: not blocked"
    neither = {"tbk1_export_downloaded": False, "sbox_export_downloaded": False}
    assert _missing(m, **neither) == (_EXPORT_ITEM,), "no export downloaded: not blocked"


def tbk1_restore_drill_not_passed_blocks(m: ModuleType) -> None:
    # the .tbk1 export: sealed to sbox's X25519 key, the daily snapshot (P17 :1554, :1942); its
    # route (trader-vault backup restore, P17 :556) is the NARROW reading of the open :1942 scope
    missing = _missing(m, tbk1_restore_drill_passed=False)
    assert missing == (_EXPORT_ITEM,), "tbk1 restore drill not passed: not blocked"


def sbox_restore_drill_not_passed_blocks(m: ModuleType) -> None:
    # the sbox sealed export: HKDF(tvk1), the vault, sbox.db, journal heads, STATE, the pins, the
    # high-water mark and the consumed ids; restored only through trader-safebox restore plus his
    # act (P17 :1942, si-design :370)
    missing = _missing(m, sbox_restore_drill_passed=False)
    assert missing == (_EXPORT_ITEM,), "sbox restore drill not passed: not blocked"


def each_export_needs_its_own_restore_drill(m: ModuleType) -> None:
    for tbk1, sbox in ((True, False), (False, True), (False, False)):
        restore = {"tbk1_restore_drill_passed": tbk1, "sbox_restore_drill_passed": sbox}
        missing = _missing(m, **restore)
        assert missing == (_EXPORT_ITEM,), f"restore drills tbk1={tbk1} sbox={sbox}: not blocked"
    both = {"tbk1_restore_drill_passed": True, "sbox_restore_drill_passed": True}
    assert _missing(m, **both) == (), "both restore drills passed: blocked"


def rs8_pending_blocks(m: ModuleType) -> None:
    missing = _missing(m, peer_recreation=PeerRecreationState.PENDING)
    assert missing == ("RS8_DONE_OR_DECLINED",), "RS8 pending: not blocked"


def rs8_declined_is_accepted(m: ModuleType) -> None:
    assert _missing(m, peer_recreation=PeerRecreationState.DECLINED) == (), "RS8 declined: blocked"
    assert _missing(m, peer_recreation=PeerRecreationState.DONE) == (), "RS8 done: blocked"


def rs7_not_taken_blocks(m: ModuleType) -> None:
    assert _missing(m, rs7_taken=False) == ("RS7_TAKEN",), "RS7 not taken: not blocked"


def ntp_not_synchronized_blocks(m: ModuleType) -> None:
    missing = _missing(m, ntp_synchronized=False)
    assert missing == ("NTP_SYNCHRONIZED",), "NTP not synchronized: not blocked"


def hash_mismatch_blocks(m: ModuleType) -> None:
    item = ("ACTIVE_HASH_IS_APPROVED",)
    assert _missing(m, approved_release_hash=_HASH_B) == item, "approved hash differs: not blocked"
    assert _missing(m, active_release_hash=_HASH_B) == item, "active hash differs: not blocked"
    equal = {"active_release_hash": _HASH_B, "approved_release_hash": _HASH_B}
    assert _missing(m, **equal) == (), "equal hashes: blocked"


def an_empty_paired_device_table_blocks(m: ModuleType) -> None:
    # si-design :2537 "holds only his phone": his phone present and nothing else
    empty = {"his_phone_paired": False, "other_paired_devices": 0}
    assert _missing(m, **empty) == (_PAIRED_ITEM,), "empty paired-device table: not blocked"


def a_table_without_his_phone_blocks(m: ModuleType) -> None:
    for others in (1, 2, 7):
        table = {"his_phone_paired": False, "other_paired_devices": others}
        missing = _missing(m, **table)
        assert missing == (_PAIRED_ITEM,), f"no phone, others={others}: not blocked"


def another_device_beside_his_phone_blocks(m: ModuleType) -> None:
    # SI28-R, ADV-12 (si-design :2537): a leftover paired test device blocks
    for others in (1, 2, 7):
        missing = _missing(m, other_paired_devices=others)
        assert missing == (_PAIRED_ITEM,), f"his phone, others={others}: not blocked"


def every_missing_item_is_reported_in_plan_order(m: ModuleType) -> None:
    missing = _missing(
        m,
        vps_container_version="0.2.0",
        router_scripts_installed=False,
        sbox_restore_drill_passed=False,
        peer_recreation=PeerRecreationState.PENDING,
        rs7_taken=False,
        ntp_synchronized=False,
        approved_release_hash=_HASH_B,
        other_paired_devices=1,
    )
    # the seven FN35 items in plan order (P17 :1604-1610), then SI28-R's paired-device item
    plan_order = (
        "RELEASE_0_3_IN_EVERY_CONTAINER",
        "ROUTER_SCRIPTS_AND_TEST_EMAILS",
        "OFF_ROUTER_EXPORT_AND_RESTORE_DRILL",
        "RS8_DONE_OR_DECLINED",
        "RS7_TAKEN",
        "NTP_SYNCHRONIZED",
        "ACTIVE_HASH_IS_APPROVED",
        "PAIRED_DEVICES_ONLY_HIS_PHONE",
    )
    assert missing == plan_order, "missing items out of plan order"
    codes = tuple(item.value for item in m.ChecklistItem)
    assert missing == codes, "the item codes are out of plan order"


# --- controls: field validation ------------------------------------------------------------


def short_or_long_hash_is_refused(m: ModuleType) -> None:
    for bad in (_HASH_A[:-1], _HASH_A + "a", ""):
        _refused(m, "HASH_GRAMMAR", _facts, m, active_release_hash=bad)


def uppercase_or_non_hex_hash_is_refused(m: ModuleType) -> None:
    for bad in (_HASH_A.upper(), "A" + _HASH_A[1:], "g" + _HASH_A[1:], " " + _HASH_A[1:]):
        _refused(m, "HASH_GRAMMAR", _facts, m, active_release_hash=bad)


def approved_hash_grammar_is_checked_too(m: ModuleType) -> None:
    _refused(m, "HASH_GRAMMAR", _facts, m, approved_release_hash=_HASH_A.upper())
    _refused(m, "HASH_GRAMMAR", _facts, m, approved_release_hash=_HASH_A[:40])


def hash_must_be_a_native_str(m: ModuleType) -> None:
    for bad in (None, bytes.fromhex(_HASH_A), _Text(_HASH_A), True, 1):
        _type_refused(_facts, m, active_release_hash=bad)
        _type_refused(_facts, m, approved_release_hash=bad)


def version_needs_exactly_three_parts(m: ModuleType) -> None:
    for bad in ("0.3", "0.3.0.1", "03", ""):
        _refused(m, "VERSION_GRAMMAR", _facts, m, vps_container_version=bad)


def version_part_is_never_empty(m: ModuleType) -> None:
    for bad in ("0.3.", ".3.0", "0..0"):
        _refused(m, "VERSION_GRAMMAR", _facts, m, vps_container_version=bad)


def version_part_is_at_most_five_digits(m: ModuleType) -> None:
    _refused(m, "VERSION_GRAMMAR", _facts, m, vps_container_version="0.3.123456")
    assert _missing(m, vps_container_version="0.3.12345") == (), "five digits: blocked"


def version_part_is_ascii_digits_only(m: ModuleType) -> None:
    for bad in ("0.٣.0", "0.3.x", "0.3.0 ", "0.3.-1", "0.3.1rc1", "v0.3.0"):
        _refused(m, "VERSION_GRAMMAR", _facts, m, vps_container_version=bad)


def version_part_has_no_leading_zero(m: ModuleType) -> None:
    for bad in ("0.03.0", "00.3.0", "0.3.01"):
        _refused(m, "VERSION_GRAMMAR", _facts, m, vps_container_version=bad)


def every_container_version_grammar_is_checked(m: ModuleType) -> None:
    for field in _CONTAINER_FIELDS:
        _refused(m, "VERSION_GRAMMAR", _facts, m, **{field: "0.3"})


def version_must_be_a_native_str(m: ModuleType) -> None:
    for bad in (None, 3, 0.3, (0, 3, 0), b"0.3.0", _Text("0.3.0"), True):
        for field in _CONTAINER_FIELDS:
            _type_refused(_facts, m, **{field: bad})


def every_bool_fact_must_be_a_native_bool(m: ModuleType) -> None:
    names = [
        field.name for field in dataclasses.fields(m.DeployChecklistFacts) if field.type is bool
    ]
    assert len(names) == 10, "bool fact count"
    assert tuple(names) == tuple(field for field, _ in _BOOL_ITEMS), "bool facts out of order"
    for name in names:
        # 1 and 0 are ints, not bools; True is accepted only as the native bool itself
        for bad in (1, 0, None, "True", 1.0):
            _type_refused(_facts, m, **{name: bad})
        assert getattr(_facts(m, **{name: True}), name) is True, f"{name}: True not kept"


def other_paired_devices_must_be_a_native_int(m: ModuleType) -> None:
    # a bool is an int subclass and is refused like every other non-native int
    for bad in (True, False, 1.0, "0", None, _Count(0)):
        _type_refused(_facts, m, other_paired_devices=bad)
    kept = _facts(m, other_paired_devices=3).other_paired_devices
    assert kept == 3, "a native int count is not kept"


def a_negative_device_count_is_refused(m: ModuleType) -> None:
    for bad in (-1, -2, -100):
        _refused(m, "PAIRED_DEVICE_COUNT", _facts, m, other_paired_devices=bad)


def peer_recreation_must_be_the_wizard_enum(m: ModuleType) -> None:
    for bad in ("DONE", "DECLINED", None, True):
        _type_refused(_facts, m, peer_recreation=bad)


def every_fact_is_a_required_keyword(m: ModuleType) -> None:
    fields = dataclasses.fields(m.DeployChecklistFacts)
    names = [field.name for field in fields]
    assert len(fields) == 18, "fact count"
    containers = [field.name for field in fields if field.type is str][:4]
    assert containers == list(_CONTAINER_FIELDS), "container facts"
    # item 8 is two facts; the round-4 single bool is gone
    assert names[-2:] == ["his_phone_paired", "other_paired_devices"], "paired-device facts"
    assert "paired_devices_only_his_phone" not in names, "the round-4 paired-device bool is back"
    for field in fields:
        assert field.default is dataclasses.MISSING, f"{field.name}: has a default"
        assert field.default_factory is dataclasses.MISSING, f"{field.name}: has a factory"
        assert field.kw_only, f"{field.name}: not keyword-only"
    _type_refused(m.DeployChecklistFacts)


# --- controls: drills ----------------------------------------------------------------------


def a_failed_drill_blocks_with_its_code(m: ModuleType) -> None:
    for drill in m.DRILL_ORDER:
        result = m.evaluate(_facts(m), _record(m, {drill.value: "FAILED"}))
        assert result.verdict is m.ChecklistVerdict.BLOCKED, f"{drill.value} failed: not blocked"
        assert result.missing_items == (), f"{drill.value} failed: an item is missing"
        blockers = [(r.drill.value, r.outcome.value) for r in result.blocking_drills]
        assert blockers == [(drill.value, "FAILED")], f"{drill.value} failed: wrong blockers"


def a_drill_not_run_blocks_with_its_code(m: ModuleType) -> None:
    for drill in m.DRILL_ORDER:
        result = m.evaluate(_facts(m), _record(m, {drill.value: "NOT_RUN"}))
        assert result.verdict is m.ChecklistVerdict.BLOCKED, f"{drill.value} not run: not blocked"
        blockers = [(r.drill.value, r.outcome.value) for r in result.blocking_drills]
        assert blockers == [(drill.value, "NOT_RUN")], f"{drill.value} not run: wrong blockers"


def blocking_drills_come_in_fixed_order_whatever_the_record_order(m: ModuleType) -> None:
    results = _results(m, {"D6": "FAILED", "DR-1": "NOT_RUN", "D1": "FAILED"})
    result = m.evaluate(_facts(m), m.DrillRecord(tuple(reversed(results))))
    blockers = [(r.drill.value, r.outcome.value) for r in result.blocking_drills]
    expected = [("DR-1", "NOT_RUN"), ("D1", "FAILED"), ("D6", "FAILED")]
    assert blockers == expected, "blockers out of drill order"


def drill_codes_are_exactly_dr1_to_dr8_and_d1_to_d6(m: ModuleType) -> None:
    expected = [f"DR-{n}" for n in range(1, 9)] + [f"D{n}" for n in range(1, 7)]
    assert [drill.value for drill in m.DRILL_ORDER] == expected, "the drill order changed"
    assert [drill.value for drill in m.DrillCode] == expected, "the drill codes changed"
    outcomes = [outcome.value for outcome in m.DrillOutcome]
    assert outcomes == ["NOT_RUN", "PASSED", "FAILED"], "the drill outcomes changed"


def a_duplicate_drill_is_refused(m: ModuleType) -> None:
    results = _results(m)
    _refused(m, "DRILL_DUPLICATE", m.DrillRecord, (*results, results[0]))
    conflicting = m.DrillResult(m.DrillCode.D4, m.DrillOutcome.FAILED)
    _refused(m, "DRILL_DUPLICATE", m.DrillRecord, (*results, conflicting))


def a_missing_drill_is_refused(m: ModuleType) -> None:
    results = _results(m)
    for index in range(len(results)):
        partial = tuple(results[:index] + results[index + 1 :])
        _refused(m, "DRILL_MISSING", m.DrillRecord, partial)
    _refused(m, "DRILL_MISSING", m.DrillRecord, ())


def drill_record_must_be_a_native_tuple(m: ModuleType) -> None:
    _type_refused(m.DrillRecord, _results(m))
    _type_refused(m.DrillRecord, None)


def drill_record_holds_only_drill_results(m: ModuleType) -> None:
    results = _results(m)
    fake = SimpleNamespace(drill=results[0].drill, outcome=results[0].outcome)
    _type_refused(m.DrillRecord, (fake, *results[1:]))
    _type_refused(m.DrillRecord, (("DR-1", "PASSED"), *results[1:]))


def drill_code_must_be_the_enum(m: ModuleType) -> None:
    for bad in ("DR-1", 1, None):
        _type_refused(m.DrillResult, bad, m.DrillOutcome.PASSED)


def drill_outcome_must_be_the_enum(m: ModuleType) -> None:
    for bad in ("PASSED", True, 1, None):
        _type_refused(m.DrillResult, m.DrillCode.DR_1, bad)


def outcome_lookup_needs_the_enum(m: ModuleType) -> None:
    record = _record(m, {"DR-7": "FAILED"})
    assert record.outcome_of(m.DrillCode.DR_7) is m.DrillOutcome.FAILED, "DR-7 outcome"
    assert record.outcome_of(m.DrillCode.DR_8) is m.DrillOutcome.PASSED, "DR-8 outcome"
    _type_refused(record.outcome_of, "DR-7")


# --- controls: evaluate and its result -----------------------------------------------------


def evaluate_needs_real_facts(m: ModuleType) -> None:
    real = _facts(m)
    fake = SimpleNamespace(
        **{field.name: getattr(real, field.name) for field in dataclasses.fields(real)}
    )
    _type_refused(m.evaluate, fake, _record(m))


def evaluate_needs_a_real_drill_record(m: ModuleType) -> None:
    fake = SimpleNamespace(blocking=lambda: ())
    _type_refused(m.evaluate, _facts(m), fake)


def a_ready_result_cannot_carry_a_blocker(m: ModuleType) -> None:
    ready = m.ChecklistVerdict.READY_FOR_HARDENING
    failed = m.DrillResult(m.DrillCode.D2, m.DrillOutcome.FAILED)
    _refused(
        m,
        "RESULT_INCONSISTENT",
        m.DeployChecklistResult,
        ready,
        (m.ChecklistItem.RS7_TAKEN,),
        (),
    )
    _refused(m, "RESULT_INCONSISTENT", m.DeployChecklistResult, ready, (), (failed,))
    _refused(
        m,
        "RESULT_INCONSISTENT",
        m.DeployChecklistResult,
        m.ChecklistVerdict.BLOCKED,
        (),
        (),
    )


def a_passed_drill_is_never_a_blocker(m: ModuleType) -> None:
    passed = m.DrillResult(m.DrillCode.D2, m.DrillOutcome.PASSED)
    _refused(
        m,
        "RESULT_INCONSISTENT",
        m.DeployChecklistResult,
        m.ChecklistVerdict.BLOCKED,
        (),
        (passed,),
    )


def a_result_refuses_a_repeated_missing_item(m: ModuleType) -> None:
    blocked = m.ChecklistVerdict.BLOCKED
    rs7 = m.ChecklistItem.RS7_TAKEN
    _refused(m, "RESULT_INCONSISTENT", m.DeployChecklistResult, blocked, (rs7, rs7), ())
    twice = tuple(item for item in m.CHECKLIST_ORDER for _ in range(2))
    _refused(m, "RESULT_INCONSISTENT", m.DeployChecklistResult, blocked, twice, ())
    once = m.DeployChecklistResult(blocked, m.CHECKLIST_ORDER, ())
    assert once.missing_items == m.CHECKLIST_ORDER, "every item once in plan order: refused"


def a_result_refuses_missing_items_out_of_plan_order(m: ModuleType) -> None:
    blocked = m.ChecklistVerdict.BLOCKED
    swapped = (m.ChecklistItem.NTP_SYNCHRONIZED, m.ChecklistItem.RS7_TAKEN)
    _refused(m, "RESULT_INCONSISTENT", m.DeployChecklistResult, blocked, swapped, ())
    backwards = tuple(reversed(m.CHECKLIST_ORDER))
    _refused(m, "RESULT_INCONSISTENT", m.DeployChecklistResult, blocked, backwards, ())


def a_result_refuses_a_repeated_blocking_drill(m: ModuleType) -> None:
    blocked = m.ChecklistVerdict.BLOCKED
    failed = m.DrillResult(m.DrillCode.D2, m.DrillOutcome.FAILED)
    not_run = m.DrillResult(m.DrillCode.D2, m.DrillOutcome.NOT_RUN)
    _refused(m, "RESULT_INCONSISTENT", m.DeployChecklistResult, blocked, (), (failed, failed))
    _refused(m, "RESULT_INCONSISTENT", m.DeployChecklistResult, blocked, (), (failed, not_run))


def a_result_refuses_blocking_drills_out_of_drill_order(m: ModuleType) -> None:
    blocked = m.ChecklistVerdict.BLOCKED
    late = m.DrillResult(m.DrillCode.D1, m.DrillOutcome.FAILED)
    early = m.DrillResult(m.DrillCode.DR_1, m.DrillOutcome.NOT_RUN)
    _refused(m, "RESULT_INCONSISTENT", m.DeployChecklistResult, blocked, (), (late, early))
    in_order = m.DeployChecklistResult(blocked, (), (early, late))
    assert in_order.blocking_drills == (early, late), "blockers in drill order: refused"


def result_fields_are_native_typed(m: ModuleType) -> None:
    blocked = m.ChecklistVerdict.BLOCKED
    item = m.ChecklistItem.RS7_TAKEN
    _type_refused(m.DeployChecklistResult, "BLOCKED", (item,), ())
    _type_refused(m.DeployChecklistResult, blocked, [item], ())
    _type_refused(m.DeployChecklistResult, blocked, ("RS7_TAKEN",), ())
    _type_refused(m.DeployChecklistResult, blocked, (item,), [])
    # a blocker that only looks like a DrillResult: without the type check nothing refuses it
    fake = SimpleNamespace(drill=m.DrillCode.D1, outcome=m.DrillOutcome.FAILED)
    _type_refused(m.DeployChecklistResult, blocked, (item,), (fake,))
    _type_refused(m.DeployChecklistResult, blocked, (item,), (("D1", "FAILED"),))


def verdict_never_exceeds_ready_for_hardening(m: ModuleType) -> None:
    verdicts = [verdict.value for verdict in m.ChecklistVerdict]
    assert verdicts == ["BLOCKED", "READY_FOR_HARDENING"], "a verdict beyond READY_FOR_HARDENING"
    names = {name.upper() for name in vars(m) if not name.startswith("_")}
    for enum in (m.ChecklistVerdict, m.ChecklistItem, m.ChecklistRefusalCode):
        names.update(member.value for member in enum)
    names.update(field.name.upper() for field in dataclasses.fields(m.DeployChecklistFacts))
    # the round-4 and round-5 names are scanned too: the items, their facts and the refusal
    assert {
        "PAIRED_DEVICES_ONLY_HIS_PHONE",
        "TBK1_RESTORE_DRILL_PASSED",
        "SBOX_RESTORE_DRILL_PASSED",
        "HIS_PHONE_PAIRED",
        "OTHER_PAIRED_DEVICES",
        "PAIRED_DEVICE_COUNT",
    } <= names, "a name is not scanned"
    assert "RESTORE_DRILL_PASSED" not in names, "the round-3 single restore drill fact is back"
    assert not any(
        banned in name
        for name in names
        for banned in ("LIVE", "APPROV", "AUTHORI", "SECRET", "PASSWORD", "TOKEN", "CREDENTIAL")
        if name not in {"APPROVED_RELEASE_HASH", "ACTIVE_HASH_IS_APPROVED"}
    ), "a name speaks of LIVE, approval, authority or a secret"


_CONTROLS: tuple[Control, ...] = (
    all_satisfied_is_ready_for_hardening,
    vps_container_off_the_0_3_line_blocks,
    brain_container_off_the_0_3_line_blocks,
    sbox_container_off_the_0_3_line_blocks,
    workshop_container_off_the_0_3_line_blocks,
    one_container_on_the_0_3_line_is_not_enough,
    any_0_3_patch_in_each_container_satisfies,
    router_scripts_missing_blocks,
    router_test_email_missing_blocks,
    core_test_email_missing_blocks,
    tbk1_export_not_downloaded_blocks,
    sbox_export_not_downloaded_blocks,
    tbk1_restore_drill_not_passed_blocks,
    sbox_restore_drill_not_passed_blocks,
    each_export_needs_its_own_restore_drill,
    rs8_pending_blocks,
    rs8_declined_is_accepted,
    rs7_not_taken_blocks,
    ntp_not_synchronized_blocks,
    hash_mismatch_blocks,
    an_empty_paired_device_table_blocks,
    a_table_without_his_phone_blocks,
    another_device_beside_his_phone_blocks,
    every_missing_item_is_reported_in_plan_order,
    short_or_long_hash_is_refused,
    uppercase_or_non_hex_hash_is_refused,
    approved_hash_grammar_is_checked_too,
    hash_must_be_a_native_str,
    version_needs_exactly_three_parts,
    version_part_is_never_empty,
    version_part_is_at_most_five_digits,
    version_part_is_ascii_digits_only,
    version_part_has_no_leading_zero,
    every_container_version_grammar_is_checked,
    version_must_be_a_native_str,
    every_bool_fact_must_be_a_native_bool,
    other_paired_devices_must_be_a_native_int,
    a_negative_device_count_is_refused,
    peer_recreation_must_be_the_wizard_enum,
    every_fact_is_a_required_keyword,
    a_failed_drill_blocks_with_its_code,
    a_drill_not_run_blocks_with_its_code,
    blocking_drills_come_in_fixed_order_whatever_the_record_order,
    drill_codes_are_exactly_dr1_to_dr8_and_d1_to_d6,
    a_duplicate_drill_is_refused,
    a_missing_drill_is_refused,
    drill_record_must_be_a_native_tuple,
    drill_record_holds_only_drill_results,
    drill_code_must_be_the_enum,
    drill_outcome_must_be_the_enum,
    outcome_lookup_needs_the_enum,
    evaluate_needs_real_facts,
    evaluate_needs_a_real_drill_record,
    a_ready_result_cannot_carry_a_blocker,
    a_passed_drill_is_never_a_blocker,
    a_result_refuses_a_repeated_missing_item,
    a_result_refuses_missing_items_out_of_plan_order,
    a_result_refuses_a_repeated_blocking_drill,
    a_result_refuses_blocking_drills_out_of_drill_order,
    result_fields_are_native_typed,
    verdict_never_exceeds_ready_for_hardening,
)

_NATIVE_STR = (
    'if type(value) is not str:\n        raise TypeError(f"{what} must be a native str")\n'
)
_LOOSE_STR = (
    'if not isinstance(value, str):\n        raise TypeError(f"{what} must be a native str")\n'
)
_HASH_LINE = "    ChecklistItem.ACTIVE_HASH_IS_APPROVED,\n"
_PAIRED_LINE = "    ChecklistItem.PAIRED_DEVICES_ONLY_HIS_PHONE,\n"
_HASH_THEN_PAIRED = _HASH_LINE + _PAIRED_LINE
_PAIRED_THEN_HASH = _PAIRED_LINE + _HASH_LINE
_PAIRED_CHECK = "return facts.his_phone_paired and facts.other_paired_devices == 0\n"
_DEVICE_COUNT_CALL = "        _device_count(self.other_paired_devices)\n"
_MISSING_ORDER_GUARD = "if not _once_each_in_order(self.missing_items, CHECKLIST_ORDER):"
_DRILL_ORDER_GUARD = "if not _once_each_in_order(blocking_codes, DRILL_ORDER):"
_ONCE_IN_ORDER = "return positions == sorted(set(positions))"
_CLEAR_GUARD = "if clear is not (self.verdict is ChecklistVerdict.READY_FOR_HARDENING):"
_PLAN_ORDER_EVALUATED = "for item in CHECKLIST_ORDER if not"
_DRILL_ORDER_BLOCKING = "for drill in DRILL_ORDER\n"
_VERDICT_FROM_BOTH = "ChecklistVerdict.BLOCKED if missing or blocking else"
_RESULT_NOT_REFUSED = "not refused: RESULT_INCONSISTENT DeployChecklistResult"
_RESULT_NOT_TYPED = "not refused as a type: DeployChecklistResult"
_VERSION_NOT_REFUSED = "not refused: VERSION_GRAMMAR vps_container_version"
_HASH_NOT_REFUSED = "not refused: HASH_GRAMMAR active_release_hash"

# (exact source text, its replacement, the control that must turn RED, the exact RED type,
# the RED's first line)
_MUTANTS: tuple[tuple[str, str, Control, str, str], ...] = (
    (
        "RELEASE_LINE: Final = (0, 3)",
        "RELEASE_LINE: Final = (0, 2)",
        all_satisfied_is_ready_for_hardening,
        _ASSERTION,
        "every fact holds: not ready",
    ),
    (
        ")[:2] == RELEASE_LINE",
        ")[:1] == RELEASE_LINE[:1]",
        vps_container_off_the_0_3_line_blocks,
        _ASSERTION,
        "vps_container_version 0.2.9: not blocked",
    ),
    # each container's version is left out of the 0.3 line check (its grammar check stays)
    (
        "        facts.vps_container_version,\n",
        "",
        vps_container_off_the_0_3_line_blocks,
        _ASSERTION,
        "vps_container_version 0.2.9: not blocked",
    ),
    (
        "        facts.brain_container_version,\n",
        "",
        brain_container_off_the_0_3_line_blocks,
        _ASSERTION,
        "brain_container_version 0.2.9: not blocked",
    ),
    (
        "        facts.sbox_container_version,\n",
        "",
        sbox_container_off_the_0_3_line_blocks,
        _ASSERTION,
        "sbox_container_version 0.2.9: not blocked",
    ),
    (
        "        facts.workshop_container_version,\n",
        "",
        workshop_container_off_the_0_3_line_blocks,
        _ASSERTION,
        "workshop_container_version 0.2.9: not blocked",
    ),
    (
        "return all(_on_release_line(version)",
        "return any(_on_release_line(version)",
        one_container_on_the_0_3_line_is_not_enough,
        _ASSERTION,
        "only vps_container_version on 0.3: not blocked",
    ),
    (
        ")[:2] == RELEASE_LINE",
        ") == (*RELEASE_LINE, 0)",
        any_0_3_patch_in_each_container_satisfies,
        _ASSERTION,
        "0.3 patch levels: blocked",
    ),
    (
        "        facts.router_scripts_installed\n",
        "        True\n",
        router_scripts_missing_blocks,
        _ASSERTION,
        "router scripts missing: not blocked",
    ),
    (
        "and facts.router_test_email_received\n",
        "and True\n",
        router_test_email_missing_blocks,
        _ASSERTION,
        "router test e-mail missing: not blocked",
    ),
    (
        "and facts.core_test_email_received\n",
        "and True\n",
        core_test_email_missing_blocks,
        _ASSERTION,
        "core test e-mail missing: not blocked",
    ),
    (
        "        facts.tbk1_export_downloaded\n",
        "        True\n",
        tbk1_export_not_downloaded_blocks,
        _ASSERTION,
        "tbk1 export not downloaded: not blocked",
    ),
    (
        "and facts.sbox_export_downloaded\n",
        "and True\n",
        sbox_export_not_downloaded_blocks,
        _ASSERTION,
        "sbox export not downloaded: not blocked",
    ),
    (
        "and facts.tbk1_restore_drill_passed\n",
        "and True\n",
        tbk1_restore_drill_not_passed_blocks,
        _ASSERTION,
        "tbk1 restore drill not passed: not blocked",
    ),
    (
        "and facts.sbox_restore_drill_passed\n",
        "and True\n",
        sbox_restore_drill_not_passed_blocks,
        _ASSERTION,
        "sbox restore drill not passed: not blocked",
    ),
    # both restore drills -> either one of them
    (
        "and facts.tbk1_restore_drill_passed\n        and facts.sbox_restore_drill_passed\n",
        "and (facts.tbk1_restore_drill_passed\n        or facts.sbox_restore_drill_passed)\n",
        each_export_needs_its_own_restore_drill,
        _ASSERTION,
        "restore drills tbk1=True sbox=False: not blocked",
    ),
    (
        "is not PeerRecreationState.PENDING",
        "is not None",
        rs8_pending_blocks,
        _ASSERTION,
        "RS8 pending: not blocked",
    ),
    (
        "is not PeerRecreationState.PENDING",
        "is PeerRecreationState.DONE",
        rs8_declined_is_accepted,
        _ASSERTION,
        "RS8 declined: blocked",
    ),
    (
        "return facts.rs7_taken\n",
        "return True\n",
        rs7_not_taken_blocks,
        _ASSERTION,
        "RS7 not taken: not blocked",
    ),
    (
        "return facts.ntp_synchronized\n",
        "return True\n",
        ntp_not_synchronized_blocks,
        _ASSERTION,
        "NTP not synchronized: not blocked",
    ),
    (
        "facts.active_release_hash == facts.approved_release_hash",
        "facts.active_release_hash == facts.active_release_hash",
        hash_mismatch_blocks,
        _ASSERTION,
        "approved hash differs: not blocked",
    ),
    # item 8 always holds
    (
        _PAIRED_CHECK,
        "return True\n",
        an_empty_paired_device_table_blocks,
        _ASSERTION,
        "empty paired-device table: not blocked",
    ),
    # the reading "no device other than his phone": an empty table passes
    (
        _PAIRED_CHECK,
        "return facts.other_paired_devices == 0\n",
        an_empty_paired_device_table_blocks,
        _ASSERTION,
        "empty paired-device table: not blocked",
    ),
    # the reading "exactly one paired device", whichever device it is
    (
        _PAIRED_CHECK,
        "return facts.his_phone_paired + facts.other_paired_devices == 1\n",
        a_table_without_his_phone_blocks,
        _ASSERTION,
        "no phone, others=1: not blocked",
    ),
    # the count of other devices is ignored
    (
        "and facts.other_paired_devices == 0\n",
        "and facts.other_paired_devices >= 0\n",
        another_device_beside_his_phone_blocks,
        _ASSERTION,
        "his phone, others=1: not blocked",
    ),
    # evaluate reports the items backwards: the result guard refuses it first (combined row
    # below proves the control's own assertion)
    (
        _PLAN_ORDER_EVALUATED,
        "for item in reversed(CHECKLIST_ORDER) if not",
        every_missing_item_is_reported_in_plan_order,
        _REFUSAL,
        "RESULT_INCONSISTENT",
    ),
    # the paired-device item moved in front of the last FN35 item
    (
        _HASH_THEN_PAIRED,
        _PAIRED_THEN_HASH,
        every_missing_item_is_reported_in_plan_order,
        _ASSERTION,
        "missing items out of plan order",
    ),
    (
        "len(value) != HASH_HEX_LENGTH or",
        "False or",
        short_or_long_hash_is_refused,
        _NOT_REFUSED,
        _HASH_NOT_REFUSED,
    ),
    (
        'frozenset("0123456789abcdef")',
        'frozenset("0123456789abcdefABCDEF")',
        uppercase_or_non_hex_hash_is_refused,
        _NOT_REFUSED,
        _HASH_NOT_REFUSED,
    ),
    (
        "or any(char not in _HEX for char in value)",
        "or False",
        uppercase_or_non_hex_hash_is_refused,
        _NOT_REFUSED,
        _HASH_NOT_REFUSED,
    ),
    (
        "for name in _HASH_FIELDS:",
        "for name in _HASH_FIELDS[:1]:",
        approved_hash_grammar_is_checked_too,
        _NOT_REFUSED,
        "not refused: HASH_GRAMMAR approved_release_hash",
    ),
    (
        _NATIVE_STR + "    if len(value)",
        _LOOSE_STR + "    if len(value)",
        hash_must_be_a_native_str,
        _NOT_REFUSED,
        "not refused as a type: active_release_hash",
    ),
    (
        "if len(parts) != _VERSION_PARTS or",
        "if len(parts) < _VERSION_PARTS or",
        version_needs_exactly_three_parts,
        _NOT_REFUSED,
        _VERSION_NOT_REFUSED,
    ),
    # an empty part passes the part check and reaches int(""): a ValueError, not the refusal
    (
        "if not 0 < len(text) <=",
        "if not -1 < len(text) <=",
        version_part_is_never_empty,
        _ASSERTION,
        "VERSION_GRAMMAR vps_container_version: refused as ValueError",
    ),
    (
        "_VERSION_PART_MAX_DIGITS: Final = 5",
        "_VERSION_PART_MAX_DIGITS: Final = 6",
        version_part_is_at_most_five_digits,
        _NOT_REFUSED,
        _VERSION_NOT_REFUSED,
    ),
    (
        "if any(char not in _DIGITS for char in text):",
        "if not text.isdigit():",
        version_part_is_ascii_digits_only,
        _NOT_REFUSED,
        _VERSION_NOT_REFUSED,
    ),
    (
        'return text == "0" or not text.startswith("0")',
        "return True",
        version_part_has_no_leading_zero,
        _NOT_REFUSED,
        _VERSION_NOT_REFUSED,
    ),
    (
        "for name in _VERSION_FIELDS:",
        "for name in _VERSION_FIELDS[:1]:",
        every_container_version_grammar_is_checked,
        _NOT_REFUSED,
        "not refused: VERSION_GRAMMAR brain_container_version",
    ),
    (
        '    "sbox_container_version",\n',
        "",
        every_container_version_grammar_is_checked,
        _NOT_REFUSED,
        "not refused: VERSION_GRAMMAR sbox_container_version",
    ),
    (
        '    "workshop_container_version",\n',
        "",
        every_container_version_grammar_is_checked,
        _NOT_REFUSED,
        "not refused: VERSION_GRAMMAR workshop_container_version",
    ),
    (
        _NATIVE_STR + "    parts =",
        _LOOSE_STR + "    parts =",
        version_must_be_a_native_str,
        _NOT_REFUSED,
        "not refused as a type: vps_container_version",
    ),
    (
        "if type(getattr(self, name)) is not bool:",
        "if not isinstance(getattr(self, name), (bool, int)):",
        every_bool_fact_must_be_a_native_bool,
        _NOT_REFUSED,
        "not refused as a type: router_scripts_installed",
    ),
    # each bool fact of item 3 and item 8 is left out of the native-bool check
    (
        '    "tbk1_export_downloaded",\n',
        "",
        every_bool_fact_must_be_a_native_bool,
        _NOT_REFUSED,
        "not refused as a type: tbk1_export_downloaded",
    ),
    (
        '    "sbox_export_downloaded",\n',
        "",
        every_bool_fact_must_be_a_native_bool,
        _NOT_REFUSED,
        "not refused as a type: sbox_export_downloaded",
    ),
    (
        '    "tbk1_restore_drill_passed",\n',
        "",
        every_bool_fact_must_be_a_native_bool,
        _NOT_REFUSED,
        "not refused as a type: tbk1_restore_drill_passed",
    ),
    (
        '    "sbox_restore_drill_passed",\n',
        "",
        every_bool_fact_must_be_a_native_bool,
        _NOT_REFUSED,
        "not refused as a type: sbox_restore_drill_passed",
    ),
    (
        '    "his_phone_paired",\n',
        "",
        every_bool_fact_must_be_a_native_bool,
        _NOT_REFUSED,
        "not refused as a type: his_phone_paired",
    ),
    (
        "if type(value) is not int:",
        "if not isinstance(value, int):",
        other_paired_devices_must_be_a_native_int,
        _NOT_REFUSED,
        "not refused as a type: other_paired_devices",
    ),
    (
        _DEVICE_COUNT_CALL,
        "",
        other_paired_devices_must_be_a_native_int,
        _NOT_REFUSED,
        "not refused as a type: other_paired_devices",
    ),
    (
        "if value < 0:",
        "if value < -1:",
        a_negative_device_count_is_refused,
        _NOT_REFUSED,
        "not refused: PAIRED_DEVICE_COUNT other_paired_devices",
    ),
    (
        _DEVICE_COUNT_CALL,
        "",
        a_negative_device_count_is_refused,
        _NOT_REFUSED,
        "not refused: PAIRED_DEVICE_COUNT other_paired_devices",
    ),
    (
        "if type(self.peer_recreation) is not PeerRecreationState:",
        "if False:",
        peer_recreation_must_be_the_wizard_enum,
        _NOT_REFUSED,
        "not refused as a type: peer_recreation",
    ),
    (
        "frozen=True, slots=True, kw_only=True",
        "frozen=True, slots=True",
        every_fact_is_a_required_keyword,
        _ASSERTION,
        "vps_container_version: not keyword-only",
    ),
    (
        "is not DrillOutcome.PASSED\n",
        "is DrillOutcome.NOT_RUN\n",
        a_failed_drill_blocks_with_its_code,
        _ASSERTION,
        "DR-1 failed: not blocked",
    ),
    (
        "is not DrillOutcome.PASSED\n",
        "is DrillOutcome.FAILED\n",
        a_drill_not_run_blocks_with_its_code,
        _ASSERTION,
        "DR-1 not run: not blocked",
    ),
    # the verdict ignores the blocking drills: the result guard refuses it first (combined row
    # below proves the control's own assertion)
    (
        _VERDICT_FROM_BOTH,
        "ChecklistVerdict.BLOCKED if missing else",
        a_failed_drill_blocks_with_its_code,
        _REFUSAL,
        "RESULT_INCONSISTENT",
    ),
    # the blocking drills come backwards: the result guard refuses it first (combined row
    # below proves the control's own assertion)
    (
        _DRILL_ORDER_BLOCKING,
        "for drill in reversed(DRILL_ORDER)\n",
        blocking_drills_come_in_fixed_order_whatever_the_record_order,
        _REFUSAL,
        "RESULT_INCONSISTENT",
    ),
    (
        '    D6 = "D6"\n',
        '    D6 = "D6"\n    D7 = "D7"\n',
        drill_codes_are_exactly_dr1_to_dr8_and_d1_to_d6,
        _ASSERTION,
        "the drill codes changed",
    ),
    (
        "if len(set(drills)) != len(drills):",
        "if False:",
        a_duplicate_drill_is_refused,
        _NOT_REFUSED,
        "not refused: DRILL_DUPLICATE DrillRecord",
    ),
    (
        "if set(drills) != set(DRILL_ORDER):",
        "if not drills:",
        a_missing_drill_is_refused,
        _NOT_REFUSED,
        "not refused: DRILL_MISSING DrillRecord",
    ),
    (
        "if type(self.results) is not tuple:",
        "if self.results is None:",
        drill_record_must_be_a_native_tuple,
        _NOT_REFUSED,
        "not refused as a type: DrillRecord",
    ),
    (
        "if any(type(result) is not DrillResult for result in self.results):",
        "if any(not hasattr(result, 'drill') for result in self.results):",
        drill_record_holds_only_drill_results,
        _NOT_REFUSED,
        "not refused as a type: DrillRecord",
    ),
    (
        "if type(self.drill) is not DrillCode:",
        "if False:",
        drill_code_must_be_the_enum,
        _NOT_REFUSED,
        "not refused as a type: DrillResult",
    ),
    (
        "if type(self.outcome) is not DrillOutcome:",
        "if False:",
        drill_outcome_must_be_the_enum,
        _NOT_REFUSED,
        "not refused as a type: DrillResult",
    ),
    # outcome_of compares by equality, so without its type check a str code is looked up
    (
        "if type(drill) is not DrillCode:",
        "if False:",
        outcome_lookup_needs_the_enum,
        _NOT_REFUSED,
        "not refused as a type: outcome_of",
    ),
    (
        "if type(facts) is not DeployChecklistFacts:",
        "if False:",
        evaluate_needs_real_facts,
        _NOT_REFUSED,
        "not refused as a type: evaluate",
    ),
    (
        "if type(drills) is not DrillRecord:",
        "if False:",
        evaluate_needs_a_real_drill_record,
        _NOT_REFUSED,
        "not refused as a type: evaluate",
    ),
    (
        _CLEAR_GUARD,
        "if False:",
        a_ready_result_cannot_carry_a_blocker,
        _NOT_REFUSED,
        _RESULT_NOT_REFUSED,
    ),
    (
        "if any(result.outcome is DrillOutcome.PASSED for result in self.blocking_drills):",
        "if False:",
        a_passed_drill_is_never_a_blocker,
        _NOT_REFUSED,
        _RESULT_NOT_REFUSED,
    ),
    # the result's order guards, each removed where it is called
    (
        _MISSING_ORDER_GUARD,
        "if False:",
        a_result_refuses_a_repeated_missing_item,
        _NOT_REFUSED,
        _RESULT_NOT_REFUSED,
    ),
    (
        _MISSING_ORDER_GUARD,
        "if False:",
        a_result_refuses_missing_items_out_of_plan_order,
        _NOT_REFUSED,
        _RESULT_NOT_REFUSED,
    ),
    (
        _DRILL_ORDER_GUARD,
        "if False:",
        a_result_refuses_a_repeated_blocking_drill,
        _NOT_REFUSED,
        _RESULT_NOT_REFUSED,
    ),
    (
        _DRILL_ORDER_GUARD,
        "if False:",
        a_result_refuses_blocking_drills_out_of_drill_order,
        _NOT_REFUSED,
        _RESULT_NOT_REFUSED,
    ),
    # the shared order check accepts a repeated code (order still enforced)
    (
        _ONCE_IN_ORDER,
        "return positions == sorted(positions)",
        a_result_refuses_a_repeated_missing_item,
        _NOT_REFUSED,
        _RESULT_NOT_REFUSED,
    ),
    (
        _ONCE_IN_ORDER,
        "return positions == sorted(positions)",
        a_result_refuses_a_repeated_blocking_drill,
        _NOT_REFUSED,
        _RESULT_NOT_REFUSED,
    ),
    # the shared order check accepts any order (repeats still refused)
    (
        _ONCE_IN_ORDER,
        "return len(positions) == len(set(positions))",
        a_result_refuses_missing_items_out_of_plan_order,
        _NOT_REFUSED,
        _RESULT_NOT_REFUSED,
    ),
    (
        _ONCE_IN_ORDER,
        "return len(positions) == len(set(positions))",
        a_result_refuses_blocking_drills_out_of_drill_order,
        _NOT_REFUSED,
        _RESULT_NOT_REFUSED,
    ),
    (
        "if type(self.verdict) is not ChecklistVerdict:",
        "if False:",
        result_fields_are_native_typed,
        _NOT_REFUSED,
        _RESULT_NOT_TYPED,
    ),
    (
        "if type(self.missing_items) is not tuple or any(",
        "if any(",
        result_fields_are_native_typed,
        _NOT_REFUSED,
        _RESULT_NOT_TYPED,
    ),
    (
        "type(item) is not ChecklistItem for item in self.missing_items",
        "False for item in self.missing_items",
        result_fields_are_native_typed,
        _NOT_REFUSED,
        _RESULT_NOT_TYPED,
    ),
    (
        "if type(self.blocking_drills) is not tuple or any(",
        "if any(",
        result_fields_are_native_typed,
        _NOT_REFUSED,
        _RESULT_NOT_TYPED,
    ),
    (
        "type(result) is not DrillResult for result in self.blocking_drills\n",
        "False for result in self.blocking_drills\n",
        result_fields_are_native_typed,
        _NOT_REFUSED,
        _RESULT_NOT_TYPED,
    ),
    (
        '    READY_FOR_HARDENING = "READY_FOR_HARDENING"\n',
        '    READY_FOR_HARDENING = "READY_FOR_HARDENING"\n    LIVE_OPEN = "LIVE_OPEN"\n',
        verdict_never_exceeds_ready_for_hardening,
        _ASSERTION,
        "a verdict beyond READY_FOR_HARDENING",
    ),
)

# lesson 46: each single row above whose RED is the result guard's refusal, repeated with that
# guard removed too, so the control's own assertion is what turns RED
_COMBINED: tuple[tuple[tuple[tuple[str, str], ...], Control, str, str], ...] = (
    (
        (
            (_PLAN_ORDER_EVALUATED, "for item in reversed(CHECKLIST_ORDER) if not"),
            (_MISSING_ORDER_GUARD, "if False:"),
        ),
        every_missing_item_is_reported_in_plan_order,
        _ASSERTION,
        "missing items out of plan order",
    ),
    (
        (
            (_VERDICT_FROM_BOTH, "ChecklistVerdict.BLOCKED if missing else"),
            (_CLEAR_GUARD, "if False:"),
        ),
        a_failed_drill_blocks_with_its_code,
        _ASSERTION,
        "DR-1 failed: not blocked",
    ),
    (
        (
            (_DRILL_ORDER_BLOCKING, "for drill in reversed(DRILL_ORDER)\n"),
            (_DRILL_ORDER_GUARD, "if False:"),
        ),
        blocking_drills_come_in_fixed_order_whatever_the_record_order,
        _ASSERTION,
        "blockers out of drill order",
    ),
)


def _load_mutant(tmp_path: Path, *edits: tuple[str, str]) -> ModuleType:
    source = _SOURCE.read_text(encoding="utf-8")
    for old, new in edits:
        assert source.count(old) == 1, f"mutation anchor is not unique: {old!r}"
        source = source.replace(old, new)
    name = "deploy_checklist_mutant"
    path = tmp_path / f"{name}.py"
    path.write_text(source, encoding="utf-8", newline="\n")
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    finally:
        del sys.modules[name]
    return module


def _red_type(mutant: ModuleType, red: str) -> type[BaseException]:
    if red == _ASSERTION:
        return AssertionError
    if red == _NOT_REFUSED:
        return pytest.fail.Exception
    refusal: type[BaseException] = getattr(mutant, red)
    return refusal


def _assert_red(mutant: ModuleType, control: Control, red: str, reason: str) -> None:
    """The control raises exactly ``red`` and the exception's first line is exactly ``reason``."""
    expected = _red_type(mutant, red)
    first_line = "^" + re.escape(reason) + r"(?:\n|$)"
    with pytest.raises(expected, match=first_line, check=lambda error: type(error) is expected):
        control(mutant)


@pytest.mark.parametrize("control", _CONTROLS, ids=lambda control: control.__name__)
def test_control_holds_on_the_real_model(control: Control) -> None:
    control(deploy_checklist)


@pytest.mark.parametrize(
    ("old", "new", "control", "red", "reason"),
    _MUTANTS,
    ids=[f"{index:02d}-{row[2].__name__}" for index, row in enumerate(_MUTANTS)],
)
def test_each_guard_mutant_turns_its_control_red(
    tmp_path: Path, old: str, new: str, control: Control, red: str, reason: str
) -> None:
    _assert_red(_load_mutant(tmp_path, (old, new)), control, red, reason)


@pytest.mark.parametrize(
    ("edits", "control", "red", "reason"),
    _COMBINED,
    ids=[f"{index:02d}-{row[1].__name__}" for index, row in enumerate(_COMBINED)],
)
def test_each_combined_mutant_reaches_its_control_assertion(
    tmp_path: Path, edits: tuple[tuple[str, str], ...], control: Control, red: str, reason: str
) -> None:
    _assert_red(_load_mutant(tmp_path, *edits), control, red, reason)


def test_every_control_has_a_mutant() -> None:
    assert {row[2] for row in _MUTANTS} == set(_CONTROLS)
    assert len(set(_CONTROLS)) == len(_CONTROLS)
    assert {row[3] for row in _MUTANTS} == {_ASSERTION, _NOT_REFUSED, _REFUSAL}


def test_a_row_refused_by_another_guard_has_a_combined_row() -> None:
    by_another_guard = {
        (old, new, control) for old, new, control, red, _ in _MUTANTS if red == _REFUSAL
    }
    combined = {(*edits[0], control) for edits, control, _, _ in _COMBINED}
    assert by_another_guard == combined
    assert all(len(edits) == 2 and red == _ASSERTION for edits, _, red, _ in _COMBINED)


def test_an_unchanged_copy_passes_every_control(tmp_path: Path) -> None:
    """The mutant loader itself breaks nothing: an identical copy stays GREEN."""
    anchor = "RELEASE_LINE: Final = (0, 3)"
    copy = _load_mutant(tmp_path, (anchor, anchor))
    assert copy is not deploy_checklist
    for control in _CONTROLS:
        control(copy)


@pytest.mark.parametrize(("field", "item"), _BOOL_ITEMS, ids=[row[0] for row in _BOOL_ITEMS])
def test_each_bool_fact_belongs_to_exactly_its_item(field: str, item: str) -> None:
    assert _missing(deploy_checklist, **{field: False}) == (item,)


def test_the_bool_table_covers_every_bool_fact_and_every_bool_item() -> None:
    bools = [field.name for field in dataclasses.fields(DeployChecklistFacts) if field.type is bool]
    assert [field for field, _ in _BOOL_ITEMS] == bools
    items = {item for _, item in _BOOL_ITEMS}
    # the three items not decided by a bool fact: versions, RS8, the hash pair
    assert {item.value for item in deploy_checklist.ChecklistItem} - items == {
        "RELEASE_0_3_IN_EVERY_CONTAINER",
        "RS8_DONE_OR_DECLINED",
        "ACTIVE_HASH_IS_APPROVED",
    }


def test_models_are_immutable() -> None:
    facts = _facts(deploy_checklist)
    record = _record(deploy_checklist)
    result = deploy_checklist.evaluate(facts, record)
    with pytest.raises(dataclasses.FrozenInstanceError):
        facts.rs7_taken = False
    with pytest.raises(dataclasses.FrozenInstanceError):
        record.results = ()
    with pytest.raises(dataclasses.FrozenInstanceError):
        result.verdict = deploy_checklist.ChecklistVerdict.BLOCKED  # type: ignore[misc]
    with pytest.raises(dataclasses.FrozenInstanceError):
        record.results[0].outcome = deploy_checklist.DrillOutcome.FAILED
    assert result.verdict is deploy_checklist.ChecklistVerdict.READY_FOR_HARDENING


def test_rs8_reuses_the_wizard_enum() -> None:
    fields = {field.name: field.type for field in dataclasses.fields(DeployChecklistFacts)}
    assert fields["peer_recreation"] is PeerRecreationState


def test_refusal_error_carries_only_its_code() -> None:
    with pytest.raises(deploy_checklist.ChecklistRefusalError) as caught:
        _facts(deploy_checklist, active_release_hash="not-a-hash-value")
    assert caught.value.args == ("HASH_GRAMMAR",)
    assert "not-a-hash-value" not in repr(caught.value)


def test_deploy_checklist_is_pure_stdlib_and_domain_only() -> None:
    tree = ast.parse(_SOURCE.read_bytes(), filename=str(_SOURCE))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)
    assert imported == {"dataclasses", "enum", "types", "typing", "trader_domain.wizard_model"}
    called = {
        node.func.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }
    assert not called & {"open", "print", "input", "exec", "eval", "__import__"}
