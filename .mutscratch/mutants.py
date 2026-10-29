"""Apply one mutant to scripts/linux_gate.py of the review worktree, or restore it byte-exact."""

import hashlib
import sys
from pathlib import Path

TARGET = Path(r"C:\Users\NSDAA\CRYPTO\.claude\worktrees\wf_a61c7dd6-24d-2\scripts\linux_gate.py")
BACKUP = Path(__file__).with_name("linux_gate.py.orig")

MUTANTS: list[tuple[str, str, str]] = [
    ("M01 mkrun without umask 077",
     'f"umask 077 && mkdir -p {ROUTER_RUNS} && stamp=',
     'f"mkdir -p {ROUTER_RUNS} && stamp='),
    ("M02 clean without -- end of options",
     'return f"rm -rf -- {ROUTER_RUNS}/{validate_run(run)}"',
     'return f"rm -rf {ROUTER_RUNS}/{validate_run(run)}"'),
    ("M03 validate_run uses match (trailing newline passes)",
     "    if _ROUTER_RUN_RE.fullmatch(run) is None:\n        raise UsageError(f\"router run",
     "    if _ROUTER_RUN_RE.match(run) is None:\n        raise UsageError(f\"router run"),
    ("M04 stale break may remove its own run",
     "if not stale or stale == own or _ROUTER_RUN_RE.fullmatch(stale) is None:",
     "if not stale or _ROUTER_RUN_RE.fullmatch(stale) is None:"),
    ("M05 release keeps the holder record",
     "        os.ftruncate(self.fd, 0)\n        fcntl.flock(self.fd, fcntl.LOCK_UN)",
     "        fcntl.flock(self.fd, fcntl.LOCK_UN)"),
    ("M06 acquire never reports a stale holder",
     'return cls(fd, previous if isinstance(previous, str) else "")',
     'return cls(fd, "")'),
    ("M07 venv marker compares the key only",
     "if _read_json_object(marker) == expected:",
     'if _read_json_object(marker).get("key") == key:'),
    ("M08 failed venv build is left in place",
     '        shutil.rmtree(target, ignore_errors=True)\n        return {"exit": code',
     '        return {"exit": code'),
    ("M09 unpacked check ignores non-regular entries",
     "ok = found == files and other == 0",
     "ok = found == files"),
    ("M10 venv key of the snapshot is not checked",
     "    if venv_key(work) != key:\n",
     "    if False:\n"),
    ("M11 run directory removed only on success",
     "        finally:\n            removed = _clean(link, run, staging)",
     "        except BaseException:\n            raise\n        else:\n"
     "            removed = _clean(link, run, staging)"),
    ("M12 no aarch64 machine check",
     "    if result.get(\"machine\") != ROUTER_MACHINE:",
     "    if False:"),
    ("M13 passed floor always 1",
     'return 1 if self.args or self.mode == "arm64" else PASSED_FLOOR',
     "return 1"),
    ("M14 router legs ignore skips",
     "return [*findings, *_pytest_findings(observed), *_skip_findings(observed)]",
     "return [*findings, *_pytest_findings(observed)]"),
    ("M15 arm64 router job: missing steps not reported",
     'findings += [f"step {name} did not run" for name in expected if name not in steps]',
     "findings += []"),
    ("M16 secret directory match is case-sensitive",
     "if any(part.lower() in SECRET_DIRS for part in parts[:-1]):",
     "if any(part in SECRET_DIRS for part in parts[:-1]):"),
    ("M17 run name not tied to the label",
     'named = [r for r in lines if _ROUTER_RUN_RE.fullmatch(r) and r.startswith(f"{label}-")]',
     "named = [r for r in lines if _ROUTER_RUN_RE.fullmatch(r)]"),
    ("M18 job document with zero files accepted",
     "if not isinstance(args, list) or type(files) is not int or files < 1:",
     "if not isinstance(args, list) or type(files) is not int:"),
    ("M19 router lock is shared, not exclusive",
     "fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)",
     "fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)"),
    ("M20 busy exit not recognised",
     "if code == ROUTER_BUSY_EXIT:",
     "if code == -12345:"),
]


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> int:
    action = sys.argv[1]
    if action == "backup":
        BACKUP.write_bytes(TARGET.read_bytes())
        print(sha(BACKUP.read_bytes()))
        return 0
    if action == "restore":
        TARGET.write_bytes(BACKUP.read_bytes())
        ok = sha(TARGET.read_bytes()) == sha(BACKUP.read_bytes())
        print("restored", sha(TARGET.read_bytes()), "OK" if ok else "MISMATCH")
        return 0 if ok else 1
    if action == "count":
        print(len(MUTANTS))
        return 0
    index = int(sys.argv[2]) - 1
    name, old, new = MUTANTS[index]
    original = BACKUP.read_bytes().decode("utf-8")
    if original.count(old) != 1:
        print(f"{name}: old text occurs {original.count(old)} times", file=sys.stderr)
        return 1
    TARGET.write_bytes(original.replace(old, new).encode("utf-8"))
    print(name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
