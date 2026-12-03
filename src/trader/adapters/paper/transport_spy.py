"""Bounded BT22 observations of the original owned HTTP read transports.

The caller transfers each transport to one role wrapper and closes that wrapper. The wrapper
delegates the original lifecycle; it creates no connection, task, queue or retry. Operation
handles retain their actual work and cleanup tasks while settling cancellation. Its policy
check is the original origin/TLS check on the origin alone, never a prepared signed request.
Only SpyRequest DATA is retained. A recording limit or a path outside that DATA grammar leaves
the wire operation unchanged and makes this trace unusable for exit facts.

These observations cover the transports the caller actually attaches. Missing roles and missing
external evidence stay unknown in the original facts kernel; this is no mode or LIVE authority.
"""

import asyncio
from collections.abc import Awaitable, Callable, Iterable
from contextvars import ContextVar
from typing import TYPE_CHECKING, Protocol, cast

from trader.adapters.base.transport import (
    Deadlines,
    HttpRequest,
    HttpResponse,
    HttpTransport,
    RequestRefusedError,
    TransportSettings,
)
from trader.adapters.base.transport.protocol import (
    HttpAttemptObservation,
    HttpAttemptObserver,
    HttpObservationError,
)
from trader.adapters.base.transport.wire import session_origin
from trader_domain.clock import NS_PER_S
from trader_domain.fill_calibration import CalibrationLabel
from trader_domain.phase13_exit import MAX_COUNT, Phase13ExitFacts
from trader_domain.phase13_exit_facts import (
    OriginCoverage,
    RequestAudit,
    RequestOrigin,
    SpyRequest,
    assemble_exit_facts,
    audit_requests,
)
from trader_domain.venue_write_binding import WriteRow

if TYPE_CHECKING:
    from typing import NoReturn

    from trader_domain.clock import Clock


class IncompleteTraceError(RuntimeError):
    """At least one original request could not be retained in this bounded trace."""


class TransportSpy:
    """One caller-scoped trace, shared by separately owned PAPER/SHADOW/calibration wrappers."""

    __slots__ = (
        "_complete",
        "_lost_origins",
        "_max_requests",
        "_native_scope",
        "_operation_scopes",
        "_operations",
        "_requests",
    )

    def __init__(self, *, max_requests: int) -> None:
        if type(max_requests) is not int or not 1 <= max_requests <= MAX_COUNT:
            raise ValueError("max_requests must be a positive native count")
        self._max_requests = max_requests
        self._native_scope: ContextVar[_NativeScope | None] = ContextVar(
            "native_http_observation", default=None
        )
        self._requests: list[SpyRequest] = []
        self._complete = True
        self._lost_origins: set[RequestOrigin] = set()
        self._operation_scopes: set[RequestOrigin] = set()
        self._operations = {origin: [0, 0, 0] for origin in RequestOrigin}

    @property
    def requests(self) -> tuple[SpyRequest, ...]:
        """Captured metadata only, in original send-attempt order."""
        return tuple(self._requests)

    @property
    def complete(self) -> bool:
        """Whether every attached send attempt fit this trace's size and DATA grammar."""
        return self._complete

    def own_transport(
        self,
        owned_transport: HttpTransport,
        *,
        origin: RequestOrigin,
        settings: TransportSettings,
    ) -> "SpyTransport":
        """Transfer a transport to one role; do not share or use the inner transport afterwards.

        ``settings`` must be that original transport's settings. The returned wrapper owns its
        ``aclose`` lifecycle; separate roles receive separate owned transports, not aliases.
        """
        return SpyTransport(self, owned_transport, origin=origin, settings=settings)

    @property
    def coverage(self) -> tuple[OriginCoverage, ...]:
        """Actual completed/pending/failed operation and recording state, never a caller ACK."""
        return tuple(
            OriginCoverage(
                origin,
                counts[0],
                counts[1],
                counts[2],
                trace_complete=origin not in self._lost_origins,
            )
            for origin, counts in self._operations.items()
        )

    def run_owned_operation[T](
        self,
        owned_transport: HttpTransport,
        *,
        origin: RequestOrigin,
        settings: TransportSettings,
        clock: "Clock",
        deadline_ns: int,
        operation: Callable[[HttpTransport, int], Awaitable[T]],
    ) -> "SpyOperation[T]":
        """Own an operation handle; awaiting its run executes work and settles original close.

        The operation receives the same immutable deadline. It must enforce that budget and
        own its entire prepare/commit lifecycle, including any original component children.
        This wrapper cannot instrument an existing native graph that does not accept it.
        """
        return SpyOperation(
            self,
            self.own_transport(owned_transport, origin=origin, settings=settings),
            origin,
            clock,
            deadline_ns,
            operation,
        )

    def native_operation[T](
        self,
        origin: RequestOrigin,
        *,
        clock: "Clock",
        deadline_ns: int,
        operation: Callable[[int], Awaitable[T]],
    ) -> "NativeSpyOperation[T]":
        """Begin before the original factory and retain its whole owned runtime lifetime."""
        return NativeSpyOperation(None, origin, clock, deadline_ns, operation, spy=self)

    def _lose_native(self, scope: "_NativeScope | None", event: str) -> HttpObservationError:
        self._complete = False
        origins = tuple(RequestOrigin) if scope is None else (scope.origin,)
        self._lost_origins.update(origins)
        return HttpObservationError("IncompleteTraceError", event)

    def observe_native(self, transport: "ObservedHttpTransport") -> "NativeSpySession":
        return NativeSpySession(self, transport)

    def record(self, origin: RequestOrigin, request: HttpRequest, *, allowed: bool) -> None:
        """Observe the three public routing fields without touching query/header values."""
        self._record_metadata(origin, request.method.value, request.path, allowed=allowed)

    def _record_metadata(
        self, origin: RequestOrigin, method: str, path: str, *, allowed: bool | None
    ) -> bool:
        if len(self._requests) >= self._max_requests:
            self._complete = False
            self._lost_origins.add(origin)
            return False
        try:
            row = SpyRequest(origin, method, path, policy_allowed=allowed)
        except ValueError:
            # SpyRequest is deliberately narrower than the original wire path grammar.
            # Missing DATA is visible to the audit, never a new wire refusal.
            self._complete = False
            self._lost_origins.add(origin)
            return False
        self._requests.append(row)
        return True

    def audit_requests(self, write_rows: Iterable[WriteRow]) -> RequestAudit:
        """Judge the complete trace with the caller's actual venue write rows."""
        coverage = self.coverage if self._operation_scopes else None
        if not self._complete and coverage is None:
            raise IncompleteTraceError("incomplete transport trace cannot attest exit counts")
        return audit_requests(self.requests, write_rows, coverage=coverage)

    def assemble_exit_facts(
        self,
        *,
        write_rows: Iterable[WriteRow],
        twin_collisions: int | None,
        labels: Iterable[CalibrationLabel | None] | None,
        setting_keys: Iterable[str] | None,
        paper_to_account_paths: int | None,
        gap_replay_goldens_green: bool | None,
    ) -> Phase13ExitFacts:
        """Use the original facts kernel; every external source is explicit and may be unknown."""
        return assemble_exit_facts(
            audit=self.audit_requests(write_rows),
            twin_collisions=twin_collisions,
            labels=labels,
            setting_keys=setting_keys,
            paper_to_account_paths=paper_to_account_paths,
            gap_replay_goldens_green=gap_replay_goldens_green,
        )


class SpyOperation[T]:
    """Caller-owned result and cleanup lifetime; the recorder retains no operation result."""

    def __init__(
        self,
        spy: TransportSpy,
        transport: "SpyTransport",
        origin: RequestOrigin,
        clock: "Clock",
        deadline_ns: int,
        operation: Callable[[HttpTransport, int], Awaitable[T]],
    ) -> None:
        self._spy, self._transport, self._origin = spy, transport, origin
        self._clock, self._deadline_ns, self._operation = clock, deadline_ns, operation
        self._started = False
        self._pending = False
        self._completed = False
        self._result: T | None = None
        self._error: BaseException | None = None
        self._task: asyncio.Task[T] | None = None
        self._closing: asyncio.Task[None] | None = None

    @property
    def result(self) -> T | None:
        return self._result

    @property
    def completed(self) -> bool:
        """Whether the original operation returned normally, independently of cleanup."""
        return self._completed

    @property
    def error(self) -> BaseException | None:
        return self._error

    @property
    def pending(self) -> bool:
        return self._pending or (self._closing is not None and not self._closing.done())

    @staticmethod
    async def _settled[U](task: asyncio.Task[U]) -> asyncio.CancelledError | None:
        cancelled = None
        while not task.done():
            try:
                await asyncio.shield(task)
            except asyncio.CancelledError as error:
                cancelled = error
            except BaseException:  # noqa: BLE001 -- Retrieve the SAME original result below.
                break
        return cancelled

    async def run(self) -> T:
        if self._started or self._closing is not None:
            raise RuntimeError("the owned operation has already started")
        self._spy._operation_scopes.add(self._origin)  # noqa: SLF001 -- Actual run admission attempt.
        remaining = self._deadline_ns - self._clock.monotonic_ns()
        if remaining <= 0:
            await self._expired()
        self._started, self._pending = True, True
        counts = self._spy._operations[self._origin]  # noqa: SLF001 -- Same-module lifecycle owner.
        counts[1] += 1
        task: asyncio.Task[T] = asyncio.create_task(self._execute())
        self._task = task
        interruption: BaseException | None = None
        budget = asyncio.timeout(remaining / NS_PER_S)
        try:
            async with budget:
                await asyncio.shield(task)
        except asyncio.CancelledError as error:
            interruption = error
        except TimeoutError as error:
            if budget.expired():
                interruption = error
        except BaseException as error:  # noqa: BLE001 -- Preserve the actual task exception below.
            self._error = error
        late_cancel = await self._settled(task)
        interruption = interruption if interruption is not None else late_cancel
        errors: list[BaseException] = []
        try:
            result = task.result()
            self._result, self._completed = result, True
        except BaseException as error:  # noqa: BLE001 -- Keep operation and cleanup errors together.
            errors.append(error)
        close_error, late_cancel = await self._close_state()
        interruption = interruption if interruption is not None else late_cancel
        if close_error is not None:
            errors.append(close_error)
        counts[1] -= 1
        counts[0 if self._completed and not errors else 2] += 1
        self._pending = False
        if errors:
            self._error = (
                errors[0]
                if len(errors) == 1
                else BaseExceptionGroup("observed operation and original close failed", errors)
            )
            if interruption is not None:
                raise BaseExceptionGroup(
                    "observed operation interrupted with original errors",
                    [interruption, self._error],
                )
            raise self._error
        if interruption is not None:
            raise interruption
        return task.result()

    async def _execute(self) -> T:
        return await self._operation(self._transport, self._deadline_ns)

    async def _expired(self) -> "NoReturn":
        expired = TimeoutError("original observed operation deadline expired before admission")
        try:
            await self.aclose()
        except BaseException as error:  # noqa: BLE001 -- Expiry must not hide owned cleanup.
            self._error = BaseExceptionGroup(
                "expired operation and original close", [expired, error]
            )
            raise self._error from None
        self._error = expired
        raise expired

    async def _close_state(
        self, *, retry: bool = False
    ) -> tuple[BaseException | None, asyncio.CancelledError | None]:
        closing = self._closing
        # An explicit later aclose may retry a failed original cleanup, never the operation.
        if closing is None or (
            retry and (closing.done() and (closing.cancelled() or closing.exception() is not None))
        ):
            closing = self._closing = asyncio.create_task(self._transport.aclose())
        cancelled = await self._settled(closing)
        try:
            closing.result()
        except BaseException as error:  # noqa: BLE001 -- Retain the original cleanup failure.
            return error, cancelled
        return None, cancelled

    async def aclose(self) -> None:
        """Retire the owned resource even if unused/expired; closure alone observes no work."""
        errors: list[BaseException] = []
        cancelled = None
        if self._pending and self._task is not None:
            cancelled = await self._settled(self._task)
            try:
                self._result = self._task.result()
                self._completed = True
            except BaseException as error:  # noqa: BLE001 -- Do not drop in-flight operation errors.
                errors.append(error)
        close_error, late_cancel = await self._close_state(retry=not self._pending)
        if close_error is not None:
            errors.append(close_error)
        if cancelled is not None:
            errors.append(cancelled)
        elif late_cancel is not None:
            errors.append(late_cancel)
        if errors:
            self._error = (
                errors[0]
                if len(errors) == 1
                else BaseExceptionGroup("owned operation retirement errors", errors)
            )
            raise self._error


class SpyTransport:
    """The original HttpTransport seam with role-bound metadata observation."""

    __slots__ = ("_origin", "_owned_transport", "_settings", "_spy")

    def __init__(
        self,
        spy: TransportSpy,
        owned_transport: HttpTransport,
        *,
        origin: RequestOrigin,
        settings: TransportSettings,
    ) -> None:
        self._spy = spy
        self._owned_transport = owned_transport
        self._origin = origin
        self._settings = settings

    async def send(self, request: HttpRequest, deadlines: Deadlines) -> HttpResponse:
        try:
            session_origin(request.origin, self._settings)
        except RequestRefusedError:
            self._spy.record(self._origin, request, allowed=False)
            raise
        self._spy.record(self._origin, request, allowed=True)
        return await self._owned_transport.send(request, deadlines)

    async def aclose(self) -> None:
        """Delegate the owned original lifecycle, including cancellation and visible errors."""
        await self._owned_transport.aclose()


class ObservedHttpTransport(HttpTransport, Protocol):
    def observe_attempts(self, observer: HttpAttemptObserver) -> HttpAttemptObservation: ...


class NativeSpySession:
    """One actual resource binding in the recorder's task-local operation context."""

    def __init__(self, spy: TransportSpy, transport: ObservedHttpTransport) -> None:
        self._spy = spy
        self._scope = spy._native_scope  # noqa: SLF001 -- Same-module operation context.
        self._error: HttpObservationError | None = None
        self._active = 0
        self._resource_retired = False
        self._lifetime_scopes: list[_NativeScope] = []
        self._observation = transport.observe_attempts(self)
        parent = self._scope.get()
        while parent is not None:
            if parent.active and parent.whole_lifetime:
                parent.bindings.append(self)
                self._lifetime_scopes.append(parent)
            parent = parent.parent
        self._sync_error()

    @property
    def error(self) -> HttpObservationError | None:
        return self._observation.error if self._observation.error is not None else self._error

    @property
    def resource_retired(self) -> bool:
        """Original owner retirement and observation settlement, never a caller flag."""
        return self._resource_retired and self._observation.closed

    def _lose(self, scope: "_NativeScope | None", event: str) -> None:
        error = self._spy._lose_native(scope, event)  # noqa: SLF001 -- Same-module metadata.
        if self._error is None:
            self._error = error

    def _sync_error(self) -> None:
        if self._observation.error is not None:
            self._lose(None, "OBSERVER_FAILURE")

    def attempt_started(self) -> None:
        scope = self._scope.get()
        if scope is None or not scope.active:
            self._lose(None, "UNATTRIBUTED_ATTEMPT")
        else:
            scope.pending += 1

    def observe_attempt(self, *, method: str, path: str, policy_allowed: bool | None) -> None:
        scope = self._scope.get()
        if scope is None or not scope.active:
            self._lose(None, "UNATTRIBUTED_ATTEMPT")
            return
        retained = self._spy._record_metadata(  # noqa: SLF001 -- Original hook metadata only.
            scope.origin, method, path, allowed=policy_allowed
        )
        if not retained:
            self._lose(scope, "RECORD_LIMIT_OR_PATH")

    def attempt_finished(self) -> None:
        scope = self._scope.get()
        if scope is not None and scope.pending > 0:
            scope.pending -= 1

    def operation[T](
        self,
        origin: RequestOrigin,
        *,
        clock: "Clock",
        deadline_ns: int,
        operation: Callable[[int], Awaitable[T]],
    ) -> "NativeSpyOperation[T]":
        return NativeSpyOperation(self, origin, clock, deadline_ns, operation)

    def retire_resource(self) -> None:
        """Original resource owner calls only after its physical HTTP close succeeds."""
        self._resource_retired = True
        self.close()

    def close(self) -> None:
        """Detach metadata only; this never retires the physical resource."""
        if self._active:
            self._lose(None, "RETIRED_ACTIVE_SCOPE")
        if not self._resource_retired:
            for scope in self._lifetime_scopes:
                if scope.active:
                    self._lose(scope, "RESOURCE_RETIREMENT_UNPROVEN")
        self._observation.close()
        self._sync_error()


class _NativeScope:
    def __init__(
        self,
        origin: RequestOrigin,
        *,
        parent: "_NativeScope | None" = None,
        whole_lifetime: bool = False,
    ) -> None:
        self.origin, self.pending, self.active = origin, 0, True
        self.parent = parent
        self.whole_lifetime = whole_lifetime
        self.bindings: list[NativeSpySession] = []


class NativeSpyOperation[T]:
    """The same inline runner for an existing component or a whole original lifetime."""

    def __init__(
        self,
        session: NativeSpySession | None,
        origin: RequestOrigin,
        clock: "Clock",
        deadline_ns: int,
        operation: Callable[[int], Awaitable[T]],
        *,
        spy: TransportSpy | None = None,
    ) -> None:
        if session is None and spy is None:
            raise ValueError("native operation recorder is required")
        self._spy = (
            session._spy if session is not None else cast("TransportSpy", spy)  # noqa: SLF001 -- Same-module owner.
        )
        self._session, self._origin, self._clock = session, origin, clock
        self._deadline, self._operation = deadline_ns, operation
        self.result: T | None = None
        self.error: BaseException | None = None
        self._started = False

    def _finish_component(
        self, session: NativeSpySession, scope: _NativeScope, *, completed: bool
    ) -> tuple[HttpObservationError | None, bool]:
        session._active -= 1  # noqa: SLF001 -- Same original component lifetime.
        session._sync_error()  # noqa: SLF001
        if scope.pending or session._observation.closed:  # noqa: SLF001
            session._lose(scope, "UNSETTLED_EGRESS")  # noqa: SLF001
        diagnostic = (
            session.error if self._origin in self._spy._lost_origins else None  # noqa: SLF001
        )
        return diagnostic, completed and not scope.pending

    def _finish_lifetime(
        self, scope: _NativeScope, *, completed: bool
    ) -> tuple[HttpObservationError | None, bool]:
        spy = self._spy
        for binding in scope.bindings:
            binding._sync_error()  # noqa: SLF001 -- Same-module actual binding metadata.
        retired = bool(scope.bindings) and all(
            binding.resource_retired for binding in scope.bindings
        )
        diagnostic = None
        if not scope.bindings:
            diagnostic = spy._lose_native(scope, "NATIVE_BINDING_MISSING")  # noqa: SLF001
        elif scope.pending or not retired:
            binding = scope.bindings[0]
            binding._lose(scope, "NATIVE_LIFETIME_UNSETTLED")  # noqa: SLF001
            diagnostic = binding.error
        if self._origin in spy._lost_origins:  # noqa: SLF001
            diagnostic = diagnostic or next(
                (binding.error for binding in scope.bindings if binding.error is not None),
                HttpObservationError("IncompleteTraceError", "INCOMPLETE_NATIVE_TRACE"),
            )
        return diagnostic, completed and not scope.pending and retired

    @staticmethod
    def _release_scope(scope: _NativeScope) -> None:
        for binding in scope.bindings:
            binding._lifetime_scopes.remove(scope)  # noqa: SLF001 -- End active references.
        scope.bindings.clear()
        scope.parent = None

    async def run(self) -> T:
        if self._started:
            raise RuntimeError("native observed operation already started")
        self._started = True
        spy, session, origin = self._spy, self._session, self._origin
        spy._operation_scopes.add(origin)  # noqa: SLF001 -- Same-module source lifetime.
        if self._clock.monotonic_ns() >= self._deadline:
            raise TimeoutError("original native operation deadline expired before admission")
        counts = spy._operations[origin]  # noqa: SLF001
        counts[1] += 1
        context = spy._native_scope  # noqa: SLF001
        scope = _NativeScope(origin, parent=context.get(), whole_lifetime=session is None)
        token = context.set(scope)
        if session is not None:
            session._active += 1  # noqa: SLF001
        completed = False
        try:
            self.result = await self._operation(self._deadline)
            completed = True
        except BaseException as error:  # noqa: BLE001 -- Retain original operation failure.
            self.error = error
        finally:
            scope.active = False
            context.reset(token)
            diagnostic, settled = None, False
            try:
                diagnostic, settled = (
                    self._finish_lifetime(scope, completed=completed)
                    if session is None
                    else self._finish_component(session, scope, completed=completed)
                )
            finally:
                counts[1] -= 1
                counts[0 if settled else 2] += 1
                self._release_scope(scope)
        recording_error = (
            None
            if diagnostic is None
            else IncompleteTraceError(
                "native observation incomplete: "
                + diagnostic.exception_type
                + "/"
                + diagnostic.event
            )
        )
        if self.error is not None and recording_error is not None:
            self.error = BaseExceptionGroup(
                "original operation and native observation", [self.error, recording_error]
            )
            raise self.error
        if self.error is not None:
            raise self.error
        if recording_error is not None:
            self.error = recording_error
            raise self.error
        return cast("T", self.result)
