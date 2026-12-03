"""Borrow the original Core Writer and reducing fence for the SETTINGS ingress.

The composition root supplies the already shared fence. This owner neither
creates nor closes it, a Store, a Writer or another queue. Construction alone
grants nothing: the registered native session still requires the original
paired Portal SETTINGS POST and rechecks its live lease inside the same FULL.
"""

from __future__ import annotations

import asyncio
import threading
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from trader.store.repos.ollama_settings import _OllamaSettingsPersistence
from trader.sys.service.ollama_settings_session import (
    AuthenticatedOllamaSettingsPublisher,
    NativeOllamaSettingsSession,
    NativeSettingsPairingFactory,
    SettingsSessionRefusedError,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.store.connection import WriterConnection
    from trader.store.runtime import ConfigurationGeneration, ExecutionStoreRuntime
    from trader.store.writer_thread import WriterThread
    from trader.sys.service.ollama_settings_session import NativePeer
    from trader.sys.service.promotion_revocation import PromotionRevocationFence
    from trader_domain.ollama_settings_effect import OllamaSettingsFullEffect
    from trader_domain.ollama_settings_session import SettingsStart


class SettingsIngress(Protocol):
    def require_current(self) -> None: ...
    def stop_admission(self) -> None: ...
    def require_quiescent(self) -> None: ...
    def raise_retained_failure(self) -> None: ...
    async def serve(
        self,
        peer: NativePeer,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        start: SettingsStart,
        *,
        shared_current: Callable[[], None],
    ) -> None: ...


@dataclass(frozen=True, slots=True)
class RestoredOllamaSettingsSource:
    """Unserialized native restoration on the SAME registered original Writer."""

    registration: NativeOllamaSettingsRegistration
    owner: WriterThread
    generation: ConfigurationGeneration
    effect: OllamaSettingsFullEffect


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
        self._repository = _OllamaSettingsPersistence(owner)
        publisher = AuthenticatedOllamaSettingsPublisher(self._repository, revocations)
        self.session = NativeOllamaSettingsSession(
            publisher,
            pairing=NativeSettingsPairingFactory(self.clock, revocations),
            revocations=revocations,
            lifetime_current=self.require_current,
        )
        publisher.bind_issuer(self.session)
        self.require_current()

    def restore_source(
        self, writer: WriterConnection, generation: ConfigurationGeneration
    ) -> RestoredOllamaSettingsSource:
        """Original startup replay of a committed authenticated FULL, not H from rows.

        Historical device checks were completed inside that original FULL.
        Replaying its committed configuration does not replay a live device
        ticket or manufacture a fresh approval, expiry or operating default.
        """
        self.require_current()
        if (
            not self.owner.audit_connection_is_owned(writer)
            or self.store.configuration_generation(writer) != generation
        ):
            raise SettingsSessionRefusedError
        effect = self._repository.restore_authenticated_effect(writer)
        if self.store.configuration_generation(writer) != generation:
            raise SettingsSessionRefusedError
        self.require_current()
        return RestoredOllamaSettingsSource(self, self.owner, generation, effect)

    def require_source_current(
        self, source: RestoredOllamaSettingsSource, generation: ConfigurationGeneration
    ) -> None:
        self.require_current()
        if (
            source.registration is not self
            or source.owner is not self.owner
            or source.generation != generation
            or source.generation.lifetime is not self._lifetime
        ):
            raise SettingsSessionRefusedError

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
