"""No planted value reaches stdout, stderr or the logs, in any path of the keyless exchange command.

P6R-08 (SI9 single key custody): Core holds no key, so ``exchange ping`` holds no secret of its
own. A random canary stands for any value a foreign text could carry: it is planted in the text of
an exception raised under the adapter and in the text of an adapter that cannot be built, and the
status report library is fed the same exceptions. The check looks for the canary, its base64, hex
and percent forms and every 10-character fragment of them, with a checker that does not use the
code under test.
"""

import logging

import pytest

from tests.unit.ctl.leak_support import canary, leaked_fragments
from tests.unit.ctl.support import (
    ScenarioAdapter,
    ScenarioWiring,
    clean_wiring,
    new_clock,
    run_ctl,
    status_report,
)
from trader_domain.outcomes import ExchangeReadError, classify_read_outcome

PUBLIC_READS = ("connect", "server_time_ms", "server_time_offset", "exchange_info", "book_tickers")


def _run_all(wiring: ScenarioWiring, secret: str, caplog: pytest.LogCaptureFixture) -> str:
    caplog.set_level(logging.DEBUG)
    pieces: list[str] = []
    for argv in (["exchange", "ping"], ["exchange", "status"], ["exchange", "bogus"]):
        result = run_ctl(argv, wiring)
        pieces += [result.stdout, result.stderr]
    pieces += [record.getMessage() for record in caplog.records]
    pieces += [repr(record.args) for record in caplog.records]
    assert leaked_fragments("\n".join(pieces), [secret]) == []
    return "\n".join(pieces)


def test_a_clean_run_prints_no_planted_value(caplog: pytest.LogCaptureFixture) -> None:
    secret = canary("PLANTED")
    _run_all(clean_wiring(), secret, caplog)


@pytest.mark.parametrize("operation", PUBLIC_READS)
def test_an_exception_text_carrying_a_value_is_not_printed(
    caplog: pytest.LogCaptureFixture, operation: str
) -> None:
    secret = canary("PLANTED")
    wiring = clean_wiring()
    wiring.adapter.errors[operation] = ValueError(f"cannot read {operation} for {secret}")
    output = _run_all(wiring, secret, caplog)
    assert "ValueError" in output


def test_a_wiring_that_cannot_build_the_adapter_does_not_print_the_value(
    caplog: pytest.LogCaptureFixture,
) -> None:
    secret = canary("PLANTED")
    wiring = clean_wiring()
    wiring.adapter_error = RuntimeError(f"transport for {secret} failed")
    output = _run_all(wiring, secret, caplog)
    assert "unexpected RuntimeError" in output


def test_the_status_report_library_prints_no_exception_text() -> None:
    secret = canary("PLANTED")
    adapter = ScenarioAdapter(new_clock())
    for operation in ("balances", "positions", "open_orders", "api_trading_status"):
        adapter.errors[operation] = ValueError(f"cannot read {operation} for {secret}")
    result = status_report(adapter)
    assert leaked_fragments(result.everything, [secret]) == []
    assert "ValueError" in result.stdout


def test_a_classified_failure_prints_class_rule_status_and_code_only() -> None:
    secret = canary("PLANTED")
    adapter = ScenarioAdapter(new_clock())
    adapter.errors["account_config"] = ExchangeReadError(
        "account_config", classify_read_outcome(http_status=401, exchange_code=-2015)
    )
    result = status_report(adapter)
    assert "AUTH_OR_CLOCK (code:-2015), HTTP 401, code -2015" in result.stdout
    assert secret not in result.everything


def test_the_checker_itself_finds_a_planted_leak() -> None:
    secret = canary("PLANTED")
    planted = f"line before\n{secret[3:30]} after"
    assert leaked_fragments(planted, [secret])
