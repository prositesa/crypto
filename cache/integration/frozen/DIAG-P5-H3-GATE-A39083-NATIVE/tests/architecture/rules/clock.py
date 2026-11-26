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
