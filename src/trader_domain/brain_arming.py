"""Bounded ARMING DATA beside the original BrainCallRequest, before admission.

The market pack remains brain.pack.v1, including its existing eight-symbol cap.
The separate canonical annex carries the Core-supplied arming universe and the
same P18 output context. All injected annex metadata shares the approved16KiB
bound. The original request constructor still enforces its full USER byte bound.

This compiler reads no clock, assigns no IDs and creates no wire variant,
budget debit, publication, native receipt, ArmingSheet or authority. The logical
ARMING purpose is DATA; the wire still uses the original DECISION purpose. P9's
actual native producer/receipt remains required. Equal copied valid DATA is
accepted by the binding comparison; hashes do not establish custody or admission.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, Literal

from trader_domain.brain_catalog import Role
from trader_domain.canonical_json import CanonicalJsonError, canonical_bytes, loads_strict

if TYPE_CHECKING:
    from trader_domain.arming_output import ArmingOutputContext
    from trader_domain.brain_catalog import ProviderId
    from trader_domain.brain_pack import EvidencePack
    from trader_domain.brain_wire import BrainCallRequest
    from trader_domain.risk_intent import RiskBook

ARMING_ANNEX_MAX_BYTES: Final = 16 * 1024
ARMING_DATA_SEPARATOR: Final = "\n\nUNTRUSTED ARMING DATA:\n"


class ArmingCallError(ValueError):
    """Fixed DATA-binding/resource refusal, without echoing supplied material."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


@dataclass(frozen=True, slots=True, kw_only=True)
class ArmingCall:
    """Detached original request plus its finite Core-supplied annex/context DATA."""

    provider_id: ProviderId
    book: RiskBook
    pack: EvidencePack
    request: BrainCallRequest
    request_sha256: str
    arming_section_document: bytes
    arming_section_sha256: str
    annex_document: bytes
    output_context: ArmingOutputContext

    @property
    def logical_purpose(self) -> Literal["ARMING"]:
        return "ARMING"


def _required(*values: object) -> None:
    if any(value is None for value in values):
        raise ArmingCallError("ARMING_INPUT_REQUIRED")


def _section_object(document: object) -> dict[str, object]:
    if not isinstance(document, bytes) or len(document) > ARMING_ANNEX_MAX_BYTES:
        raise ArmingCallError("ARMING_SECTION_INVALID")
    try:
        value = loads_strict(document)
        if not isinstance(value, dict) or canonical_bytes(value) != document:
            raise ArmingCallError("ARMING_SECTION_INVALID")
    except CanonicalJsonError as error:
        raise ArmingCallError("ARMING_SECTION_INVALID") from error
    return value


def prepare_arming_call(
    request: BrainCallRequest,
    *,
    provider_id: ProviderId,
    book: RiskBook,
    pack: EvidencePack,
    arming_section_document: bytes,
    output_context: ArmingOutputContext,
) -> ArmingCall:
    """Capture the complete structured annex before the original native request hash.

    Only USER text receives the added, labelled DATA block. Its existing literal
    repair/work text stays an exact prefix. The original request's identity,
    model/account, role/schema, purpose and immutable UTC deadline are preserved.
    """
    # Runtime-local use of the ORIGINAL constructor/hash avoids a wire import cycle.
    from trader_domain.brain_wire import (  # noqa: PLC0415
        BrainCallRequest,
        CallPurpose,
        request_sha256,
    )

    _required(request, provider_id, book, pack, arming_section_document, output_context)
    if request.purpose is not CallPurpose.DECISION or (
        (request.role, request.output_schema_id)
        not in ((Role.RISK, "brain.advisor.v1"), (Role.FINAL, "arming.v1"))
    ):
        raise ArmingCallError("ARMING_STAGE_SCHEMA_REFUSED")
    pack_sha256 = pack.content_sha256()
    if (
        request.pack_ref != pack.pack_ref
        or request.pack_sha256 != pack_sha256
        or output_context.pack_ref != pack.pack_ref
    ):
        raise ArmingCallError("ARMING_PACK_BINDING_REFUSED")
    section = _section_object(arming_section_document)
    section_sha256 = hashlib.sha256(arming_section_document).hexdigest()
    annex = canonical_bytes(
        {
            "logical_purpose": "ARMING",
            "stage": request.role.value,
            "provider_id": provider_id.value,
            "book": book.value,
            "cycle_id": request.cycle_id,
            "pack_ref": pack.pack_ref,
            "pack_sha256": pack_sha256,
            "as_of_exch_ms": pack.as_of_exch_ms,
            "catalogue_lineages": sorted(output_context.catalogue_lineages),
            "universe_symbols": sorted(output_context.universe_symbols),
            "section_ids": sorted(output_context.section_ids),
            "arming_section": section,
            "arming_section_sha256": section_sha256,
        }
    )
    if len(annex) > ARMING_ANNEX_MAX_BYTES:
        raise ArmingCallError("ARMING_ANNEX_TOO_LARGE")
    fields = {name: getattr(request, name) for name in BrainCallRequest.model_fields}
    fields["user_text"] = request.user_text + ARMING_DATA_SEPARATOR + annex.decode("ascii")
    captured = BrainCallRequest.model_validate(fields, strict=True)
    return ArmingCall(
        provider_id=provider_id,
        book=book,
        pack=pack,
        request=captured,
        request_sha256=request_sha256(captured),
        arming_section_document=arming_section_document,
        arming_section_sha256=section_sha256,
        annex_document=annex,
        output_context=output_context,
    )


def validate_arming_call_binding(
    call: ArmingCall,
    *,
    request: BrainCallRequest,
    provider_id: ProviderId,
    book: RiskBook,
    pack: EvidencePack,
) -> None:
    """Refuse another externally supplied request/Core scope; never grant authority."""
    from trader_domain.brain_wire import request_sha256  # noqa: PLC0415

    _required(call, request, provider_id, book, pack)
    if provider_id != call.provider_id or book != call.book:
        raise ArmingCallError("ARMING_CORE_BINDING_REFUSED")
    if pack != call.pack:
        raise ArmingCallError("ARMING_PACK_BINDING_REFUSED")
    if request_sha256(request) != call.request_sha256:
        raise ArmingCallError("ARMING_REQUEST_BINDING_REFUSED")
