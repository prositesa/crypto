"""``exchange ping`` and ``exchange status``: arguments, exit codes, what is touched and when.

The wiring and the adapter are the synthetic ones of ``support``. The commands must never touch the
wiring on a usage error, must refuse to run (exit 4) when the key is not ready, must print nothing
secret, and must map every report to an exit code that is zero only when every check passed.
"""

import pytest

from tests.unit.ctl.support import (
    LABEL,
    LEVERAGE_CHECK,
    NO_READ_IN_PHASE_2,
    ScenarioAdapter,
    ScenarioWiring,
    clean_wiring,
    not_ready,
    run_ctl,
    sqlite_record,
    unknown_check_ids,
)
from tests.unit.exchange_core.support import (
    make_algo,
    make_order,
    make_position,
    restrictions_fields,
    symbol_config_fields,
)
from tests.unit.vault.support import canary
from trader.adapters.base.interface import COIN_M_METHODS, READ_METHODS
from trader.adapters.base.readonly import ReadOnlyAdapterView
from trader.admin.ctl import exchange
from trader.admin.ctl.exit_codes import (
    EXIT_CHECK_FAILED,
    EXIT_NOT_RUN,
    EXIT_OK,
    EXIT_UNVERIFIED,
    EXIT_USAGE,
)
from trader.admin.vault.commands import UsageError
from trader.admin.vault.errors import VaultUnavailableError
from trader.store.grade import SqliteGrade
from trader_domain.exchange_models import ApiRestrictions, SymbolConfig
from trader_domain.outcomes import ExchangeReadError, classify_read_outcome

STATUS = ["exchange", "status", "--symbols", "BTCUSDT,ETHUSDT"]


def _wiring() -> ScenarioWiring:
    return clean_wiring(canary("KEYID"))


# --- argument parsing ---------------------------------------------------------------------------


def test_the_defaults_are_the_documented_read_key_and_no_scope() -> None:
    parsed = exchange.parse_status_arguments([])
    assert parsed.label == "binance_read"
    assert parsed.options.symbols == ()
    assert parsed.options.max_leverage is None


def test_every_flag_can_be_given_with_a_space_or_an_equals_sign() -> None:
    spaced = exchange.parse_status_arguments(
        ["--key", "my_key", "--symbols", "btcusdt,ethusdt", "--max-leverage", "5"]
    )
    joined = exchange.parse_status_arguments(
        ["--key=my_key", "--symbols=btcusdt,ethusdt", "--max-leverage=5"]
    )
    assert spaced == joined
    assert spaced.label == "my_key"
    assert spaced.options.symbols == ("BTCUSDT", "ETHUSDT")
    assert spaced.options.max_leverage == 5


@pytest.mark.parametrize(
    "arguments",
    [
        ["--unknown", "x"],
        ["positional"],
        ["--key"],
        ["--key", "a_label", "--key", "b_label"],
        ["--key", "BAD LABEL"],
        ["--key", "x"],
        ["--symbols", ""],
        ["--symbols", "BTCUSDT,"],
        ["--symbols", "BTC USDT"],
        ["--symbols", "BTCUSDT,BTCUSDT"],
        ["--symbols", "bad-symbol"],
        ["--symbols", ",".join(f"SYM{n:02d}USDT" for n in range(65))],
        ["--max-leverage", "abc"],
        ["--max-leverage", "0"],
        ["--max-leverage", "-3"],
        ["--max-leverage", "1.5"],
        ["--max-leverage", "12345"],
    ],
)
def test_bad_arguments_are_a_usage_error(arguments: list[str]) -> None:
    with pytest.raises(UsageError):
        exchange.parse_status_arguments(arguments)


def test_a_usage_error_never_touches_the_wiring_and_never_echoes_the_argument() -> None:
    wiring = _wiring()
    typed = canary("CANARY")
    for argv in (
        ["exchange", "status", "--symbols", typed.replace("CANARY", "CANARY-")],
        ["exchange", "status", "--key", typed],
        ["exchange", "status", typed],
        ["exchange", "ping", typed],
        ["exchange", typed],
        ["exchange"],
    ):
        result = run_ctl(argv, wiring)
        assert result.code == EXIT_USAGE, argv
        assert typed not in result.everything
        assert typed.replace("CANARY", "CANARY-") not in result.everything
        assert "exchange status" in result.stderr
        assert result.stdout == ""
    assert wiring.events == []
    assert wiring.adapter.calls == []


# --- ping -----------------------------------------------------------------------------------------


def test_ping_uses_the_public_adapter_only_and_loads_no_key() -> None:
    wiring = _wiring()
    result = run_ctl(["exchange", "ping"], wiring)
    assert result.code == EXIT_OK
    assert wiring.events == ["public_adapter"]
    assert "no key was loaded and nothing was signed" in result.stdout
    assert result.stderr == ""
    assert wiring.adapter.calls[0] == "connect"
    assert wiring.adapter.calls[-1] == "close"


def test_ping_that_cannot_read_the_exchange_is_not_zero() -> None:
    wiring = _wiring()
    wiring.adapter.errors["exchange_info"] = ExchangeReadError(
        "exchange_info", classify_read_outcome(fault_phase="READ")
    )
    result = run_ctl(["exchange", "ping"], wiring)
    assert result.code == EXIT_UNVERIFIED
    assert "not read:" in result.stdout


# --- status: the flow ----------------------------------------------------------------------------


def test_status_checks_the_key_first_then_builds_the_adapter_then_grades_sqlite() -> None:
    wiring = _wiring()
    result = run_ctl(STATUS, wiring)
    assert result.code == EXIT_UNVERIFIED, result.stdout
    assert wiring.events == [f"read_key:{LABEL}", f"read_adapter:{LABEL}", "sqlite_grade"]
    assert result.stderr == ""
    assert "RESULT" in result.stdout


def test_status_reads_the_key_named_by_the_flag() -> None:
    wiring = _wiring()
    run_ctl([*STATUS, "--key", "other_key"], wiring)
    assert wiring.events[:2] == ["read_key:other_key", "read_adapter:other_key"]


def test_status_enters_only_methods_of_the_read_protocol() -> None:
    wiring = _wiring()
    run_ctl(STATUS, wiring)
    assert set(wiring.adapter.calls) <= set(READ_METHODS) | set(COIN_M_METHODS)
    assert "coin_m_holdings" in wiring.adapter.calls  # the COIN-M side is read, last


def test_status_wraps_the_adapter_in_the_read_only_view(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[object] = []

    class Spy(ReadOnlyAdapterView):
        def __init__(self, adapter: ScenarioAdapter) -> None:
            seen.append(adapter)
            super().__init__(adapter)

    monkeypatch.setattr("trader.admin.ctl.exchange.ReadOnlyAdapterView", Spy)
    wiring = _wiring()
    assert run_ctl(STATUS, wiring).code == EXIT_UNVERIFIED
    assert seen == [wiring.adapter]
    public = _wiring()
    run_ctl(["exchange", "ping"], public)
    assert seen[1:] == [public.adapter]


def test_the_api_key_id_is_registered_with_the_output_masker() -> None:
    wiring = _wiring()
    result = run_ctl(STATUS, wiring)
    assert result.context.masker.mask(wiring.api_key_id) == "***"
    assert wiring.api_key_id not in result.everything


# --- status: exit codes --------------------------------------------------------------------------


def test_a_clean_account_is_not_exit_zero_while_a_mandatory_check_cannot_be_made() -> None:
    """F2: BX-DC-13 also asks for the leverage cap.

    Nobody has configured a cap (RK-L09 is a Risk limit that does not exist yet), so that check is
    UNKNOWN and the command cannot say PASSED (apiTradingStatus and the COIN-M side are read and
    judged, so they pass here). A wrapper that tests only the exit code is therefore safe: it
    gets 3, not 0, however clean the account is.
    """
    result = run_ctl(STATUS, _wiring())
    assert result.code == EXIT_UNVERIFIED
    assert unknown_check_ids(result.stdout) == NO_READ_IN_PHASE_2 | {LEVERAGE_CHECK}
    assert "[FAIL]" not in result.stdout
    assert "PASSED" not in result.stdout
    assert "[PASS]    BX-DC-13.coinm_flat" in result.stdout
    assert "NOT VERIFIED: nothing failed, but 1 of 16 checks" in result.stdout


def test_with_a_leverage_cap_nothing_is_unknown_on_a_clean_account() -> None:
    """Every mandatory check can be made now: a cap, the COIN-M side and the lock are all read."""
    result = run_ctl([*STATUS, "--max-leverage", "3"], _wiring())
    assert result.code == EXIT_OK
    assert unknown_check_ids(result.stdout) == NO_READ_IN_PHASE_2 == frozenset()
    assert "[FAIL]" not in result.stdout


def test_hedge_mode_is_a_failure() -> None:
    from tests.unit.exchange_core.support import account_config_fields  # noqa: PLC0415
    from trader_domain.exchange_models import AccountConfig  # noqa: PLC0415

    wiring = _wiring()
    wiring.adapter.config = AccountConfig(**account_config_fields(dual_side_position=True))
    result = run_ctl(STATUS, wiring)
    assert result.code == EXIT_CHECK_FAILED
    assert "[FAIL]" in result.stdout
    assert "hedge mode" in result.stdout


def test_a_position_on_a_traded_symbol_is_a_failure() -> None:
    wiring = _wiring()
    wiring.adapter.position_rows = (make_position(symbol="BTCUSDT"),)
    assert run_ctl(STATUS, wiring).code == EXIT_CHECK_FAILED


def test_an_algo_order_alone_is_a_failure() -> None:
    wiring = _wiring()
    wiring.adapter.algo_orders = (make_algo(symbol="ETHUSDT"),)
    result = run_ctl(STATUS, wiring)
    assert result.code == EXIT_CHECK_FAILED
    assert "normal 0 algo 1" in result.stdout


def test_a_normal_order_alone_is_a_failure() -> None:
    wiring = _wiring()
    wiring.adapter.normal_orders = (make_order(symbol="ETHUSDT"),)
    assert run_ctl(STATUS, wiring).code == EXIT_CHECK_FAILED


def test_a_crossed_symbol_is_information_and_not_a_failure() -> None:
    """The margin type is the program's to set (Phase 5): CROSSED alone no longer gives exit 1."""
    wiring = _wiring()
    wiring.adapter.symbol_rows = (SymbolConfig(**symbol_config_fields(margin_type="CROSSED")),)
    result = run_ctl(["exchange", "status", "--symbols", "BTCUSDT"], wiring)
    assert result.code == EXIT_UNVERIFIED  # the unreadable mandatory checks, not the margin type
    assert "[FAIL]" not in result.stdout
    assert "[PASS]    BX-DC-13.margin_type" in result.stdout
    assert "BX-DC-13.margin_type" not in unknown_check_ids(result.stdout)


def test_a_withdrawal_permission_is_a_failure() -> None:
    wiring = _wiring()
    wiring.adapter.restrictions = ApiRestrictions(
        **restrictions_fields(enable_withdrawals=True, enable_futures=False)
    )
    result = run_ctl(STATUS, wiring)
    assert result.code == EXIT_CHECK_FAILED
    assert "enableWithdrawals" in result.stdout


def test_a_flag_the_exchange_did_not_send_is_unknown_and_not_zero() -> None:
    wiring = _wiring()
    wiring.adapter.restrictions = ApiRestrictions(
        **restrictions_fields(permits_universal_transfer=None, enable_futures=False)
    )
    result = run_ctl(STATUS, wiring)
    assert result.code == EXIT_UNVERIFIED
    assert "BX-DC-14.no_withdrawal_or_transfer" in unknown_check_ids(result.stdout)


def test_a_read_key_with_the_futures_permission_fails_the_status_and_says_how_to_fix_it() -> None:
    """SAFE-05, F4: a read key that can trade futures is not 'PASSED with exit 0 and a WARN'."""
    wiring = _wiring()
    wiring.adapter.restrictions = ApiRestrictions(**restrictions_fields(enable_futures=True))
    result = run_ctl(STATUS, wiring)
    assert result.code == EXIT_CHECK_FAILED
    assert "[FAIL]    BX-DC-14.futures_permission" in result.stdout
    assert "observed: ON: enableFutures" in result.stdout
    assert "Remove 'Enable Futures'" in " ".join(result.stdout.split())
    assert "FAILED: 1 of 16 checks failed" in result.stdout
    assert "PASSED" not in result.stdout


def test_a_futures_flag_the_exchange_did_not_send_is_unknown_never_off() -> None:
    wiring = _wiring()
    wiring.adapter.restrictions = ApiRestrictions(**restrictions_fields(enable_futures=None))
    result = run_ctl(STATUS, wiring)
    assert result.code == EXIT_UNVERIFIED
    assert "BX-DC-14.futures_permission" in unknown_check_ids(result.stdout)


def test_no_symbol_in_scope_is_unknown_and_not_zero() -> None:
    result = run_ctl(["exchange", "status"], _wiring())
    assert result.code == EXIT_UNVERIFIED
    assert "no symbol in scope" in result.stdout
    assert "--symbols" in result.stdout


def test_a_refused_signature_stops_the_run_and_is_reported_as_the_probe_answer() -> None:
    wiring = _wiring()
    wiring.adapter.errors["account_config"] = ExchangeReadError(
        "account_config", classify_read_outcome(http_status=401, exchange_code=-2015)
    )
    result = run_ctl(STATUS, wiring)
    assert result.code == EXIT_UNVERIFIED
    assert wiring.adapter.calls == ["connect", "server_time_offset", "account_config", "close"]
    assert "BX-PROBE-14 [NOT_ACCEPTED]" in result.stdout
    assert "code -2015" in result.stdout


def test_the_leverage_cap_is_judged_only_when_given() -> None:
    unjudged = run_ctl(STATUS, _wiring())
    assert LEVERAGE_CHECK in unknown_check_ids(unjudged.stdout)
    assert "Pass --max-leverage N" in " ".join(unjudged.stdout.split())
    over = run_ctl([*STATUS, "--max-leverage", "2"], _wiring())
    assert over.code == EXIT_CHECK_FAILED
    assert "[FAIL]    BX-DC-13.leverage_cap" in over.stdout
    within = run_ctl([*STATUS, "--max-leverage", "3"], _wiring())
    assert within.code == EXIT_OK  # a cap, the lock and the COIN-M side were all read
    assert "[PASS]    BX-DC-13.leverage_cap" in within.stdout
    assert LEVERAGE_CHECK not in unknown_check_ids(within.stdout)


@pytest.mark.parametrize(
    ("grade", "code", "tag"),
    [
        (SqliteGrade.PASS, EXIT_UNVERIFIED, "[PASS]   "),
        (SqliteGrade.WARN, EXIT_UNVERIFIED, "[WARN]   "),
        (SqliteGrade.BLOCKER, EXIT_CHECK_FAILED, "[FAIL]   "),
    ],
)
def test_the_sqlite_grade_decides_its_check(grade: SqliteGrade, code: int, tag: str) -> None:
    wiring = _wiring()
    wiring.grade = sqlite_record(grade)
    result = run_ctl(STATUS, wiring)
    assert result.code == code
    assert f"{tag} DP-HC01" in result.stdout


def test_a_grade_that_cannot_be_computed_is_unknown_and_not_zero() -> None:
    wiring = _wiring()
    wiring.grade = OSError("path C:/Users/someone")
    result = run_ctl(STATUS, wiring)
    assert result.code == EXIT_UNVERIFIED
    assert "OSError" in result.stdout
    assert "someone" not in result.stdout


# --- status: the command could not run (exit 4) --------------------------------------------------


def test_a_key_that_is_not_ready_stops_before_any_adapter_is_built() -> None:
    wiring = _wiring()
    wiring.key_error = not_ready(
        "no key pair labelled binance_read; run: key generate binance_read"
    )
    result = run_ctl(STATUS, wiring)
    assert result.code == EXIT_NOT_RUN
    assert result.stdout == ""
    assert "error: no key pair labelled binance_read" in result.stderr
    assert wiring.events == [f"read_key:{LABEL}"]
    assert wiring.adapter.calls == []


def test_an_unavailable_vault_is_exit_four_with_its_own_safe_message() -> None:
    wiring = _wiring()
    wiring.key_error = VaultUnavailableError("read failed with Windows error 5")
    result = run_ctl(STATUS, wiring)
    assert result.code == EXIT_NOT_RUN
    assert "Windows error 5" in result.stderr


def test_an_adapter_that_cannot_be_built_is_exit_four_and_shows_the_type_only() -> None:
    wiring = _wiring()
    secret_text = canary("INTERNAL")
    wiring.adapter_error = RuntimeError(f"cannot build {secret_text}")
    result = run_ctl(STATUS, wiring)
    assert result.code == EXIT_NOT_RUN
    assert "unexpected RuntimeError; no detail is shown" in result.stderr
    assert secret_text not in result.everything


def test_ping_with_an_adapter_that_cannot_be_built_is_exit_four() -> None:
    wiring = _wiring()
    wiring.adapter_error = RuntimeError("x")
    assert run_ctl(["exchange", "ping"], wiring).code == EXIT_NOT_RUN


def test_an_interrupt_is_exit_four_and_the_adapter_is_closed() -> None:
    wiring = _wiring()
    wiring.adapter.errors["balances"] = KeyboardInterrupt()
    result = run_ctl(STATUS, wiring)
    assert result.code == EXIT_NOT_RUN
    assert "interrupted" in result.stderr
    assert wiring.adapter.calls[-1] == "close"


# --- status: who may run it (SAFE-01) ------------------------------------------------------------


def test_status_refuses_without_an_interactive_console_before_it_touches_anything() -> None:
    wiring = _wiring()
    result = run_ctl(STATUS, wiring, interactive=False)
    assert result.code == EXIT_NOT_RUN
    assert result.stdout == ""
    assert "interactive console" in result.stderr
    assert "signs requests with your key" in result.stderr
    assert wiring.events == [], "the key record was looked at before the console was asked"
    assert wiring.adapter.calls == []
    assert result.console.interactive_checks == [exchange.STATUS_ACTION]


def test_status_asks_the_console_exactly_once_and_then_runs() -> None:
    result = run_ctl(STATUS, _wiring())
    assert result.code == EXIT_UNVERIFIED
    assert result.console.interactive_checks == [exchange.STATUS_ACTION]


def test_the_refusal_does_not_echo_the_label_or_the_key_id() -> None:
    wiring = _wiring()
    result = run_ctl([*STATUS, "--key", "other_key"], wiring, interactive=False)
    assert result.code == EXIT_NOT_RUN
    assert wiring.api_key_id not in result.everything
    assert "other_key" not in result.everything


def test_ping_needs_no_console_because_it_sends_no_key_and_signs_nothing() -> None:
    wiring = _wiring()
    result = run_ctl(["exchange", "ping"], wiring, interactive=False)
    assert result.code == EXIT_OK
    assert result.console.interactive_checks == []
    assert wiring.events == ["public_adapter"]


# --- ping: the clock probe count -----------------------------------------------------------------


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
    with pytest.raises(UsageError):
        exchange.parse_ping_arguments(arguments)


def test_the_probe_count_reaches_the_wiring() -> None:
    wiring = _wiring()
    assert run_ctl(["exchange", "ping", "--clock-samples", "3"], wiring).code == EXIT_OK
    assert run_ctl(["exchange", "ping"], wiring).code == EXIT_OK
    assert wiring.clock_samples == [3, None]


def test_status_does_not_take_the_probe_count() -> None:
    wiring = _wiring()
    assert run_ctl([*STATUS, "--clock-samples", "3"], wiring).code == EXIT_USAGE
    assert wiring.events == []
