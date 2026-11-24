"""Same-owner current STATUS admission; never a synthetic sign-in or paid call.

The original runtime owns all sending, host capacity, reports and uncertain debt.
VERSION requires the same native history's qualified, permanently consumed event.
"""

from __future__ import annotations

from inspect import getattr_static
from types import FunctionType, MethodType
from typing import TYPE_CHECKING

from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.runtime import (
    BrainRuntime,
    CurrentStatusIntent,
    InstallationHeldError,
    RuntimeRefusedError,
    Session,
)
from trader.sys.service.brain_account_context import AccountContextPublisher
from trader.sys.service.brain_admin import SettingsFile
from trader.sys.service.brain_installation_history import NativeHistory
from trader.sys.service.brain_status_current import (
    CoreStatusCurrentProducer,
    StartupStatusSeed,
    StatusCurrentUnavailableError,
    VersionStatusSeed,
)
from trader_domain.brain_ids import current_status_operation_id_of
from trader_domain.brain_records import VersionStatusConsumptionRecordV1
from trader_domain.canonical_json import canonical_sha256

if TYPE_CHECKING:
    from trader_domain.brain_catalog import ProviderId
    from trader_domain.clock import Clock


def _definitions() -> None:
    for owner, name, source, code in _DEFINITIONS:
        if getattr_static(owner, name, None) is not source or source.__code__ is not code:
            raise RuntimeRefusedError("CURRENT_STATUS_OWNER_REQUIRED")


def _method(owner: object, name: str, source: FunctionType) -> bool:
    if name in vars(owner) or getattr_static(type(owner), name, None) is not source:
        return False
    actual = getattr(owner, name, None)
    return type(actual) is MethodType and actual.__self__ is owner and actual.__func__ is source


class CurrentStatusOwner:
    """Original owners and native history, one stable attempt, no SID authority."""

    def __init__(
        self,
        runtime: BrainRuntime,
        files: SettingsFile,
        contexts: AccountContextPublisher,
        producer: CoreStatusCurrentProducer,
        history: NativeHistory,
    ) -> None:
        _definitions()
        if (
            type(runtime) is not BrainRuntime
            or type(files) is not SettingsFile
            or type(contexts) is not AccountContextPublisher
            or type(producer) is not CoreStatusCurrentProducer
            or type(history) is not NativeHistory
            or history.runtime is not runtime
        ):
            raise RuntimeRefusedError("CURRENT_STATUS_OWNER_REQUIRED")
        self.runtime, self.files, self.contexts, self.producer = runtime, files, contexts, producer
        self.history = history
        self._original = runtime, files, contexts, producer, history
        self._journal, self._clock = runtime.journal, runtime.clock
        self._started = self._closed = self._bound = False
        self._waiting: dict[ProviderId, Session] = {}
        self._notified: dict[ProviderId, Session] = {}
        self._attempts: set[str] = set()
        CurrentStatusOwner.check_binding(self)
        BrainRuntime.bind_current_status_owner(runtime, self)
        self._bound = True

    @property
    def journal(self) -> BrainJournal:
        return self._journal

    @property
    def clock(self) -> Clock:
        return self._clock

    def check_binding(self) -> None:
        _definitions()
        runtime, files, contexts, producer, history = self._original
        if (
            type(self) is not CurrentStatusOwner
            or (
                self.runtime is not runtime
                or self.files is not files
                or self.contexts is not contexts
                or self.producer is not producer
                or self.history is not history
            )
            or type(self._journal) is not BrainJournal
            or runtime.journal is not self._journal
            or runtime.clock is not self._clock
            or (self._bound and runtime._current_status_owner is not self)  # noqa: SLF001 -- Exact constructor-bound native owner, never a caller flag.
            or files._journal is not self._journal  # noqa: SLF001 -- Exact existing same-owner composition/lifecycle, never caller metadata authority.
            or contexts.journal is not self._journal
            or contexts.clock is not self._clock
            or producer._runtime is not runtime  # noqa: SLF001 -- Exact existing same-owner composition/lifecycle, never caller metadata authority.
            or producer._contexts is not contexts  # noqa: SLF001 -- Exact existing same-owner composition/lifecycle, never caller metadata authority.
            or runtime._status_contexts is not contexts  # noqa: SLF001 -- Exact existing same-owner composition/lifecycle, never caller metadata authority.
        ):
            raise RuntimeRefusedError("CURRENT_STATUS_OWNER_REQUIRED")
        for owner, name, source, _code in _DEFINITIONS:
            instance = next(
                (
                    actual
                    for actual in (self, runtime, files, contexts, producer, history, self._journal)
                    if type(actual) is owner
                ),
                None,
            )
            if instance is not None and not _method(instance, name, source):
                raise RuntimeRefusedError("CURRENT_STATUS_OWNER_REQUIRED")
        NativeHistory.check_binding(history)
        SettingsFile.check(files)
        policy, models = SettingsFile.preview(files, files.values)
        if runtime.settings != policy or runtime._models != models:  # noqa: SLF001 -- Exact existing same-owner composition/lifecycle, never caller metadata authority.
            raise RuntimeRefusedError("CURRENT_STATUS_SETTINGS_REQUIRED")

    def start(self) -> None:
        CurrentStatusOwner.check_binding(self)
        if (
            self._started
            or self._closed
            or not self.runtime.available
            or self.runtime._task is None  # noqa: SLF001 -- Exact existing same-owner composition/lifecycle, never caller metadata authority.
            or self.runtime._task.done()  # noqa: SLF001 -- Exact existing same-owner composition/lifecycle, never caller metadata authority.
        ):
            raise RuntimeRefusedError("CURRENT_STATUS_OWNER_REQUIRED")
        self._started = True

    def notify_startup(self, session: Session) -> None:
        """Only the actual post-echo listener calls this synchronous admission."""
        CurrentStatusOwner.check_binding(self)
        if self._closed:
            return
        if (
            not self._started
            or type(session) is not Session
            or BrainRuntime.runner_session(self.runtime, session.provider_id) is not session
        ):
            raise RuntimeRefusedError("CURRENT_SESSION_REQUIRED")
        if self._notified.get(session.provider_id) is session:
            return
        self._notified[session.provider_id] = session
        self._waiting[session.provider_id] = session
        CurrentStatusOwner.poll(self)

    def poll(self) -> None:
        """Original runtime wakes retry only unpaid admission held by genuine debt."""
        CurrentStatusOwner.check_binding(self)
        if not self._started or self._closed:
            return
        CoreStatusCurrentProducer.prune_retired(self.producer)
        for provider, session in tuple(self._waiting.items()):
            if self.runtime._sessions.get(provider) is not session:  # noqa: SLF001 -- Exact existing same-owner composition/lifecycle, never caller metadata authority.
                del self._waiting[provider]
                continue
            try:
                if not BrainRuntime.current_status_idle(self.runtime, session):
                    continue
                seed = CurrentStatusOwner._prepare(self, session)
            except (StatusCurrentUnavailableError, InstallationHeldError):
                continue
            # Operation IDs consume strict native DATA; purpose/time refresh cannot remint.
            current_status_operation_id_of(seed.operation)
            operation = seed.operation
            attempt_key = (
                seed.transition.event_id()
                if type(seed) is VersionStatusSeed
                else canonical_sha256(
                    (
                        operation.provider.value,
                        operation.account_id,
                        operation.account_add_record_hash,
                        operation.activation_record_hash,
                        operation.context_generation,
                        operation.start_nonce,
                        operation.boot_id,
                        operation.time_namespace,
                        operation.stable_installation_sha256,
                    )
                )
            )
            del self._waiting[provider]
            if attempt_key in self._attempts:
                continue
            self._attempts.add(attempt_key)  # Reserved before publication or any await.
            CoreStatusCurrentProducer.revalidate_seed(self.producer, seed)
            intent = AccountContextPublisher.publish_current_status(
                self.contexts,
                session,
                seed.operation,
                seed.installation_sha256,
            )
            try:
                CoreStatusCurrentProducer.bind_startup(self.producer, seed, intent)
                if type(seed) is VersionStatusSeed:
                    CurrentStatusOwner._consume_version(self, seed, intent)
                BrainRuntime.admit_current_status(self.runtime, self, session, intent)
            except BaseException as primary:
                try:
                    AccountContextPublisher.retire_current_status(self.contexts, intent)
                except BaseException as secondary:  # noqa: BLE001 -- Retain actual primary identity after attempted original permit cleanup.
                    primary.add_note(
                        "CURRENT_STATUS_PUBLICATION_CLEANUP:" + type(secondary).__name__
                    )
                    self.runtime._broken = True  # noqa: SLF001 -- Exact existing same-owner composition/lifecycle, never caller metadata authority.
                raise

    def _prepare(self, session: Session) -> StartupStatusSeed:
        startup = CoreStatusCurrentProducer.prepare_startup(self.producer, session)
        transition = NativeHistory.transition(self.history, session.provider_id)
        if transition is None:
            return startup
        return CoreStatusCurrentProducer.prepare_version(
            self.producer,
            session,
            self.history,
            transition,
        )

    def _consume_version(self, seed: VersionStatusSeed, intent: CurrentStatusIntent) -> None:
        CoreStatusCurrentProducer.revalidate_seed(self.producer, seed)
        AccountContextPublisher.check_current_status(self.contexts, intent)
        operation, transition = intent.operation, seed.transition
        record = VersionStatusConsumptionRecordV1(
            at_utc_ns=self.clock.now_utc_ns(),
            provider_id=operation.provider,
            source_event_id=transition.event_id(),
            previous_installation_sha256=transition.previous_installation_sha256,
            stable_installation_sha256=transition.stable_installation_sha256,
            old_accepted_record_hash=transition.old_accepted_record_hash,
            old_retired_record_hash=transition.old_retired_record_hash,
            new_accepted_record_hash=transition.new_accepted_record_hash,
            purpose="VERIFIED_VERSION",
            account_id=operation.account_id,
            account_add_record_hash=operation.account_add_record_hash,
            activation_record_hash=operation.activation_record_hash,
            context_generation=operation.context_generation,
            start_nonce=operation.start_nonce,
            boot_id=operation.boot_id,
            time_namespace=operation.time_namespace,
            operation_id=intent.operation_id,
            context_ref=intent.context_ref,
            context_sha256=intent.context_sha256,
            observed_installation_sha256=intent.observed_installation_sha256,
            issued_mono_ns=intent.issued_mono_ns,
            expires_mono_ns=intent.expires_mono_ns,
        )
        NativeHistory.consume(self.history, record)
        # The native returned permit and original seed are rechecked after fsync.
        CoreStatusCurrentProducer.revalidate_seed(self.producer, seed)
        AccountContextPublisher.check_current_status(self.contexts, intent)
        NativeHistory.check_operation(self.history, intent)

    def check_intent(self, session: Session, intent: CurrentStatusIntent) -> None:
        CurrentStatusOwner.check_binding(self)
        if not self._started or self._closed:
            raise RuntimeRefusedError("CURRENT_STATUS_OWNER_REQUIRED")
        try:
            CoreStatusCurrentProducer.check_startup_intent(self.producer, session, intent)
        except StatusCurrentUnavailableError:
            raise RuntimeRefusedError("SIGNED_IN_CONTEXT_REQUIRED") from None

    def retire_intent(self, intent: CurrentStatusIntent, *, completed: bool) -> None:
        CurrentStatusOwner.check_binding(self)
        if type(completed) is not bool:
            raise RuntimeRefusedError("CURRENT_STATUS_OWNER_REQUIRED")
        if completed:
            row = self.producer._startup_bound.get(intent.operation_id)  # noqa: SLF001 -- Exact existing same-owner composition/lifecycle, never caller metadata authority.
            if row is None:
                raise StatusCurrentUnavailableError
            CoreStatusCurrentProducer.check_startup_intent(self.producer, row.seed.session, intent)
        AccountContextPublisher.retire_current_status(self.contexts, intent)
        if completed:
            CoreStatusCurrentProducer.retain_completed_startup(self.producer, intent)

    def check_completed(self, session: Session, intent: CurrentStatusIntent) -> None:
        CurrentStatusOwner.check_binding(self)
        if not self._started or self._closed:
            raise RuntimeRefusedError("SIGNED_IN_CONTEXT_REQUIRED")
        try:
            CoreStatusCurrentProducer.check_completed_startup(self.producer, session, intent)
        except StatusCurrentUnavailableError:
            raise RuntimeRefusedError("SIGNED_IN_CONTEXT_REQUIRED") from None

    def prune_retired(self) -> None:
        """Pure ownership/definition checks only; no settings/file/Clock IO here."""
        _definitions()
        runtime, _files, contexts, producer, history = self._original
        if (
            type(self) is not CurrentStatusOwner
            or self.runtime is not runtime
            or self.contexts is not contexts
            or self.producer is not producer
            or self.history is not history
        ):
            raise RuntimeRefusedError("CURRENT_STATUS_OWNER_REQUIRED")
        NativeHistory.check_binding(history)
        CoreStatusCurrentProducer.prune_retired(producer)

    def begin_close(self) -> None:
        """Nonthrowing admission flag; no owner check, IO or retirement here."""
        self._closed = True

    async def close(self) -> None:
        CurrentStatusOwner.begin_close(self)
        CurrentStatusOwner.check_binding(self)
        BrainRuntime._revoke_all_current_statuses(self.runtime)  # noqa: SLF001 -- Original collector attempts every row before raising its actual primary.
        if self.runtime._current_status_exchanges:  # noqa: SLF001 -- Exact existing same-owner composition/lifecycle, never caller metadata authority.
            raise RuntimeRefusedError("STATUS_CLEANUP_UNCONFIRMED")


_DEFINITIONS = tuple(
    (owner, name, source, source.__code__)
    for owner, names in (
        (
            CurrentStatusOwner,
            (
                "__init__",
                "check_binding",
                "start",
                "notify_startup",
                "poll",
                "_prepare",
                "_consume_version",
                "check_intent",
                "retire_intent",
                "check_completed",
                "begin_close",
                "close",
                "prune_retired",
            ),
        ),
        (
            BrainRuntime,
            (
                "bind_current_status_owner",
                "current_status_idle",
                "admit_current_status",
                "runner_session",
                "_revoke_all_current_statuses",
                "current_status_proof_retained",
            ),
        ),
        (SettingsFile, ("check", "preview")),
        (
            AccountContextPublisher,
            ("publish_current_status", "check_current_status", "retire_current_status"),
        ),
        (
            CoreStatusCurrentProducer,
            (
                "prepare_startup",
                "revalidate_seed",
                "bind_startup",
                "check_startup_intent",
                "check_completed_startup",
                "retain_completed_startup",
                "current_startup",
                "revalidate_startup",
                "_owner",
                "_startup_selection",
                "_observe_startup",
                "prepare_version",
                "_observe_version",
                "_revalidate_version_seed",
                "_check_version_intent",
                "prune_retired",
            ),
        ),
        (NativeHistory, ("check_binding", "transition", "consume", "check_operation")),
        (BrainJournal, ("replay", "append")),
    )
    for name in names
    for source in (getattr_static(owner, name),)
    if type(source) is FunctionType
)
