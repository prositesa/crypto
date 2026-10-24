"""Independent breaking fixtures for the first P5 E0 static guardrail component."""

import pytest

from tests.architecture.rules.exec_static import (
    AUTHORITY,
    DISPATCH,
    EXECUTION_ROOTS,
    LICENSE,
    VENUE_WRITES,
    is_execution_source,
    scan_exec_boundaries,
    scan_exec_controls,
)
from tests.architecture.rules.sources import (
    SRC_ROOT,
    label_of,
    parse_source,
    python_files,
    scan_text,
)

ENGINE = "src/trader/execution/engine.py"


@pytest.mark.parametrize(
    "source",
    [
        "try: work()\nexcept: recover()\n",
        "try: work()\nexcept BaseException: recover()\n",
        "from builtins import BaseException as Crash\n"
        "try: work()\nexcept (ValueError, Crash): recover()\n",
        "import builtins as b\ntry: work()\nexcept b.BaseException: recover()\n",
    ],
)
def test_a_crash_cannot_be_swallowed(source: str) -> None:
    assert any(row.rule == "EXC-1" for row in scan_text(scan_exec_controls, source, ENGINE))


@pytest.mark.parametrize(
    "source",
    [
        "import time\ntime.time()",
        "from time import sleep as pause\npause(1)",
        "import time as t\nnow = t.time\nnow()",
        "from datetime import datetime as dt\ndt.now()",
        "import random as r\nr.random()",
        "from random import choice as pick\npick([1])",
        "import uuid\nuuid.uuid4()",
        "from os import urandom as entropy\nentropy(4)",
        "import os\nread = os.urandom\nread(4)",
    ],
)
def test_execution_uses_injected_time_and_deterministic_ids(source: str) -> None:
    assert scan_text(scan_exec_controls, source, ENGINE)


@pytest.mark.parametrize(
    "source",
    [
        "from trader_domain.posture import Rung\nvalue = Rung.LIVE",
        "from trader_domain.posture import CODE_CONSTANTS as c\nvalue = c.margin_type",
        "from trader_domain.posture import CODE_CONSTANTS\nvalue = CODE_CONSTANTS.ceiling_at_start",
        "import bench.plan as p\np.order()",
        "import bench.plan",
        "from bench import intent",
        "from trader_domain.posture import Rung",
        "value = 'bench.intent'",
    ],
)
def test_void_posture_and_bench_inputs_are_refused(source: str) -> None:
    assert scan_text(scan_exec_controls, source, ENGINE)


@pytest.mark.parametrize(
    "source",
    [
        "def decide(clock):\n    return clock.now_utc_ns()",
        "try: work()\nexcept ValueError: recover()",
        "from decimal import Decimal\nvalue = Decimal('0.1')",
        "live_authorization_record = {'consent_id': 'consent'}",
        "label = 'benchmark display'",
    ],
)
def test_injected_sources_and_durable_authorization_are_allowed(source: str) -> None:
    assert scan_text(scan_exec_controls, source, ENGINE) == []


@pytest.mark.parametrize("root", EXECUTION_ROOTS)
def test_every_execution_package_is_covered(root: str) -> None:
    label = root + "module.py"
    assert is_execution_source(label)
    assert scan_text(scan_exec_controls, "try: work()\nexcept: pass", label)


@pytest.mark.parametrize(
    "label", ["src/trader_domain/exec_ids.py", "src/trader_domain/venue_ports.py"]
)
def test_l0_execution_vocabulary_is_covered(label: str) -> None:
    assert scan_text(scan_exec_controls, "import uuid", label)


def test_future_module_rules_do_not_reclassify_other_phases() -> None:
    assert not is_execution_source("src/trader_domain/risk_policy.py")
    assert not is_execution_source("src/trader/execution_extra.py")
    assert scan_text(scan_exec_controls, "import uuid", "src/trader_domain/clock.py") == []


@pytest.mark.parametrize("method", sorted(VENUE_WRITES))
def test_venue_writes_are_confined_to_dispatch(method: str) -> None:
    source = f"venue.{method}(token, request)"
    assert scan_text(scan_exec_boundaries, source, ENGINE)
    assert scan_text(scan_exec_boundaries, source, DISPATCH) == []


def test_binding_a_write_to_a_local_name_does_not_hide_the_call() -> None:
    source = "send = venue.submit_order\nlater = send\nlater(token, request)"
    assert scan_text(scan_exec_boundaries, source, ENGINE)
    assert scan_text(scan_exec_boundaries, source, DISPATCH) == []


@pytest.mark.parametrize(
    ("constructor", "owner"),
    [
        ("DispatchToken", DISPATCH),
        ("LiveLockOpen", LICENSE),
        ("LiveAuthorization", AUTHORITY),
        ("BinanceTradeFace", "src/trader/sys/service/trade_wiring.py"),
        ("BinanceReconReads", "src/trader/sys/service/trade_wiring.py"),
        ("BinanceUserStream", "src/trader/sys/service/trade_wiring.py"),
    ],
)
def test_capabilities_are_constructed_only_by_their_owner(constructor: str, owner: str) -> None:
    source = f"from example import {constructor} as Make\nMake(value)"
    assert scan_text(scan_exec_boundaries, source, ENGINE)
    assert scan_text(scan_exec_boundaries, source, owner) == []
    assert scan_text(scan_exec_boundaries, source, "src/trader/sys/service_extra/trade_wiring.py")


def test_dispatch_owner_is_an_exact_file() -> None:
    assert scan_text(scan_exec_boundaries, "DispatchToken(value)", DISPATCH + ".backup.py")


def test_current_phase5_packages_use_only_allowed_controls() -> None:
    findings = []
    for path in python_files("src"):
        label = label_of(path)
        if is_execution_source(label):
            tree = parse_source(path.read_bytes(), label)
            findings.extend(scan_exec_controls(tree, label))
            findings.extend(scan_exec_boundaries(tree, label))
    assert SRC_ROOT.is_dir()
    assert findings == [], "\n".join(row.render() for row in findings)
