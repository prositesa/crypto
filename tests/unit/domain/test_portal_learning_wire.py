"""Closed learning transport DATA; no stored source, HUMAN action or supplier acceptance."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from pydantic import ValidationError

from tests.unit.learn.test_adapt import manifest
from trader_domain.admin_wire import PortalRefusalCode
from trader_domain.canonical_json import canonical_bytes
from trader_domain.health_wire import FRAME_HEADER_BYTES, MAX_FRAME_BYTES, WireError
from trader_domain.portal_learning_wire import (
    LearningAdaptEventV2,
    LearningAuditRefV2,
    LearningPageV2,
    LearningQueryV2,
    LearningReadRefusedV2,
    LearningReadReplyV2,
    LearningReadRequestV2,
    decode_learning_reply,
    decode_learning_request,
    encode_learning_reply,
    encode_learning_request,
    validate_learning_response,
)

if TYPE_CHECKING:
    from collections.abc import Mapping


def request(
    *, after: str = "", cut: int | None = None, limit: int = 64, request_id: str = "learning-unit"
) -> LearningReadRequestV2:
    return LearningReadRequestV2(
        v=2,
        request_id=request_id,
        verb="learn.status",
        query=LearningQueryV2(after_run_id=after, gate_audit_highwater=cut, limit=limit),
    )


def page(**changes: object) -> LearningPageV2:
    return LearningPageV2.model_validate(
        {
            "runs": (),
            "next_cursor": "",
            "has_more": False,
            "scanned_count": 0,
            "gate_audit_highwater": 0,
            "captured_core_utc_ns": 100,
            "adaptation_current": None,
            "adaptation_current_pointer_audit": None,
            "adaptation_current_control_event_audit": None,
            "missing_reasons": (),
            "source_payload_bytes": 1024,
            "row_payload_budget_bytes": 262144,
            "page_payload_budget_bytes": 1048576,
            **changes,
        }
    )


def framed(value: Mapping[str, object]) -> bytes:
    body = canonical_bytes(value)
    return len(body).to_bytes(FRAME_HEADER_BYTES, "big") + body


def event_body(kind: str = "GENESIS") -> dict[str, object]:
    original = manifest()
    body: dict[str, object] = {
        "event_id": "chg_" + "0" * 26,
        "sequence": 1,
        "kind": kind,
        "control": {
            "freeze": "HOLD",
            "baseline_set_id": original.adapt_set_id,
            "safe_holds": [],
            "pins": [],
        },
    }
    if kind == "GENESIS":
        body.update(manifest_hash=original.digest(), after_config_version=1)
    elif kind == "FREEZE":
        body["command"] = {
            "command_id": "original-command",
            "rationale": "نص أصلي محايد",
            "target_set_id": None,
            "confirmation_ref": None,
            "change_ref": None,
        }
    return body


def test_exact_empty_query_reply_and_refusal_use_original_core_framing() -> None:
    query = request()
    assert decode_learning_request(encode_learning_request(query)) == query
    reply = LearningReadReplyV2(
        v=2, request_id=query.request_id, verb="learn.status", query=query.query, page=page()
    )
    assert decode_learning_reply(encode_learning_reply(reply)) == reply
    validate_learning_response(query, reply)
    refused = LearningReadRefusedV2(
        v=2,
        request_id=query.request_id,
        verb="refused",
        code=PortalRefusalCode.UNAVAILABLE,
        detail="SOURCE_UNAVAILABLE",
    )
    assert decode_learning_reply(encode_learning_reply(refused)) == refused


@pytest.mark.parametrize(
    "change",
    [
        {"limit": 0},
        {"limit": 65},
        {"limit": True},
        {"limit": 1.0},
        {"after_run_id": "not-an-original-run-id"},
        {"gate_audit_highwater": True},
        {"book": "LIVE"},
        {"cursor_hash": "a" * 64},
    ],
)
def test_query_is_native_bounded_and_does_not_invent_supplier_filters(
    change: dict[str, object],
) -> None:
    with pytest.raises(ValidationError):
        LearningQueryV2.model_validate({**request().query.model_dump(), **change})


def test_native_cursor_requires_and_retains_only_the_original_gate_highwater() -> None:
    with pytest.raises(ValidationError):
        request(after="a" * 64)
    query = request(after="a" * 64, cut=3)
    assert query.query.after_run_id == "a" * 64
    assert query.query.gate_audit_highwater == 3
    assert set(type(query.query).model_fields) == {"after_run_id", "gate_audit_highwater", "limit"}


def test_current_adaptation_audits_may_be_newer_than_the_historical_gate_cut() -> None:
    current = LearningAuditRefV2(sequence=2, row_hash="a" * 64, utc_ns=200, database_name="core.db")
    value = page(
        adaptation_current_pointer_audit=current, adaptation_current_control_event_audit=current
    )
    assert value.gate_audit_highwater == 0
    assert value.adaptation_current_pointer_audit == current
    assert value.adaptation_current_control_event_audit == current


@pytest.mark.parametrize("operation", [False, True])
def test_native_genesis_documents_remain_closed_and_lossless(operation: bool) -> None:
    body = event_body()
    if operation:
        body["operation_id"] = "original-genesis-operation"
    event = LearningAdaptEventV2.model_validate_json(canonical_bytes(body), strict=True)
    assert event.model_dump(mode="json") == body
    assert "human_request" not in event.model_dump(mode="json")
    body["unknown"] = "must not be silently discarded"
    with pytest.raises(ValidationError):
        LearningAdaptEventV2.model_validate_json(canonical_bytes(body), strict=True)


def test_closed_original_human_event_join_is_data_and_must_match_exactly() -> None:
    body = event_body("FREEZE")
    stored = {
        **body,
        "human_request": {"event": body, "target_set_id": None},
        "authorization_audit_seq": 2,
    }
    event = LearningAdaptEventV2.model_validate_json(canonical_bytes(stored), strict=True)
    assert event.model_dump(mode="json") == stored
    assert event.human_request is not None
    assert event.human_request.event.command is not None
    assert event.human_request.event.command.rationale == "نص أصلي محايد"
    changed = {**stored, "human_request": {"event": event_body("SAFE_HOLD"), "target_set_id": None}}
    with pytest.raises(ValidationError):
        LearningAdaptEventV2.model_validate_json(canonical_bytes(changed), strict=True)


def test_wire_refuses_foreign_context_duplicate_keys_and_frame_boundary_failures() -> None:
    query = request()
    reply = LearningReadReplyV2(
        v=2, request_id=query.request_id, verb="learn.status", query=query.query, page=page()
    )
    with pytest.raises(WireError):
        validate_learning_response(request(request_id="foreign"), reply)
    with pytest.raises(WireError):
        validate_learning_response(request(limit=63), reply)
    for changed in ({"v": True}, {"actor": "HUMAN"}, {"deadline_ns": 1}):
        with pytest.raises(WireError):
            decode_learning_request(framed({**query.model_dump(mode="json"), **changed}))
    duplicate = b'{"v":2,"v":2}'
    with pytest.raises(WireError):
        decode_learning_request(len(duplicate).to_bytes(FRAME_HEADER_BYTES, "big") + duplicate)
    with pytest.raises(WireError):
        decode_learning_reply(encode_learning_reply(reply) + b"extra")
    with pytest.raises(WireError):
        decode_learning_reply((MAX_FRAME_BYTES + 1).to_bytes(FRAME_HEADER_BYTES, "big"))


def test_oversized_transport_data_refuses_instead_of_truncating_fields() -> None:
    query = request()
    reasons = tuple("protocol-size-control-" + "x" * 130 for _ in range(2000))
    original = page(missing_reasons=reasons)
    reply = LearningReadReplyV2(
        v=2, request_id=query.request_id, verb="learn.status", query=query.query, page=original
    )
    with pytest.raises(WireError, match="frame size refused"):
        encode_learning_reply(reply)
    assert reply.page.missing_reasons == reasons
