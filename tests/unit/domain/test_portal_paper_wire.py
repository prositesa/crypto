"""PAPER transport DATA controls; no producer, Store, peer or financial runtime fake."""

from __future__ import annotations

import base64
import hashlib
from typing import TYPE_CHECKING

import pytest
from pydantic import ValidationError

from trader_domain import portal_paper_wire as wire
from trader_domain.admin_wire import VERB_RULES, AdminVerb, Confirmation, VerbKind
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.contract_family import ContractVenue
from trader_domain.health_wire import WireError
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueScope
from trader_domain.venues import VenueId

# Original P13 encoding-example.json SHA368e9e07; source_identity digest, not whole cut.
PUBLIC_CUT_SHA256 = "561a3277ffcd40a6fc9a411b83a2af5e28e682097cc41a0406f7037077761cb7"

if TYPE_CHECKING:
    from collections.abc import Mapping


def page_request(
    *, request_id: str = "paper-unit", expected: str | None = None
) -> wire.PaperAccountRequestV2:
    return wire.PaperAccountRequestV2(
        v=2,
        request_id=request_id,
        verb="account.snapshot",
        book="PAPER",
        query=wire.PaperPageQueryV2(
            kind="PAGE",
            scope=VenueScope(
                book=RiskBook.PAPER, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M
            ),
            after_sequence=0,
            limit=64,
            expected_cut_sha256=expected,
        ),
    )


def public_page() -> dict[str, object]:
    """Selected335ed9 fields and original P13 encoding golden; no producer/financial fake."""
    large = (1 << 63) - 1
    head = {
        "sequence": 7,
        "event_id": "a" * 64,
        "kind": "PAPER_TRANSITION_V1",
        "audit_sequence": 11,
        "audit_sha256": "b" * 64,
        "payload_sha256": "c" * 64,
        "revision": 2,
        "transition_sha256": "d" * 64,
    }
    financial = {
        "sequence": 8,
        "event_id": "1" * 64,
        "kind": "PAPER_FINANCIAL_V1",
        "audit_sequence": 12,
        "audit_sha256": "2" * 64,
        "payload_sha256": "3" * 64,
        "revision": None,
        "transition_sha256": None,
    }
    amount = {"value": "0." + "0" * 1021 + "1", "status": "KNOWN"}
    balance: dict[str, object] = {
        "venue_id": "BINANCE",
        "segment": "USD_M",
        "pool_id": "USDT",
        "asset": "USDT",
    }
    for name in [
        "wallet",
        "available_cash",
        "margin",
        "realized_pnl",
        "unrealized_pnl",
        "commissions",
        "funding",
    ]:
        balance[name] = amount
    return {
        "schema": "paper.account.page.v1",
        "book": "PAPER",
        "initialized": True,
        "cut": {
            "venue_id": "BINANCE",
            "segment": "USD_M",
            "source_sequence": 8,
            "financial_revision": 2,
            "financial_sha256": "e" * 64,
            "financial_as_of_utc_ns": large,
            "scope_head": head,
            "financial_source": financial,
            "coverage_complete": False,
            "audit_database": "paper.db",
            "audit_sequence": 12,
            "audit_sha256": "f" * 64,
        },
        "after_sequence": 0,
        "next_sequence": 8,
        "has_more": False,
        "balances": [balance],
        "positions": [],
        "orders": [],
        "fills": [],
        "results": [],
        "source_bytes": large,
        "source_budget_basis": "ORIGINAL_REPLAY_PAYLOAD_PREFIX",
    }


def raw_frame(document: Mapping[str, object]) -> bytes:
    body = canonical_bytes(document)
    return len(body).to_bytes(4, "big") + body


def test_existing_read_permission_stays_original_and_request_is_paper_only() -> None:
    rule = VERB_RULES[AdminVerb.ACCOUNT_SNAPSHOT]
    assert (rule.kind, rule.peers, rule.confirmation) == (
        VerbKind.READ,
        frozenset({0, 1002}),
        Confirmation.NONE,
    )
    request = page_request()
    assert wire.decode_paper_account_request(wire.encode_paper_account_request(request)) == request
    changed = request.model_dump(mode="json")
    changed["book"] = "LIVE"
    with pytest.raises(WireError):
        wire.decode_paper_account_request(raw_frame(changed))


def test_original_public_bytes_bigints_and_1024_character_amount_survive() -> None:
    request = page_request()
    body = canonical_bytes(public_page())
    reply = wire.make_paper_account_reply(request, body, cut_sha256=PUBLIC_CUT_SHA256)
    decoded = wire.decode_paper_account_reply(wire.encode_paper_account_reply(reply))
    assert isinstance(decoded, wire.PaperAccountReplyV2)
    wire.validate_paper_account_response(request, decoded)
    assert wire.paper_reply_body(decoded) == body
    assert decoded.body_sha256 == hashlib.sha256(body).hexdigest()
    assert loads_strict(body) == public_page()
    assert b'"source_bytes":9223372036854775807' in body
    assert b'"value":"0.' + b"0" * 1021 + b'1"' in body


@pytest.mark.parametrize("fault", ["request", "query", "body", "cut"])
def test_replies_cannot_cross_native_request_query_body_or_cut(fault: str) -> None:
    request = page_request(expected=PUBLIC_CUT_SHA256)
    reply = wire.make_paper_account_reply(
        request, canonical_bytes(public_page()), cut_sha256=PUBLIC_CUT_SHA256
    )
    document = reply.model_dump(mode="json")
    if fault == "request":
        document["request_id"] = "other-request"
        parsed = wire.decode_paper_account_reply(raw_frame(document))
        with pytest.raises(WireError):
            wire.validate_paper_account_response(request, parsed)
    else:
        field = {"query": "query_sha256", "body": "body_sha256", "cut": "cut_sha256"}[fault]
        document[field] = "f" * 64
        with pytest.raises(WireError):
            wire.decode_paper_account_reply(raw_frame(document))


@pytest.mark.parametrize("fault", ["book", "schema", "scope", "position", "authority"])
def test_transport_refuses_wrong_book_schema_scope_cursor_or_private_dump(fault: str) -> None:
    page = public_page()
    if fault in {"book", "schema"}:
        page[fault] = "LIVE" if fault == "book" else "FinancialCut"
    elif fault == "scope":
        cut = page["cut"]
        assert isinstance(cut, dict)
        cut["venue_id"] = "BYBIT"
    elif fault == "position":
        page["after_sequence"] = 1
    else:
        page["registered_authorities"] = []
    with pytest.raises(ValidationError):
        wire.make_paper_account_reply(
            page_request(), canonical_bytes(page), cut_sha256=PUBLIC_CUT_SHA256
        )


def test_scopes_are_only_actual_paper_scopes_and_known_empty_is_explicit() -> None:
    request = wire.PaperAccountRequestV2(
        v=2,
        request_id="scopes",
        verb="account.snapshot",
        book="PAPER",
        query=wire.PaperScopesQueryV2(kind="SCOPES"),
    )
    body = canonical_bytes({"schema": "paper.account.scopes.v1", "book": "PAPER", "scopes": []})
    reply = wire.make_paper_account_reply(request, body, cut_sha256=None)
    assert wire.paper_reply_body(reply) == body
    scope = {"book": "LIVE", "venue_id": "BINANCE", "segment": "USD_M"}
    with pytest.raises(ValidationError):
        wire.make_paper_account_reply(
            request,
            canonical_bytes(
                {"schema": "paper.account.scopes.v1", "book": "PAPER", "scopes": [scope]}
            ),
            cut_sha256=None,
        )


def test_oversized_source_is_refused_before_base64_allocation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    request = page_request()

    def forbidden(_value: bytes) -> bytes:
        raise AssertionError("oversized data reached Base64 allocation")

    monkeypatch.setattr(base64, "urlsafe_b64encode", forbidden)
    with pytest.raises(WireError, match="native allocation"):
        wire.make_paper_account_reply(
            request,
            b"x" * (wire.paper_payload_max_bytes(request) + 1),
            cut_sha256=PUBLIC_CUT_SHA256,
        )


def test_budget_uses_request_metadata_and_final_frame_stays_independent() -> None:
    short = page_request(request_id="a")
    long = page_request(request_id="a" * 64)
    assert wire.paper_payload_max_bytes(long) < wire.paper_payload_max_bytes(short)
    with pytest.raises(WireError):
        wire.decode_paper_account_reply((262145).to_bytes(4, "big") + b"x" * 262145)


def test_same_scope_new_public_cut_cannot_reuse_old_outer_hash() -> None:
    request = page_request(expected=PUBLIC_CUT_SHA256)
    reply = wire.make_paper_account_reply(
        request, canonical_bytes(public_page()), cut_sha256=PUBLIC_CUT_SHA256
    )
    page = public_page()
    cut = page["cut"]
    assert isinstance(cut, dict)
    cut["source_sequence"] = 9
    cut["financial_revision"] = 3
    cut["financial_sha256"] = "4" * 64
    financial = cut["financial_source"]
    assert isinstance(financial, dict)
    financial.update(
        sequence=9,
        event_id="5" * 64,
        audit_sequence=13,
        audit_sha256="6" * 64,
        payload_sha256="7" * 64,
    )
    page["next_sequence"] = 9
    body = canonical_bytes(page)
    document = reply.model_dump(mode="json")
    document["body_base64url"] = base64.urlsafe_b64encode(body).rstrip(b"=").decode("ascii")
    document["body_sha256"] = hashlib.sha256(body).hexdigest()
    assert isinstance(request.query, wire.PaperPageQueryV2)
    assert document["cut_sha256"] == request.query.expected_cut_sha256
    with pytest.raises(WireError):
        wire.decode_paper_account_reply(raw_frame(document))


def test_informational_delivery_ack_head_preserves_original_cut_digest() -> None:
    request = page_request(expected=PUBLIC_CUT_SHA256)
    page = public_page()
    cut = page["cut"]
    assert isinstance(cut, dict)
    cut["audit_sequence"] = 13
    cut["audit_sha256"] = "9" * 64
    body = canonical_bytes(page)
    reply = wire.make_paper_account_reply(request, body, cut_sha256=PUBLIC_CUT_SHA256)
    decoded = wire.decode_paper_account_reply(wire.encode_paper_account_reply(reply))
    assert isinstance(decoded, wire.PaperAccountReplyV2)
    wire.validate_paper_account_response(request, decoded)
    assert decoded.cut_sha256 == PUBLIC_CUT_SHA256
    assert wire.paper_reply_body(decoded) == body
