"""The exit code is zero only when every check is PASS or WARN; nothing else maps to 0."""

import itertools

import pytest

from trader.admin.ctl.exit_codes import (
    EXIT_CHECK_FAILED,
    EXIT_NOT_RUN,
    EXIT_OK,
    EXIT_UNVERIFIED,
    EXIT_USAGE,
    exit_code_for,
)
from trader.sys.preflight.model import CheckResult, CheckStatus, PreflightReport

NOW_NS = 1_791_504_000_000_000_000


def _report(statuses: tuple[CheckStatus, ...]) -> PreflightReport:
    checks = tuple(
        CheckResult(
            check_id=f"T.{index}",
            title="t",
            status=status,
            observed="o",
            required="r",
            detail="" if status is CheckStatus.PASS else "reason",
        )
        for index, status in enumerate(statuses)
    )
    return PreflightReport(subject="s", created_utc_ns=NOW_NS, checks=checks)


def test_the_five_codes_are_distinct_and_zero_is_ok() -> None:
    codes = [EXIT_OK, EXIT_CHECK_FAILED, EXIT_USAGE, EXIT_UNVERIFIED, EXIT_NOT_RUN]
    assert codes == [0, 1, 2, 3, 4]
    assert len(set(codes)) == len(codes)


@pytest.mark.parametrize("size", [1, 2, 3, 4])
def test_every_combination_of_statuses_maps_by_the_rule(size: int) -> None:
    for statuses in itertools.product(CheckStatus, repeat=size):
        code = exit_code_for(_report(statuses))
        if CheckStatus.FAIL in statuses:
            expected = EXIT_CHECK_FAILED
        elif CheckStatus.UNKNOWN in statuses:
            expected = EXIT_UNVERIFIED
        else:
            expected = EXIT_OK
        assert code == expected, statuses


def test_a_warn_passes_and_an_unknown_never_does() -> None:
    assert exit_code_for(_report((CheckStatus.PASS, CheckStatus.WARN))) == EXIT_OK
    assert exit_code_for(_report((CheckStatus.PASS, CheckStatus.UNKNOWN))) == EXIT_UNVERIFIED
    assert exit_code_for(_report((CheckStatus.UNKNOWN, CheckStatus.FAIL))) == EXIT_CHECK_FAILED


def test_zero_is_returned_only_for_a_report_that_passed() -> None:
    for statuses in itertools.product(CheckStatus, repeat=3):
        report = _report(statuses)
        assert (exit_code_for(report) == EXIT_OK) is report.passed
