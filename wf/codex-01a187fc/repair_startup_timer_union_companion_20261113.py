"""Add caller-native narrowing after the separately recorded union companion claim."""
from pathlib import Path
import ast
import hashlib
import json
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-current-status-startup"
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
E = B / "root-timer-union-typing-companion-v1"
name = "src/trader/sys/service/brain_canary_schedule.py"
p = W / name
old = p.read_bytes()
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert sha(old) == "2c3ed73bc31458e4c7843de5a987311345161707acb2715e12332a9ee3e7b02e"
subprocess.run(["git", "merge-base", "--is-ancestor", "69b4ddc8509096338029912d17dbeeee6502026f", "HEAD"], cwd=W, check=True)
claim_hf = subprocess.check_output(["git", "show", "69b4ddc850:docs/HANDOFF.md"], cwd=W).decode("utf-8")
assert "ROOTCLAIM BEFORE EDIT companionconsumer1 " + name in claim_hf
assert (E / "BASELINE.py").read_bytes() == old and not (E / "SOURCE_PROOF.json").exists()
a = (
    "            if owner is not provider or not AutomaticCanaryOwner._old_receipt(\n"
    "                self, provider, account, completed\n"
    "            ):\n"
)
b = (
    "            if (\n"
    "                owner is not provider\n"
    "                or type(completed) is not _CompletedStatus\n"
    "                or not AutomaticCanaryOwner._old_receipt(self, provider, account, completed)\n"
    "            ):\n"
)
before = old.decode("utf-8")
assert before.count(a) == 1
after = before.replace(a, b, 1)
assert after.count(b) == 1 and after.replace(b, a, 1).encode("utf-8") == old
old_class = next(n for n in ast.parse(before).body if isinstance(n, ast.ClassDef) and n.name == "AutomaticCanaryOwner")
new_class = next(n for n in ast.parse(after).body if isinstance(n, ast.ClassDef) and n.name == "AutomaticCanaryOwner")
o = {n.name: ast.dump(n, include_attributes=False) for n in old_class.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
n = {n.name: ast.dump(n, include_attributes=False) for n in new_class.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
assert o.keys() == n.keys() and all(n[k] == v for k, v in o.items() if k != "_consume_provider")
p.write_text(after, encoding="utf-8", newline="\n")
results = []
for i, args in enumerate([["check", "--no-cache", name], ["format", "--check", name]]):
    command = [str(R / ".venv/Scripts/ruff.exe"), *args]
    run = subprocess.run(command, cwd=W, capture_output=True)
    (E / f"static-{i}.stdout.log").write_bytes(run.stdout)
    (E / f"static-{i}.stderr.log").write_bytes(run.stderr)
    results.append({"command": command, "exit": run.returncode})
    if run.returncode:
        break
proof = {
    "path": name, "before_sha256": sha(old), "after_sha256": sha(p.read_bytes()),
    "whole_byte_inverse_exact": True, "all_other_methods_AST_exact": True,
    "unchanged": "Original _old_receipt/pointer proof/_one/_probe_current/business/payloads/tests",
    "semantics": "Reject same unsupported family earlier; explicit native class narrowing only, no new dispatch grant",
    "static": results, "mypy": "Pending same frozen production dependency inputs/Core tests static",
    "runtime": "UNRUN; genuine current producer and actual old-owner consumption control required",
    "scope": "SOURCE_TYPING_COMPANION_ONLY_NO_RUNTIME_BUG_OR_ACCEPTANCE_CLAIM",
}
(E / "SOURCE_PROOF.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps(proof))
raise SystemExit(next((r["exit"] for r in results if r["exit"]), 0))
