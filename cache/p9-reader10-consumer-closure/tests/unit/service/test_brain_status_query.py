"""Actual Runtime/current producer with labelled installation DATA; no socket or role proof."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

import pytest

from tests.unit.brain.short_paths import tmp_path as tmp_path  # noqa: PLC0414
from tests.unit.service.test_brain_account_context import files as files  # noqa: PLC0414
from tests.unit.service.test_brain_account_status import status_files as status_files  # noqa: PLC0414
from tests.unit.service.test_brain_status_current import current_data as current_data  # noqa: PLC0414
from trader.agent.brain.runtime import RuntimeRefusedError
from trader.sys.service.brain_status_query import StatusCurrentQuery
from trader_domain.brain_wire import AccountStatusCheckV1
from trader_domain.canonical_json import canonical_bytes, loads_strict

if TYPE_CHECKING:
    from tests.unit.service.test_brain_account_status import Rig
    from tests.unit.service.test_brain_status_current import InstalledData
    from trader.sys.service.brain_status_current import CoreStatusCurrentProducer

type Data = tuple[Rig, CoreStatusCurrentProducer, InstalledData]


def body(data: Data) -> dict[str, object]:
    value = data[0]
    check = next(
        frame.body
        for session, frame in value.runtime._outbox
        if session is value.current and isinstance(frame.body, AccountStatusCheckV1)
    )
    return {
        "format": "brain.status-current.request.v1",
        "provider_id": value.current.provider_id.value,
        "start_nonce": value.current.hello.start_nonce,
        "nonce": "a" * 32,
        "check": check.model_dump(mode="json"),
    }


def frame(value: dict[str, object]) -> bytes:
    raw = canonical_bytes(value)
    return len(raw).to_bytes(4, "big") + raw


def assert_reply(data: Data, raw: bytes, nonce: str) -> None:
    assert 0 < int.from_bytes(raw[:4], "big") == len(raw) - 4 <= 4096
    reply = cast("dict[str, object]", loads_strict(raw[4:]))
    assert set(reply) == {"format", "nonce", "identity"}
    assert (reply["format"], reply["nonce"]) == ("brain.status-current.reply.v1", nonce)
    identity = cast("dict[str, object]", reply["identity"])
    assert (identity["session_id"], identity["account_id"], identity["start_nonce"]) == (
        data[0].sid,
        data[0].account,
        data[0].current.hello.start_nonce,
    )


def test_query_uses_actual_pending_owner_and_revalidates_each_request(current_data: Data) -> None:
    owner = StatusCurrentQuery(current_data[0].runtime, current_data[1])
    value = body(current_data)
    for nonce in ("a" * 32, "b" * 32):
        value["nonce"] = nonce
        raw = owner.query(canonical_bytes(value))
        assert_reply(current_data, raw, nonce)
    assert current_data[2].reads == 4


@pytest.mark.parametrize(
    "fault",
    [
        "extra",
        "nonce",
        "start",
        "operation",
        "context",
        "session",
        "account",
        "version",
        "provider",
        "canonical",
        "duplicate",
        "empty",
        "oversize",
    ],
)
def test_closed_codec_refuses_invalid_or_noncurrent_query(current_data: Data, fault: str) -> None:
    value = body(current_data)
    check = cast("dict[str, object]", value["check"])
    if fault == "extra":
        value["uid"] = 1120
    elif fault in {"nonce", "start"}:
        value["nonce" if fault == "nonce" else "start_nonce"] = "g" * 32
    elif fault in {"operation", "context"}:
        check["operation_id" if fault == "operation" else "context_sha256"] = "0" * 64
    elif fault in {"session", "account"}:
        key = "session_id" if fault == "session" else "account_id"
        old = cast("str", check[key])
        check[key] = old[:-1] + ("0" if old[-1] != "0" else "1")
    elif fault == "version":
        check["operation_version"] = True
    elif fault == "provider":
        value["provider_id"] = "not-a-provider"
    raw = canonical_bytes(value)
    if fault == "canonical":
        raw += b" "
    elif fault == "duplicate":
        raw = raw[:-1] + b',"nonce":"' + b"a" * 32 + b'"}'
    elif fault == "empty":
        raw = b""
    elif fault == "oversize":
        raw = b" " * 4097
    owner = StatusCurrentQuery(current_data[0].runtime, current_data[1])
    error = RuntimeRefusedError if fault == "session" else ValueError
    with pytest.raises(error):
        owner.query(raw)
    assert current_data[2].reads == 0
