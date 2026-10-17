"""The console entry point: ``main`` and ``python -m trader.admin.ctl``.

``main`` builds the real Windows Vault and the production wiring. These tests replace the Vault by
an in-memory one and forbid the creation of a transport, so no test can reach the real exchange
or the Credential Manager of the user. The subprocess tests run only command lines that stop at
the usage check, before anything is built.
"""

import os
import subprocess
import sys

import pytest

from trader.admin.ctl import entry
from trader.admin.ctl.exit_codes import EXIT_NOT_RUN, EXIT_OK, EXIT_USAGE
from trader.admin.vault.memory import InMemoryVault

SUBPROCESS_TIMEOUT_S = 120


@pytest.fixture(autouse=True)
def _no_network_and_no_real_vault(monkeypatch: pytest.MonkeyPatch) -> InMemoryVault:
    """Every ``main`` call here uses an empty in-memory Vault and cannot send a request."""
    vault = InMemoryVault()

    def forbidden(*_args: object, **_kwargs: object) -> object:
        raise AssertionError("the entry tests must never create a transport")

    monkeypatch.setattr(entry, "WindowsVault", lambda: vault)
    monkeypatch.setattr("trader.admin.ctl.real_wiring.create_transport", forbidden)
    return vault


def test_main_without_arguments_prints_the_usage_and_exits_with_two(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert entry.main([]) == EXIT_USAGE
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "exchange status" in captured.err


def test_main_runs_a_key_command_against_the_vault(capsys: pytest.CaptureFixture[str]) -> None:
    assert entry.main(["key", "list"]) == EXIT_OK
    assert capsys.readouterr().out.strip() == "No key pairs are stored."


def test_main_status_with_no_key_stops_before_any_request(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert entry.main(["exchange", "status"]) == EXIT_NOT_RUN
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "key generate binance_read" in captured.err


def test_main_reads_sys_argv_when_no_argument_is_given(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sys, "argv", ["ctl", "key", "list"])
    assert entry.main() == EXIT_OK
    assert "No key pairs" in capsys.readouterr().out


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
        ("exchange", "status", "--key", "BAD LABEL"),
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
    assert (
        "usage: python -m trader.admin.ctl" in result.stderr or "exchange status" in result.stderr
    )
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
