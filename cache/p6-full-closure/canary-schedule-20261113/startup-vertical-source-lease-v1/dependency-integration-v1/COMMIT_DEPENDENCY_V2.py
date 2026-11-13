from pathlib import Path
import hashlib
import json
import os
import subprocess

ROOT = Path("C:/Users/NSDAA/CRYPTO")
WORKTREE = ROOT / ".claude/worktrees/p6-current-status-startup"
PACKET = ROOT / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/dependency-integration-v1"
PRE = json.loads((PACKET / "PRESTATE.json").read_text(encoding="utf-8"))
DOCS = {"AGENTS.md", "docs/HANDOFF.md", "docs/spec/mistakes-ledger.md"}
GIT_ENV = os.environ.copy()
GIT_ENV["GIT_OPTIONAL_LOCKS"] = "0"
COMMANDS = []


def digest(data):
    return hashlib.sha256(data).hexdigest()


def git(*args):
    command = ["git", *args]
    result = subprocess.run(command, cwd=WORKTREE, env=GIT_ENV, capture_output=True)
    number = str(len(COMMANDS)).zfill(2)
    (PACKET / ("C2-" + number + ".stdout.bin")).write_bytes(result.stdout)
    (PACKET / ("C2-" + number + ".stderr.bin")).write_bytes(result.stderr)
    COMMANDS.append({"argv": command, "returncode": result.returncode,
                     "stdout_sha256": digest(result.stdout),
                     "stderr_sha256": digest(result.stderr)})
    (PACKET / "COMMIT_COMMANDS_V2.json").write_text(
        json.dumps(COMMANDS, indent=2) + "\n", encoding="utf-8")
    if result.returncode:
        raise RuntimeError((command, result.returncode,
                            result.stdout.decode("utf-8"), result.stderr.decode("utf-8")))
    return result.stdout


assert git("branch", "--show-current").decode().strip() == "codex/p6-current-status-startup"
assert git("rev-parse", "HEAD").decode().strip() == PRE["ours"]
assert git("rev-parse", "MERGE_HEAD").decode().strip() == PRE["theirs"]
assert git("ls-files", "-u", "-z") == b""
git("diff", "--cached", "--check")
expected_delta = {path for path, entry in PRE["expected_non_doc_union"].items()
                  if PRE["entries"]["ours"].get(path) != entry}
staged = {part.decode("utf-8") for part in git("diff", "--cached", "--name-only", "-z").split(b"\0") if part}
assert staged - DOCS == expected_delta == set(PRE["timer8"])
assert len([part for part in git("ls-files", "-z").split(b"\0") if part]) == 2507
for group, pins in PRE["named_pins"].items():
    for path, pin in pins.items():
        assert digest((WORKTREE / path).read_bytes()) == pin["sha256"], (group, path)
for path in DOCS:
    assert git("show", ":" + path) == (WORKTREE / path).read_bytes()
print(git("commit", "-m", "merge: integrate timer dependency for current STATUS startup").decode("utf-8"), flush=True)
head = git("rev-parse", "HEAD").decode().strip()
tree = git("rev-parse", "HEAD^{tree}").decode().strip()
parents = git("show", "-s", "--format=%P", "HEAD").decode().split()
assert parents == [PRE["ours"], PRE["theirs"]]
actual = {}
for row in git("ls-tree", "-r", "-z", "HEAD").split(b"\0"):
    if row:
        metadata, raw_path = row.split(b"\t", 1)
        mode, kind, oid = metadata.decode().split()
        actual[raw_path.decode("utf-8")] = {"mode": mode, "kind": kind, "oid": oid}
assert len(actual) == 2507
assert {path: entry for path, entry in actual.items() if path not in DOCS} == PRE["expected_non_doc_union"]
assert not (set(PRE["entries"]["ours"]) - set(actual))
assert not (set(PRE["entries"]["theirs"]) - set(actual))
package_inputs = {}
for path in ["pyproject.toml", "tests/architecture/rules/scope.py", "tests/architecture/rules/imports.py",
             "tests/architecture/rules/scope_brain.py", "tests/architecture/test_tripwires.py"]:
    package_inputs[path] = {"git_entry": actual[path], "sha256": digest((WORKTREE / path).read_bytes()),
                            "matches_exact_parent_union": actual[path] == PRE["expected_non_doc_union"][path]}
for group, pins in PRE["named_pins"].items():
    for path, pin in pins.items():
        assert digest((WORKTREE / path).read_bytes()) == pin["sha256"]
        assert actual[path]["oid"] == pin["oid"]
assert git("status", "--porcelain=v1", "--untracked-files=all") == b""
assert git("diff", "--cached", "--name-only", "-z") == b""
git("push", "origin", "HEAD:refs/heads/codex/p6-current-status-startup")
remote = git("ls-remote", "--heads", "origin", "refs/heads/codex/p6-current-status-startup").decode().split()
assert remote == [head, "refs/heads/codex/p6-current-status-startup"]
assert git("status", "--porcelain=v1", "--untracked-files=all") == b""
receipt = {
    "status": "ORDINARY_TWO_PARENT_DEPENDENCY_MERGE_COMMITTED_PUSHED_VERIFIED_SOURCE_ONLY",
    "branch": "codex/p6-current-status-startup", "worktree": str(WORKTREE),
    "head": head, "tree": tree, "parents": parents, "merge_base": PRE["base"],
    "git_tree_file_count": 2507, "count_method": "Git/index metadata only; no generic protected-NAME physical inventory",
    "remote_head_verified": head, "claim_sha256": PRE["claim_sha256"],
    "selected_contract_sha256": PRE["claim_selected_contract"],
    "exact_future_claim": "20production/new5tests/serializedMANIFEST1; CoreRunner7+SafeBox10 disjoint, final3Rootonly",
    "pre17": "UNHOOKED", "VERSION": "HELD", "actual20_author_release": False,
    "actual20_source_implementation": "ABSENT_AND_CLAIM_BEFORE_STATES_HELD",
    "named_parent_sources_exact": PRE["named_pins"],
    "all_non_doc_Git_entries": "EXACT_THREE_WAY_PARENT_UNION_BEFORE_AND_AFTER",
    "non_doc_entry_count": len(PRE["expected_non_doc_union"]),
    "no_source_manual_edit_or_deletion": True,
    "actual_conflicts": ["docs/HANDOFF.md", "docs/spec/mistakes-ledger.md"],
    "AGENTS": "Git auto-merge verified every additive instruction from both original parents",
    "document_resolution": "Full actual three-way parent/stage/conflict bytes preserved; both disjoint ledger append blocks retained; fresh canonical HF reconciled with one current STARTUP Now/row/summary and parent HF recovery references",
    "resolved_docs_sha256": {path: digest((WORKTREE / path).read_bytes()) for path in sorted(DOCS)},
    "package_grant_inputs": package_inputs,
    "MF319": {"sha256": "446f06af5281becae4c5bd1c5b330393ef1de9086c15ff6adae219d8ed641b51",
              "original_host_qualification_sha256": "1e4e7d5315cbda2a22fbec319d30a70d44414e39c074cf4ee88c38bafe93cfc7",
              "rows": 319, "bytes_fixed": True, "no_metadata_rewrite_or_new_qualification": True},
    "component_evidence_reused_not_inherited_union_gate": {
        "DATA": "4a852 original17affectedA8907PASS/CLEAN259c4999",
        "HTTP": "6f4 original8affectedA3253PASS/CLEAN74c19cb7",
        "Timer_repaired_human1": "a4d actual1PASS/CLEAN5c0600b0e119fd3b3692f625f80d3f90db0c88d01e61404042445587b25d4058",
        "Timer_remaining78": "a4d actual77PASS1FAIL/CLEAN42c94ae617af6b8f6f6228d20a92c507942843bc0b052e10f3fa2ed4dd437e2e; sameowner test-only diagnosis/repair active, original77 reused/failed1-only next",
        "no_fresh_whole80_or_union_gate": True},
    "next_exact_action": "Root verifies this source freeze; later ordinary-integrates exact Timer fixture repair after diagnosis/failed1 qualification if safe, then explicitly releases disjoint CoreRunner7 and SafeBox10. Final3/MF remain serialized Root-only, no executable family before genuine Homes/cohort/default/currentness/required acceptance.",
    "commit_preparation_refusal": "Metadata dictionary syntax typo was refused by Python before any command; exact bad fragment and correction retained in COMMIT_PREPARATION_REFUSAL.json; only unexecuted preservation retried",
    "no_tests_gates_native_PR_main_merge_rebase_reset_force_sync_or_source_fix_actions": True,
    "phase6_closed": False}
path = PACKET / "INTEGRATION.json"
path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
print("INTEGRATED", head, tree, "COUNT2507 RECEIPT", digest(path.read_bytes()), flush=True)
