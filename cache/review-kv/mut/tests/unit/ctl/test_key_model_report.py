"""The status report, its exit code and the ctl output under each key model.

Rules under test (answer "Key model 2026-10-10"):

* Under a single-key model the report carries ``BX-DC-14.key_model``, a WARN, always; under
  SEPARATE_READ_TRADE the check is absent and the report is the committed one.
* Nothing silences the WARN: no fact, no option, no SQLite grade, no command-line flag.
* A WARN does not change the exit code: 0 only when every check passed, 1 on any FAIL, 3 on any
  UNKNOWN.
"""

import asyncio
import itertools
from collections.abc import Mapping

import pytest
from pydantic import ValidationError

from tests.unit.ctl.support import (
    ScenarioAdapter,
    ScenarioWiring,
    clean_facts,
    clean_wiring,
    new_clock,
    run_ctl,
    sqlite_record,
    unknown_check_ids,
)
from tests.unit.exchange_core.support import make_position, restrictions_fields
from tests.unit.vault.support import STEP_1B_NS, canary
from trader.admin.ctl import exchange, render
from trader.admin.ctl.exit_codes import (
    EXIT_CHECK_FAILED,
    EXIT_OK,
    EXIT_UNVERIFIED,
    exit_code_for,
)
from trader.admin.vault.commands import UsageError
from trader.store.grade import SqliteGrade
from trader.sys.preflight import StatusOptions, run_exchange_status
from trader.sys.preflight.model import CheckResult, CheckStatus, PreflightReport
from trader.sys.preflight.report import (
    SUBJECT_STATUS,
    SUBJECT_STATUS_SINGLE_KEY,
    evaluate_exchange_status,
)
from trader_domain.exchange_models import ApiRestrictions
from trader_domain.key_model import ExchangeKeyModel

SEPARATE = ExchangeKeyModel.SEPARATE_READ_TRADE
FUTURES_ONLY = ExchangeKeyModel.SINGLE_KEY_FUTURES
FULL = ExchangeKeyModel.SINGLE_KEY_FULL_TRADING
SINGLE_KEY_MODELS = (FUTURES_ONLY, FULL)
MODEL_CHECK = "BX-DC-14.key_model"
STATUS = ["exchange", "status", "--symbols", "BTCUSDT,ETHUSDT"]
API_KEY_ID = canary("KEYID")

COMMITTED_IDS = [
    "DP-HC05",
    "BX-DC-13.position_mode",
    "BX-DC-13.asset_mode",
    "BX-DC-13.can_trade",
    "BX-DC-13.api_trading_status",
    "BX-DC-13.margin_type",
    "BX-DC-13.leverage_cap",
    "RK-07.auto_add_margin",
    "BX-DC-13.foreign_state",
    "BX-DC-13.coinm_flat",
    "BX-DC-14.no_withdrawal_or_transfer",
    "BX-DC-14.trading_scope",
    "BX-DC-14.futures_permission",
    "DP-HC01",
]
"""The checks of the committed report (HEAD dd489ad), in order."""
UNREADABLE = {"BX-DC-13.coinm_flat", "BX-DC-13.api_trading_status", "BX-DC-13.leverage_cap"}
"""UNKNOWN in every Phase 2 report with no ``--max-leverage``: no read exists for them."""

USERS_KEY = {
    "enable_reading": True,
    "enable_futures": True,
    "enable_spot_and_margin_trading": True,
    "enable_margin": True,
    "permits_universal_transfer": True,
    "enable_withdrawals": False,
    "enable_internal_transfer": False,
    "enable_portfolio_margin_trading": False,
}
"""The key of the first real run (2026-10-10)."""


def _restrictions(**flags: bool | None) -> ApiRestrictions:
    return ApiRestrictions(**restrictions_fields(**{**USERS_KEY, **flags}))


def _report_of(
    model: ExchangeKeyModel,
    facts: Mapping[str, object],
    options: StatusOptions,
    grade: SqliteGrade,
) -> PreflightReport:
    return evaluate_exchange_status(
        clean_facts(**facts), options, sqlite_record(grade), None, STEP_1B_NS, model
    )


def _report(model: ExchangeKeyModel, **facts: object) -> PreflightReport:
    return _report_of(model, facts, StatusOptions(), SqliteGrade.PASS)


def _statuses(report: PreflightReport) -> dict[str, CheckStatus]:
    return {check.check_id: check.status for check in report.checks}


def _every_unknown_made_pass(report: PreflightReport) -> PreflightReport:
    """The report as it would be once the Phase 2 gaps are read: isolates the WARN from the rest."""
    fixed: tuple[CheckResult, ...] = tuple(
        check.model_copy(update={"status": CheckStatus.PASS, "detail": ""})
        if check.status is CheckStatus.UNKNOWN
        else check
        for check in report.checks
    )
    return PreflightReport(
        subject=report.subject,
        created_utc_ns=report.created_utc_ns,
        checks=fixed,
        not_verified=report.not_verified,
        probes=report.probes,
    )


# --- the checks of the report, per model ---------------------------------------------------------


def test_the_separate_report_is_the_committed_one() -> None:
    report = _report(SEPARATE)
    assert [check.check_id for check in report.checks] == COMMITTED_IDS
    assert report.subject == SUBJECT_STATUS == "Binance USD-M read-key status (BX-DC-13, BX-DC-14)"
    assert MODEL_CHECK not in {check.check_id for check in report.checks}


@pytest.mark.parametrize("model", SINGLE_KEY_MODELS, ids=lambda model: model.value)
def test_a_single_key_report_adds_the_key_model_check_after_the_futures_check(
    model: ExchangeKeyModel,
) -> None:
    report = _report(model)
    expected = [*COMMITTED_IDS[:-1], MODEL_CHECK, COMMITTED_IDS[-1]]
    assert [check.check_id for check in report.checks] == expected
    assert report.subject == SUBJECT_STATUS_SINGLE_KEY
    assert report.subject == "Binance USD-M single-key status (BX-DC-13, BX-DC-14)"
    assert _statuses(report)[MODEL_CHECK] is CheckStatus.WARN


def test_a_clean_report_under_the_original_design_is_all_pass_but_the_unreadable_checks() -> None:
    report = _report(SEPARATE, restrictions=_restrictions(**dict.fromkeys(USERS_KEY, False)))
    assert {c.check_id for c in report.unknown} == UNREADABLE
    assert not report.failed
    assert not report.with_status(CheckStatus.WARN)


def test_the_users_key_under_the_full_model_has_no_fail_and_four_warns() -> None:
    report = _report(FULL, restrictions=_restrictions())
    assert not report.failed
    assert {c.check_id for c in report.with_status(CheckStatus.WARN)} == {
        "BX-DC-14.no_withdrawal_or_transfer",
        "BX-DC-14.trading_scope",
        "BX-DC-14.futures_permission",
        MODEL_CHECK,
    }


# --- nothing silences the warning ---------------------------------------------------------------


def _facts_variants() -> Mapping[str, Mapping[str, object]]:
    all_unsaid = _restrictions(**dict.fromkeys(USERS_KEY, None))
    return {
        "clean": {},
        "users key": {"restrictions": _restrictions()},
        "restrictions unread": {
            "restrictions": None,
            "failures": {},
        },
        "every flag unsaid": {"restrictions": all_unsaid},
        "withdrawals on": {"restrictions": _restrictions(enable_withdrawals=True)},
        "a position": {"positions": (make_position(symbol="BTCUSDT"),)},
        "nothing read": {
            "account_config": None,
            "balances": None,
            "account": None,
            "positions": None,
            "working_orders": None,
            "symbol_configs": None,
            "restrictions": None,
            "offset": None,
        },
    }


@pytest.mark.parametrize("model", [*SINGLE_KEY_MODELS, SEPARATE], ids=lambda model: model.value)
def test_no_fact_option_or_grade_removes_or_changes_the_key_model_warning(
    model: ExchangeKeyModel,
) -> None:
    options = (
        StatusOptions(),
        StatusOptions(symbols=("BTCUSDT",)),
        StatusOptions(symbols=("BTCUSDT", "ETHUSDT"), max_leverage=5),
        StatusOptions(max_leverage=1),
    )
    for (label, facts), option, grade in itertools.product(
        _facts_variants().items(), options, SqliteGrade
    ):
        report = _report_of(model, facts, option, grade)
        found = [check for check in report.checks if check.check_id == MODEL_CHECK]
        if model.is_single_key:
            assert len(found) == 1, (label, option, grade)
            assert found[0].status is CheckStatus.WARN, (label, option, grade)
        else:
            assert found == [], (label, option, grade)


def test_the_key_model_check_is_never_pass_whatever_the_rest_says() -> None:
    for model in SINGLE_KEY_MODELS:
        for facts in _facts_variants().values():
            report = _report_of(model, facts, StatusOptions(), SqliteGrade.PASS)
            assert MODEL_CHECK not in {c.check_id for c in report.with_status(CheckStatus.PASS)}


def test_the_options_of_a_status_run_offer_no_way_to_silence_anything() -> None:
    assert set(StatusOptions.model_fields) == {"symbols", "max_leverage"}
    for name in ("silence_key_model", "key_model", "quiet", "ignore_warnings", "accept_risk"):
        with pytest.raises(ValidationError):
            StatusOptions(**{name: True})  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "arguments",
    [
        ["--silence-key-model"],
        ["--no-warn"],
        ["--quiet"],
        ["--ignore-key-model"],
        ["--accept-key-model"],
        ["--accept-risk"],
        ["--yes"],
        ["--key-model", "SEPARATE_READ_TRADE"],
        ["--key-model=SINGLE_KEY_FULL_TRADING"],
        ["--key-model"],
    ],
)
def test_the_command_line_has_no_flag_that_silences_or_changes_the_key_model(
    arguments: list[str],
) -> None:
    with pytest.raises(UsageError):
        exchange.parse_status_arguments(arguments)
    result = run_ctl(["exchange", "status", *arguments], clean_wiring(API_KEY_ID))
    assert result.code == 2
    assert result.stdout == ""


def test_the_runner_carries_the_model_into_the_run_and_the_report() -> None:
    for model in ExchangeKeyModel:
        adapter = ScenarioAdapter(new_clock())
        run = asyncio.run(
            run_exchange_status(adapter, adapter.clock, StatusOptions(), sqlite_record, model)
        )
        assert run.key_model is model
        assert (
            MODEL_CHECK in {check.check_id for check in run.report.checks}
        ) is model.is_single_key


# --- the exit code: a WARN does not change it ----------------------------------------------------


@pytest.mark.parametrize("model", SINGLE_KEY_MODELS, ids=lambda model: model.value)
def test_with_every_gap_read_the_warns_alone_give_exit_zero_and_are_named(
    model: ExchangeKeyModel,
) -> None:
    report = _every_unknown_made_pass(
        _report(model, restrictions=_restrictions(**dict.fromkeys(USERS_KEY, False)))
    )
    assert report.with_status(CheckStatus.WARN), "the key model WARN is there"
    assert report.passed
    assert exit_code_for(report) == EXIT_OK
    text = "\n".join(render.verdict_lines(report))
    assert "PASSED with WARN" in text
    assert MODEL_CHECK in text
    assert "exit code 0" in text


def test_under_the_full_model_held_permissions_give_exit_zero_too() -> None:
    report = _every_unknown_made_pass(_report(FULL, restrictions=_restrictions()))
    assert len(report.with_status(CheckStatus.WARN)) == 4
    assert exit_code_for(report) == EXIT_OK


@pytest.mark.parametrize("model", SINGLE_KEY_MODELS, ids=lambda model: model.value)
@pytest.mark.parametrize(
    "flag",
    ["enable_withdrawals", "enable_internal_transfer", "enable_portfolio_margin_trading"],
)
def test_a_fail_gives_exit_one_whatever_the_warns(model: ExchangeKeyModel, flag: str) -> None:
    report = _every_unknown_made_pass(_report(model, restrictions=_restrictions(**{flag: True})))
    assert report.failed
    assert exit_code_for(report) == EXIT_CHECK_FAILED


@pytest.mark.parametrize("model", SINGLE_KEY_MODELS, ids=lambda model: model.value)
def test_an_unknown_gives_exit_three_whatever_the_warns(model: ExchangeKeyModel) -> None:
    clean = dict.fromkeys(USERS_KEY, False) | {"permits_universal_transfer": None}
    report = _report(model, restrictions=_restrictions(**clean))
    assert report.unknown
    assert not report.failed
    assert exit_code_for(report) == EXIT_UNVERIFIED


def test_the_warns_of_a_single_key_report_do_not_hide_the_unknowns() -> None:
    report = _report(FULL, restrictions=_restrictions())
    assert not report.passed
    assert exit_code_for(report) == EXIT_UNVERIFIED
    assert {c.check_id for c in report.unknown} == UNREADABLE


# --- the whole command, through ctl --------------------------------------------------------------


def _wiring(model: ExchangeKeyModel, **flags: bool | None) -> ScenarioWiring:
    wiring = clean_wiring(API_KEY_ID)
    wiring.model = model
    wiring.adapter.restrictions = _restrictions(**flags)
    return wiring


def test_the_full_model_prints_its_section_its_warns_and_exits_three() -> None:
    result = run_ctl(STATUS, _wiring(FULL))
    out = result.stdout
    assert result.code == EXIT_UNVERIFIED
    assert "[FAIL]" not in out
    assert "KEY MODEL (sec.exchange_key.model)" in out
    assert "SINGLE_KEY_FULL_TRADING: one key keeps every trading permission by your decision" in out
    assert (
        "Under every key model withdrawals, internal transfer and portfolio margin must be off"
        in out
    )
    for check_id in (
        MODEL_CHECK,
        "BX-DC-14.futures_permission",
        "BX-DC-14.trading_scope",
        "BX-DC-14.no_withdrawal_or_transfer",
    ):
        assert f"[WARN]    {check_id}" in out
    assert "exchange key 'binance_read'" in out
    assert "read key '" not in out
    assert "Binance USD-M single-key status" in out
    assert "NOT VERIFIED: nothing failed, but 3 of 15 checks" in out
    assert unknown_check_ids(out) == UNREADABLE
    assert API_KEY_ID not in result.everything


def test_the_full_model_says_the_consequence_in_plain_words_in_the_report() -> None:
    out = " ".join(run_ctl(STATUS, _wiring(FULL)).stdout.split())
    assert "any process that can read the Vault can place orders at the exchange" in out
    assert "The software live lock (RD-Q-03) still refuses every order" in out
    assert "cannot be silenced" in out
    assert "This command only reads. It placed no order" in out


@pytest.mark.parametrize(
    "flag", ["enable_withdrawals", "enable_internal_transfer", "enable_portfolio_margin_trading"]
)
def test_the_full_model_still_fails_withdrawals_internal_transfer_and_portfolio_margin(
    flag: str,
) -> None:
    result = run_ctl(STATUS, _wiring(FULL, **{flag: True}))
    assert result.code == EXIT_CHECK_FAILED
    assert result.stdout.count("[FAIL]") == 1
    assert f"[WARN]    {MODEL_CHECK}" in result.stdout


def test_the_full_model_with_a_flag_the_exchange_did_not_send_is_unknown() -> None:
    result = run_ctl(STATUS, _wiring(FULL, enable_margin=None))
    assert result.code == EXIT_UNVERIFIED
    assert "BX-DC-14.trading_scope" in unknown_check_ids(result.stdout)


def test_the_futures_only_model_fails_what_it_does_not_allow_and_passes_futures() -> None:
    result = run_ctl(STATUS, _wiring(FUTURES_ONLY))
    assert result.code == EXIT_CHECK_FAILED
    failed = {line.split()[1] for line in result.stdout.splitlines() if line.startswith("  [FAIL]")}
    assert failed == {"BX-DC-14.no_withdrawal_or_transfer", "BX-DC-14.trading_scope"}
    assert "[PASS]    BX-DC-14.futures_permission" in result.stdout
    assert f"[WARN]    {MODEL_CHECK}" in result.stdout


def test_the_futures_only_model_with_futures_off_is_a_warn_not_a_fail() -> None:
    result = run_ctl(
        STATUS,
        _wiring(
            FUTURES_ONLY,
            enable_futures=False,
            enable_spot_and_margin_trading=False,
            enable_margin=False,
            permits_universal_transfer=False,
        ),
    )
    assert result.code == EXIT_UNVERIFIED
    assert "[FAIL]" not in result.stdout
    assert "[WARN]    BX-DC-14.futures_permission" in result.stdout


def test_the_separate_design_prints_its_section_and_no_key_model_check() -> None:
    clean = dict.fromkeys(USERS_KEY, False)
    result = run_ctl(STATUS, _wiring(SEPARATE, **clean))
    out = result.stdout
    assert result.code == EXIT_UNVERIFIED
    assert "KEY MODEL (sec.exchange_key.model)" in out
    assert "SEPARATE_READ_TRADE: this key is the READ key" in out
    assert "read key 'binance_read'" in out
    assert "exchange key '" not in out
    assert MODEL_CHECK not in out
    assert "Binance USD-M read-key status" in out
    assert "NOT VERIFIED: nothing failed, but 3 of 14 checks" in out


def test_the_separate_design_still_fails_the_users_key_on_all_three_checks() -> None:
    result = run_ctl(STATUS, _wiring(SEPARATE))
    assert result.code == EXIT_CHECK_FAILED
    assert result.stdout.count("  [FAIL]") == 3
    assert MODEL_CHECK not in result.stdout


# --- the report text never tells a single-key user to make a read key ----------------------------


@pytest.mark.parametrize("model", SINGLE_KEY_MODELS, ids=lambda model: model.value)
def test_a_single_key_report_does_not_tell_the_user_to_use_a_reading_only_key(
    model: ExchangeKeyModel,
) -> None:
    for flags in ({}, dict.fromkeys(USERS_KEY, False), {"enable_futures": False}):
        report = run_ctl(STATUS, _wiring(model, **flags)).stdout
        # The probe questions quote research/binance.md ("Can a read key create a listenKey?").
        out = " ".join(report.split("PROBE ANSWERS")[0].split()).lower()
        assert "read key" not in out
        assert "reading only" not in out
        assert "enable reading only" not in out
        assert "read-key" not in out
