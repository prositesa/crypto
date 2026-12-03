# ruff: noqa: INP001
"""Bound Root deadline DATA controls, not policy/OS/provider approval.

The original installed-table fixture injects only test trust-file custody. The
original AccountHomes fixture borrows real read/decode/stamp methods over an
owned public DATA file. No _current/READY shortcut or process is substituted.
Actual kernel/Root/private mount/CLI/drain qualification remains separate.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from deploy.router import brain_account_homes as homes
from deploy.router import brain_root_policy as policy
from deploy.router import brain_spawn_helper as helper
from tests.unit.deploy import test_brain_root_policy as table
from tests.unit.deploy import test_brain_status_root as status
from tests.unit.deploy.test_brain_root_policy import installed_table as installed_table  # noqa: PLC0414 -- Original real policy/table constructor fixture.
from tests.unit.deploy.test_brain_status_root import context_data as context_data  # noqa: PLC0414 -- Original real AccountHomes methods and owned-file DATA port.

if TYPE_CHECKING:
    from pathlib import Path


@dataclass
class OriginalCall:
    selected: policy.RootPolicy
    launch: helper.Launch
    data: status.ContextData
    expires_ns: int


class OriginalClock:
    def __init__(self, current: list[int]) -> None:
        self.current = current

    def monotonic_ns(self) -> int:
        return self.current[0]


@pytest.fixture
def original_call(
    installed_table: tuple[Path, Path],
    context_data: status.ContextData,
    monkeypatch: pytest.MonkeyPatch,
) -> OriginalCall:
    row = table._table_context_row("CALL")
    row.update(
        boot_id=status._BOOT,
        time_namespace="kernel-global",
        issued_mono_ns=status._ISSUED,
        expires_mono_ns=context_data.clock[0] + 30_000_003,
    )
    raw = status._raw(row)
    context_data.path.chmod(0o600)
    context_data.path.write_bytes(raw)
    context_data.path.chmod(0o444)
    reference = table._table_context_ref("CALL")

    def read(actual: str) -> bytes:
        assert actual == reference
        return context_data.path.read_bytes()

    monkeypatch.setattr(homes, "_read_context", read)
    selected = policy.RootPolicy.from_paths(installed_table[0])
    selected.account_homes = context_data.owner
    request = json.loads(table._table_request())
    request["context_sha256"] = hashlib.sha256(raw).hexdigest()
    launch = selected.resolve(json.dumps(request, ensure_ascii=True).encode("ascii"))
    assert isinstance(launch.account_context, homes.AccountContext)
    assert launch.account_context.raw == raw
    expiry = row["expires_mono_ns"]
    assert type(expiry) is int
    return OriginalCall(selected, launch, context_data, expiry)


def test_actual_bound_call_deadline_is_original_protected_ns(original_call: OriginalCall) -> None:
    given = original_call
    ceiling = given.launch.timeout_ms
    assert type(ceiling) is int
    actual = helper._launch_deadline(
        given.selected, given.launch, OriginalClock(given.data.clock), ceiling
    )
    assert actual == given.expires_ns
    assert actual % 1_000_000 != 0  # No rounding or relative-ms rebasing.


def test_original_profile_ceiling_can_only_narrow(original_call: OriginalCall) -> None:
    given = original_call
    ceiling = 7  # An existing caller ceiling below this declared 30ms DATA expiry.
    expected = given.data.clock[0] + ceiling * 1_000_000
    assert expected < given.expires_ns
    assert (
        helper._launch_deadline(
            given.selected, given.launch, OriginalClock(given.data.clock), ceiling
        )
        == expected
    )


@pytest.mark.parametrize("missing", ["expired", "file", "namespace"])
def test_current_original_owner_fact_missing_holds_before_fork(
    original_call: OriginalCall, monkeypatch: pytest.MonkeyPatch, missing: str
) -> None:
    given = original_call
    if missing == "expired":
        given.data.clock[0] = given.expires_ns
    elif missing == "file":
        given.data.path.unlink()
    else:

        def changed() -> homes.KernelStamp:
            return homes.KernelStamp(status._BOOT, "time:[8]", given.data.clock[0])

        monkeypatch.setattr(given.data.owner, "_stamp", changed)
    ceiling = given.launch.timeout_ms
    assert type(ceiling) is int
    with pytest.raises(helper.HeldError):
        helper._launch_deadline(
            given.selected, given.launch, OriginalClock(given.data.clock), ceiling
        )


# Supplemental native root constructor code only. It is compiled as build input
# here; no Windows/native launch or implicit root selector is performed.
ROOT_CONSTRUCTOR_CONTROL = r"""
import json
import os
from pathlib import Path
import pytest
from deploy.router import brain_account_homes as homes
from tests.unit.deploy import test_brain_account_homes as original

if os.geteuid() != 0:
    raise RuntimeError("ROOT_CALL_DEADLINE_CONTROL_REQUIRES_ORIGINAL_ROOT_BROKER")
with original._root_catalog_fixture() as (owner, lease, directory):
    context = original._decode(original._row("CALL"))
    # This uses the actual AccountHomes constructor and original root catalog
    # fixture. Kernel/context IO remains declared DATA, never provider approval.
    deadline = owner.call_deadline_ns(context, 1_000_000_000)
    assert deadline == context.values["expires_mono_ns"]
    assert os.fstat(lease).st_ino > 0
    print(json.dumps({"control": "ROOT_CALL_DEADLINE_DATA", "deadline_ns": deadline}))
"""


def test_embedded_root_constructor_control_compiles() -> None:
    compile(ROOT_CONSTRUCTOR_CONTROL, "root-call-deadline-control", "exec")
