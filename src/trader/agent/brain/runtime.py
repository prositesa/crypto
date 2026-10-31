"""B7 actual Core-owned queue, durable admission and consume-once result pipeline.

Only the privileged native listener supplies sessions. Transport/charter/scanner
ports are trusted composition seams, not authentication attestations. Production
composition supplies no charter callback until its real SAFE BOX owner exists.
No model/account selection by a runner, implicit retry, order or risk authority.
The active account comes only from the journal's AccountBook (BrainAdmin writes).
Admin relay frames (sign-in, sign-out) wait in memory for the CURRENT runner only;
a pasted code is never journaled, logged or kept after its frame is sent.
"""

from __future__ import annotations

import asyncio
import heapq
import re
from collections import deque
from dataclasses import dataclass, replace
from types import MappingProxyType
from typing import TYPE_CHECKING, Final, Protocol
from urllib.parse import urlsplit

from trader.agent.brain.accounts import AccountBook
from trader.agent.brain.budget import BudgetRefusedError, CallBudget
from trader.agent.brain.check import OutputCheck
from trader.agent.brain.journal import BrainJournal, JournalBrokenError
from trader.agent.brain.providers_state import ProviderBook
from trader.agent.brain.routing import ForecastRoute
from trader.agent.brain.settings import BrainSettings
from trader_domain.brain_canary import canary_schema_bytes
from trader_domain.brain_catalog import LOCAL_ROLES, UID_OF, ProviderId, Role
from trader_domain.brain_ensemble import RoleRouting, SeatState
from trader_domain.brain_invocation import (
    INVOCATION_ROLES,
    INVOCATION_SCHEMAS,
    PROBE_INVOCATION_KINDS,
    InvocationIntent,
    InvocationKind,
    invocation_id_of,
)
from trader_domain.brain_outputs import Abstain, Parsed, schema_bytes
from trader_domain.brain_records import (
    AiCallRecord,
    AiDispatchRecord,
    AiInvocationRecord,
    CandidateRecord,
    CheckStatus,
    CycleAbortedRecord,
    CycleFinishedRecord,
    CycleStartedRecord,
    CycleStartedRecordV2,
    DecisionRecord,
    DisabledReason,
    GateVerdict,
    JournalEntry,
    ProviderBookState,
    ProviderStateRecord,
    SecurityEventKind,
    SecurityEventRecord,
    read_entry,
)
from trader_domain.brain_specs import ProviderSpec, model_accepted, paste_code_accepted
from trader_domain.brain_wire import (
    SIGNIN_FINAL_STATES,
    BrainCallRequest,
    BrainCallResult,
    BrainInvocationV1,
    BrainReason,
    CallCancel,
    CallOutcome,
    CallPurpose,
    InvocationMetadataV1,
    LinkFrame,
    LinkVerb,
    ProviderStatusReport,
    RunnerHello,
    SignInCancel,
    SignInCode,
    SignInEvent,
    SignInStart,
    SignInState,
    SignOut,
    StateEffect,
    request_sha256,
)
from trader_domain.brain_work import DispatchBindingV2, WorkGraphV1, validate_dispatch_binding
from trader_domain.canonical_json import canonical_sha256, loads_strict
from trader_domain.clock import NS_PER_S, Clock

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from trader_domain.brain_pack import EvidencePack

_FAULT_TRIP = 3
_MODEL_KEY_FIELDS = 2
_TREE_SHA256_LENGTH: Final = 64
_RELAY_VERBS: Final = frozenset(
    {LinkVerb.SIGNIN_START, LinkVerb.SIGNIN_CODE, LinkVerb.SIGNIN_CANCEL, LinkVerb.SIGNOUT}
)

# AMENDMENT6 moves brn peers30 above the unchanged provider CLI uid table.
RUNNER_UID_OF = MappingProxyType({provider: uid + 30 for provider, uid in UID_OF.items()})


class RuntimeRefusedError(RuntimeError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class StatusContextIOError(RuntimeRefusedError):
    """The concrete publisher cannot confirm its owned STATUS filesystem effect."""

    def __init__(self) -> None:
        super().__init__("STATUS_CONTEXT_IO_UNCONFIRMED")


@dataclass(frozen=True, slots=True)
class StatusIntent:
    """Actual publisher metadata; never execution, delivery or sign-in evidence."""

    provider_id: ProviderId
    account_id: str
    session_id: str
    operation_id: str
    context_ref: str
    context_sha256: str
    start_nonce: str
    issued_mono_ns: int
    expires_mono_ns: int

    def __post_init__(self) -> None:
        if type(self.provider_id) is not ProviderId:
            raise RuntimeRefusedError("STATUS_INTENT_REFUSED")
        for value, pattern in (
            (self.account_id, r"acc_[0-9A-HJKMNP-TV-Z]{26}"),
            (self.session_id, r"sgn_[0-9A-HJKMNP-TV-Z]{26}"),
            (self.operation_id, r"[0-9a-f]{64}"),
            (self.context_sha256, r"[0-9a-f]{64}"),
            (self.start_nonce, r"[0-9a-f]{32}"),
        ):
            if type(value) is not str or re.fullmatch(pattern, value) is None:
                raise RuntimeRefusedError("STATUS_INTENT_REFUSED")
        if (
            type(self.context_ref) is not str
            or self.context_ref != f"status/{self.provider_id.value}.json"
            or type(self.issued_mono_ns) is not int
            or type(self.expires_mono_ns) is not int
            or not 0 <= self.issued_mono_ns < self.expires_mono_ns <= 2**63 - 1
            or self.expires_mono_ns - self.issued_mono_ns > 300000 * 1_000_000
        ):
            raise RuntimeRefusedError("STATUS_INTENT_REFUSED")


class StatusContextOwner(Protocol):
    """Core-only publication/retirement owner; no STATUS execution port yet."""

    @property
    def clock(self) -> Clock: ...

    @property
    def journal(self) -> BrainJournal: ...

    def publish_post_signin_status(
        self, runner: Session, core_signin_session_id: str, *, deadline_utc_ns: int | None = None
    ) -> StatusIntent: ...

    def check_status(self, intent: StatusIntent) -> None: ...

    def retire_status(
        self, provider: ProviderId, session_id: str, operation_id: str, context_sha256: str
    ) -> None: ...


class InstallationHeldError(RuntimeRefusedError):
    """Transient observed-installation admission hold; never runtime corruption."""

    def __init__(self) -> None:
        super().__init__("INSTALLATION_UNAVAILABLE")


class InstallationAdmissionOwner(Protocol):
    """Bound Core service; its actual protected reader rechecks every admission."""

    @property
    def clock(self) -> Clock: ...

    def check(self, provider: ProviderId) -> None: ...


class RunnerChannel(Protocol):
    async def send(self, frame: LinkFrame) -> None: ...


class InvocationContextPublisher(Protocol):
    """Trusted Core composition; a publication failure prevents delivery."""

    @property
    def clock(self) -> Clock: ...

    def publish_invocation(
        self, frame: BrainInvocationV1, dispatch: JournalEntry, invocation: JournalEntry
    ) -> None: ...


class LoginContextRetirer(Protocol):
    """Same Core owner; retiring a permit does not certify helper cleanup."""

    @property
    def clock(self) -> Clock: ...

    def retire_login(self, provider: ProviderId, core_signin_session_id: str) -> None: ...


@dataclass(frozen=True, slots=True, repr=False)
class Session:
    provider_id: ProviderId
    peer_uid: int
    hello: RunnerHello
    channel: RunnerChannel
    attached_utc_ns: int


@dataclass(frozen=True, slots=True, repr=False)
class BrainJob:
    provider_id: ProviderId
    request: BrainCallRequest
    episode_id: str | None
    symbol: str | None
    round_no: int
    attempt: int
    pack: EvidencePack | None
    probe_echo: str | None
    invocation: InvocationIntent | None = None


@dataclass(frozen=True, slots=True, repr=False)
class CallReceipt:
    result: BrainCallResult
    parsed: Parsed | Abstain | None
    journal_hash: str


@dataclass(slots=True, repr=False)
class _Queued:
    job: BrainJob
    future: asyncio.Future[CallReceipt]
    retry_utc_ns: int = 0


@dataclass(slots=True, repr=False)
class _Pending:
    queued: _Queued
    session: Session
    debit: AiDispatchRecord
    check: OutputCheck | None


@dataclass(slots=True, repr=False)
class _SignIn:
    session_id: str
    provider_id: ProviderId
    account_id: str
    runner: Session
    state: SignInState
    url: str | None = None
    user_code: str | None = None
    needs_paste: bool = False
    expires_utc_ns: int | None = None
    status_intent: StatusIntent | None = None


@dataclass(frozen=True, slots=True)
class SignInView:
    """What the portal may see of one sign-in: never the code, the PTY or a token."""

    session_id: str
    provider_id: ProviderId
    account_id: str
    state: SignInState
    url: str | None
    user_code: str | None
    needs_paste: bool
    expires_utc_ns: int | None


def _request(value: object) -> BrainCallRequest:
    if type(value) is not BrainCallRequest:
        raise RuntimeRefusedError("NATIVE_V1_REQUEST_REQUIRED")
    return BrainCallRequest.model_validate(
        {name: getattr(value, name) for name in BrainCallRequest.model_fields}, strict=True
    )


class CoreInvocationProducer:
    """Core-owned durable invocation producer over the existing native journal.

    Production composition supplies this concrete owner, not a readiness flag.
    It adds no account/retry/budget authority and cannot manufacture a candidate,
    cycle or completed call. Its journal context is not proof of transport auth.
    """

    def __init__(
        self,
        journal: BrainJournal,
        clock: Clock,
        *,
        publisher: InvocationContextPublisher | None = None,
    ) -> None:
        if type(journal) is not BrainJournal or (
            publisher is not None and publisher.clock is not clock
        ):
            raise RuntimeRefusedError("CORE_INVOCATION_OWNER_REQUIRED")
        self.journal, self.clock = journal, clock
        self._publisher = publisher

    def _entries(self) -> tuple[JournalEntry, ...]:
        return tuple(read_entry(entry.line()) for entry in self.journal.replay())

    @staticmethod
    def _intent(job: BrainJob) -> InvocationIntent:
        intent = job.invocation
        if type(intent) is not InvocationIntent:
            raise RuntimeRefusedError("EXPLICIT_INVOCATION_REQUIRED")
        intent.__post_init__()
        request = _request(job.request)
        if (
            request.role not in INVOCATION_ROLES[intent.kind]
            or request.output_schema_id != INVOCATION_SCHEMAS[intent.kind]
            or (request.purpose is CallPurpose.PROBE) != intent.probe_only
        ):
            raise RuntimeRefusedError("INVOCATION_INTENT_REFUSED")
        # STATUS/VERSION are local startup probes, never budgeted canary jobs.
        # Their actual producer belongs to the runner's startup owner.
        if intent.kind in {InvocationKind.STATUS, InvocationKind.VERSION}:
            raise RuntimeRefusedError("STARTUP_PROBE_OWNER_REQUIRED")
        return intent

    def _scope(self, job: BrainJob, entries: tuple[JournalEntry, ...]) -> str | None:
        intent, request = self._intent(job), job.request
        if intent.kind in PROBE_INVOCATION_KINDS:
            if job.episode_id is not None or job.symbol is not None or job.round_no:
                raise RuntimeRefusedError("PROBE_SCOPE_REFUSED")
            return None
        if any(
            type(entry.record) is CycleAbortedRecord and entry.record.cycle_id == request.cycle_id
            for entry in entries
        ):
            raise RuntimeRefusedError("INVOCATION_SCOPE_CLOSED")
        if intent.kind is InvocationKind.FORECASTER:
            return self._cycle_scope(job, entries)
        candidates = [
            entry
            for entry in entries
            if type(entry.record) is CandidateRecord
            and entry.record.episode_id == job.episode_id
            and entry.record.verdict is GateVerdict.CANDIDATE
        ]
        if job.episode_id is None or len(candidates) != 1:
            raise RuntimeRefusedError("DURABLE_CANDIDATE_REQUIRED")
        candidate = candidates[0].record
        if type(candidate) is not CandidateRecord:
            raise RuntimeRefusedError("DURABLE_CANDIDATE_REQUIRED")
        if (
            (candidate.cycle_id, candidate.symbol, candidate.pack_ref)
            != (request.cycle_id, job.symbol, request.pack_ref)
            or candidate.at_utc_ns > self.clock.now_utc_ns()
            or any(
                type(entry.record) is DecisionRecord and entry.record.episode_id == job.episode_id
                for entry in entries
            )
        ):
            raise RuntimeRefusedError("INVOCATION_EPISODE_REFUSED")
        return candidates[0].record_hash

    def _cycle_scope(self, job: BrainJob, entries: tuple[JournalEntry, ...]) -> str:
        request = job.request
        starts = [
            entry
            for entry in entries
            if type(entry.record) in {CycleStartedRecord, CycleStartedRecordV2}
            and getattr(entry.record, "cycle_id", None) == request.cycle_id
        ]
        if len(starts) != 1:
            raise RuntimeRefusedError("DURABLE_CYCLE_REQUIRED")
        start = starts[0].record
        if not isinstance(start, (CycleStartedRecord, CycleStartedRecordV2)):
            raise RuntimeRefusedError("DURABLE_CYCLE_REQUIRED")
        if (
            job.episode_id is not None
            or job.symbol is not None
            or job.round_no
            or start.pack_sha256 != request.pack_sha256
            or job.provider_id not in start.providers
            or start.at_utc_ns > self.clock.now_utc_ns()
            or any(
                type(entry.record) is CycleFinishedRecord
                and entry.record.cycle_id == request.cycle_id
                for entry in entries
            )
        ):
            raise RuntimeRefusedError("INVOCATION_CYCLE_REFUSED")
        return starts[0].record_hash

    def check(self, job: BrainJob) -> None:
        """Validate explicit intent and real lifecycle BEFORE the unchanged debit."""
        self._scope(job, self._entries())

    @staticmethod
    def _debit_holds(job: BrainJob, session: Session, debit: AiDispatchRecord) -> None:
        request = _request(job.request)
        expected = (
            request.request_id,
            request.cycle_id,
            job.episode_id,
            job.symbol,
            job.provider_id,
            request.account_id,
            request.model_id,
            request.role,
            request.purpose,
            job.round_no,
            job.attempt,
            request.output_schema_id,
            request.pack_sha256,
            request.pack_ref,
            canonical_sha256((request.system_text, request.user_text)),
            request.deadline_utc_ns,
        )
        actual = (
            debit.request_id,
            debit.cycle_id,
            debit.episode_id,
            debit.symbol,
            debit.provider_id,
            debit.account_id,
            debit.model_id,
            debit.role,
            debit.purpose,
            debit.round_no,
            debit.attempt,
            debit.output_schema_id,
            debit.pack_sha256,
            debit.pack_ref,
            debit.prompt_sha256,
            debit.deadline_utc_ns,
        )
        if (
            type(session) is not Session
            or session.provider_id is not job.provider_id
            or session.peer_uid != RUNNER_UID_OF[job.provider_id]
            or session.hello.provider_id is not job.provider_id
            or actual != expected
        ):
            raise RuntimeRefusedError("INVOCATION_DEBIT_BINDING_REFUSED")

    def produce(
        self, job: BrainJob, session: Session, debit: AiDispatchRecord
    ) -> BrainInvocationV1:
        """Fsync context after its debit; an uncertain delivery never mints a second id."""
        self._debit_holds(job, session, debit)
        entries = self._entries()
        scope = self._scope(job, entries)
        matches = [
            entry
            for entry in entries
            if type(entry.record) is AiDispatchRecord and entry.record == debit
        ]
        if len(matches) != 1 or any(
            type(entry.record) is AiInvocationRecord and entry.record.request_id == debit.request_id
            for entry in entries
        ):
            raise RuntimeRefusedError("DURABLE_INVOCATION_DEBIT_REQUIRED")
        intent = self._intent(job)
        request = _request(job.request)
        digest, debit_hash = request_sha256(request), matches[0].record_hash
        schema = (
            canary_schema_bytes()
            if intent.kind is InvocationKind.PROBE
            else schema_bytes(request.output_schema_id)
        )
        context = InvocationMetadataV1(
            v=1,
            provider_id=job.provider_id,
            runner_uid=session.peer_uid,
            start_nonce=session.hello.start_nonce,
            call_id=invocation_id_of(debit_hash, digest, intent.kind),
            episode_id=job.episode_id,
            kind=intent.kind,
            probe_only=intent.probe_only,
            request_sha256=digest,
            dispatch_record_hash=debit_hash,
            scope_record_hash=scope,
            issued_utc_ns=self.clock.now_utc_ns(),
            deadline_utc_ns=request.deadline_utc_ns,
            output_schema_id=request.output_schema_id,
            schema_sha256=canonical_sha256(loads_strict(schema)),
        )
        frame = BrainInvocationV1(
            context=context, request=request, output_schema_json=schema.decode("ascii")
        )
        invocation = self.journal.append(
            AiInvocationRecord(
                at_utc_ns=context.issued_utc_ns, request_id=request.request_id, context=context
            )
        )
        if self._publisher is not None:
            self._publisher.publish_invocation(frame, matches[0], invocation)
        return frame


class BrainRuntime:
    def __init__(
        self,
        journal: BrainJournal,
        clock: Clock,
        settings: BrainSettings,
        specs: Mapping[ProviderId, ProviderSpec],
        models: Mapping[tuple[ProviderId, str], str],
        *,
        prompt_guard: Callable[[str], bool],
        charter_hash: Callable[[], str] | None,
    ) -> None:
        if (
            type(journal) is not BrainJournal
            or type(settings) is not BrainSettings
            or not callable(prompt_guard)
        ):
            raise RuntimeRefusedError("CORE_OWNER_REQUIRED")
        self.journal, self.clock, self.settings = journal, clock, settings
        self._invocations: CoreInvocationProducer | None = None
        self.book = ProviderBook(journal)
        self.budget = CallBudget(journal, clock, settings)
        self._specs, self._models = dict(specs), dict(models)
        self._prompt_guard, self._charter = prompt_guard, charter_hash
        self._sessions: dict[ProviderId, Session] = {}
        self._reports: dict[ProviderId, ProviderStatusReport] = {}
        self._canaries: set[tuple[ProviderId, str, str]] = set()
        self._queue: list[tuple[int, int, str, _Queued]] = []
        self._queued: set[str] = set()
        self._pending: dict[str, _Pending] = {}
        self._outbox: deque[tuple[Session, LinkFrame]] = deque()
        self._signins: dict[str, _SignIn] = {}
        self._wake = asyncio.Event()
        self._task: asyncio.Task[None] | None = None
        self._closed = False
        self._broken = False
        self._login_contexts: LoginContextRetirer | None = None
        self._login_context_failed = False
        self._status_contexts: StatusContextOwner | None = None
        self._status_pending: dict[str, tuple[Session, StatusIntent]] = {}
        self._status_context_failed = False
        self._installation_owner: InstallationAdmissionOwner | None = None
        self._installation_holds: set[ProviderId] = set()
        self._installation_waiting: set[ProviderId] = set()
        self._sending: dict[ProviderId, int] = {}
        # A transport delivery attempt is conservative activity, not helper-start proof.
        self._signin_delivery: set[str] = set()

    def _bind_installation(self, owner: InstallationAdmissionOwner) -> None:
        if (
            owner.clock is not self.clock
            or self._installation_owner is not None
            or self._task is not None
            or self._sessions
            or self._queue
            or self._pending
            or self._closed
        ):
            raise RuntimeRefusedError("CORE_INSTALLATION_OWNER_REQUIRED")
        self._installation_owner = owner
        self._installation_holds.update(
            provider for provider, spec in self._specs.items() if spec.tree_sha256 is None
        )

    def _installation_owned(self, owner: InstallationAdmissionOwner) -> None:
        if (
            self._installation_owner is None
            or owner is not self._installation_owner
            or self._closed
        ):
            raise RuntimeRefusedError("CORE_INSTALLATION_OWNER_REQUIRED")

    def _installation_hold(
        self, owner: InstallationAdmissionOwner, providers: frozenset[ProviderId]
    ) -> None:
        self._installation_owned(owner)
        if not providers <= self._specs.keys():
            raise RuntimeRefusedError("CORE_INSTALLATION_PROVIDER_REFUSED")
        if providers - self._installation_holds:
            self._installation_holds.update(providers)
            self._wake.set()

    def _installation_stage(
        self, owner: InstallationAdmissionOwner, specs: Mapping[ProviderId, ProviderSpec]
    ) -> frozenset[ProviderId]:
        self._installation_owned(owner)
        if set(specs) != set(self._specs):
            raise RuntimeRefusedError("CORE_INSTALLATION_CATALOG_REFUSED")
        for provider, spec in specs.items():
            if (
                type(provider) is not ProviderId
                or type(spec) is not ProviderSpec
                or replace(self._specs[provider], tree_sha256=spec.tree_sha256) != spec
                or (
                    spec.tree_sha256 is not None
                    and (
                        type(spec.tree_sha256) is not str
                        or len(spec.tree_sha256) != _TREE_SHA256_LENGTH
                        or any(char not in "0123456789abcdef" for char in spec.tree_sha256)
                    )
                )
            ):
                raise RuntimeRefusedError("CORE_INSTALLATION_CATALOG_REFUSED")
        changed = frozenset(
            provider for provider in specs if specs[provider] != self._specs[provider]
        )
        missing = frozenset(
            provider for provider, spec in specs.items() if spec.tree_sha256 is None
        )
        self._installation_hold(owner, changed | missing)
        return changed

    def _installation_resume(
        self,
        owner: InstallationAdmissionOwner,
        specs: Mapping[ProviderId, ProviderSpec],
        providers: frozenset[ProviderId],
    ) -> None:
        changed = self._installation_stage(owner, specs)
        if (
            not providers <= specs.keys()
            or providers & changed
            or any(specs[provider].tree_sha256 is None for provider in providers)
        ):
            raise InstallationHeldError
        resumed = self._installation_holds & providers
        self._installation_holds.difference_update(providers)
        if resumed:
            self._wake.set()

    def _installation_relay_busy(self, session: Session, frame: LinkFrame) -> bool:
        if (
            session.provider_id not in self._installation_holds
            or frame.verb is not LinkVerb.SIGNIN_START
            or type(frame.body) is not SignInStart
        ):
            return True
        view = self._signins.get(frame.body.session_id)
        # Only the exact never-delivered START may be revoked by actual detach.
        return not (
            view is not None
            and view.runner is session
            and view.account_id == frame.body.account_id
            and view.state is SignInState.STARTING
            and view.session_id not in self._signin_delivery
        )

    def _installation_quiescent(
        self, owner: InstallationAdmissionOwner, providers: frozenset[ProviderId]
    ) -> bool:
        self._installation_owned(owner)
        return not (
            any(row.session.provider_id in providers for row in self._pending.values())
            or any(self._sending.get(provider, 0) for provider in providers)
            or any(
                session.provider_id in providers and self._installation_relay_busy(session, frame)
                for session, frame in self._outbox
            )
            or any(
                view.provider_id in providers
                and view.session_id in self._signin_delivery
                and view.state not in SIGNIN_FINAL_STATES | {SignInState.VERIFYING}
                for view in self._signins.values()
            )
        )

    def _installation_sessions(
        self, owner: InstallationAdmissionOwner, providers: frozenset[ProviderId]
    ) -> tuple[Session, ...]:
        self._installation_owned(owner)
        return tuple(
            session for provider, session in self._sessions.items() if provider in providers
        )

    def _installation_commit(
        self,
        owner: InstallationAdmissionOwner,
        specs: Mapping[ProviderId, ProviderSpec],
        providers: frozenset[ProviderId],
    ) -> None:
        self._installation_stage(owner, specs)
        if not self._installation_quiescent(owner, providers) or any(
            provider in self._sessions for provider in providers
        ):
            raise InstallationHeldError
        for provider in providers:
            self._specs[provider] = specs[provider]
            if specs[provider].tree_sha256 is not None:
                self._installation_holds.discard(provider)
            self._installation_waiting.add(provider)
        self._wake.set()

    def _installation_check(self, provider: ProviderId) -> None:
        if self._installation_owner is not None:
            self._installation_owner.check(provider)
            if provider in self._installation_holds:
                raise InstallationHeldError

    async def _send(self, session: Session, frame: LinkFrame) -> None:
        provider = session.provider_id
        self._sending[provider] = self._sending.get(provider, 0) + 1
        try:
            await session.channel.send(frame)
        finally:
            remaining = self._sending[provider] - 1
            if remaining:
                self._sending[provider] = remaining
            else:
                del self._sending[provider]
            self._wake.set()

    def bind_login_contexts(self, owner: LoginContextRetirer) -> None:
        """Bind before startup; publication remains the actual admin owner's effect."""
        if (
            owner.clock is not self.clock
            or self._login_contexts is not None
            or self._sessions
            or self._queue
            or self._task is not None
            or self._closed
        ):
            raise RuntimeRefusedError("CORE_LOGIN_CONTEXT_OWNER_REQUIRED")
        self._login_contexts = owner

    def check_context_retirement(self) -> None:
        """Admin checks AFTER its cleanup effect and BEFORE acknowledging success."""
        if self._login_context_failed:
            raise RuntimeRefusedError("LOGIN_CONTEXT_RETIREMENT_UNCONFIRMED")
        if self._status_context_failed:
            raise RuntimeRefusedError("STATUS_CONTEXT_RETIREMENT_UNCONFIRMED")

    def bind_status_contexts(self, owner: StatusContextOwner) -> None:
        """Bind one genuine same-journal/Clock owner before any native session."""
        if (
            owner.clock is not self.clock
            or owner.journal is not self.journal
            or self._status_contexts is not None
            or self._sessions
            or self._queue
            or self._task is not None
            or self._closed
        ):
            raise RuntimeRefusedError("CORE_STATUS_CONTEXT_OWNER_REQUIRED")
        self._status_contexts = owner

    def _retire_status(self, session_id: str) -> None:
        pending = self._status_pending.get(session_id)
        if pending is None:
            return
        _session, intent = pending
        owner = self._status_contexts
        try:
            if owner is None:
                raise RuntimeRefusedError("CORE_STATUS_CONTEXT_OWNER_REQUIRED")
            owner.retire_status(
                intent.provider_id, intent.session_id, intent.operation_id, intent.context_sha256
            )
        except (OSError, RuntimeError, ValueError):
            # Keep the exact binding on uncertainty; LOGIN cleanup must still run.
            self._status_context_failed = True
            self._broken = True
        else:
            self._status_pending.pop(session_id, None)

    def _status_current(self, view: _SignIn) -> None:
        if (
            self._closed
            or not self.available
            or self._sessions.get(view.provider_id) is not view.runner
            or self._signins.get(view.session_id) is not view
            or view.state is not SignInState.VERIFYING
        ):
            raise RuntimeRefusedError("STATUS_SESSION_REFUSED")

    def _begin_status(self, view: _SignIn) -> None:
        owner = self._status_contexts
        if owner is None:
            return  # No consumer/factory is supplied by this Core-only component.
        self._status_current(view)
        self._installation_check(view.provider_id)
        if view.status_intent is not None:
            self.pending_status(view.runner, view.session_id)
            return
        try:
            intent = owner.publish_post_signin_status(
                view.runner, view.session_id, deadline_utc_ns=view.expires_utc_ns
            )
        except StatusContextIOError:
            self._status_context_failed = True
            self._broken = True
            raise
        except OSError:
            self._status_context_failed = True
            self._broken = True
            raise StatusContextIOError from None
        if type(intent) is not StatusIntent:
            self._status_context_failed = True
            self._broken = True
            raise StatusContextIOError
        try:
            intent.__post_init__()
        except RuntimeRefusedError:
            self._status_context_failed = True
            self._broken = True
            raise StatusContextIOError from None
        if (
            intent.provider_id is not view.provider_id
            or intent.account_id != view.account_id
            or intent.session_id != view.session_id
            or intent.start_nonce != view.runner.hello.start_nonce
        ):
            self._status_context_failed = True
            self._broken = True
            raise StatusContextIOError
        # Retain the actual issued facts even after expiry/retirement. A repeated
        # VERIFYING must not mint a second window for this same sign-in.
        view.status_intent = intent
        self._status_pending[view.session_id] = (view.runner, intent)
        try:
            self._status_current(view)
            self._installation_check(view.provider_id)
            owner.check_status(intent)
            self._status_current(view)
            self._installation_check(view.provider_id)
        except (OSError, RuntimeError, ValueError):
            self._retire_status(view.session_id)
            self.check_context_retirement()
            raise

    def pending_status(self, session: Session, core_signin_session_id: str) -> StatusIntent | None:
        """Expose only current protected intent; no control frame or execution yet."""
        view = self._signins.get(core_signin_session_id)
        if view is None or view.runner is not session:
            raise RuntimeRefusedError("STATUS_SESSION_REFUSED")
        self._status_current(view)
        self._installation_check(view.provider_id)
        pending = self._status_pending.get(core_signin_session_id)
        if pending is None:
            return None
        current, intent = pending
        if current is not session or view.status_intent is not intent:
            raise RuntimeRefusedError("STATUS_SESSION_REFUSED")
        now = self.clock.monotonic_ns()
        if type(now) is not int or not intent.issued_mono_ns <= now < intent.expires_mono_ns:
            self._retire_status(core_signin_session_id)
            self.check_context_retirement()
            raise RuntimeRefusedError("STATUS_CONTEXT_EXPIRED")
        owner = self._status_contexts
        if owner is None:
            raise RuntimeRefusedError("CORE_STATUS_CONTEXT_OWNER_REQUIRED")
        owner.check_status(intent)
        self._status_current(view)
        self._installation_check(view.provider_id)
        if self._status_pending.get(core_signin_session_id) is not pending:
            raise RuntimeRefusedError("STATUS_SESSION_REFUSED")
        return intent

    def _retire_login_context(self, provider: ProviderId, session_id: str) -> None:
        if self._login_contexts is not None:
            try:
                self._login_contexts.retire_login(provider, session_id)
            except (OSError, RuntimeError, ValueError):
                # Keep cancellation/real detach/close moving; never admit another call.
                self._login_context_failed = True
                self._broken = True

    def _retire_signin(self, view: _SignIn) -> None:
        self._signin_delivery.discard(view.session_id)
        self._retire_status(view.session_id)
        self._retire_login_context(view.provider_id, view.session_id)

    def retire_unstarted_signin(self, provider: ProviderId, session_id: str) -> None:
        """Core Admin compensation after its actual bound publisher returned.

        This retires no runner operation. The publisher checks the exact native
        provider/SID document; foreign metadata remains intact and latches debt.
        Runtime-owned SID cleanup must use its existing actual lifecycle.
        """
        if (
            session_id in self._signins
            or session_id in self._signin_delivery
            or any(
                getattr(frame.body, "session_id", None) == session_id for _, frame in self._outbox
            )
        ):
            raise RuntimeRefusedError("SIGNIN_REFUSED")
        if self._login_contexts is None:
            raise RuntimeRefusedError("CORE_LOGIN_CONTEXT_OWNER_REQUIRED")
        self._retire_login_context(provider, session_id)
        self.check_context_retirement()

    def bind_invocations(self, producer: CoreInvocationProducer) -> None:
        """One concrete production owner, before any session, queue or runtime starts."""
        if (
            type(producer) is not CoreInvocationProducer
            or producer.journal is not self.journal
            or producer.clock is not self.clock
            or self._invocations is not None
            or self._sessions
            or self._queue
            or self._task is not None
            or self._closed
        ):
            raise RuntimeRefusedError("CORE_INVOCATION_OWNER_REQUIRED")
        self._invocations = producer

    @property
    def available(self) -> bool:
        return not self._closed and not self._broken and not self.journal.broken

    def forecast_routes(self) -> tuple[ForecastRoute, ...]:
        """Current candidates from this owner, never a caller-provided READY flag.

        These are not admission receipts. The original submit/prepare/budget path
        rechecks session/account/model/charter/canary before its durable debit.
        Unknown plan staysNone and is never used to seat FINAL here.
        """
        if not self.available or self._charter is None:
            return ()
        self.book.rebuild()
        routes: dict[ProviderId, ForecastRoute] = {}
        for provider in sorted(self.settings.enabled, key=lambda p: p.value):
            try:
                self._installation_check(provider)
            except InstallationHeldError:
                continue
            session, report = self._sessions.get(provider), self._reports.get(provider)
            model, spec = self._models.get((provider, "forecaster")), self._specs.get(provider)
            if session is None or report is None or model is None or spec is None:
                continue
            native = ProviderStatusReport.model_validate(
                {name: getattr(report, name) for name in ProviderStatusReport.model_fields},
                strict=True,
            )
            if (
                native.account_id is None
                or not native.installed
                or not native.version_ok
                or not native.signed_in
                or not model_accepted(spec, model)
            ):
                continue
            if (provider, native.account_id, model) not in self._canaries:
                continue
            try:
                self._eligible_state(provider, native.account_id)
                activation, generation = self._activation(provider, native.account_id)
                limits = self.budget.view(provider)
                cadence = limits.effective_cadence_s
                if cadence is None:
                    continue
                previous = [
                    entry.record.at_utc_ns
                    for entry in self.journal.replay()
                    if isinstance(entry.record, AiDispatchRecord)
                    and entry.record.provider_id is provider
                    and entry.record.role is Role.FORECASTER
                    and entry.record.purpose is CallPurpose.DECISION
                ]
                if previous and self.clock.now_utc_ns() < max(previous) + cadence * NS_PER_S:
                    continue
                routes[provider] = ForecastRoute(
                    provider, native.account_id, model, activation, generation, cadence
                )
            except (RuntimeRefusedError, BudgetRefusedError, ValueError):
                continue
        # This pureB4 boolean is computed from the owned facts above, not accepted
        # from a frame, port parameter or substitute attestation.
        states = {
            provider: SeatState(ready=provider in routes) for provider in self.settings.enabled
        }
        order = RoleRouting().chain(Role.FORECASTER, states)
        return tuple(routes[provider] for provider in order)

    def check_configuration(
        self, settings: BrainSettings, models: Mapping[tuple[ProviderId, str], str]
    ) -> None:
        """Synchronous Core-owner preflight; no dispatch or clock/ledger replacement."""
        if not self.available or type(settings) is not BrainSettings:
            raise RuntimeRefusedError("CORE_OWNER_REQUIRED")
        BrainSettings(
            settings.budgets,
            settings.enabled,
            settings.max_concurrent_calls,
            settings.configured_cadence_s,
            settings.frame_timeout_ms,
        )
        if self._pending or any(not row[3].future.done() for row in self._queue):
            raise RuntimeRefusedError("CONFIGURATION_CALLS_BUSY")
        for key, model in models.items():
            if type(key) is not tuple or len(key) != _MODEL_KEY_FIELDS:
                raise RuntimeRefusedError("CONFIGURED_MODEL_REQUIRED")
            provider, role = key
            if (
                type(provider) is not ProviderId
                or type(role) is not str
                or role not in {"forecaster", "advisor", "final"}
                or type(model) is not str
            ):
                raise RuntimeRefusedError("CONFIGURED_MODEL_REQUIRED")
            spec = self._specs.get(provider)
            if spec is None or not model_accepted(spec, model):
                raise RuntimeRefusedError("CONFIGURED_MODEL_REQUIRED")

    def configure(
        self, settings: BrainSettings, models: Mapping[tuple[ProviderId, str], str]
    ) -> None:
        self.check_configuration(settings, models)
        fresh = BrainSettings(
            settings.budgets,
            settings.enabled,
            settings.max_concurrent_calls,
            settings.configured_cadence_s,
            settings.frame_timeout_ms,
        )
        disabled = self.settings.enabled - fresh.enabled
        self.budget.configure(fresh)
        self.settings, self._models = fresh, dict(models)
        for session_id, (session, intent) in tuple(self._status_pending.items()):
            if session.provider_id in disabled:
                self._retire_status(session_id)
            elif self._status_contexts is not None:
                try:
                    # An explicit disable may keep an already-false setting.
                    # The actual journal/current-context reader detects that
                    # defeating effect without guessing from a boolean delta.
                    self._status_contexts.check_status(intent)
                except (OSError, RuntimeError, ValueError):
                    self._retire_status(session_id)
        self._canaries.clear()
        self._wake.set()

    def refuse_configuration(self) -> None:
        """A detected uncertain projection disables admission; no market owner is touched."""
        self._broken = True
        for session_id in tuple(self._status_pending):
            self._retire_status(session_id)
        self._canaries.clear()
        for row in self._queue:
            self._refuse(row[3], "BRAIN_OWNER_FAILED")
        for pending in self._pending.values():
            self._refuse(pending.queued, "BRAIN_OWNER_FAILED")
        self._wake.set()

    def security(
        self,
        event: SecurityEventKind,
        *,
        uid: int | None = None,
        provider: ProviderId | None = None,
        request_id: str | None = None,
    ) -> None:
        self.journal.append(
            SecurityEventRecord(
                at_utc_ns=self.clock.now_utc_ns(),
                event=event,
                provider_id=provider,
                peer_uid=uid,
                request_id=request_id,
                detail_code=None,
            )
        )

    def attach(self, uid: int, hello: RunnerHello, channel: RunnerChannel) -> Session:
        """Called only after the real listener obtains SO_PEERCRED, before HELLO echo."""
        if not self.available or type(uid) is not int or type(hello) is not RunnerHello:
            raise RuntimeRefusedError("RUNNER_UNAVAILABLE")
        native = RunnerHello.model_validate(
            {name: getattr(hello, name) for name in RunnerHello.model_fields}, strict=True
        )
        provider = native.provider_id
        self._installation_check(provider)
        spec = self._specs.get(provider)
        if RUNNER_UID_OF.get(provider) != uid or provider in self._sessions:
            self.security(SecurityEventKind.PEER_REFUSED, uid=uid, provider=provider)
            raise RuntimeRefusedError("PEER_REFUSED")
        if (
            spec is None
            or spec.tree_sha256 is None
            or (native.cli_version, native.tree_sha256) != (spec.version_pin, spec.tree_sha256)
        ):
            raise RuntimeRefusedError("PINNED_RELEASE_REQUIRED")
        session = Session(provider, uid, native, channel, self.clock.now_utc_ns())
        self._sessions[provider] = session
        self._wake.set()
        return session

    def detach(self, session: Session) -> None:
        if self._sessions.get(session.provider_id) is session:
            for view in self._signins.values():
                if view.runner is session:
                    self._retire_signin(view)
            del self._sessions[session.provider_id]
            self._reports.pop(session.provider_id, None)
            self._canaries = {row for row in self._canaries if row[0] is not session.provider_id}
            # Relay frames and sign-ins are bound to this runner; a new one starts over.
            self._outbox = deque(row for row in self._outbox if row[0] is not session)
            self._signins = {k: v for k, v in self._signins.items() if v.runner is not session}
            # An uncertain in-flight call keeps its durable slot until its deadline.
            self._wake.set()

    def status(self, session: Session, report: ProviderStatusReport) -> None:
        if (
            self._sessions.get(session.provider_id) is not session
            or type(report) is not ProviderStatusReport
        ):
            raise RuntimeRefusedError("CURRENT_SESSION_REQUIRED")
        if any(
            view.runner is session and view.state not in SIGNIN_FINAL_STATES
            for view in self._signins.values()
        ):
            raise RuntimeRefusedError("STATUS_OPERATION_REQUIRED")
        native = ProviderStatusReport.model_validate(
            {name: getattr(report, name) for name in ProviderStatusReport.model_fields}, strict=True
        )
        if native.provider_id is not session.provider_id or (
            native.cli_version,
            native.tree_sha256,
        ) != (session.hello.cli_version, session.hello.tree_sha256):
            raise RuntimeRefusedError("STATUS_BINDING_REFUSED")
        if not session.attached_utc_ns <= native.observed_utc_ns <= self.clock.now_utc_ns():
            raise RuntimeRefusedError("STATUS_TIME_REFUSED")
        self._reports[session.provider_id] = native
        if native.signed_in is not True or native.version_ok is not True or not native.installed:
            self._canaries = {row for row in self._canaries if row[0] is not session.provider_id}
        self._wake.set()

    def _activation(self, provider: ProviderId, account: str) -> tuple[str, int]:
        book = AccountBook.of(self.journal)
        current = book.current(provider, self.clock.now_utc_ns())
        row = book.account(provider, account)
        if (
            current is None
            or current.account_id != account
            or (row is not None and row.removed_utc_ns is not None)
        ):
            raise RuntimeRefusedError("ACTIVE_ACCOUNT_REQUIRED")
        return current.record_hash, current.generation

    def _probe_context(self, provider: ProviderId, account: str) -> tuple[str, int]:
        """A canary verifies the account in effect, or an added one before any switch to it.

        C13 lets a switch target only an OK account, and OK comes only from a passed Core
        canary, so an added account (after its sign-in) is probed in its own context: its
        brain.account.add record at generation 0, never an activation. Passing makes it OK
        and nothing more: it is not made active and its canary admits no DECISION call.
        """
        book = AccountBook.of(self.journal)
        current = book.current(provider, self.clock.now_utc_ns())
        if current is not None and current.account_id == account:
            return self._activation(provider, account)
        row = book.account(provider, account)
        if row is None or row.removed_utc_ns is not None:
            raise RuntimeRefusedError("ACTIVE_ACCOUNT_REQUIRED")
        return row.added_hash, 0

    # --- B7 admin effects: called by BrainAdmin only AFTER its durable BRAIN_ADMIN ---

    def runner_session(self, provider: ProviderId) -> Session:
        session = self._sessions.get(provider)
        if not self.available or session is None:
            raise RuntimeRefusedError("RUNNER_UNAVAILABLE")
        return session

    def wake(self) -> None:
        self._wake.set()

    def account_switched(self, provider: ProviderId) -> None:
        """A recorded switch changes the context; every canary of the provider re-runs."""
        self._canaries = {row for row in self._canaries if row[0] is not provider}
        for session_id, (session, _intent) in tuple(self._status_pending.items()):
            if session.provider_id is provider:
                self._retire_status(session_id)
        self._wake.set()

    def set_account_state(
        self, provider: ProviderId, account: str, state: ProviderBookState
    ) -> None:
        self._set_state(provider, account, state)

    def _relay(self, session: Session, frame: LinkFrame) -> None:
        if type(frame) is not LinkFrame or frame.verb not in _RELAY_VERBS:
            raise RuntimeRefusedError("RUNNER_VERB_REFUSED")
        self._outbox.append((session, frame))
        self._wake.set()

    def check_signin_start(self, provider: ProviderId) -> Session:
        self._installation_check(provider)
        session = self.runner_session(provider)
        if any(
            view.provider_id is provider and view.state not in SIGNIN_FINAL_STATES
            for view in self._signins.values()
        ):
            raise RuntimeRefusedError("SIGNIN_REFUSED")
        return session

    def signin_start(self, session_id: str, provider: ProviderId, account: str) -> None:
        session = self.check_signin_start(provider)
        frame = LinkFrame(
            LinkVerb.SIGNIN_START, SignInStart(session_id=session_id, account_id=account)
        )
        self._signins = {k: v for k, v in self._signins.items() if v.provider_id is not provider}
        self._signins[session_id] = _SignIn(
            session_id, provider, account, session, SignInState.STARTING
        )
        self._reports.pop(provider, None)
        self._canaries = {row for row in self._canaries if row[0] is not provider}
        self._set_state(provider, account, ProviderBookState.SIGNING_IN)
        self._relay(session, frame)

    def _open_signin(
        self, provider: ProviderId, session_id: str, *, cleanup: bool = False
    ) -> _SignIn:
        view = self._signins.get(session_id)
        if (
            self._closed
            or (not cleanup and not self.available)
            or view is None
            or view.provider_id is not provider
            or view.state in SIGNIN_FINAL_STATES
            or self._sessions.get(provider) is not view.runner
        ):
            raise RuntimeRefusedError("SIGNIN_REFUSED")
        return view

    def check_signin_code(self, provider: ProviderId, session_id: str, code: str) -> str:
        """Pure precheck; the code is only compared with the spec's pattern."""
        view = self._open_signin(provider, session_id)
        spec = self._specs.get(provider)
        if (
            view.state is not SignInState.WAITING_USER
            or not view.needs_paste
            or spec is None
            or type(code) is not str
            or not paste_code_accepted(spec, code)
        ):
            raise RuntimeRefusedError("SIGNIN_REFUSED")
        return view.account_id

    def signin_code(self, provider: ProviderId, session_id: str, code: str) -> None:
        self.check_signin_code(provider, session_id, code)
        view = self._open_signin(provider, session_id)
        frame = LinkFrame(LinkVerb.SIGNIN_CODE, SignInCode(session_id=session_id, code=code))
        view.state, view.needs_paste = SignInState.CODE_SUBMITTED, False
        self._relay(view.runner, frame)

    def signin_account(self, provider: ProviderId, session_id: str) -> str:
        return self._open_signin(provider, session_id, cleanup=True).account_id

    def signin_cancel(self, provider: ProviderId, session_id: str) -> None:
        view = self._open_signin(provider, session_id, cleanup=True)
        self._finish_signin(view, SignInState.CANCELLED)
        self._relay(
            view.runner, LinkFrame(LinkVerb.SIGNIN_CANCEL, SignInCancel(session_id=session_id))
        )

    def signout(self, provider: ProviderId, account: str) -> None:
        session = self.runner_session(provider)
        for session_id, (_runner, intent) in tuple(self._status_pending.items()):
            if intent.provider_id is provider and intent.account_id == account:
                self._retire_status(session_id)
        self._canaries = {row for row in self._canaries if row[:2] != (provider, account)}
        self._set_state(provider, account, ProviderBookState.SIGN_IN_NEEDED)
        self._relay(session, LinkFrame(LinkVerb.SIGNOUT, SignOut(account_id=account)))

    def signin_view(self, session_id: str) -> SignInView | None:
        view = self._signins.get(session_id)
        if view is None:
            return None
        return SignInView(
            view.session_id,
            view.provider_id,
            view.account_id,
            view.state,
            view.url,
            view.user_code,
            view.needs_paste,
            view.expires_utc_ns,
        )

    def _finish_signin(self, view: _SignIn, state: SignInState) -> None:
        self._retire_signin(view)
        view.state, view.url, view.user_code, view.needs_paste = state, None, None, False
        self._set_state(
            view.provider_id,
            view.account_id,
            ProviderBookState.CHECKING
            if state is SignInState.DONE_OK
            else ProviderBookState.SIGN_IN_NEEDED,
        )

    def signin_event(self, session: Session, event: SignInEvent) -> None:
        """Called only by the native listener for its kernel-checked current runner."""
        if self._sessions.get(session.provider_id) is not session or type(event) is not SignInEvent:
            raise RuntimeRefusedError("CURRENT_SESSION_REQUIRED")
        native = SignInEvent.model_validate(
            {name: getattr(event, name) for name in SignInEvent.model_fields}, strict=True
        )
        view = self._signins.get(native.session_id)
        if (
            view is None
            or view.runner is not session
            or (view.provider_id, view.account_id) != (native.provider_id, native.account_id)
            or view.state in SIGNIN_FINAL_STATES
        ):
            raise RuntimeRefusedError("SIGNIN_EVENT_REFUSED")
        if native.state is SignInState.DONE_OK:
            # The future coupled STATUS consumer alone can supply completion.
            # Neither PTY exit nor a legacy runner event is that missing proof.
            raise RuntimeRefusedError("STATUS_COMPLETION_UNAVAILABLE")
        if native.state is SignInState.VERIFYING and (
            native.url is not None
            or native.user_code is not None
            or native.needs_paste
            or native.reason is not None
        ):
            raise RuntimeRefusedError("STATUS_SESSION_REFUSED")
        if view.state is SignInState.VERIFYING and native.state not in {
            SignInState.VERIFYING,
            *SIGNIN_FINAL_STATES,
        }:
            raise RuntimeRefusedError("STATUS_SESSION_REFUSED")
        spec = self._specs.get(session.provider_id)
        if native.url is not None and (
            spec is None or urlsplit(native.url).hostname not in spec.login_url_hosts
        ):
            # The portal never sees a URL outside the provider spec's exact host allow-list.
            self.security(
                SecurityEventKind.SIGNIN_URL_REFUSED,
                uid=session.peer_uid,
                provider=session.provider_id,
            )
            self._finish_signin(view, SignInState.FAILED)
            self._relay(
                session,
                LinkFrame(LinkVerb.SIGNIN_CANCEL, SignInCancel(session_id=view.session_id)),
            )
            return
        if native.state in SIGNIN_FINAL_STATES:
            self._finish_signin(view, native.state)
            return
        view.state, view.url, view.user_code = native.state, native.url, native.user_code
        view.needs_paste, view.expires_utc_ns = native.needs_paste, native.expires_utc_ns
        if native.state is SignInState.VERIFYING:
            self._begin_status(view)

    async def _flush(self) -> None:
        for _index in range(len(self._outbox)):
            session, frame = self._outbox.popleft()
            if self._sessions.get(session.provider_id) is not session:
                continue
            if frame.verb is LinkVerb.SIGNIN_START:
                if type(frame.body) is not SignInStart:
                    raise RuntimeRefusedError("RUNNER_VERB_REFUSED")
                view = self._signins.get(frame.body.session_id)
                if view is None or view.state in SIGNIN_FINAL_STATES:
                    continue
                try:
                    self._installation_check(session.provider_id)
                except InstallationHeldError:
                    self._outbox.append((session, frame))
                    continue
                self._signin_delivery.add(view.session_id)
            try:
                await self._send(session, frame)
            except (OSError, RuntimeError, TimeoutError):
                target = getattr(frame.body, "session_id", None)
                view = None if target is None else self._signins.get(target)
                if view is not None and view.state not in SIGNIN_FINAL_STATES:
                    self._finish_signin(view, SignInState.FAILED)

    def submit(self, job: BrainJob) -> asyncio.Future[CallReceipt]:
        if not self.available or type(job) is not BrainJob:
            raise RuntimeRefusedError("CORE_UNAVAILABLE")
        request = _request(job.request)
        if request.request_id in self._queued or request.request_id in self._pending:
            raise RuntimeRefusedError("REQUEST_ALREADY_OPEN")
        held = BrainJob(
            job.provider_id,
            request,
            job.episode_id,
            job.symbol,
            job.round_no,
            job.attempt,
            job.pack,
            job.probe_echo,
            job.invocation,
        )
        future: asyncio.Future[CallReceipt] = asyncio.get_running_loop().create_future()
        queued = _Queued(held, future)
        priority = 0 if request.role is Role.FORECASTER else 1
        heapq.heappush(self._queue, (priority, request.deadline_utc_ns, request.request_id, queued))
        self._queued.add(request.request_id)
        self._wake.set()
        return future

    @staticmethod
    def submit_v2(graph: WorkGraphV1, binding: DispatchBindingV2) -> None:
        validate_dispatch_binding(graph, binding)
        raise RuntimeRefusedError("REQ2_WIRE_JOURNAL_CAPABILITY_UNAVAILABLE")

    def _prepare(self, queued: _Queued) -> tuple[Session, AiDispatchRecord, OutputCheck | None]:
        job, request = queued.job, queued.job.request
        provider = job.provider_id
        self._installation_check(provider)
        session = self._sessions.get(provider)
        report = self._reports.get(provider)
        if session is None or report is None:
            raise RuntimeRefusedError("RUNNER_CONTEXT_UNAVAILABLE")
        if (
            report.account_id != request.account_id
            or report.signed_in is not True
            or report.version_ok is not True
            or not report.installed
        ):
            raise RuntimeRefusedError("SIGNED_IN_CONTEXT_REQUIRED")
        self._eligible_state(provider, request.account_id)
        activation, generation = (
            self._probe_context(provider, request.account_id)
            if request.purpose is CallPurpose.PROBE
            else self._activation(provider, request.account_id)
        )
        group = (
            "forecaster"
            if request.role in {Role.FORECASTER, Role.SCREENER}
            else "final"
            if request.role is Role.FINAL
            else "advisor"
        )
        if self._models.get((provider, group)) != request.model_id or not model_accepted(
            self._specs[provider], request.model_id
        ):
            raise RuntimeRefusedError("CONFIGURED_MODEL_REQUIRED")
        if provider is ProviderId.OLLAMA and request.role not in LOCAL_ROLES:
            raise RuntimeRefusedError("LOCAL_ROLE_REFUSED")
        if any(
            self._prompt_guard(text) is not False
            for text in (request.system_text, request.user_text)
        ):
            self.security(
                SecurityEventKind.SECRET_IN_PROMPT, provider=provider, request_id=request.request_id
            )
            raise RuntimeRefusedError("PROMPT_REFUSED")
        charter, check = None, None
        if request.purpose is CallPurpose.DECISION:
            if self._charter is None:
                raise RuntimeRefusedError("CHARTER_OWNER_UNAVAILABLE")
            if (provider, request.account_id, request.model_id) not in self._canaries:
                raise RuntimeRefusedError("CURRENT_CANARY_REQUIRED")
            if job.pack is None:
                raise RuntimeRefusedError("EVIDENCE_PACK_REQUIRED")
            charter = self._charter()
            check = OutputCheck(request, job.pack, self.clock, provider=provider, symbol=job.symbol)
        elif type(job.probe_echo) is not str or not job.probe_echo:
            raise RuntimeRefusedError("CORE_CANARY_ECHO_REQUIRED")
        context = canonical_sha256(
            (
                provider,
                request.account_id,
                activation,
                generation,
                session.hello.start_nonce,
                session.hello.tree_sha256,
                request.model_id,
            )
        )
        debit = AiDispatchRecord(
            at_utc_ns=self.clock.now_utc_ns(),
            request_id=request.request_id,
            cycle_id=request.cycle_id,
            episode_id=job.episode_id,
            symbol=job.symbol,
            provider_id=provider,
            account_id=request.account_id,
            model_id=request.model_id,
            role=request.role,
            purpose=request.purpose,
            round_no=job.round_no,
            attempt=job.attempt,
            output_schema_id=request.output_schema_id,
            pack_sha256=request.pack_sha256,
            pack_ref=request.pack_ref,
            prompt_sha256=canonical_sha256((request.system_text, request.user_text)),
            charter_sha256=charter,
            context_ref="core:" + activation[:59],
            context_generation=generation,
            context_sha256=context,
            deadline_utc_ns=request.deadline_utc_ns,
        )
        if self._invocations is not None:
            self._invocations.check(job)
        return session, debit, check

    def _eligible_state(self, provider: ProviderId, account_id: str) -> None:
        self.book.rebuild()
        now = self.clock.now_utc_ns()
        for account in (None, account_id):
            state = self.book.state_record(provider, account)
            if state is not None and state.state in {
                ProviderBookState.DISABLED,
                ProviderBookState.UNAVAILABLE,
                ProviderBookState.NOT_INSTALLED,
            }:
                raise RuntimeRefusedError("PROVIDER_DISABLED")
            if (
                state is not None
                and state.state is ProviderBookState.ERROR
                and state.until_utc_ns is not None
                and now < state.until_utc_ns
            ):
                raise BudgetRefusedError(BrainReason.CLI_ERROR, state.until_utc_ns)

    async def start(self) -> None:
        if self._task is not None or self._closed:
            raise RuntimeRefusedError("RUNTIME_ALREADY_USED")
        self._task = asyncio.create_task(self._pump())

    @staticmethod
    def _refuse(queued: _Queued, code: str) -> None:
        if not queued.future.done():
            queued.future.set_exception(RuntimeRefusedError(code))

    async def _one(self, queued: _Queued) -> bool:
        request = queued.job.request
        try:
            session, debit, check = self._prepare(queued)
            self._installation_check(queued.job.provider_id)
            debit = self.budget.reserve(debit)
            self._installation_waiting.discard(queued.job.provider_id)
        except InstallationHeldError:
            return False
        except BudgetRefusedError as error:
            if error.retry_utc_ns is not None and error.retry_utc_ns <= request.deadline_utc_ns:
                queued.retry_utc_ns = error.retry_utc_ns
                return False
            self._refuse(queued, error.reason.value)
            return True
        except (RuntimeRefusedError, ValueError) as error:
            if (
                queued.job.provider_id in self._installation_waiting
                and isinstance(error, RuntimeRefusedError)
                and error.code
                in {
                    "RUNNER_CONTEXT_UNAVAILABLE",
                    "SIGNED_IN_CONTEXT_REQUIRED",
                    "CURRENT_CANARY_REQUIRED",
                }
            ):
                return False
            self._refuse(
                queued,
                error.code if type(error) is RuntimeRefusedError else "DISPATCH_CONTEXT_REFUSED",
            )
            return True
        if request.purpose is CallPurpose.PROBE:
            self.book.rebuild()
            previous = self.book.state_record(debit.provider_id, debit.account_id)
            if previous is None or previous.state is not ProviderBookState.CHECKING:
                self.journal.append(
                    ProviderStateRecord(
                        at_utc_ns=self.clock.now_utc_ns(),
                        provider_id=debit.provider_id,
                        account_id=debit.account_id,
                        previous=None if previous is None else previous.state,
                        state=ProviderBookState.CHECKING,
                        until_utc_ns=None,
                        disabled_reason=None,
                        cause=None,
                        consecutive_faults=0,
                    )
                )
                self.book.rebuild()
        self._pending[request.request_id] = _Pending(queued, session, debit, check)
        try:
            verb = (
                LinkVerb.PROBE_CANARY
                if request.purpose is CallPurpose.PROBE
                else LinkVerb.CALL_REQUEST
            )
            frame = (
                LinkFrame(verb, request)
                if self._invocations is None
                else LinkFrame(
                    LinkVerb.CALL_INVOKE,
                    self._invocations.produce(queued.job, session, debit),
                )
            )
            self._installation_check(queued.job.provider_id)
            await self._send(session, frame)
        except (OSError, RuntimeError, TimeoutError):
            # No fabricated result/refund: keep uncertain debit and slot through its deadline.
            self._refuse(queued, "DELIVERY_UNCERTAIN")
        return True

    async def _pump(self) -> None:
        try:
            while not self._closed:
                self._wake.clear()
                await self._flush()
                now = self.clock.now_utc_ns()
                self._expire(now)
                retained = []
                while self._queue:
                    row = heapq.heappop(self._queue)
                    queued = row[3]
                    if queued.future.done() or queued.job.request.deadline_utc_ns < now:
                        self._refuse(queued, "DEADLINE_ELAPSED")
                    elif queued.retry_utc_ns > now or not await self._one(queued):
                        retained.append(row)
                        continue
                    self._queued.discard(queued.job.request.request_id)
                self._queue[:] = retained
                heapq.heapify(self._queue)
                deadlines = (
                    [row[3].retry_utc_ns for row in self._queue if row[3].retry_utc_ns > now]
                    + [row[3].job.request.deadline_utc_ns + 1 for row in self._queue]
                    + [p.debit.deadline_utc_ns + 1 for p in self._pending.values()]
                )
                if deadlines:
                    try:
                        async with asyncio.timeout(max(0, min(deadlines) - now) / NS_PER_S):
                            await self._wake.wait()
                    except TimeoutError:
                        pass
                else:
                    await self._wake.wait()
        except (JournalBrokenError, ValueError, RuntimeError):
            self._broken = True
            for row in self._queue:
                self._refuse(row[3], "BRAIN_OWNER_FAILED")
            for pending in self._pending.values():
                self._refuse(pending.queued, "BRAIN_OWNER_FAILED")

    def _expire(self, now: int) -> None:
        for key, pending in tuple(self._pending.items()):
            if now > pending.debit.deadline_utc_ns:
                self._refuse(pending.queued, "DEADLINE_ELAPSED")
                del self._pending[key]

    def receive(self, session: Session, result: BrainCallResult) -> CallReceipt | None:
        if (
            self._sessions.get(session.provider_id) is not session
            or type(result) is not BrainCallResult
        ):
            raise RuntimeRefusedError("CURRENT_SESSION_REQUIRED")
        native = BrainCallResult.model_validate(
            result.model_dump(mode="python", warnings="error"), strict=True
        )
        pending = self._pending.get(native.request_id)
        if (
            pending is None
            or pending.session is not session
            or (native.provider_id, native.account_id, native.model)
            != (session.provider_id, pending.debit.account_id, pending.debit.model_id)
        ):
            self.security(
                SecurityEventKind.UNSOLICITED_RESULT,
                uid=session.peer_uid,
                provider=session.provider_id,
                request_id=native.request_id,
            )
            return None
        if (
            native.cli_version != session.hello.cli_version
            or (
                native.model_reported is not None
                and native.model_reported != pending.debit.model_id
            )
            or native.started_utc_ns < pending.debit.at_utc_ns
            or native.received_utc_ns > self.clock.now_utc_ns()
        ):
            self.security(
                SecurityEventKind.FRAME_REFUSED,
                uid=session.peer_uid,
                provider=session.provider_id,
                request_id=native.request_id,
            )
            self._canaries.discard((native.provider_id, native.account_id, native.model))
            return None
        parsed = None if pending.check is None else pending.check.check(native)
        answered = (
            native.outcome is CallOutcome.OK and pending.debit.purpose is CallPurpose.DECISION
        )
        check = (
            CheckStatus.NOT_CHECKED
            if not answered
            else CheckStatus.PARSED
            if type(parsed) is Parsed
            else CheckStatus.ABSTAIN
        )
        reason = parsed.reason if type(parsed) is Abstain and answered else None
        message = parsed.message if type(parsed) is Abstain and answered else None
        debit = pending.debit
        record = AiCallRecord(
            at_utc_ns=self.clock.now_utc_ns(),
            request_id=debit.request_id,
            cycle_id=debit.cycle_id,
            episode_id=debit.episode_id,
            symbol=debit.symbol,
            role=debit.role,
            purpose=debit.purpose,
            round_no=debit.round_no,
            attempt=debit.attempt,
            output_schema_id=debit.output_schema_id,
            pack_sha256=debit.pack_sha256,
            pack_ref=debit.pack_ref,
            prompt_sha256=debit.prompt_sha256,
            deadline_utc_ns=debit.deadline_utc_ns,
            result=native,
            check=check,
            check_reason=reason,
            check_message=message,
        )
        entry = self.journal.append(record)
        if debit.purpose is CallPurpose.PROBE:
            self._probe(pending, native)
        self._state(native)
        del self._pending[native.request_id]
        receipt = CallReceipt(native, parsed, entry.record_hash)
        if not pending.queued.future.done():
            pending.queued.future.set_result(receipt)
        self._wake.set()
        return receipt

    def _probe(self, pending: _Pending, result: BrainCallResult) -> None:
        good = False
        if (
            result.outcome is CallOutcome.OK
            and result.output_json is not None
            and result.received_utc_ns <= pending.debit.deadline_utc_ns
            and self.clock.now_utc_ns() <= pending.debit.deadline_utc_ns
        ):
            try:
                answer = loads_strict(result.output_json.encode())
                good = (
                    type(answer) is dict
                    and set(answer) == {"ok", "echo"}
                    and answer["ok"] is True
                    and answer["echo"] == pending.queued.job.probe_echo
                )
            except ValueError:
                good = False
        if good:
            if pending.debit.context_generation > 0:
                # Only a canary in an activation's context admits DECISION calls.
                self._canaries.add((result.provider_id, result.account_id, result.model))
            self._transition(result, ProviderBookState.OK)

    def _transition(
        self,
        result: BrainCallResult,
        state: ProviderBookState,
        *,
        until: int | None = None,
        disabled: DisabledReason | None = None,
        faults: int = 0,
    ) -> None:
        self._set_state(
            result.provider_id,
            result.account_id,
            state,
            until=until,
            disabled=disabled,
            cause=result.reason,
            faults=faults,
        )

    def _set_state(
        self,
        provider: ProviderId,
        account: str,
        state: ProviderBookState,
        *,
        until: int | None = None,
        disabled: DisabledReason | None = None,
        cause: BrainReason | None = None,
        faults: int = 0,
    ) -> None:
        """One PROVIDER_STATE record per TRANSITION, never one per failure or admin repeat."""
        self.book.rebuild()
        old = self.book.state_record(provider, account)
        if old is not None and old.state is state:
            return
        self.journal.append(
            ProviderStateRecord(
                at_utc_ns=self.clock.now_utc_ns(),
                provider_id=provider,
                account_id=account,
                previous=None if old is None else old.state,
                state=state,
                until_utc_ns=until,
                disabled_reason=disabled,
                cause=cause,
                consecutive_faults=faults,
            )
        )
        self.book.rebuild()

    def _state(self, result: BrainCallResult) -> None:
        reason = result.reason
        if reason is None:
            return
        effect = reason.state_effect
        if effect is StateEffect.QUOTA:
            self._transition(result, ProviderBookState.QUOTA, until=result.quota_until_utc_ns)
        elif effect is StateEffect.SIGN_IN_NEEDED:
            self._transition(result, ProviderBookState.SIGN_IN_NEEDED)
        elif effect is StateEffect.DISABLE:
            disabled = {
                BrainReason.ACCOUNT_BLOCKED: DisabledReason.BLOCKED,
                BrainReason.LOCKDOWN_VIOLATION: DisabledReason.LOCKDOWN,
                BrainReason.VERSION_MISMATCH: DisabledReason.VERSION,
                BrainReason.AUTH_METHOD_REFUSED: DisabledReason.AUTH_METHOD,
            }.get(reason, DisabledReason.POLICY)
            self._transition(result, ProviderBookState.DISABLED, disabled=disabled)
        elif effect is StateEffect.FAULT:
            faults = 0
            for entry in reversed(self.journal.replay()):
                row = entry.record
                if isinstance(row, AiCallRecord) and (
                    row.result.provider_id,
                    row.result.account_id,
                ) == (result.provider_id, result.account_id):
                    if (
                        row.result.reason is None
                        or row.result.reason.state_effect is not StateEffect.FAULT
                    ):
                        break
                    faults += 1
            if faults >= _FAULT_TRIP:
                self._transition(
                    result,
                    ProviderBookState.ERROR,
                    until=self.clock.now_utc_ns()
                    + min(3600, 900 * 2 ** min(2, faults - _FAULT_TRIP)) * NS_PER_S,
                    faults=faults,
                )
        if effect is not StateEffect.NONE:
            self._canaries.discard((result.provider_id, result.account_id, result.model))

    async def cancel(self, request_id: str) -> None:
        pending = self._pending.get(request_id)
        if pending is not None:
            await self._send(
                pending.session, LinkFrame(LinkVerb.CALL_CANCEL, CallCancel(request_id=request_id))
            )
            self._refuse(pending.queued, "CANCEL_REQUESTED")
        else:
            for row in self._queue:
                if row[3].job.request.request_id == request_id:
                    self._refuse(row[3], "CANCEL_REQUESTED")
                    row[3].future.cancel()
        self._wake.set()

    async def close(self) -> None:
        self._closed = True
        self._wake.set()
        task, self._task = self._task, None
        if task is not None:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        cancellations = [self.cancel(key) for key in self._pending]
        if cancellations:
            await asyncio.gather(*cancellations, return_exceptions=True)
        for row in self._queue:
            self._refuse(row[3], "CORE_STOPPED")
        for pending in self._pending.values():
            self._refuse(pending.queued, "CORE_STOPPED")
        self._queue.clear()
        self._pending.clear()
        self._outbox.clear()
        for view in self._signins.values():
            self._retire_signin(view)
        self._signins.clear()
        self._sessions.clear()
        self._reports.clear()
        self._canaries.clear()
        self.check_context_retirement()
