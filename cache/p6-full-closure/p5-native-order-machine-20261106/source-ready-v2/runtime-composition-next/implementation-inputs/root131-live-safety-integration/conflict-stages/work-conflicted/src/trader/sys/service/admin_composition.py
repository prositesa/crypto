"""E17 deferred read-only AdminApi on the Core service's already-opened Store owner.

The production factory owns the existing safety lifetime, never a second writer. CoreServer
continues to own its endpoint/clients; run_service's existing stack closes it before
its Store. Absent execution/control/risk/reconciliation producers remain unavailable.
live.status and risk.status are served only from an actual AuthorityState and the actual
native DurableRiskPublication of this same Store, when their owners pass them in.
"""

from collections.abc import Callable
from pathlib import Path

from trader.admin.api.api import AdminApi, AdminPorts
from trader.config.settings import Settings
from trader.risk.inputs import ceiling_bound_limit_keys
from trader.store.errors import StoreError
from trader.store.migrate import MigrationError
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.control.authority import AuthorityState
<<<<<<< HEAD
from trader.sys.service.admin_reads import IntegrityObserver, StoreAdminReads
from trader.sys.service.admin_wiring import StoreControlAudit
from trader.sys.service.native_risk_reads import NativeRiskReads
from trader.sys.service.risk_wiring import DurableRiskPublication
=======
from trader.sys.service.admin_reads import StoreAdminReads
from trader.sys.service.admin_wiring import StoreControlAudit
from trader.sys.service.safety_boot import prepare_existing
from trader.sys.service.safety_runtime import EMERGENCY_DIRECTORY, SafetyRuntime
>>>>>>> 8bc0a96ed397ee34605542d6b701c1c892122429
from trader.sys.service.server import CoreServer, PublicMarketHub
from trader_domain.exec_journal import SinkFailureError
from trader_domain.health_wire import CoreHealth


def compose_admin(
<<<<<<< HEAD
    store: ExecutionStoreRuntime,
    *,
    authority: AuthorityState | None = None,
    publication: DurableRiskPublication | None = None,
    integrity: IntegrityObserver | None = None,
=======
    store: ExecutionStoreRuntime, *, authority: AuthorityState | None = None
>>>>>>> 8bc0a96ed397ee34605542d6b701c1c892122429
) -> AdminApi:
    """Compose only after open_writer; no LVA/run id or effect port is fabricated."""
    if type(store) is not ExecutionStoreRuntime:
        raise ValueError("Admin composition needs the actual execution Store runtime")
    owner = store.core_writer
    risk = None if publication is None else NativeRiskReads(store, publication)
    return AdminApi(
        AdminPorts(
<<<<<<< HEAD
            reads=StoreAdminReads(
                owner,
                timeout_ms=store.journal_timeout_ms,
                authority=authority,
                risk=risk,
                integrity=integrity,
            ),
=======
            reads=StoreAdminReads(owner, timeout_ms=store.journal_timeout_ms, authority=authority),
>>>>>>> 8bc0a96ed397ee34605542d6b701c1c892122429
            audit=StoreControlAudit(owner, timeout_ms=store.journal_timeout_ms),
            desk=None,
            resumer=None,
            limits=None,
            recon=None,
            run_id=None,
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
