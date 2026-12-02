"""Native runner results come only from verified output bytes and attestd metadata."""

import dataclasses

import pytest

from tests.unit.brain.test_cli_parsers_codex import ANSWER, _ok_stream
from tests.unit.brain.test_wire import STARTED_NS, call_request
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_specs import CODEX_SPEC
from trader_domain.brain_wire import BrainCallResult, BrainReason, CallOutcome
from trader_domain.clock import ClockBracketRead, ManualClock
from trader_harness.supervisor.attest_output import (
    AttestOutputError,
    CallKind,
    CallOutput,
    OutputStop,
    RunKind,
    digest,
)
from trader_harness.supervisor.attest_result import ProbeOutput, result_from_output


def output(kind: CallKind | RunKind = RunKind.FORECASTER) -> CallOutput:
    stdout = _ok_stream().encode()
    return CallOutput(
        "codex_cli",
        1133,
        "call1",
        "episode1",
        kind,
        "FORECASTER",
        "gpt-5.2",
        CODEX_SPEC.version_pin,
        0,
        None,
        None,
        STARTED_NS,
        STARTED_NS + 4_000_000_000,
        len(stdout),
        digest(stdout),
        0,
        digest(b""),
        digest(b"schema"),
        type(kind) is CallKind,
        digest(ANSWER.encode()) if type(kind) is CallKind else None,
    )


def operation_clock() -> tuple[ManualClock, ClockBracketRead]:
    """One declared caller operation; no timestamp is taken from helper MONO."""
    clock = ManualClock(STARTED_NS)
    started = ClockBracketRead(
        monotonic_before_ns=clock.monotonic_ns(),
        host_utc_ns=clock.now_utc_ns(),
        monotonic_after_ns=clock.monotonic_ns(),
    )
    clock.advance_ns(4_000_000_000)  # Existing declared caller elapsed DATA, not a timeout.
    return clock, started


def test_a_verified_codex_answer_becomes_a_native_ok_result() -> None:
    request = call_request(model_id="gpt-5.2")
    clock, started = operation_clock()
    result = result_from_output(
        request, output(), _ok_stream().encode(), b"", clock, operation_start=started
    )
    assert isinstance(result, BrainCallResult)
    assert result.outcome is CallOutcome.OK
    assert result.provider_id is ProviderId.CODEX_CLI
    assert result.output_json == ANSWER
    assert result.output_sha256 == digest(ANSWER.encode())
    assert result.lockdown_ok
    assert result.usage.input_tokens == 12
    assert result.usage.cached_input_tokens == 3
    assert result.received_utc_ns == clock.now_utc_ns()


def test_attested_answer_digest_must_match_the_extracted_answer() -> None:
    value = output(CallKind.FINAL)
    value = dataclasses.replace(value, answer_sha256=digest(b"different"))
    clock, started = operation_clock()
    with pytest.raises(AttestOutputError, match="attested answer differs"):
        result_from_output(
            call_request(model_id="gpt-5.2"),
            value,
            _ok_stream().encode(),
            b"",
            clock,
            operation_start=started,
        )


@pytest.mark.parametrize("kind", list(CallKind))
def test_an_unattested_answer_of_an_attested_kind_is_never_ok(kind: CallKind) -> None:
    # attestd replies attested=false when its extractor finds no answer (any provider
    # without an extractor, or a refused claude init): P78-2 D3 refuses INVALID_OUTPUT.
    value = dataclasses.replace(output(kind), attested=False, answer_sha256=None)
    clock, started = operation_clock()
    result = result_from_output(
        call_request(model_id="gpt-5.2"),
        value,
        _ok_stream().encode(),
        b"",
        clock,
        operation_start=started,
    )
    assert result.outcome is CallOutcome.ABSTAIN
    assert result.reason is BrainReason.INVALID_OUTPUT
    assert result.detail_code == "unattested_answer"
    assert result.output_json is None
    assert result.output_sha256 is None
    assert result.lockdown_ok
    assert result.quota_until_utc_ns is None
    assert result.exit_code == 0
    assert result.stderr_sha256 == digest(b"")
    assert result.received_utc_ns == clock.now_utc_ns()


@pytest.mark.parametrize("kind", list(CallKind))
def test_a_genuinely_attested_answer_of_an_attested_kind_stays_ok(kind: CallKind) -> None:
    clock, started = operation_clock()
    result = result_from_output(
        call_request(model_id="gpt-5.2"),
        output(kind),
        _ok_stream().encode(),
        b"",
        clock,
        operation_start=started,
    )
    assert result.outcome is CallOutcome.OK
    assert result.reason is None
    assert result.output_json == ANSWER
    assert result.output_sha256 == digest(ANSWER.encode())


def test_an_unattested_failed_attested_kind_keeps_its_own_reason() -> None:
    clock, started = operation_clock()
    value = dataclasses.replace(
        output(CallKind.RISK),
        attested=False,
        answer_sha256=None,
        exit_code=None,
        signal=15,
        stop=OutputStop.CANCELLED,
    )
    result = result_from_output(
        call_request(model_id="gpt-5.2"),
        value,
        _ok_stream().encode(),
        b"",
        clock,
        operation_start=started,
    )
    assert result.outcome is CallOutcome.ABSTAIN
    assert result.reason is BrainReason.CANCELLED
    assert result.output_json is None
    assert result.output_sha256 is None


def test_section_digest_and_time_are_checked_before_classification() -> None:
    clock, started = operation_clock()
    with pytest.raises(AttestOutputError, match="digest differs"):
        result_from_output(
            call_request(model_id="gpt-5.2"),
            output(),
            b"wrong",
            b"",
            clock,
            operation_start=started,
        )
    # Actual receipt UTC is now below the original observed caller start.
    clock.step_utc_ns(started.host_utc_ns - clock.now_utc_ns() - 1)
    with pytest.raises(AttestOutputError, match="clock chronology"):
        result_from_output(
            call_request(model_id="gpt-5.2"),
            output(),
            _ok_stream().encode(),
            b"",
            clock,
            operation_start=started,
        )


@pytest.mark.parametrize("kind", [RunKind.STATUS, RunKind.VERSION])
def test_status_and_version_have_no_fabricated_call_result(kind: RunKind) -> None:
    clock, started = operation_clock()
    with pytest.raises(AttestOutputError, match="result mapping"):
        result_from_output(
            call_request(model_id="gpt-5.2"),
            output(kind),
            _ok_stream().encode(),
            b"",
            clock,
            operation_start=started,
        )


def probe_output(kind: RunKind, stdout: bytes, stderr: bytes) -> ProbeOutput:
    base = output(kind)
    checked = dataclasses.replace(
        base,
        stdout_bytes=len(stdout),
        stdout_sha256=digest(stdout),
        stderr_bytes=len(stderr),
        stderr_sha256=digest(stderr),
    )
    return ProbeOutput(checked, stdout, stderr)


def test_version_probe_uses_the_pinned_version_and_rejects_another() -> None:
    value = probe_output(RunKind.VERSION, b"codex-cli 0.162.1\n", b"")
    assert value.version() == "0.162.1"
    assert value.version_reason() is None
    other = probe_output(RunKind.VERSION, b"codex-cli 9.9.9\n", b"")
    assert other.version_reason() is BrainReason.VERSION_MISMATCH


def test_codex_auth_status_is_read_from_stderr() -> None:
    value = probe_output(RunKind.STATUS, b"", b"Logged in using ChatGPT\n")
    status = value.auth_status()
    assert status.signed_in is True
    assert status.reason is None


def test_a_failed_version_process_is_not_a_version_pass() -> None:
    base = output(RunKind.VERSION)
    failed = dataclasses.replace(
        base,
        exit_code=1,
        stdout_bytes=len(b"codex-cli 0.162.1\n"),
        stdout_sha256=digest(b"codex-cli 0.162.1\n"),
    )
    value = ProbeOutput(failed, b"codex-cli 0.162.1\n", b"")
    assert value.version_reason() is BrainReason.CLI_ERROR
