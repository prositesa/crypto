"""Actual production owner composition with explicitly synthetic leaf DATA.

Release/profile pins, protected-budget results, inherited-listener custody and
service lifecycle leaves below are unit seams. They prove neither an approved
release nor UID1120/Root/RO/native-clock/P0/provider readiness. Every runtime
producer object remains the real HelperClient, SboxClient or AccountBindings;
no test port returns an ACK, charter, identity proof or account authorization.
"""

from __future__ import annotations

import asyncio
import errno
import os
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

from tests.safebox.attestd.test_slots import profiles
from trader_safebox.attestd import helper_client as helper_module
from trader_safebox.attestd import runtime as owner
from trader_safebox.attestd import status_current_release as status_release
from trader_safebox.attestd.accounts import AccountBindings
from trader_safebox.attestd.execution import AccountBindingPort, HelperExecution
from trader_safebox.attestd.helper_client import HelperClient
from trader_safebox.attestd.sbox_client import SboxClient
from trader_safebox.attestd.server import AttestServer
from trader_safebox.attestd.slots import SlotPool
from trader_safebox.attestd.transport_policy import AttestdBudgets, RuntimePolicyError
from trader_safebox.gate.peerauth import PEER_AUTH
from trader_safebox.vault.clock import SystemClock

if TYPE_CHECKING:
    import socket
    from collections.abc import Iterator

    from trader_safebox.attestd.identity import IdentityPort
    from trader_safebox.attestd.spawn_profile import ProfileTable
    from trader_safebox.vault.clock import Clock

FRAME_MS = 1337
CLEANUP_MS = 2345
FAILURE = "synthetic lifecycle failure"


def release_data() -> owner.ReleaseIdentity:
    return owner.ReleaseIdentity(
        Path("/opt/brain-sb/SYNTHETIC-inputs-v1"), 1, "a" * 64, "b" * 64, profiles()
    )


def budget_data() -> AttestdBudgets:
    return AttestdBudgets(FRAME_MS, CLEANUP_MS, "c" * 64)


class AnchorResources:
    """Three real owned FDs, with NO native identity/proof or producer capability."""

    def __init__(self, events: list[str]) -> None:
        self.events = events
        flags = os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
        self.descriptors = [os.open("/proc", flags) for _ in range(3)]
        self.original = tuple(self.descriptors)

    def close(self) -> None:
        self.events.append("anchors.close")
        for descriptor in self.descriptors:
            os.close(descriptor)
        self.descriptors.clear()


class OwnerTrace:
    def __init__(self) -> None:
        self.events: list[str] = []
        self.helpers: list[HelperClient] = []
        self.backends: list[SboxClient] = []
        self.accounts: list[AccountBindings] = []
        self.anchors: list[AnchorResources] = []


@contextmanager
def trace_actual_owners(
    monkeypatch: pytest.MonkeyPatch, *, seed_resources: bool = False, close_error: bool = False
) -> Iterator[OwnerTrace]:
    """Instrument constructors, calling their real implementations unchanged."""
    trace = OwnerTrace()
    monkeypatch.setattr(owner, "release_identity", lambda _path: release_data())
    monkeypatch.setattr(status_release, "installed_approval", lambda _path: "c" * 64)
    helper_init, helper_close = HelperClient.__init__, HelperClient.close_identity
    backend_init, accounts_init = SboxClient.__init__, AccountBindings.__init__

    def construct_helper(
        self: HelperClient, clock: Clock, *, frame_timeout_ms: int, cleanup_timeout_ms: int
    ) -> None:
        helper_init(
            self, clock, frame_timeout_ms=frame_timeout_ms, cleanup_timeout_ms=cleanup_timeout_ms
        )
        trace.helpers.append(self)
        if seed_resources:
            resources = AnchorResources(trace.events)
            trace.anchors.append(resources)
            # Resource ownership seam only. _clock_cache remains None and this
            # object cannot pass HelperClient's concrete native-view checks.
            self._clock_view = cast("helper_module._LocalClockView", resources)

    def construct_backend(self: SboxClient, release: Path, clock: Clock, *, peer_auth: str) -> None:
        backend_init(self, release, clock, peer_auth=peer_auth)
        trace.backends.append(self)

    def construct_accounts(
        self: AccountBindings,
        clock: Clock,
        table: ProfileTable,
        *,
        identity: IdentityPort | None = None,
    ) -> None:
        accounts_init(self, clock, table, identity=identity)
        trace.accounts.append(self)

    def close_helper(self: HelperClient) -> None:
        trace.events.append("identity.close")
        helper_close(self)
        if close_error:
            raise OSError(FAILURE)

    async def forbidden_operation(*_args: object, **_kwargs: object) -> object:
        raise AssertionError("startup attempted helper/sbox/account operation bytes")

    monkeypatch.setattr(HelperClient, "__init__", construct_helper)
    monkeypatch.setattr(HelperClient, "close_identity", close_helper)
    monkeypatch.setattr(SboxClient, "__init__", construct_backend)
    monkeypatch.setattr(AccountBindings, "__init__", construct_accounts)
    for target, names in (
        (HelperClient, ("_connect",)),
        (SboxClient, ("_open",)),
        (AccountBindings, ("bind", "for_call", "revalidate")),
    ):
        for name in names:
            monkeypatch.setattr(target, name, forbidden_operation)
    try:
        yield trace
    finally:
        # A failed positive oracle must not leak fixture FDs into pytest.
        # Call the actual cleanup directly, without adding a production event.
        for helper in trace.helpers:
            helper_close(helper)


def assert_closed_descriptors(descriptors: tuple[int, ...]) -> None:
    for descriptor in descriptors:
        with pytest.raises(OSError, match="Bad file descriptor") as caught:
            os.fstat(descriptor)
        assert caught.value.errno == errno.EBADF


def test_actual_factory_constructs_one_shared_clock_profile_and_real_owner_graph(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    identity, clock = release_data(), SystemClock()
    loads: list[str] = []

    def protected_budget_leaf() -> AttestdBudgets:
        loads.append("protected-policy-load")
        return budget_data()

    monkeypatch.setattr(owner, "load_transport_budgets", protected_budget_leaf)
    with trace_actual_owners(monkeypatch) as trace:
        composition = owner._production_composition(identity, clock)
        assert type(composition) is owner._RuntimeComposition
        assert type(composition.inputs) is owner.RuntimeInputs
        assert loads == ["protected-policy-load"]
        assert len(trace.helpers) == len(trace.backends) == len(trace.accounts) == 1
        assert type(composition.helper) is HelperClient
        assert composition.helper.clock is clock
        assert (
            composition.helper.frame_timeout_ms == composition.inputs.frame_timeout_ms == FRAME_MS
        )
        assert (
            composition.helper.cleanup_timeout_ms
            == composition.inputs.helper_cleanup_timeout_ms
            == CLEANUP_MS
        )
        backend, accounts = trace.backends[0], trace.accounts[0]
        assert type(backend) is SboxClient
        assert composition.inputs.charter is backend
        assert composition.inputs.attestation is backend
        assert backend._clock is clock
        assert backend._release is identity.path
        assert backend._peer_auth == PEER_AUTH
        assert type(accounts) is AccountBindings
        assert composition.inputs.accounts is accounts
        assert accounts.clock is clock
        assert accounts.profiles is identity.profiles
        assert accounts.identity is composition.helper
        composition.inputs.__post_init__()
        pool = SlotPool(identity.profiles)
        server = owner._OwnedServer(
            identity.profiles, pool, inputs=composition.inputs, helper=composition.helper
        )
        assert type(server._execution) is HelperExecution
        assert server._execution.accounts is accounts
        assert server._execution.charter is backend
        assert server._execution.helper is composition.helper
        assert server._slots is pool
        assert server._signin is not None
        assert server._signin.uses(pool)
        assert server._attestation is backend
        assert trace.events == []  # Construction performs no transport/account operation.


@pytest.mark.parametrize("stage", ["peer-auth", "profiles"])
def test_real_constructor_failure_closes_owned_helper_resources_once(
    monkeypatch: pytest.MonkeyPatch,
    stage: str,
) -> None:
    identity = release_data()
    monkeypatch.setattr(owner, "load_transport_budgets", budget_data)
    if stage == "peer-auth":
        monkeypatch.setattr(owner, "PEER_AUTH", "unsupported")
    else:
        identity = owner.ReleaseIdentity(
            identity.path,
            identity.sequence,
            identity.bundle_sha256,
            identity.table_sha256,
            cast("ProfileTable", object()),
        )
    with trace_actual_owners(monkeypatch, seed_resources=True) as trace:
        with pytest.raises(
            ValueError, match=r"HELD_SBOX_ATTEST_TRANSPORT|account context unavailable"
        ):
            owner._production_composition(identity, SystemClock())
        assert len(trace.helpers) == len(trace.anchors) == 1
        assert trace.events == ["identity.close", "anchors.close"]
        assert trace.helpers[0]._clock_cache is None
        assert trace.helpers[0]._clock_view is None
        assert_closed_descriptors(trace.anchors[0].original)


class ListenerLeaf:
    """No socket/accept/peer proof: one real owned FD and local lifecycle events."""

    def __init__(self, events: list[str]) -> None:
        self.events = events
        self.descriptor = os.open("/proc", os.O_PATH | os.O_DIRECTORY | os.O_CLOEXEC)
        self.original_descriptor = self.descriptor
        self.backlogs: list[int] = []

    def listen(self, backlog: int) -> None:
        self.backlogs.append(backlog)
        self.events.append("listener.backlog")

    def close(self) -> None:
        self.events.append("listener.close")
        if self.descriptor >= 0:
            os.close(self.descriptor)
            self.descriptor = -1


def test_default_entrypoint_budget_failure_is_fixed_inputs_hold_before_relisten_or_ready(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    with trace_actual_owners(monkeypatch) as trace:
        listener = ListenerLeaf(trace.events)

        def release_leaf(_path: Path) -> owner.ReleaseIdentity:
            trace.events.append("release.identity")
            return release_data()

        def adopt_leaf(descriptor: int) -> socket.socket:
            assert descriptor == owner.LISTEN_FD
            trace.events.append("listener.adopt")
            return cast("socket.socket", listener)

        def policy_refusal() -> AttestdBudgets:
            trace.events.append("protected-policy-load")
            raise RuntimePolicyError("synthetic missing protected policy")

        async def never_relisten(*_args: object, **_kwargs: object) -> None:
            raise AssertionError("missing protected policy reached relisten/admission")

        monkeypatch.setattr(owner, "release_identity", release_leaf)
        monkeypatch.setattr(owner, "adopt_listener", adopt_leaf)
        monkeypatch.setattr(owner, "load_transport_budgets", policy_refusal)
        monkeypatch.setattr(owner, "relisten", never_relisten)
        try:
            assert (
                owner.main(
                    [
                        "--trusted-release",
                        "/opt/brain-sb/SYNTHETIC-inputs-v1",
                        "--listen-fd",
                        "3",
                    ]
                )
                == 78
            )
            captured = capsys.readouterr()
            assert captured.out == ""
            assert captured.err == owner.StartupCode.INPUTS.value + "\n"
            assert trace.events == [
                "release.identity",
                "listener.adopt",
                "protected-policy-load",
                "listener.close",
            ]
            assert trace.helpers == []
            assert trace.backends == []
            assert trace.accounts == []
            assert_closed_descriptors((listener.original_descriptor,))
        finally:
            listener.close()


def test_release_refusal_precedes_listener_and_budget_composition(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[str] = []

    def release_refusal(_path: Path) -> owner.ReleaseIdentity:
        events.append("release.refused")
        raise owner.StartupHeldError(owner.StartupCode.RELEASE)

    def forbidden_leaf(*_args: object) -> object:
        raise AssertionError("release refusal reached listener/budget composition")

    monkeypatch.setattr(owner, "release_identity", release_refusal)
    monkeypatch.setattr(owner, "adopt_listener", forbidden_leaf)
    monkeypatch.setattr(owner, "load_transport_budgets", forbidden_leaf)
    with pytest.raises(owner.StartupHeldError) as caught:
        asyncio.run(owner.run(release_data().path, owner.LISTEN_FD))
    assert caught.value.code is owner.StartupCode.RELEASE
    assert events == ["release.refused"]


@pytest.mark.parametrize("missing", ["for_call", "revalidate"])
def test_runtime_inputs_refuses_legacy_account_predicate_without_new_context_methods(
    missing: str,
) -> None:
    backend = SboxClient(release_data().path, SystemClock(), peer_auth=PEER_AUTH)
    legacy = type(
        "LegacyAccountShape",
        (),
        {
            name: (lambda *_args: None)
            for name in ("bind", "for_call", "revalidate")
            if name != missing
        },
    )()
    with pytest.raises(owner.StartupHeldError) as caught:
        owner.RuntimeInputs(
            FRAME_MS, CLEANUP_MS, backend, backend, cast("AccountBindingPort", legacy)
        )
    assert caught.value.code is owner.StartupCode.INPUTS


async def attach_waiting_connection(server: owner._OwnedServer, events: list[str]) -> None:
    entered = asyncio.Event()

    async def owned_connection() -> None:
        entered.set()
        try:
            await asyncio.Event().wait()
        finally:
            events.append("connection.cleanup")

    server.connections.add(asyncio.create_task(owned_connection()))
    async with asyncio.timeout(1):
        await entered.wait()


class ServiceLeaf:
    def __init__(self, events: list[str], failure: str) -> None:
        self.events, self.failure = events, failure

    def close(self) -> None:
        self.events.append("service.close")
        if self.failure == "service.close":
            raise OSError(FAILURE)

    async def wait_closed(self) -> None:
        self.events.append("service.wait_closed")
        if self.failure == "service.wait_closed":
            raise OSError(FAILURE)


def assert_runtime_cleanup_order(
    trace: OwnerTrace, listener: ListenerLeaf, servers: list[owner._OwnedServer]
) -> None:
    assert len(trace.helpers) == len(trace.backends) == len(trace.accounts) == 1
    assert servers[0]._execution is not None
    assert type(servers[0]._execution) is HelperExecution
    assert servers[0]._execution.accounts is trace.accounts[0]
    events = trace.events
    assert events.index("release.identity") < events.index("listener.adopt")
    assert events.index("listener.adopt") < events.index("protected-policy-load")
    assert events.index("protected-policy-load") < events.index("listener.relisten")
    assert events.index("listener.relisten") < events.index("service.start")
    assert events.index("service.close") < events.index("connections.close")
    assert events.index("connections.close") < events.index("connection.cleanup")
    if "service.wait_closed" in events:
        assert events.index("connection.cleanup") < events.index("service.wait_closed")
    assert events.index("connection.cleanup") < events.index("identity.close")
    assert events.index("identity.close") < events.index("anchors.close")
    assert events.index("anchors.close") < events.index("listener.close")
    assert listener.backlogs == [owner._LISTEN_BACKLOG]
    assert_closed_descriptors((*trace.anchors[0].original, listener.original_descriptor))


@pytest.mark.parametrize(
    "failure",
    ["none", "service.close", "service.wait_closed", "connections.close", "identity.close"],
)
def test_runtime_stop_closes_connections_then_identity_anchors_and_listener_even_on_error(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    failure: str,
) -> None:
    with trace_actual_owners(
        monkeypatch,
        seed_resources=True,
        close_error=failure == "identity.close",
    ) as trace:
        listener = ListenerLeaf(trace.events)
        captured_servers: list[owner._OwnedServer] = []
        actual_close_connections = owner._OwnedServer.close_connections

        def release_leaf(_path: Path) -> owner.ReleaseIdentity:
            trace.events.append("release.identity")
            return release_data()

        def adopt_leaf(_descriptor: int) -> socket.socket:
            trace.events.append("listener.adopt")
            return cast("socket.socket", listener)

        def budget_leaf() -> AttestdBudgets:
            trace.events.append("protected-policy-load")
            return budget_data()

        async def relisten_leaf(_listener: socket.socket, *, timeout_ms: int) -> None:
            assert timeout_ms == FRAME_MS
            trace.events.append("listener.relisten")

        async def start_leaf(self: owner._OwnedServer, _listener: socket.socket) -> asyncio.Server:
            captured_servers.append(self)
            trace.events.append("service.start")
            await attach_waiting_connection(self, trace.events)
            return cast("asyncio.Server", ServiceLeaf(trace.events, failure))

        async def close_connections(self: owner._OwnedServer, *, timeout_ms: int) -> None:
            assert timeout_ms == FRAME_MS + CLEANUP_MS
            trace.events.append("connections.close")
            await actual_close_connections(self, timeout_ms=timeout_ms)
            if failure == "connections.close":
                raise owner.StartupHeldError(owner.StartupCode.SHUTDOWN)

        monkeypatch.setattr(owner, "release_identity", release_leaf)
        monkeypatch.setattr(owner, "adopt_listener", adopt_leaf)
        monkeypatch.setattr(owner, "load_transport_budgets", budget_leaf)
        monkeypatch.setattr(owner, "relisten", relisten_leaf)
        monkeypatch.setattr(owner._OwnedServer, "start", start_leaf)
        monkeypatch.setattr(owner._OwnedServer, "close_connections", close_connections)
        try:
            stopped = asyncio.Event()
            stopped.set()
            if failure == "none":
                asyncio.run(owner.run(release_data().path, owner.LISTEN_FD, stop=stopped))
            else:
                with pytest.raises(
                    (OSError, owner.StartupHeldError),
                    match=r"synthetic lifecycle failure|HELD_ATTESTD_CLEANUP_UNCONFIRMED",
                ):
                    asyncio.run(owner.run(release_data().path, owner.LISTEN_FD, stop=stopped))
            assert (
                capsys.readouterr().out == "READY_ATTESTD\n"
            )  # Listener only, no provider/account claim.
            assert_runtime_cleanup_order(trace, listener, captured_servers)
        finally:
            listener.close()


class LateWriterLeaf:
    """Local close ordering only; no accepted socket/peer/admission assertion."""

    def __init__(self) -> None:
        self.events: list[str] = []

    def close(self) -> None:
        self.events.append("writer.close")

    async def wait_closed(self) -> None:
        self.events.append("writer.wait_closed")


def test_actual_owned_server_retires_late_writer_before_any_backend_or_slot_admission(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(owner, "load_transport_budgets", budget_data)

    async def forbidden_base_handler(*_args: object) -> None:
        raise AssertionError("late writer reached base handler/backend admission")

    monkeypatch.setattr(AttestServer, "handle_connection", forbidden_base_handler)
    with trace_actual_owners(monkeypatch) as trace:
        identity = release_data()
        composition = owner._production_composition(identity, SystemClock())
        slots = SlotPool(identity.profiles)
        server = owner._OwnedServer(
            identity.profiles, slots, inputs=composition.inputs, helper=composition.helper
        )
        writer = LateWriterLeaf()

        async def run() -> None:
            await server.close_connections(timeout_ms=FRAME_MS + CLEANUP_MS)
            await server.handle_connection(
                asyncio.StreamReader(), cast("asyncio.StreamWriter", writer)
            )

        asyncio.run(run())
        assert writer.events == ["writer.close", "writer.wait_closed"]
        assert not server.connections
        assert slots.snapshot().total == 0
        assert trace.events == []


async def deliver_cancellation(task: asyncio.Task[None]) -> None:
    """FIFO loop callback barrier, without a racing sleep or retry."""
    assert task.cancel()
    boundary: asyncio.Future[None] = asyncio.get_running_loop().create_future()
    asyncio.get_running_loop().call_soon(boundary.set_result, None)
    await boundary


@pytest.mark.parametrize("cleanup_result", ["complete", "held"])
def test_actual_shutdown_join_survives_repeated_caller_cancel_and_preserves_cleanup_result(
    cleanup_result: str,
) -> None:
    async def run() -> None:
        events: list[str] = []
        entered, joined, release = asyncio.Event(), asyncio.Event(), asyncio.Event()

        async def cleanup_owner() -> None:
            events.append("cleanup.start")
            entered.set()
            await release.wait()
            events.append("cleanup.complete")
            if cleanup_result == "held":
                raise owner.StartupHeldError(owner.StartupCode.SHUTDOWN)

        cleanup = asyncio.create_task(cleanup_owner())

        async def join_owner() -> None:
            joined.set()
            await owner._join_shutdown(cleanup)

        join = asyncio.create_task(join_owner())
        try:
            async with asyncio.timeout(1):
                await entered.wait()
                await joined.wait()
                await deliver_cancellation(join)
                assert not cleanup.done()
                await deliver_cancellation(join)
                assert join.cancelling() == 2
                assert not cleanup.done()
                release.set()
                if cleanup_result == "held":
                    with pytest.raises(owner.StartupHeldError) as caught:
                        await join
                    assert caught.value.code is owner.StartupCode.SHUTDOWN
                else:
                    with pytest.raises(asyncio.CancelledError):
                        await join
            assert cleanup.done()
            assert not cleanup.cancelled()
            assert events == ["cleanup.start", "cleanup.complete"]
        finally:
            release.set()
            for task in (cleanup, join):
                if not task.done():
                    task.cancel()
            await asyncio.gather(cleanup, join, return_exceptions=True)

    asyncio.run(run())
