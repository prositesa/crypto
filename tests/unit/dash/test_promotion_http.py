"""HOLD-only component carrier on the original P7 paired WRITE HTTP path.

POST /api/v1/brain/book supplies existing WRITE classification for this fixture.
Only test _request dispatch calls the new leaf; original Input/admission/execute,
body limits, CSRF/prelude and private send remain intact. The Unix receiver stores
component source DATA and always returns HOLD. These are no PROMO route/P17 hook,
Core approval/FULL acceptance or native1001/1002 proofs; production joins remain open.
"""

from __future__ import annotations

import asyncio
import os
import sys
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.dash import test_http_reads as http
from tests.unit.dash import test_security as original
from tests.unit.dash.test_http_disable import HEADERS
from tests.unit.domain.test_portal_http_prelude import facts
from trader.store import core_database_settings
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.runtime import ExecutionStoreRuntime
from trader_dash import app, core
from trader_dash.promotion_http import PortalPromotionHTTP
from trader_dash.promotion_pairing import OriginalPromotionPairingIssuer
from trader_dash.promotion_revocation import PromotionDeviceRevoker
from trader_dash.security import MAX_BODY_BYTES
from trader_domain import portal_security as policy
from trader_domain import promotion_approval as wire
from trader_domain.health_wire import FRAME_HEADER_BYTES, frame_length
from trader_domain.portal_devices import token_digest
from trader_domain.portal_http_prelude import WriteMethod
from trader_domain.promotion_pairing import NativeApprovalConfirmationV2, decode_confirmation

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Awaitable, Callable
    from pathlib import Path

    from starlette.types import Receive

    from trader.store.connection import WriterConnection
    from trader.store.writer_thread import WriterThread
    from trader_dash.security import PortalSecurity
    from trader_domain.clock import Clock

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="original ordinary-role Linux DATA")
WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
WAIT = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
PATH = "/api/v1/brain/book"
ACTION = "PROMOTION_PORTAL_SOURCE_COMPONENT_DATA"


def intent() -> wire.ApprovalIntent:
    return wire.ApprovalIntent(
        assessment_audit_sequence=1,
        assessment_payload_sha256="ab" * 32,
        proposal_id="cd" * 32,
        displayed_sha256="ef" * 32,
    )


async def frame(reader: asyncio.StreamReader) -> bytes:
    header = await reader.readexactly(FRAME_HEADER_BYTES)
    return header + await reader.readexactly(frame_length(header))


@asynccontextmanager
async def peer(
    path: Path,
    patch: pytest.MonkeyPatch,
    receiver: Callable[[asyncio.StreamReader, asyncio.StreamWriter], Awaitable[None]],
) -> AsyncIterator[core.PortalCoreClient]:
    tasks: list[asyncio.Task[None]] = []

    async def serve(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            await receiver(reader, writer)
        except asyncio.IncompleteReadError:
            pass  # A refused/cancelled original client closed its own stream.
        finally:
            writer.close()
            await writer.wait_closed()

    def accept(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        tasks.append(asyncio.create_task(serve(reader, writer)))

    with patch.context() as roles:
        # Only expected role numbers are DATA; path/FD/kernel-peer checks remain real.
        roles.setattr(core, "_CORE_UID", os.geteuid())
        roles.setattr(core, "_PORTAL_UID", os.geteuid())
        listener = await asyncio.start_unix_server(accept, path=path)
        await asyncio.to_thread(path.chmod, 0o660)
        client = core.PortalCoreClient(path)
        try:
            yield client
        finally:
            try:
                await client.close()
            finally:
                listener.close()
                await listener.wait_closed()
                if tasks:
                    await asyncio.gather(*tasks)


class HTTP(app._HTTP):
    """Existing admitted WRITE carrier; only component HOLD dispatch is substituted."""

    def __init__(
        self,
        security: PortalSecurity,
        client: core.PortalCoreClient,
        producer: PortalPromotionHTTP,
    ) -> None:
        super().__init__(security, client)
        self.producer = producer

    async def _request(self, value: app._Input, receive: Receive) -> app._Reply:
        if value.path != PATH or value.query or value.write_method is not WriteMethod.POST:
            self._refuse(policy.RequestRefusal.MALFORMED)
        body = await app._body(receive, MAX_BODY_BYTES)
        reply = await self.producer.approve(value.facts, value.cookie, body)
        return app._Reply(reply.canonical_bytes())


@dataclass
class Ingress:
    owner: WriterThread
    clock: Clock
    deadline_ns: int
    mode: Literal["hold", "wrong_challenge", "pause"] = "hold"
    starts: list[wire.ApprovalStart] = field(default_factory=list)
    confirmations: list[NativeApprovalConfirmationV2] = field(default_factory=list)
    rows: list[int] = field(default_factory=list)
    observed: asyncio.Event = field(default_factory=asyncio.Event)

    def append(self, writer: WriterConnection, value: NativeApprovalConfirmationV2) -> int:
        if self.clock.monotonic_ns() >= self.deadline_ns:
            raise TimeoutError("ORIGINAL_COMPONENT_DEADLINE_ENDED")
        with writer.transaction():
            return (
                AuditLog(writer, self.clock)
                .append_pending(
                    ACTION,
                    value.model_dump(mode="python"),
                    AuditContext("SYSTEM", "portal.component"),
                )
                .sequence
            )

    async def receive(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        start = wire.decode_packet(await frame(reader))
        assert isinstance(start, wire.ApprovalStart)
        self.starts.append(start)
        challenge = wire.ApprovalChallenge(
            action="promo.approve.challenge",
            session_id="12" * 16,
            nonce="34" * 32,
            intent_sha256="00" * 32 if self.mode == "wrong_challenge" else start.intent.body_sha256,
        )
        writer.write(wire.packet_bytes(challenge))
        await writer.drain()
        confirmation = decode_confirmation(await frame(reader))
        self.confirmations.append(confirmation)
        sequence = await self.owner.run(lambda native: self.append(native, confirmation))
        self.rows.append(sequence)
        self.observed.set()
        if self.mode == "pause":
            assert await reader.read(1) == b""
            return
        writer.write(
            wire.packet_bytes(
                wire.ApprovalReply(
                    action="promo.approve.result",
                    session_id=challenge.session_id,
                    status="HOLD",
                    reason="ORIGINAL_OWNER_UNAVAILABLE",
                    receipt=None,
                )
            )
        )
        await writer.drain()


def test_actual_paired_http_confirmation_is_component_data_and_survives_full_reopen(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with original.owners(tmp_path) as (custody, security, clock, _entropy):
        cookie, csrf, token = original.paired(custody, security)
        settings = core_database_settings(tmp_path)
        store = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        store.open_writer(settings, wait_for_dead_holder=True)
        ingress = Ingress(store.core_writer, clock, clock.monotonic_ns() + WAIT_NS)

        async def run() -> None:
            async with peer(tmp_path / "core.sock", monkeypatch, ingress.receive) as client:
                revoker = PromotionDeviceRevoker(custody, client)
                issuer = OriginalPromotionPairingIssuer(custody, client, revoker)
                producer = PortalPromotionHTTP(security, client, issuer)
                application = app._framework(HTTP(security, client, producer))
                result = await http.exchange(
                    application,
                    PATH,
                    method="POST",
                    cookie=cookie,
                    headers=(*HEADERS, (b"x-trader-csrf", csrf.encode())),
                    body=intent().canonical_bytes(),
                )
                assert result.status == 200
                reply = wire.ApprovalReply.from_bytes(result.body)
                assert reply.status == "HOLD"
                assert reply.receipt is None
                assert len(ingress.confirmations) == 1
                confirmation = ingress.confirmations[0]
                assert confirmation.device_digest == token_digest(token)
                assert confirmation.intent_sha256 == intent().body_sha256
                assert confirmation.pairing == custody.promotion_pairing(token)
                assert len(ingress.rows) == 1

        async def bounded() -> None:
            async with asyncio.timeout(WAIT):
                await run()

        try:
            asyncio.run(bounded())
        finally:
            store.close()
        reopened = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        try:
            reopened.open_writer(settings, wait_for_dead_holder=True)
            payload = reopened.core_writer.call(
                lambda native: AuditLog(native, clock).payload(ingress.rows[0]),
                wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
            assert payload == ingress.confirmations[0].model_dump(mode="json")
        finally:
            reopened.close()


@pytest.mark.parametrize("bad", ["csrf", "origin", "extra", "duplicate", "wrong_challenge"])
def test_original_http_or_challenge_refusal_reaches_no_component_full_record(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, bad: str
) -> None:
    with original.owners(tmp_path) as (custody, security, clock, _entropy):
        cookie, csrf, _token = original.paired(custody, security)
        store = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        store.open_writer(core_database_settings(tmp_path), wait_for_dead_holder=True)
        ingress = Ingress(
            store.core_writer,
            clock,
            clock.monotonic_ns() + WAIT_NS,
            mode="wrong_challenge" if bad == "wrong_challenge" else "hold",
        )

        async def run() -> None:
            async with peer(tmp_path / "core.sock", monkeypatch, ingress.receive) as client:
                revoker = PromotionDeviceRevoker(custody, client)
                producer = PortalPromotionHTTP(
                    security, client, OriginalPromotionPairingIssuer(custody, client, revoker)
                )
                application = app._framework(HTTP(security, client, producer))
                headers = tuple(
                    (k, b"https://wrong.invalid" if bad == "origin" and k == b"origin" else v)
                    for k, v in HEADERS
                )
                if bad != "csrf":
                    headers += ((b"x-trader-csrf", csrf.encode()),)
                body = intent().canonical_bytes()
                if bad == "extra":
                    body = body[:-1] + b',"actor":"HUMAN"}'
                elif bad == "duplicate":
                    body = b'{"proposal_id":"' + b"cd" * 32 + b'",' + body[1:]
                result = await http.exchange(
                    application, PATH, method="POST", cookie=cookie, headers=headers, body=body
                )
                expected = {
                    "csrf": 403,
                    "origin": 403,
                    "extra": 400,
                    "duplicate": 400,
                    "wrong_challenge": 503,
                }
                assert result.status == expected[bad]
                assert ingress.confirmations == []
                assert ingress.rows == []

        async def bounded() -> None:
            async with asyncio.timeout(WAIT):
                await run()

        try:
            asyncio.run(bounded())
        finally:
            store.close()


def test_observer_cancellation_retires_native_stream_and_keeps_completed_component_full(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with original.owners(tmp_path) as (custody, security, clock, _entropy):
        cookie, csrf, _token = original.paired(custody, security)
        store = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        store.open_writer(core_database_settings(tmp_path), wait_for_dead_holder=True)
        ingress = Ingress(store.core_writer, clock, clock.monotonic_ns() + WAIT_NS, mode="pause")

        async def run() -> None:
            async with peer(tmp_path / "core.sock", monkeypatch, ingress.receive) as client:
                revoker = PromotionDeviceRevoker(custody, client)
                producer = PortalPromotionHTTP(
                    security, client, OriginalPromotionPairingIssuer(custody, client, revoker)
                )
                task = asyncio.create_task(
                    producer.approve(facts(csrf=csrf), cookie, intent().canonical_bytes())
                )
                await ingress.observed.wait()
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
                assert len(ingress.rows) == 1
                assert client._cleanup is None
                assert not client.promotion_revocation_debt

        async def bounded() -> None:
            async with asyncio.timeout(WAIT):
                await run()

        try:
            asyncio.run(bounded())
        finally:
            store.close()
