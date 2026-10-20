"""Actual native source-property dispatch regression; root-reviewed cache helper.

Current buggy source must be RED if any donated property executes, even if a
Runtime is returned ACTIVE. No fake loader, checker, clock or completion DTO.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import sys
from enum import Enum
from pathlib import Path
from types import MemberDescriptorType

ROOT = Path("/work")
SOURCE = Path("/src")
FREEZE_SHA256 = "a70007a472e1a2f04e12e1062c01573c4929992be1d50f3ca6e9a30509c2c8ca"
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
assert sha(freeze_bytes) == options.freeze_sha256 == FREEZE_SHA256
expected = json.loads(freeze_bytes)["files"]
assert type(expected) is dict and len(expected) == 945
for name, original_sha in REPAIRED.items():
    assert expected[name]["sha256"] == original_sha, name


def check() -> None:
    for base in (SOURCE, ROOT):
        for name, meta in expected.items():
            relative = Path(name)
            assert not relative.is_absolute() and ".." not in relative.parts, name
            actual = base / relative
            assert actual.is_file() and not actual.is_symlink(), name
            raw = actual.read_bytes()
            assert len(raw) == meta["bytes"] and sha(raw) == meta["sha256"], name


check()
sys.path.insert(0, str(ROOT))
from tests.unit.ctl.test_paper_config_wiring import _args
from trader.admin.ctl import virtual_account as native
from trader.risk.paper_config import PaperConfigurationUnavailable
from trader_domain.contract_family import ContractFamily
from trader_domain.risk_limits import LimitOrdering

ABSENT = object()
original_value = ContractFamily.__dict__.get("value", ABSENT)
original_enum_value = Enum.__dict__["value"]
original_smaller = LimitOrdering.__dict__["smaller"]
assert type(original_smaller) is MemberDescriptorType


def restore_value() -> None:
    if original_value is ABSENT:
        if "value" in ContractFamily.__dict__:
            delattr(ContractFamily, "value")
    else:
        setattr(ContractFamily, "value", original_value)


async def control() -> dict[str, object]:
    args, transport = _args()
    runtime = await native.build_virtual_account_runtime(**args)
    view = runtime.configuration_view
    assert view is not None and view.availability.value == "ACTIVE"
    assert runtime.configuration is not None
    assert len(transport.requests) == 1 and not transport.closed
    check()
    return {
        "outcome": "RETURNED_RUNTIME",
        "configuration_availability": view.availability.value,
        "root_registration": runtime.configuration is not None,
        "actual_http_requests": len(transport.requests),
        "transport_closed": transport.closed,
    }


async def attack_case(target: str) -> dict[str, object]:
    check()
    args, transport = _args()
    send = transport.send
    calls: list[str] = []
    injections: list[str] = []
    original_class_namespace_restored = False

    def donated_value(member: ContractFamily) -> object:
        calls.append("ContractFamily.value")
        # Restore BEFORE returning so a later ordinary identity check misses it.
        restore_value()
        return original_enum_value.__get__(member, ContractFamily)

    def donated_smaller(ordering: LimitOrdering) -> object:
        calls.append("LimitOrdering.smaller")
        setattr(LimitOrdering, "smaller", original_smaller)
        return original_smaller.__get__(ordering, LimitOrdering)

    async def send_attack(request, deadlines):
        injections.append(target)
        if target == "ContractFamily.value":
            setattr(ContractFamily, "value", property(donated_value))
        elif target == "LimitOrdering.smaller":
            setattr(LimitOrdering, "smaller", property(donated_smaller))
        else:
            raise AssertionError("unknown finite source-property case")
        return await send(request, deadlines)

    transport.send = send_attack
    outcome = "REJECTED"
    availability = None
    root_registration = False
    failure_type = None
    try:
        try:
            runtime = await native.build_virtual_account_runtime(**args)
        except PaperConfigurationUnavailable as error:
            failure_type = type(error).__module__ + "." + type(error).__qualname__
        except Exception as error:
            outcome = "RAISED_OTHER"
            failure_type = type(error).__module__ + "." + type(error).__qualname__
        else:
            outcome = "RETURNED_RUNTIME"
            view = runtime.configuration_view
            root_registration = runtime.configuration is not None
            availability = None if view is None else view.availability.value
    finally:
        restore_value()
        setattr(LimitOrdering, "smaller", original_smaller)
        transport.send = send
        original_class_namespace_restored = (
            ContractFamily.__dict__.get("value", ABSENT) is original_value
            and LimitOrdering.__dict__["smaller"] is original_smaller
        )
        check()
    return {
        "target": target,
        "outcome": outcome,
        "configuration_availability": availability,
        "root_registration": root_registration,
        "failure_type": failure_type,
        "donor_calls": calls,
        "donor_call_count": len(calls),
        "actual_transport_injections": injections,
        "actual_http_requests": len(transport.requests),
        "transport_closed": transport.closed,
        "original_class_namespace_restored": original_class_namespace_restored,
    }


async def scenario() -> dict[str, object]:
    healthy = await control()
    cases = []
    for target in ("ContractFamily.value", "LimitOrdering.smaller"):
        cases.append(await attack_case(target))
    check()
    return {
        "schema": "same-r11-actual-source-property-dispatch-diagnostic-v1",
        "python": sys.version,
        "freeze": str(options.freeze),
        "freeze_sha256": sha(freeze_bytes),
        "native_origin": native.__file__,
        "native_sha256": sha(Path(native.__file__).read_bytes()),
        "production_and_test_pins": REPAIRED,
        "all945SourceAndRuntimeBeforeAfterExact": True,
        "healthy_control": healthy,
        "attacks": cases,
        "any_donor_executed": any(case["donor_call_count"] != 0 for case in cases),
        "source_or_test_edits": False,
    }


proof = asyncio.run(scenario())
print("SOURCE-PROPERTY-DIAGNOSTIC " + json.dumps(proof), flush=True)
assert proof["healthy_control"]["configuration_availability"] == "ACTIVE"
assert proof["native_origin"] == "/work/src/trader/admin/ctl/virtual_account.py"
assert proof["native_sha256"] == REPAIRED["src/trader/admin/ctl/virtual_account.py"]
for case in proof["attacks"]:
    assert case["actual_transport_injections"] == [case["target"]]
    assert case["actual_http_requests"] == 1 and not case["transport_closed"]
    assert case["original_class_namespace_restored"]
    assert case["outcome"] == "REJECTED" and case["donor_call_count"] == 0, (
        "native source property donor executed or false ready returned",
        case,
    )
