"""Actual learning Writer/Core/Unix/client chain; ordinary expected role IDs are DATA.

No peer/authentication function is replaced. These controls do not qualify production
UIDs, TLS, the native factory or a supplier producer; all records use original audited
P14 fixture operations and the existing Core Writer.
"""

from __future__ import annotations

import asyncio
import os
import sys
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from types import MappingProxyType
from typing import TYPE_CHECKING, Literal

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.admin_api.test_portal_learning import LargeWireCenter
from tests.unit.dash.test_core_accounts import client_quiescent, reached
from tests.unit.domain.test_portal_learning_wire import request
from tests.unit.learn.runtime import test_gate_runtime as gate_cases
from tests.unit.learn.runtime.test_adapt_runtime import seed_component
from tests.unit.learn.runtime.test_gate_runtime import owner as owner  # noqa: PLC0414 -- Original Writer fixture.
from tests.unit.learn.runtime.test_learning_view import _register
from tests.unit.service.test_server import FakePublicHub, health
from tests.unit.service.test_server_accounts import AdminSpy, exchange
from trader.admin.api import portal_learning as learning_api
from trader.learn.view import LearningCenter
from trader.store.audit_db import AuditLog
from trader.store.repos.learn_view import LearnViewRepository
from trader.sys.service import server
from trader_dash import core
from trader_domain import admin_wire
from trader_domain import health_wire as hw
from trader_domain import portal_learning_wire as plw
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_MS, ManualClock

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from trader.store.connection import WriterConnection
    from trader.store.writer_thread import WriterThread

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="original Linux Unix IPC")
_WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
_WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS


def source_state(owner: WriterThread) -> tuple[object, ...]:
    def read(writer: WriterConnection) -> tuple[object, ...]:
        return (
            AuditLog(writer, owner.clock).head(),
            tuple(writer.query("SELECT * FROM config ORDER BY key,version")),
        )

    return owner.call(read, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


class ObservedLearningApi(learning_api.PortalLearningReadApi):
    def __init__(self, owner: WriterThread) -> None:
        super().__init__(LearningCenter(LearnViewRepository(owner)))
        self.calls: list[tuple[int, plw.LearningReadRequestV2, int]] = []
        self.entered, self.release, self.finished, self.cancelled = (
            asyncio.Event(),
            asyncio.Event(),
            asyncio.Event(),
            asyncio.Event(),
        )
        self.mode: Literal["source", "hold", "late"] = "source"

    async def handle(
        self, uid: int, query: plw.LearningReadRequestV2, *, deadline_ns: int
    ) -> plw.LearningReadResponseV2:
        self.calls.append((uid, query, deadline_ns))
        self.entered.set()
        try:
            if self.mode != "source":
                try:
                    await reached(self.release)
                except asyncio.CancelledError:
                    if self.mode != "late":
                        raise
                    self.cancelled.set()
                    await reached(self.release)
            return await super().handle(uid, query, deadline_ns=deadline_ns)
        finally:
            self.finished.set()


class LateProjectionApi(ObservedLearningApi):
    projected: plw.LearningReadReplyV2 | None = None

    async def handle(
        self, uid: int, query: plw.LearningReadRequestV2, *, deadline_ns: int
    ) -> plw.LearningReadResponseV2:
        result = await super().handle(uid, query, deadline_ns=deadline_ns)
        assert isinstance(result, plw.LearningReadReplyV2)
        self.projected = result
        clock = self.center.repository.owner.clock
        assert isinstance(clock, ManualClock)
        remaining = deadline_ns - clock.monotonic_ns()
        assert remaining > 0
        clock.advance_ns(remaining)
        return result


class LargeProjectionApi(ObservedLearningApi):
    def __init__(self, owner: WriterThread) -> None:
        super().__init__(owner)
        # Explicit negative wire-size DATA follows the unchanged actual source read.
        self.center = LargeWireCenter(LearnViewRepository(owner))


class ForeignLearningReply:
    def __init__(self, original: learning_api.PortalLearningDispatcher) -> None:
        self.original = original

    async def handle_learning_v2(
        self, uid: int, query: plw.LearningReadRequestV2
    ) -> plw.LearningReadResponseV2:
        result = await self.original.handle_learning_v2(uid, query)
        assert isinstance(result, plw.LearningReadReplyV2)
        return result.model_copy(update={"request_id": "other-original-exchange"})


@dataclass
class LearningCase:
    service: server.CoreServer
    client: core.PortalCoreClient
    dispatcher: learning_api.PortalLearningDispatcher
    api: ObservedLearningApi
    admin: AdminSpy
    hub: FakePublicHub

    async def quiesce(self) -> None:
        if self.service._tasks:
            async with asyncio.timeout(_WAIT_S):
                await asyncio.gather(*tuple(self.service._tasks))
        assert self.service.active_clients == 0
        assert not self.service._writers


@asynccontextmanager
async def learning_case(
    tmp_path: Path,
    patch: pytest.MonkeyPatch,
    owner: WriterThread,
    *,
    transport: tuple[Path, core.PortalCoreClient] | None = None,
    composition: Literal["init", "bind", "absent", "foreign"] = "init",
    learn_peer: Literal["admitted", "unadmitted", "public_unadmitted"] = "admitted",
    api_factory: type[ObservedLearningApi] = ObservedLearningApi,
) -> AsyncIterator[LearningCase]:
    uid = os.geteuid()
    other = next(candidate for candidate in (0, 1002) if candidate != uid)
    expected = other if learn_peer == "unadmitted" else uid
    with patch.context() as roles:
        # Only expected role constants are DATA; SO_PEERCRED, _peer and endpoint custody run.
        roles.setattr(core, "_CORE_UID", uid)
        roles.setattr(core, "_PORTAL_UID", uid)
        roles.setattr(server, "CORE_PEER_UIDS", server.CORE_PEER_UIDS | {uid, other})
        roles.setattr(admin_wire, "PORTAL_PEERS", admin_wire.PORTAL_PEERS | {uid, other})
        specs = dict(admin_wire.PORTAL_VERB_SPECS)
        specs[admin_wire.PortalVerb.LEARN_STATUS] = replace(
            specs[admin_wire.PortalVerb.LEARN_STATUS], peers=frozenset({expected})
        )
        scoped = MappingProxyType(specs)
        roles.setattr(admin_wire, "PORTAL_VERB_SPECS", scoped)
        roles.setattr(learning_api, "PORTAL_VERB_SPECS", scoped)
        api = api_factory(owner)
        dispatcher = learning_api.PortalLearningDispatcher(api, request_wait_ns=_WAIT_NS)
        selected: server.PortalLearningHandler | None = dispatcher
        if composition in {"bind", "absent"}:
            selected = None
        elif composition == "foreign":
            selected = ForeignLearningReply(dispatcher)
        admin, hub = AdminSpy(), FakePublicHub()
        service = server.CoreServer(
            hub,
            health,
            path=tmp_path / "learning.sock" if transport is None else transport[0],
            socket_gid=os.getgid(),
            allowed_uids=frozenset({other if learn_peer == "public_unadmitted" else uid}),
            admin=admin,
            portal_learning=selected,
        )
        if composition == "bind":
            service.bind_portal_learning(dispatcher)
        await service.start()
        portal_client = core.PortalCoreClient(service.path) if transport is None else transport[1]
        try:
            yield LearningCase(service, portal_client, dispatcher, api, admin, hub)
        finally:
            try:
                await portal_client.close()
            finally:
                dispatcher.close()
                await service.close()


def test_original_learning_read_role_is_root_and_portal_only() -> None:
    spec = admin_wire.PORTAL_VERB_SPECS[admin_wire.PortalVerb.LEARN_STATUS]
    assert spec.peers == frozenset({0, 1002})
    assert 1000 not in spec.peers
    assert 1003 not in spec.peers


@pytest.mark.asyncio
@pytest.mark.parametrize("composition", ["init", "bind"])
@pytest.mark.parametrize("populated", [False, True])
async def test_actual_learning_source_and_known_empty_cross_original_unix_client(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    owner: WriterThread,
    composition: Literal["init", "bind"],
    populated: bool,
) -> None:
    original = gate_cases.start(owner) if populated else None
    before = source_state(owner)
    async with learning_case(tmp_path, monkeypatch, owner, composition=composition) as value:
        query = request()
        deadline = owner.clock.monotonic_ns() + _WAIT_NS
        reply = await value.client.read_learning(query)
        assert isinstance(reply, plw.LearningReadReplyV2)
        assert reply.query == query.query
        assert reply.page.scanned_count == (1 if populated else 0)
        assert not reply.page.has_more
        if original is not None:
            row = reply.page.runs[0]
            assert row.run_id == original.run.run_id
            assert row.preregistration == original.run.prereg
            assert row.stage_state == original.run.stage
            assert row.autopsy_ref is None
            assert row.autopsy_reason == "EXACT_AUTOPSY_JOIN_UNAVAILABLE"
        else:
            assert reply.page.runs == ()
            assert reply.page.gate_audit_highwater == 0
        assert value.api.calls == [(os.geteuid(), query, deadline)]
        assert value.admin.calls == []
        assert value.hub.health_reads == 0
        client_quiescent(value.client)
        await value.quiesce()
    assert source_state(owner) == before


@pytest.mark.asyncio
async def test_original_historical_cursor_and_current_adaptation_stay_distinct_after_updates(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    owner: WriterThread,
) -> None:
    initial = (_register(owner, 1), _register(owner, 2))
    async with learning_case(tmp_path, monkeypatch, owner) as value:
        first = await value.client.read_learning(request(limit=1))
        assert isinstance(first, plw.LearningReadReplyV2)
        assert first.page.has_more
        _register(owner, 3)
        manifest = seed_component(owner)
        before = source_state(owner)
        query = request(after=first.page.next_cursor, cut=first.page.gate_audit_highwater, limit=1)
        second = await value.client.read_learning(query)
        assert isinstance(second, plw.LearningReadReplyV2)
        assert second.query == query.query
        assert second.page.gate_audit_highwater == first.page.gate_audit_highwater
        assert {row.run_id for row in (*first.page.runs, *second.page.runs)} == {
            row.run.run_id for row in initial
        }
        assert not second.page.has_more
        assert second.page.adaptation_current is not None
        assert second.page.adaptation_current.manifest == manifest
        pointer = second.page.adaptation_current_pointer_audit
        assert pointer is not None
        assert pointer.sequence > second.page.gate_audit_highwater
        assert second.page.adaptation_current_control_event_audit == pointer
        assert source_state(owner) == before
        await value.quiesce()


@pytest.mark.asyncio
@pytest.mark.parametrize("denial", ["absent", "learn_peer", "public_peer", "foreign", "source"])
async def test_original_server_refuses_missing_cross_scoped_and_unavailable_sources(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    owner: WriterThread,
    denial: str,
) -> None:
    composition: Literal["init", "absent", "foreign"] = (
        "absent" if denial == "absent" else "foreign" if denial == "foreign" else "init"
    )
    async with learning_case(
        tmp_path,
        monkeypatch,
        owner,
        composition=composition,
        learn_peer=(
            "unadmitted"
            if denial == "learn_peer"
            else "public_unadmitted"
            if denial == "public_peer"
            else "admitted"
        ),
    ) as value:
        if denial == "source":
            owner.close()
        if denial in {"public_peer", "foreign"}:
            with pytest.raises(core.PortalCoreRefusedError):
                await value.client.read_learning(request())
        else:
            reply = await value.client.read_learning(request())
            assert isinstance(reply, plw.LearningReadRefusedV2)
            assert reply.code is (
                admin_wire.PortalRefusalCode.PEER_REFUSED
                if denial == "learn_peer"
                else admin_wire.PortalRefusalCode.UNAVAILABLE
            )
        assert len(value.api.calls) == (1 if denial in {"source", "foreign"} else 0)
        assert value.admin.calls == []
        client_quiescent(value.client)
        await value.quiesce()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "change",
    [
        {"v": 1},
        {"v": True},
        {"verb": "learn.changes"},
        {"actor": "HUMAN"},
        {"query": {"after_run_id": "", "gate_audit_highwater": None, "limit": 65}},
        {"query": {"after_run_id": "a" * 64, "gate_audit_highwater": None, "limit": 1}},
    ],
)
async def test_malformed_known_learning_family_never_falls_back_to_original_v1(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    owner: WriterThread,
    change: dict[str, object],
) -> None:
    async with learning_case(tmp_path, monkeypatch, owner) as value:
        body = canonical_bytes({**request().model_dump(mode="json"), **change})
        frame = len(body).to_bytes(hw.FRAME_HEADER_BYTES, "big") + body
        reply = hw.decode_reply(await exchange(value.service.path, frame))
        assert isinstance(reply, hw.ErrorReply)
        assert reply.code == "BAD_REQUEST"
        assert value.api.calls == []
        assert value.admin.calls == []
        assert value.hub.health_reads == 0
        await value.quiesce()


@pytest.mark.asyncio
async def test_learning_reply_frame_limit_is_explicit_and_original_eof_is_terminal(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    owner: WriterThread,
) -> None:
    gate_cases.start(owner)
    before = source_state(owner)
    async with learning_case(tmp_path, monkeypatch, owner, api_factory=LargeProjectionApi) as value:
        query = request()
        reply = plw.decode_learning_reply(
            await exchange(value.service.path, plw.encode_learning_request(query))
        )
        assert isinstance(reply, plw.LearningReadRefusedV2)
        assert reply.code is admin_wire.PortalRefusalCode.LIMIT
        assert reply.detail == "LIMIT"
        assert reply.request_id == query.request_id
        assert source_state(owner) == before
        await value.quiesce()


@pytest.mark.asyncio
@pytest.mark.parametrize("malformed", ["oversized", "truncated"])
async def test_original_frame_bounds_refuse_before_learning_or_v1_handler(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, owner: WriterThread, malformed: str
) -> None:
    async with learning_case(tmp_path, monkeypatch, owner) as value:
        frame = plw.encode_learning_request(request())
        payload = (
            (hw.MAX_FRAME_BYTES + 1).to_bytes(hw.FRAME_HEADER_BYTES, "big")
            if malformed == "oversized"
            else frame[:-1]
        )
        reader, writer = await asyncio.open_unix_connection(value.service.path)
        try:
            async with asyncio.timeout(_WAIT_S):
                writer.write(payload)
                await writer.drain()
                writer.write_eof()
                header = await reader.readexactly(hw.FRAME_HEADER_BYTES)
                body = await reader.readexactly(hw.frame_length(header))
                result = hw.decode_reply(header + body)
                assert isinstance(result, hw.ErrorReply)
                assert result.code == "BAD_REQUEST"
                assert await reader.read(1) == b""
        finally:
            writer.close()
            async with asyncio.timeout(_WAIT_S):
                await writer.wait_closed()
        assert value.api.calls == []
        assert value.admin.calls == []
        await value.quiesce()


@pytest.mark.asyncio
async def test_late_genuine_completed_learning_projection_is_not_sent_as_success(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    owner: WriterThread,
) -> None:
    original = gate_cases.start(owner)
    admitted = owner.clock.monotonic_ns()
    async with learning_case(tmp_path, monkeypatch, owner, api_factory=LateProjectionApi) as value:
        result = await value.client.read_learning(request())
        assert isinstance(value.api, LateProjectionApi)
        assert value.api.projected is not None
        assert value.api.projected.page.runs[0].run_id == original.run.run_id
        assert isinstance(result, plw.LearningReadRefusedV2)
        assert result.detail == "SOURCE_UNAVAILABLE"
        assert owner.clock.monotonic_ns() == admitted + _WAIT_NS
        client_quiescent(value.client)
        await value.quiesce()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "ending",
    ["revoke", "deadline", "client_cancel", "client_close", "server_close", "late_server_close"],
)
async def test_original_learning_lifetime_preserves_one_deadline_and_unix_cleanup(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    owner: WriterThread,
    ending: str,
) -> None:
    gate_cases.start(owner)
    async with learning_case(tmp_path, monkeypatch, owner) as value:
        value.api.mode = "late" if ending == "late_server_close" else "hold"
        query = request()
        deadline = owner.clock.monotonic_ns() + _WAIT_NS
        pending = asyncio.create_task(value.client.read_learning(query))
        try:
            await reached(value.api.entered)
            if ending == "revoke":
                value.dispatcher.close()
            elif ending == "deadline":
                clock = owner.clock
                assert isinstance(clock, ManualClock)
                clock.advance_ns(_WAIT_NS)
            elif ending == "client_cancel":
                pending.cancel()
            elif ending == "client_close":
                await value.client.close()
            elif ending == "server_close":
                await value.service.close()
            else:
                closing = asyncio.create_task(value.service.close())
                try:
                    await reached(value.api.cancelled)
                finally:
                    value.api.release.set()
                    await closing
            value.api.release.set()
            if ending in {"client_cancel", "client_close"}:
                with pytest.raises(asyncio.CancelledError):
                    await pending
            elif ending in {"server_close", "late_server_close"}:
                with pytest.raises(core.PortalCoreRefusedError):
                    await pending
            else:
                reply = await pending
                assert isinstance(reply, plw.LearningReadRefusedV2)
                assert reply.code is admin_wire.PortalRefusalCode.UNAVAILABLE
            await reached(value.api.finished)
            assert value.api.calls == [(os.geteuid(), query, deadline)]
            await value.quiesce()
            client_quiescent(value.client)
        finally:
            value.api.release.set()
            pending.cancel()
            await asyncio.gather(pending, return_exceptions=True)
