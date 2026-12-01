"""Immutable semantic context for an original recovered MANAGEMENT request.

Core's existing authenticated runtime/check owner validates provider identity and
real arrival deadlines. This object only owns original request/pack DATA and the
strict review semantic check; it grants no order or retry authority.
"""

from collections.abc import Mapping

from pydantic import TypeAdapter

from trader_domain.brain_ids import ManagementPackRef
from trader_domain.brain_management import (
    ManagementPack,
    check_management_scope,
    native_management_pack,
)
from trader_domain.brain_outputs import (
    Abstain,
    Parsed,
    SchemaMode,
    parse_recorded_output,
)
from trader_domain.brain_wire import BrainReason, ManagementCallRequest, native_request
from trader_domain.manage_review import (
    ManagementPackedPosition,
    ReviewRefusal,
    ReviewV2,
    ReviewV2Action,
    validate_management_review,
)
from trader_domain.management_horizon import ManagementOperationHorizonV1


def management_system_text(pack_ref: str) -> str:
    """The supplied original pack reference is visible to the actual CLI prompt."""
    reference = TypeAdapter(ManagementPackRef).validate_python(pack_ref, strict=True)
    return (
        f"Review the supplied recovered positions in management pack {reference}. "
        "Return one strict review.v2 JSON object with schema, pack_ref and positions. "
        f"Echo pack_ref {reference} and each answered trade_ref/state_ver exactly. "
        "Actions are HOLD, REDUCE, CLOSE, TIGHTEN_STOP, SET_TRAIL or RE_STUDY. "
        "Preserve UNKNOWN facts; do not invent history, ownership or deadlines. "
        "Your answer is a review request; actual Risk/OMS authority remains with Core."
    )


def management_result_of(
    pack: ManagementPack, raw: str | bytes, *, mode: SchemaMode = SchemaMode.NATIVE
) -> Parsed | Abstain:
    """One semantic kernel for receive and replay; no request or clock is invented."""
    held = native_management_pack(pack)
    try:
        text = raw.decode("utf-8") if isinstance(raw, bytes) else raw
    except UnicodeError:
        return Abstain(BrainReason.INVALID_OUTPUT, "management answer is not UTF-8")
    parsed = parse_recorded_output(text, "review.v2", mode=mode)
    if type(parsed) is not Parsed:
        return parsed
    if type(parsed.answer) is not ReviewV2:
        return Abstain(BrainReason.INVALID_OUTPUT, "management review schema required")
    answer = validate_management_review(parsed.answer, held.pack_ref, held.index)
    if isinstance(answer, ReviewRefusal):
        return Abstain(BrainReason.UNGROUNDED_OUTPUT, "management review pack/version refused")
    positions = {row.trade_ref: row for row in held.native_document().positions}
    for row in answer.positions:
        if (
            row.action not in {ReviewV2Action.HOLD, ReviewV2Action.RE_STUDY}
            and not positions[row.trade_ref].present.actionable
        ):
            return Abstain(
                BrainReason.UNGROUNDED_OUTPUT, "management present facts are unavailable"
            )
    return Parsed(parsed.schema_id, answer)


class PreparedManagementContext:
    __slots__ = ("_operation_horizon", "_pack", "_request")

    def __init__(
        self,
        request: ManagementCallRequest,
        pack: ManagementPack,
        *,
        operation_horizon: ManagementOperationHorizonV1 | None = None,
    ) -> None:
        if type(request) is not ManagementCallRequest:
            raise ValueError("explicit management request required")
        held_request = native_request(request)
        if type(held_request) is not ManagementCallRequest:
            raise ValueError("explicit management request required")
        held_pack = native_management_pack(pack)
        check_management_scope(held_request.scope, held_pack)
        if held_request.user_text != held_pack.document.decode("ascii"):
            raise ValueError("management prompt must deliver the exact original pack")
        if held_request.system_text != management_system_text(held_pack.pack_ref):
            raise ValueError("management instruction must bind the original pack reference")
        if operation_horizon is not None:
            operation_horizon = ManagementOperationHorizonV1.model_validate(
                operation_horizon.model_dump(mode="python", warnings="error"), strict=True
            )
            if (
                operation_horizon.original_request_ref != held_request.scope.original_request_ref
                or operation_horizon.deadline_utc_ns != held_request.deadline_utc_ns
            ):
                raise ValueError("management horizon and original request differ")
        self._operation_horizon = operation_horizon
        self._request, self._pack = held_request, held_pack

    @property
    def operation_horizon(self) -> ManagementOperationHorizonV1 | None:
        """Original supplied clock DATA; no expiry or native domain is inferred here."""
        return self._operation_horizon

    @property
    def request(self) -> ManagementCallRequest:
        held = native_request(self._request)
        if type(held) is not ManagementCallRequest:
            raise ValueError("explicit management request required")
        return held

    @property
    def pack(self) -> ManagementPack:
        return native_management_pack(self._pack)

    @property
    def index(self) -> Mapping[str, ManagementPackedPosition]:
        return self.pack.index

    def validate_result(
        self, raw: str | bytes, *, mode: SchemaMode = SchemaMode.NATIVE
    ) -> Parsed | Abstain:
        """Return checked semantic DATA; re-study remains its own explicit action."""
        request, pack = self.request, self.pack
        check_management_scope(request.scope, pack)
        return management_result_of(pack, raw, mode=mode)
