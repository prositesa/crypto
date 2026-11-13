"""One Core probe after genuine sign-in completion, with no automatic retry.

Notifications only wake the consumer. Native current STATUS, HUMAN journal
lineage, settings, installation and the original runtime/budget decide whether
the single original probe may run. Startup STATUS and durable result-driven
backoff remain separate capabilities; outcome OK is never a canary verdict.
"""

from __future__ import annotations

import asyncio
import os
from functools import partial
from typing import TYPE_CHECKING

from trader.agent.brain.accounts import AccountBook, signin_session_id_of
from trader.agent.brain.budget import BudgetRefusedError, CallBudget
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.runtime import BrainJob, BrainRuntime, RuntimeRefusedError
from trader.config.brain_keys import AI_EARLY_FORECAST_DEADLINE_S
from trader.sys.service.brain_admin import SettingsFile
from trader.sys.service.brain_canary import (
    HumanCanaryOwner,
    _consume,
    _Issued,
    _native_method,
)
from trader_domain.brain_canary import CANARY_SCHEMA_ID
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
    from trader.agent.brain.runtime import CallReceipt, _CompletedStatus

_HUMAN_BINDING = HumanCanaryOwner.check_binding
_RUNTIME_OPERATIONS = {
    "signin_view": BrainRuntime.signin_view,
    "runner_session": BrainRuntime.runner_session,
    "_installation_check": BrainRuntime._installation_check,  # noqa: SLF001 -- Defining native admission operation.
    "_eligible_state": BrainRuntime._eligible_state,  # noqa: SLF001 -- Defining native account/cooldown operation.
}
_PARKED = CallBudget._parked  # noqa: SLF001 -- Retain the defining original pure budget guard.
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


class AutomaticCanaryOwner:
    def __init__(self, human: HumanCanaryOwner) -> None:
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
            await self.event.wait()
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
        for (provider, account), completed in tuple(runtime._status_completed.items()):  # noqa: SLF001 -- These are native original receipts, never supplied DATA/DTO authority.
            if provider in policy.enabled:
                model = models.get((provider, "forecaster"))
                spec = runtime._specs.get(provider)  # noqa: SLF001 -- Existing current installation-owned catalog only.
                if type(model) is str and spec is not None and model_accepted(spec, model):
                    AutomaticCanaryOwner._consider(self, provider, account, completed, model)

    def _consider(
        self, provider: ProviderId, account: str, completed: _CompletedStatus, model: str
    ) -> None:
        runtime = self.human.runtime
        view = BrainRuntime.signin_view(runtime, completed.intent.session_id)
        if (
            view is None
            or view.state is not SignInState.DONE_OK
            or (view.provider_id, view.account_id) != (provider, account)
        ):
            return
        entries = BrainJournal.replay(runtime.journal)
        source = _signin_source(entries, provider, account, view.session_id)
        if self._seen.get(provider) == source.record_hash or AutomaticCanaryOwner._busy(
            self, provider
        ):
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
        except BudgetRefusedError as error:
            if error.reason not in {BrainReason.CLI_ERROR, BrainReason.QUOTA_EXHAUSTED}:
                raise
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
    ) -> None:
        human, runtime = self.human, self.human.runtime
        values = SettingsFile.effective_values(human.files, human.files.values)
        lifetime = values[AI_EARLY_FORECAST_DEADLINE_S.name]
        now = runtime.clock.now_utc_ns()
        if type(lifetime) is not int or lifetime <= 0:
            raise RuntimeRefusedError("CANARY_SETTINGS_UNAVAILABLE")
        duration = min(lifetime, 300) * NS_PER_S
        if type(now) is not int or not 0 <= now <= MAX_INT64 - duration:
            raise RuntimeRefusedError("CANARY_OWNER_UNAVAILABLE")
        scope = signin_canary_scope_id_of(source.record_hash)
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
