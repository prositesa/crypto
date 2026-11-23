# ruff: noqa: INP001
"""Model-free IMAGE controls; table fixtures are DATA, not signed/native approval.

Ordinary tests never fake UID/stat custody. The separate explicit Linux Root
control uses a real helper and synthetic local CLI bytes, never a vendor/login.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import os
import select
import shutil
import signal
import socket
import stat
import struct
import sys
import tempfile
from pathlib import Path
from typing import NoReturn, cast

import pytest
from deploy.router import brain_root_policy as policy
from deploy.router import brain_spawn_helper as helper
from deploy.router import brain_startup as startup
from deploy.router import supervisor_image as image
from tests.unit.deploy import test_brain_root_policy as table_data

from trader_safebox.attestd.protocol import ProtocolError, decode_call

# Reuse the existing explicit synthetic table fixture without another custody owner.
installed_table = table_data.installed_table


def _version(**changes: object) -> bytes:
    row: dict[str, object] = {
        "helper_mode": "CALL",
        "provider": "claude_cli",
        "kind": "VERSION",
        "system": "",
        "prompt": "",
        "schema_id": "",
        "schema": "",
    }
    row.update(changes)
    return startup._canonical(row)


def test_model_absent_private_version_resolves_frozen_command(
    installed_table: tuple[Path, Path], tmp_path: Path
) -> None:
    # The reused fixture bypasses only file custody, explicitly synthetic DATA.
    owner = policy.RootPolicy.from_paths(installed_table[0])
    launch = owner.resolve(_version(timeout_ms=5000))
    assert (launch.mode, launch.kind, launch.model) == ("CALL", "VERSION", "")
    assert (launch.cli_uid, launch.timeout_ms) == (1101, 5000)
    assert launch.account == ()
    assert launch.account_context is None
    assert launch.home_custody is None
    paths = helper.RunPaths(tmp_path, tmp_path / "in", tmp_path / "tmp", tmp_path / "cwd")
    rendered = owner.render(launch, paths)
    assert rendered.argv == ("--version",)
    assert rendered.system == rendered.prompt == rendered.schema == b""
    assert "--model" not in rendered.argv
    assert all("{model}" not in value for _name, value in rendered.env)


@pytest.mark.parametrize(
    "kind",
    [
        "FINAL",
        "RISK",
        "BULL",
        "BEAR",
        "ARMING",
        "DRILL_CONSENT",
        "CODE_REVIEW",
        "FORECASTER",
        "ADVISOR",
        "PROBE",
        "STATUS",
        "version",
        "UNKNOWN",
    ],
)
def test_model_absence_never_weakens_other_private_calls(
    installed_table: tuple[Path, Path], kind: str
) -> None:
    owner = policy.RootPolicy.from_paths(installed_table[0])
    with pytest.raises(helper.HelperError, match="missing or unknown policy field"):
        owner.resolve(_version(kind=kind))


@pytest.mark.parametrize("model", ["", None, True, 1, "bad model", "gpt-wrong-profile"])
def test_explicit_bad_model_still_refused_for_version(
    installed_table: tuple[Path, Path], model: object
) -> None:
    owner = policy.RootPolicy.from_paths(installed_table[0])
    with pytest.raises(helper.HelperError):
        owner.resolve(_version(model=model))


@pytest.mark.parametrize(
    "changes",
    [
        {"system": "charter"},
        {"prompt": "infer"},
        {"schema_id": "brain.decision.v1"},
        {"schema": "{}"},
        {"system": None},
        {"timeout_ms": True},
        {"timeout_ms": 0},
        {"timeout_ms": 300001},
        {"argv": ["--version"]},
        {"env": {}},
        {"uid": 1120},
        {"home": "/home/other"},
        {"helper_version": 2},
        {"account_id": "account"},
        {"context_ref": "login/claude_cli.json"},
        {"context_sha256": "a" * 64},
    ],
)
def test_version_payload_and_account_or_authority_overrides_are_refused(
    installed_table: tuple[Path, Path], changes: dict[str, object]
) -> None:
    owner = policy.RootPolicy.from_paths(installed_table[0])
    with pytest.raises(helper.HelperError):
        owner.resolve(_version(**changes))


@pytest.mark.parametrize("location", ["argv", "env"])
@pytest.mark.parametrize("supplied_model", [False, True])
def test_version_model_substitution_is_refused_even_with_a_valid_supplied_model(
    installed_table: tuple[Path, Path], location: str, *, supplied_model: bool
) -> None:
    release, table = installed_table
    raw = table.read_bytes()
    if location == "argv":
        raw = raw.replace(
            b'version_argv = ["--version"]', b'version_argv = ["--version", "{model}"]', 1
        )
    else:
        raw = raw.replace(b'env = [["PATH",', b'env = [["FIXTURE_MODEL", "{model}"], ["PATH",', 1)
    table.write_bytes(raw)
    receipt_path = release / "root.trust.json"
    receipt = json.loads(receipt_path.read_bytes())
    receipt["table_sha256"] = hashlib.sha256(raw).hexdigest()
    receipt_path.write_bytes(startup._canonical(receipt))
    if location == "argv":
        with pytest.raises(helper.HelperError, match="unfrozen account command"):
            policy.RootPolicy.from_paths(release)
    else:
        owner = policy.RootPolicy.from_paths(release)
        with pytest.raises(helper.HelperError, match="VERSION depends on a model"):
            owner.resolve(_version(**({"model": "sonnet"} if supplied_model else {})))


def test_legacy_model_bound_version_and_public_callrun_stay_closed(
    installed_table: tuple[Path, Path], tmp_path: Path
) -> None:
    owner = policy.RootPolicy.from_paths(installed_table[0])
    absent = owner.resolve(_version())
    supplied = owner.resolve(_version(model="sonnet"))
    assert dataclasses.replace(supplied, model="") == absent
    paths = helper.RunPaths(tmp_path, tmp_path / "in", tmp_path / "tmp", tmp_path / "cwd")
    assert owner.render(supplied, paths) == owner.render(absent, paths)
    # STATUS has its own closed model-free grammar and still needs a v2 owner.
    with pytest.raises(helper.HelperError, match="missing or unknown policy field"):
        owner.resolve(_version(kind="STATUS", model="sonnet", timeout_ms=5000))
    with pytest.raises(helper.HeldError, match="version2"):
        owner.resolve(_version(kind="STATUS", timeout_ms=5000))
    # Public six-field CallRun does not inherit the private IMAGE omission.
    public: dict[str, object] = {
        "call_id": "fixture-call",
        "episode_id": None,
        "kind": "VERSION",
        "role": "VERSION",
        "body": {"system_text": "", "user_text": "local version probe"},
        "model": "sonnet",
    }
    assert decode_call(startup._canonical(public)).model == "sonnet"
    del public["model"]
    with pytest.raises(ProtocolError):
        decode_call(startup._canonical(public))
    public["model"] = ""
    with pytest.raises(ProtocolError):
        decode_call(startup._canonical(public))


def test_model_free_and_legacy_apis_pass_distinct_exact_model_fields(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # This spy tests argument ownership only; it asserts no UID/custody/observation.
    seen: list[tuple[Path, str, dict[str, str], dict[str, int]]] = []

    def record(release: Path, provider: str, model_fields: dict[str, str], **limits: int) -> Path:
        seen.append((release, provider, model_fields, limits))
        return tmp_path / "observation-DATA"

    monkeypatch.setattr(startup, "_observe", record)
    limits = {"timeout_ms": 5000, "frame_timeout_ms": 6000, "cleanup_timeout_ms": 7000}
    assert (
        startup.observe_version(tmp_path, "claude_cli", **limits) == tmp_path / "observation-DATA"
    )
    assert (
        startup.observe(tmp_path, "claude_cli", "sonnet", **limits) == tmp_path / "observation-DATA"
    )
    assert seen == [
        (tmp_path, "claude_cli", {}, limits),
        (tmp_path, "claude_cli", {"model": "sonnet"}, limits),
    ]


@pytest.mark.parametrize("api", ["observer", "image"])
def test_model_free_apis_require_real_root_before_any_release_read(
    tmp_path: Path, api: str
) -> None:
    # Ordinary native legs run unprivileged; no fabricated UID positive.
    assert os.getuid() != 0
    assert os.geteuid() != 0
    missing = tmp_path / "does-not-exist"
    if api == "observer":
        with pytest.raises(startup.StartupHeldError, match="IMAGE_ROOT_REQUIRED"):
            startup.observe_version(
                missing, "claude_cli", timeout_ms=1, frame_timeout_ms=1, cleanup_timeout_ms=1
            )
    else:
        release = image.BrainRelease(missing, missing.name, 1, "a" * 64, "b" * 64)
        with pytest.raises(image.ImageError, match="IMAGE root required"):
            image.observe_brain_version(release, "claude_cli")
    assert not missing.exists()


def _native_fixture(root: Path, patch: pytest.MonkeyPatch, version: str) -> Path:
    """Real Root metadata around synthetic pinned CLI DATA, not vendor approval."""
    binaries, homes, releases = root / "bin", root / "home", root / "releases"
    release = releases / "fixture-v1"
    binary = binaries / "claude_cli/2.1.292/bin/claude"
    binary.parent.mkdir(parents=True)
    binary.write_bytes(
        (
            '#!/bin/sh\n[ "$#" -eq 1 ] && [ "$1" = "--version" ] || exit 64\n'
            f"printf '%s\\n' '{version} (Claude Code)'\n"
        ).encode("ascii")
    )
    binary.chmod(0o555)
    table = release / "trader_safebox/attestd/data/deciders.toml"
    table.parent.mkdir(parents=True)
    home = homes / "claude"
    home.mkdir(parents=True)
    for path in root.rglob("*"):
        if path.is_dir():
            path.chmod(0o755)
    os.chown(home, 1101, 1101)
    home.chmod(0o700)
    # Preserve the table semantics, changing only synthetic fixture paths/pin.
    raw = Path("src/trader_safebox/attestd/data/deciders.toml").read_bytes()
    raw = raw.replace(b"/data/bin/", str(binaries).encode("ascii") + b"/")
    digest = policy.tree_sha256(binary.parent.parent)
    raw = raw.replace(b'tree_sha256 = ""', b'tree_sha256 = "' + digest.encode("ascii") + b'"', 1)
    table.write_bytes(raw)
    table.chmod(0o444)
    receipt = {
        "format": 1,
        "sv": release.name,
        "seq": 1,
        "bundle_sha256": "b" * 64,
        "table_sha256": hashlib.sha256(raw).hexdigest(),
    }
    (release / "root.trust.json").write_bytes(startup._canonical(receipt))
    (release / "root.trust.json").chmod(0o444)
    patch.setattr(policy, "_RELEASE_ROOT", releases)
    patch.setattr(policy, "_BIN_ROOT", binaries)
    patch.setattr(policy, "_HOME_ROOT", homes)
    patch.setattr(startup, "OBSERVATIONS", root / "observations")
    patch.setattr(startup, "HELPER_SOCKET", root / "helper.sock")
    return release


def _native_serve(
    listener: socket.socket, read_fd: int, write_fd: int, release: Path, calls: Path
) -> NoReturn:
    """One actual helper leaf; no mocked peer, spawn, output or terminal receipt."""
    try:
        os.close(read_fd)
        helper._close_except({0, 1, 2, listener.fileno(), write_fd})
        connection, _address = listener.accept()
        peer = struct.unpack("3i", connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
        assert peer[0] > 0
        assert peer[1:] == (1120, 1120)
        listener.close()
        result = helper.serve_connection(
            connection,
            policy=policy.RootPolicy.from_paths(release),
            clock=helper.MonotonicClock(),
            run_root=calls,
            request_timeout_ms=5000,
        )
        assert type(result) is helper.Exit
        assert (result.reason, result.wait_status, result.cleanup, result.protocol_version) == (
            "EXITED",
            0,
            "COMPLETE",
            1,
        )
        proof = startup._canonical(
            {
                "peer_pid": peer[0],
                "peer_uid": peer[1],
                "peer_gid": peer[2],
                "helper_pid": os.getpid(),
                "helper_uid": os.getuid(),
                "reason": result.reason,
                "wait_status": result.wait_status,
                "cleanup": result.cleanup,
            }
        )
        startup._write_all(write_fd, proof)
    except BaseException:  # noqa: BLE001 -- Fork child cannot return into the test runner.
        os._exit(71)
    os._exit(0)


def _native_observe(release: Path, root: Path, version: str) -> None:
    if version == "2.1.292":
        observed = startup.observe_version(
            release,
            "claude_cli",
            timeout_ms=5000,
            frame_timeout_ms=5000,
            cleanup_timeout_ms=5000,
        )
        data = json.loads(observed.read_bytes())
        assert data["cli_version"] == version
        assert data["tree_pin_sha256"] == data["tree_sha256"]
        assert "model" not in data
    else:
        with pytest.raises(startup.StartupHeldError, match="CLI_VERSION_MISMATCH"):
            startup.observe_version(
                release,
                "claude_cli",
                timeout_ms=5000,
                frame_timeout_ms=5000,
                cleanup_timeout_ms=5000,
            )
        assert not (root / "observations/claude_cli.json").exists()


def _native_proof(read_fd: int, pid: int) -> dict[str, object]:
    value: object = json.loads(os.read(read_fd, 4096))
    assert type(value) is dict
    proof = cast("dict[str, object]", value)
    assert proof["helper_pid"] == pid
    assert proof["helper_uid"] == 0
    assert proof["peer_uid"] == proof["peer_gid"] == 1120
    assert proof["peer_pid"] != pid
    assert proof["peer_pid"] != os.getpid()
    assert proof["cleanup"] == "COMPLETE"
    assert proof["wait_status"] == 0
    assert proof["reason"] == "EXITED"
    return proof


def _native_case(root: Path, version: str) -> dict[str, object]:
    with pytest.MonkeyPatch.context() as patch:
        release = _native_fixture(root, patch, version)
        calls = root / "calls"
        calls.mkdir(mode=0o711)
        calls.chmod(0o711)
        endpoint = root / "helper.sock"
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM | socket.SOCK_CLOEXEC) as listener:
            listener.bind(str(endpoint))
            os.chown(endpoint, 0, 1120)
            endpoint.chmod(0o660)
            listener.listen(1)
            entry = endpoint.lstat()
            assert stat.S_ISSOCK(entry.st_mode)
            assert (entry.st_uid, entry.st_gid) == (0, 1120)
            assert stat.S_IMODE(entry.st_mode) == 0o660
            read_fd, write_fd = os.pipe2(os.O_CLOEXEC)
            try:
                pid = os.fork()
            except BaseException:
                listener.close()
                os.close(read_fd)
                os.close(write_fd)
                raise
            if pid == 0:
                _native_serve(listener, read_fd, write_fd, release, calls)
        listener.close()
        os.close(write_fd)
        pidfd = None
        reaped = False
        try:
            pidfd = os.pidfd_open(pid)
            _native_observe(release, root, version)
            assert select.select([pidfd], [], [], 5)[0] == [pidfd]
            waited, status = os.waitpid(pid, 0)
            reaped = True
            assert waited == pid
            assert status == 0
            proof = _native_proof(read_fd, pid)
            assert not list(calls.iterdir())
            assert not startup.pending_children()
            return {"case": "observed" if version == "2.1.292" else "mismatch-held", **proof}
        finally:
            if not reaped:
                os.kill(pid, signal.SIGKILL)
                os.waitpid(pid, 0)
            if pidfd is not None:
                os.close(pidfd)
            os.close(read_fd)
            endpoint.unlink()


def _native_model_free_version_control() -> None:
    """Explicit real Root/Linux synthetic-CLI control, never ordinary pytest credit."""
    if sys.platform != "linux" or os.getresuid() != (0, 0, 0):
        raise RuntimeError("ROOT_VERSION_INFRA: actual Linux Root required")
    assert not startup.pending_children()
    root = Path(tempfile.mkdtemp(prefix="brain-version-fixture-", dir="/run"))
    root.chmod(0o755)
    try:
        cases = []
        for index, version in enumerate(("2.1.292", "99.0.0")):
            directory = root / str(index)
            directory.mkdir(mode=0o755)
            directory.chmod(0o755)
            cases.append(_native_case(directory, version))
    finally:
        shutil.rmtree(root)
    assert not root.exists()
    assert not startup.pending_children()
    assert {case["case"] for case in cases} == {"observed", "mismatch-held"}
    sys.stdout.write(
        "BRAIN_MODEL_FREE_VERSION_PROOF "
        + json.dumps(
            {
                "status": "NATIVE_ROOT_VERSION_PASS",
                "root_uid": os.getuid(),
                "cases": cases,
                "fixture_removed": True,
                "provider_acceptance": False,
            },
            sort_keys=True,
        )
        + "\n"
    )
