"""UNAPPLIED SETTINGS session/FULL offer; absent original issuer means HOLD.

The pairing factory below is a REQUIRED production constructor boundary, not
an implementation by serialized DATA. It must originate in the separately
reviewed SETTINGS Portal/DeviceCustody lineage and SAME reducing fence. This
module supplies no factory from a UID, browser verdict or promotion admission.
"""

from __future__ import annotations

import asyncio
import hmac
import os
import socket
import struct
import threading
from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING, Protocol

from trader.admin.api.api import EFFECT_BUDGET_NS
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.repos.ollama_settings import _OllamaSettingsConflictError
from trader.sys.service.promotion_revocation import PromotionEffectScope, PromotionRevocationFence
from trader_domain.admin_wire import PORTAL_UID
from trader_domain.clock import NS_PER_MS
from trader_domain.health_wire import FRAME_HEADER_BYTES, frame_length
from trader_domain.ollama_settings_session import (
    AuthenticatedSettingsSource,
    SettingsChallenge,
    SettingsConfirmation,
    SettingsReply,
    SettingsSessionWireError,
    SettingsStart,
    SettingsUnavailable,
    decode_packet,
    packet_bytes,
)
from trader_domain.portal_devices import DeviceStatus, device_status

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.store.connection import WriterConnection
    from trader.store.repos.ollama_settings import _OllamaSettingsPersistence
    from trader.store.writer_thread import WriterThread
    from trader_domain.clock import Clock
    from trader_domain.ollama_settings_write import OllamaSettingsIntent

_CREDENTIALS = struct.Struct("3i")
_SOCKET_TYPE = struct.Struct("i")
_NS_PER_SECOND = 1_000_000_000


class SettingsSessionRefusedError(ValueError):
    def __init__(self) -> None:
        super().__init__("OLLAMA_SETTINGS_AUTHENTICATED_SOURCE_REQUIRED")


class NativePeer(Protocol):
    @property
    def family(self) -> int: ...

    def getsockopt(self, level: int, option: int, buflen: int) -> bytes: ...


class OriginalSettingsPairingSource(Protocol):
    """Original SETTINGS issuer, not a paired DTO or a promotion source.

    Properties and require_current must use the retained original device,
    revision/cutoff, expiry and live session. The FULL callback permits only
    bounded in-memory/Clock checks: no file/socket reads, waits or Writer jobs.
    """

    @property
    def device_digest(self) -> str: ...

    @property
    def custody_revision(self) -> int: ...

    @property
    def purpose(self) -> str: ...

    @property
    def method(self) -> str: ...

    def require_current(self, *, deadline_ns: int) -> None: ...


class OriginalSettingsPairingFactory(Protocol):
    @property
    def clock(self) -> Clock: ...

    @property
    def revocations(self) -> PromotionRevocationFence: ...

    def bind(
        self, confirmation: SettingsConfirmation, *, exchange: _SettingsExchange
    ) -> OriginalSettingsPairingSource: ...


class _SettingsExchange:
    """Private Core birth custody: actual connection, one challenge and original budget."""

    def __init__(
        self,
        owner: NativeOllamaSettingsSession,
        peer: NativePeer,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        start: SettingsStart,
        shared_current: Callable[[], None],
    ) -> None:
        if writer.get_extra_info("socket") is not peer:
            raise SettingsSessionRefusedError
        self.owner, self.peer, self.reader, self.writer = owner, peer, reader, writer
        self.start, self.credentials = start, _credentials(peer)
        self.shared_current = shared_current
        self.clock, self.revocations = owner.clock, owner.revocations
        self.deadline_ns = self.clock.monotonic_ns() + EFFECT_BUDGET_NS
        self.session_id, self.nonce = os.urandom(16).hex(), os.urandom(32).hex()
        self.effect = PromotionEffectScope(self.revocations)
        self.active, self.confirmation_taken = True, False

    def require_effect_current(self) -> None:
        # No file/socket read, wait or Writer job. Core lifetime/fence checks are no-I/O.
        self.owner.lifetime_current()
        self.shared_current()
        if (
            not self.active
            or self.writer.is_closing()
            or self.reader.at_eof()
            or self.clock.monotonic_ns() >= self.deadline_ns
        ):
            raise SettingsSessionRefusedError
        self.effect.require_current()

    def require_transport_current(self) -> None:
        self.require_effect_current()
        if _credentials(self.peer) != self.credentials:
            raise SettingsSessionRefusedError

    def require_confirmation(self, confirmation: SettingsConfirmation) -> None:
        self.require_transport_current()
        if (
            self.confirmation_taken
            or confirmation.session_id != self.session_id
            or not hmac.compare_digest(confirmation.nonce, self.nonce)
            or confirmation.intent_sha256 != self.start.intent.body_sha256
        ):
            raise SettingsSessionRefusedError

    def close(self) -> None:
        self.active = False
        self.effect.close()


def _require_settings_device_lifetime(
    confirmation: SettingsConfirmation,
    clock: Clock,
    *,
    deadline_ns: int,
    exchange_deadline_ns: int,
) -> None:
    """Validate device/time DATA; this produces no session, source or H authority."""
    original = confirmation.pairing
    now_ms = clock.now_utc_ns() // NS_PER_MS
    if (
        deadline_ns != exchange_deadline_ns
        or clock.monotonic_ns() >= deadline_ns
        or device_status(original.record, now_ms, original.policy) is not DeviceStatus.ACTIVE
    ):
        raise SettingsSessionRefusedError


class _BoundSettingsDeviceLifetime:
    """Current lifetime projection bound to the actual live Core exchange, not a grant DTO."""

    def __init__(self, confirmation: SettingsConfirmation, exchange: _SettingsExchange) -> None:
        self.confirmation, self.exchange = confirmation, exchange

    @property
    def device_digest(self) -> str:
        return self.confirmation.device_digest

    @property
    def custody_revision(self) -> int:
        return self.confirmation.pairing.custody_revision

    @property
    def purpose(self) -> str:
        return self.confirmation.pairing.purpose

    @property
    def method(self) -> str:
        return self.confirmation.pairing.method

    def require_current(self, *, deadline_ns: int) -> None:
        self.exchange.require_effect_current()
        _require_settings_device_lifetime(
            self.confirmation,
            self.exchange.clock,
            deadline_ns=deadline_ns,
            exchange_deadline_ns=self.exchange.deadline_ns,
        )
        self.exchange.require_effect_current()


class NativeSettingsPairingFactory:
    """SETTINGS-only source mechanics; constructing this factory grants no HUMAN authority.

    Production registration connects the original paired Portal POST issuer and
    SAME reducing owner; missing composition stays HOLD. This factory accepts a
    private actual Core exchange, never UID,
    browser flags, a promotion source or a serialized admission as its constructor.
    """

    def __init__(self, clock: Clock, revocations: PromotionRevocationFence) -> None:
        if revocations.clock is not clock:
            raise SettingsSessionRefusedError
        self.clock, self.revocations = clock, revocations

    def bind(
        self, confirmation: SettingsConfirmation, *, exchange: _SettingsExchange
    ) -> _BoundSettingsDeviceLifetime:
        if (
            exchange.owner.pairing is not self
            or exchange.clock is not self.clock
            or exchange.revocations is not self.revocations
        ):
            raise SettingsSessionRefusedError
        exchange.require_confirmation(confirmation)
        source = _BoundSettingsDeviceLifetime(confirmation, exchange)
        source.require_current(deadline_ns=exchange.deadline_ns)
        if source.purpose != "SETTINGS" or source.method != "POST":
            raise SettingsSessionRefusedError
        exchange.effect.admit(source.device_digest, custody_revision=source.custody_revision)
        source.require_current(deadline_ns=exchange.deadline_ns)
        exchange.confirmation_taken = True
        return source


class SettingsPublisher(Protocol):
    @property
    def clock(self) -> Clock: ...

    async def publish(self, source: AuthenticatedSettingsSource) -> SettingsReply | None: ...


def _credentials(peer: NativePeer) -> tuple[int, int, int]:
    """Kernel peer metadata only; this function authenticates no HUMAN action."""
    if peer.family != socket.AF_UNIX:
        raise SettingsSessionRefusedError
    kind = peer.getsockopt(socket.SOL_SOCKET, socket.SO_TYPE, _SOCKET_TYPE.size)
    raw = peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, _CREDENTIALS.size)
    if (
        type(kind) is not bytes
        or len(kind) != _SOCKET_TYPE.size
        or _SOCKET_TYPE.unpack(kind) != (socket.SOCK_STREAM,)
        or type(raw) is not bytes
        or len(raw) != _CREDENTIALS.size
    ):
        raise SettingsSessionRefusedError
    pid, uid, gid = _CREDENTIALS.unpack(raw)
    if pid <= 0 or uid != PORTAL_UID or gid < 0:
        raise SettingsSessionRefusedError
    return pid, uid, gid


@dataclass(frozen=True, slots=True)
class _SettingsAdmission:
    session_id: str
    intent_sha256: str
    peer_pid: int
    peer_uid: int
    peer_gid: int
    device_digest: str
    custody_revision: int
    purpose: str
    method: str
    accepted_utc_ns: int


class _SessionSettingsSource:
    """Unserialized source minted only inside one live SETTINGS exchange."""

    def __init__(
        self,
        issuer: NativeOllamaSettingsSession,
        intent: OllamaSettingsIntent,
        session_id: str,
        credentials: tuple[int, int, int],
        pairing: OriginalSettingsPairingSource,
        current: Callable[[], None],
        deadline_ns: int,
    ) -> None:
        self.issuer, self.intent, self.session_id = issuer, intent, session_id
        self.credentials, self.pairing = credentials, pairing
        self.current, self.deadline_ns = current, deadline_ns
        self._mutex = threading.Lock()
        self._taken = False
        self.write: _AuthenticatedWrite | None = None

    def recheck(self) -> None:
        self.current()
        self.pairing.require_current(deadline_ns=self.deadline_ns)
        if self.pairing.purpose != "SETTINGS" or self.pairing.method != "POST":
            raise SettingsSessionRefusedError
        self.current()

    def consume(self) -> _SettingsAdmission:
        self.recheck()
        with self._mutex:
            if self._taken:
                raise SettingsSessionRefusedError
            self._taken = True
        # No lock crosses native device checks or the Writer/Audit operation.
        self.recheck()
        return _SettingsAdmission(
            self.session_id,
            self.intent.body_sha256,
            *self.credentials,
            self.pairing.device_digest,
            self.pairing.custody_revision,
            self.pairing.purpose,
            self.pairing.method,
            self.issuer.clock.now_utc_ns(),
        )


class AuthenticatedOllamaSettingsPublisher:
    """One borrowed original persistence owner; this is not a UID ingress."""

    def __init__(
        self, repository: _OllamaSettingsPersistence, revocations: PromotionRevocationFence
    ) -> None:
        if revocations.clock is not repository.clock:
            raise SettingsSessionRefusedError
        self.repository, self.clock, self.revocations = repository, repository.clock, revocations
        self._issuer: NativeOllamaSettingsSession | None = None

    def bind_issuer(self, issuer: NativeOllamaSettingsSession) -> None:
        if (
            self._issuer is not None
            or issuer.clock is not self.clock
            or issuer.revocations is not self.revocations
        ):
            raise SettingsSessionRefusedError
        self._issuer = issuer

    async def publish(self, source: AuthenticatedSettingsSource) -> SettingsReply:
        if type(source) is not _SessionSettingsSource or source.issuer is not self._issuer:
            raise SettingsSessionRefusedError
        if source.write is None:
            source.recheck()
            source.write = _AuthenticatedWrite(self, source)
        # Only this SAME retained job may reproduce its already completed result.
        return await source.write.join()


class _OwnedFullTask:
    """Retain one original Writer.run; no queue, worker or authority is created."""

    def __init__(
        self, owner: WriterThread, operation: Callable[[WriterConnection], SettingsReply]
    ) -> None:
        self.owner, self._operation = owner, operation
        self.task: asyncio.Task[SettingsReply] | None = None
        self.result: SettingsReply | None = None
        self.error: BaseException | None = None
        self.observed = False
        self.join_cancel: asyncio.CancelledError | None = None

    async def run(self) -> SettingsReply:
        return await self.owner.run(self._operation)

    async def join(self) -> SettingsReply:
        task = self.task
        if task is None:
            task = asyncio.create_task(self.run())
            self.task = task
        cancelled: asyncio.CancelledError | None = None
        while not task.done():
            try:
                await asyncio.shield(task)
            except asyncio.CancelledError as error:
                cancelled = cancelled or error
                self.join_cancel = self.join_cancel or error
            except BaseException:
                if not task.done():
                    raise
        if not self.observed:
            try:
                self.result = task.result()
            except BaseException as error:  # noqa: BLE001 -- Retain actual completed Writer failure.
                self.error = error
            self.observed = True
        if self.error is not None:
            if cancelled is not None:
                self.error.add_note("SETTINGS_CALLER_CANCELLED_AFTER_OWNED_FULL")
            raise self.error
        if self.result is None:
            raise RuntimeError("OLLAMA_SETTINGS_FULL_RESULT_UNCONFIRMED")
        if cancelled is not None:
            raise cancelled
        return self.result


class _AuthenticatedWrite(_OwnedFullTask):
    def __init__(
        self, publisher: AuthenticatedOllamaSettingsPublisher, source: _SessionSettingsSource
    ) -> None:
        self.publisher, self.source = publisher, source
        super().__init__(publisher.repository.owner, self.operation)

    async def run(self) -> SettingsReply:
        # Re-enter the actual source when the retained Task starts, before submission.
        self.source.recheck()
        return await super().run()

    def operation(self, writer: WriterConnection) -> SettingsReply:
        source, repository = self.source, self.publisher.repository
        repository._owned(writer)  # noqa: SLF001 -- Released original private persistence owner.
        with writer.transaction():
            # The original source is consumed INSIDE this same FULL, before HUMAN rows.
            admission = source.consume()
            admission_head = AuditLog(writer, repository.clock).append_pending(
                "OLLAMA_SETTINGS_AUTHENTICATED_V1",
                {"settings_admission": asdict(admission)},
                AuditContext(f"uid-{admission.peer_uid}", "config.ollama.settings"),
                input_ref=admission.intent_sha256,
                decision="SETTINGS_ACCEPTED",
            )
            pending = repository._pending(  # noqa: SLF001 -- Pending DATA, never treated as a commit.
                writer, source.intent, deadline_ns=source.deadline_ns
            )
            reply = SettingsReply(
                action="settings.ollama.written",
                intent_sha256=pending.intent_sha256,
                audit_sequences=pending.audit_sequences,
            )
            repository._seal_authenticated_full(  # noqa: SLF001 -- SAME original authenticated FULL, before final source recheck.
                writer, source.intent, admission_head.sequence, pending
            )
            source.recheck()  # Original device/session/fence/expiry, before COMMIT; no I/O.
        # Validation was inside FULL; return completed DATA only after COMMIT succeeds.
        return reply


async def unavailable(writer: asyncio.StreamWriter) -> None:
    writer.write(
        packet_bytes(
            SettingsUnavailable(
                action="settings.ollama.unavailable", reason="ORIGINAL_OWNER_UNAVAILABLE"
            )
        )
    )
    async with asyncio.timeout(EFFECT_BUDGET_NS / _NS_PER_SECOND):
        await writer.drain()


class NativeOllamaSettingsSession:
    def __init__(
        self,
        publisher: SettingsPublisher,
        *,
        pairing: OriginalSettingsPairingFactory | None,
        revocations: PromotionRevocationFence,
        lifetime_current: Callable[[], None],
    ) -> None:
        if revocations.clock is not publisher.clock:
            raise SettingsSessionRefusedError
        if pairing is not None and (
            pairing.clock is not publisher.clock or pairing.revocations is not revocations
        ):
            raise SettingsSessionRefusedError
        self.publisher, self.clock = publisher, publisher.clock
        self.pairing, self.revocations = pairing, revocations
        self.lifetime_current = lifetime_current

    async def serve(
        self,
        peer: NativePeer,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        start: SettingsStart,
        *,
        shared_current: Callable[[], None],
    ) -> None:
        _credentials(peer)  # Original kernel metadata, never HUMAN permission by itself.
        if self.pairing is None:
            await unavailable(writer)
            return
        exchange = _SettingsExchange(self, peer, reader, writer, start, shared_current)
        publication_error: BaseException | None = None
        try:
            async with asyncio.timeout(EFFECT_BUDGET_NS / _NS_PER_SECOND):
                exchange.require_transport_current()
                writer.write(
                    packet_bytes(
                        SettingsChallenge(
                            action="settings.ollama.challenge",
                            session_id=exchange.session_id,
                            nonce=exchange.nonce,
                            intent_sha256=start.intent.body_sha256,
                            expires_mono_ns=exchange.deadline_ns,
                        )
                    )
                )
                await writer.drain()
                exchange.require_transport_current()
                header = await reader.readexactly(FRAME_HEADER_BYTES)
                raw = await reader.readexactly(frame_length(header))
                confirmation = decode_packet(header + raw)
                if not isinstance(confirmation, SettingsConfirmation):
                    raise SettingsSessionRefusedError
                pairing = self.pairing.bind(confirmation, exchange=exchange)
                if (
                    pairing.device_digest != confirmation.device_digest
                    or pairing.custody_revision != confirmation.pairing.custody_revision
                ):
                    raise SettingsSessionRefusedError
                source = _SessionSettingsSource(
                    self,
                    start.intent,
                    exchange.session_id,
                    exchange.credentials,
                    pairing,
                    exchange.require_effect_current,
                    exchange.deadline_ns,
                )
                source.recheck()
                try:
                    receipt = await self.publisher.publish(source)
                except _OllamaSettingsConflictError:
                    writer.write(
                        packet_bytes(
                            SettingsUnavailable(
                                action="settings.ollama.unavailable", reason="VERSION_CONFLICT"
                            )
                        )
                    )
                    await writer.drain()
                    return
                except BaseException as error:
                    publication_error = error
                    raise
                # An actual committed result is not reclassified by later clock/device movement.
                if writer.is_closing() or _credentials(peer) != exchange.credentials:
                    raise SettingsSessionRefusedError
                if receipt is None:
                    await unavailable(writer)
                else:
                    writer.write(packet_bytes(receipt))
                    await writer.drain()
        except (
            SettingsSessionWireError,
            asyncio.IncompleteReadError,
            OSError,
            TimeoutError,
        ) as error:
            if error is publication_error:
                raise
            raise SettingsSessionRefusedError from None
        finally:
            # Original FULL is physically terminal before cancellation releases its fence lease.
            exchange.close()
