"""UNQUALIFIED post-unwind observations: no messages, arguments, SQL or local dumps.

No trace/profile hook, monkeypatch, producer callback, clock read or timeout change.
Current Future states are not historical callback timings or commit receipts.
"""

import json
import re
import sys
import threading
from collections.abc import Generator
from concurrent.futures import Future, ThreadPoolExecutor
from types import FunctionType, ModuleType
from typing import cast

import pytest
from _pytest.terminal import TerminalReporter

MAX_EVENTS = 8
MAX_CHAIN = 6
MAX_TRACE = 64
MAX_WORKER = 32
MAX_FUTURES = 2
_EVENTS: list[dict[str, object]] = []
_LIMITS = {"events_truncated": False}
_STATES = frozenset({"PENDING", "RUNNING", "FINISHED", "CANCELLED", "CANCELLED_AND_NOTIFIED"})


def _exception_type(error: BaseException) -> str:
    cls = type(error)
    module = type.__getattribute__(cls, "__module__")
    name = type.__getattribute__(cls, "__name__")
    safe = module in {"builtins", "sqlite3", "concurrent.futures._base"} or module.startswith(
        ("trader.", "trader_domain.")
    )
    return (module + "." + name)[:120] if safe else "OTHER_EXCEPTION"


def _future_state(future: Future[object]) -> dict[str, object]:
    state: object = object.__getattribute__(future, "_state")
    return {
        "state": state if isinstance(state, str) and state in _STATES else "UNAVAILABLE",
        "running": Future.running(future),
        "done": Future.done(future),
    }


def _worker_names(writer: object, owner_type: type[object]) -> dict[str, object]:
    """Use the original native Thread object, not a possibly reused thread-id alone."""
    owner: object = object.__getattribute__(writer, "_owner")
    executor: object = object.__getattribute__(writer, "_executor")
    if type(owner) is not int or type(executor) is not ThreadPoolExecutor:
        return {"status": "UNAVAILABLE", "function_names": []}
    threads: object = object.__getattribute__(executor, "_threads")
    if type(threads) is not set or len(threads) != 1:
        return {"status": "OWNER_THREAD_UNAVAILABLE", "function_names": []}
    thread: object = next(iter(threads))
    if type(thread) is not threading.Thread or thread.ident != owner or not thread.is_alive():
        return {"status": "OWNER_THREAD_RETIRED_OR_UNAVAILABLE", "function_names": []}
    work = getattr(owner_type, "_work", None)
    if type(work) is not FunctionType:
        return {"status": "WORK_CODE_UNAVAILABLE", "function_names": []}
    current = sys._current_frames().get(owner)  # noqa: SLF001 - governed read-only native worker snapshot
    names: list[str] = []
    work_present = False
    while current is not None and len(names) < MAX_WORKER:
        name = current.f_code.co_name
        names.append(
            name if re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]{0,79}|<lambda>", name) else "OTHER"
        )
        work_present |= current.f_code is work.__code__
        current = current.f_back
    truncated = current is not None
    if not thread.is_alive():
        return {"status": "CORRELATION_LOST", "function_names": []}
    return {
        "status": "TRUNCATED_UNKNOWN" if truncated else "POST_UNWIND_NONATOMIC_SNAPSHOT",
        "function_names": names,
        "writer_work_code_present": work_present,
    }


def _observe(error: BaseException) -> dict[str, object]:
    module = sys.modules.get("trader.store.writer_thread")
    owner_type = getattr(module, "WriterThread", None) if type(module) is ModuleType else None
    call = getattr(owner_type, "call", None) if type(owner_type) is type else None
    call_code = call.__code__ if type(call) is FunctionType else None
    chain: list[dict[str, object]] = []
    futures: list[dict[str, object]] = []
    seen_errors: set[int] = set()
    seen_futures: set[int] = set()
    candidate: BaseException | None = error
    truncated = False
    for _ in range(MAX_CHAIN):
        if candidate is None:
            break
        if id(candidate) in seen_errors:
            truncated = True
            break
        seen_errors.add(id(candidate))
        chain.append(
            {
                "type": _exception_type(candidate),
                "suppressed": bool(
                    BaseException.__getattribute__(candidate, "__suppress_context__")
                ),
            }
        )
        trace = BaseException.__getattribute__(candidate, "__traceback__")
        for _ in range(MAX_TRACE):
            if trace is None:
                break
            frame = trace.tb_frame
            if call_code is not None and frame.f_code is call_code:
                # Read ONLY the two required object references, never enumerate/dump locals.
                writer: object = frame.f_locals.get("self")
                native: object = frame.f_locals.get("future")
                if (
                    type(writer) is owner_type
                    and type(native) is Future
                    and id(native) not in seen_futures
                ):
                    seen_futures.add(id(native))
                    if len(futures) < MAX_FUTURES:
                        future = cast("Future[object]", native)
                        futures.append(
                            {
                                "before": _future_state(future),
                                "worker": _worker_names(writer, owner_type),
                                "after": _future_state(future),
                            }
                        )
                    else:
                        truncated = True
            trace = trace.tb_next
        if trace is not None:
            truncated = True
        cause = BaseException.__getattribute__(candidate, "__cause__")
        context = BaseException.__getattribute__(candidate, "__context__")
        candidate = cause if isinstance(cause, BaseException) else context
    if candidate is not None and id(candidate) not in seen_errors:
        truncated = True
    return {
        "exception_types": chain,
        "writer_future_snapshots": futures,
        "capture_status": "TRUNCATED_UNKNOWN" if truncated else "POST_UNWIND_ONLY",
    }


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_makereport(
    item: pytest.Item,
    call: pytest.CallInfo[object],
) -> Generator[None]:
    yield
    del item
    if call.excinfo is None:
        return
    if len(_EVENTS) >= MAX_EVENTS:
        _LIMITS["events_truncated"] = True
        return
    try:
        _EVENTS.append(_observe(call.excinfo.value))
    except Exception:  # noqa: BLE001 - diagnostic unavailable, never swallow the test exception
        _EVENTS.append({"capture_status": "DIAGNOSTIC_CAPTURE_UNAVAILABLE"})


def pytest_terminal_summary(terminalreporter: TerminalReporter) -> None:
    terminalreporter.write_line(
        "UNQUALIFIED-NATIVE-FIXTURE "
        + json.dumps(
            {
                "status": "POST_UNWIND_NONATOMIC_DIAGNOSTIC_ONLY",
                "events": _EVENTS,
                "limits": _LIMITS,
            },
            sort_keys=True,
        )
    )
