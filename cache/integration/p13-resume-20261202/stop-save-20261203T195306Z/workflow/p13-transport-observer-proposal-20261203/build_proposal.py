"""Build guarded afterimages only; never apply the proposal to the author tree."""

import ast
import difflib
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent
EXPECTED = Path("C:/Users/NSDAA/.codex/worktrees/e4de/CRYPTO/.cache/integration/p13-transport-observer-proposal-20261203").resolve()
AUTHOR = Path("C:/Users/NSDAA/.codex/worktrees/e4de/CRYPTO/.cache/integration/p13-resume-20261202")
BASE = "dde46a2dd2cd93e32942a7f833fb29f41920cb9c"
RUFF = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe"
P = "src/trader/adapters/base/transport/protocol.py"
H = "src/trader/adapters/base/transport/httpx2_transport.py"
S = "src/trader/adapters/paper/transport_spy.py"
T = "tests/contract/transport/test_attempt_observation.py"
assert ROOT == EXPECTED
assert json.loads((ROOT / "OWNER.json").read_text())['owner'] == "/root/p13_runtime"


def git(*args):
    return subprocess.check_output(["git", "-C", str(AUTHOR), *args])


def edit(source, before, after):
    if source.count(before) != 1:
        raise ValueError(f"named hunk anchor count: {before[:90]!r}")
    return source.replace(before, after, 1)


def method(source, class_name, name, transform):
    tree = ast.parse(source)
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == class_name)
    node = next(n for n in cls.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name)
    lines = source.splitlines(keepends=True)
    start = min([node.lineno, *(d.lineno for d in node.decorator_list)]) - 1
    original = "".join(lines[start:node.end_lineno])
    replacement = transform(original)
    return "".join(lines[:start]) + replacement + "".join(lines[node.end_lineno:])


PROTOCOL = '''


class HttpAttemptObserver(Protocol):
    """Append-only metadata/lifetime observer; no request, response or permission is exposed.

    Lifecycle callbacks delimit an actual send, including its existing retirement. They are
    synchronous and bounded. None of their return values controls the original wire operation.
    """

    def attempt_started(self) -> None: ...
    def observe_attempt(self, *, method: str, path: str, policy_allowed: bool | None) -> None: ...
    def attempt_finished(self) -> None: ...


@dataclass(frozen=True, slots=True)
class HttpObservationError:
    """Narrow diagnostic DATA: no exception object, args, context or traceback."""

    exception_type: str
    event: str


class HttpAttemptObservation:
    """One installed metadata observation, with a retained visible observer failure."""

    def __init__(self, observer: HttpAttemptObserver) -> None:
        self._observer = observer
        self._error: HttpObservationError | None = None
        self._closed = False

    @property
    def error(self) -> HttpObservationError | None:
        return self._error

    @property
    def closed(self) -> bool:
        return self._closed

    def close(self) -> None:
        """Retire only this observation; never close the physical transport."""
        self._closed = True

    def mark_incomplete_start(self) -> None:
        """Retain the missing metadata of sends already active at installation."""
        if self._error is None:
            self._error = HttpObservationError(
                "IncompleteTraceError", "ATTACHED_DURING_ACTIVE_ATTEMPT"
            )

    def _call(self, event: str, call: Callable[[], None]) -> None:
        try:
            call()
        except Exception as error:  # noqa: BLE001 -- DATA failure cannot replace a wire outcome.
            if self._error is None:
                self._error = HttpObservationError(type(error).__name__, event)

    @contextmanager
    def attempt(self, method: str, path: str) -> Iterator["_AttemptPolicy"]:
        self._call("ATTEMPT_STARTED", self._observer.attempt_started)
        policy = _AttemptPolicy(self, method, path)
        try:
            yield policy
        finally:
            if not policy.recorded:
                policy.policy(allowed=None)
            self._call("ATTEMPT_FINISHED", self._observer.attempt_finished)


class _AttemptPolicy:
    def __init__(self, owner: HttpAttemptObservation, method: str, path: str) -> None:
        self._owner, self._method, self._path = owner, method, path
        self.recorded = False

    def policy(self, *, allowed: bool | None) -> None:
        self.recorded = True
        self._owner._call(  # noqa: SLF001 -- Same-module metadata delivery, no wire authority.
            "POLICY_VERDICT",
            lambda: self._owner._observer.observe_attempt(  # noqa: SLF001
                method=self._method, path=self._path, policy_allowed=allowed
            )
        )
'''

HOOK = '''    def observe_attempts(self, observer: HttpAttemptObserver) -> HttpAttemptObservation:
        """Install metadata observation on this SAME resource, without changing its ownership.

        The source supplies per-operation attribution; this transport holds no mutable role.
        """
        current = getattr(self, "_attempt_observation", None)
        if current is not None and not current.closed:
            raise RuntimeError("an HTTP attempt observation is already active")
        observation = HttpAttemptObservation(observer)
        if self._in_flight > 0:
            observation.mark_incomplete_start()
        self._attempt_observation = observation
        return observation

    @contextmanager
    def _observed_attempt(self, method: str, path: str) -> Iterator[_AttemptPolicy | None]:
        observation = getattr(self, "_attempt_observation", None)
        if observation is None or observation.closed:
            yield None
        else:
            with observation.attempt(method, path) as policy:
                yield policy

'''


def observed_send(original):
    lines = original.splitlines(keepends=True)
    tree = ast.parse("".join(line[4:] if line.startswith("    ") else line for line in lines))
    function = tree.body[0]
    body_start = function.body[1].lineno - 1
    head, body = "".join(lines[:body_start]), "".join(lines[body_start:])
    keep = ", keep_alive=True" if "keep_alive=True" in body else ""
    before = f"        prepared = prepare_request(request, self._settings{keep})\n"
    replacement = f'''        try:
            prepared = prepare_request(request, self._settings{keep})
        except RequestRefusedError:
            if attempt is not None:
                attempt.policy(allowed=False)
            raise
        if attempt is not None:
            attempt.policy(allowed=True)
'''
    body = edit(body, before, replacement)
    return head + '        with self._observed_attempt(request.method.value, request.path) as attempt:\n' + "".join("    " + line if line.strip() else line for line in body.splitlines(keepends=True))


NATIVE = '''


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
        self._scope: ContextVar[_NativeScope | None] = ContextVar("native_http_observation", default=None)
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
        self, origin: RequestOrigin, *, clock: "Clock", deadline_ns: int,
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

    def __init__(self, session: NativeSpySession, origin: RequestOrigin, clock: "Clock",
                 deadline_ns: int, operation: Callable[[int], Awaitable[T]]) -> None:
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
        recording_error = None if diagnostic is None else IncompleteTraceError(
            "native observation incomplete: " + diagnostic.exception_type + "/" + diagnostic.event
        )
        if self.error is not None and recording_error is not None:
            self.error = BaseExceptionGroup("original operation and native observation", [self.error, recording_error])
            raise self.error
        if self.error is not None:
            raise self.error
        if recording_error is not None:
            self.error = recording_error
            raise self.error
        return cast("T", self.result)
'''


def build():
    previous = ROOT / "manifest.json"
    if previous.exists():
        for item in json.loads(previous.read_text(encoding="utf-8"))["files"]:
            target = ROOT / "afterimages" / item["path"]
            assert hashlib.sha256(target.read_bytes()).hexdigest() == item["after_sha256"], "foreign afterimage change"
    before = {name: git("show", f"{BASE}:{name}").decode("utf-8") for name in (P, H, S)}
    assert git("rev-parse", f"{BASE}:{P}").decode().strip() == "9bee875d18f067c4e90144ebeb4394a186c85790"
    assert git("rev-parse", f"{BASE}:{H}").decode().strip() == "13487c2c64c1d7c8b2e1305e510bb5f5bdfecb8f"
    after = dict(before)
    after[P] = edit(after[P], "from typing import Protocol, runtime_checkable\n", "from collections.abc import Callable, Iterator\nfrom contextlib import contextmanager\nfrom dataclasses import dataclass\nfrom typing import Protocol, runtime_checkable\n") + PROTOCOL
    after[H] = edit(after[H], "from collections.abc import Awaitable, Callable, Mapping\n", "from collections.abc import Awaitable, Callable, Iterator, Mapping\n")
    after[H] = edit(after[H], "from contextlib import suppress\n", "from contextlib import contextmanager, suppress\n")
    after[H] = edit(after[H], "from trader.adapters.base.transport.protocol import HttpSession\n", "from trader.adapters.base.transport.protocol import HttpAttemptObservation, HttpAttemptObserver, HttpSession, _AttemptPolicy\n")
    after[H] = method(after[H], "Httpx2Transport", "send", observed_send)
    after[H] = method(after[H], "Httpx2Transport", "send_in_session", observed_send)
    after[H] = edit(after[H], "    def open_session(self, origin: str) -> HttpSession:\n", HOOK + "    def open_session(self, origin: str) -> HttpSession:\n")
    after[S] = edit(after[S], "from collections.abc import Awaitable, Callable, Iterable\n", "from collections.abc import Awaitable, Callable, Iterable\nfrom contextvars import ContextVar\n")
    after[S] = edit(after[S], "from typing import TYPE_CHECKING\n", "from typing import TYPE_CHECKING, Protocol, cast\n")
    after[S] = edit(after[S], "from trader.adapters.base.transport.wire import session_origin\n", "from trader.adapters.base.transport.protocol import HttpAttemptObservation, HttpAttemptObserver, HttpObservationError\nfrom trader.adapters.base.transport.wire import session_origin\n")
    after[S] = edit(after[S], "    def record(self, origin: RequestOrigin, request: HttpRequest, *, allowed: bool) -> None:\n", "    def observe_native(self, transport: \"ObservedHttpTransport\") -> \"NativeSpySession\":\n        return NativeSpySession(self, transport)\n\n    def record(self, origin: RequestOrigin, request: HttpRequest, *, allowed: bool) -> None:\n")
    def metadata(original):
        original = edit(original, '        if len(self._requests) >= self._max_requests:\n', '        self._record_metadata(origin, request.method.value, request.path, allowed=allowed)\n\n    def _record_metadata(\n        self, origin: RequestOrigin, method: str, path: str, *, allowed: bool | None\n    ) -> bool:\n        if len(self._requests) >= self._max_requests:\n')
        original = original.replace('            return\n', '            return False\n')
        original = edit(original, 'SpyRequest(origin, request.method.value, request.path, policy_allowed=allowed)', 'SpyRequest(origin, method, path, policy_allowed=allowed)')
        return original + '        return True\n'
    after[S] = method(after[S], "TransportSpy", "record", metadata) + NATIVE
    after[T] = (ROOT / "test_input.py").read_text(encoding="utf-8")
    records, patches = [], []
    for name, content in after.items():
        compile(content, name, "exec")
        fixed = subprocess.run([RUFF, "check", "--fix", "--no-cache", "--stdin-filename", name, "-"], cwd=AUTHOR, input=content, text=True, encoding="utf-8", capture_output=True)
        if fixed.returncode not in (0, 1):
            raise RuntimeError(fixed.stderr)
        formatted = subprocess.run([RUFF, "format", "--no-cache", "--stdin-filename", name, "-"], cwd=AUTHOR, input=fixed.stdout, text=True, encoding="utf-8", capture_output=True, check=True).stdout
        compile(formatted, name, "exec")
        target = ROOT / "afterimages" / name
        assert target.resolve().is_relative_to(ROOT)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(formatted.encode("utf-8"))
        old = before.get(name, "")
        patches.extend(difflib.unified_diff(old.splitlines(keepends=True), formatted.splitlines(keepends=True), fromfile="a/" + name if name in before else "/dev/null", tofile="b/" + name))
        records.append({"path": name, "before_sha256": hashlib.sha256(old.encode()).hexdigest() if name in before else None, "before_git_blob": git("rev-parse", f"{BASE}:{name}").decode().strip() if name in before else None, "after_sha256": hashlib.sha256(formatted.encode()).hexdigest(), "after_git_blob": subprocess.check_output(["git", "hash-object", "--stdin"], input=formatted.encode()).decode().strip()})
    patch = "".join(patches).encode("utf-8")
    (ROOT / "native-observer.patch").write_bytes(patch)
    manifest = {
        "status": "PROPOSAL_UNAPPLIED", "base": BASE, "owner": "/root/p13_runtime",
        "author_mutated": False, "runtime_tests": "UNRUN",
        "patch_sha256": hashlib.sha256(patch).hexdigest(), "files": records,
        "scope": "original physical transport; task-local operation attribution; no role closes shared resource",
        "named_hunks": {
            P: ["neutral HttpAttemptObserver lifecycle/metadata port", "safe HttpObservationError DATA", "HttpAttemptObservation metadata delivery"],
            H: ["imports only", "send original body inside observation", "observe_attempts/_observed_attempt optional metadata binding", "send_in_session original body inside observation"],
            S: ["imports only", "TransportSpy.observe_native", "legacy record delegates to bounded metadata append", "NativeSpySession and task-local NativeSpyOperation"],
            T: ["new loopback causal controls; UNRUN"],
        },
        "invocation_shapes": [
            "capture = spy.observe_native(shared_original_httpx2_transport)",
            "owned = capture.operation(actual_role, clock=original_clock, deadline_ns=original_deadline, operation=actual_component_operation)",
            "result = await owned.run()  # inline actual caller context; original component owns its loan/session cleanup",
            "capture.close()  # observation only, after source operations settle; original resource owner closes physical transport",
        ],
        "diagnostic_boundary": "exception_type/event only; no raw observer exception/args/traceback/context; original wire exceptions untouched",
        "native_binding": "OPEN; needs P6 release and original source composition, never inferred from unit role tags",
        "late_attach_coverage": "An original in-flight send at installation records a sticky metadata-only incomplete-start diagnostic. Finishing that send cannot turn this observation into complete zero-HTTP evidence.",
        "source_review": "Late-attach P2 repair awaiting the same integrated reviewer; runtime UNRUN",
        "composition_limits": [
            "The transport is shared by bundle/source/parts; binding an observer does not replace or acquire ownership of that resource.",
            "Tasks created before a ContextVar role scope do not acquire that later scope. They remain unattributed; this invalidates zero evidence rather than assigning the last/global role.",
            "The actual root/session owner must install capture before relevant workers start and encompass their real operation/session/retirement lifetime, or provide its original supported attribution seam. Startup returning alone does not prove a background-worker lifetime ended.",
            "NativePaperClockBundle._invoke creates a loan task in the caller context. Its original loan/session checks and quiesce remain unchanged; observation supplies no clock, phase, mode, financial or caller authority.",
            "PAPER/SHADOW/CALIBRATION attribution needs genuine original consumers; absent consumers remain UNKNOWN. Unit operation scopes are not native source or mode evidence.",
        ],
        "minimal_owner_callsite_requirement": {
            "owner": "P6 original production/session composition",
            "path": "src/trader/sys/service/execution_bootstrap.py",
            "method": "ProductionExecutionBootstrap.runtime",
            "available_point": "After the original create_transport/self._http assignment around lines693-700, before BinanceNativeClockParts at712 and the _read_paper_public task at787",
            "required_behavior": "Install capture on the SAME http object before worker creation; establish actual source-operation scopes through the original root/session owner, retaining existing clock/budgets and native quiesce/reap. Do not invent generic-market roles or close the shared transport at a partial role boundary.",
            "applied": False,
        },
    }
    (ROOT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": "PROPOSAL_UNAPPLIED", "files": len(records), "patch_sha256": hashlib.sha256(patch).hexdigest()}))


if __name__ == "__main__":
    build()
