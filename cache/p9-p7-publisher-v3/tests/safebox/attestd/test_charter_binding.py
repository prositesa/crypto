"""Native charter contract/execution unit DATA, never Root or HOME custody proof.

Profiles/account bindings and admitted-profile calls are explicit synthetic DATA.
The existing real helper object/pipes are closed on every path; no IMAGE grant,
provider process, authenticated charter source or production mount is claimed.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

import pytest

from tests.safebox.attestd.test_execution import CALL, EPISODE, Accounts, Pipes
from tests.safebox.attestd.test_server import MemoryWriter, Sink, admitted, service
from tests.safebox.attestd.test_slots import profiles
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader_safebox import wire
from trader_safebox.attestd import execution as owner
from trader_safebox.attestd.helper_client import HandoffKind, HelperHeldError, HelperSession
from trader_safebox.attestd.protocol import (
    BoundCall,
    CallBody,
    CallRun,
    CallRunV2,
    ProtocolError,
    bind_call,
    decode_call,
    decode_request,
    encode_call,
)
from trader_safebox.attestd.render import render_prompt
from trader_safebox.attestd.reply import (
    PreSpawnCode,
    decode_prespawn,
    prespawn_fault_for_call,
)
from trader_safebox.attestd.server import AttestServer, ServiceRefusedError
from trader_safebox.attestd.slots import SlotPool
from trader_safebox.attestd.spawn_profile import RunKind

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from trader_safebox.attestd.render import RenderedPrompt

RAW = "ميثاق عام: café / e\u0301.\n".encode()
SHA = hashlib.sha256(RAW).hexdigest()
WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
LEGACY = (
    b'{"body":{"system_text":"role","user_text":"user"},"call_id":"call1",'
    b'"episode_id":"episode1","kind":"FINAL","model":"gpt-test","role":"FINAL"}'
)


def decision() -> CallRunV2:
    return CallRunV2(
        CALL,
        EPISODE,
        wire.CallKind.FINAL,
        "FINAL",
        "gpt-test",
        CallBody("role", "user", "brain.decision.v1", '{"type":"object"}'),
        SHA,
    )


def bound(*, legacy: bool = False) -> BoundCall:
    value = decision()
    request = (
        CallRun(value.call_id, value.episode_id, value.kind, value.role, value.model, value.body)
        if legacy
        else value
    )
    return bind_call(request, peer_uid=1133, profiles=profiles())


def test_v1_literal_bytes_and_v2_added_fields_have_separate_closed_encodings() -> None:
    assert type(decode_call(LEGACY)) is CallRun
    assert encode_call(decode_call(LEGACY)) == LEGACY
    value = CallRunV2(
        "call1", "episode1", wire.CallKind.FINAL, "FINAL", "gpt-test", CallBody("role", "user"), SHA
    )
    expected = (
        b'{"body":{"system_text":"role","user_text":"user"},"call_id":"call1",'
        b'"episode_id":"episode1","expected_charter_sha256":"'
        + SHA.encode()
        + b'","kind":"FINAL","model":"gpt-test","role":"FINAL","version":"2"}'
    )
    assert encode_call(value) == expected
    assert decode_call(expected) == value
    assert decode_request(expected) == value


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("version", None),
        ("version", 2),
        ("version", True),
        ("version", "1"),
        ("expected_charter_sha256", None),
        ("expected_charter_sha256", True),
        ("expected_charter_sha256", "A" * 64),
        ("expected_charter_sha256", "a" * 63),
        ("expected_charter_sha256", ""),
        ("extra", "unowned"),
    ],
)
def test_v2_fields_never_coerce_or_admit_unknown_fields(field: str, value: object) -> None:
    row = json.loads(encode_call(decision()))
    row[field] = value
    raw = json.dumps(row, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode()
    with pytest.raises(ProtocolError):
        decode_call(raw)


@pytest.mark.parametrize("field", ["version", "expected_charter_sha256"])
def test_partial_v2_never_falls_back_to_legacy(field: str) -> None:
    row = json.loads(encode_call(decision()))
    del row[field]
    with pytest.raises(ProtocolError):
        decode_call(json.dumps(row, sort_keys=True, separators=(",", ":")).encode())


@pytest.mark.parametrize("kind", [RunKind.PROBE, RunKind.STATUS, RunKind.VERSION])
def test_v2_does_not_promote_original_probe_kinds(kind: RunKind) -> None:
    with pytest.raises(ProtocolError, match="decision kind"):
        replace(decision(), kind=kind)


@dataclass
class Charter:
    raw: bytes
    reads: int = 0

    async def charter_core(self) -> bytes:
        self.reads += 1
        return self.raw


class NoGrant:
    def __init__(self) -> None:
        self.requests: list[bytes] = []

    async def grant(
        self,
        data: bytes,
        kind: HandoffKind,
        duration_ms: int,
        revalidate: Callable[[], Awaitable[None]] | None = None,
    ) -> HelperSession:
        self.requests.append(data)
        raise AssertionError(
            f"unexpected IMAGE grant: {kind.value}/{duration_ms}/{revalidate is None}"
        )


@pytest.mark.parametrize("legacy", [False, True], ids=["changed_digest", "missing_digest"])
def test_binding_refuses_before_render_and_helper(
    monkeypatch: pytest.MonkeyPatch, legacy: bool
) -> None:
    pipes, denied, charter = Pipes(), NoGrant(), Charter(RAW + b"changed")
    rendered: list[str] = []

    def capture(call: BoundCall, text: str) -> RenderedPrompt:
        rendered.append(text)
        return render_prompt(call, text)

    monkeypatch.setattr(pipes.helper, "_grant", denied.grant)
    monkeypatch.setattr(owner, "render_prompt", capture)
    execution = owner.HelperExecution(
        profiles(), pipes.helper, pipes.clock, charter=charter, accounts=Accounts()
    )
    try:
        with pytest.raises(HelperHeldError, match=r"^CHARTER_BINDING_REFUSED$"):
            asyncio.run(execution.execute(bound(legacy=legacy)))
        assert denied.requests == []
        assert rendered == []
        assert pipes.input == b""
        assert charter.reads == (0 if legacy else 1)
    finally:
        pipes.close()


def test_matching_raw_unicode_and_legacy_probe_render_without_rewriting() -> None:
    pipes, charter = Pipes(), Charter(RAW)
    execution = owner.HelperExecution(
        profiles(), pipes.helper, pipes.clock, charter=charter, accounts=Accounts()
    )
    try:
        rendered = asyncio.run(execution._render(bound()))
        assert rendered is not None
        assert rendered.charter_core == RAW
        probe = CallRun(
            "probe1",
            None,
            RunKind.PROBE,
            "CANARY",
            "gpt-test",
            CallBody("role", "user", "brain.canary.v1", '{"type":"object"}'),
        )
        observed = asyncio.run(
            execution._render(bind_call(probe, peer_uid=1133, profiles=profiles()))
        )
        assert observed is not None
        assert observed.charter_core == RAW
        assert encode_call(probe) == encode_call(decode_call(encode_call(probe)))
        assert charter.reads == 2
    finally:
        pipes.close()


def test_server_returns_only_the_bound_refusal_and_releases_its_slot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        pipes, denied = Pipes(), NoGrant()
        monkeypatch.setattr(pipes.helper, "_grant", denied.grant)
        table = profiles()
        pool, sink = SlotPool(table), Sink([])
        execution = owner.HelperExecution(
            table, pipes.helper, pipes.clock, charter=Charter(RAW + b"changed"), accounts=Accounts()
        )
        server = AttestServer(
            table, pool, execution=execution, attestation=sink, frame_timeout_ms=1000
        )
        reader, writer = asyncio.StreamReader(), MemoryWriter()
        payload = encode_call(decision())
        reader.feed_data(len(payload).to_bytes(4, "big") + payload)
        try:
            async with asyncio.timeout(WAIT_S):
                await admitted(server, table.for_peer(1133), reader, writer)
            result = bytes(writer.data)
            assert int.from_bytes(result[:4], "big") == len(result) - 4
            assert decode_prespawn(result[4:]) == prespawn_fault_for_call(
                bound(), PreSpawnCode.CHARTER_BINDING_REFUSED
            )
            assert denied.requests == []
            assert sink.events == []
            assert pool.snapshot().total == 0
        finally:
            pipes.close()

    asyncio.run(run())


def test_other_held_errors_do_not_become_charter_refusals() -> None:
    server, _, backend, sink, _ = service()
    backend.error = HelperHeldError("authenticated sbox charter.get producer unavailable")
    with pytest.raises(ServiceRefusedError, match="trusted backend refused"):
        asyncio.run(server._produce(bound()))
    assert sink.events == ["execute"]


def test_unavailable_charter_owner_is_still_a_separate_held_reason() -> None:
    pipes = Pipes()
    execution = owner.HelperExecution(
        profiles(), pipes.helper, pipes.clock, charter=None, accounts=Accounts()
    )
    try:
        with pytest.raises(HelperHeldError, match=r"charter\.get producer unavailable"):
            asyncio.run(execution.execute(bound()))
    finally:
        pipes.close()


class WaitingCharter:
    def __init__(self) -> None:
        self.started, self.release = asyncio.Event(), asyncio.Event()
        self.cancelled = False

    async def charter_core(self) -> bytes:
        self.started.set()
        try:
            await self.release.wait()
            return RAW
        finally:
            self.cancelled = True


def test_cancellation_during_charter_read_releases_slot_without_helper_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        pipes, denied, charter = Pipes(), NoGrant(), WaitingCharter()
        monkeypatch.setattr(pipes.helper, "_grant", denied.grant)
        table = profiles()
        pool, sink = SlotPool(table), Sink([])
        execution = owner.HelperExecution(
            table, pipes.helper, pipes.clock, charter=charter, accounts=Accounts()
        )
        server = AttestServer(
            table, pool, execution=execution, attestation=sink, frame_timeout_ms=1000
        )
        reader, writer = asyncio.StreamReader(), MemoryWriter()
        raw = encode_call(decision())
        reader.feed_data(len(raw).to_bytes(4, "big") + raw)
        task = asyncio.create_task(admitted(server, table.for_peer(1133), reader, writer))
        try:
            async with asyncio.timeout(WAIT_S):
                await charter.started.wait()
                assert pool.snapshot().total == 1
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
            assert charter.cancelled
            assert denied.requests == []
            assert writer.data == b""
            assert sink.events == []
            assert pool.snapshot().total == 0
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            pipes.close()

    asyncio.run(run())
