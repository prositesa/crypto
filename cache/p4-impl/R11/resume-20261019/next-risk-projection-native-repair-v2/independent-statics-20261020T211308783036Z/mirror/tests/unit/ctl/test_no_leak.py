"""No secret value reaches stdout, stderr or the logs, in any path of the exchange commands.

A random canary stands for the API key id (the one value the commands hold). It is planted in every
place a careless line could print it: in the text of an exception raised under the adapter, in the
text of a wiring refusal, in a text that a report prints (the SQLite grade reasons), and in the
key id the wiring hands over. The check looks for the canary, its base64, hex and percent forms
and every 10-character fragment of them, with a checker that does not use the code under test.
"""

import logging

import pytest

from tests.unit.ctl.support import ScenarioWiring, clean_wiring, not_ready, run_ctl, sqlite_record
from tests.unit.vault.support import canary, leaked_fragments
from trader.admin.ctl.exit_codes import EXIT_UNVERIFIED
from trader.store.grade import SqliteGrade
from trader_domain.outcomes import ExchangeReadError, classify_read_outcome

STATUS = ["exchange", "status", "--symbols", "BTCUSDT,ETHUSDT"]


def _run_all(wiring: ScenarioWiring, secret: str, caplog: pytest.LogCaptureFixture) -> str:
    caplog.set_level(logging.DEBUG)
    pieces: list[str] = []
    for argv in (STATUS, ["exchange", "ping"], ["exchange", "status"], ["exchange", "bogus"]):
        result = run_ctl(argv, wiring)
        pieces += [result.stdout, result.stderr]
    pieces += [record.getMessage() for record in caplog.records]
    pieces += [repr(record.args) for record in caplog.records]
    assert leaked_fragments("\n".join(pieces), [secret]) == []
    return "\n".join(pieces)


def test_a_clean_run_prints_no_secret(caplog: pytest.LogCaptureFixture) -> None:
    secret = canary("KEYID")
    _run_all(clean_wiring(secret), secret, caplog)


def test_an_exception_text_carrying_the_secret_is_not_printed(
    caplog: pytest.LogCaptureFixture,
) -> None:
    secret = canary("KEYID")
    wiring = clean_wiring(secret)
    for operation in (
        "connect",
        "balances",
        "positions",
        "open_orders",
        "api_trading_status",
        "api_permissions",
    ):
        wiring.adapter.errors[operation] = ValueError(f"cannot read {operation} for {secret}")
    output = _run_all(wiring, secret, caplog)
    assert "ValueError" in output


def test_an_exception_text_from_the_trading_status_read_alone_is_not_printed(
    caplog: pytest.LogCaptureFixture,
) -> None:
    secret = canary("KEYID")
    wiring = clean_wiring(secret)
    wiring.adapter.errors["api_trading_status"] = ValueError(f"cannot read it for {secret}")
    output = _run_all(wiring, secret, caplog)
    assert "ValueError" in output
    assert "BX-DC-13.api_trading_status" in output


def test_a_wiring_that_cannot_build_the_adapter_does_not_print_the_secret(
    caplog: pytest.LogCaptureFixture,
) -> None:
    secret = canary("KEYID")
    wiring = clean_wiring(secret)
    wiring.adapter_error = RuntimeError(f"transport for key {secret} failed")
    output = _run_all(wiring, secret, caplog)
    assert "unexpected RuntimeError" in output


def test_a_grade_that_fails_with_the_secret_in_its_text_is_not_printed(
    caplog: pytest.LogCaptureFixture,
) -> None:
    secret = canary("KEYID")
    wiring = clean_wiring(secret)
    wiring.grade = OSError(f"cannot open {secret}")
    output = _run_all(wiring, secret, caplog)
    assert "OSError" in output


def test_a_report_text_that_contains_the_secret_is_masked_by_the_output_wall() -> None:
    secret = canary("KEYID")
    wiring = clean_wiring(secret)
    record = sqlite_record(SqliteGrade.WARN)
    wiring.grade = record.model_copy(update={"reasons": (f"reason mentions {secret} here",)})
    result = run_ctl(STATUS, wiring)
    assert result.code == EXIT_UNVERIFIED  # the COIN-M and trading-status checks are unreadable
    assert secret not in result.everything
    assert "reason mentions *** here" in " ".join(result.stdout.split())


def test_a_key_refusal_that_names_the_secret_is_masked_when_it_is_known(
    caplog: pytest.LogCaptureFixture,
) -> None:
    secret = canary("KEYID")
    wiring = clean_wiring(secret)
    wiring.key_error = not_ready("no key pair labelled binance_read")
    output = _run_all(wiring, secret, caplog)
    assert "no key pair labelled binance_read" in output


def test_a_classified_failure_prints_class_rule_status_and_code_only() -> None:
    secret = canary("KEYID")
    wiring = clean_wiring(secret)
    wiring.adapter.errors["account_config"] = ExchangeReadError(
        "account_config", classify_read_outcome(http_status=401, exchange_code=-2015)
    )
    result = run_ctl(STATUS, wiring)
    assert "AUTH_OR_CLOCK (code:-2015), HTTP 401, code -2015" in result.stdout
    assert secret not in result.everything


def test_the_checker_itself_finds_a_planted_leak() -> None:
    secret = canary("KEYID")
    planted = f"line before\n{secret[3:30]} after"
    assert leaked_fragments(planted, [secret])
