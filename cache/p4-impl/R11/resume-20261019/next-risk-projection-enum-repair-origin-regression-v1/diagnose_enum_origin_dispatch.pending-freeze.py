"""Actual native risk-origin enum dispatch diagnostic; root-reviewed cache helper.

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

ROOT = Path("/work")
SOURCE = Path("/src")
FREEZE_SHA256 = "aca98a07c0644537e629a905437679d9d685c0b08c3a51a8d629a10daca75adf"
EXPECTED_HEAD = "586659c266d63133ecf1373b62e784654d696980"
REPAIRED = {
    "src/trader/risk/paper_config.py": "3e032f5b80d9d8744fb8f78d31b2b2a60270a2df8117160b7c274907e29684dd",
    "src/trader/admin/ctl/virtual_account.py": "cc8f40951fb079cf381cf786ee890ce532e9e924a90f7c59457900f2429d0574",
    "tests/unit/ctl/test_paper_config_wiring.py": "7dc626a37e4ac80411c97736c9ac08ef82b6c375e7bd4c5e83fea74c84acb9d4",
}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


parser = argparse.ArgumentParser()
parser.add_argument("--freeze", required=True, type=Path)
parser.add_argument("--freeze-sha256", required=True)
options = parser.parse_args()
freeze_bytes = options.freeze.read_bytes()
assert sha(freeze_bytes) == options.freeze_sha256 == FREEZE_SHA256
freeze = json.loads(freeze_bytes)
assert freeze["head"] == EXPECTED_HEAD
expected = freeze["files"]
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
from tests.unit.config.support import HUMAN, row
from trader.config.keys import EXEC_INTENT_TTL_S
from trader.config.vocab import ActorKind, KeyClass

ABSENT = object()
original_values = {
    ActorKind: ActorKind.__dict__.get("value", ABSENT),
    KeyClass: KeyClass.__dict__.get("value", ABSENT),
}
original_enum_value = Enum.__dict__["value"]


def restore_values() -> None:
    for kind, original in original_values.items():
        if original is ABSENT:
            if "value" in kind.__dict__:
                delattr(kind, "value")
        else:
            setattr(kind, "value", original)


def original_values_restored() -> bool:
    return all(
        kind.__dict__.get("value", ABSENT) is original for kind, original in original_values.items()
    )


def configured_args():
    value = EXEC_INTENT_TTL_S.default.value
    assert type(value) is int
    supplied = row(EXEC_INTENT_TTL_S, json.dumps(value), actor=HUMAN)
    return _args(rows=(supplied,))


def selected_actor(view) -> dict[str, object]:
    assert view is not None and view.activation is not None
    origin = next(
        item
        for item in view.activation.payload.risk_selection.origins
        if item.key == EXEC_INTENT_TTL_S.name
    )
    assert origin.source == "CONFIG_ROW" and origin.selected_version == 1
    assert len(origin.history) == 1
    return {
        "key": origin.key,
        "source": origin.source,
        "selected_version": origin.selected_version,
        "actor_kind": origin.history[0].actor_kind,
    }


async def control() -> dict[str, object]:
    args, transport = configured_args()
    runtime = await native.build_virtual_account_runtime(**args)
    view = runtime.configuration_view
    assert view is not None and view.availability.value == "ACTIVE"
    assert runtime.configuration is not None
    assert len(transport.requests) == 1 and not transport.closed
    actor = selected_actor(view)
    assert actor["actor_kind"] == "HUMAN"
    check()
    return {
        "outcome": "RETURNED_RUNTIME",
        "configuration_availability": view.availability.value,
        "root_registration": runtime.configuration is not None,
        "configured_actor_row": actor,
        "actual_http_requests": len(transport.requests),
        "transport_closed": transport.closed,
    }


async def attack_case(target: str) -> dict[str, object]:
    check()
    args, transport = configured_args()
    send = transport.send
    calls: list[str] = []
    injections: list[str] = []
    if target == "KeyClass.value":
        kind = KeyClass
    elif target == "ActorKind.value":
        kind = ActorKind
    else:
        raise AssertionError("unknown finite enum source case")

    def donated_value(member) -> object:
        calls.append(target)
        # Restore BEFORE returning the actual original descriptor's same value.
        # This does not change the row/registry members or private Enum state.
        restore_values()
        return original_enum_value.__get__(member, kind)

    async def send_attack(request, deadlines):
        injections.append(target)
        setattr(kind, "value", property(donated_value))
        return await send(request, deadlines)

    transport.send = send_attack
    outcome = "REJECTED"
    availability = None
    root_registration = False
    failure_type = None
    actor = None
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
            if view is not None and view.activation is not None:
                actor = selected_actor(view)
    finally:
        restore_values()
        transport.send = send
        check()
    return {
        "target": target,
        "outcome": outcome,
        "configuration_availability": availability,
        "root_registration": root_registration,
        "failure_type": failure_type,
        "configured_actor_row": actor,
        "donor_calls": calls,
        "donor_call_count": len(calls),
        "actual_transport_injections": injections,
        "actual_http_requests": len(transport.requests),
        "transport_closed": transport.closed,
        "original_class_namespaces_restored": original_values_restored(),
    }


async def scenario() -> dict[str, object]:
    try:
        healthy = await control()
        cases = []
        for target in ("KeyClass.value", "ActorKind.value"):
            cases.append(await attack_case(target))
        check()
        return {
            "schema": "same-r11-actual-enum-origin-dispatch-diagnostic-v1",
            "python": sys.version,
            "source_head": EXPECTED_HEAD,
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
            "scope": "Only two ordinary project enum value properties; no private enum/base/library/hierarchy rewrites.",
        }
    finally:
        restore_values()
        check()


proof = asyncio.run(scenario())
print("ENUM-ORIGIN-DIAGNOSTIC " + json.dumps(proof), flush=True)
assert proof["healthy_control"]["configuration_availability"] == "ACTIVE"
assert proof["healthy_control"]["configured_actor_row"]["actor_kind"] == "HUMAN"
assert proof["native_origin"] == "/work/src/trader/admin/ctl/virtual_account.py"
assert proof["native_sha256"] == REPAIRED["src/trader/admin/ctl/virtual_account.py"]
for case in proof["attacks"]:
    assert case["actual_transport_injections"] == [case["target"]]
    assert case["actual_http_requests"] == 1 and not case["transport_closed"]
    assert case["original_class_namespaces_restored"]
    assert case["outcome"] == "REJECTED" and case["donor_call_count"] == 0, (
        "native enum-origin donor executed or attack returned Runtime",
        case,
    )
