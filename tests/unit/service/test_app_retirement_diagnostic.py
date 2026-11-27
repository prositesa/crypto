"""One non-qualifying fresh_missing retirement observation; remove after its DIAG."""

from __future__ import annotations

import asyncio
import faulthandler
import json
import os
import sys
from functools import wraps
from time import perf_counter
from types import AsyncGeneratorType, CoroutineType, GeneratorType
from typing import TYPE_CHECKING, Any, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service import test_app as original_case
from trader.sys.service import admin_composition, app
from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
from trader.sys.service.server import CoreServer

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Coroutine
    from pathlib import Path

pytestmark = pytest.mark.skipif(os.name != "posix", reason="original native Linux UID broker")

_MAX_ROWS = 128
_MAX_TASKS = 96
_MAX_FRAMES = 24
_PRE_DEADLINE_S = 19.0  # Original settings_at defaults to20s; this schedules observation only.


class _Observer:
    def __init__(self, output: Path) -> None:
        self.output = output
        self.started = perf_counter()
        self.rows: list[dict[str, object]] = []
        self.errors: list[dict[str, str]] = []
        self.counts: dict[str, dict[str, int | float]] = {}
        self.owners: set[asyncio.Task[Any]] = set()
        self.identities: dict[asyncio.Task[Any], int] = {}
        self.timer: asyncio.TimerHandle | None = None
        self.overflow = False
        self.first_observed_case_failure: str | None = None
        self.post_failure_observation: str | None = None

    def unknown(self, where: str, error: Exception) -> None:
        if len(self.errors) < 8:
            self.errors.append({"where": where, "type": type(error).__name__})
        else:
            self.overflow = True

    def begin(self, role: str, retained: bool) -> dict[str, object]:
        row: dict[str, object] = {"role": role, "start_s": perf_counter() - self.started}
        total = self.counts.setdefault(
            role, {"started": 0, "returned": 0, "raised": 0, "max_s": 0.0}
        )
        total["started"] += 1
        task = asyncio.current_task()
        if task is not None:
            if task not in self.identities and len(self.identities) < _MAX_TASKS:
                self.identities[task] = len(self.identities) + 1
            row["task"] = self.identities.get(task)
            if retained and len(self.owners) < _MAX_TASKS:
                self.owners.add(task)
            elif retained:
                self.overflow = True
        if len(self.rows) < _MAX_ROWS:
            self.rows.append(row)
        else:
            self.overflow = True
        if role == "CoreServer._finish_close" and self.timer is None:
            self.timer = asyncio.get_running_loop().call_later(
                _PRE_DEADLINE_S, self.snapshot, "PRE_ORIGINAL_20S_DEADLINE", True
            )
        return row

    def end(self, role: str, row: dict[str, object], error_type: str | None) -> None:
        elapsed = perf_counter() - self.started - cast("float", row["start_s"])
        row.update({"elapsed_s": elapsed, "exit": "returned" if error_type is None else "raised"})
        if error_type is not None:
            row["exception_type"] = error_type  # An observed boundary error is not assigned causality.
        total = self.counts[role]
        total["returned" if error_type is None else "raised"] += 1
        total["max_s"] = max(total["max_s"], elapsed)

    def task_rows(self) -> list[dict[str, object]]:
        tasks = sorted(asyncio.all_tasks() | self.owners, key=id)
        if len(tasks) > _MAX_TASKS:
            self.overflow = True
        rows: list[dict[str, object]] = []
        for task in tasks[:_MAX_TASKS]:
            frames: list[dict[str, object]] = []
            current: object = task.get_coro()
            for _ in range(_MAX_FRAMES):
                if isinstance(current, CoroutineType):
                    code, frame, following = current.cr_code, current.cr_frame, current.cr_await
                elif isinstance(current, GeneratorType):
                    code, frame, following = current.gi_code, current.gi_frame, current.gi_yieldfrom
                elif isinstance(current, AsyncGeneratorType):
                    code, frame, following = current.ag_code, current.ag_frame, current.ag_await
                else:
                    frames.append({"awaitable_type": type(current).__name__})
                    break
                frames.append(
                    {
                        "file": code.co_filename,
                        "function": code.co_qualname,
                        "line": None if frame is None else frame.f_lineno,
                    }
                )
                if following is None:
                    break
                current = following
            else:
                frames.append({"truncated": True})
                self.overflow = True
            rows.append(
                {
                    "owner_task": self.identities.get(task),
                    "retained": task in self.owners,
                    "done": task.done(),
                    "cancelled": task.cancelled(),
                    "cancelling": task.cancelling(),
                    "await_chain": frames,
                }
            )
        return rows

    def snapshot(self, stage: str, threads: bool = False) -> None:
        try:
            tasks = self.task_rows()
            payload = {
                "stage": stage,
                "elapsed_s": perf_counter() - self.started,
                "first_observed_case_failure_type": self.first_observed_case_failure,
                "post_failure_observation": self.post_failure_observation,
                "status": "UNKNOWN" if self.errors or self.overflow else "OBSERVED_ONLY",
                "counts": self.counts,
                "boundaries": self.rows,
                "tasks": tasks,
                "diagnostic_errors": self.errors,
                "overflow": self.overflow,
            }
            encoded = json.dumps(payload, sort_keys=True)
        except Exception as error:  # noqa: BLE001 -- Record only observer-copy failure as UNKNOWN.
            self.unknown("snapshot", error)
            return
        try:
            sys.stderr.write("P5-APP-RETIREMENT " + encoded + "\n")
            sys.stderr.flush()
        except Exception as error:  # noqa: BLE001 -- Diagnostic output is independent of the subject.
            self.unknown("stderr", error)
        try:
            self.output.write_text(encoded + "\n", encoding="utf-8")
        except Exception as error:  # noqa: BLE001 -- Preserve stderr if the separate facts file fails.
            self.unknown("facts_file", error)
        if threads:
            try:
                faulthandler.dump_traceback(file=sys.stderr, all_threads=True)
            except Exception as error:  # noqa: BLE001 -- Failed observer dump remains explicit UNKNOWN.
                self.unknown("thread_dump", error)

    async def observe_retained(self) -> None:
        # Observe SAME already-created owners; never call close/reap again or cancel an owner.
        until = perf_counter() + FUNCTIONAL_JOURNAL_WAIT_MS / 1000
        for _ in range(_MAX_ROWS):
            pending = {task for task in self.owners if not task.done()}
            current = asyncio.current_task()
            if current in pending:
                pending.remove(current)
                self.overflow = True
            remaining = until - perf_counter()
            if not pending or remaining <= 0:
                break
            await asyncio.wait(pending, timeout=remaining)
        else:
            self.overflow = True
        if not self.owners:
            self.post_failure_observation = "UNKNOWN_NO_CAPTURED_OWNER"
        elif any(not task.done() for task in self.owners):
            self.post_failure_observation = "UNKNOWN_PENDING_AT_FUNCTIONAL_LIMIT"
        else:
            self.post_failure_observation = "RETAINED_OWNERS_FINISHED"
        self.snapshot("POST_FAILURE_SAME_OWNER_OBSERVATION", True)

    def install(
        self,
        monkeypatch: pytest.MonkeyPatch,
        owner: Any,
        name: str,
        role: str,
        *,
        retained: bool = False,
    ) -> None:
        original: Callable[..., Awaitable[Any]] = getattr(owner, name)

        @wraps(original)
        async def observed(*args: Any, **kwargs: Any) -> Any:
            row: dict[str, object] | None = None
            try:
                row = self.begin(role, retained)
            except Exception as error:  # noqa: BLE001 -- Metadata cannot alter the original call.
                self.unknown("begin:" + role, error)
            error_type = None
            try:
                return await original(*args, **kwargs)
            except BaseException as error:  # noqa: BLE001 -- Observe type and rethrow unchanged.
                error_type = type(error).__name__
                raise
            finally:
                if row is not None:
                    try:
                        self.end(role, row, error_type)
                    except Exception as error:  # noqa: BLE001 -- Retain the original return/error.
                        self.unknown("end:" + role, error)

        monkeypatch.setattr(owner, name, observed)


def test_original_fresh_missing_retirement_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    observer = _Observer(tmp_path / "app-retirement-observer.json")
    observer.install(monkeypatch, CoreServer, "_finish_close", "CoreServer._finish_close", retained=True)
    observer.install(monkeypatch, CoreServer, "_close_owned", "CoreServer._close_owned")
    observer.install(monkeypatch, app._ResourceClose, "_run", "_ResourceClose._run", retained=True)
    observer.install(
        monkeypatch,
        ProductionExecutionBootstrap,
        "quiesce_tool_books",
        "Bootstrap.quiesce_tool_books",
    )
    observer.install(monkeypatch, ProductionExecutionBootstrap, "_retire_paper", "Bootstrap._retire_paper")
    observer.install(monkeypatch, ProductionExecutionBootstrap, "reap", "Bootstrap.reap")
    observer.install(monkeypatch, ProductionExecutionBootstrap, "_reap", "Bootstrap._reap", retained=True)
    observer.install(
        monkeypatch,
        admin_composition._AdminLifetime,
        "_retire",
        "AdminLifetime._retire",
        retained=True,
    )
    original_run = asyncio.run

    def observed_run(
        main: Coroutine[Any, Any, Any],
        *,
        debug: bool | None = None,
        loop_factory: Callable[[], asyncio.AbstractEventLoop] | None = None,
    ) -> Any:
        async def same_loop() -> Any:
            try:
                result = await main
            except BaseException as error:  # noqa: BLE001 -- Rethrow original first failure unchanged.
                observer.first_observed_case_failure = type(error).__name__
                observer.snapshot("ORIGINAL_CASE_FAILED", True)
                try:
                    await observer.observe_retained()
                except Exception as diagnostic_error:  # noqa: BLE001 -- Observer error stays UNKNOWN.
                    observer.unknown("post_failure_observation", diagnostic_error)
                raise  # Preserve the ORIGINAL exception/traceback after observation, never claim PASS.
            else:
                observer.snapshot("ORIGINAL_CASE_RETURNED")
                return result
            finally:
                if observer.timer is not None:
                    observer.timer.cancel()  # Retire only this observer's TimerHandle.
                observer.snapshot("SAME_LOOP_EXIT")

        return original_run(same_loop(), debug=debug, loop_factory=loop_factory)

    monkeypatch.setattr(asyncio, "run", observed_run)
    original_case.test_native_default_public_reads_survive_missing_execution_without_effect_authority(
        tmp_path, monkeypatch, "fresh_missing"
    )
