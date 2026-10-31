from pathlib import Path
import ast
import hashlib
import json
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
evidence = root / ".cache/p6-full-closure/main-router69-merge-20261031"
def git(*args):
    return subprocess.check_output(["git", *args], cwd=repo)
incoming = git("rev-parse", "MERGE_HEAD").decode().strip()
ours = git("rev-parse", "HEAD").decode().strip()
assert incoming.startswith("9d3d9060c") and ours.startswith("032ef268d")
failure = evidence / "exact-incoming-broker-proof-stop.json"
assert not failure.exists()
failure.write_text(json.dumps({
    "state": "MERGE_READINESS_STOPPED_BEFORE_COMMIT",
    "failed_assumption": "merged broker bytes equal incoming main bytes",
    "actual": "existing PR48 UIDS adds1012 and1120; automatic merge correctly preserved them along with incoming router command validation",
    "source_or_tests_ran": False,
    "next": "prove exact existing UID-set union and entire incoming AST otherwise unchanged, do not discard existing Phase6 fixture support",
}, indent=2) + "\n", encoding="utf-8")
broker_path = "scripts/linux_uid_peer_fixture.py"
incoming_tree = ast.parse(git("show", "MERGE_HEAD:" + broker_path).decode("utf-8"))
ours_tree = ast.parse(git("show", "HEAD:" + broker_path).decode("utf-8"))
merged_tree = ast.parse((repo / broker_path).read_text(encoding="utf-8"))
def uid_node(tree):
    return next(n for n in tree.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "UIDS" for t in n.targets))
def uid_set(tree):
    call = uid_node(tree).value
    assert isinstance(call, ast.Call) and isinstance(call.func, ast.Name) and call.func.id == "frozenset" and len(call.args) == 1
    return set(ast.literal_eval(call.args[0]))
incoming_uids, ours_uids, merged_uids = uid_set(incoming_tree), uid_set(ours_tree), uid_set(merged_tree)
assert merged_uids == incoming_uids | ours_uids
assert merged_uids - incoming_uids == {1012, 1120} and not incoming_uids - merged_uids
node = uid_node(merged_tree)
index = merged_tree.body.index(node)
merged_tree.body[index] = uid_node(incoming_tree)
assert ast.dump(merged_tree) == ast.dump(incoming_tree)
assert (repo / "scripts/linux_gate.py").read_bytes() == git("show", "MERGE_HEAD:scripts/linux_gate.py")
assert (repo / "AGENTS.md").read_bytes() == git("show", "MERGE_HEAD:AGENTS.md")
pins = {
    "deploy/router/supervisor.py": "ed092982bec018a29bde526e90c1447018a54c1fdc6293b54466951ed648c74d",
    "deploy/router/supervisor_image.py": "29dc5eb69493c8a3ff29f5eb659d19004d11d8b0a943190317c5bf366aa50732",
    "tests/unit/deploy/test_brain_clock_observer_lifecycle.py": "8eaf503d2aa35d2894609baab008e3961fcb0cabd2c9b8a55118ec6dfaff626b",
}
assert all(hashlib.sha256((repo / name).read_bytes()).hexdigest() == pin for name, pin in pins.items())
path = repo / "docs/HANDOFF.md"
before = path.read_bytes()
lines = before.decode("utf-8").splitlines()
index = next(i for i, line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[index] += " Dependency merge proof first STOPPED on incorrect exact-incoming broker assumption; preserved in main-router69-merge-20261031/exact-incoming-broker-proof-stop.json. Corrected proof now confirms exact existing UIDS union (only prior1012/1120 additions over main) and whole other broker AST/incoming Gate bytes held; no existing Phase6 UID support discarded. Current2 router broker command regression selectors and actual target fixture use remain explicit input qualification, no whole gate PASS."
assert path.read_bytes() == before
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
proof = {
    "ours": ours, "incoming": incoming,
    "conflicts_preserved_at": str(evidence),
    "AGENTS_exact_incoming": True, "Gate_exact_incoming": True,
    "broker_whole_incoming_AST_exact_except_existing_UIDS_union": True,
    "retained_existing_UIDS_over_incoming": sorted(merged_uids - incoming_uids),
    "source_pins_held": pins,
    "HANDOFF": "canonical current foreign entries preserved; latest ROOT status substituted; five finished ROOT rows removed; old history remains in Git and preserved merge bytes",
    "qualification": "Dependency integration only, no new full gate/target/phase acceptance. Two router-broker command selectors and changed fixture scope next.",
}
(evidence / "resolution.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
for args in (
    ["git", "add", "AGENTS.md", "docs/HANDOFF.md"],
    ["git", "diff", "--check", "--cached"],
    ["git", "commit", "-m", "merge main: adopt verified router test runner and current coordination rules"],
    ["git", "push", "origin", "claude/p6-attestd-runkinds"],
):
    subprocess.run(args, cwd=repo, check=True)
print(git("rev-parse", "HEAD").decode().strip())
