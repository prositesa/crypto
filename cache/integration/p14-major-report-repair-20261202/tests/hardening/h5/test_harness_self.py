"""P5 H5 harness self-test: credit goes only to a real call-phase kill of an exact mutant.

The rows of fixtures/rows/self.json mutate fixtures/target.py in child processes under the
tests of fixtures/test_target.py (never the H5 table). Proven here: a bad anchor (absent,
repeated or overlapping) is refused in the parent and in the child; malformed and duplicated
catalogue rows are refused; an assertion and a DID NOT RAISE in the call phase are KILLED; a
no-op, a broken import, a setup-phase failure, an unexpected exception and a timeout earn
ZERO credit; a mutant the designated test does not notice SURVIVED; a baseline that is red
before or after the mutant is BASELINE_RED and a target whose bytes read differently after the
round is DISK_CHANGED (no credit either way); a tests/safebox node alone runs under the project
configuration; the target's bytes never change.
"""

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Final

import pytest

from tests.hardening.h5 import runner
from tests.hardening.h5.catalogue import (
    H5_ROOT,
    AnchorError,
    CatalogueError,
    Kind,
    Row,
    load_catalogue,
    mutate_source,
    occurrences,
)
from tests.hardening.h5.fixtures.test_target import RUNS_ENV
from tests.hardening.h5.runner import (
    BASELINE_RED,
    DISK_CHANGED,
    KILLED,
    SHORT_PREFIX,
    SURVIVED,
    Case,
    ChildRun,
    RoundResult,
    baseline_problems,
    classify,
    collected,
    file_sha256,
    junit_address,
    mutation_round,
    node_cases,
    prepare,
    qualifying_failure,
    run_child,
    zero,
)

SELF_ROWS: Final = H5_ROOT / "fixtures" / "rows"
SELF: Final = load_catalogue(SELF_ROWS)
TARGET: Final = H5_ROOT / "fixtures" / "target.py"
TARGET_MODULE: Final = "tests.hardening.h5.fixtures.target"
INSIDE: Final = "tests/hardening/h5/fixtures/test_target.py::test_the_limit_is_inside"
SHORT_TIMEOUT_S: Final = 15
SAFEBOX_NODE: Final = (
    "tests/safebox/gate/test_clock.py"
    "::test_kraken_signs_at_once_without_a_sample_except_increasing_and_settings"
)


def _round(row_id: str, tmp_path: Path) -> RoundResult:
    return mutation_round(SELF.row(row_id), tmp_path, catalogue=SELF_ROWS)


def _mutant(row_id: str, tmp_path: Path, timeout_s: float = 600) -> tuple[str, ChildRun]:
    row = SELF.row(row_id)
    before = file_sha256(TARGET)
    run = run_child(
        row.killing, tmp_path / "mutant", row=row, catalogue=SELF_ROWS, timeout_s=timeout_s
    )
    assert file_sha256(TARGET) == before
    return classify(run, row.killing, prepare(row)), run


def _run_row(anchor: str, replacement: str = "pass") -> Row:
    return Row(
        row_id="H5SELF-BAD",
        group="H5SELF",
        fault="a bad anchor",
        kind=Kind.RUN,
        module=TARGET_MODULE,
        anchor=anchor,
        replacement=replacement,
        killing=(INSIDE,),
    )


# --- anchors -------------------------------------------------------------------------------


@pytest.mark.parametrize(("anchor", "count"), [("return value * 3", 0), ("0..LIMIT", 2)])
def test_an_anchor_absent_or_repeated_is_refused(anchor: str, count: int) -> None:
    assert occurrences(TARGET.read_text(encoding="utf-8"), anchor) == count
    with pytest.raises(AnchorError, match=rf"occurs {count} times"):
        prepare(_run_row(anchor))


def test_overlapping_occurrences_count_and_are_refused() -> None:
    assert occurrences("aaa", "aa") == 2
    with pytest.raises(AnchorError, match="occurs 2 times"):
        mutate_source("aaa", "aa", "b")
    with pytest.raises(AnchorError, match="empty anchor"):
        occurrences("aaa", "")
    assert mutate_source("xay", "a", "b") == "xby"


def test_the_child_plugin_refuses_an_ambiguous_anchor(tmp_path: Path) -> None:
    row = SELF.row("H5SELF-AMBIGUOUS")
    with pytest.raises(AnchorError):
        prepare(row)
    before = file_sha256(TARGET)
    run = run_child(row.killing, tmp_path / "mutant", row=row, catalogue=SELF_ROWS)
    assert file_sha256(TARGET) == before
    assert run.marker is None
    assert run.returncode not in {0, 1}
    assert "H5 refused row H5SELF-AMBIGUOUS" in run.output
    assert run.cases is not None
    assert any(case.collection_error for case in run.cases)
    assert not node_cases(INSIDE, run.cases)


# --- catalogue -----------------------------------------------------------------------------

GOOD: Final[Mapping[str, object]] = {
    "id": "H5SELF-OK",
    "group": "H5SELF",
    "fault": "a well-formed run row",
    "kind": "RUN",
    "module": TARGET_MODULE,
    "anchor": "value <= LIMIT",
    "replacement": "value < LIMIT",
    "killing": [INSIDE],
}
MALFORMED: Final[dict[str, dict[str, object]]] = {
    "missing-key": {key: value for key, value in GOOD.items() if key != "fault"},
    "unknown-key": {**GOOD, "status": "KILLED"},
    "null-value": {**GOOD, "note": None},
    "bad-kind": {**GOOD, "kind": "MAYBE"},
    "bad-id": {**GOOD, "id": "m5 07"},
    "two-line-fault": {**GOOD, "fault": "one\ntwo"},
    "bad-module": {**GOOD, "module": "trader/execution.py"},
    "run-without-anchor": {key: value for key, value in GOOD.items() if key != "anchor"},
    "run-with-empty-anchor": {**GOOD, "anchor": ""},
    "run-without-replacement": {key: value for key, value in GOOD.items() if key != "replacement"},
    "run-without-killing": {**GOOD, "killing": []},
    "killing-not-a-node": {**GOOD, "killing": ["test_target.py::test_x"]},
    "killing-twice": {**GOOD, "killing": [INSIDE, INSIDE]},
    "killing-not-strings": {**GOOD, "killing": [1]},
    "in-suite-with-anchor": {**GOOD, "kind": "IN_SUITE"},
    "in-suite-outside-hardening": {
        "id": "H5SELF-IS",
        "group": "H5SELF",
        "fault": "an in-suite row",
        "kind": "IN_SUITE",
        "killing": ["tests/unit/execution/test_write_outcome.py::test_x"],
    },
    "unknown-without-note": {
        "id": "H5SELF-UN",
        "group": "H5SELF",
        "fault": "an unknown row",
        "kind": "UNKNOWN",
    },
    "unknown-with-killing": {
        "id": "H5SELF-UN",
        "group": "H5SELF",
        "fault": "an unknown row",
        "kind": "UNKNOWN",
        "note": "no payload",
        "killing": [INSIDE],
    },
}


def _fragments(directory: Path, *fragments: str) -> Path:
    directory.mkdir()
    for index, text in enumerate(fragments):
        (directory / f"f{index}.json").write_text(text, encoding="utf-8")
    return directory


def test_a_well_formed_row_loads(tmp_path: Path) -> None:
    catalogue = load_catalogue(_fragments(tmp_path / "rows", json.dumps([GOOD])))
    assert catalogue.row("H5SELF-OK").killing == (INSIDE,)


@pytest.mark.parametrize("label", sorted(MALFORMED))
def test_a_malformed_row_is_refused(label: str, tmp_path: Path) -> None:
    directory = _fragments(tmp_path / "rows", json.dumps([MALFORMED[label]]))
    with pytest.raises(CatalogueError):
        load_catalogue(directory)


@pytest.mark.parametrize(
    ("label", "fragments"),
    [
        ("same-id", (json.dumps([GOOD]), json.dumps([{**GOOD, "anchor": "0 <= value"}]))),
        ("same-payload", (json.dumps([GOOD]), json.dumps([{**GOOD, "id": "H5SELF-OK2"}]))),
        ("same-key", ('[{"id": "H5SELF-A", "id": "H5SELF-B"}]',)),
        ("empty-fragment", ("[]",)),
        ("not-json", ("[{",)),
        ("not-an-array", (json.dumps(GOOD),)),
    ],
)
def test_duplicates_and_broken_fragments_are_refused(
    label: str, fragments: tuple[str, ...], tmp_path: Path
) -> None:
    directory = _fragments(tmp_path / label, *fragments)
    with pytest.raises(CatalogueError):
        load_catalogue(directory)


def test_an_empty_directory_is_refused(tmp_path: Path) -> None:
    with pytest.raises(CatalogueError, match=r"no \*\.json fragment"):
        load_catalogue(tmp_path)


def test_a_row_object_cannot_be_built_malformed() -> None:
    with pytest.raises(CatalogueError, match="UNKNOWN row gives its reason"):
        Row(row_id="M5-99", group="M5", fault="x", kind=Kind.UNKNOWN)
    with pytest.raises(CatalogueError, match="Kind member"):
        Row(row_id="M5-99", group="M5", fault="x", kind="RUN")  # type: ignore[arg-type]


# --- the judgement of a crash line ---------------------------------------------------------


@pytest.mark.parametrize(
    ("message", "qualifies"),
    [
        ("assert <OutcomeClass.NOT_SENT: 'NOT_SENT'> is <OutcomeClass.INDETERMINATE>", True),
        ("AssertionError: Regex pattern did not match.", True),
        ("AssertionError", True),
        ("Failed: DID NOT RAISE <class 'ValueError'>", True),
        ("Failed: the guard let it through", True),
        ("TypeError: '<=' not supported between instances of 'int' and 'NoneType'", False),
        ("AssertionError('x') [single exception in ExceptionGroup]", False),
        ("[XPASS(strict)] expected to fail", False),
        ("ModuleNotFoundError: No module named 'x'", False),
        ("tests.support.MyAssertionError: x", False),
    ],
)
def test_only_an_assertion_or_failed_crash_line_qualifies(message: str, qualifies: bool) -> None:
    assert qualifying_failure(message) is qualifies


def test_junit_addresses_follow_pytest() -> None:
    assert junit_address("tests/a/test_b.py::test_c[WRITE]") == ("tests.a.test_b", "test_c[WRITE]")
    assert junit_address("tests/a/test_b.py::TestX::test_c") == ("tests.a.test_b.TestX", "test_c")
    cases = (
        Case("tests.a.test_b", "test_c[CONNECT]", ()),
        Case("tests.a.test_b", "test_cd", ()),
        Case("tests.a.test_b", "test_c[WRITE]", (("failure", "assert x"),)),
    )
    assert node_cases("tests/a/test_b.py::test_c", cases) == (cases[0], cases[2])
    assert node_cases("tests/a/test_b.py::test_c[WRITE]", cases) == (cases[2],)


# --- whole child runs ----------------------------------------------------------------------


def test_an_assertion_in_the_call_phase_is_killed(tmp_path: Path) -> None:
    result = _round("H5SELF-KILL", tmp_path)
    assert result.verdict == KILLED, result.describe()
    marker = result.runs[1].marker
    assert marker is not None
    assert marker["import"] == "ok"
    assert marker["module"] == TARGET_MODULE
    assert marker["mutated_sha256"] != marker["source_sha256"]
    assert marker["file_sha256"] == file_sha256(TARGET)
    assert result.runs[0].marker is None
    assert result.runs[2].marker is None
    # The same run earns nothing against another row's mutant or without its marker.
    nodes = SELF.row("H5SELF-KILL").killing
    assert classify(result.runs[1], nodes, prepare(SELF.row("H5SELF-SETUP"))) == zero("other")
    unmarked = ChildRun(
        returncode=result.runs[1].returncode,
        timed_out=False,
        cases=result.runs[1].cases,
        marker=None,
        output="",
    )
    assert classify(unmarked, nodes, prepare(SELF.row("H5SELF-KILL"))) == zero("other")


def test_did_not_raise_in_the_call_phase_is_killed(tmp_path: Path) -> None:
    result = _round("H5SELF-RAISE", tmp_path)
    assert result.verdict == KILLED, result.describe()


def test_a_no_op_replacement_earns_zero_credit(tmp_path: Path) -> None:
    verdict, run = _mutant("H5SELF-NOOP", tmp_path)
    assert verdict == zero("other"), run.output
    assert verdict != KILLED
    assert run.marker is not None
    assert run.marker["mutated_sha256"] == run.marker["source_sha256"]


def test_a_mutant_that_breaks_the_import_earns_zero_credit(tmp_path: Path) -> None:
    verdict, run = _mutant("H5SELF-IMPORT", tmp_path)
    assert verdict == zero("import"), run.output
    assert run.marker is not None
    assert run.marker["import"] == "ModuleNotFoundError"


def test_a_mutant_the_designated_test_does_not_notice_survives(tmp_path: Path) -> None:
    verdict, run = _mutant("H5SELF-SURVIVE", tmp_path)
    assert verdict == SURVIVED, run.output
    assert run.marker is not None
    assert run.marker["import"] == "ok"


def test_an_unexpected_exception_in_the_call_phase_earns_zero_credit(tmp_path: Path) -> None:
    verdict, run = _mutant("H5SELF-RUNTIME", tmp_path)
    assert verdict == zero("other"), run.output
    assert run.returncode == 1


def test_a_failure_in_the_setup_phase_earns_zero_credit(tmp_path: Path) -> None:
    verdict, run = _mutant("H5SELF-SETUP", tmp_path)
    assert verdict == zero("setup"), run.output


def test_a_timeout_earns_zero_credit(tmp_path: Path) -> None:
    verdict, run = _mutant("H5SELF-TIMEOUT", tmp_path, timeout_s=SHORT_TIMEOUT_S)
    assert verdict == zero("timeout"), run.output
    assert run.timed_out
    assert run.returncode is None


# --- red baselines, a changed target and the pinned configuration ------------------------------


def test_a_red_baseline_before_the_mutant_earns_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    counter = tmp_path / "runs"
    counter.write_text("2", encoding="utf-8")  # the first child run is the third counted run
    monkeypatch.setenv(RUNS_ENV, str(counter))
    result = _round("H5SELF-BASELINE", tmp_path / "round")
    assert result.verdict == BASELINE_RED, result.describe()
    assert not result.detail.startswith("after:"), result.detail
    assert len(result.runs) == 1
    assert result.runs[0].marker is None
    assert counter.read_text(encoding="utf-8") == "3"


def test_a_red_baseline_after_the_mutant_earns_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    counter = tmp_path / "runs"
    monkeypatch.setenv(RUNS_ENV, str(counter))
    result = _round("H5SELF-BASELINE", tmp_path / "round")
    assert result.verdict == BASELINE_RED, result.describe()
    assert result.detail.startswith("after:"), result.detail
    assert len(result.runs) == 3
    marker = result.runs[1].marker
    assert marker is not None
    assert marker["import"] == "ok"
    assert counter.read_text(encoding="utf-8") == "3"


def test_a_target_whose_bytes_changed_during_the_round_earns_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The round's last step reads the target's SHA-256 again; this test substitutes that read
    (the target on disk is never written) and the would-be kill becomes DISK_CHANGED."""
    before = file_sha256(TARGET)
    monkeypatch.setattr(runner, "file_sha256", lambda _path: "0" * 64)
    result = _round("H5SELF-KILL", tmp_path)
    assert result.verdict == DISK_CHANGED, result.describe()
    assert len(result.runs) == 3
    assert file_sha256(TARGET) == before


def test_a_safebox_node_alone_runs_under_the_project_configuration(
    tmp_path: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    """Given tests/safebox nodes alone, pytest would root a child at tests/safebox/pytest.ini and
    its JUnit classnames would stop matching the node ids; the runner pins the project's. The
    child's short basetemp under this run's basetemp is removed after it."""
    nodes = (SAFEBOX_NODE,)
    root = tmp_path_factory.getbasetemp()
    before = set(root.glob(f"{SHORT_PREFIX}*"))
    run = run_child(nodes, tmp_path / "child", short_root=root)
    assert baseline_problems(run, nodes) == [], run.output
    status, lines = collected(nodes, tmp_path / "collect", short_root=root)
    assert status == 0, lines
    assert SAFEBOX_NODE in lines
    assert set(root.glob(f"{SHORT_PREFIX}*")) == before
