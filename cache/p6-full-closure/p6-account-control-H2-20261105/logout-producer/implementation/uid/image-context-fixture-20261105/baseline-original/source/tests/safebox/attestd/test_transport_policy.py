"""Policy DATA tests and explicit native custody controls over owned fixtures.

The ordinary cohort is actual UID1000. Supplemental --root-policy creates ONLY
its own /run/brain-transport-policy-fixture-* tree, checks actual root custody,
and forks an actual UID1120 reader. No synthetic uid/stat or provider operation
is used. Neither cohort supplies missing RuntimeInputs ports or phase acceptance.
"""

from __future__ import annotations

import hashlib
import inspect
import json
import os
import sys
import tempfile
from contextlib import contextmanager
from dataclasses import FrozenInstanceError, asdict
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from trader_safebox.attestd import transport_policy as owner
from trader_safebox.vault.clock import SystemClock

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

_DATA: dict[str, object] = {
    "format": "brain.runtime-policy.v1",
    "core_frame_timeout_ms": 5000,
    "attest_exchange_timeout_ms": 300000,
    "cancel_timeout_ms": 30000,
    "control_queue_size": 32,
    "observation_max_age_ms": 300000,
    "attestd_frame_timeout_ms": 5000,
    "helper_cleanup_timeout_ms": 120000,
    "version_timeout_ms": 10000,
    "version_frame_timeout_ms": 5000,
    "version_cleanup_timeout_ms": 120000,
}
_NAMES = tuple(name for name in _DATA if name != "format")
_BOUNDED = (
    "attestd_frame_timeout_ms",
    "helper_cleanup_timeout_ms",
    "version_timeout_ms",
    "version_frame_timeout_ms",
    "version_cleanup_timeout_ms",
)
_UNBOUNDED = tuple(name for name in _NAMES if name not in _BOUNDED)


def _document(**changed: object) -> bytes:
    """Pinned engineering-default DATA, never an approval/custody substitute."""
    values = {**_DATA, **changed}
    return (json.dumps(values, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")


def test_pure_data_codec_preserves_all_ten_fields_without_granting_custody() -> None:
    policy = owner.decode(_document())
    assert asdict(policy) == {name: _DATA[name] for name in _NAMES}
    assert type(policy) is owner.RuntimePolicyData
    assert not hasattr(policy, "policy_sha256")
    with pytest.raises(FrozenInstanceError):
        policy.cancel_timeout_ms = 1  # type: ignore[misc]


def test_production_reader_has_no_caller_path_defaults_or_runtime_ports() -> None:
    assert tuple(inspect.signature(owner.load).parameters) == ()
    assert Path("/run/brain/runtime-policy.json") == owner.PUBLIC_PATH
    assert not hasattr(owner, "defaults")
    assert tuple(owner.AttestdBudgets.__dataclass_fields__) == (
        "frame_timeout_ms",
        "helper_cleanup_timeout_ms",
        "policy_sha256",
    )


@pytest.mark.parametrize("field", _NAMES)
@pytest.mark.parametrize("value", [True, False, None, "1", 1.0, 0, -1, 2**63])
def test_every_integer_rejects_wrong_type_nonpositive_and_overflow(
    field: str, value: object
) -> None:
    with pytest.raises(owner.RuntimePolicyError):
        owner.decode(_document(**{field: value}))


@pytest.mark.parametrize("field", _BOUNDED)
def test_existing_helper_and_version_ceiling_is_preserved(field: str) -> None:
    assert getattr(owner.decode(_document(**{field: 300000})), field) == 300000
    with pytest.raises(owner.RuntimePolicyError):
        owner.decode(_document(**{field: 300001}))


@pytest.mark.parametrize("field", _UNBOUNDED)
def test_other_fields_use_actual_int64_limit_without_invented_human_caps(field: str) -> None:
    assert getattr(owner.decode(_document(**{field: 2**63 - 1})), field) == 2**63 - 1


@pytest.mark.parametrize("field", _NAMES)
def test_missing_field_is_not_filled_by_a_default(field: str) -> None:
    values = dict(_DATA)
    del values[field]
    with pytest.raises(owner.RuntimePolicyError):
        owner.decode(
            (json.dumps(values, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")
        )


@pytest.mark.parametrize("field", ["uid", "argv", "account", "model", "approval", "path", "env"])
def test_foreign_authority_or_execution_fields_are_never_accepted(field: str) -> None:
    with pytest.raises(owner.RuntimePolicyError):
        owner.decode(_document(**{field: 1}))


@pytest.mark.parametrize("value", [1, True, None, "brain.runtime-policy.v2"])
def test_format_is_exact_and_versioned(value: object) -> None:
    with pytest.raises(owner.RuntimePolicyError):
        owner.decode(_document(format=value))


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"{}\n",
        b"[]\n",
        b"null\n",
        b"x" * 4097,
        b"\xef\xbb\xbf" + _document(),
        _document().replace(b'"cancel_timeout_ms":30000', b'"cancel_timeout_ms":NaN'),
        _document().replace(b'"cancel_timeout_ms":30000', b'"cancel_timeout_ms":Infinity'),
        _document().replace(b'"format":', b'"format":"brain.runtime-policy.v1","format":'),
        _document().replace(b'"cancel_timeout_ms":30000', b'"cancel_timeout_ms":3e4'),
        _document().replace(b'"format":', b'"\\u0066ormat":'),
        _document().replace(b'"format":', b'"f\xfformat":'),
        _document().rstrip(b"\n"),
        _document() + b"\n",
        _document() + b" ",
        _document().replace(b":", b": "),
        _document().replace(b"\n", b"\r\n"),
        (json.dumps(_DATA, sort_keys=False, separators=(",", ":")) + "\n").encode("ascii"),
    ],
)
def test_malformed_duplicate_nonascii_and_noncanonical_bytes_are_refused(data: bytes) -> None:
    with pytest.raises(owner.RuntimePolicyError):
        owner.decode(data)


def test_actual_nonroot_owned_file_cannot_supply_production_budgets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert sys.platform == "linux"
    assert os.geteuid() == 1000
    path = tmp_path / "runtime-policy.json"
    path.write_bytes(_document())
    path.chmod(0o444)
    assert path.lstat().st_uid == os.geteuid()
    with pytest.raises(owner.RuntimePolicyError):
        owner._file(path.lstat())
    monkeypatch.setattr(owner, "PUBLIC_PATH", path)
    with pytest.raises(owner.RuntimePolicyError):
        owner.load()


def _require_root() -> None:
    if sys.platform != "linux" or os.getuid() != 0 or os.geteuid() != 0:
        raise owner.RuntimePolicyError("ROOT_FIXTURE_REQUIRES_ACTUAL_LINUX_ROOT")


def test_ordinary_cohort_cannot_run_the_root_custody_fixture() -> None:
    assert os.geteuid() == 1000
    with pytest.raises(owner.RuntimePolicyError):
        _require_root()


def _write(path: Path, data: bytes | None = None) -> None:
    path.write_bytes(_document() if data is None else data)
    os.chown(path, 0, 0, follow_symlinks=False)
    path.chmod(0o444)


@contextmanager
def _fixture() -> Iterator[Path]:
    _require_root()
    base = Path(tempfile.mkdtemp(prefix="brain-transport-policy-fixture-", dir="/run"))
    os.chown(base, 0, 0, follow_symlinks=False)
    base.chmod(0o711)
    identity = base.lstat()
    parent = base / "policy"
    parent.mkdir(mode=0o711)
    os.chown(parent, 0, 0, follow_symlinks=False)
    parent.chmod(0o711)
    path = parent / "runtime-policy.json"
    _write(path)
    try:
        with pytest.MonkeyPatch.context() as changes:
            changes.setattr(owner, "PUBLIC_PATH", path)
            yield path
    finally:
        actual = base.lstat()
        assert (actual.st_dev, actual.st_ino, actual.st_uid) == (
            identity.st_dev,
            identity.st_ino,
            0,
        )
        # Fixed owned names only; no recursive deletion or unknown-path cleanup.
        for directory in (base / "policy", base / "moved"):
            if directory.is_symlink():
                directory.unlink()
                continue
            if directory.exists():
                for name in ("runtime-policy.json", "other", "sibling"):
                    child = directory / name
                    if child.is_symlink() or child.exists():
                        if child.is_dir() and not child.is_symlink():
                            child.rmdir()
                        else:
                            child.unlink()
                directory.rmdir()
        base.rmdir()


def _assert_budgets() -> None:
    result = owner.load()
    assert result == owner.AttestdBudgets(5000, 120000, hashlib.sha256(_document()).hexdigest())
    with pytest.raises(FrozenInstanceError):
        result.frame_timeout_ms = 1  # type: ignore[misc]


def _actual_uid_reader(path: Path) -> None:
    child = os.fork()
    if child == 0:
        try:
            os.setgroups([])
            os.setresgid(1120, 1120, 1120)
            os.setresuid(1120, 1120, 1120)
            assert os.getresuid() == (1120, 1120, 1120)
            assert os.getresgid() == (1120, 1120, 1120)
            with pytest.raises(PermissionError):
                os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            _assert_budgets()
        except BaseException:  # noqa: BLE001 - fork child must never unwind root's fixture cleanup.
            os._exit(1)
        os._exit(0)
    _, status = os.waitpid(child, 0)
    assert os.WIFEXITED(status)
    assert os.WEXITSTATUS(status) == 0


def _during_read(path: Path, mutate: Callable[[Path], None], *, refused: bool) -> None:
    read = os.read
    changed = False

    def actual_read(descriptor: int, count: int) -> bytes:
        nonlocal changed
        data = read(descriptor, count)
        if not changed:
            changed = True
            mutate(path)
        return data

    with pytest.MonkeyPatch.context() as changes:
        changes.setattr(os, "read", actual_read)
        if refused:
            with pytest.raises(owner.RuntimePolicyError):
                owner.load()
        else:
            _assert_budgets()
    assert changed


def _replace_file(path: Path) -> None:
    other = path.parent / "other"
    _write(other)
    other.replace(path)


def _replace_parent(path: Path) -> None:
    parent = path.parent
    parent.rename(parent.with_name("moved"))
    parent.mkdir(mode=0o711)
    parent.chmod(0o711)
    _write(path)


def _write_and_restore_mtime(path: Path) -> None:
    before = path.lstat()
    # Retry actual writes only until the kernel reports a different ctime tick.
    # Keep the mutation bounded and preserve every metadata/refusal assertion.
    clock = SystemClock()
    deadline = clock.monotonic_ns() + 1_000_000_000
    while True:
        path.write_bytes(_document(cancel_timeout_ms=30001))
        os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))
        after = path.lstat()
        if after.st_ctime_ns != before.st_ctime_ns:
            break
        assert clock.monotonic_ns() < deadline
    assert after.st_size == before.st_size
    assert after.st_mtime_ns == before.st_mtime_ns
    assert after.st_ctime_ns != before.st_ctime_ns


def _native_bad_file(path: Path, kind: str) -> None:
    if kind == "uid":
        os.chown(path, 1000, 0, follow_symlinks=False)
    elif kind == "gid":
        os.chown(path, 0, 1110, follow_symlinks=False)
    elif kind == "mode":
        path.chmod(0o644)
    elif kind == "hardlink":
        os.link(path, path.parent / "other", follow_symlinks=False)
    elif kind == "symlink":
        path.rename(path.parent / "other")
        path.symlink_to("other")
    elif kind == "fifo":
        path.unlink()
        os.mkfifo(path, mode=0o444)
    elif kind == "size":
        _write(path, b"x" * (owner.MAX_BYTES + 1))
    elif kind == "missing":
        path.unlink()
    elif kind == "noncanonical":
        _write(path, _document().rstrip(b"\n"))
    else:
        raise AssertionError(kind)


def _native_bad_parent(path: Path, kind: str) -> None:
    if kind == "mode":
        path.parent.chmod(0o755)
    elif kind == "uid":
        os.chown(path.parent, 1000, 0, follow_symlinks=False)
    elif kind == "gid":
        os.chown(path.parent, 0, 1110, follow_symlinks=False)
    elif kind == "writable_ancestor":
        path.parent.parent.chmod(0o777)
    elif kind == "symlink":
        parent = path.parent
        parent.rename(parent.with_name("moved"))
        parent.symlink_to("moved", target_is_directory=True)
    else:
        raise AssertionError(kind)


def _root_policy() -> None:
    _require_root()
    controls: list[str] = []
    with _fixture() as path:
        _assert_budgets()
        _actual_uid_reader(path)
        controls.extend(("ROOT_PROTECTED_READ", "UID1120_OPATH_READ_WITHOUT_DIRECTORY_READ"))
        before = path.lstat()
        os.utime(path, ns=(1, before.st_mtime_ns))
        _assert_budgets()
        after = path.lstat()
        assert after.st_atime_ns != 1
        assert after.st_mtime_ns == before.st_mtime_ns
        controls.append("ACTUAL_READ_ATIME_CHANGE_ALLOWED")
    for kind in (
        "uid",
        "gid",
        "mode",
        "hardlink",
        "symlink",
        "fifo",
        "size",
        "missing",
        "noncanonical",
    ):
        with _fixture() as path:
            _native_bad_file(path, kind)
            with pytest.raises(owner.RuntimePolicyError):
                owner.load()
            controls.append("FILE_REFUSED_" + kind.upper())
    for kind in ("mode", "uid", "gid", "writable_ancestor", "symlink"):
        with _fixture() as path:
            _native_bad_parent(path, kind)
            with pytest.raises(owner.RuntimePolicyError):
                owner.load()
            controls.append("PARENT_REFUSED_" + kind.upper())
    for name, mutate in (
        ("SAME_BYTES_FILE_REPLACED", _replace_file),
        ("SAME_BYTES_PARENT_REPLACED", _replace_parent),
        ("WRITE_WITH_RESTORED_MTIME", _write_and_restore_mtime),
    ):
        with _fixture() as path:
            _during_read(path, mutate, refused=True)
            controls.append(name)
    with _fixture() as path:
        _during_read(path, lambda value: (value.parent / "sibling").mkdir(), refused=False)
        controls.append("ROOT_SIBLING_PARENT_METADATA_CHANGE_ALLOWED")
    print(  # noqa: T201 - explicit root/UID1120 kernel custody receipt, no runtime readiness.
        json.dumps(
            {"scope": "NATIVE_POLICY_CUSTODY_ONLY", "status": "PASS", "controls": controls},
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    if sys.argv[1:] != ["--root-policy"]:
        raise SystemExit("explicit native root policy mode required")
    _root_policy()
