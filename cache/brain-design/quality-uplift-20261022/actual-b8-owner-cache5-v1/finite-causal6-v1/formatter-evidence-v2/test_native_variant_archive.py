"""Unit tests of the finite6 archive reader: pinned reads, raw bundles and a synthetic archive.

Every tamper below is RE-PINNED (the hashes are computed after the tamper), so only the semantic
check under test can stop it.
"""

from __future__ import annotations

import ast
import base64
import hashlib
import json
from dataclasses import dataclass
from typing import TYPE_CHECKING, cast
from xml.sax.saxutils import escape, quoteattr

import pytest
from tools import native_variant_matcher as m
from tools.native_variant_matcher import (
    ARTIFACT_MATCH,
    ARTIFACT_UNVERIFIED,
    ASSERT_CLASS_PREFIXED,
    LEGACY_V1,
    LEGACY_V3,
    MATCHED,
    OFFICIAL_KILL_CLASSIFICATION,
    RAISES_SHORT_NAME,
    EvidenceError,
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
ZERO_CLASSIFICATION = "UNEXPECTED_CALL_FAILURE_ZERO_KILL_STOP"
MODULE_PATH = "src/trader_domain/brain_grounding.py"
GROUNDING = b"class GroundingContractError(Exception):\n    pass\n"
EPOCH_DIR = "ep/v3"
ZERO_SHA = "0" * 64
ASSERT_TRACE = "\n".join([f"{TEST_PATH}:485: in test_pair", f"    {STATEMENT}", "E   " + PREFIXED])
RAISES_TRACE = "\n".join(
    [
        f"{TEST_PATH}:213: in test_pair",
        "    refused(lambda: None)",
        f"{TEST_PATH}:207: in refused",
        f"    {RAISES_STATEMENT}",
        "         " + "^" * 37,
        "E   " + NATIVE_RAISES,
    ]
)


RECEIPT_TAMPERS: dict[str, dict[str, object]] = {
    "receipt_exit": {"exit": 0},
    "receipt_timed_out": {"timed_out": None},
    "receipt_metadata": {"metadata_errors": ["OSError"]},
    "receipt_later_credit": {"later_assertions_credit": True},
    "receipt_case_id": {"case_id": "BC05"},
}


def dumps(value: object) -> bytes:
    """What the host runner wrote: ``json.dumps(value, indent=2)`` plus a newline."""
    return (json.dumps(value, indent=2) + "\n").encode()


def assert_module() -> bytes:
    tail = ["def test_pair() -> None:", "    caught = original = object()", "    " + STATEMENT, ""]
    return "\n".join(["# filler"] * (485 - 3) + tail).encode()


def raises_module() -> bytes:
    head = ["import pytest", "", "from trader_domain.brain_grounding import GroundingContractError"]
    helper = [
        "def refused(action: object) -> object:",
        "    " + RAISES_STATEMENT,
        "        action()",
        "    return caught.value",
        "",
        "",
        "def test_pair() -> None:",
        "    refused(lambda: None)",
        "",
    ]
    return "\n".join([*head, *["# filler"] * (205 - len(head)), *helper]).encode()


def selected_ast(source: bytes) -> str:
    tree = ast.parse(source)
    node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "test_pair")
    return m.ast_sha256(node)


@dataclass(frozen=True)
class Spec:
    """One synthetic once-only case: its source, its raw failure and its official facts."""

    case_id: str
    source: bytes
    module: bytes | None
    longrepr: str
    message: str
    rules: dict[str, str]
    kill: bool


def bc04(tamper: str) -> Spec:
    return Spec(
        case_id="BC04",
        source=raises_module(),
        module=GROUNDING
        + (b"GroundingContractError = ValueError\n" if tamper == "rebind" else b""),
        longrepr=RAISES_TRACE,
        message=NATIVE_RAISES,
        rules={
            "class_fragment": "Failed: DID NOT RAISE",
            "source_location_fragment": "test_case.py:207: in refused",
            "statement_fragment": RAISES_STATEMENT,
            "required_message_fragment": (
                "DID NOT RAISE <class 'trader_domain.brain_grounding.GroundingContractError'>"
            ),
        },
        kill=True,
    )


def bc06() -> Spec:
    return Spec(
        case_id="BC06",
        source=assert_module(),
        module=None,
        longrepr=ASSERT_TRACE,
        message=PREFIXED,
        rules={
            "source_location_fragment": "test_case.py:485:",
            "statement_fragment": STATEMENT,
            "class_fragment": "AssertionError",
        },
        kill=False,
    )


def phases(longrepr: str, call_outcome: str = "failed") -> dict[str, object]:
    return {
        "collected_unique_nodeids": [NODEID],
        "collection_errors": [],
        "deselected": [],
        "phase_reports": [
            {"longrepr": None, "nodeid": NODEID, "outcome": "passed", "when": "setup"},
            {"longrepr": longrepr, "nodeid": NODEID, "outcome": call_outcome, "when": "call"},
            {"longrepr": None, "nodeid": NODEID, "outcome": "passed", "when": "teardown"},
        ],
    }


def junit_for(spec: Spec) -> bytes:
    return (
        '<testsuites><testsuite><testcase classname="tests.unit.brain.test_case" name="test_pair">'
        f"<failure message={quoteattr(spec.message)}>{escape(spec.longrepr)}</failure>"
        "</testcase></testsuite></testsuites>"
    ).encode()


def bundle(spec: Spec, control: dict[str, bytes], tamper: str) -> dict[str, bytes]:
    """The twelve raw files the host runner kept for one case."""
    junit = junit_for(spec)
    junit_sha = ZERO_SHA if tamper == "junit_sha" else sha256_hex(junit)
    proof = {**phases(spec.longrepr), "junit_raw_sha256": junit_sha}
    receipt = {
        "case_id": spec.case_id,
        "classification": OFFICIAL_KILL_CLASSIFICATION if spec.kill else ZERO_CLASSIFICATION,
        "exit": 1,
        "timed_out": False,
        "metadata_errors": [],
        "later_assertions_credit": False,
        "first_oracle_longrepr": spec.longrepr + (" " if tamper == "receipt_longrepr" else ""),
        "first_oracle_functional_kill": spec.kill,
        "proof": {**proof, "extra": 1} if tamper == "receipt_proof" else proof,
    }
    receipt.update(RECEIPT_TAMPERS.get(tamper, {}))
    version = "9.1.0" if tamper == "version" else "9.1.1"
    outcome = "PASSED" if tamper == "verbose" else "FAILED"
    printed = {**proof, "junit_raw_base64": base64.b64encode(junit).decode()}
    if tamper == "stdout_proof":
        printed["extra"] = 1
    stdout = (
        f"platform linux -- Python 3.14.8, pytest-{version}, pluggy-1.6.0 -- "
        "/opt/venv/bin/python\n"
        f"{NODEID} {outcome} [100%]\n"
        f"B8_CAUSAL6_RESULT {json.dumps(printed)}\n"
    ).encode()
    proof_raw = (json.dumps(proof) + "\n").encode() if tamper == "compact" else dumps(proof)
    files = {name: b"filler " + name.encode() for name in m._BUNDLE}
    files.update(
        {
            "receipt.json": dumps(receipt),
            "proof.json": proof_raw,
            "junit.xml": junit + (b" " if tamper == "junit" else b""),
            "stdout.txt": stdout,
            **control,
        }
    )
    return files


def peer_row(case_id: str, files: dict[str, bytes], tamper: str) -> dict[str, object]:
    artifacts = {f"{case_id}/{name}": sha256_hex(data) for name, data in files.items()}
    if tamper == "bundle_set":
        artifacts.pop(f"{case_id}/owned-query-stderr.txt")
    receipt_sha = ZERO_SHA if tamper == "peer_receipt_sha" else sha256_hex(files["receipt.json"])
    return {"case_id": case_id, "receipt_sha256": receipt_sha, "raw_artifacts": artifacts}


def write_all(root: Path, files: dict[str, bytes]) -> None:
    for relative, data in files.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


# --- archive reader primitives -------------------------------------------------------------


def test_reader_enforces_pin_containment_and_detects_later_change(tmp_path: Path) -> None:
    root = tmp_path / "root"
    root.mkdir()
    (root / "a.txt").write_bytes(b"x")
    (tmp_path / "outside.txt").write_bytes(b"o")
    reader = m._Reader(root)
    with pytest.raises(EvidenceError):
        reader.raw("a.txt", ZERO_SHA)
    with pytest.raises(EvidenceError):
        reader.raw("../outside.txt", sha256_hex(b"o"))
    with pytest.raises(EvidenceError):
        reader.raw("absent.txt", ZERO_SHA)
    reader = m._Reader(root)
    assert reader.raw("a.txt", sha256_hex(b"x")) == b"x"
    assert reader.unchanged() is True
    (root / "a.txt").write_bytes(b"y")
    assert reader.unchanged() is False
    with pytest.raises(EvidenceError):
        reader.raw("a.txt", sha256_hex(b"y"))


def test_json_reading_is_exact_and_unique_keyed() -> None:
    with pytest.raises(EvidenceError):
        m._exact_json(b'{"a": 1}\n', {"a": 1})
    m._exact_json(b'{\n  "a": 1\n}\n', {"a": 1})
    for raw in (b'{"a": 1, "a": 2}', b'{"a": NaN}', b"{", b"\xff"):
        with pytest.raises(EvidenceError):
            m._parse_json(raw)


def test_stdout_proof_needs_exactly_one_result_line() -> None:
    printed = {"a": 1, "junit_raw_base64": base64.b64encode(b"<x/>").decode()}
    line = b"B8_CAUSAL6_RESULT " + json.dumps(printed).encode()
    assert m._stdout_proof(b"head\n" + line + b"\n") == ({"a": 1}, b"<x/>")
    for stdout in (line + b"\n" + line + b"\n", b"head\n"):
        with pytest.raises(EvidenceError):
            m._stdout_proof(stdout)
    broken = b"B8_CAUSAL6_RESULT " + json.dumps({"junit_raw_base64": "!!"}).encode()
    with pytest.raises(EvidenceError):
        m._stdout_proof(broken)


def junit_case(name: str = "test_pair", *, failure_outside: bool = False) -> bytes:
    failure = '<failure message="m">t</failure>'
    case = f'<testcase classname="tests.unit.brain.test_case" name="{name}">'
    body = case + "</testcase>" + failure if failure_outside else case + failure + "</testcase>"
    return f"<testsuites><testsuite>{body}</testsuite></testsuites>".encode()


def test_junit_failure_identity_and_parent() -> None:
    assert m._junit_failure(junit_case(), NODEID) == ("t", "m")
    for raw in (junit_case("test_other"), junit_case(failure_outside=True), b"<broken"):
        with pytest.raises(EvidenceError):
            m._junit_failure(raw, NODEID)


def test_phase_report_shape_is_enforced() -> None:
    assert len(m._phase_reports(phases("x"), NODEID)) == 3
    extra_key = phases("x")
    cast("list[dict[str, object]]", extra_key["phase_reports"])[0]["duration"] = 1
    for proof in (phases("x", "passed"), {**phases("x"), "deselected": [NODEID]}, extra_key):
        with pytest.raises(EvidenceError):
            m._phase_reports(proof, NODEID)


@pytest.mark.parametrize(
    ("module", "expected"),
    [
        (GROUNDING, True),
        (GROUNDING + b"GroundingContractError = ValueError\n", False),
        (b"from x import Y as GroundingContractError\n" + GROUNDING, False),
        (b"class Other(Exception):\n    pass\n", False),
        (GROUNDING + GROUNDING, False),
        (b"class (:\n", False),
    ],
)
def test_defines_class(module: bytes, *, expected: bool) -> None:
    assert m._defines_class(module, "GroundingContractError") is expected


def test_official_facts_cross_check() -> None:
    receipt = {"first_oracle_functional_kill": False, "classification": ZERO_CLASSIFICATION}
    files = m._CaseFiles(receipt, "r" * 64, {}, "p", "s", "", "", "")
    row = {"case_id": "BC01", "receipt_sha256": "r" * 64, "classification": ZERO_CLASSIFICATION}
    good = {**row, "kill": False}
    assert m._official_facts({"cases": [good]}, files, "BC01") == (ZERO_CLASSIFICATION, False)
    bad_rows = [
        {**good, "kill": True},
        {**good, "receipt_sha256": "q" * 64},
        {**good, "classification": OFFICIAL_KILL_CLASSIFICATION},
    ]
    for bad in bad_rows:
        with pytest.raises(EvidenceError):
            m._official_facts({"cases": [bad]}, files, "BC01")
    with pytest.raises(EvidenceError):
        m._official_facts({"cases": [good, good]}, files, "BC01")
    with pytest.raises(EvidenceError):
        m._official_facts({"cases": [{**good, "case_id": "BC03"}]}, files, "BC03")
    kill_name = {**receipt, "classification": OFFICIAL_KILL_CLASSIFICATION}
    named = m._CaseFiles(kill_name, "r" * 64, {}, "p", "s", "", "", "")
    named_row = {**good, "classification": OFFICIAL_KILL_CLASSIFICATION}
    with pytest.raises(EvidenceError):
        m._official_facts({"cases": [named_row]}, named, "BC01")


def test_phase_pins_are_independent_canonical_hashes() -> None:
    proof = phases("x")
    files = m._CaseFiles({}, "r", proof, "p/proof.json", "s", "", "", "")
    pins = m._phase_pins("BC01", files)
    reports = cast("list[dict[str, object]]", proof["phase_reports"])
    for pin, report in zip(pins, reports, strict=True):
        text = json.dumps(report, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        assert pin["report_canonical_sha256"] == hashlib.sha256(text.encode()).hexdigest()
    assert [pin["longrepr_sha256"] for pin in pins] == [None, sha256_hex(b"x"), None]


def test_output_target_never_overwrites(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(m, "__file__", str(tmp_path / "tool.py"))
    (tmp_path / "taken.json").write_bytes(b"{}")
    assert m._output_target("taken.json") is None
    assert m._output_target("fresh.json") == tmp_path / "fresh.json"
    assert m._output_target("../fresh.json") is None


# --- one synthetic bundle through _case_files ----------------------------------------------


def case_files(root: Path, tamper: str = "") -> m._CaseFiles:
    spec = bc06()
    files = bundle(spec, {}, tamper)
    write_all(root / "ep" / spec.case_id, files)
    epoch = m._Epoch("ep", "peer.json", ZERO_SHA, ("BC06",), LEGACY_V3)
    return m._case_files(m._Reader(root), epoch, peer_row(spec.case_id, files, tamper), NODEID)


def test_case_files_reads_a_consistent_bundle(tmp_path: Path) -> None:
    files = case_files(tmp_path)
    assert (files.longrepr, files.xml_text, files.xml_message) == (
        ASSERT_TRACE,
        ASSERT_TRACE,
        PREFIXED,
    )


@pytest.mark.parametrize(
    "tamper",
    [
        "compact",
        "receipt_proof",
        "stdout_proof",
        "junit",
        "junit_sha",
        "version",
        "verbose",
        "receipt_longrepr",
        "bundle_set",
        "peer_receipt_sha",
        *sorted(RECEIPT_TAMPERS),
    ],
)
def test_case_files_refuses_each_repinned_tamper(tmp_path: Path, tamper: str) -> None:
    with pytest.raises(EvidenceError):
        case_files(tmp_path, tamper)


# --- a synthetic archive end to end (one v3 epoch: BC04 raises credited, BC06 assert zero) -----


@dataclass(frozen=True)
class Archive:
    root: Path
    aggregate: tuple[str, str]
    evidence_pins: tuple[str, str]
    epochs: tuple[m._Epoch, ...]

    def classify(self) -> dict[str, object]:
        return m.classify_archive(
            self.root,
            aggregate=self.aggregate,
            evidence_pins=self.evidence_pins,
            epochs=self.epochs,
        )


def control_files(spec: Spec, case_json: bytes, tamper: str) -> dict[str, bytes]:
    pins = {TEST_PATH: ZERO_SHA if tamper == "control_test_pin" else sha256_hex(spec.source)}
    if spec.module is not None:
        module_pin = ZERO_SHA if tamper == "control_module_pin" else sha256_hex(spec.module)
        pins[MODULE_PATH] = module_pin
    return {
        "control/case.json": case_json + (b"\n" if tamper == "control_case" else b""),
        "control/source-pins.json": dumps(pins),
    }


def plan_case(spec: Spec, tamper: str) -> dict[str, object]:
    family, line = m.FINITE_LAYOUT[spec.case_id]
    statement = spec.rules["statement_fragment"]
    contract = {
        "path": TEST_PATH,
        "sha256": sha256_hex(spec.source),
        "line": line + (1 if tamper == "plan_line" and spec.case_id == "BC06" else 0),
        "statement": "assert other" if tamper == "plan_statement" else statement,
    }
    key = "raises_source_contract" if family == m.RAISES else "assertion_source_contract"
    return {"id": spec.case_id, key: contract}


def terminal_row(spec: Spec, receipt_sha: str, tamper: str) -> dict[str, object]:
    flip = tamper == "terminal_kill" and spec.case_id == "BC06"
    return {
        "case_id": spec.case_id,
        "receipt_sha256": ZERO_SHA if tamper == "terminal_receipt" else receipt_sha,
        "classification": OFFICIAL_KILL_CLASSIFICATION if spec.kill else ZERO_CLASSIFICATION,
        "kill": spec.kill is not flip,
    }


def aggregate_for(terminal_sha: str, tamper: str) -> dict[str, object]:
    credited = ["BC03", "BC04"] if tamper == "aggregate_credited" else ["BC03", "BC04", "BC05"]
    zero = ["BC01", "BC06"] if tamper == "aggregate_zero" else ["BC01", "BC02", "BC06"]
    cases = ["BC01", "BC02", "BC03", "BC04", "BC05", "BC06"]
    key = EPOCH_DIR.replace("/", "\\") + "\\terminal.json"
    return {
        "official_credited_kills": credited,
        "official_zero_credit_retained": zero,
        "executed_once_only_cases": cases[:-1] if tamper == "aggregate_cases" else cases,
        "terminal_pins": {key: ZERO_SHA if tamper == "terminal_pin" else terminal_sha},
    }


def build_archive(root: Path, tamper: str = "") -> Archive:
    files: dict[str, bytes] = {}
    evidence: dict[str, str] = {}
    peer_rows: list[dict[str, object]] = []
    terminal_rows: list[dict[str, object]] = []
    plan_cases: list[dict[str, object]] = []
    for spec in (bc04(tamper), bc06()):
        mutant = f"mutants/{spec.case_id}"
        case_json = dumps(
            {
                "nodeid": NODEID,
                "selected_test_AST_sha256": selected_ast(spec.source),
                "first_oracle_rules": spec.rules,
            }
        )
        own = {f"{mutant}/case.json": case_json, f"{mutant}/source/{TEST_PATH}": spec.source}
        if spec.module is not None:
            own[f"{mutant}/source/{MODULE_PATH}"] = spec.module
        raw = bundle(spec, control_files(spec, case_json, tamper), "")
        files.update(own)
        files.update({f"{EPOCH_DIR}/{spec.case_id}/{name}": data for name, data in raw.items()})
        evidence.update({relative: sha256_hex(data) for relative, data in own.items()})
        peer_rows.append(peer_row(spec.case_id, raw, ""))
        terminal_rows.append(terminal_row(spec, sha256_hex(raw["receipt.json"]), tamper))
        plan_cases.append(plan_case(spec, tamper))
    terminal = dumps({"cases": terminal_rows})
    plan = dumps({"cases": plan_cases})
    host = b"# host runner (synthetic)\n"
    peer = dumps(
        {
            "root_announced_terminal_sha256": sha256_hex(terminal),
            "plan_sha256": sha256_hex(plan),
            "host_sha256": sha256_hex(host),
            "rows": peer_rows[:1] if tamper == "peer_row_missing" else peer_rows,
        }
    )
    aggregate = dumps(aggregate_for(sha256_hex(terminal), tamper))
    pins = dumps(evidence)
    files.update(
        {
            f"{EPOCH_DIR}/terminal.json": terminal,
            f"{EPOCH_DIR}/runtime-plan.json": plan,
            f"{EPOCH_DIR}/host_runner.py": host,
            "peer.json": peer,
            "aggregate.json": aggregate,
            "pins.json": pins,
        }
    )
    write_all(root, files)
    epoch = m._Epoch(EPOCH_DIR, "peer.json", sha256_hex(peer), ("BC04", "BC06"), LEGACY_V3)
    return Archive(
        root,
        ("aggregate.json", sha256_hex(aggregate)),
        ("pins.json", sha256_hex(pins)),
        (epoch,),
    )


def rows_of(receipt: dict[str, object]) -> dict[str, dict[str, object]]:
    rows = cast("list[dict[str, object]]", receipt["rows"])
    return {cast("str", row["case_id"]): row for row in rows}


def test_synthetic_archive_classifies_end_to_end(tmp_path: Path) -> None:
    archive = build_archive(tmp_path)
    receipt = archive.classify()
    rows = rows_of(receipt)
    assert rows["BC04"]["native_variant"] == RAISES_SHORT_NAME
    assert rows["BC04"]["native_reason"] == MATCHED
    assert rows["BC04"]["official_first_oracle_functional_kill"] is True
    assert rows["BC04"]["artifact_only_match_on_official_zero"] is False
    assert rows["BC04"]["legacy_rejected_by"] == []
    assert rows["BC06"]["native_variant"] == ASSERT_CLASS_PREFIXED
    assert rows["BC06"]["official_classification"] == ZERO_CLASSIFICATION
    assert rows["BC06"]["official_first_oracle_functional_kill"] is False
    assert rows["BC06"]["artifact_only_match_on_official_zero"] is True
    assert rows["BC06"]["legacy_rejected_by"] == ["assert_message_prefix"]
    for row in rows.values():
        assert row["artifact_only_classification"] == ARTIFACT_MATCH
        assert row["official_credit_changed"] is False
        assert row["legacy_replay_reproduces_official"] is True
        assert row["official_plan_contract_agrees"] is True
    assert len(cast("list[object]", receipt["phase_report_pins"])) == 6
    assert len(cast("dict[str, str]", receipt["raw_file_pins"])) == 35
    assert receipt["original_artifacts_unchanged_after_pass"] is True
    assert receipt["aggregate"] == {"path": "aggregate.json", "sha256": archive.aggregate[1]}
    assert not receipt_complete(receipt)


def test_synthetic_archive_rebound_raised_class_is_unverified(tmp_path: Path) -> None:
    row = rows_of(build_archive(tmp_path, "rebind").classify())["BC04"]
    assert row["native_reason"] == "RAISED_CLASS_NOT_DEFINED"
    assert row["artifact_only_classification"] == ARTIFACT_UNVERIFIED
    assert row["official_first_oracle_functional_kill"] is True
    assert row["legacy_replay_kill"] is False
    assert row["legacy_replay_reproduces_official"] is False


@pytest.mark.parametrize(
    "tamper",
    [
        "aggregate_credited",
        "aggregate_zero",
        "aggregate_cases",
        "terminal_pin",
        "plan_statement",
        "plan_line",
        "control_test_pin",
        "control_module_pin",
        "control_case",
        "terminal_kill",
        "terminal_receipt",
        "peer_row_missing",
    ],
)
def test_synthetic_archive_refuses_each_repinned_tamper(tmp_path: Path, tamper: str) -> None:
    archive = build_archive(tmp_path, tamper)
    with pytest.raises(EvidenceError):
        archive.classify()


def test_synthetic_archive_replays_the_rule_of_its_epoch(tmp_path: Path) -> None:
    archive = build_archive(tmp_path)
    epoch = archive.epochs[0]
    v1 = m._Epoch(epoch.directory, epoch.peer, epoch.peer_sha256, epoch.case_ids, LEGACY_V1)
    receipt = Archive(archive.root, archive.aggregate, archive.evidence_pins, (v1,)).classify()
    rows = rows_of(receipt)
    assert rows["BC06"]["legacy_rejected_by"] == []
    assert rows["BC06"]["legacy_replay_reproduces_official"] is False
