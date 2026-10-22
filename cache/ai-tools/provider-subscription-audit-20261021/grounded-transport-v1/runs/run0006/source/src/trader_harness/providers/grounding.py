"""Cache-only pure B1 result to existing B2 schema/grounding composition.

The caller must capture its original request/pack BEFORE any external transport.
This post-call function does not grant that ownership, READY, model/source/time
attestation, quorum, quality, economic edge or risk/execution authority.

Existing B2 Abstain.message is bounded INTERNAL repair data and may quote an
answered value. It is not a public secret-free log. Only this wrapper's raised
errors have fixed text, no foreign context and cleared owned input references.
Pack serialization suppresses emitted warnings, not foreign repr callbacks or
unbounded forged-model allocation. The typed pack graph remains owner-trusted.
"""

from decimal import Decimal
from typing import NoReturn

from trader_domain.brain_catalog import ProviderId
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
from trader_domain.brain_wire import BrainCallRequest, BrainCallResult, CallOutcome, CallUsage

_CODES = frozenset({"INPUT", "IDENTITY", "CHRONOLOGY", "CONTEXT", "UNAVAILABLE"})


class GroundingContractError(ValueError):
    """Fixed private contract refusal, not a provider or trading state."""

    __slots__ = ("code",)

    def __init__(self, code: str) -> None:
        self.code = code if type(code) is str and code in _CODES else "INPUT"
        super().__init__("grounding contract refused: " + self.code)


def _refuse(code: str) -> NoReturn:
    raise GroundingContractError(code)


def _symbol(value: object) -> bool:
    return value is None or type(value) is str


def _decimal(value: object) -> bool:
    return type(value) is Decimal


def _request(value: BrainCallRequest) -> BrainCallRequest:
    return BrainCallRequest.model_validate(
        {name: getattr(value, name) for name in BrainCallRequest.model_fields}, strict=True
    )


def _result(value: BrainCallResult) -> BrainCallResult:
    if type(value.usage) is not CallUsage:
        _refuse("INPUT")
    fields = {name: getattr(value, name) for name in BrainCallResult.model_fields}
    fields["usage"] = {name: getattr(value.usage, name) for name in CallUsage.model_fields}
    return BrainCallResult.model_validate(fields, strict=True)


def validate_transport_output(
    bound_provider: ProviderId,
    request: BrainCallRequest,
    result: BrainCallResult,
    pack: EvidencePack,
    *,
    mode: SchemaMode,
    symbol: str | None,
    policy: GroundingPolicy = DEFAULT_GROUNDING,
) -> Parsed | Abstain:
    """Check one supplied result against the caller's captured original context."""
    answer: Parsed | Abstain | None = None
    held_request = held_result = held_pack = held_policy = tree = parsed = None
    code = "INPUT"
    stage = "SNAPSHOT"
    try:
        if (
            type(bound_provider) is ProviderId
            and type(request) is BrainCallRequest
            and type(result) is BrainCallResult
            and type(pack) is EvidencePack
            and type(mode) is SchemaMode
            and type(policy) is GroundingPolicy
            and _symbol(symbol)
            and _decimal(policy.max_entry_deviation)
        ):
            held_request, held_result = _request(request), _result(result)
            held_policy = GroundingPolicy(policy.max_entry_deviation)
            # A native root dict holding original nested model instances would
            # skip nested domain validation. Dump to a detached native tree first.
            # Never render the foreign serialization exception: its text may
            # contain offered values despite warnings='error' suppressing emission.
            tree = pack.model_dump(mode="python", warnings="error")
            held_pack = EvidencePack.model_validate(tree, strict=True)
            tree = None
            code = "IDENTITY"
            if (
                held_result.provider_id is bound_provider
                and held_result.request_id == held_request.request_id
                and held_result.account_id == held_request.account_id
                and held_result.model == held_request.model_id
            ):
                code = "CHRONOLOGY"
                if held_result.received_utc_ns <= held_request.deadline_utc_ns:
                    code = "CONTEXT"
                    if (
                        held_request.output_schema_id == OutputSchemaId.FORECAST.value
                        or symbol is not None
                    ):
                        if held_result.outcome is CallOutcome.ABSTAIN:
                            if held_result.reason is not None:
                                answer = Abstain(held_result.reason, "transport abstained")
                        else:
                            code = "UNAVAILABLE"
                            stage = "PARSE"
                            if held_result.output_json is not None:
                                parsed = parse_output(
                                    held_result.output_json,
                                    held_request.output_schema_id,
                                    held_request,
                                    held_pack,
                                    mode=mode,
                                    symbol=symbol,
                                    policy=held_policy,
                                )
                                if type(parsed) is Parsed or type(parsed) is Abstain:
                                    answer = parsed
    except Exception as error:  # noqa: BLE001 -- No foreign text, warnings or context escape.
        answer = None
        code = (
            "CONTEXT"
            if stage == "PARSE" and type(error) is ValueError
            else ("UNAVAILABLE" if stage == "PARSE" else "INPUT")
        )
    finally:
        del bound_provider, request, result, pack, mode, symbol, policy
        held_request = held_result = held_pack = held_policy = tree = parsed = None
    if answer is None:
        _refuse(code)
    return answer
