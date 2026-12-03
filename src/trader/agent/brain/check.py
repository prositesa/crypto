"""Core's semantic output check (.cache/brain-design/PLAN.md, B8).

One instance fixes the original request, evidence pack, provider and candidate
symbol before dispatch, and captures Core's own clock. Checking a result neither
authenticates its delivery nor admits a call: the future B7 consumer must obtain
it through the authenticated Core link. Parsed is only B2 semantic validation,
never READY, an attestation, trading authority or a Risk Engine verdict.

This owner does no I/O, retry, account switching, journaling or order submission.
The existing L0 parser owns JSON, schemas and grounding; B4 owns pool and quorum.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from pydantic import BaseModel, ValidationError
from pydantic_core import PydanticSerializationError

from trader.agent.brain.call_timing import CallTimingState, assess_owned_call_timing
from trader_domain.arming_output import ArmingOutput, ArmingOutputError, arming_output_of_bytes
from trader_domain.brain_arming import ArmingCall, validate_arming_call_binding
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_ids import MAX_INT64
from trader_domain.brain_management_context import PreparedManagementContext
from trader_domain.brain_outputs import (
    DEFAULT_GROUNDING,
    Abstain,
    GroundingPolicy,
    OutputSchemaId,
    Parsed,
    SchemaMode,
    parse_output,
)
from trader_domain.brain_pack import EvidencePack
from trader_domain.brain_records import (
    ExchangeTimingV1,
    ManagementCompletionReceiptV1,
    OriginalDeadlineV1,
    management_completion_time_reason,
)
from trader_domain.brain_wire import (
    BrainCallRequest,
    BrainCallResult,
    BrainReason,
    CallOutcome,
    ManagementCallRequest,
    NativeBrainRequest,
    WorkCallRequestV2,
    WorkCallResultV2,
    native_request,
)
from trader_domain.canonical_json import canonical_sha256

if TYPE_CHECKING:
    from trader_domain.brain_invocation import OriginalCallWindowV1
    from trader_domain.clock import Clock


def _native[Model: BaseModel](value: Model, kind: type[Model]) -> Model:
    """Use the native validators again; model_construct/model_copy are no bypass."""
    if type(value) is not kind:
        raise ValueError("invalid native brain data")
    try:
        return kind.model_validate(
            value.model_dump(mode="python", round_trip=True, warnings="error")
        )
    except (ValidationError, PydanticSerializationError, ValueError, TypeError, ArithmeticError):
        raise ValueError("invalid native brain data") from None


def _reading(value: int) -> int:
    if type(value) is not int or not 0 <= value <= MAX_INT64:
        raise ValueError("invalid Core clock reading")
    return value


class OutputCheck:
    """The fixed semantic context and local time budget of one DECISION call.

    Create immediately before dispatch. ``provider`` is the expected route, not
    proof that a provider is authenticated or ready. The injected Clock belongs
    to Core; runner timestamps cannot extend its deadline. Equality at the
    deadline counts, as in B2/B4. Each repair needs its own original request and
    context; this checker never schedules or authorizes a repair.

    Raises:
        ValueError: native context, pack/symbol binding or clock is invalid.
    """

    __slots__ = (
        "_arming",
        "_clock",
        "_mode",
        "_pack",
        "_policy",
        "_provider",
        "_request",
        "_started_mono_ns",
        "_started_utc_ns",
        "_symbol",
    )

    def __init__(  # noqa: C901, PLR0912, PLR0913 -- One explicit ARMING companion preserves the original ordinary/management contexts.
        self,
        request: NativeBrainRequest,
        pack: EvidencePack | PreparedManagementContext,
        clock: Clock,
        *,
        provider: ProviderId,
        symbol: str | None = None,
        mode: SchemaMode = SchemaMode.NATIVE,
        policy: GroundingPolicy = DEFAULT_GROUNDING,
        arming: ArmingCall | None = None,
    ) -> None:
        if type(provider) is not ProviderId or type(mode) is not SchemaMode:
            raise ValueError("invalid output check context")
        if type(policy) is not GroundingPolicy:
            raise ValueError("invalid output check context")
        self._request = native_request(request)
        self._arming = arming
        if arming is not None:
            if not isinstance(self._request, BrainCallRequest) or not isinstance(
                pack, EvidencePack
            ):
                raise ValueError("native ARMING request and pack required")
            validate_arming_call_binding(
                arming, request=self._request, provider_id=provider, book=arming.book, pack=pack
            )
            if symbol is not None:
                raise ValueError("ARMING uses its original whole-pack context")
        self._pack: EvidencePack | PreparedManagementContext
        if isinstance(self._request, ManagementCallRequest):
            if type(pack) is not PreparedManagementContext or symbol is not None:
                raise ValueError("native management context required")
            prepared = PreparedManagementContext(self._request, pack.pack)
            if prepared.request != pack.request:
                raise ValueError("management request and context differ")
            self._pack = prepared
        else:
            if type(pack) is not EvidencePack:
                raise ValueError("native evidence pack required")
            self._pack = _native(pack, EvidencePack)
            schema = None if arming is not None else OutputSchemaId(self._request.output_schema_id)
            if (
                self._request.pack_sha256 != self._pack.content_sha256()
                or self._request.pack_ref != self._pack.pack_ref
            ):
                raise ValueError("request and evidence pack differ")
            if arming is not None:
                pass
            elif schema is OutputSchemaId.FORECAST:
                if symbol is not None:
                    raise ValueError("a forecast checks the whole pack")
            elif type(symbol) is not str or self._pack.facts_of(symbol) is None:
                raise ValueError("a discussion checks one candidate symbol of the pack")
        self._provider = provider
        self._symbol = symbol
        self._mode = mode
        self._policy = GroundingPolicy(policy.max_entry_deviation)
        self._clock = clock
        self._started_utc_ns, self._started_mono_ns = self._read_clock()

    def _read_clock(self) -> tuple[int, int]:
        return _reading(self._clock.now_utc_ns()), _reading(self._clock.monotonic_ns())

    def _time_refusal(
        self, result: BrainCallResult, now_utc_ns: int, now_mono_ns: int
    ) -> Abstain | None:
        elapsed = now_mono_ns - self._started_mono_ns
        if elapsed < 0 or now_utc_ns < self._started_utc_ns:
            return Abstain(BrainReason.STALE_RESPONSE, "Core clock regressed")
        deadline = self._request.deadline_utc_ns
        if (
            elapsed > deadline - self._started_utc_ns
            or now_utc_ns > deadline
            or result.received_utc_ns > deadline
        ):
            return Abstain(BrainReason.LATE, "answer received after the call deadline")
        if result.started_utc_ns < self._started_utc_ns or result.received_utc_ns > now_utc_ns:
            return Abstain(BrainReason.STALE_RESPONSE, "answer time is outside this call")
        return None

    def check(self, result: BrainCallResult) -> Parsed | ArmingOutput | Abstain:
        """Capture Core receipt time, bind the native result, then apply unchanged B2 checks.

        Refusals never echo raw output, model text or a foreign exception. An
        authentic provider abstention keeps its reason; it never becomes a vote.
        Repeated calls do not grant idempotency: the future cycle/journal owner
        must consume a pending request once and retain its deterministic id.
        """
        try:
            now_utc_ns, now_mono_ns = self._read_clock()
        except ValueError:
            return Abstain(BrainReason.STALE_RESPONSE, "invalid Core clock reading")
        try:
            native = _native(result, BrainCallResult)
        except ValueError:
            return Abstain(BrainReason.INVALID_OUTPUT, "invalid native result")
        request = self._request
        if (
            native.request_id != request.request_id
            or native.provider_id is not self._provider
            or native.account_id != request.account_id
            or native.model != request.model_id
        ):
            return Abstain(BrainReason.INVALID_OUTPUT, "answer belongs to another call")
        refusal = self._time_refusal(native, now_utc_ns, now_mono_ns)
        if refusal is not None:
            return refusal
        return self._semantic(native)

    def _semantic(self, result: BrainCallResult) -> Parsed | ArmingOutput | Abstain:  # noqa: PLR0911 -- Each existing semantic refusal stays distinct; ARMING has its own closed parser.
        if result.outcome is CallOutcome.ABSTAIN and result.reason is not None:
            return Abstain(result.reason, "provider returned no answer")
        if result.output_json is None:
            return Abstain(BrainReason.INVALID_OUTPUT, "answer text is absent")
        if self._arming is not None and self._request.output_schema_id == "arming.v1":
            try:
                return arming_output_of_bytes(
                    result.output_json.encode("utf-8"), context=self._arming.output_context
                )
            except (ArmingOutputError, UnicodeError):
                return Abstain(BrainReason.INVALID_OUTPUT, "invalid grounded ArmingV1 answer")
        if isinstance(self._pack, PreparedManagementContext):
            return self._pack.validate_result(result.output_json, mode=self._mode)
        if not isinstance(self._request, BrainCallRequest | WorkCallRequestV2):
            return Abstain(BrainReason.INVALID_OUTPUT, "call context is inconsistent")
        try:
            return parse_output(
                result.output_json,
                self._request.output_schema_id,
                self._request,
                self._pack,
                mode=self._mode,
                symbol=self._symbol,
                policy=self._policy,
            )
        except (ValueError, TypeError):
            return Abstain(BrainReason.INVALID_OUTPUT, "call context is inconsistent")

    def check_management_completion(
        self, result: BrainCallResult, receipt: ManagementCompletionReceiptV1
    ) -> Parsed | Abstain:
        """Check a captured original receipt, never processing UTC or a renewed deadline.

        Runtime supplies the authenticated original-prefix binding. This checker
        keeps native/request correlation and uses the same semantic parser.
        """
        request = self._request
        if not isinstance(request, ManagementCallRequest):
            return Abstain(BrainReason.INVALID_OUTPUT, "management context required")
        try:
            native = _native(result, BrainCallResult)
        except ValueError:
            return Abstain(BrainReason.INVALID_OUTPUT, "invalid native result")
        if (
            native.request_id != request.request_id
            or native.provider_id is not self._provider
            or native.account_id != request.account_id
            or native.model != request.model_id
            or receipt.native_result_sha256 != canonical_sha256(native.model_dump(mode="python"))
        ):
            return Abstain(BrainReason.INVALID_OUTPUT, "answer belongs to another call")
        reason = management_completion_time_reason(receipt)
        if reason is not None:
            return Abstain(reason, "answer is outside the original native call window")
        return cast("Parsed | Abstain", self._semantic(native))

    def check_ordinary_completion(
        self,
        result: BrainCallResult,
        *,
        original: OriginalDeadlineV1,
        dispatched: ExchangeTimingV1,
        received: ExchangeTimingV1,
        window: OriginalCallWindowV1,
    ) -> Parsed | ArmingOutput | Abstain:
        """Semantic-only B2 after the owner binds actual INV, completion and native scope."""
        try:
            native = _native(result, BrainCallResult)
            _, now_mono = self._read_clock()
        except ValueError:
            return Abstain(BrainReason.INVALID_OUTPUT, "invalid native ordinary result")
        request = self._request
        if (
            type(request) is not BrainCallRequest
            or native.native_completion is None
            or (native.request_id, native.provider_id, native.account_id, native.model)
            != (request.request_id, self._provider, request.account_id, request.model_id)
        ):
            return Abstain(BrainReason.INVALID_OUTPUT, "answer belongs to another call")
        timing = assess_owned_call_timing(
            original, received, after=dispatched, original_window=window
        )
        observation = received.observation
        if (
            timing.state is not CallTimingState.IN_WINDOW
            or observation is None
            or timing.deadline_mono_ns is None
            or not self._started_mono_ns <= observation.monotonic_ns <= now_mono
            or now_mono >= min(timing.deadline_mono_ns, window.expires_mono_ns)
        ):
            return Abstain(
                BrainReason.LATE
                if timing.state is CallTimingState.LATE
                else BrainReason.STALE_RESPONSE,
                "answer is outside the original ordinary call window",
            )
        return self._semantic(native)

    def check_work_completion(
        self, result: WorkCallResultV2, receipt: ManagementCompletionReceiptV1
    ) -> Parsed | Abstain:
        """Reuse B2 with the actual original WORK receipt, never current processing UTC."""
        request = self._request
        if not isinstance(request, WorkCallRequestV2):
            return Abstain(BrainReason.INVALID_OUTPUT, "WORK context required")
        try:
            native = _native(result, WorkCallResultV2)
        except ValueError:
            return Abstain(BrainReason.INVALID_OUTPUT, "invalid native WORK result")
        if (
            (native.request_id, native.provider_id, native.account_id, native.model)
            != (request.request_id, self._provider, request.account_id, request.model_id)
            or native.context.work_declared_record_hash != request.declaration_record_hash
            or receipt.native_result_sha256 != canonical_sha256(native.model_dump(mode="python"))
        ):
            return Abstain(BrainReason.INVALID_OUTPUT, "answer belongs to another WORK call")
        reason = management_completion_time_reason(receipt)
        if reason is not None:
            return Abstain(reason, "answer is outside the original native call window")
        return cast("Parsed | Abstain", self._semantic(native))
