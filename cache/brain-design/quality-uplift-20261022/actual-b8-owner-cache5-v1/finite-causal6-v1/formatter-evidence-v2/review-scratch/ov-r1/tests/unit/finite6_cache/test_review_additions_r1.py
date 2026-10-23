"""Reviewer round 2 (test strength) proposals for DQ-FINITE6-MATCHER r1.

Each test names the reviewer mutant(s) of review-scratch/finite6_review_mutate_r1.py it kills.
They reuse the r1 helpers of the two engineer test modules and pass on the unmodified r1 matcher.
"""

from __future__ import annotations

import json
from dataclasses import replace
from typing import TYPE_CHECKING, cast

import pytest
from tools import native_variant_matcher as m
from tools.native_variant_matcher import (
    ARTIFACT_MATCH,
    ARTIFACT_UNVERIFIED,
    ASSERT,
    EXIT_COMPLETE,
    EXIT_INCOMPLETE,
    EXIT_REFUSED,
    LEGACY_V1,
    LEGACY_V3,
    EvidenceError,
    NativeVerdict,
    match_native_first_oracle,
    sha256_hex,
)

from tests.unit.finite6_cache import test_native_variant_archive as arch
from tests.unit.finite6_cache import test_native_variant_matcher as mt

if TYPE_CHECKING:
    from pathlib import Path

TEST_PATH = arch.TEST_PATH
NODEID = arch.NODEID
PREFIXED = arch.PREFIXED
FRAME_485 = f"{TEST_PATH}:485: in test_pair"
FRAME_207 = f"{TEST_PATH}:207: in refused"


def refused(reason: str) -> NativeVerdict:
    return NativeVerdict(matched=False, reason=reason, variant="")


# --- P01/P02/P03: the final frame must name path, line AND function --------------------------


@pytest.mark.parametrize(
    "frame",
    [
        f"{TEST_PATH}:485: in test_other",  # P01 function
        "tests/unit/brain/test_other.py:485: in test_pair",  # P02 path
        f"{TEST_PATH}:484: in test_pair",  # P03 line
    ],
)
def test_assert_final_frame_must_name_path_line_and_function(frame: str) -> None:
    contract, source, trace = mt.bc06(PREFIXED)
    wrong = trace.replace(FRAME_485, frame)
    verdict = match_native_first_oracle(contract, source, wrong, wrong, PREFIXED)
    assert verdict == refused("FINAL_FRAME_MISMATCH")


@pytest.mark.parametrize(
    "frame",
    [
        f"{TEST_PATH}:207: in test_pair",
        "tests/unit/brain/test_other.py:207: in refused",
        f"{TEST_PATH}:208: in refused",
    ],
)
def test_raises_final_frame_must_name_path_line_and_helper(frame: str) -> None:
    contract, source, trace = mt.bc02(mt.NATIVE_RAISES)
    wrong = trace.replace(FRAME_207, frame)
    verdict = match_native_first_oracle(contract, source, wrong, wrong, mt.NATIVE_RAISES)
    assert verdict == refused("FINAL_FRAME_MISMATCH")


# --- P04: the trace statement line is the statement exactly, not a superstring --------------


@pytest.mark.parametrize(
    "shown", ["assert caught.value is original_copy", "assert caught.value is original or x"]
)
def test_trace_statement_must_equal_the_contract_statement(shown: str) -> None:
    contract, source, trace = mt.bc06(PREFIXED)
    wrong = trace.replace("    " + contract.statement, "    " + shown)
    verdict = match_native_first_oracle(contract, source, wrong, wrong, PREFIXED)
    assert verdict == refused("TRACE_STATEMENT_MISMATCH")


# --- P05: frame-shaped TEXT inside the E block is not a frame (positive) --------------------


def test_e_block_with_frame_shaped_text_still_matches() -> None:
    message = "AssertionError: assert SystemExit('a.py:3: in b') is SystemExit('b')"
    contract, source, trace = mt.bc06(message)
    verdict = match_native_first_oracle(contract, source, trace, trace, message)
    assert verdict.matched


# --- P06/P07: raises source structure --------------------------------------------------------


def test_selected_test_calling_something_else_skips_the_helper() -> None:
    source = mt.raises_source(call_helper=False).replace(
        b"def test_pair() -> None:\n    pass", b"def test_pair() -> None:\n    print(refused)"
    )
    assert mt.raises_verdict(source) == refused("SELECTED_TEST_SKIPS_HELPER")


@pytest.mark.parametrize(
    "replacement",
    [
        b"class GroundingContractError(Exception): ...",  # import absent, local shadow class
        (  # duplicate import
            b"from trader_domain.brain_grounding import GroundingContractError; "
            b"from trader_domain.brain_grounding import GroundingContractError"
        ),
    ],
)
def test_grounding_import_must_be_present_exactly_once(replacement: bytes) -> None:
    line = b"from trader_domain.brain_grounding import GroundingContractError"
    source = mt.raises_source().replace(line, replacement)
    assert mt.raises_verdict(source) == refused("RAISES_IMPORT_MISMATCH")


# --- P08: a parametrized nodeid selects the function without its id --------------------------


def test_contract_strips_the_parametrize_id(tmp_path: Path) -> None:
    source = arch.assert_module()
    relative = f"mutants/BC06/source/{TEST_PATH}"
    arch.write_all(tmp_path, {relative: source})
    case = {
        "nodeid": NODEID + "[exchange-SystemExit]",
        "selected_test_AST_sha256": arch.selected_ast(source),
        "first_oracle_rules": {"statement_fragment": arch.STATEMENT},
    }
    pins = {relative: sha256_hex(source)}
    contract, data = m._contract(m._Reader(tmp_path), pins, case, "BC06")
    assert contract.selected_name == "test_pair"
    verdict = match_native_first_oracle(
        contract, data, arch.ASSERT_TRACE, arch.ASSERT_TRACE, PREFIXED
    )
    assert verdict.matched


# --- P09: every contract text field is type-checked ------------------------------------------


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
def test_each_non_text_contract_field_is_invalid_input(field: str) -> None:
    contract, source, trace = mt.bc06(PREFIXED)
    bad = replace(contract, **{field: getattr(contract, field).encode()})
    verdict = match_native_first_oracle(bad, source, trace, trace, PREFIXED)
    assert verdict == refused("INVALID_INPUT")


# --- P10/P11: the word "assert" must be followed by a space -----------------------------------


def test_class_prefixed_message_needs_the_assert_word() -> None:
    message = "AssertionError: assertion failed"
    contract, source, trace = mt.bc06(message)
    verdict = match_native_first_oracle(contract, source, trace, trace, message)
    assert verdict == refused("ASSERT_MESSAGE_NOT_NATIVE")


def test_legacy_v3_assert_prefix_needs_the_space() -> None:
    """host_runner.py v3 line 77: ``startswith("assert ")``."""
    rules = {"class_fragment": "AssertionError"}
    assert m.legacy_rejections(LEGACY_V3, rules, "", "assertion failed") == [
        "assert_message_prefix"
    ]


# --- P12-P15: totals are counted from the rows -----------------------------------------------


def test_totals_count_rows_not_constants() -> None:
    rows: list[dict[str, object]] = [
        {
            "case_id": "BC01",
            "official_first_oracle_functional_kill": False,
            "artifact_only_classification": ARTIFACT_UNVERIFIED,
            "artifact_only_match_on_official_zero": False,
            "legacy_replay_reproduces_official": False,
        },
        {
            "case_id": "BC03",
            "official_first_oracle_functional_kill": True,
            "artifact_only_classification": ARTIFACT_MATCH,
            "artifact_only_match_on_official_zero": False,
            "legacy_replay_reproduces_official": True,
        },
    ]
    totals = m._totals(rows, [{}] * 6)
    assert totals["official_credited_kill_count"] == 1
    assert totals["artifact_only_native_matches"] == 1
    assert totals["legacy_replay_reproduces_official"] == 1
    assert totals["artifact_only_matches_on_official_zero"] == []
    assert totals["executed_once_only_cases"] == 2
    assert totals["phase_reports_pinned"] == 6


def test_synthetic_archive_totals(tmp_path: Path) -> None:
    assert arch.build_archive(tmp_path / "a").classify()["totals"] == {
        "executed_once_only_cases": 2,
        "phase_reports_pinned": 6,
        "official_credited_kills": ["BC03", "BC04", "BC05"],
        "official_credited_kill_count": 1,
        "official_zero_credit_retained": ["BC01", "BC02", "BC06"],
        "artifact_only_native_matches": 2,
        "artifact_only_matches_on_official_zero": ["BC06"],
        "legacy_replay_reproduces_official": 2,
    }
    rebound = cast(
        "dict[str, object]", arch.build_archive(tmp_path / "b", "rebind").classify()["totals"]
    )
    assert rebound["artifact_only_native_matches"] == 1
    assert rebound["legacy_replay_reproduces_official"] == 1


# --- P16: a file changed during the pass is reported ------------------------------------------


def test_receipt_reports_an_archive_file_changed_during_the_pass(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    archive = arch.build_archive(tmp_path)
    original = m._check_terminal_pin

    def changing(pins: dict[str, object], directory: str, sha: str) -> None:
        (tmp_path / "aggregate.json").write_bytes(b"{}\n")  # already read and pinned
        original(pins, directory, sha)

    monkeypatch.setattr(m, "_check_terminal_pin", changing)
    receipt = archive.classify()
    assert receipt["original_artifacts_unchanged_after_pass"] is False
    assert not m.receipt_complete(receipt)


# --- P17-P22: receipt rows and phase pins carry the right hashes ---------------------------


def test_synthetic_archive_row_and_pin_contents(tmp_path: Path) -> None:
    archive = arch.build_archive(tmp_path)
    receipt = archive.classify()
    rows = arch.rows_of(receipt)
    for case_id, row in rows.items():
        base = tmp_path / arch.EPOCH_DIR / case_id
        assert row["official_receipt_sha256"] == sha256_hex((base / "receipt.json").read_bytes())
        assert (row["epoch"], row["legacy_rule"]) == (arch.EPOCH_DIR, LEGACY_V3)
    bc06 = rows["BC06"]
    assert bc06["xml_message_sha256"] == sha256_hex(PREFIXED.encode())
    assert bc06["longrepr_sha256"] == sha256_hex(arch.ASSERT_TRACE.encode())
    assert bc06["xml_message_first_line_head"] == PREFIXED[:60]
    assert (bc06["family"], bc06["first_oracle_line"], bc06["statement"]) == (
        ASSERT,
        485,
        arch.STATEMENT,
    )
    pins = cast("list[dict[str, object]]", receipt["phase_report_pins"])
    for pin in pins:
        proof = tmp_path / arch.EPOCH_DIR / cast("str", pin["case_id"]) / "proof.json"
        assert pin["proof_sha256"] == sha256_hex(proof.read_bytes())
        assert pin["proof_path"] == f"{arch.EPOCH_DIR}/{pin['case_id']}/proof.json"
    assert [(p["index"], p["when"], p["outcome"]) for p in pins[:3]] == [
        (0, "setup", "passed"),
        (1, "call", "failed"),
        (2, "teardown", "passed"),
    ]


def test_v1_replay_row_names_its_rule(tmp_path: Path) -> None:
    archive = arch.build_archive(tmp_path)
    epoch = replace(archive.epochs[0], legacy_rule=LEGACY_V1)
    receipt = replace(archive, epochs=(epoch,)).classify()
    assert arch.rows_of(receipt)["BC06"]["legacy_rule"] == LEGACY_V1


# --- P23/P24/P25: plan and peer agreement and uniqueness ------------------------------------


def test_plan_contract_path_and_sha_must_agree() -> None:
    contract, _, _ = mt.bc06(PREFIXED)
    official: dict[str, object] = {
        "path": contract.test_path,
        "sha256": contract.test_sha256,
        "line": contract.line,
        "statement": contract.statement,
    }
    assert m._plan_contract_agrees(official, contract) is True
    assert m._plan_contract_agrees(None, contract) is None
    for key, value in (("path", "tests/other.py"), ("sha256", "0" * 64)):
        with pytest.raises(EvidenceError):
            m._plan_contract_agrees({**official, key: value}, contract)


def test_plan_case_must_be_unique() -> None:
    entry = {"id": "BC06", "assertion_source_contract": {"path": "p"}}
    assert m._official_contract({"cases": [entry]}, "BC06") == {"path": "p"}
    for cases in ([entry, entry], []):
        with pytest.raises(EvidenceError):
            m._official_contract({"cases": cases}, "BC06")


def test_duplicate_peer_row_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    original = arch.dumps

    def duplicating(value: object) -> bytes:
        if isinstance(value, dict) and "rows" in value:
            rows = cast("list[object]", value["rows"])
            value = {**value, "rows": [*rows, rows[0]]}
        return original(value)

    monkeypatch.setattr(arch, "dumps", duplicating)
    archive = arch.build_archive(tmp_path)  # re-pinned: the peer sha is of the duplicated bytes
    with pytest.raises(EvidenceError):
        archive.classify()


# --- P26/P27: proof collection facts -------------------------------------------------------------


@pytest.mark.parametrize(
    "extra",
    [
        {"collected_unique_nodeids": [NODEID, NODEID + "x"]},
        {"collected_unique_nodeids": []},
        {"collection_errors": ["ImportError"]},
    ],
)
def test_phase_reports_need_one_collected_node_and_no_collection_error(
    extra: dict[str, object],
) -> None:
    with pytest.raises(EvidenceError):
        m._phase_reports({**arch.phases("x"), **extra}, NODEID)


# --- P28-P32: JUnit shape ------------------------------------------------------------------------


CASE = '<testcase classname="tests.unit.brain.test_case" name="test_pair">'


@pytest.mark.parametrize(
    "body",
    [
        CASE + '<failure message="m">t</failure></testcase><error message="e">x</error>',
        CASE + '<failure message="m">t</failure></testcase><skipped message="s"/>',
        CASE + '<failure message="m">t</failure><failure message="n">u</failure></testcase>',
        CASE + '<failure message="m">t</failure></testcase><testcase classname="a" name="b"/>',
        CASE + "<failure>t</failure></testcase>",
    ],
)
def test_junit_needs_one_case_one_failure_with_message_and_nothing_else(body: str) -> None:
    raw = f"<testsuites><testsuite>{body}</testsuite></testsuites>".encode()
    with pytest.raises(EvidenceError):
        m._junit_failure(raw, NODEID)


# --- P33/P34: re-pinned bundle edits --------------------------------------------------------------


def _repinned_case_files(root: Path, name: str, edit: bytes) -> m._CaseFiles:
    spec = arch.bc06()
    files = arch.bundle(spec, {}, "")
    files[name] = edit or files[name]
    arch.write_all(root / "ep" / spec.case_id, files)
    epoch = m._Epoch("ep", "peer.json", arch.ZERO_SHA, ("BC06",), LEGACY_V3)
    return m._case_files(m._Reader(root), epoch, arch.peer_row(spec.case_id, files, ""), NODEID)


def test_receipt_json_must_be_the_host_runner_bytes(tmp_path: Path) -> None:
    files = arch.bundle(arch.bc06(), {}, "")
    compact = (json.dumps(json.loads(files["receipt.json"])) + "\n").encode()
    with pytest.raises(EvidenceError):
        _repinned_case_files(tmp_path, "receipt.json", compact)


def test_stdout_must_name_python_3_14_8(tmp_path: Path) -> None:
    files = arch.bundle(arch.bc06(), {}, "")
    other = files["stdout.txt"].replace(b"Python 3.14.8", b"Python 3.13.9")
    with pytest.raises(EvidenceError):
        _repinned_case_files(tmp_path, "stdout.txt", other)


# --- P35/P36: the raised-class definition -----------------------------------------------------


@pytest.mark.parametrize(
    ("module", "expected"),
    [
        (b"from x import GroundingContractError\n" + arch.GROUNDING, False),  # P35
        (
            arch.GROUNDING + b"\n\ndef f() -> None:\n    raise GroundingContractError('x')\n",
            True,
        ),  # P36
    ],
)
def test_defines_class_import_rebind_and_plain_use(module: bytes, *, expected: bool) -> None:
    assert m._defines_class(module, "GroundingContractError") is expected


# --- P37-P42: CLI ------------------------------------------------------------------------------


def test_output_name_is_matched_whole(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(m, "__file__", str(tmp_path / "tool.py"))
    for name in ("x.json/../../escape.json", "x.json.py", "x.json "):
        assert m._output_target(name) is None


def test_cli_writes_the_sorted_receipt_and_reports_its_status(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(m, "__file__", str(tmp_path / "tool.py"))
    partial = {
        "totals": {"executed_once_only_cases": 2},
        "z": 1,
        "a": 2,
        "original_artifacts_unchanged_after_pass": True,
    }
    monkeypatch.setattr(m, "classify_archive", lambda _root: partial)
    assert m.main(["--write", "r.json", str(tmp_path)]) == EXIT_INCOMPLETE
    body = (tmp_path / "r.json").read_bytes()
    assert body == (json.dumps(partial, indent=2, sort_keys=True) + "\n").encode()
    assert json.loads(capsys.readouterr().out) == {
        "status": "INCOMPLETE",
        "receipt_sha256": sha256_hex(body),
        "written": "r.json",
        "totals": partial["totals"],
        "unchanged": True,
    }
    complete = {"totals": mt.GOOD_TOTALS, "original_artifacts_unchanged_after_pass": True}
    monkeypatch.setattr(m, "classify_archive", lambda _root: complete)
    assert m.main([str(tmp_path)]) == EXIT_COMPLETE
    assert json.loads(capsys.readouterr().out)["status"] == "COMPLETE"


def test_cli_turns_an_os_error_into_evidence_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def failing(_root: object) -> dict[str, object]:
        raise PermissionError

    monkeypatch.setattr(m, "classify_archive", failing)
    assert m.main([str(tmp_path)]) == EXIT_REFUSED
    assert json.loads(capsys.readouterr().out) == {"status": "EVIDENCE_REFUSED"}
