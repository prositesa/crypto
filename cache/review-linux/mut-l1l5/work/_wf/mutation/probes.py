"""Behaviour probes for the surviving mutants (review of L1-L5; not part of the tree).

Each probe exercises the protection a surviving mutant removes and exits 0 when the protection
works (the unmutated tree) and 1 when it does not. Run by the driver as a ``cmd`` mutant inside
the Linux runner (cwd /work, the tree installed editable):

    /opt/venv/bin/python /src/_wf/mutation/probes.py NAME
"""

import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, "/work")


def _stat_with(status: os.stat_result, **changes: int) -> os.stat_result:
    fields = list(status)
    names = ["st_mode", "st_ino", "st_dev", "st_nlink", "st_uid", "st_gid", "st_size",
             "st_atime", "st_mtime", "st_ctime"]
    for name, value in changes.items():
        fields[names.index(name)] = value
    return os.stat_result(fields)


def probe_identity_device() -> bool:
    """DatabaseFile.problems: the same inode number on another device is another file."""
    from trader.store import database_file
    from trader.store.database_file import resolve_database_file

    with tempfile.TemporaryDirectory(dir="/scratch") as tmp:
        path = Path(tmp) / "core.db"
        database = resolve_database_file(path, create=True)
        real_lstat = Path.lstat

        def other_device(self: Path) -> os.stat_result:
            status = real_lstat(self)
            if self == path:
                return _stat_with(status, st_dev=status.st_dev + 7)
            return status

        real_device = database_file._device_of_directory
        Path.lstat = other_device  # type: ignore[method-assign]
        database_file._device_of_directory = lambda d: real_device(d) + 7
        try:
            found = database.problems()
        finally:
            Path.lstat = real_lstat  # type: ignore[method-assign]
            database_file._device_of_directory = real_device
        print("problems:", found)
        return any("no longer the file" in item for item in found)


def probe_resolve_device() -> bool:
    """resolve_database_file: a file swapped for one with the same inode number on another
    device between the lstat and the final stat is refused."""
    from trader.store.database_file import resolve_database_file
    from trader.store.errors import StoreError

    with tempfile.TemporaryDirectory(dir="/scratch") as tmp:
        path = Path(tmp) / "core.db"
        resolve_database_file(path, create=True)
        real_stat = Path.stat

        def other_device(self: Path, *, follow_symlinks: bool = True) -> os.stat_result:
            status = real_stat(self, follow_symlinks=follow_symlinks)
            if self == path and follow_symlinks:
                return _stat_with(status, st_dev=status.st_dev + 7)
            return status

        Path.stat = other_device  # type: ignore[method-assign]
        try:
            resolve_database_file(path, create=False)
        except StoreError as exc:
            print("refused:", exc)
            return "replaced while being opened" in str(exc)
        finally:
            Path.stat = real_stat  # type: ignore[method-assign]
        print("accepted")
        return False


def probe_look_nofollow() -> bool:
    """A symbolic link on the sidecar name is never followed by the probe or the record read."""
    from trader.store.writer_lock import WriterLock, _read_holder
    from trader_domain.clock import ManualClock

    with tempfile.TemporaryDirectory(dir="/scratch") as tmp:
        database = Path(tmp) / "core.db"
        lock = WriterLock(database, ManualClock(1_700_000_000_000_000_000))
        lock.acquire()
        try:
            moved = lock.path.with_name("moved")
            lock.path.rename(moved)
            lock.path.symlink_to(moved)
            held = lock.verify_still_held()
            record = _read_holder(lock.path)
            print("verify_still_held through a link:", held, "record read through it:", record)
            return held is False and record is None
        finally:
            lock.release()


def probe_directory_bytes() -> bool:
    """check_directory counts BYTES against PATH_MAX: multi-byte text is not short text."""
    from trader.config.bootstrap import MAX_DIRECTORY_BYTES, check_directory

    segment = "é" * 120  # 240 bytes, within NAME_MAX
    text = "/" + "/".join([segment] * 17)
    print("chars", len(text), "bytes", len(text.encode()), "limit", MAX_DIRECTORY_BYTES)
    try:
        check_directory(text)
    except ValueError as exc:
        print("refused:", exc)
        return True
    print("accepted")
    return False


def _layout(tmp: Path):
    """A one-lock layout copied from the tree's requirements.lock pin of cryptography."""
    from scripts import lock as lockmod

    x86 = "9dab55f57c74c3cad24c323bacbbd04be4705ba6eb0d92e920b1fc4837ed5079"
    arm = "87e9ce85beb6b328ba370cc6e6aea483c92617b4c95b1d33a49297eb662bfb04"
    rows = [{"name": "cryptography", "version": "50.0.2", "wheels": [
        {"wheel": "cryptography-50.0.2-cp311-abi3-manylinux_2_34_x86_64.whl", "sha256": x86,
         "arch": "x86_64"},
        {"wheel": "cryptography-50.0.2-cp311-abi3-manylinux_2_34_aarch64.whl", "sha256": arm,
         "arch": "aarch64"},
    ]}]
    targets = {arch: {"image": "sha256:x", "python": "3.14.8", "pip": "26.2.1", "glibc": "2.41"}
               for arch in lockmod.ARCHES}
    return lockmod, x86, arm, rows, targets


def probe_manifest_hash_set() -> bool:
    """A lock that lost its aarch64 hash disagrees with a manifest that still lists it."""
    with tempfile.TemporaryDirectory(dir="/scratch") as tmp:
        root = Path(tmp)
        lockmod, x86, _arm, rows, targets = _layout(root)
        lock = root / "requirements.lock"
        lock.write_text(lockmod.render_lock(
            {"cryptography": lockmod.LockedPackage("cryptography", "50.0.2", (
                lockmod.Wheel("cryptography-50.0.2-cp311-abi3-manylinux_2_34_x86_64.whl", x86,
                              "x86_64"),))}, {}), encoding="utf-8")
        manifest = root / "lock-manifest.json"
        manifest.write_text(json.dumps({"targets": targets,
                                        "locks": {"requirements.lock": rows}}), encoding="utf-8")
        problems = lockmod.check_manifest(manifest, {"requirements.lock": lock})
        print("problems:", problems)
        return any("sha256 set differs" in p for p in problems)


def probe_cross_lock_hashes() -> bool:
    """verify: one version with two different hash sets in two lock files is a problem."""
    from scripts import lock as lockmod

    with tempfile.TemporaryDirectory(dir="/scratch") as tmp:
        root = Path(tmp)
        layout = lockmod.Layout(root)
        layout.group_lock_dir.mkdir(parents=True)
        body = "--only-binary=:all:\n--require-hashes\n"
        layout.runtime_lock.write_text(body + "x==1.0 --hash=sha256:" + "a" * 64 + "\n",
                                       encoding="utf-8")
        layout.dev_lock.write_text(body + "x==1.0 --hash=sha256:" + "b" * 64 + "\n",
                                   encoding="utf-8")
        lockmod.check_pyproject = lambda _p: []
        lockmod.check_manifest = lambda _m, _l: []
        problems = lockmod.verify(layout)
        print("problems:", problems)
        return any("disagrees" in p for p in problems)


def probe_duplicate_hash() -> bool:
    """parse_lock: the same hash twice for one pin is refused."""
    from scripts import lock as lockmod

    text = "--only-binary=:all:\n--require-hashes\nx==1.0 --hash=sha256:" + "a" * 64 + \
        " --hash=sha256:" + "a" * 64 + "\n"
    try:
        lockmod.parse_lock(text)
    except lockmod.LockError as exc:
        print("refused:", exc)
        return True
    print("accepted")
    return False


PROBES = {
    "identity_device": probe_identity_device,
    "resolve_device": probe_resolve_device,
    "look_nofollow": probe_look_nofollow,
    "directory_bytes": probe_directory_bytes,
    "manifest_hash_set": probe_manifest_hash_set,
    "cross_lock_hashes": probe_cross_lock_hashes,
    "duplicate_hash": probe_duplicate_hash,
}

if __name__ == "__main__":
    ok = PROBES[sys.argv[1]]()
    print("PROBE", sys.argv[1], "PROTECTED" if ok else "NOT PROTECTED")
    sys.exit(0 if ok else 1)
