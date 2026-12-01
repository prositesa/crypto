"""Actual STATUS execution through owned IMAGE streams; default missing code proof is HELD.

The trusted code-identity port must independently prove current installed code AND
current authenticated Core HELLO, not project desired profile pins as measurements.
It is deliberately absent by default; no VERSION call or fake factory substitutes.
"""

from __future__ import annotations

import asyncio
import os
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, Protocol, cast

from trader_safebox.attestd.drain import Drained, drain_owned_pipes, limits_for
from trader_safebox.attestd.execution import _stop
from trader_safebox.attestd.helper_client import (
    HelperClient,
    HelperHeldError,
    HelperRefusalError,
    HelperSession,
    TerminalReceipt,
)
from trader_safebox.attestd.live_watch import watch_for
from trader_safebox.attestd.output import digest, seal_output
from trader_safebox.attestd.reply import OutputStop
from trader_safebox.attestd.signin import SignInRelay
from trader_safebox.attestd.slots import Lease, SlotBusyError, SlotPool
from trader_safebox.attestd.spawn_profile import LaunchProfile, ProfileTable
from trader_safebox.attestd.status_current_wire import CurrentStatusDeniedError
from trader_safebox.attestd.status_protocol import (
    AccountStatusRequestV1,
    AccountStatusRequestV2,
    StatusBinding,
    StatusBindingPort,
    StatusBindingPortV2,
    StatusBindingV2,
    StatusNotStartedError,
    StatusOutput,
    StatusOutputV2,
    StatusRefused,
    StatusRefusedV2,
    encode_status_request,
    encode_status_request_v2,
    validate_status_binding,
    validate_status_binding_v2,
)

if TYPE_CHECKING:
    from trader_safebox.vault.clock import Clock


_PIPE_COUNT: Final = 3


@dataclass(frozen=True, slots=True)
class StatusCodeIdentity:
    provider_id: str
    runner_uid: int
    cli_version: str
    tree_sha256: str

    def check(self, profile: LaunchProfile) -> None:
        if (
            type(self) is not StatusCodeIdentity
            or type(self.runner_uid) is not int
            or any(
                type(value) is not str
                for value in (self.provider_id, self.cli_version, self.tree_sha256)
            )
            or (self.provider_id, self.runner_uid, self.cli_version, self.tree_sha256)
            != (profile.provider, profile.runner_uid, profile.version, profile.tree_sha256)
            or re.fullmatch(r"[0-9a-f]{64}", self.tree_sha256) is None
        ):
            raise HelperHeldError("current STATUS code identity unavailable")


class StatusIdentityPort(Protocol):
    """Trusted factory-owned current observation+Core HELLO proof; never caller DATA.

    Both methods must bind same approved release/profile, actual installed
    observation freshness/native boot-domain, and current authenticated runner
    HELLO generation. No approval boolean/desired-pin projection is sufficient.
    """

    async def current(
        self, profile: LaunchProfile, request: AccountStatusRequestV1
    ) -> StatusCodeIdentity: ...
    async def revalidate(
        self, identity: StatusCodeIdentity, profile: LaunchProfile, request: AccountStatusRequestV1
    ) -> None: ...


@dataclass(frozen=True, slots=True)
class _StatusInputs:
    profile: LaunchProfile
    request: AccountStatusRequestV1
    binding: StatusBinding
    code: StatusCodeIdentity
    accounts: StatusBindingPort
    identity: StatusIdentityPort
    cancel: asyncio.Event


class StatusIdentityPortV2(Protocol):
    """Same factory-owned native current proof for the exact no-SID family."""

    async def current_v2(
        self, profile: LaunchProfile, request: AccountStatusRequestV2
    ) -> StatusCodeIdentity: ...
    async def revalidate_v2(
        self, identity: StatusCodeIdentity, profile: LaunchProfile, request: AccountStatusRequestV2
    ) -> None: ...


@dataclass(frozen=True, slots=True)
class _CurrentStatusInputs:
    profile: LaunchProfile
    request: AccountStatusRequestV2
    binding: StatusBindingV2
    code: StatusCodeIdentity
    accounts: StatusBindingPortV2
    identity: StatusIdentityPortV2
    cancel: asyncio.Event


@dataclass(frozen=True, slots=True)
class _FamilyStatusInputs:
    profile: LaunchProfile
    request: AccountStatusRequestV1 | AccountStatusRequestV2
    binding: StatusBinding | StatusBindingV2
    code: StatusCodeIdentity
    accounts: StatusBindingPort
    identity: StatusIdentityPort
    cancel: asyncio.Event


@dataclass(slots=True)
class OwnedStatusResult:
    metadata: StatusOutput | StatusRefused | StatusOutputV2 | StatusRefusedV2
    descriptor: int | None = None

    def close(self) -> None:
        descriptor, self.descriptor = self.descriptor, None
        if descriptor is not None:
            os.close(descriptor)


class HelperStatusExecution:
    def __init__(
        self,
        profiles: ProfileTable,
        slots: SlotPool,
        helper: HelperClient,
        clock: Clock,
        *,
        accounts: StatusBindingPort | None = None,
        identity: StatusIdentityPort | None = None,
    ) -> None:
        if (
            type(profiles) is not ProfileTable
            or type(slots) is not SlotPool
            or not slots.matches(profiles)
            or type(helper) is not HelperClient
            or helper.clock is not clock
        ):
            raise HelperHeldError("invalid STATUS composition")
        profiles.__post_init__()
        self.profiles, self.slots, self.helper, self.clock = profiles, slots, helper, clock
        self.accounts, self.identity = accounts, identity
        self._debts: dict[str, Lease] = {}
        self._operations: set[asyncio.Task[OwnedStatusResult]] = set()
        self._abandoned: set[asyncio.Task[OwnedStatusResult]] = set()

    def uses(self, profiles: ProfileTable, slots: SlotPool) -> bool:
        return self.profiles is profiles and self.slots is slots

    async def execute(
        self,
        profile: LaunchProfile,
        request: AccountStatusRequestV1 | AccountStatusRequestV2,
        cancel: asyncio.Event,
        *,
        signin: SignInRelay | None = None,
    ) -> OwnedStatusResult:
        work = asyncio.create_task(self._operate(profile, request, cancel, signin))
        self._operations.add(work)
        work.add_done_callback(self._finished)
        try:
            return await asyncio.shield(work)
        except asyncio.CancelledError:
            cancel.set()
            try:
                async with asyncio.timeout(
                    (self.helper.frame_timeout_ms + self.helper.cleanup_timeout_ms) / 1000
                ):
                    result = await asyncio.shield(work)
                result.close()
            except BaseException:  # noqa: BLE001 -- repeated cancellation never confirms owned cleanup.
                self._abandon(work)
                self.helper.hold()
                raise HelperHeldError("STATUS cancellation cleanup unconfirmed") from None
            raise

    def _finished(self, work: asyncio.Task[OwnedStatusResult]) -> None:
        self._operations.discard(work)
        if not work.cancelled():
            error = work.exception()
            if work in self._abandoned and error is None:
                work.result().close()
        self._abandoned.discard(work)

    def _abandon(self, work: asyncio.Task[OwnedStatusResult]) -> None:
        if work.done():
            if not work.cancelled() and work.exception() is None:
                work.result().close()
        else:
            self._abandoned.add(work)

    async def _operate(  # noqa: C901, PLR0911, PLR0912 -- Exact typed preflight denial preserves original native cleanup/debt branches.
        self,
        profile: LaunchProfile,
        request: AccountStatusRequestV1 | AccountStatusRequestV2,
        cancel: asyncio.Event,
        signin: SignInRelay | None,
    ) -> OwnedStatusResult:
        accounts, identity = self.accounts, self.identity
        if accounts is None or identity is None:
            raise HelperHeldError("STATUS trusted producer unavailable")
        refusal = self._admission_code(profile, cancel, signin)
        if refusal is not None:
            return self._refused(profile, request, refusal)
        try:
            lease = self.slots.acquire(profile.provider)
        except SlotBusyError:
            return self._refused(profile, request, "SLOT_BUSY")
        session: HelperSession | None = None
        attempted = False
        confirmed = False
        try:
            try:
                binding, code = await self._preflight_family(profile, request, accounts, identity)
            except CurrentStatusDeniedError:
                if type(request) is not AccountStatusRequestV2:
                    raise
                cancel.set()
                return self._refused(profile, request, "CANCELLED")
            refusal = self._admission_code(profile, cancel, signin)
            if refusal is not None:
                return self._refused(profile, request, refusal)
            attempted = True
            try:
                session = await self._start_family(profile, request, binding, accounts=accounts)
            except StatusNotStartedError:
                confirmed = True
                return self._refused(profile, request, "ACCOUNT_METADATA_REFUSED")
            except HelperRefusalError as error:
                confirmed = error.cleanup == "COMPLETE"
                if not confirmed or error.code not in {
                    "NOT_SIGNED_IN",
                    "ACCOUNT_METADATA_REFUSED",
                    "PROFILE_HELD",
                }:
                    raise
                return self._refused(profile, request, error.code)
            if type(session) is not HelperSession or session.client is not self.helper:
                raise HelperHeldError("STATUS helper session owner differs")
            drained, receipt = await self._collect(session, profile, cancel)
            await session.close()
            confirmed = True
            return await self._output_family(
                _FamilyStatusInputs(profile, request, binding, code, accounts, identity, cancel),
                drained,
                receipt,
            )
        finally:
            try:
                if (
                    session is not None
                    and type(session) is HelperSession
                    and session.client is self.helper
                    and not confirmed
                    and session.connection.fileno() >= 0
                ):
                    await session.close()
                    confirmed = True
            finally:
                if confirmed or not attempted:
                    self.slots.release(lease)
                else:
                    self._debts[profile.provider] = lease
                    self.helper.hold()

    def _admission_code(
        self, profile: LaunchProfile, cancel: asyncio.Event, signin: SignInRelay | None
    ) -> str | None:
        if signin is not None:
            if type(signin) is not SignInRelay or not signin.uses(self.slots):
                raise HelperHeldError("STATUS relay pool differs")
            if signin.active(profile.provider):
                return "SIGN_IN_IN_PROGRESS"
        return "CANCELLED" if cancel.is_set() else None

    async def _preflight(
        self,
        profile: LaunchProfile,
        request: AccountStatusRequestV1,
        accounts: StatusBindingPort,
        identity: StatusIdentityPort,
    ) -> tuple[StatusBinding, StatusCodeIdentity]:
        encode_status_request(request)
        if (
            type(profile) is not LaunchProfile
            or self.profiles.for_peer(profile.runner_uid) != profile
        ):
            raise HelperHeldError("STATUS profile unavailable")
        profile.frozen_command("STATUS")
        async with asyncio.timeout(self.helper.frame_timeout_ms / 1000):
            binding = await accounts.for_status(
                profile,
                request.account_id,
                request.session_id,
                request.operation_id,
                request.context_sha256,
            )
            validate_status_binding(binding, profile, request)
            code = await identity.current(profile, request)
            if type(code) is not StatusCodeIdentity:
                raise HelperHeldError("STATUS code measurement unavailable")
            code.check(profile)
            await identity.revalidate(code, profile, request)
        return binding, code

    async def _output(
        self, run: _StatusInputs, drained: Drained, receipt: TerminalReceipt
    ) -> OwnedStatusResult:
        profile, request, binding, code = run.profile, run.request, run.binding, run.code
        accounts, identity, cancel = run.accounts, run.identity, run.cancel
        code.check(profile)
        stop = drained.stop or _stop(receipt, drained)
        if drained.lockdown:
            raise HelperHeldError("STATUS output lockdown refused")
        if cancel.is_set() and stop is None:
            stop = OutputStop.CANCELLED
        deny_cleanup = cancel.is_set() or (receipt.reason != "EXITED" and stop is not None)
        if not deny_cleanup:
            # Admission-capable observations require current context+code. Only
            # genuine cleaned cancellation/stops may retain original facts after
            # Core revoked its permit; they cannot become a signed-in success.
            async with asyncio.timeout(self.helper.frame_timeout_ms / 1000):
                await accounts.revalidate_status(binding, profile)
                await identity.revalidate(code, profile, request)
        elif stop is None:
            raise HelperHeldError("STATUS cleanup needs a deny-only stop")
        metadata = StatusOutput(
            profile.provider,
            profile.runner_uid,
            request,
            code.cli_version,
            code.tree_sha256,
            receipt,
            None if stop is None else stop.value,
            len(drained.stdout),
            len(drained.stderr),
            digest(drained.stdout),
            digest(drained.stderr),
        )
        descriptor = seal_output(drained.stdout, drained.stderr)
        return OwnedStatusResult(metadata, descriptor)

    def _refused(
        self,
        profile: LaunchProfile,
        request: AccountStatusRequestV1 | AccountStatusRequestV2,
        code: str,
    ) -> OwnedStatusResult:
        if type(request) is AccountStatusRequestV2:
            return OwnedStatusResult(
                StatusRefusedV2(profile.provider, profile.runner_uid, request, code)
            )
        if type(request) is not AccountStatusRequestV1:
            raise HelperHeldError("STATUS refusal family differs")
        return OwnedStatusResult(StatusRefused(profile.provider, profile.runner_uid, request, code))

    @staticmethod
    def _current_ports(
        accounts: StatusBindingPort, identity: StatusIdentityPort
    ) -> tuple[StatusBindingPortV2, StatusIdentityPortV2]:
        # These are the SAME trusted factory objects. Method presence grants no
        # readiness; each operation performs the independent native checks.
        if not all(
            callable(getattr(owner, name, None))
            for owner, name in (
                (accounts, "for_current_status"),
                (accounts, "revalidate_current_status"),
                (identity, "current_v2"),
                (identity, "revalidate_v2"),
            )
        ):
            raise HelperHeldError("current STATUS trusted producer unavailable")
        return cast("StatusBindingPortV2", accounts), cast("StatusIdentityPortV2", identity)

    async def _preflight_family(
        self,
        profile: LaunchProfile,
        request: AccountStatusRequestV1 | AccountStatusRequestV2,
        accounts: StatusBindingPort,
        identity: StatusIdentityPort,
    ) -> tuple[StatusBinding | StatusBindingV2, StatusCodeIdentity]:
        if type(request) is AccountStatusRequestV2:
            current_accounts, current_identity = self._current_ports(accounts, identity)
            return await self._preflight_current(
                profile, request, current_accounts, current_identity
            )
        if type(request) is not AccountStatusRequestV1:
            raise HelperHeldError("STATUS request family differs")
        return await self._preflight(profile, request, accounts, identity)

    async def _start_family(
        self,
        profile: LaunchProfile,
        request: AccountStatusRequestV1 | AccountStatusRequestV2,
        binding: StatusBinding | StatusBindingV2,
        *,
        accounts: StatusBindingPort,
    ) -> HelperSession:
        if type(request) is AccountStatusRequestV2:
            if type(binding) is not StatusBindingV2:
                raise HelperHeldError("current STATUS binding family differs")
            return await self.helper.start_current_status(
                profile, request, binding, accounts=cast("StatusBindingPortV2", accounts)
            )
        if type(request) is not AccountStatusRequestV1 or type(binding) is not StatusBinding:
            raise HelperHeldError("STATUS binding family differs")
        return await self.helper.start_status(profile, request, binding, accounts=accounts)

    async def _preflight_current(
        self,
        profile: LaunchProfile,
        request: AccountStatusRequestV2,
        accounts: StatusBindingPortV2,
        identity: StatusIdentityPortV2,
    ) -> tuple[StatusBindingV2, StatusCodeIdentity]:
        encode_status_request_v2(request)
        if (
            type(profile) is not LaunchProfile
            or self.profiles.for_peer(profile.runner_uid) != profile
        ):
            raise HelperHeldError("current STATUS profile unavailable")
        profile.frozen_command("STATUS")
        async with asyncio.timeout(self.helper.frame_timeout_ms / 1000):
            binding = await accounts.for_current_status(profile, request)
            validate_status_binding_v2(binding, profile, request)
            code = await identity.current_v2(profile, request)
            if type(code) is not StatusCodeIdentity:
                raise HelperHeldError("current STATUS code measurement unavailable")
            code.check(profile)
            await identity.revalidate_v2(code, profile, request)
        return binding, code

    async def _output_family(
        self,
        run: _FamilyStatusInputs,
        drained: Drained,
        receipt: TerminalReceipt,
    ) -> OwnedStatusResult:
        profile, request, binding, code = run.profile, run.request, run.binding, run.code
        accounts, identity, cancel = run.accounts, run.identity, run.cancel
        if type(request) is AccountStatusRequestV2:
            if type(binding) is not StatusBindingV2:
                raise HelperHeldError("current STATUS output family differs")
            current_accounts, current_identity = self._current_ports(accounts, identity)
            return await self._output_current(
                _CurrentStatusInputs(
                    profile, request, binding, code, current_accounts, current_identity, cancel
                ),
                drained,
                receipt,
            )
        if type(request) is not AccountStatusRequestV1 or type(binding) is not StatusBinding:
            raise HelperHeldError("STATUS output family differs")
        return await self._output(
            _StatusInputs(profile, request, binding, code, accounts, identity, cancel),
            drained,
            receipt,
        )

    async def _output_current(
        self, run: _CurrentStatusInputs, drained: Drained, receipt: TerminalReceipt
    ) -> OwnedStatusResult:
        profile, request, binding, code = run.profile, run.request, run.binding, run.code
        accounts, identity, cancel = run.accounts, run.identity, run.cancel
        code.check(profile)
        stop = drained.stop or _stop(receipt, drained)
        if drained.lockdown:
            raise HelperHeldError("current STATUS output lockdown refused")
        if cancel.is_set() and stop is None:
            stop = OutputStop.CANCELLED
        deny_cleanup = cancel.is_set() or (receipt.reason != "EXITED" and stop is not None)
        if not deny_cleanup:
            try:
                async with asyncio.timeout(self.helper.frame_timeout_ms / 1000):
                    await accounts.revalidate_current_status(binding, profile)
                    await identity.revalidate_v2(code, profile, request)
            except CurrentStatusDeniedError:
                # The original _operate already collected terminal+pipe EOF and
                # closed this actual HelperSession. Denial supplies no cleanup
                # fact: it only cancels this owned observation's eligibility.
                cancel.set()
                stop = OutputStop.CANCELLED
        elif stop is None:
            raise HelperHeldError("current STATUS cleanup needs a deny-only stop")
        metadata = StatusOutputV2(
            profile.provider,
            profile.runner_uid,
            request,
            code.cli_version,
            code.tree_sha256,
            receipt,
            None if stop is None else stop.value,
            len(drained.stdout),
            len(drained.stderr),
            digest(drained.stdout),
            digest(drained.stderr),
        )
        return OwnedStatusResult(metadata, seal_output(drained.stdout, drained.stderr))

    async def _collect(
        self,
        session: HelperSession,
        profile: LaunchProfile,
        cancel: asyncio.Event,
    ) -> tuple[Drained, TerminalReceipt]:
        limits = limits_for(self.profiles, profile)
        watch = watch_for(profile, "STATUS")
        descriptors = session.take_descriptors()
        if len(descriptors) != _PIPE_COUNT:
            for descriptor in descriptors:
                os.close(descriptor)
            raise HelperHeldError("STATUS requires three owned pipes")
        stdin, stdout, stderr = descriptors
        os.close(stdin)  # Empty STATUS input: genuine EOF, no prompt/model/call.run.
        reader = asyncio.create_task(drain_owned_pipes(stdout, stderr, limits=limits, watch=watch))
        waiter = asyncio.create_task(session.wait())
        cancelled = asyncio.create_task(cancel.wait())
        try:
            pending: set[asyncio.Task[object]] = {reader, waiter, cancelled}
            receipt: TerminalReceipt | None = None
            while True:
                done, _ = await asyncio.wait(pending, return_when=asyncio.FIRST_COMPLETED)
                if cancelled in done:
                    receipt = await session.cancel_and_wait()
                    break
                if reader in done:
                    drained = reader.result()
                    if drained.stop is not None or drained.lockdown:
                        receipt = await session.cancel_and_wait()
                        break
                    pending.discard(reader)
                if waiter in done:
                    receipt = waiter.result()
                    break
            if receipt is None:
                raise HelperHeldError("STATUS terminal missing")
            async with asyncio.timeout(self.helper.cleanup_timeout_ms / 1000):
                drained = await reader
            return drained, receipt
        finally:
            for task in (reader, waiter, cancelled):
                if not task.done():
                    task.cancel()
            await asyncio.gather(reader, waiter, cancelled, return_exceptions=True)
