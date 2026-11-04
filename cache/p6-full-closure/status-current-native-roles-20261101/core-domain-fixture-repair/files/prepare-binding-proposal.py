"""Prepare fresh closed inputs only; no Docker, execution or bootstrap body access."""

from __future__ import annotations

import argparse
import hashlib
import json
import stat
import zipfile
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
BASE = HERE.parent.parent.parent / "p6-pid-zero-repair1"
REFERENCE = (
    HERE.parents[2]
    / "claude-85437152/takeover/codex-p5-20261031/e17-native-admin-peer-v1/wrapper-v2"
)
HEAD = "3ab9010c517d5be1c150672814099ff463e48411"
BASE_MANIFEST = "1ad0f9612a1b27d97c7a40691c7d115d85d6695fded2774f995f7e92c32d628b"
BASE_ZIP = "900107df55fa1227163ebfebec48a9d0669a9a562d953f1bff3b0cb6a966a1f0"
EXCLUDED = "deploy/router/bootstrap.toml"
IMAGE = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
REFS = {
    "owned_context_resource.py": "378a1f91d4bc76145f46990da77bc54c56ab8dfd6fd928518bbac4f76a11b9e8",
    "container_driver.py": "99df0ec898a6f24f31d3cb6c97cfaeaf26033ac14e1b1b39b701a4c8b80275b3",
    "test_admin_native.py": "fdfd589f89ab4ce0c833af4dfd9263352d241e9c8ceef7e596750e70b63572cd",
}
# Filled from the role author's immutable READY before parent READY is sealed.
ROLE_PINS = {
    "native_status_roles.py": "e880c31912ef1eec9b285ca4b6ecc29e553dcac8561aa4c849472eedb6efaedb",
    "prepare_fixture.py": "7c35e1d69fe1f098aa1af607833f8ec7c08c0abe3dd6b76c473528d7b9176bdb",
    "core_domain_data.py": "d24d466ca72a325f5d8b22804c4a0f3ce161b89eee389a281faa59afcddf8686",
    "domain_judge.py": "01077a97493d7b3cd47be28c7fe2ac1f63166b9ef5a2ef5f7c5620a4ec172887",
}


def sha(path: Any) -> Any:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path: Any, value: Any) -> Any:
    path.write_bytes((json.dumps(value, sort_keys=True, indent=2) + "\n").encode("utf-8"))


def inventory(source: Any, expected: Any) -> Any:
    actual = []
    for path in source.rglob("*"):
        info = path.lstat()
        assert not path.is_symlink() and (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode))
        if stat.S_ISREG(info.st_mode):
            actual.append(path.relative_to(source).as_posix())
    assert set(actual) == set(expected) and len(actual) == len(expected)
    assert EXCLUDED not in actual  # Reject before hashing ANY body.
    return {name: sha(source / name) for name in expected}


def validate(projection: Any) -> Any:
    base_raw = (BASE / "manifest.json").read_bytes()
    assert hashlib.sha256(base_raw).hexdigest() == BASE_MANIFEST
    base = json.loads(base_raw)
    assert (base["head"], base["archive_sha256"], base["file_count"]) == (HEAD, BASE_ZIP, 2227)
    expected = {k: v for k, v in base["files"].items() if k != EXCLUDED}
    raw = (projection / "manifest.json").read_bytes()
    value = json.loads(raw)
    assert set(value) == {
        "format",
        "head",
        "base_manifest_sha256",
        "base_archive_sha256",
        "excluded",
        "file_count",
        "files",
    }
    assert value == {
        "format": "p6.status-role.projection.v1",
        "head": HEAD,
        "base_manifest_sha256": BASE_MANIFEST,
        "base_archive_sha256": BASE_ZIP,
        "excluded": [EXCLUDED],
        "file_count": 2226,
        "files": expected,
    }
    assert inventory(projection / "source", expected) == expected
    with zipfile.ZipFile(projection / "frozen.zip") as archive:
        entries = archive.infolist()
        assert len(entries) == len(expected) and len({e.filename for e in entries}) == len(expected)
        assert {e.filename for e in entries} == set(
            expected
        )  # Reject excluded/extra names before reading bodies.
        for entry in entries:
            assert not entry.is_dir() and not entry.flag_bits & 1
            assert not stat.S_ISLNK(entry.external_attr >> 16)
            assert 0 <= entry.file_size <= 64 * 1024**2
            assert hashlib.sha256(archive.read(entry)).hexdigest() == expected[entry.filename]
    return value, hashlib.sha256(raw).hexdigest(), sha(projection / "frozen.zip")


def main() -> Any:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--projection", type=Path, required=True)
    parser.add_argument("--bound", type=Path, required=True)
    args = parser.parse_args()
    assert type(ROLE_PINS) is dict and set(ROLE_PINS) == {
        "native_status_roles.py",
        "prepare_fixture.py",
        "core_domain_data.py",
        "domain_judge.py",
    }
    projection, bound = args.projection.resolve(strict=True), args.bound.resolve()
    assert not bound.exists() and bound.parent == HERE
    value, manifest_pin, archive_pin = validate(projection)
    sources = {
        "container_driver.py": HERE / "container_driver.py",
        "admin_container_reference.py": REFERENCE / "container_driver.py",
        "native_admin_reference.py": REFERENCE / "test_admin_native.py",
        **{name: HERE / "roles" / name for name in ROLE_PINS},
    }
    for name, pin in REFS.items():
        assert sha(REFERENCE / name) == pin
    for name, pin in ROLE_PINS.items():
        assert sha(sources[name]) == pin
    bound.mkdir()
    witness = bound / "witness"
    witness.mkdir()
    for name, path in sources.items():
        (witness / name).write_bytes(path.read_bytes())
    pins = {name: sha(witness / name) for name in sources}
    binding = {
        "format": "p6.status-roles.bound.v1",
        "manifest_sha256": manifest_pin,
        "head": HEAD,
        "archive_sha256": archive_pin,
        "file_count": 2226,
        "base_manifest_sha256": BASE_MANIFEST,
        "base_archive_sha256": BASE_ZIP,
        "excluded": [EXCLUDED],
        "instrumentation": pins,
    }
    save(witness / "binding.json", binding)
    pins["binding.json"] = sha(witness / "binding.json")
    host_pins = {name: sha(HERE / name) for name in ("runner.py", "judge.py", "prepare.py")}
    save(
        bound / "PREPARED.json",
        {
            "format": "p6.status-roles.prepared.v1",
            "projection": str(projection),
            "binding": binding,
            "witness_pins": pins,
            "host_pins": host_pins,
            "image": IMAGE,
            "resource_sha256": REFS["owned_context_resource.py"],
            "projection_only": True,
            "native_executed": False,
            "source": value["files"],
        },
    )
    assert validate(projection)[1:] == (manifest_pin, archive_pin)
    assert all(sha(witness / name) == pin for name, pin in pins.items())


if __name__ == "__main__":
    main()
