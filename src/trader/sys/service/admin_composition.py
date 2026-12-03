"""E17 deferred read-only AdminApi on the Core service's already-opened Store owner.

The production factory owns the existing safety lifetime, never a second writer. CoreServer
continues to own its endpoint/clients; run_service's existing stack closes it before
its Store. Absent execution/control/risk/reconciliation producers remain unavailable.
live.status and risk.status are served only from an actual AuthorityState and the actual
native DurableRiskPublication of this same Store, when their owners pass them in.
"""

import asyncio
import inspect
import os
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from trader.admin.api.api import (
    AdminApi,
    AdminApiError,
    AdminPorts,
    LimitsWriter,
    ReconResolver,
    RiskResumer,
)
from trader.admin.api.portal_accounts import PortalAccountReadApi
from trader.admin.api.portal_learning import PortalLearningDispatcher, PortalLearningReadApi
from trader.admin.api.portal_promotion import PortalPromotionDispatcher, PortalPromotionReadApi
from trader.admin.api.portal_recovery import PortalRecoveryDispatcher, PortalRecoveryReadApi
from trader.config.settings import Settings
from trader.execution.ejournal import StateDirectory
from trader.learn.view import LearningCenter
from trader.risk.inputs import ceiling_bound_limit_keys
from trader.store.errors import StoreError
from trader.store.migrate import MigrationError
from trader.store.repos.learn_view import LearnViewRepository
from trader.store.repos.portal_accounts import PortalAccountRepository
from trader.store.repos.portal_recovery import PortalRecoveryRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.control.actions import ControlDesk
from trader.sys.control.authority import AuthorityState, VoidReason
from trader.sys.service.admin_reads import IntegrityObserver, SchemaReads, StoreAdminReads
from trader.sys.service.admin_wiring import StoreControlAudit
from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
from trader.sys.service.native_risk_reads import NativeRiskReads
from trader.sys.service.promotion_reads import original_promotion_catalogue
from trader.sys.service.retained_job import RetainedJob
from trader.sys.service.risk_wiring import DurableRiskPublication
from trader.sys.service.runtime_inputs import RuntimeInputsPendingError
from trader.sys.service.safety_boot import prepare_existing
from trader.sys.service.safety_runtime import EMERGENCY_DIRECTORY, SafetyRuntime
from trader.sys.service.server import CoreServer, PortalAccountDispatcher, PublicMarketHub
from trader_domain.admin_wire import (
    AdminReply,
    AdminRequest,
    AdminVerb,
    PortalRefusalCode,
    RefusalCode,
    RefusedReply,
    peer_may,
)
from trader_domain.clock import NS_PER_MS
from trader_domain.exec_journal import SinkFailureError
from trader_domain.health_wire import CoreHealth
from trader_domain.portal_account_wire import (
    AccountReadRefusedV2,
    AccountReadRequestV2,
    AccountReadResponseV2,
)
from trader_domain.portal_learning_wire import (
    LearningReadRefusedV2,
    LearningReadRequestV2,
    LearningReadResponseV2,
)
from trader_domain.portal_promotion_wire import (
    PromotionReadRefusedV2,
    PromotionReadRequestV2,
    PromotionReadResponseV2,
)
from trader_domain.portal_recovery_wire import (
    RecoveryReadRefusedV2,
    RecoveryReadRequestV2,
    RecoveryReadResponseV2,
)

if TYPE_CHECKING:
    from trader.store.writer_thread import WriterThread
    from trader_domain.promotion_catalogue_port import PromotionCatalogueReadPort


def _async_method(port: object, name: str) -> bool:
    return inspect.iscoroutinefunction(getattr(port, name, None))


@dataclass(frozen=True, slots=True, kw_only=True)
class AdminControls:
    """The actual owners of the E17 effect verbs, passed in by their composition root.

    Carrying them grants nothing: AdminApi keeps the peer matrix, the safe-box moves
    (EDIT_ON_SAFE_BOX_PAGE), audit-first and EFFECT_BUDGET_NS. A None field keeps its verbs
    UNAVAILABLE with no audit row. Nothing here builds a desk, resumer, limits writer,
    reconciliation resolver or run id.
    """

    desk: ControlDesk | None = None
    resumer: RiskResumer | None = None
    limits: LimitsWriter | None = None
    recon: ReconResolver | None = None
    run_id: Callable[[], str] | None = None

    def __post_init__(self) -> None:
        if self.desk is not None and type(self.desk) is not ControlDesk:
            raise AdminApiError("ADMIN_CONTROL_DESK_EXACT_REQUIRED")
        if self.resumer is not None and not _async_method(self.resumer, "resume_human"):
            raise AdminApiError("ADMIN_CONTROL_RESUMER_PORT_REQUIRED")
        if self.limits is not None and not _async_method(self.limits, "set_limit"):
            raise AdminApiError("ADMIN_CONTROL_LIMITS_PORT_REQUIRED")
        if self.recon is not None and (
            not callable(getattr(self.recon, "resolve", None))
            or _async_method(self.recon, "resolve")
        ):
            # AdminApi calls recon.resolve synchronously.
            raise AdminApiError("ADMIN_CONTROL_RECON_PORT_REQUIRED")
        if self.run_id is not None and not callable(self.run_id):
            raise AdminApiError("ADMIN_CONTROL_RUN_ID_CALLABLE_REQUIRED")


def compose_admin(
    store: ExecutionStoreRuntime,
    *,
    authority: AuthorityState | None = None,
    publication: DurableRiskPublication | None = None,
    integrity: IntegrityObserver | None = None,
    controls: AdminControls | None = None,
    schemas: SchemaReads | None = None,
) -> AdminApi:
    """Compose only after open_writer; no LVA/run id or effect port is fabricated.

    ``controls`` carries the actual effect owners; a desk must void the SAME AuthorityState
    that live.status reads, so it needs ``authority`` and must have been built on it.
    """
    if type(store) is not ExecutionStoreRuntime:
        raise ValueError("Admin composition needs the actual execution Store runtime")
    if schemas is not None and schemas.runtime is not store:
        raise AdminApiError("ADMIN_SCHEMA_RUNTIME_REQUIRED")
    if controls is not None and type(controls) is not AdminControls:
        raise ValueError("Admin composition needs exact AdminControls")
    if (
        controls is not None
        and controls.desk is not None
        # Identity read of the desk's own AuthorityState; nothing is changed.
        and (authority is None or controls.desk.authority is not authority)
    ):
        raise AdminApiError("ADMIN_DESK_AUTHORITY_MISMATCH")
    owner = store.core_writer
    risk = None if publication is None else NativeRiskReads(store, publication)
    return AdminApi(
        AdminPorts(
            reads=StoreAdminReads(
                owner,
                timeout_ms=store.journal_timeout_ms,
                authority=authority,
                risk=risk,
                integrity=integrity,
                schemas=schemas,
            ),
            audit=StoreControlAudit(owner, timeout_ms=store.journal_timeout_ms),
            desk=None if controls is None else controls.desk,
            resumer=None if controls is None else controls.resumer,
            limits=None if controls is None else controls.limits,
            recon=None if controls is None else controls.recon,
            run_id=None if controls is None else controls.run_id,
            safebox_keys=ceiling_bound_limit_keys(),
            mono_ns=store.clock.monotonic_ns,
        )
    )


class SafetyLifetimeRevokedError(RuntimeError):
    """The same completed metadata task cannot lend its retired native owner."""


@dataclass(frozen=True, slots=True)
class _SafetySnapshot:
    owner: SafetyRuntime
    authority: AuthorityState
    api: AdminApi


type PromotionCatalogueFactory = Callable[[WriterThread], PromotionCatalogueReadPort]


class _AdminLifetime:
    """One service-owned handler; snapshots are complete original compositions.

    Publication is loop-local. Blocking construction/void/close remain retained
    native jobs, and the service drains this owner before Store/key disposal.
    Nothing in this metadata lifetime supplies an effect port or entry approval.
    """

    def __init__(
        self,
        store: ExecutionStoreRuntime,
        settings: Settings,
        bootstrap: ProductionExecutionBootstrap,
        halted: asyncio.Event,
        *,
        promotion_catalogue_factory: PromotionCatalogueFactory | None = None,
    ) -> None:
        self._store, self._settings = store, settings
        self._clock = store.clock
        self._writer: WriterThread | None = None
        self._bootstrap, self._halted = bootstrap, halted
        self._api: AdminApi | None = None
        self._accounts: PortalAccountDispatcher | None = None
        self._learning: PortalLearningDispatcher | None = None
        self._recovery: PortalRecoveryDispatcher | None = None
        self._promotion: PortalPromotionDispatcher | None = None
        self._promotion_factory = promotion_catalogue_factory
        self._publication: DurableRiskPublication | None = None
        self._safety: _SafetySnapshot | None = None
        self._safety_owner: SafetyRuntime | None = None
        self._withdrawn = self._closing = self._integrity_failed = False
        self._jobs: list[RetainedJob[object]] = []
        self._schemas = SchemaReads(store)
        self._retirement: asyncio.Task[None] | None = None
        self._startup = asyncio.create_task(self._prepare())
        self._startup.add_done_callback(self._observed)

    def _current(self) -> bool:
        return (
            not self._withdrawn
            and not self._closing
            and not self._halted.is_set()
            and not self._bootstrap.closed_now()
            and self._bootstrap.metadata_publication() is self._publication
            and self._store.clock is self._clock
            and not self._store._closed  # noqa: SLF001 -- No-I/O native owner observation.
            and self._store._core is self._writer  # noqa: SLF001 -- Original captured native owner.
            and self._writer is not None
            and not self._writer.closed
            and (
                self._safety is None
                or (
                    not self._safety.owner._closed  # noqa: SLF001 -- Owned safety lifetime, no property/Writer call.
                    and self._safety.owner._control._authority is self._safety.authority  # noqa: SLF001 -- Original captured authority, not caller DATA.
                )
            )
        )

    async def handle_account_v2(
        self, uid: int, request: AccountReadRequestV2
    ) -> AccountReadResponseV2:
        accounts = self._accounts
        if self._api is None or accounts is None or not self._current():
            return AccountReadRefusedV2(
                v=2,
                request_id=request.request_id,
                verb="refused",
                code=PortalRefusalCode.UNAVAILABLE,
                detail="SOURCE_UNAVAILABLE",
            )
        # The dispatcher owns the one deadline in this original Store's Clock.
        reply = await accounts.handle_account_v2(uid, request)
        if not self._current():
            return AccountReadRefusedV2(
                v=2,
                request_id=request.request_id,
                verb="refused",
                code=PortalRefusalCode.UNAVAILABLE,
                detail="SOURCE_UNAVAILABLE",
            )
        return reply

    async def handle_learning_v2(
        self, uid: int, request: LearningReadRequestV2
    ) -> LearningReadResponseV2:
        learning = self._learning
        if self._api is None or learning is None or not self._current():
            return LearningReadRefusedV2(
                v=2,
                request_id=request.request_id,
                verb="refused",
                code=PortalRefusalCode.UNAVAILABLE,
                detail="SOURCE_UNAVAILABLE",
            )
        reply = await learning.handle_learning_v2(uid, request)
        if not self._current():
            return LearningReadRefusedV2(
                v=2,
                request_id=request.request_id,
                verb="refused",
                code=PortalRefusalCode.UNAVAILABLE,
                detail="SOURCE_UNAVAILABLE",
            )
        return reply

    async def handle_recovery_v2(
        self, uid: int, request: RecoveryReadRequestV2
    ) -> RecoveryReadResponseV2:
        recovery = self._recovery
        if self._api is None or recovery is None or not self._current():
            return self._recovery_unavailable(request)
        reply = await recovery.handle_recovery_v2(uid, request)
        return reply if self._current() else self._recovery_unavailable(request)

    @staticmethod
    def _recovery_unavailable(request: RecoveryReadRequestV2) -> RecoveryReadRefusedV2:
        return RecoveryReadRefusedV2(
            v=2,
            request_id=request.request_id,
            verb="refused",
            request_verb="recovery.observations",
            book="PAPER",
            code=PortalRefusalCode.UNAVAILABLE,
            detail="SOURCE_UNAVAILABLE",
        )

    async def handle_promotion_v2(
        self, uid: int, request: PromotionReadRequestV2
    ) -> PromotionReadResponseV2:
        promotion = self._promotion
        if self._api is None or promotion is None or not self._current():
            return self._promotion_unavailable(request)
        reply = await promotion.handle_promotion_v2(uid, request)
        return reply if self._current() else self._promotion_unavailable(request)

    @staticmethod
    def _promotion_unavailable(request: PromotionReadRequestV2) -> PromotionReadRefusedV2:
        return PromotionReadRefusedV2(
            v=2,
            request_id=request.request_id,
            verb="refused",
            request_verb="promotion.catalogue",
            code=PortalRefusalCode.UNAVAILABLE,
            detail="SOURCE_UNAVAILABLE",
        )

    def _observed(self, task: asyncio.Task[None]) -> None:
        if task.cancelled() or task.exception() is not None:
            self._api = None
            self._withdrawn = True
            self._bootstrap.revoke()
            self._halted.set()

    async def _native(self, operation: Callable[[], object]) -> object:
        wait = self._bootstrap.observation_wait_ms
        job = RetainedJob[object](self._store.clock, wait_ms=wait)
        self._jobs.append(job)
        job.start(operation, deadline_ns=self._store.clock.monotonic_ns() + wait * 1_000_000)
        return await job.quiesce()

    async def _prepare(self) -> None:  # noqa: C901 -- One original metadata/Safety task, held native custody and publication barriers.
        self._publication = self._bootstrap.metadata_publication()

        def initial_snapshot() -> AdminApi:
            self._writer = self._store.core_writer
            if self._writer.clock is not self._clock:
                raise TypeError("ADMIN_NATIVE_CLOCK_CHANGED")
            self._accounts = PortalAccountDispatcher(
                PortalAccountReadApi(
                    PortalAccountRepository(
                        self._writer, timeout_ms=self._store.journal_timeout_ms
                    ),
                    integrity=self.integrity_failed,
                ),
                request_wait_ns=self._store.journal_timeout_ms * NS_PER_MS,
            )
            self._learning = PortalLearningDispatcher(
                PortalLearningReadApi(
                    LearningCenter(LearnViewRepository(self._writer)),
                    integrity=self.integrity_failed,
                ),
                request_wait_ns=self._store.journal_timeout_ms * NS_PER_MS,
            )
            self._recovery = PortalRecoveryDispatcher(
                PortalRecoveryReadApi(
                    PortalRecoveryRepository(
                        self._writer, timeout_ms=self._store.journal_timeout_ms
                    ),
                    integrity=self.integrity_failed,
                ),
                request_wait_ns=self._store.journal_timeout_ms * NS_PER_MS,
            )
            self._promotion = PortalPromotionDispatcher(
                PortalPromotionReadApi(
                    None
                    if self._promotion_factory is None
                    else self._promotion_factory(self._writer),
                    clock=self._clock,
                    integrity=self.integrity_failed,
                ),
                request_wait_ns=self._store.journal_timeout_ms * NS_PER_MS,
            )
            return compose_admin(
                self._store,
                publication=self._publication,
                integrity=self.integrity_failed,
                schemas=self._schemas,
            )

        result = await self._native(initial_snapshot)
        if type(result) is not AdminApi:
            raise TypeError("ADMIN_NATIVE_SNAPSHOT_REQUIRED")
        if not self._current():
            return
        self._api = result

        # Optional safety is independently opened after public reads are bound.
        # Missing existing state is not provisioned and grants no authority.
        def open_safety() -> _SafetySnapshot | None:
            # StateDirectory normalizes missing/unsafe OSErrors. Observe ONLY
            # genuine absent child while its original native parent is held;
            # every existing/partial/corrupt/foreign failure must propagate.
            directory = EMERGENCY_DIRECTORY
            with closing(StateDirectory(directory.parent, os.geteuid())) as parent:
                try:
                    named = os.stat(directory.name, dir_fd=parent.fd, follow_symlinks=False)
                except FileNotFoundError:
                    parent.check()
                    try:
                        os.stat(directory.name, dir_fd=parent.fd, follow_symlinks=False)
                    except FileNotFoundError:
                        parent.check()
                        return None
                    raise SinkFailureError("SAFETY_ABSENCE_CHANGED") from None
                with closing(StateDirectory(directory, os.geteuid())) as existing:
                    if existing.identity != (named.st_dev, named.st_ino):
                        raise SinkFailureError("SAFETY_DIRECTORY_CHANGED")
                    parent.check()
                    with self._store.startup_refusals():
                        prepare_existing(self._settings, self._store, directory)
                        safety = SafetyRuntime.open_existing(self._settings, self._store, directory)
                        # Capture physical ownership before ANY fallible validation
                        # or held-FD cleanup. Failure cannot orphan a late open.
                        self._safety_owner = safety
                    parent.check()
                    existing.check()
                    if safety._emergency._directory.identity != existing.identity:  # noqa: SLF001 -- Compare the ORIGINAL opened Safety owner's held directory.
                        raise SinkFailureError("SAFETY_OPENED_DIRECTORY_CHANGED")
                    authority = safety.control.authority
                    api = compose_admin(
                        self._store,
                        authority=authority,
                        publication=self._publication,
                        integrity=self.integrity_failed,
                        schemas=self._schemas,
                    )
                    return _SafetySnapshot(safety, authority, api)

        result = await self._native(open_safety)
        if result is not None:
            if type(result) is not _SafetySnapshot:
                raise TypeError("ADMIN_NATIVE_SAFETY_SNAPSHOT_REQUIRED")
            self._safety = result
            if self._current():
                self._api = result.api

    async def require_execution_safety(self) -> SafetyRuntime:
        """Borrow the SAME native owner; pending/error cannot release execution.

        A cancelled observer cannot cancel the original classification/open job.
        Missing state is typed unavailable, never provisioned or declared safe.
        """
        await asyncio.shield(self._startup)
        if not self._current():
            raise SafetyLifetimeRevokedError("ADMIN_SAFETY_LIFETIME_REVOKED")
        snapshot = self._safety
        if snapshot is None:
            raise RuntimeInputsPendingError("NATIVE_SAFETY_OWNER_UNAVAILABLE")
        return snapshot.owner

    def integrity_failed(self, verb: str) -> None:
        # Called by the original read verifier, on this service loop. This is
        # immediate restrictive withdrawal, NOT durable void or physical reap.
        if verb not in (
            "orders.list",
            "fills.list",
            "journal.tail",
            "risk.status",
            "release.schemas",
            "account.balances",
            "account.income",
            "account.fills",
            "account.orders",
            "learn.status",
            "recovery.observations",
            "promotion.catalogue",
        ):
            raise ValueError("ADMIN_INTEGRITY_VERB_REFUSED")
        self._integrity_failed = self._withdrawn = True
        self._api = None
        self._bootstrap.revoke()
        self._halted.set()
        self._start_retirement()

    async def handle(self, uid: int, request: AdminRequest) -> AdminReply:
        api = self._api
        if api is None or not self._current():
            return RefusedReply(
                v=1,
                request_id=request.request_id,
                verb="refused",
                code=(
                    RefusalCode.UNAVAILABLE
                    if type(uid) is int and peer_may(AdminVerb(request.verb), uid)
                    else RefusalCode.PEER_REFUSED
                ),
            )
        return await api.handle(uid, request)

    def _close_promotion(self) -> None:
        if self._promotion is not None:
            self._promotion.close()

    def _start_retirement(self) -> asyncio.Task[None]:
        self._closing = self._withdrawn = True
        self._close_promotion()
        self._api = None
        if self._retirement is None:
            self._retirement = asyncio.create_task(self._retire())
            self._retirement.add_done_callback(self._retirement_observed)
        return self._retirement

    @staticmethod
    def _retirement_observed(task: asyncio.Task[None]) -> None:
        if not task.cancelled():
            task.exception()

    async def _retire(self) -> None:
        failures: list[BaseException] = []
        try:
            await asyncio.shield(self._startup)
        except BaseException as error:  # noqa: BLE001 -- Attempt independent physical retirements and preserve every failure.
            failures.append(error)
        # Startup may have completed its original native construction after withdrawal.
        self._close_promotion()
        safety = self._safety_owner
        snapshot = self._safety
        if safety is not None:

            def retire_safety() -> None:
                errors: list[BaseException] = []
                if self._integrity_failed:
                    try:
                        authority = (
                            safety.control.authority if snapshot is None else snapshot.authority
                        )
                        authority.void(VoidReason.AUDIT_FAILURE, actor="SYSTEM")
                    except BaseException as error:  # noqa: BLE001 -- Attempt independent physical retirements and preserve every failure.
                        errors.append(error)
                try:
                    safety.close()
                except BaseException as error:  # noqa: BLE001 -- Attempt independent physical retirements and preserve every failure.
                    errors.append(error)
                if errors:
                    raise BaseExceptionGroup("ADMIN_SAFETY_RETIREMENT_FAILED", errors)

            try:
                await self._native(retire_safety)
            except BaseException as error:  # noqa: BLE001 -- Attempt independent physical retirements and preserve every failure.
                failures.append(error)
        retirees: tuple[SchemaReads | RetainedJob[object], ...] = (self._schemas, *self._jobs)
        for job in retirees:
            try:
                await job.reap()
            except BaseException as error:  # noqa: BLE001 -- Attempt independent physical retirements and preserve every failure.
                failures.append(error)
        if failures:
            raise BaseExceptionGroup("ADMIN_METADATA_RETIREMENT_UNCONFIRMED", failures)

    async def reap(self) -> None:
        await asyncio.shield(self._start_retirement())


class AdminServerFactory:
    """Same injected ServerFactory call shape, deferred until the native writer is open."""

    def __init__(
        self,
        store: ExecutionStoreRuntime,
        *,
        settings: Settings | None = None,
        bootstrap: ProductionExecutionBootstrap | None = None,
        promotion_catalogue_factory: PromotionCatalogueFactory
        | None = original_promotion_catalogue,
    ) -> None:
        if type(store) is not ExecutionStoreRuntime:
            raise ValueError("Admin server factory needs the actual execution Store runtime")
        if bootstrap is not None and (
            type(bootstrap) is not ProductionExecutionBootstrap
            or bootstrap._store is not store  # noqa: SLF001 -- Actual consumed service owner.
            or settings is not bootstrap._settings  # noqa: SLF001 -- Actual consumed service owner.
        ):
            raise TypeError("ADMIN_NATIVE_BOOTSTRAP_REQUIRED")
        if promotion_catalogue_factory is not None and not callable(promotion_catalogue_factory):
            raise TypeError("the original native promotion catalogue factory must be callable")
        self._store, self._settings = store, settings
        self._bootstrap = bootstrap
        self._promotion_catalogue_factory = promotion_catalogue_factory
        self._halted: asyncio.Event | None = None
        self._lifetime: _AdminLifetime | None = None

    def bind_lifetime(self, halted: asyncio.Event) -> None:
        if self._bootstrap is None or self._halted is not None or type(halted) is not asyncio.Event:
            raise TypeError("ADMIN_SERVICE_LIFETIME_BINDING_REQUIRED")
        self._halted = halted

    async def require_execution_safety(
        self,
        bootstrap: ProductionExecutionBootstrap,
    ) -> SafetyRuntime:
        if self._bootstrap is not bootstrap or self._lifetime is None:
            raise TypeError("ADMIN_EXECUTION_LIFETIME_CHANGED")
        return await self._lifetime.require_execution_safety()

    async def reap(self) -> None:
        if self._lifetime is not None:
            await self._lifetime.reap()

    def __call__(
        self,
        hub: PublicMarketHub,
        health: Callable[[], CoreHealth],
        *,
        path: Path,
        socket_gid: int,
        allowed_uids: frozenset[int],
    ) -> CoreServer:
        if self._bootstrap is not None:
            if self._settings is None or self._halted is None or self._lifetime is not None:
                raise RuntimeError("ADMIN_NATIVE_SERVICE_LIFETIME_REQUIRED")
            lifetime = _AdminLifetime(
                self._store,
                self._settings,
                self._bootstrap,
                self._halted,
                promotion_catalogue_factory=self._promotion_catalogue_factory,
            )
            self._lifetime = lifetime
            return CoreServer(
                hub,
                health,
                path=path,
                socket_gid=socket_gid,
                allowed_uids=allowed_uids,
                admin=lifetime,
                portal_accounts=lifetime,
                portal_learning=lifetime,
                portal_recovery=lifetime,
                portal_promotion=lifetime,
            )
        safety = None
        if self._settings is not None:
            try:
                with self._store.startup_refusals():
                    prepare_existing(self._settings, self._store, EMERGENCY_DIRECTORY)
                    safety = SafetyRuntime.open_existing(
                        self._settings, self._store, EMERGENCY_DIRECTORY
                    )
            except (
                OSError,
                ValueError,
                SinkFailureError,
                StoreError,
                MigrationError,
            ):
                # Public health/reads survive; no safety authority is composed.
                observed_health = health

                def held_health() -> CoreHealth:
                    return observed_health().model_copy(update={"preflight_state": "SAFETY_HELD"})

                health = held_health
        try:
            authority = before = None
            if safety is not None:
                authority = safety.control.authority
                before = authority.end_lifetime
            admin = compose_admin(self._store, authority=authority)
            server = CoreServer(
                hub,
                health,
                path=path,
                socket_gid=socket_gid,
                allowed_uids=allowed_uids,
                admin=admin,
            )
            if safety is not None:
                server.own_shutdown(safety.close, before=before)
        except BaseException:
            if safety is not None:
                safety.close()
            raise
        else:
            return server
