"""Original Root retirement over native Core/Safety/fence, not HUMAN/PAPER proof.

The market fixture owns no financial facts. Vault custody is an actual NativeVault
over a fresh empty pipe descriptor; state() and credential readers are never used.
The applicable metadata barriers are real. The unchanged optional execution
branch retains its existing separate native retirement controls.
"""

from __future__ import annotations

import asyncio
import errno
import io
import os
import sys
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from threading import Event
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service.test_admin_composition import native_admin_settings
from tests.unit.service.test_app import FakeWiring
from tests.unit.service.test_server import FakePublicHub, health
from trader.store import core_database_settings
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service import admin_composition as composition
from trader.sys.service import app
from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
from trader.sys.service.promotion_revocation import PromotionDrainHeldError
from trader.sys.service.promotion_runtime import PromotionReadAllocation, PromotionServiceOwner
from trader.sys.service.retained_job import RetainedJob
from trader.sys.service.safety_runtime import SafetyRuntime
from trader_domain.clock import SystemClock

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Awaitable, Callable
    from pathlib import Path

    from trader.store.connection import WriterConnection
    from trader.sys.service.server import CoreServer

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="original Core and native Safety")
WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
DEVICE = "a" * 64


async def bounded(operation: Awaitable[None]) -> None:
    async with asyncio.timeout(WAIT_S):
        await operation


def contains(error: BaseException, expected: BaseException) -> bool:
    return error is expected or (
        isinstance(error, BaseExceptionGroup)
        and any(contains(child, expected) for child in error.exceptions)
    )


def occurrences(error: BaseException, expected: BaseException) -> int:
    if error is expected:
        return 1
    if isinstance(error, BaseExceptionGroup):
        return sum(occurrences(child, expected) for child in error.exceptions)
    return 0


def job_reaped[T](job: RetainedJob[T]) -> bool:
    """Fresh observation of the same original native job after an await."""
    return job.physical_reaped


@dataclass
class Faults:
    safety: RuntimeError | None = None
    store: RuntimeError | None = None


@dataclass
class FullEffect:
    rig: Rig
    entered: asyncio.Event = field(default_factory=asyncio.Event)
    cancelled: asyncio.Event = field(default_factory=asyncio.Event)
    full_done: asyncio.Event = field(default_factory=asyncio.Event)
    release_full: Event = field(default_factory=Event)
    release_cleanup: asyncio.Event = field(default_factory=asyncio.Event)
    failure: RuntimeError = field(default_factory=lambda: RuntimeError("declared effect cleanup"))
    sequence: int | None = None
    task: asyncio.Task[None] | None = None

    def release(self) -> None:
        self.release_full.set()
        self.release_cleanup.set()

    async def run(self) -> None:
        loop, owner = asyncio.get_running_loop(), self.rig.store.core_writer

        def full(writer: WriterConnection) -> None:
            assert owner.audit_connection_is_owned(writer)
            with writer.transaction():
                row = AuditLog(writer, self.rig.store.clock).append_pending(
                    "PROMOTION_RETIREMENT_CONTROL",
                    {"source": "original-full-control"},
                    AuditContext("SYSTEM", "test.promotion.retirement"),
                )
                self.sequence = row.sequence
                loop.call_soon_threadsafe(self.entered.set)
                if not self.release_full.wait(WAIT_S):
                    raise TimeoutError("test must release the original Writer FULL")

        lease = self.rig.promotion.revocations.admit(DEVICE, custody_revision=1)
        native = asyncio.create_task(owner.run(full))
        try:
            try:
                await asyncio.shield(native)
            except asyncio.CancelledError:
                self.cancelled.set()
                await asyncio.shield(native)
        finally:
            # Physical original work settles before this effect leaves the fence.
            try:
                if not native.done():
                    await asyncio.shield(native)
                native.result()
                self.full_done.set()
                await self.release_cleanup.wait()
                raise self.failure from None
            finally:
                lease.close()


@dataclass
class Rig:
    store: ExecutionStoreRuntime
    bootstrap: ProductionExecutionBootstrap
    factory: composition.AdminServerFactory
    server: CoreServer
    lifetime: composition._AdminLifetime
    safety: SafetyRuntime
    promotion: PromotionServiceOwner
    resources: app._ResourceClose
    vault: app.NativeVault
    descriptor: int
    events: list[str]
    faults: Faults = field(default_factory=Faults)
    effects: list[FullEffect] = field(default_factory=list)
    job_releases: list[Event] = field(default_factory=list)

    def start_effect(self) -> FullEffect:
        effect = FullEffect(self)
        effect.task = asyncio.create_task(effect.run())
        self.effects.append(effect)
        return effect

    def closed(self) -> bool:
        return self.store._closed

    def safety_closed(self) -> bool:
        return self.safety._closed

    def root_closed(self) -> bool:
        return self.resources.closed

    def retired_error(self) -> BaseException:
        task = self.lifetime._retirement
        assert task is not None
        assert task.done()
        assert not task.cancelled()
        error = task.exception()
        assert error is not None
        return error


def observe_store_close(
    rig: Rig,
    original: Callable[[ExecutionStoreRuntime], None],
    owner: ExecutionStoreRuntime,
) -> None:
    if owner is rig.store:
        rig.events.append("store")
    original(owner)
    if owner is rig.store and rig.faults.store is not None:
        raise rig.faults.store


def watch_originals(rig: Rig, patch: pytest.MonkeyPatch) -> None:
    safety_close, store_close = SafetyRuntime.close, ExecutionStoreRuntime.close
    vault_close = app.NativeVault.close
    quiesce, reap = (
        ProductionExecutionBootstrap.quiesce_reconciliation,
        ProductionExecutionBootstrap.reap,
    )

    def close_safety(owner: SafetyRuntime) -> None:
        if owner is rig.safety:
            rig.events.append("safety")
            if rig.faults.safety is not None:
                raise rig.faults.safety
        safety_close(owner)

    def close_store(owner: ExecutionStoreRuntime) -> None:
        observe_store_close(rig, store_close, owner)

    def close_vault(owner: app.NativeVault) -> None:
        if owner is rig.vault:
            rig.events.append("vault")
        vault_close(owner)

    async def quiesce_original(owner: ProductionExecutionBootstrap) -> None:
        if owner is rig.bootstrap:
            rig.events.append("reconciliation")
            assert all(job_reaped(job) for job in rig.lifetime._jobs)
        await quiesce(owner)

    async def reap_original(owner: ProductionExecutionBootstrap) -> None:
        if owner is rig.bootstrap:
            rig.events.append("bootstrap.begin")
        await reap(owner)
        if owner is rig.bootstrap:
            rig.events.append("bootstrap.end")

    patch.setattr(SafetyRuntime, "close", close_safety)
    patch.setattr(ExecutionStoreRuntime, "close", close_store)
    patch.setattr(app.NativeVault, "close", close_vault)
    patch.setattr(ProductionExecutionBootstrap, "quiesce_reconciliation", quiesce_original)
    patch.setattr(ProductionExecutionBootstrap, "reap", reap_original)


async def cleanup(rig: Rig) -> None:
    for effect in rig.effects:
        effect.release()
    for release in rig.job_releases:
        release.set()
    tasks = [effect.task for effect in rig.effects if effect.task is not None]
    await asyncio.gather(*tasks, return_exceptions=True)
    # These collectors retain the intentional errors. They must finish before
    # this test's unconditional disposal, including when the pre-fix assertion fails.
    await asyncio.gather(rig.server.close(), rig.factory.reap(), return_exceptions=True)
    if rig.resources._task is not None:
        await asyncio.gather(rig.resources._task, return_exceptions=True)
    assert rig.promotion.revocations.physically_retired
    assert all(job_reaped(job) for job in rig.lifetime._jobs)
    rig.faults.safety = rig.faults.store = None
    if not rig.safety_closed():
        await asyncio.to_thread(rig.safety.close)
    await rig.bootstrap.quiesce_reconciliation()
    await rig.bootstrap.reap()
    await rig.resources.market.aclose()
    await asyncio.to_thread(rig.store.close)
    rig.vault.close()
    rig.resources._release_supervision()


@asynccontextmanager
async def original_service(directory: Path, patch: pytest.MonkeyPatch) -> AsyncIterator[Rig]:
    settings = native_admin_settings(directory)
    store = ExecutionStoreRuntime(SystemClock(), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    store.open_writer(
        core_database_settings(settings.bootstrap.data_path()), wait_for_dead_holder=True
    )
    emergency = directory / "native-emergency"
    emergency.mkdir(mode=0o700)
    patch.setattr(composition, "EMERGENCY_DIRECTORY", emergency)
    descriptor, empty_writer = os.pipe()
    os.close(empty_writer)
    log = app.JsonLog(io.StringIO())
    vault = app.NativeVault(store.clock, app.KeyDescriptor(descriptor), log)
    rig: Rig | None = None
    factory: composition.AdminServerFactory | None = None
    server: CoreServer | None = None
    bootstrap = ProductionExecutionBootstrap(settings, store)
    try:
        SafetyRuntime.provision_fresh(settings, store, emergency).close()
        factory = composition.AdminServerFactory(
            store,
            settings=settings,
            bootstrap=bootstrap,
            promotion=PromotionReadAllocation(
                max_definition_bytes=1,
                max_audit_rows=1,
                max_origin_records=0,
                max_origin_bytes=1,
            ),
        )
        factory.bind_lifetime(asyncio.Event())
        server = factory(
            FakePublicHub(),
            health,
            path=directory / "core.sock",
            socket_gid=os.getgid(),
            allowed_uids=frozenset({0, 1002, 1003}),
        )
        lifetime = factory._lifetime
        assert lifetime is not None
        await asyncio.shield(lifetime._startup)
        safety, promotion = lifetime._safety_owner, lifetime.promotion
        assert safety is not None
        assert promotion is not None
        events: list[str] = []
        ports = app.ServicePorts(
            clock=store.clock,
            store=store,
            wiring=FakeWiring(events),
            vault=vault,
            socket_gid=os.getgid(),
            log=log,
            server_factory=factory,
            bootstrap=bootstrap,
        )
        resources = app._ResourceClose(ports)
        resources.startup = lifetime._startup
        rig = Rig(
            store,
            bootstrap,
            factory,
            server,
            lifetime,
            safety,
            promotion,
            resources,
            vault,
            descriptor,
            events,
        )

        async def retire_market() -> None:
            assert bootstrap.disposal_ready
            events.append("market")

        resources.market.push_async_callback(retire_market)
        watch_originals(rig, patch)
        yield rig
    finally:
        if rig is not None:
            await cleanup(rig)
        else:
            if server is not None:
                await server.close()
            if factory is not None:
                await factory.reap()
            await bootstrap.reap()
            store.close()
            vault.close()


async def held_close(rig: Rig, effect: FullEffect) -> None:
    await effect.entered.wait()
    observer = asyncio.create_task(rig.resources.close())
    await effect.cancelled.wait()
    observer.cancel()
    with pytest.raises(asyncio.CancelledError):
        await observer
    assert not rig.closed()
    assert not rig.root_closed()
    assert not rig.safety_closed()
    assert rig.events == []
    assert not rig.promotion.revocations.physically_retired
    effect.release_full.set()
    await effect.full_done.wait()
    assert not rig.closed()
    assert not rig.safety_closed()
    assert rig.events == []
    sequence = effect.sequence
    assert sequence is not None
    payload = await rig.store.core_writer.run(
        lambda writer: AuditLog(writer, rig.store.clock).payload(sequence)
    )
    assert payload == {"source": "original-full-control"}


def assert_disposal(rig: Rig) -> None:
    assert rig.events == [
        "safety",
        "reconciliation",
        "bootstrap.begin",
        "reconciliation",
        "bootstrap.end",
        "market",
        "store",
        "vault",
    ]
    assert rig.closed()
    assert rig.safety_closed()
    assert rig.bootstrap.workers_retired
    assert rig.bootstrap.disposal_ready
    assert all(job_reaped(job) for job in rig.lifetime._jobs)
    with pytest.raises(OSError, match=rf"\[Errno {errno.EBADF}\]") as descriptor:
        os.fstat(rig.descriptor)
    assert descriptor.value.errno == errno.EBADF


@pytest.mark.parametrize("store_failure", [False, True])
def test_terminal_promotion_error_retires_every_applicable_root_barrier(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, store_failure: bool
) -> None:
    async def case() -> None:
        async with original_service(tmp_path, monkeypatch) as rig:
            effect = rig.start_effect()
            await held_close(rig, effect)
            later = RuntimeError("declared post-close Store failure")
            rig.faults.store = later if store_failure else None
            effect.release_cleanup.set()
            with pytest.raises((PromotionDrainHeldError, BaseExceptionGroup)) as root:
                await rig.resources.close()
            terminal = rig.retired_error()
            assert isinstance(terminal, PromotionDrainHeldError)
            assert terminal.__cause__ is effect.failure
            assert rig.factory.retired_promotion_failure(terminal)
            assert rig.promotion.revocations.physically_retired
            assert rig.promotion.revocations.debt
            assert occurrences(root.value, terminal) == 1
            if store_failure:
                assert occurrences(root.value, later) == 1
                assert not rig.root_closed()
            else:
                assert root.value is terminal
                assert rig.root_closed()
            assert_disposal(rig)

    asyncio.run(bounded(case()))


def test_original_safety_close_failure_still_blocks_later_root_disposal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def case() -> None:
        async with original_service(tmp_path, monkeypatch) as rig:
            effect = rig.start_effect()
            await held_close(rig, effect)
            safety_failure = RuntimeError("declared original Safety close failure")
            rig.faults.safety = safety_failure
            effect.release_cleanup.set()
            with pytest.raises(BaseExceptionGroup) as root:
                await rig.resources.close()
            assert contains(root.value, safety_failure)
            assert not rig.factory.retired_promotion_failure(root.value)
            assert not rig.closed()
            assert not rig.safety_closed()
            assert not rig.root_closed()
            assert rig.events == ["safety"]
            assert rig.promotion.revocations.physically_retired
            assert rig.promotion.revocations.debt
            assert rig.vault._descriptor.value == rig.descriptor
            os.fstat(rig.descriptor)

    asyncio.run(bounded(case()))


def test_terminal_fence_error_does_not_skip_an_actual_unreaped_native_job(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def case() -> None:
        async with original_service(tmp_path, monkeypatch) as rig:
            entered, release = asyncio.Event(), Event()
            loop = asyncio.get_running_loop()

            def native_job() -> None:
                loop.call_soon_threadsafe(entered.set)
                if not release.wait(WAIT_S):
                    raise TimeoutError("test must release the actual native job")

            job = RetainedJob[object](rig.store.clock, wait_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
            rig.job_releases.append(release)
            rig.lifetime._jobs.append(job)
            job.start(native_job, deadline_ns=rig.store.clock.monotonic_ns() + WAIT_NS)
            await entered.wait()
            effect = rig.start_effect()
            await held_close(rig, effect)
            effect.release_cleanup.set()
            close_task = rig.promotion._close_task
            assert close_task is not None
            with pytest.raises(PromotionDrainHeldError) as terminal:
                await asyncio.shield(close_task)
            assert rig.promotion.terminal_retirement_error(terminal.value)
            assert not job_reaped(job)
            assert not rig.factory.retired_promotion_failure(terminal.value)
            assert not rig.closed()
            assert not rig.root_closed()
            assert "reconciliation" not in rig.events
            release.set()
            with pytest.raises(PromotionDrainHeldError) as root:
                await rig.resources.close()
            assert root.value is terminal.value
            assert job_reaped(job)
            assert rig.factory.retired_promotion_failure(root.value)
            assert_disposal(rig)

    asyncio.run(bounded(case()))
