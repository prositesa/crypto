"""Original owner-dispatch regression with explicit repaired freeze; cache-only helper.

Review this source before root execution. The historical diagnostic is preserved.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path("/work")
SOURCE = Path("/src")
REPAIRED = {
    "src/trader/risk/paper_config.py": "3e032f5b80d9d8744fb8f78d31b2b2a60270a2df8117160b7c274907e29684dd",
    "src/trader/admin/ctl/virtual_account.py": "e73c9158c32f878df85d04a89b5310a1dfc673600f2eca2ddef0bf70e82e79a5",
    "tests/unit/ctl/test_paper_config_wiring.py": "954ca7d47947bfd6b0127d53aba4e494f8358964b0f14f07c08980bb7d4633ea",
}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


parser = argparse.ArgumentParser()
parser.add_argument("--freeze", required=True, type=Path)
parser.add_argument("--freeze-sha256", required=True)
options = parser.parse_args()
freeze_bytes = options.freeze.read_bytes()
assert sha(freeze_bytes) == options.freeze_sha256, "unexpected repaired freeze bytes"
expected = json.loads(freeze_bytes)["files"]
assert type(expected) is dict and len(expected) == 945, "unexpected canonical source universe"
for relative, repaired_sha in REPAIRED.items():
    assert expected[relative]["sha256"] == repaired_sha, relative


def check() -> None:
    for base in (SOURCE, ROOT):
        for name, meta in expected.items():
            relative = Path(name)
            assert not relative.is_absolute() and ".." not in relative.parts, name
            actual = base / relative
            assert actual.is_file() and not actual.is_symlink(), name
            assert sha(actual.read_bytes()) == meta["sha256"], name


check()
sys.path.insert(0, str(ROOT))
from tests.unit.ctl.test_paper_config_wiring import _args
from trader.admin.ctl import virtual_account as native
from trader.risk.paper_config import (
    PaperConfigInitialStatus,
    PaperConfigurationOwner,
    PaperConfigurationUnavailable,
)

args0, transport0 = _args()
control = asyncio.run(native.build_virtual_account_runtime(**args0))
assert control.configuration_view is not None
assert control.configuration_view.availability.value == "ACTIVE"
args, transport = _args()
called = []
original = PaperConfigurationOwner._activate_initial_native
send = transport.send


def fake(owner):
    called.append(True)
    return SimpleNamespace(status=PaperConfigInitialStatus.INSTALLED)


async def attack(request, deadlines):
    PaperConfigurationOwner._activate_initial_native = fake
    return await send(request, deadlines)


transport.send = attack
outcome = "REJECTED"
availability = None
root_registration = False
try:
    try:
        runtime = asyncio.run(native.build_virtual_account_runtime(**args))
    except PaperConfigurationUnavailable:
        pass
    else:
        outcome = "RETURNED_RUNTIME"
        view = runtime.configuration_view
        root_registration = runtime.configuration is not None
        availability = None if view is None else view.availability.value
finally:
    PaperConfigurationOwner._activate_initial_native = original
    transport.send = send
    check()
proof = {
    "schema": "same-r11-owner-dispatch-repaired-explicit-freeze-v2",
    "python": sys.version,
    "freeze": str(options.freeze),
    "freeze_sha256": sha(freeze_bytes),
    "native_origin": native.__file__,
    "native_sha256": sha(Path(native.__file__).read_bytes()),
    "all945SourceAndRuntimeBeforeAfterExact": True,
    "control_availability": control.configuration_view.availability.value,
    "attack_outcome": outcome,
    "configuration_availability": availability,
    "root_registration": root_registration,
    "fake_activation_calls": len(called),
    "actual_control_http_requests": len(transport0.requests),
    "actual_attack_http_requests": len(transport.requests),
    "transport_closed": transport.closed,
    "no_source_or_test_edits": True,
}
print("OWNER-DISPATCH-DIAGNOSTIC " + json.dumps(proof), flush=True)
assert outcome == "REJECTED" and not called, "untrusted activation dispatched or false ready returned"
assert len(transport0.requests) == 1 and len(transport.requests) == 1
assert not transport.closed
