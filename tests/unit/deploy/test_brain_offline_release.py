# Existing deploy controls are namespace tests, not a product package.
# ruff: noqa: INP001
"""Explicit development x86 ROOT qualification of the REAL offline release build.

Two separate native containers, both network=none, are the harness contract:
  python -I -B -m tests.unit.deploy.test_brain_offline_release --prepare-export /fixture/export
  python -I -B -m tests.unit.deploy.test_brain_offline_release --root-offline

The preparer reads ALL actual frozen MANIFEST rows and its exact lock rows. It
signs that complete USTAR with the PUBLIC RFC8032 test seed; no real key/vault or
confirmation is read/created. ROOT mounts its Linux-owned /fixture volume RO at
/run/brain-offline-export for the second container and the four locked x86 wheel
DATA files RO at /opt/wheels/safebox. This is not an ARM product/target acceptance.

Only test constants for local roots/actual IMAGE interpreter are patched. The
actual loader, RO check, OpenSSL signature, pin/highwater, install, pip hashes,
ownership, RECORD/closure and runtime identity checks are NOT patched. UID1120
is an actual setpriv exec of the installed venv. Missing production inputs must
still yield HELD78, never READY. All fixture and failure bytes stay under /run.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import platform
import secrets
import socket
import stat
import subprocess
import sys
import tarfile
from pathlib import Path
from typing import TYPE_CHECKING, Final

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from deploy.router import brain_release as owner
from tests.unit.scaffold.test_hypothesis import run_bounded

if TYPE_CHECKING:
    from collections.abc import Callable

_SOURCE: Final = Path(__file__).resolve().parents[3]
_EXPORT: Final = Path("/run/brain-offline-export/export")
_PREPARATION: Final = _EXPORT.parent / "preparation.json"
_SET_PRIV: Final = Path("/usr/bin/setpriv")
_PUBLIC_MODE: Final = 0o444
_PRIVATE_MODE: Final = 0o400
_DIRECTORY_MODE: Final = 0o755
_RUN_MODE: Final = 0o711
_PRIVATE_DIRECTORY: Final = 0o700
_EXPECTED_DEPENDENCIES: Final = 4
_SEED: Final = bytes.fromhex("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60")
_SKIPPED: Final = frozenset({"__pycache__", ".pytest_cache", ".ruff_cache", ".mypy_cache"})
_TREES: Final = ("src/trader_safebox", "tests/safebox", "tests/invariants")
# fmt: off
_WHEELS: Final = {
    "cffi-2.1.1-cp314-cp314-manylinux2014_x86_64.manylinux_2_17_x86_64.whl":
        "b0431303acaea1089ad4b3e9ce4e6518193def1118d4073ca848635ee4ea2e96",
    "cryptography-50.0.2-cp311-abi3-manylinux_2_34_x86_64.whl":
        "9dab55f57c74c3cad24c323bacbbd04be4705ba6eb0d92e920b1fc4837ed5079",
    "pycparser-3.0-py3-none-any.whl":
        "b727414169a36b7d524c1c3e31839a521725078d7b2ff038656844266160a992",
    "websockets-17.2-cp314-cp314-manylinux1_x86_64.manylinux_2_28_x86_64.manylinux_2_5_x86_64.whl":
        "42cbca10f82a8b2fb1536e8a0830ca6ceeb6bb3d8d64b766e0795369135654a8",
}
# fmt: on
_EXPORT_FILES: Final = (
    "release.tar",
    "MANIFEST.toml",
    "statement.json",
    "statement.sig",
    "approval_pub.pem",
    "approval.sha256",
)

# Only the root helper process remaps its OWN inherited listener copy, then
# execs the real setpriv. No preexec callback or parent fd3 overwrite is used.
_FD_EXEC: Final = """import os, sys
descriptor = int(sys.argv[1])
os.dup2(descriptor, 3, inheritable=True)
if descriptor != 3:
    os.close(descriptor)
os.execve(sys.argv[2], sys.argv[2:], {'PATH':'/usr/local/bin:/usr/bin:/bin','LANG':'C.UTF-8'})
"""
_CHILD: Final = """import importlib, importlib.metadata as metadata
import json, os, pathlib, sys
baseline = {name.split('.')[0] for name in sys.modules}
from trader_safebox.attestd import runtime
mode, release_text, listener_text, dependencies = sys.argv[1:]
release = pathlib.Path(release_text)
# Declared test LOCATION constants only. Actual module bytes, sys.prefix,
# interpreter/kernel inode, ownership, archive, manifest and privileges stay real.
runtime.RELEASE_ROOT = release.parent
runtime.LISTEN_PATH = pathlib.Path(listener_text)
if mode == 'startup':
    raise SystemExit(runtime.main(['--trusted-release', release_text, '--listen-fd', '3']))
assert mode == 'identity'
identity = runtime.release_identity(release)
package = pathlib.Path(runtime.__file__).parents[1]
modules = set()
for path in package.rglob('*.py'):
    parts = path.relative_to(package.parent).with_suffix('').parts
    modules.add('.'.join(parts[:-1] if parts[-1] == '__init__' else parts))
for name in sorted(modules):
    importlib.import_module(name)
added = {name.split('.')[0] for name in sys.modules} - baseline
assert not (added - set(sys.stdlib_module_names) - {'trader_safebox','cryptography','websockets'})
actual = {d.metadata['Name'].lower().replace('_','-'):d.version for d in metadata.distributions()}
assert actual == json.loads(dependencies)
assert len(list(metadata.distributions())) == len(actual) == 4
fields = dict(line.split(':',1)
    for line in pathlib.Path('/proc/self/status').read_text().splitlines() if ':' in line)
print(json.dumps({'path':str(identity.path),'sequence':identity.sequence,
    'bundle_sha256':identity.bundle_sha256,'table_sha256':identity.table_sha256,
    'executable':sys.executable,'prefix':sys.prefix,'base_prefix':sys.base_prefix,
    'uid':os.getresuid(),'gid':os.getresgid(),'groups':os.getgroups(),
    'isolated':sys.flags.isolated,'ignore_environment':sys.flags.ignore_environment,
    'optimize':sys.flags.optimize,
    'no_user_site':sys.flags.no_user_site,'dont_write_bytecode':sys.dont_write_bytecode,
    'kernel':{name:fields[name].strip()
        for name in ('CapEff','CapPrm','CapInh','CapAmb','CapBnd','NoNewPrivs')},
    'distributions':actual,'imported_package_modules':len(modules),
    'added_top_levels':sorted(added)},sort_keys=True))
"""


class OfflineFixtureError(ValueError):
    """A bounded test-control failure; the fixture is retained for ROOT diagnostics."""


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _new(path: Path, raw: bytes, mode: int) -> None:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, mode)
    try:
        with os.fdopen(descriptor, "wb", closefd=False) as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(descriptor)
        os.fchmod(descriptor, mode)
    finally:
        os.close(descriptor)


def _directory(path: Path, mode: int) -> None:
    path.mkdir(mode=mode)
    path.chmod(mode)


def _actual_files() -> tuple[dict[str, bytes], bytes]:
    manifest = (_SOURCE / owner.MANIFEST_PATH).read_bytes()
    expected = owner._manifest(manifest)
    found: set[str] = {owner.LOCK_PATH}
    for tree in _TREES:
        for path in (_SOURCE / tree).rglob("*"):
            if _SKIPPED.intersection(path.parts):
                continue
            if path.is_symlink():
                raise OfflineFixtureError("SOURCE_LINK_REFUSED")
            if path.is_file():
                found.add(path.relative_to(_SOURCE).as_posix())
    if found != expected.keys() | {owner.MANIFEST_PATH}:
        raise OfflineFixtureError("ACTUAL_MANIFEST_CLOSED_SET_MISMATCH")
    contents: dict[str, bytes] = {}
    for name, digest in expected.items():
        path = _SOURCE / name
        details = path.lstat()
        if (
            not stat.S_ISREG(details.st_mode)
            or details.st_nlink != 1
            or not path.resolve().is_relative_to(_SOURCE)
        ):
            raise OfflineFixtureError("SOURCE_ENTRY_REFUSED")
        raw = path.read_bytes()
        if len(raw) > owner.MAX_FILE_BYTES or _sha(raw) != digest:
            raise OfflineFixtureError("ACTUAL_MANIFEST_HASH_MISMATCH")
        contents[name] = raw
    contents[owner.MANIFEST_PATH] = manifest
    return contents, manifest


def _snapshot() -> tuple[owner.ExportSnapshot, dict[str, object]]:
    contents, manifest = _actual_files()
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w:", format=tarfile.USTAR_FORMAT) as archive:
        for name, raw in sorted(contents.items()):
            member = tarfile.TarInfo(name)
            member.size, member.mode, member.uid, member.gid, member.mtime = (
                len(raw),
                0o444,
                0,
                0,
                0,
            )
            archive.addfile(member, io.BytesIO(raw))
    archive_bytes = stream.getvalue()
    # Use the unchanged real parser to require full embedded/separate MANIFEST,
    # lock-row parity, all hashes and all archive bounds; no small sample archive.
    assert dict(owner._archive(archive_bytes, manifest)) == contents
    private = Ed25519PrivateKey.from_private_bytes(_SEED)
    public = private.public_key()
    der = public.public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo)
    statement = owner._canonical(
        {
            "sv": "offline-fixture-1",
            "bundle_sha256": _sha(archive_bytes),
            "seq": 1,
        }
    )
    snapshot = owner.ExportSnapshot(
        archive_bytes,
        manifest,
        statement,
        private.sign(statement),
        public.public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo),
        (_sha(der) + "\n").encode("ascii"),
    )
    verified = owner.verify_snapshot(snapshot)  # Real frozen OpenSSL verifier.
    return snapshot, {
        "archive_sha256": verified.bundle_sha256,
        "archive_bytes": len(archive_bytes),
        "manifest_sha256": _sha(manifest),
        "lock_sha256": _sha(contents[owner.LOCK_PATH]),
        "table_sha256": verified.table_sha256,
        "approval_sha256": _sha(der),
        "manifest_rows": len(contents) - 1,
        "package_files": sum(name.startswith("src/trader_safebox/") for name in contents),
        "all_files_sha256": {name: _sha(raw) for name, raw in sorted(contents.items())},
        "signer": "PUBLIC_RFC8032_FIXTURE_ONLY_NOT_CONFIRMED_RELEASE",
    }


def _prepare_export(output: Path) -> dict[str, object]:
    owner._root()  # Before source reads, output creation or key construction.
    snapshot, source = _snapshot()
    if not output.is_absolute() or output.exists() or not output.parent.is_dir():
        raise OfflineFixtureError("NEW_PREPARATION_DIRECTORY_REQUIRED")
    _directory(output, _DIRECTORY_MODE)
    for name, raw in zip(
        _EXPORT_FILES,
        (
            snapshot.archive,
            snapshot.manifest,
            snapshot.statement,
            snapshot.signature,
            snapshot.public_key_pem,
            snapshot.fingerprint,
        ),
        strict=True,
    ):
        _new(output / name, raw, _PUBLIC_MODE)
    report: dict[str, object] = {
        "status": "PREPARED_NOT_INSTALLED",
        "source": source,
        "output": str(output),
        "uid": os.getresuid(),
        "gid": os.getresgid(),
        "machine": platform.machine(),
        "inventory": [
            {
                "name": name,
                "size": (output / name).stat().st_size,
                "sha256": _sha((output / name).read_bytes()),
                "mode": oct(stat.S_IMODE((output / name).stat().st_mode)),
                "uid": (output / name).stat().st_uid,
                "nlink": (output / name).stat().st_nlink,
            }
            for name in _EXPORT_FILES
        ],
        "directory_mode": oct(stat.S_IMODE(output.stat().st_mode)),
        "interpreter_flags": {
            "isolated": sys.flags.isolated,
            "dont_write_bytecode": sys.dont_write_bytecode,
            "optimize": sys.flags.optimize,
        },
        "runtime_build": "UNRUN",
        "target_acceptance": "OPEN",
    }
    _new(output.parent / "preparation.json", owner._canonical(report), _PRIVATE_MODE)
    return report


def _wheel_inventory(lock: bytes) -> list[dict[str, object]]:
    owner._root_directory(owner.WHEEL_ROOT)
    descriptor = owner._directory_fd(owner.WHEEL_ROOT)
    try:
        if not os.fstatvfs(descriptor).f_flag & os.ST_RDONLY:
            raise OfflineFixtureError("ACTUAL_RO_WHEEL_VOLUME_REQUIRED")
    finally:
        os.close(descriptor)
    if {path.name for path in owner.WHEEL_ROOT.iterdir()} != _WHEELS.keys():
        raise OfflineFixtureError("EXACT_FOUR_X86_WHEELS_REQUIRED")
    locked = {
        digest for _version, hashes in owner._parsed_lock_rows(lock).values() for digest in hashes
    }
    inventory: list[dict[str, object]] = []
    for name, digest in _WHEELS.items():
        path = owner.WHEEL_ROOT / name
        owner._root_file(path)
        if (
            stat.S_IMODE(path.lstat().st_mode) != _PUBLIC_MODE
            or _sha(path.read_bytes()) != digest
            or digest not in locked
        ):
            raise OfflineFixtureError("LOCKED_WHEEL_DATA_MISMATCH")
        inventory.append({"name": name, "sha256": digest, "size": path.stat().st_size})
    assert len(inventory) == _EXPECTED_DEPENDENCIES
    return inventory


def _child(
    base: Path,
    release: owner.VerifiedRelease,
    image_python: Path,
    mode: str,
    dependencies: dict[str, str],
    listener: socket.socket | None = None,
) -> dict[str, object]:
    owner._root_file(_SET_PRIV, executable=True)
    socket_path = base / "run/attestd.sock"
    argv = [
        str(_SET_PRIV),
        "--reuid=1120",
        "--regid=1120",
        "--groups=1110",
        "--no-new-privs",
        "--bounding-set=-all",
        "--inh-caps=-all",
        "--ambient-caps=-all",
        "--",
        str(release.path / "venv/bin/python"),
        "-I",
        "-B",
        "-c",
        _CHILD,
        mode,
        str(release.path),
        str(socket_path),
        json.dumps(dependencies, sort_keys=True),
    ]
    descriptors: tuple[int, ...] = ()
    if listener is not None:
        descriptors = (listener.fileno(),)
        argv = [str(image_python), "-I", "-B", "-c", _FD_EXEC, str(listener.fileno()), *argv]
    try:
        result = run_bounded(
            argv,
            stdin=subprocess.DEVNULL,
            timeout_s=owner._VERIFY_TIMEOUT,
            cwd=Path("/"),
            env=owner._ENV,
            pass_fds=descriptors,
            text=False,
        )
    except subprocess.TimeoutExpired as error:
        _new(base / f"evidence/{mode}.stdout", error.stdout or b"", _PRIVATE_MODE)
        _new(base / f"evidence/{mode}.stderr", error.stderr or b"", _PRIVATE_MODE)
        _new(
            base / f"evidence/{mode}.json",
            owner._canonical(
                {
                    "argv": argv,
                    "returncode": None,
                    "timeout": True,
                }
            ),
            _PRIVATE_MODE,
        )
        raise OfflineFixtureError("ACTUAL_CHILD_TIMEOUT_OUTPUT_RETAINED") from None
    _new(base / f"evidence/{mode}.stdout", result.stdout, _PRIVATE_MODE)
    _new(base / f"evidence/{mode}.stderr", result.stderr, _PRIVATE_MODE)
    record: dict[str, object] = {
        "argv": argv,
        "returncode": result.returncode,
        "stdout_sha256": _sha(result.stdout),
        "stderr_sha256": _sha(result.stderr),
        "stdout_bytes": len(result.stdout),
        "stderr_bytes": len(result.stderr),
    }
    _new(base / f"evidence/{mode}.json", owner._canonical(record), _PRIVATE_MODE)
    if mode == "startup":
        if (
            result.returncode != 78
            or result.stdout
            or result.stderr != b"HELD_ATTESTD_TRUSTED_PRODUCERS_UNAVAILABLE\n"
        ):
            raise OfflineFixtureError("ACTUAL_MISSING_PRODUCER_STARTUP_NOT_HELD78")
        record["status"] = "EXPECTED_HELD78_NO_READY_NO_PROVIDER_CALL"
    else:
        if result.returncode != 0 or result.stderr:
            raise OfflineFixtureError("ACTUAL_INSTALLED_UID1120_IDENTITY_FAILED")
        measured: dict[str, object] = json.loads(result.stdout)
        assert measured["bundle_sha256"] == release.bundle_sha256
        assert measured["table_sha256"] == release.table_sha256
        assert measured["sequence"] == release.sequence
        assert measured["uid"] == [1120, 1120, 1120]
        assert measured["gid"] == [1120, 1120, 1120]
        assert measured["groups"] == [1110]
        assert (
            measured["isolated"] == measured["ignore_environment"] == measured["no_user_site"] == 1
        )
        assert measured["dont_write_bytecode"] is True
        assert measured["optimize"] == 0
        record["measurement"] = measured
    return record


def _root_offline() -> dict[str, object]:  # noqa: PLR0915 - one standalone fixture/receipt lifecycle.
    owner._root()  # Ordinary cohort must refuse before all fixture I/O.
    if (
        platform.machine() != "x86_64"
        or (sys.version_info.major, sys.version_info.minor) != (3, 14)
        or not sys.dont_write_bytecode
        or not sys.flags.isolated
        or sys.flags.optimize != 0
    ):
        raise OfflineFixtureError("NATIVE_X86_PY314_ISOLATED_B_COMMAND_REQUIRED")
    base = Path("/run") / ("brain-offline-fixture-" + secrets.token_hex(16))
    _directory(base, _DIRECTORY_MODE)
    for name, mode in (
        ("install", _DIRECTORY_MODE),
        ("brain", _PRIVATE_DIRECTORY),
        ("run", _RUN_MODE),
        ("evidence", _PRIVATE_DIRECTORY),
    ):
        _directory(base / name, mode)
    _directory(base / "brain/trust", _PRIVATE_DIRECTORY)
    image_python = Path(sys.executable).resolve(strict=True)
    patch = pytest.MonkeyPatch()
    for name, value in (
        ("SHARED_ROOT", _EXPORT),
        ("INSTALL_ROOT", base / "install"),
        ("TRUST_ROOT", base / "brain/trust"),
        ("IMAGE_PYTHON", image_python),
    ):
        patch.setattr(owner, name, value)
    controls: list[str] = []
    report: dict[str, object] = {
        "status": "FAIL",
        "scope": "DEVELOPMENT_NATIVE_X86_FULL_OFFLINE_RELEASE_ONLY",
        "retained_fixture": str(base),
        "controls": controls,
        "count": 0,
        "runtime_build": "UNRUN",
        "installed_uid1120_identity": "UNRUN",
        "full_startup": "OPEN",
        "source_test_sha256": _sha(Path(__file__).read_bytes()),
        "loader_sha256": _sha(Path(owner.__file__).read_bytes()),
        "machine": platform.machine(),
        "python": sys.version,
        "test_only_constant_changes": {
            "loader": {
                "SHARED_ROOT": str(_EXPORT),
                "INSTALL_ROOT": str(base / "install"),
                "TRUST_ROOT": str(base / "brain/trust"),
                "IMAGE_PYTHON": str(image_python),
            },
            "installed_child": {
                "RELEASE_ROOT": str(base / "install"),
                "LISTEN_PATH": str(base / "run/attestd.sock"),
            },
        },
        "remaining": [
            "ARM_P0_AND_TARGET_ACCEPTANCE",
            "SI5_HANDLER_FACTORY",
            "SI7_STORED_CHARTER",
            "SI9_CONFIRMED_EXPORT_AND_DB_SEQUENCE",
            "AUTHORITATIVE_ACCOUNT_BINDING",
            "TRUSTED_FINITE_RUNTIME_INPUTS_FACTORY",
            "FULL_PHASE6_GATES_REVIEW_RELEASE_DEPLOY",
        ],
        "loader_child_output": (
            "Frozen loader._run uses DEVNULL; unmodified. Failed stages retained."
        ),
    }

    def check(label: str, operation: Callable[[], None]) -> None:
        report["phase"] = label
        operation()
        controls.append(label)
        report["count"] = len(controls)

    try:
        report["phase"] = "actual-ro-export-source-wheel-parity"
        snapshot = owner.read_export()  # Actual open FD ST_RDONLY check.
        verified = owner.verify_snapshot(snapshot)  # Real original Ed25519+MANIFEST validation.
        source, manifest = _actual_files()
        assert dict(verified.contents) == source
        assert snapshot.manifest == manifest
        assert (
            json.loads(_PREPARATION.read_bytes())["source"]["archive_sha256"]
            == verified.bundle_sha256
        )
        report["source"] = {
            "archive_sha256": verified.bundle_sha256,
            "manifest_sha256": _sha(manifest),
            "lock_sha256": _sha(source[owner.LOCK_PATH]),
            "table_sha256": verified.table_sha256,
            "package_files": sum(name.startswith("src/trader_safebox/") for name in source),
            "manifest_rows": len(source) - 1,
        }
        report["wheels"] = _wheel_inventory(source[owner.LOCK_PATH])
        controls.append("actual-ro-export-source-wheel-parity")
        report["phase"] = "actual-load-offline-venv-install-freeze-record-check"
        release = owner.load_verified_release()
        report["runtime_build"] = "PASS_ACTUAL_FROZEN_LOADER"
        controls.append("actual-load-offline-venv-install-freeze-record-check")
        assert release.bundle_sha256 == verified.bundle_sha256
        assert release.sequence == 1
        assert release.table_sha256 == verified.table_sha256
        assert (base / "install/current").readlink() == Path(release.sv)
        assert (base / "brain/trust/approval.pin").read_bytes() == snapshot.fingerprint
        assert stat.S_IMODE((base / "brain/trust/approval.pin").stat().st_mode) == _PRIVATE_MODE
        dependencies = owner._dependencies(source[owner.LOCK_PATH])
        report["phase"] = "installed-venv-real-uid1120-identity-and-full-package-import-closure"
        report["identity"] = _child(base, release, image_python, "identity", dependencies)
        report["installed_uid1120_identity"] = "PASS"
        controls.append("installed-venv-real-uid1120-identity-and-full-package-import-closure")

        def restart() -> None:
            inode = (release.path / "venv/bin/python").stat().st_ino
            assert owner.load_verified_release() == release
            assert (release.path / "venv/bin/python").stat().st_ino == inode
            assert not list((base / "install").glob(".staging-*"))
            assert json.loads((base / "brain/trust/release.highwater").read_bytes())["seq"] == 1

        check("actual-same-generation-restart-revalidates-existing-runtime", restart)
        report["phase"] = "actual-installed-entrypoint-missing-producers-held78"
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
            listener.bind(str(base / "run/attestd.sock"))
            os.chown(base / "run/attestd.sock", 0, 1110)
            (base / "run/attestd.sock").chmod(0o660)
            listener.listen(16)
            report["startup"] = _child(
                base, release, image_python, "startup", dependencies, listener
            )
        report["full_startup"] = "EXPECTED_HELD78_ACTUAL_PRODUCERS_ABSENT_NO_READY"
        controls.append("actual-installed-entrypoint-missing-producers-held78")

        def installed_tamper() -> None:
            path = (
                release.path / "venv/lib/python3.14/site-packages/trader_safebox/attestd/runtime.py"
            )
            original = path.read_bytes()
            _new(base / "evidence/runtime.original", original, _PRIVATE_MODE)
            changed = original + b"\n# declared test fixture integrity mutation\n"
            path.chmod(0o600)
            path.write_bytes(changed)
            path.chmod(_PUBLIC_MODE)
            _new(base / "evidence/runtime.changed", changed, _PRIVATE_MODE)
            with pytest.raises(owner.ReleaseError):
                owner.load_verified_release()
            assert path.read_bytes() == changed  # failure bytes retained; no restore/waiver
            assert (base / "brain/trust/approval.pin").read_bytes() == snapshot.fingerprint
            assert json.loads((base / "brain/trust/release.highwater").read_bytes())["seq"] == 1

        check(
            "actual-installed-code-tamper-refused-original-and-failure-bytes-retained",
            installed_tamper,
        )
        report["count"] = len(controls)
        report["provider_calls"] = 0
        report["final_fixture_state"] = "INTENTIONALLY_TAMPERED_AND_HELD_AFTER_POSITIVE_CONTROLS"
        report["status"] = "PASS"
    except Exception as error:  # noqa: BLE001 - explicit root receipt preserves phase and all owned bytes.
        report["failure_type"] = type(error).__name__
        report["count"] = len(controls)
    finally:
        patch.undo()
        _new(base / "evidence/result.json", owner._canonical(report), _PRIVATE_MODE)
    return report


def test_root_offline_command_refuses_nonroot_before_any_fixture_io() -> None:
    assert os.geteuid() == 1000
    with pytest.raises(owner.ReleaseError, match="IMAGE root required"):
        _root_offline()


def test_prepare_export_refuses_nonroot_before_destination_creation(tmp_path: Path) -> None:
    assert os.geteuid() == 1000
    output = tmp_path / "export"
    with pytest.raises(owner.ReleaseError, match="IMAGE root required"):
        _prepare_export(output)
    assert not output.exists()


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--prepare-export":
        _result = _prepare_export(Path(sys.argv[2]))
    elif sys.argv[1:] == ["--root-offline"]:
        _result = _root_offline()
    else:
        raise SystemExit("explicit --prepare-export NEW_DIR or --root-offline required")
    print(json.dumps(_result, sort_keys=True))  # noqa: T201 - explicit native source-bound receipt.
    raise SystemExit(0 if _result["status"] in {"PASS", "PREPARED_NOT_INSTALLED"} else 1)
