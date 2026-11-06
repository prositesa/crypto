"""One account-operation owner on the actual shared provider slot and native Core/Root chain."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import TYPE_CHECKING, cast

from trader_safebox.attestd import account_protocol as wire
from trader_safebox.attestd.account_core_rpc import (
    AccountCoreRpc,
    OwnedAccountOperationHistory,
    OwnedLookupHistoryAck,
)
from trader_safebox.attestd.helper_client import (
    AccountOperationSession,
    HelperClient,
    HelperHeldError,
    OwnedAccountOperationResult,
    OwnedRetainedAccountOperationResult,
    now,
)
from trader_safebox.attestd.signin import SignInRelay
from trader_safebox.attestd.slots import Lease, SlotPool
from trader_safebox.attestd.spawn_profile import LaunchProfile, ProfileTable

if TYPE_CHECKING:
    from collections.abc import Coroutine
    from typing import Any

    from trader_safebox.attestd.spawn_profile import RegisteredAccountOperationProfile
    from trader_safebox.vault.clock import Clock


_PHASE_COUNT = 2


async def _await_result[T](task: asyncio.Task[T]) -> T:
    return await asyncio.shield(task)


async def _cancel_fanout[T](
    core: Coroutine[Any, Any, None],
    root: Coroutine[Any, Any, T],
) -> tuple[T, bool]:
    """Contain both actual owners; only the Root coroutine's genuine result carries its truth.

    This local orchestration creates no proof object. The concrete caller's native Core/Root
    methods enforce their original frame/cleanup bounds and native ownership independently.
    """
    core_outcome, root_outcome = await asyncio.gather(core, root, return_exceptions=True)
    if isinstance(root_outcome, BaseException):
        raise root_outcome
    return cast("T", root_outcome), not isinstance(core_outcome, BaseException)


@dataclass(frozen=True, slots=True)
class RetainedMetadata:
    ack: OwnedLookupHistoryAck
    deadline_ns: int


class HelperAccountExecution:
    def __init__(
        self,
        profiles: ProfileTable,
        slots: SlotPool,
        helper: HelperClient,
        clock: Clock,
        *,
        current: AccountCoreRpc,
        budgets: AccountCoreRpc,
    ) -> None:
        if (
            type(profiles) is not ProfileTable
            or type(slots) is not SlotPool
            or not slots.matches(profiles)
            or type(helper) is not HelperClient
            or helper.clock is not clock
            or type(current) is not AccountCoreRpc
            or current.clock is not clock
            or budgets is not current
        ):
            raise HelperHeldError("actual account operation owners required")
        self.profiles, self.slots, self.helper, self.clock = profiles, slots, helper, clock
        self.current = current
        self._debts: dict[str, Lease] = {}
        self._tasks: set[asyncio.Task[OwnedAccountOperationResult]] = set()
        self._cancels: dict[asyncio.Task[OwnedAccountOperationResult], asyncio.Event] = {}
        self._closed = False
        self._lookup_task: asyncio.Task[RetainedMetadata] | None = None

    def uses(self, profiles: ProfileTable, slots: SlotPool) -> bool:
        return self.profiles is profiles and self.slots is slots

    async def lookup_metadata(
        self,
        operation_id: str,
        *,
        expected_profile: LaunchProfile,
        expected_account: str,
    ) -> RetainedMetadata:
        """Read-only native history/Root/persistence chain, never an effect retry."""
        if self._closed or self._lookup_task is not None:
            raise HelperHeldError("account metadata owner unavailable")
        if (
            type(expected_profile) is not LaunchProfile
            or self.profiles.for_peer(expected_profile.runner_uid) is not expected_profile
        ):
            raise HelperHeldError("account metadata native profile differs")
        task = asyncio.create_task(self._lookup(operation_id, expected_profile, expected_account))
        self._lookup_task = task
        try:
            return await task
        finally:
            if not task.done():
                task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            if self._lookup_task is task:
                self._lookup_task = None

    async def _lookup(
        self,
        operation_id: str,
        profile: LaunchProfile,
        account: str,
    ) -> RetainedMetadata:
        started = last = now(self.clock)
        deadline = started + self.helper.frame_timeout_ms * 1_000_000
        wire.count(deadline)
        history: OwnedAccountOperationHistory | None = None
        result: OwnedRetainedAccountOperationResult | None = None

        def check() -> None:
            nonlocal last
            current = now(self.clock)
            wire.require(condition=last <= current < deadline and not self._closed)
            last = current

        try:
            check()
            history = await self.current.history(operation_id, deadline_ns=deadline)
            row = self.current.owned_history(history)
            check()
            wire.require(
                condition=row["stage"] == "UNKNOWN"
                and row["result"] is None
                and history.request.provider_id == profile.provider
                and history.request.account_id == account
                and self.profiles.for_peer(profile.runner_uid) is profile
            )
            result = await self.helper.lookup_account_operation(
                history.request,
                wire.digest(row["core_dispatch_claim_sha256"]),
                deadline_ns=deadline,
            )
            check()
            ack = await self.current.complete_lookup(
                history,
                result,
                helper=self.helper,
                deadline_ns=deadline,
            )
            check()
            return RetainedMetadata(ack, deadline)
        finally:
            if result is not None:
                self.helper.retire_retained_result(result)
            if history is not None:
                self.current.retire_history(history)

    async def execute(
        self,
        profile: LaunchProfile,
        request: wire.AccountOperationRequest,
        cancel: asyncio.Event,
        *,
        signin: SignInRelay | None = None,
    ) -> OwnedAccountOperationResult:
        if self._closed:
            raise HelperHeldError("account operation owner closed")
        task = asyncio.create_task(self._operate(profile, request, cancel, signin))
        self._cancels[task] = cancel
        self._tasks.add(task)

        def finished(work: asyncio.Task[OwnedAccountOperationResult]) -> None:
            self._tasks.discard(work)
            self._cancels.pop(work, None)
            if not work.cancelled():
                # Retain ownership through terminal and observe any late failure.
                work.exception()

        task.add_done_callback(finished)
        cancellation = asyncio.create_task(cancel.wait())
        try:
            done, _ = await asyncio.wait((task, cancellation), return_when=asyncio.FIRST_COMPLETED)
            if cancellation in done and cancel.is_set() and task not in done:
                try:
                    result, core_ok = await _cancel_fanout(
                        self.current.cancel(request, "CANCELLED"),
                        _await_result(task),
                    )
                    if (
                        not core_ok
                        and not self.current.revoked(request)
                        and not self.current.completed_clean(request, result, helper=self.helper)
                    ):
                        raise HelperHeldError("account operation Core revocation unconfirmed")  # noqa: TRY301 - Preserve Core debt after observing both owners.
                except BaseException:
                    # The original task remains owned; its finally retains admission debt.
                    if not task.done():
                        self.helper.hold()
                    raise
                return result
            return await asyncio.shield(task)
        except asyncio.CancelledError:
            cancel.set()
            try:
                async with asyncio.timeout(
                    (self.helper.frame_timeout_ms + self.helper.cleanup_timeout_ms) / 1000
                ):
                    result, core_ok = await _cancel_fanout(
                        self.current.cancel(request, "SESSION_ENDED"), _await_result(task)
                    )
                    if (
                        not core_ok
                        and not self.current.revoked(request)
                        and not self.current.completed_clean(request, result, helper=self.helper)
                    ):
                        raise HelperHeldError("account operation Core retirement unconfirmed")  # noqa: TRY301 - Preserve both owned outcomes before retaining uncertainty.
            except BaseException:  # noqa: BLE001 - retain the actual task/debt, never invent cleanup.
                self.helper.hold()
                raise HelperHeldError("account operation cancellation unconfirmed") from None
            raise
        finally:
            cancellation.cancel()
            await asyncio.gather(cancellation, return_exceptions=True)

    async def aclose(self) -> None:
        self._closed = True
        metadata = self._lookup_task
        if metadata is not None:
            metadata.cancel()
            await asyncio.gather(metadata, return_exceptions=True)
        for cancel in tuple(self._cancels.values()):
            cancel.set()
        tasks = tuple(self._tasks)
        if not tasks:
            return
        try:
            async with asyncio.timeout(
                (self.helper.frame_timeout_ms + self.helper.cleanup_timeout_ms) / 1000
            ):
                outcomes = await asyncio.gather(
                    *(asyncio.shield(task) for task in tasks), return_exceptions=True
                )
            if any(isinstance(value, BaseException) for value in outcomes):
                raise HelperHeldError("account operation shutdown incomplete")  # noqa: TRY301 - Hold native owner on any shutdown error.
        except BaseException:
            self.helper.hold()
            raise

    def _check_registered_verifier(
        self,
        metadata: dict[str, object],
        registered: RegisteredAccountOperationProfile,
    ) -> None:
        """DATA predicate only; native provenance and Core completion remain independent."""
        phases = metadata["phases"]
        if metadata["effect"] in {"SIGNED_OUT", "REMOVED"}:
            if not isinstance(phases, list) or len(phases) != _PHASE_COUNT:
                self.helper.hold()
                raise HelperHeldError("account operation verifier phase unavailable")
            verified = wire.phase(phases[1])
            terminal = verified["terminal"]
            if (
                verified["detector_id"] != registered.registration.parser_id
                or verified["detector_sha256"]
                != registered.registration.verifier_registration_sha256
                or not isinstance(terminal, dict)
                or terminal["wait_status"] != registered.registration.signed_out_wait_status
            ):
                self.helper.hold()
                raise HelperHeldError("account operation registered verifier differs")

    async def _operate(  # noqa: C901, PLR0912, PLR0915 - Keep claim, effect and containment ownership in one lifecycle.
        self,
        profile: LaunchProfile,
        request: wire.AccountOperationRequest,
        cancel: asyncio.Event,
        signin: SignInRelay | None,
    ) -> OwnedAccountOperationResult:
        request.bytes()
        if (
            type(profile) is not LaunchProfile
            or self.profiles.for_peer(profile.runner_uid) != profile
        ):
            raise HelperHeldError("account operation native profile differs")
        registered = self.profiles.account_operation_profile(profile.provider)
        if (
            request.provider_id != profile.provider
            or request.purpose not in registered.registration.purposes
        ):
            raise HelperHeldError("account operation captured purpose unavailable")
        if signin is not None and (
            type(signin) is not SignInRelay
            or not signin.uses(self.slots)
            or signin.active(profile.provider)
        ):
            raise HelperHeldError("account operation sign-in interlock held")
        if request.expires_mono_ns - request.issued_mono_ns > registered.timeout_ms * 1_000_000:
            raise HelperHeldError("account operation original registered lifetime differs")
        if cancel.is_set() or profile.provider in self._debts:
            raise HelperHeldError("account operation cancelled or cleanup held")
        lease = self.slots.acquire(profile.provider)  # Same pool refuses a matching CLI in flight.
        session: AccountOperationSession | None = None
        result: OwnedAccountOperationResult | None = None
        attempted = confirmed = claim_attempted = core_confirmed = False
        last = now(self.clock)

        def current_time() -> None:
            nonlocal last
            value = now(self.clock)
            if value < last or not request.issued_mono_ns <= value < request.expires_mono_ns:
                raise HelperHeldError("account operation original deadline or rollback refused")
            last = value

        try:
            current_time()
            current = await self.current.current(request)
            row = self.current.owned(current, profile, request)
            current_time()
            if (
                wire.count(row["expires_mono_ns"]) - wire.count(row["issued_mono_ns"])
                > registered.timeout_ms * 1_000_000
            ):
                raise HelperHeldError("account operation registered budget differs")
            if cancel.is_set():
                await self.current.cancel(request, "CANCELLED")
                raise HelperHeldError("account operation cancelled before claim")
            claim_attempted = True
            claim = await self.current.claim(request)
            current_time()
            current = self.current.owned_claim(claim, request)
            self.current.owned(current, profile, request)
            if cancel.is_set():
                await self.current.cancel(request, "CANCELLED")
                raise HelperHeldError("account operation cancelled before Root request")
            attempted = True
            session = await self.helper.start_account_operation(
                profile, request, claim, current, owner=self.current, cancel=cancel
            )
            completion = asyncio.create_task(session.wait_complete())
            cancelled = asyncio.create_task(cancel.wait())
            try:
                done, _ = await asyncio.wait(
                    (completion, cancelled), return_when=asyncio.FIRST_COMPLETED
                )
                if cancelled in done and cancel.is_set():
                    result, revoked = await _cancel_fanout(
                        self.current.cancel(request, "CANCELLED"),
                        session.cancel_and_wait(),
                    )
                    core_confirmed = revoked or self.current.revoked(request)
                else:
                    result = completion.result()
                if result is None:
                    raise HelperHeldError("account operation native result unavailable")
                await session.aclose()
                metadata = wire.decode(result.raw)
                confirmed = metadata["cleanup"] in {"COMPLETE", "NOT_STARTED"}
                self._check_registered_verifier(metadata, registered)
                # Real Root terminal is historical DATA even under revocation. Core independently
                # revalidates and commits it; runner reports cannot activate an account.
                await self.current.complete(result, helper=self.helper)
                core_confirmed = self.current.completed_clean(request, result, helper=self.helper)
                return result
            finally:
                cancelled.cancel()
                await asyncio.gather(cancelled, return_exceptions=True)
                if not completion.done():
                    completion.cancel()
                await asyncio.gather(completion, return_exceptions=True)
        finally:
            try:
                if session is not None and not confirmed and result is None:
                    result, revoked = await _cancel_fanout(
                        self.current.cancel(request, "SESSION_ENDED"),
                        session.cancel_and_wait(),
                    )
                    if result is None:
                        raise HelperHeldError("account operation native cleanup result unavailable")
                    await session.aclose()
                    cleanup = wire.decode(result.raw)["cleanup"]
                    confirmed = type(cleanup) is str and cleanup in {"COMPLETE", "NOT_STARTED"}
                    await self.current.complete(result, helper=self.helper)
                    core_confirmed = self.current.completed_clean(
                        request, result, helper=self.helper
                    )
            finally:
                if (not attempted and not claim_attempted) or (confirmed and core_confirmed):
                    self.slots.release(lease)
                else:
                    self._debts[profile.provider] = lease
                    if attempted and not confirmed:
                        self.helper.hold()
