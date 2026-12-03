"""``exchange ping``: arguments, exit codes, what is touched and when; ``exchange status`` retired.

The wiring and the adapter are the synthetic ones of ``support``. The command must never touch the
wiring on a usage error, must print nothing secret, and must map every report to an exit code that
is zero only when every check passed. P6R-08 (SI9 single key custody): the signed ``exchange
status`` is retired, so asking for it is a usage error that makes no read, signed or not.
"""

import pytest

from tests.unit.ctl.leak_support import canary
from tests.unit.ctl.support import ScenarioWiring, clean_wiring, run_ctl
from trader.adapters.base.interface import COIN_M_METHODS
from trader.admin.ctl import exchange
from trader.admin.ctl.exit_codes import EXIT_NOT_RUN, EXIT_OK, EXIT_UNVERIFIED, EXIT_USAGE
from trader_domain.outcomes import ExchangeReadError, classify_read_outcome

STATUS = ["exchange", "status", "--symbols", "BTCUSDT,ETHUSDT"]
ACCOUNT_READS = frozenset(
    {
        "account_snapshot",
        "balances",
        "positions",
        "open_orders",
        "account_config",
        "symbol_config",
        "api_permissions",
        "api_trading_status",
        *COIN_M_METHODS,
    }
)
"""Every signed read the retired ``exchange status`` made (account, apiRestrictions,
apiTradingStatus and the COIN-M side)."""


def _wiring() -> ScenarioWiring:
    return clean_wiring()


# --- the retired status (P6R-08) ------------------------------------------------------------------


@pytest.mark.parametrize(
    "argv",
    [
        STATUS,
        ["exchange", "status"],
        ["exchange", "status", "--key", "binance_read"],
        ["exchange", "status", "--max-leverage", "5"],
    ],
)
def test_exchange_status_is_retired_and_makes_no_signed_read(argv: list[str]) -> None:
    wiring = _wiring()
    result = run_ctl(argv, wiring)
    assert result.code == EXIT_USAGE
    assert result.stdout == ""
    assert "exchange status" not in result.stderr
    assert "exchange ping" in result.stderr
    assert wiring.events == []
    assert wiring.adapter.calls == []
    assert not hasattr(exchange, "parse_status_arguments")
    assert not hasattr(exchange, "COMMAND_STATUS")


def test_the_usage_names_only_the_keyless_ping() -> None:
    text = "\n".join(exchange.usage_lines())
    assert "exchange ping" in text
    assert "(no key)" in text
    assert "status" not in text
    assert "--key" not in text


# --- arguments ------------------------------------------------------------------------------------


def test_a_usage_error_never_touches_the_wiring_and_never_echoes_the_argument() -> None:
    wiring = _wiring()
    typed = canary("CANARY")
    for argv in (
        ["exchange", "status", typed],
        ["exchange", "ping", typed],
        ["exchange", typed],
        ["exchange"],
    ):
        result = run_ctl(argv, wiring)
        assert result.code == EXIT_USAGE, argv
        assert typed not in result.everything
        assert "exchange ping" in result.stderr
        assert result.stdout == ""
    assert wiring.events == []
    assert wiring.adapter.calls == []


def test_ping_defaults_to_the_policy_probe_count() -> None:
    assert exchange.parse_ping_arguments([]).clock_samples is None


@pytest.mark.parametrize("text", ["1", "2", "8", "64"])
def test_ping_accepts_a_probe_count_from_one_to_the_maximum(text: str) -> None:
    assert exchange.parse_ping_arguments(["--clock-samples", text]).clock_samples == int(text)
    assert exchange.parse_ping_arguments([f"--clock-samples={text}"]).clock_samples == int(text)


@pytest.mark.parametrize(
    "arguments",
    [
        ["--clock-samples", "0"],
        ["--clock-samples", "65"],
        ["--clock-samples", "-1"],
        ["--clock-samples", "x"],
        ["--clock-samples"],
        ["--clock-samples", "2", "--clock-samples", "3"],
        ["--key", "binance_read"],
        ["--symbols", "BTCUSDT"],
        ["8"],
    ],
)
def test_ping_refuses_anything_else(arguments: list[str]) -> None:
    with pytest.raises(exchange.UsageError):
        exchange.parse_ping_arguments(arguments)


# --- ping -----------------------------------------------------------------------------------------


def test_ping_uses_the_public_adapter_only_and_makes_no_account_read() -> None:
    wiring = _wiring()
    result = run_ctl(["exchange", "ping"], wiring)
    assert result.code == EXIT_OK
    assert wiring.events == ["public_adapter"]
    assert "no key was loaded and nothing was signed" in result.stdout
    assert result.stderr == ""
    assert wiring.adapter.calls[0] == "connect"
    assert wiring.adapter.calls[-1] == "close"
    assert ACCOUNT_READS.isdisjoint(wiring.adapter.calls)


def test_ping_that_cannot_read_the_exchange_is_not_zero() -> None:
    wiring = _wiring()
    wiring.adapter.errors["exchange_info"] = ExchangeReadError(
        "exchange_info", classify_read_outcome(fault_phase="READ")
    )
    result = run_ctl(["exchange", "ping"], wiring)
    assert result.code == EXIT_UNVERIFIED
    assert "not read:" in result.stdout


def test_ping_with_an_adapter_that_cannot_be_built_is_exit_four_and_shows_the_type_only() -> None:
    wiring = _wiring()
    secret_text = canary("INTERNAL")
    wiring.adapter_error = RuntimeError(f"cannot build {secret_text}")
    result = run_ctl(["exchange", "ping"], wiring)
    assert result.code == EXIT_NOT_RUN
    assert "unexpected RuntimeError; no detail is shown" in result.stderr
    assert secret_text not in result.everything


def test_an_interrupt_is_exit_four_and_the_adapter_is_closed() -> None:
    wiring = _wiring()
    wiring.adapter.errors["exchange_info"] = KeyboardInterrupt()
    result = run_ctl(["exchange", "ping"], wiring)
    assert result.code == EXIT_NOT_RUN
    assert "interrupted" in result.stderr
    assert wiring.adapter.calls[-1] == "close"


def test_the_probe_count_reaches_the_wiring() -> None:
    wiring = _wiring()
    assert run_ctl(["exchange", "ping", "--clock-samples", "3"], wiring).code == EXIT_OK
    assert run_ctl(["exchange", "ping"], wiring).code == EXIT_OK
    assert wiring.clock_samples == [3, None]
