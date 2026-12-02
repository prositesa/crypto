"""Paired read-only discussion routing on the original native owners.

Success uses the same verified journal owner; unavailable never means empty.
"""

from __future__ import annotations

import asyncio
import json
from typing import TYPE_CHECKING, Literal
from urllib.parse import parse_qsl

import pytest

from tests.unit.brain import test_readviews as history
from tests.unit.brain.pack_builders import AS_OF_MS
from tests.unit.dash import test_http_reads as reads
from tests.unit.dash.test_http_disable import PUBLIC_REFUSAL
from trader.agent.brain.readviews import BrainReadProjection
from trader_dash import app
from trader_dash.core import PortalCoreRefusedError
from trader_domain import brain_adminwire as aw
from trader_domain.brain_ids import cycle_id_of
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
            original_parse = parse_qsl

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


@pytest.mark.parametrize("book", [None, "PAPER", "SIMULATION"])
def test_verified_journal_history_reaches_native_and_paired_http_without_rebinding(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, book: Literal["PAPER", "SIMULATION"] | None
) -> None:
    async def run() -> None:
        async with reads.http_data(tmp_path, monkeypatch) as value:
            cookie, csrf = await value.pair()
            projection = BrainReadProjection(value.native.journal.replay())
            value.native.admin.bind_discussion_projection(projection)

            async def read_both() -> PortalDiscussionView:
                before = value.observation()
                native = await value.native.client.read_discussions(DiscussionRead())
                reply = await reads.exchange(value.application, PATH, cookie=cookie)
                assert reply.status == 200
                assert reply.headers[b"cache-control"] == b"no-store"
                assert json.loads(reply.body) == {
                    "projection": "private-discussion/v1",
                    "view": native.model_dump(mode="json"),
                }
                assert csrf.encode() not in reply.body
                assert value.observation() == before
                assert native.source_entry_count == projection.entry_count
                assert native.source_entry_count == len(value.native.journal.replay())
                assert native.source_tip_hash == projection.source_tip_hash
                assert native.source_tip_hash == value.native.journal.tip
                return native

            empty = await read_both()
            assert empty.total == 0
            assert empty.rows == ()
            record = history._legacy_decision(book)
            first = value.native.journal.append(record)
            initial = await read_both()
            assert initial.total == 1
            (row,) = initial.rows
            assert row.opening is None
            assert row.cycle_id == record.cycle_id
            assert row.decision is not None
            assert row.decision.source_record_hash == first.record_hash
            assert row.decision.at_utc_ns == record.at_utc_ns
            assert row.decision.version == (1 if book is None else 2)
            assert row.decision.book == book
            assert row.decision.published is None
            assert row.decision.episode_opened_record_hash is None
            assert row.decision.final_call_record_hash is None
            second_record = history._legacy_decision(book, cycle_id=cycle_id_of(AS_OF_MS + 600_000))
            second = value.native.journal.append(second_record)
            updated = await read_both()
            assert updated.total == 2
            assert tuple(item.cycle_id for item in updated.rows) == (
                record.cycle_id,
                second_record.cycle_id,
            )
            assert tuple(
                item.decision.source_record_hash
                for item in updated.rows
                if item.decision is not None
            ) == (first.record_hash, second.record_hash)
            assert initial.source_tip_hash != updated.source_tip_hash

    asyncio.run(run())
