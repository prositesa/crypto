# ruff: noqa: INP001 -- Existing deployment test namespace.
"""FN18 publication/exec-seam controls only; no IMAGE/full-phase or authority witness.

The supplied manifest tests use public DATA. The owned child exercises guard
refusal before TLS custody; it supplies no successful Root/SafeBox readiness.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from types import ModuleType
from typing import Literal

import pytest
from deploy.router import supervisor
from deploy.router.seccomp_profiles import NativeProfileBuilder
from scripts import linux_p6_image_subject as image
from scripts.deploy import build_image_context
from tests.conftest import PROJECT_ROOT
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.support.owned_subprocess import run_owned


class _UnreadClock:
    def mono_ns(self) -> int:
        raise AssertionError("missing inputs must precede a clock observation")


def _unread_cancelled() -> bool:
    raise AssertionError("missing inputs must precede builder admission")


@pytest.mark.parametrize("missing", ["builder", "operation", "retirement"])
def test_image_missing_inputs_precede_builder_context_and_child(
    missing: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    builder = NativeProfileBuilder(
        Path("/unavailable/enosys"),
        Path("/unavailable/setpriv"),
        _UnreadClock(),
        _unread_cancelled,
    )

    def forbidden(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("no context or child may be born")

    monkeypatch.setattr(build_image_context, "build_context", forbidden)
    monkeypatch.setattr("subprocess.Popen", forbidden)
    try:
        with pytest.raises(RuntimeError, match="seccomp build inputs unavailable"):
            image.run(
                ModuleType("unavailable"),
                object(),
                -1,
                Path("/unavailable"),
                native_profile_builder=None if missing == "builder" else builder,
                operation_deadline_ns=None if missing == "operation" else 1,
                retirement_deadline_ns=None if missing == "retirement" else 2,
            )
    finally:
        builder.close()


@pytest.mark.skipif(sys.platform != "linux", reason="native IMAGE argv")
@pytest.mark.parametrize("name", ["core", "portal", "sbox", "attestd"])
def test_original_service_exec_loads_the_published_native_svc_path(
    name: Literal["core", "portal", "sbox", "attestd"],
) -> None:
    groups = (1110,) if name == "attestd" else ()
    service = supervisor.ServiceSpec(name, ("/fixture/python",), Path("/"), groups)
    command = service.command()
    expected = f"--seccomp-filter=/usr/local/lib/trader-vps/seccomp/svc-{os.uname().machine}.bpf"
    assert command[0] == "/usr/bin/setpriv"
    assert expected in command[: command.index("--")]


_GUARD_CHILD = """import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
sys.path.insert(0, str(Path(sys.argv[1]) / "src"))
from deploy.router import safebox_web as owner
from trader_safebox import process_guard
def refused():
    raise process_guard.ProcessGuardError("synthetic guard refusal")
def private_read(*args, **kwargs):
    raise AssertionError("PRIVATE_READ_REACHED")
process_guard.guard_process = refused
owner._held = private_read
try:
    owner._child()
except process_guard.ProcessGuardError:
    raise SystemExit(78)
raise SystemExit(91)
"""


@pytest.mark.skipif(
    sys.platform != "linux" or os.geteuid() != 0,
    reason="actual owned Root child refusal; no UID substitute",
)
def test_real_sbweb_child_guard_refusal_retires_before_private_tls_read() -> None:
    compile(_GUARD_CHILD, "<sbweb-guard-refusal>", "exec")
    completed = run_owned(
        [sys.executable, "-I", "-B", "-c", _GUARD_CHILD, str(PROJECT_ROOT)],
        cwd=PROJECT_ROOT,
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert completed.returncode == 78
    assert completed.stdout == ""
    assert completed.stderr == ""
