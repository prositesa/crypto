"""Mutation run of the Store (review of Linux port L2/L3). Runs inside the runner container after the
gate's snapshot and offline install (cwd /work, the writable snapshot). Each mutant is applied to
/work only, the Store tests run (stop at the first failure), and the file is restored.

Usage: python -I mutate.py [IDS...]   (no ids: every mutant; then survivors are re-run wide, legs A+B)
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

WORK = Path("/work")
WL = "src/trader/store/writer_lock.py"
DF = "src/trader/store/database_file.py"
VO = "src/trader/store/volume.py"
CO = "src/trader/store/constants.py"
ST = "src/trader/store/store.py"
SE = "src/trader/store/settings.py"
T_WL = "tests/unit/store/test_writer_lock.py"
T_AL = "tests/unit/store/test_database_aliases.py"
T_NA = "tests/unit/store/test_database_names.py"
T_VO = "tests/unit/store/test_volume.py"
STORE = "tests/unit/store"
WIDE = ["tests/unit/store", "tests/unit/ctl", "tests/unit/config", "tests/unit/scaffold/test_hypothesis.py"]

# (id, file, [(old, new, count)], first test file, what it breaks)
M = [
    ("WL01", WL, [("fcntl.flock(", "fcntl.lockf(", 5)], T_WL, "lockf instead of flock everywhere (plan L3)"),
    ("WL02", WL, [("                fcntl.flock(fd, _EXCLUSIVE)\n", "                fcntl.lockf(fd, _EXCLUSIVE)\n", 1)], T_WL, "lockf for the acquisition only"),
    ("WL03", WL, [("_SIDECAR_FLAGS = os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC", "_SIDECAR_FLAGS = os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW", 1)], T_WL, "O_CLOEXEC dropped (plan L3)"),
    ("WL04", WL, [("    return fd\n\n\ndef _identity", "    os.set_inheritable(fd, True)\n    return fd\n\n\ndef _identity", 1)], T_WL, "sidecar fd made inheritable"),
    ("WL05", WL, [("_SIDECAR_FLAGS = os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC", "_SIDECAR_FLAGS = os.O_RDWR | os.O_CREAT | os.O_CLOEXEC", 1)], T_WL, "O_NOFOLLOW dropped on the sidecar"),
    ("WL06", CO, [("WRITER_LOCK_FILE_MODE: Final = 0o600", "WRITER_LOCK_FILE_MODE: Final = 0o644", 1)], T_WL, "sidecar created 0644"),
    ("WL07", WL, [("    if not stat.S_ISREG(mode):\n        os.close(fd)\n        raise StoreError(StoreRefusal.PATH_INVALID, f\"lock file {path} is not a regular file\")\n", "", 1)], T_WL, "non-regular sidecar accepted"),
    ("WL08", WL, [("            _require_name_leads_to(fd, path)\n", "", 1)], T_WL, "no check that the name still leads to the locked sidecar"),
    ("WL09", WL, [("_CONTENTION_ERRNOS = frozenset({errno.EWOULDBLOCK, errno.EAGAIN})", "_CONTENTION_ERRNOS = frozenset({errno.EWOULDBLOCK, errno.EAGAIN, errno.EACCES})", 1)], T_WL, "EACCES counted as contention"),
    ("WL10", WL, [("            return _identity(probe) == _identity(self._fd) and self._probe_is_refused(probe)", "            return self._probe_is_refused(probe)", 1)], T_WL, "probe does not compare identity"),
    ("WL11", WL, [("            return exc.errno in _CONTENTION_ERRNOS", "            return True", 1)], T_WL, "any probe error reported as held"),
    ("WL12", WL, [("attempts=WRITER_LOCK_ATTEMPTS if wait_for_dead_holder else 1", "attempts=1", 1)], T_WL, "waiting mode ignored"),
    ("WL13", WL, [("            if attempt:\n", "            if attempt > 1:\n", 1)], T_WL, "one pause fewer"),
    ("WL14", WL, [("        os.fsync(fd)\n        return LockAcquisition", "        return LockAcquisition", 1)], T_WL, "holder record not fsynced"),
    ("WL15", WL, [("        try:\n            os.ftruncate(fd, 0)\n        finally:\n            self._unlock_and_close(fd)", "        self._unlock_and_close(fd)", 1)], T_WL, "release does not blank the record"),
    ("WL16", WL, [("        unclean = bool(raw.strip(_BLANK_RECORD_BYTES))", "        unclean = previous is not None", 1)], T_WL, "garbage record counted clean"),
    ("WL17", WL, [("_LOOK_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC", "_LOOK_FLAGS = os.O_RDONLY | os.O_CLOEXEC", 1)], T_WL, "probe and record read follow links"),
    ("WL18", WL, [("        if self._fd is None:\n            return False\n        try:\n            probe = os.open(self._path, _LOOK_FLAGS)", "        if self._fd is None:\n            return False\n        if self._database is not None:\n            os.close(os.open(self._database.path, os.O_RDONLY | os.O_CLOEXEC))\n        try:\n            probe = os.open(self._path, _LOOK_FLAGS)", 1)], T_WL, "probe opens and closes the DATABASE file (drops SQLite's POSIX locks)"),
    ("WL18b", WL, [("            probe = os.open(self._path, _LOOK_FLAGS)\n        except OSError:\n            return False", "            probe = os.open(self._path, _LOOK_FLAGS)\n            if self._database is not None:\n                self._database.path.open(\"rb\").close()\n        except OSError:\n            return False", 1)], T_WL, "probe opens and closes the DATABASE file inside its try (builtins open)"),
    ("WL19", WL, [("        except BaseException:\n            os.close(fd)\n            raise\n", "        except BaseException:\n            raise\n", 1)], T_WL, "sidecar fd leaked when the lock is refused"),
    ("WL20", WL, [("        except BaseException:\n            self._unlock_and_close(fd)\n            raise\n", "        except BaseException:\n            raise\n", 1)], T_WL, "locked fd kept after a post-lock refusal"),
    ("WL21", WL, [("                self._waiter.wait_ns(WRITER_LOCK_RETRY_INTERVAL_NS)", "                pass", 1)], T_WL, "no pause between attempts"),
    ("WL22", WL, [("        fcntl.flock(probe, fcntl.LOCK_UN)\n        return False", "        return False", 1)], T_WL, "probe never unlocks (equivalent: close releases a flock)"),
    ("WL23", WL, [("        if self._fd is None:\n            return False\n        try:\n            probe = os.open(self._path, _LOOK_FLAGS)", "        if self._fd is not None:\n            return True\n        try:\n            probe = os.open(self._path, _LOOK_FLAGS)", 1)], T_WL, "verify_still_held never probes"),
    ("DF01", DF, [("    if status.st_nlink != 1:\n        raise StoreError(StoreRefusal.PATH_INVALID, f\"{path} {_names_problem(status.st_nlink)}\")\n", "", 1)], T_AL, "hard link accepted at resolve"),
    ("DF02", DF, [("    if existing is not None:\n        _refuse_symlink(path, existing)\n", "", 1), ("    _refuse_symlink(path, status)\n", "", 1)], T_AL, "symbolic link accepted at resolve"),
    ("DF03", DF, [("    if resolved != str(path):\n        raise StoreError(\n            StoreRefusal.PATH_INVALID,\n            f\"{path} is not its own resolved path", "    if False:\n        raise StoreError(\n            StoreRefusal.PATH_INVALID,\n            f\"{path} is not its own resolved path", 1)], T_AL, "realpath equality not required"),
    ("DF04", DF, [("    if directory_device != status.st_dev:\n        raise StoreError(StoreRefusal.PATH_INVALID, f\"{path} {_BIND_MOUNT_PROBLEM}\")\n", "", 1)], T_AL, "file/directory st_dev check removed at resolve"),
    ("DF05", DF, [("    if (found.st_dev, found.st_ino) != (status.st_dev, status.st_ino):", "    if False:", 1)], T_AL, "replaced-while-examined check removed"),
    ("DF06", DF, [("    flags = os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC", "    flags = os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC", 1)], T_AL, "create without O_EXCL (may open an existing DB)"),
    ("DF07", DF, [("    flags = os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC", "    flags = os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC", 1)], T_AL, "create without O_NOFOLLOW (equivalent: O_EXCL never follows)"),
    ("DF08", CO, [("DATABASE_FILE_MODE: Final = 0o644", "DATABASE_FILE_MODE: Final = 0o666", 1)], T_AL, "database created 0666"),
    ("DF09", DF, [("        if status.st_nlink != 1:\n            found.append(f\"database file {_names_problem(status.st_nlink)}\")\n", "", 1)], T_AL, "problems(): hard link not reported"),
    ("DF10", DF, [("        if resolved != str(self.path):", "        if False:", 1)], T_AL, "problems(): resolved path not compared"),
    ("DF11", DF, [("        if directory_device != status.st_dev:\n            found.append(f\"database file {_BIND_MOUNT_PROBLEM}\")\n", "", 1)], T_AL, "problems(): bind-mount device not compared"),
    ("DF12", DF, [("        if (status.st_dev, status.st_ino) != self.key:", "        if False:", 1)], T_AL, "problems(): identity not compared"),
    ("DF13", DF, [("    if len(encoded) + LONGEST_SIDECAR_SUFFIX > NAME_MAX:", "    if len(encoded) + LONGEST_SIDECAR_SUFFIX >= NAME_MAX:", 1)], T_NA, "NAME_MAX off by one"),
    ("DF14", DF, [("    if len(encoded) + LONGEST_SIDECAR_SUFFIX >= PATH_MAX:", "    if len(encoded) + LONGEST_SIDECAR_SUFFIX > PATH_MAX:", 1)], T_NA, "PATH_MAX off by one"),
    ("DF15", DF, [("    if part == PARENT_SEGMENT:\n        return \"database path contains", "    if False:\n        return \"database path contains", 1)], T_NA, "'..' directory segment accepted"),
    ("DF16", DF, [("    return sorted({char for char in text if not char.isprintable()})", "    return sorted({char for char in text if char < \" \"})", 1)], T_NA, "only ASCII controls refused"),
    ("DF17", DF, [("LONGEST_SIDECAR_SUFFIX = max(\n    len(WRITER_LOCK_SUFFIX), len(SQLITE_WAL_SUFFIX), len(SQLITE_SHM_SUFFIX)\n)", "LONGEST_SIDECAR_SUFFIX = max(len(SQLITE_WAL_SUFFIX), len(SQLITE_SHM_SUFFIX))", 1)], T_NA, "writer-lock suffix left out of the name budget"),
    ("DF18", DF, [("    if len(encoded) > NAME_MAX:\n        return f\"a directory name", "    if False:\n        return f\"a directory name", 1)], T_NA, "directory names not length checked"),
    ("DF19", DF, [("    encoded = _encoded(name)\n", "    encoded = os.fsencode(name)\n", 1)], T_NA, "name encoding error not handled"),
    ("DF20", DF, [("    problem = database_name_problem(path.name) or database_path_problem(path)\n    if problem is not None:\n        raise StoreError(StoreRefusal.PATH_INVALID, f\"{path}: {problem}\")\n", "", 1)], T_NA, "resolver skips the name and path rules"),
    ("DF21", DF, [("        try:\n            status = self.path.lstat()", "        try:\n            self.path.open(\"rb\").close()\n            status = self.path.lstat()", 1)], T_AL, "problems() opens and closes the DATABASE file (builtins open)"),
    ("DF22", DF, [("    status = _create_empty(path) if existing is None else existing", "    status = _create_empty(path) if existing is None else (path.open(\"rb\").close() or existing)", 1)], T_AL, "resolve opens and closes an existing DATABASE file (builtins open)"),
    ("DF22b", DF, [("    status = _create_empty(path) if existing is None else existing", "    if existing is not None and stat.S_ISREG(existing.st_mode):\n        path.open(\"rb\").close()\n    status = _create_empty(path) if existing is None else existing", 1)], T_AL, "resolve opens and closes an existing regular DATABASE file (builtins open)"),
    ("SE01", SE, [("        problem = database_name_problem(value.name) or database_path_problem(value)", "        problem = database_name_problem(value.name)", 1)], T_NA, "settings skip the path rule"),
    ("SE02", SE, [("        if not value.is_absolute():", "        if False:", 1)], "tests/unit/store/test_settings.py", "relative path accepted by settings"),
    ("VO01", VO, [("len(entry.mount_point) >= len(found.mount_point)", "len(entry.mount_point) > len(found.mount_point)", 1)], T_VO, "first of two mounts on one point wins"),
    ("VO02", VO, [("    return path == mount_point or path.startswith(mount_point.rstrip(\"/\") + \"/\")", "    return path.startswith(mount_point)", 1)], T_VO, "string prefix instead of path segment"),
    ("VO03", VO, [("    raw = MOUNTINFO_ESCAPE.sub(lambda match: bytes([int(match[1], OCTAL_BASE)]), field)", "    raw = field", 1)], T_VO, "octal escapes not decoded"),
    ("VO04", VO, [("    if USB_DEVICE_MARKER in device_path:", "    if False:", 1)], T_VO, "USB not detected (PASS instead of WARN)"),
    ("VO05", VO, [("        return VolumeGrade.WARN, VOLUME_DEVICE_UNKNOWN_LABEL, unknown", "        return VolumeGrade.PASS, None, unknown", 1)], T_VO, "unknown device graded PASS"),
    ("VO06", VO, [("    if entry.mount_point == resolved:", "    if False:", 1)], T_VO, "file bind mount (mount point) accepted"),
    ("VO07", VO, [("    return \"not one of the local disk file systems ext4, xfs and btrfs\"", "    return None", 1)], T_VO, "unknown file system types accepted"),
    ("VO08", VO, [("    resolved = os.path.realpath(path)\n    try:\n        table = source.read_mount_table()", "    resolved = str(path)\n    try:\n        table = source.read_mount_table()", 1)], T_VO, "spelled path judged instead of resolved"),
    ("VO09", VO, [("enumerate(text.split(b\"\\n\"), start=1)", "enumerate(text.splitlines(), start=1)", 1)], T_VO, "splitlines cuts a path at a CR"),
    ("VO10", VO, [("        if not (colon and major.isdigit() and minor.isdigit()):", "        if False:", 1)], T_VO, "device field not validated"),
    ("VO11", VO, [("    if entry.source.startswith(DEVICE_DIRECTORY):\n        links.append", "    if False:\n        links.append", 1)], T_VO, "no /sys/class/block fallback"),
    ("VO12", VO, [("    if file_system.startswith(FUSE_SUBTYPE_PREFIX):\n        return \"a FUSE (user-space) file system\"\n", "", 1)], T_VO, "fuse.* not named (still refused)"),
    ("ST01", ST, [("        self._volumes[key] = volume\n        return writer", "        return writer", 1)], T_VO, "writer's volume grade not recorded (USB WARN of core.db lost)"),
    ("ST02", ST, [("        volume = self._precheck(settings)\n        database = resolve_database_file(settings.path, create=True)", "        database = resolve_database_file(settings.path, create=True)\n        volume = self._precheck(settings)", 1)], T_VO, "volume judged after the file is created"),
    ("ST03", ST, [("        if key in self._writers:\n            raise StoreError(", "        if False:\n            raise StoreError(", 1)], T_AL, "same-store second name not refused by identity"),
    ("ST04", ST, [("        except BaseException:\n            lock.release()\n            raise\n        self._writers[key] = writer", "        except BaseException:\n            raise\n        self._writers[key] = writer", 1)], STORE, "lock kept when the SQLite open fails"),
]

FAILED_RE = re.compile(r"^(FAILED|ERROR) (\S+)", re.MULTILINE)
LEG_ENV = {
    "A": {"PYTHONUTF8": "0", "LC_ALL": "C"},
    "B": {"PYTHONUTF8": "1", "LANG": "C.UTF-8", "TZ": "UTC"},
}


def pytest(tests: list[str], tag: str, leg: str, *, stop: bool) -> tuple[int, list[str], str]:
    env = {"PATH": os.environ["PATH"], "HOME": os.environ.get("HOME", "/tmp"),
           "PYTHONDONTWRITEBYTECODE": "1", **LEG_ENV[leg]}
    command = [sys.executable, "-B", "-m", "pytest", "-q", "-rfE", "-p", "no:cacheprovider",
               f"--basetemp=/scratch/bt-{tag}-{leg}", "--continue-on-collection-errors"]
    if stop:
        command.append("-x")
    done = subprocess.run([*command, *tests], cwd=WORK, env=env, capture_output=True, text=True,
                          check=False, timeout=1800)
    out = done.stdout + done.stderr
    failed = [f"{kind} {node}" for kind, node in FAILED_RE.findall(out)]
    last = [line for line in out.splitlines() if line.strip()][-1:] or [""]
    return done.returncode, failed, last[0]


def apply(edits: list[tuple[str, str, int]], text: str) -> str | None:
    for old, new, count in edits:
        if text.count(old) != count:
            return None
        text = text.replace(old, new)
    return text


def main() -> None:
    wanted = set(sys.argv[1:])
    survivors = []
    for ident, rel, edits, first, what in M:
        if wanted and ident not in wanted:
            continue
        path = WORK / rel
        original = path.read_text(encoding="utf-8")
        mutated = apply(edits, original)
        if mutated is None:
            print("MUTANT", ident, "SETUP-MISMATCH", rel, flush=True)
            continue
        path.write_text(mutated, encoding="utf-8")
        try:
            code, failed, last = pytest([first, STORE], ident, "B", stop=True)
        finally:
            path.write_text(original, encoding="utf-8")
        verdict = "KILLED" if code == 1 and failed else ("SURVIVED" if code == 0 else f"EXIT{code}")
        print("MUTANT", ident, verdict, json.dumps({"what": what, "file": rel, "first_failure": failed[:1], "last": last}), flush=True)
        if verdict != "KILLED":
            survivors.append((ident, rel, edits, what))
    # Survivors: the wide set, without -x, in both legs.
    for ident, rel, edits, what in survivors:
        path = WORK / rel
        original = path.read_text(encoding="utf-8")
        path.write_text(apply(edits, original) or original, encoding="utf-8")
        try:
            for leg in ("B", "A"):
                code, failed, last = pytest(WIDE, f"{ident}-wide", leg, stop=False)
                print("WIDE", ident, leg, json.dumps({"what": what, "exit": code, "failed": failed[:5], "last": last}), flush=True)
        finally:
            path.write_text(original, encoding="utf-8")
    # Baseline of the wide set (unmutated), both legs, for comparison.
    if survivors:
        for leg in ("B", "A"):
            code, failed, last = pytest(WIDE, "baseline-wide", leg, stop=False)
            print("WIDE BASELINE", leg, json.dumps({"exit": code, "failed": failed[:10], "last": last}), flush=True)


if __name__ == "__main__":
    main()
