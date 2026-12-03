# Existing deploy tests use namespace imports without a test package initializer.
# ruff: noqa: INP001
"""Independent corpus expectations consumed by the one original composed B6 case.

Only ordinary process calls are admitted here. No fixture stop is replayed as a
runner-owned event, and no refusal is promoted into a fabricated CLI result.
"""

import hashlib
from datetime import UTC, datetime, timedelta
from typing import Final

from tests.unit.brain.cli_fixtures import Fixture, expected_reason, load
from tests.unit.brain.fakecli import fixture_path

from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_wire import BrainCallResult, BrainReason, CallOutcome
from trader_harness.supervisor.runner import AdmissionRefusal

REGULAR_CALL_SCENARIOS: Final = (
    "S01",
    "S02",
    "S03",
    "S04",
    "S05",
    "S06",
    "S07",
    "S08",
    "S09",
    "S10",
    "S12",
    "S13",
    "S14",
    "S15",
    "S17",
    "S23",
    "S24",
    "S26",
)
OPEN_SCENARIOS: Final = ("S11", "S16", "S18", "S19", "S20", "S21", "S22", "S25")
_NS_PER_MS: Final = 1_000_000
_NS_PER_MICROSECOND: Final = 1000
_EPOCH: Final = datetime(1970, 1, 1, tzinfo=UTC)


def regular_fixture(scenario: str) -> Fixture:
    """Read the genuine corpus and its independently declared Claude matrix column."""
    assert scenario in REGULAR_CALL_SCENARIOS
    fixture = load(fixture_path(ProviderId.CLAUDE_CLI, scenario))
    reason = expected_reason(scenario, ProviderId.CLAUDE_CLI)
    assert reason is None or isinstance(reason, BrainReason)
    assert fixture.expect_reason == (None if reason is None else reason.value)
    assert fixture.provider is ProviderId.CLAUDE_CLI
    assert fixture.kind == "call"
    assert fixture.stop is None
    assert (fixture.exit_code is None) != (fixture.signal is None)
    return fixture


def _quota_at_read(fixture: Fixture, reads: dict[str, int]) -> int | None:
    """The saved real reads bracket classification; the capture's clock is never used.

    S13's literal reset is historical during current acceptance. Its expired
    reset must be discarded by the real classifier. Crossing the reset during
    the call is uncertain and fails this fixed fixture instead of guessing.
    """
    if fixture.expect_quota_until is None:
        return None
    reset = datetime.strptime(fixture.expect_quota_until, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    reset_ns = ((reset - _EPOCH) // timedelta(microseconds=1)) * _NS_PER_MICROSECOND
    before, after = reads["before_run_utc_ns"], reads["after_run_utc_ns"]
    assert not before < reset_ns <= after, "fixture reset crossed the actual classification read"
    return None if reset_ns <= before else reset_ns


def assert_regular_result(
    fixture: Fixture, result: BrainCallResult | AdmissionRefusal, reads: dict[str, int]
) -> None:
    """Compare the actual original runner return to corpus/matrix, never evaluate()."""
    scenario = fixture.scenario
    assert set(reads) == {"before_run_utc_ns", "after_run_utc_ns", "deadline_utc_ns"}
    assert 0 < reads["before_run_utc_ns"] <= reads["after_run_utc_ns"] <= reads["deadline_utc_ns"]
    assert result.reason == fixture.expect_reason
    if isinstance(result, AdmissionRefusal):
        # The version-correlation contract has a distinct return type. Preserve
        # that genuine refusal; no output/exit/outcome fields can be invented.
        assert scenario == "S12"
        assert result.reason is BrainReason.VERSION_MISMATCH
        assert result.detail_code == "response_version"
        return
    assert result.outcome is (
        CallOutcome.OK if fixture.expect_reason is None else CallOutcome.ABSTAIN
    )
    assert result.detail_code == fixture.expect_detail
    assert result.output_json == fixture.expect_output_json
    assert result.output_sha256 == (
        None
        if fixture.expect_output_json is None
        else hashlib.sha256(fixture.expect_output_json.encode("utf-8")).hexdigest()
    )
    assert result.lockdown_ok is (scenario != "S09")
    assert result.quota_until_utc_ns == _quota_at_read(fixture, reads)
    assert (
        reads["before_run_utc_ns"]
        <= result.started_utc_ns
        <= result.received_utc_ns
        <= reads["after_run_utc_ns"]
    )
    assert result.latency_ms == (result.received_utc_ns - result.started_utc_ns) // _NS_PER_MS
    if scenario != "S09":
        # S09's live watch can terminate the process before its fixture exit.
        # All other ordinary cells must have the corpus's real exit or signal.
        assert result.exit_code == fixture.exit_code
        assert result.signal == fixture.signal


def regular_result_summary(
    result: BrainCallResult | AdmissionRefusal, reads: dict[str, int]
) -> dict[str, object]:
    """Project measured fields only, retaining the actual result/refusal distinction."""
    summary: dict[str, object] = {
        "result_type": type(result).__name__,
        "reason": None if result.reason is None else result.reason.value,
        "detail_code": result.detail_code,
        "clock": dict(reads),
    }
    if isinstance(result, BrainCallResult):
        summary.update(
            outcome=result.outcome.value,
            exit_code=result.exit_code,
            signal=result.signal,
            lockdown_ok=result.lockdown_ok,
            output_sha256=result.output_sha256,
            quota_until_utc_ns=result.quota_until_utc_ns,
            started_utc_ns=result.started_utc_ns,
            received_utc_ns=result.received_utc_ns,
            latency_ms=result.latency_ms,
        )
    return summary
