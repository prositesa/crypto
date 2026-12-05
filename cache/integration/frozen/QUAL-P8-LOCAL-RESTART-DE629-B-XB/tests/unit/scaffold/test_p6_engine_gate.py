"""Closed native engine case, public courier, and non-qualifying fact judge."""

from __future__ import annotations

import ast
import hashlib
import io
import os
import re
import tarfile
from pathlib import Path
from typing import Any

import pytest
from scripts import linux_gate as gate
from scripts import linux_p6_engine_artifacts as artifacts


def test_engine_case_is_b_test_only_without_selectors() -> None:
    job = gate.RouterJob(
        "pytest", leg="B", target="test", root_control="p6-native-engine-prerequisite"
    )
    assert job.step == "root-control-p6-native-engine-prerequisite"
    for changes in (
        {"leg": "A", "target": "test"},
        {"leg": "B", "target": "test2"},
        {"leg": "B", "target": "test3"},
        {"leg": "B", "target": "test", "args": ("tests/unit",)},
    ):
        with pytest.raises(gate.UsageError):
            gate.RouterJob("pytest", root_control="p6-native-engine-prerequisite", **changes)


def test_courier_streams_exact_public_file_and_refuses_mutation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory = tmp_path / "integration/p6-engine-public-01a23026"
    directory.mkdir(parents=True)
    data = b"public engine fixture" * 1000
    name = "docker-29.10.1.tgz"
    path = directory / name
    path.write_bytes(data)
    pin = hashlib.sha256(data).hexdigest()
    monkeypatch.setattr(gate, "_P6_ENGINE_PUBLIC", {name: (len(data), pin)})
    memory = io.BytesIO()
    with tarfile.open(fileobj=memory, mode="w") as archive:
        gate._p6_engine_add_public(archive, tmp_path, name, len(data), pin)
    with tarfile.open(fileobj=io.BytesIO(memory.getvalue()), mode="r") as archive:
        reader = archive.extractfile(name)
        assert reader is not None
        assert reader.read() == data
    path.write_bytes(b"X" + data[1:])
    with (
        tarfile.open(fileobj=io.BytesIO(), mode="w") as archive,
        pytest.raises(gate.InfraError, match="digest refused"),
    ):
        gate._p6_engine_add_public(archive, tmp_path, name, len(data), pin)


def test_fence_checks_actual_owned_group_absence(tmp_path: Path) -> None:
    parent = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        info = os.fstat(parent)
        identity = (info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid)
        name = "p6-engine-" + "a" * 32
        gate._p6_owned_cgroup_absent(parent, name, identity)
        os.mkdir(name, dir_fd=parent)
        with pytest.raises(gate.InfraError, match="retirement unproved"):
            gate._p6_owned_cgroup_absent(parent, name, identity)
        os.rmdir(name, dir_fd=parent)
        gate._p6_owned_cgroup_absent(parent, name, identity)
    finally:
        os.close(parent)


def test_embedded_bootstrap_closes_large_exception_to_two_fixed_inputs() -> None:
    tree = ast.parse(gate._ROOT_ROLE_START)
    selected: list[ast.stmt] = [
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
        and node.name in {"path_ok", "engine_payload_rows", "rows_ok"}
    ]
    assert len(selected) == 3
    scope: dict[str, Any] = {"hashlib": hashlib, "re": re}

    def refuse() -> None:
        raise ValueError("refused")

    scope["refuse"] = refuse
    program = compile(ast.Module(body=selected, type_ignores=[]), "<engine-bootstrap>", "exec")
    exec(program, scope)  # noqa: S102 -- Actual protected bootstrap functions, compiled first.
    marker = b'{"case":"p6-native-engine-prerequisite"}'
    rows = {
        name: {"size": size, "sha256": pin} for name, (size, pin) in gate._P6_ENGINE_PUBLIC.items()
    }
    rows["p6-engine-case.json"] = {
        "size": len(marker),
        "sha256": hashlib.sha256(marker).hexdigest(),
    }
    binding = {"format": "linux-gate.role-bootstrap-binding.v1", "payload": rows}
    body = {"format": "linux-gate.p6-native-engine-prerequisite-payload.v1", "artifacts": rows}
    assert scope["engine_payload_rows"](binding, body) is True
    scope["rows_ok"](rows, engine=True)
    damaged = {name: dict(row) for name, row in rows.items()}
    original_size = damaged["docker-29.10.1.tgz"]["size"]
    assert type(original_size) is int
    damaged["docker-29.10.1.tgz"]["size"] = original_size + 1
    with pytest.raises(ValueError, match="refused"):
        scope["engine_payload_rows"](binding | {"payload": damaged}, body | {"artifacts": damaged})
    with pytest.raises(ValueError, match="refused"):
        scope["rows_ok"](rows)
    assert artifacts._PINS["engine"] == gate._P6_ENGINE_PUBLIC["docker-29.10.1.tgz"]
    assert artifacts._PINS["buildx"] == gate._P6_ENGINE_PUBLIC["buildx-v0.39.1.linux-arm64"]


def _result() -> dict[str, Any]:
    scripts = Path(gate.ROOT) / "scripts"

    def pins(*names: str) -> dict[str, str]:
        return {name: hashlib.sha256((scripts / name).read_bytes()).hexdigest() for name in names}

    return {
        "machine": "aarch64",
        "complete": True,
        "root_control_source": pins("linux_gate.py", "linux_si9_root_control.py"),
        "steps": {name: {"exit": 0} for name in ("snapshot", "root-control", "snapshot-after")},
        "root_control": {
            "format": "linux-gate.root-control.p6-native-engine-prerequisite.v1",
            "case": "p6-native-engine-prerequisite",
            "source_sha256": pins(
                "linux_p6_capabilities.py",
                "linux_p6_engine_probe.py",
                "linux_p6_engine_artifacts.py",
            ),
            "root_uid": [0, 0, 0],
            "root_gid": [0, 0, 0],
            "machine": "aarch64",
            "python_version": "3.14.8",
            "observations": {
                "cleanup": "COMPLETE",
                "namespace_cleanup": "RETIRED_AFTER_OWNED_DESCENDANTS",
                "private_net": "CREATED",
                "private_cgroup": "CREATED",
                "cgroup_cleanup": {"status": "REMOVED"},
                "engine": "READY_ARM64",
                "bridge": "CREATED_INTERNAL_AND_REMOVED",
                "runtime": "NATIVE_FIXTURE_EXECUTED_AND_REMOVED",
                "driver": "overlay2/cgroupfs/2",
                "cgroup": {"state": "PRESENT", "readonly": False},
                "egress": {"state": "RESPONSE", "http_status": 200},
            },
        },
    }


@pytest.mark.parametrize(
    ("key", "bad"),
    [
        ("cleanup", "DEBT"),
        ("private_cgroup", "REFUSED"),
        ("engine", "REFUSED"),
        ("bridge", "NOT_ATTEMPTED"),
        ("runtime", "NOT_ATTEMPTED"),
        ("driver", "vfs/systemd/2"),
    ],
)
def test_incomplete_observations_do_not_become_green(key: str, bad: str) -> None:
    result = _result()
    assert gate.p6_native_engine_prerequisite_findings(result) == []
    result["root_control"]["observations"][key] = bad
    assert gate.p6_native_engine_prerequisite_findings(result)


def test_vfs_is_accepted_only_with_the_original_complete_native_observations() -> None:
    result = _result()
    facts = result["root_control"]["observations"]
    facts["driver"] = "vfs/cgroupfs/2"
    assert gate.p6_native_engine_prerequisite_findings(result) == []
    facts["runtime"] = "NOT_ATTEMPTED"
    assert gate.p6_native_engine_prerequisite_findings(result)
    facts["runtime"] = "NATIVE_FIXTURE_EXECUTED_AND_REMOVED"
    facts["driver"] = "vfs/cgroupfs/1"
    assert gate.p6_native_engine_prerequisite_findings(result)
