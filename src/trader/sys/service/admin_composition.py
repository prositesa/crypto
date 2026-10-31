"""E17 deferred read-only AdminApi on the Core service's already-opened Store owner.

The factory owns no second writer, market runtime or authorization state. CoreServer
continues to own its endpoint/clients; run_service's existing stack closes it before
its Store. Absent execution/control/risk/reconciliation producers remain unavailable.
"""

from collections.abc import Callable
from pathlib import Path

from trader.admin.api.api import AdminApi, AdminPorts
from trader.risk.inputs import ceiling_bound_limit_keys
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service.admin_reads import StoreAdminReads
from trader.sys.service.admin_wiring import StoreControlAudit
from trader.sys.service.server import CoreServer, PublicMarketHub
from trader_domain.health_wire import CoreHealth


def compose_admin(store: ExecutionStoreRuntime) -> AdminApi:
    """Compose only after open_writer; no LVA/run id or effect port is fabricated."""
    if type(store) is not ExecutionStoreRuntime:
        raise ValueError("Admin composition needs the actual execution Store runtime")
    owner = store.core_writer
    return AdminApi(
        AdminPorts(
            reads=StoreAdminReads(owner, timeout_ms=store.journal_timeout_ms),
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

    def __init__(self, store: ExecutionStoreRuntime) -> None:
        if type(store) is not ExecutionStoreRuntime:
            raise ValueError("Admin server factory needs the actual execution Store runtime")
        self._store = store

    def __call__(
        self,
        hub: PublicMarketHub,
        health: Callable[[], CoreHealth],
        *,
        path: Path,
        socket_gid: int,
        allowed_uids: frozenset[int],
    ) -> CoreServer:
        admin = compose_admin(self._store)
        return CoreServer(
            hub,
            health,
            path=path,
            socket_gid=socket_gid,
            allowed_uids=allowed_uids,
            admin=admin,
        )
