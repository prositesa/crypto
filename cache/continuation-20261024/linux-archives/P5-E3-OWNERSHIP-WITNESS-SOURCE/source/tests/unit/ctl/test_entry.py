"""The console entry point: ``main`` and ``python -m trader.admin.ctl``.

``main`` composes the native Linux FileVault and production wiring. These tests replace the
vault with an in-memory one and forbid creating a transport, so they cannot reach the real
exchange or mutate the user's Linux vault. Subprocess cases use only usage/refusal paths and
never receive a master-key descriptor.
"""

import io
import os
import subprocess
import sys
from pathlib import Path

import pytest

from tests.unit.ctl.support import LABEL
from tests.unit.vault.support import canary
from trader.admin.ctl import entry
from trader.admin.ctl.exit_codes import EXIT_NOT_RUN, EXIT_OK, EXIT_USAGE
from trader.admin.vault import console
from trader.admin.vault.commands import EXIT_FAILURE
from trader.admin.vault.fileformat import FileKeys
from trader.admin.vault.keypairs import KeyManager, VaultSigner
from trader.admin.vault.memory import InMemoryVault
from trader.admin.vault.production import ProductionVault
from trader.admin.vault.scrub import Masker
from trader.admin.vault.secret import Secret
from trader.admin.vault.vaultkey import IntakeProblem
from trader_domain.clock import SystemClock

SUBPROCESS_TIMEOUT_S = 120


@pytest.fixture(autouse=True)
def in_memory_vault_and_no_network(monkeypatch: pytest.MonkeyPatch) -> InMemoryVault:
    """Every ``main`` call here uses an empty in-memory Vault and cannot send a request."""
    vault = InMemoryVault()

    def forbidden(*_args: object, **_kwargs: object) -> object:
        raise AssertionError("the entry tests must never create a transport")

    monkeypatch.setattr(entry, "guard_process", lambda: None)

    def composed(clock: SystemClock, *, key_fd: int | None = None) -> ProductionVault:
        assert key_fd is None
        return ProductionVault(
            vault,
            Masker(),
            FileKeys(None, None, (IntakeProblem.KEY_MISSING,)),
            "/data/vault",
            0,
            "trader",
            clock,
        )

    monkeypatch.setattr(entry, "production_vault", composed)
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


TERMINAL_FD = 7001
NOT_TERMINAL_FD = 7002


class _Stream(io.StringIO):
    """A text stream that says whether it is a terminal, with a made-up file descriptor."""

    def __init__(self, text: str = "", *, terminal: bool) -> None:
        super().__init__(text)
        self._terminal = terminal

    def isatty(self) -> bool:
        return self._terminal

    def fileno(self) -> int:
        return TERMINAL_FD if self._terminal else NOT_TERMINAL_FD


def _recognise_the_fake_terminal(monkeypatch: pytest.MonkeyPatch) -> None:
    """The made-up descriptor is a console; every real descriptor is asked of the real OS."""
    real = console._fd_is_console
    monkeypatch.setattr(console, "_fd_is_console", lambda fd: fd == TERMINAL_FD or real(fd))


def _console(
    monkeypatch: pytest.MonkeyPatch, *, stdin: bool, stdout: bool, typed: str = ""
) -> _Stream:
    """Make ``sys.stdin`` / ``sys.stdout`` terminals or not; return the stdout stream."""
    _recognise_the_fake_terminal(monkeypatch)
    out = _Stream(terminal=stdout)
    monkeypatch.setattr(sys, "stdin", _Stream(typed, terminal=stdin))
    monkeypatch.setattr(sys, "stdout", out)
    return out


def test_main_status_with_no_key_stops_before_any_request(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    out = _console(monkeypatch, stdin=True, stdout=True)
    assert entry.main(["exchange", "status"]) == EXIT_NOT_RUN
    assert out.getvalue() == ""
    assert "key generate binance_read" in capsys.readouterr().err


# --- who may run it: the real console, the real Vault object, spies on the two doors (SAFE-01) ---


class _Doors:
    """Records every use of the signing key and of the transport that talks to the exchange."""

    def __init__(self) -> None:
        self.signer: list[str] = []
        self.transport: list[str] = []


@pytest.fixture
def ready_key_and_spies(
    monkeypatch: pytest.MonkeyPatch, in_memory_vault_and_no_network: InMemoryVault
) -> _Doors:
    """A COMPLETE key pair in the Vault, so only the console gate can stop ``exchange status``.

    The two doors to the real exchange are spied on: the private key is loaded by
    ``KeyManager.signer`` and the request goes out through ``create_transport``. The transport
    spy stops the run (no request is sent), so a test that gets that far ends in exit 4 as well.
    """
    keys = KeyManager(in_memory_vault_and_no_network, SystemClock())
    keys.generate(LABEL)
    keys.set_api_key_id(LABEL, canary("KEYID"))
    doors = _Doors()
    original = KeyManager.signer

    def spy_signer(self: KeyManager, label: str) -> VaultSigner:
        doors.signer.append(label)
        return original(self, label)

    def spy_transport(*_args: object, **_kwargs: object) -> object:
        doors.transport.append("create_transport")
        raise RuntimeError("stop: no request may be sent by this test")

    monkeypatch.setattr(KeyManager, "signer", spy_signer)
    monkeypatch.setattr("trader.admin.ctl.real_wiring.create_transport", spy_transport)
    return doors


@pytest.mark.parametrize(
    ("stdin", "stdout"),
    [(False, False), (False, True), (True, False)],
    ids=["none", "no-in", "no-out"],
)
def test_status_without_an_interactive_console_loads_no_key_and_builds_no_transport(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    ready_key_and_spies: _Doors,
    stdin: bool,
    stdout: bool,
) -> None:
    out = _console(monkeypatch, stdin=stdin, stdout=stdout)
    assert entry.main(["exchange", "status"]) == EXIT_NOT_RUN
    assert ready_key_and_spies.signer == []
    assert ready_key_and_spies.transport == []
    assert out.getvalue() == ""
    err = capsys.readouterr().err
    assert "interactive console" in err
    assert "signs requests with your key and sends them to the real exchange" in err
    assert "run it yourself" in err


def test_status_with_stdin_on_the_null_device_is_refused_like_a_pipe(
    monkeypatch: pytest.MonkeyPatch, ready_key_and_spies: _Doors
) -> None:
    _recognise_the_fake_terminal(monkeypatch)
    with Path(os.devnull).open(encoding="utf-8") as null:
        # The native null device is refused even if a stream wrapper claims a terminal.
        monkeypatch.setattr(sys, "stdin", null)
        monkeypatch.setattr(sys, "stdout", _Stream(terminal=True))
        assert entry.main(["exchange", "status"]) == EXIT_NOT_RUN
    assert ready_key_and_spies.signer == []
    assert ready_key_and_spies.transport == []


def test_status_with_a_console_goes_on_to_load_the_key_and_ask_for_the_transport(
    monkeypatch: pytest.MonkeyPatch, ready_key_and_spies: _Doors
) -> None:
    """The control: the same setup with a console reaches both doors, so the gate was the stop."""
    _console(monkeypatch, stdin=True, stdout=True)
    assert entry.main(["exchange", "status"]) == EXIT_NOT_RUN  # the transport spy stops it
    assert ready_key_and_spies.signer == [LABEL]
    assert ready_key_and_spies.transport == ["create_transport"]


def test_ping_needs_no_console_and_loads_no_key(
    monkeypatch: pytest.MonkeyPatch, ready_key_and_spies: _Doors
) -> None:
    _console(monkeypatch, stdin=False, stdout=False)
    entry.main(["exchange", "ping"])  # the transport spy stops it; the point is the key
    assert ready_key_and_spies.signer == []
    assert ready_key_and_spies.transport == ["create_transport"]


@pytest.mark.parametrize(
    ("group", "name"),
    [("key", LABEL), ("secret", "fred_api_key")],
    ids=["key", "secret"],
)
def test_a_piped_answer_cannot_delete_a_key_or_a_secret(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    in_memory_vault_and_no_network: InMemoryVault,
    group: str,
    name: str,
) -> None:
    """``echo binance_read | ... key delete binance_read`` used to destroy the only private key."""
    vault = in_memory_vault_and_no_network
    keys = KeyManager(vault, SystemClock())
    keys.generate(LABEL)
    vault.store("fred_api_key", Secret(b"fred-secret-value-0001"))
    before = vault.names()
    piped = _Stream(f"{name}\n", terminal=False)

    def no_input(*_args: object) -> str:
        raise AssertionError("input() was called although there is no console")

    monkeypatch.setattr(sys, "stdin", piped)
    monkeypatch.setattr(sys, "stdout", _Stream(terminal=True))
    monkeypatch.setattr("builtins.input", no_input)
    assert entry.main([group, "delete", name]) == EXIT_FAILURE
    assert vault.names() == before
    assert piped.tell() == 0, "the piped answer was read"
    assert "interactive console" in capsys.readouterr().err


def test_a_person_at_a_console_can_still_delete_after_typing_the_label(
    monkeypatch: pytest.MonkeyPatch, in_memory_vault_and_no_network: InMemoryVault
) -> None:
    vault = in_memory_vault_and_no_network
    KeyManager(vault, SystemClock()).generate(LABEL)
    _console(monkeypatch, stdin=True, stdout=True, typed=f"{LABEL}\n")
    assert entry.main(["key", "delete", LABEL]) == EXIT_OK
    assert vault.names() == ()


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
