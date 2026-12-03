"""Original paired HTTP through actual Core Unix IPC to the audited learning source.

The initial ordinary-UID HTTP fixture listener is retired before the original CoreServer
binds the learning dispatcher at the same socket. Its original client/security/ASGI path
is retained. Role constants are test DATA, not production native/factory acceptance.
"""

from __future__ import annotations

import asyncio
import json
import sys
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING
from urllib.parse import urlencode

import pytest

from tests.unit.dash import test_http_reads as reads
from tests.unit.dash.test_core_accounts import client_quiescent, reached
from tests.unit.domain.test_portal_learning_wire import request
from tests.unit.learn.runtime import test_gate_runtime as gate_cases
from tests.unit.learn.runtime.test_adapt_runtime import seed_component
from tests.unit.learn.runtime.test_gate_runtime import owner as owner  # noqa: PLC0414 -- Original Writer fixture.
from tests.unit.learn.runtime.test_learning_view import _register
from tests.unit.service.test_server_learning import (
    LargeProjectionApi,
    LearningCase,
    ObservedLearningApi,
    learning_case,
    source_state,
)
from trader_dash.portal_learning_http import (
    LEARNING_READ_PATH,
    MAX_LEARNING_QUERY_BYTES,
    learning_http_query,
    learning_http_response,
)
from trader_dash.security import PAIR_PATH, AdmissionRefusedError
from trader_domain.admin_wire import PortalRefusalCode
from trader_domain.portal_devices import token_digest
from trader_domain.portal_learning_wire import LearningReadRefusedV2

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from starlette.types import Message

    from trader.store.writer_thread import WriterThread

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="original Linux HTTP/Core IPC")


@asynccontextmanager
async def learning_http(
    tmp_path: Path,
    patch: pytest.MonkeyPatch,
    owner: WriterThread,
    *,
    api_factory: type[ObservedLearningApi] = ObservedLearningApi,
) -> AsyncIterator[tuple[reads.HTTPData, LearningCase]]:
    async with reads.http_data(tmp_path, patch) as value:
        await value.native.service.close()
        async with learning_case(
            tmp_path,
            patch,
            owner,
            transport=(value.native.path, value.native.client),
            api_factory=api_factory,
        ) as native:
            yield value, native


def test_only_original_native_learning_selectors_are_projected() -> None:
    assert LEARNING_READ_PATH == "/api/v2/learning/status"
    assert learning_http_query(b"", request_id="http-learning") == request(
        request_id="http-learning"
    )
    assert learning_http_query(
        b"after_run_id=" + b"a" * 64 + b"&gate_audit_highwater=17&limit=1",
        request_id="next-learning",
    ) == request(after="a" * 64, cut=17, limit=1, request_id="next-learning")


@pytest.mark.parametrize(
    "raw",
    [
        b"actor=HUMAN",
        b"book=LIVE",
        b"request_id=caller",
        b"cursor=invented",
        b"limit=1&limit=2",
        b"limit=0",
        b"limit=65",
        b"limit=-1",
        b"limit=01",
        b"limit=1.0",
        b"limit=true",
        b"gate_audit_highwater=9223372036854775808",
        b"gate_audit_highwater=-1",
        b"gate_audit_highwater=true",
        b"gate_audit_highwater=01",
        b"after_run_id=" + b"a" * 64,
        b"after_run_id=" + b"A" * 64 + b"&gate_audit_highwater=1",
        b"after_run_id=" + b"a" * 63 + b"&gate_audit_highwater=1",
        b"after_run_id=%GG",
        b"after_run_id=%FF",
        b"limit=%00",
        b"limit",
        b"x" * (MAX_LEARNING_QUERY_BYTES + 1),
    ],
)
def test_closed_query_refuses_extra_authority_bad_cursor_and_oversized_raw_input(
    raw: bytes,
) -> None:
    with pytest.raises(ValueError, match=r"^PORTAL_LEARNING_QUERY_REFUSED$"):
        learning_http_query(raw, request_id="rejected-learning")


@pytest.mark.parametrize(
    ("code", "detail", "status"),
    [
        (PortalRefusalCode.UNAVAILABLE, "SOURCE_UNAVAILABLE", 503),
        (PortalRefusalCode.PEER_REFUSED, "PEER_REFUSED", 403),
        (PortalRefusalCode.LIMIT, "LIMIT", 413),
        (PortalRefusalCode.BAD_REQUEST, "BAD_REQUEST", 400),
    ],
)
def test_native_refusals_remain_closed_http_refusals(
    code: PortalRefusalCode,
    detail: str,
    status: int,
) -> None:
    query = request()
    refused = LearningReadRefusedV2.model_validate(
        {
            "v": 2,
            "request_id": query.request_id,
            "verb": "refused",
            "code": code,
            "detail": detail,
        }
    )
    actual, body = learning_http_response(query, refused)
    assert actual == status
    payload = json.loads(body)
    assert payload["projection"] == "private-learning/v2"
    assert payload["data"]["verb"] == "refused"
    assert "page" not in payload["data"]


@pytest.mark.parametrize("populated", [False, True])
def test_actual_paired_http_reads_original_learning_without_audit_or_config_effect(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    owner: WriterThread,
    populated: bool,
) -> None:
    original = gate_cases.start(owner) if populated else None

    async def run() -> None:
        async with learning_http(tmp_path, monkeypatch, owner) as (value, native):
            cookie, _csrf = await value.pair()
            before = source_state(owner), value.observation()
            reply = await reads.exchange(value.application, LEARNING_READ_PATH, cookie=cookie)
            assert reply.status == 200
            assert reply.headers[b"cache-control"] == b"no-store"
            payload = json.loads(reply.body)
            assert payload["projection"] == "private-learning/v2"
            assert payload["data"]["query"] == {
                "after_run_id": "",
                "gate_audit_highwater": None,
                "limit": 64,
            }
            page = payload["data"]["page"]
            assert page["scanned_count"] == (1 if populated else 0)
            if original is None:
                assert page["runs"] == []
                assert page["gate_audit_highwater"] == 0
            else:
                assert page["runs"][0]["run_id"] == original.run.run_id
                assert page["runs"][0]["autopsy_ref"] is None
                assert page["runs"][0]["autopsy_reason"] == "EXACT_AUTOPSY_JOIN_UNAVAILABLE"
            assert len(native.api.calls) == 1
            assert native.admin.calls == []
            assert before == (source_state(owner), value.observation())
            await native.quiesce()
            client_quiescent(value.native.client)

    asyncio.run(run())


def test_native_cursor_cut_survives_new_gate_rows_while_current_adaptation_advances(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    owner: WriterThread,
) -> None:
    initial = (_register(owner, 1), _register(owner, 2))

    async def run() -> None:
        async with learning_http(tmp_path, monkeypatch, owner) as (value, native):
            cookie, _csrf = await value.pair()
            first = await reads.exchange(
                value.application, LEARNING_READ_PATH + "?limit=1", cookie=cookie
            )
            assert first.status == 200
            original = json.loads(first.body)["data"]["page"]
            assert original["has_more"]
            _register(owner, 3)
            manifest = seed_component(owner)
            before = source_state(owner)
            selectors = {
                "after_run_id": original["next_cursor"],
                "gate_audit_highwater": original["gate_audit_highwater"],
                "limit": 1,
            }
            reply = await reads.exchange(
                value.application,
                LEARNING_READ_PATH + "?" + urlencode(selectors),
                cookie=cookie,
            )
            assert reply.status == 200
            payload = json.loads(reply.body)["data"]
            assert payload["query"] == selectors
            page = payload["page"]
            assert page["gate_audit_highwater"] == original["gate_audit_highwater"]
            assert {row["run_id"] for row in (*original["runs"], *page["runs"])} == {
                row.run.run_id for row in initial
            }
            assert not page["has_more"]
            assert page["adaptation_current"]["manifest"]["adapt_set_id"] == manifest.adapt_set_id
            pointer = page["adaptation_current_pointer_audit"]
            assert pointer["sequence"] > page["gate_audit_highwater"]
            assert page["adaptation_current_control_event_audit"] == pointer
            assert source_state(owner) == before
            await native.quiesce()

    asyncio.run(run())


@pytest.mark.parametrize(
    ("attack", "expected"),
    [
        ("missing", 403),
        ("host", 400),
        ("cross_site", 403),
        ("post", 405),
        ("body", 400),
        ("length", 400),
        ("transfer", 400),
        ("query", 400),
        ("oversize_query", 400),
        ("revoked", 403),
    ],
)
def test_original_pair_host_origin_zero_body_and_closed_query_refuse_before_core(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    owner: WriterThread,
    attack: str,
    expected: int,
) -> None:
    async def run() -> None:
        async with learning_http(tmp_path, monkeypatch, owner) as (value, native):
            cookie, _csrf = await value.pair()
            if attack == "revoked":
                value.custody.revoke(token_digest(cookie.split("=", 1)[1]))
            headers = {
                "host": ((b"host", b"foreign-DATA"),),
                "cross_site": ((b"sec-fetch-site", b"cross-site"),),
                "length": ((b"content-length", b"2"),),
                "transfer": ((b"transfer-encoding", b"chunked"),),
            }.get(attack, ())
            target = LEARNING_READ_PATH
            if attack == "query":
                target += "?limit=65"
            elif attack == "oversize_query":
                target += "?" + "x" * (MAX_LEARNING_QUERY_BYTES + 1)
            before = source_state(owner), value.observation()
            reply = await reads.exchange(
                value.application,
                target,
                cookie=None if attack == "missing" else cookie,
                method="POST" if attack == "post" else "GET",
                body=b"{}" if attack == "body" else b"",
                headers=headers,
            )
            assert reply.status == expected
            assert b"scanned_count" not in reply.body
            assert native.api.calls == []
            assert before == (source_state(owner), value.observation())
            client_quiescent(value.native.client)

    asyncio.run(run())


def test_original_pairing_write_origin_and_same_origin_learning_get(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, owner: WriterThread
) -> None:
    async def run() -> None:
        async with learning_http(tmp_path, monkeypatch, owner) as (value, native):
            issued = value.custody.issue_pairing()
            before = source_state(owner), value.observation()
            reply = await reads.exchange(
                value.application,
                PAIR_PATH,
                method="POST",
                body=json.dumps({"code": issued.code}).encode("utf-8"),
                headers=(
                    (b"origin", b"https://foreign-DATA"),
                    (b"sec-fetch-site", b"same-origin"),
                    (b"content-type", b"application/json"),
                ),
            )
            assert reply.status == 403
            assert before == (source_state(owner), value.observation())
            assert native.api.calls == []
            cookie, _csrf = await value.pair()
            actual = await reads.exchange(
                value.application,
                LEARNING_READ_PATH,
                cookie=cookie,
                headers=(
                    (b"origin", b"https://172.31.0.2:8443"),
                    (b"sec-fetch-site", b"same-origin"),
                ),
            )
            assert actual.status == 200
            assert len(native.api.calls) == 1
            client_quiescent(value.native.client)
            await native.quiesce()

    asyncio.run(run())


@pytest.mark.parametrize("unavailable", [False, True])
def test_actual_source_unavailable_and_wire_cap_do_not_become_empty_http_success(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    owner: WriterThread,
    unavailable: bool,
) -> None:
    async def run() -> None:
        async with learning_http(
            tmp_path,
            monkeypatch,
            owner,
            api_factory=ObservedLearningApi if unavailable else LargeProjectionApi,
        ) as (value, native):
            cookie, _csrf = await value.pair()
            if unavailable:
                owner.close()
            reply = await reads.exchange(value.application, LEARNING_READ_PATH, cookie=cookie)
            assert reply.status == (503 if unavailable else 413)
            payload = json.loads(reply.body)["data"]
            assert payload["verb"] == "refused"
            assert payload["detail"] == ("SOURCE_UNAVAILABLE" if unavailable else "LIMIT")
            assert "page" not in payload
            client_quiescent(value.native.client)
            await native.quiesce()

    asyncio.run(run())


@pytest.mark.parametrize("ending", ["revoke", "cancel", "send_revoke"])
def test_paired_learning_postawait_and_send_recheck_retain_cleanup(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    owner: WriterThread,
    ending: str,
) -> None:
    gate_cases.start(owner)

    async def run() -> None:
        async with learning_http(tmp_path, monkeypatch, owner) as (value, native):
            cookie, _csrf = await value.pair()
            before = source_state(owner)
            sent: list[Message] = []

            async def send(message: Message) -> None:
                sent.append(message)
                if ending == "send_revoke" and message["type"] == "http.response.start":
                    value.custody.revoke(token_digest(cookie.split("=", 1)[1]))

            if ending == "send_revoke":
                with pytest.raises(AdmissionRefusedError):
                    await reads.exchange(
                        value.application,
                        LEARNING_READ_PATH,
                        cookie=cookie,
                        delivery=send,
                    )
                assert [message["type"] for message in sent] == ["http.response.start"]
            else:
                native.api.mode = "hold"
                pending = asyncio.create_task(
                    reads.exchange(
                        value.application,
                        LEARNING_READ_PATH,
                        cookie=cookie,
                        delivery=send,
                    )
                )
                try:
                    await reached(native.api.entered)
                    if ending == "revoke":
                        value.custody.revoke(token_digest(cookie.split("=", 1)[1]))
                    else:
                        pending.cancel()
                    native.api.release.set()
                    if ending == "cancel":
                        with pytest.raises(asyncio.CancelledError):
                            await pending
                        assert sent == []
                    else:
                        reply = await pending
                        assert reply.status == 403
                        assert b"scanned_count" not in reply.body
                    await reached(native.api.finished)
                finally:
                    native.api.release.set()
                    pending.cancel()
                    await asyncio.gather(pending, return_exceptions=True)
            assert source_state(owner) == before
            client_quiescent(value.native.client)
            await native.quiesce()

    asyncio.run(run())
