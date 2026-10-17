"""Scratch (task L2): mutation checks, run INSIDE the runner container on the /work snapshot.

    python -I scripts/linux_gate.py run --label L2-mutation -- python -I /src/.cache/l2-scratch/mutate_l2.py

Each mutation edits one file of /work (the container's private copy), runs the L2 test files and
restores the file. A mutation is KILLED when pytest fails. The tree on the host is never touched.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

WORK = Path("/work")
DB = "src/trader/store/database_file.py"
VOL = "src/trader/store/volume.py"
STORE = "src/trader/store/store.py"
SETTINGS = "src/trader/store/settings.py"
TESTS = [
    "tests/unit/store/test_volume.py",
    "tests/unit/store/test_database_names.py",
    "tests/unit/store/test_database_aliases.py",
    "tests/unit/store/test_settings.py",
]

MUTATIONS = [
    ("M01 lstat symlink refusal removed", DB,
     "    if stat.S_ISLNK(status.st_mode):\n        raise StoreError(",
     "    if False:\n        raise StoreError("),
    ("M02 realpath equality removed", DB,
     "    if resolved != str(path):\n        raise StoreError(",
     "    if False:\n        raise StoreError("),
    ("M03 (st_dev, st_ino) identity check removed", DB,
     "    if (found.st_dev, found.st_ino) != (status.st_dev, status.st_ino):",
     "    if False:"),
    ("M04 st_nlink == 1 check removed in the resolver", DB,
     "    if status.st_nlink != 1:\n        raise StoreError(",
     "    if False:\n        raise StoreError("),
    ("M05 file st_dev == directory st_dev check removed in the resolver", DB,
     "    if directory_device != status.st_dev:\n        raise StoreError(",
     "    if False:\n        raise StoreError("),
    ("M06 O_EXCL dropped on create", DB,
     "os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW",
     "os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW"),
    ("M07 database created with the default mode 0777", DB,
     "fd = os.open(path, flags, DATABASE_FILE_MODE)",
     "fd = os.open(path, flags)"),
    ("M08 an existing database is opened and closed by the resolver", DB,
     "    status = _create_empty(path) if existing is None else existing",
     "    status = _create_empty(path) if existing is None else os.fstat(os.open(path, os.O_RDONLY | os.O_NONBLOCK))"),
    ("M09 unprintable-character rule removed from names", DB,
     "    bad = _unprintable(name)\n    if bad:",
     "    bad = _unprintable(name)\n    if False:"),
    ("M10 NAME_MAX boundary off by one", DB,
     "if len(encoded) + LONGEST_SIDECAR_SUFFIX > NAME_MAX:",
     "if len(encoded) + LONGEST_SIDECAR_SUFFIX >= NAME_MAX:"),
    ("M11 PATH_MAX boundary off by one", DB,
     "if len(encoded) + LONGEST_SIDECAR_SUFFIX >= PATH_MAX:",
     "if len(encoded) + LONGEST_SIDECAR_SUFFIX > PATH_MAX:"),
    ("M12 '..' segment rule removed", DB,
     "    if part == PARENT_SEGMENT:\n        return",
     "    if False:\n        return"),
    ("M13 encoding failure not caught", DB,
     "    except UnicodeEncodeError:\n        return None",
     "    except LookupError:\n        return None"),
    ("M14 problems(): resolved-path re-check removed", DB,
     "        if resolved != str(self.path):",
     "        if False:"),
    ("M15 problems(): symlink re-check removed", DB,
     "        if stat.S_ISLNK(status.st_mode):\n            found.append",
     "        if False:\n            found.append"),
    ("M16 problems(): bind-mount re-check removed", DB,
     "        if directory_device != status.st_dev:\n            found.append",
     "        if False:\n            found.append"),
    ("M17 mountinfo octal escapes not decoded", VOL,
     "    raw = MOUNTINFO_ESCAPE.sub(lambda match: bytes([int(match[1], OCTAL_BASE)]), field)",
     "    raw = field"),
    ("M18 mountinfo split with splitlines", VOL,
     "enumerate(text.split(b\"\\n\"), start=1)",
     "enumerate(text.splitlines(), start=1)"),
    ("M19 of two mounts on one point the first wins", VOL,
     "len(entry.mount_point) >= len(found.mount_point)",
     "len(entry.mount_point) > len(found.mount_point)"),
    ("M20 mount point matched as a string prefix, not by segment", VOL,
     "return path == mount_point or path.startswith(mount_point.rstrip(\"/\") + \"/\")",
     "return path.startswith(mount_point)"),
    ("M21 tmpfs accepted as a local disk", VOL,
     "    if file_system in LOCAL_DISK_FILE_SYSTEMS:\n        return None",
     "    if file_system in LOCAL_DISK_FILE_SYSTEMS or file_system == \"tmpfs\":\n        return None"),
    ("M22 fuse.* subtypes not recognised", VOL,
     "    if file_system.startswith(FUSE_SUBTYPE_PREFIX):",
     "    if False:"),
    ("M23 USB device graded PASS", VOL,
     "    if USB_DEVICE_MARKER in device_path:",
     "    if False:"),
    ("M24 unknown device graded PASS", VOL,
     "        return VolumeGrade.WARN, VOLUME_DEVICE_UNKNOWN_LABEL, unknown",
     "        return VolumeGrade.PASS, None, unknown"),
    ("M25 file bind mount (mount point == path) not refused", VOL,
     "    if entry.mount_point == resolved:",
     "    if False:"),
    ("M26 the spelled path judged instead of the resolved one", VOL,
     "    resolved = os.path.realpath(path)",
     "    resolved = str(path)"),
    ("M27 unreadable mount table read as empty", VOL,
     "        table = source.read_mount_table()\n    except OSError as exc:\n        raise StoreError(",
     "        table = source.read_mount_table()\n    except OSError as exc:\n        table = b\"\"\n    if False:\n        raise StoreError("),
    ("M28 btrfs fallback through /sys/class/block removed", VOL,
     "    if entry.source.startswith(DEVICE_DIRECTORY):",
     "    if False:"),
    ("M29 malformed device accepted", VOL,
     "        if not (colon and major.isdigit() and minor.isdigit()):",
     "        if not colon:"),
    ("M30 the Store ignores its injected mount source", STORE,
     "        return require_local_disk(path, self._mounts)",
     "        return require_local_disk(path)"),
    ("M31 the Store does not record the volume grade of a reader", STORE,
     "        self._volumes[database.key] = volume\n        return reader",
     "        return reader"),
    ("M32 settings skip the directory-part rules", SETTINGS,
     "problem = database_name_problem(value.name) or database_path_problem(value)",
     "problem = database_name_problem(value.name)"),
]


def run_tests(basetemp: str) -> tuple[int, list[str]]:
    report = Path(f"/scratch/{basetemp}.txt")
    try:
        done = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", f"--basetemp=/scratch/{basetemp}",
             "-o", "addopts=", "--strict-markers", "--import-mode=importlib", "-W", "error",
             *TESTS],
            cwd=WORK, capture_output=True, text=True, check=False, timeout=240,
        )
    except subprocess.TimeoutExpired:
        return 124, ["TIMEOUT (hung)"]
    report.write_text(done.stdout + done.stderr, encoding="utf-8")
    failed = [line.split(" ", 1)[1].split(" - ")[0] for line in done.stdout.splitlines()
              if line.startswith(("FAILED ", "ERROR "))]
    return done.returncode, failed


def main() -> int:
    code, failed = run_tests("baseline")
    results = {"baseline": {"exit": code, "failed": failed}}
    print(f"baseline exit {code} failed {failed}", flush=True)
    if code != 0:
        print(Path("/scratch/baseline.txt").read_text(encoding="utf-8")[-4000:])
        return 1
    survivors = 0
    for index, (name, relative, old, new) in enumerate(MUTATIONS):
        path = WORK / relative
        original = path.read_text(encoding="utf-8")
        if original.count(old) != 1:
            print(f"{name}: PATTERN NOT FOUND EXACTLY ONCE ({original.count(old)})", flush=True)
            survivors += 1
            continue
        path.write_text(original.replace(old, new), encoding="utf-8")
        try:
            code, failed = run_tests(f"m{index:02d}")
        finally:
            path.write_text(original, encoding="utf-8")
        verdict = "KILLED" if code != 0 else "SURVIVED"
        survivors += code == 0
        results[name] = {"exit": code, "failed": failed}
        print(f"{name}: {verdict} exit {code}; {len(failed)} failing: {failed[:4]}", flush=True)
    print("MUTATION-RESULTS " + json.dumps(results))
    print(f"survivors: {survivors} of {len(MUTATIONS)}")
    return 1 if survivors else 0


if __name__ == "__main__":
    os.environ.setdefault("HYPOTHESIS_PROFILE", "ci")
    raise SystemExit(main())
