"""Actual Linux Core lifetime: one writer, native vault STATE and public MarketHub.

Owner: Linux port L8. The guarded entry imports this composition after hardening.
The real execution Store owns migrations, the single writer and audit startup.
Observed schema metadata does not complete preflight or grant trading authority.
Authenticated settings-row composition remains separate from this bootstrap.
"""

import asyncio
import grp
import json
import os
import signal
import stat
import sys
from collections.abc import Callable, Sequence
from contextlib import AsyncExitStack, closing, suppress
from dataclasses import dataclass, field
from pathlib import Path
from threading import Lock
from types import TracebackType
from typing import TYPE_CHECKING, Final, Literal, Protocol, Self, TextIO

from trader.adapters.base.transport import PatternScrubber
from trader.admin.ctl.market_wiring import MarketWiring
from trader.agent.brain.health import BrainJournalHealth
from trader.config.errors import ConfigError
from trader.config.keys import (
    AI_AAL_RECOVER_HOLD_S,
    AI_HEALTH_EVIDENCE_MAX_AGE_S,
    EXEC_INTAKE_AI_MAX_PER_MIN,
    EXEC_REPORT_WAIT_MS,
    PHASE_5_JOURNAL_KEYS,
    RUNTIME_DB_BUSY_TIMEOUT_MS,
    RUNTIME_DB_WAL_AUTOCHECKPOINT_PAGES,
    RUNTIME_HEARTBEAT_INTERVAL_S,
)
from trader.config.settings import Settings, load_settings
from trader.store import (
    DatabaseSettings,
    SqliteGradeRecord,
    core_database_settings,
    market_database_settings,
)
from trader.store.errors import StoreError
from trader.store.migrate import MigrationError, SchemaFact
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.control.emergency_mode import FLAG as EMERGENCY_FLAG
from trader.sys.power.boot import read_boot_id
from trader.sys.power.power_start import PowerClock, StartStamps
from trader.sys.power.runtime import PowerRecords
from trader.sys.service.admin_composition import AdminServerFactory, SafetyLifetimeRevokedError
from trader.sys.service.brain import BrainFactory, BrainService, bind_market, production_brain
from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
from trader.sys.service.oms_runtime import AsyncOmsRuntime, ExecutionFactory
from trader.sys.service.runtime_inputs import (
    RuntimeInputsPendingError,
    RuntimeInputsUnavailableError,
)
from trader.sys.service.server import CoreServer, PublicMarketHub, ToolServer
from trader.sys.service.tool_intake import ToolIntake
from trader_domain.ai_health import AiHealthPort, UnknownAiHealth
from trader_domain.clock import NS_PER_S, Clock, SystemClock
from trader_domain.clock_service import OwnedExchangeTime
from trader_domain.health_wire import CoreHealth

if TYPE_CHECKING:
    from trader.admin.vault.production import ProductionVault

EXIT_OK: Final = 0
EXIT_TEMPORARY: Final = 75
EXIT_CONFIG: Final = 78
_FD_MAX: Final = 2**31 - 1
_OPTION_WORDS: Final = 2
_PROVISION_WORDS: Final = 3
HEARTBEAT_NAME: Final = "core.alive"
_FILE_MODE: Final = 0o600
_DIRECTORY_FLAGS: Final = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
_TEMP_FLAGS: Final = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC


class StorePort(Protocol):
    """The real Store lifetime; tests may supply an explicit isolated port."""

    def open_writer(self, settings: DatabaseSettings, *, wait_for_dead_holder: bool) -> object: ...
    def open_market_schema(
        self, settings: DatabaseSettings, *, wait_for_dead_holder: bool
    ) -> object: ...

    def grade(self) -> SqliteGradeRecord: ...
    def close(self) -> None: ...


class VaultAssessment(Protocol):
    def state(self) -> str: ...
    def close(self) -> None: ...


class ServerPort(Protocol):
    async def start(self) -> None: ...
    async def close(self) -> None: ...


class ProtectionHeartbeat(Protocol):
    """P5 E16 heartbeat facts of the composed account; None is unknown (never invented)."""

    def non_flat(self) -> bool | None: ...
    def last_protect_verified_ns(self) -> int | None: ...


class ServerFactory(Protocol):
    def __call__(
        self,
        hub: PublicMarketHub,
        health: Callable[[], CoreHealth],
        *,
        path: Path,
        socket_gid: int,
        allowed_uids: frozenset[int],
    ) -> ServerPort: ...


class JsonLog:
    """Closed metadata fields through the existing transport pattern scrubber."""

    def __init__(self, stream: TextIO) -> None:
        self._stream = stream
        self._scrubber = PatternScrubber()
        self._mask: Callable[[str], str] | None = None

    def bind_masker(self, mask: Callable[[str], str] | None) -> None:
        """Use the actual native custody mask without copying its registered material."""
        self._mask = mask

    def emit(self, event: str, **fields: str | int | None) -> None:
        record: dict[str, str | int | None] = {}
        for name, value in {"event": event, **fields}.items():
            if isinstance(value, str):
                masked = value if self._mask is None else self._mask(value)
                record[name] = self._scrubber.scrub(masked)
            else:
                record[name] = value
        line = json.dumps(record, ensure_ascii=True, separators=(",", ":"))
        self._stream.write(line + "\n")
        self._stream.flush()


@dataclass(slots=True, repr=False)
class KeyDescriptor:
    """Descriptor metadata only; custody transfers exactly once to the native intake."""

    value: int | None

    def take(self) -> int | None:
        result, self.value = self.value, None
        return result

    def close(self) -> None:
        descriptor = self.take()
        if descriptor is not None:
            with suppress(OSError):
                os.close(descriptor)


class NativeVault:
    """Lazy native composition after Store preflight; no secret/key in repr or output."""

    def __init__(self, clock: Clock, descriptor: KeyDescriptor, log: JsonLog) -> None:
        self._clock = clock
        self._log = log
        self._descriptor = descriptor
        self._production: ProductionVault | None = None

    def state(self) -> str:
        from trader.admin.vault.filevault import assess  # noqa: PLC0415 -- Guarded lazy custody.
        from trader.admin.vault.production import production_vault  # noqa: PLC0415

        if self._production is None:
            self._production = production_vault(self._clock, key_fd=self._descriptor.take())
            self._log.bind_masker(self._production.masker.mask)
        owner = self._production
        return assess(
            owner.directory,
            owner.file_keys,
            expected_uid=owner.expected_uid,
            namespace=owner.namespace,
        ).state.value

    def close(self) -> None:
        self._descriptor.close()
        self._production = None
        self._log.bind_masker(None)

    def __repr__(self) -> str:
        return "<NativeVault>"


@dataclass(frozen=True, slots=True, repr=False)
class ServicePorts:
    clock: Clock
    store: StorePort
    wiring: MarketWiring
    vault: VaultAssessment
    socket_gid: int
    log: JsonLog
    server_factory: ServerFactory = CoreServer
    brain_factory: BrainFactory | None = None
    # No exchange account is composed in this L8 service yet: both heartbeat facts are unknown.
    protection: ProtectionHeartbeat | None = None
    execution: ExecutionFactory | None = None
    bootstrap: ProductionExecutionBootstrap | None = None
    power_clock: PowerClock | None = None


def _journal_timeout_ms(settings: Settings) -> int:
    keys = tuple(key for key in PHASE_5_JOURNAL_KEYS if key.name == "exec.journal.db_timeout_ms")
    if len(keys) != 1:
        raise ValueError("execution journal key registration refused")
    value = settings.get(keys[0])
    if type(value) is not int or value <= 0:
        raise ValueError("execution journal wait configuration refused")
    return value


def production_ports(settings: Settings, descriptor: KeyDescriptor, log: JsonLog) -> ServicePorts:
    """Bind actual native owners; no injected policy, fake engine or readiness flag."""
    timeout_ms = _journal_timeout_ms(settings)
    clock = SystemClock()
    store = ExecutionStoreRuntime(clock, journal_timeout_ms=timeout_ms)
    bootstrap = ProductionExecutionBootstrap(settings, store)
    return ServicePorts(
        clock=clock,
        store=store,
        wiring=bootstrap,
        vault=NativeVault(clock, descriptor, log),
        socket_gid=grp.getgrnam("coresock").gr_gid,
        log=log,
        server_factory=AdminServerFactory(store, settings=settings, bootstrap=bootstrap),
        execution=bootstrap.factory,
        protection=bootstrap,
        bootstrap=bootstrap,
        brain_factory=production_brain,
        power_clock=PowerClock(utc_ns=clock.now_utc_ns, mono_ns=clock.boottime_ns),
    )


class Heartbeat:
    """One held owned directory; atomic no-follow replacements of a regular owned record."""

    def __init__(self, directory: Path) -> None:
        if directory.resolve(strict=True) != directory:
            raise ValueError("heartbeat directory must be canonical")
        fd = os.open(directory, _DIRECTORY_FLAGS)
        try:
            info = os.fstat(fd)
            self._check_directory(info)
        except BaseException:
            os.close(fd)
            raise
        self._fd: int | None = fd
        self._directory = directory
        self._identity = (info.st_dev, info.st_ino)
        self._sequence = 0
        self._previous: tuple[int, int] | None = None

    @staticmethod
    def _check_directory(info: os.stat_result) -> None:
        if info.st_uid != os.geteuid() or not stat.S_ISDIR(info.st_mode) or info.st_mode & 0o022:
            raise ValueError("heartbeat directory must be owned and not foreign-writable")

    def _parent(self) -> int:
        if self._fd is None:
            raise ValueError("heartbeat is closed")
        info = self._directory.lstat()
        self._check_directory(info)
        held = os.fstat(self._fd)
        if (held.st_dev, held.st_ino) != self._identity:
            raise ValueError("heartbeat directory descriptor identity changed")
        if (info.st_dev, info.st_ino) != self._identity or self._directory.resolve(
            strict=True
        ) != self._directory:
            raise ValueError("heartbeat directory identity changed")
        return self._fd

    def _target(self, fd: int) -> None:
        try:
            info = os.stat(HEARTBEAT_NAME, dir_fd=fd, follow_symlinks=False)
        except FileNotFoundError:
            if self._previous is not None:
                raise ValueError("heartbeat record disappeared") from None
            return
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.geteuid()
            or stat.S_IMODE(info.st_mode) != _FILE_MODE
            or info.st_nlink != 1
        ):
            raise ValueError("heartbeat record is not an owned private regular file")
        if self._previous is not None and (info.st_dev, info.st_ino) != self._previous:
            raise ValueError("heartbeat record identity changed")

    def write(self, health: CoreHealth) -> None:
        fd = self._parent()
        self._target(fd)
        self._sequence += 1
        name = f".core.alive.{os.getpid()}.{self._sequence}"
        opened = os.open(name, _TEMP_FLAGS, _FILE_MODE, dir_fd=fd)
        identity: os.stat_result | None = None
        try:
            identity = os.fstat(opened)
            os.fchmod(opened, _FILE_MODE)
            payload = (health.model_dump_json() + "\n").encode("utf-8")
            offset = 0
            while offset < len(payload):
                written = os.write(opened, payload[offset:])
                if written <= 0:
                    raise OSError("heartbeat write refused")
                offset += written
            os.fsync(opened)
            self._parent()
            self._target(fd)
            os.replace(name, HEARTBEAT_NAME, src_dir_fd=fd, dst_dir_fd=fd)
            self._previous = (identity.st_dev, identity.st_ino)
            os.fsync(fd)
        finally:
            os.close(opened)
            try:
                left = os.stat(name, dir_fd=fd, follow_symlinks=False)
            except FileNotFoundError:
                pass
            else:
                if identity is not None and (left.st_dev, left.st_ino) == (
                    identity.st_dev,
                    identity.st_ino,
                ):
                    os.unlink(name, dir_fd=fd)

    def close(self) -> None:
        fd, self._fd = self._fd, None
        if fd is not None:
            os.close(fd)


@dataclass(slots=True)
class HealthState:
    ports: ServicePorts
    service_state: Literal["STARTING", "RUNNING", "STOPPING"] = "STARTING"

    def _protection(self) -> tuple[bool | None, int | None]:
        """The E16 heartbeat facts; an absent or failing source is unknown, never a guess."""
        source = self.ports.protection
        if source is None:
            return None, None
        try:
            raw_flat: object = source.non_flat()
            raw_verified: object = source.last_protect_verified_ns()
        except Exception:  # noqa: BLE001 - a failing read is reported as unknown
            return None, None
        flat_state = raw_flat if type(raw_flat) is bool else None
        verified = raw_verified if type(raw_verified) is int and raw_verified >= 0 else None
        return flat_state, verified

    def read(self) -> CoreHealth:
        non_flat, verified = self._protection()
        return CoreHealth(
            ts_utc_ns=self.ports.clock.now_utc_ns(),
            ts_mono_ns=self.ports.clock.monotonic_ns(),
            service_state=self.service_state,
            # The native default never waits on Writer/key I/O from this loop.
            # No fresh nonblocking observation means UNKNOWN, not old health.
            store_state=(
                "UNKNOWN"
                if self.ports.bootstrap is not None
                else self.ports.store.grade().grade.value
            ),
            vault_state=(
                "UNKNOWN" if self.ports.bootstrap is not None else self.ports.vault.state()
            ),
            preflight_state="UNVERIFIED",
            non_flat=non_flat,
            last_protect_verified_ns=verified,
        )


def _signals(stop: asyncio.Event, *, enabled: bool) -> tuple[signal.Signals, ...]:
    if not enabled:
        return ()
    loop = asyncio.get_running_loop()
    installed: list[signal.Signals] = []
    try:
        for signum in (signal.SIGTERM, signal.SIGINT):
            loop.add_signal_handler(signum, stop.set)
            installed.append(signum)
    except BaseException:
        for signum in installed:
            loop.remove_signal_handler(signum)
        raise
    return tuple(installed)


async def _pulse(
    stop: asyncio.Event,
    heartbeat: Heartbeat,
    health: HealthState,
    interval_s: int,
    *,
    power_tick: Callable[[], None] | None = None,
) -> None:
    while not stop.is_set():
        if power_tick is not None:
            power_tick()
        heartbeat.write(health.read())
        try:
            async with asyncio.timeout(interval_s):
                await stop.wait()
        except TimeoutError:
            continue


_RESOURCE_SUPERVISION_INTERVAL_S: Final = 60


class _ResourceClose:
    """One retained close owns Store/vault until the exact borrower pools are reaped."""

    def __init__(
        self,
        ports: ServicePorts,
        *,
        halted: asyncio.Event | None = None,
        runtime_failures: Sequence[BaseException] = (),
        failure_lock: Lock | None = None,
    ) -> None:
        self._ports = ports
        self.execution: AsyncOmsRuntime | None = None
        self.tool: ToolServer | None = None
        self.market = AsyncExitStack()
        self.startup: asyncio.Task[None] | None = None
        self.stopping = False
        self._task: asyncio.Task[None] | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._supervision: asyncio.TimerHandle | None = None
        self.closed = False
        self.power: PowerRecords | None = None
        self.primary: BaseException | None = None
        self._power_start: StartStamps | None = None
        self._halted = halted
        self._pulse_owner: asyncio.Task[object] | None = None
        self._pulse_finished = asyncio.Event()
        self._pulse_finished.set()
        self._runtime_failures, self._failure_lock = runtime_failures, failure_lock

    def capture_power_start(self) -> None:
        """Capture once before preflight; do not open a power file on unvalidated storage."""
        clock = self._ports.power_clock
        if clock is not None and self._power_start is None:
            self._power_start = StartStamps(
                boot_id=read_boot_id(), utc_ns=clock.utc_ns(), mono_ns=clock.mono_ns()
            )

    def bind_power(self, *, precision_s: int) -> None:
        """Use the same original Core database's actually accepted state directory."""
        clock = self._ports.power_clock
        if clock is None or self.power is not None or self.stopping:
            return
        if self._power_start is None:
            raise RuntimeError("POWER_START_CAPTURE_BEFORE_PREFLIGHT_REQUIRED")
        runtime = self._ports.store
        if not isinstance(runtime, ExecutionStoreRuntime):
            raise TypeError("POWER_RECORDS_ORIGINAL_STORE_REQUIRED")
        with runtime._lifetime:  # noqa: SLF001 -- Capture original owner metadata only, never I/O under this lock.
            core, store = runtime._core, runtime._store  # noqa: SLF001
            database = None if core is None else core._database  # noqa: SLF001
            writer = None if core is None else core._writer  # noqa: SLF001
            if (
                runtime._closed  # noqa: SLF001
                or core is None
                or core.closed
                or core.clock is not self._ports.clock
                or runtime.clock is not self._ports.clock
                or store is None
                or store.closed
                or core._store is not store  # noqa: SLF001
                or database is None
                or writer is None
                or writer.closed
                or writer.settings.path != database.path
                or store._writers.get(database.key) is not writer  # noqa: SLF001
                or not any(row.path == str(database.path) for row in store.volume_assessments)
            ):
                raise RuntimeError("POWER_RECORDS_VALIDATED_CORE_DIRECTORY_REQUIRED")
            directory = database.path.parent
        self.power = PowerRecords(
            directory,
            owner_uid=os.geteuid(),
            boot_id=self._power_start.boot_id,
            clock=clock,
            precision_s=precision_s,
            start=self._power_start,
        )

    def power_tick(self) -> None:
        # Failure publication and this admission share the short metadata lock.
        # An admitted tick can finish; no new tick starts after a published failure.
        # The lock is released before every PowerRecords file operation.
        if self.power is not None and not self.stopping and not self._failure_snapshot():
            try:
                self.power.heartbeat()
            except BaseException as error:
                self.primary = error
                raise

    def _failure_snapshot(self) -> tuple[BaseException, ...]:
        if self._failure_lock is None:
            return tuple(self._runtime_failures)
        with self._failure_lock:
            return tuple(self._runtime_failures)

    async def pulse(
        self, stop: asyncio.Event, heartbeat: Heartbeat, health: HealthState, interval_s: int
    ) -> None:
        """The existing service task owns this exact pulse; cleanup joins its completion."""
        if self._pulse_owner is not None:
            raise RuntimeError("SERVICE_PULSE_ALREADY_OWNED")
        self._halted = stop
        self._pulse_owner = asyncio.current_task()
        self._pulse_finished.clear()
        try:
            await _pulse(stop, heartbeat, health, interval_s, power_tick=self.power_tick)
        except BaseException as error:
            self.primary = error
            raise
        finally:
            self._pulse_owner = None
            self._pulse_finished.set()

    def stopping_now(self) -> bool:
        return self.stopping

    def _supervise(self) -> None:
        """The live loop owns this exact lifetime, including unresolved close debt.

        This callback observes only. It never repeats reap/close or converts an
        error into successful retirement. Loop closure ends supervision, not debt.
        """
        if self._task is not None and self._task.done() and not self._task.cancelled():
            self._task.exception()
        if self.closed:
            self._release_supervision()
            return
        loop = self._loop
        if loop is None or loop.is_closed():
            raise RuntimeError("SERVICE_CLEANUP_SUPERVISION_LOOP_UNAVAILABLE")
        self._supervision = loop.call_later(_RESOURCE_SUPERVISION_INTERVAL_S, self._supervise)

    def _release_supervision(self) -> None:
        if self._supervision is not None:
            self._supervision.cancel()
            self._supervision = None

    async def _run(self) -> None:
        self.stopping = True
        if self._halted is not None:
            self._halted.set()
        try:
            await self._pulse_finished.wait()
            await self._close_resources()
        except BaseException as error:
            try:
                if self.power is not None:
                    self.power.close(clean_stop=False)
            except BaseException as cleanup:  # noqa: BLE001 -- Preserve the service failure and every power close error.
                self.closed = False
                raise BaseExceptionGroup(
                    "service and power cleanup failures", [error, cleanup]
                ) from None
            raise
        else:
            failures = self._failure_snapshot()
            try:
                if self.power is not None:
                    self.power.close(
                        clean_stop=self.closed and self.primary is None and not failures
                    )
            except BaseException:
                self.closed = False
                raise

    async def _close_resources(self) -> None:  # noqa: C901, PLR0912, PLR0915 -- Preserve the original borrower-before-Store/vault retirement chain.
        failures: list[BaseException] = []
        self.stopping = True
        if self.tool is not None:
            await self.tool.close()
        bootstrap = self._ports.bootstrap
        if bootstrap is not None:
            if (
                type(bootstrap) is not ProductionExecutionBootstrap
                or bootstrap._store is not self._ports.store  # noqa: SLF001 -- Exact native borrowed Store.
            ):
                raise TypeError("ACTUAL_INPUT_CLEANUP_OWNER_REQUIRED")
            bootstrap.revoke()
        if self.startup is not None:
            try:
                await asyncio.shield(self.startup)
            except BaseException as error:  # noqa: BLE001 -- Retire original startup before borrowed resources.
                failures.append(error)
        factory = self._ports.server_factory
        if type(factory) is AdminServerFactory:
            # Metadata constructors and native safety void/close borrow this Store.
            # Never dispose it while an observation has merely timed out/cancelled.
            await factory.reap()
        if bootstrap is not None:
            # Recon can retain a native publication/checkpoint after its async
            # observer stops. Drain that owner before closing the engine it uses.
            try:
                await bootstrap.quiesce_reconciliation()
            except BaseException as error:  # noqa: BLE001 -- Unretired native source forbids borrower disposal, preserve both failures.
                failures.append(error)
                raise BaseExceptionGroup(
                    "service native source cleanup failures", failures
                ) from None
        if self.execution is not None:
            if (
                type(self.execution) is not AsyncOmsRuntime
                or self.execution.borrowed_store is not self._ports.store
            ):
                raise TypeError("ACTUAL_EXECUTION_CLEANUP_OWNER_REQUIRED")
            try:
                await self.execution.reap()
            except BaseException as error:  # noqa: BLE001 -- Preserve failure while checking actual physical state.
                failures.append(error)
            if not self.execution.disposal_ready:
                if len(failures) == 1:
                    raise failures[0]
                if failures:
                    raise BaseExceptionGroup("service borrower cleanup failures", failures)
                raise RuntimeError("EXECUTION_CLEANUP_UNCONFIRMED")
        # Once borrower retirement is genuine, independent resource cleanup must
        # still run if either close fails; failure never proves a resource closed.
        if bootstrap is not None:
            try:
                await bootstrap.reap()
            except BaseException as error:
                if not bootstrap.workers_retired:
                    raise
                failures.append(error)
        try:
            await self.market.aclose()
        except BaseException as error:
            # Original public-only wiring borrows no native Store. Native wiring
            # must prove its exact worker/transport retirement before disposal.
            if bootstrap is not None and not bootstrap.disposal_ready:
                raise
            failures.append(error)
        if bootstrap is not None and not bootstrap.disposal_ready:
            raise RuntimeError("NATIVE_MARKET_CLEANUP_UNCONFIRMED")
        resources_closed = True
        try:
            await asyncio.to_thread(self._ports.store.close)
        except BaseException as error:  # noqa: BLE001 -- Preserve every independent retirement failure.
            resources_closed = False
            failures.append(error)
        try:
            self._ports.vault.close()
        except BaseException as error:  # noqa: BLE001 -- Store failure must not skip vault retirement.
            resources_closed = False
            failures.append(error)
        self.closed = resources_closed
        if len(failures) == 1:
            raise failures[0]
        if failures:
            raise BaseExceptionGroup("service resource cleanup failures", failures)

    def _observed(self, task: asyncio.Task[None]) -> None:
        if not task.cancelled():
            task.exception()
        if self.closed:
            self._release_supervision()

    async def close(self) -> None:
        loop = asyncio.get_running_loop()
        if self._loop is not None and self._loop is not loop:
            raise RuntimeError("SERVICE_CLEANUP_SUPERVISION_LOOP_CHANGED")
        if self._task is None:
            self._loop = loop
            self._supervision = loop.call_later(_RESOURCE_SUPERVISION_INTERVAL_S, self._supervise)
            self._task = asyncio.create_task(self._run())
            self._task.add_done_callback(self._observed)
        await asyncio.shield(self._task)


async def _start_execution(
    settings: Settings, ports: ServicePorts, resources: _ResourceClose
) -> None:
    inputs = ports.execution
    if inputs is None:
        ports.log.emit(
            "execution",
            state="UNCOMPOSED",
            reason="NATIVE_RISK_INTAKE_PLAN_FACE_ORDER_INPUTS_REQUIRED",
        )
        if ports.bootstrap is not None:
            raise RuntimeInputsPendingError("NATIVE_EXECUTION_PRODUCER_REQUIRED")
    else:
        if type(inputs) is not ExecutionFactory or type(ports.store) is not ExecutionStoreRuntime:
            raise TypeError("ACTUAL_EXECUTION_COMPOSITION_REQUIRED")
        if ports.bootstrap is not None and ports.bootstrap.metadata_publication() is not None:
            # This original restored Core LIVE root depends on its native Safety
            # lifetime. Public READ is already live; no root means this barrier
            # does not impose LIVE custody on independent lawful PAPER startup.
            factory = ports.server_factory
            if type(factory) is not AdminServerFactory:
                raise TypeError("ACTUAL_NATIVE_SAFETY_FACTORY_REQUIRED")
            try:
                safety = await factory.require_execution_safety(ports.bootstrap)
            except SafetyLifetimeRevokedError:
                # Only this exact same-owner revocation can be ordinary stop.
                # Native corruption/constructor/cleanup failures still propagate.
                if resources.stopping_now():
                    return
                raise
            if resources.stopping_now():
                return
            if (
                ports.bootstrap.closed_now()
                or safety._closed  # noqa: SLF001 -- Same returned actual native owner; no property/Writer wait.
                or safety._store is not ports.store  # noqa: SLF001 -- Exact borrowed owner, not approval DATA.
                or safety._clock is not ports.clock  # noqa: SLF001 -- Same original Clock domain.
            ):
                raise RuntimeInputsUnavailableError("NATIVE_EXECUTION_SAFETY_REVOKED")
        # Transfer lifetime ownership before the first native startup await.
        execution = inputs.create(settings, ports.store)
        resources.execution = execution
        await execution.start()
        inputs.bind(execution)
        if ports.bootstrap is not None:
            await ports.bootstrap.start_execution(execution)


async def _start_brain(
    settings: Settings,
    ports: ServicePorts,
    owned: AsyncExitStack,
    hub: PublicMarketHub,
    exchange_time: OwnedExchangeTime,
    core: ServerPort,
) -> BrainService | None:
    """The started production BrainService, or None (no factory, another port type, refused)."""
    brain = None
    if ports.brain_factory is not None:
        try:
            brain = ports.brain_factory(settings, ports.clock, ports.log)
            owned.push_async_callback(brain.close)
            if type(brain) is BrainService:
                if ports.bootstrap is not None:
                    brain.bind_charter_reader(ports.bootstrap.reads)
                bind_market(brain, settings, hub, exchange_time)
            await brain.start()
            if type(brain) is BrainService and type(core) is CoreServer and brain.admin is not None:
                core.bind_brain_admin(brain.admin)
        except (OSError, ValueError, RuntimeError):
            # B7 failure is isolated: preserve actual MarketHub/Core/vault state.
            ports.log.emit("brain", state="REFUSED", reason="OWNER_OR_CONTEXT_UNAVAILABLE")
            brain = None
    actual = brain if type(brain) is BrainService else None
    if ports.bootstrap is not None:
        ports.bootstrap.bind_context_identity_reader(
            None if actual is None else actual.context_identity_reader
        )
    return actual


def ai_health_producer(settings: Settings, brain: BrainService | None) -> AiHealthPort:
    """The service's one AI-health producer: the started brain's journal, else unknown.

    AI-HEALTH-PRODUCER-20261121: measured from the brain's own journal and clock; no brain
    means unknown, which G07/RK-81 read as failing for every risk-increasing order.
    """
    if brain is None:
        return UnknownAiHealth()
    return BrainJournalHealth(
        brain.runtime.journal,
        brain.runtime.clock,
        evidence_max_age_ns=settings.get(AI_HEALTH_EVIDENCE_MAX_AGE_S) * NS_PER_S,
        recover_hold_ns=settings.get(AI_AAL_RECOVER_HOLD_S) * NS_PER_S,
    )


class _ServicePrimary:
    """Keep an actual service body failure primary through its original shutdown."""

    def __init__(
        self,
        body: "_ServicePrimary | None" = None,
        runtime_failures: Sequence[BaseException] = (),
    ) -> None:
        self.body = body
        self.primary: BaseException | None = None
        self.runtime_failures = runtime_failures

    def __enter__(self) -> Self:
        return self

    def __exit__(  # noqa: C901 -- Preserve the original, prior cause and all actual shutdown debts.
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        del kind, traceback
        if self.body is None:
            self.primary = error
            return
        primary = self.body.primary if self.body.primary is not None else error
        if primary is None:
            _raise_runtime_failures(self.runtime_failures)
            return

        # A cleanup group may itself contain the original failure. Exclude its
        # identity (and group members) from the cause, not the independent debt.
        seen: set[int] = set()

        def remember(item: BaseException) -> None:
            seen.add(id(item))
            if isinstance(item, BaseExceptionGroup):
                for member in item.exceptions:
                    remember(member)

        def distinct(item: BaseException | None) -> BaseException | None:
            if item is None or id(item) in seen:
                return None
            if isinstance(item, BaseExceptionGroup):
                _, item = item.split(lambda member: id(member) in seen)
                if item is None:
                    return None
            remember(item)
            return item

        remember(primary)
        previous = distinct(primary.__cause__)
        debts = [
            item for candidate in (error, *self.runtime_failures) if (item := distinct(candidate))
        ]
        if debts:
            if previous is not None:
                debts.insert(0, previous)
            cause = (
                debts[0]
                if len(debts) == 1
                else BaseExceptionGroup("service cleanup failures", debts)
            )
            raise primary from cause
        if error is not None and self.body.primary is not None and error is not primary:
            # Cleanup may repeat the already-recorded cause. It remains a debt,
            # but must not replace its original service failure.
            raise primary


def _raise_runtime_failures(errors: Sequence[BaseException]) -> None:
    if len(errors) == 1:
        raise errors[0]
    if errors:
        raise BaseExceptionGroup("service native runtime failures", errors)


async def run_service(  # noqa: C901, PLR0912, PLR0915 -- One consumed startup/IPC/heartbeat lifetime.
    settings: Settings,
    ports: ServicePorts,
    *,
    stop: asyncio.Event | None = None,
    install_signals: bool = False,
) -> int:
    """Own all supplied lifetimes; test ports are explicit and never production defaults."""
    halted = asyncio.Event() if stop is None else stop
    health = HealthState(ports)
    if ports.bootstrap is not None and type(ports.server_factory) is AdminServerFactory:
        ports.server_factory.bind_lifetime(halted)
    owned = AsyncExitStack()
    shutdown = owned
    brain_owned = owned
    runtime_failures: list[BaseException] = []
    failure_lock = Lock()
    resources = _ResourceClose(
        ports, halted=halted, runtime_failures=runtime_failures, failure_lock=failure_lock
    )
    owned.push_async_callback(resources.close)
    installed: tuple[signal.Signals, ...] = ()
    primary = _ServicePrimary()
    loop = asyncio.get_running_loop()

    def note_failure(error: BaseException) -> None:
        with failure_lock:
            if all(previous is not error for previous in runtime_failures):
                runtime_failures.append(error)

    def receive_failure(error: BaseException) -> None:
        if isinstance(error, asyncio.CancelledError):
            return
        note_failure(error)
        resources.stopping = True
        try:
            if ports.bootstrap is not None:
                ports.bootstrap.revoke()
        except BaseException as retirement:  # noqa: BLE001 -- Retain the actual revocation failure for the service caller.
            note_failure(retirement)
        finally:
            halted.set()

    def runtime_failed(error: BaseException) -> None:
        # Retain the actual error BEFORE scheduling loop-owned halt/revocation.
        # Physical owner joins therefore cover reports even while their loop
        # callbacks remain queued. No loop turn is treated as a drain proof.
        if isinstance(error, asyncio.CancelledError):
            return
        note_failure(error)
        try:
            current = asyncio.get_running_loop()
        except RuntimeError:
            current = None
        if current is loop:
            receive_failure(error)
        else:
            loop.call_soon_threadsafe(receive_failure, error)

    try:
        with primary:
            resources.capture_power_start()
            if ports.bootstrap is not None:
                ports.bootstrap.bind_runtime_failure(runtime_failed)
            installed = _signals(halted, enabled=install_signals)
            path = settings.bootstrap.ipc_socket_path()
            if path is None:
                raise ValueError("Linux public service requires a Unix socket")
            if ports.bootstrap is None:
                schema = ports.store.open_writer(
                    core_database_settings(
                        settings.bootstrap.data_path(),
                        busy_timeout_ms=settings.get(RUNTIME_DB_BUSY_TIMEOUT_MS),
                        wal_autocheckpoint_pages=settings.get(RUNTIME_DB_WAL_AUTOCHECKPOINT_PAGES),
                    ),
                    wait_for_dead_holder=True,
                )
                ports.store.open_market_schema(
                    market_database_settings(
                        settings.bootstrap.data_path(),
                        busy_timeout_ms=settings.get(RUNTIME_DB_BUSY_TIMEOUT_MS),
                        wal_autocheckpoint_pages=settings.get(RUNTIME_DB_WAL_AUTOCHECKPOINT_PAGES),
                    ),
                    wait_for_dead_holder=True,
                )
                initial = health.read()
                ports.log.emit(
                    "preflight",
                    sqlite_grade=initial.store_state,
                    sqlite_version=ports.store.grade().version,
                    vault_state=initial.vault_state,
                    schema=(
                        f"{schema.database_name}:v{schema.version}:{schema.checksum}"
                        if type(schema) is SchemaFact
                        else "UNVERIFIED"
                    ),
                    settings_rows=(
                        "DEFAULTS_VERSION_0"
                        if not any(settings.versions.values())
                        else "SUPPLIED_ROWS"
                    ),
                )
                if initial.store_state == "BLOCKER":
                    raise RuntimeError("SQLite grade refused")
            if halted.is_set():
                return EXIT_OK

            async def start_owned() -> None:  # noqa: C901, PLR0911, PLR0912, PLR0915 -- One owned READ/Brain/TOOL/execution startup with separate stopping barriers.
                nonlocal shutdown, brain_owned
                if ports.bootstrap is not None:
                    actual = await ports.bootstrap.prepare(ports.vault)
                    if resources.stopping_now():
                        return
                    ports.log.emit(
                        "preflight",
                        sqlite_grade=actual.grade.grade.value,
                        sqlite_version=actual.grade.version,
                        vault_state=actual.vault_state,
                        schema=f"{actual.schema.database_name}:v{actual.schema.version}:{actual.schema.checksum}",
                        settings_rows=(
                            "DEFAULTS_VERSION_0"
                            if not any(settings.versions.values())
                            else "SUPPLIED_ROWS"
                        ),
                    )
                    if actual.grade.grade.value == "BLOCKER":
                        raise RuntimeError("SQLite grade refused")
                resources.bind_power(precision_s=settings.get(RUNTIME_HEARTBEAT_INTERVAL_S))
                if ports.bootstrap is not None:
                    ports.bootstrap.bind_recovery_power(
                        None if resources.power is None else resources.power.evidence
                    )
                runtime = await resources.market.enter_async_context(
                    ports.wiring.runtime(ports.clock)
                )
                if resources.stopping_now():
                    return
                await runtime.hub.start()
                if resources.stopping_now():
                    return
                # Preserve explicit/custom ports' original contract. Production READ
                # owns a separate authenticated socket lifetime; no effect port or
                # entry readiness follows from exposing health/public market data.
                if ports.bootstrap is None:
                    await _start_execution(settings, ports, resources)
                    if resources.stopping_now():
                        return
                ports.log.emit("clock", state=runtime.hub.diagnostics().clock_estimate.state.value)
                server = ports.server_factory(
                    runtime.hub,
                    health.read,
                    path=path,
                    socket_gid=ports.socket_gid,
                    allowed_uids=frozenset(settings.bootstrap.ipc.allowed_peer_uids),
                )
                if type(server) is CoreServer:
                    brain_owned = AsyncExitStack()

                    async def close_brain_dependents() -> None:
                        if resources.tool is not None:
                            await resources.tool.close()
                        if ports.bootstrap is not None:
                            await ports.bootstrap.quiesce_tool_books()
                        await brain_owned.aclose()

                    server.before_disposal(close_brain_dependents)
                    server.after_quiescence(owned.aclose)
                    shutdown = AsyncExitStack()
                    shutdown.push_async_callback(server.close)
                else:
                    owned.push_async_callback(server.close)
                await server.start()
                if resources.stopping_now():
                    await server.close()
                    return
                brain = await _start_brain(
                    settings, ports, brain_owned, runtime.hub, runtime.exchange_time, server
                )
                if resources.stopping_now():
                    return
                if ports.bootstrap is not None:
                    # One producer, bound before PAPER and execution start (AI-HEALTH-PRODUCER).
                    ports.bootstrap.bind_ai_health(ai_health_producer(settings, brain))
                    ports.bootstrap.bind_tool_authorities(
                        brain.order_authorities if isinstance(brain, BrainService) else None
                    )
                    tool_path = settings.bootstrap.tool_socket_path()
                    if tool_path is not None:
                        resources.tool = ToolServer(
                            runtime.hub,
                            health.read,
                            path=tool_path,
                            intake=ToolIntake(
                                ports.bootstrap,
                                ports.clock,
                                maximum_per_minute=settings.get(EXEC_INTAKE_AI_MAX_PER_MIN),
                                report_wait_ms=settings.get(EXEC_REPORT_WAIT_MS),
                            ),
                        )
                        await resources.tool.start()
                    # Independent keyless PAPER initialization does not borrow a
                    # missing Core LIVE root or change ExecutionFactory's contract.
                    try:
                        paper_runtime = await ports.bootstrap.start_paper()
                    except RuntimeInputsPendingError as error:
                        ports.log.emit(
                            "paper",
                            state="UNCOMPOSED",
                            reason=str(error),
                            cause=type(error.__cause__).__name__,
                        )
                    else:
                        ports.log.emit(
                            "paper", state="STARTING" if paper_runtime is None else "INITIALIZED"
                        )
                    if resources.stopping_now():
                        return
                    try:
                        await _start_execution(settings, ports, resources)
                    except RuntimeInputsPendingError:
                        ports.log.emit(
                            "execution",
                            state="UNCOMPOSED",
                            reason="NATIVE_INPUT_PRODUCER_UNAVAILABLE",
                        )
                        return
                    if resources.stopping_now():
                        return
                health.service_state = "RUNNING"
                ports.log.emit("service", state="RUNNING")

            if ports.bootstrap is None:
                await start_owned()
            else:
                resources.startup = asyncio.create_task(start_owned())

                def startup_observed(task: asyncio.Task[None]) -> None:
                    if task.cancelled() or task.exception() is not None:
                        halted.set()

                resources.startup.add_done_callback(startup_observed)
                health.service_state = "STARTING"
                try:
                    async with asyncio.timeout(ports.bootstrap.observation_wait_ms / 1000):
                        await asyncio.shield(resources.startup)
                except TimeoutError:
                    ports.log.emit("execution", state="PENDING", reason="NATIVE_STARTUP_RETAINED")
            heartbeat = Heartbeat(Path(settings.bootstrap.paths.run_dir))
            shutdown.callback(heartbeat.close)
            await resources.pulse(
                halted, heartbeat, health, settings.get(RUNTIME_HEARTBEAT_INTERVAL_S)
            )
            with failure_lock:
                actual_failures = tuple(runtime_failures)
            _raise_runtime_failures(actual_failures)
            return EXIT_OK
    finally:
        with _ServicePrimary(primary, runtime_failures):
            resources.stopping = True
            if primary.primary is not None:
                resources.primary = primary.primary
            if type(ports.bootstrap) is ProductionExecutionBootstrap:
                ports.bootstrap.revoke()
            health.service_state = "STOPPING"
            try:
                ports.log.emit("service", state="STOPPING")
            finally:
                try:
                    async with asyncio.timeout(settings.bootstrap.service.shutdown_timeout_s):
                        await shutdown.aclose()
                finally:
                    for signum in installed:
                        asyncio.get_running_loop().remove_signal_handler(signum)
                    # Reaped workers can have queued their final report from
                    # another thread immediately before retirement completed.
                    await asyncio.sleep(0)


@dataclass(frozen=True, slots=True)
class Arguments:
    bootstrap: Path
    descriptor: int | None = field(repr=False)


def parse_arguments(arguments: Sequence[str]) -> Arguments:
    """Accept metadata only; refusals never echo option values or foreign text."""
    words = tuple(arguments)
    values: dict[str, str] = {}
    while words:
        if (
            len(words) < _OPTION_WORDS
            or words[0] not in {"--bootstrap", "--vault-key-fd"}
            or words[0] in values
        ):
            raise ValueError("invalid service arguments")
        values[words[0]], words = words[1], words[2:]
    if "--bootstrap" not in values:
        raise ValueError("bootstrap is required")
    number = values.get("--vault-key-fd")
    if number is not None and (
        not number.isascii()
        or not number.isdecimal()
        or len(number) > len(str(_FD_MAX))
        or int(number) > _FD_MAX
    ):
        raise ValueError("invalid key descriptor metadata")
    return Arguments(Path(values["--bootstrap"]), None if number is None else int(number))


def _load_configuration(parsed: Arguments) -> Settings:
    # Empty bootstrap rows are explicit. Generic Store history is not authenticated
    # HUMAN configuration; its trusted import/composition remains a separate owner.
    settings = load_settings(parsed.bootstrap, ())
    if settings.bootstrap.ipc_socket_path() is None:
        raise ValueError("Linux service requires Unix IPC")
    return settings


def _provision_entry(arguments: Sequence[str]) -> int:
    """Called only after guarded entry; no key descriptor or network is accepted."""
    from trader.sys.service.safety_boot import provision  # noqa: PLC0415

    words = tuple(arguments)
    if words[:2] != ("--provision-safety", "--bootstrap") or len(words) != _PROVISION_WORDS:
        return EXIT_CONFIG
    log = JsonLog(sys.stdout)
    try:
        settings = _load_configuration(parse_arguments(words[1:]))
        budget = _journal_timeout_ms(settings)
        with (
            ExecutionStoreRuntime.startup_refusals(),
            closing(ExecutionStoreRuntime(SystemClock(), journal_timeout_ms=budget)) as store,
        ):
            store.open_writer(
                core_database_settings(settings.bootstrap.data_path()), wait_for_dead_holder=True
            )
            provision(settings, store, settings.bootstrap.data_path() / "emergency")
    except (
        ConfigError,
        OSError,
        ValueError,
        RuntimeError,
        StoreError,
        MigrationError,
    ):
        log.emit("service", state="SAFETY_PROVISION_REFUSED")
        return EXIT_TEMPORARY
    else:
        return EXIT_OK


def main(arguments: Sequence[str]) -> int:
    """Called by the already hardened entry; never log source exceptions or master material.

    ``--emergency STOP|CLOSE_ALL --bootstrap PATH`` is P5 E16 emergency mode: it never opens
    core.db and never starts this service (trader.sys.service.emergency_entry).
    """
    if "--provision-safety" in tuple(arguments):
        return _provision_entry(arguments)
    if EMERGENCY_FLAG in tuple(arguments):
        from trader.sys.service.emergency_entry import main as emergency  # noqa: PLC0415

        return emergency(tuple(arguments), JsonLog(sys.stdout))
    log = JsonLog(sys.stdout)
    descriptor = KeyDescriptor(None)
    try:
        try:
            parsed = parse_arguments(arguments)
            descriptor.value = parsed.descriptor
            settings = _load_configuration(parsed)
            ports = production_ports(settings, descriptor, log)
        except (ConfigError, ValueError):
            log.emit("service", state="CONFIGURATION_REFUSED")
            return EXIT_CONFIG
        return asyncio.run(run_service(settings, ports, install_signals=True))
    except Exception:  # noqa: BLE001 -- Native failures cross a fixed, non-echoing boundary.
        with suppress(OSError, ValueError):
            log.emit("service", state="TEMPORARY_REFUSAL")
        return EXIT_TEMPORARY
    finally:
        descriptor.close()
