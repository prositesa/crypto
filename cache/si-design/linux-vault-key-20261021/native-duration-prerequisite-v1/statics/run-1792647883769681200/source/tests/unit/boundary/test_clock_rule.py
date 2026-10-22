"""CLK rules flag every way of reading the host clock, and accept injected-clock code."""

import pytest

from tests.architecture.rules.clock import (
    NATIVE_DURATION_MODULE,
    scan_host_clock,
    scan_host_clock_with_duration_policy,
)
from tests.architecture.rules.sources import rules_of, scan_text
from tests.conftest import PROJECT_ROOT

FACTORY = (
    "from datetime import datetime\nfrom pydantic import Field\n"
    "x = Field(default_factory=datetime.now)\n"
)

VIOLATING: list[tuple[str, str, str]] = [
    ("time.time", "import time\nx = time.time()\n", "CLK-1"),
    ("time.time_ns", "import time\nx = time.time_ns()\n", "CLK-1"),
    ("time.monotonic", "import time\nx = time.monotonic()\n", "CLK-1"),
    ("time.monotonic_ns", "import time\nx = time.monotonic_ns()\n", "CLK-1"),
    ("time.perf_counter", "import time\nx = time.perf_counter()\n", "CLK-1"),
    ("from-import", "from time import time\nx = time()\n", "CLK-1"),
    ("from-import alias", "from time import time as now\nx = now()\n", "CLK-1"),
    ("module alias", "import time as t\nx = t.time()\n", "CLK-1"),
    ("datetime.now", "from datetime import datetime\nx = datetime.now()\n", "CLK-1"),
    (
        "aware datetime.now is still a host read",
        "from datetime import UTC, datetime\nx = datetime.now(tz=UTC)\n",
        "CLK-1",
    ),
    ("module datetime.now", "import datetime\nx = datetime.datetime.now()\n", "CLK-1"),
    ("aliased utcnow", "import datetime as dt\nx = dt.datetime.utcnow()\n", "CLK-1"),
    ("date.today", "from datetime import date\nx = date.today()\n", "CLK-1"),
    ("datetime.today", "from datetime import datetime\nx = datetime.today()\n", "CLK-1"),
    ("reference without call", "import time\nclock = time.time\n", "CLK-1"),
    ("default_factory", FACTORY, "CLK-1"),
    ("function-local import", "def f():\n    import time\n    return time.time()\n", "CLK-1"),
    ("gmtime without argument", "import time\nx = time.gmtime()\n", "CLK-1"),
    ("localtime without argument", "import time\nx = time.localtime()\n", "CLK-1"),
    ("strftime without time", "import time\nx = time.strftime('%Y')\n", "CLK-1"),
    ("time-based uuid", "import uuid\nx = uuid.uuid1()\n", "CLK-1"),
    ("process times", "import os\nx = os.times()\n", "CLK-1"),
    ("star import", "from time import *\n", "CLK-1"),
    ("sleep", "import time\ntime.sleep(1)\n", "CLK-3"),
    ("aliased sleep", "from time import sleep\nsleep(0.1)\n", "CLK-3"),
    (
        "naive fromtimestamp",
        "from datetime import datetime\nx = datetime.fromtimestamp(0)\n",
        "CLK-2",
    ),
    (
        "utcfromtimestamp",
        "from datetime import datetime\nx = datetime.utcfromtimestamp(0)\n",
        "CLK-2",
    ),
]

CLEAN: list[tuple[str, str]] = [
    ("injected clock", "def stamp(clock):\n    return clock.now_utc_ns()\n"),
    (
        "aware constant",
        "from datetime import UTC, datetime\nx = datetime(2026, 1, 1, tzinfo=UTC)\n",
    ),
    ("gmtime with argument", "import time\nx = time.gmtime(0)\n"),
    ("strftime with time", "import time\nx = time.strftime('%Y', time.gmtime(0))\n"),
    ("timedelta", "from datetime import timedelta\nx = timedelta(seconds=1)\n"),
    (
        "fromtimestamp with tz",
        "from datetime import UTC, datetime\nx = datetime.fromtimestamp(0, UTC)\n",
    ),
    (
        "fromtimestamp with tz keyword",
        "from datetime import UTC, datetime\nx = datetime.fromtimestamp(0, tz=UTC)\n",
    ),
    ("a parameter called time", "def f(time):\n    return time.bit_length()\n"),
    ("string mentioning time.time", "x = 'time.time() is banned'\n"),
]


@pytest.mark.parametrize(
    ("source", "rule"), [case[1:] for case in VIOLATING], ids=[c[0] for c in VIOLATING]
)
def test_violating_snippet_is_flagged(source: str, rule: str) -> None:
    assert rules_of(scan_text(scan_host_clock, source)) == {rule}


@pytest.mark.parametrize("source", [case[1] for case in CLEAN], ids=[c[0] for c in CLEAN])
def test_clean_snippet_is_not_flagged(source: str) -> None:
    assert scan_text(scan_host_clock, source) == []


def test_a_finding_carries_the_line_and_the_label() -> None:
    findings = scan_text(scan_host_clock, "import time\n\n\nx = time.time()\n", "src/pkg/mod.py")
    assert [(f.path, f.line, f.rule) for f in findings] == [("src/pkg/mod.py", 4, "CLK-1")]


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
        ("def _monotonic_ns()", "@staticmethod\ndef _monotonic_ns()"),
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
    assert rules_of(
        scan_text(scan_host_clock_with_duration_policy, altered, NATIVE_DURATION_MODULE)
    ) == {"CLK-1"}


@pytest.mark.parametrize(
    "extra",
    [
        "\ndef another():\n    return time.monotonic_ns()\n",
        "\nread = time.monotonic_ns\n",
        "\ndef another(value=time.monotonic_ns()):\n    return value\n",
        "\nfactory = time.monotonic_ns\n",
        "\ntime.monotonic_ns = lambda: 0\n",
        "\nimport datetime\nx = datetime.datetime.now(datetime.UTC)\n",
        "\ntime.sleep(0)\n",
        "\nx = time.perf_counter()\n",
        "\nx = time.process_time_ns()\n",
        "\nimport os\nx = os.times()\n",
        "\nimport uuid\nx = uuid.uuid7()\n",
        "\nx = time.clock_gettime_ns(time.CLOCK_MONOTONIC)\n",
        "\ndef hidden():\n    import time as timer\n    return timer.monotonic_ns()\n",
    ],
)
def test_other_clock_routes_still_fail_inside_the_exact_duration_path(extra: str) -> None:
    source = _native_duration_source() + extra
    assert scan_text(scan_host_clock_with_duration_policy, source, NATIVE_DURATION_MODULE)


def test_missing_native_reader_is_a_stale_allowance_failure() -> None:
    assert rules_of(
        scan_text(scan_host_clock_with_duration_policy, "", NATIVE_DURATION_MODULE)
    ) == {"CLK-1"}
