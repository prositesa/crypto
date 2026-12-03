"""One actual Core lifetime owns the shared reducing fence and SETTINGS ingress.

Construction performs no I/O. The existing Admin native startup job attaches the
original Writer registration. Core can expose READ while that job is pending;
SETTINGS remains unavailable until attachment. No Promotion runtime/allocation,
new queue, Store, worker, provider, model or HUMAN grant is constructed here.
"""

from __future__ import annotations

import threading
from typing import TYPE_CHECKING, Protocol

from trader.sys.service.ollama_current_settings import OllamaCurrentSettingsCapture
from trader.sys.service.ollama_settings_registration import NativeOllamaSettingsRegistration
from trader.sys.service.ollama_settings_session import SettingsSessionRefusedError, unavailable
from trader.sys.service.promotion_revocation import PromotionRevocationFence
from trader.sys.service.shared_fence_retirement import RootSharedFenceRetirement

if TYPE_CHECKING:
    import asyncio

    from collections.abc import Callable

    from trader.config.bootstrap import BootstrapConfig
    from trader.store.runtime import ExecutionStoreRuntime
    from trader.sys.service.ollama_current_settings import OllamaSettingsData
    from trader.sys.service.ollama_settings_session import NativePeer
    from trader.sys.service.server import CoreServer
    from trader_domain.ollama_settings_session import SettingsStart


class SettingsAdminWithdrawal(Protocol):
    def require_apis_withdrawn(self) -> None: ...


class CoreSettingsLifetime:
    def __init__(self, store: ExecutionStoreRuntime, bootstrap: BootstrapConfig) -> None:
        self.store, self.clock = store, store.clock
        self.revocations = PromotionRevocationFence(self.clock)
        self._bootstrap = bootstrap
        self._mutex = threading.Lock()
        self._registration: NativeOllamaSettingsRegistration | None = None
        self._capture: OllamaCurrentSettingsCapture | None = None
        self._core: CoreServer | None = None
        self._attaching = self._attached = self._stopping = False
        self._admin: SettingsAdminWithdrawal | None = None
        self.retirement = RootSharedFenceRetirement(self.revocations, self.require_full_withdrawn)

    def bind_admin(self, admin: SettingsAdminWithdrawal) -> None:
        if self._admin is not None:
            raise RuntimeError("OLLAMA_SETTINGS_ADMIN_ALREADY_BOUND")
        self._admin = admin

    def attach_native(self) -> None:
        """Called by the SAME Admin native job, not a new executor or queue."""
        with self._mutex:
            if self._stopping:
                return
            if self._attaching or self._attached:
                raise RuntimeError("OLLAMA_SETTINGS_ALREADY_ATTACHED")
            self._attaching = True
        try:
            registration = NativeOllamaSettingsRegistration.open(self.store, self.revocations)
            capture = OllamaCurrentSettingsCapture(
                self.store, self._bootstrap, registration=registration
            )
            with self._mutex:
                self._registration, self._capture = registration, capture
                self._attached = True
                stopping = self._stopping
            if stopping:
                registration.stop_admission()
                capture.close()
        finally:
            with self._mutex:
                self._attaching = False

    @property
    def capture(self) -> OllamaCurrentSettingsCapture | None:
        """Actual attached owner only; the source still refuses missing FULL provenance."""
        self.require_current()
        with self._mutex:
            return self._capture

    def bind_core(self, core: CoreServer) -> None:
        self.require_current()
        with self._mutex:
            if self._core is not None:
                raise RuntimeError("OLLAMA_SETTINGS_CORE_ALREADY_BOUND")
            self._core = core
        core.bind_promotion_revocations(self.revocations)
        core.bind_ollama_settings(self)

    def current_settings(self, *, deadline_ns: int) -> OllamaSettingsData:
        """Off-loop original startup/reader port for the real compiler's five values."""
        capture = self.capture
        if capture is None:
            raise SettingsSessionRefusedError
        return capture.read_registered_data(deadline_ns=deadline_ns)

    def require_current(self) -> None:
        with self._mutex:
            stopping, registration = self._stopping, self._registration
        if stopping or self.store.clock is not self.clock:
            raise SettingsSessionRefusedError
        if registration is not None:
            registration.require_current()

    def stop_admission(self) -> None:
        with self._mutex:
            self._stopping = True
            registration, capture = self._registration, self._capture
        if registration is not None:
            registration.stop_admission()
        if capture is not None:
            capture.close()

    async def serve(
        self,
        peer: NativePeer,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        start: SettingsStart,
        *,
        shared_current: Callable[[], None],
    ) -> None:
        self.require_current()
        with self._mutex:
            registration = self._registration
        if registration is None:
            await unavailable(writer)
            return
        await registration.serve(peer, reader, writer, start, shared_current=shared_current)

    def require_quiescent(self) -> None:
        with self._mutex:
            registration = self._registration
        if registration is not None:
            registration.require_quiescent()

    def raise_retained_failure(self) -> None:
        with self._mutex:
            registration = self._registration
        if registration is not None:
            registration.raise_retained_failure()

    def _channels_retired(self) -> bool:
        with self._mutex:
            core = self._core
        if core is None:
            return True  # This owner has never lent an ingress to a listener.
        # Same original Core native ownership after _close_owned joins channels.
        # No caller flag, transport exit or absent task alone proves retirement.
        # Native startup callbacks remain protected by Admin.reap before Store
        # disposal. Stopped Root admission prevents a late attachment granting H.
        return core.native_channels_retired

    def require_full_withdrawn(self) -> None:
        if not self._channels_retired():
            raise RuntimeError("OLLAMA_SETTINGS_CORE_CHANNELS_NOT_RETIRED")
        if self._admin is not None:
            self._admin.require_apis_withdrawn()
        self.require_quiescent()

    def begin_full_root_retirement(self) -> None:
        self.stop_admission()
        self.retirement.begin_full_root_retirement()

    async def reap(self) -> None:
        self.begin_full_root_retirement()
        await self.retirement.join_retirement()

    def terminal_retirement_error(self, error: BaseException) -> bool:
        return self.retirement.terminal_retirement_error(error)
