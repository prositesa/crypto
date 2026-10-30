"""Account context DATA and synthetic transport controls; no root acceptance.

Fixture hashes/namespace/account labels are declared synthetic. Pure decoding
does not prove UID1120, native proc, a RO mount, a journal entry, HOME custody or
approval. Real socketpair controls below bypass only the root peer connection,
and require zero request bytes when the independently re-read context changes.
"""

from __future__ import annotations

import asyncio
import errno
import hashlib
import json
import os
import socket
import stat
import struct
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from tests.safebox.attestd.test_slots import profiles
from trader_safebox import wire
from trader_safebox.attestd import accounts as owner
from trader_safebox.attestd import helper_client as helper
from trader_safebox.attestd.execution import AccountBinding, HelperExecution
from trader_safebox.attestd.protocol import BoundCall, CallBody, CallRun, bind_call, encode_call
from trader_safebox.attestd.render import render_prompt
from trader_safebox.attestd.spawn_profile import RunKind
from trader_safebox.vault.clock import SystemClock

if TYPE_CHECKING:
    from trader_safebox.attestd.spawn_profile import LaunchProfile

ACCOUNT = "acc_" + "0" * 26
CALL = "cal_" + "1" * 26
EPISODE = "epi_" + "2" * 26
SESSION = "sgn_" + "3" * 26
BOOT = "12345678-1234-1234-1234-123456789abc"
DOMAIN = "time:[12345]"
NOW = 1000
MOUNT_ROOT = b"1 0 0:1 / / rw - overlay overlay rw\n"


def bound() -> BoundCall:
    value = CallRun(
        CALL,
        EPISODE,
        wire.CallKind.FINAL,
        "FINAL",
        "gpt-test",
        CallBody("ROLE", "user prompt", "brain.decision.v1", '{"type":"object"}'),
    )
    return bind_call(value, peer_uid=1133, profiles=profiles())


def row(*, login: bool = False) -> dict[str, object]:
    call = bound()
    value: dict[str, object] = {
        "format": "brain.account-login-context.v1" if login else "brain.account-call-context.v1",
        "provider_id": call.profile.provider,
        "runner_uid": call.profile.runner_uid,
        "account_id": ACCOUNT,
        "boot_id": BOOT,
        "time_namespace": DOMAIN,
        "issued_mono_ns": NOW - 1,
        "expires_mono_ns": NOW + 100,
        "start_nonce": "a" * 32,
    }
    if login:
        value.update(
            {
                "core_signin_session_id": SESSION,
                "account_add_record_hash": "b" * 64,
                "signin_admin_record_hash": "c" * 64,
            }
        )
    else:
        value.update(
            {
                "call_id": CALL,
                "call_payload_sha256": hashlib.sha256(encode_call(call.request)).hexdigest(),
                "kind": call.request.kind.value,
                "model": call.request.model,
                "episode_id": EPISODE,
                "request_sha256": "d" * 64,
                "dispatch_record_hash": "e" * 64,
                "invocation_record_hash": "f" * 64,
            }
        )
    return value


def decode(value: dict[str, object], *, login: bool = False, clock_ns: int = NOW) -> AccountBinding:
    call = bound()
    return owner._decode(
        owner._canonical(value),
        call.profile,
        clock_ns=clock_ns,
        boot_id=BOOT,
        time_namespace=DOMAIN,
        call=None if login else call,
        account_id=ACCOUNT if login else None,
    )


def metadata(**changes: int) -> os.stat_result:
    fields = {
        "mode": stat.S_IFREG | 0o444,
        "ino": 2,
        "dev": 3,
        "nlink": 1,
        "uid": 1001,
        "gid": 1001,
        "size": 200,
    }
    fields.update(changes)
    return os.stat_result(
        (
            *(
                fields[name]
                for name in (
                    "mode",
                    "ino",
                    "dev",
                    "nlink",
                    "uid",
                    "gid",
                    "size",
                )
            ),
            1,
            2,
            3,
        )
    )


def test_data_call_binds_exact_raw6_and_prospective_home_without_claiming_custody() -> None:
    call = bound()
    value = row()
    binding = decode(value)
    digest = hashlib.sha256(encode_call(call.request)).hexdigest()
    assert len(value) == 17
    assert binding == AccountBinding(
        ACCOUNT,
        "codex_cli",
        1103,
        f"/home/ai/codex/accounts/{ACCOUNT}/home",
        f"calls/{CALL}.{digest}.json",
        hashlib.sha256(owner._canonical(value)).hexdigest(),
    )
    # Re-reading identical DATA does not mint a new operation or renew expiry.
    assert decode(value) == binding
    with pytest.raises(owner.AccountContextError):
        decode(value, clock_ns=NOW + 100)


def test_data_login_exact12_is_staging_not_cli_session_ttl() -> None:
    value = row(login=True)
    assert len(value) == 12
    binding = decode(value, login=True)
    assert binding.context_ref == "login/codex_cli.json"
    assert binding.account_id == ACCOUNT
    value["expires_mono_ns"] = NOW - 1 + 300000 * 1_000_000
    assert decode(value, login=True).account_id == ACCOUNT
    value["expires_mono_ns"] = NOW + 300000 * 1_000_000
    with pytest.raises(owner.AccountContextError):
        decode(value, login=True)


@pytest.mark.parametrize(
    ("field", "invalid"),
    [
        ("format", "brain.account-login-context.v1"),
        ("account_id", "account-one"),
        ("provider_id", "claude_cli"),
        ("runner_uid", 1131),
        ("runner_uid", True),
        ("call_id", "cal_other"),
        ("call_payload_sha256", "a" * 64),
        ("kind", "FORECASTER"),
        ("model", "different-model"),
        ("episode_id", None),
        ("boot_id", "87654321-1234-1234-1234-123456789abc"),
        ("time_namespace", "kernel-global"),
        ("start_nonce", "A" * 32),
        ("request_sha256", "private-request-not-a-digest"),
        ("dispatch_record_hash", "A" * 64),
        ("invocation_record_hash", True),
        ("issued_mono_ns", NOW + 1),
        ("issued_mono_ns", True),
        ("expires_mono_ns", NOW),
        ("expires_mono_ns", 2**63),
    ],
)
def test_data_field_lineage_and_clock_mismatch_refused(field: str, invalid: object) -> None:
    value = row()
    value[field] = invalid
    with pytest.raises(owner.AccountContextError):
        decode(value)


@pytest.mark.parametrize("login", [False, True])
def test_closed_canonical_context_refuses_missing_extra_duplicate_and_noncanonical_data(
    login: bool,
) -> None:
    value = row(login=login)
    raw = owner._canonical(value)
    mutations = [raw[:-1], raw + b"\n", b" " + raw, raw.replace(b'"format":', b'"format": ')]
    mutations.append(raw[:-2] + b',"account_id":"' + ACCOUNT.encode("ascii") + b'"}\n')
    changed = dict(value)
    changed["authority"] = True
    mutations.append(owner._canonical(changed))
    del changed["authority"]
    del changed["start_nonce"]
    mutations.append(owner._canonical(changed))
    call = bound()
    for data in mutations:
        with pytest.raises(owner.AccountContextError):
            owner._decode(
                data,
                call.profile,
                clock_ns=NOW,
                boot_id=BOOT,
                time_namespace=DOMAIN,
                call=None if login else call,
                account_id=ACCOUNT if login else None,
            )


def test_raw6_schema_and_body_changes_cannot_reuse_original_context() -> None:
    call = bound()
    changed = replace(
        call,
        request=replace(
            call.request,
            body=replace(
                call.request.body,
                user_text="different prompt",
            ),
        ),
    )
    with pytest.raises(owner.AccountContextError):
        owner._decode(
            owner._canonical(row()),
            changed.profile,
            clock_ns=NOW,
            boot_id=BOOT,
            time_namespace=DOMAIN,
            call=changed,
        )
    value = row()
    value["request_sha256"] = "1" * 64
    # This separate protected journal digest cannot be recomputed from raw6.
    # Its bytes still change the opaque context identity sent to root.
    assert decode(value).context_sha256 != decode(row()).context_sha256


@pytest.mark.parametrize("field", ["account_add_record_hash", "signin_admin_record_hash"])
def test_login_requires_each_real_journal_link_shape(field: str) -> None:
    value = row(login=True)
    value[field] = "not-a-journal-digest"
    with pytest.raises(owner.AccountContextError):
        decode(value, login=True)


@pytest.mark.parametrize(
    "changes",
    [
        {"uid": 0},
        {"gid": 0},
        {"mode": stat.S_IFLNK | 0o444},
        {"mode": stat.S_IFREG | 0o644},
        {"nlink": 2},
        {"size": 0},
        {"size": 8193},
    ],
)
def test_synthetic_metadata_custody_negative_controls(changes: dict[str, int]) -> None:
    owner._file(metadata())
    with pytest.raises(owner.AccountContextError):
        owner._file(metadata(**changes))


@pytest.mark.parametrize("folder", ["/foreign", "..", "login/extra", "", "calls/../login"])
def test_reader_refuses_unadmitted_parent_before_open(folder: str) -> None:
    with pytest.raises(owner.AccountContextError), owner._parent(folder):
        raise AssertionError("unadmitted parent reached its yield")


@pytest.mark.parametrize(
    "data",
    [
        b"1 0 0:1 / / ro - overlay overlay ro\n",
        (
            b"1 0 0:1 / / rw - overlay overlay rw\n"
            b"2 1 0:2 / /run/trader-brain-context rw - tmpfs tmpfs rw\n"
        ),
        (
            b"2 1 0:2 / /run/trader-brain-context ro - tmpfs tmpfs rw\n"
            b"3 2 0:3 / /run/trader-brain-context/calls ro - tmpfs tmpfs ro\n"
        ),
        b"2 1 0:2 / /run/trader-brain-context ro,rw - tmpfs tmpfs rw\n",
        b"2 1 0:2 / /run/trader-brain-context ro - tmpfs tmpfs rw",
    ],
)
def test_mount_data_requires_distinct_readonly_export_without_child_overrides(data: bytes) -> None:
    owner._readonly_export(
        MOUNT_ROOT + b"2 1 0:2 / /run/trader-brain-context ro - tmpfs tmpfs rw\n",
        device=os.makedev(0, 2),
    )
    with pytest.raises(owner.AccountContextError):
        owner._readonly_export(data)


def test_mount_data_requires_actual_held_device_and_live_parent_chain() -> None:
    valid = MOUNT_ROOT + b"2 1 0:2 / /run/trader-brain-context ro - tmpfs tmpfs rw\n"
    with pytest.raises(owner.AccountContextError):
        owner._readonly_export(valid, device=os.makedev(0, 3))
    with pytest.raises(owner.AccountContextError):
        owner._readonly_export(valid + b"3 1 0:3 / /run ro - tmpfs tmpfs ro\n")


def test_actual_nonroot_reader_refuses_foreign_uid_before_any_context_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert os.getresuid() != (1120,) * 3

    def not_read(_reference: str) -> bytes:
        raise AssertionError("foreign UID reached context read")

    monkeypatch.setattr(owner, "_read", not_read)
    with pytest.raises(owner.AccountContextError):
        asyncio.run(owner.AccountBindings(SystemClock(), profiles()).for_call(bound()))


class SyntheticAccounts:
    def __init__(self, binding: AccountBinding, *, retired: bool = False) -> None:
        self.binding, self.retired = binding, retired

    async def bind(self, _profile: LaunchProfile, _account_id: str) -> AccountBinding:
        if self.retired:
            raise owner.AccountContextError("synthetic retired context")
        return self.binding

    async def for_call(self, _call: BoundCall) -> AccountBinding:
        # The fresh pre-connect check sees the original context; only the
        # cached post-connect read observes this fixture's mutation/retirement.
        return decode(row())

    async def revalidate(
        self, _binding: AccountBinding, _profile: LaunchProfile, *, call: BoundCall | None = None
    ) -> AccountBinding:
        del call
        if self.retired:
            raise owner.AccountContextError("synthetic retired context")
        return self.binding


@pytest.mark.parametrize("retired", [False, True])
def test_synthetic_context_change_after_connect_sends_zero_actual_socket_bytes(
    monkeypatch: pytest.MonkeyPatch,
    retired: bool,
) -> None:
    call = bound()
    binding = decode(row())
    source = SyntheticAccounts(replace(binding, context_sha256="0" * 64), retired=retired)

    async def run() -> None:
        client = helper.HelperClient(SystemClock(), frame_timeout_ms=1000, cleanup_timeout_ms=1000)
        local, remote = socket.socketpair()
        local.settimeout(0.0)
        remote.settimeout(0.0)

        async def synthetic_connection(_deadline: int) -> socket.socket:
            return local

        monkeypatch.setattr(client, "_connect", synthetic_connection)
        try:
            with pytest.raises(helper.HelperHeldError):
                await client.start_call(
                    call,
                    render_prompt(call, "SYNTHETIC charter DATA"),
                    binding,
                    accounts=source,
                )
            async with asyncio.timeout(1):
                assert await asyncio.get_running_loop().sock_recv(remote, 1) == b""
        finally:
            local.close()
            remote.close()

    asyncio.run(run())


def test_private_v2_encoder_contains_only_bound_metadata_and_no_home_override() -> None:
    call = bound()
    binding = decode(row())
    data = json.loads(helper._request(call, render_prompt(call, "SYNTHETIC charter DATA"), binding))
    assert data["helper_version"] == 2
    assert data["account_id"] == ACCOUNT
    assert data["context_ref"] == binding.context_ref
    assert data["context_sha256"] == binding.context_sha256
    assert set(data) == {
        "helper_mode",
        "provider",
        "kind",
        "model",
        "system",
        "prompt",
        "schema_id",
        "schema",
        "helper_version",
        "account_id",
        "context_ref",
        "context_sha256",
    }
    assert "home" not in data
    with pytest.raises(helper.HelperHeldError):
        helper._request(call, render_prompt(call, "SYNTHETIC charter DATA"))


def test_missing_owner_holds_before_charter_or_helper_sideeffects() -> None:
    class UnreadCharter:
        async def charter_core(self) -> bytes:
            raise AssertionError("missing account owner reached charter.get")

    clock = SystemClock()
    client = helper.HelperClient(clock, frame_timeout_ms=1000, cleanup_timeout_ms=1000)
    execution = HelperExecution(profiles(), client, clock, charter=UnreadCharter(), accounts=None)
    with pytest.raises(helper.HelperHeldError, match="account context unavailable"):
        asyncio.run(execution.execute(bound()))


def test_version_installation_request_stays_unbound_and_status_is_held() -> None:
    profile = bound().profile
    version = bind_call(
        CallRun(CALL, None, RunKind.VERSION, "PROBE", "gpt-test", CallBody("", "version")),
        peer_uid=profile.runner_uid,
        profiles=profiles(),
    )
    packet = json.loads(helper._request(version, None))
    assert packet == {
        "helper_mode": "CALL",
        "provider": profile.provider,
        "kind": "VERSION",
        "model": "gpt-test",
        "system": "",
        "prompt": "",
        "schema_id": "",
        "schema": "",
    }
    with pytest.raises(helper.HelperError):
        helper._request(version, None, decode(row()))
    status = bind_call(
        replace(version.request, kind=RunKind.STATUS),
        peer_uid=profile.runner_uid,
        profiles=profiles(),
    )
    with pytest.raises(helper.HelperHeldError, match="uncorrelated"):
        helper._request(status, None)


class DataClock:
    def __init__(self, before: int = NOW, after: int = NOW) -> None:
        self.before, self.after = before, after
        self.reads = 0

    def now_utc_ns(self) -> int:
        return NOW

    def monotonic_ns(self) -> int:
        self.reads += 1
        return self.before if self.reads <= 2 else self.after


class DataIdentity:
    def __init__(self, value: owner.ContextIdentity) -> None:
        self.value = value

    async def measure(self) -> owner.ContextIdentity:
        return self.value

    async def measure_cached(self) -> owner.ContextIdentity:
        return self.value


@pytest.mark.parametrize(
    ("measured", "after"),
    [(NOW - 1, NOW), (NOW + 1, NOW), (NOW, NOW - 1)],
)
def test_identity_data_cannot_pass_a_reversed_or_outside_owned_clock_bracket(
    measured: int,
    after: int,
) -> None:
    # This calls only the bracket validator. It never reaches UID/custody/read
    # admission and makes no native namespace or production identity claim.
    identity = DataIdentity(owner.ContextIdentity(BOOT, DOMAIN, measured))
    source = owner.AccountBindings(DataClock(after=after), profiles(), identity=identity)
    with pytest.raises(owner.AccountContextError):
        asyncio.run(source._measure())


def test_missing_native_identity_owner_is_held_instead_of_accepting_assumed_namespace() -> None:
    source = owner.AccountBindings(DataClock(), profiles(), identity=None)
    with pytest.raises(owner.AccountContextError, match="native identity producer unavailable"):
        asyncio.run(source._measure())


@pytest.mark.parametrize("field", ["home", "account_id", "context_ref", "context_sha256"])
def test_constructed_or_mutated_binding_has_no_context_override_authority(field: str) -> None:
    binding = decode(row())
    invalid = {
        "home": "/home/ai/codex",
        "account_id": "account-one",
        "context_ref": "../login/codex_cli.json",
        "context_sha256": "A" * 64,
    }
    object.__setattr__(binding, field, invalid[field])
    with pytest.raises(helper.HelperHeldError):
        helper.validate_account_binding(binding, bound().profile, call=bound())


def clock_snapshot(*, global_data: bool = False) -> helper._LocalSnapshot:
    directory = stat.S_IFDIR | 0o511
    return helper._LocalSnapshot(
        os.getpid(),
        12,
        BOOT,
        (5, 6, directory, 0, 0),
        (5, 7, directory, 1120, 1120),
        (5, 8, directory, 1120, 1120),
        (None, None, None) if global_data else (DOMAIN, "time:[67890]", "a" * 64),
    )


def clock_row(nonce: str, snapshot: helper._LocalSnapshot) -> dict[str, object]:
    return {
        "helper_reply": "CLOCK",
        "helper_version": 2,
        "nonce": nonce,
        "peer_pid": snapshot.pid,
        "peer_uid": 1120,
        "peer_start_ticks": snapshot.start_ticks,
        "boot_id": snapshot.boot_id,
        "time_namespace": "kernel-global" if snapshot.features[0] is None else snapshot.features[0],
        "measured_mono_ns": NOW,
        "peer_proc_dev": snapshot.process[0],
        "peer_proc_ino": snapshot.process[1],
        "peer_ns_dev": snapshot.namespaces[0],
        "peer_ns_ino": snapshot.namespaces[1],
    }


@pytest.mark.parametrize("global_data", [False, True])
def test_clock_reply_data_exact13_binds_nonce_process_domain_and_native_anchors(
    global_data: bool,
) -> None:
    snapshot = clock_snapshot(global_data=global_data)
    value = clock_row("b" * 64, snapshot)
    assert len(value) == 13
    assert helper._clock_reply(helper._encode(value), "b" * 64, snapshot, NOW, NOW) == value
    # These are codec DATA assertions, never native global-namespace evidence.
    value["time_namespace"] = DOMAIN if global_data else "kernel-global"
    with pytest.raises(helper.HelperHeldError):
        helper._clock_reply(helper._encode(value), "b" * 64, snapshot, NOW, NOW)


@pytest.mark.parametrize(
    ("field", "invalid"),
    [
        ("helper_reply", "helper.exit"),
        ("helper_version", True),
        ("helper_version", 1),
        ("nonce", "c" * 64),
        ("peer_uid", 0),
        ("peer_pid", 0),
        ("peer_start_ticks", 13),
        ("peer_start_ticks", True),
        ("boot_id", "87654321-1234-1234-1234-123456789abc"),
        ("measured_mono_ns", NOW - 1),
        ("measured_mono_ns", NOW + 1),
        ("peer_proc_dev", 2**64),
        ("peer_proc_ino", -1),
        ("peer_ns_dev", True),
        ("peer_ns_ino", 9),
    ],
)
def test_clock_reply_data_mismatch_never_becomes_a_native_identity(
    field: str,
    invalid: object,
) -> None:
    snapshot = clock_snapshot()
    value = clock_row("b" * 64, snapshot)
    value[field] = invalid
    with pytest.raises(helper.HelperHeldError):
        helper._clock_reply(helper._encode(value), "b" * 64, snapshot, NOW, NOW)


def test_clock_reply_data_refuses_duplicate_extra_noncanonical_and_exit_schemas() -> None:
    snapshot = clock_snapshot()
    raw = helper._encode(clock_row("b" * 64, snapshot))
    mutations = [
        raw + b"\n",
        raw.replace(b'"nonce":', b'"nonce": '),
        raw[:-1] + b',"nonce":"' + b"b" * 64 + b'"}',
        helper._encode({**clock_row("b" * 64, snapshot), "cleanup": "COMPLETE"}),
        helper._encode({"type": "helper.exit", "version": 1, "cleanup": "COMPLETE"}),
    ]
    for data in mutations:
        with pytest.raises(helper.HelperHeldError):
            helper._clock_reply(data, "b" * 64, snapshot, NOW, NOW)


@pytest.mark.parametrize("partial", [b"", b"\x00\x00", b"\x00\x00\x00\x0a{}"])
def test_actual_clock_frame_eof_or_partial_prefix_body_is_never_success(partial: bytes) -> None:
    async def run() -> None:
        local, remote = socket.socketpair()
        local.settimeout(0.0)
        remote.sendall(partial)
        remote.close()
        clock = SystemClock()
        try:
            with pytest.raises(helper.HelperError):
                await helper._clock_frame(local, helper.now(clock) + 1_000_000_000, clock)
        finally:
            local.close()

    asyncio.run(run())


def test_actual_clock_frame_closes_every_received_right_and_refuses_metadata(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    closed: list[int] = []
    original = helper._close

    def close_owned(descriptors: tuple[int, ...] | list[int]) -> None:
        closed.extend(descriptors)
        original(descriptors)

    monkeypatch.setattr(helper, "_close", close_owned)

    async def run() -> None:
        local, remote = socket.socketpair()
        read_fd, write_fd = os.pipe()
        local.settimeout(0.0)
        try:
            raw = b"{}"
            remote.sendmsg(
                [struct.pack("!I", len(raw)) + raw],
                [(socket.SOL_SOCKET, socket.SCM_RIGHTS, struct.pack("i", read_fd))],
            )
            remote.close()
            clock = SystemClock()
            with pytest.raises(helper.HelperError):
                await helper._clock_frame(local, helper.now(clock) + 1_000_000_000, clock)
            assert len(closed) == 1
            with pytest.raises(OSError, match="Bad file descriptor") as caught:
                os.fstat(closed[0])
            assert caught.value.errno == errno.EBADF
            assert os.fstat(read_fd).st_ino > 0  # Sender still owns its original pipe.
        finally:
            local.close()
            remote.close()
            os.close(read_fd)
            os.close(write_fd)

    asyncio.run(run())


class StaticClock:
    """Synthetic DATA clock; never a production native measurement owner."""

    def __init__(self) -> None:
        self.value = NOW

    def now_utc_ns(self) -> int:
        return NOW

    def monotonic_ns(self) -> int:
        return self.value


class SyntheticClockView:
    """Explicit native-view bypass ONLY for codec/socket tests below."""

    def __init__(self) -> None:
        self.value = clock_snapshot()
        self.closed = False

    def snapshot(self) -> helper._LocalSnapshot:
        assert not self.closed
        return self.value

    def close(self) -> None:
        self.closed = True


async def read_peer(connection: socket.socket, size: int) -> bytes:
    parts = bytearray()
    while len(parts) < size:
        part = await asyncio.get_running_loop().sock_recv(connection, size - len(parts))
        assert part
        parts.extend(part)
    return bytes(parts)


async def synthetic_clock_measure(
    client: helper.HelperClient,
    monkeypatch: pytest.MonkeyPatch,
) -> owner.ContextIdentity:
    # No Root/native identity acceptance: the Root peer and local view are
    # explicitly bypassed. Framing, random nonce, parser and real sockets run.
    monkeypatch.setattr(helper, "_LocalClockView", SyntheticClockView)
    monkeypatch.setattr(helper, "authenticate_root", lambda _connection: None)
    local, remote = socket.socketpair()
    local.settimeout(0.0)
    remote.settimeout(0.0)

    async def connect(_deadline: int) -> socket.socket:
        return local

    monkeypatch.setattr(client, "_connect", connect)

    async def peer() -> None:
        async with asyncio.timeout(1):
            length = struct.unpack("!I", await read_peer(remote, 4))[0]
            request_data = await read_peer(remote, length)
            packet = json.loads(request_data)
            assert set(packet) == {"helper_mode", "helper_version", "nonce"}
            assert packet["helper_mode"] == "CLOCK"
            assert packet["helper_version"] == 2
            assert len(packet["nonce"]) == 64
            reply = helper._encode(clock_row(packet["nonce"], clock_snapshot()))
            await asyncio.get_running_loop().sock_sendall(
                remote, struct.pack("!I", len(reply)) + reply
            )
            remote.close()

    task = asyncio.create_task(peer())
    try:
        value = await client.measure()
        await task
        return value
    finally:
        local.close()
        remote.close()
        if not task.done():
            task.cancel()
        await asyncio.gather(task, return_exceptions=True)


@pytest.mark.parametrize("mutation", ["expiry", "anchor", "seal"])
def test_synthetic_clock_cache_rechecks_anchors_age_and_integrity_without_rpc(
    monkeypatch: pytest.MonkeyPatch,
    mutation: str,
) -> None:
    async def run() -> None:
        clock = StaticClock()
        client = helper.HelperClient(clock, frame_timeout_ms=1000, cleanup_timeout_ms=1000)
        try:
            measured = await synthetic_clock_measure(client, monkeypatch)
            assert measured == owner.ContextIdentity(BOOT, DOMAIN, NOW)

            async def no_rpc(_deadline: int) -> socket.socket:
                raise AssertionError("cached measurement attempted a nested CLOCK RPC")

            monkeypatch.setattr(client, "_connect", no_rpc)
            assert await client.measure_cached() == measured
            proof = client._clock_cache
            assert proof is not None
            if mutation == "expiry":
                clock.value += client.frame_timeout_ms * 1_000_000 + 1
            elif mutation == "anchor":
                object.__setattr__(proof.view, "value", replace(proof.snapshot, start_ticks=13))
            else:
                object.__setattr__(proof, "received_ns", proof.received_ns + 1)
            with pytest.raises(helper.HelperHeldError):
                await client.measure_cached()
            assert client._clock_cache is None
        finally:
            client.close_identity()

    asyncio.run(run())


def test_synthetic_local_view_does_not_bypass_actual_foreign_root_peer_before_bytes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert os.getuid() != 0
    monkeypatch.setattr(helper, "_LocalClockView", SyntheticClockView)

    async def run() -> None:
        client = helper.HelperClient(SystemClock(), frame_timeout_ms=1000, cleanup_timeout_ms=1000)
        local, remote = socket.socketpair()
        local.settimeout(0.0)
        remote.settimeout(0.0)

        async def connect(_deadline: int) -> socket.socket:
            return local

        monkeypatch.setattr(client, "_connect", connect)
        try:
            # authenticate_root itself is real SO_PEERCRED and is not patched.
            with pytest.raises(helper.HelperHeldError):
                await client.measure()
            async with asyncio.timeout(1):
                assert await asyncio.get_running_loop().sock_recv(remote, 1) == b""
            assert client._clock_cache is None
        finally:
            local.close()
            remote.close()
            client.close_identity()

    asyncio.run(run())


def test_synthetic_postconnect_cached_expiry_sends_zero_credential_bytes_and_no_clock_rpc(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        clock = StaticClock()
        client = helper.HelperClient(clock, frame_timeout_ms=1000, cleanup_timeout_ms=1000)
        traces: list[str] = []
        local, remote = socket.socketpair()
        local.settimeout(0.0)
        remote.settimeout(0.0)
        binding = decode(row())
        try:
            await synthetic_clock_measure(client, monkeypatch)
            clock.value += client.frame_timeout_ms * 1_000_000 - 10

            class Accounts(SyntheticAccounts):
                async def for_call(self, _call: BoundCall) -> AccountBinding:
                    traces.append("fresh-before-connect")
                    return binding

                async def revalidate(
                    self,
                    _binding: AccountBinding,
                    _profile: LaunchProfile,
                    *,
                    call: BoundCall | None = None,
                ) -> AccountBinding:
                    del call
                    traces.append("cached-only-after-connect")
                    await client.measure_cached()
                    return binding

            async def connect(_deadline: int) -> socket.socket:
                traces.append("credential-connect")
                clock.value += 11
                return local

            monkeypatch.setattr(client, "_connect", connect)
            with pytest.raises(helper.HelperHeldError):
                await client.start_call(
                    bound(),
                    render_prompt(bound(), "SYNTHETIC charter DATA"),
                    binding,
                    accounts=Accounts(binding),
                )
            assert traces == [
                "fresh-before-connect",
                "credential-connect",
                "cached-only-after-connect",
            ]
            async with asyncio.timeout(1):
                assert await asyncio.get_running_loop().sock_recv(remote, 1) == b""
        finally:
            local.close()
            remote.close()
            client.close_identity()

    asyncio.run(run())


class TrackedClockView(SyntheticClockView):
    """Synthetic metadata, with three REAL owned O_PATH directory descriptors."""

    def __init__(self) -> None:
        super().__init__()
        flags = os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
        self.descriptors = [
            os.open(path, flags)
            for path in (
                "/proc",
                f"/proc/{os.getpid()}",
                f"/proc/{os.getpid()}/ns",
            )
        ]
        self.original_descriptors = tuple(self.descriptors)

    def snapshot(self) -> helper._LocalSnapshot:
        for descriptor in self.descriptors:
            assert stat.S_ISDIR(os.fstat(descriptor).st_mode)
        return super().snapshot()

    def close(self) -> None:
        helper._close(self.descriptors)
        self.descriptors.clear()
        super().close()


def assert_clock_discarded(
    client: helper.HelperClient, view: TrackedClockView, connection: socket.socket
) -> None:
    assert client._clock_cache is None
    assert client._clock_view is None
    assert view.closed
    assert connection.fileno() == -1
    for descriptor in view.original_descriptors:
        with pytest.raises(OSError, match="Bad file descriptor") as caught:
            os.fstat(descriptor)
        assert caught.value.errno == errno.EBADF


@pytest.mark.parametrize("action", ["hold", "shutdown"])
def test_pending_synthetic_clock_reply_cannot_republish_after_hold_or_shutdown(
    monkeypatch: pytest.MonkeyPatch,
    action: str,
) -> None:
    views: list[TrackedClockView] = []

    class View(TrackedClockView):
        def __init__(self) -> None:
            super().__init__()
            views.append(self)

    monkeypatch.setattr(helper, "_LocalClockView", View)
    monkeypatch.setattr(helper, "authenticate_root", lambda _connection: None)

    async def run() -> None:
        client = helper.HelperClient(StaticClock(), frame_timeout_ms=1000, cleanup_timeout_ms=1000)
        local, remote = socket.socketpair()
        local.settimeout(0.0)
        remote.settimeout(0.0)
        requested, release = asyncio.Event(), asyncio.Event()

        async def connect(_deadline: int) -> socket.socket:
            return local

        monkeypatch.setattr(client, "_connect", connect)

        async def peer() -> None:
            async with asyncio.timeout(1):
                length = struct.unpack("!I", await read_peer(remote, 4))[0]
                packet = json.loads(await read_peer(remote, length))
                assert set(packet) == {"helper_mode", "helper_version", "nonce"}
                requested.set()
                await release.wait()
                raw = helper._encode(clock_row(packet["nonce"], clock_snapshot()))
                await asyncio.get_running_loop().sock_sendall(
                    remote, struct.pack("!I", len(raw)) + raw
                )
                remote.shutdown(socket.SHUT_WR)
                assert await asyncio.get_running_loop().sock_recv(remote, 1) == b""

        responder = asyncio.create_task(peer())
        measurement = asyncio.create_task(client.measure())
        try:
            async with asyncio.timeout(1):
                await requested.wait()
            assert len(views) == 1
            assert not any(view.closed for view in views)
            if action == "hold":
                client.hold()
            else:
                client.close_identity()
            release.set()
            with pytest.raises(helper.HelperHeldError):
                await measurement
            await responder
            assert_clock_discarded(client, views[0], local)
        finally:
            release.set()
            for task in (measurement, responder):
                if not task.done():
                    task.cancel()
            await asyncio.gather(measurement, responder, return_exceptions=True)
            client.close_identity()
            local.close()
            remote.close()

    asyncio.run(run())


def test_concurrent_synthetic_clock_refresh_preserves_local_cached_validator(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    views: list[TrackedClockView] = []

    class View(TrackedClockView):
        def __init__(self) -> None:
            super().__init__()
            views.append(self)

    monkeypatch.setattr(helper, "_LocalClockView", View)
    monkeypatch.setattr(helper, "authenticate_root", lambda _connection: None)

    async def run() -> None:
        client = helper.HelperClient(StaticClock(), frame_timeout_ms=1000, cleanup_timeout_ms=1000)
        pairs = [socket.socketpair(), socket.socketpair()]
        for pair in pairs:
            for connection in pair:
                connection.settimeout(0.0)
        connections = iter(pair[0] for pair in pairs)
        requested, release_second = asyncio.Event(), asyncio.Event()

        async def connect(_deadline: int) -> socket.socket:
            return next(connections)

        monkeypatch.setattr(client, "_connect", connect)

        async def peer(connection: socket.socket, *, second: bool) -> None:
            async with asyncio.timeout(1):
                length = struct.unpack("!I", await read_peer(connection, 4))[0]
                packet = json.loads(await read_peer(connection, length))
                if second:
                    requested.set()
                    await release_second.wait()
                raw = helper._encode(clock_row(packet["nonce"], clock_snapshot()))
                await asyncio.get_running_loop().sock_sendall(
                    connection, struct.pack("!I", len(raw)) + raw
                )
                connection.close()

        responders = [
            asyncio.create_task(peer(pairs[0][1], second=False)),
            asyncio.create_task(peer(pairs[1][1], second=True)),
        ]
        first = asyncio.create_task(client.measure())
        second = asyncio.create_task(client.measure())
        try:
            value = await first
            async with asyncio.timeout(1):
                await requested.wait()
            assert await client.measure_cached() == value
            assert not any(view.closed for view in views)
            release_second.set()
            assert await second == value
            await asyncio.gather(*responders)
            assert sum(view.closed for view in views) == 1
            assert await client.measure_cached() == value
        finally:
            release_second.set()
            tasks = (first, second, *responders)
            for task in tasks:
                if not task.done():
                    task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            client.close_identity()
            for pair in pairs:
                for connection in pair:
                    connection.close()
        assert all(view.closed for view in views)

    asyncio.run(run())
