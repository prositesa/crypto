"""Typing mutants of the slice's strict-mypy test fixes, run with mypy --strict on a scratch copy.

Usage: mypy_mutate.py <tree>. Each mutant edits one test file, runs mypy on that file only (the
project's pyproject config: strict, platform linux), and restores the file byte-exact.
"""

import hashlib
import json
import os
import subprocess
import sys

TREE = sys.argv[1]
SHIM = r"C:\Users\NSDAA\CRYPTO\.claude\worktrees\project-status-remaining-dd262f\.cache\claude-85437152\mut\P4-23\shim"
MYPY = r"C:\Users\NSDAA\CRYPTO\.venv\Scripts\mypy.exe"
MUTANTS = [
    dict(id="T00-baseline", f="tests/unit/brain/test_admin.py", old="", new=""),
    dict(id="T01-admin-index-ignore-removed", f="tests/unit/brain/test_admin.py",
         old='            scope["injected.setting"] = key  # type: ignore[index]\n',
         new='            scope["injected.setting"] = key\n'),
    dict(id="T02-admin-ignore-wrong-code", f="tests/unit/brain/test_admin.py",
         old='            del scope["ai.early.enabled"]  # type: ignore[attr-defined]\n',
         new='            del scope["ai.early.enabled"]  # type: ignore[index]\n'),
    dict(id="T03-brain-keys-optional-not-narrowed", f="tests/unit/config/test_brain_keys.py",
         old=("    rule = registry.rule_for(key.name)\n    assert rule is not None\n"
              "    assert rule.ai_reach is AiReach.NEVER\n    assert settings.get(key) == 1\n"),
         new=("    rule = registry.rule_for(key.name)\n"
              "    assert rule.ai_reach is AiReach.NEVER\n    assert settings.get(key) == 1\n")),
    dict(id="T04-journal-reseal-narrow-type", f="tests/unit/brain/test_journal.py",
         old="def reseal(path: Path, records: list[JournalRecord], previous: str) -> None:\n",
         new="def reseal(path: Path, records: list[CheckpointRecord], previous: str) -> None:\n"),
]


def sha(path: str) -> str:
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


env = dict(os.environ)
env["PYTHONPATH"] = os.pathsep.join([os.path.join(TREE, "src"), TREE, SHIM])
for m in MUTANTS:
    path = os.path.join(TREE, m["f"])
    with open(path, "rb") as handle:
        original = handle.read()
    before = hashlib.sha256(original).hexdigest()
    text = original.decode("utf-8")
    if m["old"] and text.count(m["old"]) != 1:
        print(json.dumps({"id": m["id"], "verdict": f"NOT-APPLIED ({text.count(m['old'])}x)"}))
        continue
    try:
        if m["old"]:
            with open(path, "wb") as handle:
                handle.write(text.replace(m["old"], m["new"]).encode("utf-8"))
        proc = subprocess.run(
            [MYPY, "--strict", "--no-incremental", m["f"]],
            cwd=TREE, env=env, capture_output=True, text=True, timeout=1800,
        )
    finally:
        with open(path, "wb") as handle:
            handle.write(original)
    assert sha(path) == before, "restore failed"
    lines = (proc.stdout + proc.stderr).strip().splitlines()
    print(json.dumps({
        "id": m["id"], "file": m["f"], "rc": proc.returncode,
        "verdict": ("BASELINE-OK" if proc.returncode == 0 else "BASELINE-RED") if not m["old"]
        else ("KILLED" if proc.returncode != 0 else "SURVIVED"),
        "tail": lines[-4:], "restored_byte_exact": True,
    }), flush=True)
