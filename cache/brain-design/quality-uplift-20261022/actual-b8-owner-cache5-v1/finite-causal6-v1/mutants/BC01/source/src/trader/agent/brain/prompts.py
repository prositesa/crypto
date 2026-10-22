"""Private prospective core prompt binding, using the original B1/B2 context.

Role-card text/version/hash are supplied, never defaulted or rewritten here. The
request is a template: its system text is followed by the supplied role card;
its user text is replaced by the canonical full EvidencePack envelope. Market,
full-pack, exact UTF-8 text-pair and complete B1 frame hashes remain distinct.
These describe core bytes, not attestd's final CLI prompt, delivery or authority.

Private Python state is trusted ownership, not hostile heap/callback isolation,
unbounded-allocation protection or memory-erasure assurance. No external port is
called here. Nested canonical output repair messages remain INTERNAL data.
"""

# ruff: noqa: SLF001
# The two private core modules share this exact owner, not a public validator port.

import hashlib
from collections.abc import Callable
from typing import NamedTuple, NoReturn

from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_context import PreparedGroundedContext, prepare_grounded_context
from trader_domain.brain_grounding import GroundingContractError
from trader_domain.brain_outputs import Abstain, GroundingPolicy, Parsed, SchemaMode
from trader_domain.brain_pack import EvidencePack, pack_bytes
from trader_domain.brain_wire import (
    BrainCallRequest,
    BrainCallResult,
    LinkFrame,
    LinkVerb,
    encode_frame,
)
from trader_domain.canonical_json import canonical_bytes, loads_strict

_ROLE_CARD_FIELDS = 3


def _card_shape(value: object) -> bool:
    return (
        type(value) is tuple
        and len(value) == _ROLE_CARD_FIELDS
        and all(type(item) is str for item in value)
    )


class PromptBinding(NamedTuple):
    """Immutable native correlation facts; no prompt/output text or mutable DTO."""

    provider_id: str
    request_id: str
    cycle_id: str
    role: str
    account_id: str
    model_id: str
    deadline_utc_ns: int
    output_schema_id: str
    market_pack_sha256: str
    full_pack_sha256: str
    system_text_sha256: str
    user_text_sha256: str
    core_text_pair_v1_sha256: str
    request_frame_sha256: str
    card_version: str
    card_sha256: str


class _HeldPlan(NamedTuple):
    frame: bytes
    binding: PromptBinding
    validate: Callable[[BrainCallResult], Parsed | Abstain]


class PreparedCallPlan:
    """Factory-owned private plan; no caller-donated validator or transport."""

    __slots__ = ("_binding", "_context", "_frame")
    _binding: PromptBinding
    _context: PreparedGroundedContext
    _frame: bytes

    def __repr__(self) -> str:
        del self
        return "PreparedCallPlan()"


def _refuse(code: str) -> NoReturn:
    raise GroundingContractError(code)


def _existing_code(error: Exception) -> str:
    return (
        GroundingContractError(error.code).code
        if type(error) is GroundingContractError
        else "UNAVAILABLE"
    )


def _binding_for(
    context: PreparedGroundedContext, request: BrainCallRequest, frame: bytes, card: tuple[str, str]
) -> PromptBinding:
    view = context.inspection()
    return PromptBinding(
        view.provider_id,
        view.request_id,
        view.cycle_id,
        view.role,
        view.account_id,
        view.model_id,
        view.deadline_utc_ns,
        view.output_schema_id,
        view.market_pack_sha256,
        view.full_pack_canonical_sha256,
        view.system_text_utf8_sha256,
        view.user_text_utf8_sha256,
        hashlib.sha256(
            canonical_bytes({"system_text": request.system_text, "user_text": request.user_text})
        ).hexdigest(),
        hashlib.sha256(frame).hexdigest(),
        card[0],
        card[1],
    )


def _capture_plan(plan: PreparedCallPlan) -> tuple[str, _HeldPlan | None]:
    context = request = binding = frame = expected = None
    try:
        if type(plan) is not PreparedCallPlan:
            return "INPUT", None
        context, binding, frame = plan._context, plan._binding, plan._frame
        if not (
            type(context) is PreparedGroundedContext
            and type(binding) is PromptBinding
            and type(frame) is bytes
        ):
            return "INPUT", None
        request = context.outbound_request()
        expected = encode_frame(LinkFrame(LinkVerb.CALL_REQUEST, request))
        if frame != expected or binding != _binding_for(
            context, request, frame, (binding.card_version, binding.card_sha256)
        ):
            return "CONTEXT", None
        return "UNAVAILABLE", _HeldPlan(frame, binding, context.validate_result)
    except Exception as error:  # noqa: BLE001 -- Only original fixed codes survive this boundary.
        return _existing_code(error), None
    finally:
        del plan
        context = request = binding = frame = expected = None


def _make_plan(
    provider: ProviderId,
    request: BrainCallRequest,
    pack: EvidencePack,
    mode: SchemaMode,
    symbol: str | None,
    policy: GroundingPolicy,
    role_card: tuple[str, str, str],
) -> tuple[str, PreparedCallPlan | None]:
    held_pack = held_request = tree = context = frame = owner = None
    version: str | None = None
    card_text: str | None = None
    expected_hash: str | None = None
    stage = "INPUT"
    try:
        if not (
            type(provider) is ProviderId
            and type(request) is BrainCallRequest
            and type(pack) is EvidencePack
            and type(mode) is SchemaMode
            and type(policy) is GroundingPolicy
            and (symbol is None or type(symbol) is str)
            and _card_shape(role_card)
        ):
            return "INPUT", None
        version, card_text, expected_hash = role_card
        if (
            not version
            or not card_text
            or hashlib.sha256(card_text.encode("utf-8")).hexdigest() != expected_hash
        ):
            return "INPUT", None
        held_request = BrainCallRequest.model_validate(
            request.model_dump(mode="python", warnings="error"), strict=True
        )
        tree = pack.model_dump(mode="python", warnings="error")
        held_pack = EvidencePack.model_validate(tree, strict=True)
        tree = None
        # The original context checks the offered identity/ref before rendering;
        # a wrong template pack binding is never silently repaired by this factory.
        stage = "CONTEXT"
        context = prepare_grounded_context(
            provider, held_request, held_pack, mode=mode, symbol=symbol, policy=policy
        )
        stage = "RENDER"
        tree = held_request.model_dump(mode="python", warnings="error")
        tree["system_text"] = held_request.system_text + "\n" + card_text
        tree["user_text"] = canonical_bytes(
            {"evidence_pack": loads_strict(pack_bytes(EvidencePack.seal(as_of_exch_ms=held_pack.as_of_exch_ms, symbols=held_pack.symbols)))}
        ).decode("utf-8")
        held_request = BrainCallRequest.model_validate(tree, strict=True)
        tree = None
        context = prepare_grounded_context(
            provider, held_request, held_pack, mode=mode, symbol=symbol, policy=policy
        )
        frame = encode_frame(LinkFrame(LinkVerb.CALL_REQUEST, context.outbound_request()))
        owner = PreparedCallPlan()
        owner._binding = _binding_for(context, held_request, frame, (version, expected_hash))
        owner._context, owner._frame = context, frame
        return "UNAVAILABLE", owner  # noqa: TRY300 -- Return the completed held snapshot.
    except Exception as error:  # noqa: BLE001 -- Never export original models/parser text.
        return _existing_code(error) if stage == "CONTEXT" else "INPUT", None
    finally:
        del provider, request, pack, mode, symbol, policy, role_card
        held_pack = held_request = tree = context = frame = owner = None
        version = card_text = expected_hash = None


def prepare_call_plan(
    bound_provider: ProviderId,
    request: BrainCallRequest,
    pack: EvidencePack,
    *,
    mode: SchemaMode,
    symbol: str | None,
    policy: GroundingPolicy,
    role_card: tuple[str, str, str],
) -> PreparedCallPlan:
    """Capture a supplied full pack and pinned role card before any external effect.

    role_card is (version, exact supplied text, expected SHA-256 of that text).
    No C9 timeout or provider/account/model default is selected here.
    """
    code, answer = "UNAVAILABLE", None
    try:
        code, answer = _make_plan(bound_provider, request, pack, mode, symbol, policy, role_card)
    except Exception:  # noqa: BLE001 -- Raising shell holds no private checker/bound method.
        answer = None
    finally:
        del bound_provider, request, pack, mode, symbol, policy, role_card
    if answer is None:
        _refuse(code)
    return answer
