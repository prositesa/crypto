"""Closed paired learning GET selectors; native source cut and facts remain unchanged."""

from __future__ import annotations

import re
from typing import Final
from urllib.parse import parse_qsl

from pydantic import ValidationError

from trader_domain.admin_wire import PortalRefusalCode
from trader_domain.canonical_json import canonical_bytes
from trader_domain.health_wire import MAX_FRAME_BYTES
from trader_domain.portal_learning_wire import (
    LEARNING_PAGE_MAX,
    LearningQueryV2,
    LearningReadRefusedV2,
    LearningReadRequestV2,
    LearningReadResponseV2,
    validate_learning_response,
)

LEARNING_READ_PATH: Final = "/api/v2/learning/status"
MAX_LEARNING_QUERY_BYTES: Final = 65_536
_INTEGER: Final = re.compile(r"(?:0|[1-9][0-9]{0,18})", re.ASCII)
_BAD_ESCAPE: Final = re.compile(rb"%(?![0-9a-fA-F]{2})")


def _query_require(*, condition: bool) -> None:
    if not condition:
        raise ValueError("PORTAL_LEARNING_QUERY_REFUSED")


def learning_http_query(raw: bytes, *, request_id: str) -> LearningReadRequestV2:
    """Only the native after-run, historical highwater and page-size selectors exist."""
    if len(raw) > MAX_LEARNING_QUERY_BYTES or _BAD_ESCAPE.search(raw) is not None:
        raise ValueError("PORTAL_LEARNING_QUERY_REFUSED")
    try:
        pairs = parse_qsl(
            raw.decode("ascii"),
            keep_blank_values=True,
            strict_parsing=True,
            encoding="utf-8",
            errors="strict",
            max_num_fields=3,
        )
        fields: dict[str, object] = {
            "after_run_id": "",
            "gate_audit_highwater": None,
            "limit": LEARNING_PAGE_MAX,
        }
        seen: set[str] = set()
        for name, text in pairs:
            _query_require(condition=name in fields and name not in seen)
            seen.add(name)
            if name == "after_run_id":
                fields[name] = text
            else:
                _query_require(condition=_INTEGER.fullmatch(text) is not None)
                fields[name] = int(text)
        return LearningReadRequestV2(
            v=2,
            request_id=request_id,
            verb="learn.status",
            query=LearningQueryV2.model_validate(fields, strict=True),
        )
    except (UnicodeError, ValidationError, ValueError):
        raise ValueError("PORTAL_LEARNING_QUERY_REFUSED") from None


def learning_http_response(
    request: LearningReadRequestV2,
    response: LearningReadResponseV2,
) -> tuple[int, bytes]:
    validate_learning_response(request, response)
    status = 200
    if isinstance(response, LearningReadRefusedV2):
        status = {
            PortalRefusalCode.PEER_REFUSED: 403,
            PortalRefusalCode.LIMIT: 413,
            PortalRefusalCode.BAD_REQUEST: 400,
        }.get(response.code, 503)
    body = canonical_bytes(
        {"projection": "private-learning/v2", "data": response.model_dump(mode="json")}
    )
    if len(body) > MAX_FRAME_BYTES:
        # The entire original projection is retained or explicitly refused.
        return learning_http_response(
            request,
            LearningReadRefusedV2(
                v=2,
                request_id=request.request_id,
                verb="refused",
                code=PortalRefusalCode.LIMIT,
                detail="LIMIT",
            ),
        )
    return status, body
