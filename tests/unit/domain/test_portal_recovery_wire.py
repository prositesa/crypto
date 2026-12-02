"""Original recovery codec and independent bounded V2 wire DATA; no source/peer authority."""

from __future__ import annotations

import hashlib
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest
from pydantic import ValidationError

from trader_domain import portal_recovery_wire as subject
from trader_domain.admin_wire import PortalRefusalCode
from trader_domain.canonical_json import canonical_bytes
from trader_domain.contract_family import ContractVenue
from trader_domain.health_wire import FRAME_HEADER_BYTES, MAX_FRAME_BYTES, WireError
from trader_domain.outage_model import (
    BootClass,
    OutageEvent,
    OutageEventKind,
    OutageRecord,
    OutageWindow,
)
from trader_domain.portal_recovery_wire import (
    RecoveryAuditCutV2,
    RecoveryCursorV2,
    RecoveryObservationRowV2,
    RecoveryQueryV2,
    RecoveryReadRefusedV2,
    RecoveryReadReplyV2,
    RecoveryReadRequestV2,
    decode_recovery_reply,
    decode_recovery_request,
    encode_recovery_reply,
    encode_recovery_request,
    validate_recovery_response,
)
from trader_domain.power_evidence import (
    RESTART_UNKNOWN,
    PowerStartEvidence,
    PowerUnknown,
    RestartEvidence,
)
from trader_domain.recovery_record import (
    RecoveryObservation,
    decode_recovery_observation,
    encode_recovery_observation,
    recovery_observation_payload,
)
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import GENESIS_HASH
from trader_domain.venue_models import VenueIncome, VenueScope
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from collections.abc import Mapping

_UNREAD = b'{"outage":null,"power":null,"publication_id":null,"recovery_id":"unread","v":1}'
_REQUEST_GOLDEN = (
    b'{"book":"PAPER","query":{"cursor":null,"limit":64},'
    b'"request_id":"recovery-unit","v":2,"verb":"recovery.observations"}'
)


def _frame(document: Mapping[str, object]) -> bytes:
    body = canonical_bytes(document)
    return len(body).to_bytes(FRAME_HEADER_BYTES, "big") + body


def _request(
    *, request_id: str = "recovery-unit", limit: int = 64, cursor: RecoveryCursorV2 | None = None
) -> RecoveryReadRequestV2:
    return RecoveryReadRequestV2(
        v=2,
        request_id=request_id,
        verb="recovery.observations",
        book="PAPER",
        query=RecoveryQueryV2(limit=limit, cursor=cursor),
    )


def _row(
    value: RecoveryObservation | None = None, *, outbox: int = 1, audit: int = 1
) -> RecoveryObservationRowV2:
    observation = RecoveryObservation(recovery_id="unread", power=None) if value is None else value
    payload = encode_recovery_observation(observation, max_bytes=MAX_FRAME_BYTES)
    return RecoveryObservationRowV2(
        outbox_sequence=outbox,
        event_id="b" * 64,
        audit_sequence=audit,
        audit_row_hash="c" * 64,
        audit_utc_ns=90,
        outbox_utc_ns=91,
        payload_sha256=hashlib.sha256(payload).hexdigest(),
        observation=observation,
    )


def _reply(
    rows: tuple[RecoveryObservationRowV2, ...] = (),
    *,
    request: RecoveryReadRequestV2 | None = None,
    cut: RecoveryAuditCutV2 | None = None,
    next_cursor: RecoveryCursorV2 | None = None,
) -> RecoveryReadReplyV2:
    actual = _request() if request is None else request
    original_cut = RecoveryAuditCutV2(audit_sequence=2, row_hash="a" * 64, outbox_sequence=4)
    return RecoveryReadReplyV2(
        v=2,
        request_id=actual.request_id,
        verb="recovery.observations",
        book="PAPER",
        query=actual.query,
        as_of_utc_ns=100,
        cut=original_cut if cut is None else cut,
        rows=rows,
        next_cursor=next_cursor,
    )


def _known(*, empty: bool = False) -> RecoveryObservation:
    large = 2**80 + 17
    window = OutageWindow(start_ms=large, end_ms=large + 1000)
    power = PowerStartEvidence(
        restart=RestartEvidence(BootClass.PROCESS_RESTART, window),
        crashes_in_hour=2**75 + 3,
        unknown=(),
    )
    income = VenueIncome(
        scope=VenueScope(
            book=RiskBook.PAPER, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M
        ),
        key=None,
        transaction_id="funding-opaque",
        income_type="FUNDING_FEE",
        asset="USDC",
        amount=Decimal("-0.000000000000000001"),
        event_time_ms=large + 1001,
    )
    outage = OutageRecord(
        boot_class=BootClass.PROCESS_RESTART,
        window=window,
        recovered_ms=large + 1100,
        protected_ms=large + 1000,
        gap_events=() if empty else (OutageEvent(OutageEventKind.FUNDING, income),),
        positions_before=None,
        positions_after=(),
    )
    return RecoveryObservation(
        recovery_id="opaque recovery",
        publication_id="opaque publication",
        power=power,
        outage=outage,
    )


def test_independent_request_and_empty_reply_goldens_retain_original_framing() -> None:
    request = _request()
    encoded = encode_recovery_request(request)
    assert encoded == len(_REQUEST_GOLDEN).to_bytes(4, "big") + _REQUEST_GOLDEN
    assert decode_recovery_request(encoded) == request
    cut = RecoveryAuditCutV2(audit_sequence=0, row_hash=GENESIS_HASH, outbox_sequence=0)
    reply = _reply(cut=cut)
    expected = (
        b'{"as_of_utc_ns":100,"book":"PAPER","cut":{"audit_sequence":0,'
        b'"outbox_sequence":0,"row_hash":"'
        + b"0"
        * 64
        + b'"},"next_cursor":null,"query":{"cursor":null,"limit":64},'
        b'"request_id":"recovery-unit","rows":[],"v":2,"verb":"recovery.observations"}'
    )
    assert encode_recovery_reply(reply) == len(expected).to_bytes(4, "big") + expected
    assert decode_recovery_reply(encode_recovery_reply(reply)) == reply
    validate_recovery_response(request, reply)


def test_native_unread_unknown_and_known_empty_facts_stay_distinct_and_lossless() -> None:
    unread = _row()
    assert encode_recovery_observation(unread.observation, max_bytes=262144) == _UNREAD
    assert b'"observation":' + _UNREAD in encode_recovery_reply(_reply((unread,)))
    unknown = RecoveryObservation(
        recovery_id="unknown",
        power=PowerStartEvidence(
            restart=RESTART_UNKNOWN,
            crashes_in_hour=None,
            unknown=(PowerUnknown.CRASH_LOG_FILE_REFUSED,),
        ),
    )
    known = _known(empty=True)
    reply = _reply((_row(unknown), _row(known, outbox=2)))
    parsed = decode_recovery_reply(encode_recovery_reply(reply))
    assert isinstance(parsed, RecoveryReadReplyV2)
    first, second = (row.observation for row in parsed.rows)
    assert first.power is not None
    assert first.power.crashes_in_hour is None
    assert first.power.restart == RESTART_UNKNOWN
    assert first.outage is None
    assert second.outage is not None
    assert second.outage.gap_events == ()
    assert second.outage.positions_before is None
    assert second.outage.positions_after == ()


def test_original_decimal_and_nested_large_integer_facts_do_not_gain_wire_bounds_or_float() -> None:
    value = _known()
    encoded = encode_recovery_reply(_reply((_row(value),)))
    assert b'"amount":"-0.000000000000000001"' in encoded
    assert str(2**80 + 17).encode() in encoded
    parsed = decode_recovery_reply(encoded)
    assert isinstance(parsed, RecoveryReadReplyV2)
    observation = parsed.rows[0].observation
    assert observation == value
    assert observation.power is not None
    assert observation.power.crashes_in_hour == 2**75 + 3
    assert observation.outage is not None
    assert observation.outage.gap_events is not None
    fact = observation.outage.gap_events[0].fact
    assert isinstance(fact, VenueIncome)
    assert fact.amount == Decimal("-0.000000000000000001")
    assert fact.event_time_ms == 2**80 + 1018


@pytest.mark.parametrize("target", ["observation", "power", "restart", "outage", "window"])
def test_untrusted_nested_extras_reach_original_codec_before_any_lossy_dataclass_parsing(
    target: str,
) -> None:
    original = _known()
    observation = recovery_observation_payload(original)
    selected = observation
    if target in {"power", "restart"}:
        child = observation["power"]
        assert isinstance(child, dict)
        selected = child
        if target == "restart":
            child = selected["restart"]
            assert isinstance(child, dict)
            selected = child
    elif target in {"outage", "window"}:
        child = observation["outage"]
        assert isinstance(child, dict)
        selected = child
        if target == "window":
            child = selected["window"]
            assert isinstance(child, dict)
            selected = child
    selected["unknown_extra"] = "must not vanish"
    row = {**_row(original).model_dump(mode="python"), "observation": observation}
    body = {**_reply().model_dump(mode="python"), "rows": [row]}
    with pytest.raises(WireError):
        decode_recovery_reply(_frame(body))


def test_trusted_encoding_uses_original_payload_without_a_decode_roundtrip(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    value = _known()
    row = _row(value)
    calls: list[bytes] = []
    original = decode_recovery_observation

    def observed(data: bytes, *, max_bytes: int) -> RecoveryObservation:
        calls.append(data)
        return original(data, max_bytes=max_bytes)

    monkeypatch.setattr(subject, "decode_recovery_observation", observed)
    encoded = encode_recovery_reply(_reply((row,)))
    assert calls == []
    decoded = decode_recovery_reply(encoded)
    assert isinstance(decoded, RecoveryReadReplyV2)
    assert decoded.rows[0].observation == value
    assert calls == [encode_recovery_observation(value, max_bytes=MAX_FRAME_BYTES)]


def test_equivalent_noncanonical_nested_decimal_cannot_be_normalized_away() -> None:
    encoded = encode_recovery_reply(_reply((_row(_known()),)))
    original = encoded[FRAME_HEADER_BYTES:]
    changed = original.replace(b'"amount":"-0.000000000000000001"', b'"amount":"-1E-18"')
    assert changed != original
    with pytest.raises(WireError):
        decode_recovery_reply(len(changed).to_bytes(FRAME_HEADER_BYTES, "big") + changed)


def test_same_dual_cut_allows_resource_reduction_and_opaque_duplicate_associations() -> None:
    cut = RecoveryAuditCutV2(audit_sequence=2, row_hash="a" * 64, outbox_sequence=4)
    cursor = RecoveryCursorV2(cut=cut, after_outbox_sequence=1, after_audit_sequence=1)
    request = _request(limit=1, cursor=cursor)
    value = RecoveryObservation(recovery_id="same opaque", publication_id="same opaque", power=None)
    row = _row(value, outbox=3, audit=2)
    next_cursor = RecoveryCursorV2(cut=cut, after_outbox_sequence=3, after_audit_sequence=2)
    reply = _reply((row,), request=request, cut=cut, next_cursor=next_cursor)
    validate_recovery_response(request, decode_recovery_reply(encode_recovery_reply(reply)))
    wider = _request(limit=64, cursor=cursor)
    duplicates = _reply((row, _row(value, outbox=4, audit=2)), request=wider, cut=cut)
    assert decode_recovery_reply(encode_recovery_reply(duplicates)) == duplicates


@pytest.mark.parametrize(
    "change",
    [
        {"limit": True},
        {"limit": 0},
        {"limit": 65},
        {"limit": 1.0},
        {"deadline_ns": 100},
        {"epoch": "fake"},
    ],
)
def test_query_rejects_non_native_resources_and_unowned_authority_fields(
    change: dict[str, object],
) -> None:
    with pytest.raises(ValidationError):
        RecoveryQueryV2.model_validate({"limit": 64, "cursor": None, **change})


@pytest.mark.parametrize(
    "change",
    [
        {"audit_sequence": True},
        {"audit_sequence": -1},
        {"outbox_sequence": 2**63},
        {"row_hash": "A" * 64},
        {"row_hash": "not-a-hash"},
    ],
)
def test_source_cut_native_integer_and_hash_bounds(change: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        RecoveryAuditCutV2.model_validate(
            {
                "audit_sequence": 2,
                "row_hash": "a" * 64,
                "outbox_sequence": 4,
                **change,
            }
        )


@pytest.mark.parametrize(
    "change",
    [
        {"v": True},
        {"v": 1},
        {"book": "LIVE"},
        {"verb": "learn.status"},
        {"request_id": ""},
        {"peer_uid": 1002},
        {"permission": True},
    ],
)
def test_request_family_version_book_and_extras_are_closed(change: dict[str, object]) -> None:
    with pytest.raises(WireError):
        decode_recovery_request(_frame({**_request().model_dump(mode="python"), **change}))


@pytest.mark.parametrize(
    "change",
    [
        {"rows": (_row(outbox=2), _row(outbox=1))},
        {"rows": (_row(outbox=1), _row(outbox=1))},
        {"rows": (_row(outbox=5),)},
        {"rows": (_row(audit=3),)},
        {"as_of_utc_ns": True},
        {"as_of_utc_ns": -1},
        {"as_of_utc_ns": 2**63},
    ],
)
def test_reply_rows_and_native_source_times_stay_within_exact_query_and_cuts(
    change: dict[str, object],
) -> None:
    with pytest.raises(ValidationError):
        RecoveryReadReplyV2.model_validate({**_reply().model_dump(mode="python"), **change})


def test_payload_hash_and_cursor_last_pair_cannot_be_cross_bound() -> None:
    row = _row()
    with pytest.raises(ValidationError):
        RecoveryObservationRowV2.model_validate(
            {**row.model_dump(mode="python"), "payload_sha256": "f" * 64}
        )
    cut = _reply().cut
    wrong = RecoveryCursorV2(cut=cut, after_outbox_sequence=2, after_audit_sequence=1)
    with pytest.raises(ValidationError):
        _reply((row,), next_cursor=wrong)
    cursor = RecoveryCursorV2(cut=cut, after_outbox_sequence=1, after_audit_sequence=1)
    with pytest.raises(ValidationError):
        _reply((row,), request=_request(cursor=cursor))
    changed = RecoveryAuditCutV2(audit_sequence=2, row_hash="d" * 64, outbox_sequence=4)
    with pytest.raises(ValidationError):
        _reply((_row(outbox=2),), request=_request(cursor=cursor), cut=changed)


@pytest.mark.parametrize(
    ("code", "detail"),
    [
        (PortalRefusalCode.UNAVAILABLE, "SOURCE_UNAVAILABLE"),
        (PortalRefusalCode.UNAVAILABLE, "CURSOR_CHANGED"),
        (PortalRefusalCode.LIMIT, "LIMIT"),
        (PortalRefusalCode.PEER_REFUSED, "PEER_REFUSED"),
        (PortalRefusalCode.BAD_REQUEST, "BAD_REQUEST"),
    ],
)
def test_refusal_keeps_explicit_family_and_original_code(
    code: PortalRefusalCode, detail: str
) -> None:
    refusal = RecoveryReadRefusedV2.model_validate(
        {
            "v": 2,
            "request_id": "recovery-unit",
            "verb": "refused",
            "request_verb": "recovery.observations",
            "book": "PAPER",
            "code": code,
            "detail": detail,
        }
    )
    assert decode_recovery_reply(encode_recovery_reply(refusal)) == refusal
    validate_recovery_response(_request(), refusal)
    with pytest.raises(ValidationError):
        RecoveryReadRefusedV2.model_validate(
            {**refusal.model_dump(mode="python"), "code": PortalRefusalCode.RATE_CAPPED}
        )
    foreign = {**refusal.model_dump(mode="python"), "request_verb": "account.balances"}
    with pytest.raises(WireError):
        decode_recovery_reply(_frame(foreign))


def test_response_correlation_rejects_cross_request_query_and_foreign_family() -> None:
    reply = _reply((_row(),))
    for request in (_request(request_id="other"), _request(limit=63)):
        with pytest.raises(WireError):
            validate_recovery_response(request, reply)
    for verb in ("learn.status", "account.balances", "recovery.unknown"):
        with pytest.raises(WireError):
            decode_recovery_reply(_frame({**reply.model_dump(mode="python"), "verb": verb}))


def test_frame_raw_header_length_canonical_and_eof_boundaries_are_original() -> None:
    raw = encode_recovery_request(_request())
    duplicate = b'{"v":2,"v":2}'
    for frame in (
        b"",
        raw[:3],
        raw[:-1],
        raw + b"trailing",
        b"\x00" * 4,
        (262145).to_bytes(4, "big"),
        len(duplicate).to_bytes(4, "big") + duplicate,
        len(_REQUEST_GOLDEN + b" ").to_bytes(4, "big") + _REQUEST_GOLDEN + b" ",
    ):
        with pytest.raises(WireError):
            decode_recovery_request(frame)


def test_exact_frame_edge_measures_envelope_and_refuses_extra_byte_without_truncation() -> None:
    def reply_for_size(size: int) -> RecoveryReadReplyV2:
        return _reply((_row(RecoveryObservation(recovery_id="x" * size, power=None)),))

    baseline = encode_recovery_reply(reply_for_size(1))
    size = 1 + 262144 - (len(baseline) - FRAME_HEADER_BYTES)
    edge = reply_for_size(size)
    encoded = encode_recovery_reply(edge)
    assert int.from_bytes(encoded[:4], "big") == 262144
    assert len(encoded) == 262148
    assert decode_recovery_reply(encoded) == edge
    over = reply_for_size(size + 1)
    with pytest.raises(WireError) as limit:
        encode_recovery_reply(over)
    assert limit.value.args == ("recovery frame size refused",)
    assert len(over.rows[0].observation.recovery_id) == size + 1
