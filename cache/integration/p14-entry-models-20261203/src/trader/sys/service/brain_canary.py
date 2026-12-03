"""Core-owned HUMAN canary requests through the existing accounted invocation path.

An accepted request is no successful provider result. The original runtime owns
admission, debit, native STATUS/context and completion. A done/cancelled Future
alone never retires its pending debit. No watcher, retry, model/account selection
fallback or readiness setter lives here.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING

from trader.agent.brain.accounts import AccountBook
from trader.agent.brain.budget import BudgetRefusedError
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.runtime import (
    BrainJob,
    BrainRuntime,
    CallReceipt,
    CoreInvocationProducer,
    RuntimeRefusedError,
)
from trader.config.brain_keys import AI_EARLY_FORECAST_DEADLINE_S
from trader.sys.service.brain_account_context import AccountContextPublisher
from trader.sys.service.brain_admin import SettingsFile
from trader_domain.brain_canary import CANARY_SCHEMA_ID
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_ids import MAX_INT64, canary_scope_id_of, request_id_of
from trader_domain.brain_invocation import InvocationIntent
from trader_domain.brain_records import (
    AdminVerb,
    AiCallRecord,
    AiCallRecordV4,
    AiDispatchRecord,
    BrainAdminRecord,
    JournalEntry,
)
from trader_domain.brain_specs import model_accepted
from trader_domain.brain_wire import BrainCallRequest, BrainReason, CallPurpose
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_S

if TYPE_CHECKING:
    import asyncio

_NONCE_BYTES = 16
# Existing C9 cloud ceiling; native role/profile/remaining limits stay smaller.
_CEILING_S = 300


@dataclass(frozen=True, slots=True)
class CanaryTarget:
    """Current private Core inputs, not an admission or native execution receipt."""

    provider_id: ProviderId
    account_id: str
    model_id: str
    lifetime_s: int


@dataclass(slots=True)
class _Issued:
    job: BrainJob
    future: asyncio.Future[CallReceipt]
    receipt: CallReceipt | None = None
    failure: BaseException | None = None


def _consume(issued: _Issued, future: asyncio.Future[CallReceipt]) -> None:
    """Retain the original outcome; this callback reads no service or native owner."""
    if future is not issued.future:
        raise RuntimeRefusedError("CANARY_OWNER_UNAVAILABLE")
    if not future.cancelled():
        issued.failure = future.exception()
        if issued.failure is None:
            issued.receipt = future.result()


class HumanCanaryOwner:
    def __init__(
        self,
        runtime: BrainRuntime,
        files: SettingsFile,
        contexts: AccountContextPublisher,
        producer: CoreInvocationProducer,
    ) -> None:
        if (
            type(runtime) is not BrainRuntime
            or type(files) is not SettingsFile
            or type(contexts) is not AccountContextPublisher
            or type(producer) is not CoreInvocationProducer
        ):
            raise RuntimeRefusedError("CANARY_OWNER_UNAVAILABLE")
        if (
            type(runtime.journal) is not BrainJournal
            or files._journal is not runtime.journal  # noqa: SLF001 -- Composition: the settings file shares the runtime journal.
            or contexts.journal is not runtime.journal
            or contexts.clock is not runtime.clock
            or producer.journal is not runtime.journal
            or producer.clock is not runtime.clock
            or producer._publisher is not contexts  # noqa: SLF001 -- Composition: the invocation producer publishes through these contexts.
            or runtime._invocations is not producer  # noqa: SLF001 -- Composition: the runtime already bound this producer.
            or runtime._status_contexts is not contexts  # noqa: SLF001 -- Composition: the same native STATUS publisher.
            or runtime._login_contexts is not contexts  # noqa: SLF001 -- Composition: the same native login publisher.
        ):
            raise RuntimeRefusedError("CANARY_OWNER_UNAVAILABLE")
        self.runtime, self.files, self.contexts = runtime, files, contexts
        self._producer = producer
        self._journal, self._clock = runtime.journal, runtime.clock
        self._started = self._closed = False
        self._calls: dict[ProviderId, _Issued] = {}

    def check_binding(
        self,
        runtime: BrainRuntime,
        files: SettingsFile,
        contexts: AccountContextPublisher | None,
    ) -> None:
        """A composition caller's runtime, settings and contexts must be this owner's."""
        if runtime is not self.runtime or files is not self.files or contexts is not self.contexts:
            raise RuntimeRefusedError("CANARY_OWNER_UNAVAILABLE")

    def start(self) -> None:
        if (
            self._started
            or self._closed
            or not self.runtime.available
            or self.runtime._task is None  # noqa: SLF001 -- Observe the actual original runtime lifecycle; no caller-ready flag.
            or self.runtime._task.done()  # noqa: SLF001
        ):
            raise RuntimeRefusedError("CANARY_OWNER_UNAVAILABLE")
        self._started = True

    def close(self) -> None:
        """Close admission synchronously; original Futures/debits remain runtime-owned.

        Completion callbacks capture only their own _Issued/Future DATA. They
        may safely retain its outcome after this owner/journal has closed; no
        task, descriptor, cancellation, retry or cleanup claim is introduced.
        """
        self._closed = True

    def _retire_index(self, provider: ProviderId, now: int) -> None:
        issued = self._calls.get(provider)
        if issued is None:
            return
        request = issued.job.request
        runtime = self.runtime
        if (
            request.request_id in runtime._pending  # noqa: SLF001 -- The original owner retains uncertain delivery debt even after Future failure.
            or request.request_id in runtime._queued  # noqa: SLF001 -- A cancelled Future does not remove original queued work synchronously.
        ):
            raise RuntimeRefusedError("CANARY_CALLS_BUSY")
        entries = BrainJournal.replay(self._journal)
        dispatches = [
            entry.record
            for entry in entries
            if type(entry.record) is AiDispatchRecord
            and entry.record.request_id == request.request_id
        ]
        calls = [
            entry.record
            for entry in entries
            if isinstance(entry.record, (AiCallRecord, AiCallRecordV4))
            and entry.record.request_id == request.request_id
        ]
        if len(dispatches) > 1 or len(calls) > 1:
            raise RuntimeRefusedError("CANARY_OWNER_UNAVAILABLE")
        if calls and not dispatches:
            raise RuntimeRefusedError("CANARY_OWNER_UNAVAILABLE")
        if dispatches and (
            dispatches[0].provider_id,
            dispatches[0].account_id,
            dispatches[0].model_id,
            dispatches[0].deadline_utc_ns,
        ) != (provider, request.account_id, request.model_id, request.deadline_utc_ns):
            raise RuntimeRefusedError("CANARY_OWNER_UNAVAILABLE")
        if calls:
            call = calls[0]
            if isinstance(call, AiCallRecordV4):
                if (
                    not dispatches
                    or call.dispatch != dispatches[0]
                    or not any(
                        entry.record == call.dispatch
                        and entry.record_hash == call.dispatch_record_hash
                        for entry in entries
                    )
                ):
                    raise RuntimeRefusedError("CANARY_OWNER_UNAVAILABLE")
                identity = (
                    call.dispatch.provider_id,
                    call.dispatch.account_id,
                    call.dispatch.model_id,
                    call.dispatch.deadline_utc_ns,
                )
            else:
                identity = (
                    call.result.provider_id,
                    call.result.account_id,
                    call.result.model,
                    call.deadline_utc_ns,
                )
            if identity != (
                provider,
                request.account_id,
                request.model_id,
                request.deadline_utc_ns,
            ):
                raise RuntimeRefusedError("CANARY_OWNER_UNAVAILABLE")
        if (
            calls
            or (not dispatches and issued.future.done())
            or (dispatches and now > request.deadline_utc_ns)
        ):
            # Only this local index retires. A deadline is the original budget
            # expiry, not proof of native process/slot retirement; original
            # runtime/native admission remains mandatory for the next request.
            del self._calls[provider]
            return
        raise RuntimeRefusedError("CANARY_CALLS_BUSY")

    def prepare(self, provider: ProviderId) -> CanaryTarget:
        if not self._started or self._closed or not self.runtime.available:
            raise RuntimeRefusedError("CANARY_OWNER_UNAVAILABLE")
        if type(provider) is not ProviderId:
            raise RuntimeRefusedError("CANARY_OWNER_UNAVAILABLE")
        SettingsFile.check(self.files)
        policy, models = SettingsFile.preview(self.files, self.files.values)
        if self.runtime.settings != policy or self.runtime._models != models:  # noqa: SLF001 -- Compare the actual configured runtime with the native HUMAN settings owner.
            raise RuntimeRefusedError("CANARY_SETTINGS_UNAVAILABLE")
        if provider not in policy.enabled:
            raise RuntimeRefusedError("PROVIDER_DISABLED")
        now = self._clock.now_utc_ns()
        if type(now) is not int or not 0 <= now <= MAX_INT64:
            raise RuntimeRefusedError("CANARY_OWNER_UNAVAILABLE")
        HumanCanaryOwner._retire_index(self, provider, now)
        book = AccountBook.of(self._journal)
        active = book.current(provider, now)
        account = None if active is None else book.account(provider, active.account_id)
        if active is None or account is None or account.removed_utc_ns is not None:
            raise RuntimeRefusedError("ACTIVE_ACCOUNT_REQUIRED")
        model = models.get((provider, "forecaster"))
        spec = self.runtime._specs.get(provider)  # noqa: SLF001 -- Current installation-owned spec; no catalog fallback or invented model.
        if type(model) is not str or spec is None or not model_accepted(spec, model):
            raise RuntimeRefusedError("CONFIGURED_MODEL_REQUIRED")
        BrainRuntime._installation_check(self.runtime, provider)  # noqa: SLF001 -- Reuse the actual original installation owner.
        session = BrainRuntime.runner_session(self.runtime, provider)
        BrainRuntime._completed_status(self.runtime, session, active.account_id)  # noqa: SLF001 -- Native completed STATUS receipt remains indispensable.
        try:
            BrainRuntime._eligible_state(self.runtime, provider, active.account_id)  # noqa: SLF001 -- Reuse original current account/availability restrictions.
        except BudgetRefusedError as error:
            if error.reason is not BrainReason.CLI_ERROR:
                raise
            raise RuntimeRefusedError("CANARY_CALLS_BUSY") from None
        values = SettingsFile.effective_values(self.files, self.files.values)
        lifetime = values[AI_EARLY_FORECAST_DEADLINE_S.name]
        if type(lifetime) is not int or lifetime <= 0:
            raise RuntimeRefusedError("CANARY_SETTINGS_UNAVAILABLE")
        return CanaryTarget(provider, active.account_id, model, min(lifetime, _CEILING_S))

    def submit(self, entry: JournalEntry) -> None:
        """Called only after the exact HUMAN TEST append/fsync, never by a runner."""
        if type(entry) is not JournalEntry or type(entry.record) is not BrainAdminRecord:
            raise RuntimeRefusedError("CANARY_OWNER_UNAVAILABLE")
        record = entry.record
        if record.verb is not AdminVerb.TEST or record.provider_id is None:
            raise RuntimeRefusedError("CANARY_OWNER_UNAVAILABLE")
        target = HumanCanaryOwner.prepare(self, record.provider_id)
        if (
            entry not in BrainJournal.replay(self._journal)
            or record.account_id != target.account_id
            or record.before_sha256 != self.files.current_digest
            or record.after_sha256 != self.files.current_digest
        ):
            raise RuntimeRefusedError("CANARY_OWNER_UNAVAILABLE")
        now = self._clock.now_utc_ns()
        duration = target.lifetime_s * NS_PER_S
        if type(now) is not int or not 0 <= now <= MAX_INT64 - duration:
            raise RuntimeRefusedError("CANARY_OWNER_UNAVAILABLE")
        scope = canary_scope_id_of(entry.record_hash)
        nonce = os.urandom(_NONCE_BYTES).hex()
        echo = canonical_bytes({"ok": True, "echo": nonce}).decode("ascii")
        request = BrainCallRequest(
            request_id=request_id_of(scope, Role.FORECASTER, target.provider_id, 0),
            cycle_id=scope,
            role=Role.FORECASTER,
            purpose=CallPurpose.PROBE,
            output_schema_id=CANARY_SCHEMA_ID,
            pack_sha256=None,
            pack_ref=None,
            system_text="",
            user_text="Reply with exactly this JSON object and no other text: " + echo,
            model_id=target.model_id,
            account_id=target.account_id,
            deadline_utc_ns=now + duration,
        )
        job = BrainJob(
            target.provider_id, request, None, None, 0, 0, None, nonce, InvocationIntent.probe()
        )
        future = BrainRuntime.submit(self.runtime, job)
        issued = _Issued(job, future)
        self._calls[target.provider_id] = issued
        future.add_done_callback(partial(_consume, issued))
