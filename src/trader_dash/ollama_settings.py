"""Original paired SETTINGS POST over the existing owned Portal/Core client.

Only the HTTP owner supplies its real request to the original security scope.
Device lifetime is projected by the SAME custody, separately from PROMO DTOs.
The reducing adapter and client are borrowed; no owner, IPC endpoint or queue is
created here. Missing registration never falls back to a raw admin write.
"""

from __future__ import annotations

import asyncio
import os
from typing import TYPE_CHECKING, Final, Protocol

from trader_dash.core import (
    _PORTAL_UID,
    _TIMEOUT_S,
    PortalCoreClient,
    PortalCoreRefusedError,
    _Endpoint,
    _peer,
    _require,
)
from trader_domain.health_wire import FRAME_HEADER_BYTES, frame_length
from trader_domain.ollama_settings_session import (
    SettingsChallenge,
    SettingsConfirmation,
    SettingsReply,
    SettingsSessionWireError,
    SettingsStart,
    SettingsUnavailable,
    decode_packet,
    packet_bytes,
)
from trader_domain.portal_http_prelude import WriteMethod

if TYPE_CHECKING:
    from trader_dash.devices import DeviceCustody
    from trader_dash.security import PortalSecurity
    from trader_domain.ollama_settings_write import OllamaSettingsIntent
    from trader_domain.portal_security import RequestFacts

PATH: Final = "/api/v1/settings/ollama"


class OriginalSettingsReducingOwner(Protocol):
    """The already registered original reducing adapter, never an authority DTO."""

    @property
    def custody(self) -> DeviceCustody: ...

    @property
    def client(self) -> PortalCoreClient: ...


class OriginalSettingsPairingIssuer:
    def __init__(
        self,
        custody: DeviceCustody,
        client: PortalCoreClient,
        revoker: OriginalSettingsReducingOwner,
    ) -> None:
        if revoker.custody is not custody or revoker.client is not client:
            raise PortalCoreRefusedError
        self.custody, self.client, self.revoker = custody, client, revoker
        # This binds the actual source owner before HTTP admission, never a POST
        # parameter. The client checks the original registered reducing adapter.
        client.bind_ollama_settings_issuer(self)

    def confirmation(
        self,
        security: PortalSecurity,
        facts: RequestFacts,
        cookie: object,
        challenge: SettingsChallenge,
        intent: OllamaSettingsIntent,
    ) -> bytes:
        if security._custody is not self.custody:  # noqa: SLF001 -- Same actual security/custody owner.
            raise PortalCoreRefusedError
        with security.paired_write(facts, cookie, WriteMethod.POST):
            _require(condition=challenge.intent_sha256 == intent.body_sha256)
            if self.custody.clock.monotonic_ns() >= challenge.expires_mono_ns:
                raise PortalCoreRefusedError
            token = security._cookie(cookie)  # noqa: SLF001 -- Raw cookie remains inside its original issuer.
            original = self.custody.settings_pairing(token)
            if original is None:
                raise PortalCoreRefusedError
            return packet_bytes(
                SettingsConfirmation(
                    action="settings.ollama.confirm.v1",
                    session_id=challenge.session_id,
                    nonce=challenge.nonce,
                    intent_sha256=intent.body_sha256,
                    device_digest=original.record.token_digest,
                    pairing=original,
                )
            )


async def _packet(
    reader: asyncio.StreamReader,
) -> SettingsChallenge | SettingsReply | SettingsUnavailable:
    header = await reader.readexactly(FRAME_HEADER_BYTES)
    raw = header + await reader.readexactly(frame_length(header))
    reply = decode_packet(raw)
    if not isinstance(reply, (SettingsChallenge, SettingsReply, SettingsUnavailable)):
        raise PortalCoreRefusedError
    return reply


def _correlated(
    received: SettingsChallenge | SettingsReply | SettingsUnavailable, intent_sha256: str
) -> SettingsReply | SettingsUnavailable:
    if isinstance(received, SettingsUnavailable):
        return received
    if not isinstance(received, SettingsReply) or received.intent_sha256 != intent_sha256:
        raise PortalCoreRefusedError
    return received


async def write_settings(
    client: PortalCoreClient,
    issuer: OriginalSettingsPairingIssuer,
    security: PortalSecurity,
    facts: RequestFacts,
    cookie: object,
    intent: OllamaSettingsIntent,
) -> SettingsReply | SettingsUnavailable:
    """One original bounded exchange; client close retains its original join."""
    _require(
        condition=not client._closed  # noqa: SLF001 -- Same original client lifetime, not a second channel owner.
        and not client._busy  # noqa: SLF001
        and client._cleanup is None  # noqa: SLF001
        and not client.promotion_revocation_debt
        and issuer.client is client
        and os.geteuid() == _PORTAL_UID
    )
    if security._custody is not issuer.custody:  # noqa: SLF001 -- Same original paired source.
        raise PortalCoreRefusedError
    with security.paired_write(facts, cookie, WriteMethod.POST):
        start = SettingsStart(action="settings.ollama.start", intent=intent)
    endpoint = _Endpoint(client._path)  # noqa: SLF001 -- Same protected native endpoint.
    writer: asyncio.StreamWriter | None = None
    client._busy, client._operation = True, asyncio.current_task()  # noqa: SLF001 -- Original client close owns this operation.
    try:
        try:
            async with asyncio.timeout(_TIMEOUT_S):
                endpoint.open()
                reader, writer = await asyncio.open_unix_connection(endpoint.path)
                original = _peer(writer, endpoint)
                with security.paired_write(facts, cookie, WriteMethod.POST):
                    _require(condition=not client._closed and _peer(writer, endpoint) == original)  # noqa: SLF001
                    writer.write(packet_bytes(start))
                await writer.drain()
                challenge = await _packet(reader)
                with security.paired_write(facts, cookie, WriteMethod.POST):
                    _require(condition=not client._closed and _peer(writer, endpoint) == original)  # noqa: SLF001
                    reply: SettingsReply | SettingsUnavailable
                    if isinstance(challenge, SettingsUnavailable):
                        reply = challenge
                    elif isinstance(challenge, SettingsChallenge):
                        writer.write(
                            issuer.confirmation(security, facts, cookie, challenge, intent)
                        )
                        await writer.drain()
                        received = await _packet(reader)
                        _require(
                            condition=not client._closed and _peer(writer, endpoint) == original  # noqa: SLF001 -- Same owned client/socket lifetime after the actual reply.
                        )
                        reply = _correlated(received, intent.body_sha256)
                    else:
                        raise PortalCoreRefusedError
                    _require(condition=await reader.read(1) == b"")
                    _require(condition=not client._closed and _peer(writer, endpoint) == original)  # noqa: SLF001
        except (OSError, TimeoutError, SettingsSessionWireError, asyncio.IncompleteReadError):
            raise PortalCoreRefusedError from None
    except BaseException as primary:
        try:
            await client._finish(writer, endpoint)  # noqa: SLF001 -- Original retained endpoint/pipe cleanup.
        except BaseException as secondary:
            raise primary from secondary
        raise
    else:
        await client._finish(writer, endpoint)  # noqa: SLF001 -- Same physical cleanup before exposing reply.
        return reply
    finally:
        client._busy, client._operation = False, None  # noqa: SLF001 -- Only after original cleanup has run.
