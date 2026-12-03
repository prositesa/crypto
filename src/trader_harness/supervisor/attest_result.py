"""Build a runner result only from an authenticated CallOutput and verified bytes."""

from dataclasses import dataclass

from pydantic import ValidationError

from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_cli import (
    AuthStatus,
    RunnerStop,
    classify,
    parse_status,
    parse_stdout,
    version_of,
    version_reason,
)
from trader_domain.brain_ids import MAX_INT64
from trader_domain.brain_invocation import OriginalCallWindowV1
from trader_domain.brain_specs import StatusParser, spec_of
from trader_domain.brain_wire import (
    BrainCallRequest,
    BrainCallResult,
    BrainReason,
    CallOutcome,
    CallPurpose,
    InvocationMetadataV2,
    ManagementCallRequest,
    NativeBrainRequest,
    NativeCallCompletionV1,
    WorkCallRequestV2,
    WorkCallResultV2,
    native_request,
    request_sha256,
)
from trader_domain.clock import Clock, ClockBracketRead
from trader_harness.supervisor.attest_output import (
    AttestOutputError,
    CallKind,
    CallOutput,
    RunKind,
    digest,
)

_NS_PER_MS = 1_000_000


@dataclass(frozen=True, slots=True)
class ProbeOutput:
    """Verified bytes of a STATUS/VERSION probe, never a fabricated decision result."""

    output: CallOutput
    stdout: bytes
    stderr: bytes

    def __post_init__(self) -> None:
        if type(self.output) is not CallOutput or type(self.output.kind) is not RunKind:
            raise AttestOutputError("a native STATUS/VERSION output is required")
        if self.output.kind not in (RunKind.STATUS, RunKind.VERSION):
            raise AttestOutputError("a native STATUS/VERSION output is required")
        if self.output.attested or digest(self.stdout) != self.output.stdout_sha256:
            raise AttestOutputError("invalid probe output or stdout digest")
        if digest(self.stderr) != self.output.stderr_sha256:
            raise AttestOutputError("invalid probe stderr digest")
        if (
            len(self.stdout) != self.output.stdout_bytes
            or len(self.stderr) != self.output.stderr_bytes
        ):
            raise AttestOutputError("probe section sizes differ from the output")

    @property
    def provider(self) -> ProviderId:
        return ProviderId(self.output.provider_id)

    def auth_status(self) -> AuthStatus:
        if self.output.kind is not RunKind.STATUS:
            raise AttestOutputError("auth status requires a STATUS output")
        spec = spec_of(self.provider)
        try:
            data = (
                self.stderr
                if spec.status_parser is StatusParser.CODEX_LOGIN_STATUS
                else self.stdout
            )
            text = data.decode("utf-8")
        except UnicodeError:
            return AuthStatus(
                signed_in=None,
                auth_method=None,
                api_provider=None,
                plan=None,
                reason=BrainReason.CLI_ERROR,
            )
        return parse_status(self.provider, text)

    def version(self) -> str | None:
        if self.output.kind is not RunKind.VERSION:
            raise AttestOutputError("a version requires a VERSION output")
        try:
            text = self.stdout.decode("utf-8")
        except UnicodeError:
            return None
        return version_of(spec_of(self.provider), text)

    def version_reason(self) -> BrainReason | None:
        if (
            self.output.exit_code != 0
            or self.output.signal is not None
            or self.output.stop is not None
        ):
            return BrainReason.CLI_ERROR
        if self.output.kind is not RunKind.VERSION:
            raise AttestOutputError("a version reason requires a VERSION output")
        try:
            text = self.stdout.decode("utf-8")
        except UnicodeError:
            return BrainReason.CLI_ERROR
        return version_reason(spec_of(self.provider), text)


def _work_output_fields(
    request: NativeBrainRequest,
    output: CallOutput,
    executed_metadata: InvocationMetadataV2 | None,
) -> dict[str, object]:
    if isinstance(request, WorkCallRequestV2):
        if executed_metadata is None or (
            executed_metadata.work_declared_record_hash != request.declaration_record_hash
            or executed_metadata.request_sha256 != request_sha256(request)
            or executed_metadata.schema_sha256 != output.schema_sha256
            or (
                executed_metadata.provider_id.value,
                executed_metadata.runner_uid,
                executed_metadata.call_id,
                executed_metadata.episode_id,
                executed_metadata.kind.value,
                request.role.value,
                request.model_id,
            )
            != (
                output.provider_id,
                output.runner_uid,
                output.call_id,
                output.episode_id,
                output.kind.value,
                output.role,
                output.model,
            )
        ):
            raise AttestOutputError("WORK output belongs to another invocation")
        return {"scope_kind": "WORK", "context": executed_metadata}
    if executed_metadata is not None:
        raise AttestOutputError("WORK metadata on an ordinary output")
    return {}


def result_from_output(  # noqa: C901, PLR0912, PLR0913, PLR0915 -- One normalization boundary retains scope, sealed bytes and the caller's actual clock chronology.
    request: NativeBrainRequest,
    output: CallOutput,
    stdout: bytes,
    stderr: bytes,
    clock: Clock,
    *,
    executed_metadata: InvocationMetadataV2 | None = None,
    operation_start: ClockBracketRead | None = None,
    ordinary_window: OriginalCallWindowV1 | None = None,
    native_completion: NativeCallCompletionV1 | None = None,
    arming_operation_record_hash: str | None = None,
) -> BrainCallResult:
    """Keep caller UTC observations and its measured MONO operation span.

    The raw helper interval is MONO in its native domain. It is checked for
    order but never compared with caller absolutes or projected into UTC.
    Latency includes IPC between the caller's first and last bracket readings;
    these are not simultaneous UTC/MONO observations or native CLI duration.
    """
    if type(output) is not CallOutput:
        raise AttestOutputError("native output and request required")
    if output.arming_operation_record_hash != arming_operation_record_hash:
        raise AttestOutputError("native output ARMING operation differs")
    try:
        request = native_request(request)
    except (ValueError, TypeError):
        raise AttestOutputError("native output and request required") from None
    work_fields = _work_output_fields(request, output, executed_metadata)
    if isinstance(request, ManagementCallRequest) and (
        output.kind is not CallKind.FINAL
        or output.episode_id != request.scope.episode_id
        or output.model != request.model_id
    ):
        raise AttestOutputError("management output belongs to another invocation")
    if type(output.kind) not in (CallKind, RunKind) or (
        type(output.kind) is RunKind and output.kind in (RunKind.STATUS, RunKind.VERSION)
    ):
        raise AttestOutputError("status/version result mapping is not installed")
    if digest(stdout) != output.stdout_sha256 or digest(stderr) != output.stderr_sha256:
        raise AttestOutputError("output digest differs from the sealed bytes")
    if output.t_start_ns > output.t_end_ns:
        raise AttestOutputError("invalid native monotonic output interval")
    if operation_start is None:
        raise AttestOutputError("actual operation start observation unavailable")
    try:
        received = ClockBracketRead(
            monotonic_before_ns=clock.monotonic_ns(),
            host_utc_ns=clock.now_utc_ns(),
            monotonic_after_ns=clock.monotonic_ns(),
        )
    except (OSError, RuntimeError, TypeError, ValueError):
        raise AttestOutputError("actual operation receipt observation unavailable") from None
    if not (
        0
        <= operation_start.monotonic_before_ns
        <= operation_start.monotonic_after_ns
        <= received.monotonic_before_ns
        <= received.monotonic_after_ns
        <= MAX_INT64
        and 0 <= operation_start.host_utc_ns <= MAX_INT64
        and 0 <= received.host_utc_ns <= MAX_INT64
        and (
            operation_start.host_utc_ns <= received.host_utc_ns
            or (ordinary_window is not None and native_completion is not None)
        )
    ):
        # No clamp or timestamp actor can establish chronology after a real
        # caller rollback, regression or missing original observation.
        raise AttestOutputError("actual operation clock chronology unavailable")
    if ordinary_window is not None and (
        native_completion is None
        or not isinstance(request, BrainCallRequest)
        or request.purpose is not CallPurpose.DECISION
        or not ordinary_window.issued_mono_ns
        <= operation_start.monotonic_before_ns
        <= received.monotonic_after_ns
        < ordinary_window.expires_mono_ns
    ):
        raise AttestOutputError("original ordinary operation window unavailable")
    received_ns = received.host_utc_ns
    elapsed_ns = received.monotonic_after_ns - operation_start.monotonic_before_ns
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
        reason, detail_code = classified.reason, classified.detail_code
        if type(output.kind) is CallKind and not output.attested and reason is None:
            # P78-2 D3: attestd attested no answer for an attested kind, so the runner
            # refuses INVALID_OUTPUT instead of handing core an answer sbox never saw.
            answer, reason, detail_code = None, BrainReason.INVALID_OUTPUT, "unattested_answer"
        result_type = WorkCallResultV2 if work_fields else BrainCallResult
        result = result_type.model_validate(
            {
                **work_fields,
                **(
                    {"native_completion": native_completion}
                    if native_completion is not None
                    else {}
                ),
                "request_id": request.request_id,
                "outcome": CallOutcome.OK if reason is None else CallOutcome.ABSTAIN,
                "reason": reason,
                "detail_code": detail_code,
                "provider_id": provider,
                "account_id": request.account_id,
                "model": request.model_id,
                "model_reported": parsed.model_reported,
                "cli_version": output.cli_version,
                "output_json": answer,
                "output_sha256": None if answer is None else digest(answer.encode("utf-8")),
                "started_utc_ns": operation_start.host_utc_ns,
                "received_utc_ns": received_ns,
                "latency_ms": elapsed_ns // _NS_PER_MS,
                "usage": parsed.usage,
                "exit_code": output.exit_code,
                "signal": output.signal,
                "stderr_sha256": output.stderr_sha256,
                "quota_until_utc_ns": classified.quota_until_utc_ns,
                "lockdown_ok": reason is not BrainReason.LOCKDOWN_VIOLATION,
            }
        )
    except (UnicodeError, ValueError, ValidationError) as error:
        if isinstance(error, AttestOutputError):
            raise
        raise AttestOutputError("output cannot be normalized into a native result") from None
    return result
