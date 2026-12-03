"""Real Core/Unix/feed lifetimes; configured scope and expected UID roles are DATA.

Cross-thread notification is not an original Writer/FULL or financial-source
witness. No peer/auth function, client, ASGI implementation or money fact is
replaced, and these component controls qualify no installed UID, TLS or deploy.
"""

from __future__ import annotations

import asyncio
import os
import sys
import threading
from contextlib import asynccontextmanager
from dataclasses import dataclass, field, replace
from types import MappingProxyType
from typing import TYPE_CHECKING, Literal

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service.test_server import FakePublicHub, health
from tests.unit.service.test_server_accounts import AdminSpy
from trader.sys.service import paper_account_events as feed_module
from trader.sys.service import server
from trader.sys.service.paper_account_changes import PaperAccountChanges
from trader.sys.service.paper_account_events import PaperAccountEvents
from trader_dash import core
from trader_domain import admin_wire
from trader_domain.clock import NS_PER_MS, SystemClock
from trader_domain.contract_family import ContractVenue
from trader_domain.portal_paper_events_wire import PaperAccountSubscribeV2
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueScope
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from trader.sys.service.paper_account_events import PaperAccountEventStream

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="original Linux Unix peer/feed")
WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
SCOPE = VenueScope(book=RiskBook.PAPER, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M)
OTHER = VenueScope(book=RiskBook.PAPER, venue_id=VenueId.BYBIT, segment=ContractVenue.BYBIT_LINEAR)


@dataclass
class NativeBinding:
    """Test-only native composition of the actual feed, with configured scope DATA."""

    clock: SystemClock
    current: bool = True
    expired: bool = False
    calls: list[tuple[int, PaperAccountSubscribeV2]] = field(default_factory=list)
    scope_reads: list[int] = field(default_factory=list)
    active: int = 0
    feed: PaperAccountEvents = field(init=False)

    async def admitted(self, deadline_ns: int) -> tuple[VenueScope, ...]:
        self.scope_reads.append(deadline_ns)
        return (SCOPE,)

    @asynccontextmanager
    async def open_paper_events(
        self, uid: int, request: PaperAccountSubscribeV2
    ) -> AsyncIterator[PaperAccountEventStream]:
        self.calls.append((uid, request))
        horizon = self.clock.monotonic_ns() + (0 if self.expired else WAIT_NS)
        async with self.feed.open(uid, request, deadline_ns=horizon) as stream:
            self.active += 1
            try:
                yield stream
            finally:
                self.active -= 1


@dataclass
class StreamCase:
    service: server.CoreServer
    client: core.PortalCoreClient
    binding: NativeBinding
    changes: PaperAccountChanges
    admin: AdminSpy
    hub: FakePublicHub

    async def quiesce(self) -> None:
        async with asyncio.timeout(WAIT_S):
            await asyncio.gather(*tuple(self.service._tasks))
        assert self.service.active_clients == 0
        assert not self.service._writers
        assert self.binding.active == 0
        assert self.client._paper_channel is None
        assert not self.client._busy
        # A new watch must fit the same one-subscriber manager after retirement.
        with self.changes.subscribe(SCOPE) as watch:
            assert watch.initial_generation == 0


def changed_on_thread(changes: PaperAccountChanges, scope: VenueScope) -> int:
    """Exercise the actual thread-safe notification sink, not a financial FULL."""
    identity = threading.get_ident()
    changes.changed(scope)
    return identity


@asynccontextmanager
async def stream_case(
    tmp_path: Path,
    patch: pytest.MonkeyPatch,
    *,
    composition: Literal["init", "bind", "absent"] = "init",
    denial: Literal["none", "read_peer", "socket_peer"] = "none",
    heartbeat_ns: int = WAIT_NS,
) -> AsyncIterator[StreamCase]:
    uid = os.geteuid()
    other = next(candidate for candidate in (0, 1002) if candidate != uid)
    with patch.context() as roles:
        # Expected roles are DATA; SO_PEERCRED, endpoint and permission functions stay original.
        roles.setattr(core, "_CORE_UID", uid)
        roles.setattr(core, "_PORTAL_UID", uid)
        roles.setattr(server, "CORE_PEER_UIDS", server.CORE_PEER_UIDS | {uid, other})
        rules = dict(admin_wire.VERB_RULES)
        original = rules[admin_wire.AdminVerb.ACCOUNT_SUBSCRIBE]
        rules[admin_wire.AdminVerb.ACCOUNT_SUBSCRIBE] = replace(
            original, peers=frozenset({other if denial == "read_peer" else uid})
        )
        same_rules = MappingProxyType(rules)
        roles.setattr(admin_wire, "VERB_RULES", same_rules)
        roles.setattr(feed_module, "VERB_RULES", same_rules)
        clock = SystemClock()
        changes = PaperAccountChanges(
            clock, loop=asyncio.get_running_loop(), max_scopes=1, max_subscribers=1
        )
        binding = NativeBinding(clock)
        binding.feed = PaperAccountEvents(
            changes,
            clock,
            current=lambda: binding.current,
            admitted_scopes=binding.admitted,
            request_wait_ns=WAIT_NS,
            heartbeat_ns=heartbeat_ns,
            max_scopes=1,
        )
        admin, hub = AdminSpy(), FakePublicHub()
        service = server.CoreServer(
            hub,
            health,
            path=tmp_path / "core.sock",
            socket_gid=os.getgid(),
            allowed_uids=frozenset({other if denial == "socket_peer" else uid}),
            admin=admin,
            portal_paper_events=binding if composition == "init" else None,
        )
        client: core.PortalCoreClient | None = None
        try:
            if composition == "bind":
                service.bind_portal_paper_events(binding)
                with pytest.raises(ValueError, match="before start"):
                    service.bind_portal_paper_events(binding)
            await service.start()
            client = core.PortalCoreClient(service.path)
            yield StreamCase(service, client, binding, changes, admin, hub)
        finally:
            primary = sys.exception()
            failures: list[BaseException] = []
            operations = [service.close, binding.feed.aclose]
            if client is not None:
                operations.insert(0, client.close)
            for operation in operations:
                try:
                    await operation()
                except BaseException as error:  # noqa: BLE001 -- Retire every original owner independently.
                    failures.append(error)
            changes.close()
            if failures:
                secondary = BaseExceptionGroup("native PAPER event test cleanup", failures)
                if primary is not None:
                    raise primary from secondary
                raise secondary


def metadata(generation: int) -> tuple[admin_wire.Row, ...]:
    return (
        (
            ("book", "PAPER"),
            ("venue_id", "BINANCE"),
            ("segment", "USD_M"),
            ("generation", generation),
        ),
    )


def test_account_stream_keeps_original_read_permission_without_new_authority() -> None:
    rule = admin_wire.rule_of(admin_wire.AdminVerb.ACCOUNT_SUBSCRIBE.value)
    assert rule is not None
    assert rule.kind is admin_wire.VerbKind.READ
    assert rule.peers == frozenset({0, 1002})
    assert rule.confirmation is admin_wire.Confirmation.NONE


@pytest.mark.asyncio
@pytest.mark.parametrize("composition", ["init", "bind"])
async def test_actual_core_channel_relays_cross_thread_change_and_retires(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, composition: Literal["init", "bind"]
) -> None:
    async with stream_case(tmp_path, monkeypatch, composition=composition) as value:
        channel = value.client.subscribe_paper(SCOPE)
        async with channel:
            ack = channel.acknowledgement
            assert (ack.seq, ack.rows) == (0, metadata(0))
            assert value.client._paper_channel is channel
            assert not value.client._busy
            assert value.binding.active == 1
            identity = await asyncio.to_thread(changed_on_thread, value.changes, SCOPE)
            assert identity != threading.get_ident()
            async with asyncio.timeout(WAIT_S):
                update = await channel.next()
            assert (update.seq, update.request_id, update.rows) == (1, ack.request_id, metadata(1))
            assert type(update.as_of_utc_ns) is int
            assert update.as_of_utc_ns >= 0
            assert len(value.binding.scope_reads) == 1
            assert value.binding.calls[0][0] == os.geteuid()
            assert value.binding.calls[0][1].scope == SCOPE
            assert value.admin.calls == []
            assert value.hub.health_reads == 0
        await value.quiesce()
        assert channel._operation is channel._cleanup is channel._reader is channel._writer is None


@pytest.mark.asyncio
async def test_native_heartbeat_never_dirties_or_requeries_scope(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Heartbeat timing is the subject: this explicit small test input is not runtime policy.
    async with stream_case(tmp_path, monkeypatch, heartbeat_ns=10 * NS_PER_MS) as value:
        async with value.client.subscribe_paper(SCOPE) as channel:
            ack = channel.acknowledgement
            async with asyncio.timeout(WAIT_S):
                first, second = await channel.next(), await channel.next()
            assert ack.rows == metadata(0)
            assert (first.seq, first.rows, second.seq, second.rows) == (1, (), 2, ())
            assert first.request_id == second.request_id == ack.request_id
            assert len(value.binding.scope_reads) == 1
            assert value.admin.calls == []
        await value.quiesce()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "reason", ["absent", "read_peer", "socket_peer", "expired", "current", "scope"]
)
async def test_native_admission_refuses_without_ack_or_legacy_admin_fallthrough(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, reason: str
) -> None:
    composition: Literal["init", "bind", "absent"] = "absent" if reason == "absent" else "init"
    denial: Literal["none", "read_peer", "socket_peer"] = "none"
    if reason == "read_peer":
        denial = "read_peer"
    elif reason == "socket_peer":
        denial = "socket_peer"
    async with stream_case(tmp_path, monkeypatch, composition=composition, denial=denial) as value:
        value.binding.expired = reason == "expired"
        value.binding.current = reason != "current"
        channel = value.client.subscribe_paper(OTHER if reason == "scope" else SCOPE)
        with pytest.raises(core.PortalCoreRefusedError):
            async with channel:
                pytest.fail("refused native stream produced an acknowledgement")
        await value.quiesce()
        assert value.admin.calls == []
        assert len(value.binding.scope_reads) == (1 if reason == "scope" else 0)
        assert len(value.binding.calls) == (
            0 if reason in {"absent", "read_peer", "socket_peer"} else 1
        )
        if reason == "scope":
            # Caller input rejection must not retire the real native owner.
            async with value.client.subscribe_paper(SCOPE) as good:
                assert good.acknowledgement.rows == metadata(0)
            await value.quiesce()


@pytest.mark.asyncio
async def test_real_core_shutdown_joins_pending_feed_before_native_eof(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async with stream_case(tmp_path, monkeypatch) as value:
        async with value.client.subscribe_paper(SCOPE) as channel:
            assert channel.acknowledgement.rows == metadata(0)
            pending = asyncio.create_task(channel.next())
            try:
                async with asyncio.timeout(WAIT_S):
                    await value.service.close()
                    with pytest.raises(StopAsyncIteration):
                        await pending
                assert value.binding.active == 0
                assert not value.service._writers
                assert value.client._paper_channel is None
            finally:
                pending.cancel()
                await asyncio.gather(pending, return_exceptions=True)
        await value.quiesce()
