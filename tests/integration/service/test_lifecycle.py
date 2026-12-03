"""Real Linux subprocess signals/heartbeat and guarded CLI; market/store seams are explicit.

The subprocess uses the production event loop, signal owner, atomic heartbeat,
immutable Settings and cleanup. Its isolated unit Store/hub ports do not claim
native database or venue acceptance; those source owners have their own proofs.
"""

import json
import signal
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.scaffold.test_hypothesis import run_bounded
from trader_domain.clock import NS_PER_S, SystemClock
from trader_domain.health_wire import CoreHealth

_CHILD = r"""
import asyncio, json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from tests.unit.service.test_app import make_ports, settings_at
from trader.sys.service.app import run_service
from trader_domain.clock import SystemClock
base = Path(sys.argv[2])
settings = settings_at(base)
events = []
ports = make_ports(events, clock=SystemClock())
result = asyncio.run(run_service(settings, ports, install_signals=True))
print(json.dumps({'exit': result, 'closed': events[-5:]}), flush=True)
"""


def _heartbeat(path: Path, *, after: int = -1) -> CoreHealth:
    clock = SystemClock()
    deadline = clock.monotonic_ns() + 10 * NS_PER_S
    pause = threading.Event()
    while clock.monotonic_ns() < deadline:
        try:
            sample = CoreHealth.model_validate_json(path.read_bytes())
        except FileNotFoundError:
            pass
        else:
            if sample.ts_mono_ns > after:
                return sample
        pause.wait(0.02)
    raise AssertionError("subprocess did not publish a fresh heartbeat before the bound")


@pytest.mark.parametrize("signum", [signal.SIGTERM, signal.SIGINT])
def test_real_signals_stop_within_twenty_seconds_and_close_owned_lifetimes(
    tmp_path: Path,
    signum: signal.Signals,
) -> None:
    root = Path(__file__).resolve().parents[3]
    process = subprocess.Popen(
        [sys.executable, "-I", "-B", "-c", _CHILD, str(root), str(tmp_path)],
        cwd=root,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    )
    try:
        path = tmp_path / "run_dir" / "core.alive"
        first = _heartbeat(path)
        assert first.service_state == "RUNNING"
        assert first.vault_state == "KEY_MISSING"
        assert first.preflight_state == "UNVERIFIED"
        if signum is signal.SIGTERM:
            second = _heartbeat(path, after=first.ts_mono_ns)
            assert second.ts_mono_ns - first.ts_mono_ns >= 5 * NS_PER_S
            assert second.ts_mono_ns - first.ts_mono_ns < 10 * NS_PER_S
        clock = SystemClock()
        started = clock.monotonic_ns()
        process.send_signal(signum)
        stdout, stderr = process.communicate(timeout=20)
        assert clock.monotonic_ns() - started < 20 * NS_PER_S
        assert process.returncode == 0, stderr
        result = json.loads(stdout.strip().splitlines()[-1])
        assert result == {
            "exit": 0,
            "closed": [
                "socket.close",
                "hub.stop",
                "transports.close",
                "store.close",
                "vault.close",
            ],
        }
        assert not stderr
    finally:
        if process.poll() is None:
            process.kill()
            process.communicate(timeout=5)


def test_actual_guard_precedes_production_imports_and_bad_bootstrap_exits_78(
    tmp_path: Path,
) -> None:
    code = r"""
import ctypes, json, os, resource, sys
from trader.sys.service import process_guard
native = process_guard.guard_process
observed = []
def checked():
    assert 'trader.sys.service.app' not in sys.modules
    assert not [name for name in sys.modules if name.startswith('trader.admin.vault')]
    native()
    assert resource.getrlimit(resource.RLIMIT_CORE) == (0, 0)
    assert os.umask(0o077) == 0o077
    assert ctypes.CDLL(None).prctl(3, 0, 0, 0, 0) == 0
    observed.append(True)
process_guard.guard_process = checked
from trader.sys.service.__main__ import main
status = main(('--bootstrap', sys.argv[1]))
assert observed == [True]
raise SystemExit(status)
"""
    result = subprocess.run(
        [sys.executable, "-I", "-B", "-c", code, str(tmp_path / "absent.toml")],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=15,
        check=False,
    )
    assert result.returncode == 78, result.stderr
    assert json.loads(result.stdout)["state"] == "CONFIGURATION_REFUSED"
    assert "Traceback" not in result.stderr


def test_protection_refusal_takes_no_key_and_imports_no_production_owner() -> None:
    code = r"""
import sys
from trader.sys.service import process_guard
def refused():
    raise RuntimeError('private-source-error')
process_guard.guard_process = refused
from trader.sys.service.__main__ import main
result = main(('--bootstrap', '/not/read'))
assert not [name for name in sys.modules if name.startswith('trader.admin.vault')]
assert 'trader.sys.service.app' not in sys.modules
raise SystemExit(result)
"""
    result = subprocess.run(
        [sys.executable, "-I", "-B", "-c", code],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=10,
        check=False,
    )
    assert result.returncode == 75
    assert "private-source-error" not in result.stdout + result.stderr
    assert json.loads(result.stdout)["state"] == "PROTECTION_REFUSED"
    assert not result.stderr


def test_core_entry_refuses_a_key_descriptor_even_with_a_valid_bootstrap(tmp_path: Path) -> None:
    """P6R-08 (SI9 single key custody): Core argv is ``--bootstrap PATH`` only."""
    code = r"""
import os, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from tests.unit.service.test_app import settings_at
settings_at(Path(sys.argv[2]))
reader, writer = os.pipe()
from trader.sys.service.__main__ import main
status = main(('--bootstrap', str(Path(sys.argv[2]) / 'bootstrap.toml'),
               '--vault-key-fd', str(reader)))
os.fstat(reader)
assert 'trader.sys.service.app' in sys.modules
assert not [name for name in sys.modules if name.startswith('trader.admin.vault')]
raise SystemExit(status)
"""
    root = Path(__file__).resolve().parents[3]
    result = run_bounded(
        [sys.executable, "-I", "-B", "-c", code, str(root), str(tmp_path)],
        cwd=root,
        env=None,
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert result.returncode == 78, result.stderr
    assert json.loads(result.stdout.strip().splitlines()[-1])["state"] == "CONFIGURATION_REFUSED"
    assert "Traceback" not in result.stderr
