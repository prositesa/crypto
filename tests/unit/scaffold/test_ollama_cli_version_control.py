"""CLI bytes/process ordering controls; no vendor execution or native proof claim."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import TYPE_CHECKING, cast

import pytest
from deploy.router import brain_ollama_server as leaf
from deploy.router import brain_runtime_policy as policy
from deploy.router import supervisor as kernel
from scripts import linux_cli_install_control as control
from scripts import linux_si9_root_control as root

from tests.unit.scaffold.test_ollama_private_server_control import _report
from tests.unit.scaffold.test_ollama_terminal_retention import _terminal

if TYPE_CHECKING:
    from collections.abc import Callable

_BINARY = "/data/bin/ollama/0.40.3/bin/ollama"
_CLIENT_LINE = b"Warning: client version is 0.40.3\n"
_OUTPUT = b"Warning: could not connect to a running Ollama instance\n" + _CLIENT_LINE


def _fact(version: str = "0.40.3", status: int = 0) -> dict[str, object]:
    return {
        "format": "ollama.private-cli-version.v1",
        "pid": 701,
        "start_ticks": 12345,
        "uid": 1109,
        "observed_cli_version": version,
        "validated_version_line_sha256": hashlib.sha256(
            ("Warning: client version is " + version + "\n").encode("ascii")
        ).hexdigest(),
        "wait_status": status,
        "pidfd_terminal": True,
        "reaped": True,
    }


def test_parser_observes_the_actual_client_line_not_an_api_or_expected_pin() -> None:
    assert control._ollama_parse_cli_version(_OUTPUT) == (
        "0.40.3",
        hashlib.sha256(_CLIENT_LINE).hexdigest(),
    )
    changed = _OUTPUT.replace(b"0.40.3", b"0.40.4")
    assert control._ollama_parse_cli_version(changed) == (
        "0.40.4",
        hashlib.sha256(b"Warning: client version is 0.40.4\n").hexdigest(),
    )


@pytest.mark.parametrize(
    "output",
    [
        b"",
        b"ollama version is 0.40.3\n",
        b"Warning: could not connect to a running Ollama instance\n",
        _CLIENT_LINE,
        _OUTPUT + b"unknown-secret-sentinel\n",
        _OUTPUT.replace(b"0.40.3", b"unknown-secret-sentinel"),
        _OUTPUT.replace(b"\n", b"\r\n"),
        _OUTPUT + _CLIENT_LINE,
    ],
)
def test_server_version_missing_client_and_unknown_output_never_become_cli_proof(
    output: bytes,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def forbidden_digest(*_args: object) -> object:
        raise AssertionError("unknown output cannot be digested")

    monkeypatch.setattr(control, "hashlib", SimpleNamespace(sha256=forbidden_digest))
    with pytest.raises(RuntimeError) as unobserved:
        control._ollama_parse_cli_version(output)
    assert unobserved.value.args == ("CLI_VERSION_UNOBSERVED",)
    assert "unknown-secret-sentinel" not in str(unobserved.value)
    assert capsys.readouterr() == ("", "")


def _version_harness(
    monkeypatch: pytest.MonkeyPatch,
    *,
    version: str = "0.40.3",
    status: int = 0,
    clock: control._WitnessClock | None = None,
    on_final_check: Callable[[str], None] | None = None,
) -> tuple[Callable[[], dict[str, object]], list[str], control._CliVersionRun, kernel.ServiceSpec]:
    spec = kernel.ServiceSpec("ollama", (_BINARY, "serve"), Path("/"))
    events: list[str] = []
    checks = {"descriptor": 0, "server": 0, "active": 0}

    def check(name: str) -> None:
        events.append(name)
        checks[name] += 1
        final = checks[name] == (1 if name == "active" else 2)
        if final and on_final_check is not None:
            on_final_check(name)

    child = SimpleNamespace(pid=701, log_fd=21, pid_fd=22)
    installed = SimpleNamespace(
        binary=Path(_BINARY),
        version="0.40.3",
        command=lambda: (_BINARY, "serve"),
        check=lambda: check("descriptor"),
    )
    owner = SimpleNamespace(
        version_timeout_ms=policy.defaults().version_timeout_ms,
        check=lambda: check("server"),
    )
    owned = ModuleType("unit_kernel")
    custody = ModuleType("unit_role")
    monkeypatch.setattr(custody, "_role_active", lambda _timer: check("active"), raising=False)

    def spawn(
        argv: tuple[str, ...],
        cwd: Path,
        env: dict[str, str],
        incoming: object,
        *,
        track_pidfd: bool,
    ) -> object:
        assert argv == (*spec.command()[:-2], _BINARY, "--version")
        assert "--reuid=1109" in argv
        assert "--regid=1109" in argv
        assert "--bounding-set=-all" in argv
        assert "--no-new-privs" in argv
        assert env == spec.environment() | {"OLLAMA_HOST": "127.0.0.1:0"}
        assert spec.environment()["OLLAMA_HOST"] == "127.0.0.1:11434"
        assert cwd == Path("/")
        assert incoming is None
        assert track_pidfd is True
        events.append("fork")
        return child

    def output(*_args: object) -> bytes:
        events.append("terminal-output")
        return _OUTPUT.replace(b"0.40.3", version.encode("ascii"))

    def identity(*_args: object) -> tuple[int, int]:
        events.append("identity-before-reap")
        return 12345, 1109

    def reap(pid: int, flags: int) -> tuple[int, int]:
        assert events[-1] == "identity-before-reap"
        assert pid == 701
        assert flags == 0
        events.append("reaped")
        return pid, status

    monkeypatch.setattr(owned, "_fork_exec", spawn, raising=False)
    monkeypatch.setattr(control, "_ollama_cli_output", output)
    monkeypatch.setattr(control, "_ollama_cli_identity", identity)
    monkeypatch.setattr(os, "waitpid", reap)
    run = control._CliVersionRun()
    chosen_clock = kernel.NativeClock() if clock is None else clock

    def invoke() -> dict[str, object]:
        return control._ollama_cli_version(
            custody,
            owned,
            leaf,
            spec,
            installed,
            cast("control._WitnessOwner", owner),
            clock=chosen_clock,
            timer=9,
            run=run,
        )

    return invoke, events, run, spec


def test_version_child_keeps_same_command_privileges_and_child_only_host_override(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    invoke, events, run, _ = _version_harness(monkeypatch)
    assert invoke() == _fact()
    assert run.observation == _fact()
    assert run.child is not None
    assert run.child.pid == 701
    assert events == [
        "descriptor",
        "server",
        "fork",
        "terminal-output",
        "identity-before-reap",
        "reaped",
        "descriptor",
        "server",
        "active",
    ]


@pytest.mark.parametrize(
    ("version", "status", "code"),
    [("0.40.4", 0, "CLI_VERSION_UNEXPECTED"), ("0.40.3", 256, "CLI_VERSION_FAILED")],
)
def test_actual_completed_client_fact_survives_version_or_wait_status_refusal(
    monkeypatch: pytest.MonkeyPatch,
    version: str,
    status: int,
    code: str,
) -> None:
    invoke, _, run, _ = _version_harness(monkeypatch, version=version, status=status)
    with pytest.raises(RuntimeError) as refused:
        invoke()
    assert refused.value.args == (code,)
    assert run.observation == _fact(version, status)
    assert control._ollama_cli_observation(run.observation)


class _BoundaryClock:
    """Unit boundary coordinates only, never native timing or readiness evidence."""

    def __init__(self) -> None:
        self.now = 0

    def mono_ns(self) -> int:
        return self.now


@pytest.mark.parametrize("phase", ["descriptor", "server", "active"])
@pytest.mark.parametrize("offset", [-1, 0, 1])
def test_each_final_recheck_enforces_same_absolute_version_boundary_and_retains_fact(
    monkeypatch: pytest.MonkeyPatch,
    phase: str,
    offset: int,
) -> None:
    clock = _BoundaryClock()
    deadline = policy.defaults().version_timeout_ms * 1_000_000

    def final_check(name: str) -> None:
        if name == phase:
            clock.now = deadline + offset

    invoke, events, run, _ = _version_harness(
        monkeypatch,
        clock=clock,
        on_final_check=final_check,
    )
    if offset < 0:
        assert invoke() == _fact()
    else:
        with pytest.raises(RuntimeError) as expired:
            invoke()
        assert expired.value.args == ("CLI_VERSION_DEADLINE",)
        assert events[-1] == phase
    assert run.observation == _fact()
    assert control._ollama_cli_observation(run.observation)


def test_final_check_primary_is_not_replaced_by_deadline_and_keeps_completed_fact(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = _BoundaryClock()
    deadline = policy.defaults().version_timeout_ms * 1_000_000
    original = RuntimeError("unit final descriptor debt")
    cause = ValueError("unit original cause")
    original.__cause__ = cause

    def final_check(name: str) -> None:
        if name == "descriptor":
            clock.now = deadline + 1
            raise original

    invoke, events, run, _ = _version_harness(
        monkeypatch,
        clock=clock,
        on_final_check=final_check,
    )
    with pytest.raises(RuntimeError) as failed:
        invoke()
    assert failed.value is original
    assert failed.value.args == ("unit final descriptor debt",)
    assert failed.value.__cause__ is cause
    assert events[-1] == "descriptor"
    assert run.observation == _fact()


@pytest.mark.parametrize("open_writer", [False, True])
def test_real_nonblocking_pipe_accepts_complete_terminal_bytes_but_not_incomplete_stream(
    open_writer: bool,
) -> None:
    reader, writer = os.pipe2(os.O_CLOEXEC | os.O_NONBLOCK)
    terminal_event = os.open("/dev/null", os.O_RDONLY | os.O_CLOEXEC)
    timer = root._role_containment_timer()
    clock = kernel.NativeClock()
    child = SimpleNamespace(pid=701, log_fd=reader, pid_fd=terminal_event)
    try:
        assert os.write(writer, _OUTPUT) == len(_OUTPUT)
        if not open_writer:
            os.close(writer)
            writer = -1
        deadline = clock.mono_ns() + policy.defaults().version_timeout_ms * 1_000_000
        if open_writer:
            with pytest.raises(RuntimeError) as incomplete:
                control._ollama_cli_output(root, child, clock, timer, deadline)
            assert incomplete.value.args == ("CLI_VERSION_UNOBSERVED",)
        else:
            assert control._ollama_cli_output(root, child, clock, timer, deadline) == _OUTPUT
    finally:
        for fd in (reader, writer, terminal_event, timer):
            if fd >= 0:
                os.close(fd)


def test_original_absolute_deadline_prevents_output_acceptance() -> None:
    reader, writer = os.pipe2(os.O_CLOEXEC | os.O_NONBLOCK)
    terminal_event = os.open("/dev/null", os.O_RDONLY | os.O_CLOEXEC)
    timer = root._role_containment_timer()
    clock = kernel.NativeClock()
    try:
        child = SimpleNamespace(pid=701, log_fd=reader, pid_fd=terminal_event)
        with pytest.raises(RuntimeError) as expired:
            control._ollama_cli_output(root, child, clock, timer, clock.mono_ns())
        assert expired.value.args == ("CLI_VERSION_DEADLINE",)
    finally:
        for fd in (reader, writer, terminal_event, timer):
            os.close(fd)


def test_log_read_is_bounded_and_oversized_bytes_remain_unobserved(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    reader, writer = os.pipe2(os.O_CLOEXEC | os.O_NONBLOCK)
    terminal_event = os.open("/dev/null", os.O_RDONLY | os.O_CLOEXEC)
    timer = root._role_containment_timer()
    clock = kernel.NativeClock()
    reads: list[int] = []

    def read(fd: int, amount: int) -> bytes:
        assert fd == reader
        reads.append(amount)
        return b"x" * 4097

    monkeypatch.setattr(os, "read", read)
    try:
        child = SimpleNamespace(pid=701, log_fd=reader, pid_fd=terminal_event)
        deadline = clock.mono_ns() + policy.defaults().version_timeout_ms * 1_000_000
        with pytest.raises(RuntimeError) as oversized:
            control._ollama_cli_output(root, child, clock, timer, deadline)
        assert oversized.value.args == ("CLI_VERSION_UNOBSERVED",)
        assert reads == [4097]
    finally:
        for fd in (reader, writer, terminal_event, timer):
            os.close(fd)


@pytest.mark.parametrize("uid", [1109, 1108])
def test_native_proc_parsers_pair_birth_uid_and_same_terminal_pidfd_before_reap(
    monkeypatch: pytest.MonkeyPatch,
    uid: int,
) -> None:
    terminal_event = os.open("/dev/null", os.O_RDONLY | os.O_CLOEXEC)
    clock = kernel.NativeClock()
    deadline = clock.mono_ns() + policy.defaults().version_timeout_ms * 1_000_000
    child = SimpleNamespace(pid=701, log_fd=21, pid_fd=terminal_event)
    reads: list[str] = []
    fields = [b"Z", str(os.getpid()).encode("ascii"), *([b"0"] * 17), b"12345"]
    stat = b"701 (unit child) " + b" ".join(fields) + b"\n"

    def read(path: Path, *, clock: object, deadline_ns: int) -> bytes:
        assert deadline_ns == deadline
        assert clock is native_clock
        reads.append(path.name)
        if path == Path("/proc/701/stat"):
            return stat
        if path == Path("/proc/701/status"):
            return (f"Uid:\t{uid}\t{uid}\t{uid}\t{uid}\n").encode("ascii")
        assert path == Path("/proc/self/fdinfo") / str(terminal_event)
        return b"Pid:\t701\n"

    native_clock = clock
    monkeypatch.setattr(leaf, "_read", read)
    try:
        if uid == 1109:
            assert control._ollama_cli_identity(leaf, child, clock, deadline) == (12345, 1109)
            assert reads == ["stat", "status", str(terminal_event), "stat"]
        else:
            with pytest.raises(leaf.ServerHeldError) as wrong_uid:
                control._ollama_cli_identity(leaf, child, clock, deadline)
            assert wrong_uid.value.args == ("SERVER_CHILD_UID",)
    finally:
        os.close(terminal_event)


def test_version_channels_are_not_closed_without_original_physical_retirement(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    custody = ModuleType("unit_retirement")
    calls: list[tuple[int, ...]] = []
    monkeypatch.setattr(custody, "_role_close", calls.append, raising=False)
    child = SimpleNamespace(pid=701, log_fd=21, pid_fd=22)
    assert control._ollama_cli_close(custody, child, retired=False) == []
    assert calls == []
    assert control._ollama_cli_close(custody, child, retired=True) == []
    assert calls == [(21, 22)]


def test_channel_close_failure_remains_same_visible_debt_without_retry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    custody = ModuleType("unit_retirement")
    calls: list[tuple[int, ...]] = []
    failure = OSError(5, "unit close debt")

    def close(fds: tuple[int, ...]) -> None:
        calls.append(fds)
        raise failure

    monkeypatch.setattr(custody, "_role_close", close, raising=False)
    child = SimpleNamespace(pid=701, log_fd=21, pid_fd=22)
    assert control._ollama_cli_close(custody, child, retired=True) == [failure]
    assert calls == [(21, 22)]


def test_closed_cli_fact_is_retained_and_accepted_only_by_the_paired_consumer() -> None:
    completed = cast("dict[str, object]", _terminal()["completed"])
    completed["cli_version_observation"] = _fact()
    assert control._ollama_completed_record(completed, complete=True)
    result, inputs, pins = _report()
    report = cast("dict[str, object]", result["root_control"])
    report["cli_version_observation"] = _fact()
    assert control.ollama_server_findings(result, inputs, pins) == []


@pytest.mark.parametrize(
    "failure",
    [
        "missing",
        "malformed",
        "extra",
        "digest",
        "uid",
        "status",
        "version",
        "same-pid",
        "unreaped",
        "nonterminal",
    ],
)
def test_paired_consumer_refuses_incomplete_or_unmatched_actual_cli_facts(failure: str) -> None:
    result, inputs, pins = _report()
    report = cast("dict[str, object]", result["root_control"])
    fact = cast("dict[str, object]", report["cli_version_observation"])
    if failure == "missing":
        del report["cli_version_observation"]
    elif failure == "malformed":
        report["cli_version_observation"] = {}
    elif failure == "extra":
        fact["model"] = "caller"
    elif failure == "digest":
        fact["validated_version_line_sha256"] = "0" * 64
    elif failure == "uid":
        fact["uid"] = 1108
    elif failure == "status":
        report["cli_version_observation"] = _fact(status=256)
    elif failure == "version":
        report["cli_version_observation"] = _fact(version="0.40.4")
    elif failure == "same-pid":
        fact["pid"] = cast("dict[str, object]", report["observation"])["pid"]
    elif failure == "unreaped":
        fact["reaped"] = False
    elif failure == "nonterminal":
        fact["pidfd_terminal"] = False
    assert control.ollama_server_findings(result, inputs, pins) == [
        "closed Ollama private server witness incomplete or mismatched"
    ]
