"""Pure selectors and JSON response for the existing paired PAPER account READ.

The HTTP owner retains zero-body admission, current pairing, peer and deadline checks.
Nothing in a browser query supplies a source budget, authority or default account.
"""

from __future__ import annotations

import re
from typing import Final
from urllib.parse import parse_qsl

from pydantic import ValidationError

from trader_domain.canonical_json import canonical_bytes
from trader_domain.contract_family import ContractVenue
from trader_domain.health_wire import MAX_FRAME_BYTES, WireError
from trader_domain.portal_paper_wire import (
    PaperAccountRefusedV2,
    PaperAccountReplyV2,
    PaperAccountRequestV2,
    PaperAccountResponseV2,
    PaperPageQueryV2,
    PaperScopesQueryV2,
    validate_paper_account_response,
)
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueScope
from trader_domain.venues import VenueId

PAPER_ACCOUNT_READ_ROUTES: Final = frozenset(
    {"/api/v2/paper/accounts/scopes", "/api/v2/paper/accounts/snapshot"}
)
# Engineering URI ceiling, separate from source bytes and native financial row grants.
MAX_PAPER_ACCOUNT_QUERY_BYTES: Final = MAX_FRAME_BYTES
_INTEGER: Final = re.compile(r"(?:0|[1-9][0-9]{0,18})", re.ASCII)
_HASH: Final = re.compile(r"[0-9a-f]{64}", re.ASCII)
_BAD_ESCAPE: Final = re.compile(rb"%(?![0-9a-fA-F]{2})")
_STATUS: Final = {
    "BAD_REQUEST": 400,
    "CURSOR_CHANGED": 409,
    "LIMIT": 413,
    "SOURCE_UNAVAILABLE": 503,
    "PEER_REFUSED": 403,
}


class PaperAccountQueryError(ValueError):
    def __init__(self) -> None:
        super().__init__("PORTAL_PAPER_ACCOUNT_QUERY_REFUSED")


def paper_account_http_query(path: str, raw: bytes, *, request_id: str) -> PaperAccountRequestV2:
    """Decode only explicit selectors; PAGE has no default scope, position or limit."""
    if path not in PAPER_ACCOUNT_READ_ROUTES or len(raw) > MAX_PAPER_ACCOUNT_QUERY_BYTES:
        raise PaperAccountQueryError
    if _BAD_ESCAPE.search(raw) is not None:
        raise PaperAccountQueryError
    try:
        if path.endswith("/scopes"):
            if raw:
                raise PaperAccountQueryError
            query = PaperScopesQueryV2(kind="SCOPES")
            return PaperAccountRequestV2(
                v=2, request_id=request_id, verb="account.snapshot", book="PAPER", query=query
            )
        pairs = parse_qsl(
            raw.decode("ascii"),
            keep_blank_values=True,
            strict_parsing=True,
            encoding="utf-8",
            errors="strict",
            max_num_fields=5,
        )
        fields: dict[str, str] = {}
        for name, text in pairs:
            if name in fields or name not in {
                "venue_id",
                "segment",
                "after_sequence",
                "limit",
                "expected_cut_sha256",
            }:
                raise PaperAccountQueryError
            fields[name] = text
        if not {"venue_id", "segment", "after_sequence", "limit"} <= fields.keys():
            raise PaperAccountQueryError
        if any(_INTEGER.fullmatch(fields[name]) is None for name in ["after_sequence", "limit"]):
            raise PaperAccountQueryError
        expected = fields.get("expected_cut_sha256")
        if expected is not None and _HASH.fullmatch(expected) is None:
            raise PaperAccountQueryError
        page = PaperPageQueryV2(
            kind="PAGE",
            scope=VenueScope(
                book=RiskBook.PAPER,
                venue_id=VenueId(fields["venue_id"]),
                segment=ContractVenue(fields["segment"]),
            ),
            after_sequence=int(fields["after_sequence"]),
            limit=int(fields["limit"]),
            expected_cut_sha256=expected,
        )
        return PaperAccountRequestV2(
            v=2, request_id=request_id, verb="account.snapshot", book="PAPER", query=page
        )
    except (UnicodeError, ValidationError, ValueError):
        raise PaperAccountQueryError from None


def paper_account_http_response(
    request: PaperAccountRequestV2, response: PaperAccountResponseV2
) -> tuple[int, bytes]:
    """Return the same typed envelope; the browser decodes original public bytes separately."""
    validate_paper_account_response(request, response)
    status = 200 if isinstance(response, PaperAccountReplyV2) else _STATUS[response.code]
    body = canonical_bytes(response.model_dump(mode="json"))
    if len(body) > MAX_FRAME_BYTES:
        if isinstance(response, PaperAccountRefusedV2):
            raise WireError("PAPER account refusal exceeds HTTP frame")
        refusal = PaperAccountRefusedV2(
            v=2,
            request_id=request.request_id,
            verb="refused",
            book="PAPER",
            query_sha256=request.query_sha256(),
            code="LIMIT",
        )
        return paper_account_http_response(request, refusal)
    return status, body
