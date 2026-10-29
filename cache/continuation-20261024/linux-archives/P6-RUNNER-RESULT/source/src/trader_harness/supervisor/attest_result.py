"""Build a runner result only from an authenticated CallOutput and verified bytes."""

from pydantic import ValidationError

from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_cli import RunnerStop, classify, parse_stdout
from trader_domain.brain_wire import BrainCallRequest, BrainCallResult, BrainReason, CallOutcome
from trader_domain.clock import Clock
from trader_harness.supervisor.attest_output import (
    AttestOutputError,
    CallKind,
    CallOutput,
    RunKind,
    digest,
)

_NS_PER_MS = 1_000_000


def result_from_output(
    request: BrainCallRequest,
    output: CallOutput,
    stdout: bytes,
    stderr: bytes,
    clock: Clock,
) -> BrainCallResult:
    if type(request) is not BrainCallRequest or type(output) is not CallOutput:
        raise AttestOutputError("native output and request required")
    if type(output.kind) not in (CallKind, RunKind) or (
        type(output.kind) is RunKind and output.kind in (RunKind.STATUS, RunKind.VERSION)
    ):
        raise AttestOutputError("status/version result mapping is not installed")
    if digest(stdout) != output.stdout_sha256 or digest(stderr) != output.stderr_sha256:
        raise AttestOutputError("output digest differs from the sealed bytes")
    received_ns = clock.now_utc_ns()
    if received_ns < output.t_end_ns or output.t_start_ns > output.t_end_ns:
        raise AttestOutputError("output time is later than the authenticated receiver")
    try:
        stdout_text = stdout.decode("utf-8")
        stderr_text = stderr.decode("utf-8")
        provider = ProviderId(output.provider_id)
        parsed = parse_stdout(provider, stdout_text)
        stop = None if output.stop is None else RunnerStop(output.stop.value)
        classified = classify(
            provider,
            output.exit_code,
            output.signal,
            stdout_text,
            stderr_text,
            parsed,
            now_utc=clock.now_utc(),
            stop=stop,
        )
        answer = parsed.structured_output_json if classified.reason is None else None
        if classified.reason is None and answer is None:
            raise AttestOutputError("a successful classification has no answer")
        if output.attested and (
            answer is None or output.answer_sha256 != digest(answer.encode("utf-8"))
        ):
            raise AttestOutputError("attested answer differs from the extracted answer")
        result = BrainCallResult.model_validate(
            {
                "request_id": request.request_id,
                "outcome": CallOutcome.OK if classified.reason is None else CallOutcome.ABSTAIN,
                "reason": classified.reason,
                "detail_code": classified.detail_code,
                "provider_id": provider,
                "account_id": request.account_id,
                "model": request.model_id,
                "model_reported": parsed.model_reported,
                "cli_version": output.cli_version,
                "output_json": answer,
                "output_sha256": None if answer is None else digest(answer.encode("utf-8")),
                "started_utc_ns": output.t_start_ns,
                "received_utc_ns": received_ns,
                "latency_ms": (received_ns - output.t_start_ns) // _NS_PER_MS,
                "usage": parsed.usage,
                "exit_code": output.exit_code,
                "signal": output.signal,
                "stderr_sha256": output.stderr_sha256,
                "quota_until_utc_ns": classified.quota_until_utc_ns,
                "lockdown_ok": classified.reason is not BrainReason.LOCKDOWN_VIOLATION,
            }
        )
    except (UnicodeError, ValueError, ValidationError) as error:
        if isinstance(error, AttestOutputError):
            raise
        raise AttestOutputError("output cannot be normalized into a native result") from None
    return result
