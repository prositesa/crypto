"""The verdict names its WARN checks (SAFE-05); a limit or a ban says how long to wait (SAFE-03).

The renderer is pure, so the verdict and the wait notice are tested on finished reports and
failures. The ``Retry-After`` itself travels from the HTTP answer to the outcome through the real
read client (scripted transport, no socket); the loopback end-to-end tests are in
``test_integration_binance``. Every exchange value is SYNTHETIC.
"""

import asyncio
from dataclasses import replace

import pytest

from tests.unit.binance_read import fixtures
from tests.unit.binance_read.rig import ScriptedRig, scripted_rig
from tests.unit.binance_read.scripted import response
from tests.unit.ctl.leak_support import STEP_1B_NS
from trader.adapters.binance import BinanceAdapter
from trader.admin.ctl import render
from trader.sys.preflight.facts import ReadFailure, describe_outcome
from trader.sys.preflight.model import CheckResult, CheckStatus, PreflightReport
from trader_domain.clock import NS_PER_S
from trader_domain.outcomes import (
    ClassifiedOutcome,
    ExchangeReadError,
    OutcomeClass,
    classify_read_outcome,
)

ACCOUNT_CONFIG = "/fapi/v1/accountConfig"
NOW_NS = STEP_1B_NS  # 2026-10-09 00:00:00 UTC
LONGEST_BAN_S = 259_200
"""BX-RL-03: bans last from 2 minutes to 3 days (3 x 86400 s), written from the document."""


def _flat(lines: list[str]) -> str:
    return " ".join(" ".join(lines).split())


# --- the verdict names its WARN checks (SAFE-05) --------------------------------------------------


def _check(check_id: str, status: CheckStatus) -> CheckResult:
    return CheckResult(
        check_id=check_id,
        title="t",
        status=status,
        observed="o",
        required="r",
        detail="" if status is CheckStatus.PASS else "because",
    )


def _report(*checks: CheckResult) -> PreflightReport:
    return PreflightReport(subject="s", created_utc_ns=NOW_NS, checks=checks)


def test_a_pass_with_a_warn_says_so_in_its_first_line_and_names_the_check() -> None:
    report = _report(_check("A.1", CheckStatus.PASS), _check("PERM.futures", CheckStatus.WARN))
    text = _flat(render.verdict_lines(report))
    assert "PASSED with WARN: 2 of 2 checks passed (1 PASS, 1 WARN)." in text
    assert "WARN (it passes; read its reason under CHECKS): PERM.futures." in text
    assert "exit code 0" in text


def test_a_pass_without_a_warn_is_plain_passed_and_names_no_warn() -> None:
    text = _flat(render.verdict_lines(_report(_check("A.1", CheckStatus.PASS))))
    assert "PASSED: 1 of 1 checks passed (1 PASS)." in text
    assert "WARN" not in text


@pytest.mark.parametrize(
    ("other", "head"),
    [
        (CheckStatus.FAIL, "FAILED: 1 of 3 checks failed"),
        (CheckStatus.UNKNOWN, "NOT VERIFIED: nothing failed, but 1 of 3 checks could not"),
    ],
)
def test_every_verdict_names_the_warn_checks_not_only_a_pass(other: CheckStatus, head: str) -> None:
    report = _report(
        _check("A.1", CheckStatus.PASS), _check("A.2", CheckStatus.WARN), _check("A.3", other)
    )
    text = _flat(render.verdict_lines(report))
    assert head in text
    assert "WARN (it passes; read its reason under CHECKS): A.2." in text
    assert "PASSED" not in text


def test_every_warn_is_named_in_report_order() -> None:
    report = _report(
        _check("B.1", CheckStatus.WARN),
        _check("A.1", CheckStatus.PASS),
        _check("C.1", CheckStatus.WARN),
    )
    assert "B.1, C.1." in _flat(render.verdict_lines(report))


# --- ReadFailure and describe_outcome carry the wait ----------------------------------------------


def _limited(status: int, retry_after: int | None, *, code: int | None = -1003) -> ReadFailure:
    base = classify_read_outcome(http_status=status, exchange_code=code)
    outcome = replace(base, retry_after_s=retry_after)
    return ReadFailure(
        operation="account_config",
        attempted=True,
        summary=describe_outcome(outcome),
        outcome=outcome,
    )


def test_the_summary_of_a_limited_read_carries_the_retry_after_and_nothing_else_new() -> None:
    assert (
        _limited(418, 7200).summary
        == "RATE_LIMITED (http:418), HTTP 418, code -1003, Retry-After 7200 s"
    )
    assert _limited(429, None).summary == "RATE_LIMITED (http:429), HTTP 429, code -1003"


def test_a_failure_exposes_the_retry_after_of_its_outcome() -> None:
    assert _limited(429, 30).retry_after_s == 30
    assert _limited(429, None).retry_after_s is None
    assert _failure(None, attempted=False).retry_after_s is None


def _failure(outcome: ClassifiedOutcome | None, *, attempted: bool = True) -> ReadFailure:
    return ReadFailure(operation="x", attempted=attempted, summary="s", outcome=outcome)


@pytest.mark.parametrize(
    ("failure", "must_hold_off"),
    [
        (_limited(418, 7200), True),
        (_limited(418, None), True),
        (_limited(429, None), True),
        (_limited(400, None, code=-1003), True),  # the code alone says RATE_LIMITED
        # a 403 that carried a Retry-After is a wait; one that did not is not (no wait documented)
        (
            _failure(
                ClassifiedOutcome(OutcomeClass.INDETERMINATE, "http:unlisted", 403, None, 300)
            ),
            True,
        ),
        (_failure(ClassifiedOutcome(OutcomeClass.INDETERMINATE, "http:unlisted", 403)), False),
        (_failure(classify_read_outcome(http_status=401, exchange_code=-2015)), False),
        (_failure(classify_read_outcome(fault_phase="READ")), False),
        (_failure(None, attempted=False), False),
    ],
)
def test_only_a_limit_or_a_ban_makes_the_user_hold_off(
    failure: ReadFailure, must_hold_off: bool
) -> None:
    assert failure.must_hold_off is must_hold_off


# --- the wait notice ----------------------------------------------------------------------------

# --- the wait notice ----------------------------------------------------------------------


def test_a_ban_with_a_retry_after_names_the_exact_utc_time_and_the_exchanges_wait() -> None:
    lines = render.wait_lines({"account_config": _limited(418, 7200)}, NOW_NS)
    assert lines[:2] == ["", "WAIT BEFORE RUNNING AGAIN"]
    text = _flat(lines)
    assert (
        "The exchange banned this IP address (HTTP 418). Do not run any command that contacts "
        "the exchange again before 2026-10-09 02:00:00 UTC."
    ) in text
    assert "The exchange asked for a wait of 7200 s (its Retry-After)." in text
    assert "does not remember the wait between runs" in text
    assert "do not find out" in text


def test_a_ban_without_a_retry_after_uses_the_shortest_documented_ban_as_a_minimum() -> None:
    text = _flat(render.wait_lines({"a": _limited(418, None)}, NOW_NS))
    assert "before 2026-10-09 00:02:00 UTC." in text
    assert "sent no Retry-After, so 120 s is only a minimum" in text
    assert "a ban lasts from 2 minutes to 3 days, BX-RL-03" in text
    assert "wait longer" in text
    assert "asked for a wait" not in text


def test_a_429_without_a_retry_after_uses_one_weight_window() -> None:
    text = _flat(render.wait_lines({"a": _limited(429, None)}, NOW_NS))
    assert "The exchange limited this IP address (HTTP 429)." in text
    assert "before 2026-10-09 00:01:00 UTC." in text
    assert "sent no Retry-After, so 60 s is only a minimum" in text
    assert "the request-weight window is 60 s, BX-RL-01" in text


def test_the_longest_wait_of_several_failures_decides() -> None:
    failures = {
        "positions": _limited(429, 90),
        "balances": _limited(418, 300),
        "open_orders": _limited(429, None),
    }
    text = _flat(render.wait_lines(failures, NOW_NS))
    assert "(HTTP 418)" in text
    assert "before 2026-10-09 00:05:00 UTC." in text
    assert "asked for a wait of 300 s" in text


def test_a_wait_longer_than_the_longest_documented_ban_is_cut_to_it() -> None:
    text = _flat(render.wait_lines({"a": _limited(418, 10**9)}, NOW_NS))
    assert "before 2026-10-12 00:00:00 UTC." in text
    assert f"a wait of {LONGEST_BAN_S} s" in text


def test_a_failure_that_is_not_a_limit_prints_no_notice() -> None:
    failures = {
        "account_config": _failure(classify_read_outcome(http_status=401, exchange_code=-2015)),
        "balances": _failure(classify_read_outcome(fault_phase="READ")),
        "positions": _failure(None, attempted=False),
    }
    assert render.wait_lines(failures, NOW_NS) == []
    assert render.wait_lines({}, NOW_NS) == []


def test_the_notice_is_printable_ascii_within_the_line_width() -> None:
    for line in render.wait_lines({"a": _limited(418, 7200)}, NOW_NS):
        assert len(line) <= render.LINE_WIDTH
        assert all(0x20 <= ord(char) < 0x7F for char in line)


def test_the_time_is_computed_from_the_report_moment_and_never_from_a_clock() -> None:
    first = _flat(render.wait_lines({"a": _limited(418, 60)}, NOW_NS))
    later = _flat(render.wait_lines({"a": _limited(418, 60)}, NOW_NS + 3600 * NS_PER_S))
    assert "before 2026-10-09 00:01:00 UTC." in first
    assert "before 2026-10-09 01:01:00 UTC." in later


# --- the Retry-After travels from the HTTP answer to the outcome ----------------------------------


async def _primed(rig: ScriptedRig) -> BinanceAdapter:
    adapter = rig.adapter()
    await adapter.server_time_offset()
    rig.transport.requests.clear()
    return adapter


def _outcome_of(
    status: int, headers: tuple[tuple[str, str], ...], body: object | None = None
) -> ClassifiedOutcome:
    """The outcome the real read client raises for an account_config answer of ``status``."""

    async def scenario() -> ClassifiedOutcome:
        rig = scripted_rig()
        adapter = await _primed(rig)
        answer = fixtures.error_body(-1003) if body is None else body
        rig.transport.on(ACCOUNT_CONFIG, response(answer, status=status, headers=headers))
        with pytest.raises(ExchangeReadError) as raised:
            await adapter.account_config()
        return raised.value.outcome

    return asyncio.run(scenario())


@pytest.mark.parametrize(
    ("status", "header", "expected"),
    [
        (418, "300", 300),
        (429, "7", 7),
        (429, " 5 ", 5),
        (418, "0", 1),  # zero is read as one second, never as "no wait"
        (418, "999999999", LONGEST_BAN_S),  # bounded to the longest documented ban
    ],
)
def test_the_read_client_puts_the_applied_retry_after_in_the_outcome(
    status: int, header: str, expected: int
) -> None:
    outcome = _outcome_of(status, (("Retry-After", header),))
    assert outcome.outcome_class is OutcomeClass.RATE_LIMITED
    assert outcome.retry_after_s == expected


@pytest.mark.parametrize("status", [418, 429])
@pytest.mark.parametrize(
    "value", [None, "Wed, 21 Oct 2026 07:28:00 GMT", "7 seconds", "-5", "1.5", ""]
)
def test_no_readable_retry_after_leaves_the_outcome_without_one(
    status: int, value: str | None
) -> None:
    headers = () if value is None else (("Retry-After", value),)
    assert _outcome_of(status, headers).retry_after_s is None


def test_a_403_with_a_retry_after_carries_it_too() -> None:
    outcome = _outcome_of(403, (("Retry-After", "45"),), body=b"")
    assert outcome.outcome_class is OutcomeClass.INDETERMINATE
    assert outcome.retry_after_s == 45


def test_a_rate_limit_code_on_another_status_carries_the_retry_after() -> None:
    """-1003 on a 400 is RATE_LIMITED by its code; a Retry-After on it is still the wait."""

    async def scenario() -> ClassifiedOutcome:
        rig = scripted_rig()
        adapter = await _primed(rig)
        rig.transport.on(
            ACCOUNT_CONFIG,
            response(fixtures.error_body(-1003), status=400, headers=(("Retry-After", "20"),)),
        )
        with pytest.raises(ExchangeReadError) as raised:
            await adapter.account_config()
        return raised.value.outcome

    outcome = asyncio.run(scenario())
    assert outcome.outcome_class is OutcomeClass.RATE_LIMITED
    assert outcome.retry_after_s == 20


def test_an_answer_that_is_not_a_limit_never_gets_a_retry_after() -> None:
    async def scenario() -> ClassifiedOutcome:
        rig = scripted_rig()
        adapter = await _primed(rig)
        rig.transport.on(
            ACCOUNT_CONFIG,
            response(fixtures.error_body(-2015), status=401, headers=(("Retry-After", "20"),)),
        )
        with pytest.raises(ExchangeReadError) as raised:
            await adapter.account_config()
        return raised.value.outcome

    assert asyncio.run(scenario()).retry_after_s is None


def test_the_classifier_itself_never_sets_a_retry_after() -> None:
    assert classify_read_outcome(http_status=418, exchange_code=-1003).retry_after_s is None
    assert classify_read_outcome(http_status=429).retry_after_s is None
