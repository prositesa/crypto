"""``exchange ping`` and ``exchange status``: arguments, exit codes, what is touched and when.

The wiring and the adapter are the synthetic ones of ``support``. The commands must never touch the
wiring on a usage error, must refuse to run (exit 4) when the key is not ready, must print nothing
secret, and must map every report to an exit code that is zero only when every check passed.
"""

from decimal import Decimal
from typing import cast

import pytest
from pydantic import ValidationError

from tests.unit.ctl.support import (
    LABEL,
    LEVERAGE_CHECK,
    NO_READ_IN_PHASE_2,
    CtlResult,
    ScenarioAdapter,
    ScenarioWiring,
    clean_facts,
    clean_wiring,
    not_ready,
    run_ctl,
    sqlite_record,
    unknown_check_ids,
)
from tests.unit.exchange_core.support import (
    AS_OF_NS,
    make_algo,
    make_instrument,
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
from trader.admin.ctl.real_wiring import RegistryDefaults
from trader.admin.vault.commands import UsageError
from trader.admin.vault.errors import VaultUnavailableError
from trader.config.registry import Key
from trader.store.grade import SqliteGrade
from trader.sys.preflight import CheckStatus, StatusOptions
from trader.sys.preflight.checks import LeverageCaps
from trader.sys.preflight.report import (
    ConfiguredStatusOptions,
    evaluate_exchange_status,
    leverage_caps_in_force,
)
from trader_domain.clock import SystemClock
from trader_domain.contract_family import ContractFamily
from trader_domain.exchange_models import ApiRestrictions, ExchangeInfo, SymbolConfig
from trader_domain.guard_wire import CeilingKey, CeilingView, LiquidityLimits, MarginMode
from trader_domain.key_model import ExchangeKeyModel
from trader_domain.outcomes import ExchangeReadError, classify_read_outcome
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_ports import GuardUnavailable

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
    assert result.code == EXIT_OK, result.stdout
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
    assert run_ctl(STATUS, wiring).code == EXIT_OK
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


def test_a_clean_account_is_exit_zero_because_every_mandatory_check_is_judged() -> None:
    """F2: BX-DC-13 also asks for the leverage cap; R13 takes it from the limit set.

    With the caps of the limit set the leverage is judged without a flag (apiTradingStatus and
    the COIN-M side are read and judged too), so a clean account passes. A wrapper that tests only
    the exit code still gets 0 only when no check is UNKNOWN or FAIL: one open position above its
    cap gives 1 (``test_without_the_flag_the_caps_come_from_the_limit_set``).
    """
    result = run_ctl(STATUS, _wiring())
    assert result.code == EXIT_OK
    assert unknown_check_ids(result.stdout) == NO_READ_IN_PHASE_2 == frozenset()
    assert "[FAIL]" not in result.stdout
    assert "[PASS]    BX-DC-13.leverage_cap" in result.stdout
    assert "[PASS]    BX-DC-13.coinm_flat" in result.stdout
    assert "NOT VERIFIED: nothing failed" not in result.stdout


def test_with_a_leverage_cap_nothing_is_unknown_on_a_clean_account() -> None:
    """Every mandatory check can be made: a cap, the COIN-M side and the lock are all read."""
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
    assert result.code == EXIT_OK  # every mandatory check is judged; the margin type passes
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


# --- status: the leverage cap (BX-DC-13; P4 R13, decision D11) -----------------------------------


def _flat(text: str) -> str:
    return " ".join(text.split())


def _holding(symbol: str, leverage: int, *, contract_type: str = "PERPETUAL") -> ScenarioWiring:
    """A wiring whose account holds one open position on ``symbol`` at ``leverage``."""
    wiring = _wiring()
    wiring.adapter.position_rows = (make_position(symbol=symbol),)
    wiring.adapter.symbol_rows = (
        SymbolConfig(**symbol_config_fields(symbol=symbol, leverage=leverage)),
    )
    wiring.adapter.info = ExchangeInfo(
        symbols=(make_instrument(symbol=symbol, pair=symbol, contract_type=contract_type),),
        as_of_utc_ns=AS_OF_NS,
    )
    return wiring


def _leverage_line(result: CtlResult) -> str:
    """The verdict line of the leverage check, without its indent."""
    return next(line.strip() for line in result.stdout.splitlines() if LEVERAGE_CHECK in line)


def _leverage_text(result: CtlResult) -> str:
    """Every printed line of the leverage check, up to the next check's verdict line."""
    lines = result.stdout.splitlines()
    start = next(index for index, line in enumerate(lines) if LEVERAGE_CHECK in line)
    end = next(
        (i for i in range(start + 1, len(lines)) if lines[i].strip().startswith("[")), len(lines)
    )
    return _flat("\n".join(lines[start:end]))


def test_without_the_flag_the_caps_come_from_the_limit_set() -> None:
    """Crypto perpetuals have 5x (risk.limits.family.crypto_perpetual.max_leverage)."""
    over = run_ctl(["exchange", "status", "--symbols", "BTCUSDT"], _holding("BTCUSDT", 6))
    assert over.code == EXIT_CHECK_FAILED
    assert _leverage_line(over).startswith("[FAIL]")
    text = _leverage_text(over)
    assert "open above the cap: BTCUSDT 6x (cap 5x)" in text
    assert f"({exchange.LIMIT_SET_SOURCE}): CRYPTO_PERPETUAL 5x" in text
    assert "Binance app" not in text
    assert "Lower the leverage" not in over.stdout
    at_cap = run_ctl(["exchange", "status", "--symbols", "BTCUSDT"], _holding("BTCUSDT", 5))
    assert _leverage_line(at_cap).startswith("[PASS]")
    assert "open within the cap: BTCUSDT 5x (cap 5x)" in _leverage_text(at_cap)


def test_the_family_cap_of_the_limit_set_binds_an_open_position() -> None:
    """TradFi perpetuals have 3x: 4x is within the crypto cap and above the TradFi one."""
    args = ["exchange", "status", "--symbols", "TSLAUSDT"]
    tradfi = run_ctl(args, _holding("TSLAUSDT", 4, contract_type="TRADIFI_PERPETUAL"))
    assert _leverage_line(tradfi).startswith("[FAIL]")
    assert "open above the cap: TSLAUSDT 4x (cap 3x)" in _leverage_text(tradfi)
    crypto = run_ctl(args, _holding("TSLAUSDT", 4))
    assert _leverage_line(crypto).startswith("[PASS]")
    assert "open within the cap: TSLAUSDT 4x (cap 5x)" in _leverage_text(crypto)


def test_a_flat_symbol_is_information_and_never_fails_the_command() -> None:
    wiring = _wiring()
    wiring.adapter.symbol_rows = (
        SymbolConfig(**symbol_config_fields(symbol="BTCUSDT", leverage=125)),
        SymbolConfig(**symbol_config_fields(symbol="ETHUSDT", leverage=20)),
    )
    result = run_ctl(STATUS, wiring)
    assert result.code == EXIT_OK
    assert _leverage_line(result).startswith("[PASS]")
    text = _leverage_text(result)
    assert "no open position; flat (information): BTCUSDT 125x, ETHUSDT 20x" in text
    assert "Binance app" not in text


def test_a_position_row_with_no_quantity_never_fails_the_command() -> None:
    """Binance answers positionRisk with a zero row for a symbol that has only an order."""
    wiring = _holding("BTCUSDT", 125)
    wiring.adapter.position_rows = (make_position(symbol="BTCUSDT", position_amount="0"),)
    result = run_ctl(["exchange", "status", "--symbols", "BTCUSDT"], wiring)
    assert result.code == EXIT_OK, result.stdout
    assert _leverage_line(result).startswith("[PASS]")
    assert "no open position; flat (information): BTCUSDT 125x" in _leverage_text(result)


def test_the_flag_still_wins_over_the_limit_set() -> None:
    looser = run_ctl(
        ["exchange", "status", "--symbols", "BTCUSDT", "--max-leverage", "10"],
        _holding("BTCUSDT", 6),
    )
    assert _leverage_line(looser).startswith("[PASS]")
    assert "open within the cap: BTCUSDT 6x (cap 10x)" in _leverage_text(looser)
    tighter = run_ctl(
        ["exchange", "status", "--symbols", "BTCUSDT", "--max-leverage", "2"],
        _holding("BTCUSDT", 3),
    )
    assert _leverage_line(tighter).startswith("[FAIL]")
    text = _leverage_text(tighter)
    assert "open above the cap: BTCUSDT 3x (cap 2x)" in text
    assert exchange.LIMIT_SET_SOURCE not in text


def test_the_limit_set_is_read_only_when_the_flag_is_absent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def refused(*_config: object) -> LeverageCaps:
        raise RuntimeError("the limit set was read")

    monkeypatch.setattr(exchange, "effective_leverage_caps", refused)
    assert run_ctl([*STATUS, "--max-leverage", "3"], _wiring()).code == EXIT_OK
    without = run_ctl(STATUS, _wiring())
    assert without.code == EXIT_NOT_RUN
    assert "unexpected RuntimeError" in without.stderr


class _Values:
    """A configuration with some keys changed; every other key at its registry default."""

    def __init__(self, **changed: int) -> None:
        self.changed = {name.replace("__", "."): value for name, value in changed.items()}

    def get[T](self, key: Key[T]) -> T:
        if key.name in self.changed:
            return cast("T", self.changed[key.name])
        return RegistryDefaults().get(key)


def test_the_caps_of_the_limit_set_are_the_registry_leverage_keys() -> None:
    caps = exchange.effective_leverage_caps()
    assert caps.source == exchange.LIMIT_SET_SOURCE
    assert caps.global_cap == 5
    assert dict(caps.family_caps) == {
        ContractFamily.CRYPTO_PERPETUAL: 5,
        ContractFamily.QUARTERLY_DELIVERY: 5,
        ContractFamily.TRADIFI_PERPETUAL: 3,
        ContractFamily.COIN_M_PERPETUAL: 3,
        ContractFamily.COIN_M_DELIVERY: 3,
    }


def test_each_family_key_and_the_global_key_reach_the_caps() -> None:
    tradfi = "risk__limits__family__tradifi_perpetual__max_leverage"
    caps = exchange.effective_leverage_caps(_Values(**{tradfi: 2}))
    assert caps.bounds(ContractFamily.TRADIFI_PERPETUAL) == (2, 2)
    assert caps.bounds(ContractFamily.CRYPTO_PERPETUAL) == (5, 5)
    tighter = exchange.effective_leverage_caps(_Values(risk__limits__max_leverage=4))
    assert tighter.global_cap == 4
    assert tighter.bounds(ContractFamily.CRYPTO_PERPETUAL) == (4, 4)  # min(family, global)


def test_his_leverage_ceiling_bounds_every_cap_and_never_raises_one() -> None:
    """Decision D11: effective = min(family max_leverage, LEVERAGE ceiling)."""
    crypto = "risk__limits__family__crypto_perpetual__max_leverage"
    loose = exchange.effective_leverage_caps(
        _Values(risk__limits__max_leverage=100, **{crypto: 80})
    )
    assert loose.global_cap == exchange.OFFLINE_CEILING_LEVERAGE == 50
    assert loose.bounds(ContractFamily.CRYPTO_PERPETUAL) == (50, 50)
    assert loose.bounds(ContractFamily.TRADIFI_PERPETUAL) == (3, 3)  # below the ceiling: kept
    assert "CRYPTO_PERPETUAL 50x" in loose.text()  # the cap in force is printed, not the key
    assert "80x" not in loose.text()


def _view(leverage: object, *, version: int = 7) -> CeilingView:
    """His ceilings as the mirror of his safe box holds them, LEVERAGE ``leverage`` (SYNTHETIC)."""
    values: dict[CeilingKey, Decimal | MarginMode] = {key: Decimal(1) for key in CeilingKey}
    values[CeilingKey.MARGIN_MODE] = MarginMode.ISOLATED
    values[CeilingKey.LEVERAGE] = cast("Decimal", leverage)
    return CeilingView(
        values=values,
        liquidity=LiquidityLimits(
            min_quote_volume_24h=Decimal(1),
            max_notional_share_of_volume_24h=Decimal("0.01"),
            new_listing_cooldown_hours=1,
            max_spread_bps={},
        ),
        max_slippage_bps={},
        allowed_families=(ContractFamily.CRYPTO_PERPETUAL,),
        gap_budget_on=True,
        f_v={},
        slippage_allowance=Decimal("0.002"),
        m_min=Decimal("0.005"),
        band_tol_bps=Decimal(5),
        version=version,
        sha256="a" * 64,
        as_of_ns=AS_OF_NS,
    )


class _Mirror:
    """A ``CeilingSource`` with one answer: a view to return or an exception to raise."""

    def __init__(self, answer: object) -> None:
        self.answer = answer
        self.reads = 0

    def ceilings(self) -> CeilingView:
        self.reads += 1
        if isinstance(self.answer, Exception):
            raise self.answer
        return cast("CeilingView", self.answer)


def test_his_mirrored_leverage_ceiling_bounds_the_caps_and_never_raises_one() -> None:
    """P4 line 1784: the leverage ceiling value comes from the mirror of his safe box (D11)."""
    tight = exchange.mirrored_leverage_caps(_Mirror(_view(Decimal(3))))
    assert tight is not None
    assert tight.source == "the limit set, safe-box ceiling version 7"
    assert tight.global_cap == 3
    assert tight.bounds(ContractFamily.CRYPTO_PERPETUAL) == (3, 3)
    assert tight.bounds(ContractFamily.TRADIFI_PERPETUAL) == (3, 3)
    loose = exchange.mirrored_leverage_caps(_Mirror(_view(Decimal(125), version=9)))
    assert loose is not None
    assert loose.source == "the limit set, safe-box ceiling version 9"
    assert (loose.global_cap, dict(loose.family_caps)) == (
        exchange.effective_leverage_caps().global_cap,
        dict(exchange.effective_leverage_caps().family_caps),
    )
    tradfi = "risk__limits__family__tradifi_perpetual__max_leverage"
    configured = exchange.mirrored_leverage_caps(_Mirror(_view(Decimal(4))), _Values(**{tradfi: 2}))
    assert configured is not None
    assert configured.bounds(ContractFamily.TRADIFI_PERPETUAL) == (2, 2)
    assert configured.bounds(ContractFamily.CRYPTO_PERPETUAL) == (4, 4)


@pytest.mark.parametrize(
    "answer",
    [
        GuardUnavailable("the mirror has no view"),
        "not a view",
        _view(Decimal("2.5")),
        _view(Decimal(0)),
        _view(Decimal("Infinity")),
        _view(Decimal("NaN")),
        _view(3),
    ],
    ids=["unavailable", "not-a-view", "fraction", "zero", "infinite", "nan", "not-a-decimal"],
)
def test_a_mirror_that_cannot_be_read_gives_no_caps_never_the_offline_copy(answer: object) -> None:
    """M1: the offline copy never stands in for his mirror on the real account; UNKNOWN instead."""
    mirror = _Mirror(answer)
    assert exchange.mirrored_leverage_caps(mirror) is None
    assert mirror.reads == 1


def test_the_offline_ceiling_leverage_is_that_of_the_offline_ceiling_view() -> None:
    """The pinned copy equals the LEVERAGE of the profile ``trader.risk.paper_guard`` builds."""
    from tests.unit.risk.test_paper_config_source import _risk_selection  # noqa: PLC0415
    from trader.risk import paper_guard  # noqa: PLC0415

    profile = paper_guard._build_initial_profile(_risk_selection(), RiskBook.PAPER, SystemClock())
    leverage = profile.ceilings.values[CeilingKey.LEVERAGE]
    assert leverage == Decimal(exchange.OFFLINE_CEILING_LEVERAGE)


def test_the_report_judges_an_open_position_against_his_mirrored_ceiling() -> None:
    """4x on a crypto perpetual is within the offline 5x and above his mirrored 3x."""
    facts = clean_facts(
        positions=(make_position(symbol="BTCUSDT"),),
        symbol_configs=(SymbolConfig(**symbol_config_fields(symbol="BTCUSDT", leverage=4)),),
        margin_scope=("BTCUSDT",),
        exchange_info=ExchangeInfo(
            symbols=(make_instrument(symbol="BTCUSDT", pair="BTCUSDT", contract_type="PERPETUAL"),),
            as_of_utc_ns=AS_OF_NS,
        ),
    )

    def judged(caps: LeverageCaps) -> CheckStatus:
        options = ConfiguredStatusOptions(symbols=("BTCUSDT",), leverage_caps=caps)
        report = evaluate_exchange_status(
            facts, options, sqlite_record(), None, AS_OF_NS, ExchangeKeyModel.SEPARATE_READ_TRADE
        )
        return next(c.status for c in report.checks if c.check_id == LEVERAGE_CHECK)

    mirrored = exchange.mirrored_leverage_caps(_Mirror(_view(Decimal(3))))
    assert mirrored is not None
    assert judged(exchange.effective_leverage_caps()) is CheckStatus.PASS
    assert judged(mirrored) is CheckStatus.FAIL


def test_the_report_takes_the_flag_first_then_the_limit_set_then_nothing() -> None:
    caps = exchange.effective_leverage_caps()
    facts = clean_facts(
        positions=(make_position(symbol="BTCUSDT"),),
        symbol_configs=(SymbolConfig(**symbol_config_fields(symbol="BTCUSDT", leverage=8)),),
        margin_scope=("BTCUSDT",),
    )

    def judged(options: StatusOptions) -> CheckStatus:
        report = evaluate_exchange_status(
            facts, options, sqlite_record(), None, AS_OF_NS, ExchangeKeyModel.SEPARATE_READ_TRADE
        )
        return next(c.status for c in report.checks if c.check_id == LEVERAGE_CHECK)

    flagged = ConfiguredStatusOptions(symbols=("BTCUSDT",), max_leverage=10, leverage_caps=caps)
    assert judged(flagged) is CheckStatus.PASS  # the flag wins over the limit set's 5x
    assert judged(ConfiguredStatusOptions(symbols=("BTCUSDT",), leverage_caps=caps)) is (
        CheckStatus.FAIL
    )
    assert judged(StatusOptions(symbols=("BTCUSDT",))) is CheckStatus.UNKNOWN
    assert leverage_caps_in_force(flagged) == LeverageCaps.flag(10)
    with pytest.raises(ValidationError):
        ConfiguredStatusOptions(symbols=("BTCUSDT",))  # type: ignore[call-arg]


@pytest.mark.parametrize(
    ("grade", "code", "tag"),
    [
        (SqliteGrade.PASS, EXIT_OK, "[PASS]   "),
        (SqliteGrade.WARN, EXIT_OK, "[WARN]   "),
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
    assert result.code == EXIT_OK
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
