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
        self, session: NativeSpySession, scope: _NativeScope, completed: bool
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
        self, scope: _NativeScope, completed: bool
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
                    self._finish_lifetime(scope, completed)
                    if session is None
                    else self._finish_component(session, scope, completed)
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
