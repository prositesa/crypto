"""Closed P6 IMAGE selection, bootstrap and owned readback controls."""

from __future__ import annotations

import ast
import hashlib
import json
import os
import stat
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from scripts import linux_gate as gate
from scripts import linux_si9_root_control as control

_RUN = "DIAG-P6-IMAGE-CONTROL--role-" + "a" * 32
_HEAD = "a" * 40
_IMAGE = "sha256:" + "b" * 64


def _bootstrap() -> dict[str, Any]:
    tree = ast.parse(gate._ROOT_ROLE_START)
    selected: list[ast.stmt] = [
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
        and node.name in {"path_ok", "image_payload_rows", "rows_ok"}
    ]
    assert len(selected) == 3

    def refuse() -> None:
        raise ValueError("refused")

    scope: dict[str, Any] = {"hashlib": hashlib, "re": __import__("re"), "refuse": refuse}
    program = compile(ast.Module(body=selected, type_ignores=[]), "<image-bootstrap>", "exec")
    exec(program, scope)  # noqa: S102 -- Actual fixed bootstrap, compiled first.
    return scope


@pytest.mark.parametrize("fault", ["none", "missing", "extra", "wheel", "engine"])
def test_bootstrap_admits_only_exact_image_payload(fault: str) -> None:
    scope = _bootstrap()
    rows = {
        name: {"size": size, "sha256": pin} for name, (size, pin) in gate._P6_ENGINE_PUBLIC.items()
    }
    rows.update({name: {"size": 1, "sha256": pin} for name, pin in gate._ROLE_ARM_WHEELS.items()})
    marker = b'{"case":"p6-native-image-build"}'
    rows["p6-image-case.json"] = {"size": len(marker), "sha256": hashlib.sha256(marker).hexdigest()}
    if fault == "missing":
        rows.pop("pycparser-3.0-py3-none-any.whl")
    elif fault == "extra":
        rows["extra.whl"] = {"size": 1, "sha256": "0" * 64}
    elif fault == "wheel":
        rows["pycparser-3.0-py3-none-any.whl"]["sha256"] = "0" * 64
    elif fault == "engine":
        rows["docker-29.10.1.tgz"]["size"] = 1
    binding = {"format": "linux-gate.role-bootstrap-binding.v1", "payload": rows}
    body = {"format": "linux-gate.p6-native-image-build-payload.v1", "artifacts": rows}
    if fault == "none":
        assert scope["image_payload_rows"](binding, body) is True
        scope["rows_ok"](rows, engine=True)
    else:
        with pytest.raises(ValueError, match="refused"):
            scope["image_payload_rows"](binding, body)


def test_image_case_is_only_b_on_test_without_pytest_arguments() -> None:
    assert gate.RouterJob("pytest", "B", (), "p6-native-image-build", "test").root_control == (
        "p6-native-image-build"
    )
    for leg, target in (("A", "test"), ("B", "test2"), ("B", "test3")):
        with pytest.raises(gate.UsageError):
            gate.RouterJob("pytest", leg, (), "p6-native-image-build", target)
    assert "p6-native-image-build" in gate._ROOT_ROLE_CASES
    assert gate._precondition_table(control.ROLE_PRECONDITIONS)["p6-native-image-build"] == {
        "container": {"TRADER_TEST"},
        "credentials": {"ROOT"},
    }


@pytest.mark.parametrize("fault", ["none", "symlink", "hardlink"])
def test_local_stream_readback_requires_original_regular_file(tmp_path: Path, fault: str) -> None:
    original = tmp_path / "original"
    original.write_bytes(b"public-image")
    target = tmp_path / "p6-image.tar"
    if fault == "symlink":
        target.symlink_to(original)
    elif fault == "hardlink":
        os.link(original, target)
    else:
        target.write_bytes(original.read_bytes())
    if fault == "none":
        assert gate._p6_image_local_hash(target, 1024) == (
            hashlib.sha256(b"public-image").hexdigest(),
            len(b"public-image"),
        )
    else:
        with pytest.raises((OSError, gate.InfraError)):
            gate._p6_image_local_hash(target, 1024)


@pytest.mark.parametrize("tamper", [False, True])
def test_owned_output_transfer_requires_actual_local_byte_readback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, tamper: bool
) -> None:
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    (run_dir / "namespace-census.json").write_bytes(b"public-census")
    cache = tmp_path / "cache"
    (cache / "integration").mkdir(parents=True)
    log = b"public build log"
    archive = b"public image bytes"
    row = {
        "name": "p6-image.tar",
        "size": len(archive),
        "sha256": hashlib.sha256(archive).hexdigest(),
    }
    partial = json.dumps(
        {"head": _HEAD, "image_id": _IMAGE, "archive": row}, sort_keys=True, separators=(",", ":")
    )
    observed = {
        "format": "linux-gate.p6-image-observation.v1",
        "run": _RUN,
        "dev": 5,
        "ino": 7,
        "logs": {
            "p6-image-build.log": {"size": len(log), "sha256": hashlib.sha256(log).hexdigest()}
        },
        "archive": {"stat": [1, 2, 3, 0, 0, 1, len(archive), 4, 5], "link": None},
        "partial": partial,
    }

    class Link:
        target = SimpleNamespace(host="root@test")

        def remote(self, _command: str, *, cwd: Path) -> tuple[int, str]:
            del cwd
            return 0, "P6-IMAGE-OBSERVATION " + json.dumps(observed)

        def copy(self, source: str, destination: str, *, cwd: Path) -> tuple[int, str]:
            data = log if source.endswith("p6-image-build.log") else archive
            if tamper and source.endswith("p6-image.tar"):
                data += b"changed"
            (cwd / destination.removeprefix("./")).write_bytes(data)
            return 0, ""

    link = Link()
    monkeypatch.setattr(gate, "router_target", lambda **_kwargs: link.target)
    monkeypatch.setattr(gate, "check_target", lambda *_args: None)
    monkeypatch.setattr(gate, "_root_role_cache", lambda: cache)
    if tamper:
        with pytest.raises(gate.InfraError, match="byte readback refused"):
            gate._p6_image_fetch(
                cast("gate.RouterLink", link), _RUN, {"dev": 5, "ino": 7}, run_dir, _HEAD
            )
        assert not (run_dir / "p6-image-transfer.json").exists()
    else:
        result = gate._p6_image_fetch(
            cast("gate.RouterLink", link), _RUN, {"dev": 5, "ino": 7}, run_dir, _HEAD
        )
        assert result["head"] == _HEAD
        assert Path(result["archive"]["path"]).read_bytes() == archive
        assert (run_dir / "p6-image-transfer.json").is_file()


@pytest.mark.parametrize("changed", [False, True])
def test_uncertain_prefix_is_copied_only_between_matching_source_observations(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, changed: bool
) -> None:
    log = b"public failure prefix"
    target = SimpleNamespace(host="root@test")

    class Link:
        calls = 0

        def __init__(self) -> None:
            self.target = target

        def remote(self, _command: str, *, cwd: Path) -> tuple[int, str]:
            del cwd
            self.calls += 1
            stamp = 6 if changed and self.calls == 2 else 5
            body = {
                "format": "linux-gate.p6-image-prefix-observation.v1",
                "run": _RUN,
                "dev": 5,
                "ino": 7,
                "namespace_removed": "UNPROVEN",
                "logs": {
                    "p6-image-build.log": {
                        "size": len(log),
                        "sha256": hashlib.sha256(log).hexdigest(),
                        "stat": [1, 2, stat.S_IFREG | 0o600, 0, 0, 1, len(log), stamp, stamp],
                    }
                },
            }
            return 0, "P6-IMAGE-PREFIX " + json.dumps(body)

        def copy(self, _source: str, destination: str, *, cwd: Path) -> tuple[int, str]:
            (cwd / destination.removeprefix("./")).write_bytes(log)
            return 0, ""

    link = Link()
    monkeypatch.setattr(gate, "router_target", lambda **_kwargs: target)
    monkeypatch.setattr(gate, "check_target", lambda *_args: None)
    if changed:
        with pytest.raises(gate.InfraError, match="changed during transfer"):
            gate._p6_image_fetch_prefix(
                cast("gate.RouterLink", link), _RUN, {"dev": 5, "ino": 7}, tmp_path, _HEAD
            )
        assert not (tmp_path / "p6-image-prefix-transfer.json").exists()
    else:
        gate._p6_image_fetch_prefix(
            cast("gate.RouterLink", link), _RUN, {"dev": 5, "ino": 7}, tmp_path, _HEAD
        )
        assert (tmp_path / "p6-image-prefix-build.log").read_bytes() == log
        record = json.loads(
            (tmp_path / "p6-image-prefix-transfer.json").read_text(encoding="utf-8")
        )
        assert record["namespace_removed"] == "UNPROVEN"


@pytest.mark.parametrize("prefix_fails", [False, True])
def test_image_readback_failure_retains_scope_and_original_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, prefix_fails: bool
) -> None:
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    source = {"public.py": b"public"}
    sealed = object()
    events: list[str] = []

    class Link:
        def remote(self, *_args: object, **_kwargs: object) -> tuple[int, str]:
            return 0, "public"

    def pack(_staging: Path, path: Path, *_args: object, **_kwargs: object) -> tuple[Any, Any, Any]:
        path.write_bytes(b"public-pack")
        return {}, sealed, source

    def failure(*_args: object) -> dict[str, Any]:
        raise gate.InfraError("actual image byte readback failed")

    def prefix(*_args: object) -> None:
        events.append("prefix")
        if prefix_fails:
            raise OSError("actual prefix read failed")

    monkeypatch.setattr(gate, "check_link", lambda *_args: None)
    monkeypatch.setattr(gate, "check_target", lambda *_args: None)
    monkeypatch.setattr(gate, "_p6_role_lock_preflight", lambda *_args: None)
    monkeypatch.setattr(gate, "_public_source_metadata", lambda **_kwargs: sealed)
    monkeypatch.setattr(gate, "_release_public_pack", pack)
    monkeypatch.setattr(gate, "_role_pack_inputs", lambda _path: (source, {}))
    monkeypatch.setattr(gate, "_public_source_bytes", lambda _sealed: source)
    monkeypatch.setattr(gate, "snapshot_files", lambda _root: [])
    monkeypatch.setattr(gate, "_role_git_bytes", lambda *_args: b"same")
    monkeypatch.setattr(gate, "remote_precondition_census", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(gate, "_root_role_upload", lambda *_args: None)
    monkeypatch.setattr(gate, "_root_role_stage_reply", lambda *_args: {"dev": 5, "ino": 7})
    monkeypatch.setattr(gate, "_root_role_fetch", lambda *_args: {})
    monkeypatch.setattr(gate, "_p6_image_fetch", failure)
    monkeypatch.setattr(gate, "_p6_image_fetch_prefix", prefix)
    monkeypatch.setattr(gate, "_root_role_host_cleanup", lambda *_args: events.append("cleanup"))
    monkeypatch.setattr(
        gate,
        "_role_courier_inputs",
        lambda *_args: {
            "binding_sha256": "a" * 64,
            "source_pack_sha256": hashlib.sha256(b"public-pack").hexdigest(),
            "head": _HEAD,
        },
    )
    job = gate.RouterJob("pytest", "B", (), "p6-native-image-build", "test")
    with pytest.raises(BaseExceptionGroup) as captured:
        gate._router_role_run(cast("gate.RouterLink", Link()), "IMAGE-CONTROL", job, run_dir)
    assert events == ["prefix"]
    assert "actual image byte readback failed" in repr(captured.value)
    assert "P6 image output readback is unconfirmed" in repr(captured.value)
    if prefix_fails:
        assert "actual prefix read failed" in repr(captured.value)
