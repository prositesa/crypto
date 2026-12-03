"""Closed PAPER metadata protocol; no financial facts or Clock are constructed."""

from __future__ import annotations

import pytest

from trader_domain import admin_wire
from trader_domain import portal_paper_events_wire as wire
from trader_domain.canonical_json import canonical_bytes
from trader_domain.contract_family import ContractVenue
from trader_domain.health_wire import FRAME_HEADER_BYTES, WireError
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueScope
from trader_domain.venues import VenueId


def request() -> wire.PaperAccountSubscribeV2:
    return wire.PaperAccountSubscribeV2(
        v=2,
        request_id="paper-metadata-test",
        verb="account.subscribe",
        book="PAPER",
        scope=VenueScope(
            book=RiskBook.PAPER, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M
        ),
    )


def framed(document: object) -> bytes:
    body = canonical_bytes(document)
    return len(body).to_bytes(FRAME_HEADER_BYTES, "big") + body


def test_subscription_ack_changes_and_heartbeat_reuse_original_account_update() -> None:
    selected = request()
    assert wire.decode_paper_subscribe(wire.encode_paper_subscribe(selected)) == selected
    acknowledgement = wire.paper_change_update(selected, seq=0, as_of_utc_ns=10, generation=7)
    assert isinstance(acknowledgement, admin_wire.AccountUpdate)
    assert (
        wire.decode_paper_update(admin_wire.encode_reply(acknowledgement), selected, expected_seq=0)
        == acknowledgement
    )
    assert wire.paper_update_generation(selected, acknowledgement, expected_seq=0) == 7
    # Raw UTC may move backwards; it is neither ordering nor an authority/freshness verdict.
    changed = wire.paper_change_update(selected, seq=1, as_of_utc_ns=9, generation=8)
    assert (
        wire.decode_paper_update(admin_wire.encode_reply(changed), selected, expected_seq=1)
        == changed
    )
    heartbeat = wire.paper_heartbeat_update(selected, seq=2, as_of_utc_ns=8)
    assert (
        wire.decode_paper_update(admin_wire.encode_reply(heartbeat), selected, expected_seq=2)
        == heartbeat
    )
    assert wire.paper_update_generation(selected, heartbeat, expected_seq=2) is None
    assert heartbeat.rows == ()
    with pytest.raises(WireError, match="ACK requires"):
        wire.paper_heartbeat_update(selected, seq=0, as_of_utc_ns=1)


@pytest.mark.parametrize(
    "attack", ["wrong_request", "wrong_scope", "extra_field", "gap", "empty_ack", "bool_generation"]
)
def test_external_metadata_fields_scope_and_gapless_sequence_are_closed(attack: str) -> None:
    selected = request()
    update = wire.paper_change_update(selected, seq=0, as_of_utc_ns=1, generation=1)
    document = update.model_dump(mode="json")
    if attack == "wrong_request":
        document["request_id"] = "other-metadata-request"
    elif attack == "wrong_scope":
        document["rows"][0][1][1] = "OKX"
    elif attack == "extra_field":
        document["rows"][0].append(["unowned", "DATA"])
    elif attack == "gap":
        document["seq"] = 2
    elif attack == "empty_ack":
        document["rows"] = []
    else:
        document["rows"][0][3][1] = True
    with pytest.raises(WireError):
        wire.decode_paper_update(framed(document), selected, expected_seq=0)


@pytest.mark.parametrize("attack", ["bool_version", "live_book", "live_scope", "actor"])
def test_external_subscription_never_infers_a_different_book_or_authority(attack: str) -> None:
    document = request().model_dump(mode="json")
    if attack == "bool_version":
        document["v"] = True
    elif attack == "live_book":
        document["book"] = "LIVE"
    elif attack == "live_scope":
        document["scope"]["book"] = "LIVE"
    else:
        document["actor"] = "HUMAN"
    with pytest.raises(WireError):
        wire.decode_paper_subscribe(framed(document))


@pytest.mark.parametrize("generation", [True, -1, 2**63])
def test_generation_uses_the_original_native_integer_boundary(generation: int) -> None:
    with pytest.raises(WireError):
        wire.paper_change_update(request(), seq=0, as_of_utc_ns=1, generation=generation)
