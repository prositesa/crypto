"""CACHE proposal for genuine PRIMARY/NEW own-FULL source and invalidation controls.

Proposed installed path: tests/unit/store/test_primary_observed_source_after_own_full.py.
No delayed-fill/5s protection assertion is made by these functional NEW controls.
"""

from __future__ import annotations

import asyncio
import json
import sqlite3
import sys
from contextlib import closing, contextmanager
from inspect import unwrap
from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service import test_native_paper_initial_state as initial_cases
from tests.unit.service import test_native_paper_primary_observed as primary_cases
from tests.unit.store import test_system_incremental_after_own_full as system_controls
from trader.store.repos import paper
from trader.store.repos.events import Outbox
from trader.store.repos.paper_risk import PaperRiskRepository
from trader_domain.canonical_json import canonical_bytes

if TYPE_CHECKING:
    from collections.abc import Callable, Coroutine, Iterable, Iterator
    from types import CodeType, FrameType, TracebackType

    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from trader.store.connection import WriterConnection
    from trader.store.repos.paper_risk import PaperRiskPublication
    from trader_domain.paper_financial import PaperFinancialCut
    from trader_domain.risk_inputs import NativePaperSourceV2
    from trader_domain.venue_models import VenueScope

initial_inputs = system_controls.initial_inputs
source_reuse_inputs = system_controls.source_reuse_inputs
__all__ = ["initial_inputs", "source_reuse_inputs"]

_CONSUMER = "primary-observed-source-control"


class _OwnRollbackError(Exception):
    """Roll back a real positive cursor-revision change on the owned connection."""


def _publish_code() -> CodeType:
    outer = paper.PaperRepository._publish_native_primary_observed.__code__
    nested = tuple(
        item
        for item in outer.co_consts
        if isinstance(item, type(outer)) and item.co_name == "publish"
    )
    assert len(nested) == 1
    return nested[0]


def _frame(code: CodeType) -> FrameType | None:
    frame: FrameType | None = sys._getframe(1)
    while frame is not None and frame.f_code is not code:
        frame = frame.f_back
    return frame


def _rollback_cursor(writer: WriterConnection) -> None:
    with writer.transaction():
        assert (
            writer.execute(
                "UPDATE event_cursor SET revision=revision+1 WHERE consumer=?", (_CONSUMER,)
            ).rowcount
            == 1
        )
        raise _OwnRollbackError


def _intervene(writer: WriterConnection, kind: str) -> None:
    fingerprint = paper.PaperRepository._fingerprint
    before = fingerprint(writer)
    rows = writer.query("SELECT revision FROM event_cursor WHERE consumer=?", (_CONSUMER,))
    assert len(rows) == 1
    assert type(rows[0][0]) is int
    assert rows[0][0] >= 1
    assert not writer.transaction_active
    if kind.startswith("foreign_"):
        with closing(sqlite3.connect(writer.settings.path, autocommit=True)) as other:
            assert (
                other.execute(
                    "UPDATE event_cursor SET revision=revision+1 WHERE consumer=?", (_CONSUMER,)
                ).rowcount
                == 1
            )
        after = fingerprint(writer)
        assert after[0] == before[0]
        assert after[1] != before[1]
        assert writer.query("SELECT revision FROM event_cursor WHERE consumer=?", (_CONSUMER,)) == [
            (rows[0][0] + 1,)
        ]
    elif kind == "own_rollback":
        with pytest.raises(_OwnRollbackError):
            _rollback_cursor(writer)
        after = fingerprint(writer)
        assert after[0] > before[0]
        assert after[1] == before[1]
        assert (
            writer.query("SELECT revision FROM event_cursor WHERE consumer=?", (_CONSUMER,)) == rows
        )
    else:
        assert kind == "none"


@contextmanager
def _observe(
    patch: pytest.MonkeyPatch, intervention: str
) -> Iterator[list[tuple[int, bool, bool, bool, bool]]]:
    original_sync = paper.PaperRepository._sync
    original_fingerprint = paper.PaperRepository._fingerprint
    original_capture = PaperRiskRepository.capture_source
    original_source = paper._native_journal_source
    code = _publish_code()
    captures: dict[FrameType, int] = {}
    results: list[tuple[int, bool, bool, bool, bool]] = []
    seeded, changed = False, False

    def fingerprint(writer: WriterConnection) -> tuple[int, int]:
        nonlocal changed
        caller = sys._getframe(1)
        if (
            caller.f_code is code
            and "post_source" in caller.f_locals
            and intervention == "foreign_before_fingerprint"
            and not changed
        ):
            changed = True
            _intervene(writer, intervention)
        return original_fingerprint(writer)

    def sync(
        repository: paper.PaperRepository,
        writer: WriterConnection,
        scopes: Iterable[VenueScope],
    ) -> None:
        nonlocal seeded, changed
        caller = sys._getframe(1)
        if caller.f_code is code:
            if "post_source" not in caller.f_locals and not seeded:
                # Actual original cursor creation invalidates pre-sync trust. Its real replay
                # supplies this job's immutable financial cut before any source is reused.
                seeded = True
                assert Outbox(repository.owner).acknowledge(
                    _CONSUMER, through=1, expected_revision=None
                ) == (1, 1)
            elif "post_source" in caller.f_locals and not changed:
                changed = True
                _intervene(writer, intervention)
        original_sync(repository, writer, scopes)

    def capture(
        journal: PaperRiskRepository, writer: WriterConnection, cut: PaperFinancialCut
    ) -> NativePaperSourceV2:
        caller = _frame(code)
        if caller is not None:
            captures[caller] = captures.get(caller, 0) + 1
        return original_capture(journal, writer, cut)

    def source(
        repository: paper.PaperRepository,
        journal: PaperRiskRepository,
        writer: WriterConnection,
        cut: PaperFinancialCut,
        *,
        system_source: tuple[NativePaperSourceV2, PaperRiskPublication, str] | None = None,
        observed_source: tuple[NativePaperSourceV2, PaperRiskPublication, str] | None = None,
    ) -> NativePaperSourceV2:
        caller = sys._getframe(1)
        result = original_source(
            repository,
            journal,
            writer,
            cut,
            system_source=system_source,
            observed_source=observed_source,
        )
        if caller.f_code is not code:
            return result
        prior = cast("NativePaperSourceV2", caller.f_locals["source"])
        # Independent original reconstruction INSIDE this functional NEW Writer job.
        # No oracle is added to Root's original timed TRADE/protection consumer.
        expected = original_capture(journal, writer, cut)
        assert canonical_bytes(result.model_dump()) == canonical_bytes(expected.model_dump())
        assert result.risk_publication_id == caller.f_locals["publication_id"]
        reused = observed_source is not None
        assert (result.economic_source is prior.economic_source) is reused
        results.append(
            (
                captures[caller],
                reused,
                caller.f_locals["own_full"],
                repository._trusted(writer, caller.f_locals["after"]),
                cut is caller.f_locals["cut"],
            )
        )
        return result

    patch.setattr(paper.PaperRepository, "_fingerprint", staticmethod(fingerprint))
    patch.setattr(paper.PaperRepository, "_sync", sync)
    patch.setattr(PaperRiskRepository, "capture_source", capture)
    patch.setattr(paper, "_native_journal_source", source)
    yield results
    assert seeded
    assert changed


@pytest.mark.parametrize(
    "intervention",
    ["none", "foreign_before_fingerprint", "foreign_before_postsync", "own_rollback"],
)
def test_genuine_primary_new_source_reuses_only_its_own_full_and_matches_original_bytes(
    source_reuse_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    intervention: str,
    capfd: pytest.CaptureFixture[str],
) -> None:
    @contextmanager
    class _CauseObserver:
        def __init__(self) -> None:
            self.subject: asyncio.Task[object] | None = None
            self.watchdog: asyncio.TimerHandle | None = None
            self.known: list[tuple[str, asyncio.Task[object]]] = []
            self.first: dict[str, object] | None = None
            self.faults: list[str] = []
            self.state = "before_asyncio_run"
            scenario = primary_cases._actual_primary_scenario
            self.codes = tuple(
                (
                    unwrap(function).__code__
                    for function in (
                        scenario,
                        primary_cases.read_cases._active_case,
                        primary_cases.system_cases._actual_setting_chain,
                        primary_cases.actor_cases._controlled_manual_chain,
                        initial_cases.actual_initial_case,
                    )
                )
            )
            self.monitor = sys.monitoring
            self.tool = next(
                (index for index in range(6) if self.monitor.get_tool(index) is None), None
            )
            self.registered = False
            self.armed = False

        @staticmethod
        def _frame_of(value: object) -> FrameType | None:
            for name in ("cr_frame", "gi_frame", "ag_frame"):
                frame = getattr(value, name, None)
                if frame is not None:
                    return cast("FrameType", frame)
            return None

        @staticmethod
        def _next_await(value: object, frame: FrameType) -> tuple[object | None, str]:
            if frame.f_globals.get("__name__") == "contextlib" and frame.f_code.co_name in {
                "__aenter__",
                "__aexit__",
            }:
                generator = getattr(frame.f_locals.get("self"), "gen", None)
                if getattr(generator, "ag_frame", None) is not None:
                    return (generator, "held_async_context_generator")
            for name in ("cr_await", "gi_yieldfrom", "ag_await"):
                following = getattr(value, name, None)
                if following is not None:
                    return (following, name)
            return (None, "no_exposed_next_awaitable")

        @staticmethod
        def _retained(frame: FrameType, add: Callable[[str, object], None]) -> None:
            values = frame.f_locals
            for name in ("task", "subject", "caller", "close_task"):
                add("frame_local_" + name, values.get(name))
            runtime = values.get("runtime")
            if runtime is None:
                runtime = getattr(values.get("case"), "runtime", None)
            add("runtime_retirement", getattr(runtime, "_retirement", None))
            add("runtime_pool_reap", getattr(getattr(runtime, "_job", None), "_reaping", None))

        def _walk(
            self, task: asyncio.Task[object], add: Callable[[str, object], None]
        ) -> dict[str, object]:
            value: object | None = task.get_coro()
            seen: set[int] = set()
            frames: list[dict[str, object]] = []
            reason, via = ("link_cap_48", "task_coroutine")
            for _index in range(48):
                if value is None or id(value) in seen:
                    reason = "end" if value is None else "cycle"
                    break
                seen.add(id(value))
                frame = self._frame_of(value)
                if frame is None:
                    reason = "opaque_or_closed_awaitable"
                    break
                frames.append(
                    {
                        "file": frame.f_code.co_filename,
                        "function": frame.f_code.co_name,
                        "line": frame.f_lineno,
                        "via": via,
                    }
                )
                self._retained(frame, add)
                value, via = self._next_await(value, frame)
            return {
                "await_frames": frames,
                "end_reason": reason,
                "links_truncated": reason == "link_cap_48" and value is not None,
                "terminal_type": type(value).__qualname__,
            }

        def _snapshot(self, reason: str) -> dict[str, object]:
            pending: list[tuple[str, asyncio.Task[object]]] = []
            seen: set[int] = set()
            rows: list[dict[str, object]] = []
            captured: list[tuple[str, asyncio.Task[object]]] = []
            overflow = False

            def add(role: str, value: object) -> None:
                nonlocal overflow
                if not isinstance(value, asyncio.Task) or id(value) in seen:
                    return
                if len(seen) == 8:
                    overflow = True
                    return
                seen.add(id(value))
                pending.append((role, value))

            add("scenario", self.subject)
            for role, task in self.known:
                add(role, task)
            for _index in range(8):
                if not pending:
                    break
                role, task = pending.pop(0)
                captured.append((role, task))
                waiter = getattr(task, "_fut_waiter", None)
                add("task_waiter", waiter)
                children = getattr(waiter, "_children", ())
                if isinstance(children, (tuple, list)):
                    for child in children[:8]:
                        add("held_gather_child", child)
                    overflow |= len(children) > 8
                rows.append(
                    {
                        "role": role,
                        "done": task.done(),
                        "cancelling": task.cancelling(),
                        "waiter_type": type(waiter).__qualname__,
                        **self._walk(task, add),
                    }
                )
            self.known[:] = captured
            return {
                "reason": reason,
                "intervention": intervention,
                "state": self.state,
                "scope": "DIAGNOSTIC_ONLY_NOT_PERFORMANCE_OR_ACCEPTANCE",
                "completeness": "PARTIAL_NOT_ATOMIC",
                "task_cap": 8,
                "await_link_cap": 48,
                "task_overflow": overflow or bool(pending),
                "tasks": rows,
                "first_boundary_exception": self.first,
                "observation_faults": self.faults.copy(),
                "exception_monitor_available": self.armed,
            }

        def _emit(self, reason: str) -> None:
            try:
                report = self._snapshot(reason)
                with capfd.disabled():
                    sys.stdout.write(
                        "PRIMARY-SOURCE-CAUSE " + json.dumps(report, sort_keys=True) + "\n"
                    )
                    sys.stdout.flush()
            except (AttributeError, OSError, RuntimeError, TypeError, ValueError) as error:
                if len(self.faults) < 4:
                    self.faults.append(type(error).__qualname__)

        def _boundary(self, code: CodeType, offset: int, error: BaseException) -> None:
            if code not in self.codes or self.first is not None:
                return
            try:
                trace = error.__traceback__
                frames: list[tuple[str, str, int]] = []
                for _index in range(24):
                    if trace is None:
                        break
                    frames.append(
                        (
                            trace.tb_frame.f_code.co_filename,
                            trace.tb_frame.f_code.co_name,
                            trace.tb_lineno,
                        )
                    )
                    trace = trace.tb_next
                self.first = {
                    "type": (type(error).__module__, type(error).__qualname__),
                    "boundary": code.co_name,
                    "offset": offset,
                    "trace": frames,
                    "trace_truncated": trace is not None,
                    "string_args": [arg[:160] for arg in error.args[:3] if type(arg) is str],
                    "args_truncated": len(error.args) > 3,
                    "strings_truncated": any(
                        (type(arg) is str and len(arg) > 160 for arg in error.args[:3])
                    ),
                    "non_string_args_omitted": any(
                        (type(arg) is not str for arg in error.args[:3])
                    ),
                }
                self._emit("first_boundary_exception")
            except (AttributeError, OSError, RuntimeError, TypeError, ValueError) as failure:
                if len(self.faults) < 4:
                    self.faults.append(type(failure).__qualname__)

        async def _watched(self) -> primary_cases._CompletedPrimary:
            self.subject = asyncio.current_task()
            self.state = "original_scenario_running"
            self.watchdog = asyncio.get_running_loop().call_later(
                FUNCTIONAL_JOURNAL_WAIT_MS / 1000, self._emit, "functional_watchdog"
            )
            try:
                return await primary_cases._actual_primary_scenario(
                    source_reuse_inputs, monkeypatch
                )
            finally:
                self.state = (
                    "original_scenario_returned"
                    if sys.exception() is None
                    else "original_scenario_raised"
                )
                self._emit("original_scenario_exit")

        def __enter__(
            self,
        ) -> Callable[[], Coroutine[object, object, primary_cases._CompletedPrimary]]:
            if self.tool is not None:
                try:
                    self.monitor.use_tool_id(self.tool, "primary-new4-original-cause")
                    self.registered = True
                    self.monitor.register_callback(
                        self.tool, self.monitor.events.EXCEPTION_HANDLED, self._boundary
                    )
                    self.monitor.register_callback(
                        self.tool, self.monitor.events.PY_THROW, self._boundary
                    )
                    self.monitor.set_events(
                        self.tool,
                        self.monitor.events.EXCEPTION_HANDLED | self.monitor.events.PY_THROW,
                    )
                    self.armed = True
                except (RuntimeError, ValueError) as failure:
                    self.faults.append(type(failure).__qualname__)
                    self._emit("observer_registration_fault")
            return self._watched

        def __exit__(
            self,
            error_type: type[BaseException] | None,
            error: BaseException | None,
            traceback: TracebackType | None,
        ) -> None:
            if self.watchdog is not None:
                self.watchdog.cancel()
            if self.registered and self.tool is not None:
                try:
                    try:
                        self.monitor.set_events(self.tool, 0)
                        self.monitor.register_callback(
                            self.tool, self.monitor.events.EXCEPTION_HANDLED, None
                        )
                        self.monitor.register_callback(
                            self.tool, self.monitor.events.PY_THROW, None
                        )
                    finally:
                        self.monitor.free_tool_id(self.tool)
                except (RuntimeError, ValueError) as failure:
                    if len(self.faults) < 4:
                        self.faults.append(type(failure).__qualname__)
                self.registered = self.armed = False
            self._emit("wrapper_final")

    with _CauseObserver() as watched:
        with monkeypatch.context() as patch, _observe(patch, intervention) as results:
            asyncio.run(watched())
        assert results
        captures, reused, own_full, trusted, same_cut = results[0]
        assert (captures, reused) == ((1, True) if intervention == "none" else (2, False))
        if intervention == "foreign_before_fingerprint":
            # This is the biting race: post-sync trust and cut can both recover, while the
            # actual original own-FULL guard was FALSE. A trust-only cache mutant must fail.
            assert (own_full, trusted, same_cut) == (False, True, True)
        else:
            assert own_full
            assert trusted is (intervention == "none")
        assert all(captures == 1 and reused for captures, reused, *_rest in results[1:])
