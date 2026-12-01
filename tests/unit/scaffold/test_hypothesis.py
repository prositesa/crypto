"""The property-test setup is deterministic where a gate needs it and seed-independent everywhere.

SWSC-03: a property whose oracle was wrong for one input failed for about one random seed in
eight, and Hypothesis then replayed the stored example on every later run, so the exit key
``regression_green`` was not reproducible. The profiles in ``tests/conftest.py`` and the seeded
runs below keep that from coming back.
"""

import ast
import contextlib
import os
import signal
import subprocess
import sys
from pathlib import Path
from typing import Literal, overload

import pytest
from hypothesis import settings
from hypothesis.configuration import storage_directory

from tests.conftest import (
    DEFAULT_PROFILE,
    DERANDOMIZED_PROFILES,
    EXAMPLES_BY_PROFILE,
    HYPOTHESIS_DATABASE_DIRECTORY,
    HYPOTHESIS_HOME,
    HYPOTHESIS_PROFILE_ENV,
    PROFILES_WITH_DATABASE,
    PROJECT_ROOT,
    TESTS_ROOT,
)
from trader_domain.clock import SystemClock

# Two different seeds, as the review asked. Seed 1 is the one that reproduced SWSC-03 on the old
# oracle; a fixed pair keeps this test itself deterministic.
SEEDS = (1, 2)
# Complete native65-module/dev100 runs: 618.273 s and 601.312 s under recorded router load.
# Twice the measured maximum, rounded up to60 s; session kill/reap bounds stay unchanged.
SEEDED_RUN_TIMEOUT_S = 1260
# After a bounded run is killed, how long its output pipes may take to close. The whole session
# is killed, so they close at once; the bound only keeps a process that left the session (it
# would have to call setsid itself) from turning the kill into a new wait.
REAP_TIMEOUT_S = 60
GATE_PROFILE = "gate"


def property_test_files() -> list[Path]:
    """Every test module (except this one) that imports Hypothesis."""
    return [
        path
        for path in sorted(TESTS_ROOT.rglob("test_*.py"))
        if path.name != Path(__file__).name and _imports_hypothesis(path)
    ]


def _imports_hypothesis(path: Path) -> bool:
    """True when the module really imports Hypothesis (a mention inside a string does not count)."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import) and any(
            alias.name.split(".")[0] == "hypothesis" for alias in node.names
        ):
            return True
        if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "hypothesis":
            return True
    return False


def test_the_property_test_files_are_found() -> None:
    names = {path.name for path in property_test_files()}
    assert {"test_properties.py", "test_grade.py"} <= names


def test_the_registered_profiles_are_the_documented_ones() -> None:
    assert set(EXAMPLES_BY_PROFILE) == {"dev", "ci", "gate", "thorough"}
    assert EXAMPLES_BY_PROFILE["dev"] == 100
    assert EXAMPLES_BY_PROFILE["thorough"] == 10_000  # AR-P-04 exit profile
    for name, examples in EXAMPLES_BY_PROFILE.items():
        assert settings.get_profile(name).max_examples == examples, name
        assert settings.get_profile(name).deadline is None, name


def test_the_default_profile_is_the_local_developer_profile() -> None:
    assert DEFAULT_PROFILE == "dev"
    assert frozenset({"dev"}) == PROFILES_WITH_DATABASE


def test_only_the_dev_profile_has_an_example_database() -> None:
    for name in EXAMPLES_BY_PROFILE:
        database = settings.get_profile(name).database
        if name in PROFILES_WITH_DATABASE:
            assert database is not None, name
        else:
            assert database is None, f"{name}: a stored example must not decide a gate run"


def test_the_gate_profile_is_derandomized_and_no_other_profile_is() -> None:
    assert GATE_PROFILE in DERANDOMIZED_PROFILES
    for name in EXAMPLES_BY_PROFILE:
        assert settings.get_profile(name).derandomize == (name in DERANDOMIZED_PROFILES), name


def test_a_profile_without_a_database_prints_the_blob_that_reproduces_a_failure() -> None:
    for name in EXAMPLES_BY_PROFILE:
        assert settings.get_profile(name).print_blob == (name not in PROFILES_WITH_DATABASE), name


def test_hypothesis_storage_stays_under_the_cache_directory() -> None:
    """Hypothesis keeps its constants cache and scratch files under ``.cache``.

    The configured location is checked, not the file system: an ad hoc Hypothesis script run from
    the project root by a developer creates ``.hypothesis`` without involving the test suite.
    """
    cache = PROJECT_ROOT / ".cache"
    assert HYPOTHESIS_HOME.is_relative_to(cache)
    assert HYPOTHESIS_DATABASE_DIRECTORY.is_relative_to(HYPOTHESIS_HOME)
    resolved = storage_directory("constants", intent_to_write=False).path
    assert Path(resolved).is_relative_to(HYPOTHESIS_HOME)


def run_under_seed(
    files: list[Path], seed: int, *, cwd: Path, basetemp: Path
) -> subprocess.CompletedProcess[str]:
    """Run the properties in ``files`` with ``--hypothesis-seed=seed``.

    An explicit seed overrides the random choice (and the profile's ``derandomize``) and keeps the
    run away from the example database. The profile is forced to ``dev`` so that an outer
    ``thorough`` run does not nest 10000 examples, and UTF-8 is forced so that the captured output
    decodes whatever the locale is.

    Hypothesis marks its properties, including state-machine ``runTest`` methods. Select that
    marker so ordinary tests in the same modules are not replayed for every seed. Keep the
    default external-system exclusions too: an explicit ``-m`` replaces pytest's configured one.

    ``basetemp`` keeps the nested run's temporary directories under the outer run's own (a
    ``tmp_path``): the Store refuses a database off a local disk, and pytest's default, ``/tmp``,
    is the container's overlay root in the Linux gate and often a tmpfs elsewhere.
    """
    environment = {**os.environ, HYPOTHESIS_PROFILE_ENV: DEFAULT_PROFILE, "PYTHONUTF8": "1"}
    command = [
        sys.executable, "-m", "pytest", *(str(path) for path in files),
        "-m", "hypothesis and not probes and not soak",
        "-p", "no:cacheprovider", "-q", f"--hypothesis-seed={seed}", f"--basetemp={basetemp}",
    ]  # fmt: skip
    return run_bounded(command, cwd=cwd, env=environment, timeout_s=SEEDED_RUN_TIMEOUT_S)


@overload
def run_bounded(
    command: list[str] | tuple[str, ...],
    *,
    cwd: Path | None,
    env: dict[str, str] | None,
    timeout_s: float,
    text: Literal[False],
    stdin: int | None = None,
    pass_fds: tuple[int, ...] = (),
    user: int | None = None,
    group: int | None = None,
    extra_groups: list[int] | None = None,
    umask: int = -1,
    check: bool = False,
) -> subprocess.CompletedProcess[bytes]: ...


@overload
def run_bounded(
    command: list[str] | tuple[str, ...],
    *,
    cwd: Path | None,
    env: dict[str, str] | None,
    timeout_s: float,
    text: Literal[True] = True,
    stdin: int | None = None,
    pass_fds: tuple[int, ...] = (),
    user: int | None = None,
    group: int | None = None,
    extra_groups: list[int] | None = None,
    umask: int = -1,
    check: bool = False,
) -> subprocess.CompletedProcess[str]: ...


def run_bounded(  # noqa: PLR0913 -- Explicit compatibility for four owned child harnesses.
    command: list[str] | tuple[str, ...],
    *,
    cwd: Path | None,
    env: dict[str, str] | None,
    timeout_s: float,
    text: bool = True,
    stdin: int | None = None,
    pass_fds: tuple[int, ...] = (),
    user: int | None = None,
    group: int | None = None,
    extra_groups: list[int] | None = None,
    umask: int = -1,
    check: bool = False,
) -> subprocess.CompletedProcess[str] | subprocess.CompletedProcess[bytes]:
    """Run ``command`` in its own session and, past ``timeout_s``, kill the whole session.

    ``subprocess.run(timeout=...)`` kills only the child and then waits for the output pipes to
    close. A process the nested pytest started (the multiprocessing forkserver, a broker, a crash
    child) can hold them open, and that wait never ends: TRAIN5R2-966bbe112 run-0001 sat in this
    test on both legs until the gate's 3 h leg timeout killed them. Killing the session closes the
    pipes, and the original ``TimeoutExpired`` is raised, so a hung nested run fails here.
    """
    with subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=text,
        encoding="utf-8" if text else None,
        cwd=cwd,
        env=env,
        start_new_session=True,
        stdin=stdin,
        pass_fds=pass_fds,
        user=user,
        group=group,
        extra_groups=extra_groups,
        umask=umask,
    ) as process:
        try:
            stdout, stderr = process.communicate(timeout=timeout_s)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            with contextlib.suppress(subprocess.TimeoutExpired):
                process.communicate(timeout=REAP_TIMEOUT_S)
            raise
    if text:
        assert isinstance(stdout, str)
        assert isinstance(stderr, str)
        completed = subprocess.CompletedProcess(command, process.returncode, stdout, stderr)
        if check:
            completed.check_returncode()
        return completed
    assert isinstance(stdout, bytes)
    assert isinstance(stderr, bytes)
    binary = subprocess.CompletedProcess(command, process.returncode, stdout, stderr)
    if check:
        binary.check_returncode()
    return binary


@pytest.mark.parametrize("seed", SEEDS)
def test_every_property_test_passes_under_a_fixed_seed(seed: int, tmp_path: Path) -> None:
    files = property_test_files()
    assert files
    done = run_under_seed(files, seed, cwd=PROJECT_ROOT, basetemp=tmp_path / "nested")
    assert done.returncode == 0, f"seed {seed}:\n{done.stdout[-6000:]}\n{done.stderr[-2000:]}"


def test_a_bounded_run_past_its_limit_is_killed_with_every_process_it_started() -> None:
    """A grandchild that inherits the output pipes cannot make the bounded run wait for it.

    The child starts a grandchild that sleeps for 600 s with the child's stdout and stderr, then
    sleeps itself. ``subprocess.run`` would kill the child at the limit and then wait about 600 s
    for the grandchild to close the pipes; the bounded run kills both and raises at once."""
    script = (
        "import subprocess, sys, time\n"
        "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(600)'])\n"
        "time.sleep(600)\n"
    )
    clock = SystemClock()
    started = clock.monotonic_ns()
    with pytest.raises(subprocess.TimeoutExpired):
        run_bounded(
            [sys.executable, "-c", script], cwd=PROJECT_ROOT, env=dict(os.environ), timeout_s=10
        )
    assert clock.monotonic_ns() - started < REAP_TIMEOUT_S * 1_000_000_000


def test_the_seeded_run_reports_a_failing_property(tmp_path: Path) -> None:
    """The nested run is not a rubber stamp: a property that is false makes it fail."""
    planted = tmp_path / "test_planted.py"
    planted.write_text(
        "from hypothesis import given, strategies as st\n\n\n"
        "@given(st.integers(min_value=0, max_value=3))\n"
        "def test_planted(value: int) -> None:\n"
        "    assert value != 2\n",
        encoding="utf-8",
    )
    done = run_under_seed([planted], SEEDS[0], cwd=tmp_path, basetemp=tmp_path / "nested")
    assert done.returncode != 0
    assert "value=2" in done.stdout


def test_the_seeded_run_keeps_properties_and_excludes_ordinary_and_external_tests(
    tmp_path: Path,
) -> None:
    """Exercise real plugin selection, including generated state-machine properties."""
    (tmp_path / "pytest.ini").write_text(
        "[pytest]\n"
        "addopts = --strict-markers -m 'not probes and not soak'\n"
        "markers =\n"
        "    probes: needs an external system\n"
        "    soak: long-running campaign\n",
        encoding="utf-8",
    )
    planted = tmp_path / "test_selection.py"
    planted.write_text(
        "import pytest\n"
        "from hypothesis import given, settings, strategies as st\n"
        "from hypothesis.stateful import RuleBasedStateMachine, rule\n\n"
        "@given(st.just(1))\n"
        "def test_property(value):\n"
        "    assert value == 1\n\n"
        "class Machine(RuleBasedStateMachine):\n"
        "    @rule()\n"
        "    def step(self):\n"
        "        pass\n\n"
        "TestStateful = Machine.TestCase\n"
        "TestStateful.settings = settings(max_examples=2, stateful_step_count=2)\n\n"
        "def test_ordinary():\n"
        "    raise AssertionError('ordinary test was replayed')\n\n"
        "@pytest.mark.probes\n"
        "@given(st.just(1))\n"
        "def test_probe(value):\n"
        "    raise AssertionError('external probe was executed')\n\n"
        "@pytest.mark.soak\n"
        "@given(st.just(1))\n"
        "def test_soak(value):\n"
        "    raise AssertionError('soak was executed')\n",
        encoding="utf-8",
    )
    done = run_under_seed([planted], SEEDS[0], cwd=tmp_path, basetemp=tmp_path / "nested")
    assert done.returncode == 0, f"{done.stdout}\n{done.stderr}"
    assert "2 passed, 3 deselected" in done.stdout
