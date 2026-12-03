"""Closed native ARMING call DATA on the original request/journal path.

Selection metadata is supplied by Core's real HUMAN selection reader. It is not
current authority or an ArmingSheet. Missing native reader facts stay unavailable.
The ordinary FINAL, request codec and copied valid DATA semantics are unchanged.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Annotated, Self, cast

from pydantic import BaseModel, ConfigDict, Field, StrictInt, StrictStr, model_validator

from trader_domain.arming import (
    MAX_SHEET_ENTRIES,
    MAX_SHEET_EXCLUDED,
    MAX_VALID_MINUTES,
    MIN_VALID_MINUTES,
    SIZE_FACTOR_TEXTS,
    ArmSides,
    ArmState,
    ExclusionReason,
    RationaleCode,
    ScopeKind,
)
from trader_domain.brain_ids import MAX_INT64, Sha256Hex
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from trader_domain.brain_arming import ArmingCall
    from trader_domain.brain_catalog import ProviderId
    from trader_domain.brain_pack import EvidencePack
    from trader_domain.brain_wire import BrainCallRequest


class ArmingBookSelection(BaseModel):
    """The actual selected book/generation; explicit DATA, never a grant."""

    model_config = ConfigDict(frozen=True, strict=True, extra="forbid", hide_input_in_errors=True)
    book: RiskBook
    settings_generation: Annotated[StrictInt, Field(gt=0, le=MAX_INT64)]
    settings_record_hash: Sha256Hex
    settings_sha256: Sha256Hex


class ArmingCallScope(BaseModel):
    """Persisted companion of one original RISK or closed ARMING FINAL call."""

    model_config = ConfigDict(frozen=True, strict=True, extra="forbid", hide_input_in_errors=True)
    operation_record_hash: Sha256Hex
    selection: ArmingBookSelection
    annex_document: StrictStr
    risk_call_record_hash: Sha256Hex | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    @model_validator(mode="after")
    def _bounded_document(self) -> Self:
        from trader_domain.brain_arming import ARMING_ANNEX_MAX_BYTES  # noqa: PLC0415

        raw = self.annex_document.encode("utf-8")
        if not 0 < len(raw) <= ARMING_ANNEX_MAX_BYTES:
            raise ValueError("ARMING_ANNEX_TOO_LARGE")
        body = loads_strict(raw)
        if not isinstance(body, dict) or canonical_bytes(body) != raw:
            raise ValueError("ARMING_ANNEX_CANONICAL_REQUIRED")
        return self

    @classmethod
    def from_call(
        cls,
        call: ArmingCall,
        *,
        operation_record_hash: str,
        selection: ArmingBookSelection,
        risk_call_record_hash: str | None = None,
    ) -> Self:
        if call.book != selection.book:
            raise ValueError("ARMING_SELECTION_DIFFERS")
        return cls(
            operation_record_hash=operation_record_hash,
            selection=selection,
            annex_document=call.annex_document.decode("ascii"),
            risk_call_record_hash=risk_call_record_hash,
        )

    def restore_call(
        self, request: BrainCallRequest, *, provider: ProviderId, pack: EvidencePack
    ) -> ArmingCall:
        """Decode persisted external DATA through the unchanged compiler/constructors."""
        from trader_domain.arming_output import ArmingOutputContext  # noqa: PLC0415
        from trader_domain.brain_arming import (  # noqa: PLC0415
            ARMING_DATA_SEPARATOR,
            prepare_arming_call,
        )
        from trader_domain.brain_wire import BrainCallRequest  # noqa: PLC0415

        raw = self.annex_document.encode("ascii")
        body = cast("dict[str, object]", loads_strict(raw))
        suffix = ARMING_DATA_SEPARATOR + self.annex_document
        if not request.user_text.endswith(suffix):
            raise ValueError("ARMING_REQUEST_ANNEX_DIFFERS")
        refs = []
        for name in ("catalogue_lineages", "universe_symbols", "section_ids"):
            value = body.get(name)
            if not isinstance(value, list) or any(not isinstance(x, str) for x in value):
                raise ValueError("ARMING_REFERENCE_CONTEXT_DIFFERS")
            refs.append(frozenset(cast("list[str]", value)))
        context = ArmingOutputContext(pack.pack_ref, *refs)
        section = canonical_bytes(body.get("arming_section"))
        fields = {name: getattr(request, name) for name in BrainCallRequest.model_fields}
        fields["user_text"] = request.user_text[: -len(suffix)]
        original = BrainCallRequest.model_validate(fields, strict=True)
        call = prepare_arming_call(
            original,
            provider_id=provider,
            book=self.selection.book,
            pack=pack,
            arming_section_document=section,
            output_context=context,
        )
        if call.request != request or call.annex_document != raw:
            raise ValueError("ARMING_NATIVE_CONTEXT_DIFFERS")
        return call


def arming_schema_bytes() -> bytes:
    """Portable form of the already closed cc7 ArmingV1 field vocabulary."""

    def closed(properties: dict[str, object]) -> dict[str, object]:
        return {
            "type": "object",
            "properties": properties,
            "required": list(properties),
            "additionalProperties": False,
        }

    def member(values: list[str]) -> dict[str, object]:
        return {"type": "string", "enum": values}

    text: dict[str, object] = {"type": "string"}
    cited: dict[str, object] = {"type": "array", "items": text}
    entry = closed(
        {
            "lineage_id": text,
            "scope_kind": member([v.value for v in ScopeKind]),
            "scope_value": text,
            "state": member([v.value for v in ArmState]),
            "sides": member([v.value for v in ArmSides]),
            "size_factor": member(list(SIZE_FACTOR_TEXTS)),
            "valid_minutes": {
                "type": "integer",
                "minimum": MIN_VALID_MINUTES,
                "maximum": MAX_VALID_MINUTES,
            },
            "rationale_code": member([v.value for v in RationaleCode]),
            "data_used": cited,
        }
    )
    excluded = closed(
        {
            "symbol": text,
            "reason": member([v.value for v in ExclusionReason]),
            "data_used": cited,
        }
    )
    return canonical_bytes(
        closed(
            {
                "schema": member(["arming.v1"]),
                "pack_ref": text,
                "entries": {"type": "array", "items": entry, "maxItems": MAX_SHEET_ENTRIES},
                "excluded": {"type": "array", "items": excluded, "maxItems": MAX_SHEET_EXCLUDED},
                "disarm_all": {"type": "boolean"},
                "note": {"type": "string", "maxLength": 300},
            }
        )
    )
