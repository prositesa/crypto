"""One official full bounded R8 primary-error static check on the clean repaired source."""

import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys


C = Path("C:/Users/NSDAA/CRYPTO")
R = C / ".claude/worktrees/p6-r8-primary-01a20b61"
O = C / ".cache/integration/p6-r8-primary-error-repair-01a20b61/actual-bounded-static-v1"
HEAD = "193083527afabd016c82dc9f4e275241c1a0029e"
BASE = "65237d7c2fd89e9d0e44608841d4bf913ed35583"
PREGATE = C / "_wf/claude-85437152/pregate.py"
TOOL_SHA = "15fdb4338dc02e17cba0b00d64136e00f155c1128cb9985a9556f00923d093cc"

spec = importlib.util.spec_from_file_location("original_shared_receipt", PREGATE.with_name("run_with_receipt.py"))
assert spec and spec.loader
receipt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(receipt)
before = receipt.ident(R)
assert before["head"] == HEAD and not before["status_porcelain"]
assert hashlib.sha256(PREGATE.read_bytes()).hexdigest() == TOOL_SHA
O.mkdir(parents=True, exist_ok=False)
command = [sys.executable, "-I", str(PREGATE), str(R), "--base", BASE]
receipt.write_json(O / "COMMAND.json", {"head": HEAD, "base": BASE, "argv": command,
                                      "tool_sha256": TOOL_SHA, "static_only": True,
                                      "runtime_launched": False})
receipt.write_json(O / "SOURCE-BEFORE.json", before)
with (O / "stdout.txt").open("xb") as stdout, (O / "stderr.txt").open("xb") as stderr:
    child = subprocess.Popen(command, cwd=C, stdout=stdout, stderr=stderr, env=receipt.ENV)
    receipt.write_json(O / "PROCESS.json", {"pid": child.pid, "terminal": False, "head": HEAD})
    code = child.wait()
after = receipt.ident(R)
receipt.write_json(O / "SOURCE-AFTER.json", after)
held = receipt.unchanged(before, after) and hashlib.sha256(PREGATE.read_bytes()).hexdigest() == TOOL_SHA
result = {"pid": child.pid, "terminal": True, "exit": code if held else 3,
          "head": HEAD, "base": BASE, "source_unchanged": held,
          "tool_unchanged": hashlib.sha256(PREGATE.read_bytes()).hexdigest() == TOOL_SHA,
          "static_only": True, "runtime_launched": False,
          "known_prior_refusals": ["paper_protection_source.py:487", "paper_protection_source.py:512"],
          "whole_B_A_native_phase_release_deploy": "OPEN"}
receipt.write_json(O / "PROCESS.json", result)
print(json.dumps(result))
print((O / "stdout.txt").read_text(encoding="utf-8", errors="replace")[-13000:])
if code:
    print((O / "stderr.txt").read_text(encoding="utf-8", errors="replace")[-3000:])
raise SystemExit(result["exit"])
