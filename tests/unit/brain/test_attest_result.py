"""Native runner results come only from verified output bytes and attestd metadata."""

import dataclasses

import pytest

from tests.unit.brain.test_cli_parsers_codex import ANSWER, _ok_stream
from tests.unit.brain.test_wire import STARTED_NS, call_request
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_specs import CODEX_SPEC
from trader_domain.brain_wire import BrainCallResult, BrainReason, CallOutcome
from trader_domain.clock import ManualClock
from trader_harness.supervisor.attest_output import (
    AttestOutputError,
    CallKind,
    CallOutput,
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


def test_a_verified_codex_answer_becomes_a_native_ok_result() -> None:
    request = call_request(model_id="gpt-5.2")
    clock = ManualClock(STARTED_NS + 4_000_000_000)
    result = result_from_output(request, output(), _ok_stream().encode(), b"", clock)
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
    with pytest.raises(AttestOutputError, match="attested answer differs"):
        result_from_output(
            call_request(model_id="gpt-5.2"),
            value,
            _ok_stream().encode(),
            b"",
            ManualClock(STARTED_NS + 4_000_000_000),
        )


def test_section_digest_and_time_are_checked_before_classification() -> None:
    with pytest.raises(AttestOutputError, match="digest differs"):
        result_from_output(
            call_request(model_id="gpt-5.2"),
            output(),
            b"wrong",
            b"",
            ManualClock(STARTED_NS + 4_000_000_000),
        )
    with pytest.raises(AttestOutputError, match="later than"):
        result_from_output(
            call_request(model_id="gpt-5.2"),
            output(),
            _ok_stream().encode(),
            b"",
            ManualClock(STARTED_NS),
        )


@pytest.mark.parametrize("kind", [RunKind.STATUS, RunKind.VERSION])
def test_status_and_version_have_no_fabricated_call_result(kind: RunKind) -> None:
    with pytest.raises(AttestOutputError, match="result mapping"):
        result_from_output(
            call_request(model_id="gpt-5.2"),
            output(kind),
            _ok_stream().encode(),
            b"",
            ManualClock(STARTED_NS + 4_000_000_000),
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
