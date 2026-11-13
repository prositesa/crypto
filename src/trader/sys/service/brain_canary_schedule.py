"""Core's budgeted canary sources and one owned deadline/Event wait.

Notifications only wake the consumer. Native current STATUS, HUMAN journal
lineage, settings, installation and the original runtime/budget decide whether
each counted probe may run. Native accepted verdicts alone reset backoff.
Startup/current STATUS remains separate; historical facts restore no readiness.
"""

from __future__ import annotations

import asyncio
import os
from functools import partial
from typing import TYPE_CHECKING

from trader.agent.brain.accounts import AccountBook, signin_session_id_of
from trader.agent.brain.budget import BudgetRefusedError, CallBudget
from trader.agent.brain.canary_schedule_history import CanaryScheduleHistory, ScheduledCanary
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.runtime import (
    BrainJob,
    BrainRuntime,
    RuntimeRefusedError,
    StatusIntent,
    _CompletedStatus,
)
from trader.config.brain_keys import AI_EARLY_FORECAST_DEADLINE_S
from trader.sys.service.brain_admin import SettingsFile
from trader.sys.service.brain_canary import (
    HumanCanaryOwner,
    _consume,
    _Issued,
    _native_method,
)
from trader_domain.brain_canary import CANARY_SCHEMA_ID
from trader_domain.brain_canary_schedule import due_after
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_ids import MAX_INT64, request_id_of, signin_canary_scope_id_of
from trader_domain.brain_invocation import InvocationIntent
from trader_domain.brain_records import (
    GENESIS_HASH,
    AdminVerb,
    AiCallRecord,
    AiDispatchRecord,
    BrainAdminRecord,
    CheckpointRecord,
    CheckpointRecordV2,
    DayAnchorRecord,
    JournalEntry,
)
from trader_domain.brain_specs import model_accepted
from trader_domain.brain_wire import BrainCallRequest, BrainReason, CallPurpose, SignInState
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_S

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from trader.agent.brain.runtime import CallReceipt

_HUMAN_BINDING = HumanCanaryOwner.check_binding
_RUNTIME_OPERATIONS = {
    "signin_view": BrainRuntime.signin_view,
    "runner_session": BrainRuntime.runner_session,
    "_installation_check": BrainRuntime._installation_check,  # noqa: SLF001 -- Defining native admission operation.
    "_eligible_state": BrainRuntime._eligible_state,  # noqa: SLF001 -- Defining native account/cooldown operation.
}
_PARKED = CallBudget._parked  # noqa: SLF001 -- Retain the defining original pure budget guard.
_BUDGET_AVAILABLE = CallBudget.check_probe_availability
_BUDGET_VIEW = CallBudget.view
_ROLLOVER = {DayAnchorRecord, CheckpointRecord, CheckpointRecordV2}
_HELD = frozenset(
    {
        "INSTALLATION_UNAVAILABLE",
        "RUNNER_UNAVAILABLE",
        "STATUS_OPERATION_IN_PROGRESS",
        "SIGNED_IN_CONTEXT_REQUIRED",
        "PROVIDER_DISABLED",
    }
)


def _signin_source(
    entries: tuple[JournalEntry, ...], provider: ProviderId, account: str, session_id: str
) -> JournalEntry:
    """Resolve exactly the original HUMAN mint prefix, including native rollover."""
    matches: list[JournalEntry] = []
    for index, entry in enumerate(entries):
        row = entry.record
        if (
            type(row) is not BrainAdminRecord
            or row.verb is not AdminVerb.SIGNIN_START
            or (row.provider_id, row.account_id) != (provider, account)
        ):
            continue
        prefix = index - 1
        while True:
            tip = GENESIS_HASH if prefix < 0 else entries[prefix].record_hash
            if signin_session_id_of(provider, account, tip) == session_id:
                matches.append(entry)
                break
            if prefix < 0 or type(entries[prefix].record) not in _ROLLOVER:
                break
            prefix -= 1
    if len(matches) != 1:
        raise RuntimeRefusedError("CANARY_SIGNIN_SOURCE_REQUIRED")
    return matches[0]


def _notify_done(
    event: asyncio.Event,
    watching: set[asyncio.Future[CallReceipt]],
    future: asyncio.Future[CallReceipt],
) -> None:
    """Release only our notification reference, never native debt or a call slot."""
    watching.discard(future)
    event.set()


async def _wait(event: asyncio.Event, delay_ns: int | None) -> None:
    """Only a notification/time wait; no availability or admission callback."""
    if delay_ns is None:
        await event.wait()
        return
    try:
        async with asyncio.timeout(delay_ns / NS_PER_S):
            await event.wait()
    except TimeoutError:
        pass


class AutomaticCanaryOwner:
    def __init__(
        self,
        human: HumanCanaryOwner,
        *,
        waiter: Callable[[asyncio.Event, int | None], Awaitable[None]] = _wait,
    ) -> None:
        if type(human) is not HumanCanaryOwner:
            raise RuntimeRefusedError("CANARY_OWNER_UNAVAILABLE")
        self.human = self._original_human = human
        self.event = asyncio.Event()
        self._event = self.event
        self._task: asyncio.Task[None] | None = None
        self._closed = False
        self._seen: dict[ProviderId, str] = {}
        self._calls: dict[ProviderId, _Issued] = {}
        self._watching: set[asyncio.Future[CallReceipt]] = set()
        self._waiter = waiter
        self._next_due: int | None = None
        BrainRuntime.bind_canary_event(human.runtime, self.event)
        AutomaticCanaryOwner.check_binding(self)

    def check_binding(self) -> None:
        human = self.human
        if (
            type(self) is not AutomaticCanaryOwner
            or human is not self._original_human
            or type(human) is not HumanCanaryOwner
            or self.event is not self._event
            or type(self.event) is not asyncio.Event
            or human.runtime._canary_event is not self.event  # noqa: SLF001 -- Exact notification binding, not a readiness assertion.
            or not _native_method(human, "check_binding", _HUMAN_BINDING)
            or any(
                not _native_method(human.runtime, name, operation)
                for name, operation in _RUNTIME_OPERATIONS.items()
            )
            or CallBudget._parked is not _PARKED  # noqa: SLF001 -- A substituted availability guard cannot qualify consumption.
            or type(human.runtime.budget) is not CallBudget
            or not _native_method(
                human.runtime.budget, "check_probe_availability", _BUDGET_AVAILABLE
            )
            or not _native_method(human.runtime.budget, "view", _BUDGET_VIEW)
            or human.runtime.budget._journal is not human.runtime.journal  # noqa: SLF001 -- Advisory projection must read the original financial owner.
            or human.runtime.budget._clock is not human.runtime.clock  # noqa: SLF001
        ):
            raise RuntimeRefusedError("CANARY_OWNER_UNAVAILABLE")
        _HUMAN_BINDING(human, human.runtime, human.files, human.contexts)

    def start(self) -> None:
        AutomaticCanaryOwner.check_binding(self)
        human = self.human
        if (
            self._task is not None
            or self._closed
            or not human._started  # noqa: SLF001 -- Observe original concrete owner lifetime.
            or human._closed  # noqa: SLF001
            or not human.runtime.available
            or human.runtime._task is None  # noqa: SLF001 -- Actual runtime task, not caller readiness.
            or human.runtime._task.done()  # noqa: SLF001
        ):
            raise RuntimeRefusedError("CANARY_OWNER_UNAVAILABLE")
        self._task = asyncio.create_task(self._pump())
        self.event.set()

    def begin_close(self) -> None:
        """Admission closes synchronously; no original Future is cancelled."""
        self._closed = True
        self.event.set()

    async def close(self) -> None:
        AutomaticCanaryOwner.begin_close(self)
        task, self._task = self._task, None
        if task is not None:
            await task

    async def _pump(self) -> None:
        while not self._closed:
            now = self.human.runtime.clock.now_utc_ns()
            delay = None if self._next_due is None else max(0, self._next_due - now)
            await self._waiter(self.event, delay)
            self.event.clear()
            if not self._closed:
                AutomaticCanaryOwner.consume(self)

    def _busy(self, provider: ProviderId) -> bool:
        runtime = self.human.runtime
        visible = {
            row[3].job.request.request_id
            for row in runtime._queue  # noqa: SLF001 -- Observe the actual published native heap, never a second ownership index.
        }
        visible.update(runtime._pending)  # noqa: SLF001 -- A send-in-progress row remains visible through its actual pending owner.
        if not runtime._queued <= visible:  # noqa: SLF001 -- The original sweep may temporarily retain deferred rows outside the heap.
            # Unknown hidden ownership is busy until the native owner publishes
            # its final queue and emits the existing notification.
            return True
        pending = [p for p in runtime._pending.values() if p.debit.provider_id is provider]  # noqa: SLF001 -- Native debt persists even after a Future is done.
        futures = [row.queued.future for row in pending]
        futures.extend(
            row[3].future
            for row in runtime._queue  # noqa: SLF001 -- Observe the original queued Future without changing its ownership.
            if row[3].job.provider_id is provider
        )
        for future in futures:
            if not future.done() and future not in self._watching:
                self._watching.add(future)
                # A wake asks for fresh native facts; it retires no debit or slot.
                future.add_done_callback(partial(_notify_done, self.event, self._watching))
        return bool(pending) or any(
            row[3].job.provider_id is provider
            for row in runtime._queue  # noqa: SLF001 -- Preserve original queued work until its owner actually removes it.
        )

    def consume(self) -> None:
        """Revalidate original owners and current native facts at every consumption."""
        AutomaticCanaryOwner.check_binding(self)
        human, runtime = self.human, self.human.runtime
        if self._closed or human._closed or not runtime.available:  # noqa: SLF001 -- Shared admission closes before shutdown awaits.
            return
        if self._task is None or self._task.done() or not human._started:  # noqa: SLF001 -- Observe original owned task lifetimes at consumption too.
            raise RuntimeRefusedError("CANARY_OWNER_UNAVAILABLE")
        SettingsFile.check(human.files)
        policy, models = SettingsFile.preview(human.files, human.files.values)
        if runtime.settings != policy or runtime._models != models:  # noqa: SLF001 -- Exact current HUMAN projection, no model default.
            raise RuntimeRefusedError("CANARY_SETTINGS_UNAVAILABLE")
        self._next_due = None
        now = due_after(runtime.clock.now_utc_ns(), 0)
        history = CanaryScheduleHistory(runtime.journal)
        for provider in sorted(policy.enabled, key=lambda value: value.value):
            # Validate original clock progress/ledger even while a source is due
            # in the future. The returned accounting view grants nothing.
            _BUDGET_VIEW(runtime.budget, provider)
            if AutomaticCanaryOwner._busy(self, provider):
                continue
            model = models.get((provider, "forecaster"))
            spec = runtime._specs.get(provider)  # noqa: SLF001 -- Original installation-owned catalog only.
            if type(model) is not str or spec is None or not model_accepted(spec, model):
                continue
            AutomaticCanaryOwner._consume_provider(self, provider, model, history, now)

    def _consume_provider(
        self, provider: ProviderId, model: str, history: CanaryScheduleHistory, now: int
    ) -> None:
        runtime = self.human.runtime
        retry = history.backoff(provider)
        if retry is not None:
            AutomaticCanaryOwner._scheduled(self, retry, provider, model, history, now)
            return
        # Original unattempted sign-in sources retain their identity through
        # no-debit deferral. No in-memory seen flag substitutes for admission.
        submitted = False
        for (owner, account), completed in tuple(runtime._status_completed.items()):  # noqa: SLF001 -- Native original receipts only; unknown future families are held.
            if (
                owner is not provider
                or type(completed) is not _CompletedStatus
                or not AutomaticCanaryOwner._old_receipt(self, provider, account, completed)
            ):
                continue
            source = _signin_source(history.entries, provider, account, completed.intent.session_id)
            if not history.signin_consumed(provider, account, source):
                AutomaticCanaryOwner._consider(self, provider, account, completed, model)
                submitted = True
                break
        if submitted:
            return
        active = AccountBook.of(runtime.journal).current(provider, now)
        if active is None:
            return
        candidate = history.quota(provider, active.account_id) or history.idle(
            provider, active.account_id
        )
        if candidate is not None:
            AutomaticCanaryOwner._scheduled(self, candidate, provider, model, history, now)

    def _arm(self, due: int) -> None:
        due_after(due, 0)
        self._next_due = due if self._next_due is None else min(due, self._next_due)

    def _old_receipt(self, provider: ProviderId, account: str, row: object) -> bool:
        """Unsupported current-STATUS families never reach legacy session_id access."""
        return (
            type(row) is _CompletedStatus
            and type(row.intent) is StatusIntent
            and (row.intent.provider_id, row.intent.account_id) == (provider, account)
            and self.human.runtime._status_completed.get((provider, account)) is row  # noqa: SLF001 -- Exact original receipt pointer, never reconstructed history.
        )

    def _scheduled(
        self,
        source: ScheduledCanary,
        provider: ProviderId,
        model: str,
        history: CanaryScheduleHistory,
        now: int,
    ) -> None:
        if history.consumed(provider, source.scope_id):
            return
        account = source.account_id
        completed = self.human.runtime._status_completed.get((provider, account))  # noqa: SLF001 -- Only the actual old native receipt can qualify this producer.
        if not AutomaticCanaryOwner._old_receipt(self, provider, account, completed):
            return
        if source.due_utc_ns > now:
            AutomaticCanaryOwner._arm(self, source.due_utc_ns)
            return
        if not AutomaticCanaryOwner._available(self, provider, account, history.entries):
            return
        AutomaticCanaryOwner._submit(
            self, source.source, provider, account, model, history.entries, scope=source.scope_id
        )

    def _consider(
        self, provider: ProviderId, account: str, completed: _CompletedStatus, model: str
    ) -> None:
        runtime = self.human.runtime
        if not AutomaticCanaryOwner._old_receipt(self, provider, account, completed):
            return
        view = BrainRuntime.signin_view(runtime, completed.intent.session_id)
        if (
            view is None
            or view.state is not SignInState.DONE_OK
            or (view.provider_id, view.account_id) != (provider, account)
        ):
            return
        entries = BrainJournal.replay(runtime.journal)
        source = _signin_source(entries, provider, account, view.session_id)
        if AutomaticCanaryOwner._busy(self, provider):
            return
        if not AutomaticCanaryOwner._available(self, provider, account, entries):
            return
        added = AccountBook.of(runtime.journal).account(provider, account)
        if (
            added is None
            or added.removed_utc_ns is not None
            or runtime._status_completed.get((provider, account)) is not completed  # noqa: SLF001 -- Exact original row must still own the trigger.
        ):
            return
        AutomaticCanaryOwner._submit(self, source, provider, account, model, entries)

    def _available(
        self, provider: ProviderId, account: str, entries: tuple[JournalEntry, ...]
    ) -> bool:
        runtime = self.human.runtime
        try:
            BrainRuntime._installation_check(runtime, provider)  # noqa: SLF001 -- Original availability owner remains authoritative.
            session = BrainRuntime.runner_session(runtime, provider)
            BrainRuntime._completed_status(runtime, session, account)  # noqa: SLF001 -- No general positive report substitutes for this native receipt.
            BrainRuntime._eligible_state(runtime, provider, account)  # noqa: SLF001 -- Original account-operation/cooldown restrictions.
            _PARKED(entries, provider, account, runtime.clock.now_utc_ns())
            _BUDGET_AVAILABLE(runtime.budget, provider, account)
        except BudgetRefusedError as error:
            if error.reason not in {
                BrainReason.CLI_ERROR,
                BrainReason.QUOTA_EXHAUSTED,
                BrainReason.PACING_DEFERRED,
                BrainReason.SLOT_BUSY,
                BrainReason.DISABLED,
            }:
                raise
            if error.retry_utc_ns is not None and error.retry_utc_ns > runtime.clock.now_utc_ns():
                AutomaticCanaryOwner._arm(self, error.retry_utc_ns)
            return False
        except RuntimeRefusedError as error:
            if error.code not in _HELD:
                raise
            return False
        return True

    def _submit(
        self,
        source: JournalEntry,
        provider: ProviderId,
        account: str,
        model: str,
        entries: tuple[JournalEntry, ...],
        *,
        scope: str | None = None,
    ) -> None:
        human, runtime = self.human, self.human.runtime
        completed = runtime._status_completed.get((provider, account))  # noqa: SLF001 -- Recheck exact old family again at actual source consumption.
        if not AutomaticCanaryOwner._old_receipt(self, provider, account, completed):
            return
        session = BrainRuntime.runner_session(runtime, provider)
        BrainRuntime._completed_status(runtime, session, account)  # noqa: SLF001 -- Original native STATUS owner remains final before enqueue too.
        values = SettingsFile.effective_values(human.files, human.files.values)
        lifetime = values[AI_EARLY_FORECAST_DEADLINE_S.name]
        now = runtime.clock.now_utc_ns()
        if type(lifetime) is not int or lifetime <= 0:
            raise RuntimeRefusedError("CANARY_SETTINGS_UNAVAILABLE")
        duration = min(lifetime, 300) * NS_PER_S
        if type(now) is not int or not 0 <= now <= MAX_INT64 - duration:
            raise RuntimeRefusedError("CANARY_OWNER_UNAVAILABLE")
        scope = signin_canary_scope_id_of(source.record_hash) if scope is None else scope
        request_id = request_id_of(scope, Role.FORECASTER, provider, 0)
        if any(
            isinstance(e.record, (AiDispatchRecord, AiCallRecord))
            and e.record.request_id == request_id
            for e in entries
        ):
            self._seen[provider] = source.record_hash
            return
        nonce = os.urandom(16).hex()
        echo = canonical_bytes({"ok": True, "echo": nonce}).decode("ascii")
        request = BrainCallRequest(
            request_id=request_id,
            cycle_id=scope,
            role=Role.FORECASTER,
            purpose=CallPurpose.PROBE,
            output_schema_id=CANARY_SCHEMA_ID,
            pack_sha256=None,
            pack_ref=None,
            system_text="",
            user_text="Reply with exactly this JSON object and no other text: " + echo,
            model_id=model,
            account_id=account,
            deadline_utc_ns=now + duration,
        )
        job = BrainJob(provider, request, None, None, 0, 0, None, nonce, InvocationIntent.probe())
        future = BrainRuntime.submit(runtime, job)
        issued = _Issued(job, future)
        self._calls[provider] = issued
        self._seen[provider] = source.record_hash
        future.add_done_callback(partial(_consume, issued))
