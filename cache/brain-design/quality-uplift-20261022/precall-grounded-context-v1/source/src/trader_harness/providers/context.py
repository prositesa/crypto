"""Cache-only original context ownership before a caller's transport.

Private _checked_call and GroundingContractError are pinned approved dependencies.
This pure owner assembles no prompt and performs no transport, clock or accounting.
Hashes describe supplied bytes, not delivery, native source, time or risk authority.
Typed graphs remain owner-trusted; no arbitrary introspection/allocation isolation
or immutable-memory erasure. Fixed own errors only certify owned Exception paths,
not asynchronous BaseException termination or caller frames. Returned B2 repair
messages remain INTERNAL data and may include answered samples.
"""

# ruff: noqa: SLF001
# Same-module closed checkers own this shell's private state; no public accessor.

import hashlib
from dataclasses import dataclass, replace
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
    _checked_call,
)
from trader_domain.brain_pack import EvidencePack, pack_bytes
from trader_domain.brain_wire import BrainCallRequest, BrainCallResult
from trader_domain.contract_family import decimal_text
from trader_harness.providers.grounding import (
    GroundingContractError,
    validate_transport_output,
)


@dataclass(frozen=True, slots=True, repr=False)
class GroundedContextView:
    """Fresh immutable supplied-context facts; no raw text or mutable snapshots."""

    provider_id: str
    request_id: str
    cycle_id: str
    role: str
    account_id: str
    model_id: str
    deadline_utc_ns: int
    output_schema_id: str
    market_pack_sha256: str
    pack_ref: str
    full_pack_canonical_sha256: str
    system_text_utf8_sha256: str
    user_text_utf8_sha256: str
    mode: str
    symbol: str | None
    max_entry_deviation: str

    def __repr__(self) -> str:
        del self
        return "GroundedContextView()"


class PreparedGroundedContext:
    """Obtain through prepare_grounded_context; private state has no public accessor.

    Repeated validation is pure, with no result cache or real-call count. Python
    private attributes are ownership conventions, not an unforgeability boundary.
    """

    __slots__ = ("_mode", "_pack", "_policy", "_provider", "_request", "_symbol", "_view")
    _provider: ProviderId
    _request: BrainCallRequest
    _pack: EvidencePack
    _policy: GroundingPolicy
    _mode: SchemaMode
    _symbol: str | None
    _view: GroundedContextView

    def __repr__(self) -> str:
        del self
        return "PreparedGroundedContext()"

    def outbound_request(self) -> BrainCallRequest:
        code, answer = "UNAVAILABLE", None
        try:
            code, answer = _outbound_closed(self)
        except Exception:  # noqa: BLE001 -- Outer shell never exports foreign failures.
            answer = None
        finally:
            del self
        if answer is None:
            _refuse(code)
        return answer

    def validate_result(self, result: BrainCallResult) -> Parsed | Abstain:
        code, answer = "UNAVAILABLE", None
        try:
            code, answer = _validate_closed(self, result)
        except Exception:  # noqa: BLE001 -- No bound checker/private closure in shell.
            answer = None
        finally:
            del self, result
        if answer is None:
            _refuse(code)
        return answer

    def inspection(self) -> GroundedContextView:
        code, answer = "UNAVAILABLE", None
        try:
            code, answer = _inspection_closed(self)
        except Exception:  # noqa: BLE001 -- Same lifetime boundary for inspection.
            answer = None
        finally:
            del self
        if answer is None:
            _refuse(code)
        return answer


def _refuse(code: str) -> NoReturn:
    raise GroundingContractError(code)


def _copy_request(value: BrainCallRequest) -> BrainCallRequest:
    return BrainCallRequest.model_validate(
        {name: getattr(value, name) for name in BrainCallRequest.model_fields}, strict=True
    )


def _existing_code(error: Exception) -> str:
    return (
        GroundingContractError(error.code).code
        if type(error) is GroundingContractError
        else "UNAVAILABLE"
    )


def _outbound_closed(owner: PreparedGroundedContext) -> tuple[str, BrainCallRequest | None]:
    try:
        if type(owner) is not PreparedGroundedContext:
            return "INPUT", None
        return "UNAVAILABLE", _copy_request(owner._request)
    except Exception as error:  # noqa: BLE001 -- Checker frame returns normally, no traceback escape.
        return _existing_code(error), None


def _inspection_closed(owner: PreparedGroundedContext) -> tuple[str, GroundedContextView | None]:
    try:
        if type(owner) is not PreparedGroundedContext:
            return "INPUT", None
        return "UNAVAILABLE", replace(owner._view)
    except Exception as error:  # noqa: BLE001 -- No original owner in the raising shell.
        return _existing_code(error), None


def _validate_closed(
    owner: PreparedGroundedContext, result: BrainCallResult
) -> tuple[str, Parsed | Abstain | None]:
    try:
        if type(owner) is not PreparedGroundedContext:
            return "INPUT", None
        answer = validate_transport_output(
            owner._provider,
            owner._request,
            result,
            owner._pack,
            mode=owner._mode,
            symbol=owner._symbol,
            policy=owner._policy,
        )
        if type(answer) is Parsed or type(answer) is Abstain:
            return "UNAVAILABLE", answer
    except Exception as error:  # noqa: BLE001 -- Preserve only exact closed existing contract codes.
        return _existing_code(error), None
    return "UNAVAILABLE", None


def _view(
    provider: ProviderId,
    request: BrainCallRequest,
    pack: EvidencePack,
    mode: SchemaMode,
    symbol: str | None,
    policy: GroundingPolicy,
) -> GroundedContextView:
    return GroundedContextView(
        provider.value,
        request.request_id,
        request.cycle_id,
        request.role.value,
        request.account_id,
        request.model_id,
        request.deadline_utc_ns,
        request.output_schema_id,
        pack.content_sha256(),
        pack.pack_ref,
        hashlib.sha256(pack_bytes(pack)).hexdigest(),
        hashlib.sha256(request.system_text.encode("utf-8")).hexdigest(),
        hashlib.sha256(request.user_text.encode("utf-8")).hexdigest(),
        mode.value,
        symbol,
        decimal_text(policy.max_entry_deviation),
    )


def _prepare_closed(
    bound_provider: ProviderId,
    request: BrainCallRequest,
    pack: EvidencePack,
    mode: SchemaMode,
    symbol: str | None,
    policy: GroundingPolicy,
) -> tuple[str, PreparedGroundedContext | None]:
    stage = "SNAPSHOT"
    try:
        if not (
            type(bound_provider) is ProviderId
            and type(request) is BrainCallRequest
            and type(pack) is EvidencePack
            and type(mode) is SchemaMode
            and (symbol is None or type(symbol) is str)
            and type(policy) is GroundingPolicy
            and type(policy.max_entry_deviation) is Decimal
        ):
            return "INPUT", None
        held_request = _copy_request(request)
        tree = pack.model_dump(mode="python", warnings="error")
        held_pack = EvidencePack.model_validate(tree, strict=True)
        del tree
        held_policy = GroundingPolicy(policy.max_entry_deviation)
        stage = "CONTEXT"
        if held_request.output_schema_id != OutputSchemaId.FORECAST.value and symbol is None:
            return "CONTEXT", None
        _checked_call(held_request.output_schema_id, held_request, held_pack, symbol)
        stage = "VIEW"
        owner = PreparedGroundedContext()
        owner._provider, owner._request, owner._pack = bound_provider, held_request, held_pack
        owner._policy, owner._mode, owner._symbol = held_policy, mode, symbol
        owner._view = _view(bound_provider, held_request, held_pack, mode, symbol, held_policy)
        return "UNAVAILABLE", owner  # noqa: TRY300 -- Return the completed owned snapshot.
    except Exception as error:  # noqa: BLE001 -- Discard all offered values and helper frames.
        code = "INPUT" if stage == "SNAPSHOT" else "UNAVAILABLE"
        if stage == "CONTEXT" and type(error) is ValueError:
            code = "CONTEXT"
        return code, None


def prepare_grounded_context(
    bound_provider: ProviderId,
    request: BrainCallRequest,
    pack: EvidencePack,
    *,
    mode: SchemaMode,
    symbol: str | None,
    policy: GroundingPolicy = DEFAULT_GROUNDING,
) -> PreparedGroundedContext:
    """Capture supplied originals now; never dispatch or invent an answer to check them."""
    code, answer = "UNAVAILABLE", None
    try:
        code, answer = _prepare_closed(bound_provider, request, pack, mode, symbol, policy)
    except Exception:  # noqa: BLE001 -- Closed outer factory frame, no private freevars.
        answer = None
    finally:
        del bound_provider, request, pack, mode, symbol, policy
    if answer is None:
        _refuse(code)
    return answer
