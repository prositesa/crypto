"""Original TLS login/ACK/session handoff with synthetic native holders.

These exercise resource ownership through VenueIo. Calling the post-ACK resource
port here does not prove Consent, paired HUMAN authority or a native peer.
"""

import threading

import pytest
from websockets.sync.client import ClientConnection
from websockets.sync.server import ServerConnection

from tests.safebox.gate.loopback import (
    BYBIT_API,
    BYBIT_SECRET,
    LOOPBACK,
    OKX_API,
    OKX_PHRASE,
    OKX_SECRET,
    Certs,
    WsFake,
    bybit_key,
    okx_key,
)
from tests.safebox.gate.test_candidate_key_io import WAIT_NS, WAIT_S, certs, composed_io, deadlines
from tests.safebox.vault.test_writer_runtime import World, world
from trader_safebox.gate.http import Origins, egress, rehearsal_origins
from trader_safebox.gate.relay import Relay, ScopedFrame, SessionStatus
from trader_safebox.gate.senders import VaultKeys
from trader_safebox.gate.venueio import KeyIoError, StreamPreparation
from trader_safebox.gate.websock import Liveness, PrivateSession, StreamSpec
from trader_safebox.vault.clock import SystemClock
from trader_safebox.vault.keys import KeyManager
from trader_safebox.vault.prepared import PreparedKeySource
from trader_safebox.wire import Venue

__all__ = ("certs", "world")


def _bybit(world: World) -> VaultKeys:
    world.store("key_bybit_keyid", BYBIT_API.encode())
    world.store("key_bybit_secret", BYBIT_SECRET)
    return VaultKeys(KeyManager(world.vault, world.clock))


def _candidate_origin(port: int) -> Origins:
    table = {host: (LOOPBACK, 1) for hosts in egress().hosts.values() for host in hosts}
    table["stream.bybit.com"] = (LOOPBACK, port)
    return rehearsal_origins(table)


def test_actual_candidate_auth_is_quarantined_then_handed_to_same_relay(  # noqa: PLR0915 -- One actual prepare/old-session/ACK/retirement/relogon lifecycle.
    world: World, certs: Certs, monkeypatch: pytest.MonkeyPatch
) -> None:
    keys = _bybit(world)
    previous = keys.key(Venue.BYBIT)
    assert previous is not None
    old_ws, next_ws = WsFake(certs, Venue.BYBIT), WsFake(certs, Venue.BYBIT)
    relay = Relay()
    subscription = relay.attach(Venue.BYBIT)
    relay.observe_session(subscription, "BYBIT_LINEAR")
    relay.scoped_frames(subscription)
    clock = SystemClock()
    io = composed_io(keys, certs, ports={"stream.bybit.com": old_ws.port}, relay=relay, clock=clock)
    source = PreparedKeySource(venue=Venue.BYBIT, holder=bybit_key())
    preparation: StreamPreparation | None = None
    observed = threading.Event()
    authenticated_again = threading.Event()
    marker = {"value": ""}
    original_publish, original_auth = (
        Liveness.publish,
        PrivateSession._authenticate,
    )  # Native call observers, no authority replacement.

    def publish(live: Liveness, spec: StreamSpec, frame: str) -> None:
        original_publish(live, spec, frame)
        if frame == marker["value"]:
            observed.set()

    def authenticate(session: PrivateSession, connection: ClientConnection) -> tuple[str, ...]:
        result = original_auth(session, connection)
        if session._keys is keys:  # The actual transferred source, not a READY flag.
            authenticated_again.set()
        return result

    monkeypatch.setattr(Liveness, "publish", publish)
    try:
        io.start()
        initial = io._streams[0].liveness  # Same original active session owner.
        assert initial is not None
        initial.wait_authenticated(clock=clock, deadline_ns=clock.monotonic_ns() + WAIT_NS)
        subscription.drain()
        # NEW sessions get loopback origin DATA; old sessions retain their original Origins.
        monkeypatch.setattr(io, "_origins", _candidate_origin(next_ws.port))
        bounds = deadlines(clock)
        preparation = io.prepare_key_streams(Venue.BYBIT, source, **bounds)
        preparation.wait_authenticated(**bounds)
        assert subscription.drain() == []
        marker["value"] = '{"topic":"order","data":[{"test":"candidate-only"}]}'
        next_ws.push(marker["value"])
        assert observed.wait(WAIT_S)
        assert subscription.drain() == []
        observed.clear()
        marker["value"] = '{"topic":"order","data":[{"test":"old-still-active"}]}'
        old_ws.push(marker["value"])
        assert observed.wait(WAIT_S)
        old_frames = subscription.drain()
        assert any(
            isinstance(row, ScopedFrame) and row.text == marker["value"] for row in old_frames
        )
        old_generation = max(row.generation for row in old_frames if isinstance(row, ScopedFrame))
        held = io.hold_key_io(Venue.BYBIT, **bounds)
        held.load_published()
        assert keys.key(Venue.BYBIT) is previous
        held.commit(preparation)
        assert old_ws.closed.wait(WAIT_S)
        source.close()  # Current/future candidate auth no longer borrows this holder.
        rows = subscription.drain()
        assert any(
            isinstance(row, SessionStatus)
            and row.state == "LIVE"
            and row.generation > old_generation
            for row in rows
        )
        monkeypatch.setattr(PrivateSession, "_authenticate", authenticate)
        # After source.close, the original retry/login/ACK machinery uses the active cache.
        next_ws.push('{"op":"subscribe","success":false}')
        assert authenticated_again.wait(WAIT_S)
        live = preparation.streams.liveness
        assert live is not None
        live.wait_authenticated(clock=clock, deadline_ns=bounds["operation_deadline_ns"])
        observed.clear()
        marker["value"] = '{"topic":"order","data":[{"test":"committed"}]}'
        next_ws.push(marker["value"])
        assert observed.wait(WAIT_S)
        assert any(
            isinstance(row, ScopedFrame) and row.text == marker["value"]
            for row in subscription.drain()
        )
        assert keys.key(Venue.BYBIT) is not previous
        assert keys.custody_inventory()[Venue.BYBIT.value] == "CONFIGURED"
    finally:
        if preparation is not None:
            preparation.close(
                retirement_deadline_ns=preparation._retirement
            )  # Same immutable test operation.
        io.stop()
        source.close()
        keys.drop(Venue.BYBIT)
        old_ws.stop()
        next_ws.stop()


def test_known_down_candidate_cannot_reuse_its_previous_authentication(
    world: World, certs: Certs, monkeypatch: pytest.MonkeyPatch
) -> None:
    keys = _bybit(world)
    previous = keys.key(Venue.BYBIT)
    assert previous is not None
    ws = WsFake(certs, Venue.BYBIT)
    io = composed_io(keys, certs, ports={"stream.bybit.com": ws.port})
    source = PreparedKeySource(venue=Venue.BYBIT, holder=bybit_key())
    bounds = deadlines(SystemClock())
    preparation = io.prepare_key_streams(Venue.BYBIT, source, **bounds)
    down = threading.Event()
    original_down = Liveness.down

    def ended(live: Liveness, spec: StreamSpec) -> None:
        original_down(live, spec)
        if live is preparation.streams.liveness:
            down.set()

    try:
        preparation.wait_authenticated(**bounds)
        held = io.hold_key_io(Venue.BYBIT, **bounds)
        monkeypatch.setattr(Liveness, "down", ended)
        ws.push('{"op":"subscribe","success":false}')
        assert down.wait(WAIT_S)
        held.load_published()
        with pytest.raises(KeyIoError, match="KEY_IO_HANDOFF_INCOMPLETE"):
            held.commit(preparation)
        assert keys.key(Venue.BYBIT) is previous
        assert previous.sign(b"synthetic-old-protection-still-owned")
        assert keys.custody_inventory()[Venue.BYBIT.value] == "UNKNOWN"
        assert held.retained_failure is not None
        preparation.close(retirement_deadline_ns=bounds["retirement_deadline_ns"])
        source.close()
        with pytest.raises(KeyIoError, match="KEY_IO_HANDOFF_RETAINED"):
            held.close()
    finally:
        preparation.close(retirement_deadline_ns=bounds["retirement_deadline_ns"])
        io.stop()
        source.close()
        ws.stop()


class DelayedBusiness(WsFake):
    """Delay only a real business subscribe answer; all native grammar/auth still run."""

    def __init__(self, certs: Certs) -> None:
        self.business_waiting = threading.Event()
        self.release_business = threading.Event()
        super().__init__(certs, Venue.OKX)

    def _okx_answers(self, connection: ServerConnection, subscribe: dict[str, object]) -> None:
        args = subscribe.get("args")
        assert isinstance(args, list)
        if any(isinstance(row, dict) and row.get("channel") == "orders-algo" for row in args):
            self.business_waiting.set()
            assert self.release_business.wait(WAIT_S)
        super()._okx_answers(connection, subscribe)


def test_all_original_okx_specs_must_ack_before_preparation_completes(
    world: World, certs: Certs, monkeypatch: pytest.MonkeyPatch
) -> None:
    keys = VaultKeys(KeyManager(world.vault, world.clock))
    ws = DelayedBusiness(certs)
    relay = Relay()
    subscription = relay.attach(Venue.OKX)
    io = composed_io(keys, certs, ports={"ws.okx.com": ws.port}, relay=relay)
    source = PreparedKeySource(venue=Venue.OKX, holder=okx_key())
    bounds = deadlines(SystemClock())
    swap_ack, completed = threading.Event(), threading.Event()
    failures: list[BaseException] = []
    original_up = Liveness.up

    def up(live: Liveness, spec: StreamSpec) -> bool:
        answer = original_up(live, spec)
        if spec.segment == "OKX_SWAP":
            swap_ack.set()
        return answer

    monkeypatch.setattr(Liveness, "up", up)
    preparation = io.prepare_key_streams(Venue.OKX, source, **bounds)

    def wait() -> None:
        try:
            preparation.wait_authenticated(**bounds)
        except BaseException as error:  # noqa: BLE001 -- Retain the actual child-thread result.
            failures.append(error)
        finally:
            completed.set()

    waiter = threading.Thread(target=wait)
    try:
        waiter.start()
        assert ws.business_waiting.wait(WAIT_S)
        assert swap_ack.wait(WAIT_S)
        assert not completed.is_set()
        assert subscription.drain() == []
        ws.release_business.set()
        assert completed.wait(WAIT_S)
        assert not failures
        assert subscription.drain() == []
    finally:
        ws.release_business.set()
        waiter.join(WAIT_S)
        assert not waiter.is_alive()
        preparation.close(retirement_deadline_ns=bounds["retirement_deadline_ns"])
        io.stop()
        source.close()
        ws.stop()


def test_repeated_handoffs_prune_joined_groups_but_keep_other_native_sessions(  # noqa: PLR0915 -- One actual mixed-session handoff lifecycle.
    world: World, certs: Certs, monkeypatch: pytest.MonkeyPatch
) -> None:
    keys = _bybit(world)
    world.store("key_okx_keyid", OKX_API.encode("ascii"))
    world.store("key_okx_secret", OKX_SECRET)
    world.store("key_okx_passphrase", OKX_PHRASE)
    old_bybit, okx_ws = WsFake(certs, Venue.BYBIT), WsFake(certs, Venue.OKX)
    servers = [old_bybit, okx_ws]
    relay = Relay()
    bybit_subscription = relay.attach(Venue.BYBIT)
    relay.observe_session(bybit_subscription, "BYBIT_LINEAR")
    relay.scoped_frames(bybit_subscription)
    okx_subscription = relay.attach(Venue.OKX)
    relay.observe_session(okx_subscription, "OKX_SWAP")
    relay.scoped_frames(okx_subscription)
    clock = SystemClock()
    io = composed_io(
        keys,
        certs,
        ports={"stream.bybit.com": old_bybit.port, "ws.okx.com": okx_ws.port},
        relay=relay,
        clock=clock,
    )
    preparations: list[StreamPreparation] = []
    sources: list[PreparedKeySource] = []
    observed = threading.Event()
    marker = '{"arg":{"channel":"orders","instType":"SWAP"},"data":[]}'
    original_publish = Liveness.publish
    mixed = io._streams[0]

    def publish(live: Liveness, spec: StreamSpec, frame: str) -> None:
        original_publish(live, spec, frame)
        if live is mixed.liveness and frame == marker:
            observed.set()

    monkeypatch.setattr(Liveness, "publish", publish)
    try:
        io.start()
        assert mixed.liveness is not None
        mixed.liveness.wait_authenticated(clock=clock, deadline_ns=clock.monotonic_ns() + WAIT_NS)
        bybit_subscription.drain()
        okx_subscription.drain()
        generation = mixed.liveness.generations()[Venue.BYBIT, "BYBIT_LINEAR"]
        previous_candidate = None
        for _rotation in range(2):
            ws = WsFake(certs, Venue.BYBIT)
            servers.append(ws)
            monkeypatch.setattr(io, "_origins", _candidate_origin(ws.port))
            source = PreparedKeySource(venue=Venue.BYBIT, holder=bybit_key())
            sources.append(source)
            bounds = deadlines(clock)
            preparation = io.prepare_key_streams(Venue.BYBIT, source, **bounds)
            preparations.append(preparation)
            preparation.wait_authenticated(**bounds)
            held = io.hold_key_io(Venue.BYBIT, **bounds)
            held.load_published()
            held.commit(preparation)
            source.close()
            assert mixed in io._streams
            assert preparation.streams in io._streams
            assert len(io._streams) == 2
            if previous_candidate is not None:
                assert previous_candidate not in io._streams
            current = preparation.streams.liveness
            assert current is not None
            next_generation = current.generations()[Venue.BYBIT, "BYBIT_LINEAR"]
            assert next_generation > generation
            generation = next_generation
            previous_candidate = preparation.streams
            # Original OKX private AND business workers remain physically active.
            other = [row for row in mixed._threads if row[0].spec.venue is Venue.OKX]
            assert len(other) == 2
            assert all(thread.is_alive() and not stop.is_set() for _session, stop, thread in other)
            observed.clear()
            okx_ws.push(marker)
            assert observed.wait(WAIT_S)
            assert any(
                isinstance(row, ScopedFrame) and row.text == marker
                for row in okx_subscription.drain()
            )
    finally:
        io.stop()
        for preparation in preparations:
            preparation.close(retirement_deadline_ns=preparation._retirement)
        for source in sources:
            source.close()
        keys.drop(Venue.BYBIT)
        keys.drop(Venue.OKX)
        for server in servers:
            server.stop()
