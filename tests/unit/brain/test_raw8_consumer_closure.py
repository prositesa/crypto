"""Real RAW codecs, server routing and render checks with declared unit DATA.

Profiles, charter bytes, account selection and the internal peer identity are
synthetic. The existing fixture owns real pipes/sockets, but no authenticated
provider, native charter producer, IMAGE, paid request or financial effect runs.
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import replace
from typing import TYPE_CHECKING, cast

import pytest

from tests.safebox.attestd.test_execution import Accounts, Charter, Pipes, bound
from tests.safebox.attestd.test_server import MemoryWriter
from tests.safebox.attestd.test_signin import FakePort, FakeProcess
from tests.safebox.attestd.test_slots import profiles
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain.test_attest_client import CALL, context
from tests.unit.brain.test_runner import _coordinator
from tests.unit.brain.test_wire import STARTED_NS
from trader_domain.brain_canary import CANARY_SCHEMA_ID, canary_schema_bytes
from trader_domain.brain_outputs import schema_bytes
from trader_domain.brain_specs import GROK_SPEC
from trader_domain.brain_wire import BrainCallRequest, BrainReason
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import ManualClock
from trader_harness.supervisor import attest_output
from trader_harness.supervisor.attest_client import encode_call_payload
from trader_harness.supervisor.runner import AdmissionRefusal
from trader_safebox.attestd.execution import HelperExecution
from trader_safebox.attestd.helper_client import HelperHeldError, HelperSession
from trader_safebox.attestd.protocol import (
    CallBody,
    CallRun,
    CallRunV2,
    NativeCallRun,
    ProtocolError,
    bind_call,
    decode_call,
    encode_call,
)
from trader_safebox.attestd.reply import (
    PreSpawnCode,
    encode_prespawn,
    prespawn_fault_for_call,
)
from trader_safebox.attestd.server import AttestServer, read_call
from trader_safebox.attestd.signin import PeerIdentity, SignInRelay
from trader_safebox.attestd.slots import SlotPool
from trader_safebox.attestd.spawn_profile import RunKind

if TYPE_CHECKING:
    from collections.abc import Iterator

    from trader_safebox import wire

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


@pytest.fixture
def pipe_data() -> Iterator[Pipes]:
    pipes = Pipes()
    try:
        yield pipes
    finally:
        pipes.close()


def _legacy(source: CallRunV2) -> CallRun:
    return CallRun(
        source.call_id, source.episode_id, source.kind, source.role, source.model, source.body
    )


def _framed(source: NativeCallRun) -> asyncio.StreamReader:
    body = encode_call(source)
    reader = asyncio.StreamReader()
    reader.feed_data(len(body).to_bytes(4, "big") + body)
    return reader


class _NoAttestation:
    async def submit(self, _frame: wire.AttestFrame) -> bool:
        raise AssertionError("a pre-render refusal must not attest")


def test_original_raw6_literal_and_default_none_keep_their_exact_bytes() -> None:
    original = context()
    assert original.expected_charter_sha256 is None
    assert encode_call_payload(original, original.request) == CALL
    decoded = decode_call(CALL)
    assert type(decoded) is CallRun
    assert encode_call(decoded) == CALL


@pytest.mark.parametrize("version", [1, 2])
def test_actual_framed_call_reader_returns_the_explicit_native_version(version: int) -> None:
    source = bound().request
    assert isinstance(source, CallRunV2)
    request = _legacy(source) if version == 1 else source

    async def scenario() -> None:
        async with asyncio.timeout(WAIT_S):
            result = await read_call(_framed(request), frame_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        assert type(result) is (CallRun if version == 1 else CallRunV2)
        assert encode_call(result) == encode_call(request)

    asyncio.run(scenario())


@pytest.mark.parametrize("case", ["legacy-decision", "missing-charter", "mismatched-charter"])
def test_actual_render_refusals_precede_every_helper_request(
    pipe_data: Pipes, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    source = bound()
    assert isinstance(source.request, CallRunV2)
    request: NativeCallRun = source.request
    if case == "legacy-decision":
        request = _legacy(source.request)
    elif case == "mismatched-charter":
        request = replace(source.request, expected_charter_sha256="f" * 64)
    selected = bind_call(request, peer_uid=source.profile.runner_uid, profiles=profiles())
    called = 0

    async def forbidden(*_args: object, **_kwargs: object) -> HelperSession:
        nonlocal called
        called += 1
        raise AssertionError("binding refusal must precede helper start")

    monkeypatch.setattr(pipe_data.helper, "start_call", forbidden)
    execution = HelperExecution(
        profiles(),
        pipe_data.helper,
        pipe_data.clock,
        charter=None if case == "missing-charter" else Charter(),
        accounts=Accounts(),
    )

    async def scenario() -> None:
        reason = (
            r"charter\.get producer unavailable"
            if case == "missing-charter"
            else "CHARTER_BINDING_REFUSED"
        )
        async with asyncio.timeout(WAIT_S):
            with pytest.raises(HelperHeldError, match=reason):
                await execution.execute(selected)
        assert called == 0
        assert pipe_data.session._owned

    asyncio.run(scenario())


def test_raw6_probe_and_matching_raw8_render_use_the_original_charter_port(
    pipe_data: Pipes,
) -> None:
    execution = HelperExecution(
        profiles(), pipe_data.helper, pipe_data.clock, charter=Charter(), accounts=Accounts()
    )
    decision = bound()
    probe = bind_call(
        CallRun(
            "probe1",
            None,
            RunKind.PROBE,
            "FINAL",
            "gpt-test",
            CallBody("role", "user", CANARY_SCHEMA_ID, canary_schema_bytes().decode("ascii")),
        ),
        peer_uid=decision.profile.runner_uid,
        profiles=profiles(),
    )

    async def scenario() -> None:
        async with asyncio.timeout(WAIT_S):
            assert await execution._render(probe) is not None
            assert await execution._render(decision) is not None
        assert pipe_data.session._owned

    asyncio.run(scenario())


@pytest.mark.parametrize("with_relay", [False, True])
def test_actual_authenticated_dispatch_routes_raw8_to_bound_execution(
    pipe_data: Pipes, with_relay: bool
) -> None:
    async def scenario() -> None:
        table = profiles()
        pool = SlotPool(table)
        relay = SignInRelay(pool, FakePort(FakeProcess())) if with_relay else None
        execution = HelperExecution(
            table, pipe_data.helper, pipe_data.clock, charter=Charter(), accounts=Accounts()
        )
        server = AttestServer(
            table,
            pool,
            execution=execution,
            attestation=_NoAttestation(),
            frame_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            signin=relay,
        )
        selected = bound()
        assert isinstance(selected.request, CallRunV2)
        request = replace(selected.request, expected_charter_sha256="f" * 64)
        writer = MemoryWriter()
        # Actual routing under an explicit synthetic peer seam, never SO_PEERCRED evidence.
        peer = PeerIdentity(selected.profile.runner_uid, 24680)
        async with asyncio.timeout(WAIT_S):
            await server._authenticated(
                _framed(request), cast("asyncio.StreamWriter", writer), peer.uid, peer
            )
        body = bytes(writer.data[4:])
        assert int.from_bytes(writer.data[:4], "big") == len(body)
        refusal = attest_output.decode_prespawn(body)
        assert refusal.code is attest_output.PreSpawnCode.CHARTER_BINDING_REFUSED
        assert pool.snapshot().total == 0
        assert pipe_data.session._owned
        if relay is not None:
            assert not relay.active(selected.profile.provider)

    asyncio.run(scenario())


@pytest.mark.parametrize(
    ("field", "value"),
    [("version", "3"), ("version", 2), ("expected_charter_sha256", "A" * 64), ("extra", "x")],
)
def test_raw8_unknown_or_non_native_wire_fields_remain_closed(field: str, value: object) -> None:
    data = json.loads(encode_call(bound().request))
    data[field] = value
    with pytest.raises(ProtocolError):
        decode_call(canonical_bytes(data))


@pytest.mark.parametrize(
    "schema_id", ["review.v1", "review.v3", "review.v02", "Review.v2", "review.v2x"]
)
def test_only_the_exact_management_schema_id_extends_transport_data(schema_id: str) -> None:
    with pytest.raises(ProtocolError, match="invalid schema id"):
        CallBody("role", "user", schema_id, schema_bytes("review.v2").decode("ascii"))


def test_management_transport_data_never_grants_an_unregistered_profile() -> None:
    selected = bound()
    request = replace(
        selected.request,
        body=CallBody("role", "user", "review.v2", schema_bytes("review.v2").decode("ascii")),
    )
    with pytest.raises(ProtocolError, match="schema id is not listed"):
        bind_call(request, peer_uid=selected.profile.runner_uid, profiles=profiles())


def test_known_binding_refusal_maps_only_to_unavailable_and_unknown_never_decodes() -> None:
    original = context()
    native = replace(original, expected_charter_sha256="a" * 64)
    selected = bind_call(
        decode_call(encode_call_payload(native, native.request)),
        peer_uid=native.runner_uid,
        profiles=profiles(),
    )
    body = encode_prespawn(prespawn_fault_for_call(selected, PreSpawnCode.CHARTER_BINDING_REFUSED))
    refusal = attest_output.decode_prespawn(body)
    native.require_prespawn(refusal)
    runner = _coordinator(
        ManualClock(STARTED_NS), None, spec=replace(GROK_SPEC, tree_sha256="a" * 64)
    )
    request = native.request
    assert isinstance(request, BrainCallRequest)
    assert runner._prespawn_refusal(request, refusal) == AdmissionRefusal(
        BrainReason.SANDBOX_UNAVAILABLE, "charter_binding_refused"
    )
    data = json.loads(body)
    data["code"] = "UNKNOWN_SUCCESS"
    with pytest.raises(attest_output.AttestOutputError):
        attest_output.decode_prespawn(canonical_bytes(data))
