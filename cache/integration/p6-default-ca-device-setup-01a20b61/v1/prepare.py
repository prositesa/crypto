"""Prepare a bounded source proposal; never import or execute product code."""

import ast
import difflib
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-phase-join-01a20b61")
AREA = Path(__file__).parent
BASE = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"]).decode().strip()
assert BASE == "88c13a262897d2cba4c6f705a97110a28882fa45"
assert subprocess.check_output(["git", "-C", str(ROOT), "diff", "--name-only", "79358d217a3b82b95943075a79ae5f3cef3c59b7", BASE]).decode().splitlines() == ["docs/HANDOFF.md", "docs/evidence/phase-6/report.md"]
assert not subprocess.check_output(["git", "-C", str(ROOT), "status", "--porcelain"])
files = [
    "tests/unit/service/default_ca_native_controls.py",
    "tests/unit/service/trade_portal_native_controls.py",
    "scripts/native_default_ca.py",
    "scripts/linux_trade_portal_control.py",
]
original = {name: (ROOT / name).read_text(encoding="utf-8") for name in files}
candidate = dict(original)

def replace_once(name, old, new):
    assert candidate[name].count(old) == 1, (name, old)
    candidate[name] = candidate[name].replace(old, new)

fixture = files[0]
replace_once(fixture, "def portal_role() -> int:\n", '''def portal_init_role() -> int:
    """One fresh native1002 initialization before the first original TLS watch."""
    from trader_dash.devices import create_portal_devices  # noqa: PLC0415 -- Only the actual1002 initializer opens fresh device custody.
    from trader_domain.clock import SystemClock  # noqa: PLC0415 -- Original native device-clock producer.

    _native_leaf_profile()
    with create_portal_devices(SystemClock()):
        pass
    return 0


def portal_role() -> int:
''')
replace_once(fixture, 'def prepare_fixed_data() -> None:\n', '''def _initialize_portal_devices() -> None:
    """Use the original portal drop/child owner, with no incoming key or TLS FD."""
    command = kernel.ServiceSpec(
        "portal", (str(PYTHON), "-I", "-B", str(ENTRY), "--portal-init"), Path("/"), (1004,)
    ).command()
    initializer = OwnedChild(kernel._fork_exec(command, Path("/"), ENV, None, track_pidfd=True))
    # Original PIDFD wait/retirement; outer RoleChildren retains uncertainty.
    initializer.join()


def prepare_fixed_data() -> None:
''')
replace_once(fixture, '''            metadata.append(os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC))  # noqa: PERF401 -- Retain each FD before a later open can refuse.
        issuer = _launch("issuer", keys, tuple(metadata))
        children.append(issuer)
        deadline = kernel.NativeClock.mono_ns() + WAIT_NS''', '''            metadata.append(os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC))  # noqa: PERF401 -- Retain each FD before a later open can refuse.
        # The custom finite Supervisor bypasses IMAGE.run_services and its
        # _portal_device_inputs. Initialize through the same native factory once;
        # TLS restarts and the later Graph open this retained custody unchanged.
        _initialize_portal_devices()
        issuer = _launch("issuer", keys, tuple(metadata))
        children.append(issuer)
        deadline = kernel.NativeClock.mono_ns() + WAIT_NS''')

replace_once(files[1], "from trader_dash.devices import create_portal_devices", "from trader_dash.devices import open_portal_devices")
replace_once(files[1], "        custody = create_portal_devices(SystemClock())", "        custody = open_portal_devices(SystemClock())")
replace_once(files[2], '''    if tuple(sys.argv[1:]) == ("--portal",):''', '''    if tuple(sys.argv[1:]) == ("--portal-init",):
        from tests.unit.service.default_ca_native_controls import portal_init_role  # noqa: PLC0415 -- Fixed once-only native1002 initialization.

        return portal_init_role()
    if tuple(sys.argv[1:]) == ("--portal",):''')
new_pin = hashlib.sha256(candidate[files[1]].encode()).hexdigest()
replace_once(files[3], 'FIXTURE_SHA256 = "e1404051c647ea78e55da6815c0434544b3003e67251c6bfaf9c068c68cdee6c"', f'FIXTURE_SHA256 = "{new_pin}"')

test_name = "tests/unit/service/test_default_ca_device_setup.py"
candidate[test_name] = '''"""Ordinary Linux durable setup sequence; no native UID or TLS acceptance."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from trader_dash.devices import CustodyHeldError, DeviceCustody
from trader_domain.clock import SystemClock

if TYPE_CHECKING:
    from pathlib import Path


def test_fresh_default_then_restart_and_graph_open_same_durable_custody(tmp_path: Path) -> None:
    root = tmp_path / "ordinary-device-custody"
    root.mkdir(mode=0o700)
    root.chmod(0o700)
    clock = SystemClock()
    # Previous stage ordering tried existing-state open before any initializer.
    with pytest.raises(CustodyHeldError):
        DeviceCustody.open_owned(root, clock)
    assert list(root.iterdir()) == []
    # The once-only original constructor persists real state and retires its FDs.
    with DeviceCustody.create_owned(root, clock) as initialized:
        issued = initialized.issue_pairing()
        credentials = initialized.pair(issued.code)
        expected = initialized.records()
        revision = initialized.revision()
    state = root / "devices.json"
    before = state.read_bytes()
    identity = state.stat().st_dev, state.stat().st_ino
    # Both later consumers open the retained state; neither reinitializes it.
    for _stage in ("default-restart", "graph"):
        with DeviceCustody.open_owned(root, clock) as restored:
            assert restored.records() == expected
            assert restored.revision() == revision
            assert restored.lookup(credentials.token) == expected[0]
            assert restored.check_csrf(credentials.token, credentials.csrf)
        assert state.read_bytes() == before
        assert (state.stat().st_dev, state.stat().st_ino) == identity
    with pytest.raises(CustodyHeldError):
        DeviceCustody.create_owned(root, clock)
    assert state.read_bytes() == before
    assert (state.stat().st_dev, state.stat().st_ino) == identity
'''

rows = []
patch = []
for name, text in candidate.items():
    ast.parse(text)
    output = AREA / "source" / name
    output.parent.mkdir(parents=True, exist_ok=True)
    raw = text.encode()
    output.write_bytes(raw)
    before = original.get(name, "").encode()
    rows.append({"path": name, "before_sha256": hashlib.sha256(before).hexdigest() if name in original else None,
                 "after_sha256": hashlib.sha256(raw).hexdigest(), "new": name not in original})
    patch.extend(difflib.unified_diff(original.get(name, "").splitlines(keepends=True), text.splitlines(keepends=True),
                                    fromfile="a/" + name if name in original else "/dev/null", tofile="b/" + name))
(AREA / "DEVICE_SETUP_SOURCE.patch").write_text("".join(patch), encoding="utf-8", newline="\n")
(AREA / "PREPARED.json").write_text(json.dumps({"status": "CACHE_PROPOSAL_UNADOPTED_RUNTIME_UNRUN", "base": BASE, "rows": rows, "tracked_edit": False}, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"paths": len(rows), "fixture_pin": new_pin, "AST": "GREEN", "tracked_edit": False}))
