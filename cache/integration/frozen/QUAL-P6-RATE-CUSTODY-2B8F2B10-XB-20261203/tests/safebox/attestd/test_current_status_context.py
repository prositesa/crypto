"""Current STATUS DATA grammar plus actual file/socket custody mechanics.

Approved release, expected UID/RO ancestry and Root clock leaves are explicitly
DATA. Kernel file metadata, descriptors, peer credentials and stream EOF remain
real. These controls grant no native Core/Root/CLI or phase acceptance.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import socket
import struct
from contextlib import contextmanager
from dataclasses import asdict, replace
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

from tests.safebox.attestd.test_account_status_protocol import ACCOUNT, BOOT
from tests.safebox.attestd.test_slots import profiles
from tests.safebox.attestd.test_status_core_custody import custody_data
from tests.safebox.attestd.test_status_current_release import release_data
from tests.unit.brain.short_paths import tmp_path as tmp_path  # noqa: PLC0414 -- Owned Unix socket path.
from trader_safebox.attestd import accounts as owner
from trader_safebox.attestd import status_core_custody as custody
from trader_safebox.attestd.helper_client import HelperClient, HelperHeldError, _read_exact, now
from trader_safebox.attestd.identity import ContextIdentity
from trader_safebox.attestd.protocol import ProtocolError, decode_request
from trader_safebox.attestd.status_core_rpc import StatusCoreRpc
from trader_safebox.attestd.status_current_wire import (
    CurrentStatusDeniedError,
    decode_reply_v2,
    denied_reply_v2,
    encode_request_v2,
)
from trader_safebox.attestd.status_identity_match import CurrentMatchInputs, match_status_v2
from trader_safebox.attestd.status_identity_rpc import StatusIdentityRpc
from trader_safebox.attestd.status_protocol import (
    AccountStatusRequestV2,
    StatusBindingV2,
    _object,
    encode_status_request_v2,
)
from trader_safebox.gate.attest import canonical
from trader_safebox.vault.clock import SystemClock

if TYPE_CHECKING:
    from collections.abc import Iterator

    from trader_safebox.attestd.spawn_profile import LaunchProfile


def context_data(stamp: int, *, stable: str = "d" * 64) -> dict[str, object]:
    """Independent public fixture; no Core import or native authority."""
    identity: dict[str, object] = {
        "format": "brain.current-account-status/v1",
        "provider": "codex_cli",
        "purpose": "STARTUP",
        "account_id": ACCOUNT,
        "account_add_record_hash": "a" * 64,
        "activation_record_hash": "b" * 64,
        "context_generation": 1,
        "start_nonce": "c" * 32,
        "boot_id": BOOT,
        "time_namespace": "kernel-global",
        "stable_installation_sha256": stable,
    }
    return {
        **{key: value for key, value in identity.items() if key not in {"format", "provider"}},
        "format": "brain.account-current-status-context.v1",
        "provider_id": "codex_cli",
        "runner_uid": 1133,
        "issued_mono_ns": stamp,
        "expires_mono_ns": stamp + 2_000_000_000,
        "observed_installation_sha256": "e" * 64,
        "operation_id": hashlib.sha256(canonical(identity)).hexdigest(),
    }


def check_data(row: dict[str, object]) -> AccountStatusRequestV2:
    return AccountStatusRequestV2(
        cast("str", row["account_id"]),
        cast("str", row["operation_id"]),
        hashlib.sha256(owner._canonical(row)).hexdigest(),
    )


def binding_data(profile: LaunchProfile, row: dict[str, object], stamp: int) -> StatusBindingV2:
    return owner._decode_current_status(
        owner._canonical(row),
        profile,
        check_data(row),
        ContextIdentity(BOOT, "kernel-global", stamp),
        stamp,
    )


def metadata_data(
    profile: LaunchProfile, binding: StatusBindingV2, release: dict[str, object], stamp: int
) -> dict[str, object]:
    return {
        **asdict(binding.request),
        "provider_id": profile.provider,
        "runner_uid": profile.runner_uid,
        "cli_version": profile.version,
        "tree_sha256": profile.tree_sha256,
        "start_nonce": binding.start_nonce,
        "boot_id": binding.boot_id,
        "time_namespace": binding.time_namespace,
        "expires_mono_ns": binding.expires_mono_ns,
        "release": release,
        "installation_sha256": binding.observed_installation_sha256,
        "measured_mono_ns": stamp,
        "purpose": binding.purpose,
        "account_add_record_hash": binding.account_add_record_hash,
        "activation_record_hash": binding.activation_record_hash,
        "context_generation": binding.context_generation,
        "stable_installation_sha256": binding.stable_installation_sha256,
        "observed_installation_sha256": binding.observed_installation_sha256,
    }


def stable_data(profile: LaunchProfile, release: dict[str, object]) -> str:
    return hashlib.sha256(
        canonical(
            {
                "format": "brain.current-status-installation/v1",
                "release": release,
                "provider_id": profile.provider,
                "runner_uid": profile.runner_uid,
                "cli_version": profile.version,
                "tree_sha256": profile.tree_sha256,
            }
        )
    ).hexdigest()


def test_independent_exact16_context_matches_golden_and_dispatches_without_sid() -> None:
    row = context_data(1000)
    assert len(row) == 16
    assert row["operation_id"] == "2541263bc94587abe03b9b82d83321f693cd2028003039e5ecf880ae2f7ee1fb"
    binding = binding_data(profiles().for_peer(1133), row, 1000)
    assert binding.context_ref == "status/codex_cli.json"
    assert type(decode_request(encode_status_request_v2(binding.request))) is AccountStatusRequestV2
    assert "session_id" not in json.loads(encode_status_request_v2(binding.request))
    request = _object(encode_request_v2("codex_cli", "c" * 32, "f" * 32, binding.request))
    assert request["format"] == "brain.status-current.request.v2"
    assert request["check"] == {"operation_version": 2, **asdict(binding.request)}


@pytest.mark.parametrize(
    ("field", "invalid"),
    [
        ("format", "brain.account-status-context.v1"),
        ("purpose", "VERIFIED_VERSION"),
        ("runner_uid", True),
        ("provider_id", "claude_cli"),
        ("context_generation", True),
        ("context_generation", 0),
        ("context_generation", 2**63),
        ("account_add_record_hash", "A" * 64),
        ("activation_record_hash", None),
        ("stable_installation_sha256", "f" * 64),
        ("observed_installation_sha256", True),
        ("boot_id", "87654321-1234-1234-1234-123456789abc"),
        ("time_namespace", "time:[1]"),
        ("start_nonce", "C" * 32),
        ("issued_mono_ns", True),
        ("issued_mono_ns", 1001),
        ("expires_mono_ns", 1000),
        ("expires_mono_ns", 2**63),
        ("operation_id", "f" * 64),
        ("session_id", "sgn_" + "1" * 26),
    ],
)
def test_closed_context_refuses_mutated_lineage_clock_and_foreign_family(
    field: str, invalid: object
) -> None:
    row = context_data(1000)
    row[field] = invalid
    with pytest.raises(owner.AccountContextError):
        binding_data(profiles().for_peer(1133), row, 1000)


@pytest.mark.parametrize("fault", ["duplicate", "missing", "no-lf", "extra-lf", "float", "large"])
def test_context_raw_canonical_and_bound_checks_are_independent(fault: str) -> None:
    row = context_data(1000)
    raw, check = owner._canonical(row), check_data(row)
    if fault == "duplicate":
        raw = raw[:-2] + b',"purpose":"STARTUP"}\n'
    elif fault == "missing":
        del row["activation_record_hash"]
        raw = owner._canonical(row)
    elif fault == "no-lf":
        raw = raw[:-1]
    elif fault == "extra-lf":
        raw += b"\n"
    elif fault == "float":
        row["context_generation"] = 1.0
        raw = owner._canonical(row)
    else:
        raw += b" " * owner.MAX_CONTEXT_BYTES
    with pytest.raises(owner.AccountContextError):
        owner._decode_current_status(
            raw,
            profiles().for_peer(1133),
            check,
            ContextIdentity(BOOT, "kernel-global", 1000),
            1000,
        )


@pytest.mark.parametrize("version", [2, True, "3", None])
def test_generic_router_never_downlevels_unknown_or_native_integer_versions(
    version: object,
) -> None:
    row = _object(encode_status_request_v2(check_data(context_data(1000))))
    row["version"] = version
    with pytest.raises(ProtocolError):
        decode_request(canonical(row))


@pytest.mark.parametrize("fault", ["valid", "remove", "changed", "hardlink", "symlink", "mode"])
def test_actual_context_file_rechecked_after_cached_identity_observation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    clock, profile = SystemClock(), profiles().for_peer(1133)
    row = context_data(clock.monotonic_ns())
    path = tmp_path / "codex_cli.json"
    path.write_bytes(owner._canonical(row))
    path.chmod(0o444)

    @contextmanager
    def directory(folder: str) -> Iterator[int]:
        assert folder == "status"
        descriptor = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        try:
            yield descriptor
        finally:
            os.close(descriptor)

    class IdentityData:
        async def measure(self) -> ContextIdentity:
            return ContextIdentity(BOOT, "kernel-global", clock.monotonic_ns())

        async def measure_cached(self) -> ContextIdentity:
            if fault == "remove":
                path.unlink()
            elif fault == "changed":
                replacement = tmp_path / "replacement"
                replacement.write_bytes(
                    owner._canonical({**row, "observed_installation_sha256": "f" * 64})
                )
                replacement.chmod(0o444)
                replacement.replace(path)
            return await self.measure()

    # Explicit expected-role/ancestry/RO DATA; actual read/open/fstat/path/inode untouched.
    monkeypatch.setattr(owner, "_ATTESTD_UID", os.geteuid())
    monkeypatch.setattr(owner, "_CORE_UID", os.geteuid())
    monkeypatch.setattr(owner, "_parent", directory)
    monkeypatch.setattr(owner, "_mount_snapshot", lambda: b"RO-ANCESTRY-DATA")
    monkeypatch.setattr(owner, "_readonly_export", lambda *_a, **_kw: None)
    if fault == "hardlink":
        (tmp_path / "alias").hardlink_to(path)
    elif fault == "symlink":
        target = tmp_path / "target"
        path.replace(target)
        path.symlink_to(target)
    elif fault == "mode":
        path.chmod(0o644)
    accounts = owner.AccountBindings(clock, profiles(), identity=IdentityData())
    if fault == "valid":
        binding = asyncio.run(accounts.for_current_status(profile, check_data(row)))
        assert binding.request == check_data(row)
        assert asyncio.run(accounts.revalidate_current_status(binding, profile)) == binding
    else:
        with pytest.raises(owner.AccountContextError):
            asyncio.run(accounts.for_current_status(profile, check_data(row)))


def test_actual_foreign_uid_refuses_before_context_read(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(owner, "_ATTESTD_UID", os.geteuid() + 1)  # Expected-role DATA only.

    def unread(*_a: object, **_kw: object) -> bytes:
        raise AssertionError("foreign kernel UID reached current context read")

    monkeypatch.setattr(owner, "_read", unread)
    with pytest.raises(owner.AccountContextError):
        asyncio.run(
            owner.AccountBindings(SystemClock(), profiles()).for_current_status(
                profiles().for_peer(1133), check_data(context_data(1000))
            )
        )


@pytest.mark.parametrize(
    "fault", ["valid", "observed", "release", "generation", "sid", "bool", "future"]
)
def test_exact20_metadata_matches_actual_local_release_and_original_binding(
    monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    release, _selected, _approval, release_row = release_data(monkeypatch)
    profile, stamp = release.profiles.for_peer(1133), 1000
    binding = binding_data(
        profile, context_data(stamp, stable=stable_data(profile, release_row)), stamp
    )
    row = metadata_data(profile, binding, release_row, stamp)
    assert len(row) == 20
    inputs = CurrentMatchInputs(profile, binding.request, binding, canonical(release_row), stamp)
    if fault == "observed":
        row["installation_sha256"] = "f" * 64
    elif fault == "release":
        row["release"] = {**release_row, "seq": 2}
    elif fault == "generation":
        row["context_generation"] = 2
    elif fault == "sid":
        row["session_id"] = "sgn_" + "1" * 26
    elif fault == "bool":
        row["context_generation"] = True
    elif fault == "future":
        row["measured_mono_ns"] = stamp + 1
    if fault == "valid":
        identity, _stable, measured = match_status_v2(row, inputs)
        identity.check(profile)
        assert measured == stamp
    else:
        with pytest.raises(HelperHeldError):
            match_status_v2(row, inputs)


@pytest.mark.parametrize("fault", ["valid", "copy", "release", "helper", "clock", "observation"])
def test_actual_identity_registry_requires_original_object_and_current_native_owners(
    monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    release, selected, _approval, release_row = release_data(monkeypatch)
    clock = SystemClock()
    profile, stamp = release.profiles.for_peer(1133), clock.monotonic_ns()
    binding = binding_data(
        profile, context_data(stamp, stable=stable_data(profile, release_row)), stamp
    )
    helper = HelperClient(clock, frame_timeout_ms=1000, cleanup_timeout_ms=1000)
    accounts = owner.AccountBindings(clock, release.profiles, identity=helper)
    channel = StatusCoreRpc(clock, timeout_ms=1000)
    row = metadata_data(profile, binding, release_row, stamp)
    calls: list[str] = []

    async def permit(*_a: object) -> StatusBindingV2:
        calls.append("native-permit-DATA")
        return binding

    async def query(*_a: object) -> dict[str, object]:
        return row.copy()

    monkeypatch.setattr(accounts, "for_current_status", permit)
    monkeypatch.setattr(accounts, "revalidate_current_status", permit)
    monkeypatch.setattr(channel, "query_v2", query)
    identity = StatusIdentityRpc(release.path, accounts, channel)

    async def run() -> None:
        code = await identity.current_v2(profile, binding.request)
        if fault == "copy":
            code = replace(code)
        elif fault == "release":
            selected[0] = replace(release, sequence=2)
        elif fault == "helper":
            accounts.identity = HelperClient(clock, frame_timeout_ms=1000, cleanup_timeout_ms=1000)
        elif fault == "clock":
            channel.clock = SystemClock()
        elif fault == "observation":
            row["observed_installation_sha256"] = "f" * 64
        if fault == "valid":
            await identity.revalidate_v2(code, profile, binding.request)
            assert len(calls) == 5
        else:
            with pytest.raises(HelperHeldError):
                await identity.revalidate_v2(code, profile, binding.request)

    try:
        asyncio.run(run())
    finally:
        helper.close_identity()


@pytest.mark.parametrize(
    "fault", ["valid", "nonce", "old-version", "trailing", "rights", "oversize", "no-eof"]
)
def test_rpc2_actual_stream_retains_cap_peer_frame_eof_and_descriptor_cleanup(  # noqa: PLR0915 -- One actual stream lifetime and causal refusal schedules.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    clock = SystemClock()
    custody_data(tmp_path, monkeypatch)
    check = check_data(context_data(clock.monotonic_ns()))
    peers: list[socket.socket] = []
    actual_peer = custody._peer

    def observe(peer: socket.socket) -> bytes:
        peers.append(peer)
        return actual_peer(peer)

    monkeypatch.setattr(custody, "_peer", observe)

    async def run() -> None:
        loop = asyncio.get_running_loop()
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
            path = tmp_path / "status-current.sock"
            listener.bind(str(path))
            path.chmod(0o660)
            listener.listen(1)
            listener.setblocking(False)  # noqa: FBT003 -- Real nonblocking owned listener.

            async def serve() -> None:
                peer, _ = await loop.sock_accept(listener)
                with peer:
                    size = int.from_bytes(
                        await _read_exact(peer, 4, now(clock) + 1_000_000_000, clock), "big"
                    )
                    body = _object(await _read_exact(peer, size, now(clock) + 1_000_000_000, clock))
                    assert body["format"] == "brain.status-current.request.v2"
                    assert body["check"] == {"operation_version": 2, **asdict(check)}
                    assert await loop.sock_recv(peer, 1) == b""
                    payload = canonical(
                        {
                            "format": "brain.status-current.reply.v1"
                            if fault == "old-version"
                            else "brain.status-current.reply.v2",
                            "nonce": "wrong" if fault == "nonce" else body["nonce"],
                            "identity": {"DATA": True},
                        }
                    )
                    packet = len(payload).to_bytes(4, "big") + payload
                    if fault == "oversize":
                        packet = (4097).to_bytes(4, "big")
                    elif fault == "trailing":
                        packet += b"!"
                    if fault == "rights":
                        descriptor = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
                        try:
                            peer.sendmsg(
                                [packet],
                                [
                                    (
                                        socket.SOL_SOCKET,
                                        socket.SCM_RIGHTS,
                                        struct.pack("i", descriptor),
                                    )
                                ],
                            )
                        finally:
                            os.close(descriptor)
                    else:
                        await loop.sock_sendall(peer, packet)
                    if fault == "no-eof":
                        # Keep the real stream open until the client's deadline.
                        await asyncio.Event().wait()

            before = len(tuple(Path("/proc/self/fd").iterdir()))  # noqa: ASYNC240 -- Immediate native FD fence.
            server = asyncio.create_task(serve())
            try:
                client = StatusCoreRpc(clock, timeout_ms=100)
                if fault == "valid":
                    assert await client.query_v2("codex_cli", "c" * 32, check) == {"DATA": True}
                else:
                    with pytest.raises((ValueError, OSError, RuntimeError, TimeoutError)):
                        await client.query_v2("codex_cli", "c" * 32, check)
            finally:
                if fault == "no-eof":
                    server.cancel()
                await asyncio.gather(server, return_exceptions=fault == "no-eof")
            assert len(tuple(Path("/proc/self/fd").iterdir())) == before  # noqa: ASYNC240 -- Native lifetime before/after.
        assert peers
        assert all(peer.fileno() == -1 for peer in peers)

    asyncio.run(run())


def test_exact_denial_data_is_separate_from_positive_identity_and_native_exception() -> None:
    check = check_data(context_data(1000))
    payload = canonical(
        {
            "format": "brain.status-current.denied.v2",
            "nonce": "f" * 32,
            "provider_id": "codex_cli",
            "start_nonce": "c" * 32,
            "check": {"operation_version": 2, **asdict(check)},
        }
    )
    assert denied_reply_v2(payload, "codex_cli", "c" * 32, "f" * 32, check)
    assert set(_object(payload)) == {"format", "nonce", "provider_id", "start_nonce", "check"}
    with pytest.raises(HelperHeldError) as caught:
        decode_reply_v2(payload, "f" * 32)
    assert type(caught.value) is not CurrentStatusDeniedError


def denial_reply_data(
    body: dict[str, object], check: AccountStatusRequestV2, fault: str
) -> dict[str, object]:
    reply: dict[str, object] = {
        "format": "brain.status-current.denied.v2",
        "nonce": body["nonce"],
        "provider_id": body["provider_id"],
        "start_nonce": body["start_nonce"],
        "check": body["check"],
    }
    if fault in {"nonce", "provider", "start"}:
        key = {"nonce": "nonce", "provider": "provider_id", "start": "start_nonce"}[fault]
        reply[key] = "different"
    elif fault in {"account", "operation", "context", "string-version", "bool-version", "sid"}:
        changed = {"operation_version": 2, **asdict(check)}
        if fault in {"account", "operation", "context"}:
            changed[
                {"account": "account_id", "operation": "operation_id", "context": "context_sha256"}[
                    fault
                ]
            ] = "different"
        elif fault == "sid":
            changed["session_id"] = "sgn_" + "1" * 26
        else:
            changed["operation_version"] = "2" if fault == "string-version" else True
        reply["check"] = changed
    elif fault == "extra":
        reply["cleanup"] = "COMPLETE"
    return reply


@pytest.mark.parametrize(
    "fault",
    [
        "valid",
        "nonce",
        "provider",
        "start",
        "account",
        "operation",
        "context",
        "string-version",
        "bool-version",
        "sid",
        "extra",
        "trailing",
        "rights",
        "no-eof",
        "oversize",
        "peer",
        "early-eof",
        "late-path-swap",
    ],
)
def test_actual_denial_transport_requires_all_original_correlation_and_native_fences(  # noqa: C901, PLR0915 -- One native socket lifetime covers closed denial schedules and final custody mutation.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    clock = SystemClock()
    custody_data(tmp_path, monkeypatch)
    if fault == "peer":
        actual_peer = custody._peer

        def foreign_peer(raw: socket.socket) -> bytes:
            # Change only expected peer-role DATA while the actual SO_PEERCRED
            # check runs. The socket-path ownership precondition stays genuine.
            with monkeypatch.context() as role:
                role.setattr(custody, "_CORE_UID", os.geteuid() + 1)
                return actual_peer(raw)

        monkeypatch.setattr(custody, "_peer", foreign_peer)
    check = check_data(context_data(clock.monotonic_ns()))
    actual_check = custody.CoreCustody.check
    checks: list[custody.CoreCustody] = []

    def custody_check(held: custody.CoreCustody) -> None:
        actual_check(held)
        checks.append(held)
        if fault == "late-path-swap" and len(checks) == 2:
            # Mutate real entry only after the second original peer/path check;
            # normal context exit must still reject this native replacement.
            path = tmp_path / "status-current.sock"
            path.unlink()
            path.write_bytes(b"FOREIGN-REPLACEMENT")

    monkeypatch.setattr(custody.CoreCustody, "check", custody_check)

    async def run() -> None:
        loop = asyncio.get_running_loop()
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
            path = tmp_path / "status-current.sock"
            listener.bind(str(path))
            path.chmod(0o660)
            listener.listen(1)
            listener.setblocking(False)  # noqa: FBT003 -- Real nonblocking owned listener.

            async def serve() -> None:
                peer, _ = await loop.sock_accept(listener)
                with peer:
                    if fault == "peer":
                        assert await loop.sock_recv(peer, 1) == b""
                        return
                    size = int.from_bytes(
                        await _read_exact(peer, 4, now(clock) + 1_000_000_000, clock), "big"
                    )
                    body = _object(await _read_exact(peer, size, now(clock) + 1_000_000_000, clock))
                    assert await loop.sock_recv(peer, 1) == b""
                    if fault == "early-eof":
                        return
                    reply = denial_reply_data(body, check, fault)
                    payload = canonical(reply)
                    packet = len(payload).to_bytes(4, "big") + payload
                    if fault == "oversize":
                        packet = (4097).to_bytes(4, "big")
                    elif fault == "trailing":
                        packet += b"!"
                    if fault == "rights":
                        descriptor = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
                        try:
                            peer.sendmsg(
                                [packet],
                                [
                                    (
                                        socket.SOL_SOCKET,
                                        socket.SCM_RIGHTS,
                                        struct.pack("i", descriptor),
                                    )
                                ],
                            )
                        finally:
                            os.close(descriptor)
                    else:
                        await loop.sock_sendall(peer, packet)
                    if fault == "no-eof":
                        # Actual EOF absent until the owned task is cancelled.
                        await asyncio.Event().wait()

            before = len(tuple(Path("/proc/self/fd").iterdir()))  # noqa: ASYNC240 -- Immediate native FD fence.
            server = asyncio.create_task(serve())
            try:
                client = StatusCoreRpc(clock, timeout_ms=100)
                with pytest.raises((ValueError, OSError, RuntimeError, TimeoutError)) as caught:
                    await client.query_v2("codex_cli", "c" * 32, check)
                assert (type(caught.value) is CurrentStatusDeniedError) == (fault == "valid")
            finally:
                if fault == "no-eof":
                    server.cancel()
                await asyncio.gather(server, return_exceptions=fault == "no-eof")
            assert len(tuple(Path("/proc/self/fd").iterdir())) == before  # noqa: ASYNC240 -- Same actual descriptor lifetime.

    asyncio.run(run())
