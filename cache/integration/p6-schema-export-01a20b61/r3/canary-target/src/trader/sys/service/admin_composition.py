"""E17 deferred read-only AdminApi on the Core service's already-opened Store owner.

The production factory owns the existing safety lifetime, never a second writer. CoreServer
continues to own its endpoint/clients; run_service's existing stack closes it before
its Store. Absent execution/control/risk/reconciliation producers remain unavailable.
live.status and risk.status are served only from an actual AuthorityState and the actual
native DurableRiskPublication of this same Store, when their owners pass them in.
"""

import inspect
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from trader.admin.api.api import (
    AdminApi,
    AdminApiError,
    AdminPorts,
    LimitsWriter,
    ReconResolver,
    RiskResumer,
)
from trader.config.settings import Settings
from trader.risk.inputs import ceiling_bound_limit_keys
from trader.store.errors import StoreError
from trader.store.migrate import MigrationError
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.control.actions import ControlDesk
from trader.sys.control.authority import AuthorityState
from trader.sys.service.admin_reads import IntegrityObserver, SchemaReads, StoreAdminReads
from trader.sys.service.admin_wiring import StoreControlAudit
from trader.sys.service.native_risk_reads import NativeRiskReads
from trader.sys.service.risk_wiring import DurableRiskPublication
from trader.sys.service.safety_boot import prepare_existing
from trader.sys.service.safety_runtime import EMERGENCY_DIRECTORY, SafetyRuntime
from trader.sys.service.server import CoreServer, PublicMarketHub
from trader_domain.exec_journal import SinkFailureError
from trader_domain.health_wire import CoreHealth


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


class AdminServerFactory:
    """Same injected ServerFactory call shape, deferred until the native writer is open."""

    def __init__(self, store: ExecutionStoreRuntime, *, settings: Settings | None = None) -> None:
        if type(store) is not ExecutionStoreRuntime:
            raise ValueError("Admin server factory needs the actual execution Store runtime")
        self._store, self._settings = store, settings

    def __call__(
        self,
        hub: PublicMarketHub,
        health: Callable[[], CoreHealth],
        *,
        path: Path,
        socket_gid: int,
        allowed_uids: frozenset[int],
    ) -> CoreServer:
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
