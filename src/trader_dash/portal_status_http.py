"""Display the two original V1 status reads; no consent or readiness is inferred.

LIVE flags describe THIS Core process only. Risk rows are the original native
LIVE publication metadata, without reconstructed limits, NAV or guard facts.
"""

from typing import Final

from trader_domain import admin_wire as sw
from trader_domain.canonical_json import canonical_bytes
from trader_domain.health_wire import MAX_FRAME_BYTES
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_scope import ScopeKind
from trader_domain.risk_state import StateStatus
from trader_domain.venues import VenueId

type StatusRequest = sw.LiveStatusRequest | sw.RiskStatusRequest
type StatusResponse = sw.ReadReply | sw.RefusedReply

STATUS_READ_ROUTES: Final = frozenset({"/api/v2/system/live", "/api/v2/system/risk"})
_LIVE_FIELDS: Final = (
    "live_authorized",
    "stop_live_this_process",
    "emergency_this_process",
)
_RISK_FIELDS: Final = (
    "book",
    "scope",
    "venue_id",
    "durable",
    "status",
    "day_latched",
    "trip_count",
    "last_observed_ns",
)


class StatusReadError(ValueError):
    """The fixed external status projection refusal, without source text."""


def _require(*, condition: bool) -> None:
    if not condition:
        raise StatusReadError("PORTAL_SYSTEM_STATUS_REFUSED")


def status_http_query(path: str, raw: bytes, *, request_id: str) -> StatusRequest:
    """The route selects one original read; no HTTP selector can change its scope."""
    _require(condition=not raw and path in STATUS_READ_ROUTES)
    if path == "/api/v2/system/live":
        return sw.LiveStatusRequest(v=1, request_id=request_id, verb="live.status")
    return sw.RiskStatusRequest(v=1, request_id=request_id, verb="risk.status")


def validate_status_response(request: StatusRequest, response: StatusResponse) -> None:
    """Validate the original ordered projection, not a new status grammar."""
    _require(condition=type(request) in (sw.LiveStatusRequest, sw.RiskStatusRequest))
    _require(condition=type(response) in (sw.ReadReply, sw.RefusedReply))
    _require(condition=response.request_id == request.request_id)
    if isinstance(response, sw.RefusedReply):
        return
    _require(condition=response.verb == request.verb)
    if isinstance(request, sw.LiveStatusRequest):
        _require(condition=len(response.rows) == 1)
        row = response.rows[0]
        _require(condition=tuple(name for name, _value in row) == _LIVE_FIELDS)
        _require(condition=all(type(value) is bool for _name, value in row))
        return
    _require(condition=0 < len(response.rows) <= sw.MAX_ROWS)
    seen: set[tuple[str, str | None]] = set()
    for row in response.rows:
        _require(condition=tuple(name for name, _value in row) == _RISK_FIELDS)
        values = dict(row)
        scope, venue = values["scope"], values["venue_id"]
        _require(
            condition=values["book"] == RiskBook.LIVE.value
            and type(scope) is str
            and scope in tuple(item.value for item in ScopeKind)
            and (
                (scope == ScopeKind.AGGREGATE.value and venue is None)
                or (
                    scope == ScopeKind.VENUE.value
                    and type(venue) is str
                    and venue in tuple(item.value for item in VenueId)
                )
            )
            and type(values["durable"]) is bool
            and type(values["day_latched"]) is bool
            and type(values["status"]) is str
            and values["status"] in tuple(item.value for item in StateStatus)
            and type(values["trip_count"]) is int
            and values["trip_count"] >= 0
            and type(values["last_observed_ns"]) is int
            and values["last_observed_ns"] >= 0
        )
        # Type narrowing follows the checks rather than coercing source facts.
        if not isinstance(scope, str) or (venue is not None and not isinstance(venue, str)):
            raise StatusReadError("PORTAL_SYSTEM_STATUS_REFUSED")
        key = (scope, venue)
        _require(condition=key not in seen)
        seen.add(key)


def status_http_response(request: StatusRequest, response: StatusResponse) -> tuple[int, bytes]:
    validate_status_response(request, response)
    status = 200
    if isinstance(response, sw.RefusedReply):
        status = {
            sw.RefusalCode.PEER_REFUSED: 403,
            sw.RefusalCode.LIMIT: 413,
            sw.RefusalCode.BAD_REQUEST: 400,
        }.get(response.code, 503)
    body = canonical_bytes(
        {"projection": "private-system-status/v1", "data": response.model_dump(mode="json")}
    )
    if len(body) > MAX_FRAME_BYTES:
        return status_http_response(
            request,
            sw.RefusedReply(
                v=1, request_id=request.request_id, verb="refused", code=sw.RefusalCode.LIMIT
            ),
        )
    return status, body
