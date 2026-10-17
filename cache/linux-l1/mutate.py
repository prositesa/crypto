"""Throwaway mutation runner for L1 (not part of the tree).

Each mutation edits one source file of the tree, runs the scaffold tests through the Linux runner
(scripts/linux_gate.py pytest --leg B), records which tests failed, and restores the file from the
backup copy taken before the edit. A mutation that no test kills is reported as SURVIVED.
Run: C:/Python314/python.exe -I .cache/linux-l1/mutate.py
"""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKUP = Path(__file__).with_name("mutation-backup")
TESTS = ["tests/unit/scaffold/test_lock.py", "tests/unit/scaffold/test_linux_gate.py"]

MUTATIONS: list[tuple[str, str, str, str]] = [
    ("M1", "scripts/lock.py", "return arch if arch in ARCHES and minor <= MAX_GLIBC_MINOR else None",
     "return arch if arch in ARCHES and minor <= MAX_GLIBC_MINOR + 1 else None"),
    ("M2", "scripts/lock.py",
     "if sorted(hashes) != sorted(listed) or not all(_SHA256_RE.fullmatch(h) for h in listed):",
     "if hashes[0] not in listed or not all(_SHA256_RE.fullmatch(h) for h in listed):"),
    ("M3", "scripts/lock.py", "    if system != TARGET_SYSTEM:\n", "    if False:\n"),
    ("M4", "scripts/lock.py", "    if sorted(arches) not in ([ANY_ARCH], sorted(ARCHES)):\n        problems.append(f\"{where} has wheels",
     "    if not arches:\n        problems.append(f\"{where} has wheels"),
    ("M5", "scripts/lock.py", "    if arches not in ([ANY_ARCH], sorted(ARCHES)):\n", "    if not arches:\n"),
    ("M6", "scripts/lock.py", "        if windows_only_in([requirement.split(\"==\")[0].strip()])\n",
     "        if windows_only_in([])\n"),
    ("M7", "scripts/lock.py", "    if any(abi.endswith(\"t\") and abi.startswith(\"cp\") for abi in tags.abis):",
     "    if False:"),
    ("M8", "scripts/lock.py", "    if hold_from is not None:\n        found: list[str] = []",
     "    if False:\n        found: list[str] = []"),
    ("M9", "scripts/linux_gate.py", "        for node, kind, leg in sorted(listed - observed.failures)\n",
     "        for node, kind, leg in sorted(set[tuple[str, str, str]]())\n"),
    ("M10", "scripts/linux_gate.py", "            if count > ceiling:", "            if count > ceiling + 1:"),
    ("M11", "scripts/linux_gate.py", "        if (number := task_number(owner)) is not None and number < task\n",
     "        if (number := task_number(owner)) is not None and number < task - 1\n"),
    ("M12", "scripts/linux_gate.py", "\"bridge\" if spec.network else \"none\"", "\"bridge\""),
    ("M13", "scripts/linux_gate.py", "        \".pytest_cache\",\n", ""),
    ("M14", "scripts/linux_gate.py", "        elif seen != entry.count:", "        elif False:"),
    ("M15", "scripts/linux_gate.py", "            kind = \"failed\" if when == \"call\" else \"error\"",
     "            kind = \"failed\""),
    ("M16", "scripts/linux_gate.py", "    \"A\": {\"PYTHONUTF8\": \"0\", \"LC_ALL\": \"C\"},",
     "    \"A\": {\"PYTHONUTF8\": \"1\", \"LC_ALL\": \"C\"},"),
    ("M17", "scripts/linux_gate.py", "    if owner not in OWNER_TASKS:", "    if owner not in (*OWNER_TASKS, \"UNOWNED\"):"),
    ("M18", "scripts/linux_gate.py", "\"--rm\", \"--init\", \"--pull=never\",", "\"--rm\", \"--pull=never\","),
    ("M19", "scripts/linux_gate.py", "SCRATCH: Final = \"/scratch\"", "SCRATCH: Final = \"/work/.tmp\""),
    ("M20", "scripts/linux_gate.py", "\"--continue-on-collection-errors\", \"-q\"", "\"-q\""),
]


def run_tests() -> tuple[int, list[str]]:
    done = subprocess.run(
        [sys.executable, "-I", str(ROOT / "scripts" / "linux_gate.py"), "pytest", "--leg", "B",
         "--label", "L1-mutation", "--", *TESTS],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
        cwd=ROOT, timeout=1800,
    )
    failed = re.findall(r"^  - (?:failed|error|collect): (\S+)", done.stdout, flags=re.MULTILINE)
    return done.returncode, failed


def main() -> int:
    BACKUP.mkdir(exist_ok=True)
    only = set(sys.argv[1:])
    results = []
    for ident, relative, old, new in MUTATIONS:
        if only and ident not in only:
            continue
        path = ROOT / relative
        copy = BACKUP / path.name
        shutil.copyfile(path, copy)
        text = path.read_text(encoding="utf-8")
        if text.count(old) != 1:
            results.append({"id": ident, "status": "NOT APPLIED", "count": text.count(old)})
            continue
        try:
            path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
            code, failed = run_tests()
        finally:
            shutil.copyfile(copy, path)
        status = "KILLED" if failed else ("SURVIVED" if code == 0 else f"EXIT {code}")
        results.append({"id": ident, "file": relative, "status": status, "failed": failed})
        print(json.dumps(results[-1]), flush=True)
    Path(__file__).with_name("mutation-results.json").write_text(
        json.dumps(results, indent=1) + "\n", encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
