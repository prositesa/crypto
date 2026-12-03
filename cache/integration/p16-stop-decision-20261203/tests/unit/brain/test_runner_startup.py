"""Real child kernel protections; synthetic startup metadata never proves production readiness."""

import dataclasses
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest

from tests.conftest import PROJECT_ROOT
from tests.unit.brain.test_invocation_session import hello, transport
from tests.unit.brain.test_invocation_wire import invocation
from tests.unit.brain.test_runner import HOME, PINNED
from tests.unit.brain.test_wire import ACCOUNT, STARTED_NS, TREE
from trader_domain.brain_catalog import UID_OF, ProviderId
from trader_domain.brain_specs import CLAUDE_SPEC
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import ManualClock
from trader_harness.supervisor import startup
from trader_harness.supervisor.invocation import InvocationSession, RunnerInstallation
from trader_harness.supervisor.runner import RunnerScope
from trader_harness.supervisor.startup import (
    StartupCode,
    StartupHeldError,
    decode_observation,
    parse_settings,
    require_runner_uid,
    start_nonce,
)

_CHILD = r"""
import ctypes
import json
import os
import resource
import sys

sys.path.insert(0, sys.argv[1])
from trader_harness.supervisor.startup import guard_process, StartupHeldError

mode = sys.argv[2]
canary = "foreign-startup-error-canary"

def fail(*args, **kwargs):
    raise RuntimeError(canary)

if mode == "umask-error":
    os.umask = fail
elif mode == "umask-no-effect":
    os.umask = lambda value: 0
elif mode == "limit-error":
    resource.setrlimit = fail
elif mode == "limit-no-effect":
    resource.getrlimit = lambda target: (1, 1)
elif mode == "library-error":
    ctypes.CDLL = fail
elif mode.startswith("prctl-"):
    class NativeCall:
        def __call__(self, option, *args):
            if mode == "prctl-set-error" and option == 4:
                raise RuntimeError(canary)
            if mode == "prctl-get-error" and option == 3:
                raise RuntimeError(canary)
            if mode == "prctl-set-refused" and option == 4:
                return -1
            if mode == "prctl-still-dumpable" and option == 3:
                return 1
            return 0
    class NativeLibrary:
        prctl = NativeCall()
    ctypes.CDLL = lambda *args, **kwargs: NativeLibrary()

try:
    guard_process()
    if mode == "native-twice":
        guard_process()
except StartupHeldError as error:
    print(json.dumps({"held": error.code.value, "message": str(error),
                      "cause_none": error.__cause__ is None,
                      "context_none": error.__context__ is None}))
else:
    native = ctypes.CDLL(None, use_errno=True).prctl
    native.argtypes = [ctypes.c_int, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong]
    native.restype = ctypes.c_int
    print(json.dumps({"dumpable": native(3, 0, 0, 0, 0),
                      "core": list(resource.getrlimit(resource.RLIMIT_CORE)),
                      "umask": os.umask(0o077)}))
"""


def observe_guard(mode: str) -> dict[str, object]:
    result = subprocess.run(  # guard-ok: prctl/resource guard; no descendants
        [sys.executable, "-I", "-B", "-c", _CHILD, str(PROJECT_ROOT / "src"), mode],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert result.stderr == ""
    data = json.loads(result.stdout)
    assert type(data) is dict
    return data


@pytest.mark.parametrize("mode", ["native", "native-twice"])
def test_process_guard_observes_actual_child_kernel_and_resource_state(mode: str) -> None:
    assert observe_guard(mode) == {"dumpable": 0, "core": [0, 0], "umask": 0o077}


@pytest.mark.parametrize(
    "mode",
    [
        "umask-error",
        "umask-no-effect",
        "limit-error",
        "limit-no-effect",
        "library-error",
        "prctl-set-error",
        "prctl-get-error",
        "prctl-set-refused",
        "prctl-still-dumpable",
    ],
)
def test_failed_kernel_protection_is_held_with_no_foreign_detail(mode: str) -> None:
    assert observe_guard(mode) == {
        "held": "PROCESS_GUARD_REFUSED",
        "message": "PROCESS_GUARD_REFUSED",
        "cause_none": True,
        "context_none": True,
    }


def test_provider_flag_cannot_replace_the_actual_kernel_runner_uid() -> None:
    provider = ProviderId.CLAUDE_CLI
    assert os.geteuid() != UID_OF[provider] + 30
    with pytest.raises(StartupHeldError) as error:
        require_runner_uid(provider)
    assert error.value.code is StartupCode.RUNNER_UID_REFUSED


def test_hello_nonce_has_128_native_random_bits_and_no_caller_seed_parameter() -> None:
    first, second = start_nonce(), start_nonce()
    assert re.fullmatch(r"[0-9a-f]{32}", first)
    assert re.fullmatch(r"[0-9a-f]{32}", second)
    assert first != second


def metadata(**changes: object) -> bytes:
    """Synthetic DATA only. No constructor or decoder proves protected-file custody."""
    fields: dict[str, object] = {
        "format": "brain.startup.v1",
        "provider_id": "claude_cli",
        "runner_uid": 1131,
        "cli_uid": 1101,
        "sv": "sv_fixture",
        "seq": 1,
        "bundle_sha256": "a" * 64,
        "table_sha256": "b" * 64,
        "receipt_sha256": "c" * 64,
        "tree_pin_sha256": "d" * 64,
        "tree_sha256": "d" * 64,
        "cli_version": "2.1.292",
        "stdout_sha256": "e" * 64,
        "stderr_sha256": "f" * 64,
        "measured_mono_ns": 1000,
    }
    fields.update(changes)
    return canonical_bytes(fields)


def arguments() -> list[str]:
    return [
        "--provider",
        "claude_cli",
        "--core-frame-timeout-ms",
        "5000",
        "--attest-exchange-timeout-ms",
        "300000",
        "--cancel-timeout-ms",
        "1000",
        "--control-queue-size",
        "4",
        "--observation-max-age-ms",
        "30000",
    ]


def test_finite_configuration_is_explicit_and_no_account_version_tree_or_nonce_flag_exists() -> (
    None
):
    value = parse_settings(arguments())
    assert value.provider is ProviderId.CLAUDE_CLI
    assert value.transport.core_frame_timeout_ms == 5000
    for forbidden in ("--account", "--home", "--version", "--tree", "--nonce"):
        with pytest.raises(StartupHeldError):
            parse_settings([*arguments(), forbidden, "not-authority"])
    with pytest.raises(StartupHeldError):
        parse_settings(["--provider", "claude_cli"])


@pytest.mark.parametrize("value", ["0", "-1", "nan", "inf", "true", "9" * 40])
def test_configuration_never_invents_a_finite_timeout(value: str) -> None:
    args = arguments()
    args[args.index("--cancel-timeout-ms") + 1] = value
    with pytest.raises(StartupHeldError) as error:
        parse_settings(args)
    assert error.value.code is StartupCode.CONFIGURATION_UNAVAILABLE


def test_observed_tree_and_version_are_distinct_from_the_desired_installation_pin() -> None:
    unknown = dataclasses.replace(CLAUDE_SPEC, tree_sha256=None)
    observed = decode_observation(metadata(), unknown, now_mono_ns=2000, max_age_ms=1)
    assert observed.tree_sha256 == observed.spec.tree_sha256 == "d" * 64
    assert observed.cli_version == "2.1.292"
    assert unknown.tree_sha256 is None
    known_other = dataclasses.replace(CLAUDE_SPEC, tree_sha256="e" * 64)
    with pytest.raises(StartupHeldError):
        decode_observation(metadata(), known_other, now_mono_ns=2000, max_age_ms=1)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("format", "brain.startup.v2"),
        ("runner_uid", True),
        ("runner_uid", 1132),
        ("provider_id", "agy_cli"),
        ("seq", True),
        ("tree_pin_sha256", "e" * 64),
        ("tree_sha256", None),
        ("cli_version", "99.0.0"),
        ("measured_mono_ns", 3000),
        ("receipt_sha256", "unknown"),
        ("sv", "../other"),
        ("approved", True),
    ],
)
def test_wrong_unmeasured_or_foreign_observation_never_becomes_ready(
    field: str, value: object
) -> None:
    with pytest.raises(StartupHeldError) as error:
        decode_observation(metadata(**{field: value}), CLAUDE_SPEC, now_mono_ns=2000, max_age_ms=1)
    assert error.value.code is StartupCode.CLI_OBSERVATION_UNAVAILABLE


def test_stale_or_noncanonical_observation_is_refused() -> None:
    with pytest.raises(StartupHeldError):
        decode_observation(metadata(), CLAUDE_SPEC, now_mono_ns=2_000_000, max_age_ms=1)
    with pytest.raises(StartupHeldError):
        decode_observation(metadata() + b"\n", CLAUDE_SPEC, now_mono_ns=2000, max_age_ms=1)


def test_absent_real_producer_does_not_promote_none_to_a_pass(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def missing(_provider: ProviderId) -> bytes:
        raise FileNotFoundError

    monkeypatch.setattr(
        startup, "spec_of", lambda _provider: dataclasses.replace(CLAUDE_SPEC, tree_sha256=None)
    )
    monkeypatch.setattr(startup, "_protected_observation", missing)
    with pytest.raises(StartupHeldError) as error:
        startup.installed_cli(ProviderId.CLAUDE_CLI, now_mono_ns=2000, max_age_ms=1)
    assert error.value.code is StartupCode.CLI_INSTALL_PIN_UNAVAILABLE


def test_provider_only_installation_defers_account_data_and_keeps_fixed_scope_semantics() -> None:
    spec = dataclasses.replace(PINNED, tree_sha256=TREE)
    installed = RunnerInstallation(spec, Path("/home/ai/claude"))
    receiver = InvocationSession(installed, hello(), ManualClock(STARTED_NS), transport())
    native = invocation()
    assert not hasattr(installed, "account_id")
    assert receiver._call_scope(native).account_id == native.request.account_id
    fixed = InvocationSession(
        RunnerScope(spec, ACCOUNT, HOME), hello(), ManualClock(STARTED_NS), transport()
    )
    assert fixed._call_scope(native).account_id == ACCOUNT
    assert not receiver._link.acknowledged
    assert not fixed._link.acknowledged


def test_read_identity_allows_only_atime_change_and_retains_nanosecond_writes(
    tmp_path: Path,
) -> None:
    """Synthetic stat views, no root-file authentication claim."""
    path = tmp_path / "observation"
    path.write_bytes(b"actual local bytes")
    original = path.stat()
    fields = {
        name: getattr(original, name)
        for name in (
            "st_dev",
            "st_ino",
            "st_mode",
            "st_uid",
            "st_gid",
            "st_nlink",
            "st_size",
            "st_mtime_ns",
            "st_ctime_ns",
            "st_atime_ns",
        )
    }
    fields["st_atime_ns"] += 1
    first_read = cast("os.stat_result", SimpleNamespace(**fields))
    assert startup._file_identity(original) == startup._file_identity(first_read)
    for field in ("st_mtime_ns", "st_ctime_ns", "st_uid", "st_gid", "st_ino", "st_size"):
        modified = {**fields, field: fields[field] + 1}
        assert startup._file_identity(original) != startup._file_identity(
            cast("os.stat_result", SimpleNamespace(**modified))
        )
