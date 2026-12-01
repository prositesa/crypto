# Existing deploy tests use namespace imports without a test package initializer.
# ruff: noqa: INP001
"""Closed special B6 controls on original owners; never replay fixture stop metadata."""

from __future__ import annotations

import asyncio
import hashlib
import os
import socket
import stat
import struct
from pathlib import Path
from typing import TYPE_CHECKING, Final

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain.cli_fixtures import expected_reason, load
from tests.unit.brain.fakecli import fixture_path
from tests.unit.deploy import brain_security_controls as security
from tests.unit.deploy.brain_call_scenarios import regular_result_summary

from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_invocation import InvocationKind, invocation_id_of
from trader_domain.brain_specs import CLAUDE_SPEC
from trader_domain.brain_wire import (
    FRAME_HEADER_BYTES,
    LINK_VERBS_TO_CORE,
    BrainCallResult,
    BrainInvocationV1,
    BrainReason,
    CallCancel,
    InvocationMetadataV1,
    LinkFrame,
    LinkVerb,
    RunnerHello,
    decode_frame,
    encode_frame,
    frame_length,
    request_sha256,
)
from trader_domain.clock import SystemClock
from trader_harness.supervisor.invocation import InvocationSession, InvocationTransport
from trader_harness.supervisor.link import LinkRefusedError
from trader_harness.supervisor.runner import AdmissionRefusal, RunnerScope

if TYPE_CHECKING:
    from tests.unit.brain.cli_fixtures import Fixture

    from trader_domain.brain_wire import BrainCallRequest
    from trader_safebox.attestd.spawn_profile import LaunchProfile

PROCESS_SPECIAL_SCENARIOS: Final = ("S18", "S19", "S20", "S21", "S22")
CORE_CANCEL_ENDPOINT: Final = Path("/run/brain/core-cancel.sock")
CORE_CANCEL_NOTICE: Final = Path("/run/brain/cancel-ready/S19")
S18_REQUEST_BUDGET_MS: Final = 15_000
RSS_ALLOCATION_BYTES: Final = 1537 * 1024 * 1024
RSS_REAL_CAP_BYTES: Final = 1536 * 1024 * 1024
_MEMORY_HEADROOM: Final = 1024 * 1024 * 1024
_DECLARED_TEST2_CAPACITY: Final = 4 * 1024 * 1024 * 1024
_READINESS_POLL_SECONDS: Final = 0.01
_NOTICE_BYTES: Final = 32
_SO_PEERCRED: Final = struct.Struct("3i")
_START_NONCE: Final = hashlib.sha256(b"B6-S19-synthetic-Core-peer-HELLO-DATA").hexdigest()[:32]


def process_fixture(scenario: str) -> Fixture:
    assert scenario in PROCESS_SPECIAL_SCENARIOS
    fixture = load(fixture_path(ProviderId.CLAUDE_CLI, scenario))
    reason = expected_reason(scenario, ProviderId.CLAUDE_CLI)
    assert isinstance(reason, BrainReason)
    assert fixture.expect_reason == reason.value
    assert fixture.kind == "call"
    return fixture


def memory_preflight(clock: SystemClock) -> dict[str, int | str]:
    """Read real cgroup/current host headroom immediately before the RSS cell.

    No allocation occurs here. Absence is distinguished from denied/invalid input;
    an unavailable capacity proof refuses instead of assuming the host is the cgroup.
    """
    before = clock.monotonic_ns()
    selected: tuple[Path, Path] | None = None
    limit_raw: bytes | None = None
    for maximum, usage_path in (
        (Path("/sys/fs/cgroup/memory.max"), Path("/sys/fs/cgroup/memory.current")),
        (
            Path("/sys/fs/cgroup/memory/memory.limit_in_bytes"),
            Path("/sys/fs/cgroup/memory/memory.usage_in_bytes"),
        ),
    ):
        try:
            limit_raw = maximum.read_bytes()
        except FileNotFoundError:
            continue
        selected = maximum, usage_path
        break
    assert selected is not None, "RSS cell requires actual cgroup memory capacity"
    assert limit_raw is not None
    assert limit_raw.strip().isdigit(), "unbounded/invalid cgroup memory capacity"
    limit = int(limit_raw)
    current_raw = selected[1].read_bytes()
    assert current_raw.strip().isdigit()
    current = int(current_raw)
    meminfo = dict(line.split(b":", 1) for line in Path("/proc/meminfo").read_bytes().splitlines())
    available_raw = meminfo[b"MemAvailable"].split()
    assert len(available_raw) == 2
    assert available_raw[0].isdigit()
    assert available_raw[1] == b"kB"
    available = int(available_raw[0]) * 1024
    budget = min(limit, _DECLARED_TEST2_CAPACITY)
    assert 0 <= current < budget
    assert current + RSS_ALLOCATION_BYTES + _MEMORY_HEADROOM < budget
    assert available > RSS_ALLOCATION_BYTES + _MEMORY_HEADROOM
    after = clock.monotonic_ns()
    assert before <= after
    return {
        "before_mono_ns": before,
        "after_mono_ns": after,
        "cgroup_limit_bytes": limit,
        "cgroup_current_bytes": current,
        "mem_available_bytes": available,
        "declared_test2_budget_bytes": _DECLARED_TEST2_CAPACITY,
        "allocation_bytes": RSS_ALLOCATION_BYTES,
        "original_rss_cap_bytes": RSS_REAL_CAP_BYTES,
        "headroom_bytes": _MEMORY_HEADROOM,
        "cgroup_limit_path": str(selected[0]),
    }


def cancel_hello(profile: LaunchProfile) -> RunnerHello:
    """Declared fixture HELLO DATA for its measured fake tree; no Core journal claim."""
    assert profile.tree_sha256 is not None
    return RunnerHello(
        provider_id=ProviderId.CLAUDE_CLI,
        cli_version=profile.version,
        tree_sha256=profile.tree_sha256,
        start_nonce=_START_NONCE,
    )


def cancel_invocation(request: BrainCallRequest, clock: SystemClock) -> BrainInvocationV1:
    """Original codec and digest constructor over explicit synthetic dispatch DATA."""
    digest = request_sha256(request)
    dispatch = hashlib.sha256(b"B6-S19-synthetic-dispatch-DATA").hexdigest()
    scope = hashlib.sha256(b"B6-S19-synthetic-scope-DATA").hexdigest()
    schema = '{"type":"object"}'
    context = InvocationMetadataV1(
        v=1,
        provider_id=ProviderId.CLAUDE_CLI,
        runner_uid=1131,
        start_nonce=_START_NONCE,
        call_id=invocation_id_of(dispatch, digest, InvocationKind.FORECASTER),
        episode_id=None,
        kind=InvocationKind.FORECASTER,
        probe_only=False,
        request_sha256=digest,
        dispatch_record_hash=dispatch,
        scope_record_hash=scope,
        issued_utc_ns=clock.now_utc_ns(),
        deadline_utc_ns=request.deadline_utc_ns,
        output_schema_id=request.output_schema_id,
        schema_sha256=hashlib.sha256(schema.encode("ascii")).hexdigest(),
    )
    return BrainInvocationV1(context=context, request=request, output_schema_json=schema)


async def _read_frame(reader: asyncio.StreamReader) -> bytes:
    async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
        header = await reader.readexactly(FRAME_HEADER_BYTES)
        return header + await reader.readexactly(frame_length(header))


async def _cli_ready() -> int:
    """A bounded public PID notice schedules cancellation after actual stdin EOF.

    It is not authentication/approval or a replacement for IMAGE's terminal receipt.
    No descriptor is inherited by the fake beyond its original stdin/stdout/stderr.
    """
    async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
        while True:
            try:
                fd = os.open(CORE_CANCEL_NOTICE, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
            except FileNotFoundError:
                await asyncio.sleep(_READINESS_POLL_SECONDS)
                continue
            try:
                info = os.fstat(fd)
                assert stat.S_ISREG(info.st_mode)
                assert info.st_uid == 1101
                assert info.st_nlink == 1
                raw = os.read(fd, _NOTICE_BYTES + 1)
                assert 0 < len(raw) <= _NOTICE_BYTES
                assert raw.isdigit()
                pid = int(raw)
                assert pid > 0
                process_info = await asyncio.to_thread(Path(f"/proc/{pid}").stat)
                assert process_info.st_uid == 1101
                return pid
            finally:
                os.close(fd)


async def core_cancel_peer(  # noqa: PLR0915 -- One finite native peer HELLO/invoke/cancel/result lifetime.
    invocation: BrainInvocationV1,
    hello: RunnerHello,
    listener: socket.socket,
    report_fd: int,
    *,
    public_canaries: dict[str, str] | None = None,
) -> dict[str, object]:
    """One UID1001 fixture peer sends original HELLO/invoke/CallCancel wire bytes.

    The request/dispatch/HELLO are explicit synthetic DATA. This is not a Core
    runtime, journal, account admission, sbox ACK or another Root controller.
    """
    assert os.getresuid() == (1001, 1001, 1001)
    assert listener.getsockname() == str(CORE_CANCEL_ENDPOINT)
    connection: socket.socket | None = None
    writer: asyncio.StreamWriter | None = None
    clock = SystemClock()
    try:
        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            listener.settimeout(0.0)
            listener.listen(16)
            # The original BrainLinkClient reads SO_PEERCRED after this relisten;
            # Root retains that exact read and binds it to the native worker witness.
            assert os.write(report_fd, b"L") == 1
            connection, _ = await asyncio.get_running_loop().sock_accept(listener)
            pid, uid, gid = _SO_PEERCRED.unpack(
                connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, _SO_PEERCRED.size)
            )
            assert pid > 0
            assert (uid, gid) == (1131, 1131)
            reader, writer = await asyncio.open_unix_connection(sock=connection)
            connection = None
            incoming = await _read_frame(reader)
            expected_hello = encode_frame(LinkFrame(LinkVerb.HELLO, hello))
            assert incoming == expected_hello
            assert decode_frame(incoming, accept=frozenset({LinkVerb.HELLO})).body == hello
            writer.write(incoming)  # Exact original HELLO echo, no supplied ACK boolean.
            await writer.drain()
            reads = {
                "before_run_utc_ns": clock.now_utc_ns(),
                "deadline_utc_ns": invocation.request.deadline_utc_ns,
            }
            invoke = encode_frame(LinkFrame(LinkVerb.CALL_INVOKE, invocation))
            writer.write(invoke)
            await writer.drain()
            cli_pid = await _cli_ready()
            cancel = encode_frame(
                LinkFrame(
                    LinkVerb.CALL_CANCEL, CallCancel(request_id=invocation.request.request_id)
                )
            )
            writer.write(cancel)
            await writer.drain()
            raw = await _read_frame(reader)
            received = decode_frame(raw, accept=LINK_VERBS_TO_CORE - {LinkVerb.HELLO})
            assert received.verb is LinkVerb.CALL_RESULT
            value = received.body
            assert isinstance(value, BrainCallResult)
            assert value.request_id == invocation.request.request_id
            assert value.reason is BrainReason.CANCELLED
            assert value.detail_code == "core_cancelled"
            assert value.output_json is None
            assert value.exit_code is None
            assert (
                value.signal is None
            )  # Original InvocationSession local refusal, no invented CLI facts.
            reads["after_run_utc_ns"] = clock.now_utc_ns()
            full_result = value.model_dump(mode="json")
            result_scan = (
                None
                if public_canaries is None
                else security.serialize_result_read(full_result, public_canaries)
            )
            summary = regular_result_summary(value, reads)
            return {
                **({"result_scan": result_scan} if result_scan is not None else {}),
                "result": summary,
                "full_result": full_result,
                "runner_peer_pid": pid,
                "runner_peer_uid": uid,
                "runner_peer_gid": gid,
                "cli_ready_pid": cli_pid,
                "hello_echo_sha256": hashlib.sha256(incoming).hexdigest(),
                "invoke_sha256": hashlib.sha256(invoke).hexdigest(),
                "cancel_sha256": hashlib.sha256(cancel).hexdigest(),
                "result_frame_sha256": hashlib.sha256(raw).hexdigest(),
                "synthetic_Core_dispatch_DATA_only": True,
            }
    finally:
        if connection is not None:
            connection.close()
        if writer is not None:
            writer.close()
            try:
                async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                    await writer.wait_closed()
            finally:
                writer.transport.abort()


async def cancel_runner_session(
    invocation: BrainInvocationV1,
    hello: RunnerHello,
    profile: LaunchProfile,
    home: Path,
    *,
    ready: tuple[int, int, int] | None = None,
) -> dict[str, object]:
    """Original InvocationSession owns cancellation; no direct task.cancel shortcut."""
    from dataclasses import replace  # noqa: PLC0415 -- fixture composition only.

    assert os.getresuid() == (1131, 1131, 1131)
    spec = replace(CLAUDE_SPEC, tree_sha256=profile.tree_sha256)
    session = InvocationSession(
        RunnerScope(spec, invocation.request.account_id, home),
        hello,
        SystemClock(),
        InvocationTransport(
            CORE_CANCEL_ENDPOINT,
            FUNCTIONAL_JOURNAL_WAIT_MS,
            Path("/run/brain/attestd.sock"),
            FUNCTIONAL_JOURNAL_WAIT_MS,
            Path("/run/brain/composed-b6"),
            FUNCTIONAL_JOURNAL_WAIT_MS,
            1,
        ),
    )
    try:
        await security.guarded_ready(ready)
        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            await session.connect()
            peer = session._link._peer
            assert peer is not None
            assert peer[1] == 1001
            try:
                await session.run()
            except LinkRefusedError:
                # Fixture Core closes only after reading the actual cancelled result.
                # Root independently requires that complete Core report and helper receipt.
                assert session._closed
                assert session._active is None
    finally:
        await session.aclose()
    return {
        "original_invocation_session_closed": session._closed,
        "active_call_retired": session._active is None,
        "core_peer_pid": peer[0],
        "core_peer_uid": peer[1],
        "core_peer_gid": peer[2],
    }


def assert_process_result(
    expected: Fixture, result: BrainCallResult | AdmissionRefusal, reads: dict[str, int]
) -> None:
    assert result.reason == expected.expect_reason
    if expected.scenario == "S22":
        assert isinstance(result, AdmissionRefusal)
        assert result.reason is BrainReason.SPAWN_FAILED
        assert result.detail_code == "spawn_failed"
        return
    assert isinstance(result, BrainCallResult)
    assert result.detail_code == expected.expect_detail
    assert result.output_json is None
    assert (
        reads["before_run_utc_ns"]
        <= result.started_utc_ns
        <= result.received_utc_ns
        <= reads["after_run_utc_ns"]
    )
    assert reads["after_run_utc_ns"] <= reads["deadline_utc_ns"]
