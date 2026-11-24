"""Read exact source identities and patch scope before released test adoption."""

import ast
import hashlib
import json
from pathlib import Path
import subprocess

CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-portal-01a20b61"
ROOT = CANON / ".cache/integration/p6-portal-tripwire-join-01a20b61"
OUT = ROOT / "preflight"
OUT.mkdir(exist_ok=False)
PATH = "tests/architecture/test_tripwires.py"

def command(argv):
    run = subprocess.run(argv, capture_output=True, check=True)
    return run.stdout

def git(*args):
    return command(["git", "-C", str(REPO), *args])

fresh_p5 = git("rev-parse", "2b19ceca6d^{commit}").decode().strip()
before = (ROOT / "before" / PATH).read_bytes()
current = (REPO / PATH).read_bytes()
proposal = (CANON / ".cache/integration/p6-portal-default-01a20b61/tripwires-default-trade.py").read_bytes()
p5 = git("show", fresh_p5 + ":" + PATH)
p5_6b = git("show", "6b09955d0baa8c5b7ca8f21f6a10afcd3f44bc5b:" + PATH)
if current != before:
    raise RuntimeError("Tracked test changed after claim; preserve existing work")
(OUT / "p5-current-test_tripwires.py").write_bytes(p5)

def declarations(raw):
    return {
        node.name: ast.dump(node, include_attributes=False)
        for node in ast.parse(raw).body
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)
    }

old = declarations(before)
new = declarations(proposal)
baseline = declarations(p5)
changed = sorted(name for name in old if old[name] != new.get(name))
added = sorted(set(new) - set(old))
removed = sorted(set(old) - set(new))
held = sorted(name for name in old if old[name] == new.get(name))
p5_changed_before = sorted(name for name in baseline if baseline[name] != old.get(name))
proof = {
    "status": "READONLY_PREFLIGHT_RUNTIME_UNRUN",
    "claim_head": git("rev-parse", "HEAD").decode().strip(),
    "p5_head": fresh_p5,
    "before_sha256": hashlib.sha256(before).hexdigest(),
    "proposal_sha256": hashlib.sha256(proposal).hexdigest(),
    "p5_current_sha256": hashlib.sha256(p5).hexdigest(),
    "p5_6b_sha256": hashlib.sha256(p5_6b).hexdigest(),
    "p5_current_matches_6b": p5 == p5_6b,
    "modified_declarations": changed,
    "added_declarations": added,
    "removed_declarations": removed,
    "held_declaration_count": len(held),
    "p5_to_portal_preexisting_changed_declarations": p5_changed_before,
    "p5_to_portal_newly_changed_declarations": [name for name in changed if name in baseline and baseline[name] == old[name]],
    "cancelled_donor_tests_retired": [],
}
patch = CANON / ".cache/integration/p6-portal-default-01a20b61/tripwires-default-trade.patch"
run = subprocess.run(["git", "-C", str(REPO), "apply", "--check", "--whitespace=error-all", str(patch)], capture_output=True)
(OUT / "apply-check.stdout.txt").write_bytes(run.stdout)
(OUT / "apply-check.stderr.txt").write_bytes(run.stderr)
proof["apply_check_exit"] = run.returncode
(OUT / "proof.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps(proof))
if run.returncode:
    raise RuntimeError("Patch check refused; no source edits")
