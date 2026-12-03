"""ClosedPAPER URI/correlation controls only; no backend or financial producer fake."""

from __future__ import annotations

import pytest

from tests.unit.domain.test_portal_paper_wire import PUBLIC_CUT_SHA256, page_request, public_page
from trader_dash import paper_account_http as http
from trader_domain import portal_paper_wire as wire
from trader_domain.canonical_json import canonical_bytes
from trader_domain.health_wire import WireError

_PAGE = "/api/v2/paper/accounts/snapshot"
_SCOPES = "/api/v2/paper/accounts/scopes"
_QUERY = b"venue_id=BINANCE&segment=USD_M&after_sequence=0&limit=64"


def test_explicit_native_scope_and_sql63_bigint_are_lossless() -> None:
    request = http.paper_account_http_query(
        _PAGE,
        _QUERY.replace(b"sequence=0", b"sequence=9223372036854775807"),
        request_id="http-paper",
    )
    assert isinstance(request.query, wire.PaperPageQueryV2)
    assert request.query.after_sequence == 9223372036854775807
    assert request.query.scope.model_dump(mode="json") == {
        "book": "PAPER",
        "venue_id": "BINANCE",
        "segment": "USD_M",
    }
    assert request.query.limit == 64
    assert request.query.expected_cut_sha256 is None


@pytest.mark.parametrize(
    "raw",
    [
        b"venue_id=BINANCE&segment=USD_M&after_sequence=0",
        _QUERY + b"&limit=1",
        _QUERY + b"&actor=HUMAN",
        _QUERY + b"&uid=1002",
        _QUERY + b"&max_source_bytes=1",
        _QUERY.replace(b"BINANCE", b"BYBIT"),
        _QUERY.replace(b"BINANCE", b"UNKNOWN"),
        _QUERY.replace(b"sequence=0", b"sequence=9223372036854775808"),
        _QUERY.replace(b"limit=64", b"limit=65"),
        _QUERY.replace(b"limit=64", b"limit=0"),
        _QUERY.replace(b"sequence=0", b"sequence=01"),
        _QUERY + b"&book=LIVE",
        _QUERY.replace(b"USD_M", b"%GG"),
        _QUERY + b"&expected_cut_sha256=" + b"A" * 64,
    ],
)
def test_no_default_scope_authority_budget_or_ambiguous_selector(raw: bytes) -> None:
    with pytest.raises(http.PaperAccountQueryError) as error:
        http.paper_account_http_query(_PAGE, raw, request_id="refused")
    assert error.value.args == ("PORTAL_PAPER_ACCOUNT_QUERY_REFUSED",)


def test_scopes_has_no_account_default_and_path_is_closed() -> None:
    request = http.paper_account_http_query(_SCOPES, b"", request_id="discovery")
    assert isinstance(request.query, wire.PaperScopesQueryV2)
    for path, raw in [
        (_SCOPES, b"venue_id=BINANCE"),
        (_PAGE, b""),
        (_PAGE + "/", _QUERY),
        ("/api/v2/paper/accounts/orders", _QUERY),
    ]:
        with pytest.raises(http.PaperAccountQueryError):
            http.paper_account_http_query(path, raw, request_id="refused")


def test_http_retains_exact_native_body_and_independent_request_binding() -> None:
    request = page_request()
    reply = wire.make_paper_account_reply(
        request, canonical_bytes(public_page()), cut_sha256=PUBLIC_CUT_SHA256
    )
    status, body = http.paper_account_http_response(request, reply)
    assert status == 200
    assert body == wire.encode_paper_account_reply(reply)[4:]
    with pytest.raises(WireError):
        http.paper_account_http_response(page_request(request_id="different"), reply)


@pytest.mark.parametrize(
    ("code", "status"),
    [
        ("BAD_REQUEST", 400),
        ("CURSOR_CHANGED", 409),
        ("LIMIT", 413),
        ("SOURCE_UNAVAILABLE", 503),
        ("PEER_REFUSED", 403),
    ],
)
def test_closed_peer_cursor_limit_and_absent_refusals_remain_bound(
    code: wire.PaperAccountRefusalCode, status: int
) -> None:
    request = page_request()
    reply = wire.PaperAccountRefusedV2(
        v=2,
        request_id=request.request_id,
        verb="refused",
        book="PAPER",
        query_sha256=request.query_sha256(),
        code=code,
    )
    actual, body = http.paper_account_http_response(request, reply)
    assert actual == status
    assert body == canonical_bytes(reply.model_dump(mode="json"))
    with pytest.raises(WireError):
        http.paper_account_http_response(page_request(expected="f" * 64), reply)
