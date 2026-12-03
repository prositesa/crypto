"""Declared Docker/client port DATA through the original production ownership branch.

No fixture here attests a real Docker instance. Clock readings are explicit model
coordinates; all waits are deterministic ports. Actual BUILD supplies OS proof.
"""

from __future__ import annotations

import json
import subprocess
import tempfile
import threading
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any, cast

import pytest
from scripts import linux_gate as gate

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from typing import IO

_OWN = "a" * 64
_FOREIGN = "b" * 64
_PROCESSING = 30
_PAYLOAD = {"steps": {"public-model-operation": {"exit": 0}}, "completed": "retained DATA"}


@dataclass
class _Clock:
    reading: float = 1000.0

    def __call__(self) -> float:
        return self.reading


@dataclass
class _Timer:
    driver: _Driver
    delay: float
    callback: Callable[[], None]
    started: bool = False
    canceled: bool = False
    joined: bool = False
    joins: list[float | None] = field(default_factory=list)

    def start(self) -> None:
        self.started = True

    def cancel(self) -> None:
        self.canceled = True

    def is_alive(self) -> bool:
        return self.started and not self.joined

    def join(self, timeout: float | None = None) -> None:
        self.joins.append(timeout)
        if self.driver.mode != "timer-held":
            self.joined = True


class _Client:
    def __init__(self, driver: _Driver, argv: Sequence[str], output: IO[bytes]) -> None:
        self.driver, self.argv, self.output = driver, tuple(argv), output
        self.returncode: int | None = None
        self.pid = 12345  # Port fixture DATA, never a claimed retained native PID.
        self.reaped = False
        self.killed = False
        self.waits: list[float | None] = []
        assert argv == ["docker", "start", "--attach", _OWN]
        output.write((gate.RESULT_MARKER + json.dumps(_PAYLOAD) + "\n").encode())
        output.flush()
        driver.running = True

    def poll(self) -> int | None:
        return self.returncode

    def wait(self, timeout: float | None = None) -> int:
        self.waits.append(timeout)
        assert timeout is not None
        assert timeout >= 0
        first = len(self.waits) == 1
        if first and self.driver.mode in {
            "interrupt",
            "interrupt-remove-error",
            "interrupt-unreaped",
            "interrupt-stop",
        }:
            raise self.driver.interruption
        if self.driver.mode == "interrupt-unreaped":
            raise subprocess.TimeoutExpired(list(self.argv), timeout)
        if self.driver.mode == "unreaped" or (first and self.driver.mode in {"timeout", "expired"}):
            self.driver.clock.reading = self.driver.admitted["processing_deadline"]
            if first and self.driver.mode == "timeout":
                assert self.driver.timer is not None
                self.driver.timer.callback()  # Timer and wait expire in the same logical turn.
            raise subprocess.TimeoutExpired(list(self.argv), timeout)
        self.returncode = 137 if self.driver.mode == "timeout" else 0
        self.reaped = True
        self.driver.running = self.driver.mode in {"client-left-container", "interrupt-stop"}
        return self.returncode

    def kill(self) -> None:
        self.killed = True
        if self.driver.mode not in {"unreaped", "interrupt-unreaped"}:
            self.returncode = -9
            self.reaped = True


@dataclass
class _Driver:
    log: Path
    mode: str = "normal"
    clock: _Clock = field(default_factory=_Clock)
    interruption: KeyboardInterrupt = field(default_factory=lambda: KeyboardInterrupt("original"))
    startup_error: OSError = field(default_factory=lambda: OSError("actual client launch error"))
    repeated_interruption: KeyboardInterrupt = field(
        default_factory=lambda: KeyboardInterrupt("during owned stop")
    )
    stop_interrupted: bool = False
    commands: list[tuple[tuple[str, ...], float, float]] = field(default_factory=list)
    client: _Client | None = None
    timer: _Timer | None = None
    admitted: dict[str, Any] = field(default_factory=dict)
    created: bool = False
    running: bool = False
    removed: bool = False
    foreign_at_name: bool = False
    name_probes: int = 0
    busy: int = 0
    pauses: list[float] = field(default_factory=list)

    def timer_factory(self, delay: float, callback: Callable[[], None]) -> _Timer:
        self.timer = _Timer(self, delay, callback)
        return self.timer

    def popen(self, argv: Sequence[str], *, stdout: IO[bytes], stderr: int) -> _Client:
        assert stderr == subprocess.STDOUT
        self.admitted = _records(self.log)[0]
        if self.mode == "start-error":
            raise self.startup_error
        self.client = _Client(self, argv, stdout)
        return self.client

    def _create_reply(self, args: tuple[str, ...]) -> subprocess.CompletedProcess[str]:
        assert "--rm" not in args
        if self.busy:
            self.busy -= 1
            return subprocess.CompletedProcess(args, 1, "", "name already in use")
        self.created = True
        if self.mode == "missing-create-id":
            return subprocess.CompletedProcess(args, 0, "", "")
        return subprocess.CompletedProcess(args, 0, _OWN + "\n", "")

    def _simple_reply(self, args: tuple[str, ...]) -> subprocess.CompletedProcess[str]:
        if args[1] == "image":
            assert args[2] == "inspect"
            return subprocess.CompletedProcess(args, 0, args[-1] + " linux amd64\n", "")
        if args[1] == "kill":
            assert args[-1] == _OWN
            if self.mode == "interrupt-stop" and not self.stop_interrupted:
                self.stop_interrupted = True
                raise self.repeated_interruption
            self.running = False
            return subprocess.CompletedProcess(args, 0, _OWN + "\n", "")
        if args[1] == "wait":
            assert args[-1] == _OWN
            return subprocess.CompletedProcess(args, 0, "137\n", "")
        if args[1] == "ps":
            assert args == (
                "docker",
                "ps",
                "-a",
                "--no-trunc",
                "--filter",
                f"id={_OWN}",
                "--format",
                "{{.ID}}",
            )
            assert self.foreign_at_name
            assert self.removed
            if self.mode == "proof-error":
                return subprocess.CompletedProcess(args, 1, "", "actual ID lookup unavailable")
            return subprocess.CompletedProcess(args, 0, "", "")
        pytest.fail(f"unexpected operation outside owned ID contract: {args}")

    def docker(
        self, argv: Sequence[str], timeout_s: float = gate.QUICK_TIMEOUT_S
    ) -> subprocess.CompletedProcess[str]:
        args = tuple(argv)
        now = self.clock()
        self.commands.append((args, timeout_s, now))
        assert 0 < timeout_s <= gate.QUICK_TIMEOUT_S
        if self.admitted:
            assert timeout_s <= self.admitted["cleanup_deadline"] - now
        if args[1] == "create":
            return self._create_reply(args)
        if args[1] == "inspect":
            if args[-1].startswith(gate.SLOT_PREFIX):
                self.name_probes += 1
                assert self.foreign_at_name
                return subprocess.CompletedProcess(args, 0, _FOREIGN + "\n", "")
            assert args[-1] == _OWN
            state = f"{_OWN} true 91" if self.running else f"{_OWN} false 0"
            if self.mode == "expired":
                self.clock.reading = self.admitted["cleanup_deadline"] + 0.25
            return subprocess.CompletedProcess(args, 0, state + "\n", "")
        if args[1] == "rm":
            assert args == ("docker", "rm", "--volumes", _OWN)
            assert not self.running
            assert self.client is None or (self.client.reaped and self.client.output.closed)
            assert self.timer is None or self.timer.joined
            if self.mode == "interrupt-remove-error":
                return subprocess.CompletedProcess(args, 1, "", "owned volume retirement failed")
            self.removed = True
            # Another operation acquires the SAME name immediately after our removal.
            self.foreign_at_name = True
            return subprocess.CompletedProcess(args, 0, _OWN + "\n", "")
        return self._simple_reply(args)

    def bind(self, monkeypatch: pytest.MonkeyPatch) -> None:
        driver = self

        class Pause:
            def wait(self, duration: float) -> None:
                driver.pauses.append(duration)
                driver.clock.reading += duration

        monkeypatch.setattr(gate, "_docker", self.docker)
        monkeypatch.setattr(gate, "_container_now", self.clock)
        monkeypatch.setattr(gate, "_e18_docker_spec", lambda spec, _log: spec)
        monkeypatch.setattr(
            gate,
            "threading",
            SimpleNamespace(Lock=threading.Lock, Event=Pause, Timer=self.timer_factory),
        )
        monkeypatch.setattr(
            gate,
            "subprocess",
            SimpleNamespace(
                Popen=self.popen,
                STDOUT=subprocess.STDOUT,
                TimeoutExpired=subprocess.TimeoutExpired,
            ),
        )


def _records(path: Path) -> list[dict[str, Any]]:
    prefix = "LINUX-GATE-CONTAINER "
    return [
        json.loads(row.removeprefix(prefix))
        for row in path.read_text(encoding="utf-8").splitlines()
        if row.startswith(prefix)
    ]


def _run(driver: _Driver) -> gate.ContainerOutcome:
    spec = gate.ContainerSpec("sha256:" + "c" * 64, ("fixed-model-argv",))
    return gate.run_container(spec, driver.log, _PROCESSING)


def test_old_create_and_outcome_calls_preserve_defaults_without_claiming_retirement(
    tmp_path: Path,
) -> None:
    spec = gate.ContainerSpec("existing-image", ("fixed",))
    argv = gate.create_args(spec, "old-slot")
    assert argv[0:6] == ["docker", "create", "--name", "old-slot", "--rm", "--init"]
    outcome = gate.ContainerOutcome("old-slot", 0, tmp_path / "old.log", None)
    assert outcome.container_id is None
    assert outcome.retired is None


def test_retained_acquisition_waits_without_acting_on_another_occupied_slot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    driver = _Driver(tmp_path / "busy.log", busy=gate.SLOT_COUNT)
    driver.bind(monkeypatch)

    def forbid_stale(_name: str, _seen: dict[str, str]) -> None:
        pytest.fail("occupied names are foreign; this operation has no created ID yet")

    monkeypatch.setattr(gate, "_remove_if_stale", forbid_stale)
    lease = gate.acquire_slot(gate.ContainerSpec("existing-image", ("fixed",)), retained=True)
    assert lease.container_id == _OWN
    assert driver.pauses == [gate.SLOT_POLL_S]
    assert all(command[0][1] == "create" for command in driver.commands)


def test_same_name_reuse_cannot_change_which_created_instance_is_retired(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    driver = _Driver(tmp_path / "same-name.log")
    driver.bind(monkeypatch)
    outcome = _run(driver)
    assert outcome.container_id == _OWN
    assert outcome.retired is True
    assert outcome.result == _PAYLOAD
    assert driver.foreign_at_name
    assert driver.name_probes == 0
    assert driver.client is not None
    assert driver.client.output.closed
    assert driver.client.reaped
    assert driver.timer is not None
    assert driver.timer.joined
    assert all(_FOREIGN not in args for args, _timeout, _now in driver.commands)
    records = _records(driver.log)
    assert records[0]["id"] == records[-1]["id"] == _OWN
    assert records[-1]["retired"] is True


def test_timeout_stops_only_the_created_id_and_keeps_the_original_admitted_horizon(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    driver = _Driver(tmp_path / "timeout.log", mode="timeout")
    driver.bind(monkeypatch)
    outcome = _run(driver)
    assert outcome.timed_out
    assert outcome.exit_code == 137
    assert outcome.retired is True
    killed = [args for args, _timeout, _now in driver.commands if args[1] == "kill"]
    assert killed == [("docker", "kill", _OWN)]
    first, last = _records(driver.log)[0], _records(driver.log)[-1]
    assert first["processing_deadline"] == last["processing_deadline"] == 1000 + _PROCESSING
    assert first["cleanup_deadline"] == last["cleanup_deadline"]
    assert first["cleanup_deadline"] == first["processing_deadline"] + gate.QUICK_TIMEOUT_S


def test_completed_output_survives_the_original_interrupt_and_physical_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    driver = _Driver(tmp_path / "interrupt.log", mode="interrupt")
    driver.bind(monkeypatch)
    with pytest.raises(KeyboardInterrupt) as caught:
        _run(driver)
    assert caught.value is driver.interruption
    assert gate.find_result(driver.log.read_text(encoding="utf-8")) == _PAYLOAD
    assert driver.removed
    assert _records(driver.log)[-1]["retired"] is True


def test_cleanup_failure_retains_the_completed_result_original_error_and_owned_id(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    driver = _Driver(tmp_path / "held.log", mode="interrupt-remove-error")
    driver.bind(monkeypatch)
    with pytest.raises(gate.ContainerOwnershipError) as caught:
        _run(driver)
    captured = caught.value.capture
    assert captured.original is driver.interruption
    assert captured.lease.container_id == _OWN
    assert captured.result == _PAYLOAD
    assert captured.exit_code == 0
    assert not captured.retired
    assert captured.failures
    assert any("owned volume retirement failed" in str(error) for error in captured.failures)
    assert not driver.removed


def test_cleanup_expiry_inside_the_driver_does_not_create_a_fresh_budget_or_release_slot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    driver = _Driver(tmp_path / "deadline.log", mode="expired")
    driver.bind(monkeypatch)
    with pytest.raises(gate.ContainerOwnershipError) as caught:
        _run(driver)
    captured = caught.value.capture
    assert captured.cleanup_deadline == captured.processing_deadline + gate.QUICK_TIMEOUT_S
    assert captured.cleanup_deadline == driver.admitted["cleanup_deadline"]
    assert captured.result == _PAYLOAD
    assert not captured.retired
    assert not any(args[1] == "rm" for args, _timeout, _now in driver.commands)


@pytest.mark.parametrize("mode", ["unreaped", "timer-held", "interrupt-unreaped"])
def test_unknown_local_custody_keeps_the_created_instance_and_completed_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    driver = _Driver(tmp_path / "unknown.log", mode=mode)
    driver.bind(monkeypatch)
    with pytest.raises(gate.ContainerOwnershipError) as caught:
        _run(driver)
    captured = caught.value.capture
    assert captured.lease.container_id == _OWN
    assert captured.result == _PAYLOAD
    assert cast("object", captured.process) is driver.client
    assert cast("object", captured.timer) is driver.timer
    assert driver.client is not None
    assert all(
        timeout is not None and timeout <= gate.QUICK_TIMEOUT_S
        for timeout in driver.client.waits[1:]
    )
    if mode == "interrupt-unreaped":
        assert captured.original is driver.interruption
        assert driver.clock() < captured.processing_deadline
        assert driver.client.killed
        assert not driver.running
    assert not captured.retired
    assert not driver.removed


def test_client_start_failure_cleans_the_created_instance_and_keeps_its_original_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    driver = _Driver(tmp_path / "start.log", mode="start-error")
    driver.bind(monkeypatch)
    with pytest.raises(OSError, match="actual client launch error") as caught:
        _run(driver)
    assert caught.value is driver.startup_error
    assert driver.removed
    assert driver.client is None
    assert _records(driver.log)[-1]["retired"] is True


def test_dependency_consumer_uses_the_owned_proof_even_when_the_name_is_reused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = tmp_path / "run"
    run.mkdir()
    driver = _Driver(run / "dependency-resolve.log")
    driver.bind(monkeypatch)
    image = "sha256:" + "c" * 64
    plan = {"source_head": "1" * 40}
    monkeypatch.setattr(gate, "_dependency_capture", lambda *_args: ({}, plan))
    monkeypatch.setattr(gate, "_dependency_materialize", lambda *_args: None)
    monkeypatch.setattr(gate, "new_run_directory", lambda _label: run)
    code = gate.dependency_x86_main("MODEL-OWNED-BUILD", image, "2026-11-09T00:00:00Z")
    summary = json.loads((run / "summary.json").read_text(encoding="utf-8"))
    # The declared child DATA is intentionally not a dependency-resolution report.
    assert code == gate.EXIT_RED
    assert summary["verdict"] == "RED"
    assert summary["container"]["id"] == _OWN
    assert summary["container"]["removed"] is True
    assert driver.foreign_at_name
    assert driver.name_probes == 0
    assert not (run / "resolution.json").exists()


def test_missing_create_id_has_no_name_based_cleanup_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    driver = _Driver(tmp_path / "missing-id.log", mode="missing-create-id")
    driver.bind(monkeypatch)
    with pytest.raises(gate.InfraError, match="actual container ID"):
        _run(driver)
    assert driver.created
    assert driver.client is None
    assert not driver.removed
    assert all(args[1] == "create" for args, _timeout, _now in driver.commands)


def test_failed_post_removal_proof_stays_unknown_without_inspecting_reused_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    driver = _Driver(tmp_path / "proof.log", mode="proof-error")
    driver.bind(monkeypatch)
    with pytest.raises(gate.ContainerOwnershipError) as caught:
        _run(driver)
    assert driver.removed
    assert driver.foreign_at_name
    assert not caught.value.capture.retired
    assert caught.value.capture.result == _PAYLOAD
    assert driver.name_probes == 0
    observation = caught.value.capture.physical[-1]
    assert observation["exit"] == 1
    assert observation["stderr"] == "actual ID lookup unavailable"


def test_client_exit_does_not_discard_unobserved_output_of_a_still_running_container(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    driver = _Driver(tmp_path / "left-container.log", mode="client-left-container")
    driver.bind(monkeypatch)
    with pytest.raises(gate.ContainerOwnershipError) as caught:
        _run(driver)
    assert not driver.running
    assert not driver.removed
    assert not caught.value.capture.output_complete
    assert not caught.value.capture.retired
    assert caught.value.capture.result == _PAYLOAD
    assert any(args[1] == "wait" for args, _timeout, _now in driver.commands)


def test_spool_close_failure_preserves_output_and_keeps_container_custody(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    driver = _Driver(tmp_path / "close.log")
    driver.bind(monkeypatch)
    original_open = Path.open

    class CloseFailure:
        def __init__(self, raw: IO[bytes]) -> None:
            self.raw = raw

        def write(self, data: bytes) -> int:
            return self.raw.write(data)

        def flush(self) -> None:
            self.raw.flush()

        @property
        def closed(self) -> bool:
            return self.raw.closed

        def close(self) -> None:
            self.raw.close()
            raise OSError("actual spool close failure")

    def open_with_fault(path: Path, mode: str = "r", *args: Any, **kwargs: Any) -> Any:
        handle = original_open(path, mode, *args, **kwargs)
        return CloseFailure(handle) if path == driver.log and mode == "wb" else handle

    monkeypatch.setattr(Path, "open", open_with_fault)
    with pytest.raises(gate.ContainerOwnershipError) as caught:
        _run(driver)
    captured = caught.value.capture
    assert captured.result == _PAYLOAD
    assert captured.output_failure is not None
    assert not captured.output_complete
    assert not captured.retired
    assert not driver.removed


def test_repeated_interrupt_during_stop_keeps_first_cause_and_quiesces_only_the_owned_id(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    driver = _Driver(tmp_path / "repeat-interrupt.log", mode="interrupt-stop")
    driver.bind(monkeypatch)
    with pytest.raises(gate.ContainerOwnershipError) as caught:
        _run(driver)
    captured = caught.value.capture
    assert captured.original is driver.interruption
    assert captured.stop_failures == [driver.repeated_interruption]
    assert captured.result == _PAYLOAD
    assert not driver.running
    assert not driver.removed
    assert not captured.retired
    assert not captured.output_complete
    assert [args[-1] for args, _timeout, _now in driver.commands if args[1] == "kill"] == [
        _OWN,
        _OWN,
    ]
    assert any(args[1] == "wait" for args, _timeout, _now in driver.commands)
    assert captured.cleanup_deadline == driver.admitted["cleanup_deadline"]


def test_dependency_holds_its_actual_input_mount_until_the_same_instance_is_retired(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = tmp_path / "held-run"
    run.mkdir()
    driver = _Driver(run / "dependency-resolve.log", mode="timer-held")
    driver.bind(monkeypatch)
    plan = {"source_head": "1" * 40}
    monkeypatch.setattr(gate, "_dependency_capture", lambda *_args: ({}, plan))
    monkeypatch.setattr(gate, "_dependency_materialize", lambda *_args: None)
    monkeypatch.setattr(gate, "new_run_directory", lambda _label: run)

    def owned_public_directory(*, prefix: str, delete: bool) -> tempfile.TemporaryDirectory[str]:
        assert delete is False
        return tempfile.TemporaryDirectory(prefix=prefix, dir=tmp_path, delete=delete)

    monkeypatch.setattr(
        gate, "tempfile", SimpleNamespace(TemporaryDirectory=owned_public_directory)
    )
    assert (
        gate.dependency_x86_main("MODEL-HELD-BUILD", "sha256:" + "c" * 64, "2026-11-09T00:00:00Z")
        == gate.EXIT_RED
    )
    summary = json.loads((run / "summary.json").read_text(encoding="utf-8"))
    retained = summary["input_directory"]
    assert summary["container"]["id"] == _OWN
    assert summary["container"]["removed"] is False
    assert retained["retained"] is True
    assert Path(retained["path"]).is_dir()
    assert Path(retained["path"]).parent == tmp_path
    assert not driver.removed
