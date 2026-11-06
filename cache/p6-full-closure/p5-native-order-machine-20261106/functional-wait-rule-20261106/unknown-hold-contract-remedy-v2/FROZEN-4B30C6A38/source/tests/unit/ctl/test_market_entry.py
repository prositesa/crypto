"""``main`` routes the ``market`` group before the Windows Vault exists (Phase 3, task T16).

Public market data needs no key, so the command line must not open the Credential Manager, build a
key manager or ask for a console for it. Every door that could is replaced here by one that fails
the test, and the transports of the real wiring are replaced too, so that nothing can reach the
real exchange either.
"""

import ast
import os
import subprocess
import sys
from pathlib import Path

import pytest

from tests.unit.ctl.market_support import ScenarioMarketWiring, make_wiring
from trader.admin.ctl import entry
from trader.admin.ctl.exit_codes import EXIT_NOT_RUN, EXIT_OK, EXIT_UNVERIFIED, EXIT_USAGE
from trader.admin.ctl.market_plan import universe_plan
from trader.admin.vault.commands import CommandContext

SUBPROCESS_TIMEOUT_S = 120


def forbidden(*_args: object, **_kwargs: object) -> object:
    raise AssertionError("the market group must never reach this")


@pytest.fixture(autouse=True)
def no_vault_no_console_no_exchange(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every door to the Vault, the console, the key and the real exchange fails the test."""
    monkeypatch.setattr(entry, "production_vault", forbidden)
    monkeypatch.setattr(entry, "production_console", forbidden)
    monkeypatch.setattr(entry, "production_exchange_wiring", forbidden)
    monkeypatch.setattr(entry, "guard_process", forbidden)
    monkeypatch.setattr(CommandContext, "create", forbidden)
    monkeypatch.setattr("trader.admin.ctl.real_wiring.create_transport", forbidden)
    monkeypatch.setattr("trader.admin.ctl.market_real_wiring.create_transport", forbidden)
    monkeypatch.setattr("trader.admin.ctl.market_real_wiring.create_stream_transport", forbidden)


def use_scenario(monkeypatch: pytest.MonkeyPatch, **kwargs: object) -> ScenarioMarketWiring:
    wiring = make_wiring(**kwargs)  # type: ignore[arg-type]
    monkeypatch.setattr(entry, "production_market_wiring", lambda: wiring)
    return wiring


def test_a_market_command_runs_without_the_vault_the_key_or_the_console(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    wiring = use_scenario(monkeypatch, candles=False)
    assert entry.main(["market", "universe"]) == EXIT_OK
    captured = capsys.readouterr()
    assert captured.out.startswith("\n".join(universe_plan().lines()) + "\n")
    assert "MARKET UNIVERSE" in captured.out
    assert captured.err == ""
    assert wiring.events == ["runtime", "closed"]


def test_the_check_runs_the_same_way(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    wiring = use_scenario(monkeypatch)
    code = entry.main(["market", "check", "--seconds", "10", "--symbols", "BTCUSDT"])
    assert code in {1, EXIT_UNVERIFIED}
    assert "MARKET CHECK" in capsys.readouterr().out
    assert wiring.events[:2] == ["market_settings", "runtime"]


def test_a_usage_error_never_reaches_the_vault_either(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    use_scenario(monkeypatch)
    assert entry.main(["market", "bogus"]) == EXIT_USAGE
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "market universe" in captured.err
    assert entry.main(["market"]) == EXIT_USAGE


def test_the_real_market_wiring_is_built_from_the_registry_and_nothing_is_created_yet(
    capsys: pytest.CaptureFixture[str],
) -> None:
    # no scenario here: ``market_wiring`` is the real one, the transports are the forbidden ones
    assert entry.main(["market", "check", "--seconds", "0"]) == EXIT_USAGE
    assert capsys.readouterr().out == ""
    wiring = entry.production_market_wiring()
    config = wiring.market_settings()
    assert config.settings.coinm_host.value == "dstream"


def test_the_real_market_wiring_creates_its_transports_only_when_a_command_runs(
    capsys: pytest.CaptureFixture[str],
) -> None:
    # the plan line is printed, then the first thing the run does is create the transport: the
    # forbidden stand-in fails the test's door, and the command reports it as "could not run"
    assert entry.main(["market", "universe"]) == EXIT_NOT_RUN
    captured = capsys.readouterr()
    assert captured.out.startswith("This command makes 5 REST requests (weight 13)")
    assert captured.err == "error: unexpected AssertionError; no detail is shown\n"


def test_a_bad_configuration_is_exit_four_before_anything_is_printed_or_sent(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def bad() -> object:
        raise ValueError("book_watch_symbols names a symbol twice")

    monkeypatch.setattr(entry, "production_market_wiring", bad)
    assert entry.main(["market", "universe"]) == EXIT_NOT_RUN
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == "error: bad configuration (ValueError); nothing was sent\n"


def test_the_market_group_is_routed_before_the_vault_is_built_in_the_source() -> None:
    tree = ast.parse(Path(entry.__file__).read_text(encoding="utf-8"))
    main = next(
        node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef) and node.name == "main"
    )
    routed = next(
        node.lineno
        for node in ast.walk(main)
        if isinstance(node, ast.Return)
        and isinstance(node.value, ast.Call)
        and getattr(node.value.func, "id", "") == "_main_market"
    )
    vault = next(
        node.lineno
        for node in ast.walk(main)
        if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "_main_private"
    )
    assert routed < vault


def test_python_dash_m_ctl_market_with_a_bad_word_prints_the_usage_and_builds_no_vault() -> None:
    env = {key: value for key, value in os.environ.items() if key != "PYTHONUTF8"}
    result = subprocess.run(
        [sys.executable, "-m", "trader.admin.ctl", "market", "bogus"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=SUBPROCESS_TIMEOUT_S,
        env=env,
        check=False,
        stdin=subprocess.DEVNULL,
    )
    assert result.returncode == EXIT_USAGE
    assert result.stdout == ""
    assert "market universe" in result.stderr
    assert "market check" in result.stderr


# --- the commands of task T17 take the same road -------------------------------------------


@pytest.mark.parametrize(
    ("argv", "title"),
    [
        (
            ["market", "watch", "--seconds", "6", "--interval-s", "3", "--symbols", "BTCUSDT"],
            "MARKET WATCH",
        ),
        (["market", "book", "BTCUSDT", "--seconds", "6"], "MARKET BOOK"),
        (["market", "candles", "BTCUSDT", "--tf", "1h", "--limit", "10"], "MARKET CANDLES"),
        (["market", "bootstrap"], "MARKET BOOTSTRAP"),
    ],
)
def test_the_new_market_commands_run_without_the_vault_the_key_or_the_console(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    argv: list[str],
    title: str,
) -> None:
    wiring = use_scenario(monkeypatch, sessions=True)
    code = entry.main(argv)
    captured = capsys.readouterr()
    assert title in captured.out
    assert code in {0, 1, EXIT_UNVERIFIED}
    assert captured.err == ""
    assert wiring.events[-1] == "closed"


@pytest.mark.parametrize(
    "argv",
    [
        ["market", "watch", "--interval-s", "0"],
        ["market", "book"],
        ["market", "candles", "BTCUSDT", "--limit", "500"],
        ["market", "bootstrap", "--scope", "everything"],
    ],
)
def test_a_usage_error_of_the_new_commands_never_reaches_the_vault_either(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], argv: list[str]
) -> None:
    wiring = use_scenario(monkeypatch)
    assert entry.main(argv) == EXIT_USAGE
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "market bootstrap" in captured.err
    assert wiring.events == []


def test_python_dash_m_ctl_lists_the_six_market_commands_in_the_usage() -> None:
    env = {key: value for key, value in os.environ.items() if key != "PYTHONUTF8"}
    result = subprocess.run(
        [sys.executable, "-m", "trader.admin.ctl", "market", "bogus"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=SUBPROCESS_TIMEOUT_S,
        env=env,
        check=False,
        stdin=subprocess.DEVNULL,
    )
    assert result.returncode == EXIT_USAGE
    for command in ("universe", "check", "watch", "book", "candles", "bootstrap"):
        assert f"market {command} " in result.stderr or f"market {command}\n" in result.stderr
