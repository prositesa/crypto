"""FN35 GO LIVE deployment checklist and drill record model tests.

Every control runs the model on a concrete input and compares the actual output. Each guard has
one source mutant that must turn its control RED (AGENTS lesson 81): the mutant is the real
module source with one exact text replacement, imported from a temporary file.
"""

import ast
import dataclasses
import importlib.util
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
    ("router_scripts_installed", "ROUTER_SCRIPTS_AND_TEST_EMAILS"),
    ("router_test_email_received", "ROUTER_SCRIPTS_AND_TEST_EMAILS"),
    ("core_test_email_received", "ROUTER_SCRIPTS_AND_TEST_EMAILS"),
    ("tbk1_export_downloaded", _EXPORT_ITEM),
    ("sbox_export_downloaded", _EXPORT_ITEM),
    ("tbk1_restore_drill_passed", _EXPORT_ITEM),
    ("sbox_restore_drill_passed", _EXPORT_ITEM),
    ("rs7_taken", "RS7_TAKEN"),
    ("ntp_synchronized", "NTP_SYNCHRONIZED"),
    ("paired_devices_only_his_phone", _PAIRED_ITEM),
)

Control = Callable[[ModuleType], None]


class _Text(str):
    """A str subclass: not a native str."""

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
        "paired_devices_only_his_phone": True,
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
    assert result.blocking_drills == ()
    assert (result.verdict is m.ChecklistVerdict.BLOCKED) is bool(result.missing_items)
    return tuple(item.value for item in result.missing_items)


def _refused(
    m: ModuleType, code: str, build: Callable[..., object], *args: Any, **kwargs: Any
) -> None:
    with pytest.raises(m.ChecklistRefusalError) as caught:
        build(*args, **kwargs)
    assert caught.value.code is m.ChecklistRefusalCode(code)
    assert str(caught.value) == code


def _type_refused(build: Callable[..., object], *args: Any, **kwargs: Any) -> None:
    with pytest.raises(TypeError):
        build(*args, **kwargs)


# --- controls: checklist items -------------------------------------------------------------


def all_satisfied_is_ready_for_hardening(m: ModuleType) -> None:
    result = m.evaluate(_facts(m), _record(m))
    assert result.verdict is m.ChecklistVerdict.READY_FOR_HARDENING
    assert result.missing_items == ()
    assert result.blocking_drills == ()


def _off_the_line_blocks(m: ModuleType, field: str) -> None:
    for version in ("0.2.9", "0.4.0", "1.3.0"):
        assert _missing(m, **{field: version}) == (_RELEASE_ITEM,)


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
        assert _missing(m, **others) == (_RELEASE_ITEM,)
    assert _missing(m, **dict.fromkeys(_CONTAINER_FIELDS, "0.4.0")) == (_RELEASE_ITEM,)


def any_0_3_patch_in_each_container_satisfies(m: ModuleType) -> None:
    patches = dict(zip(_CONTAINER_FIELDS, ("0.3.1", "0.3.12", "0.3.0", "0.3.7"), strict=True))
    assert _missing(m, **patches) == ()


def router_scripts_missing_blocks(m: ModuleType) -> None:
    assert _missing(m, router_scripts_installed=False) == ("ROUTER_SCRIPTS_AND_TEST_EMAILS",)


def router_test_email_missing_blocks(m: ModuleType) -> None:
    assert _missing(m, router_test_email_received=False) == ("ROUTER_SCRIPTS_AND_TEST_EMAILS",)


def core_test_email_missing_blocks(m: ModuleType) -> None:
    assert _missing(m, core_test_email_received=False) == ("ROUTER_SCRIPTS_AND_TEST_EMAILS",)


def tbk1_export_not_downloaded_blocks(m: ModuleType) -> None:
    assert _missing(m, tbk1_export_downloaded=False) == (_EXPORT_ITEM,)


def sbox_export_not_downloaded_blocks(m: ModuleType) -> None:
    assert _missing(m, sbox_export_downloaded=False) == (_EXPORT_ITEM,)
    assert _missing(m, tbk1_export_downloaded=False, sbox_export_downloaded=False) == (
        _EXPORT_ITEM,
    )


def tbk1_restore_drill_not_passed_blocks(m: ModuleType) -> None:
    # the .tbk1 export: sealed to sbox's X25519 key, the daily snapshot (P17 :1554, :1942); its
    # route (trader-vault backup restore, P17 :556) is the NARROW reading of :1942, FN32 Q2 open
    assert _missing(m, tbk1_restore_drill_passed=False) == (_EXPORT_ITEM,)


def sbox_restore_drill_not_passed_blocks(m: ModuleType) -> None:
    # the sbox sealed export: HKDF(tvk1), the vault, sbox.db, journal heads, STATE, the pins;
    # restored only through trader-safebox restore plus his act (P17 :1942, si-design :370)
    assert _missing(m, sbox_restore_drill_passed=False) == (_EXPORT_ITEM,)


def each_export_needs_its_own_restore_drill(m: ModuleType) -> None:
    for tbk1, sbox in ((True, False), (False, True), (False, False)):
        restore = {"tbk1_restore_drill_passed": tbk1, "sbox_restore_drill_passed": sbox}
        assert _missing(m, **restore) == (_EXPORT_ITEM,)
    both = {"tbk1_restore_drill_passed": True, "sbox_restore_drill_passed": True}
    assert _missing(m, **both) == ()


def rs8_pending_blocks(m: ModuleType) -> None:
    assert _missing(m, peer_recreation=PeerRecreationState.PENDING) == ("RS8_DONE_OR_DECLINED",)


def rs8_declined_is_accepted(m: ModuleType) -> None:
    assert _missing(m, peer_recreation=PeerRecreationState.DECLINED) == ()
    assert _missing(m, peer_recreation=PeerRecreationState.DONE) == ()


def rs7_not_taken_blocks(m: ModuleType) -> None:
    assert _missing(m, rs7_taken=False) == ("RS7_TAKEN",)


def ntp_not_synchronized_blocks(m: ModuleType) -> None:
    assert _missing(m, ntp_synchronized=False) == ("NTP_SYNCHRONIZED",)


def hash_mismatch_blocks(m: ModuleType) -> None:
    assert _missing(m, approved_release_hash=_HASH_B) == ("ACTIVE_HASH_IS_APPROVED",)
    assert _missing(m, active_release_hash=_HASH_B) == ("ACTIVE_HASH_IS_APPROVED",)
    assert _missing(m, active_release_hash=_HASH_B, approved_release_hash=_HASH_B) == ()


def paired_devices_not_only_his_phone_blocks(m: ModuleType) -> None:
    # SI28-R, ADV-12 (si-design :2537): a leftover paired test device blocks
    assert _missing(m, paired_devices_only_his_phone=False) == (_PAIRED_ITEM,)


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
        paired_devices_only_his_phone=False,
    )
    # the seven FN35 items in plan order (P17 :1604-1610), then SI28-R's paired-device item
    assert missing == (
        "RELEASE_0_3_IN_EVERY_CONTAINER",
        "ROUTER_SCRIPTS_AND_TEST_EMAILS",
        "OFF_ROUTER_EXPORT_AND_RESTORE_DRILL",
        "RS8_DONE_OR_DECLINED",
        "RS7_TAKEN",
        "NTP_SYNCHRONIZED",
        "ACTIVE_HASH_IS_APPROVED",
        "PAIRED_DEVICES_ONLY_HIS_PHONE",
    )
    assert missing == tuple(item.value for item in m.ChecklistItem)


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
    assert _missing(m, vps_container_version="0.3.12345") == ()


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
    assert len(names) == 10
    assert tuple(names) == tuple(field for field, _ in _BOOL_ITEMS)
    for name in names:
        # 1 and 0 are ints, not bools; True is accepted only as the native bool itself
        for bad in (1, 0, None, "True", 1.0):
            _type_refused(_facts, m, **{name: bad})
        assert getattr(_facts(m, **{name: True}), name) is True


def peer_recreation_must_be_the_wizard_enum(m: ModuleType) -> None:
    for bad in ("DONE", "DECLINED", None, True):
        _type_refused(_facts, m, peer_recreation=bad)


def every_fact_is_a_required_keyword(m: ModuleType) -> None:
    fields = dataclasses.fields(m.DeployChecklistFacts)
    assert len(fields) == 17
    assert [field.name for field in fields if field.type is str][:4] == list(_CONTAINER_FIELDS)
    for field in fields:
        assert field.default is dataclasses.MISSING
        assert field.default_factory is dataclasses.MISSING
        assert field.kw_only
    _type_refused(m.DeployChecklistFacts)


# --- controls: drills ----------------------------------------------------------------------


def a_failed_drill_blocks_with_its_code(m: ModuleType) -> None:
    for drill in m.DRILL_ORDER:
        result = m.evaluate(_facts(m), _record(m, {drill.value: "FAILED"}))
        assert result.verdict is m.ChecklistVerdict.BLOCKED
        assert result.missing_items == ()
        assert [(r.drill.value, r.outcome.value) for r in result.blocking_drills] == [
            (drill.value, "FAILED")
        ]


def a_drill_not_run_blocks_with_its_code(m: ModuleType) -> None:
    for drill in m.DRILL_ORDER:
        result = m.evaluate(_facts(m), _record(m, {drill.value: "NOT_RUN"}))
        assert result.verdict is m.ChecklistVerdict.BLOCKED
        assert [(r.drill.value, r.outcome.value) for r in result.blocking_drills] == [
            (drill.value, "NOT_RUN")
        ]


def blocking_drills_come_in_fixed_order_whatever_the_record_order(m: ModuleType) -> None:
    results = _results(m, {"D6": "FAILED", "DR-1": "NOT_RUN", "D1": "FAILED"})
    result = m.evaluate(_facts(m), m.DrillRecord(tuple(reversed(results))))
    assert [(r.drill.value, r.outcome.value) for r in result.blocking_drills] == [
        ("DR-1", "NOT_RUN"),
        ("D1", "FAILED"),
        ("D6", "FAILED"),
    ]


def drill_codes_are_exactly_dr1_to_dr8_and_d1_to_d6(m: ModuleType) -> None:
    expected = [f"DR-{n}" for n in range(1, 9)] + [f"D{n}" for n in range(1, 7)]
    assert [drill.value for drill in m.DRILL_ORDER] == expected
    assert [drill.value for drill in m.DrillCode] == expected
    assert [outcome.value for outcome in m.DrillOutcome] == ["NOT_RUN", "PASSED", "FAILED"]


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
    assert record.outcome_of(m.DrillCode.DR_7) is m.DrillOutcome.FAILED
    assert record.outcome_of(m.DrillCode.DR_8) is m.DrillOutcome.PASSED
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


def result_fields_are_native_typed(m: ModuleType) -> None:
    blocked = m.ChecklistVerdict.BLOCKED
    item = m.ChecklistItem.RS7_TAKEN
    _type_refused(m.DeployChecklistResult, "BLOCKED", (item,), ())
    _type_refused(m.DeployChecklistResult, blocked, [item], ())
    _type_refused(m.DeployChecklistResult, blocked, ("RS7_TAKEN",), ())
    _type_refused(m.DeployChecklistResult, blocked, (item,), [])
    _type_refused(m.DeployChecklistResult, blocked, (item,), (("D1", "FAILED"),))


def verdict_never_exceeds_ready_for_hardening(m: ModuleType) -> None:
    assert [verdict.value for verdict in m.ChecklistVerdict] == ["BLOCKED", "READY_FOR_HARDENING"]
    names = {name.upper() for name in vars(m) if not name.startswith("_")}
    for enum in (m.ChecklistVerdict, m.ChecklistItem, m.ChecklistRefusalCode):
        names.update(member.value for member in enum)
    names.update(field.name.upper() for field in dataclasses.fields(m.DeployChecklistFacts))
    # the round-4 names are scanned too: the item, its fact and the two restore-drill facts
    assert {
        "PAIRED_DEVICES_ONLY_HIS_PHONE",
        "TBK1_RESTORE_DRILL_PASSED",
        "SBOX_RESTORE_DRILL_PASSED",
    } <= names
    assert "RESTORE_DRILL_PASSED" not in names
    assert not any(
        banned in name
        for name in names
        for banned in ("LIVE", "APPROV", "AUTHORI", "SECRET", "PASSWORD", "TOKEN", "CREDENTIAL")
        if name not in {"APPROVED_RELEASE_HASH", "ACTIVE_HASH_IS_APPROVED"}
    )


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
    paired_devices_not_only_his_phone_blocks,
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

# (exact source text, its replacement, the control that must turn RED)
_MUTANTS: tuple[tuple[str, str, Control], ...] = (
    (
        "RELEASE_LINE: Final = (0, 3)",
        "RELEASE_LINE: Final = (0, 2)",
        all_satisfied_is_ready_for_hardening,
    ),
    (")[:2] == RELEASE_LINE", ")[:1] == RELEASE_LINE[:1]", vps_container_off_the_0_3_line_blocks),
    # each container's version is left out of the 0.3 line check (its grammar check stays)
    ("        facts.vps_container_version,\n", "", vps_container_off_the_0_3_line_blocks),
    ("        facts.brain_container_version,\n", "", brain_container_off_the_0_3_line_blocks),
    ("        facts.sbox_container_version,\n", "", sbox_container_off_the_0_3_line_blocks),
    (
        "        facts.workshop_container_version,\n",
        "",
        workshop_container_off_the_0_3_line_blocks,
    ),
    (
        "return all(_on_release_line(version)",
        "return any(_on_release_line(version)",
        one_container_on_the_0_3_line_is_not_enough,
    ),
    (")[:2] == RELEASE_LINE", ") == (*RELEASE_LINE, 0)", any_0_3_patch_in_each_container_satisfies),
    (
        "        facts.router_scripts_installed\n",
        "        True\n",
        router_scripts_missing_blocks,
    ),
    ("and facts.router_test_email_received\n", "and True\n", router_test_email_missing_blocks),
    ("and facts.core_test_email_received\n", "and True\n", core_test_email_missing_blocks),
    ("        facts.tbk1_export_downloaded\n", "        True\n", tbk1_export_not_downloaded_blocks),
    ("and facts.sbox_export_downloaded\n", "and True\n", sbox_export_not_downloaded_blocks),
    (
        "and facts.tbk1_restore_drill_passed\n",
        "and True\n",
        tbk1_restore_drill_not_passed_blocks,
    ),
    (
        "and facts.sbox_restore_drill_passed\n",
        "and True\n",
        sbox_restore_drill_not_passed_blocks,
    ),
    # both restore drills -> either one of them
    (
        "and facts.tbk1_restore_drill_passed\n        and facts.sbox_restore_drill_passed\n",
        "and (facts.tbk1_restore_drill_passed\n        or facts.sbox_restore_drill_passed)\n",
        each_export_needs_its_own_restore_drill,
    ),
    ("is not PeerRecreationState.PENDING", "is not None", rs8_pending_blocks),
    ("is not PeerRecreationState.PENDING", "is PeerRecreationState.DONE", rs8_declined_is_accepted),
    ("return facts.rs7_taken\n", "return True\n", rs7_not_taken_blocks),
    ("return facts.ntp_synchronized\n", "return True\n", ntp_not_synchronized_blocks),
    (
        "facts.active_release_hash == facts.approved_release_hash",
        "facts.active_release_hash == facts.active_release_hash",
        hash_mismatch_blocks,
    ),
    (
        "return facts.paired_devices_only_his_phone\n",
        "return True\n",
        paired_devices_not_only_his_phone_blocks,
    ),
    (
        "for item in CHECKLIST_ORDER if not",
        "for item in reversed(CHECKLIST_ORDER) if not",
        every_missing_item_is_reported_in_plan_order,
    ),
    # the paired-device item moved in front of the last FN35 item
    (_HASH_THEN_PAIRED, _PAIRED_THEN_HASH, every_missing_item_is_reported_in_plan_order),
    ("len(value) != HASH_HEX_LENGTH or", "False or", short_or_long_hash_is_refused),
    (
        'frozenset("0123456789abcdef")',
        'frozenset("0123456789abcdefABCDEF")',
        uppercase_or_non_hex_hash_is_refused,
    ),
    (
        "or any(char not in _HEX for char in value)",
        "or False",
        uppercase_or_non_hex_hash_is_refused,
    ),
    (
        "for name in _HASH_FIELDS:",
        "for name in _HASH_FIELDS[:1]:",
        approved_hash_grammar_is_checked_too,
    ),
    (
        _NATIVE_STR + "    if len(value)",
        _LOOSE_STR + "    if len(value)",
        hash_must_be_a_native_str,
    ),
    (
        "if len(parts) != _VERSION_PARTS or",
        "if len(parts) < _VERSION_PARTS or",
        version_needs_exactly_three_parts,
    ),
    ("if not 0 < len(text) <=", "if not -1 < len(text) <=", version_part_is_never_empty),
    (
        "_VERSION_PART_MAX_DIGITS: Final = 5",
        "_VERSION_PART_MAX_DIGITS: Final = 6",
        version_part_is_at_most_five_digits,
    ),
    (
        "if any(char not in _DIGITS for char in text):",
        "if not text.isdigit():",
        version_part_is_ascii_digits_only,
    ),
    ('return text == "0" or text[0] != "0"', "return True", version_part_has_no_leading_zero),
    (
        "for name in _VERSION_FIELDS:",
        "for name in _VERSION_FIELDS[:1]:",
        every_container_version_grammar_is_checked,
    ),
    ('    "sbox_container_version",\n', "", every_container_version_grammar_is_checked),
    ('    "workshop_container_version",\n', "", every_container_version_grammar_is_checked),
    (_NATIVE_STR + "    parts =", _LOOSE_STR + "    parts =", version_must_be_a_native_str),
    (
        "if type(getattr(self, name)) is not bool:",
        "if not isinstance(getattr(self, name), (bool, int)):",
        every_bool_fact_must_be_a_native_bool,
    ),
    # each round-4 bool fact is left out of the native-bool check
    ('    "tbk1_restore_drill_passed",\n', "", every_bool_fact_must_be_a_native_bool),
    ('    "sbox_restore_drill_passed",\n', "", every_bool_fact_must_be_a_native_bool),
    ('    "paired_devices_only_his_phone",\n', "", every_bool_fact_must_be_a_native_bool),
    (
        "if type(self.peer_recreation) is not PeerRecreationState:",
        "if False:",
        peer_recreation_must_be_the_wizard_enum,
    ),
    (
        "frozen=True, slots=True, kw_only=True",
        "frozen=True, slots=True",
        every_fact_is_a_required_keyword,
    ),
    (
        "is not DrillOutcome.PASSED\n",
        "is DrillOutcome.NOT_RUN\n",
        a_failed_drill_blocks_with_its_code,
    ),
    (
        "is not DrillOutcome.PASSED\n",
        "is DrillOutcome.FAILED\n",
        a_drill_not_run_blocks_with_its_code,
    ),
    (
        "ChecklistVerdict.BLOCKED if missing or blocking else",
        "ChecklistVerdict.BLOCKED if missing else",
        a_failed_drill_blocks_with_its_code,
    ),
    (
        "for drill in DRILL_ORDER\n",
        "for drill in reversed(DRILL_ORDER)\n",
        blocking_drills_come_in_fixed_order_whatever_the_record_order,
    ),
    (
        '    D6 = "D6"\n',
        '    D6 = "D6"\n    D7 = "D7"\n',
        drill_codes_are_exactly_dr1_to_dr8_and_d1_to_d6,
    ),
    ("if len(set(drills)) != len(drills):", "if False:", a_duplicate_drill_is_refused),
    ("if set(drills) != set(DRILL_ORDER):", "if not drills:", a_missing_drill_is_refused),
    (
        "if type(self.results) is not tuple:",
        "if self.results is None:",
        drill_record_must_be_a_native_tuple,
    ),
    (
        "if any(type(result) is not DrillResult for result in self.results):",
        "if any(not hasattr(result, 'drill') for result in self.results):",
        drill_record_holds_only_drill_results,
    ),
    ("if type(self.drill) is not DrillCode:", "if False:", drill_code_must_be_the_enum),
    ("if type(self.outcome) is not DrillOutcome:", "if False:", drill_outcome_must_be_the_enum),
    (
        "if type(drill) is not DrillCode:",
        "if False:",
        outcome_lookup_needs_the_enum,
    ),
    ("if type(facts) is not DeployChecklistFacts:", "if False:", evaluate_needs_real_facts),
    ("if type(drills) is not DrillRecord:", "if False:", evaluate_needs_a_real_drill_record),
    (
        "if clear is not (self.verdict is ChecklistVerdict.READY_FOR_HARDENING):",
        "if False:",
        a_ready_result_cannot_carry_a_blocker,
    ),
    (
        "if any(result.outcome is DrillOutcome.PASSED for result in self.blocking_drills):",
        "if False:",
        a_passed_drill_is_never_a_blocker,
    ),
    ("if type(self.verdict) is not ChecklistVerdict:", "if False:", result_fields_are_native_typed),
    (
        "if type(self.missing_items) is not tuple or any(",
        "if any(",
        result_fields_are_native_typed,
    ),
    (
        "type(item) is not ChecklistItem for item in self.missing_items",
        "False for item in self.missing_items",
        result_fields_are_native_typed,
    ),
    (
        "if type(self.blocking_drills) is not tuple or any(",
        "if any(",
        result_fields_are_native_typed,
    ),
    (
        "type(result) is not DrillResult for result in self.blocking_drills\n",
        "False for result in self.blocking_drills\n",
        result_fields_are_native_typed,
    ),
    (
        '    READY_FOR_HARDENING = "READY_FOR_HARDENING"\n',
        '    READY_FOR_HARDENING = "READY_FOR_HARDENING"\n    LIVE_OPEN = "LIVE_OPEN"\n',
        verdict_never_exceeds_ready_for_hardening,
    ),
)


def _load_mutant(tmp_path: Path, old: str, new: str) -> ModuleType:
    source = _SOURCE.read_text(encoding="utf-8")
    assert source.count(old) == 1, f"mutation anchor is not unique: {old!r}"
    name = "deploy_checklist_mutant"
    path = tmp_path / f"{name}.py"
    path.write_text(source.replace(old, new), encoding="utf-8", newline="\n")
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


@pytest.mark.parametrize("control", _CONTROLS, ids=lambda control: control.__name__)
def test_control_holds_on_the_real_model(control: Control) -> None:
    control(deploy_checklist)


@pytest.mark.parametrize(
    ("old", "new", "control"),
    _MUTANTS,
    ids=[f"{index:02d}-{row[2].__name__}" for index, row in enumerate(_MUTANTS)],
)
def test_each_guard_mutant_turns_its_control_red(
    tmp_path: Path, old: str, new: str, control: Control
) -> None:
    mutant = _load_mutant(tmp_path, old, new)
    with pytest.raises((Exception, pytest.fail.Exception)):
        control(mutant)


def test_every_control_has_a_mutant() -> None:
    assert {row[2] for row in _MUTANTS} == set(_CONTROLS)
    assert len(set(_CONTROLS)) == len(_CONTROLS)


def test_an_unchanged_copy_passes_every_control(tmp_path: Path) -> None:
    """The mutant loader itself breaks nothing: an identical copy stays GREEN."""
    anchor = "RELEASE_LINE: Final = (0, 3)"
    copy = _load_mutant(tmp_path, anchor, anchor)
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
