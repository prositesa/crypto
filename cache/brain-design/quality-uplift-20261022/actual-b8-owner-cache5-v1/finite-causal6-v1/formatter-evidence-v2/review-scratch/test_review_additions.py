"""Reviewer additions (test strength, DQ-FINITE6-MATCHER): each test names the mutants it kills."""

from __future__ import annotations

import base64
import hashlib
import json
from typing import TYPE_CHECKING, cast
from xml.sax.saxutils import escape, quoteattr

import pytest
from tools import native_variant_matcher as m
from tools.native_variant_matcher import (
    ASSERT,
    ASSERT_CLASS_PREFIXED,
    LEGACY_V1,
    LEGACY_V3,
    MATCHED,
    RAISES,
    RAISES_SHORT_NAME,
    EvidenceError,
    NativeVerdict,
    OracleContract,
    ast_sha256,
    legacy_rejections,
    match_native_first_oracle,
    receipt_complete,
    sha256_hex,
)

if TYPE_CHECKING:
    from pathlib import Path

TEST_PATH = "tests/unit/brain/test_case.py"
NODEID = TEST_PATH + "::test_pair"
STATEMENT = "assert caught.value is original"
PREFIXED = "AssertionError: assert SystemExit('a') is SystemExit('b')"
RAISES_STATEMENT = "with pytest.raises(GroundingContractError) as caught:"
NATIVE_RAISES = "Failed: DID NOT RAISE GroundingContractError"
QUALIFIED = "Failed: DID NOT RAISE <class 'trader_domain.brain_grounding.GroundingContractError'>"


def _contract(case_id: str, family: str, line: int, statement: str, source: bytes) -> OracleContract:
    import ast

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


def assert_module(oracle_line: int, *, extra_assert: bool) -> bytes:
    """``test_pair`` holds STATEMENT at ``oracle_line``; optionally a second, earlier assert."""
    tail = ["def test_pair() -> None:", "    caught = original = object()"]
    if extra_assert:
        tail.append("    assert caught is original")
    filler = ["# filler"] * (oracle_line - 1 - len(tail))
    return "\n".join([*filler, *tail, "    " + STATEMENT, ""]).encode()


def assert_trace(message: str, line: int = 485, statement: str = STATEMENT) -> str:
    head = [f"{TEST_PATH}:{line}: in test_pair", f"    {statement}"]
    return "\n".join(head + ["E   " + part for part in message.split("\n")])


def raises_module(
    *,
    with_line: int = 207,
    with_body: tuple[str, ...] = ("action()",),
    pytest_import: str = "import pytest",
    first_statement: str | None = None,
) -> bytes:
    head = [pytest_import, "", "from trader_domain.brain_grounding import GroundingContractError", ""]
    before = ["def refused(action: object) -> object:"]
    if first_statement is not None:
        before.append("    " + first_statement)
    helper = [
        *before,
        "    " + RAISES_STATEMENT,
        *("        " + line for line in with_body),
        "    return caught.value",
        "",
        "",
    ]
    filler = ["# filler"] * (with_line - 1 - len(head) - len(before))
    test = ["def test_pair() -> None:", "    refused(lambda: None)", ""]
    return "\n".join(head + filler + helper + test).encode()


def raises_trace(
    message: str = NATIVE_RAISES,
    statement: str = RAISES_STATEMENT,
    carets: tuple[str, ...] = ("         ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^",),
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


def verdict_of(contract: OracleContract, source: bytes, trace: str, message: str) -> NativeVerdict:
    return match_native_first_oracle(contract, source, trace, trace, message)


# --- matcher structure ------------------------------------------------------------------------


def test_second_assert_in_selected_test_still_matches_and_wrong_line_is_refused() -> None:
    """Kills R03 (oracle-line filter removed from _assert_facts)."""
    source = assert_module(485, extra_assert=True)
    contract = _contract("BC06", ASSERT, 485, STATEMENT, source)
    assert verdict_of(contract, source, assert_trace(PREFIXED), PREFIXED) == NativeVerdict(
        matched=True, reason=MATCHED, variant=ASSERT_CLASS_PREFIXED
    )
    shifted = assert_module(486, extra_assert=False)
    shifted_contract = _contract("BC06", ASSERT, 485, STATEMENT, shifted)
    assert verdict_of(shifted_contract, shifted, assert_trace(PREFIXED), PREFIXED).reason == (
        "ASSERT_LINE_MISMATCH"
    )


def test_raises_with_and_import_refusals() -> None:
    """Kills R04, R05, R06, R07 (pinned helper/with/import checks)."""
    cases = {
        "wrong_line": raises_module(with_line=208),
        "extra_body": raises_module(with_body=("action()", "action()")),
        "docstring_first": raises_module(first_statement='"""Doc."""'),
        "aliased_pytest": raises_module(pytest_import="import pytest as pt"),
    }
    reasons = {
        name: verdict_of(_contract("BC02", RAISES, 207, RAISES_STATEMENT, src), src, raises_trace(), NATIVE_RAISES).reason
        for name, src in cases.items()
    }
    assert reasons == {
        "wrong_line": "RAISES_WITH_MISMATCH",
        "extra_body": "RAISES_WITH_MISMATCH",
        "docstring_first": "RAISES_WITH_MISMATCH",
        "aliased_pytest": "RAISES_IMPORT_MISMATCH",
    }
    plain = raises_module()
    good = verdict_of(_contract("BC02", RAISES, 207, RAISES_STATEMENT, plain), plain, raises_trace(), NATIVE_RAISES)
    assert good == NativeVerdict(matched=True, reason=MATCHED, variant=RAISES_SHORT_NAME)


def test_raises_contract_statement_must_be_the_source_header() -> None:
    """Kills R08: a contract and trace that agree with each other but not with the source."""
    source = raises_module()
    other = "with pytest.raises(GroundingContractError) as other:"
    contract = _contract("BC02", RAISES, 207, other, source)
    verdict = verdict_of(contract, source, raises_trace(statement=other), NATIVE_RAISES)
    assert verdict == NativeVerdict(matched=False, reason="RAISES_STATEMENT_MISMATCH", variant="")


def test_unparsable_source_is_a_verdict_not_a_crash() -> None:
    """Kills R09 (SyntaxError escaping _parse_source)."""
    for source in (b"def broken(:\n", b"\xff\xfe"):
        contract = OracleContract(
            case_id="BC06",
            family=ASSERT,
            test_path=TEST_PATH,
            test_sha256=sha256_hex(source),
            selected_name="test_pair",
            selected_ast_sha256="0" * 64,
            line=485,
            statement=STATEMENT,
        )
        verdict = verdict_of(contract, source, assert_trace(PREFIXED), PREFIXED)
        assert verdict.reason == "INVALID_SOURCE"


def test_truncated_traces_are_verdicts_not_crashes() -> None:
    """Kills R10, R13, R14 (empty-list guards in _check_trace)."""
    source = assert_module(485, extra_assert=False)
    contract = _contract("BC06", ASSERT, 485, STATEMENT, source)
    frame = f"{TEST_PATH}:485: in test_pair"
    cases = [
        ("E   " + PREFIXED, PREFIXED, "FINAL_FRAME_MISMATCH"),
        (frame, PREFIXED, "TRACE_STATEMENT_MISMATCH"),
        (frame + "\n    " + STATEMENT, "", "ERROR_BLOCK_MISMATCH"),
    ]
    for trace, message, reason in cases:
        assert verdict_of(contract, source, trace, message) == NativeVerdict(
            matched=False, reason=reason, variant=""
        )


def test_caret_lines_tilde_and_repeated_are_skipped() -> None:
    """Kills R11, R12 (or narrow _CARET to the single ^ line the six traces show, and test that)."""
    source = raises_module()
    contract = _contract("BC02", RAISES, 207, RAISES_STATEMENT, source)
    trace = raises_trace(carets=("         ~~~~~~~~~^^^^^^^^", "         ^^^^"))
    assert verdict_of(contract, source, trace, NATIVE_RAISES).matched


def test_non_text_inputs_are_invalid_input_one_at_a_time() -> None:
    """Kills R01, R02 (source type and every text argument checked)."""
    source = assert_module(485, extra_assert=False)
    contract = _contract("BC06", ASSERT, 485, STATEMENT, source)
    trace = assert_trace(PREFIXED)
    as_bytes = cast("str", trace.encode())
    calls = [
        (contract, cast("bytes", source.decode()), trace, trace, PREFIXED),
        (contract, source, trace, as_bytes, PREFIXED),
        (contract, source, trace, trace, cast("str", PREFIXED.encode())),
    ]
    for args in calls:
        assert match_native_first_oracle(*args).reason == "INVALID_INPUT"


def test_assert_word_without_space_is_not_native() -> None:
    """Kills R15."""
    source = assert_module(485, extra_assert=False)
    contract = _contract("BC06", ASSERT, 485, STATEMENT, source)
    message = "assertion failed"
    verdict = verdict_of(contract, source, assert_trace(message), message)
    assert verdict.reason == "ASSERT_MESSAGE_NOT_NATIVE"


# --- legacy replay fidelity (host_runner v3 lines 121-129, v1 line 216) ----------------------


def test_legacy_v3_raises_needs_every_conjunct() -> None:
    """Kills R16, R17, R18."""
    rules = {"class_fragment": "Failed: DID NOT RAISE"}
    assert legacy_rejections(LEGACY_V3, rules, raises_trace(QUALIFIED), QUALIFIED) == [
        "native_exact_message"
    ]
    trailing = raises_trace() + "\nE   extra"
    assert legacy_rejections(LEGACY_V3, rules, trailing, NATIVE_RAISES) == ["native_exact_message"]
    absent = {"class_fragment": "Failed: DID NOT RAISE <class"}
    assert legacy_rejections(LEGACY_V3, absent, raises_trace(), NATIVE_RAISES) == [
        "native_exact_message"
    ]


def test_legacy_v1_rejections_are_sorted() -> None:
    """Kills R19."""
    rules = {"statement_fragment": "absent one", "class_fragment": "absent two"}
    assert legacy_rejections(LEGACY_V1, rules, "trace", "") == ["class_fragment", "statement_fragment"]


def test_receipt_complete_needs_each_remaining_count() -> None:
    """Kills R20, R21, R22."""
    totals = {
        "executed_once_only_cases": 6,
        "phase_reports_pinned": 18,
        "official_credited_kill_count": 3,
        "artifact_only_native_matches": 6,
        "legacy_replay_reproduces_official": 6,
    }
    good = {"totals": totals, "original_artifacts_unchanged_after_pass": True}
    for key in ("executed_once_only_cases", "artifact_only_native_matches", "legacy_replay_reproduces_official"):
        assert not receipt_complete({**good, "totals": {**totals, key: 5}})


# --- archive reader primitives ----------------------------------------------------------------


def test_reader_enforces_pin_containment_and_detects_later_change(tmp_path: Path) -> None:
    """Kills A01, A02, A03."""
    root = tmp_path / "root"
    root.mkdir()
    (root / "a.txt").write_bytes(b"x")
    (tmp_path / "outside.txt").write_bytes(b"o")
    reader = m._Reader(root)
    with pytest.raises(EvidenceError):
        reader.raw("a.txt", "0" * 64)
    with pytest.raises(EvidenceError):
        reader.raw("../outside.txt", sha256_hex(b"o"))
    reader = m._Reader(root)
    assert reader.raw("a.txt", sha256_hex(b"x")) == b"x"
    assert reader.unchanged() is True
    (root / "a.txt").write_bytes(b"y")
    assert reader.unchanged() is False
    with pytest.raises(EvidenceError):
        reader.raw("a.txt", sha256_hex(b"y"))


def test_json_reading_is_exact_and_unique_keyed() -> None:
    """Kills A04, A05."""
    with pytest.raises(EvidenceError):
        m._exact_json(b'{"a": 1}\n', {"a": 1})
    m._exact_json(b'{\n  "a": 1\n}\n', {"a": 1})
    for raw in (b'{"a": 1, "a": 2}', b'{"a": NaN}'):
        with pytest.raises(EvidenceError):
            m._parse_json(raw)


def test_stdout_proof_needs_exactly_one_result_line() -> None:
    """Kills A22."""
    line = b"B8_CAUSAL6_RESULT " + json.dumps(
        {"a": 1, "junit_raw_base64": base64.b64encode(b"<x/>").decode()}
    ).encode()
    assert m._stdout_proof(b"head\n" + line + b"\n") == ({"a": 1}, b"<x/>")
    with pytest.raises(EvidenceError):
        m._stdout_proof(line + b"\n" + line + b"\n")


def _junit(nodeid_name: str = "test_pair", *, failure_outside: bool = False) -> bytes:
    failure = '<failure message="m">t</failure>'
    case = f'<testcase classname="tests.unit.brain.test_case" name="{nodeid_name}">'
    body = case + "</testcase>" + failure if failure_outside else case + failure + "</testcase>"
    return f"<testsuites><testsuite>{body}</testsuite></testsuites>".encode()


def test_junit_failure_identity_and_parent() -> None:
    """Kills A10, A25."""
    assert m._junit_failure(_junit(), NODEID) == ("t", "m")
    for raw in (_junit("test_other"), _junit(failure_outside=True)):
        with pytest.raises(EvidenceError):
            m._junit_failure(raw, NODEID)


def _phases(call_outcome: str = "failed") -> dict[str, object]:
    return {
        "collected_unique_nodeids": [NODEID],
        "collection_errors": [],
        "deselected": [],
        "phase_reports": [
            {"longrepr": None, "nodeid": NODEID, "outcome": "passed", "when": "setup"},
            {"longrepr": "x", "nodeid": NODEID, "outcome": call_outcome, "when": "call"},
            {"longrepr": None, "nodeid": NODEID, "outcome": "passed", "when": "teardown"},
        ],
    }


def test_phase_report_shape_is_enforced() -> None:
    """Kills A11."""
    assert len(m._phase_reports(_phases(), NODEID)) == 3
    with pytest.raises(EvidenceError):
        m._phase_reports(_phases("passed"), NODEID)


@pytest.mark.parametrize(
    ("module", "expected"),
    [
        ("class GroundingContractError(Exception):\n    pass\n", True),
        ("class GroundingContractError(Exception):\n    pass\nGroundingContractError = ValueError\n", False),
        ("from x import Y as GroundingContractError\nclass GroundingContractError(Exception):\n    pass\n", False),
        ("class Other(Exception):\n    pass\n", False),
    ],
)
def test_defines_class(module: str, expected: bool) -> None:
    """Kills A12, A13."""
    assert m._defines_class(module.encode(), "GroundingContractError") is expected


def test_official_facts_cross_check() -> None:
    """Kills A14, A24."""
    receipt = {"first_oracle_functional_kill": False, "classification": "UNEXPECTED_CALL_FAILURE_ZERO_KILL_STOP"}
    files = m._CaseFiles(receipt, "r" * 64, {}, "p", "s", "", "", "")
    row = {"case_id": "BC01", "receipt_sha256": "r" * 64, "classification": receipt["classification"], "kill": False}
    assert m._official_facts({"cases": [row]}, files, "BC01") == (receipt["classification"], False)
    for bad in ({**row, "kill": True}, {**row, "receipt_sha256": "q" * 64}):
        with pytest.raises(EvidenceError):
            m._official_facts({"cases": [bad]}, files, "BC01")


def test_phase_pins_are_independent_canonical_hashes() -> None:
    """Kills A16."""
    proof = _phases()
    files = m._CaseFiles({}, "r", proof, "p/proof.json", "s", "", "", "")
    pins = m._phase_pins("BC01", files)
    for pin, report in zip(pins, cast("list[dict[str, object]]", proof["phase_reports"]), strict=True):
        text = json.dumps(report, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        assert pin["report_canonical_sha256"] == hashlib.sha256(text.encode()).hexdigest()


def test_output_target_never_overwrites(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Kills A21."""
    monkeypatch.setattr(m, "__file__", str(tmp_path / "tool.py"))
    (tmp_path / "taken.json").write_bytes(b"{}")
    assert m._output_target("taken.json") is None
    assert m._output_target("fresh.json") == tmp_path / "fresh.json"


# --- one synthetic bundle through _case_files ---------------------------------------------------

_LONGREPR = assert_trace(PREFIXED)


def _write_bundle(root: Path, tamper: str = "") -> dict[str, object]:
    junit_lr = escape(_LONGREPR)
    junit = (
        '<testsuites><testsuite><testcase classname="tests.unit.brain.test_case" name="test_pair">'
        f"<failure message={quoteattr(PREFIXED)}>{junit_lr}</failure></testcase></testsuite></testsuites>"
    ).encode()
    proof = {**_phases(), "junit_raw_sha256": sha256_hex(junit)}
    proof["phase_reports"][1]["longrepr"] = _LONGREPR  # type: ignore[index]
    receipt: dict[str, object] = {
        "case_id": "BC01",
        "exit": 1,
        "timed_out": False,
        "metadata_errors": [],
        "later_assertions_credit": False,
        "first_oracle_longrepr": _LONGREPR + (" " if tamper == "receipt_longrepr" else ""),
        "proof": {**proof, "extra": 1} if tamper == "receipt_proof" else proof,
    }
    version = "9.1.0" if tamper == "version" else "9.1.1"
    printed = {**proof, "junit_raw_base64": base64.b64encode(junit).decode()}
    stdout = (
        f"platform linux -- Python 3.14.8, pytest-{version}, pluggy-1.6.0 -- /opt/venv/bin/python\n"
        f"{NODEID} FAILED [100%]\n"
    ).encode() + b"B8_CAUSAL6_RESULT " + json.dumps(printed).encode() + b"\n"
    proof_raw = (json.dumps(proof) if tamper == "compact" else json.dumps(proof, indent=2)) + "\n"
    contents = {name: b"filler " + name.encode() for name in m._BUNDLE}
    contents.update(
        {
            "receipt.json": (json.dumps(receipt, indent=2) + "\n").encode(),
            "proof.json": proof_raw.encode(),
            "junit.xml": junit + (b" " if tamper == "junit" else b""),
            "stdout.txt": stdout,
        }
    )
    for name, data in contents.items():
        path = root / "ep" / "BC01" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    artifacts = {f"BC01/{name}": sha256_hex(data) for name, data in contents.items()}
    if tamper == "bundle_set":
        artifacts.pop("BC01/owned-query-stderr.txt")
    return {"case_id": "BC01", "receipt_sha256": artifacts["BC01/receipt.json"], "raw_artifacts": artifacts}


@pytest.mark.parametrize(
    "tamper", ["compact", "receipt_proof", "junit", "version", "receipt_longrepr", "bundle_set"]
)
def test_case_files_refuses_each_repinned_tamper(tmp_path: Path, tamper: str) -> None:
    """Kills A04, A06, A07, A08, A09, A23: each tamper is re-pinned, so only the semantic check stops it."""
    epoch = m._Epoch("ep", "peer.json", "0" * 64, ("BC01",), LEGACY_V1)
    good = m._case_files(m._Reader(tmp_path / "good"), epoch, _write_bundle(tmp_path / "good"), NODEID)
    assert (good.longrepr, good.xml_message) == (_LONGREPR, PREFIXED)
    with pytest.raises(EvidenceError):
        m._case_files(m._Reader(tmp_path / "bad"), epoch, _write_bundle(tmp_path / "bad", tamper), NODEID)

