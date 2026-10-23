"""Unit tests of the artifact-only finite6 native-variant matcher (pure inputs, no archive)."""

from __future__ import annotations

import ast
import json
from dataclasses import replace
from typing import TYPE_CHECKING, cast

import pytest
from tools.native_variant_matcher import (
    ARTIFACT_MATCH,
    ARTIFACT_UNVERIFIED,
    ASSERT,
    ASSERT_BARE,
    ASSERT_CLASS_PREFIXED,
    EXIT_REFUSED,
    LEGACY_V1,
    LEGACY_V2,
    LEGACY_V3,
    MATCHED,
    OFFICIAL_KILL_CLASSIFICATION,
    PYTEST_VERSION,
    RAISES,
    RAISES_SHORT_NAME,
    EvidenceError,
    NativeVerdict,
    OracleContract,
    ast_sha256,
    canonical_sha256,
    classify_archive,
    legacy_rejections,
    main,
    match_native_first_oracle,
    predicted_assert_variant,
    project_row,
    receipt_complete,
    sha256_hex,
)

if TYPE_CHECKING:
    from pathlib import Path

TEST_PATH = "tests/unit/brain/test_case.py"
RAISES_STATEMENT = "with pytest.raises(GroundingContractError) as caught:"
QUALIFIED = "Failed: DID NOT RAISE <class 'trader_domain.brain_grounding.GroundingContractError'>"
NATIVE_RAISES = "Failed: DID NOT RAISE GroundingContractError"
V1_RULES = {
    "source_location_fragment": "test_case.py:154:",
    "statement_fragment": "assert first != second",
    "class_fragment": "AssertionError",
}
V2_RULES = {
    "class_fragment": "Failed: DID NOT RAISE",
    "source_location_fragment": "test_case.py:207: in refused",
    "statement_fragment": RAISES_STATEMENT,
    "required_message_fragment": (
        "DID NOT RAISE <class 'trader_domain.brain_grounding.GroundingContractError'>"
    ),
}


def assert_source(line: int, statement: str, *, holder: str = "test_pair") -> bytes:
    """A module whose function ``holder`` holds ``statement`` at ``line``; test_pair exists."""
    other = [] if holder == "test_pair" else ["def test_pair() -> None:", "    pass", "", ""]
    tail = [f"def {holder}() -> None:", "    first, second = 1, 1", "    " + statement, ""]
    filler = ["# filler"] * (line - len(other) - 3)
    return "\n".join(other + filler + tail).encode()


def raises_source(*, call_helper: bool = True, alias: str = "") -> bytes:
    """A module whose ``refused`` helper opens ``pytest.raises`` exactly at line 207."""
    imported = "GroundingContractError" + (f" as {alias}" if alias else "")
    head = ["import pytest", "", f"from trader_domain.brain_grounding import {imported}", ""]
    helper = [
        "def refused(action: object) -> object:",
        "    " + RAISES_STATEMENT,
        "        action()",
        "    return caught.value",
        "",
        "",
    ]
    body = "    refused(lambda: None)" if call_helper else "    pass"
    test = ["def test_pair() -> None:", body, ""]
    filler = ["# filler"] * (207 - len(head) - 2)
    return "\n".join(head + filler + helper + test).encode()


def contract_for(
    case_id: str, family: str, line: int, statement: str, source: bytes
) -> OracleContract:
    tree = ast.parse(source)
    node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "test_pair")
    return OracleContract(
        case_id=case_id,
        family=family,
        test_path=TEST_PATH,
        test_sha256=sha256_hex(source),
        selected_name="test_pair",
        selected_ast_sha256=ast_sha256(node),
        line=line,
        statement=statement,
    )


def assert_trace(line: int, statement: str, message: str) -> str:
    head = [f"{TEST_PATH}:{line}: in test_pair", f"    {statement}"]
    return "\n".join(head + ["E   " + part for part in message.split("\n")])


def raises_trace(message: str) -> str:
    return "\n".join(
        [
            f"{TEST_PATH}:212: in test_pair",
            "    refused(lambda: None)",
            f"{TEST_PATH}:207: in refused",
            f"    {RAISES_STATEMENT}",
            "         ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^",
            "E   " + message,
        ]
    )


def bc06(message: str) -> tuple[OracleContract, bytes, str]:
    statement = "assert caught.value is original"
    source = assert_source(485, statement)
    return (
        contract_for("BC06", ASSERT, 485, statement, source),
        source,
        assert_trace(485, statement, message),
    )


def bc02(message: str) -> tuple[OracleContract, bytes, str]:
    source = raises_source()
    return (
        contract_for("BC02", RAISES, 207, RAISES_STATEMENT, source),
        source,
        raises_trace(message),
    )


# --- the native renderings, checked against the running pytest -----------------------------


@pytest.mark.parametrize(
    "message",
    [
        "assert 18000000000 == (5 * 1000000000)",
        "assert SystemExit('a') is SystemExit('b')",
        "assert 'x' != 'x'\n +  where 'x' = f(b'{\"body\":1}')",
        'assert "x" == "y"',
        "assert caught.value is original\n +  where x = <ExceptionInfo X('a') tblen=7>.value",
    ],
)
def test_predicted_variant_is_what_the_running_pytest_renders(message: str) -> None:
    with pytest.raises(AssertionError) as caught:
        raise AssertionError(message)
    shown = pytest.ExceptionInfo.from_exception(caught.value).exconly(tryshort=True)
    assert shown in {message, "AssertionError: " + message}
    expected = ASSERT_BARE if shown == message else ASSERT_CLASS_PREFIXED
    assert predicted_assert_variant(message) == expected


def test_pytest_version_and_did_not_raise_names_the_class_only() -> None:
    assert pytest.__version__ == PYTEST_VERSION
    with pytest.raises(pytest.fail.Exception) as caught, pytest.raises(KeyError):
        pass
    shown = pytest.ExceptionInfo.from_exception(caught.value).exconly()
    assert shown == "Failed: DID NOT RAISE KeyError"


# --- positive matches: the three repaired variants and the credited forms --------------------


def test_bc01_bare_rewritten_assert_without_class_literal_matches() -> None:
    statement = (
        "assert first.binding.core_text_pair_v1_sha256 != second.binding.core_text_pair_v1_sha256"
    )
    source = assert_source(154, statement)
    message = "assert 'ab' != 'ab'\n +  where 'ab' = P(frame=b'{\"body\":1}').core"
    trace = assert_trace(154, statement, message)
    contract = contract_for("BC01", ASSERT, 154, statement, source)
    verdict = match_native_first_oracle(contract, source, trace, trace, message)
    assert verdict == NativeVerdict(matched=True, reason=MATCHED, variant=ASSERT_BARE)
    assert "AssertionError" not in trace


def test_bc03_bare_assert_without_quotes_matches() -> None:
    statement = "assert link.sent[0][1] == 5 * NS"
    source = assert_source(337, statement)
    message = "assert 18000000000 == (5 * 1000000000)"
    trace = assert_trace(337, statement, message)
    contract = contract_for("BC03", ASSERT, 337, statement, source)
    verdict = match_native_first_oracle(contract, source, trace, trace, message)
    assert verdict.variant == ASSERT_BARE
    assert verdict.matched


def test_bc06_class_prefixed_assert_matches_when_repr_rule_predicts_it() -> None:
    message = (
        "AssertionError: assert SystemExit('secondary cancel') is SystemExit('CANARY')\n"
        " +  where SystemExit('secondary cancel') = <ExceptionInfo SystemExit('x') tblen=7>.value"
    )
    contract, source, trace = bc06(message)
    verdict = match_native_first_oracle(contract, source, trace, trace, message)
    assert verdict == NativeVerdict(matched=True, reason=MATCHED, variant=ASSERT_CLASS_PREFIXED)


@pytest.mark.parametrize("case_id", ["BC02", "BC04", "BC05"])
def test_raises_short_class_name_matches(case_id: str) -> None:
    contract, source, trace = bc02(NATIVE_RAISES)
    contract = replace(contract, case_id=case_id)
    verdict = match_native_first_oracle(contract, source, trace, trace, NATIVE_RAISES)
    assert verdict == NativeVerdict(matched=True, reason=MATCHED, variant=RAISES_SHORT_NAME)


# --- refusals: format ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("message", "reason"),
    [
        ("AssertionError: assert 'a' == '\"b\"'", "ASSERT_PREFIX_CONTRADICTS_REPR_RULE"),
        ("AssertionError: assert 1 == 2", "ASSERT_PREFIX_CONTRADICTS_REPR_RULE"),
        ("assert SystemExit('a') is SystemExit('b')", "ASSERT_PREFIX_CONTRADICTS_REPR_RULE"),
        ("KeyError: 'x'", "ASSERT_MESSAGE_NOT_NATIVE"),
        ("AssertionError: boom", "ASSERT_MESSAGE_NOT_NATIVE"),
        ("Failed: DID NOT RAISE GroundingContractError", "ASSERT_MESSAGE_NOT_NATIVE"),
    ],
)
def test_assert_format_refusals(message: str, reason: str) -> None:
    contract, source, trace = bc06(message)
    verdict = match_native_first_oracle(contract, source, trace, trace, message)
    assert verdict == NativeVerdict(matched=False, reason=reason, variant="")


@pytest.mark.parametrize(
    "message",
    [
        QUALIFIED,
        "Failed: DID NOT RAISE ValueError",
        "Failed: DID NOT RAISE any of (GroundingContractError, ValueError)",
        "AssertionError: assert False",
    ],
)
def test_raises_format_refusals(message: str) -> None:
    contract, source, trace = bc02(message)
    verdict = match_native_first_oracle(contract, source, trace, trace, message)
    assert verdict.reason == "RAISES_MESSAGE_NOT_NATIVE"
    assert not verdict.matched


# --- refusals: structure ------------------------------------------------------------------


def test_trace_structure_refusals() -> None:
    message = "AssertionError: assert SystemExit('a') is SystemExit('b')"
    contract, source, trace = bc06(message)
    lines = trace.split("\n")
    deeper = "\n".join([*lines[:2], "src/x.py:3: in helper", "    pass", *lines[2:]])
    other_statement = trace.replace("    assert caught.value is original", "    assert other")
    trailing = trace + "\nnot an error line"
    cases = {
        "FINAL_FRAME_MISMATCH": (deeper, deeper, message),
        "TRACE_STATEMENT_MISMATCH": (other_statement, other_statement, message),
        "ERROR_BLOCK_MISMATCH": (trailing, trailing, message),
        "XML_TEXT_MISMATCH": (trace, trace + " ", message),
        "XML_MESSAGE_MISMATCH": (trace, trace, message + " "),
    }
    for reason, (longrepr, xml_text, xml_message) in cases.items():
        verdict = match_native_first_oracle(contract, source, longrepr, xml_text, xml_message)
        assert verdict == NativeVerdict(matched=False, reason=reason, variant="")


def test_source_refusals() -> None:
    message = "AssertionError: assert SystemExit('a') is SystemExit('b')"
    contract, source, trace = bc06(message)
    outside = assert_source(485, "assert caught.value is original", holder="helper_only")
    outside_contract = contract_for("BC06", ASSERT, 485, contract.statement, outside)
    cases = [
        (contract, source + b"\n", "SOURCE_HASH_MISMATCH"),
        (replace(contract, selected_ast_sha256="0" * 64), source, "SELECTED_AST_MISMATCH"),
        (replace(contract, selected_name="test_absent"), source, "SELECTED_TEST_MISSING"),
        (replace(contract, statement="assert other"), source, "ASSERT_STATEMENT_MISMATCH"),
        (outside_contract, outside, "ASSERT_OUTSIDE_SELECTED_TEST"),
    ]
    for candidate, data, reason in cases:
        verdict = match_native_first_oracle(candidate, data, trace, trace, message)
        assert verdict == NativeVerdict(matched=False, reason=reason, variant="")


def test_raises_source_refusals() -> None:
    trace = bc02(NATIVE_RAISES)[2]
    no_call = raises_source(call_helper=False)
    aliased = raises_source(alias="Other")
    cases = [
        (contract_for("BC02", RAISES, 207, RAISES_STATEMENT, no_call), no_call),
        (contract_for("BC02", RAISES, 207, RAISES_STATEMENT, aliased), aliased),
    ]
    reasons = [
        match_native_first_oracle(candidate, data, trace, trace, NATIVE_RAISES).reason
        for candidate, data in cases
    ]
    assert reasons == ["SELECTED_TEST_SKIPS_HELPER", "RAISES_IMPORT_MISMATCH"]


def test_unknown_contract_and_invalid_input_are_refused() -> None:
    message = "AssertionError: assert SystemExit('a') is SystemExit('b')"
    contract, source, trace = bc06(message)
    unknown = [
        replace(contract, case_id="BC07"),
        replace(contract, line=486),
        replace(contract, family=RAISES),
    ]
    for candidate in unknown:
        verdict = match_native_first_oracle(candidate, source, trace, trace, message)
        assert verdict.reason == "UNKNOWN_FINITE_CONTRACT"
    as_bytes = cast("str", trace.encode())
    invalid = match_native_first_oracle(contract, source, as_bytes, trace, message)
    boolean_line = match_native_first_oracle(
        replace(contract, line=True), source, trace, trace, message
    )
    assert (invalid.reason, boolean_line.reason) == ("INVALID_INPUT", "INVALID_INPUT")


# --- the legacy replay reproduces the three original zeros --------------------------------


def test_legacy_v1_needs_the_class_literal_that_bare_assert_text_lacks() -> None:
    bare = assert_trace(154, "assert first != second", "assert 1 != 1")
    assert legacy_rejections(LEGACY_V1, V1_RULES, bare, "assert 1 != 1") == ["class_fragment"]
    literal = bare + "\nE   AssertionError"
    assert legacy_rejections(LEGACY_V1, V1_RULES, literal, "") == []


def test_legacy_v2_needs_the_qualified_repr_that_pytest_9_omits() -> None:
    short = raises_trace(NATIVE_RAISES)
    assert legacy_rejections(LEGACY_V2, V2_RULES, short, NATIVE_RAISES) == [
        "required_message_fragment"
    ]
    assert legacy_rejections(LEGACY_V2, V2_RULES, raises_trace(QUALIFIED), QUALIFIED) == []


def test_legacy_v3_prefix_rule() -> None:
    rules = {"class_fragment": "AssertionError"}
    prefixed = "AssertionError: assert SystemExit('a') is SystemExit('b')"
    assert legacy_rejections(LEGACY_V3, rules, "", prefixed) == ["assert_message_prefix"]
    assert legacy_rejections(LEGACY_V3, rules, "", "assert 1 == 2") == []
    raises_rules = {"class_fragment": "Failed: DID NOT RAISE"}
    native = raises_trace(NATIVE_RAISES)
    assert legacy_rejections(LEGACY_V3, raises_rules, native, NATIVE_RAISES) == []
    assert legacy_rejections(LEGACY_V3, {}, native, NATIVE_RAISES) == ["native_exact_message"]
    with pytest.raises(EvidenceError):
        legacy_rejections("V9", rules, "", "")


# --- the receipt never relabels an official zero -------------------------------------------


def test_project_row_keeps_official_zero_and_separates_the_artifact_match() -> None:
    verdict = NativeVerdict(matched=True, reason=MATCHED, variant=ASSERT_CLASS_PREFIXED)
    row = project_row(
        case_id="BC06",
        official_classification="UNEXPECTED_CALL_FAILURE_ZERO_KILL_STOP",
        official_kill=False,
        legacy_kill=False,
        verdict=verdict,
    )
    assert row["official_classification"] == "UNEXPECTED_CALL_FAILURE_ZERO_KILL_STOP"
    assert row["official_first_oracle_functional_kill"] is False
    assert row["official_credit_changed"] is False
    assert row["artifact_only_classification"] != OFFICIAL_KILL_CLASSIFICATION
    assert row["artifact_only_classification"] == ARTIFACT_MATCH
    assert row["artifact_only_match_on_official_zero"] is True
    assert row["legacy_replay_reproduces_official"] is True


def test_project_row_for_credited_and_unverified_cases() -> None:
    credited = project_row(
        case_id="BC03",
        official_classification=OFFICIAL_KILL_CLASSIFICATION,
        official_kill=True,
        legacy_kill=True,
        verdict=NativeVerdict(matched=True, reason=MATCHED, variant=ASSERT_BARE),
    )
    unverified = project_row(
        case_id="BC01",
        official_classification="UNEXPECTED_CALL_FAILURE_ZERO_KILL_STOP",
        official_kill=False,
        legacy_kill=True,
        verdict=NativeVerdict(matched=False, reason="XML_TEXT_MISMATCH", variant=""),
    )
    assert credited["artifact_only_match_on_official_zero"] is False
    assert unverified["artifact_only_classification"] == ARTIFACT_UNVERIFIED
    assert unverified["legacy_replay_reproduces_official"] is False


def test_receipt_complete_needs_every_count() -> None:
    totals = {
        "executed_once_only_cases": 6,
        "phase_reports_pinned": 18,
        "official_credited_kill_count": 3,
        "artifact_only_native_matches": 6,
        "legacy_replay_reproduces_official": 6,
    }
    good = {"totals": totals, "original_artifacts_unchanged_after_pass": True}
    assert receipt_complete(good)
    assert not receipt_complete({**good, "original_artifacts_unchanged_after_pass": False})
    assert not receipt_complete({**good, "totals": {**totals, "official_credited_kill_count": 6}})
    assert not receipt_complete({**good, "totals": {**totals, "phase_reports_pinned": 17}})


def test_canonical_sha256_ignores_key_order() -> None:
    assert canonical_sha256({"a": 1, "b": [None, "x"]}) == canonical_sha256(
        {"b": [None, "x"], "a": 1}
    )
    assert canonical_sha256({"a": 1}) != canonical_sha256({"a": 2})


# --- the archive reader fails closed ------------------------------------------------------


def test_archive_reader_refuses_missing_or_altered_anchor(tmp_path: Path) -> None:
    with pytest.raises(EvidenceError):
        classify_archive(tmp_path)
    (tmp_path / "six-once-only-first-oracle-observations-root-v1.json").write_bytes(b"{}\n")
    with pytest.raises(EvidenceError):
        classify_archive(tmp_path)


def test_cli_refuses_bad_output_name_and_bad_archive(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["--write", "../escape.json", str(tmp_path)]) == EXIT_REFUSED
    assert json.loads(capsys.readouterr().out) == {"status": "OUTPUT_REFUSED"}
    assert main([str(tmp_path)]) == EXIT_REFUSED
    assert json.loads(capsys.readouterr().out) == {"status": "EVIDENCE_REFUSED"}
