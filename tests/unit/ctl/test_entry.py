"""The console entry point: ``main`` and ``python -m trader.admin.ctl``.

P6R-08 (SI9 single key custody): ``main`` composes only keyless routes. No key descriptor is
accepted or read, no process-hardening or vault factory exists here, and the retired ``key``,
``secret`` and ``exchange status`` commands are usage errors. These tests forbid creating a
transport, so they cannot reach the real exchange.
"""

import os
import subprocess
import sys

import pytest

from trader.admin.ctl import entry
from trader.admin.ctl.exit_codes import EXIT_NOT_RUN, EXIT_USAGE

SUBPROCESS_TIMEOUT_S = 120


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Every ``main`` call here records a transport request and stops it before any send."""
    created: list[str] = []

    def spy_transport(*_args: object, **_kwargs: object) -> object:
        created.append("create_transport")
        raise RuntimeError("stop: no request may be sent by this test")

    monkeypatch.setattr("trader.admin.ctl.real_wiring.create_transport", spy_transport)
    return created


def test_main_without_arguments_prints_the_usage_and_exits_with_two(
    capsys: pytest.CaptureFixture[str], no_network: list[str]
) -> None:
    assert entry.main([]) == EXIT_USAGE
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "exchange ping" in captured.err
    assert "exchange status" not in captured.err
    assert no_network == []


def test_the_entry_has_no_key_custody_seam() -> None:
    for retired in ("guard_process", "production_vault", "production_console", "_main_private"):
        assert not hasattr(entry, retired), retired


@pytest.mark.parametrize(
    "arguments",
    [
        ["key", "list"],
        ["key", "generate", "binance_read"],
        ["secret", "list"],
        ["exchange", "status"],
        ["exchange", "status", "--symbols", "BTCUSDT"],
        ["--vault-key-fd", "FD", "exchange", "ping"],
        ["--vault-key-fd", "FD", "key", "list"],
    ],
)
def test_retired_commands_and_a_key_descriptor_are_usage_errors_that_read_no_descriptor(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    no_network: list[str],
    arguments: list[str],
) -> None:
    reader, writer = os.pipe()
    touched: list[str] = []
    native_read, native_close = os.read, os.close

    def read(fd: int, size: int) -> bytes:
        if fd == reader:
            touched.append("read")
        return native_read(fd, size)

    def close(fd: int) -> None:
        if fd == reader:
            touched.append("close")
        native_close(fd)

    monkeypatch.setattr(os, "read", read)
    monkeypatch.setattr(os, "close", close)
    try:
        words = [str(reader) if word == "FD" else word for word in arguments]
        assert entry.main(words) == EXIT_USAGE
        os.fstat(reader)  # the descriptor is still open: the ctl never took it
    finally:
        monkeypatch.undo()
        os.close(reader)
        os.close(writer)
    assert touched == []
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "exchange ping" in captured.err
    assert no_network == []


def test_ping_needs_no_console_and_goes_straight_to_the_public_transport(
    capsys: pytest.CaptureFixture[str], no_network: list[str]
) -> None:
    assert entry.main(["exchange", "ping"]) == EXIT_NOT_RUN  # the transport spy stops it
    assert no_network == ["create_transport"]
    assert "unexpected RuntimeError" in capsys.readouterr().err


def test_main_reads_sys_argv_when_no_argument_is_given(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sys, "argv", ["ctl", "exchange"])
    assert entry.main() == EXIT_USAGE
    assert "exchange ping" in capsys.readouterr().err


def _run_module(*arguments: str, utf8: str | None) -> subprocess.CompletedProcess[str]:
    env = {key: value for key, value in os.environ.items() if key != "PYTHONUTF8"}
    if utf8 is not None:
        env["PYTHONUTF8"] = utf8
    return subprocess.run(
        [sys.executable, "-m", "trader.admin.ctl", *arguments],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=SUBPROCESS_TIMEOUT_S,
        env=env,
        check=False,
        stdin=subprocess.DEVNULL,
    )


@pytest.mark.parametrize("utf8", [None, "1"])
@pytest.mark.parametrize(
    "arguments",
    [
        (),
        ("exchange",),
        ("exchange", "status"),
        ("key", "list"),
        ("--vault-key-fd", "3", "exchange", "ping"),
        ("exchange", "ping", "--bogus"),
        ("nothing", "here"),
    ],
)
def test_the_module_prints_the_usage_and_exits_with_two(
    arguments: tuple[str, ...], utf8: str | None
) -> None:
    result = _run_module(*arguments, utf8=utf8)
    assert result.returncode == EXIT_USAGE, result.stderr
    assert result.stdout == ""
    assert "exchange ping" in result.stderr
    assert "exchange status" not in result.stderr
    result.stderr.encode("cp1256")


def test_the_module_is_importable_without_side_effects() -> None:
    result = subprocess.run(
        [sys.executable, "-c", "import trader.admin.ctl.entry as e; print(e.main.__name__)"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=SUBPROCESS_TIMEOUT_S,
        check=False,
        stdin=subprocess.DEVNULL,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "main"
    assert result.stderr == ""
