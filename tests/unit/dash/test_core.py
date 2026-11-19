"""Original private Core chain on real Unix IPC; role constants are tester DATA.

The kernel really supplies peer credentials, socket/filesystem identities, frame
bytes and EOF. Expected role IDs are aligned to the ordinary Linux tester only;
these controls do not qualify production Core1001/portal1002 or installed paths.
No browser pairing flag, CLI, credential file or inference request is used.
"""

from __future__ import annotations

import asyncio
import errno
import json
import os
import sys
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass
from types import FunctionType
from typing import TYPE_CHECKING

import pytest

from tests.unit.brain import test_admin as native
from tests.unit.brain import test_admin_accounts as accounts
from tests.unit.brain.record_builders import MODEL
from tests.unit.brain.test_budget import P
from tests.unit.service import test_server as public_data
from trader.sys.service import brain_portal_view as projection_source
from trader.sys.service import server
from trader.sys.service.brain_portal_view import BrainPortalProjection
from trader_dash import core
from trader_domain import brain_adminwire as aw
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_identity import EmailState, IdentityReason
from trader_domain.brain_portal_view import (
    BrainPortalView,
    PortalRead,
    PrivateProjectionRefusedError,
)
from trader_domain.canonical_json import canonical_bytes

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator
    from pathlib import Path
    from types import FrameType

    from trader.agent.brain.journal import BrainJournal
    from trader.agent.brain.runtime import BrainRuntime
    from trader.sys.service.brain_admin import BrainAdmin, SettingsFile


@dataclass
class PortalData:
    path: Path
    client: core.PortalCoreClient
    service: server.CoreServer
    runtime: BrainRuntime
    journal: BrainJournal
    files: SettingsFile
    admin: BrainAdmin
    projection: BrainPortalProjection
    account: str

    def query(self) -> PortalRead:
        return PortalRead(
            provider_id=P,
            account_id=self.account,
            expected_journal_tip=self.journal.tip,
            expected_settings_generation=self.files.generation,
        )


@asynccontextmanager
async def portal_case(tmp_path: Path, patch: pytest.MonkeyPatch) -> AsyncIterator[PortalData]:
    root = tmp_path / "brain"
    root.mkdir(mode=0o700)
    with native.owners(root, accounts.model_base()) as (
        _base,
        _clock,
        journal,
        runtime,
        files,
        admin,
    ):
        account = native.enable_through_admin(admin, files)
        projection = BrainPortalProjection(runtime, files)
        admin.bind_portal_projection(projection)
        path = tmp_path / "core.sock"
        uid = os.geteuid()
        # Only role expectations are DATA. Original path/FD/kernel credentials,
        # source guards, journal/settings and codec operations remain real.
        with patch.context() as role_data:
            role_data.setattr(core, "_CORE_UID", uid)
            role_data.setattr(core, "_PORTAL_UID", uid)
            role_data.setattr(server, "PORTAL_PEER_UID", uid)
            allowed = server.CORE_PEER_UIDS | {uid}
            role_data.setattr(server, "CORE_PEER_UIDS", allowed)
            service = server.CoreServer(
                public_data.FakePublicHub(),
                public_data.health,
                path=path,
                socket_gid=os.getgid(),
                allowed_uids=allowed,
            )
            service.bind_brain_admin(admin)
            await service.start()
            client = core.PortalCoreClient(path)
            try:
                yield PortalData(
                    path, client, service, runtime, journal, files, admin, projection, account
                )
            finally:
                try:
                    await client.close()
                finally:
                    await service.close()


def test_original_core_projection_read_reaches_native_portal_client_without_mutation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        async with portal_case(tmp_path, monkeypatch) as value:
            before = (
                value.journal.tip,
                value.files.generation,
                tuple(value.runtime._outbox),
                value.runtime.budget.view(P),
            )
            view = await value.client.read(value.query())
            after = (
                value.journal.tip,
                value.files.generation,
                tuple(value.runtime._outbox),
                value.runtime.budget.view(P),
            )
            assert before == after
            assert view.provider_id is P
            assert tuple(row.account_id for row in view.accounts) == (value.account,)
            assert view.models.forecaster == MODEL
            assert view.active is not None
            assert view.active.account_id == value.account
            assert view.journal_tip == value.journal.tip
            assert view.settings.sha256 == value.files.current_digest
            assert view.models.available_models == "UNKNOWN"
            assert view.dispatch_capability == "UNVERIFIED"
            assert view.accounts[0].identity.email_state is EmailState.UNKNOWN
            assert view.accounts[0].identity.reason is IdentityReason.NO_OBSERVATION
            assert view.signin is None
            assert value.client._cleanup is None
            assert not value.client._busy

    asyncio.run(run())


@pytest.mark.parametrize("target", ["read", "_read", "_stamp", "_signin"])
def test_original_projection_source_substitution_never_runs_and_restores_healthy(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    target: str,
) -> None:
    async def run() -> None:
        async with portal_case(tmp_path, monkeypatch) as value:
            healthy = await value.client.read(value.query())
            calls: list[str] = []
            original = getattr(BrainPortalProjection, target)

            def changed(*args: object) -> object:
                calls.append("SUBSTITUTED_DATA")
                return original(*args)

            before = value.journal.tip
            with monkeypatch.context() as mutation:
                mutation.setattr(BrainPortalProjection, target, changed)
                with pytest.raises(core.PortalCoreRefusedError):
                    await value.client.read(value.query())
            restored = await value.client.read(value.query())
            assert calls == []
            assert restored == healthy
            assert value.journal.tip == before

    asyncio.run(run())


@pytest.mark.parametrize("owner", ["runtime", "files"])
def test_projection_binding_rejects_different_actual_owners_and_duplicate_binding(
    tmp_path: Path,
    owner: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    left, right = tmp_path / "left", tmp_path / "right"
    left.mkdir(mode=0o700)
    right.mkdir(mode=0o700)
    with native.owners(left) as (_base, _clock, _journal, runtime, files, admin):
        with native.owners(right) as (_b, _c, _j, other_runtime, other_files, _a):
            projection = BrainPortalProjection(runtime, files)
            with monkeypatch.context() as mutation:
                mutation.setattr(
                    projection,
                    "_runtime" if owner == "runtime" else "_files",
                    other_runtime if owner == "runtime" else other_files,
                )
                with pytest.raises(PrivateProjectionRefusedError):
                    admin.bind_portal_projection(projection)
        original = BrainPortalProjection(runtime, files)
        admin.bind_portal_projection(original)
        with pytest.raises(PrivateProjectionRefusedError):
            admin.bind_portal_projection(original)


@pytest.mark.parametrize("change", ["account", "provider", "tip", "generation"])
def test_actual_core_refuses_stale_or_cross_scoped_original_queries_without_mutation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    change: str,
) -> None:
    async def run() -> None:
        async with portal_case(tmp_path, monkeypatch) as value:
            await value.client.read(value.query())
            fields = value.query().model_dump(mode="python")
            fields[
                {
                    "account": "account_id",
                    "provider": "provider_id",
                    "tip": "expected_journal_tip",
                    "generation": "expected_settings_generation",
                }[change]
            ] = {
                "account": "acc_" + "9" * 26,
                "provider": ProviderId.CODEX_CLI,
                "tip": "f" * 64,
                "generation": value.files.generation + 1,
            }[change]
            query = PortalRead.model_validate(fields, strict=True)
            before = value.journal.tip
            with pytest.raises(core.PortalCoreRefusedError):
                await value.client.read(query)
            assert value.journal.tip == before
            assert (await value.client.read(value.query())).provider_id is P

    asyncio.run(run())


def _replace_endpoint(path: Path, foreign: Path) -> None:
    path.unlink()
    path.symlink_to(foreign)


def test_changed_endpoint_after_actual_connect_refuses_before_private_dispatch(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        async with portal_case(tmp_path, monkeypatch) as value:
            await value.client.read(value.query())
            original = asyncio.open_unix_connection
            foreign = tmp_path / "foreign-DATA"
            foreign.write_text("foreign", encoding="utf-8")

            async def replace_path(path: Path) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
                reader, writer = await original(path)
                await asyncio.to_thread(_replace_endpoint, path, foreign)
                return reader, writer

            before = value.journal.tip
            with monkeypatch.context() as mutation:
                mutation.setattr(asyncio, "open_unix_connection", replace_path)
                with pytest.raises(core.PortalCoreRefusedError):
                    await value.client.read(value.query())
            assert value.path.is_symlink()
            assert foreign.read_text(encoding="utf-8") == "foreign"
            assert value.journal.tip == before

    asyncio.run(run())


def test_native_peer_uid_is_measured_after_original_protected_path_check(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        async with portal_case(tmp_path, monkeypatch) as value:
            await value.client.read(value.query())
            previous = sys.getprofile()
            code = core._Endpoint.check.__code__
            peer_code = core._peer.__code__
            uid = core._CORE_UID
            observed: list[str] = []

            def at_boundary(frame: FrameType, event: str, _arg: object) -> None:
                if (
                    event == "return"
                    and frame.f_code is code
                    and frame.f_back is not None
                    and frame.f_back.f_code is peer_code
                    and not observed
                ):
                    observed.append("ORIGINAL_PATH_CHECK_COMPLETED_DATA")
                    monkeypatch.setattr(core, "_CORE_UID", uid + 1)

            sys.setprofile(at_boundary)
            try:
                with pytest.raises(core.PortalCoreRefusedError):
                    await value.client.read(value.query())
            finally:
                sys.setprofile(previous)
                monkeypatch.setattr(core, "_CORE_UID", uid)
            assert observed == ["ORIGINAL_PATH_CHECK_COMPLETED_DATA"]
            assert (await value.client.read(value.query())).provider_id is P

    asyncio.run(run())


@pytest.mark.parametrize("attack", ["request_id", "query", "tag", "trailing", "oversize"])
def test_closed_native_reply_correlation_and_frame_boundaries_refuse(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    attack: str,
) -> None:
    async def run() -> None:
        async with portal_case(tmp_path, monkeypatch) as value:
            await value.client.read(value.query())
            original = aw.encode_reply

            def changed(reply: aw.AdminReply) -> bytes:
                raw = original(reply)
                if type(reply) is not aw.AdminPortalStateV2:
                    return raw
                body = json.loads(raw[4:])
                if attack == "request_id":
                    body["request_id"] = "foreign-DATA"
                elif attack == "query":
                    body["query"]["expected_journal_tip"] = None
                elif attack == "tag":
                    body["projection"] = "private-portal/v2"
                elif attack == "trailing":
                    return raw + b"x"
                else:
                    return (256 * 1024 + 1).to_bytes(4, "big")
                payload = canonical_bytes(body)
                return len(payload).to_bytes(4, "big") + payload

            with monkeypatch.context() as mutation:
                mutation.setattr(aw, "encode_reply", changed)
                with pytest.raises(core.PortalCoreRefusedError):
                    await value.client.read(value.query())
            assert (await value.client.read(value.query())).provider_id is P

    asyncio.run(run())


def test_actual_client_cancellation_joins_original_owned_cleanup_and_closes_directories(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        async with portal_case(tmp_path, monkeypatch) as value:
            await value.client.read(value.query())
            entered, release = asyncio.Event(), asyncio.Event()
            original = value.service._admin_frame
            closed: list[int] = []
            close = core._Endpoint.close

            async def pause(
                frame: bytes,
                identity: server.PeerIdentity,
                peer: server.PeerSocket,
                writer: asyncio.StreamWriter,
            ) -> bool:
                entered.set()
                await release.wait()
                return await original(frame, identity, peer, writer)

            def observe(endpoint: core._Endpoint) -> None:
                descriptors = [fd for fd, _identity in endpoint.directories]
                close(endpoint)
                closed.extend(descriptors)

            with monkeypatch.context() as mutation:
                mutation.setattr(value.service, "_admin_frame", pause)
                mutation.setattr(core._Endpoint, "close", observe)
                task = asyncio.create_task(value.client.read(value.query()))
                try:
                    async with asyncio.timeout(2):
                        await entered.wait()
                    task.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await task
                finally:
                    release.set()
                    task.cancel()
                    await asyncio.gather(task, return_exceptions=True)
            assert value.client._cleanup is None
            assert not value.client._busy
            assert closed
            for descriptor in closed:
                with pytest.raises(OSError, match=rf"\[Errno {errno.EBADF}\]"):
                    os.fstat(descriptor)

    asyncio.run(run())


def test_client_original_primary_survives_actual_cleanup_secondary_and_latches_hold(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        async with portal_case(tmp_path, monkeypatch) as value:
            await value.client.read(value.query())
            extra = core.PortalCoreClient(value.path)
            primary, secondary = (
                LookupError("synthetic primary DATA"),
                OSError("synthetic cleanup DATA"),
            )
            original = core._close_exchange

            async def close(writer: asyncio.StreamWriter | None, endpoint: core._Endpoint) -> None:
                await original(writer, endpoint)
                assert not endpoint.directories
                raise secondary

            def decode(_raw: bytes) -> aw.AdminReply:
                raise primary

            with monkeypatch.context() as mutation:
                mutation.setattr(core, "_close_exchange", close)
                mutation.setattr(aw, "decode_reply", decode)
                with pytest.raises(LookupError, match="synthetic primary DATA") as caught:
                    await extra.read(value.query())
            assert caught.value is primary
            assert primary.__cause__ is secondary
            assert extra._cleanup is not None
            with pytest.raises(core.PortalCoreRefusedError):
                await extra.read(value.query())
            with pytest.raises(OSError, match="synthetic cleanup DATA") as cleanup:
                await extra.close()
            assert cleanup.value is secondary

    asyncio.run(run())


# These observations inspect the actual owners and completed native client
# cleanup before final refusal/zero-call oracles; they grant no caller authority.
def _native_observation(
    runtime: BrainRuntime, journal: BrainJournal, files: SettingsFile
) -> tuple[object, ...]:
    return (
        id(runtime),
        id(runtime.journal),
        id(runtime.clock),
        id(files),
        journal.tip,
        files.generation,
        files.current_digest,
        files.record_hash,
        tuple(runtime._outbox),
        runtime.budget.view(P),
    )


def _portal_observation(value: PortalData) -> tuple[object, ...]:
    endpoint = value.path.lstat()
    return (
        _native_observation(value.runtime, value.journal, value.files),
        endpoint.st_dev,
        endpoint.st_ino,
        value.client._cleanup,
        value.client._busy,
        value.client._operation,
    )


@pytest.mark.parametrize(
    "target", ["__init__", "_check", "_stamp", "_signin", "_challenge", "_page", "read", "_read"]
)
def test_all_captured_instance_delegates_refuse_before_foreign_call_and_restore_native_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, target: str
) -> None:
    async def run() -> None:
        async with portal_case(tmp_path, monkeypatch) as value:
            healthy = await value.client.read(value.query())
            before = _portal_observation(value)
            original = getattr(value.projection, target)
            calls: list[str] = []

            def changed(*args: object) -> object:
                calls.append("FOREIGN_INSTANCE_DATA")
                return original(*args)

            failure = None
            with monkeypatch.context() as mutation:
                # Dictionary undo removes the new shadow; it cannot leave an
                # inherited bound method in the original instance namespace.
                mutation.setitem(vars(value.projection), target, changed)
                try:
                    await value.client.read(value.query())
                except core.PortalCoreRefusedError as error:
                    failure = error
                after = _portal_observation(value)
            restored = await value.client.read(value.query())
            final = _portal_observation(value)
            assert failure is not None
            assert calls == []
            assert target not in vars(value.projection)
            assert after == before == final
            assert restored == healthy

    asyncio.run(run())


def _changed_field(*_args: object) -> None:
    """No-closure code donor; its execution is itself the foreign-call oracle."""


@contextmanager
def _changed_field_code(name: str) -> Iterator[list[str]]:
    function: object = vars(projection_source)[name]
    assert type(function) is FunctionType
    original = function.__code__
    namespace = function.__globals__
    changed = _changed_field.__code__
    previous = sys.getprofile()
    calls: list[str] = []

    def observe(frame: FrameType, event: str, _arg: object) -> None:
        if event == "call" and frame.f_code is changed and frame.f_globals is namespace:
            calls.append("FOREIGN_FIELD_CODE_DATA")

    function.__code__ = changed
    sys.setprofile(observe)
    try:
        yield calls
    finally:
        sys.setprofile(previous)
        function.__code__ = original
    assert vars(projection_source)[name] is function
    assert function.__globals__ is namespace
    assert function.__code__ is original
    assert sys.getprofile() is previous


@pytest.mark.parametrize("field_name", ["_activation", "_account"])
def test_declared_field_code_changed_after_binding_refuses_before_call_and_restores_healthy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, field_name: str
) -> None:
    async def run() -> None:
        async with portal_case(tmp_path, monkeypatch) as value:
            healthy = await value.client.read(value.query())
            before = _portal_observation(value)
            failure = None
            with _changed_field_code(field_name) as calls:
                try:
                    await value.client.read(value.query())
                except core.PortalCoreRefusedError as error:
                    failure = error
                after = _portal_observation(value)
            restored = await value.client.read(value.query())
            final = _portal_observation(value)
            assert failure is not None
            assert calls == []
            assert after == before == final
            assert restored == healthy

    asyncio.run(run())


async def _read_new_bound_admin(
    path: Path, admin: BrainAdmin, query: PortalRead
) -> BrainPortalView:
    # Called within portal_case's explicit tester-role DATA context. This is the
    # original kernel/Server/Admin/Projection/client chain for the new binding.
    service = server.CoreServer(
        public_data.FakePublicHub(),
        public_data.health,
        path=path,
        socket_gid=os.getgid(),
        allowed_uids=server.CORE_PEER_UIDS,
    )
    service.bind_brain_admin(admin)
    await service.start()
    client = core.PortalCoreClient(path)
    try:
        return await client.read(query)
    finally:
        try:
            await client.close()
        finally:
            await service.close()


async def _preconstructor_field_control(
    root: Path, field_name: str
) -> tuple[object, list[str], tuple[object, ...], tuple[object, ...], BrainPortalView]:
    await asyncio.to_thread(root.mkdir, mode=0o700)
    with native.owners(root, accounts.model_base()) as (
        _base,
        _clock,
        journal,
        runtime,
        files,
        admin,
    ):
        account = native.enable_through_admin(admin, files)
        before = _native_observation(runtime, journal, files)
        projection = None
        failure = None
        with _changed_field_code(field_name) as calls:
            try:
                # The code changes before BOTH original construction and bind.
                projection = BrainPortalProjection(runtime, files)
                admin.bind_portal_projection(projection)
            except PrivateProjectionRefusedError as error:
                failure = error
            after = _native_observation(runtime, journal, files)
        if projection is None:
            projection = BrainPortalProjection(runtime, files)
        if admin._portal is None:
            admin.bind_portal_projection(projection)
        query = PortalRead(
            provider_id=P,
            account_id=account,
            expected_journal_tip=journal.tip,
            expected_settings_generation=files.generation,
        )
        restored = await _read_new_bound_admin(root / "core.sock", admin, query)
        return failure, calls, before, after, restored


@pytest.mark.parametrize("field_name", ["_activation", "_account"])
def test_declared_origin_rejects_code_changed_before_constructor_and_binding(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, field_name: str
) -> None:
    async def run() -> None:
        async with portal_case(tmp_path, monkeypatch) as value:
            healthy = await value.client.read(value.query())
            original_before = _portal_observation(value)
            failure, calls, before, after, new_healthy = await _preconstructor_field_control(
                tmp_path / "unbound", field_name
            )
            restored = await value.client.read(value.query())
            original_after = _portal_observation(value)
            assert failure is not None
            assert calls == []
            assert before == after
            assert new_healthy.active is not None
            assert new_healthy.accounts
            assert original_after == original_before
            assert restored == healthy

    asyncio.run(run())


@pytest.mark.parametrize("binding", ["PortalActivation", "PortalAccount"])
def test_declared_field_namespace_binding_refuses_before_foreign_call_and_restores_healthy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, binding: str
) -> None:
    async def run() -> None:
        async with portal_case(tmp_path, monkeypatch) as value:
            healthy = await value.client.read(value.query())
            before = _portal_observation(value)
            original = getattr(projection_source, binding)
            calls: list[str] = []

            def changed(*args: object, **kwargs: object) -> object:
                calls.append("FOREIGN_FIELD_NAMESPACE_DATA")
                return original(*args, **kwargs)

            failure = None
            with monkeypatch.context() as mutation:
                mutation.setattr(projection_source, binding, changed)
                try:
                    await value.client.read(value.query())
                except core.PortalCoreRefusedError as error:
                    failure = error
                after = _portal_observation(value)
            restored = await value.client.read(value.query())
            final = _portal_observation(value)
            assert failure is not None
            assert calls == []
            assert after == before == final
            assert restored == healthy

    asyncio.run(run())


def test_core_pins_its_subject_constants() -> None:
    assert ProviderId.CODEX_CLI.value == "codex_cli"
    assert type(server.CORE_PEER_UIDS) is frozenset
    assert set(server.CORE_PEER_UIDS) == {0, 1002, 1003}
