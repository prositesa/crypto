    # One passive diagnostic scope follows the ORIGINAL traded-fill call/child.
    # It supplies no grant and never calls a product getter or a control Clock.
    prelude_scope: ContextVar[bool] = ContextVar("fill_prelude_diagnostic", default=False)
    prelude_phase: ContextVar[str] = ContextVar("fill_prelude_phase", default="UNKNOWN")
    decode_samples = _DeferredDecodeSamples()
    prelude: dict[str, Any] = {
        "selected": False,
        "primary_commit_called": False,
        "protect_primary_called": False,
        "phase": "UNREACHED",
        "outer_deadline_ns": None,
        "first_fill_ns": None,
        "physical_calls": [],
        "physical_drops": 0,
        "scope_serial": 0,
        "async_spans": {},
        "async_drops": {},
        "_producer": None,
        "_binding": None,
    }
    prelude_budget: dict[str, Any] = {
        "kind": "prelude",
        "diagnostic_role": "TRADED_FILL_PRELUDE",
        "observation_phase": "UNREACHED",
        "_budget_jobs": [],
        "_budget_current": None,
        "_budget_target": None,
        "budget_job_overflow": 0,
    }
    reception = financial_source_module.NativePaperFinancialSource._observe_reception
    commit_observed = native_module.NativePaperRiskRepository.commit_primary_observed_async
    writer_run = WriterThread.run
    job_decode = replay_scope_module._job_decode
    context_decode = risk_replay_module.decode_decision_context
    context_decode_full = risk_replay_module._decode_decision_context_full

    def prelude_snapshot(*, final: bool = False) -> dict[str, Any]:
        # At the existing 30s watchdog, copy scalars only. Bytes/grouping are final-only.
        result = {
            name: value
            for name, value in prelude.items()
            if not name.startswith("_") and name not in {"physical_calls", "async_spans"}
        }
        result.update(
            completeness="FINAL_AFTER_HORIZON" if final else "PARTIAL_NOT_ATOMIC",
            semantics="HIERARCHICAL_INCLUSIVE_NONADDITIVE",
            diagnostic_overhead="NOT_ISOLATED",
            pure_executor_queue_ns="UNKNOWN",
            original_entry_now_ns="UNKNOWN_NO_ADDITIONAL_CLOCK_READ",
            async_spans={name: span.copy() for name, span in prelude["async_spans"].items()},
            physical_calls=[
                {
                    name: value
                    for name, value in physical.items()
                    if name != "performance"
                }
                | {"performance": _cost_snapshot(physical)}
                for physical in prelude["physical_calls"][:4]
            ],
            retirement_tasks=retirement_snapshot(),
        )
        if final:
            result["retained_jobs"] = _retained_budget_report(prelude_budget["_budget_jobs"])
            result["budget_job_overflow"] = prelude_budget["budget_job_overflow"]
            result["decode_samples"] = decode_samples.report()
        return result

    def retirement_snapshot() -> list[dict[str, Any]]:
        # Only resources already retained by this actual Runtime/producer/binding.
        # No all_tasks/thread census. No cancel/result/exception/product calls.
        tasks: list[tuple[str, Any]] = []
        runtime = initial_runtime
        if runtime is not None and runtime._retirement is not None:
            tasks.append(("runtime_retirement", runtime._retirement))
        producer, binding = prelude["_producer"], prelude["_binding"]
        if producer is not None:
            for task in producer._owner.pending:
                if len(tasks) == 3:
                    break
                tasks.append(("protection_pending", task))
        if binding is not None:
            for task in binding.economic.operations:
                if len(tasks) == 3:
                    break
                tasks.append(("economic_operation", task))
        report = []
        for role, task in tasks[:3]:
            frames = []
            awaitable: Any = task.get_coro()
            for _ in range(6):
                frame = getattr(awaitable, "cr_frame", None)
                if frame is None:
                    frame = getattr(awaitable, "gi_frame", None)
                if frame is None:
                    break
                frames.append(
                    {"file": frame.f_code.co_filename, "function": frame.f_code.co_name,
                     "line": frame.f_lineno}
                )
                awaitable = getattr(awaitable, "cr_await", None)
                if awaitable is None:
                    break
            report.append(
                {"role": role, "done": task.done(), "cancelling": task.cancelling(),
                 "await_frames": frames, "truncated_or_unknown_after_six": True}
            )
        return report

    async def observed_reception(source: Any, completed: Any, received: Any) -> None:
        repository = completed.operation.binding.owners.repository
        event = received.event
        if (
            prelude["selected"]
            or initial_runtime is None
            or repository is not initial_runtime.repository
            or not isinstance(event, OrderEvent)
            or event.execution_type != "TRADE"
        ):
            return await reception(source, completed, received)
        # Candidate selection is diagnostic only. Original commit/protect calls below
        # confirm actual PRIMARY routing; no dispatch replay/predicate is repeated.
        prelude.update(
            selected=True, phase="TRADE_RECEPTION", outer_deadline_ns=completed.deadline_ns,
            received_mono_ns=event.stamp.received_mono_ns, event_ordinal=received.ordinal,
        )
        token = prelude_scope.set(True)
        try:
            await measure_prelude_async("trade_reception", reception, source, completed, received)
        finally:
            prelude_scope.reset(token)

    async def measure_prelude_async(
        name: str, original: Callable[..., Any], *args: Any, **kwargs: Any
    ) -> Any:
        if not prelude_scope.get():
            return await original(*args, **kwargs)
        spans = prelude["async_spans"]
        span = spans.setdefault(name, {"started": 0, "completed": 0, "errors": 0,
                                      "wall_ns_inclusive": 0, "thread_cpu_ns": "UNKNOWN_ASYNC"})
        if span["started"] == 2:
            drops = prelude["async_drops"]
            drops[name] = drops.get(name, 0) + 1
            return await original(*args, **kwargs)
        span["started"] += 1
        prelude["phase"] = name + "_entered"
        token = prelude_phase.set(name)
        started = perf_counter_ns()
        failed = True
        try:
            result = await original(*args, **kwargs)
            failed = False
            if name == "read_origin":
                prelude["first_fill_ns"] = result.first_fill_mono_ns
            return result
        finally:
            span["wall_ns_inclusive"] += perf_counter_ns() - started
            span["completed"] += 1
            span["errors"] += int(failed)
            prelude["phase"] = name + ("_raised" if failed else "_returned")
            prelude_phase.reset(token)

    async def observed_commit_observed(repository: Any, received: Any) -> bool:
        if prelude_scope.get():
            prelude["primary_commit_called"] = True
        return cast("bool", await measure_prelude_async(
            "commit_primary_observed", commit_observed, repository, received))

    def prelude_async_wrapper(name: str, original: Callable[..., Any]) -> Callable[..., Any]:
        async def forwarded(*args: Any, **kwargs: Any) -> Any:
            if prelude_scope.get():
                if name == "protect_primary":
                    prelude["protect_primary_called"], prelude["_producer"] = True, args[0]
                elif name == "read_origin":
                    prelude["_binding"] = args[0]
            return await measure_prelude_async(name, original, *args, **kwargs)
        return forwarded

    async def observed_writer_run[T](
        owner: WriterThread, operation: Callable[[WriterConnection], T]
    ) -> T:
        runtime = initial_runtime
        if not prelude_scope.get() or runtime is None or owner is not runtime._writer:
            return await writer_run(owner, operation)
        physicals = prelude["physical_calls"]
        if len(physicals) == 4:
            prelude["physical_drops"] += 1
            return await writer_run(owner, operation)
        prelude["scope_serial"] += 1
        current = {"scope_id": 100 + prelude["scope_serial"], "phase": prelude_phase.get(),
                   "performance": _new_cost_aggregates(), "_prelude": True}
        physicals.append(current)
        started = perf_counter_ns()

        def measured_operation(writer: WriterConnection) -> T:
            previous = getattr(cost_scope, "current", None)
            previous_depth = getattr(cost_scope, "sync_depth", 0)
            previous_verify_depth = getattr(cost_scope, "verify_depth", 0)
            cost_scope.current = current, owner, runtime._paper
            cost_scope.sync_depth = cost_scope.verify_depth = 0
            body_started = _begin_cost(current, "writer_operation")
            current["admission_queue_require_full_prelude_ns"] = body_started[0] - started
            failed = True
            try:
                result = operation(writer)
                failed = False
                return result
            finally:
                _finish_cost(current, "writer_operation", body_started, failed=failed)
                cost_scope.current, cost_scope.sync_depth, cost_scope.verify_depth = (
                    previous, previous_depth, previous_verify_depth)

        failed = True
        try:
            result = await writer_run(owner, measured_operation)
            failed = False
            return result
        finally:
            current["async_run_wall_ns_inclusive"] = perf_counter_ns() - started
            current["async_run_raised"] = failed

    def measure_decode[T](
        label: str, data: bytes, original: Callable[[], T],
        *, anchors: tuple[str, str, bytes] | None = None,
        context_hash: str | None = None,
    ) -> T:
        context = getattr(cost_scope, "current", None)
        if context is None or not context[0].get("_prelude"):
            return original()
        started, cpu = perf_counter_ns(), thread_time_ns()
        error_type = None
        try:
            return original()
        except BaseException as error:
            error_type = type(error).__name__
            raise
        finally:
            wall_ns, cpu_ns = perf_counter_ns() - started, thread_time_ns() - cpu
            decode_samples.add(
                label, data, wall_ns, cpu_ns, scope_id=context[0]["scope_id"],
                error_type=error_type,
                expected_context_hash=context_hash if anchors is None else anchors[0],
                release_sha256=None if anchors is None else anchors[1],
                expected_record_bytes=None if anchors is None else anchors[2],
            )

    def observed_job_decode(job: Any, data: bytes, original: Any, anchors: Any) -> Any:
        return measure_decode("replay_scope._job_decode", data,
                              lambda: job_decode(job, data, original, anchors), anchors=anchors)

    def observed_context_decode(data: bytes, *, expected_context_hash: str) -> Any:
        return measure_decode("domain.decode_decision_context", data,
                              lambda: context_decode(data, expected_context_hash=expected_context_hash),
                              context_hash=expected_context_hash)

    def observed_context_decode_full(data: bytes, expected_context_hash: str) -> Any:
        return measure_decode("domain._decode_decision_context_full", data,
                              lambda: context_decode_full(data, expected_context_hash),
                              context_hash=expected_context_hash)

    def physical_read_wrapper(name: str, original: Callable[..., Any]) -> Callable[..., Any]:
        def forwarded(repository: Any, writer: Any, *args: Any, **kwargs: Any) -> Any:
            context = getattr(cost_scope, "current", None)
            if context is None or not context[0].get("_prelude") or repository is not context[2]:
                return original(repository, writer, *args, **kwargs)
            current = context[0]
            current["physical_read_method"] = name
            current["original_read_deadline_ns"] = kwargs.get("deadline_ns")
            started, cpu = perf_counter_ns(), thread_time_ns()
            try:
                return original(repository, writer, *args, **kwargs)
            except BaseException as error:
                current["physical_read_error_type"] = type(error).__name__
                current["_read_error"] = error
                raise
            finally:
                current["physical_read_wall_ns_inclusive"] = perf_counter_ns() - started
                current["physical_read_thread_cpu_ns_inclusive"] = thread_time_ns() - cpu
        return forwarded

    # Exactly these original callsites, no generic profiler or per-row callbacks.
    monkeypatch.setattr(financial_source_module.NativePaperFinancialSource,
                        "_observe_reception", observed_reception)
    monkeypatch.setattr(native_module.NativePaperRiskRepository,
                        "commit_primary_observed_async", observed_commit_observed)
    monkeypatch.setattr(WriterThread, "run", observed_writer_run)
    monkeypatch.setattr(replay_scope_module, "_job_decode", observed_job_decode)
    monkeypatch.setattr(risk_replay_module, "decode_decision_context", observed_context_decode)
    monkeypatch.setattr(risk_replay_module, "_decode_decision_context_full", observed_context_decode_full)
    for target, method, label in (
        (protection_service_module.NativePaperProtection, "protect_primary", "protect_primary"),
        (source_module, "read_origin", "read_origin"),
        (source_module, "begin_stage", "begin_stage"),
        (source_module, "retire_stage", "retire_stage"),
    ):
        monkeypatch.setattr(target, method, prelude_async_wrapper(label, getattr(target, method)))
    for method in ("_read_native_protection_origin", "_read_native_protection_checkpoint"):
        monkeypatch.setattr(paper_repository_module.PaperRepository, method, physical_read_wrapper(
            method, getattr(paper_repository_module.PaperRepository, method)))
