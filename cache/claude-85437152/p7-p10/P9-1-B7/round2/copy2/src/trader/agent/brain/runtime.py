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
from collections import deque
from dataclasses import dataclass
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
from trader_domain.brain_catalog import LOCAL_ROLES, UID_OF, ProviderId, Role
from trader_domain.brain_ensemble import RoleRouting, SeatState
from trader_domain.brain_outputs import Abstain, Parsed
from trader_domain.brain_records import (
    AiCallRecord,
    AiDispatchRecord,
    CheckStatus,
    DisabledReason,
    ProviderBookState,
    ProviderStateRecord,
    SecurityEventKind,
    SecurityEventRecord,
)
from trader_domain.brain_specs import ProviderSpec, model_accepted, paste_code_accepted
from trader_domain.brain_wire import (
    SIGNIN_FINAL_STATES,
    BrainCallRequest,
    BrainCallResult,
    BrainReason,
    CallCancel,
    CallOutcome,
    CallPurpose,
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
)
from trader_domain.brain_work import DispatchBindingV2, WorkGraphV1, validate_dispatch_binding
from trader_domain.canonical_json import canonical_sha256, loads_strict
from trader_domain.clock import NS_PER_S, Clock

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from trader_domain.brain_pack import EvidencePack

_FAULT_TRIP = 3
_MODEL_KEY_FIELDS = 2
_RELAY_VERBS: Final = frozenset(
    {LinkVerb.SIGNIN_START, LinkVerb.SIGNIN_CODE, LinkVerb.SIGNIN_CANCEL, LinkVerb.SIGNOUT}
)

# AMENDMENT6 moves brn peers30 above the unchanged provider CLI uid table.
RUNNER_UID_OF = MappingProxyType({provider: uid + 30 for provider, uid in UID_OF.items()})


class RuntimeRefusedError(RuntimeError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class RunnerChannel(Protocol):
    async def send(self, frame: LinkFrame) -> None: ...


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
        self.budget.configure(fresh)
        self.settings, self._models = fresh, dict(models)
        self._canaries.clear()
        self._wake.set()

    def refuse_configuration(self) -> None:
        """A detected uncertain projection disables admission; no market owner is touched."""
        self._broken = True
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
        self._set_state(provider, account, ProviderBookState.SIGNING_IN)
        self._relay(session, frame)

    def _open_signin(self, provider: ProviderId, session_id: str) -> _SignIn:
        view = self._signins.get(session_id)
        if (
            not self.available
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
        return self._open_signin(provider, session_id).account_id

    def signin_cancel(self, provider: ProviderId, session_id: str) -> None:
        view = self._open_signin(provider, session_id)
        self._finish_signin(view, SignInState.CANCELLED)
        self._relay(
            view.runner, LinkFrame(LinkVerb.SIGNIN_CANCEL, SignInCancel(session_id=session_id))
        )

    def signout(self, provider: ProviderId, account: str) -> None:
        session = self.runner_session(provider)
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

    async def _flush(self) -> None:
        while self._outbox:
            session, frame = self._outbox.popleft()
            if self._sessions.get(session.provider_id) is not session:
                continue
            try:
                await session.channel.send(frame)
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
            debit = self.budget.reserve(debit)
        except BudgetRefusedError as error:
            if error.retry_utc_ns is not None and error.retry_utc_ns <= request.deadline_utc_ns:
                queued.retry_utc_ns = error.retry_utc_ns
                return False
            self._refuse(queued, error.reason.value)
            return True
        except (RuntimeRefusedError, ValueError) as error:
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
            await session.channel.send(LinkFrame(verb, request))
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
                self._queue = retained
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
            await pending.session.channel.send(
                LinkFrame(LinkVerb.CALL_CANCEL, CallCancel(request_id=request_id))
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
        self._signins.clear()
        self._sessions.clear()
        self._reports.clear()
        self._canaries.clear()
