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
        "_operation_scopes",
        "_operations",
        "_requests",
    )

    def __init__(self, *, max_requests: int) -> None:
        if type(max_requests) is not int or not 1 <= max_requests <= MAX_COUNT:
            raise ValueError("max_requests must be a positive native count")
        self._max_requests = max_requests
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
    """Observe the shared original resource; role scopes never close or replace it.

    One observer is installed. Attribution is a ContextVar of the actual operation's context,
    inherited by the original NativePaperClockBundle loan task, not a mutable global role.
    Requests outside an active scope remain unattributed and invalidate the trace.
    """

    def __init__(self, spy: TransportSpy, transport: ObservedHttpTransport) -> None:
        self._spy = spy
        self._scope: ContextVar[_NativeScope | None] = ContextVar(
            "native_http_observation", default=None
        )
        self._error: HttpObservationError | None = None
        self._active = 0
        self._observation = transport.observe_attempts(self)
        self._sync_error()

    @property
    def error(self) -> HttpObservationError | None:
        return self._observation.error if self._observation.error is not None else self._error

    def _lose(self, scope: "_NativeScope | None", event: str) -> None:
        self._spy._complete = False  # noqa: SLF001 -- Same-module measured recording loss.
        origins = tuple(RequestOrigin) if scope is None else (scope.origin,)
        self._spy._lost_origins.update(origins)  # noqa: SLF001
        if self._error is None:
            self._error = HttpObservationError("IncompleteTraceError", event)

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
        retained = self._spy._record_metadata(  # noqa: SLF001 -- Actual original hook DATA only.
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

    def close(self) -> None:
        """Retire observation only, after the original source has settled its operations."""
        if self._active:
            self._lose(None, "RETIRED_ACTIVE_SCOPE")
        self._observation.close()
        self._sync_error()


class _NativeScope:
    def __init__(self, origin: RequestOrigin) -> None:
        self.origin, self.pending, self.active = origin, 0, True


class NativeSpyOperation[T]:
    """Actual operation in the SAME caller context; no lease/task/resource substitution."""

    def __init__(
        self,
        session: NativeSpySession,
        origin: RequestOrigin,
        clock: "Clock",
        deadline_ns: int,
        operation: Callable[[int], Awaitable[T]],
    ) -> None:
        self._session, self._origin, self._clock = session, origin, clock
        self._deadline, self._operation = deadline_ns, operation
        self.result: T | None = None
        self.error: BaseException | None = None
        self._started = False

    async def run(self) -> T:
        if self._started:
            raise RuntimeError("native observed operation already started")
        self._started = True
        session, origin = self._session, self._origin
        spy = session._spy  # noqa: SLF001 -- Same-module source lifecycle.
        spy._operation_scopes.add(origin)  # noqa: SLF001
        if self._clock.monotonic_ns() >= self._deadline:
            raise TimeoutError("original native operation deadline expired before admission")
        counts = spy._operations[origin]  # noqa: SLF001
        counts[1] += 1
        scope = _NativeScope(origin)
        token = session._scope.set(scope)  # noqa: SLF001
        session._active += 1  # noqa: SLF001
        completed = False
        try:
            self.result = await self._operation(self._deadline)
            completed = True
        except BaseException as error:  # noqa: BLE001 -- Keep actual source failure visible.
            self.error = error
        finally:
            scope.active = False
            session._scope.reset(token)  # noqa: SLF001
            session._active -= 1  # noqa: SLF001
            session._sync_error()  # noqa: SLF001
            if scope.pending or session._observation.closed:  # noqa: SLF001
                session._lose(scope, "UNSETTLED_EGRESS")  # noqa: SLF001
            counts[1] -= 1
            counts[0 if completed and not scope.pending else 2] += 1
        diagnostic = session.error if origin in spy._lost_origins else None  # noqa: SLF001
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
