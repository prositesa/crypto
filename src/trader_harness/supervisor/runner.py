"""Typed B6 call coordination, with no CLI/backend implementation.

Brain AMENDMENT 6 makes attestd and the IMAGE helper the execution owners. This
component therefore passes only NativeBrainRequest to an explicit port, never argv,
environment overrides, process handles or a claimed attestation. It performs local
admission and response correlation, and never retries or switches accounts.

The local in-flight guard is not the host/provider SlotPool. Real tree verification,
pre-call file prep, final charter-prefixed prompt limits, process supervision and
attestation remain privileged backend obligations. No Grok tool observer exists here.
"""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Protocol

from pydantic import TypeAdapter, ValidationError
from pydantic_core import PydanticSerializationError

from trader_domain.brain_cli import classify_attestd_tool_fault
from trader_domain.brain_ids import AccountId
from trader_domain.brain_invocation import OriginalCallWindowV1
from trader_domain.brain_specs import PromptVia, ProviderSpec, model_accepted
from trader_domain.brain_wire import (
    BrainCallRequest,
    BrainCallResult,
    BrainReason,
    CallPurpose,
    ManagementCallRequest,
    NativeBrainRequest,
    WorkCallRequestV2,
    WorkCallResultV2,
    native_request,
)
from trader_domain.clock import Clock
from trader_harness.supervisor.account_control import AccountOperationClient
from trader_harness.supervisor.attest_client import AuthenticatedCallFault
from trader_harness.supervisor.attest_output import ADMISSION_CODES, PreSpawnCode, PreSpawnFault
from trader_harness.supervisor.env import build_env

NS_PER_MS: Final = 1_000_000
API_TIMEOUT_MARGIN_MS: Final = 10_000
ARGV_PROMPT_REFUSAL_BYTES: Final = 131_072 - 4_096
"""PC2-14 rejects at this size; attestd must count the complete rendered prompt too."""
SECRET_RUN_CHARS: Final = 64
_SECRET: Final = re.compile(
    rf"tvk1|-----BEGIN [A-Z0-9 ]+-----|[A-Za-z0-9+/_=-]{{{SECRET_RUN_CHARS},}}"
    r"|(?<![\w./-])(?i:file://)?/data/vault(?=$|/|[^\w./-])"
)
_TREE_DIGEST: Final = re.compile(r"[0-9a-f]{64}")
_ACCOUNT: Final = TypeAdapter(AccountId)


@dataclass(frozen=True, slots=True)
class RunnerScope:
    """The one fixed provider/account this coordinator serves."""

    spec: ProviderSpec
    account_id: AccountId
    account_home: Path

    def __post_init__(self) -> None:
        if type(self.spec) is not ProviderSpec:
            raise TypeError("a native ProviderSpec is required")
        _ACCOUNT.validate_python(self.account_id, strict=True)


@dataclass(frozen=True, slots=True)
class AdmissionRefusal:
    """A local refusal, never a fabricated CLI result, output or attestation."""

    reason: BrainReason
    detail_code: str


class CallPort(Protocol):
    """The authenticated attestd boundary, including refusals before any spawn."""

    async def execute(
        self, request: NativeBrainRequest
    ) -> BrainCallResult | AuthenticatedCallFault | PreSpawnFault: ...


def _native_request(value: NativeBrainRequest) -> NativeBrainRequest | AdmissionRefusal:
    if type(value) not in {BrainCallRequest, ManagementCallRequest, WorkCallRequestV2}:
        return AdmissionRefusal(BrainReason.INVALID_OUTPUT, "request_type")
    try:
        return native_request(value)
    except (ValidationError, PydanticSerializationError, ValueError, TypeError):
        return AdmissionRefusal(BrainReason.INVALID_OUTPUT, "request_invalid")


def _native_result(value: BrainCallResult) -> BrainCallResult | AdmissionRefusal:
    if type(value) not in {BrainCallResult, WorkCallResultV2}:
        return AdmissionRefusal(BrainReason.INVALID_OUTPUT, "result_type")
    try:
        return type(value).model_validate_json(value.model_dump_json(warnings="error"))
    except (ValidationError, PydanticSerializationError, ValueError, TypeError):
        return AdmissionRefusal(BrainReason.INVALID_OUTPUT, "result_invalid")


class BrainRunner:
    """One scoped coordinator; a successful raw result still needs core's B2 checks."""

    __slots__ = ("_clock", "_execution", "_in_flight", "_ordinary_window", "_scope", "_work_window")

    def __init__(
        self,
        scope: RunnerScope,
        clock: Clock,
        execution: CallPort | None,
        *,
        work_window: OriginalCallWindowV1 | None = None,
        ordinary_window: OriginalCallWindowV1 | None = None,
    ) -> None:
        self._scope = scope
        self._clock = clock
        self._execution = execution
        self._in_flight = False
        self._work_window = work_window
        self._ordinary_window = ordinary_window

    def _work_remaining(self) -> int | AdmissionRefusal:
        window = self._work_window
        if window is None:
            return AdmissionRefusal(BrainReason.STALE_RESPONSE, "work_window_missing")
        try:
            domain = AccountOperationClient._native_domain()  # noqa: SLF001 -- Reuse the existing native measurement only, not account-operation authority.
        except (OSError, ValueError, RuntimeError):
            return AdmissionRefusal(BrainReason.STALE_RESPONSE, "work_domain_unavailable")
        now = self._clock.monotonic_ns()
        if domain != (window.boot_id, window.time_namespace) or now < window.issued_mono_ns:
            return AdmissionRefusal(BrainReason.STALE_RESPONSE, "work_domain_changed")
        if now >= window.expires_mono_ns:
            return AdmissionRefusal(BrainReason.LATE, "work_window_expired")
        return window.expires_mono_ns - now

    def _ordinary_remaining(self, request: NativeBrainRequest) -> int | AdmissionRefusal:
        window = self._ordinary_window
        if (
            window is None
            or type(request) is not BrainCallRequest
            or request.purpose is not CallPurpose.DECISION
            or self._work_window is not None
        ):
            return AdmissionRefusal(BrainReason.STALE_RESPONSE, "ordinary_window_missing")
        try:
            domain = AccountOperationClient._native_domain()  # noqa: SLF001 -- Same existing native measurement as WORK, never account-operation authority.
        except (OSError, ValueError, RuntimeError):
            return AdmissionRefusal(BrainReason.STALE_RESPONSE, "ordinary_domain_unavailable")
        now = self._clock.monotonic_ns()
        if domain != (window.boot_id, window.time_namespace) or now < window.issued_mono_ns:
            return AdmissionRefusal(BrainReason.STALE_RESPONSE, "ordinary_domain_changed")
        if now >= window.expires_mono_ns:
            return AdmissionRefusal(BrainReason.LATE, "ordinary_window_expired")
        return window.expires_mono_ns - now

    @property
    def scope(self) -> RunnerScope:
        """The fixed scope; there is no account-activation or switching operation."""
        return self._scope

    def _admit(  # noqa: PLR0911 -- Existing scope checks retain distinct refusal reasons.
        self, request: NativeBrainRequest, run_dir: Path, started_ns: int
    ) -> AdmissionRefusal | None:
        spec = self._scope.spec
        if request.account_id != self._scope.account_id:
            return AdmissionRefusal(BrainReason.DISABLED, "account_scope")
        if spec.tree_sha256 is None or _TREE_DIGEST.fullmatch(spec.tree_sha256) is None:
            return AdmissionRefusal(BrainReason.DISABLED, "tree_unpinned")
        if not model_accepted(spec, request.model_id):
            return AdmissionRefusal(BrainReason.MODEL_REJECTED, "model_scope")
        if isinstance(request, WorkCallRequestV2):
            remaining = self._work_remaining()
            if isinstance(remaining, AdmissionRefusal):
                return remaining
        elif self._ordinary_window is not None:
            remaining = self._ordinary_remaining(request)
            if isinstance(remaining, AdmissionRefusal):
                return remaining
        elif request.deadline_utc_ns <= started_ns:
            return AdmissionRefusal(BrainReason.DEADLINE_TOO_SHORT, "deadline")
        return self._prompt_refusal(request) or self._environment_refusal(
            request, run_dir, started_ns
        )

    def _prompt_refusal(self, request: NativeBrainRequest) -> AdmissionRefusal | None:
        spec = self._scope.spec
        for text in (request.system_text, request.user_text):
            if _SECRET.search(text) is not None:
                return AdmissionRefusal(BrainReason.SECRET_IN_PROMPT, "secret_in_prompt")
        size = len(request.system_text.encode("utf-8")) + len(request.user_text.encode("utf-8"))
        if size > spec.prompt_max_bytes or (
            spec.prompt_via is PromptVia.ARGV and size >= ARGV_PROMPT_REFUSAL_BYTES
        ):
            return AdmissionRefusal(BrainReason.PROMPT_TOO_LARGE, "known_prompt_limit")
        return None

    def _environment_refusal(
        self, request: NativeBrainRequest, run_dir: Path, started_ns: int
    ) -> AdmissionRefusal | None:
        spec = self._scope.spec
        api_timeout_ms = None
        if any("{api_timeout_ms}" in value for _, value in spec.env_required):
            remaining = (
                self._work_remaining()
                if isinstance(request, WorkCallRequestV2)
                else self._ordinary_remaining(request)
                if self._ordinary_window is not None
                else request.deadline_utc_ns - started_ns
            )
            if isinstance(remaining, AdmissionRefusal):
                return remaining
            api_timeout_ms = remaining // NS_PER_MS - API_TIMEOUT_MARGIN_MS
            if api_timeout_ms <= 0:
                return AdmissionRefusal(BrainReason.DEADLINE_TOO_SHORT, "api_timeout_margin")
        try:
            build_env(spec, self._scope.account_home, run_dir, api_timeout_ms=api_timeout_ms)
        except (ValueError, TypeError):
            return AdmissionRefusal(BrainReason.DISABLED, "environment")
        return None

    def _correlate(
        self,
        request: NativeBrainRequest,
        result: BrainCallResult,
        started_ns: int,
        started_mono_ns: int,
    ) -> AdmissionRefusal | None:
        if (
            result.request_id != request.request_id
            or result.provider_id is not self._scope.spec.provider
            or result.account_id != self._scope.account_id
            or result.model != request.model_id
        ):
            return AdmissionRefusal(BrainReason.INVALID_OUTPUT, "response_scope")
        if result.cli_version != self._scope.spec.version_pin:
            return AdmissionRefusal(BrainReason.VERSION_MISMATCH, "response_version")
        if result.model_reported is not None and not model_accepted(
            self._scope.spec, result.model_reported
        ):
            return AdmissionRefusal(BrainReason.MODEL_REJECTED, "reported_model_scope")
        return self._response_time(request, result, started_ns, started_mono_ns)

    def _response_time(  # noqa: PLR0911 -- Ordinary and WORK keep distinct original timing contracts.
        self,
        request: NativeBrainRequest,
        result: BrainCallResult,
        started_ns: int,
        started_mono_ns: int,
    ) -> AdmissionRefusal | None:
        if isinstance(request, WorkCallRequestV2):
            return self._work_response_time(result, started_ns)
        if self._ordinary_window is not None:
            remaining = self._ordinary_remaining(request)
            if isinstance(remaining, AdmissionRefusal):
                return remaining
            if self._clock.monotonic_ns() < started_mono_ns or result.native_completion is None:
                return AdmissionRefusal(BrainReason.STALE_RESPONSE, "ordinary_response_time")
            return None
        elapsed_ns = self._clock.monotonic_ns() - started_mono_ns
        if elapsed_ns < 0:
            return AdmissionRefusal(BrainReason.STALE_RESPONSE, "clock_regressed")
        if (
            elapsed_ns > request.deadline_utc_ns - started_ns
            or result.received_utc_ns > request.deadline_utc_ns
        ):
            return AdmissionRefusal(BrainReason.LATE, "response_late")
        if result.started_utc_ns < started_ns or result.received_utc_ns > self._clock.now_utc_ns():
            return AdmissionRefusal(BrainReason.STALE_RESPONSE, "response_time")
        return None

    def _work_response_time(
        self, result: BrainCallResult, started_ns: int
    ) -> AdmissionRefusal | None:
        remaining = self._work_remaining()
        if isinstance(remaining, AdmissionRefusal):
            return remaining
        if result.started_utc_ns < started_ns:
            return AdmissionRefusal(BrainReason.STALE_RESPONSE, "native_response_time")
        return None

    async def run(
        self, request: NativeBrainRequest, *, run_dir: Path
    ) -> BrainCallResult | AdmissionRefusal:
        """Admit once, await the port once, validate and correlate; never retry.

        A refusal contains no output or exception text. Cancellation propagates to
        the explicit port; this object never owns a CLI process or its resource limits.
        """
        checked = _native_request(request)
        if isinstance(checked, AdmissionRefusal):
            return checked
        if self._in_flight:
            return AdmissionRefusal(BrainReason.SLOT_BUSY, "local_in_flight")
        execution = self._execution
        if execution is None:
            return AdmissionRefusal(BrainReason.DISABLED, "execution_unavailable")
        started_ns = self._clock.now_utc_ns()
        started_mono_ns = self._clock.monotonic_ns()
        refused = self._admit(checked, run_dir, started_ns)
        if refused is not None:
            return refused
        self._in_flight = True
        try:
            return await self._call(execution, checked, started_ns, started_mono_ns)
        finally:
            self._in_flight = False

    async def _call(
        self,
        execution: CallPort,
        request: NativeBrainRequest,
        started_ns: int,
        started_mono_ns: int,
    ) -> BrainCallResult | AdmissionRefusal:
        try:
            value = await execution.execute(request)
        except Exception:  # noqa: BLE001 - untrusted port faults are refused without echoing text
            return AdmissionRefusal(BrainReason.CLI_ERROR, "execution_failed")
        if isinstance(value, AuthenticatedCallFault):
            return self._fault_refusal(request, value)
        if isinstance(value, PreSpawnFault):
            return self._prespawn_refusal(request, value)
        result = _native_result(value)
        if isinstance(result, AdmissionRefusal):
            return result
        refused = self._correlate(request, result, started_ns, started_mono_ns)
        return result if refused is None else refused

    def _prespawn_refusal(
        self, request: NativeBrainRequest, fault: PreSpawnFault
    ) -> AdmissionRefusal:
        if fault.provider_id != self._scope.spec.provider.value:
            return AdmissionRefusal(BrainReason.INVALID_OUTPUT, "prespawn_scope")
        if fault.code not in ADMISSION_CODES and (fault.role, fault.model) != (
            request.role.value,
            request.model_id,
        ):
            return AdmissionRefusal(BrainReason.INVALID_OUTPUT, "prespawn_scope")
        mapped = {
            PreSpawnCode.NOT_SIGNED_IN: (BrainReason.NOT_SIGNED_IN, "not_signed_in"),
            PreSpawnCode.ACCOUNT_METADATA_REFUSED: (
                BrainReason.SANDBOX_UNAVAILABLE,
                "account_metadata:refused",
            ),
            PreSpawnCode.PROFILE_HELD: (BrainReason.DISABLED, "profile_held"),
            PreSpawnCode.SPAWN_FAILED: (BrainReason.SPAWN_FAILED, "spawn_failed"),
            PreSpawnCode.SLOT_BUSY: (BrainReason.SLOT_BUSY, "attestd_slot_busy"),
            PreSpawnCode.PROMPT_TOO_LARGE: (
                BrainReason.PROMPT_TOO_LARGE,
                "prespawn_prompt_too_large",
            ),
            PreSpawnCode.SETTINGS_REFUSED: (BrainReason.DISABLED, "settings_refused"),
            PreSpawnCode.CHARTER_BINDING_REFUSED: (
                BrainReason.SANDBOX_UNAVAILABLE,
                "charter_binding_refused",
            ),
            PreSpawnCode.SIGN_IN_IN_PROGRESS: (
                BrainReason.SIGN_IN_IN_PROGRESS,
                "sign_in_in_progress",
            ),
        }
        reason, detail = mapped[fault.code]
        return AdmissionRefusal(reason, detail)

    def _fault_refusal(
        self, request: NativeBrainRequest, value: AuthenticatedCallFault
    ) -> AdmissionRefusal:
        try:
            fault = value.consume_for(
                request, provider_id=self._scope.spec.provider, account_id=self._scope.account_id
            )
            classified = classify_attestd_tool_fault(
                self._scope.spec.provider, fault.code.value, now_utc=self._clock.now_utc()
            )
        except (ValueError, TypeError):
            return AdmissionRefusal(BrainReason.INVALID_OUTPUT, "fault_scope")
        if (
            classified.reason is not BrainReason.LOCKDOWN_VIOLATION
            or classified.detail_code is None
        ):
            return AdmissionRefusal(BrainReason.INVALID_OUTPUT, "fault_classification")
        return AdmissionRefusal(classified.reason, classified.detail_code)
