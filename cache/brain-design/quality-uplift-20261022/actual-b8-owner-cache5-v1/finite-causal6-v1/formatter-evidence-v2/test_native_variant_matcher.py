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
STATEMENT = "assert caught.value is original"
RAISES_STATEMENT = "with pytest.raises(GroundingContractError) as caught:"
IMPORT_LINE = b"from trader_domain.brain_grounding import GroundingContractError"
QUALIFIED = "Failed: DID NOT RAISE <class 'trader_domain.brain_grounding.GroundingContractError'>"
NATIVE_RAISES = "Failed: DID NOT RAISE GroundingContractError"
CARET = "         ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^"
PREFIXED = "AssertionError: assert SystemExit('a') is SystemExit('b')"
BARE = "assert 1 == 2"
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
V3_ASSERT_RULES = {
    "source_location_fragment": "test_case.py:485:",
    "statement_fragment": STATEMENT,
    "class_fragment": "AssertionError",
}


def assert_source(
    line: int, statement: str, *, holder: str = "test_pair", extra_assert: bool = False
) -> bytes:
    """A module whose function ``holder`` holds ``statement`` at ``line``; test_pair exists.

    With ``extra_assert`` the same function holds a second, earlier assert one line above.
    """
    other = [] if holder == "test_pair" else ["def test_pair() -> None:", "    pass", "", ""]
    before = [f"def {holder}() -> None:", "    first, second = 1, 1"]
    if extra_assert:
        before.append("    assert first == second")
    filler = ["# filler"] * (line - 1 - len(other) - len(before))
    return "\n".join([*other, *filler, *before, "    " + statement, ""]).encode()


def raises_source(
    *,
    call_helper: bool = True,
    alias: str = "",
    with_line: int = 207,
    with_body: tuple[str, ...] = ("action()",),
    pytest_import: str = "import pytest",
    first_statement: str = "",
) -> bytes:
    """A module whose ``refused`` helper opens ``pytest.raises`` at ``with_line`` (207)."""
    imported = "GroundingContractError" + (f" as {alias}" if alias else "")
    head = [pytest_import, "", f"from trader_domain.brain_grounding import {imported}", ""]
    before = ["def refused(action: object) -> object:"]
    if first_statement:
        before.append("    " + first_statement)
    helper = [
        *before,
        "    " + RAISES_STATEMENT,
        *("        " + line for line in with_body),
        "    return caught.value",
        "",
        "",
    ]
    body = "    refused(lambda: None)" if call_helper else "    pass"
    test = ["def test_pair() -> None:", body, ""]
    filler = ["# filler"] * (with_line - 1 - len(head) - len(before))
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


def raises_trace(
    message: str, *, statement: str = RAISES_STATEMENT, carets: tuple[str, ...] = (CARET,)
) -> str:
    return "\n".join(
        [
            f"{TEST_PATH}:212: in test_pair",
            "    refused(lambda: None)",
            f"{TEST_PATH}:207: in refused",
            f"    {statement}",
            *carets,
            "E   " + message,
        ]
    )


def bc06(message: str) -> tuple[OracleContract, bytes, str]:
    source = assert_source(485, STATEMENT)
    return (
        contract_for("BC06", ASSERT, 485, STATEMENT, source),
        source,
        assert_trace(485, STATEMENT, message),
    )


def bc02(message: str) -> tuple[OracleContract, bytes, str]:
    source = raises_source()
    return (
        contract_for("BC02", RAISES, 207, RAISES_STATEMENT, source),
        source,
        raises_trace(message),
    )


def raises_verdict(source: bytes, *, statement: str = RAISES_STATEMENT) -> NativeVerdict:
    contract = contract_for("BC02", RAISES, 207, statement, source)
    trace = raises_trace(NATIVE_RAISES, statement=statement)
    return match_native_first_oracle(contract, source, trace, trace, NATIVE_RAISES)


def refused_with(reason: str) -> NativeVerdict:
    return NativeVerdict(matched=False, reason=reason, variant="")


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


def _boom() -> int:
    message = "boom"
    raise ValueError(message)


def _one() -> int:
    return 1


def _refused_key() -> None:
    with pytest.raises(KeyError):
        pass


def _short_lines(caught: pytest.ExceptionInfo[BaseException]) -> list[str]:
    return str(caught.getrepr(style="short")).splitlines()


def test_running_pytest_highlight_at_the_first_character_has_four_spaces() -> None:
    """pytest 9.1.1 counts the line's newline as stripped, so the first column gets 4 spaces."""
    with pytest.raises(ValueError, match="boom") as caught:
        _boom() + _one()
    lines = _short_lines(caught)
    highlight = lines[lines.index("    _boom() + _one()") + 1]
    assert highlight == "    " + "^" * len("_boom()")
    contract, source, _ = bc02(NATIVE_RAISES)
    trace = raises_trace(NATIVE_RAISES, carets=(highlight,))
    verdict = match_native_first_oracle(contract, source, trace, trace, NATIVE_RAISES)
    assert verdict == NativeVerdict(matched=True, reason=MATCHED, variant=RAISES_SHORT_NAME)


def test_running_pytest_highlight_after_with_has_nine_spaces() -> None:
    """The BC02/BC04/BC05 shape: the raises call after ``with `` at indent four."""
    with pytest.raises(pytest.fail.Exception) as caught:
        _refused_key()
    lines = _short_lines(caught)
    header = lines.index("    with pytest.raises(KeyError):")
    assert lines[header + 1] == " " * 9 + "^" * len("pytest.raises(KeyError)")
    assert lines[header + 2 :] == ["E   Failed: DID NOT RAISE KeyError"]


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


def test_frame_pattern_must_match_a_whole_line() -> None:
    """A frame-like text inside the E line is not a frame (fullmatch, not search)."""
    message = "AssertionError: assert SystemExit('a.py:3: in b') is SystemExit('b')"
    contract, source, trace = bc06(message)
    verdict = match_native_first_oracle(contract, source, trace, trace, message)
    assert verdict == NativeVerdict(matched=True, reason=MATCHED, variant=ASSERT_CLASS_PREFIXED)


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
        ("assertion failed", "ASSERT_MESSAGE_NOT_NATIVE"),
        ("AssertionError: assertion failed", "ASSERT_MESSAGE_NOT_NATIVE"),
    ],
)
def test_assert_format_refusals(message: str, reason: str) -> None:
    contract, source, trace = bc06(message)
    verdict = match_native_first_oracle(contract, source, trace, trace, message)
    assert verdict == refused_with(reason)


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
    contract, source, trace = bc06(PREFIXED)
    lines = trace.split("\n")
    deeper = "\n".join([*lines[:2], "src/x.py:3: in helper", "    pass", *lines[2:]])
    other_statement = trace.replace("    " + STATEMENT, "    assert other")
    trailing = trace + "\nnot an error line"
    cases = {
        "FINAL_FRAME_MISMATCH": (deeper, deeper, PREFIXED),
        "TRACE_STATEMENT_MISMATCH": (other_statement, other_statement, PREFIXED),
        "ERROR_BLOCK_MISMATCH": (trailing, trailing, PREFIXED),
        "XML_TEXT_MISMATCH": (trace, trace + " ", PREFIXED),
        "XML_MESSAGE_MISMATCH": (trace, trace, PREFIXED + " "),
    }
    for reason, (longrepr, xml_text, xml_message) in cases.items():
        verdict = match_native_first_oracle(contract, source, longrepr, xml_text, xml_message)
        assert verdict == refused_with(reason)


@pytest.mark.parametrize(
    "frame",
    [
        f"{TEST_PATH}:485: in test_other",
        "tests/unit/brain/test_other.py:485: in test_pair",
        f"{TEST_PATH}:484: in test_pair",
    ],
)
def test_assert_final_frame_needs_its_path_line_and_function(frame: str) -> None:
    contract, source, trace = bc06(PREFIXED)
    swapped = trace.replace(f"{TEST_PATH}:485: in test_pair", frame)
    assert swapped != trace
    verdict = match_native_first_oracle(contract, source, swapped, swapped, PREFIXED)
    assert verdict == refused_with("FINAL_FRAME_MISMATCH")


@pytest.mark.parametrize(
    "frame",
    [
        f"{TEST_PATH}:207: in test_pair",
        "tests/unit/brain/test_other.py:207: in refused",
        f"{TEST_PATH}:208: in refused",
    ],
)
def test_raises_final_frame_needs_its_path_line_and_function(frame: str) -> None:
    contract, source, trace = bc02(NATIVE_RAISES)
    swapped = trace.replace(f"{TEST_PATH}:207: in refused", frame)
    assert swapped != trace
    verdict = match_native_first_oracle(contract, source, swapped, swapped, NATIVE_RAISES)
    assert verdict == refused_with("FINAL_FRAME_MISMATCH")


@pytest.mark.parametrize(
    "shown",
    ["    assert caught.value is original_copy", "    assert caught.value is original or x"],
)
def test_trace_statement_must_equal_the_contract_statement(shown: str) -> None:
    contract, source, trace = bc06(PREFIXED)
    swapped = trace.replace("    " + STATEMENT + "\n", shown + "\n")
    assert swapped != trace
    verdict = match_native_first_oracle(contract, source, swapped, swapped, PREFIXED)
    assert verdict == refused_with("TRACE_STATEMENT_MISMATCH")


def test_truncated_traces_are_verdicts_not_crashes() -> None:
    contract, source, _ = bc06(PREFIXED)
    frame = f"{TEST_PATH}:485: in test_pair"
    cases = [
        ("E   " + PREFIXED, PREFIXED, "FINAL_FRAME_MISMATCH"),
        (frame, PREFIXED, "TRACE_STATEMENT_MISMATCH"),
        (frame + "\n    " + contract.statement, "", "ERROR_BLOCK_MISMATCH"),
    ]
    for trace, message, reason in cases:
        verdict = match_native_first_oracle(contract, source, trace, trace, message)
        assert verdict == refused_with(reason)


@pytest.mark.parametrize(
    ("carets", "matched"),
    [
        ((), True),
        ((CARET,), True),
        (("     ^",), True),
        (("    ^^^^",), True),
        (("    ^",), True),
        (("   ^^^^",), False),
        (("^^^^",), False),
        (("    ",), False),
        (("         ~~~~~~~~~^^^^^^^^",), False),
        ((CARET, "         ^^^^"), False),
        (("         ^^^^ ",), False),
        (("\t^^^^",), False),
    ],
)
def test_caret_line_is_the_single_pytest_highlight_only(
    carets: tuple[str, ...], *, matched: bool
) -> None:
    """Four or more spaces then carets (pytest 9.1.1 code.py 1018-1020), at most one line."""
    contract, source, _ = bc02(NATIVE_RAISES)
    trace = raises_trace(NATIVE_RAISES, carets=carets)
    verdict = match_native_first_oracle(contract, source, trace, trace, NATIVE_RAISES)
    expected = (
        NativeVerdict(matched=True, reason=MATCHED, variant=RAISES_SHORT_NAME)
        if matched
        else refused_with("ERROR_BLOCK_MISMATCH")
    )
    assert verdict == expected


def test_source_refusals() -> None:
    contract, source, trace = bc06(PREFIXED)
    outside = assert_source(485, STATEMENT, holder="helper_only")
    outside_contract = contract_for("BC06", ASSERT, 485, contract.statement, outside)
    cases = [
        (contract, source + b"\n", "SOURCE_HASH_MISMATCH"),
        (replace(contract, selected_ast_sha256="0" * 64), source, "SELECTED_AST_MISMATCH"),
        (replace(contract, selected_name="test_absent"), source, "SELECTED_TEST_MISSING"),
        (replace(contract, statement="assert other"), source, "ASSERT_STATEMENT_MISMATCH"),
        (outside_contract, outside, "ASSERT_OUTSIDE_SELECTED_TEST"),
    ]
    for candidate, data, reason in cases:
        verdict = match_native_first_oracle(candidate, data, trace, trace, PREFIXED)
        assert verdict == refused_with(reason)


def test_oracle_line_selects_one_assert_among_several() -> None:
    source = assert_source(485, STATEMENT, extra_assert=True)
    contract = contract_for("BC06", ASSERT, 485, STATEMENT, source)
    trace = assert_trace(485, STATEMENT, PREFIXED)
    verdict = match_native_first_oracle(contract, source, trace, trace, PREFIXED)
    assert verdict == NativeVerdict(matched=True, reason=MATCHED, variant=ASSERT_CLASS_PREFIXED)
    shifted = assert_source(486, STATEMENT)
    shifted_contract = contract_for("BC06", ASSERT, 485, STATEMENT, shifted)
    verdict = match_native_first_oracle(shifted_contract, shifted, trace, trace, PREFIXED)
    assert verdict == refused_with("ASSERT_LINE_MISMATCH")


def test_raises_source_refusals() -> None:
    sources = {
        "SELECTED_TEST_SKIPS_HELPER": raises_source(call_helper=False),
        "RAISES_IMPORT_MISMATCH": raises_source(alias="Other"),
    }
    for reason, source in sources.items():
        assert raises_verdict(source) == refused_with(reason)


def test_selected_test_must_call_the_helper_itself() -> None:
    """Another call (here ``print``) in the selected test is not a call of ``refused``."""
    skipping = raises_source(call_helper=False)
    printing = skipping.replace(
        b"def test_pair() -> None:\n    pass", b"def test_pair() -> None:\n    print(refused)"
    )
    assert printing != skipping
    assert raises_verdict(printing) == refused_with("SELECTED_TEST_SKIPS_HELPER")


@pytest.mark.parametrize(
    "replacement",
    [b"class GroundingContractError(Exception): ...", IMPORT_LINE + b"; " + IMPORT_LINE],
)
def test_raises_needs_exactly_one_grounding_import(replacement: bytes) -> None:
    """A local shadow class (no import) or a duplicated import is not the pinned import."""
    original = raises_source()
    source = original.replace(IMPORT_LINE, replacement)
    assert source != original
    assert source.count(b"\n") == original.count(b"\n")
    assert raises_verdict(source) == refused_with("RAISES_IMPORT_MISMATCH")


@pytest.mark.parametrize(
    ("source", "reason"),
    [
        (raises_source(with_line=208), "RAISES_WITH_MISMATCH"),
        (raises_source(with_body=("action()", "action()")), "RAISES_WITH_MISMATCH"),
        (raises_source(first_statement='"""Doc."""'), "RAISES_WITH_MISMATCH"),
        (raises_source(pytest_import="import pytest as pt"), "RAISES_IMPORT_MISMATCH"),
        (raises_source(pytest_import="import os"), "RAISES_IMPORT_MISMATCH"),
    ],
)
def test_raises_helper_with_and_import_refusals(source: bytes, reason: str) -> None:
    assert raises_verdict(source) == refused_with(reason)


def test_raises_helper_must_exist() -> None:
    source = raises_source().replace(b"def refused(", b"def declined(")
    assert raises_verdict(source).reason == "RAISES_HELPER_MISSING"


def test_raises_contract_statement_must_be_the_source_header() -> None:
    other = "with pytest.raises(GroundingContractError) as other:"
    verdict = raises_verdict(raises_source(), statement=other)
    assert verdict == refused_with("RAISES_STATEMENT_MISMATCH")


@pytest.mark.parametrize("source", [b"def broken(:\n", b"\xff\xfe"])
def test_unparsable_source_is_a_verdict_not_a_crash(source: bytes) -> None:
    contract, _, trace = bc06(PREFIXED)
    contract = replace(contract, test_sha256=sha256_hex(source))
    verdict = match_native_first_oracle(contract, source, trace, trace, PREFIXED)
    assert verdict == refused_with("INVALID_SOURCE")


def test_unknown_contract_and_invalid_input_are_refused() -> None:
    contract, source, trace = bc06(PREFIXED)
    unknown = [
        replace(contract, case_id="BC07"),
        replace(contract, line=486),
        replace(contract, family=RAISES),
    ]
    for candidate in unknown:
        verdict = match_native_first_oracle(candidate, source, trace, trace, PREFIXED)
        assert verdict.reason == "UNKNOWN_FINITE_CONTRACT"
    as_bytes = cast("str", trace.encode())
    invalid = match_native_first_oracle(contract, source, as_bytes, trace, PREFIXED)
    boolean_line = match_native_first_oracle(
        replace(contract, line=True), source, trace, trace, PREFIXED
    )
    assert (invalid.reason, boolean_line.reason) == ("INVALID_INPUT", "INVALID_INPUT")


def test_each_non_text_input_alone_is_invalid_input() -> None:
    contract, source, trace = bc06(PREFIXED)
    calls = [
        (cast("bytes", source.decode()), trace, trace, PREFIXED),
        (source, trace, cast("str", trace.encode()), PREFIXED),
        (source, trace, trace, cast("str", PREFIXED.encode())),
    ]
    for data, longrepr, xml_text, xml_message in calls:
        verdict = match_native_first_oracle(contract, data, longrepr, xml_text, xml_message)
        assert verdict == refused_with("INVALID_INPUT")


@pytest.mark.parametrize(
    "field",
    [
        "case_id",
        "family",
        "test_path",
        "test_sha256",
        "selected_name",
        "selected_ast_sha256",
        "statement",
    ],
)
def test_each_contract_text_field_must_be_text(field: str) -> None:
    contract, source, trace = bc06(PREFIXED)
    bad = replace(contract, **{field: getattr(contract, field).encode()})
    verdict = match_native_first_oracle(bad, source, trace, trace, PREFIXED)
    assert verdict == refused_with("INVALID_INPUT")


# --- the legacy replay reproduces the official outcomes ------------------------------------


def fragment_replay(rule: str, rules: dict[str, str], longrepr: str) -> list[str]:
    """v1/v2 judged fragments of the longrepr only: the contract and the XML play no part."""
    contract = bc06(PREFIXED)[0]
    return legacy_rejections(rule, rules, contract, longrepr, "other xml text", "other message")


def v3_assert(longrepr: str, message: str, *, xml_text: str | None = None) -> list[str]:
    contract = bc06(PREFIXED)[0]
    xml = longrepr if xml_text is None else xml_text
    return legacy_rejections(LEGACY_V3, V3_ASSERT_RULES, contract, longrepr, xml, message)


def v3_raises(longrepr: str, message: str, *, xml_text: str | None = None) -> list[str]:
    contract = bc02(NATIVE_RAISES)[0]
    xml = longrepr if xml_text is None else xml_text
    return legacy_rejections(LEGACY_V3, V2_RULES, contract, longrepr, xml, message)


def test_legacy_v1_needs_the_class_literal_that_bare_assert_text_lacks() -> None:
    bare = assert_trace(154, "assert first != second", "assert 1 != 1")
    assert fragment_replay(LEGACY_V1, V1_RULES, bare) == ["class_fragment"]
    assert fragment_replay(LEGACY_V1, V1_RULES, bare + "\nE   AssertionError") == []


def test_legacy_v1_rejections_are_sorted() -> None:
    rules = {"statement_fragment": "absent one", "class_fragment": "absent two"}
    assert fragment_replay(LEGACY_V1, rules, "trace") == ["class_fragment", "statement_fragment"]


def test_legacy_v2_needs_the_qualified_repr_that_pytest_9_omits() -> None:
    short = raises_trace(NATIVE_RAISES)
    assert fragment_replay(LEGACY_V2, V2_RULES, short) == ["required_message_fragment"]
    assert fragment_replay(LEGACY_V2, V2_RULES, raises_trace(QUALIFIED)) == []


def test_legacy_v2_assert_branch_is_refused_not_replayed() -> None:
    """v2 judged AssertionError cases by its declared-assertion matcher, not by fragments."""
    bare = assert_trace(154, "assert first != second", "assert 1 != 1")
    for longrepr in (bare, bare + "\nE   AssertionError"):
        with pytest.raises(EvidenceError):
            fragment_replay(LEGACY_V2, V1_RULES, longrepr)


def test_legacy_v3_assert_rejects_the_class_prefix_only_on_format() -> None:
    assert v3_assert(assert_trace(485, STATEMENT, PREFIXED), PREFIXED) == ["assert_message_prefix"]
    assert v3_assert(assert_trace(485, STATEMENT, BARE), BARE) == []
    failed = "assertion failed"
    assert v3_assert(assert_trace(485, STATEMENT, failed), failed) == ["assert_message_prefix"]


def test_legacy_v3_assert_structure_is_replayed_from_the_text() -> None:
    """host_runner.py v3 lines 74-86: XML text, last frame (path, line) and next statement."""
    trace = assert_trace(485, STATEMENT, BARE)
    frame = f"{TEST_PATH}:485: in test_pair"
    assert v3_assert(trace, BARE, xml_text=trace + " ") == ["xml_text_differs"]
    for other in ("tests/other.py:485: in test_pair", f"{TEST_PATH}:484: in test_pair"):
        assert v3_assert(trace.replace(frame, other), BARE) == ["final_frame"]
    other_statement = trace.replace("    " + STATEMENT, "    assert other")
    assert v3_assert(other_statement, BARE) == ["statement"]
    assert v3_assert("E   " + BARE, BARE) == ["final_frame", "statement"]


def test_legacy_v3_replay_is_independent_of_the_native_verdict() -> None:
    """v3 compared (path, line) of the last frame, not its function: it would have credited a
    trace that the native matcher refuses."""
    contract, source, trace = bc06(BARE)
    renamed = trace.replace(f"{TEST_PATH}:485: in test_pair", f"{TEST_PATH}:485: in test_other")
    verdict = match_native_first_oracle(contract, source, renamed, renamed, BARE)
    assert verdict == refused_with("FINAL_FRAME_MISMATCH")
    assert v3_assert(renamed, BARE) == []


def test_legacy_v3_raises_replays_every_conjunct() -> None:
    """host_runner.py v3 lines 121-129, each conjunct alone."""
    native = raises_trace(NATIVE_RAISES)
    frame = f"{TEST_PATH}:207: in refused"
    assert v3_raises(native, NATIVE_RAISES) == []
    assert v3_raises(native, NATIVE_RAISES, xml_text=native + " ") == ["xml_text_differs"]
    assert v3_raises(native, QUALIFIED) == ["native_exact_message"]
    assert v3_raises(raises_trace(QUALIFIED), QUALIFIED) == [
        "last_error_line",
        "native_exact_message",
    ]
    assert v3_raises(native + "\nE   extra", NATIVE_RAISES) == ["last_error_line"]
    assert v3_raises(raises_trace("Other"), NATIVE_RAISES) == ["class_fragment", "last_error_line"]
    for other in (
        f"{TEST_PATH}:207: in test_pair",
        "tests/other.py:207: in refused",
        f"{TEST_PATH}:208: in refused",
        f"{TEST_PATH}:207:",
    ):
        assert v3_raises(native.replace(frame, other), NATIVE_RAISES) == ["final_frame"]
    other_header = native.replace("    " + RAISES_STATEMENT, "    with other:")
    assert v3_raises(other_header, NATIVE_RAISES) == ["statement"]
    assert v3_raises("", NATIVE_RAISES) == [
        "class_fragment",
        "final_frame",
        "last_error_line",
        "statement",
    ]


@pytest.mark.parametrize(
    "rules",
    [
        {},
        {**V2_RULES, "class_fragment": "Failed"},
        {**V3_ASSERT_RULES, "extra": "x"},
        {key: value for key, value in V2_RULES.items() if key != "required_message_fragment"},
    ],
)
def test_legacy_v3_refuses_rules_its_runner_would_not_accept(rules: dict[str, str]) -> None:
    contract, _, trace = bc02(NATIVE_RAISES)
    with pytest.raises(EvidenceError):
        legacy_rejections(LEGACY_V3, rules, contract, trace, trace, NATIVE_RAISES)


def test_unknown_legacy_rule_is_refused() -> None:
    contract, _, trace = bc06(BARE)
    with pytest.raises(EvidenceError):
        legacy_rejections("V9", V3_ASSERT_RULES, contract, trace, trace, BARE)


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
        verdict=refused_with("XML_TEXT_MISMATCH"),
    )
    assert credited["artifact_only_match_on_official_zero"] is False
    assert unverified["artifact_only_classification"] == ARTIFACT_UNVERIFIED
    assert unverified["legacy_replay_reproduces_official"] is False


GOOD_TOTALS = {
    "executed_once_only_cases": 6,
    "phase_reports_pinned": 18,
    "official_credited_kill_count": 3,
    "artifact_only_native_matches": 6,
    "legacy_replay_reproduces_official": 6,
}


def test_receipt_complete_needs_every_count() -> None:
    good = {"totals": GOOD_TOTALS, "original_artifacts_unchanged_after_pass": True}
    assert receipt_complete(good)
    assert not receipt_complete({**good, "original_artifacts_unchanged_after_pass": False})
    assert not receipt_complete(
        {**good, "totals": {**GOOD_TOTALS, "official_credited_kill_count": 6}}
    )
    assert not receipt_complete({**good, "totals": {**GOOD_TOTALS, "phase_reports_pinned": 17}})


@pytest.mark.parametrize("key", sorted(GOOD_TOTALS))
def test_receipt_complete_needs_each_count_exactly(key: str) -> None:
    good = {"totals": GOOD_TOTALS, "original_artifacts_unchanged_after_pass": True}
    assert not receipt_complete({**good, "totals": {**GOOD_TOTALS, key: GOOD_TOTALS[key] - 1}})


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
