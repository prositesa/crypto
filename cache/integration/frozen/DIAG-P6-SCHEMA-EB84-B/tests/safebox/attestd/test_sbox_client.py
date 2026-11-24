"""Paired real SQLite/socket-byte controls with EXPLICIT synthetic install/leases.

The pair fixture bypasses only _open's IMAGE custody+kernel authentication so a
uid1000 test can exercise the actual chunk/commit/ACK code. It never replaces
verification with True. The separate wrong-UID test uses REAL SO_PEERCRED and
proves zero request bytes; no fixture here qualifies target PA-1, root or SI7.
"""

from __future__ import annotations

import asyncio
import json
import os
import socket
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

from tests.safebox.gate.test_attest import (
    Database,
    StoredFixtureCharter,
    database,
    sample_frame,
    synthetic_lease,
    world,
)
from tests.safebox.vault.test_keys import FINGERPRINT
from trader_safebox import wire
from trader_safebox.attestd import sbox_client as owner
from trader_safebox.gate.attest import CHUNK_BYTES, FRAME_CAP, Receiver, canonical, unbase64
from trader_safebox.vault.clock import SystemClock

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable, Mapping

__all__ = ("database", "world")


@dataclass
class PairState:
    frames: list[bytes] = field(default_factory=list)
    drop_next_ack: bool = False


@asynccontextmanager
async def paired(  # noqa: PLR0915 - one scoped owned socket pair and receiver lifecycle
    database: Database,
    monkeypatch: pytest.MonkeyPatch,
    *,
    charter: StoredFixtureCharter | None = None,
    mutate: Callable[[dict[str, object]], dict[str, object]] | None = None,
) -> AsyncIterator[tuple[owner.SboxClient, PairState]]:
    receiver = Receiver(database.store, charter=charter)
    state = PairState()
    tasks: list[asyncio.Task[None]] = []

    async def serve(raw: socket.socket) -> None:
        loop = asyncio.get_running_loop()

        async def exact(size: int) -> bytes:
            data = bytearray()
            while len(data) < size:
                part = await loop.sock_recv(raw, size - len(data))
                if not part:
                    raise EOFError
                data.extend(part)
            return bytes(data)

        try:
            with synthetic_lease() as lease:
                while True:
                    length = int.from_bytes(await exact(4), "big")
                    assert 0 < length <= FRAME_CAP
                    body = await exact(length)
                    state.frames.append(body)
                    outer: dict[str, object] = json.loads(body)
                    assert canonical(outer) == body
                    assert type(outer["v"]) is int
                    assert outer["v"] == 1
                    verb = cast("str", outer["verb"])
                    payload = cast("Mapping[str, object]", outer["payload"])
                    value = receiver.handlers()[verb](lease, payload)
                    assert value is not None
                    answer = dict(value)
                    if answer.get("type") == "attest.ack" and state.drop_next_ack:
                        state.drop_next_ack = False
                        return  # actual committed row survives, client sees only EOF
                    if mutate is not None:
                        answer = mutate(answer)
                    reply = canonical({"payload": answer, "v": 1, "verb": verb})
                    assert len(reply) <= FRAME_CAP
                    await loop.sock_sendall(raw, len(reply).to_bytes(4, "big") + reply)
        except EOFError:
            return
        finally:
            raw.close()

    async def open_fixture(_client: owner.SboxClient) -> tuple[owner._Connection, str]:
        left, right = socket.socketpair()
        left.setblocking(False)  # noqa: FBT003 - native socket API
        right.setblocking(False)  # noqa: FBT003 - native socket API
        tasks.append(asyncio.create_task(serve(right)))
        return owner._Connection(left, SystemClock()), FINGERPRINT

    monkeypatch.setattr(owner.SboxClient, "_open", open_fixture)
    try:
        yield owner.SboxClient(Path("/synthetic-only"), SystemClock(), peer_auth="uid"), state
    finally:
        for task in tasks:
            if not task.done():
                task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


def test_actual_chunk_pair_commit_and_closed_ack(
    database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def exercise() -> None:
        frame = sample_frame(answer="\x01" * wire.MAX_ANSWER_BYTES)
        raw = wire.encode(frame)
        assert len(raw) > FRAME_CAP
        async with paired(database, monkeypatch) as (client, state):
            assert await client.submit(frame) is True
            row = database.store.lookup(frame.call_id)
            assert row is not None
            assert row.frame == raw
            assert row.recv_ns == 10_000
            chunks = [json.loads(body) for body in state.frames if b'"op":"chunk"' in body]
            assert len(chunks) > 1
            assert all(len(body) <= FRAME_CAP for body in state.frames)
            sizes = [len(unbase64(chunk["payload"]["data_b64"], CHUNK_BYTES)) for chunk in chunks]
            assert sum(sizes, 0) == len(raw)

    asyncio.run(exercise())


def test_ack_drop_is_unknown_then_retry_recovers_first_durable_row(
    database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def exercise() -> None:
        frame = sample_frame()
        async with paired(database, monkeypatch) as (client, state):
            state.drop_next_ack = True
            with pytest.raises(owner.SboxError):
                await client.submit(frame)
            first = database.store.lookup(frame.call_id)
            assert first is not None
            database.clock.advance_ns(200)
            assert await client.submit(frame) is True
            assert database.store.lookup(frame.call_id) == first
            assert sum(b'"op":"chunk"' in data for data in state.frames) == 1

    asyncio.run(exercise())


@pytest.mark.parametrize(
    "changed",
    [
        "provider_id",
        "frame_sha256",
        "answer_sha256",
        "approval_sha256",
        "recv_ns",
        "format",
        "extra",
    ],
)
def test_identity_digest_type_or_extra_ack_field_never_success(
    database: Database, monkeypatch: pytest.MonkeyPatch, changed: str
) -> None:
    def damage(answer: dict[str, object]) -> dict[str, object]:
        if answer.get("type") == "attest.ack":
            answer[changed] = True if changed in {"recv_ns", "format"} else "forged"
        return answer

    async def exercise() -> None:
        async with paired(database, monkeypatch, mutate=damage) as (client, _state):
            with pytest.raises(owner.SboxError):
                await client.submit(sample_frame())

    asyncio.run(exercise())


def test_last_progress_is_not_a_durable_ack(
    database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    def progress(answer: dict[str, object]) -> dict[str, object]:
        if answer.get("type") == "attest.ack":
            return {"type": "attest.progress", "format": 1}
        return answer

    async def exercise() -> None:
        async with paired(database, monkeypatch, mutate=progress) as (client, _state):
            with pytest.raises(owner.SboxError):
                await client.submit(sample_frame())

    asyncio.run(exercise())


def test_actual_pair_charter_bytes_hash_and_missing_si7_owner(
    database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def exercise() -> None:
        async with paired(database, monkeypatch) as (client, _state):
            with pytest.raises(owner.SboxError):
                await client.charter_core()
        raw = "ميثاق تجريبي محفوظ للاختبار فقط".encode()
        async with paired(database, monkeypatch, charter=StoredFixtureCharter(raw)) as (
            client,
            _state,
        ):
            assert await client.charter_core() == raw

    asyncio.run(exercise())


def test_charter_digest_mismatch_never_reaches_prompt(
    database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    def damage(answer: dict[str, object]) -> dict[str, object]:
        if answer.get("type") == "charter.core":
            answer["core_sha256"] = "0" * 64
        return answer

    async def exercise() -> None:
        async with paired(
            database, monkeypatch, charter=StoredFixtureCharter(b"fixture"), mutate=damage
        ) as (client, _state):
            with pytest.raises(owner.SboxError):
                await client.charter_core()

    asyncio.run(exercise())


def test_native_wrong_sbox_uid_is_refused_before_any_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert os.getuid() == 1000  # test host only, not a synthetic peer identity

    async def exercise() -> None:
        path = tmp_path / "wrong-owner.sock"
        listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        listener.bind(str(path))
        listener.listen(1)
        listener.setblocking(False)  # noqa: FBT003 - native socket API
        info = path.lstat()
        # Bypass only rootinstall/ROmount preconditions to isolate the ACTUAL
        # kernel refusal; peer UID is not patched or accepted as caller data.
        monkeypatch.setattr(owner, "installed_approval", lambda _: FINGERPRINT)
        monkeypatch.setattr(owner, "_endpoint", lambda: (path, (info.st_dev, info.st_ino)))
        client = owner.SboxClient(Path("/synthetic-only"), SystemClock(), peer_auth="uid")
        try:
            with pytest.raises(owner.SboxError):
                await client.submit(sample_frame())
            accepted, _ = await asyncio.get_running_loop().sock_accept(listener)
            try:
                accepted.setblocking(False)  # noqa: FBT003 - native socket API
                async with asyncio.timeout(1):
                    assert await asyncio.get_running_loop().sock_recv(accepted, 1) == b""
            finally:
                accepted.close()
        finally:
            listener.close()
            path.unlink()

    asyncio.run(exercise())


def test_pa2_missing_real_key_owner_holds_before_identity_or_socket_bytes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def unexpected(*_args: object) -> object:
        raise AssertionError("PA2 must hold before public identity/socket I/O")

    monkeypatch.setattr(owner, "installed_approval", unexpected)
    monkeypatch.setattr(owner, "_endpoint", unexpected)
    client = owner.SboxClient(Path("/unused"), SystemClock(), peer_auth="key")
    with pytest.raises(owner.SboxError, match="HELD_SBOX_PA2_KEY_OWNER_UNAVAILABLE"):
        asyncio.run(client._open())


@pytest.mark.parametrize(
    "raw",
    [
        b'{"payload":{},"v":1,"v":1,"verb":"attest"}',
        b'{"payload":{},"v":true,"verb":"attest"}',
        b'{"payload":{},"v":1.0,"verb":"attest"}',
        b'{"payload":{},"v":1,"verb":"charter.get"}',
        b'{"payload": {},"v":1,"verb":"attest"}',
        b'{"payload":{},"unknown":1,"v":1,"verb":"attest"}',
        b'{"payload":[],"v":1,"verb":"attest"}',
        b"x" * (FRAME_CAP + 1),
    ],
)
def test_generic_si5_reply_decoder_is_strict(raw: bytes) -> None:
    with pytest.raises(owner.SboxError):
        owner.decode_answer(raw, "attest")


def test_codec_matches_exact_existing_si5_v1_outer_literal() -> None:
    body = canonical(
        {"payload": {"format": 1, "type": "attest.progress"}, "v": 1, "verb": "attest"}
    )
    assert body == b'{"payload":{"format":1,"type":"attest.progress"},"v":1,"verb":"attest"}'
    assert owner.decode_answer(body, "attest") == {"format": 1, "type": "attest.progress"}
