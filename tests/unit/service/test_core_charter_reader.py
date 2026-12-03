"""Core charter reads over real framing and public synthetic reply bytes.

The existing PairOpener supplies a unit socket pair, not authenticated native
peer, protected IMAGE policy, SafeBox history, boot or release authority.
"""

from __future__ import annotations

import asyncio
import socket
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.adapters.binance.test_user_stream import PairOpener
from trader.adapters.base.sbox_verbs import (
    GateReadRequest,
    LinkFailureError,
    LinkPhase,
    SboxGateReader,
    StreamLink,
    VerbRefusedError,
    _decode_charter_digest,
    read_request_body,
)
from trader.sys.service.sbox_channel import _policy_body, _policy_bytes
from trader_domain.canonical_json import canonical_bytes
from trader_domain.charter import CharterDigest
from trader_domain.clock import ManualClock, SystemClock
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from collections.abc import AsyncIterator


WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
DIGEST = "a" * 64
PAYLOAD: dict[str, object] = {
    "type": "charter.digest",
    "format": 1,
    "revision": 2,
    "core_sha256": DIGEST,
}
V1 = (
    b'{"core_connections":6,"format":"trader.sbox-channel.policy.v1",'
    b'"frame_deadline_ms":1000,"max_frame_bytes":65536,"peer_mode":"uid",'
    b'"peer_uid":1010,"purposes":["gate.read","stream.attach"],'
    b'"socket_path":"/run/trader-sbox/sbox.sock"}\n'
)
V2 = (
    b'{"core_connections":6,"format":"trader.sbox-channel.policy.v2",'
    b'"frame_deadline_ms":1000,"max_frame_bytes":65536,"peer_mode":"uid",'
    b'"peer_uid":1010,"purposes":["gate.read","stream.attach","write.status"],'
    b'"socket_path":"/run/trader-sbox/sbox.sock"}\n'
)


def reply(payload: dict[str, object], *, verb: str = "charter.get") -> bytes:
    return canonical_bytes({"v": 1, "verb": verb, "payload": payload})


@asynccontextmanager
async def pair() -> AsyncIterator[tuple[PairOpener, StreamLink]]:
    client, server = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    remote: StreamLink | None = None
    try:
        reader, writer = await asyncio.open_unix_connection(sock=server)
        remote = StreamLink(reader, writer)
        yield PairOpener(client), remote
    finally:
        try:
            if remote is not None:
                await remote.close()
        finally:
            client.close()
            server.close()


@pytest.mark.parametrize("cancelled", [False, True])
def test_actual_frame_and_eof_survive_success_or_cancellation(*, cancelled: bool) -> None:
    async def scenario() -> None:
        async with pair() as (opener, peer):
            clock = SystemClock()
            reader = SboxGateReader(opener, clock, charter_opener=opener)
            arrived = asyncio.Event()

            async def remote() -> None:
                assert await peer.receive() == canonical_bytes(
                    {"v": 1, "verb": "charter.get", "payload": {}}
                )
                arrived.set()
                if not cancelled:
                    await peer.send(reply(PAYLOAD))
                # The real StreamLink close produces EOF on this same pair.
                with pytest.raises(asyncio.IncompleteReadError):
                    await peer.receive()

            async with asyncio.timeout(WAIT_S), asyncio.TaskGroup() as tasks:
                tasks.create_task(remote())
                call = tasks.create_task(
                    reader.charter_digest(deadline_ns=clock.monotonic_ns() + WAIT_NS)
                )
                await arrived.wait()
                if cancelled:
                    call.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await call
                else:
                    assert await call == CharterDigest(2, DIGEST)
            assert opener.used
            assert reader.connections == 0

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "payload",
    [
        {"refused": "CHARTER_UNAVAILABLE"},
        {**PAYLOAD, "format": True},
        {**PAYLOAD, "format": "1"},
        {**PAYLOAD, "revision": True},
        {**PAYLOAD, "revision": 0},
        {**PAYLOAD, "revision": 1 << 63},
        {**PAYLOAD, "core_sha256": "A" * 64},
        {**PAYLOAD, "core_sha256": "a" * 63},
        {**PAYLOAD, "source": "unowned"},
    ],
)
def test_incoming_digest_requires_its_complete_closed_native_fields(
    payload: dict[str, object],
) -> None:
    with pytest.raises(VerbRefusedError):
        _decode_charter_digest(reply(payload))


def test_another_verb_cannot_supply_a_charter_digest() -> None:
    with pytest.raises(VerbRefusedError):
        _decode_charter_digest(reply(PAYLOAD, verb="gate.read"))


def test_missing_charter_owner_does_not_borrow_the_gate_connection() -> None:
    async def scenario() -> None:
        async with pair() as (opener, _peer):
            clock = SystemClock()
            reader = SboxGateReader(opener, clock)
            with pytest.raises(LinkFailureError) as failure:
                await reader.charter_digest(deadline_ns=clock.monotonic_ns() + WAIT_NS)
            assert (failure.value.phase, failure.value.reason) == (
                LinkPhase.CONNECT,
                "CHARTER_UNAVAILABLE",
            )
            assert not opener.used
            assert reader.connections == 0

    asyncio.run(scenario())


def test_charter_waits_in_the_existing_read_pool_and_keeps_its_original_deadline() -> None:
    async def scenario() -> None:
        async with pair() as (gate, peer), pair() as (charter, _unused):
            clock = ManualClock(0)
            reader = SboxGateReader(gate, clock, max_connections=1, charter_opener=charter)
            request = GateReadRequest("r.1", VenueId.BINANCE, "USD_M", "BN-UM-R-OPEN-ORDERS", {})
            deadline = clock.monotonic_ns() + WAIT_NS
            arrived, queued, release = asyncio.Event(), asyncio.Event(), asyncio.Event()
            failures: list[LinkFailureError] = []

            async def remote() -> None:
                assert await peer.receive() == read_request_body(request)
                arrived.set()
                await release.wait()
                await peer.send(
                    reply(
                        {
                            "fault_phase": None,
                            "not_ready": None,
                            "outcome": "SENT",
                            "refusal": None,
                            "request_id": request.request_id,
                            "sent": {"body": "[]", "rate_headers": {}, "sign_ts": 1, "status": 200},
                        },
                        verb="gate.read",
                    )
                )
                with pytest.raises(asyncio.IncompleteReadError):
                    await peer.receive()

            async def waiting_charter() -> None:
                queued.set()
                with pytest.raises(LinkFailureError) as failure:
                    await reader.charter_digest(deadline_ns=deadline)
                failures.append(failure.value)

            async with asyncio.timeout(WAIT_S), asyncio.TaskGroup() as tasks:
                tasks.create_task(remote())
                ordinary = tasks.create_task(reader.read(request, deadline_ns=deadline))
                await arrived.wait()
                assert reader.connections == 1
                tasks.create_task(waiting_charter())
                await queued.wait()
                assert not charter.used
                # Only the existing functional observation allowance elapses;
                # acquiring the original slot must not mint a later deadline.
                clock.advance_ns(WAIT_NS)
                release.set()
            assert ordinary.result().sent is not None
            assert [(error.phase, error.reason) for error in failures] == [
                (LinkPhase.CONNECT, "DEADLINE")
            ]
            assert not charter.used
            assert reader.connections == 0

    asyncio.run(scenario())


def test_historical_policy_bytes_keep_their_purposes_without_charter_promotion() -> None:
    assert canonical_bytes(_policy_body()) + b"\n" == V1
    assert canonical_bytes(_policy_body(write_status=True)) + b"\n" == V2
    for raw in (V1, V2):
        assert _policy_bytes(raw)
        assert _policy_bytes(raw, purpose="gate.read")
        assert _policy_bytes(raw, purpose="stream.attach")
        assert not _policy_bytes(raw, purpose="charter.get")


@pytest.mark.parametrize("session_liveness", [False, True])
def test_only_explicit_extended_policy_bytes_admit_the_new_charter_purpose(
    *, session_liveness: bool
) -> None:
    raw = (
        canonical_bytes(
            _policy_body(write_status=True, extended=True, session_liveness=session_liveness)
        )
        + b"\n"
    )
    assert _policy_bytes(raw, purpose="charter.get")
    assert not _policy_bytes(raw, purpose="gate.write")
    assert not _policy_bytes(raw, purpose="guard.facts")
    assert not _policy_bytes(raw[:-1], purpose="charter.get")
