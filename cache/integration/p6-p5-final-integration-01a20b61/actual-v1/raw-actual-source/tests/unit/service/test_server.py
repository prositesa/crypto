"""L8 unit seams; patched peer tests never claim actual allowed-UID authentication."""

import asyncio
import os
import socket
import stat
import struct
from collections.abc import Collection
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

from tests.unit.domain.market_support import make_record
from tests.unit.service.test_brain_account_context import (
    files as account_context_files,  # noqa: F401 -- Explicit synthetic native-file fixture.
)
from trader.agent.brain.runtime import RuntimeRefusedError
from trader.marketdata.events import EventBroker, EventSubscription, MarketEvent, MarketEventKind
from trader.marketdata.feeds import FeedPolicy
from trader.marketdata.health import HubHealth, StoreCounters
from trader.sys.service import server
from trader_domain import trade_display as td
from trader_domain.contract_family import ContractFamily
from trader_domain.health_wire import (
    CoreHealth,
    CoreReply,
    ErrorReply,
    HealthReply,
    HealthRequest,
    MarketUpdate,
    SnapshotReply,
    SnapshotRequest,
    Subscribed,
    SubscribeRequest,
    decode_reply,
    encode_request,
    frame_length,
)
from trader_domain.market_models import SymbolSnapshot
from trader_domain.market_quality import (
    GlobalVerdict,
    SymbolVerdict,
    aggregate_global,
    excluded_verdict,
)
from trader_domain.order_book import BookView

if TYPE_CHECKING:
    from trader.agent.brain.runtime import Session


class PublicView:
    def symbol(self, symbol: str) -> SymbolSnapshot | None:
        return SymbolSnapshot(record=make_record()) if symbol == "BTCUSDT" else None

    def symbols(self, family: ContractFamily | None) -> tuple[str, ...]:
        del family
        return ("BTCUSDT",)

    def book(self, symbol: str, levels: int | None) -> BookView | None:
        del symbol, levels
        return None

    def verdict(self, symbol: str) -> SymbolVerdict:
        return excluded_verdict(symbol, 20)

    def global_verdict(self) -> GlobalVerdict:
        return aggregate_global([], [], None, 20)


class FakePublicHub:
    def __init__(self) -> None:
        self.broker = EventBroker()
        self.view_reads = 0
        self.health_reads = 0
        self.read_view = PublicView()

    @property
    def view(self) -> PublicView:
        self.view_reads += 1
        return self.read_view

    def health(self) -> HubHealth:
        self.health_reads += 1
        return HubHealth(
            as_of_mono_ns=20,
            connections=(),
            counters=StoreCounters(),
            resyncs=(),
            feeds=self.broker.counters(),
            rest_pool=None,
            lag=None,
            loop_lag=None,
        )

    def trade_universe(
        self, *, after: str | None = None, revision: int | None = None, limit: int = 64
    ) -> td.TradeUniversePage:
        del after, revision, limit
        raise AssertionError("legacy public fixture does not provide Trade pages")

    def trade_detail(self, symbol: str) -> td.TradeSymbolDetail | None:
        del symbol
        raise AssertionError("legacy public fixture does not provide Trade details")

    def borrow_trade_detail(self, symbol: str) -> server.PublicTradeBorrow:
        del symbol
        raise AssertionError("legacy public fixture does not provide Trade borrowing")

    def subscribe_events(
        self,
        kinds: Collection[MarketEventKind],
        symbols: Collection[str] | None,
        maxlen: int,
        policy: FeedPolicy,
    ) -> EventSubscription:
        return self.broker.subscribe(kinds, symbols, maxlen, policy)

    def trade_universe(
        self, *, after: str | None = None, revision: int | None = None, limit: int = 64
    ) -> td.TradeUniversePage:
        del after, revision, limit
        raise AssertionError("legacy public fixture does not provide Trade pages")

    def trade_detail(self, symbol: str) -> td.TradeSymbolDetail | None:
        del symbol
        raise AssertionError("legacy public fixture does not provide Trade details")

    def borrow_trade_detail(self, symbol: str) -> server.PublicTradeBorrow:
        del symbol
        raise AssertionError("legacy public fixture does not provide Trade borrowing")


def health() -> CoreHealth:
    return CoreHealth(
        ts_utc_ns=10,
        ts_mono_ns=20,
        service_state="RUNNING",
        store_state="UNVERIFIED",
        vault_state="KEY_MISSING",
        preflight_state="WARN",
        non_flat=None,
        last_protect_verified_ns=None,
    )


def allow_unit_peer(monkeypatch: pytest.MonkeyPatch) -> None:
    def allowed(_peer: server.PeerSocket) -> server.PeerIdentity:
        return server.PeerIdentity(1, 0, 0)

    monkeypatch.setattr(server, "peer_identity", allowed)


async def receive(reader: asyncio.StreamReader) -> CoreReply:
    async with asyncio.timeout(2):
        header = await reader.readexactly(4)
        return decode_reply(header + await reader.readexactly(frame_length(header)))


async def settle_closed(service: server.CoreServer) -> None:
    for _ in range(50):
        if service.active_clients == 0:
            return
        await asyncio.sleep(0)
    assert service.active_clients == 0


@pytest.mark.parametrize(
    ("uid", "expected"),
    [(0, True), (1002, True), (1003, True), (1000, False), (1001, False), (1134, False)],
)
def test_only_the_exact_three_public_roles_can_pass_the_peer_seam(uid: int, expected: bool) -> None:
    identity = server.PeerIdentity(7, uid, 4)
    assert server.peer_allowed(identity, server.CORE_PEER_UIDS) is expected


@pytest.mark.parametrize(
    "uids", [frozenset(), frozenset({1000}), frozenset({0, 1134}), frozenset({True})]
)
def test_configuration_cannot_widen_the_public_peer_allowset(
    tmp_path: Path, uids: frozenset[int]
) -> None:
    with pytest.raises(ValueError, match="peer UIDs"):
        server.CoreServer(
            FakePublicHub(),
            health,
            path=tmp_path / "core.sock",
            socket_gid=os.getgid(),
            allowed_uids=uids,
        )


class NeverRead(asyncio.StreamReader):
    async def readexactly(self, n: int) -> bytes:
        del n
        raise AssertionError("unauthorized body read")


class MemoryPeer:
    def getsockopt(self, level: int, optname: int, buflen: int) -> bytes:
        assert level == socket.SOL_SOCKET
        assert optname == socket.SO_PEERCRED
        assert buflen == struct.calcsize("3i")
        return struct.pack("3i", 11, 1001, 1001)


class MemoryWriter:
    def __init__(self) -> None:
        self.closed = False
        self.data: list[bytes] = []

    def get_extra_info(self, name: str) -> object:
        assert name == "socket"
        return MemoryPeer()

    def close(self) -> None:
        self.closed = True

    async def wait_closed(self) -> None:
        assert self.closed

    def write(self, data: bytes) -> None:
        self.data.append(data)

    async def drain(self) -> None:
        pass


def test_refused_peer_never_reads_a_body_or_calls_health_or_market(tmp_path: Path) -> None:
    async def case() -> None:
        hub = FakePublicHub()
        service = server.CoreServer(
            hub, health, path=tmp_path / "core.sock", socket_gid=os.getgid()
        )
        writer = MemoryWriter()
        await service._serve(NeverRead(), cast("asyncio.StreamWriter", writer))
        assert writer.closed is True
        assert writer.data == []
        assert hub.view_reads == 0
        assert hub.health_reads == 0

    asyncio.run(case())


def test_owned_socket_has_exact_mode_group_and_lifecycle(tmp_path: Path) -> None:
    async def case() -> None:
        service = server.CoreServer(
            FakePublicHub(), health, path=tmp_path / "core.sock", socket_gid=os.getgid()
        )
        await service.start()
        info = service.path.lstat()
        assert stat.S_ISSOCK(info.st_mode)
        assert stat.S_IMODE(info.st_mode) == 0o660
        assert info.st_gid == os.getgid()
        await service.close()
        await service.close()
        assert not service.path.exists()
        assert service.active_clients == 0

    asyncio.run(case())


def test_start_preserves_existing_file_and_close_preserves_replaced_inode(tmp_path: Path) -> None:
    async def case() -> None:
        path = tmp_path / "core.sock"
        path.write_text("held", encoding="utf-8")
        service = server.CoreServer(FakePublicHub(), health, path=path, socket_gid=os.getgid())
        with pytest.raises(FileExistsError):
            await service.start()
        assert path.read_text(encoding="utf-8") == "held"
        path.unlink()
        await service.start()
        path.unlink()
        path.write_text("replacement", encoding="utf-8")
        await service.close()
        assert path.read_text(encoding="utf-8") == "replacement"

    asyncio.run(case())


def test_unsafe_socket_parent_is_refused_without_creating_an_endpoint(tmp_path: Path) -> None:
    async def case() -> None:
        parent = tmp_path / "shared"
        parent.mkdir(mode=0o777)
        parent.chmod(0o777)
        service = server.CoreServer(
            FakePublicHub(), health, path=parent / "core.sock", socket_gid=os.getgid()
        )
        try:
            with pytest.raises(ValueError, match="socket"):
                await service.start()
            assert not service.path.exists()
        finally:
            parent.chmod(0o700)

    asyncio.run(case())


@pytest.mark.parametrize("verb", ["health", "market.snapshot"])
def test_authorized_unit_seam_reads_only_actual_public_native_values(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, verb: str
) -> None:
    allow_unit_peer(monkeypatch)

    async def case() -> None:
        hub = FakePublicHub()
        service = server.CoreServer(
            hub, health, path=tmp_path / "core.sock", socket_gid=os.getgid()
        )
        await service.start()
        try:
            reader, writer = await asyncio.open_unix_connection(service.path)
            request = (
                HealthRequest(v=1, request_id="a", verb="health")
                if verb == "health"
                else SnapshotRequest(
                    v=1, request_id="a", verb="market.snapshot", symbols=("BTCUSDT",)
                )
            )
            writer.write(encode_request(request))
            await writer.drain()
            reply = await receive(reader)
            if verb == "health":
                assert isinstance(reply, HealthReply)
                assert reply.health == health()
                assert reply.health.vault_state == "KEY_MISSING"
            else:
                assert isinstance(reply, SnapshotReply)
                assert reply.rows[0].snapshot == hub.read_view.symbol("BTCUSDT")
                assert reply.rows[0].verdict.gate_open is False
            assert await reader.read() == b""
            writer.close()
            await writer.wait_closed()
        finally:
            await service.close()

    asyncio.run(case())


def test_malformed_authorized_request_gets_a_fixed_refusal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    allow_unit_peer(monkeypatch)

    async def case() -> None:
        service = server.CoreServer(
            FakePublicHub(), health, path=tmp_path / "core.sock", socket_gid=os.getgid()
        )
        await service.start()
        try:
            reader, writer = await asyncio.open_unix_connection(service.path)
            writer.write((2).to_bytes(4, "big") + b"{}")
            await writer.drain()
            reply = await receive(reader)
            assert isinstance(reply, ErrorReply)
            assert reply.code == "BAD_REQUEST"
            assert reply.request_id is None
            writer.close()
            await writer.wait_closed()
        finally:
            await service.close()

    asyncio.run(case())


def test_stream_disconnect_and_server_cancellation_release_real_feed_tasks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    allow_unit_peer(monkeypatch)

    async def case() -> None:
        hub = FakePublicHub()
        service = server.CoreServer(
            hub, health, path=tmp_path / "core.sock", socket_gid=os.getgid()
        )
        await service.start()
        reader, writer = await asyncio.open_unix_connection(service.path)
        try:
            writer.write(
                encode_request(
                    SubscribeRequest(
                        v=1, request_id="stream", verb="market.subscribe", symbols=("BTCUSDT",)
                    )
                )
            )
            await writer.drain()
            assert isinstance(await receive(reader), Subscribed)
            assert hub.broker.subscriptions == 1
            native = hub.read_view.global_verdict()
            hub.broker.publish(
                MarketEvent(kind=MarketEventKind.GLOBAL, as_of_mono_ns=20, global_verdict=native)
            )
            reply = await receive(reader)
            assert isinstance(reply, MarketUpdate)
            assert reply.sequence == 1
            assert reply.global_verdict == native
            assert reply.global_verdict.allows_entries is False
            writer.close()
            await writer.wait_closed()
            await settle_closed(service)
            assert hub.broker.subscriptions == 0
            # Another blocked subscription must also close during the owning service stop.
            reader2, writer2 = await asyncio.open_unix_connection(service.path)
            writer2.write(
                encode_request(
                    SubscribeRequest(
                        v=1, request_id="stop", verb="market.subscribe", symbols=("BTCUSDT",)
                    )
                )
            )
            await writer2.drain()
            assert isinstance(await receive(reader2), Subscribed)
            async with asyncio.timeout(2):
                await service.close()
            assert hub.broker.subscriptions == 0
            assert service.active_clients == 0
            assert await reader2.read() == b""
            writer2.close()
            await writer2.wait_closed()
        finally:
            writer.close()
            await service.close()

    asyncio.run(case())


def test_start_preserves_a_live_listener_and_recovers_only_its_owned_stale_socket(
    tmp_path: Path,
) -> None:
    async def case() -> None:
        path = tmp_path / "core.sock"
        first = server.CoreServer(FakePublicHub(), health, path=path, socket_gid=os.getgid())
        second = server.CoreServer(FakePublicHub(), health, path=path, socket_gid=os.getgid())
        await first.start()
        original = path.lstat()
        try:
            with pytest.raises(FileExistsError, match="live"):
                await second.start()
            assert path.lstat().st_ino == original.st_ino
        finally:
            await first.close()
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as stale:
            stale.bind(str(path))
        assert path.exists()
        replacement = server.CoreServer(FakePublicHub(), health, path=path, socket_gid=os.getgid())
        await replacement.start()
        try:
            assert stat.S_ISSOCK(path.lstat().st_mode)
            assert stat.S_IMODE(path.lstat().st_mode) == 0o660
        finally:
            await replacement.close()
        assert not path.exists()

    asyncio.run(case())


def test_idle_partial_header_is_bounded_and_shutdown_releases_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    allow_unit_peer(monkeypatch)
    monkeypatch.setattr(server, "REQUEST_TIMEOUT_S", 0.02)

    async def case() -> None:
        service = server.CoreServer(
            FakePublicHub(), health, path=tmp_path / "core.sock", socket_gid=os.getgid()
        )
        await service.start()
        writer: asyncio.StreamWriter | None = None
        try:
            reader, writer = await asyncio.open_unix_connection(service.path)
            writer.write(b"\x00")
            await writer.drain()
            async with asyncio.timeout(2):
                assert await reader.read() == b""
            await settle_closed(service)
        finally:
            if writer is not None:
                writer.close()
                await writer.wait_closed()
            await service.close()

    asyncio.run(case())


def test_subscription_reports_actual_bounded_feed_loss_and_refuses_second_request(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    allow_unit_peer(monkeypatch)

    async def case() -> None:
        hub = FakePublicHub()
        service = server.CoreServer(
            hub, health, path=tmp_path / "core.sock", socket_gid=os.getgid()
        )
        await service.start()
        reader, writer = await asyncio.open_unix_connection(service.path)
        try:
            writer.write(
                encode_request(
                    SubscribeRequest(
                        v=1, request_id="loss", verb="market.subscribe", symbols=("BTCUSDT",)
                    )
                )
            )
            await writer.drain()
            assert isinstance(await receive(reader), Subscribed)
            native = hub.read_view.global_verdict()
            extra = 7
            for index in range(server.EVENT_QUEUE_LENGTH + extra):
                hub.broker.publish(
                    MarketEvent(
                        kind=MarketEventKind.GLOBAL, as_of_mono_ns=index, global_verdict=native
                    )
                )
            update = await receive(reader)
            assert isinstance(update, MarketUpdate)
            assert update.dropped == extra
            assert update.sequence == 1
            writer.write(
                encode_request(HealthRequest(v=1, request_id="forbidden-second", verb="health"))
            )
            await writer.drain()
            async with asyncio.timeout(2):
                await reader.read()
            await settle_closed(service)
            assert hub.broker.subscriptions == 0
            assert hub.health_reads == 0
        finally:
            writer.close()
            await service.close()

    asyncio.run(case())


@pytest.mark.parametrize("basename", ["public-market.sock", "status", "brain.sock"])
def test_explicit_nondefault_socket_basename_and_nested_parent_are_supported(
    tmp_path: Path, basename: str
) -> None:
    async def case() -> None:
        parent = tmp_path / "public" / "local"
        parent.mkdir(parents=True, mode=0o700)
        path = parent / basename
        service = server.CoreServer(FakePublicHub(), health, path=path, socket_gid=os.getgid())
        await service.start()
        try:
            assert service.path == path
            assert stat.S_ISSOCK(path.lstat().st_mode)
            assert stat.S_IMODE(path.lstat().st_mode) == 0o660
            # The name grants no identity; the same policy still refuses a core or brain UID.
            assert (
                server.peer_allowed(server.PeerIdentity(7, 1001, 1), server.CORE_PEER_UIDS) is False
            )
            assert (
                server.peer_allowed(server.PeerIdentity(7, 1134, 1), server.CORE_PEER_UIDS) is False
            )
        finally:
            await service.close()
        assert not path.exists()

    asyncio.run(case())


def test_live_socket_arriving_after_prepare_is_never_unlinked_by_start(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Real kernel listener arrives after the checked absence; no peer/auth seam is patched."""

    async def case() -> None:
        path = tmp_path / "core.sock"
        service = server.CoreServer(FakePublicHub(), health, path=path, socket_gid=os.getgid())
        prepare = server.CoreServer._prepare_path
        listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        arrived: list[os.stat_result] = []

        async def install_after_check(owner: server.CoreServer) -> None:
            await prepare(owner)
            listener.bind(str(path))
            listener.listen(1)
            arrived.append(path.lstat())

        monkeypatch.setattr(server.CoreServer, "_prepare_path", install_after_check)
        try:
            with pytest.raises(OSError, match=r"in use|exists|live"):
                await service.start()
            assert len(arrived) == 1
            original = arrived[0]
            current = path.lstat()
            assert (current.st_dev, current.st_ino) == (original.st_dev, original.st_ino)
            assert stat.S_ISSOCK(current.st_mode)
            assert listener.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN) == 1
            await service.close()
            current = path.lstat()
            assert (current.st_dev, current.st_ino) == (original.st_dev, original.st_ino)
        finally:
            await service.close()
            listener.close()
            if arrived and path.exists():
                current = path.lstat()
                original = arrived[0]
                if (current.st_dev, current.st_ino) == (original.st_dev, original.st_ino):
                    path.unlink()

    asyncio.run(case())


def test_real_brain_socket_dispatches_lookup_metadata_only_after_native_journal_persistence(  # noqa: PLR0915 -- One complete real socket/owner lifecycle.
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    account_context_files: Path,  # noqa: F811 -- Explicit imported pytest fixture.
) -> None:
    """Actual AF_UNIX/HELLO/pump/Admin/journal; substituted UIDs are DATA, not role proof."""
    from tests.unit.brain.test_account_operation_current_rpc import (  # noqa: PLC0415 -- Deferred to avoid existing test helper import cycles.
        lifecycle_files_data,
        lookup_completion_data,
    )
    from tests.unit.brain.test_admin import owners  # noqa: PLC0415 -- Deferred to avoid existing test helper import cycles.
    from tests.unit.brain.test_link_server import read_frame  # noqa: PLC0415 -- Deferred to avoid existing test helper import cycles.
    from trader.sys.service import brain_account_operation as operations  # noqa: PLC0415 -- Deferred to avoid existing test helper import cycles.
    from trader.sys.service.brain_admin import BrainAdmin  # noqa: PLC0415 -- Deferred to avoid existing test helper import cycles.
    from trader_domain import brain_adminwire as aw  # noqa: PLC0415 -- Deferred to avoid existing test helper import cycles.
    from trader_domain import brain_wire as bw  # noqa: PLC0415 -- Deferred to avoid existing test helper import cycles.
    from trader_domain.brain_records import AccountOperationRecordV1  # noqa: PLC0415 -- Deferred to avoid existing test helper import cycles.

    async def exercise() -> None:  # noqa: PLR0915 -- One actual socket ownership lifecycle.
        with owners(tmp_path) as (base, clock, journal, runtime, settings_file, _old_admin):
            owner, pending, _context, _current = lifecycle_files_data(
                account_context_files, clock, journal, runtime
            )
            owner.recover()
            owner = type(owner)(runtime, owner.contexts)
            owner.recover()
            runtime.bind_account_operation_retirement(owner)
            runtime.detach(runtime.runner_session(pending.action.provider_id))
            controller = BrainAdmin(base, runtime, settings_file, contexts=owner.contexts)
            controller.bind_account_operations(owner)
            endpoint = tmp_path / "lookup-endpoint"
            endpoint.mkdir(mode=0o710)
            path = endpoint / "brain.sock"
            native_peer = server._brain_peer

            def policy_peer(writer: asyncio.StreamWriter) -> tuple[int, int, int, int, int]:
                measured = native_peer(writer)
                return measured[0], 1131, measured[2], measured[3], measured[4]

            monkeypatch.setattr(server, "_brain_peer", policy_peer)
            monkeypatch.setattr(operations, "_ATTESTD_UID", os.geteuid())
            listener = server.BrainServer(runtime, path=path, socket_gid=os.getegid())
            await listener.start()
            await runtime.start()
            writer: asyncio.StreamWriter | None = None
            observed = asyncio.Event()
            actual_observer = owner.observe_lookup_report

            def observe(session: "Session", report: bw.AccountOperationLookupReportV1) -> None:
                actual_observer(session, report)
                observed.set()

            monkeypatch.setattr(owner, "observe_lookup_report", observe)
            try:
                reader, writer = await asyncio.open_unix_connection(path)
                # A fresh real wire HELLO may differ from the historical operation nonce.
                original = pending.session.hello
                hello = original.model_copy(update={"start_nonce": "f" * 32})
                hello_frame = bw.encode_frame(bw.LinkFrame(bw.LinkVerb.HELLO, hello))
                writer.write(hello_frame)
                await writer.drain()
                assert await read_frame(reader) == hello_frame
                before = tuple(entry.line() for entry in journal.replay())
                reply = controller.handle(pending.action)
                assert type(reply) is aw.AdminActionStateV2
                assert reply.state == "DEFERRED"
                control_frame = bw.decode_frame(
                    await read_frame(reader), accept=bw.LINK_VERBS_TO_RUNNER
                )
                assert type(control_frame.body) is bw.AccountOperationLookupControlV1
                control = control_frame.body
                assert control.session_start_nonce == hello.start_nonce
                assert pending.request is not None
                assert control.session_start_nonce != pending.request.start_nonce
                assert tuple(entry.line() for entry in journal.replay()) == before
                history = owner.history(control.operation_id, control.lookup_nonce)
                completion = lookup_completion_data(history)
                left, right = socket.socketpair()
                try:
                    ack = owner.complete_lookup(left, completion, completion.nonce)
                finally:
                    left.close()
                    right.close()
                persisted = tuple(entry.line() for entry in journal.replay())
                report = bw.AccountOperationLookupReportV1.model_validate(
                    {
                        **control.model_dump(mode="python"),
                        "action": "LOOKUP_RESULT",
                        "record_hash": ack.record_hash,
                        "stage": "UNKNOWN",
                        "result_sha256": ack.result_sha256,
                    },
                    strict=True,
                )
                # Foreign stale metadata must neither retire this lookup nor close the runner.
                foreign = report.model_copy(update={"lookup_nonce": "0" * 32})
                writer.write(bw.encode_frame(bw.LinkFrame(bw.LinkVerb.STATUS_REPORT, foreign)))
                await writer.drain()
                await asyncio.wait_for(observed.wait(), 1)
                assert control.provider_id in owner._lookups
                observed.clear()
                writer.write(bw.encode_frame(bw.LinkFrame(bw.LinkVerb.STATUS_REPORT, report)))
                await writer.drain()
                await asyncio.wait_for(observed.wait(), 1)
                assert owner._lookups == {}
                assert tuple(entry.line() for entry in journal.replay()) == persisted
                last = journal.replay()[-1].record
                assert isinstance(last, AccountOperationRecordV1)
                assert last.stage == "UNKNOWN"
                assert runtime.runner_session(control.provider_id).hello == hello
                assert pending.completion is None
                with pytest.raises(RuntimeRefusedError):
                    owner.check_provider_idle(control.provider_id)
            finally:
                if writer is not None:
                    writer.close()
                    await writer.wait_closed()
                await listener.close()
                await runtime.close()
            assert not path.exists()

    asyncio.run(exercise())
