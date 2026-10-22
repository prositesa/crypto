"""Cache-only explicit duration-policy candidate; no product imports or test runs."""
import ast
import hashlib
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
assert ROOT.name=="CRYPTO"
sha=lambda raw:hashlib.sha256(raw).hexdigest()
grant=HERE/"native-duration-cache-candidate-root-grant-v1.json"
design=HERE/"native-duration-composition-prerequisite-design-r11-v1.json"
assert sha(grant.read_bytes())=="33c50d97d23f7f3d326dc5a3f3c0c1a0798b03cb9cc32736ec6ae66401b9f405"
assert sha(design.read_bytes())=="4fbcd44381a2b9038d4dec286c184d69941457dcc7c85ea4bb78838d19e07b9c"
scope=json.loads(grant.read_bytes())
prior=json.loads(design.read_bytes())
out=HERE/"native-duration-prerequisite-v1"
assert not out.exists()
out.mkdir()
paths=scope["exact_new2"]+scope["exact_existing4"]
assert all(not (ROOT/p).exists() for p in scope["exact_new2"])
preimages={p:(ROOT/p).read_bytes() for p in scope["exact_existing4"]}
assert all(sha(raw)==prior["source_pins"][p] for p,raw in preimages.items())
native='''import threading
import time

VAULT_LOCK_WAIT_NS = 5_000_000_000
_NS_PER_SECOND = 1_000_000_000


def _monotonic_ns() -> int:
    return time.monotonic_ns()


def _wait_ns(duration_ns: int) -> None:
    if type(duration_ns) is not int or not 0 <= duration_ns <= VAULT_LOCK_WAIT_NS:
        raise ValueError("vault duration must be native nanoseconds within five seconds")
    if duration_ns == 0:
        return
    waiter = threading.Event()
    waiter.wait(duration_ns / _NS_PER_SECOND)
'''
module='''"""Private operational duration prerequisite for the original vault flock budget.

Original Linuxdesign section6 requires five seconds of acquisition contention.
This cache proposal requires an explicit narrow CLK implementation-policy change.
It is not UTC, guard/signing/time-provenance authority or a transaction deadline.
No owner/cadence, lock, I/O, retry, service timer or public Clock is implemented.
Native Event timeout requests may return late; the future owner must recheck its
one original deadline after every return. No physical response bound is claimed.
"""

'''+native
clock=preimages["tests/architecture/rules/clock.py"].decode("utf-8")
clock_append='''

# Proposed exact isolated-process duration exception; raw CLK scanning stays intact.
NATIVE_DURATION_MODULE = "src/trader_safebox/_duration.py"
_NATIVE_DURATION_SOURCE = '''+repr(native)+'''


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
'''
clock+=clock_append
trip=preimages["tests/architecture/test_tripwires.py"].decode("utf-8")
old_import="from tests.architecture.rules.clock import CLOCK_MODULE, scan_host_clock"
new_import='''from tests.architecture.rules.clock import (
    CLOCK_MODULE,
    NATIVE_DURATION_MODULE,
    scan_host_clock,
    scan_host_clock_with_duration_policy,
)'''
assert trip.count(old_import)==1
trip=trip.replace(old_import,new_import,1)
old_scan="findings = scan_files(scan_host_clock, ALL_CODE, exempt=frozenset({CLOCK_MODULE}))"
new_scan="findings = scan_files(scan_host_clock_with_duration_policy, ALL_CODE, exempt=frozenset({CLOCK_MODULE}))"
assert trip.count(old_scan)==1
trip=trip.replace(old_scan,new_scan,1)
trip+='''


def test_the_native_safebox_duration_exception_is_present_and_nonvacuous() -> None:
    """No missing module or broad path exemption can hide this one declared read."""
    path = PROJECT_ROOT / NATIVE_DURATION_MODULE
    assert path in ALL_CODE
    source = path.read_bytes()
    tree = parse_source(source, NATIVE_DURATION_MODULE)
    findings = scan_host_clock(tree, NATIVE_DURATION_MODULE)
    assert len(findings) == 1
    assert findings[0].rule == "CLK-1"
    assert findings[0].detail == "time.monotonic_ns reads the host clock"
    assert scan_host_clock_with_duration_policy(tree, NATIVE_DURATION_MODULE) == []
    assert scan_host_clock_with_duration_policy(tree, "src/trader_safebox/other.py")
'''
boundary=preimages["tests/unit/boundary/test_clock_rule.py"].decode("utf-8")
old_import="from tests.architecture.rules.clock import scan_host_clock"
new_import='''from tests.architecture.rules.clock import (
    NATIVE_DURATION_MODULE,
    scan_host_clock,
    scan_host_clock_with_duration_policy,
)'''
assert boundary.count(old_import)==1
boundary=boundary.replace(old_import,new_import,1)
anchor="from tests.architecture.rules.sources import rules_of, scan_text"
assert boundary.count(anchor)==1
boundary=boundary.replace(anchor,anchor+"\nfrom tests.conftest import PROJECT_ROOT",1)
boundary+='''


def _native_duration_source() -> str:
    return (PROJECT_ROOT / NATIVE_DURATION_MODULE).read_bytes().decode("utf-8")


def test_the_duration_policy_discharges_only_the_actual_native_file() -> None:
    source = _native_duration_source()
    assert rules_of(scan_text(scan_host_clock, source, NATIVE_DURATION_MODULE)) == {"CLK-1"}
    assert scan_text(scan_host_clock_with_duration_policy, source, NATIVE_DURATION_MODULE) == []
    for label in ("src/trader_safebox/other.py", "src/trader_safebox/_duration.py/extra"):
        assert rules_of(scan_text(scan_host_clock_with_duration_policy, source, label)) == {"CLK-1"}


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("def _monotonic_ns()", "def _renamed()"),
        ("return time.monotonic_ns()", "return time.monotonic_ns() + time.monotonic_ns()"),
        ("import time", "import time as timer"),
        ("import time", "from time import monotonic_ns"),
        ("import time", "from time import *"),
        ("def _monotonic_ns()", "def _monotonic_ns(value: int)"),
        ("def _monotonic_ns()", "@staticmethod\\ndef _monotonic_ns()"),
        ("return time.monotonic_ns()", "return time.monotonic_ns(value=1)"),
        ("return time.monotonic_ns()", "return time.monotonic_ns"),
        ("5_000_000_000", "6_000_000_000"),
        ("waiter.wait(duration_ns / _NS_PER_SECOND)", "waiter.wait()"),
    ],
)
def test_native_shape_changes_cannot_spend_the_duration_exception(old: str, new: str) -> None:
    source = _native_duration_source()
    assert source.count(old) == 1
    altered = source.replace(old, new, 1)
    assert rules_of(scan_text(scan_host_clock_with_duration_policy, altered, NATIVE_DURATION_MODULE)) == {"CLK-1"}


@pytest.mark.parametrize(
    "extra",
    [
        "\\ndef another():\\n    return time.monotonic_ns()\\n",
        "\\nread = time.monotonic_ns\\n",
        "\\ndef another(value=time.monotonic_ns()):\\n    return value\\n",
        "\\nfactory = time.monotonic_ns\\n",
        "\\ntime.monotonic_ns = lambda: 0\\n",
        "\\nimport datetime\\nx = datetime.datetime.now(datetime.UTC)\\n",
        "\\ntime.sleep(0)\\n",
        "\\nx = time.perf_counter()\\n",
        "\\nx = time.process_time_ns()\\n",
        "\\nimport os\\nx = os.times()\\n",
        "\\nimport uuid\\nx = uuid.uuid7()\\n",
        "\\nx = time.clock_gettime_ns(time.CLOCK_MONOTONIC)\\n",
        "\\ndef hidden():\\n    import time as timer\\n    return timer.monotonic_ns()\\n",
    ],
)
def test_other_clock_routes_still_fail_inside_the_exact_duration_path(extra: str) -> None:
    source = _native_duration_source() + extra
    assert scan_text(scan_host_clock_with_duration_policy, source, NATIVE_DURATION_MODULE)


def test_missing_native_reader_is_a_stale_allowance_failure() -> None:
    assert rules_of(scan_text(scan_host_clock_with_duration_policy, "", NATIVE_DURATION_MODULE)) == {"CLK-1"}
'''
duration_tests='''"""Operational duration only; recording Event controls do not wait five seconds."""

from typing import Any

import pytest

from trader_safebox import _duration


@pytest.mark.parametrize(
    ("duration", "seconds"),
    [(1, 0.000000001), (125_000_000, 0.125), (5_000_000_000, 5.0)],
)
def test_one_local_event_receives_the_exact_bounded_timeout(
    duration: int, seconds: float, monkeypatch: pytest.MonkeyPatch
) -> None:
    created: list[object] = []
    waits: list[float | None] = []

    class Event:
        def wait(self, timeout: float | None = None) -> bool:
            waits.append(timeout)
            return False

    def construct() -> Event:
        result = Event()
        created.append(result)
        return result

    monkeypatch.setattr(_duration.threading, "Event", construct)
    assert _duration._wait_ns(duration) is None
    assert len(created) == 1
    assert waits == [seconds]
    assert _duration.VAULT_LOCK_WAIT_NS == 5_000_000_000


def test_zero_returns_without_constructing_an_event(monkeypatch: pytest.MonkeyPatch) -> None:
    called: list[bool] = []

    def construct() -> None:
        called.append(True)
        raise AssertionError("zero duration constructed an Event")

    monkeypatch.setattr(_duration.threading, "Event", construct)
    assert _duration._wait_ns(0) is None
    assert called == []


@pytest.mark.parametrize("value", [-1, 5_000_000_001, True, False, 1.0, "1", None])
def test_invalid_duration_refuses_before_event_construction(
    value: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    called: list[bool] = []

    def construct() -> None:
        called.append(True)
        raise AssertionError("invalid duration constructed an Event")

    monkeypatch.setattr(_duration.threading, "Event", construct)
    with pytest.raises(ValueError, match="^vault duration must be native nanoseconds within five seconds$"):
        _duration._wait_ns(value)
    assert called == []


def test_foreign_integer_protocols_are_not_called(monkeypatch: pytest.MonkeyPatch) -> None:
    called: list[str] = []

    class Donor(int):
        def __le__(self, other: object) -> bool:
            called.append("compare")
            raise AssertionError

        def __truediv__(self, other: object) -> float:
            called.append("divide")
            raise AssertionError

    def construct() -> None:
        called.append("event")
        raise AssertionError

    monkeypatch.setattr(_duration.threading, "Event", construct)
    with pytest.raises(ValueError, match="^vault duration must be native nanoseconds within five seconds$"):
        _duration._wait_ns(Donor(1))
    assert called == []


@pytest.mark.parametrize("original", [OSError("wait-fault"), KeyboardInterrupt("wait-control"), SystemExit("wait-exit")])
def test_native_wait_does_not_replace_an_original_failure(
    original: BaseException, monkeypatch: pytest.MonkeyPatch
) -> None:
    called: list[float | None] = []

    class Event:
        def wait(self, timeout: float | None = None) -> bool:
            called.append(timeout)
            raise original

    monkeypatch.setattr(_duration.threading, "Event", Event)
    with pytest.raises(type(original)) as caught:
        _duration._wait_ns(125_000_000)
    assert caught.value is original
    assert called == [0.125]


def test_native_duration_read_is_nondecreasing_without_a_wall_clock() -> None:
    first = _duration._monotonic_ns()
    second = _duration._monotonic_ns()
    assert type(first) is type(second) is int
    assert second >= first
'''
config=preimages["pyproject.toml"].decode("utf-8")
anchor='"src/trader_domain/clock.py" = ["TID251"]\n'
assert config.count(anchor)==1
config=config.replace(anchor,anchor+'# Proposed isolated native duration only; mandatory exact AST policy in rules/clock.py.\n"src/trader_safebox/_duration.py" = ["TID251"]\n',1)
values={"src/trader_safebox/_duration.py":module,"tests/safebox/test_duration.py":duration_tests,
    "tests/architecture/rules/clock.py":clock,"tests/architecture/test_tripwires.py":trip,
    "tests/unit/boundary/test_clock_rule.py":boundary,"pyproject.toml":config}
for p,source in values.items():
    if p.endswith(".py"):ast.parse(source,filename=p)
    dest=out/"candidate"/p;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(source.encode("utf-8"))
for p,raw in preimages.items():
    dest=out/"preimages"/p;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(raw)
pins={p:sha((out/"candidate"/p).read_bytes()) for p in paths}
(out/"candidate-pins.json").write_bytes((json.dumps(pins,indent=2)+"\n").encode())
(out/"preimage-pins.json").write_bytes((json.dumps({p:sha(raw) for p,raw in preimages.items()},indent=2)+"\n").encode())
print(json.dumps({"directory":str(out),"candidate6_pins":pins,"runtime_product_imports_or_collection":0}))
