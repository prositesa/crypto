"""Actual pipe bytes and original signal owner; no vendor or namespace execution."""

from __future__ import annotations

import importlib
import json
import os
import select
import signal
from pathlib import Path
from types import ModuleType
from typing import TYPE_CHECKING, cast

import pytest
from scripts import linux_cli_install_control as control
from scripts import linux_si9_root_control as root

from tests.unit.scaffold.test_ollama_private_server_control import _report

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence


def _terminal() -> dict[str, object]:
    report = cast("dict[str, object]", _report()[0]["root_control"])
    return {
        "outcome": "OK",
        "completed": {
            "mount_namespace": {"before": [1, 20], "after": [1, 21], "unshare": {"status": "OK"}},
            "private_tree_sha256": report["private_tree_sha256"],
            "observation": report["observation"],
            "cli_version_observation": report["cli_version_observation"],
            "private_mounts_unmounted": True,
            "server_and_descendants_reaped": True,
        },
    }


def _failed_terminal() -> dict[str, object]:
    completed = cast("dict[str, object]", _terminal()["completed"])
    return {
        "outcome": "FAILED",
        "failure_type": "RuntimeError",
        "errno": None,
        "completed_notes": [{"observation": completed["observation"]}],
        "errors": {
            "type": "RuntimeError",
            "code": "SBOX_ROLE_CONTROL_INTERRUPTED",
            "errno": None,
            "exceptions": [],
        },
    }


@pytest.mark.parametrize("split", [0, 25])
@pytest.mark.parametrize("failed", [False, True])
def test_available_terminal_record_keeps_complete_actual_bytes_and_consumed_prefix(
    split: int,
    failed: bool,
) -> None:
    expected = _failed_terminal() if failed else _terminal()
    raw = control.canonical(expected)
    reader, writer = os.pipe2(os.O_CLOEXEC)
    cleanup = root._role_containment_timer()
    try:
        assert os.write(writer, raw) == len(raw)
        os.close(writer)
        writer = -1
        prefix = os.read(reader, split) if split else b""
        result = control._ollama_available_terminal_record(reader, cleanup, prefix)
        assert result == {
            "state": "COMPLETE",
            "record": expected,
            "reason": None,
            "fragment_hex": None,
        }
        assert os.get_blocking(reader) is False
    finally:
        for fd in (reader, writer, cleanup):
            if fd >= 0:
                os.close(fd)


@pytest.mark.parametrize(
    "kind",
    ["missing", "truncated", "noncanonical", "schema", "oversize", "open-writer"],
)
def test_unavailable_or_invalid_terminal_record_is_unknown_with_only_observed_fragment(
    kind: str,
) -> None:
    raw = control.canonical(_terminal())
    if kind == "missing":
        raw = b""
    elif kind in {"truncated", "open-writer"}:
        raw = raw[:40]
    elif kind == "noncanonical":
        raw = b" " + raw
    elif kind == "schema":
        raw = control.canonical({"outcome": "OK", "completed": {"unobserved": True}})
    elif kind == "oversize":
        raw = b"x" * 4097
    reader, writer = os.pipe2(os.O_CLOEXEC)
    cleanup = root._role_containment_timer()
    try:
        prefix = raw if kind == "oversize" else b""
        if raw and not prefix:
            assert os.write(writer, raw) == len(raw)
        if kind != "open-writer":
            os.close(writer)
            writer = -1
        value = control._ollama_available_terminal_record(reader, cleanup, prefix)
        assert value["state"] == "UNKNOWN"
        assert value["record"] is None
        assert bytes.fromhex(cast("str", value["fragment_hex"])) == raw
        assert os.get_blocking(reader) is False
    finally:
        for fd in (reader, writer, cleanup):
            if fd >= 0:
                os.close(fd)


@pytest.mark.parametrize(
    ("length", "reason"), [(4096, "INVALID_OR_NONCANONICAL"), (4097, "OVER_LIMIT")]
)
def test_terminal_fragment_limit_is_checked_at_actual_pipe_eof(length: int, reason: str) -> None:
    reader, writer = os.pipe2(os.O_CLOEXEC)
    cleanup = root._role_containment_timer()
    prefix = b"x" * length
    try:
        os.close(writer)
        writer = -1
        assert control._ollama_available_terminal_record(reader, cleanup, prefix) == {
            "state": "UNKNOWN",
            "record": None,
            "reason": reason,
            "fragment_hex": prefix.hex(),
        }
    finally:
        for fd in (reader, writer, cleanup):
            if fd >= 0:
                os.close(fd)


def test_expired_original_cleanup_allowance_does_not_read_or_invent_a_terminal_body(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    reader, writer = os.pipe2(os.O_CLOEXEC)
    cleanup = root._role_containment_timer()
    prefix = b"{"
    monkeypatch.setattr(select, "select", lambda *_args: ([cleanup], [], []))

    def forbidden_read(*_args: object) -> bytes:
        raise AssertionError("expired allowance cannot read")

    monkeypatch.setattr(os, "read", forbidden_read)
    try:
        assert control._ollama_available_terminal_record(reader, cleanup, prefix) == {
            "state": "UNKNOWN",
            "record": None,
            "reason": "CLEANUP_ALLOWANCE_EXPIRED",
            "fragment_hex": prefix.hex(),
        }
    finally:
        for fd in (reader, writer, cleanup):
            os.close(fd)


def test_unproven_retirement_closes_channels_without_harvesting_a_record(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    reader, writer = os.pipe2(os.O_CLOEXEC)
    cleanup = root._role_containment_timer()

    def forbidden_capture(*_args: object) -> dict[str, object]:
        raise AssertionError("absent physical retirement cannot authorize observation")

    monkeypatch.setattr(control, "_ollama_available_terminal_record", forbidden_capture)
    record, failures = control._ollama_terminal_channels(
        reader, writer, -1, cleanup, -1, retired=False, prefix=b""
    )
    assert record is None
    assert failures == []
    for fd in (reader, writer, cleanup):
        with pytest.raises(OSError, match=r"\[Errno 9\] Bad file descriptor") as closed:
            os.fstat(fd)
        assert closed.value.errno == 9
        assert closed.value.args == (9, "Bad file descriptor")


def _native_harness(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    primary: BaseException | None,
    *,
    interrupt_during_retire: bool,
) -> tuple[Callable[[], dict[str, object]], list[str], root._RoleSignals]:
    reader, writer = os.pipe2(os.O_CLOEXEC)
    raw = control.canonical(_terminal())
    assert os.write(writer, raw) == len(raw)
    pidfd = os.open("/dev/null", os.O_RDONLY | os.O_CLOEXEC)
    run_timer = root._role_containment_timer()
    signals = root._RoleSignals()
    events: list[str] = []
    real_path, real_open, real_close = Path, os.open, os.close
    real_capture = control._ollama_available_terminal_record

    class Descendants:
        def retire(self, _timer: int) -> None:
            assert signals.retiring is True
            events.append("retire-start")
            if interrupt_during_retire:
                signals.interrupt(signal.SIGTERM, None)
                events.append("second-interrupt")
            events.append("retire-finished")

    def active(_timer: int) -> None:
        if primary is not None:
            raise primary

    def choose(
        readers: Sequence[int], _writes: object, _errors: object, *_timeout: object
    ) -> tuple[list[int], list[int], list[int]]:
        return ([run_timer, pidfd] if pidfd in readers else [], [], [])

    def capture(fd: int, timer: int, prefix: bytes) -> dict[str, object]:
        assert events[-1] == "retire-finished"
        events.append("record-observed")
        return real_capture(fd, timer, prefix)

    def close(fd: int) -> None:
        if fd == reader:
            assert "record-observed" in events
            events.append("reader-closed")
        real_close(fd)

    custody = ModuleType("unit_original_contract")
    monkeypatch.setattr(custody, "_RoleChildren", Descendants, raising=False)
    monkeypatch.setattr(custody, "_role_active", active, raising=False)
    monkeypatch.setattr(
        custody, "_role_containment_timer", root._role_containment_timer, raising=False
    )
    monkeypatch.setattr(custody, "ControlError", root.ControlError, raising=False)
    monkeypatch.setattr(
        control, "Path", lambda name: real_path(tmp_path if str(name) == "/data" else name)
    )
    monkeypatch.setattr(
        os,
        "open",
        lambda name, flags: real_open(tmp_path if name == "/data" else name, flags),
    )
    monkeypatch.setattr(os, "pipe2", lambda _flags: (reader, writer))
    monkeypatch.setattr(os, "fork", lambda: 7000)
    monkeypatch.setattr(os, "pidfd_open", lambda _pid: pidfd)
    monkeypatch.setattr(os, "waitpid", lambda pid, _flags: (pid, 0))
    monkeypatch.setattr(select, "select", choose)
    monkeypatch.setattr(os, "close", close)
    monkeypatch.setattr(control, "_ollama_available_terminal_record", capture)

    def invoke() -> dict[str, object]:
        try:
            return control._ollama_native(custody, tmp_path, tmp_path, run_timer, {}, signals)
        finally:
            signals.close()
            real_close(run_timer)

    return invoke, events, signals


@pytest.mark.parametrize("second_interrupt", [False, True])
def test_timeout_keeps_completed_record_after_reap_and_same_primary(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, second_interrupt: bool
) -> None:
    original = RuntimeError("unit primary deadline")
    cause = ValueError("unit original cause")
    original.__cause__ = cause
    invoke, events, signals = _native_harness(
        monkeypatch, tmp_path, original, interrupt_during_retire=second_interrupt
    )
    with pytest.raises(RuntimeError) as caught:
        invoke()
    assert caught.value is original
    assert original.args == ("unit primary deadline",)
    assert original.__cause__ is cause
    note = next(
        note for note in original.__notes__ if note.startswith("OLLAMA_PRIVATE_TERMINAL_RECORD ")
    )
    saved = json.loads(note.removeprefix("OLLAMA_PRIVATE_TERMINAL_RECORD "))
    assert saved["state"] == "COMPLETE"
    assert saved["record"] == _terminal()
    assert events[-3:] == ["retire-finished", "record-observed", "reader-closed"]
    assert signals.retiring is False
    assert signals.interrupted is second_interrupt


def test_first_interrupt_during_retirement_is_reported_after_finish_without_success(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    invoke, events, signals = _native_harness(
        monkeypatch, tmp_path, None, interrupt_during_retire=True
    )
    with pytest.raises(root.ControlError) as cancelled:
        invoke()
    assert cancelled.value.args == ("SBOX_ROLE_CONTROL_INTERRUPTED",)
    assert events[-3:] == ["retire-finished", "record-observed", "reader-closed"]
    assert signals.retiring is False
    assert signals.interrupted is True
    assert any(
        note.startswith("OLLAMA_PRIVATE_TERMINAL_RECORD ") for note in cancelled.value.__notes__
    )


def test_worker_second_interrupt_does_not_skip_same_owner_retirement_or_replace_primary(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = ValueError("unit worker failure")
    events: list[str] = []
    signals = root._RoleSignals()
    install, server, kernel, capabilities, policy = (
        ModuleType(name) for name in ("install", "server", "kernel", "capabilities", "policy")
    )
    custody = ModuleType("unit_custody")

    class Descendants:
        def retire(self, _timer: int) -> None:
            assert signals.retiring is True
            events.append("retire-start")
            signals.interrupt(signal.SIGINT, None)
            events.append("retire-finished")

    monkeypatch.setattr(install, "_Run", object, raising=False)
    monkeypatch.setattr(
        install,
        "_private_ollama_retire",
        lambda *_args, **_kwargs: events.append("run-closed"),
        raising=False,
    )
    monkeypatch.setattr(custody, "_RoleChildren", Descendants, raising=False)
    monkeypatch.setattr(
        custody, "_role_containment_timer", root._role_containment_timer, raising=False
    )
    monkeypatch.setattr(custody, "ControlError", root.ControlError, raising=False)
    monkeypatch.setattr(policy, "defaults", object, raising=False)
    modules = dict(
        zip(
            (
                "deploy.router.brain_cli_install",
                "deploy.router.brain_ollama_server",
                "deploy.router.supervisor",
                "scripts.linux_p6_capabilities",
                "deploy.router.brain_runtime_policy",
            ),
            (install, server, kernel, capabilities, policy),
            strict=True,
        )
    )
    real_import = importlib.import_module
    monkeypatch.setattr(
        importlib,
        "import_module",
        lambda name: modules[name] if name in modules else real_import(name),
    )
    monkeypatch.setattr(control, "_ollama_library", lambda: None)

    def fail_namespace(*_args: object) -> dict[str, object]:
        raise original

    monkeypatch.setattr(control, "_ollama_namespace", fail_namespace)
    monkeypatch.setattr(os, "getresuid", lambda: (0, 0, 0))
    try:
        with pytest.raises(ValueError, match="unit worker failure") as caught:
            control._ollama_worker(custody, Path("/unused"), -1, signals)
        assert caught.value is original
        assert original.args == ("unit worker failure",)
        assert original.__cause__ is None
        assert "OLLAMA_PRIVATE_RETIREMENT_INTERRUPTED" in original.__notes__
        assert events == ["retire-start", "retire-finished", "run-closed"]
        assert signals.retiring is False
        assert signals.interrupted is True
    finally:
        signals.close()
