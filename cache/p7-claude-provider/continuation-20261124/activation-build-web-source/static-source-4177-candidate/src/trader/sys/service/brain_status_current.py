"""Core-owned measured STATUS identity; authenticated SafeBox delivery is separate.

No constructor DATA, desired profile, HELLO alone or exported record establishes
native authority. The fixed installation reader and current Runtime owners do.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, replace
from typing import cast

from trader.agent.brain.accounts import AccountBook
from trader.agent.brain.runtime import BrainRuntime, CurrentStatusIntent, Session, StatusIntent
from trader.sys.service.brain_account_context import AccountContextPublisher, ContextIdentity
from trader.sys.service.brain_installation import decode_specs, installed_snapshot
from trader.sys.service.brain_installation_history import NativeHistory
from trader_domain.brain_catalog import UID_OF, ProviderId
from trader_domain.brain_ids import (
    MAX_INT64,
    CurrentStatusOperationData,
    current_status_operation_id_of,
)
from trader_domain.brain_records import VersionTransitionData
from trader_domain.brain_specs import StatusParser
from trader_domain.brain_wire import AccountStatusCheckV2, RunnerHello
from trader_domain.canonical_json import canonical_bytes, canonical_sha256, loads_strict

_MAX_AGE_MS = 300_000


class StatusCurrentUnavailableError(RuntimeError):
    def __init__(self) -> None:
        super().__init__("STATUS_CURRENT_UNAVAILABLE")


@dataclass(frozen=True, slots=True)
class StatusCurrent:
    """Immutable retained facts, not a transferable authorization token."""

    provider_id: ProviderId
    account_id: str
    session_id: str
    operation_id: str
    context_sha256: str
    runner_uid: int
    cli_version: str
    tree_sha256: str
    start_nonce: str
    boot_id: str
    time_namespace: str
    release: bytes
    installation_sha256: str
    measured_mono_ns: int
    expires_mono_ns: int


@dataclass(frozen=True, slots=True)
class _Owned:
    identity: StatusCurrent
    session: Session
    intent: StatusIntent
    data: bytes


@dataclass(frozen=True, slots=True, repr=False)
class StartupStatusSeed:
    """Retained initial observation DATA; identity in the defining owner is required."""

    session: Session
    operation: CurrentStatusOperationData
    release: bytes
    observed_data: bytes
    measured_mono_ns: int

    @property
    def installation_sha256(self) -> str:
        return hashlib.sha256(self.observed_data).hexdigest()


@dataclass(frozen=True, slots=True, repr=False)
class VersionStatusSeed(StartupStatusSeed):
    """Original producer's captured native event; DATA alone grants no dispatch."""

    history: NativeHistory
    transition: VersionTransitionData


@dataclass(frozen=True, slots=True, repr=False)
class StartupStatusCurrent:
    """Exact current-operation native facts; never a caller authority DTO."""

    provider_id: ProviderId
    account_id: str
    operation_id: str
    context_sha256: str
    runner_uid: int
    cli_version: str
    tree_sha256: str
    start_nonce: str
    boot_id: str
    time_namespace: str
    release: bytes
    installation_sha256: str
    measured_mono_ns: int
    expires_mono_ns: int
    purpose: str
    account_add_record_hash: str
    activation_record_hash: str
    context_generation: int
    stable_installation_sha256: str
    observed_installation_sha256: str


@dataclass(slots=True, repr=False)
class _StartupOwned:
    seed: StartupStatusSeed
    intent: CurrentStatusIntent
    identity: StartupStatusCurrent | None = None
    completed: bool = False


class CoreStatusCurrentProducer:
    """One actual same-Runtime/publisher/Clock owner, no caller-selected reader."""

    def __init__(self, runtime: BrainRuntime, contexts: AccountContextPublisher) -> None:
        if type(runtime) is not BrainRuntime or type(contexts) is not AccountContextPublisher:
            raise StatusCurrentUnavailableError
        self._runtime, self._contexts = runtime, contexts
        self._owned: dict[ProviderId, _Owned] = {}
        self._startup_prepared: dict[ProviderId, StartupStatusSeed] = {}
        self._startup_bound: dict[str, _StartupOwned] = {}
        self._owner()

    def _owner(self) -> None:
        if (
            self._runtime._status_contexts is not self._contexts  # noqa: SLF001 -- Exact existing Runtime owner; no new binding authority.
            or self._contexts.clock is not self._runtime.clock
            or self._contexts.journal is not self._runtime.journal
        ):
            raise StatusCurrentUnavailableError

    def _fence(self, session: Session, intent: StatusIntent) -> tuple[ContextIdentity, RunnerHello]:
        self._owner()
        if type(session) is not Session or type(intent) is not StatusIntent:
            raise StatusCurrentUnavailableError
        intent.__post_init__()
        hello = RunnerHello.model_validate(session.hello.model_dump(), strict=True)
        if (
            self._runtime.runner_session(intent.provider_id) is not session
            or session.provider_id is not intent.provider_id
            or session.peer_uid != UID_OF[intent.provider_id] + 30
            or hello.provider_id is not intent.provider_id
            or hello.start_nonce != intent.start_nonce
            or self._runtime.pending_status(session, intent.session_id) is not intent
        ):
            raise StatusCurrentUnavailableError
        return self._contexts._measured(), hello  # noqa: SLF001 -- Same bound native measurement owner as the protected STATUS file.

    def _observe(self, session: Session, intent: StatusIntent) -> tuple[StatusCurrent, bytes]:
        before, hello = self._fence(session, intent)
        snapshot = installed_snapshot(self._runtime.clock, max_age_ms=_MAX_AGE_MS)
        # The guarded reader has decoded precisely this single retained copy.
        value = cast("dict[str, object]", loads_strict(snapshot.data))
        rows = cast("list[dict[str, object]]", value["observations"])
        row = next(row for row in rows if row["provider_id"] == intent.provider_id.value)
        after, current = self._fence(session, intent)
        decode_specs(
            snapshot.data,
            now_mono_ns=self._runtime.clock.monotonic_ns(),
            boot_id=after.boot_id,
            time_namespace=after.time_namespace,
            max_age_ms=_MAX_AGE_MS,
        )
        if (
            before != after
            or hello != current
            or (value["boot_id"], value["time_namespace"])
            != (before.boot_id, before.time_namespace)
            or (row["runner_uid"], row["cli_version"], row["tree_sha256"])
            != (session.peer_uid, hello.cli_version, hello.tree_sha256)
        ):
            raise StatusCurrentUnavailableError
        return StatusCurrent(
            intent.provider_id,
            intent.account_id,
            intent.session_id,
            intent.operation_id,
            intent.context_sha256,
            session.peer_uid,
            cast("str", row["cli_version"]),
            cast("str", row["tree_sha256"]),
            hello.start_nonce,
            before.boot_id,
            before.time_namespace,
            canonical_bytes(value["release"]),
            hashlib.sha256(snapshot.data).hexdigest(),
            cast("int", row["measured_mono_ns"]),
            intent.expires_mono_ns,
        ), snapshot.data

    def current(self, session: Session, intent: StatusIntent) -> StatusCurrent:
        """Bind measured code to the exact actual pending operation and HELLO."""
        try:
            result, data = self._observe(session, intent)
            self._owned[result.provider_id] = _Owned(result, session, intent, data)
        except (OSError, ValueError, RuntimeError, KeyError, TypeError, StopIteration):
            raise StatusCurrentUnavailableError from None
        else:
            return result

    def revalidate(self, identity: StatusCurrent) -> None:
        """Re-read native custody/freshness and require this owner's exact record."""
        try:
            if type(identity) is not StatusCurrent:
                raise StatusCurrentUnavailableError
            owned = self._owned.get(identity.provider_id)
            if owned is None or owned.identity is not identity:
                raise StatusCurrentUnavailableError
            current, data = self._observe(owned.session, owned.intent)
            if current != identity or data != owned.data:
                raise StatusCurrentUnavailableError
        except (OSError, ValueError, RuntimeError, KeyError, TypeError, StopIteration):
            raise StatusCurrentUnavailableError from None

    def _startup_selection(self, session: Session) -> tuple[str, str, str, int]:
        self._owner()
        if (
            type(session) is not Session
            or self._runtime.runner_session(session.provider_id) is not session
            or session.peer_uid != UID_OF[session.provider_id] + 30
            or session.hello.provider_id is not session.provider_id
            or session.provider_id not in self._runtime.settings.enabled
        ):
            raise StatusCurrentUnavailableError
        self._runtime._installation_check(session.provider_id)  # noqa: SLF001 -- Original defining installation admission owner.
        spec = self._runtime._specs.get(session.provider_id)  # noqa: SLF001 -- Actual current installation-owned spec, no fallback catalog.
        if (
            spec is None
            or (spec.version_pin, spec.tree_sha256)
            != (session.hello.cli_version, session.hello.tree_sha256)
            or spec.status_argv is None
            or spec.status_parser is StatusParser.NONE
        ):
            raise StatusCurrentUnavailableError
        now = self._runtime.clock.now_utc_ns()
        if type(now) is not int or not 0 <= now <= MAX_INT64:
            raise StatusCurrentUnavailableError
        book = AccountBook.of(self._runtime.journal)
        active = book.current(session.provider_id, now)
        if active is None or active.generation < 1:
            raise StatusCurrentUnavailableError
        account = book.account(session.provider_id, active.account_id)
        if account is None or account.removed_utc_ns is not None:
            raise StatusCurrentUnavailableError
        return account.account_id, account.added_hash, active.record_hash, active.generation

    def _observe_startup(self, session: Session) -> StartupStatusSeed:
        selection = self._startup_selection(session)
        before = self._contexts._measured()  # noqa: SLF001 -- Same actual kernel measurement owner as protected publication.
        hello = RunnerHello.model_validate(session.hello.model_dump(), strict=True)
        snapshot = installed_snapshot(self._runtime.clock, max_age_ms=_MAX_AGE_MS)
        value = cast("dict[str, object]", loads_strict(snapshot.data))
        rows = cast("list[dict[str, object]]", value["observations"])
        row = next((r for r in rows if r["provider_id"] == session.provider_id.value), None)
        after = self._contexts._measured()  # noqa: SLF001
        decode_specs(
            snapshot.data,
            now_mono_ns=self._runtime.clock.monotonic_ns(),
            boot_id=after.boot_id,
            time_namespace=after.time_namespace,
            max_age_ms=_MAX_AGE_MS,
        )
        if (
            row is None
            or before != after
            or self._startup_selection(session) != selection
            or RunnerHello.model_validate(session.hello.model_dump(), strict=True) != hello
            or (value["boot_id"], value["time_namespace"])
            != (before.boot_id, before.time_namespace)
            or (row["runner_uid"], row["cli_version"], row["tree_sha256"])
            != (session.peer_uid, hello.cli_version, hello.tree_sha256)
        ):
            raise StatusCurrentUnavailableError
        release = canonical_bytes(value["release"])
        stable = canonical_sha256(
            {
                "format": "brain.current-status-installation/v1",
                "release": loads_strict(release),
                "provider_id": session.provider_id.value,
                "runner_uid": session.peer_uid,
                "cli_version": hello.cli_version,
                "tree_sha256": hello.tree_sha256,
            }
        )
        account, added, activation, generation = selection
        operation = CurrentStatusOperationData(
            purpose="STARTUP",
            provider=session.provider_id,
            account_id=account,
            account_add_record_hash=added,
            activation_record_hash=activation,
            context_generation=generation,
            start_nonce=hello.start_nonce,
            boot_id=before.boot_id,
            time_namespace=before.time_namespace,
            stable_installation_sha256=stable,
        )
        current_status_operation_id_of(operation)
        return StartupStatusSeed(
            session, operation, release, snapshot.data, cast("int", row["measured_mono_ns"])
        )

    def _observe_version(
        self,
        session: Session,
        history: NativeHistory,
        transition: VersionTransitionData,
    ) -> VersionStatusSeed:
        if (
            type(history) is not NativeHistory
            or type(transition) is not VersionTransitionData
            or history.runtime is not self._runtime
            or NativeHistory.source_transition(history, session.provider_id) != transition
        ):
            raise StatusCurrentUnavailableError
        original = self._observe_startup(session)
        if original.operation.stable_installation_sha256 != transition.stable_installation_sha256:
            raise StatusCurrentUnavailableError
        if NativeHistory.source_transition(history, session.provider_id) != transition:
            raise StatusCurrentUnavailableError
        return VersionStatusSeed(
            original.session,
            replace(original.operation, purpose="VERIFIED_VERSION"),
            original.release,
            original.observed_data,
            original.measured_mono_ns,
            history,
            transition,
        )

    def prepare_version(
        self,
        session: Session,
        history: NativeHistory,
        transition: VersionTransitionData,
    ) -> VersionStatusSeed:
        if NativeHistory.transition(history, session.provider_id) != transition:
            raise StatusCurrentUnavailableError
        seed = self._observe_version(session, history, transition)
        self._startup_prepared[session.provider_id] = seed
        return seed

    def _revalidate_version_seed(self, seed: VersionStatusSeed) -> None:
        if (
            type(seed) is not VersionStatusSeed
            or self._startup_prepared.get(seed.operation.provider) is not seed
            or self._observe_version(seed.session, seed.history, seed.transition) != seed
        ):
            raise StatusCurrentUnavailableError
        current_status_operation_id_of(seed.operation)

    def _check_version_intent(self, session: Session, intent: CurrentStatusIntent) -> None:
        row = self._startup_bound.get(intent.operation_id)
        if (
            row is None
            or type(row.seed) is not VersionStatusSeed
            or row.completed
            or row.intent is not intent
            or row.seed.session is not session
            or self._observe_version(session, row.seed.history, row.seed.transition) != row.seed
        ):
            raise StatusCurrentUnavailableError
        NativeHistory.check_operation(row.seed.history, intent)
        AccountContextPublisher.check_current_status(self._contexts, intent)
        if self._observe_version(session, row.seed.history, row.seed.transition) != row.seed:
            raise StatusCurrentUnavailableError
        NativeHistory.check_operation(row.seed.history, intent)

    def prepare_startup(self, session: Session) -> StartupStatusSeed:
        """Read actual initial owners without constructing a sign-in or pending permit."""
        seed = self._observe_startup(session)
        prior = self._startup_prepared.get(session.provider_id)
        if prior is not None and prior.session is session and prior == seed:
            return prior
        self._startup_prepared[session.provider_id] = seed
        return seed

    def revalidate_seed(self, seed: StartupStatusSeed) -> None:
        """Only this producer's exact captured object may precede publication."""
        if type(seed) is VersionStatusSeed:
            self._revalidate_version_seed(seed)
            return
        if (
            type(seed) is not StartupStatusSeed
            or self._startup_prepared.get(seed.operation.provider) is not seed
        ):
            raise StatusCurrentUnavailableError
        current_status_operation_id_of(seed.operation)
        if self._observe_startup(seed.session) != seed:
            raise StatusCurrentUnavailableError

    def bind_startup(self, seed: StartupStatusSeed, intent: CurrentStatusIntent) -> None:
        """Bind this producer's real observation to the original published permit."""
        self.revalidate_seed(seed)
        if type(intent) is not CurrentStatusIntent:
            raise StatusCurrentUnavailableError
        intent.__post_init__()
        if (
            intent.operation != seed.operation
            or intent.observed_installation_sha256 != seed.installation_sha256
            or intent.operation_id in self._startup_bound
        ):
            raise StatusCurrentUnavailableError
        AccountContextPublisher.check_current_status(self._contexts, intent)
        self.revalidate_seed(seed)
        self._startup_bound[intent.operation_id] = _StartupOwned(seed, intent)

    def check_startup_intent(self, session: Session, intent: CurrentStatusIntent) -> None:
        """Recheck actual code, HUMAN selection, kernel and exact protected file."""
        if type(intent) is not CurrentStatusIntent:
            raise StatusCurrentUnavailableError
        intent.__post_init__()
        if intent.operation.purpose == "VERIFIED_VERSION":
            self._check_version_intent(session, intent)
            return
        row = self._startup_bound.get(intent.operation_id)
        if (
            row is None
            or row.completed
            or row.seed.session is not session
            or row.intent is not intent
            or self._observe_startup(session) != row.seed
        ):
            raise StatusCurrentUnavailableError
        AccountContextPublisher.check_current_status(self._contexts, intent)
        if self._observe_startup(session) != row.seed:
            raise StatusCurrentUnavailableError

    def current_startup(
        self, session: Session, intent: CurrentStatusIntent
    ) -> StartupStatusCurrent:
        if self._runtime.pending_current_status(session, intent.operation_id) is not intent:
            raise StatusCurrentUnavailableError
        self.check_startup_intent(session, intent)
        row = self._startup_bound[intent.operation_id]
        seed, operation = row.seed, intent.operation
        identity = StartupStatusCurrent(
            operation.provider,
            operation.account_id,
            intent.operation_id,
            intent.context_sha256,
            session.peer_uid,
            session.hello.cli_version,
            session.hello.tree_sha256,
            operation.start_nonce,
            operation.boot_id,
            operation.time_namespace,
            seed.release,
            seed.installation_sha256,
            seed.measured_mono_ns,
            intent.expires_mono_ns,
            operation.purpose,
            operation.account_add_record_hash,
            operation.activation_record_hash,
            operation.context_generation,
            operation.stable_installation_sha256,
            intent.observed_installation_sha256,
        )
        self.check_startup_intent(session, intent)
        row.identity = identity
        return identity

    def revalidate_startup(self, identity: StartupStatusCurrent) -> None:
        if type(identity) is not StartupStatusCurrent:
            raise StatusCurrentUnavailableError
        row = self._startup_bound.get(identity.operation_id)
        if row is None or row.identity is not identity:
            raise StatusCurrentUnavailableError
        self.check_startup_intent(row.seed.session, row.intent)

    def retain_completed_startup(self, intent: CurrentStatusIntent) -> None:
        """Called only after the same native owner removed this exact permit."""
        row = self._startup_bound.get(intent.operation_id)
        if row is None or row.intent is not intent or row.completed:
            raise StatusCurrentUnavailableError
        row.completed = True

    def check_completed_startup(self, session: Session, intent: CurrentStatusIntent) -> None:
        """Completed receipts need current stable lineage, not a retired window."""
        self._owner()
        if type(intent) is not CurrentStatusIntent:
            raise StatusCurrentUnavailableError
        intent.__post_init__()
        row = self._startup_bound.get(intent.operation_id)
        if (
            row is None
            or row.intent is not intent
            or not row.completed
            or row.seed.session is not session
        ):
            raise StatusCurrentUnavailableError
        current: StartupStatusSeed
        if type(row.seed) is VersionStatusSeed:
            NativeHistory.check_operation(row.seed.history, intent)
            current = self._observe_version(session, row.seed.history, row.seed.transition)
        else:
            current = self._observe_startup(session)
        if current.operation != row.seed.operation:
            raise StatusCurrentUnavailableError

    def denied_startup(
        self, provider: ProviderId, start_nonce: str, check: AccountStatusCheckV2
    ) -> CurrentStatusIntent | None:
        """Same original Core owner classifies only its actual retained operation."""
        self._owner()
        return BrainRuntime.current_status_denied(self._runtime, provider, start_nonce, check)

    def prune_retired(self) -> None:
        """Forget proven obsolete private facts; pending/UNKNOWN/current receipts stay."""
        self._owner()
        for operation_id, row in tuple(self._startup_bound.items()):
            if (
                type(row) is not _StartupOwned
                or type(row.intent) is not CurrentStatusIntent
                or type(row.seed) not in {StartupStatusSeed, VersionStatusSeed}
            ):
                raise StatusCurrentUnavailableError
            if not BrainRuntime.current_status_proof_retained(self._runtime, row.intent):
                del self._startup_bound[operation_id]
        for provider, seed in tuple(self._startup_prepared.items()):
            if (
                not any(row.seed is seed for row in self._startup_bound.values())
                and self._runtime._sessions.get(provider) is not seed.session  # noqa: SLF001 -- Same native ownership census only, never admission from copied DATA.
            ):
                del self._startup_prepared[provider]
