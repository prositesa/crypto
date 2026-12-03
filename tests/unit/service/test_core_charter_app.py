"""Actual APP/BrainService lifetime with public unit IPC DATA, never native authority."""

from __future__ import annotations

import asyncio
import hashlib
import io
import os
from contextlib import AsyncExitStack, ExitStack
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain.pack_builders import call_request, evidence_pack
from tests.unit.brain.short_paths import tmp_path as tmp_path  # noqa: PLC0414 -- Actual private short Unix-socket fixture.
from tests.unit.config.support import bootstrap_text
from tests.unit.marketdata.hubrig import make_hub
from tests.unit.service.test_app import FakeVault
from trader.agent.brain.journal import BrainJournal, JournalBrokenError
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainJob, BrainRuntime, RuntimeRefusedError
from trader.config import parse_bootstrap
from trader.config.secret_scan import brain_output_has_secret, looks_like_prompt_secret
from trader.config.settings import build_settings
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service import app
from trader.sys.service.brain import BrainService
from trader.sys.service.brain_admin import BrainAdmin, SettingsFile, snapshot
from trader.sys.service.brain_packs import PackStore
from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
from trader.sys.service.server import BRAIN_PARENT_MODE, BrainServer
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_records import RecordKind
from trader_domain.brain_wire import BrainCallRequest
from trader_domain.charter import CharterDigest
from trader_domain.clock import NS_PER_MS

if TYPE_CHECKING:
    from pathlib import Path

    from trader.agent.brain.runtime import CharterDigestReader
    from trader.config.settings import Settings
    from trader.sys.service.brain import BrainLog
    from trader_domain.clock import Clock


WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
UNIT_DIGEST = hashlib.sha256(b"public synthetic charter IPC DATA").hexdigest()


class CorePort:
    """Unused typed Core port: this control concerns the actual BrainService branch."""

    async def start(self) -> None:
        raise AssertionError("_start_brain must not start the already-owned Core")

    async def close(self) -> None:
        raise AssertionError("_start_brain must not close the already-owned Core")


def settings_for(directory: Path) -> Settings:
    paths = {}
    for name in ("data_dir", "backups_dir", "logs_dir", "run_dir"):
        path = directory / name
        path.mkdir(mode=0o700)
        paths[name] = str(path)
    return build_settings(parse_bootstrap(bootstrap_text(paths=paths)))


@pytest.mark.parametrize("with_bootstrap", [True, False])
def test_actual_app_binds_its_reader_before_service_start_and_reads_only_for_a_job(  # noqa: PLR0915 -- One actual APP lifetime proves binding, lazy admission and original cleanup together.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, with_bootstrap: bool
) -> None:
    async def run() -> None:  # noqa: PLR0915 -- All acquired real resources retire in the same finally/APP stack.
        hub = make_hub()
        settings = settings_for(tmp_path)
        store = ExecutionStoreRuntime(hub.clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        bootstrap = ProductionExecutionBootstrap(settings, store)
        log = app.JsonLog(io.StringIO())
        events: list[str] = []
        reads: list[int] = []
        built: list[BrainService] = []
        journal_dir, files_dir, packs_dir, endpoint = (
            tmp_path / "journal",
            tmp_path / "settings",
            tmp_path / "packs",
            tmp_path / "endpoint",
        )
        for path in (journal_dir, files_dir, packs_dir):
            path.mkdir(mode=0o700)
        endpoint.mkdir(mode=BRAIN_PARENT_MODE)
        endpoint.chmod(BRAIN_PARENT_MODE)

        def factory(settings: Settings, clock: Clock, log: BrainLog) -> BrainService:
            assert settings is given_settings
            assert clock is hub.clock
            assert log is given_log
            policy, models = snapshot(settings)
            with ExitStack() as allocated:
                journal = BrainJournal.open(journal_dir, clock, state_digest=provider_state_digest)
                allocated.callback(journal.close)
                packs = PackStore(packs_dir)
                allocated.callback(packs.close)
                files = SettingsFile(files_dir, journal, settings)
                allocated.callback(files.close)
                runtime = BrainRuntime(
                    journal,
                    clock,
                    policy,
                    {},
                    models,
                    prompt_guard=looks_like_prompt_secret,
                    output_guard=brain_output_has_secret,
                    charter_hash=None,
                )
                service = BrainService(
                    runtime,
                    BrainServer(runtime, path=endpoint / "brain.sock", socket_gid=os.getegid()),
                    journal,
                    log,
                    packs=packs,
                    admin=BrainAdmin(settings, runtime, files),
                    settings_file=files,
                )
                built.append(service)
                allocated.pop_all()  # The actual BrainService now owns all three file lifetimes.
                return service

        given_settings, given_log = settings, log
        bind, start, close = (
            BrainService.bind_charter_reader,
            BrainService.start,
            BrainService.close,
        )

        def bind_reader(service: BrainService, reader: CharterDigestReader) -> None:
            assert reader is bootstrap.reads
            assert events == []
            events.append("bind")
            bind(service, reader)

        async def start_service(service: BrainService) -> None:
            assert events == (["bind"] if with_bootstrap else [])
            assert reads == []
            events.append("start")
            await start(service)
            assert reads == []
            events.append("started")

        async def close_service(service: BrainService) -> None:
            events.append("close")
            await close(service)

        async def public_unit_digest(*, deadline_ns: int) -> CharterDigest:
            # Synthetic IPC DATA only. Do not open the actual protected profile/SafeBox channel.
            assert events == ["bind", "start", "started"]
            reads.append(deadline_ns)
            events.append("read")
            return CharterDigest(1, UNIT_DIGEST)

        monkeypatch.setattr(BrainService, "bind_charter_reader", bind_reader)
        monkeypatch.setattr(BrainService, "start", start_service)
        monkeypatch.setattr(BrainService, "close", close_service)
        monkeypatch.setattr(bootstrap.reads, "charter_digest", public_unit_digest)
        ports = app.ServicePorts(
            hub.clock,
            store,
            bootstrap,
            FakeVault([], "KEY_MISSING"),
            os.getegid(),
            log,
            brain_factory=factory,
            bootstrap=bootstrap if with_bootstrap else None,
        )
        try:
            async with AsyncExitStack() as owned:
                # Exercise the real APP composition and its exact-type branch.
                service = await app._start_brain(
                    settings,
                    ports,
                    owned,
                    hub.hub,
                    hub.parts.clock_service.exchange_time,
                    CorePort(),
                )
                assert service is not None
                assert built == [service]
                assert events == (["bind"] if with_bootstrap else []) + ["start", "started"]
                assert reads == []
                assert service.pack_builder is not None
                assert service.runtime.forecast_routes() == ()
                pack = evidence_pack()
                packs = service._packs  # The actual constructor-owned PackStore.
                assert packs is not None
                stored = packs.put(pack)
                assert packs.get(stored.content_sha256) == pack
                request = BrainCallRequest.model_validate(
                    {
                        **call_request(pack).model_dump(mode="python"),
                        "deadline_utc_ns": hub.clock.now_utc_ns() + WAIT_NS,
                    },
                    strict=True,
                )
                original_deadline = hub.clock.monotonic_ns() + WAIT_NS
                future = service.runtime.submit(
                    BrainJob(ProviderId.CLAUDE_CLI, request, None, None, 0, 0, pack, None)
                )
                with pytest.raises(RuntimeRefusedError, match=r"^RUNNER_CONTEXT_UNAVAILABLE$"):
                    await asyncio.wait_for(future, timeout=WAIT_S)
                assert reads == ([original_deadline] if with_bootstrap else [])
                if not with_bootstrap:
                    with pytest.raises(RuntimeRefusedError, match=r"^CHARTER_OWNER_UNAVAILABLE$"):
                        service.runtime._charter_value(None)  # The actual missing-owner refusal.
                assert all(
                    entry.record.kind
                    not in {RecordKind.AI_DISPATCH, RecordKind.AI_INVOCATION, RecordKind.AI_CALL}
                    for entry in service.runtime.journal.replay()
                )
                before_close = service.runtime.journal.replay()
            expected = (["bind"] if with_bootstrap else []) + ["start", "started"]
            expected += ["read"] if with_bootstrap else []
            assert events == [*expected, "close"]
            assert not service.runtime.available
            assert service.server.closing
            assert not (endpoint / "brain.sock").exists()
            with pytest.raises(JournalBrokenError):
                service.runtime.journal.replay()
            # Reacquire the actual file/lock owners after APP's sole close callback.
            with BrainJournal.open(
                journal_dir, hub.clock, state_digest=provider_state_digest
            ) as recovered:
                assert recovered.replay() == before_close
                with PackStore(packs_dir) as recovered_packs:
                    assert recovered_packs.get(stored.content_sha256) == pack
                with ExitStack() as files_owned:
                    recovered_files = SettingsFile(files_dir, recovered, settings)
                    files_owned.callback(recovered_files.close)
                    recovered_files.check()
        finally:
            try:
                await bootstrap.reap()
            finally:
                store.close()
        assert bootstrap.workers_retired

    asyncio.run(run())
