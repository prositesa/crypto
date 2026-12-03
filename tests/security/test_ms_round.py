"""FN15 MS round (Phase 18): MS-01..MS-04 judged by the H5 kill rules, reproducibly.

Owner document: .cache/p17-design/PLAN.md FN15 (mutations MS-01..MS-04) and V18 ("the MS list
twice"). The rows are ms_rows/fn15.json in the closed row grammar of
tests/hardening/h5/catalogue.py; this module reuses the H5 harness and changes none of it:

* each RUN row (MS-01, MS-03, MS-04): its anchor occurs exactly once in its target and changes
  the source (``prepare``); a GREEN baseline of its designated nodes, the exact mutant applied in
  a child process (proven by the child plugin's applied marker), a GREEN baseline again, and the
  target's SHA-256 unchanged; the verdict of ``baseline_problems`` and ``classify``
  (tests/hardening/h5/runner.py) must be KILLED, and, stricter than that credit rule, every
  designated case must fail in its call phase (no passenger node in a killing list);
* the UNKNOWN row (MS-02, the portal key id) carries its reason and no payload; it is never run.

Every child pytest is H5's ``child_command`` with ``child_environment(row, catalogue, mark)``,
started through ``run_bounded`` (its own session, the whole session killed at the bound: AGENTS
lesson 6), never H5's ``run_child`` (``subprocess.run(timeout=...)``); its result is read with
H5's ``parse_junit`` and ``read_marker``. The same launcher is checked on H5's own fixture
catalogue (tests/hardening/h5/fixtures/rows/self.json): a killable row is KILLED, a row its test
does not notice SURVIVED, an unexpected exception and a timeout earn zero credit, the KILL
row's nodes run without the row's environment earn nothing, a passenger node next to the
KILL row's node is refused by the strict check, a baseline red before or after the mutant is
BASELINE_RED and a target whose SHA-256 reads differently after the round is DISK_CHANGED
(AGENTS lessons 46 and 81).
"""

import subprocess
from collections.abc import Sequence
from importlib.util import decode_source
from pathlib import Path
from typing import Final

import pytest

from tests.hardening.h5.catalogue import (
    H5_ROOT,
    PROJECT_ROOT,
    Kind,
    Row,
    load_catalogue,
    occurrences,
)
from tests.hardening.h5.fixtures.test_target import RUNS_ENV
from tests.hardening.h5.plugin import IMPORT_OK
from tests.hardening.h5.runner import (
    BASELINE_RED,
    CHILD_TIMEOUT_S,
    DISK_CHANGED,
    KILLED,
    OUTPUT_TAIL,
    PLUGIN,
    SURVIVED,
    ChildRun,
    RoundResult,
    baseline_problems,
    case_state,
    child_basetemp,
    child_command,
    child_environment,
    classify,
    file_sha256,
    node_cases,
    parse_junit,
    prepare,
    read_marker,
    zero,
)
from tests.security.test_log_sink import _IDS, _PATHS
from tests.unit.scaffold.test_hypothesis import run_bounded

MS_ROWS: Final = Path(__file__).resolve().parent / "ms_rows"
CATALOGUE: Final = load_catalogue(MS_ROWS)
MS_IDS: Final = ("MS-01", "MS-02", "MS-03", "MS-04")
GROUP: Final = "FN15"

SELF_ROWS: Final = H5_ROOT / "fixtures" / "rows"
SELF: Final = load_catalogue(SELF_ROWS)
SHORT_TIMEOUT_S: Final = 15
_SELF_PASSENGER: Final = (
    "tests/hardening/h5/fixtures/test_target.py::test_a_negative_value_is_refused"
)

_SINK_TEST: Final = "tests/security/test_log_sink.py"
_EVERY_PATH: Final = f"{_SINK_TEST}::test_every_canary_is_redacted_on_every_core_diagnostic_path"
_BOUND_MASK: Final = (
    f"{_SINK_TEST}::test_a_bound_mask_redacts_a_short_registered_value_only_while_bound"
)
_REPR_PATH: Final = "excepthook_repr"


def _tail(output: object) -> str:
    if isinstance(output, bytes):
        return output.decode("utf-8", "replace")[-OUTPUT_TAIL:]
    return output[-OUTPUT_TAIL:] if isinstance(output, str) else ""


def launch(
    nodes: Sequence[str],
    work: Path,
    *,
    row: Row | None,
    catalogue: Path,
    short_root: Path,
    timeout_s: float = CHILD_TIMEOUT_S,
) -> ChildRun:
    """One child pytest of ``nodes`` in the fresh directory ``work``; a mutant when ``row``.

    The command is H5's (project configuration pinned, a short basetemp under ``short_root``, the
    H5 plugin, a JUnit XML in ``work``) and differs between a baseline and a mutant run only in
    the environment. ``run_bounded`` starts it in its own session and kills that session at
    ``timeout_s``; a run past its bound is ``timed_out`` with no exit status.
    """
    work.mkdir(parents=True)
    junit = work / "junit.xml"
    mark = work / "applied.json"
    with child_basetemp(work, short_root) as basetemp:
        command = child_command(nodes, basetemp, "-p", PLUGIN, f"--junitxml={junit}")
        environment = child_environment(row, catalogue, mark)
        try:
            done = run_bounded(command, cwd=PROJECT_ROOT, env=environment, timeout_s=timeout_s)
        except subprocess.TimeoutExpired as expired:
            return ChildRun(
                returncode=None,
                timed_out=True,
                cases=parse_junit(junit),
                marker=read_marker(mark),
                output=_tail(expired.output),
            )
    return ChildRun(
        returncode=done.returncode,
        timed_out=False,
        cases=parse_junit(junit),
        marker=read_marker(mark),
        output=_tail(done.stdout + done.stderr),
    )


def ms_round(row: Row, work: Path, *, catalogue: Path, short_root: Path) -> RoundResult:
    """Baseline, mutant and baseline again of ``row`` in ``work``, judged by H5's kill rules."""
    mutant = prepare(row)
    origin = Path(mutant.origin)
    nodes = row.killing
    before = launch(nodes, work / "before", row=None, catalogue=catalogue, short_root=short_root)
    problems = baseline_problems(before, nodes)
    if problems:
        return RoundResult(row.row_id, BASELINE_RED, "; ".join(problems), (before,))
    mutated = launch(nodes, work / "mutant", row=row, catalogue=catalogue, short_root=short_root)
    verdict = classify(mutated, nodes, mutant)
    after = launch(nodes, work / "after", row=None, catalogue=catalogue, short_root=short_root)
    runs = (before, mutated, after)
    problems = baseline_problems(after, nodes)
    if problems:
        return RoundResult(row.row_id, BASELINE_RED, "after: " + "; ".join(problems), runs)
    if file_sha256(origin) != mutant.file_sha256:
        return RoundResult(row.row_id, DISK_CHANGED, f"{origin} changed during the round", runs)
    return RoundResult(row.row_id, verdict, f"marker {mutated.marker}", runs)


def _row_id(row: Row) -> str:
    return row.row_id


def _assert_applied_in_the_mutant_run_only(result: RoundResult, row: Row) -> None:
    before, mutated, after = result.runs
    assert before.marker is None
    assert after.marker is None
    assert mutated.marker is not None
    assert mutated.marker["row"] == row.row_id
    assert mutated.marker["module"] == row.module
    assert mutated.marker["import"] == IMPORT_OK
    assert mutated.marker["mutated_sha256"] != mutated.marker["source_sha256"]


def _assert_every_designated_case_is_killed(run: ChildRun, nodes: Sequence[str]) -> None:
    """Stricter than the credit rule: no designated case passes under the mutant either."""
    assert run.cases is not None
    states = [
        (case.name, case_state(case)) for node in nodes for case in node_cases(node, run.cases)
    ]
    assert states
    assert [name for name, state in states if state != "kill"] == []


# --- the MS list -----------------------------------------------------------------------------


def test_the_ms_list_is_exactly_ms01_to_ms04_of_fn15() -> None:
    assert tuple(row.row_id for row in CATALOGUE.rows) == MS_IDS
    assert {row.group for row in CATALOGUE.rows} == {GROUP}
    assert [row.row_id for row in CATALOGUE.of_kind(Kind.RUN)] == ["MS-01", "MS-03", "MS-04"]
    assert [row.row_id for row in CATALOGUE.of_kind(Kind.UNKNOWN)] == ["MS-02"]
    assert CATALOGUE.of_kind(Kind.IN_SUITE) == ()
    assert CATALOGUE.of_kind(Kind.EQUIVALENT) == ()


@pytest.mark.parametrize("row", CATALOGUE.of_kind(Kind.RUN), ids=_row_id)
def test_each_run_anchor_occurs_once_and_changes_its_target(row: Row) -> None:
    mutant = prepare(row)
    origin = Path(mutant.origin)
    source = decode_source(origin.read_bytes())
    assert row.anchor is not None
    assert occurrences(source, row.anchor) == 1
    assert mutant.module == row.module
    assert mutant.file_sha256 == file_sha256(origin)
    assert mutant.mutated != source
    assert mutant.mutated_sha256 != mutant.source_sha256


def test_the_unknown_row_gives_its_reason_and_carries_no_payload() -> None:
    row = CATALOGUE.row("MS-02")
    assert row.kind is Kind.UNKNOWN
    assert row.note is not None
    assert "Phase 17 portal is not built" in row.note
    assert (row.module, row.anchor, row.replacement, row.killing) == (None, None, None, ())


def test_ms01_names_every_case_of_the_core_diagnostic_paths() -> None:
    assert CATALOGUE.row("MS-01").killing == (_EVERY_PATH,)


def test_ms03_is_another_anchor_and_its_nodes_are_the_cases_that_plant_the_repr() -> None:
    """MS-03 leaves MS-01's redaction call in place (and MS-01 leaves MS-03's hook in place); its
    nodes are the excepthook_repr case of every canary of test_log_sink and the bound-mask test,
    the cases that raise an exception carrying ``_Holder``'s repr."""
    ms01, ms03 = CATALOGUE.row("MS-01"), CATALOGUE.row("MS-03")
    assert ms01.anchor is not None
    assert ms03.anchor is not None
    assert ms03.module == ms01.module
    assert occurrences(prepare(ms03).mutated, ms01.anchor) == 1
    assert occurrences(prepare(ms01).mutated, ms03.anchor) == 1
    assert _REPR_PATH in _PATHS
    planted = tuple(f"{_EVERY_PATH}[{case}-{_REPR_PATH}]" for case in _IDS)
    assert ms03.killing == (*planted, _BOUND_MASK)


@pytest.mark.parametrize("row", CATALOGUE.of_kind(Kind.RUN), ids=_row_id)
def test_each_run_row_is_killed_in_the_call_phase(
    row: Row, tmp_path: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    origin = Path(prepare(row).origin)
    before = file_sha256(origin)
    result = ms_round(row, tmp_path, catalogue=MS_ROWS, short_root=tmp_path_factory.getbasetemp())
    assert result.verdict == KILLED, result.describe()
    _assert_applied_in_the_mutant_run_only(result, row)
    _assert_every_designated_case_is_killed(result.runs[1], row.killing)
    assert file_sha256(origin) == before


# --- the same launcher on H5's own fixture rows (the controls) --------------------------------


@pytest.mark.parametrize(
    ("row_id", "verdict"),
    [
        ("H5SELF-KILL", KILLED),
        ("H5SELF-RAISE", KILLED),
        ("H5SELF-SURVIVE", SURVIVED),
        ("H5SELF-RUNTIME", zero("other")),
    ],
)
def test_the_launcher_credits_only_a_real_kill_of_the_h5_fixture_rows(
    row_id: str, verdict: str, tmp_path: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    row = SELF.row(row_id)
    origin = Path(prepare(row).origin)
    before = file_sha256(origin)
    result = ms_round(row, tmp_path, catalogue=SELF_ROWS, short_root=tmp_path_factory.getbasetemp())
    assert result.verdict == verdict, result.describe()
    _assert_applied_in_the_mutant_run_only(result, row)
    assert file_sha256(origin) == before


def test_the_kill_rows_nodes_without_the_row_environment_earn_nothing(
    tmp_path: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    """What a launcher that dropped the H5 variables from the mutant run would produce: the
    designated node passes, no marker is written, and the verdict is not KILLED."""
    row = SELF.row("H5SELF-KILL")
    run = launch(
        row.killing,
        tmp_path / "unarmed",
        row=None,
        catalogue=SELF_ROWS,
        short_root=tmp_path_factory.getbasetemp(),
    )
    assert baseline_problems(run, row.killing) == [], run.output
    assert run.marker is None
    assert classify(run, row.killing, prepare(row)) == zero("other")


def test_a_passenger_node_is_credited_by_h5_but_refused_by_the_strict_check(
    tmp_path: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    """The strict check of the MS rows bites: next to the KILL row's node, a node its mutant does
    not touch (a negative value is still refused) passes; H5 still credits the run, the strict
    check refuses the pair and accepts the row's own node."""
    row = SELF.row("H5SELF-KILL")
    nodes = (*row.killing, _SELF_PASSENGER)
    run = launch(
        nodes,
        tmp_path / "mutant",
        row=row,
        catalogue=SELF_ROWS,
        short_root=tmp_path_factory.getbasetemp(),
    )
    assert classify(run, nodes, prepare(row)) == KILLED, run.output
    with pytest.raises(AssertionError):
        _assert_every_designated_case_is_killed(run, nodes)
    _assert_every_designated_case_is_killed(run, row.killing)


def test_a_mutant_run_past_its_bound_is_killed_and_earns_zero_credit(
    tmp_path: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    """The timeout is the subject: the mutant hangs its test for 600 s, run_bounded kills the
    child's whole session at the bound, and the run is judged a timeout, never a kill."""
    row = SELF.row("H5SELF-TIMEOUT")
    run = launch(
        row.killing,
        tmp_path / "mutant",
        row=row,
        catalogue=SELF_ROWS,
        short_root=tmp_path_factory.getbasetemp(),
        timeout_s=SHORT_TIMEOUT_S,
    )
    assert run.timed_out
    assert run.returncode is None
    assert classify(run, row.killing, prepare(row)) == zero("timeout")


# --- ms_round's own refusals: a red baseline before or after, a changed target ----------------


def test_ms_round_gives_a_baseline_red_before_the_mutant_no_credit(
    tmp_path: Path, tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The counted fixture test fails from its third run on; with the counter at 2 the first
    baseline is that run, so ms_round stops there: no mutant run, no second baseline."""
    row = SELF.row("H5SELF-BASELINE")
    counter = tmp_path / "runs"
    counter.write_text("2", encoding="utf-8")
    monkeypatch.setenv(RUNS_ENV, str(counter))
    result = ms_round(
        row, tmp_path / "round", catalogue=SELF_ROWS, short_root=tmp_path_factory.getbasetemp()
    )
    assert result.verdict == BASELINE_RED, result.describe()
    assert not result.detail.startswith("after:"), result.detail
    assert len(result.runs) == 1
    assert result.runs[0].marker is None
    assert counter.read_text(encoding="utf-8") == "3"


def test_ms_round_gives_a_baseline_red_after_the_mutant_no_credit(
    tmp_path: Path, tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With a fresh counter the baseline (run 1) and the applied mutant (run 2) pass and the
    second baseline (run 3) fails: the round is BASELINE_RED after the mutant, never credited."""
    row = SELF.row("H5SELF-BASELINE")
    counter = tmp_path / "runs"
    monkeypatch.setenv(RUNS_ENV, str(counter))
    result = ms_round(
        row, tmp_path / "round", catalogue=SELF_ROWS, short_root=tmp_path_factory.getbasetemp()
    )
    assert result.verdict == BASELINE_RED, result.describe()
    assert result.detail.startswith("after:"), result.detail
    assert len(result.runs) == 3
    _assert_applied_in_the_mutant_run_only(result, row)
    assert counter.read_text(encoding="utf-8") == "3"


def test_ms_round_gives_a_target_whose_sha256_changed_no_credit(
    tmp_path: Path, tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ms_round's last step reads the target's SHA-256 again through this module's
    ``file_sha256``; the test substitutes that name in ms_round's own namespace (the target on
    disk is never written) and the KILL row's would-be kill becomes DISK_CHANGED."""
    row = SELF.row("H5SELF-KILL")
    origin = Path(prepare(row).origin)
    real_sha256 = file_sha256
    before = real_sha256(origin)
    monkeypatch.setitem(ms_round.__globals__, "file_sha256", lambda _path: "0" * 64)
    result = ms_round(row, tmp_path, catalogue=SELF_ROWS, short_root=tmp_path_factory.getbasetemp())
    assert result.verdict == DISK_CHANGED, result.describe()
    assert len(result.runs) == 3
    _assert_applied_in_the_mutant_run_only(result, row)
    assert classify(result.runs[1], row.killing, prepare(row)) == KILLED
    assert real_sha256(origin) == before
