"""Original private CPU parser/physical-retirement negatives; runtime remains unproved."""

from __future__ import annotations

import hashlib
import os
from types import ModuleType, SimpleNamespace
from typing import TYPE_CHECKING, cast

import pytest
from scripts import linux_cli_install_control as control

if TYPE_CHECKING:
    from ctypes import CDLL

_CLIENT_LINE = b"Warning: client version is 0.40.3\n"
_OUTPUT = b"Warning: could not connect to a running Ollama instance\n" + _CLIENT_LINE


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


def test_retirement_failure_keeps_owner_and_mounts_without_a_second_close(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []
    original = OSError(5, "unit owner close")
    cleanup = os.open("/dev/null", os.O_RDONLY | os.O_CLOEXEC)
    custody = ModuleType("unit_custody")
    monkeypatch.setattr(custody, "_role_containment_timer", lambda: cleanup, raising=False)
    monkeypatch.setattr(
        custody, "_role_close", lambda _fds: calls.append("child-close"), raising=False
    )

    class Descendants:
        def retire(self, _timer: int) -> None:
            calls.append("reaped")

    class Owner:
        def close(self) -> None:
            calls.append("owner-close")
            raise original

    install = ModuleType("unit_install")
    monkeypatch.setattr(
        install,
        "_private_ollama_retire",
        lambda *_args, **_kwargs: calls.append("unexpected-run-close"),
        raising=False,
    )
    mounts = [b"/data", b"/data/bin/ollama/0.40.3"]
    monkeypatch.setattr(
        control, "_ollama_unmount", lambda *_args: calls.append("unexpected-unmount")
    )
    errors = control._ollama_worker_retire(
        custody,
        install=install,
        descendants=Descendants(),
        child=None,
        owner=cast("control._WitnessOwner", Owner()),
        descriptor=object(),
        state=object(),
        library=cast("CDLL", None),
        mounts=mounts,
        primary=None,
    )
    assert errors == [original]
    assert calls == ["reaped", "owner-close"]
    assert mounts == [b"/data", b"/data/bin/ollama/0.40.3"]


def test_retirement_closes_once_after_reap_before_normal_reverse_unmount(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []
    cleanup = os.open("/dev/null", os.O_RDONLY | os.O_CLOEXEC)
    custody = ModuleType("unit_custody")
    monkeypatch.setattr(custody, "_role_containment_timer", lambda: cleanup, raising=False)
    monkeypatch.setattr(
        custody, "_role_close", lambda _fds: calls.append("child-close"), raising=False
    )
    descendants = SimpleNamespace(retire=lambda _timer: calls.append("reaped"))
    owner = SimpleNamespace(close=lambda: calls.append("owner-close"))
    install = ModuleType("unit_install")
    monkeypatch.setattr(
        install,
        "_private_ollama_retire",
        lambda *_args, **_kwargs: calls.append("unexpected-run-close"),
        raising=False,
    )
    mounts = [b"/data", b"/data/bin/ollama/0.40.3"]
    monkeypatch.setattr(control, "_ollama_unmount", lambda _lib, name: calls.append(name.decode()))
    errors = control._ollama_worker_retire(
        custody,
        install=install,
        descendants=descendants,
        child=None,
        owner=cast("control._WitnessOwner", owner),
        descriptor=object(),
        state=object(),
        library=cast("CDLL", None),
        mounts=mounts,
        primary=None,
    )
    assert errors == []
    assert calls == ["reaped", "owner-close", "/data/bin/ollama/0.40.3", "/data"]
    assert mounts == []
