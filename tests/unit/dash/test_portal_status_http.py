"""Closed external status projections over the original V1 models; no runtime claims."""

import json
from typing import Literal

import pytest

from trader_dash import core
from trader_dash import portal_status_http as status
from trader_domain import admin_wire as sw
from trader_domain.canonical_json import canonical_bytes
from trader_domain.health_wire import MAX_FRAME_BYTES


def query(
    kind: Literal["live", "risk"] = "live", identity: str = "status-read"
) -> status.StatusRequest:
    return status.status_http_query("/api/v2/system/" + kind, b"", request_id=identity)


def live_reply(request: status.StatusRequest) -> sw.ReadReply:
    return sw.ReadReply(
        v=1,
        request_id=request.request_id,
        verb="live.status",
        as_of_utc_ns=101,
        rows=(
            (
                ("live_authorized", False),
                ("stop_live_this_process", True),
                ("emergency_this_process", False),
            ),
        ),
    )


def risk_row(**changes: sw.Scalar) -> sw.Row:
    fields: dict[str, sw.Scalar] = {
        "book": "LIVE",
        "scope": "AGGREGATE",
        "venue_id": None,
        "durable": True,
        "status": "UNRESTORED",
        "day_latched": False,
        "trip_count": 0,
        "last_observed_ns": 2**80 + 17,
    }
    fields.update(changes)
    return tuple(fields.items())


def risk_reply(
    request: status.StatusRequest, rows: tuple[sw.Row, ...] | None = None
) -> sw.ReadReply:
    return sw.ReadReply(
        v=1,
        request_id=request.request_id,
        verb="risk.status",
        as_of_utc_ns=102,
        rows=(risk_row(),) if rows is None else rows,
    )


@pytest.mark.parametrize("kind", ["live", "risk"])
def test_only_two_original_empty_query_requests(kind: Literal["live", "risk"]) -> None:
    request = query(kind)
    assert request.v == 1
    assert request.verb == kind + ".status"
    assert sw.decode_request(sw.encode_request(request)) == request
    expected = frozenset({"/api/v2/system/live", "/api/v2/system/risk"})
    assert expected == status.STATUS_READ_ROUTES


@pytest.mark.parametrize("raw", [b"?", b"book=LIVE", b"ready=true", b"actor=HUMAN", b"&", b"\xff"])
def test_no_selector_can_supply_status_or_authority(raw: bytes) -> None:
    with pytest.raises(status.StatusReadError) as error:
        status.status_http_query("/api/v2/system/live", raw, request_id="bad-query")
    assert error.value.args == ("PORTAL_SYSTEM_STATUS_REFUSED",)


def test_unknown_status_path_refuses() -> None:
    with pytest.raises(status.StatusReadError):
        status.status_http_query("/api/v2/system/guard", b"", request_id="unknown")


@pytest.mark.parametrize("kind", ["live", "risk"])
def test_original_fields_nulls_and_native_integer_are_retained(
    kind: Literal["live", "risk"],
) -> None:
    request = query(kind)
    reply = live_reply(request) if kind == "live" else risk_reply(request)
    decoded = core._read_response(request, sw.encode_reply(reply))
    assert decoded == reply
    code, raw = status.status_http_response(request, reply)
    assert code == 200
    expected = {"projection": "private-system-status/v1", "data": reply.model_dump(mode="json")}
    assert raw == canonical_bytes(expected)
    assert json.loads(raw) == expected
    assert b"lva" not in raw
    assert b"readiness" not in raw
    if kind == "risk":
        assert dict(json.loads(raw)["data"]["rows"][0])["last_observed_ns"] == 2**80 + 17


@pytest.mark.parametrize(
    ("code", "http"),
    [
        (sw.RefusalCode.UNAVAILABLE, 503),
        (sw.RefusalCode.PEER_REFUSED, 403),
        (sw.RefusalCode.LIMIT, 413),
        (sw.RefusalCode.BAD_REQUEST, 400),
    ],
)
def test_original_refusals_stay_refusals(code: sw.RefusalCode, http: int) -> None:
    request = query()
    reply = sw.RefusedReply(v=1, request_id=request.request_id, verb="refused", code=code)
    assert core._read_response(request, sw.encode_reply(reply)) == reply
    actual, raw = status.status_http_response(request, reply)
    assert actual == http
    assert json.loads(raw)["data"] == reply.model_dump(mode="json")
    assert "rows" not in json.loads(raw)["data"]


@pytest.mark.parametrize("fault", ["missing", "extra", "order", "integer", "null", "empty", "two"])
def test_live_row_has_exactly_the_three_original_ordered_booleans(fault: str) -> None:
    request = query()
    original = live_reply(request)
    row = original.rows[0]
    rows: tuple[sw.Row, ...]
    if fault == "missing":
        rows = (row[:-1],)
    elif fault == "extra":
        rows = ((*row, ("ready", True)),)
    elif fault == "order":
        rows = (tuple(reversed(row)),)
    elif fault in {"integer", "null"}:
        rows = ((("live_authorized", 1 if fault == "integer" else None), *row[1:]),)
    elif fault == "empty":
        rows = ()
    else:
        rows = (row, row)
    malformed = sw.ReadReply(
        v=1, request_id=request.request_id, verb="live.status", as_of_utc_ns=101, rows=rows
    )
    with pytest.raises(core.PortalCoreRefusedError):
        core._read_response(request, sw.encode_reply(malformed))


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("book", "PAPER"),
        ("scope", "GLOBAL"),
        ("venue_id", "BINANCE"),
        ("durable", 1),
        ("status", "READY"),
        ("day_latched", None),
        ("trip_count", True),
        ("trip_count", -1),
        ("last_observed_ns", True),
        ("last_observed_ns", -1),
    ],
)
def test_risk_source_fields_keep_original_types_and_scope(field: str, value: sw.Scalar) -> None:
    request = query("risk")
    reply = risk_reply(request, (risk_row(**{field: value}),))
    with pytest.raises(core.PortalCoreRefusedError):
        core._read_response(request, sw.encode_reply(reply))


def test_risk_scope_identity_and_nonempty_publication_are_required() -> None:
    request = query("risk")
    for rows in ((), (risk_row(), risk_row()), (risk_row(scope="VENUE"),)):
        with pytest.raises(core.PortalCoreRefusedError):
            core._read_response(request, sw.encode_reply(risk_reply(request, rows)))
    reply = risk_reply(request, (risk_row(), risk_row(scope="VENUE", venue_id="BINANCE")))
    assert core._read_response(request, sw.encode_reply(reply)) == reply


def test_other_request_and_reply_families_are_not_status() -> None:
    request = query()
    for reply in (live_reply(query(identity="foreign")), risk_reply(query("risk"))):
        with pytest.raises(core.PortalCoreRefusedError):
            core._read_response(request, sw.encode_reply(reply))
    foreign = sw.DoneReply(
        v=1,
        request_id=request.request_id,
        verb="done",
        of=sw.AdminVerb.LIVE_STOP,
        audit_id=None,
        code=None,
    )
    with pytest.raises(core.PortalCoreRefusedError):
        core._read_response(request, sw.encode_reply(foreign))
    unbound = sw.RefusedReply(v=1, request_id=None, verb="refused", code=sw.RefusalCode.BAD_REQUEST)
    with pytest.raises(core.PortalCoreRefusedError):
        core._read_response(request, sw.encode_reply(unbound))


def test_original_read_permissions_remain_root_and_portal_only() -> None:
    for verb in (sw.AdminVerb.LIVE_STATUS, sw.AdminVerb.RISK_STATUS):
        assert sw.peer_may(verb, 0)
        assert sw.peer_may(verb, 1002)
        assert not sw.peer_may(verb, 1000)
        assert not sw.peer_may(verb, 1003)


def test_complete_http_wrapper_has_an_explicit_limit_refusal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    request = query("risk")
    reply = risk_reply(request, (risk_row(), risk_row(scope="VENUE", venue_id="BINANCE")))
    _code, original = status.status_http_response(request, reply)
    assert MAX_FRAME_BYTES == 262144
    # Engineering DATA boundary: the wrapper, not just the underlying frame, is charged.
    monkeypatch.setattr(status, "MAX_FRAME_BYTES", len(original) - 1)
    code, raw = status.status_http_response(request, reply)
    assert code == 413
    assert json.loads(raw)["data"]["code"] == "LIMIT"
    assert "rows" not in json.loads(raw)["data"]
    assert reply.rows == (risk_row(), risk_row(scope="VENUE", venue_id="BINANCE"))
