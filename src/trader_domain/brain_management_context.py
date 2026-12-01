"""Immutable semantic context for an original recovered MANAGEMENT request.

Core's existing authenticated runtime/check owner validates provider identity and
real arrival deadlines. This object only owns original request/pack DATA and the
strict review semantic check; it grants no order or retry authority.
"""

from collections.abc import Mapping

from trader_domain.brain_management import (
    ManagementPack,
    check_management_scope,
    native_management_pack,
)
from trader_domain.brain_outputs import (
    Abstain,
    BrainReason,
    Parsed,
    SchemaMode,
    parse_recorded_output,
)
from trader_domain.brain_wire import ManagementCallRequest, native_request
from trader_domain.manage_review import (
    ManagementPackedPosition,
    ReviewRefusal,
    ReviewV2,
    validate_management_review,
)


class PreparedManagementContext:
    __slots__ = ("_pack", "_request")

    def __init__(self, request: ManagementCallRequest, pack: ManagementPack) -> None:
        if type(request) is not ManagementCallRequest:
            raise ValueError("explicit management request required")
        held_request = native_request(request)
        if type(held_request) is not ManagementCallRequest:
            raise ValueError("explicit management request required")
        held_pack = native_management_pack(pack)
        check_management_scope(held_request.scope, held_pack)
        if held_request.user_text != held_pack.document.decode("ascii"):
            raise ValueError("management prompt must deliver the exact original pack")
        self._request, self._pack = held_request, held_pack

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
        try:
            text = raw.decode("utf-8") if type(raw) is bytes else raw
        except UnicodeError:
            return Abstain(BrainReason.INVALID_OUTPUT, "management answer is not UTF-8")
        request, pack = self.request, self.pack
        check_management_scope(request.scope, pack)
        parsed = parse_recorded_output(text, request.output_schema_id, mode=mode)
        if type(parsed) is not Parsed:
            return parsed
        if type(parsed.answer) is not ReviewV2:
            return Abstain(BrainReason.INVALID_OUTPUT, "management review schema required")
        answer = validate_management_review(parsed.answer, pack.pack_ref, self.index)
        if type(answer) is ReviewRefusal:
            return Abstain(BrainReason.UNGROUNDED_OUTPUT, "management review pack/version refused")
        return Parsed(parsed.schema_id, answer)
