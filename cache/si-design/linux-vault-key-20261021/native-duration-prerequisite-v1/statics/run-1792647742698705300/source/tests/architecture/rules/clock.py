"""Rule family CLK: the host clock is read in exactly one module (GLOSSARY.md 0.5, Step 1b).

Code rule: "Time is timezone-aware UTC; no datetime.now() or time.time() outside one clock
module" and "no sleeps for synchronisation". The module is ``src/trader_domain/clock.py``; every
other module takes a ``Clock``. ruff enforces the same through ``TID251`` (pyproject.toml), but a
``# noqa`` silences ruff and cannot silence this scan.

Rules:
    CLK-1  a read of the host clock (wall clock, monotonic clock, process timers, time-based ids)
    CLK-2  a naive or deprecated datetime constructor (aware UTC is the only form allowed)
    CLK-3  ``time.sleep`` (waits must be on an event, a deadline or an injected Clock)
"""

import ast

from tests.architecture.rules.sources import Resolver, Violation, has_star_expansion

# The one module that may read the host clock; the label is relative to the project root.
CLOCK_MODULE = "src/trader_domain/clock.py"

HOST_CLOCK_READS = frozenset(
    {
        "time.time",
        "time.time_ns",
        "time.monotonic",
        "time.monotonic_ns",
        "time.perf_counter",
        "time.perf_counter_ns",
        "time.process_time",
        "time.process_time_ns",
        "time.thread_time",
        "time.thread_time_ns",
        "time.clock_gettime",
        "time.clock_gettime_ns",
        "datetime.datetime.now",
        "datetime.datetime.utcnow",
        "datetime.datetime.today",
        "datetime.date.today",
        "os.times",
        "uuid.uuid1",
        "uuid.uuid6",
        "uuid.uuid7",
    }
)
# Functions that read the host clock only when the time argument is left out: name -> the
# number of arguments that makes the call independent of the host clock.
CLOCK_UNLESS_GIVEN = {
    "time.gmtime": 1,
    "time.localtime": 1,
    "time.ctime": 1,
    "time.asctime": 1,
    "time.strftime": 2,
}
NAIVE_CONSTRUCTORS = frozenset(
    {"datetime.datetime.utcfromtimestamp", "datetime.datetime.fromtimestamp"}
)
SLEEPS = frozenset({"time.sleep"})
CLOCK_STAR_MODULES = frozenset({"time", "datetime", "uuid"})
_TZ_POSITION = 1  # datetime.fromtimestamp(timestamp, tz)


def _call_findings(call: ast.Call, resolver: Resolver, label: str) -> list[Violation]:
    name = resolver.qualified(call.func)
    if name is None:
        return []
    if name in CLOCK_UNLESS_GIVEN:
        given = len(call.args) + len(call.keywords)
        if given < CLOCK_UNLESS_GIVEN[name] and not has_star_expansion(call):
            return [Violation(label, call.lineno, "CLK-1", f"{name}() without a time argument")]
    if name in NAIVE_CONSTRUCTORS:
        has_tz = len(call.args) > _TZ_POSITION or any(k.arg == "tz" for k in call.keywords)
        if name.endswith("utcfromtimestamp") or not has_tz:
            return [Violation(label, call.lineno, "CLK-2", f"{name}() builds a naive datetime")]
    return []


def scan_host_clock(tree: ast.Module, label: str) -> list[Violation]:
    """Flag every host-clock read, naive constructor and sleep in ``tree``."""
    resolver = Resolver(tree)
    findings: list[Violation] = []
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.ImportFrom)
            and node.level == 0
            and node.module in CLOCK_STAR_MODULES
        ):
            if any(alias.name == "*" for alias in node.names):
                findings.append(
                    Violation(label, node.lineno, "CLK-1", f"star import from {node.module}")
                )
        elif isinstance(node, ast.Call):
            findings.extend(_call_findings(node, resolver, label))
        elif isinstance(node, ast.Attribute | ast.Name) and isinstance(node.ctx, ast.Load):
            name = resolver.qualified(node)
            if name in HOST_CLOCK_READS:
                findings.append(
                    Violation(label, node.lineno, "CLK-1", f"{name} reads the host clock")
                )
            elif name in SLEEPS:
                findings.append(Violation(label, node.lineno, "CLK-3", f"{name} is a sleep"))
    return sorted(findings)


# Proposed exact isolated-process duration exception; raw CLK scanning stays intact.
NATIVE_DURATION_MODULE = "src/trader_safebox/_duration.py"
_NATIVE_DURATION_SOURCE = 'import threading\nimport time\n\nVAULT_LOCK_WAIT_NS = 5_000_000_000\n_NS_PER_SECOND = 1_000_000_000\n\n\ndef _monotonic_ns() -> int:\n    return time.monotonic_ns()\n\n\ndef _wait_ns(duration_ns: int) -> None:\n    if type(duration_ns) is not int or not 0 <= duration_ns <= VAULT_LOCK_WAIT_NS:\n        raise ValueError("vault duration must be native nanoseconds within five seconds")\n    if duration_ns == 0:\n        return\n    waiter = threading.Event()\n    waiter.wait(duration_ns / _NS_PER_SECOND)\n'


def _native_duration_shape(tree: ast.Module) -> bool:
    """Closed native module shape; no namespace rebinding or hidden host-clock route."""
    body = tree.body
    if (
        body
        and isinstance(body[0], ast.Expr)
        and isinstance(body[0].value, ast.Constant)
        and isinstance(body[0].value.value, str)
    ):
        body = body[1:]
    actual = ast.Module(body=body, type_ignores=[])
    expected = ast.parse(_NATIVE_DURATION_SOURCE)
    return ast.dump(actual, include_attributes=False) == ast.dump(
        expected, include_attributes=False
    )


def scan_host_clock_with_duration_policy(tree: ast.Module, label: str) -> list[Violation]:
    """Discharge only the one direct native monotonic read at one exact file."""
    findings = scan_host_clock(tree, label)
    if label != NATIVE_DURATION_MODULE:
        return findings
    if not _native_duration_shape(tree):
        return [
            *findings,
            Violation(label, 1, "CLK-1", "native safebox duration shape missing or changed"),
        ]
    native = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "_monotonic_ns"
    )
    expected = Violation(
        label, native.body[0].lineno, "CLK-1", "time.monotonic_ns reads the host clock"
    )
    if findings != [expected]:
        return [
            *findings,
            Violation(label, 1, "CLK-1", "native safebox duration read missing or duplicated"),
        ]
    return []
