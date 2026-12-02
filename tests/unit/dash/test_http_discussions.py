"""Paired read-only discussion routing on the original native owners.

Positive source binding awaits the shared owner hook; unavailable never means empty.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import pytest

from tests.unit.dash import test_http_reads as reads
from tests.unit.dash.test_http_disable import PUBLIC_REFUSAL
from trader_dash import app
from trader_dash.core import PortalCoreRefusedError
from trader_domain import brain_adminwire as aw
from trader_domain.brain_portal_view import DiscussionRead

if TYPE_CHECKING:
    from pathlib import Path

    from trader_domain.brain_portal_view import PortalDiscussionView

pytestmark = reads.pytestmark
PATH = "/api/v1/decisions"


def test_discussion_read_requires_original_pair_before_private_source_access(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            before = value.observation()
            reply = await reads.exchange(value.application, PATH)
            assert reply.status == 403
            assert reply.body == PUBLIC_REFUSAL
            assert value.observation() == before

    asyncio.run(run())


def test_absent_original_source_refuses_instead_of_returning_empty_history(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            cookie, csrf = await value.pair()
            before = value.observation()
            emitted: list[aw.AdminReply] = []
            original_encode = aw.encode_reply

            def encode(reply: aw.AdminReply) -> bytes:
                frame = original_encode(reply)
                emitted.append(reply)
                return frame

            with monkeypatch.context() as observation:
                observation.setattr(aw, "encode_reply", encode)
                with pytest.raises(PortalCoreRefusedError):
                    await value.native.client.read_discussions(DiscussionRead())
                reply = await reads.exchange(value.application, PATH, cookie=cookie)
            assert len(emitted) == 2
            for native_reply in emitted:
                assert isinstance(native_reply, aw.AdminRefusedV2)
                assert native_reply.code == "CAPABILITY_UNAVAILABLE"
            assert reply.status == 503
            assert reply.body == PUBLIC_REFUSAL
            assert reply.headers[b"cache-control"] == b"no-store"
            assert csrf.encode() not in reply.body
            assert value.observation() == before
            assert not value.native.client._busy
            generic = value.native.admin.handle(
                aw.AdminReadV2(v=2, request_id="legacy-discussion", verb="brain.discussion")
            )
            assert isinstance(generic, aw.AdminRefusedV2)
            assert generic.code == "CAPABILITY_UNAVAILABLE"

    asyncio.run(run())


@pytest.mark.parametrize(
    "query",
    [
        "limit=0",
        "limit=129",
        "limit=false",
        "limit=01",
        "limit=",
        "limit=1&limit=2",
        "unknown=1",
        "limit=1&stream=signin",
        "limit=%FF",
        "limit=%C0%AF",
        "limit=%ED%A0%80",
        "limit=%D9%A1",
    ],
)
def test_discussion_query_is_closed_before_core_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, query: str
) -> None:
    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            cookie, _csrf = await value.pair()
            before = value.observation()
            reply = await reads.exchange(value.application, PATH + "?" + query, cookie=cookie)
            assert reply.status == 400
            assert reply.body == PUBLIC_REFUSAL
            assert value.observation() == before

    asyncio.run(run())


@pytest.mark.parametrize("method", ["POST", "PUT", "DELETE", "HEAD"])
def test_discussion_route_grants_no_write_or_stream(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, method: str
) -> None:
    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            cookie, _csrf = await value.pair()
            before = value.observation()
            reply = await reads.exchange(value.application, PATH, cookie=cookie, method=method)
            assert reply.status == 405
            assert reply.body == PUBLIC_REFUSAL
            assert value.observation() == before

    asyncio.run(run())


def test_discussion_get_body_is_refused_without_source_effect(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            cookie, _csrf = await value.pair()
            before = value.observation()
            reply = await reads.exchange(value.application, PATH, cookie=cookie, body=b"{}")
            assert reply.status == 400
            assert reply.body == PUBLIC_REFUSAL
            assert value.observation() == before

    asyncio.run(run())


@pytest.mark.parametrize(
    ("query", "limit"), [("", 64), ("limit=1", 1), ("limit=128", 128), ("limit=%31%32%38", 128)]
)
def test_valid_discussion_limit_reaches_the_original_scalar_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, query: str, limit: int
) -> None:
    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            cookie, _csrf = await value.pair()
            before = value.observation()
            observed: list[int] = []
            original_read = value.native.client.read_discussions

            async def read(selected: DiscussionRead) -> PortalDiscussionView:
                observed.append(selected.limit)
                return await original_read(selected)

            with monkeypatch.context() as observation:
                observation.setattr(value.native.client, "read_discussions", read)
                reply = await reads.exchange(
                    value.application, PATH + ("?" + query if query else ""), cookie=cookie
                )
            assert observed == [limit]
            assert reply.status == 503  # No source binding is supplied by this original fixture.
            assert reply.body == PUBLIC_REFUSAL
            assert value.observation() == before

    asyncio.run(run())


def test_discussion_query_bound_precedes_the_original_utf8_parser(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            cookie, _csrf = await value.pair()
            parsed: list[int] = []
            original_parse = app.parse_qsl

            def parse(
                query: str,
                *,
                keep_blank_values: bool,
                strict_parsing: bool,
                encoding: str,
                errors: str,
            ) -> list[tuple[str, str]]:
                parsed.append(len(query))
                return original_parse(
                    query,
                    keep_blank_values=keep_blank_values,
                    strict_parsing=strict_parsing,
                    encoding=encoding,
                    errors=errors,
                )

            with monkeypatch.context() as observation:
                observation.setattr(app, "parse_qsl", parse)
                for length in (app._QUERY_BYTES, app._QUERY_BYTES + 1):
                    parsed.clear()
                    before = value.observation()
                    query = "limit=" + "1" * (length - len("limit="))
                    reply = await reads.exchange(
                        value.application, PATH + "?" + query, cookie=cookie
                    )
                    assert reply.status == 400
                    assert reply.body == PUBLIC_REFUSAL
                    assert value.observation() == before
                    assert parsed == ([length] if length == app._QUERY_BYTES else [])

    asyncio.run(run())
