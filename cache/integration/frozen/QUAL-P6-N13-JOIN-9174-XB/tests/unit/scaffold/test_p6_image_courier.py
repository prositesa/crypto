"""The closed public image courier binds real wheel validation and source bytes."""

from __future__ import annotations

import hashlib
import io
import json
import tarfile
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest
from deploy.router import release_manifest as verifier
from scripts import linux_gate as gate
from scripts.deploy import build_image_context as context
from scripts.deploy import build_sbox_bootstrap as builder

from tests.unit.deploy.test_bundle import wheel
from tests.unit.deploy.test_image_context import WHEEL_NAMES, synthetic_lock

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path
    from types import ModuleType


def _blob(data: bytes) -> str:
    return hashlib.sha1(
        b"blob " + str(len(data)).encode("ascii") + b"\0" + data, usedforsecurity=False
    ).hexdigest()


def _pack(path: Path, source: Mapping[str, bytes]) -> None:
    rows = {"work/" + name: data for name, data in source.items()} | {gate.ROUTER_JOB: b"{}"}
    directories = {
        "/".join(name.split("/")[:i]) for name in rows for i in range(1, len(name.split("/")))
    }
    with tarfile.open(path, "w:gz") as archive:
        for name in sorted(directories):
            archive.addfile(gate._tar_member(name, directory=True))
        for name, data in sorted(rows.items()):
            archive.addfile(gate._tar_member(name, size=len(data)), io.BytesIO(data))


@pytest.fixture
def cohort(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Path, Path, Path, gate._PublicSource, dict[str, bytes]]:
    wheels = {name: wheel(name, payload={"public.data": b"fixture"}) for name in WHEEL_NAMES}
    lock = synthetic_lock(wheels)
    source = {
        "deps/locks/safebox.lock": lock,
        "deploy/router/release_manifest.py": b"# captured manifest\n",
        "scripts/deploy/build_sbox_bootstrap.py": b"# captured builder\n",
        "scripts/deploy/build_image_context.py": b"# captured context\n",
    }
    public = tuple((name, "100644", _blob(data)) for name, data in sorted(source.items()))
    sealed = gate._PublicSource("a" * 40, "b" * 40, public, public, b"index", b"")
    monkeypatch.setattr(gate, "_public_source_metadata", lambda **_kwargs: sealed)
    monkeypatch.setattr(context, "SAFEBOX_LOCK_SHA256", hashlib.sha256(lock).hexdigest())
    monkeypatch.setattr(
        gate,
        "_ROLE_ARM_WHEELS",
        {name: hashlib.sha256(data).hexdigest() for name, data in wheels.items()},
    )
    helpers: dict[str, ModuleType] = {
        "deploy/router/release_manifest.py": verifier,
        "scripts/deploy/build_sbox_bootstrap.py": builder,
        "scripts/deploy/build_image_context.py": context,
    }
    monkeypatch.setattr(gate, "_role_captured_helper", lambda name, _data, **_kwargs: helpers[name])
    engine = {
        "docker-29.10.1.tgz": b"public engine",
        "buildx-v0.39.1.linux-arm64": b"public buildx",
    }
    monkeypatch.setattr(
        gate,
        "_P6_ENGINE_PUBLIC",
        {name: (len(data), hashlib.sha256(data).hexdigest()) for name, data in engine.items()},
    )
    cache = tmp_path / "cache"
    house = cache / "integration/p6-image-public-inputs-01a23026-r2/wheels"
    house.mkdir(parents=True)
    for name, data in wheels.items():
        (house / name).write_bytes(data)
    binaries = cache / "integration/p6-engine-public-01a23026"
    binaries.mkdir(parents=True)
    for name, data in engine.items():
        (binaries / name).write_bytes(data)
    pack = tmp_path / "snapshot.tar.gz"
    _pack(pack, source)
    staging = tmp_path / "courier"
    staging.mkdir()
    return staging, pack, cache, sealed, source


def test_closed_courier_preserves_source_and_actual_locked_wheel_bytes(
    cohort: tuple[Path, Path, Path, gate._PublicSource, dict[str, bytes]],
) -> None:
    staging, pack, cache, sealed, source = cohort
    receipt = gate._p6_image_courier(staging, pack, cache, sealed, source)
    manifest = json.loads((staging / "role-payload.json").read_bytes())
    binding = json.loads((staging / "binding.json").read_bytes())
    assert receipt["head"] == manifest["head"] == sealed.head
    assert manifest["source_files"] == {
        name: hashlib.sha256(data).hexdigest() for name, data in source.items()
    }
    assert binding["payload"] == manifest["artifacts"]
    assert (
        receipt["binding_sha256"]
        == hashlib.sha256((staging / "binding.json").read_bytes()).hexdigest()
    )
    with tarfile.open(staging / "payload.tar.gz", "r:gz") as archive:
        assert set(archive.getnames()) == set(WHEEL_NAMES) | {
            "docker-29.10.1.tgz",
            "buildx-v0.39.1.linux-arm64",
            "p6-image-case.json",
        }
        for member in archive:
            data = archive.extractfile(member)
            assert data is not None
            body = data.read()
            assert binding["payload"][member.name] == {
                "size": len(body),
                "sha256": hashlib.sha256(body).hexdigest(),
            }


@pytest.mark.parametrize("change", ["missing", "extra", "tamper"])
def test_courier_refuses_changed_wheelhouse(
    cohort: tuple[Path, Path, Path, gate._PublicSource, dict[str, bytes]],
    change: str,
) -> None:
    staging, pack, cache, sealed, source = cohort
    house = cache / "integration/p6-image-public-inputs-01a23026-r2/wheels"
    if change == "missing":
        (house / WHEEL_NAMES[0]).unlink()
    elif change == "extra":
        (house / "extra.whl").write_bytes(b"unapproved")
    else:
        (house / WHEEL_NAMES[0]).write_bytes(b"tampered")
    with pytest.raises(gate.InfraError):
        gate._p6_image_courier(staging, pack, cache, sealed, source)


def test_courier_refuses_captured_content_not_matching_sealed_git_object(
    cohort: tuple[Path, Path, Path, gate._PublicSource, dict[str, bytes]],
) -> None:
    staging, pack, cache, sealed, source = cohort
    source = dict(source)
    source["deps/locks/safebox.lock"] += b"# modified\n"
    _pack(pack, source)
    with pytest.raises(gate.InfraError, match="Git object changed"):
        gate._p6_image_courier(staging, pack, cache, sealed, source)


def test_courier_refuses_new_git_lock_even_when_the_pack_and_head_agree(
    cohort: tuple[Path, Path, Path, gate._PublicSource, dict[str, bytes]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    staging, pack, cache, sealed, source = cohort
    source = dict(source)
    source["deps/locks/safebox.lock"] += b"# changed lock\n"
    public = tuple((name, "100644", _blob(data)) for name, data in sorted(source.items()))
    sealed = replace(sealed, rows=public, public=public)
    monkeypatch.setattr(gate, "_public_source_metadata", lambda **_kwargs: sealed)
    _pack(pack, source)
    with pytest.raises(gate.InfraError, match="locked wheel closure refused"):
        gate._p6_image_courier(staging, pack, cache, sealed, source)


def test_courier_refuses_git_metadata_change(
    cohort: tuple[Path, Path, Path, gate._PublicSource, dict[str, bytes]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    staging, pack, cache, sealed, source = cohort
    monkeypatch.setattr(
        gate, "_public_source_metadata", lambda **_kwargs: replace(sealed, head="c" * 40)
    )
    with pytest.raises(gate.InfraError, match="captured source changed"):
        gate._p6_image_courier(staging, pack, cache, sealed, source)
