"""The fake claude, agy and codex CLIs replay the B5 corpus as real processes (brain plan task B6).

For every Claude, Gemini and ChatGPT (Codex) fixture that is a process run (call, watch, status,
version), the fake writes exactly the fixture's standard output and standard error (each line
followed by ``\\n``), ends with the fixture's exit code or signal, and writes its observation
record. A call that the runner stops (S18-S21) and agy's live-stop watch (S11) wait until the
test stops them; a stopped Codex call then ends with the exit 0 its fixture records (the README's
"Runner-stop endings"). Claude and Codex call runs read their prompt on standard input
(``PromptVia.STDIN``); status and version runs receive empty input, as the original schemaless
execution contract requires. agy does not read standard input. The behaviours a harness needs
are each proven here: a SIG_IGN fake survives TERM and dies on KILL, a grandchild with ``setsid``
reports another session, a 10 MiB flood on standard error finishes when it is drained, S21
writes past the 4 MiB output cap. Cases that need POSIX
signals, ``fork`` or ``/proc`` run on Linux (the authoritative gate), not on Windows.

Each Codex control below and one mutant that turns it RED (lesson 81):

* the replay of every Codex process fixture: the fake writes ``stderr_lines`` to stdout, its
  TERM handler exits 1 instead of the recorded 0, or its old exit-code-first ending lets a
  stopped S18-S21 die by TERM (-15). Dropping ``codex_cli`` from ``FAKE_PROVIDERS`` instead
  fails the behaviour-table check because its ``behaviours.json`` row remains;
* the waiting set: ``waits_to_be_stopped`` back to its exit-code-first rule (Codex S18-S21 then
  leave the set, and ``write_fake`` accepts S18 without a ``sleep_s``);
* the unstopped code: the same old ending (an unstopped Codex S19 then exits 0, not 125);
* standard input: ``read_stdin`` dropped from the Codex default row, ``_stdin_of`` giving a
  Codex call no prompt, or its old provider-only rule sending PROMPT on status/version (the
  observed digest differs from the independent run-kind expectation);
* the arguments: a Codex model the spec's ``model_regex`` refuses;
* the count: a process fixture added, removed or turned into another kind (78 = 27 + 25 + 26).
"""

import ast
import contextlib
import hashlib
import json
import os
import signal
import subprocess
import sys
import threading
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Final

import pytest

from tests.unit.brain.cli_fixtures import FIXTURES, Fixture, load
from tests.unit.brain.fakecli import (
    BEHAVIOUR_KEYS,
    DEFAULT_ROW,
    FAKE_CLI,
    FAKE_PROVIDERS,
    LAUNCHER_MODE,
    PROCESS_KINDS,
    behaviour_of,
    behaviours,
    env_allow,
    fake_argv,
    fake_cli,
    fixture_path,
    read_observation,
    waits_to_be_stopped,
    write_fake,
)
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_specs import SPECS, PromptVia, model_accepted, render_argv, render_env

LINUX: Final = sys.platform == "linux"
ONLY_LINUX: Final = pytest.mark.skipif(not LINUX, reason="POSIX signals, fork and /proc")
TIMEOUT_S: Final = 60.0
TERM_GRACE_S: Final = 1.0
"""How long a SIG_IGN fake must outlive a TERM in this test (the helper's own grace is 5 s)."""
CHUNK: Final = 64 * 1024
PROMPT: Final = b"Return the forecast for the evidence pack.\n"
FLOOD_10_MIB: Final = 10 * 1024 * 1024
UNLISTED_NAME: Final = "FAKECLI_UNLISTED_NAME"
UNLISTED_VALUE: Final = "unlisted-value-never-copied"
CODEX_MODEL: Final = "gpt-6-luna"
"""A model id ``CODEX_SPEC.model_regex`` admits (the model the conformance corpus names)."""
STOPS: Final = frozenset({"S18", "S19", "S20", "S21"})
"""The calls the runner stops: deadline, cancel, memory cap, output cap."""
PROCESS_FIXTURE_COUNTS: Final = {
    ProviderId.CLAUDE_CLI: 27,
    ProviderId.AGY_CLI: 25,
    ProviderId.CODEX_CLI: 26,
}
"""The process fixtures (kind call, watch, status or version) of each fake provider, as counted
from the corpus files' kinds: S16 is a model cell for all three, S25 is not_applicable for agy and
Codex (a status for Claude), and agy has no K01."""
_CLAUDE: Final = ProviderId.CLAUDE_CLI
_AGY: Final = ProviderId.AGY_CLI
_CODEX: Final = ProviderId.CODEX_CLI


def _process_fixtures() -> list[Fixture]:
    found = [
        load(path)
        for provider in FAKE_PROVIDERS
        for path in sorted((FIXTURES / provider.value).glob("*.json"))
    ]
    return [fixture for fixture in found if fixture.kind in PROCESS_KINDS]


PROCESS_FIXTURES: Final = _process_fixtures()


def _needs_posix(fixture: Fixture) -> bool:
    """A signal ending, or a stop the test sends as a POSIX signal (``pass_fds`` too)."""
    return fixture.exit_code is None or waits_to_be_stopped(fixture)


def _param(fixture: Fixture) -> object:
    marks = [ONLY_LINUX] if _needs_posix(fixture) else []
    return pytest.param(fixture, id=f"{fixture.provider.value}/{fixture.path.stem}", marks=marks)


def _arguments(fixture: Fixture) -> list[str]:
    """What the runner would pass after the binary for this kind of run (brain plan 5.2)."""
    spec = SPECS[fixture.provider]
    if fixture.kind == "version":
        return list(spec.version_argv)
    if fixture.kind == "status":
        assert spec.status_argv is not None
        return list(spec.status_argv)
    if fixture.provider is _CLAUDE:
        values = {"schema_json": '{"type":"object"}', "model": "sonnet", "system_file": "/r/in/s"}
    elif fixture.provider is _AGY:
        values = {
            "prompt": "system text then the user text",
            "schema_file": "/r/in/schema.json",
            "model": "gemini-3-pro",
            "print_timeout": "285",
        }
    elif fixture.provider is _CODEX:
        values = {"model": CODEX_MODEL, "schema_file": "/r/in/schema.json"}
    else:
        raise AssertionError(f"no call arguments for {fixture.provider.value}")
    return list(render_argv(spec, values))


@dataclass(frozen=True, slots=True)
class Places:
    """The run's directories: an empty cwd, the account home, the tmp and the observation."""

    cwd: Path
    home: Path
    tmp: Path
    observe: Path


def _places(tmp_path: Path) -> Places:
    places = Places(tmp_path / "cwd", tmp_path / "home", tmp_path / "tmp", tmp_path / "seen.json")
    for directory in (places.cwd, places.home, places.tmp):
        directory.mkdir()
    return places


def _env(
    provider: ProviderId, places: Places, extra: Mapping[str, str] | None = None
) -> dict[str, str]:
    values = {"home": str(places.home), "tmp": str(places.tmp)}
    if provider is _CLAUDE:
        values["api_timeout_ms"] = "290000"
    env = dict(render_env(SPECS[provider], values))
    if sys.platform == "win32":
        env["SYSTEMROOT"] = os.environ["SYSTEMROOT"]  # the interpreter needs it on Windows
    env.update(extra or {})
    return env


class _Drain(threading.Thread):
    """Read one descriptor to its end; ``done`` is set at the end."""

    def __init__(self, fd: int) -> None:
        super().__init__(daemon=True)
        self.fd = fd
        self.data = bytearray()
        self.done = threading.Event()

    def run(self) -> None:
        while block := os.read(self.fd, CHUNK):
            self.data += block
        self.done.set()


@dataclass(frozen=True, slots=True)
class Ready:
    """A pipe whose write end the fake gets as its ``ready_fd``."""

    read_end: int
    write_end: int

    @classmethod
    def open(cls) -> "Ready":
        read_end, write_end = os.pipe()
        return cls(read_end, write_end)


@dataclass(frozen=True, slots=True)
class Run:
    returncode: int
    stdout: bytes
    stderr: bytes


def _run(  # noqa: PLR0913 - one process run with every knob a test sets
    launcher: Path,
    arguments: list[str],
    env: dict[str, str],
    cwd: Path,
    *,
    stdin: bytes | None,
    stop: int | None = None,
    ready: Ready | None = None,
    pass_fds: tuple[int, ...] = (),
) -> Run:
    """Run the fake to its end, or, with ``stop``, until it reports on ``ready`` that every byte
    is written (the fake was written with that ``ready_fd``), then send it ``stop``."""
    if stop is not None:
        assert ready is not None
        pass_fds = (*pass_fds, ready.write_end)
    process = subprocess.Popen(
        [*fake_argv(launcher), *arguments],
        stdin=subprocess.DEVNULL if stdin is None else subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
        cwd=cwd,
        pass_fds=pass_fds,
    )
    try:
        if stop is None:
            out, err = process.communicate(stdin, timeout=TIMEOUT_S)
            return Run(process.returncode, out, err)
        assert ready is not None
        os.close(ready.write_end)  # only the fake holds it now: its end is the pipe's end
        if stdin is not None:
            assert process.stdin is not None
            process.stdin.write(stdin)
            process.stdin.close()
        assert process.stdout is not None
        assert process.stderr is not None
        drains = (
            _Drain(ready.read_end),
            _Drain(process.stdout.fileno()),
            _Drain(process.stderr.fileno()),
        )
        for drain in drains:
            drain.start()
        assert drains[0].done.wait(TIMEOUT_S), "the fake never reported that it wrote everything"
        assert bytes(drains[0].data) == fake_cli.READY, "the fake ended before it wrote everything"
        assert process.poll() is None, "a fake that waits to be stopped ended by itself"
        process.send_signal(stop)
        process.wait(TIMEOUT_S)
        for drain in drains:
            drain.join(TIMEOUT_S)
        return Run(process.returncode, bytes(drains[1].data), bytes(drains[2].data))
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(TIMEOUT_S)
        for stream in (process.stdin, process.stdout, process.stderr):
            if stream is not None:
                stream.close()
        if ready is not None:
            os.close(ready.read_end)


def _stdin_of(fixture: Fixture) -> bytes | None:
    """Match the original execution input: a call prompt, or empty schemaless input."""
    if SPECS[fixture.provider].prompt_via is not PromptVia.STDIN:
        return None
    return PROMPT if fixture.kind == "call" else b""


def _expected_stdout(fixture: Fixture, behaviour: Mapping[str, object]) -> bytes:
    flood = behaviour.get("stdout_flood_bytes", 0)
    assert isinstance(flood, int)
    return fixture.stdout.encode("utf-8") + b"x" * flood


def _expected_stderr(fixture: Fixture, behaviour: Mapping[str, object]) -> bytes:
    flood = behaviour.get("stderr_flood_bytes", 0)
    assert isinstance(flood, int)
    return b"x" * flood + fixture.stderr.encode("utf-8")


# --- the behaviour table ------------------------------------------------------------------------


def test_the_behaviour_table_names_only_fakes_known_scenarios_and_known_keys() -> None:
    table = behaviours()
    assert set(table) == set(FAKE_PROVIDERS)
    for provider, rows in table.items():
        assert DEFAULT_ROW in rows
        for scenario, row in rows.items():
            assert set(row) <= BEHAVIOUR_KEYS
            if scenario != DEFAULT_ROW:
                assert load(fixture_path(provider, scenario)).kind in PROCESS_KINDS


def test_claude_reads_its_prompt_on_stdin_and_agy_does_not() -> None:
    """Brain plan 5.2: Claude takes the prompt on standard input, agy in the argument vector."""
    assert behaviour_of(_CLAUDE, "S01") == {"read_stdin": True}
    assert behaviour_of(_AGY, "S01") == {}


def test_codex_reads_its_prompt_on_stdin_as_its_spec_says() -> None:
    """``CODEX_ARGV`` runs ``exec -`` with ``PromptVia.STDIN``: the prompt comes on standard input,
    for call scenarios, the stopped ones included; status/version have no prompt."""
    assert SPECS[_CODEX].argv_template[:2] == ("exec", "-")
    assert SPECS[_CODEX].prompt_via is PromptVia.STDIN
    assert behaviour_of(_CODEX, "S01") == {"read_stdin": True}
    for scenario in STOPS:
        assert behaviour_of(_CODEX, scenario)["read_stdin"] is True
    for provider in FAKE_PROVIDERS:
        reads = behaviour_of(provider, "S01").get("read_stdin", False)
        assert reads is (SPECS[provider].prompt_via is PromptVia.STDIN), provider
        fixture = load(fixture_path(provider, "S01"))
        assert (_stdin_of(fixture) is not None) is reads, provider


def test_every_fixture_the_runner_must_stop_waits_and_every_other_does_not() -> None:
    waiting = {
        (fixture.provider, fixture.scenario)
        for fixture in PROCESS_FIXTURES
        if waits_to_be_stopped(fixture)
    }
    assert waiting == {(p, s) for p in FAKE_PROVIDERS for s in STOPS} | {(_AGY, "S11")}
    for provider, scenario in waiting:
        sleep_s = behaviour_of(provider, scenario).get("sleep_s")
        assert isinstance(sleep_s, int | float)
        assert sleep_s >= 30


def test_a_stopped_codex_call_waits_for_its_stop_and_keeps_its_recorded_exit() -> None:
    """Codex S18-S21 record the runner's stop with exit 0 and no signal (the README's
    "Runner-stop endings": the helper reports the CLI's own raw waitpid status after its TERM),
    so they wait to be stopped because of the stop, not because of a missing exit code."""
    for scenario in sorted(STOPS):
        fixture = load(fixture_path(_CODEX, scenario))
        assert fixture.kind == "call"
        assert fixture.stop is not None
        assert (fixture.exit_code, fixture.signal) == (0, None)
        assert waits_to_be_stopped(fixture)
        assert waits_to_be_stopped(replace(fixture, exit_code=None, signal=int(signal.SIGTERM)))
        assert not waits_to_be_stopped(replace(fixture, stop=None))


def test_the_output_cap_scenario_writes_past_the_four_mib_cap() -> None:
    for provider in FAKE_PROVIDERS:
        assert behaviour_of(provider, "S21")["stdout_flood_bytes"] == 4 * 1024 * 1024 + 1


def test_every_process_fixture_of_a_fake_provider_gets_a_fake(tmp_path: Path) -> None:
    covered = set()
    for fixture in PROCESS_FIXTURES:
        launcher = write_fake(tmp_path, fixture.provider, fixture.scenario)
        assert launcher.is_file()
        covered.add((fixture.provider, fixture.scenario))
    assert set(FAKE_PROVIDERS) == set(PROCESS_FIXTURE_COUNTS)
    assert Counter(provider for provider, _ in covered) == PROCESS_FIXTURE_COUNTS
    assert len(covered) == len(PROCESS_FIXTURES) == 78


# --- replay of the corpus -------------------------------------------------------------------------


@pytest.mark.parametrize("fixture", [_param(fixture) for fixture in PROCESS_FIXTURES])
def test_a_fake_replays_its_fixture_bytes_and_ending(tmp_path: Path, fixture: Fixture) -> None:
    places = _places(tmp_path)
    behaviour = behaviour_of(fixture.provider, fixture.scenario)
    arguments = _arguments(fixture)
    stdin = _stdin_of(fixture)
    if waits_to_be_stopped(fixture):
        ready = Ready.open()
        launcher = write_fake(
            tmp_path,
            fixture.provider,
            fixture.scenario,
            observe=places.observe,
            ready_fd=ready.write_end,
        )
        stop = signal.SIGTERM if fixture.signal is None else fixture.signal
        run = _run(
            launcher,
            arguments,
            _env(fixture.provider, places),
            places.cwd,
            stdin=stdin,
            stop=stop,
            ready=ready,
        )
        # A stop's signal ends the call, unless the fixture records the exit code the CLI ended
        # with once that TERM arrived (Codex S18-S21: exit 0).
        stopped = -stop if fixture.exit_code is None else fixture.exit_code
        assert run.returncode == stopped
    else:
        launcher = write_fake(tmp_path, fixture.provider, fixture.scenario, observe=places.observe)
        run = _run(
            launcher,
            arguments,
            _env(fixture.provider, places),
            places.cwd,
            stdin=stdin,
        )
        ending = fixture.exit_code if fixture.exit_code is not None else -(fixture.signal or 0)
        assert run.returncode == ending
    assert run.stdout == _expected_stdout(fixture, behaviour)
    assert run.stderr == _expected_stderr(fixture, behaviour)
    seen = read_observation(places.observe)
    assert (seen["provider"], seen["scenario"]) == (fixture.provider.value, fixture.scenario)
    assert seen["argv"] == arguments
    # Independent of _stdin_of: its old provider-only rule must fail for schemaless runs.
    expected_input = PROMPT if fixture.kind == "call" else b""
    expected_digest = (
        hashlib.sha256(expected_input).hexdigest() if behaviour.get("read_stdin") else None
    )
    assert seen["stdin_sha256"] == expected_digest


# --- the observation record ---------------------------------------------------------------------


def test_the_observation_names_every_variable_but_copies_only_allow_listed_values(
    tmp_path: Path,
) -> None:
    places = _places(tmp_path)
    launcher = write_fake(tmp_path, _CLAUDE, "S01", observe=places.observe)
    env = _env(_CLAUDE, places, {UNLISTED_NAME: UNLISTED_VALUE})
    arguments = _arguments(load(fixture_path(_CLAUDE, "S01")))
    run = _run(launcher, arguments, env, places.cwd, stdin=PROMPT)
    assert run.returncode == 0
    seen = read_observation(places.observe)
    assert seen["argv"] == arguments
    assert seen["env_names"] == sorted(env)
    assert seen["env_values"] == {name: env[name] for name in sorted(env_allow(_CLAUDE))}
    assert UNLISTED_VALUE not in places.observe.read_text(encoding="utf-8")
    assert seen["stdin_sha256"] == hashlib.sha256(PROMPT).hexdigest()
    assert Path(str(seen["cwd"])).resolve() == places.cwd.resolve()
    assert seen["cwd_empty"] is True
    assert isinstance(seen["pid"], int)
    assert seen["grandchild"] is None


def test_agy_does_not_read_stdin_and_says_so(tmp_path: Path) -> None:
    places = _places(tmp_path)
    launcher = write_fake(tmp_path, _AGY, "S01", observe=places.observe)
    run = _run(launcher, [], _env(_AGY, places), places.cwd, stdin=None)
    assert run.returncode == 0
    assert read_observation(places.observe)["stdin_sha256"] is None


def test_a_cwd_that_is_not_empty_is_seen(tmp_path: Path) -> None:
    places = _places(tmp_path)
    (places.cwd / "left-over").write_text("x", encoding="utf-8")
    launcher = write_fake(tmp_path, _AGY, "S01", observe=places.observe)
    _run(launcher, [], _env(_AGY, places), places.cwd, stdin=None)
    assert read_observation(places.observe)["cwd_empty"] is False


@ONLY_LINUX
def test_the_observation_has_the_pid_group_session_and_only_the_standard_streams(
    tmp_path: Path,
) -> None:
    places = _places(tmp_path)
    launcher = write_fake(tmp_path, _AGY, "S01", observe=places.observe)
    process = subprocess.Popen(
        fake_argv(launcher),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        env=_env(_AGY, places),
        cwd=places.cwd,
        start_new_session=True,
    )
    assert process.wait(TIMEOUT_S) == 0
    seen = read_observation(places.observe)
    assert seen["pid"] == process.pid  # the launcher execs the interpreter: one process
    assert seen["pgid"] == seen["sid"] == process.pid
    assert seen["fds"] == [0, 1, 2]


@ONLY_LINUX
def test_an_extra_descriptor_is_seen(tmp_path: Path) -> None:
    places = _places(tmp_path)
    launcher = write_fake(tmp_path, _AGY, "S01", observe=places.observe)
    read_end, write_end = os.pipe()
    try:
        run = _run(launcher, [], _env(_AGY, places), places.cwd, stdin=None, pass_fds=(read_end,))
    finally:
        os.close(read_end)
        os.close(write_end)
    assert run.returncode == 0
    assert read_observation(places.observe)["fds"] == [0, 1, 2, read_end]


# --- process behaviours ---------------------------------------------------------------------------


@ONLY_LINUX
def test_a_sig_ign_fake_survives_term_and_dies_on_kill(tmp_path: Path) -> None:
    """The helper's TERM, grace, KILL escalation needs a CLI that ignores TERM (M16)."""
    places = _places(tmp_path)
    ready = Ready.open()
    behaviour = {"ignore_sigterm": True, "sleep_s": 60}
    launcher = write_fake(tmp_path, _AGY, "S01", behaviour, ready_fd=ready.write_end)
    process = subprocess.Popen(
        fake_argv(launcher),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        env=_env(_AGY, places),
        cwd=places.cwd,
        pass_fds=(ready.write_end,),
    )
    os.close(ready.write_end)
    drain = _Drain(ready.read_end)
    drain.start()
    try:
        assert drain.done.wait(TIMEOUT_S)
        assert bytes(drain.data) == fake_cli.READY  # its handler is set before it reports
        process.send_signal(signal.SIGTERM)
        with pytest.raises(subprocess.TimeoutExpired):
            process.wait(TERM_GRACE_S)
        process.send_signal(signal.SIGKILL)
        assert process.wait(TIMEOUT_S) == -signal.SIGKILL
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(TIMEOUT_S)
        drain.join(TIMEOUT_S)
        os.close(ready.read_end)


@ONLY_LINUX
def test_a_grandchild_with_setsid_reports_another_session(tmp_path: Path) -> None:
    places = _places(tmp_path)
    launcher = write_fake(tmp_path, _AGY, "S01", {"grandchild_setsid": True}, places.observe)
    run = _run(launcher, [], _env(_AGY, places), places.cwd, stdin=None)
    assert run.returncode == 0
    seen = read_observation(places.observe)
    grandchild = seen["grandchild"]
    assert isinstance(grandchild, dict)
    try:
        assert grandchild["sid"] == grandchild["pid"]
        assert grandchild["sid"] not in {seen["sid"], seen["pgid"]}
        assert os.getsid(grandchild["pid"]) == grandchild["sid"]
    finally:
        with contextlib.suppress(ProcessLookupError):
            os.kill(grandchild["pid"], signal.SIGKILL)


def test_a_ten_mib_stderr_flood_finishes_when_drained(tmp_path: Path) -> None:
    places = _places(tmp_path)
    fixture = load(fixture_path(_AGY, "S01"))
    launcher = write_fake(tmp_path, _AGY, "S01", {"stderr_flood_bytes": FLOOD_10_MIB})
    run = _run(launcher, [], _env(_AGY, places), places.cwd, stdin=None)
    assert run.returncode == 0
    assert run.stdout == fixture.stdout.encode("utf-8")
    assert run.stderr == b"x" * FLOOD_10_MIB


@ONLY_LINUX
def test_raise_signal_ends_the_fake_by_that_signal(tmp_path: Path) -> None:
    places = _places(tmp_path)
    launcher = write_fake(tmp_path, _AGY, "S01", {"raise_signal": int(signal.SIGUSR1)})
    run = _run(launcher, [], _env(_AGY, places), places.cwd, stdin=None)
    assert run.returncode == -signal.SIGUSR1
    assert run.stdout == load(fixture_path(_AGY, "S01")).stdout.encode("utf-8")


@pytest.mark.parametrize("provider", [_AGY, _CODEX])
def test_a_fake_nobody_stops_exits_with_the_unstopped_code(
    tmp_path: Path, provider: ProviderId
) -> None:
    """agy S19 records signal 15 and Codex S19 exit 0 with the stop: neither ends by itself."""
    places = _places(tmp_path)
    launcher = write_fake(tmp_path, provider, "S19", {"sleep_s": 0.01})
    run = _run(launcher, [], _env(provider, places), places.cwd, stdin=None)
    assert run.returncode == fake_cli.UNSTOPPED_EXIT


# --- the generator and the driver ---------------------------------------------------------------


def test_the_launcher_bakes_in_the_interpreter_the_driver_and_the_config(tmp_path: Path) -> None:
    launcher = write_fake(tmp_path, _CLAUDE, "S01", observe=tmp_path / "seen.json")
    text = launcher.read_text(encoding="utf-8")
    config = launcher.with_name(launcher.name + ".json")
    assert text.splitlines()[0] == f"#!{sys.executable} -I"
    calls = [node for node in ast.walk(ast.parse(text)) if isinstance(node, ast.Call)]
    assert [ast.unparse(call) for call in calls] == [
        f"runpy.run_path({str(FAKE_CLI)!r}, run_name='__main__')"
    ]
    assert f"sys.argv[1:1] = ['--config', {str(config)!r}]" in text.splitlines()
    body = json.loads(config.read_text(encoding="utf-8"))
    assert body == {
        "format": 1,
        "fixture": str(fixture_path(_CLAUDE, "S01")),
        "observe": str(tmp_path / "seen.json"),
        "behaviour": {"read_stdin": True},
        "env_allow": list(env_allow(_CLAUDE)),
        "ready_fd": None,
    }
    assert Path(sys.executable).is_absolute()
    assert LAUNCHER_MODE == 0o755
    if LINUX:
        assert launcher.stat().st_mode & 0o777 == 0o755  # the plan's mode, not the constant


def test_the_allow_list_is_the_base_environment_and_the_provider_names() -> None:
    assert env_allow(_AGY) == (
        "PATH", "HOME", "LANG", "LC_ALL", "TZ", "TERM", "NO_COLOR", "TMPDIR",
        "AGY_CLI_DISABLE_AUTO_UPDATE",
    )  # fmt: skip
    assert env_allow(_CLAUDE)[-6:] == (
        "CLAUDE_CONFIG_DIR", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC", "DISABLE_AUTOUPDATER",
        "ENABLE_CLAUDEAI_MCP_SERVERS", "CLAUDE_CODE_MAX_RETRIES", "API_TIMEOUT_MS",
    )  # fmt: skip
    assert env_allow(_CODEX) == (
        "PATH", "HOME", "LANG", "LC_ALL", "TZ", "TERM", "NO_COLOR", "TMPDIR", "CODEX_HOME",
    )  # fmt: skip


def test_the_codex_call_arguments_are_its_rendered_exec_argv() -> None:
    fixture = load(fixture_path(_CODEX, "S01"))
    arguments = _arguments(fixture)
    assert model_accepted(SPECS[_CODEX], CODEX_MODEL)
    assert arguments[:2] == ["exec", "-"]
    assert arguments[arguments.index("-m") + 1] == CODEX_MODEL
    assert arguments[arguments.index("--output-schema") + 1] == "/r/in/schema.json"
    assert len(arguments) == len(SPECS[_CODEX].argv_template)
    assert _arguments(load(fixture_path(_CODEX, "K01"))) == ["login", "status"]
    assert _arguments(load(fixture_path(_CODEX, "K02"))) == ["--version"]


@pytest.mark.parametrize(
    ("provider", "scenario", "behaviour", "message"),
    [
        (_CLAUDE, "S16", None, "a model fixture is not a process run"),
        (_AGY, "S25", None, "a not_applicable fixture is not a process run"),
        (_CODEX, "S16", None, "a model fixture is not a process run"),
        (_CODEX, "S25", None, "a not_applicable fixture is not a process run"),
        (ProviderId.GROK_CLI, "S01", None, "no fake CLI for grok_cli"),
        (_AGY, "S99", None, "no single fixture"),
        (_AGY, "S01", {"sleep": 1}, "unknown behaviour keys"),
        (_AGY, "S01", {"read_stdin": 1}, "read_stdin has the wrong type"),
        (_AGY, "S01", {"sleep_s": -1}, "sleep_s has the wrong type"),
        (_AGY, "S01", {"sleep_s": True}, "sleep_s has the wrong type"),
        (_AGY, "S01", {"stderr_flood_bytes": 1.5}, "stderr_flood_bytes has the wrong type"),
        (_AGY, "S01", {"stdout_flood_bytes": -1}, "stdout_flood_bytes has the wrong type"),
        (_AGY, "S01", {"raise_signal": 0}, "raise_signal has the wrong type"),
        (_AGY, "S18", {}, "waits to be stopped: give it a sleep_s"),
        (_AGY, "S11", {"sleep_s": 0}, "waits to be stopped: give it a sleep_s"),
        (_CODEX, "S18", {"read_stdin": True}, "waits to be stopped: give it a sleep_s"),
        (_CODEX, "S21", {"sleep_s": 0}, "waits to be stopped: give it a sleep_s"),
    ],
)
def test_write_fake_refuses_what_it_cannot_replay(
    tmp_path: Path,
    provider: ProviderId,
    scenario: str,
    behaviour: dict[str, object] | None,
    message: str,
) -> None:
    with pytest.raises(ValueError, match=message):
        write_fake(tmp_path, provider, scenario, behaviour)


def test_the_driver_imports_only_the_standard_library() -> None:
    tree = ast.parse(FAKE_CLI.read_text(encoding="utf-8"))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0
            imported.add((node.module or "").split(".")[0])
    assert imported
    assert imported <= set(sys.stdlib_module_names)


def test_the_driver_and_the_generator_agree_on_the_behaviour_keys() -> None:
    assert fake_cli.BEHAVIOUR_KEYS == BEHAVIOUR_KEYS
    assert fake_cli.PROCESS_KINDS == PROCESS_KINDS


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        (["fake_cli.py"], "usage"),
        (["fake_cli.py", "--settings", "x"], "usage"),
    ],
)
def test_the_driver_refuses_a_command_line_without_its_config(
    argv: list[str], message: str
) -> None:
    with pytest.raises(fake_cli.FakeConfigError, match=message):
        fake_cli.main(argv)


@pytest.mark.parametrize(
    "change",
    [
        {"format": 2},
        {"extra": True},
        {"behaviour": {"sleep": 1}},
        {"env_allow": "PATH"},
        {"ready_fd": 2},
        {"ready_fd": "3"},
    ],
)
def test_the_driver_refuses_a_config_write_fake_never_writes(
    tmp_path: Path, change: dict[str, object]
) -> None:
    launcher = write_fake(tmp_path, _AGY, "S01")
    config = launcher.with_name(launcher.name + ".json")
    body = {**json.loads(config.read_text(encoding="utf-8")), **change}
    config.write_text(json.dumps(body), encoding="utf-8")
    with pytest.raises(fake_cli.FakeConfigError):
        fake_cli.main(["fake_cli.py", "--config", str(config)])


BAD_RAISE_SIGNALS: Final = (-15, "15", True) if LINUX else (-15, "15")
"""``True`` runs on Linux only: on Windows ``os.kill(pid, 1)`` is a console CTRL_BREAK, which a
driver that did not refuse it would send to every process of the console, the test runner too."""


@pytest.mark.parametrize("value", BAD_RAISE_SIGNALS, ids=repr)
def test_the_driver_refuses_a_raise_signal_that_is_no_signal_number(
    tmp_path: Path, value: object
) -> None:
    """Run as its own process: a driver that did not refuse would signal or end its caller."""
    places = _places(tmp_path)
    launcher = write_fake(tmp_path, _AGY, "S01")
    config = launcher.with_name(launcher.name + ".json")
    body = json.loads(config.read_text(encoding="utf-8"))
    body["behaviour"] = {"raise_signal": value}
    config.write_text(json.dumps(body), encoding="utf-8")
    run = _run(launcher, [], _env(_AGY, places), places.cwd, stdin=None)
    assert run.returncode == 1
    assert b"FakeConfigError: raise_signal must be a signal number" in run.stderr
    assert run.stdout == b""


def test_the_driver_refuses_a_fixture_that_is_not_a_process_run(tmp_path: Path) -> None:
    launcher = write_fake(tmp_path, _AGY, "S01")
    config = launcher.with_name(launcher.name + ".json")
    body = json.loads(config.read_text(encoding="utf-8"))
    body["fixture"] = str(fixture_path(_AGY, "S16"))
    config.write_text(json.dumps(body), encoding="utf-8")
    with pytest.raises(fake_cli.FakeConfigError, match="only call, watch"):
        fake_cli.main(["fake_cli.py", "--config", str(config)])
