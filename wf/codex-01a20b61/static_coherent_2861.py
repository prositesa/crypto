"""Full official pre-gate on frozen current coherent source, explicitly no runtime leg."""

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

C = Path("C:/Users/NSDAA/CRYPTO")
LABEL = "P6-COHERENT-2861-STATIC"
HEAD = "2861f0a7c098f6673dd6b0edc0e08d7bc967f2e6"
BASE = subprocess.check_output(["git", "-C", str(C), "merge-base", "origin/main", HEAD], text=True).strip()
F = C / ".cache/integration/frozen" / LABEL
O = C / ".cache/integration/p6-phase-join-01a20b61/2861-static-v1"
OWNER = "Codex01a20b61 owned " + LABEL


def import_tool(name, file):
    spec = importlib.util.spec_from_file_location(name, file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


receipt = import_tool("owned_static_receipt", C / "_wf/claude-85437152/run_with_receipt.py")
qualify = import_tool("owned_static_archive", C / "_wf/claude-85437152/qualify.py")
if O.exists() or receipt.present(F) or F.is_symlink() or F.is_junction():
    raise RuntimeError("Preserve existing source/evidence")
ref = receipt.git(C, "rev-parse", "refs/remotes/origin/codex/p6-phase-join-01a20b61").stdout.strip()
if ref != HEAD:
    raise RuntimeError("Require saved exact current source ref")
O.mkdir(parents=True)
F.parent.mkdir(parents=True, exist_ok=True)
tool_sha = hashlib.sha256(receipt.PREGATE.read_bytes()).hexdigest()
receipt.git(C, "worktree", "add", "--detach", str(F), HEAD)
before = receipt.ident(F)
if before["head"] != HEAD or before["status_porcelain"] or not before["detached"]:
    raise RuntimeError("Require exact clean detached frozen source")
receipt.git(C, "worktree", "lock", "--reason", OWNER, str(F))
receipt.write_json(O / "before.json", before)
argv = [sys.executable, "-I", str(receipt.PREGATE), str(F), "--base", BASE]
with (O / "pregate.stdout.txt").open("xb") as stdout, (O / "pregate.stderr.txt").open("xb") as stderr:
    process = subprocess.Popen(argv, cwd=F, stdout=stdout, stderr=stderr, env=receipt.ENV)
    receipt.write_json(O / "process.json", {"pid": process.pid, "terminal": False, "argv": argv})
    code = process.wait()
receipt.write_json(O / "process.json", {"pid": process.pid, "terminal": True, "exit": code})
after = receipt.ident(F)
receipt.write_json(O / "after.json", after)
stable = all(before[k] == after[k] for k in ("head", "tree", "detached", "status_porcelain", "tracked_index_sha256"))
if not stable or hashlib.sha256(receipt.PREGATE.read_bytes()).hexdigest() != tool_sha:
    raise RuntimeError("Preserve source/tool changed during static reads")
result = {"label": LABEL, "status": "STATIC_GREEN" if code == 0 else "STATIC_RED", "head": HEAD,
          "base": BASE, "pre_gate_exit": code, "tool_sha256": tool_sha,
          "identity": "PROVEN_CLEAN_AND_UNCHANGED", "runtime_launched": False,
          "qualification_or_native_or_phase_acceptance": False, "owner_pid": os.getpid()}
receipt.write_json(O / "static-result.json", result)
archive, digest = qualify.archive_logs(O, F, LABEL)
locked = Path(receipt.git(F, "rev-parse", "--git-path", "locked").stdout.strip())
if not locked.is_absolute():
    locked = F / locked
if locked.read_text(encoding="utf-8").strip() != OWNER or receipt.ident(F)["head"] != HEAD:
    raise RuntimeError("Preserve source with mismatched owned lock")
# No product command was launched; only the waited static process and its waited tools existed.
receipt.git(C, "worktree", "unlock", str(F))
receipt.git(C, "worktree", "remove", str(F))
receipt.write_json(O / "TERMINAL.json", {**result, "archive": str(archive), "archive_sha256": digest, "frozen_removed": True})
print(json.dumps({**result, "archive_sha256": digest, "frozen_removed": True}))
if code:
    print((O / "pregate.stdout.txt").read_text(encoding="utf-8", errors="replace")[-10000:])
    print((O / "pregate.stderr.txt").read_text(encoding="utf-8", errors="replace")[-3000:])
raise SystemExit(code)
