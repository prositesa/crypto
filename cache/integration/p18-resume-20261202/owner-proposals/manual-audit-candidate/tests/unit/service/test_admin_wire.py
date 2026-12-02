"""P5 E17 core.sock admin schemas: the pinned verbs, the peer matrix and strict round trips."""

import json
from typing import cast

import pytest
from pydantic import ValidationError

from trader_domain import admin_wire
from trader_domain.admin_wire import (
    AccountSnapshotRequest,
    AccountSubscribeRequest,
    AccountUpdate,
    AdminReply,
    AdminRequest,
    AdminVerb,
    AuditVerifyRequest,
    Confirmation,
    DoneReply,
    EmergencyCancelEntriesRequest,
    EmergencyCloseOutRequest,
    EmergencyStopRequest,
    FillsListRequest,
    JournalTailRequest,
    LimitsSetRequest,
    LiveStatusRequest,
    LiveStopRequest,
    OrdersListRequest,
    ProtectionStatusRequest,
    ReadReply,
    ReconReportRequest,
    ReconResolveRequest,
    RefusalCode,
    RefusedReply,
    ReleaseSchemasRequest,
    RiskResumeRequest,
    RiskStatusRequest,
    SafeboxStatusRequest,
    VerbKind,
    decode_reply,
    decode_request,
    encode_reply,
    encode_request,
    peer_may,
    rule_of,
)
from trader_domain.canonical_json import canonical_bytes
from trader_domain.health_wire import FRAME_HEADER_BYTES, READ_ONLY_VERBS, WireError
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_state import TripKind
from trader_domain.venues import VenueId

REASON = "the venue answered again"


def frame(payload: dict[str, object]) -> bytes:
    body = canonical_bytes(payload)
    return len(body).to_bytes(FRAME_HEADER_BYTES, "big") + body


def test_the_verb_list_is_pinned_to_4_3_as_amended() -> None:
    assert [v.value for v in AdminVerb] == [
        "account.snapshot",
        "account.subscribe",
        "orders.list",
        "fills.list",
        "protection.status",
        "recon.report",
        "journal.tail",
        "live.status",
        "risk.status",
        "safebox.status",
        "live.stop",
        "emergency.stop",
        "emergency.close_all",
        "emergency.cancel_entries",
        "risk.resume",
        "limits.set",
        "recon.resolve",
        "release.schemas",
        "audit.verify",
    ]
    assert set(admin_wire.VERB_RULES) == set(AdminVerb)
    assert not {v.value for v in AdminVerb} & set(READ_ONLY_VERBS)


@pytest.mark.parametrize(
    "verb",
    [
        "live.go",  # AMENDMENT 5: the GO LIVE press is on the safe-box page
        "leverage.set",
        "margin.type",
        "position.mode",
        "asset.mode",
        "transfer",
        "withdraw",
        "credentials.set",
        "venue.key.add",
        "listenkey.get",
        "orders.manual.submit",
        "ai.intent",
    ],
)
def test_no_verb_exists_for_the_forbidden_paths(verb: str) -> None:
    assert rule_of(verb) is None
    with pytest.raises(WireError):
        decode_request(frame({"v": 1, "request_id": "r1", "verb": verb}))


def test_the_peer_matrix_is_exact() -> None:
    reads = {v for v, r in admin_wire.VERB_RULES.items() if r.kind is VerbKind.READ}
    assert len(reads) == 12
    expected = {verb: {0, 1002} for verb in AdminVerb}
    expected[AdminVerb.RELEASE_SCHEMAS] = {0}
    expected[AdminVerb.LIVE_STOP] = {0, 1002, 1003}
    expected[AdminVerb.EMERGENCY_STOP] = {0, 1002, 1003}
    assert {verb: set(rule.peers) for verb, rule in admin_wire.VERB_RULES.items()} == expected


@pytest.mark.parametrize("verb", list(AdminVerb))
@pytest.mark.parametrize("uid", [0, 1000, 1001, 1002, 1003, 1004, 1010, 65534])
def test_peer_may_follows_the_matrix_and_never_admits_the_trader(verb: AdminVerb, uid: int) -> None:
    allowed = peer_may(verb, uid)
    if uid == 1000:
        assert not allowed
    assert allowed == (uid in admin_wire.VERB_RULES[verb].peers)


def test_the_deploy_uid_only_stops() -> None:
    assert {v for v in AdminVerb if peer_may(v, 1003)} == {
        AdminVerb.LIVE_STOP,
        AdminVerb.EMERGENCY_STOP,
    }


def test_the_confirmations_follow_4_3() -> None:
    rules = admin_wire.VERB_RULES
    assert rules[AdminVerb.LIVE_STOP].confirmation is Confirmation.ONE_CLICK
    for verb in (
        AdminVerb.EMERGENCY_STOP,
        AdminVerb.EMERGENCY_CLOSE_ALL,
        AdminVerb.EMERGENCY_CANCEL_ENTRIES,
    ):
        assert rules[verb].confirmation is Confirmation.ONE_CONFIRMATION
    assert rules[AdminVerb.RISK_RESUME].confirmation is Confirmation.TYPED_REASON
    assert rules[AdminVerb.RECON_RESOLVE].confirmation is Confirmation.TYPED_REASON
    assert rules[AdminVerb.LIMITS_SET].confirmation is Confirmation.TYPED_CONFIRMATION


REQUESTS: list[AdminRequest] = [
    AuditVerifyRequest(v=1, request_id="r19", verb="audit.verify"),
    ReleaseSchemasRequest(v=1, request_id="r18", verb="release.schemas"),
    AccountSnapshotRequest(v=1, request_id="r1", verb="account.snapshot"),
    AccountSubscribeRequest(v=1, request_id="r2", verb="account.subscribe"),
    OrdersListRequest(v=1, request_id="r3", verb="orders.list", book=RiskBook.LIVE, limit=50),
    FillsListRequest(v=1, request_id="r4", verb="fills.list", book=RiskBook.PAPER, limit=1),
    ProtectionStatusRequest(v=1, request_id="r5", verb="protection.status"),
    ReconReportRequest(v=1, request_id="r6", verb="recon.report", venue=VenueId.BINANCE),
    JournalTailRequest(v=1, request_id="r7", verb="journal.tail", limit=500),
    LiveStatusRequest(v=1, request_id="r8", verb="live.status"),
    RiskStatusRequest(v=1, request_id="r9", verb="risk.status"),
    SafeboxStatusRequest(v=1, request_id="r10", verb="safebox.status"),
    LiveStopRequest(v=1, request_id="r11", verb="live.stop"),
    EmergencyStopRequest(v=1, request_id="r12", verb="emergency.stop", confirmed=True),
    EmergencyCloseOutRequest(v=1, request_id="r13", verb="emergency.close_all", confirmed=True),
    EmergencyCancelEntriesRequest(
        v=1, request_id="r14", verb="emergency.cancel_entries", confirmed=True
    ),
    RiskResumeRequest(
        v=1,
        request_id="r15",
        verb="risk.resume",
        book=RiskBook.LIVE,
        trip_id="T-LIVE-7",
        trip=TripKind.DATA_OUTAGE,
        reason=REASON,
    ),
    LimitsSetRequest(
        v=1,
        request_id="r16",
        verb="limits.set",
        key="risk.max_open_positions",
        value="3",
        typed="risk.max_open_positions",
    ),
    ReconResolveRequest(
        v=1,
        request_id="r17",
        verb="recon.resolve",
        book=RiskBook.LIVE,
        venue=VenueId.OKX,
        reason=REASON,
    ),
]


def test_every_verb_has_exactly_one_request_in_the_round_trip_set() -> None:
    assert sorted(r.verb for r in REQUESTS) == sorted(v.value for v in AdminVerb)


@pytest.mark.parametrize("request_", REQUESTS, ids=lambda r: r.verb)
def test_requests_round_trip_canonically(request_: AdminRequest) -> None:
    encoded = encode_request(request_)
    assert decode_request(encoded) == request_
    assert encode_request(decode_request(encoded)) == encoded


@pytest.mark.parametrize("request_", REQUESTS, ids=lambda r: r.verb)
def test_an_extra_field_or_another_version_is_refused(request_: AdminRequest) -> None:
    payload = json.loads(encode_request(request_)[FRAME_HEADER_BYTES:])
    with pytest.raises(WireError):
        decode_request(frame({**payload, "uid": 0}))
    with pytest.raises(WireError):
        decode_request(frame({**payload, "v": 2}))


@pytest.mark.parametrize(
    "verb", ["emergency.stop", "emergency.close_all", "emergency.cancel_entries"]
)
def test_a_one_confirmation_verb_needs_its_confirmation(verb: str) -> None:
    for confirmed in (False, None, 1, "true"):
        with pytest.raises(WireError):
            decode_request(
                frame({"v": 1, "request_id": "r1", "verb": verb, "confirmed": confirmed})
            )
    with pytest.raises(WireError):
        decode_request(frame({"v": 1, "request_id": "r1", "verb": verb}))


def test_a_typed_reason_is_required_and_bounded() -> None:
    base = {"v": 1, "request_id": "r1", "verb": "recon.resolve", "book": "LIVE", "venue": "OKX"}
    for reason in ("", "short", "x" * 281):
        with pytest.raises(WireError):
            decode_request(frame({**base, "reason": reason}))
    assert decode_request(frame({**base, "reason": "x" * 280})).verb == "recon.resolve"


def test_limits_set_needs_the_key_typed_again() -> None:
    with pytest.raises(ValidationError):
        LimitsSetRequest(v=1, request_id="r1", verb="limits.set", key="a.b", value="1", typed="a.c")


def test_noncanonical_frames_are_refused() -> None:
    body = b'{"verb": "live.stop", "v": 1, "request_id": "r1"}'
    with pytest.raises(WireError):
        decode_request(len(body).to_bytes(FRAME_HEADER_BYTES, "big") + body)


def test_replies_round_trip_and_hold_closed_codes_only() -> None:
    replies: list[AdminReply] = [
        ReadReply(
            v=1,
            request_id="r1",
            verb="orders.list",
            as_of_utc_ns=5,
            rows=((("client_id", "x1"), ("state", "ACKED"), ("qty", "0.5"), ("open", True)),),
        ),
        AccountUpdate(v=1, request_id="r2", verb="account.update", seq=0, as_of_utc_ns=6, rows=()),
        DoneReply(
            v=1,
            request_id="r3",
            verb="done",
            of=AdminVerb.LIVE_STOP,
            audit_id=None,
            code=RiskCode.LIVE_NOT_AUTHORIZED,
        ),
        RefusedReply(v=1, request_id=None, verb="refused", code=RefusalCode.PEER_REFUSED),
    ]
    for reply in replies:
        assert decode_reply(encode_reply(reply)) == reply
    payload = json.loads(encode_reply(replies[3])[FRAME_HEADER_BYTES:])
    with pytest.raises(WireError):
        decode_reply(frame({**payload, "code": "-2015 Invalid API-key"}))  # M5-84


def test_a_row_cannot_repeat_a_field_or_carry_a_float() -> None:
    with pytest.raises(ValidationError):
        ReadReply(
            v=1,
            request_id="r1",
            verb="risk.status",
            as_of_utc_ns=1,
            rows=((("a", 1), ("a", 2)),),
        )
    with pytest.raises(ValidationError):
        ReadReply(
            v=1,
            request_id="r1",
            verb="risk.status",
            as_of_utc_ns=1,
            rows=((("a", 1.5),),),  # type: ignore[arg-type]
        )


def _release_rows() -> tuple[admin_wire.Row, ...]:
    """Closed codec DATA only; these literals do not claim installed/native schema facts."""
    return (
        (
            ("database_name", "core.db"),
            ("version", 5),
            ("migration_name", "0005_order_machine.sql"),
            ("checksum", "a" * 64),
            ("schema_sha256", "b" * 64),
            ("observed_utc_ns", 11),
        ),
        (
            ("database_name", "market.db"),
            ("version", 5),
            ("migration_name", "0005_market.sql"),
            ("checksum", "c" * 64),
            ("schema_sha256", "d" * 64),
            ("observed_utc_ns", 12),
        ),
    )


def _release_payload() -> dict[str, object]:
    return {
        "v": 1,
        "request_id": "schema-pair",
        "verb": "release.schemas",
        "as_of_utc_ns": 13,
        "rows": _release_rows(),
    }


def test_release_schemas_original_codec_round_trip_keeps_exact_pair_and_fields() -> None:
    packet = frame(_release_payload())
    reply = decode_reply(packet)
    assert isinstance(reply, ReadReply)
    assert reply.rows == _release_rows()
    assert encode_reply(reply) == packet
    command = ReleaseSchemasRequest(v=1, request_id="schema-pair", verb="release.schemas")
    assert decode_request(encode_request(command)) == command
    rule = rule_of("release.schemas")
    assert rule is not None
    assert rule.kind is VerbKind.READ
    assert rule.peers == frozenset({0})
    assert rule.confirmation is Confirmation.NONE


@pytest.mark.parametrize("uid_value", [1000, 1001, 1002, 1003, -1, False, True, 0.0, "0", None])
def test_release_schemas_refuses_nonroot_and_nonnative_uid_data(uid_value: object) -> None:
    assert peer_may(AdminVerb.RELEASE_SCHEMAS, 0)
    assert not peer_may(AdminVerb.RELEASE_SCHEMAS, cast("int", uid_value))
    assert peer_may(AdminVerb.RELEASE_SCHEMAS, 0)


@pytest.mark.parametrize(
    ("field_index", "bad_value"),
    [
        (0, "paper.db"),
        (0, "market.db"),
        (0, None),
        (1, True),
        (1, False),
        (1, 0),
        (1, -1),
        (1, 2**63),
        (1, "5"),
        (1, None),
        (2, "../0005_order_machine.sql"),
        (2, "0006_order_machine.sql"),
        (2, "5_order_machine.sql"),
        (2, "0005_Order.sql"),
        (2, None),
        (3, "A" * 64),
        (3, "a" * 63),
        (3, "g" * 64),
        (3, None),
        (4, "b" * 65),
        (4, 5),
        (5, -1),
        (5, True),
        (5, "12"),
        (5, 2**63),
        (5, None),
    ],
)
def test_release_schemas_original_codec_refuses_bad_fact_field(
    field_index: int, bad_value: object
) -> None:
    assert isinstance(decode_reply(frame(_release_payload())), ReadReply)
    rows: list[list[tuple[str, object]]] = [list(row) for row in _release_rows()]
    field, _ = rows[0][field_index]
    rows[0][field_index] = field, bad_value
    with pytest.raises(WireError):
        decode_reply(frame({**_release_payload(), "rows": rows}))
    assert isinstance(decode_reply(frame(_release_payload())), ReadReply)


@pytest.mark.parametrize(
    "mutant",
    [
        "empty",
        "one",
        "three",
        "swapped",
        "duplicate-database",
        "reversed-fields",
        "duplicate-field",
        "missing-field",
        "extra-field",
    ],
)
def test_release_schemas_original_codec_refuses_nonexact_pair_structure(mutant: str) -> None:
    assert isinstance(decode_reply(frame(_release_payload())), ReadReply)
    original = _release_rows()
    rows: tuple[admin_wire.Row, ...]
    if mutant == "empty":
        rows = ()
    elif mutant == "one":
        rows = original[:1]
    elif mutant == "three":
        rows = (*original, original[0])
    elif mutant == "swapped":
        rows = (original[1], original[0])
    elif mutant == "duplicate-database":
        rows = (original[0], original[0])
    elif mutant == "reversed-fields":
        rows = (tuple(reversed(original[0])), original[1])
    elif mutant == "duplicate-field":
        rows = ((*original[0][:-1], original[0][0]), original[1])
    elif mutant == "missing-field":
        rows = (original[0][:-1], original[1])
    else:
        assert mutant == "extra-field"
        rows = ((*original[0], ("authority", False)), original[1])
    with pytest.raises(WireError):
        decode_reply(frame({**_release_payload(), "rows": rows}))
    assert isinstance(decode_reply(frame(_release_payload())), ReadReply)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("database_name", "core.db"),
        ("path", "/data/core.db"),
        ("version", 5),
        ("uid", 0),
        ("clock", 1),
        ("timeout_ms", 500),
        ("authority", False),
        ("rows", ()),
    ],
)
def test_release_schemas_request_refuses_caller_selected_facts(field: str, value: object) -> None:
    command = ReleaseSchemasRequest(v=1, request_id="schema-only", verb="release.schemas")
    payload = command.model_dump(mode="python")
    assert decode_request(frame(payload)) == command
    with pytest.raises(WireError):
        decode_request(frame({**payload, field: value}))
    assert decode_request(frame(payload)) == command
