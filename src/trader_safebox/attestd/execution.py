"""Concrete SafeBox owned-pipe execution and IMAGE PTY adapters (SI4.7).

Production composition supplies the paired sbox charter.get producer and the
protected Core account-operation reader. Their absence holds the affected
operation BEFORE any helper request. Only root can establish actual selected
HOME custody. No credential file is opened and no approval flag is used.
"""

from __future__ import annotations

import asyncio
import hashlib
import os
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, Protocol

from trader_safebox.attestd.drain import Drained, drain_owned_pipes, limits_for
from trader_safebox.attestd.helper_client import (
    HelperClient,
    HelperError,
    HelperHeldError,
    HelperRefusalError,
    HelperSession,
    TerminalReceipt,
    now,
    validate_account_binding,
)
from trader_safebox.attestd.live_watch import watch_for
from trader_safebox.attestd.local_render_protocol import (
    LocalRenderContext,
    LocalRenderReplyV1,
    LocalRenderRequestV1,
)
from trader_safebox.attestd.protocol import BoundCall, CallRunV2, bind_call
from trader_safebox.attestd.render import (
    MAX_CHARTER_BYTES,
    PromptTooLargeError,
    RenderedPrompt,
    render_prompt,
)
from trader_safebox.attestd.reply import OutputStop, PreSpawnCode
from trader_safebox.attestd.server import ExecutedCall, PreSpawnRefusal
from trader_safebox.attestd.signin import OwnedPty, SignInError, SignInProcess, identifier
from trader_safebox.attestd.spawn_profile import (
    SCHEMALESS_KIND_NAMES,
    LaunchProfile,
    ProfileTable,
    RunKind,
)

if TYPE_CHECKING:
    from trader_safebox.vault.clock import Clock

_PIPE_COUNT: Final = 3


class CharterPort(Protocol):
    """Trusted SI4.7 sbox charter.get adapter, with exact authenticated stored bytes.

    The paired SboxClient implements this port; production composition supplies
    its actual installed-approval identity and authenticated transport.
    """

    async def charter_core(self) -> bytes: ...


@dataclass(frozen=True, slots=True)
class AccountBinding:
    """Core-bound prospective selection; root handoff must establish actual HOME custody.

    The optional fields preserve old DATA construction only. Missing context
    metadata never authorizes a credential-using helper request.
    """

    account_id: str
    provider: str
    cli_uid: int
    home: str
    context_ref: str | None = None
    context_sha256: str | None = None
    context_format: str | None = None


class AccountBindingPort(Protocol):
    """Bind protected Core intent to one prospective account operation.

    The concrete owner independently checks the immutable Core export. It
    cannot claim pre-provisioned HOME custody; root's leased handoff owns that.
    """

    async def bind(self, profile: LaunchProfile, account_id: str) -> AccountBinding: ...

    async def for_call(self, call: BoundCall) -> AccountBinding: ...

    async def revalidate(
        self, binding: AccountBinding, profile: LaunchProfile, *, call: BoundCall | None = None
    ) -> AccountBinding:
        """Re-read with a still-fresh cached native proof; no helper CLOCK RPC."""
        ...


class LocalRenderBindingPort(Protocol):
    """Same protected Core context owner; the original call methods remain unchanged."""

    async def for_local_render(
        self, call: BoundCall, request: LocalRenderRequestV1
    ) -> LocalRenderContext: ...


async def _writable(descriptor: int) -> None:
    loop = asyncio.get_running_loop()
    ready: asyncio.Future[None] = loop.create_future()

    def available() -> None:
        if not ready.done():
            ready.set_result(None)

    loop.add_writer(descriptor, available)
    try:
        await ready
    finally:
        loop.remove_writer(descriptor)


async def _write_owned(descriptor: int, data: bytes) -> bool:
    try:
        os.set_blocking(descriptor, False)
        remaining = memoryview(data)
        while remaining:
            try:
                count = os.write(descriptor, remaining)
            except BlockingIOError:
                await _writable(descriptor)
                continue
            if count <= 0:
                raise HelperError("owned CLI stdin refused")
            remaining = remaining[count:]
    except BrokenPipeError:
        # A CLI may refuse arguments/authentication without reading its input.
        # Keep draining its real failure; incomplete input can NEVER authorize
        # a successful answer, even if that CLI reports exit zero.
        return False
    else:
        return True
    finally:
        os.close(descriptor)


def _stop(receipt: TerminalReceipt, drained: Drained) -> OutputStop | None:
    if receipt.reason in {"DISCONNECTED", "INVALID_CONTROL"}:
        raise HelperHeldError("IMAGE control outcome refused")
    if (drained.stop is not None or drained.lockdown) and receipt.reason == "CANCELLED":
        return None  # The actual first live/cap stop is already in Drained.
    return {
        "EXITED": None,
        "RSS_LIMIT": OutputStop.RSS_LIMIT,
        "TIMEOUT": OutputStop.TIMEOUT,
        "CANCELLED": OutputStop.CANCELLED,
    }[receipt.reason]


class HelperExecution:
    """ExecutionPort: attestd renders, owns stdin and drains its own two pipes.

    Slot admission remains the server's existing SlotPool. The helper applies
    the approved C9 deadline/RSS/UID/tree independently. Here t_start is the
    SafeBox launch-request instant and t_end follows its actual cleanup receipt;
    these bound the real operation, not a fabricated child-spawn timestamp.
    """

    def __init__(
        self,
        profiles: ProfileTable,
        helper: HelperClient,
        clock: Clock,
        *,
        charter: CharterPort | None,
        accounts: AccountBindingPort | None = None,
        local_context: LocalRenderBindingPort | None = None,
    ) -> None:
        if (
            type(profiles) is not ProfileTable
            or type(helper) is not HelperClient
            or helper.clock is not clock
        ):
            raise HelperError("invalid trusted execution composition")
        profiles.__post_init__()
        self.profiles, self.helper, self.clock, self.charter = profiles, helper, clock, charter
        self.accounts = accounts
        self.local_context = local_context

    async def render_local(
        self, call: BoundCall, request: LocalRenderRequestV1
    ) -> LocalRenderReplyV1:
        """Recheck original Core/Charter inputs without helper spawn or attestation."""
        request.__post_init__()
        if (
            self.local_context is None
            or call.profile.provider != "ollama"
            or call.request != request.call
            or bind_call(call.request, peer_uid=call.profile.runner_uid, profiles=self.profiles)
            != call
        ):
            raise HelperHeldError("CHARTER_BINDING_REFUSED")
        before = await self.local_context.for_local_render(call, request)
        remaining = before.expires_mono_ns - now(self.clock)
        if remaining <= 0:
            raise HelperHeldError("CHARTER_BINDING_REFUSED")
        async with asyncio.timeout(
            min(self.helper.frame_timeout_ms / 1000, remaining / 1_000_000_000)
        ):
            rendered = await self._render(call)
            rechecked = await self._render(call)
            after = await self.local_context.for_local_render(call, request)
        if rendered is None or rendered != rechecked or before != after:
            raise HelperHeldError("CHARTER_BINDING_REFUSED")
        reply = LocalRenderReplyV1(
            call.profile.runner_uid,
            call.request.call_id,
            request.call_payload_sha256,
            call.request.model,
            request.call.body.schema_id or "",
            request.call.expected_charter_sha256,
            after,
            rendered,
        )
        reply.require_request(request, call.profile.runner_uid)
        return reply

    async def _render(self, call: BoundCall) -> RenderedPrompt | None:
        if call.request.kind.value in SCHEMALESS_KIND_NAMES:
            call.profile.frozen_command(call.request.kind.value)
            return None
        decision = call.request.kind is not RunKind.PROBE
        if decision and type(call.request) is not CallRunV2:
            raise HelperHeldError("CHARTER_BINDING_REFUSED")
        if self.charter is None:
            raise HelperHeldError("authenticated sbox charter.get producer unavailable")
        async with asyncio.timeout(self.helper.frame_timeout_ms / 1000):
            raw = await self.charter.charter_core()
        if type(raw) is not bytes or not 0 < len(raw) <= MAX_CHARTER_BYTES:
            raise HelperHeldError("authenticated charter bytes refused")
        if isinstance(call.request, CallRunV2) and (
            hashlib.sha256(raw).hexdigest() != call.request.expected_charter_sha256
        ):
            raise HelperHeldError("CHARTER_BINDING_REFUSED")
        try:
            text = raw.decode("utf-8")
        except UnicodeError:
            raise HelperHeldError("authenticated charter encoding refused") from None
        return render_prompt(call, text)

    async def _collect(
        self, session: HelperSession, call: BoundCall, rendered: RenderedPrompt | None
    ) -> tuple[Drained, TerminalReceipt, bool]:
        limits = limits_for(self.profiles, call.profile)
        watch = watch_for(call.profile, call.request.kind.value)
        descriptors = session.take_descriptors()
        if len(descriptors) != _PIPE_COUNT:
            for descriptor in descriptors:
                os.close(descriptor)
            raise HelperError("call did not receive three owned pipes")
        stdin_fd, stdout_fd, stderr_fd = descriptors
        data = b"" if rendered is None or call.profile.prompt_via != "STDIN" else rendered.prompt
        writer = asyncio.create_task(_write_owned(stdin_fd, data))
        reader = asyncio.create_task(
            drain_owned_pipes(stdout_fd, stderr_fd, limits=limits, watch=watch)
        )
        waiter = asyncio.create_task(session.wait())
        tasks = (writer, reader, waiter)
        pending: set[asyncio.Task[object]] = set(tasks)
        try:
            while True:
                completed, _ = await asyncio.wait(pending, return_when=asyncio.FIRST_COMPLETED)
                if writer in completed:
                    writer.result()
                    pending.discard(writer)
                if reader in completed:
                    drained = reader.result()
                    receipt = (
                        await session.cancel_and_wait()
                        if drained.stop is not None or drained.lockdown
                        else await waiter
                    )
                    async with asyncio.timeout(self.helper.cleanup_timeout_ms / 1000):
                        delivered = await writer
                    return drained, receipt, delivered
                if waiter in completed:
                    receipt = waiter.result()  # Actual receipt, never pipe EOF.
                    async with asyncio.timeout(self.helper.cleanup_timeout_ms / 1000):
                        drained = await reader
                        delivered = await writer
                    return drained, receipt, delivered
        finally:
            for task in tasks:
                if not task.done():
                    task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    async def execute(self, call: BoundCall) -> ExecutedCall | PreSpawnRefusal:
        if type(call) is not BoundCall or type(call.profile) is not LaunchProfile:
            raise HelperError("invalid bound execution call")
        rebound = bind_call(call.request, peer_uid=call.profile.runner_uid, profiles=self.profiles)
        if rebound != call:
            raise HelperError("execution profile differs from trusted source")
        binding = None
        if call.request.kind.value != "VERSION":
            if self.accounts is None:
                raise HelperHeldError("authenticated account context unavailable")
            async with asyncio.timeout(self.helper.frame_timeout_ms / 1000):
                binding = await self.accounts.for_call(call)
            validate_account_binding(binding, call.profile, call=call)
        try:
            rendered = await self._render(call)
        except PromptTooLargeError:
            return PreSpawnRefusal(PreSpawnCode.PROMPT_TOO_LARGE)
        start = now(self.clock)
        try:
            session = await self.helper.start_call(call, rendered, binding, accounts=self.accounts)
        except HelperRefusalError as error:
            if error.cleanup != "COMPLETE" or error.code not in {
                "NOT_SIGNED_IN",
                "ACCOUNT_METADATA_REFUSED",
                "PROFILE_HELD",
            }:
                raise
            return PreSpawnRefusal(PreSpawnCode(error.code))
        try:
            drained, receipt, delivered = await self._collect(session, call, rendered)
            stop = _stop(receipt, drained)
            if (
                not delivered
                and receipt.exit_code == 0
                and stop is None
                and drained.stop is None
                and not drained.lockdown
            ):
                raise HelperHeldError("successful CLI did not receive its complete input")  # noqa: TRY301 - close the owned confirmed session on refusal.
            return ExecutedCall(
                rendered,
                drained,
                receipt.exit_code,
                receipt.signal,
                stop,
                start,
                now(self.clock),
                terminal_receipt=receipt,
                account_context_format=None if binding is None else binding.context_format,
            )
        except BaseException:
            cleanup = asyncio.create_task(session.close())
            try:
                await asyncio.shield(cleanup)
            except BaseException:  # noqa: BLE001 - no cancellation path may imply cleanup success.
                self.helper.hold()
                raise HelperHeldError("CLI cleanup unconfirmed") from None
            raise
        finally:
            if session.connection.fileno() >= 0:
                await session.close()


class HelperSignInPort:
    """SignInPort backed by one received PTY and a real helper cleanup receipt."""

    def __init__(self, helper: HelperClient, *, accounts: AccountBindingPort | None) -> None:
        if type(helper) is not HelperClient:
            raise HelperError("invalid trusted sign-in composition")
        self.helper, self.accounts = helper, accounts

    async def start(self, profile: LaunchProfile, account_id: str) -> SignInProcess:
        if type(profile) is not LaunchProfile:
            raise HelperError("invalid sign-in profile")
        profile.require_ready()
        identifier(account_id)
        if self.accounts is None:
            raise HelperHeldError("authenticated account binding producer unavailable")
        async with asyncio.timeout(self.helper.frame_timeout_ms / 1000):
            binding = await self.accounts.bind(profile, account_id)
        validate_account_binding(binding, profile)
        if binding.account_id != account_id:
            raise HelperHeldError("authenticated account binding refused")
        # Only the opaque protected context identity crosses the private port.
        # Root independently selects and proves the actual per-account HOME.
        session = await self.helper.start_login(profile, binding, accounts=self.accounts)
        descriptors = session.take_descriptors()
        try:
            if len(descriptors) != 1:
                raise HelperError("login did not receive one owned PTY")  # noqa: TRY301 - close owned rights.

            async def wait() -> int:
                receipt = await session.wait()
                if receipt.reason != "EXITED" or receipt.exit_code is None:
                    raise SignInError("sign-in did not exit normally")  # noqa: TRY301
                return receipt.exit_code

            return OwnedPty(descriptors[0], wait=wait, cleanup=session.close)
        except BaseException:
            for descriptor in descriptors:
                os.close(descriptor)
            await session.close()
            raise
