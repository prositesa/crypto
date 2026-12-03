"""B7 privileged factory bound by L8 production_ports, not a second Core factory.

Actual CoreUID1001/group/paths are required. Missing IMAGE brainrun provisioning,
compiled CLI tree pins, human account/model activation or SAFE BOX charter owner
remain explicit unavailable capabilities. No secret/vault/DB or provider call.
"""

from __future__ import annotations

import asyncio
import grp
import os
import stat
from contextlib import suppress
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

from trader.adapters.base.sbox_verbs import LinkFailureError, VerbRefusedError
from trader.agent.brain.baselines import BaselineBook
from trader.agent.brain.decision_evidence import OriginalDecisionEvidenceReader
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.management import ManagementReviewResults
from trader.agent.brain.pack import PackBuild, PackBuilder, PackPolicy
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import (
    AccountOperationHeldError,
    BrainRuntime,
    CharterDigestReader,
    CoreInvocationProducer,
    InstallationHeldError,
    RuntimeRefusedError,
)
from trader.agent.brain.used_weights import OriginalUsedWeightsProducer
from trader.config.brain_keys import PACK_BAR_KEYS
from trader.config.secret_scan import brain_output_has_secret, looks_like_prompt_secret
from trader.marketdata.events import MarketEventKind
from trader.marketdata.feeds import FeedClosedError, FeedPolicy
from trader.marketdata.session import MarketHub
from trader.sys.service.brain_account_context import AccountContextPublisher, ContextIdentity
from trader.sys.service.brain_account_operation import AccountOperationOwner
from trader.sys.service.brain_admin import BrainAdmin, SettingsFile, _value, snapshot
from trader.sys.service.brain_baselines import HubBaselineSource
from trader.sys.service.brain_canary import HumanCanaryOwner
from trader.sys.service.brain_current_status import CurrentStatusOwner
from trader.sys.service.brain_cycle import production_cycle
from trader.sys.service.brain_entry import NativeBrainEntryPreparer
from trader.sys.service.brain_final_labels import FinalHubSource, FinalLabelProducer
from trader.sys.service.brain_installation import (
    InstallationSnapshot,
    InstallationUnavailableError,
    installed_snapshot,
    installed_specs,
)
from trader.sys.service.brain_installation import (
    _boot_id as installation_boot_id,
)
from trader.sys.service.brain_installation import (
    _time_namespace as installation_clock_domain,
)
from trader.sys.service.brain_installation_history import NativeHistory
from trader.sys.service.brain_labels import production_labels
from trader.sys.service.brain_market import HubFacts
from trader.sys.service.brain_orders import BrainOrderConsumer
from trader.sys.service.brain_packs import PackStore
from trader.sys.service.brain_snapshots import production_daily_snapshots
from trader.sys.service.brain_status_listener import BrainStatusListener
from trader.sys.service.paper_brain_authority import BrainOrderAuthorities
from trader.sys.service.server import BRAIN_PARENT_MODE, REQUEST_TIMEOUT_S, BrainServer
from trader_domain.brain_ids import MAX_INT64
from trader_domain.brain_records import ExchangeTimingV1, JournalEntry
from trader_domain.brain_specs import SPECS
from trader_domain.clock import NS_PER_MS
from trader_domain.clock_service import ObservedExchangeTime

if TYPE_CHECKING:
    from decimal import Decimal

    from trader.agent.brain.cycle import BrainCycleEngine
    from trader.agent.brain.daily_snapshots import DailySnapshotRun, DailySnapshots
    from trader.agent.brain.labels import LabelRun
    from trader.config.settings import Settings
    from trader.marketdata.events import EventSubscription
    from trader.sys.service.brain_account_context import ContextIdentityReader
    from trader.sys.service.brain_entry import EntryExpectancySource
    from trader.sys.service.brain_labels import OrdinaryLabelOwner
    from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
    from trader_domain.brain_catalog import ProviderId
    from trader_domain.brain_specs import ProviderSpec
    from trader_domain.brain_wire import RunnerHello
    from trader_domain.charter import CharterDigest
    from trader_domain.clock import Clock
    from trader_domain.clock_service import OwnedExchangeTime

__all__ = (
    "BrainFactory",
    "BrainLog",
    "BrainService",
    "BrainServicePort",
    "bind_market",
    "production_brain",
    "snapshot",
)

_CORE_UID = 1001
_BRAIN_SOCKET = Path("/run/trader-brain/brain.sock")
_DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
_PRIVATE_MODE = 0o700
# Same ROOT engineering startup freshness ceiling; not a HUMAN/provider budget.
_INSTALLATION_MAX_AGE_MS = 300_000
_INSTALLATION_POLL_MS = 1000


class BrainLog(Protocol):
    def emit(self, event: str, **fields: str | int | None) -> None: ...


class BrainServicePort(Protocol):
    async def start(self) -> None: ...
    async def close(self) -> None: ...


class BrainFactory(Protocol):
    def __call__(self, settings: Settings, clock: Clock, log: BrainLog) -> BrainServicePort: ...


def _private_child(parent: Path, name: str) -> Path:
    if parent.resolve(strict=True) != parent:
        raise RuntimeRefusedError("BRAIN_STATE_PATH_REFUSED")
    descriptor = os.open(parent, _DIRECTORY)
    try:
        held = os.fstat(descriptor)
        if not stat.S_ISDIR(held.st_mode) or held.st_uid != _CORE_UID or held.st_mode & 0o022:
            raise RuntimeRefusedError("BRAIN_STATE_OWNER_REFUSED")
        with suppress(FileExistsError):
            os.mkdir(name, _PRIVATE_MODE, dir_fd=descriptor)
        child = os.open(name, _DIRECTORY, dir_fd=descriptor)
        try:
            actual = os.fstat(child)
            if (
                not stat.S_ISDIR(actual.st_mode)
                or actual.st_uid != _CORE_UID
                or stat.S_IMODE(actual.st_mode) != _PRIVATE_MODE
            ):
                raise RuntimeRefusedError("BRAIN_STATE_OWNER_REFUSED")
            current = (parent / name).lstat()
            if (current.st_dev, current.st_ino) != (actual.st_dev, actual.st_ino):
                raise RuntimeRefusedError("BRAIN_STATE_PATH_REFUSED")
            os.fsync(descriptor)
        finally:
            os.close(child)
    finally:
        os.close(descriptor)
    return parent / name


def _native_group() -> int:
    if os.geteuid() != _CORE_UID:
        raise RuntimeRefusedError("NATIVE_CORE_UID_REQUIRED")
    try:
        group = grp.getgrnam("brainrun").gr_gid
    except KeyError:
        raise RuntimeRefusedError("NATIVE_BRAINRUN_GROUP_REQUIRED") from None
    if group not in {*os.getgroups(), os.getegid()}:
        raise RuntimeRefusedError("NATIVE_BRAINRUN_MEMBERSHIP_REQUIRED")
    parent = _BRAIN_SOCKET.parent
    try:
        resolved, info = parent.resolve(strict=True), parent.lstat()
    except OSError:
        # A missing IMAGE socket directory is a refusal, never created here.
        raise RuntimeRefusedError("NATIVE_BRAIN_SOCKET_PARENT_REQUIRED") from None
    if resolved != parent:
        raise RuntimeRefusedError("NATIVE_BRAIN_SOCKET_PARENT_REQUIRED")
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != _CORE_UID
        or info.st_gid != group
        or stat.S_IMODE(info.st_mode) != BRAIN_PARENT_MODE
    ):
        raise RuntimeRefusedError("NATIVE_BRAIN_SOCKET_PARENT_REQUIRED")
    return group


class _InstallationOwner:
    """One live Core service's retained-copy source and serialized retirement owner."""

    def __init__(self, runtime: BrainRuntime, server: BrainServer, log: BrainLog) -> None:
        if (
            type(runtime) is not BrainRuntime
            or type(server) is not BrainServer
            or server.runtime is not runtime
        ):
            raise RuntimeRefusedError("CORE_INSTALLATION_OWNER_REQUIRED")
        self.runtime, self._server, self._log = runtime, server, log
        self._providers = frozenset(SPECS)
        self._retire: set[ProviderId] = set()
        self._wake = asyncio.Event()
        self._task: asyncio.Task[None] | None = None
        self._operation: asyncio.Task[bool] | None = None
        self._closed = False
        self._last_data: object = object()
        self._last_error: tuple[type[BaseException], str] | None = None
        self.last_failure: Exception | None = None
        self._history: NativeHistory | None = None
        self._candidate: InstallationSnapshot | None = None
        self._close_task: asyncio.Task[None] | None = None

    @property
    def clock(self) -> Clock:
        return self.runtime.clock

    def _failed(self, error: Exception) -> None:
        self.last_failure = error
        key = type(error), str(error) if type(error) is InstallationUnavailableError else ""
        if key != self._last_error:
            self._log.emit(
                "brain",
                state="INSTALLATION_UNAVAILABLE",
                provider_readiness="UNVERIFIED",
                error_type=type(error).__name__,
            )
        self._last_error = key
        self.runtime._installation_hold(self, self._providers)  # noqa: SLF001 -- Exact bound Core installation-owner port, not a public mapping setter.
        if self._last_data is not None:
            self._last_data = None
            self._wake.set()

    def _sample(self) -> InstallationSnapshot | None:
        if self._closed:
            raise InstallationHeldError
        try:
            self._history_owner()
            snapshot = installed_snapshot(self.clock, max_age_ms=_INSTALLATION_MAX_AGE_MS)
            # The native reader retained and decoded ONE exact protected byte copy.
            # Shared DATA can supply only the tree pin of the compiled catalog.
            catalog = {
                provider: replace(spec, tree_sha256=None) for provider, spec in SPECS.items()
            }
            catalog.update(snapshot.specs)
            changed = self.runtime._installation_stage(self, catalog)  # noqa: SLF001 -- Exact bound Core installation-owner port, not a public mapping setter.
            history = self._history_owner()
            self._candidate = snapshot
            baselines = frozenset(
                provider
                for provider in snapshot.specs
                if not NativeHistory.active_matches(history, provider, snapshot)
            )
            self.runtime._installation_hold(self, baselines)  # noqa: SLF001 -- Same constructor-bound native owner, never caller DATA.
            self._retire.update(baselines)
            unchanged = frozenset(snapshot.specs.keys() - changed - self._retire)
            self.runtime._installation_resume(self, catalog, unchanged)  # noqa: SLF001 -- Same-pin restoration resumes only the bound owner admission hold.
        except Exception as error:  # noqa: BLE001 -- Preserve unexpected failure explicitly; close only installation admission.
            self._failed(error)
            return None
        self._last_error = None
        self._retire.update(changed)
        if self._last_data != snapshot.data:
            self._last_data = snapshot.data
            self._wake.set()
        return snapshot

    def check(self, provider: ProviderId) -> None:
        snapshot = self._sample()
        if snapshot is None or provider not in snapshot.specs or provider in self._retire:
            raise InstallationHeldError

    async def before_attach(self, _hello: RunnerHello) -> None:
        await self.refresh()

    async def refresh(self) -> bool:
        if self._closed:
            return False
        operation = self._operation
        if operation is not None and not operation.done():
            return False  # Busy returns immediately; one actual service owns retries.
        operation = asyncio.create_task(self._refresh_owned())
        self._operation = operation
        try:
            return await asyncio.shield(operation)
        finally:
            if operation.done() and self._operation is operation:
                self._operation = None

    async def _refresh_owned(self) -> bool:
        try:
            before = self._sample()
            if before is None:
                return False
            eligible: set[ProviderId] = set()
            for provider in self._retire:
                target = frozenset({provider})
                if self._provider_idle(provider):
                    sessions = self.runtime._installation_sessions(self, target)  # noqa: SLF001 -- Exact bound Core installation-owner port, not a public mapping setter.
                    if self._server.installation_quiescent(sessions, owner=self):
                        eligible.add(provider)
            if not eligible:
                return not self._retire and before is not None
            targets = frozenset(eligible)
            sessions = self.runtime._installation_sessions(self, targets)  # noqa: SLF001 -- Exact bound Core installation-owner port, not a public mapping setter.
            await self._server.retire_installation_sessions(sessions, owner=self)
            self.runtime.check_context_retirement()
            history = self._history_owner()
            self._record_retired_targets(history, targets)
            after = self._sample()
            if (
                after is None
                or before.data != after.data
                or before.specs != after.specs
                or self._closed
                or not self.runtime._installation_quiescent(self, targets)  # noqa: SLF001 -- Exact bound Core installation-owner port, not a public mapping setter.
            ):
                return False
            self._accept_targets(after, targets)
        except asyncio.CancelledError:
            raise
        except Exception as error:  # noqa: BLE001 -- Typed held/debt and unexpected failures are observable; never fake an empty projection.
            if not self._closed:
                self._failed(error)
            return False
        else:
            return True

    async def start(self) -> None:
        if self._task is not None or self._closed:
            raise RuntimeRefusedError("INSTALLATION_OWNER_ALREADY_USED")
        await self.refresh()
        self._task = asyncio.create_task(self._run())

    async def _run(self) -> None:
        while not self._closed:
            self._wake.clear()
            await self.refresh()
            try:
                async with asyncio.timeout(_INSTALLATION_POLL_MS / 1000):
                    await self._wake.wait()
            except TimeoutError:
                pass

    def begin_close(self) -> None:
        self._closed = True
        self._wake.set()

    async def close(self) -> None:
        self.begin_close()
        task = self._close_task
        if task is None:
            task = asyncio.create_task(self._close_owned())
            # Retain before the first await; concurrent close joins this SAME task.
            self._close_task = task
        if asyncio.current_task() is task:
            raise RuntimeRefusedError("INSTALLATION_OWNER_SELF_CLOSE_REFUSED")
        cancelled = False
        while not task.done():
            try:
                await asyncio.shield(task)
            except asyncio.CancelledError:
                cancelled = True
        task.result()
        if cancelled:
            raise asyncio.CancelledError

    def _history_owner(self) -> NativeHistory:
        history = self._history
        if type(history) is not NativeHistory:
            raise InstallationHeldError
        return history

    def initialize(self) -> None:
        """Original factory's empty-native-registry baseline, before any tasks/session."""
        if self._task is not None or self._operation is not None or self._closed:
            raise InstallationHeldError
        before = self._sample()
        if before is None:
            return
        targets = frozenset(before.specs)
        if (
            self.runtime._task is not None  # noqa: SLF001 -- Same constructor-bound native owner, never caller DATA.
            or self.runtime._sessions  # noqa: SLF001 -- Same constructor-bound native owner, never caller DATA.
            or not all(self._provider_idle(provider) for provider in targets)
            or not self._server.installation_retired(targets, owner=self)
        ):
            return
        after = self._sample()
        if after is None or before.data != after.data or before.specs != after.specs:
            return
        self._accept_targets(after, targets)

    def _accept_targets(
        self,
        snapshot: InstallationSnapshot,
        targets: frozenset[ProviderId],
    ) -> None:
        history = self._history_owner()
        catalog = {provider: replace(spec, tree_sha256=None) for provider, spec in SPECS.items()}
        catalog.update(snapshot.specs)
        self.runtime._installation_commit(self, catalog, targets)  # noqa: SLF001 -- Same constructor-bound native owner, never caller DATA.
        accepted = frozenset(targets & snapshot.specs.keys())
        for provider in accepted:
            NativeHistory.accept(history, provider, snapshot)
        final = self._sample()
        if final is None or final.data != snapshot.data or final.specs != snapshot.specs:
            raise InstallationHeldError
        self._retire.difference_update(targets)
        self.runtime._installation_resume(self, catalog, accepted)  # noqa: SLF001 -- Same constructor-bound native owner, never caller DATA.
        current = self.runtime._current_status_owner  # noqa: SLF001 -- Same constructor-bound native owner, never caller DATA.
        if type(current) is CurrentStatusOwner and current._started and not current._closed:  # noqa: SLF001 -- Same constructor-bound native owner, never caller DATA.
            CurrentStatusOwner.poll(current)

    def _record_retired_targets(
        self,
        history: NativeHistory,
        targets: frozenset[ProviderId],
    ) -> None:
        for provider in targets:
            if not self._provider_idle(provider) or not self._server.installation_retired(
                frozenset({provider}),
                owner=self,
            ):
                raise InstallationHeldError
            NativeHistory.retire(history, provider)

    async def _retire_closed_active(self) -> None:
        history = self._history_owner()
        targets = NativeHistory.active_providers(history)
        self.runtime._installation_hold(self, targets)  # noqa: SLF001 -- Same constructor-bound native owner, never caller DATA.
        eligible = frozenset(provider for provider in targets if self._provider_idle(provider))
        sessions = self.runtime._installation_sessions(self, eligible)  # noqa: SLF001 -- Same constructor-bound native owner, never caller DATA.
        if not self._server.installation_quiescent(sessions, owner=self):
            return
        await self._server.retire_installation_sessions(sessions, owner=self)
        self.runtime.check_context_retirement()
        for provider in eligible:
            if self._provider_idle(provider) and self._server.installation_retired(
                frozenset({provider}),
                owner=self,
            ):
                NativeHistory.retire(history, provider)

    def _provider_idle(self, provider: ProviderId) -> bool:
        operations = self.runtime._account_operation_retirement  # noqa: SLF001 -- Same constructor-bound native owner, never caller DATA.
        if type(operations) is not AccountOperationOwner:
            return False
        try:
            AccountOperationOwner.check_provider_idle(operations, provider)
        except AccountOperationHeldError:
            return False
        return self.runtime._installation_quiescent(self, frozenset({provider}))  # noqa: SLF001 -- Same constructor-bound native owner, never caller DATA.

    async def _join_owned_tasks(
        self,
        tasks: tuple[asyncio.Task[None] | asyncio.Task[bool], ...],
    ) -> list[BaseException]:
        if not tasks:
            return []
        joined = asyncio.gather(*tasks, return_exceptions=True)
        while not joined.done():
            try:
                await asyncio.shield(joined)
            except asyncio.CancelledError:
                # Only the retained close task calls here; physical children still join.
                continue
        return [result for result in joined.result() if isinstance(result, BaseException)]

    async def _close_owned(self) -> None:
        tasks = tuple(task for task in (self._task, self._operation) if task is not None)
        failures = await self._join_owned_tasks(tasks)
        try:
            if not failures:
                with suppress(InstallationHeldError):
                    # Genuine busy means no marker, never a cleanup certificate.
                    await self._retire_closed_active()
        finally:
            for task in tasks:
                task.cancel()  # Already joined; cancellation never manufactures retirement.
            self._task = self._operation = None
        if failures:
            first = failures[0]
            for secondary in failures[1:]:
                first.add_note("INSTALLATION_CLOSE_SECONDARY:" + type(secondary).__name__)
            raise first


class _CoreCharterReader:
    """Map the existing bounded IPC refusal to the existing brain admission path."""

    def __init__(self, reader: CharterDigestReader) -> None:
        self._reader = reader

    async def charter_digest(self, *, deadline_ns: int) -> CharterDigest:
        try:
            return await self._reader.charter_digest(deadline_ns=deadline_ns)
        except (LinkFailureError, VerbRefusedError, OSError):
            raise RuntimeRefusedError("CHARTER_OWNER_UNAVAILABLE") from None


class BrainService:
    def __init__(  # noqa: PLR0913 -- Optional owned STATUS component preserves existing constructor callers.
        self,
        runtime: BrainRuntime,
        server: BrainServer,
        journal: BrainJournal,
        log: BrainLog,
        *,
        packs: PackStore | None = None,
        admin: BrainAdmin | None = None,
        settings_file: SettingsFile | None = None,
        status_listener: BrainStatusListener | None = None,
        canary_owner: HumanCanaryOwner | None = None,
        current_status_owner: CurrentStatusOwner | None = None,
    ) -> None:
        if status_listener is not None and (
            type(status_listener) is not BrainStatusListener
            or status_listener.runtime is not runtime
            or status_listener.publisher.journal is not journal
            or status_listener.publisher.clock is not runtime.clock
        ):
            raise RuntimeRefusedError("CORE_STATUS_LISTENER_OWNER_REQUIRED")
        self.runtime, self.server = runtime, server
        self._journal, self._log = journal, log
        if runtime.journal is not journal:
            raise RuntimeRefusedError("CORE_MANAGEMENT_JOURNAL_REQUIRED")
        self.management_results = ManagementReviewResults(journal)
        self.management_result_event = asyncio.Event()
        runtime.bind_management_result_event(self.management_result_event)
        self._packs = packs
        self.order_authorities = (
            None
            if packs is None
            else BrainOrderAuthorities(
                journal,
                packs,
                runtime.clock,
                runtime._specs,  # noqa: SLF001 -- The same actual runtime's provider schema modes.
                current_paper_origin=(
                    None if settings_file is None else settings_file.current_paper_origin
                ),
            )
        )
        self._orders: BrainOrderConsumer | None = None
        self._orders_event = asyncio.Event()
        if self.order_authorities is not None:
            runtime.bind_order_decision_consumer(self.order_authorities.observe_result)
            runtime.bind_decision_consumer(self._decision_published)
        self.admin = admin
        self._settings_file = settings_file
        if settings_file is not None:
            runtime.bind_paper_origin_reader(settings_file.current_paper_origin)
        self._status_listener = status_listener
        if canary_owner is not None:
            if type(canary_owner) is not HumanCanaryOwner or settings_file is None:
                raise RuntimeRefusedError("CANARY_OWNER_UNAVAILABLE")
            HumanCanaryOwner.check_binding(
                canary_owner, runtime, settings_file, canary_owner.contexts
            )
        self._canary = canary_owner
        if current_status_owner is not None:
            if (
                type(current_status_owner) is not CurrentStatusOwner
                or type(server) is not BrainServer
                or status_listener is None
                or current_status_owner.runtime is not runtime
                or current_status_owner.files is not settings_file
                or current_status_owner.contexts is not status_listener.publisher
                or current_status_owner.producer is not status_listener.producer
                or server._current_status_owner is not current_status_owner  # noqa: SLF001 -- Same defining factory/server owner.
            ):
                raise RuntimeRefusedError("CORE_CURRENT_STATUS_OWNER_REQUIRED")
            CurrentStatusOwner.check_binding(current_status_owner)
        self._current_status_owner = current_status_owner
        self._cycle: BrainCycleEngine | None = None
        self._events: EventSubscription | None = None
        self._event_task: asyncio.Task[None] | None = None
        self._closing_task: asyncio.Task[None] | None = None
        self._daily: DailySnapshots | None = None
        self._daily_snapshot_result: DailySnapshotRun | None = None
        self._labels: OrdinaryLabelOwner | None = None
        self._final_labels: FinalLabelProducer | None = None
        self._started = False
        self._cycle_started = False
        self._baselines: BaselineBook | None = None
        self._baseline_maintenance_generation = -1
        self._closed = False
        self.pack_builder: PackBuilder | None = None
        self._exchange_time: OwnedExchangeTime | None = None
        self._installation: _InstallationOwner | None = None

    def bind_charter_reader(self, reader: CharterDigestReader) -> None:
        """Production composition supplies its actual SafeBox reader before start."""
        self.runtime.bind_charter_reader(_CoreCharterReader(reader))

    def _decision_published(self, entry: JournalEntry) -> None:
        """One Runtime callback: dirty the same authority owner, then wake its borrower."""
        if self.order_authorities is not None:
            self.order_authorities.observe_decision(entry)
        if self._orders is not None:
            self._orders.notify(entry)
            self._orders_event.set()

    def bind_orders(self, owner: BrainOrderConsumer) -> None:
        """Bind the actual borrower once, including after legitimate late PAPER startup."""
        if self._orders is not None or self._closed:
            raise RuntimeRefusedError("BRAIN_ORDERS_ALREADY_BOUND_OR_CLOSED")
        owner.require_service_binding(self._journal, self.runtime.clock, self.order_authorities)
        self._orders = owner
        self._orders_event.set()

    def bind_native_orders(
        self,
        bootstrap: ProductionExecutionBootstrap,
        expectancy: EntryExpectancySource,
    ) -> None:
        """Borrow actual Core inputs and source through the existing order lifetime."""
        files, packs, authorities = self._settings_file, self._packs, self.order_authorities
        if files is None or packs is None or authorities is None:
            raise RuntimeRefusedError("BRAIN_ENTRY_OWNER_UNAVAILABLE")
        original_evidence = OriginalDecisionEvidenceReader(self._journal, packs.get)
        prepare = NativeBrainEntryPreparer(
            bootstrap,
            self.runtime,
            files,
            authorities,
            expectancy,
            used_weights=OriginalUsedWeightsProducer(original_evidence),
        )
        self.bind_orders(
            BrainOrderConsumer(
                self._journal,
                self.runtime.clock,
                authorities=authorities,
                load_pack=packs.get,
                bootstrap=bootstrap,
                prepare=prepare,
                original_evidence=original_evidence,
            )
        )

    def begin_close_orders(self) -> None:
        """Seal order admission before the existing financial owners begin quiescence."""
        if self._orders is not None:
            self._orders.close()
        self._orders_event.set()

    async def _advance_orders(self) -> None:
        if not self._closed and self._orders is not None:
            await self._orders.advance()

    async def _next_market_wake(self, events: EventSubscription) -> bool:
        """Two finite waiters, retired before the existing event task continues."""
        market = asyncio.create_task(events.get())
        orders = asyncio.create_task(self._orders_event.wait())
        try:
            done, _pending = await asyncio.wait(
                (market, orders), return_when=asyncio.FIRST_COMPLETED
            )
            if orders in done:
                self._orders_event.clear()
        except BaseException as primary:
            await self._finish_market_waiters((market, orders), primary)
            raise
        await self._finish_market_waiters((market, orders))
        return market.done() and not market.cancelled()

    async def _finish_market_waiters(
        self, tasks: tuple[asyncio.Task[object], ...], primary: BaseException | None = None
    ) -> None:
        cleanup = asyncio.create_task(self._retire_market_waiters(tasks))
        try:
            await BrainRuntime._join_cleanup(cleanup)  # noqa: SLF001 -- Same retained cleanup/cancellation contract, not another worker.
        except BaseException as error:
            if primary is None or primary is error:
                raise
            if isinstance(primary, asyncio.CancelledError):
                raise BaseExceptionGroup("CLEANUP_AND_CANCELLATION", (error, primary)) from None
            raise primary from error

    @staticmethod
    async def _retire_market_waiters(tasks: tuple[asyncio.Task[object], ...]) -> None:
        token = object()
        cancelled = {
            task: task.cancel(token) for task in tasks if not task.done() and not task.cancelling()
        }
        await asyncio.gather(*tasks, return_exceptions=True)
        failures: list[BaseException] = []
        for task in tasks:
            try:
                task.result()
            except BaseException as error:  # noqa: BLE001 -- Raise the same joined errors after every waiter has retired.
                if (
                    cancelled.get(task)
                    and isinstance(error, asyncio.CancelledError)
                    and error.args == (token,)
                    and task.cancelling() == 1
                ):
                    continue
                failures.append(error)
        if len(failures) == 1:
            raise failures[0]
        if failures:
            raise BaseExceptionGroup("BRAIN_MARKET_WAIT_FAILURES", failures)

    async def _market_wake(self, events: EventSubscription) -> bool:
        while not self._closed:
            if await self._next_market_wake(events):
                return True
            await self._advance_orders()
        return False

    @property
    def daily_snapshot_result(self) -> DailySnapshotRun | None:
        """Last immutable daily-run DATA from the existing market notification owner."""
        return self._daily_snapshot_result

    @property
    def ordinary_label_result(self) -> LabelRun | None:
        """Last immutable label pass DATA; no native availability or trading grant."""
        return None if self._labels is None else self._labels.last_run

    @property
    def context_identity_reader(self) -> ContextIdentityReader | None:
        """The same existing Core identity read port, without a new measurement."""
        if self._status_listener is None:
            return None
        return self._status_listener.publisher._identity  # noqa: SLF001 -- Existing factory-bound publisher's actual reader.

    def _bind_installation(self) -> _InstallationOwner:
        if self._installation is not None or self._closed:
            raise RuntimeRefusedError("CORE_INSTALLATION_OWNER_REQUIRED")
        owner = _bind_installation_owner(self.runtime, self.server, self._log)
        self._installation = owner
        return owner

    def bind_market(
        self, hub: object, policy: PackPolicy, exchange_time: OwnedExchangeTime
    ) -> None:
        if self.pack_builder is not None or self._closed:
            raise RuntimeRefusedError("MARKET_ALREADY_BOUND_OR_CLOSED")
        # Native type check belongs to privileged composition, not a caller True.
        if type(hub) is not MarketHub:
            raise RuntimeRefusedError("NATIVE_MARKET_HUB_REQUIRED")
        if isinstance(exchange_time, ObservedExchangeTime):
            self.runtime.bind_timing_observer(exchange_time.observe)
        facts = HubFacts(hub)
        self.pack_builder = PackBuilder(facts, policy)
        self._exchange_time = exchange_time

        def current_mark(symbol: str) -> Decimal | None:
            snapshot = facts.snapshot(symbol)
            if snapshot is None or snapshot.mark is None or not facts.verdict(symbol).gate_open:
                return None
            return snapshot.mark.mark

        if self._settings_file is not None and self._packs is not None:
            if isinstance(exchange_time, ObservedExchangeTime):
                self._baselines = BaselineBook(
                    self._journal,
                    self.runtime.clock,
                    load_pack=self._packs.get,
                    observe=lambda: ExchangeTimingV1.from_owned(exchange_time.observe()),
                    source=HubBaselineSource(hub, self._packs, exchange_time),
                )
            self._cycle = production_cycle(
                self.runtime,
                self._settings_file,
                self.build_pack,
                exchange_time,
                self._packs,
                baselines=self._baselines,
                marks=current_mark,
            )
            self._baselines = self._cycle.baselines
            if isinstance(exchange_time, ObservedExchangeTime):
                self._labels = production_labels(
                    self.runtime, self._settings_file, self._packs, hub, exchange_time
                )
                self._final_labels = FinalLabelProducer(
                    self._journal,
                    self.runtime.clock,
                    load_pack=self._packs.get,
                    source=FinalHubSource(hub, exchange_time),
                    score_book=self._labels._scores,  # noqa: SLF001 -- Borrow the same actual score owner.
                )
                self._daily = production_daily_snapshots(
                    self.runtime, self._settings_file, self._packs, exchange_time
                )
            if self.admin is not None:
                self.admin.bind_cycle_wake(self._cycle.wake)
            # Notifications only wake a fresh owned-clock/Hub read. No event DTO
            # is interpreted as readiness or evidence; queue loss stays counted.
            self._events = hub.subscribe_events(
                (MarketEventKind.HEALTH, MarketEventKind.GLOBAL, MarketEventKind.INVALIDATED),
                None,
                8,
                FeedPolicy.CONFLATE_BY_KEY,
            )
            if self._started:
                self._event_task = asyncio.create_task(self._market_events())

    def build_current_pack(self, symbols: tuple[str, ...]) -> PackBuild:
        if self._closed or self._exchange_time is None:
            raise RuntimeRefusedError("EXCHANGE_CLOCK_OWNER_UNAVAILABLE")
        reading = self._exchange_time.corrected_utc_ns()
        if type(reading) is not int or not 0 <= reading <= MAX_INT64:
            raise RuntimeRefusedError("EXCHANGE_CLOCK_READING_REFUSED")
        return self.build_pack(reading // NS_PER_MS, symbols)

    def build_pack(self, as_of_exch_ms: int, symbols: tuple[str, ...]) -> PackBuild:
        if self._closed or self.pack_builder is None or self._packs is None:
            raise RuntimeRefusedError("PACK_OWNER_UNAVAILABLE")
        result = self.pack_builder.build(as_of_exch_ms, symbols)
        if result.pack is not None:
            self._packs.put(result.pack)
        return result

    async def _market_events(  # noqa: C901, PLR0912 -- One retained task owns initialization, market wakes and their actual failures.
        self, initialized: asyncio.Future[None] | None = None
    ) -> None:
        events, cycle = self._events, self._cycle
        try:
            if events is None or cycle is None:
                raise RuntimeRefusedError("CYCLE_EVENT_OWNER_UNAVAILABLE")  # noqa: TRY301 -- Notify the actual startup waiter before retaining the same task failure.
            if not self._cycle_started:
                if self._labels is not None:
                    await self._labels.advance()
                if self._final_labels is not None and not self._closed:
                    await self._final_labels.advance()
                if self._closed:
                    raise asyncio.CancelledError  # noqa: TRY301 -- Actual service close must stop initialization even if a source swallowed cancellation.
                if self._daily is not None:
                    self._daily_snapshot_result = self._daily.tick()
                await cycle.start()
                self._cycle_started = True
            if initialized is not None and not initialized.done():
                initialized.set_result(None)
            if self._baselines is not None and self._baseline_maintenance_generation < 0:
                await self._baselines.advance()
                self._baseline_maintenance_generation = self._baselines.maintenance_generation
            await self._advance_orders()
            while await self._market_wake(events):
                if self._labels is not None:
                    await self._labels.advance()
                if self._final_labels is not None and not self._closed:
                    await self._final_labels.advance()
                if self._closed:
                    return
                if self._daily is not None:
                    self._daily_snapshot_result = self._daily.tick()
                cycle.wake()
                if self._baselines is not None:
                    generation = self._baselines.maintenance_generation
                    if generation != self._baseline_maintenance_generation:
                        await self._baselines.advance()
                        self._baseline_maintenance_generation = generation
                await self._advance_orders()
        except FeedClosedError as error:
            if initialized is not None and not initialized.done():
                initialized.set_exception(error)
            self._log.emit("brain", state="CYCLE_SOURCE_ENDED", provider_readiness="UNVERIFIED")
            if cycle is not None:
                await cycle.close()
        except BaseException as error:
            if initialized is not None and not initialized.done():
                if isinstance(error, asyncio.CancelledError):
                    initialized.cancel()
                else:
                    initialized.set_exception(error)
            raise

    async def start(self) -> None:
        initialized: asyncio.Future[None] | None = None
        try:
            if self._installation is not None:
                await self._installation.start()
            if self._status_listener is not None:
                await self._status_listener.start()
            await self.runtime.start()
            if self._current_status_owner is not None:
                CurrentStatusOwner.start(self._current_status_owner)
            if self._canary is not None:
                HumanCanaryOwner.start(self._canary)
            await self.server.start()
            self._started = True
            if self._cycle is not None:
                initialized = asyncio.get_running_loop().create_future()
                self._event_task = asyncio.create_task(self._market_events(initialized))
                await asyncio.shield(initialized)
            self._log.emit("brain", state="LINK_LISTENING", provider_readiness="UNVERIFIED")
        except BaseException as primary:
            if initialized is not None:
                if not initialized.done():
                    initialized.cancel()
                elif not initialized.cancelled():
                    # Consume the same observed startup failure on cancellation.
                    initialized.exception()
            try:
                await self.close()
            except BaseException as cleanup:
                if cleanup is primary:
                    raise
                raise primary from cleanup
            raise

    async def close(self) -> None:
        if self._closing_task is None:
            self._closed = True
            self.begin_close_orders()
            if self._labels is not None:
                # Close label admission before cancelling/joining its actual task.
                self._labels.close()
            if self._final_labels is not None:
                self._final_labels.close()
            if self._current_status_owner is not None:
                CurrentStatusOwner.begin_close(self._current_status_owner)
            if self._canary is not None:
                HumanCanaryOwner.close(self._canary)
            if self._installation is not None:
                self._installation.begin_close()  # Close admission before the first shutdown await.
            self.pack_builder = None
            self._exchange_time = None
            if self._events is not None:
                self._events.close()
            task, self._event_task = self._event_task, None
            self._closing_task = asyncio.create_task(self._close_after_admission(task))
        await BrainRuntime._join_cleanup(self._closing_task)  # noqa: SLF001 -- Reuse the existing owned-cleanup join and terminal error/cancellation contract.

    async def _close_after_admission(self, task: asyncio.Task[None] | None) -> None:
        try:
            if task is not None:
                cancel_requested = (
                    task.cancel() if not task.done() and not task.cancelling() else False
                )
                (retired,) = await asyncio.gather(task, return_exceptions=True)
                retired = self._retired_market_error(retired, cancel_requested=cancel_requested)
                if isinstance(retired, BaseException) and not isinstance(
                    retired, asyncio.CancelledError
                ):
                    raise retired  # noqa: TRY301 -- Retain the actual task error and identity through the same cleanup.
        except BaseException as primary:
            try:
                await self._close_admission_components()
            except BaseException as cleanup:
                if cleanup is primary:
                    raise
                raise primary from cleanup
            raise
        else:
            await self._close_admission_components()

    @staticmethod
    def _retired_market_error(
        retired: BaseException | None, *, cancel_requested: bool
    ) -> BaseException | None:
        """Retain the real fault after this owner's expected cancellation only."""
        if (
            cancel_requested
            and isinstance(retired, BaseExceptionGroup)
            and retired.message == "CLEANUP_AND_CANCELLATION"
        ):
            match retired.exceptions:
                case (failure, asyncio.CancelledError()) if not isinstance(
                    failure, asyncio.CancelledError
                ):
                    return failure
        return retired

    async def _close_admission_components(self) -> None:
        """Close active STATUS and installation owners before their shared owners."""
        try:
            if self._current_status_owner is not None:
                await CurrentStatusOwner.close(self._current_status_owner)
        except BaseException as primary:
            try:
                await self._close_installation_components()
            except BaseException as cleanup:
                raise primary from cleanup
            raise
        else:
            await self._close_installation_components()

    async def _close_installation_components(self) -> None:
        try:
            if self._installation is not None:
                await self._installation.close()
        except BaseException as primary:
            try:
                await self._close_components()
            except BaseException as secondary:
                raise primary from secondary
            raise
        else:
            await self._close_components()

    async def _close_components(self) -> None:
        try:
            if self._status_listener is not None:
                await self._status_listener.close()
        finally:
            await self._close_existing_components()

    async def _close_existing_components(self) -> None:
        primary: BaseException | None = None
        try:
            if self._cycle is not None:
                await self._cycle.close()
        except BaseException as error:  # noqa: BLE001 -- Retain the original Cycle failure until every existing owner closes.
            primary = error
        try:
            try:
                await self.runtime.close()
            finally:
                if self.order_authorities is not None:
                    self.order_authorities.close()
                try:
                    await self.server.close()
                finally:
                    try:
                        if self._packs is not None:
                            self._packs.close()
                    finally:
                        try:
                            if self.admin is not None:
                                self.admin.close()
                        finally:
                            self._journal.close()
        except BaseException as cleanup:
            if primary is not None:
                raise primary from cleanup
            raise
        if primary is not None:
            raise primary


def _bind_installation_owner(
    runtime: BrainRuntime,
    server: BrainServer,
    log: BrainLog,
) -> _InstallationOwner:
    owner = _InstallationOwner(runtime, server, log)
    runtime._bind_installation(owner)  # noqa: SLF001 -- Original privileged composition before tasks or sessions.
    server.bind_installation(owner)
    NativeHistory(runtime, server, owner)
    return owner


def _bind_current_status(
    server: BrainServer,
    files: SettingsFile,
    contexts: AccountContextPublisher,
    listener: BrainStatusListener,
    history: NativeHistory,
) -> CurrentStatusOwner:
    owner = CurrentStatusOwner(server.runtime, files, contexts, listener.producer, history)
    server.bind_current_status(owner)
    return owner


def _installation_specs(clock: Clock, log: BrainLog) -> dict[ProviderId, ProviderSpec]:
    # The catalog validates existing HUMAN models. It supplies no installed tree,
    # including if a future compiled catalog contains a desired release pin.
    catalog = {provider: replace(spec, tree_sha256=None) for provider, spec in SPECS.items()}
    try:
        observed = installed_specs(clock, max_age_ms=_INSTALLATION_MAX_AGE_MS)
    except InstallationUnavailableError:
        log.emit("brain", state="INSTALLATION_UNAVAILABLE", provider_readiness="UNVERIFIED")
    else:
        catalog.update(observed)
    return catalog


class _CoreContextIdentityReader:
    """Fixed Core native measurements; no caller namespace or verification flag."""

    def measure(self) -> ContextIdentity:
        return ContextIdentity(installation_boot_id(), installation_clock_domain())


def production_brain(  # noqa: PLR0915 -- Keep the actual factory's resource construction and retirement in one scope.
    settings: Settings, clock: Clock, log: BrainLog
) -> BrainService:
    group = _native_group()
    policy, models = snapshot(settings)
    specs = _installation_specs(clock, log)
    brain_directory = _private_child(settings.bootstrap.data_path(), "brain")
    directory = _private_child(brain_directory, "journal")
    journal = BrainJournal.open(directory, clock, state_digest=provider_state_digest)
    packs = None
    settings_file = None
    try:
        packs = PackStore(_private_child(brain_directory, "packs"))
        runtime = BrainRuntime(
            journal,
            clock,
            policy,
            specs,
            models,
            prompt_guard=looks_like_prompt_secret,
            output_guard=brain_output_has_secret,
            charter_hash=None,
        )
        contexts = AccountContextPublisher(journal, clock, _CoreContextIdentityReader())
        contexts.recover_logins()
        contexts.recover_statuses()
        runtime.bind_login_contexts(contexts)
        runtime.bind_status_contexts(contexts)
        invocations = CoreInvocationProducer(journal, clock, publisher=contexts)
        runtime.bind_invocations(invocations)
        settings_file = SettingsFile(brain_directory, journal, settings)
        admin = BrainAdmin(settings, runtime, settings_file, contexts=contexts)
        canary = HumanCanaryOwner(runtime, settings_file, contexts, invocations)
        admin.bind_canary(canary)
        server = BrainServer(runtime, path=_BRAIN_SOCKET, socket_gid=group)
        status_listener = BrainStatusListener(
            runtime, contexts, timeout_ms=REQUEST_TIMEOUT_S * 1000
        )
        installation = _bind_installation_owner(runtime, server, log)
        history = installation._history_owner()  # noqa: SLF001 -- Same actual factory-bound native owner/history.
        current_status = _bind_current_status(
            server, settings_file, contexts, status_listener, history
        )
        service = BrainService(
            runtime,
            server,
            journal,
            log,
            packs=packs,
            admin=admin,
            settings_file=settings_file,
            status_listener=status_listener,
            canary_owner=canary,
            current_status_owner=current_status,
        )
        service._installation = installation  # noqa: SLF001 -- Same early factory-bound native owner; no reconstruction or adoption.
        operations = AccountOperationOwner(runtime, contexts)
        try:
            operations.recover()
        except (OSError, RuntimeRefusedError) as error:
            # Missing/unavailable OPTIONAL operation category holds this capability
            # only. Journal corruption/broken ownership is not caught here.
            log.emit("brain", account_operation="HELD", error_type=type(error).__name__)
        runtime.bind_account_operation_retirement(operations)
        admin.bind_account_operations(operations)
        status_listener.rpc.bind_account_operations(operations)
        installation.initialize()
    except BaseException:
        try:
            if packs is not None:
                packs.close()
        finally:
            try:
                if settings_file is not None:
                    settings_file.close()
            finally:
                journal.close()
        raise
    else:
        return service


def bind_market(
    service: BrainService, settings: Settings, hub: object, exchange_time: OwnedExchangeTime
) -> None:
    service.bind_market(
        hub,
        PackPolicy(tuple(_value(settings, key) for key in PACK_BAR_KEYS.values())),
        exchange_time,
    )
