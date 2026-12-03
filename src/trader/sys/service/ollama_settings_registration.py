"""Borrow the original Core Writer and reducing fence for the SETTINGS ingress.

The composition root supplies the already shared fence. This owner neither
creates nor closes it, a Store, a Writer or another queue. Construction alone
grants nothing: the registered native session still requires the original
paired Portal SETTINGS POST and rechecks its live lease inside the same FULL.
"""

from __future__ import annotations

import asyncio
import threading
from typing import TYPE_CHECKING

from trader.store.repos.ollama_settings import _OllamaSettingsPersistence
from trader.sys.service.ollama_settings_session import (
    AuthenticatedOllamaSettingsPublisher,
    NativeOllamaSettingsSession,
    NativeSettingsPairingFactory,
    SettingsSessionRefusedError,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.store.runtime import ExecutionStoreRuntime
    from trader.store.writer_thread import WriterThread
    from trader.sys.service.ollama_settings_session import NativePeer
    from trader.sys.service.promotion_revocation import PromotionRevocationFence
    from trader_domain.ollama_settings_session import SettingsStart


class NativeOllamaSettingsRegistration:
    """One registered ingress, retained until its actual Core channels retire."""

    def __init__(
        self,
        store: ExecutionStoreRuntime,
        owner: WriterThread,
        lifetime: object,
        revocations: PromotionRevocationFence,
    ) -> None:
        if owner.clock is not store.clock or revocations.clock is not store.clock:
            raise SettingsSessionRefusedError
        self.store, self.owner, self.clock = store, owner, store.clock
        self.revocations, self._lifetime = revocations, lifetime
        self._mutex = threading.Lock()
        self._stopping = False
        self._active: set[asyncio.Task[object]] = set()
        self._failures: list[BaseException] = []
        publisher = AuthenticatedOllamaSettingsPublisher(
            _OllamaSettingsPersistence(owner), revocations
        )
        self.session = NativeOllamaSettingsSession(
            publisher,
            pairing=NativeSettingsPairingFactory(self.clock, revocations),
            revocations=revocations,
            lifetime_current=self.require_current,
        )
        publisher.bind_issuer(self.session)
        self.require_current()

    @classmethod
    def open(
        cls, store: ExecutionStoreRuntime, revocations: PromotionRevocationFence
    ) -> NativeOllamaSettingsRegistration:
        """Called off-loop by original startup; the SAME Writer lends its token."""
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            pass
        else:
            raise SettingsSessionRefusedError
        return store.startup_call(
            lambda owner, writer: cls(
                store, owner, store.configuration_generation(writer).lifetime, revocations
            )
        )

    def require_current(self) -> None:
        with self._mutex:
            stopping = self._stopping
        # Short original Store metadata check only. Never a Writer job or I/O.
        if stopping or not self.store._generation_current(  # noqa: SLF001 -- Same original borrowed Store/Writer token.
            self.owner, self._lifetime, self.clock
        ):
            raise SettingsSessionRefusedError

    def stop_admission(self) -> None:
        with self._mutex:
            self._stopping = True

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
        task = asyncio.current_task()
        if task is None:
            raise SettingsSessionRefusedError
        self._active.add(task)
        try:
            await self.session.serve(peer, reader, writer, start, shared_current=shared_current)
        except (SettingsSessionRefusedError, asyncio.CancelledError):
            raise
        except BaseException as error:
            # First owner fault bounds retained debt to already admitted channels.
            self.stop_admission()
            if all(error is not existing for existing in self._failures):
                self._failures.append(error)
            raise
        finally:
            self._active.discard(task)

    def require_quiescent(self) -> None:
        """After Core's original channel join; never a substitute for that join."""
        self.stop_admission()
        if self._active:
            raise RuntimeError("OLLAMA_SETTINGS_CHANNEL_RETIREMENT_UNCONFIRMED")

    def raise_retained_failure(self) -> None:
        """After physical barriers, expose the SAME original job failure to close joiners."""
        if len(self._failures) == 1:
            raise self._failures[0]
        if self._failures:
            raise BaseExceptionGroup("SETTINGS ingress failures", self._failures)
