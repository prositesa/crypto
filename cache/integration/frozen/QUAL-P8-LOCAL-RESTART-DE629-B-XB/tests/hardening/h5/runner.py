"""P5 H5 runner: one RUN row through baseline, mutant and baseline child pytest runs.

The kill rules (P5 PLAN E2 clarification ~1179) are applied here to every RUN row. An IN_SUITE
row is not judged here: test_mutation_round.py only proves that its named tests/hardening
mutation test exists and is collected; that test's own helper (tests/hardening/h1..h4) applies
the mutant and credits it, under that helper's rules (it runs no after-baseline). The kill rules
of a RUN row:

* a valid GREEN baseline of the designated killing node(s) on unmutated code, before and after
  the mutant: exit 0, every designated node collected, every one of its cases passed (no skip,
  no error), and no applied marker (the plugin did nothing);
* an exact, complete mutation: the anchor occurs exactly once in the named target (checked here
  and again in the child), and the child's applied marker repeats this side's own file, source
  and mutated SHA-256 with the import outcome ``ok``; a mutated text equal to the source is a
  no-op;
* kill credit only when a designated node fails in its CALL phase with AssertionError,
  pytest.fail.Exception (``Failed``) or ``DID NOT RAISE``, every other designated case passing
  or failing the same way, and pytest exiting 1; a collection, import, setup, teardown, skip,
  timeout, other exception or INFRA outcome gets ZERO credit and is reported as such
  (``ZERO_CREDIT:<setup|collection|import|timeout|other>``); a mutant every designated case
  passes is ``SURVIVED``;
* the target's bytes on disk are the same before, during and after the round (the plugin only
  reads them; the round checks the SHA-256 of the file).

Each child is ``sys.executable -m pytest -q -c <root>/pyproject.toml --rootdir=<root> -p
no:cacheprovider --basetemp=<short> -p tests.hardening.h5.plugin --junitxml=<own> <nodes>`` in
the project root, with the parent's environment (the leg's) minus the H5 variables, plus them for
the mutant; every child has a timeout. The configuration is pinned to the project's (the one the
whole gate runs under): given tests/safebox nodes alone, pytest would otherwise take
tests/safebox/pytest.ini and root the run there, and the JUnit classnames would stop matching
the node ids. Given ``short_root`` (test_mutation_round.py hands in the parent run's own
basetemp, on the leg's local disk), the basetemp is a fresh short directory there (removed
after the child), so an AF_UNIX socket path in a child test's tmp_path stays within the 108
bytes of sun_path as it does in the leg itself; without it, ``<work>/basetemp``. The child
``--collect-only`` of an IN_SUITE row runs under the same pinned configuration. The
verdict is read from the JUnit XML pytest wrote: a call-phase failure is a ``<failure>`` whose
message is pytest's crash line (``assert ...`` for a rewritten assertion, ``AssertionError...``,
``Failed: ...``), a setup error an ``<error>`` "failed on setup", a collection error an
``<error>`` "collection failure".
"""

import hashlib
import importlib.util
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from tests.hardening.h5.catalogue import (
    CATALOGUE_ENV,
    H5_ENVIRONMENT,
    MARK_ENV,
    PROJECT_ROOT,
    ROW_ENV,
    ROWS,
    Mutant,
    Row,
    make_mutant,
)
from tests.hardening.h5.plugin import IMPORT_OK

PLUGIN: Final = "tests.hardening.h5.plugin"
PROJECT_CONFIG: Final = PROJECT_ROOT / "pyproject.toml"
# Every child runs under the project's own configuration, rooted at the project.
PINNED: Final = ("-c", str(PROJECT_CONFIG), f"--rootdir={PROJECT_ROOT}", "-p", "no:cacheprovider")
SHORT_PREFIX: Final = "h5-"
CHILD_TIMEOUT_S: Final = 600
OUTPUT_TAIL: Final = 4000
PYTEST_ALL_PASSED: Final = 0
PYTEST_SOME_FAILED: Final = 1

KILLED: Final = "KILLED"
SURVIVED: Final = "SURVIVED"
ZERO_CREDIT: Final = "ZERO_CREDIT"
ZERO_REASONS: Final = ("setup", "collection", "import", "timeout", "other")
BASELINE_RED: Final = "BASELINE_RED"
DISK_CHANGED: Final = "DISK_CHANGED"

_FAILED_ON_SETUP: Final = "failed on setup"
_COLLECTION_FAILURE: Final = "collection failure"
_OUTCOME_TAGS: Final = frozenset({"failure", "error", "skipped"})


def zero(reason: str) -> str:
    """The ZERO_CREDIT verdict of ``reason``."""
    if reason not in ZERO_REASONS:
        raise ValueError(f"unknown zero-credit reason {reason!r}")
    return f"{ZERO_CREDIT}:{reason}"


@dataclass(frozen=True, slots=True)
class Case:
    """One ``<testcase>`` of the JUnit XML: its address and its outcome elements."""

    classname: str
    name: str
    outcomes: tuple[tuple[str, str], ...]  # (tag, message) of failure / error / skipped

    @property
    def collection_error(self) -> bool:
        """Whether this case is pytest's record of a collection error."""
        return (("error", _COLLECTION_FAILURE)) in self.outcomes


@dataclass(frozen=True, slots=True)
class ChildRun:
    """What one child pytest run left: exit status, cases, applied marker and output tail."""

    returncode: int | None  # None when the child was killed at its timeout
    timed_out: bool
    cases: tuple[Case, ...] | None  # None when no readable JUnit XML was written
    marker: dict[str, str] | None
    output: str


def junit_address(node: str) -> tuple[str, str]:
    """``(classname, name)`` pytest's JUnit XML gives ``node`` (its mangle_test_address)."""
    path, bracket, params = node.partition("[")
    names = path.split("::")
    names[0] = names[0].replace("/", ".").removesuffix(".py")
    names[-1] += bracket + params
    return ".".join(names[:-1]), names[-1]


def node_cases(node: str, cases: Sequence[Case]) -> tuple[Case, ...]:
    """The cases of ``node``: the node itself, or every parameter case of an unbracketed one."""
    classname, name = junit_address(node)
    return tuple(
        case
        for case in cases
        if case.classname == classname
        and (case.name == name or ("[" not in name and case.name.startswith(name + "[")))
    )


def parse_junit(path: Path) -> tuple[Case, ...] | None:
    """Every case of the JUnit XML at ``path`` (None when it is missing or unreadable)."""
    if not path.is_file():
        return None
    try:
        # The XML is the one the child pytest of this round just wrote into its own directory.
        root = ET.fromstring(path.read_bytes())  # noqa: S314
    except ET.ParseError:
        return None
    return tuple(
        Case(
            classname=element.get("classname", ""),
            name=element.get("name", ""),
            outcomes=tuple(
                (child.tag, child.get("message", ""))
                for child in element
                if child.tag in _OUTCOME_TAGS
            ),
        )
        for element in root.iter("testcase")
    )


def read_marker(path: Path) -> dict[str, str] | None:
    """The applied marker the child plugin wrote (None: none, or not a string-valued object)."""
    if not path.is_file():
        return None
    try:
        loaded: object = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None
    if not isinstance(loaded, dict):
        return None
    if not all(isinstance(key, str) and isinstance(value, str) for key, value in loaded.items()):
        return None
    return {str(key): str(value) for key, value in loaded.items()}


def child_environment(row: Row | None, catalogue: Path, mark: Path) -> dict[str, str]:
    """The parent's environment without the H5 variables, plus them for a mutant run."""
    environment = {key: value for key, value in os.environ.items() if key not in H5_ENVIRONMENT}
    if row is not None:
        environment |= {ROW_ENV: row.row_id, MARK_ENV: str(mark), CATALOGUE_ENV: str(catalogue)}
    return environment


def _writable(function: Callable[..., object], path: str, _error: BaseException) -> None:
    """rmtree's retry of one entry: its directory (and the entry, a directory) made writable."""
    entry = Path(path)
    entry.parent.chmod(stat.S_IRWXU)
    if entry.is_dir() and not entry.is_symlink():
        entry.chmod(stat.S_IRWXU)
    function(path)


@contextmanager
def child_basetemp(work: Path, short_root: Path | None) -> Iterator[Path]:
    """The basetemp of one child: ``work/basetemp`` or, given ``short_root``, a fresh short
    directory there, removed with everything in it afterwards.

    ``short_root`` is the parent run's own basetemp (``tmp_path_factory.getbasetemp()``): on the
    leg's local disk (a Store refuses a database on the container's overlay, so never /tmp), and
    short enough that an AF_UNIX path in a child test's tmp_path fits the 108 bytes of sun_path."""
    if short_root is None:
        yield work / "basetemp"
        return
    holder = Path(tempfile.mkdtemp(prefix=SHORT_PREFIX, dir=short_root))
    try:
        yield holder / "t"
    finally:
        try:
            shutil.rmtree(holder, onexc=_writable)
        except OSError:
            shutil.rmtree(holder, ignore_errors=True)


def child_command(nodes: Sequence[str], basetemp: Path, *extra: str) -> list[str]:
    """The child pytest command: the project config pinned, a short basetemp, ``extra``."""
    return [
        sys.executable, "-m", "pytest", "-q", *PINNED, f"--basetemp={basetemp}", *extra, *nodes,
    ]  # fmt: skip


def run_child(
    nodes: Sequence[str],
    work: Path,
    *,
    row: Row | None = None,
    catalogue: Path = ROWS,
    timeout_s: float = CHILD_TIMEOUT_S,
    short_root: Path | None = None,
) -> ChildRun:
    """One child pytest run of ``nodes`` in ``work`` (a fresh directory); a mutant when ``row``."""
    work.mkdir(parents=True)
    junit = work / "junit.xml"
    mark = work / "applied.json"
    with child_basetemp(work, short_root) as basetemp:
        command = child_command(nodes, basetemp, "-p", PLUGIN, f"--junitxml={junit}")
        try:
            done = subprocess.run(
                command,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
                cwd=PROJECT_ROOT,
                env=child_environment(row, catalogue, mark),
                timeout=timeout_s,
            )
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


def collected(
    nodes: Sequence[str],
    work: Path,
    *,
    timeout_s: float = CHILD_TIMEOUT_S,
    short_root: Path | None = None,
) -> tuple[int, tuple[str, ...]]:
    """Exit status and node ids of a child ``--collect-only`` of ``nodes`` (the project config)."""
    work.mkdir(parents=True)
    with child_basetemp(work, short_root) as basetemp:
        done = subprocess.run(
            child_command(nodes, basetemp, "--collect-only"),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            cwd=PROJECT_ROOT,
            env=child_environment(None, ROWS, work / "unused-mark.json"),
            timeout=timeout_s,
        )
    lines = tuple(line.strip() for line in done.stdout.splitlines() if "::" in line)
    return done.returncode, lines


def _tail(output: str | bytes | None) -> str:
    if output is None:
        return ""
    text = output.decode("utf-8", "replace") if isinstance(output, bytes) else output
    return text[-OUTPUT_TAIL:]


def case_state(case: Case) -> str:
    """``passed``, ``kill`` (a qualifying call-phase failure), ``setup`` or ``other``."""
    if not case.outcomes:
        return "passed"
    if any(tag == "error" and text.startswith(_FAILED_ON_SETUP) for tag, text in case.outcomes):
        return "setup"
    if len(case.outcomes) == 1 and case.outcomes[0][0] == "failure":
        return "kill" if qualifying_failure(case.outcomes[0][1]) else "other"
    return "other"


def qualifying_failure(message: str) -> bool:
    """Whether a call-phase crash line is AssertionError, Failed or DID NOT RAISE.

    pytest strips ``AssertionError: `` from a rewritten assertion (its line starts ``assert ``);
    ``pytest.fail`` and ``pytest.raises`` without a raise give ``Failed: ...``.
    """
    head = message.split("\n", 1)[0]
    return head in {"AssertionError", "Failed"} or head.startswith(
        ("assert ", "AssertionError: ", "Failed: ")
    )


def baseline_problems(run: ChildRun, nodes: Sequence[str]) -> list[str]:
    """Why ``run`` is not a valid GREEN baseline of ``nodes`` (empty: it is one)."""
    if run.timed_out:
        return ["the baseline timed out"]
    problems: list[str] = []
    if run.returncode != PYTEST_ALL_PASSED:
        problems.append(f"the baseline exited {run.returncode}")
    if run.marker is not None:
        problems.append("the baseline wrote an applied marker")
    if run.cases is None:
        return [*problems, "the baseline wrote no JUnit XML"]
    for node in nodes:
        cases = node_cases(node, run.cases)
        if not cases:
            problems.append(f"{node} was not collected")
        problems.extend(
            f"{case.classname}::{case.name} did not pass: {case.outcomes}"
            for case in cases
            if case.outcomes
        )
    return problems


def marker_verdict(run: ChildRun, mutant: Mutant) -> str | None:
    """The ZERO_CREDIT verdict the applied marker forces (None: a complete, exact mutation)."""
    marker = run.marker
    if marker is None:
        return zero("other")
    expected = {**mutant.identity(), "import": IMPORT_OK}
    if marker.get("import") != IMPORT_OK and {**marker, "import": IMPORT_OK} == expected:
        return zero("import")
    if marker != expected or mutant.mutated_sha256 == mutant.source_sha256:
        return zero("other")
    return None


def classify(run: ChildRun, nodes: Sequence[str], mutant: Mutant) -> str:
    """KILLED, SURVIVED or ZERO_CREDIT:<reason> of the mutant run ``run``."""
    if run.timed_out:
        return zero("timeout")
    forced = marker_verdict(run, mutant)
    if forced is not None:
        return forced
    return junit_verdict(run, nodes)


def _states(cases: Sequence[Case] | None, nodes: Sequence[str]) -> list[str] | None:
    if cases is None:
        return None
    states = ["collection"] if any(case.collection_error for case in cases) else []
    for node in nodes:
        matched = node_cases(node, cases)
        states.extend([case_state(case) for case in matched] or ["collection"])
    return states


def junit_verdict(run: ChildRun, nodes: Sequence[str]) -> str:
    """The verdict the JUnit XML and the exit status of an applied mutant's run give."""
    states = _states(run.cases, nodes)
    if states is None:
        return zero("other")
    for reason in ("collection", "setup", "other"):
        if reason in states:
            return zero(reason)
    if "kill" in states:
        return KILLED if run.returncode == PYTEST_SOME_FAILED else zero("other")
    return SURVIVED if run.returncode == PYTEST_ALL_PASSED else zero("other")


def file_sha256(path: Path) -> str:
    """The SHA-256 of the bytes at ``path``."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(row: Row) -> Mutant:
    """The exact mutant of ``row`` (raises AnchorError unless the anchor occurs exactly once)."""
    if row.module is None:
        raise ValueError(f"row {row.row_id!r} names no module")
    spec = importlib.util.find_spec(row.module)
    if spec is None or spec.origin is None or not spec.origin.endswith(".py"):
        raise ValueError(f"row {row.row_id!r}: {row.module} has no .py source")
    return make_mutant(row, spec.origin, Path(spec.origin).read_bytes())


@dataclass(frozen=True, slots=True)
class RoundResult:
    """The verdict of one row's round and the runs behind it."""

    row_id: str
    verdict: str
    detail: str
    runs: tuple[ChildRun, ...]

    def describe(self) -> str:
        """Retain each phase's actual failures, including the mutant before its clean baseline."""
        parts = [f"{self.row_id}: {self.verdict} ({self.detail})"]
        phases = ("before", "mutant", "after")
        for index, run in enumerate(self.runs):
            phase = phases[index] if index < len(phases) else f"run-{index}"
            failures = [case for case in run.cases or () if case.outcomes]
            parts.append(
                f"phase={phase} returncode={run.returncode} timed_out={run.timed_out} "
                f"failed_cases={len(failures)}"
            )
            for case in failures[:8]:
                outcomes = tuple((tag, message[:512]) for tag, message in case.outcomes)
                parts.append(f"{case.classname}::{case.name}: {outcomes!r}")
            if index == 1 or len(self.runs) == 1 or run.returncode != PYTEST_ALL_PASSED:
                parts.append(run.output)
        return "\n".join(parts)


def mutation_round(
    row: Row,
    work: Path,
    *,
    catalogue: Path = ROWS,
    timeout_s: float = CHILD_TIMEOUT_S,
    short_root: Path | None = None,
) -> RoundResult:
    """Baseline, mutant and baseline again of ``row`` in ``work``, judged by the kill rules."""
    mutant = prepare(row)
    origin = Path(mutant.origin)
    nodes = row.killing
    before = run_child(nodes, work / "before", timeout_s=timeout_s, short_root=short_root)
    problems = baseline_problems(before, nodes)
    if problems:
        return RoundResult(row.row_id, BASELINE_RED, "; ".join(problems), (before,))
    mutated = run_child(
        nodes,
        work / "mutant",
        row=row,
        catalogue=catalogue,
        timeout_s=timeout_s,
        short_root=short_root,
    )
    verdict = classify(mutated, nodes, mutant)
    after = run_child(nodes, work / "after", timeout_s=timeout_s, short_root=short_root)
    runs = (before, mutated, after)
    problems = baseline_problems(after, nodes)
    if problems:
        return RoundResult(row.row_id, BASELINE_RED, "after: " + "; ".join(problems), runs)
    if file_sha256(origin) != mutant.file_sha256:
        return RoundResult(row.row_id, DISK_CHANGED, f"{origin} changed during the round", runs)
    return RoundResult(
        row.row_id,
        verdict,
        f"expected marker {mutant.identity()}; observed marker {mutated.marker}",
        runs,
    )
