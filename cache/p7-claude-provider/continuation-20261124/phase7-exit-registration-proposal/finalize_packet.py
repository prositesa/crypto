"""Freeze exact name-only proposal; static AST proof and private-index apply, never tests."""

import ast
import hashlib
import json
import os
import subprocess
import zipfile
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
OUT = Path(__file__).parent
BASE = "4c2399027f0b965601146b8a547e6bbeddbb40fd"
EARLIER = "84e3b971d5864ccd61c4b4152a40ae9f27331a75"
KEYS = "src/trader/config/keys.py"
TEST = "tests/unit/config/test_posture_and_phase_gate.py"
GATE = "src/trader/config/phase_gate.py"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def git(*args, env=None, raw=None):
    result = subprocess.run(["git", *args], cwd=ROOT, env=env, input=raw, capture_output=True)
    assert result.returncode == 0, (args, result.stderr.decode(errors="replace"))
    return result.stdout


def blob(name, head=BASE):
    return git("show", head + ":" + name)


def assigned(tree, name):
    return next(node for node in tree.body if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == name)


before, after = blob(KEYS), (OUT / "source" / KEYS).read_bytes()
old_tree, new_tree = ast.parse(before), ast.parse(after)
old_registry = assigned(old_tree, "PHASE_EXIT_NAMES").value.args[0]
new_registry = assigned(new_tree, "PHASE_EXIT_NAMES").value.args[0]
assert isinstance(old_registry, ast.Dict) and isinstance(new_registry, ast.Dict)
assert [ast.literal_eval(key) for key in old_registry.keys] == [1, 4, 5]
assert [ast.literal_eval(key) for key in new_registry.keys] == [1, 4, 5, 7]
assert [ast.dump(value) for value in old_registry.values] == [ast.dump(value) for value in new_registry.values[:3]]
names = tuple(ast.literal_eval(assigned(new_tree, "PHASE_7_EXIT_NAMES").value))
common = tuple(ast.literal_eval(assigned(old_tree, "COMMON_EXIT_NAMES").value))
all_names = (*names, *common)
assert len(names) == 14 and len(set(all_names)) == len(all_names) == 17
assert set(names).isdisjoint({"lockdown_violations", "auth_soak_days"})
addition_start = after.index(b"# AR-P-07 / EXIT-NAMES-P7-P8-20261113:")
addition_end = after.index(b"PHASE_EXIT_NAMES: Final = MappingProxyType(", addition_start)
addition = after[addition_start:addition_end]
assert after.replace(addition, b"").replace(b"        7: (*PHASE_7_EXIT_NAMES, *COMMON_EXIT_NAMES),\n", b"") == before
assert ast.literal_eval(assigned(new_tree, "LIVE_LOCK_PHASE").value) == 19
assert ast.dump(assigned(old_tree, "REGISTERED_KEYS")) == ast.dump(assigned(new_tree, "REGISTERED_KEYS"))
assert ast.dump(assigned(old_tree, "REQUIRED_EXIT_RESULT")) == ast.dump(assigned(new_tree, "REQUIRED_EXIT_RESULT"))
test_before, test_after = blob(TEST), (OUT / "source" / TEST).read_bytes()
assert test_after.startswith(test_before)
old_test_names = {node.name for node in ast.parse(test_before).body if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")}
new_tests = [node for node in ast.parse(test_after).body if isinstance(node, ast.FunctionDef) and node.name.startswith("test_") and node.name not in old_test_names]
assert len(new_tests) == 3
assert all(blob(name) == blob(name, EARLIER) for name in (KEYS, TEST, GATE))
gate = blob(GATE)
gate_tree = ast.parse(gate)
exit_fn = next(node for node in gate_tree.body if isinstance(node, ast.FunctionDef) and node.name == "exit_names")
exit_source = ast.get_source_segment(gate.decode(), exit_fn)
assert "keys.PHASE_EXIT_NAMES.get(phase)" in exit_source and "if names is None:" in exit_source and "IssueKind.UNKNOWN_KEY" in exit_source
for name in ("EXITS_PROPOSED.md", "EXITS_PROPOSED.json"):
    (OUT / name).write_bytes((OUT / "name-contract-draft" / name).read_bytes())
proposed = json.loads((OUT / "EXITS_PROPOSED.json").read_bytes())
proposed_names = [row["name"] for row in proposed["rows"]]
assert proposed_names == list(all_names)
static = json.loads((OUT / "static-result.json").read_bytes())
typing = json.loads((OUT / "MYPY.json").read_bytes())
assert all(row["exit"] == 0 for row in static) and typing["exit"] == 0
for name in (KEYS, TEST):
    assert typing["input_sha256"][name] == sha((OUT / "source" / name).read_bytes())

common_dir = Path(git("rev-parse", "--git-common-dir").decode().strip())
if not common_dir.is_absolute():
    common_dir = (ROOT / common_dir).resolve()
objects = OUT / "private-objects"
objects.mkdir(exist_ok=True)
env = dict(os.environ, GIT_INDEX_FILE=str(OUT / "candidate.index"), GIT_OBJECT_DIRECTORY=str(objects), GIT_ALTERNATE_OBJECT_DIRECTORIES=str(common_dir / "objects"))
git("read-tree", BASE, env=env)
rows = []
for name in (KEYS, TEST):
    raw = (OUT / "source" / name).read_bytes()
    target = git("hash-object", "-w", "--stdin", env=env, raw=raw).decode().strip()
    git("update-index", "--cacheinfo", "100644," + target + "," + name, env=env)
    rows.append({"path": name, "sha256": sha(raw), "git_blob": target})
patch = git("diff", "--cached", "--full-index", "--binary", BASE, "--", env=env)
inverse = git("diff", "--cached", "--full-index", "--binary", "-R", BASE, "--", env=env)
git("diff", "--cached", "--check", BASE, env=env)
(OUT / "PHASE7_EXIT_NAMES.full-index.patch").write_bytes(patch)
(OUT / "PHASE7_EXIT_NAMES.inverse.patch").write_bytes(inverse)
checking = dict(env, GIT_INDEX_FILE=str(OUT / "apply.index"))
git("read-tree", BASE, env=checking)
git("apply", "--cached", "--check", "-", env=checking, raw=patch)
git("apply", "--cached", "-", env=checking, raw=patch)
for row in rows:
    assert git("rev-parse", ":" + row["path"], env=checking).decode().strip() == row["git_blob"]
git("apply", "--cached", "--check", "-", env=checking, raw=inverse)
git("apply", "--cached", "-", env=checking, raw=inverse)
assert not git("diff", "--cached", "--name-only", BASE, env=checking)

runbook = '''# Adoption and Linux verification: UNRUN

This CACHE patch touches only protected keys.py and its existing pure gate tests.
The source owner must adopt it through the existing exact-name closure decision,
source custody and ordinary review/qualification; this packet is not adoption.
Display EXITS_PROPOSED.md as the exact reviewable list at that existing closure
step. It adds no product question or separate permission flow. P7-S1–S5 approval
does not fabricate presentation of this exact list. All real acceptance remains
OPEN until its evidence and existing actual user approval are recorded.

Baseline gap is source/AST evidence only: committed84e3 and current4c239 have
registered phases1/4/5, no7. exit_names reads that mapping and raises UNKNOWN_KEY
on absent names. No Windows runtime call was made to pretend this is a measured
product run. Old phase_gate source and every old test byte remain unchanged.

The only production delta is a fourteen-name constant and mapping entry7 with
COMMON3. No config Key/default, result collector/endpoint, Store writer, approval
authority, Gate algorithm or LIVE19 setting changes. The three new tests check
exact names/all-missing, each name required (17 pure declared-DATA cases), and
no settings defaults or LIVE opening. Existing generic strict-bool, false,
unexpected-name and live-lock coverage is reused unchanged, not duplicated.
Test DATA are not acceptance records or writes of phase_gate.

After actual owner adoption, run once through the existing official Linux
qualifier on its exact clean reviewed source; all new tests and required affected
importers come from the current full pre-gate. The current carrier path below is
real but NOT patched by this packet. Do not run these prepared commands against
unadopted current4c239 or while its source is owned/mutating. If the owner adopts
elsewhere, bind its actual path/head before running; do not make a fake head.

```text
C:/Python314/python.exe -I C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/qualify.py C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-phase-join-01a20b61 P7-EXIT-NAMES-B-20261124 --leg B --base 4c2399027f0b965601146b8a547e6bbeddbb40fd
```

If and only if its actual original selector requires A, use the same reviewed
source/base with a fresh label and --leg A. Full pre-gate, all affected importers,
receipts, byte-verified archives and official owned cleanup remain mandatory.
If a label already exists, preserve it and choose a fresh original label.

Expected causal new tests on Linux: registered7 resolves the exact17 names;
empty results fail with all17 missing; removing any one declared DATA result
fails with exactly that name missing; no new Settings result/default appears
and registering7 does not open LIVE19. Generic existing gate controls still
reject false/nonbool/extra outcomes. No actual result or user approval is set.
Source review, Linux tests/qualification, adoption and phase acceptance are UNRUN.
'''
(OUT / "ADOPTION_AND_LINUX_CHECKS.md").write_text(runbook, encoding="utf-8")
proof = {"base": BASE, "earlier_actual_head": EARLIER, "owned_contract_bytes_unchanged_across_head_move": True, "baseline_registered_phases_AST": [1, 4, 5], "baseline_phase7_missing_unknown_key_path_AST": True, "baseline_gate_sha256": sha(gate), "candidate_registered_phases_AST": [1, 4, 5, 7], "new_specific_names": list(names), "common_unchanged": list(common), "production_delta": "PHASE_7_EXIT_NAMES tuple and mapping entry7 only", "undo_two_additions_restores_complete_keys_RAW": True, "all_prior_phase_entries_defaults_registry_gate_Store_LIVE19_held": True, "all_existing_test_bytes_held_sha256": sha(test_before), "new_test_functions": [node.name for node in new_tests], "new_test_parameter_cases": 19, "generic_false_nonbool_extra_gate_coverage": "REUSED_RAW_UNCHANGED", "AST2_Ruff2_format_Mypy2": "GREEN_STATIC_ONLY", "private_index_apply_exactblobs_inverse": "PASS", "name_process_decision": "EXIT-NAMES-P7-P8-20261113", "exact_list_presented": "NOT_ESTABLISHED", "new_product_question_or_approval_flow": "NONE_CREATED", "tracked_source_PR204_HANDOFF_Store_or_gate_result_writes": False, "product_imports_runtime_tests_SSH": False}
(OUT / "PROOF.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
manifest = {"format": "p7.phase-exit-registration-source-proposal.v1", "status": "FROZEN_CACHE_EXACT_LIST_DRAFT_FOR_EXISTING_CLOSURE_DECISION_NO_ACCEPTANCE", "base": BASE, "paths": rows, "patch_sha256": sha(patch), "inverse_sha256": sha(inverse), "names": {"specific": 14, "common_unchanged": 3, "total": 17}, "files": {name: sha((OUT / name).read_bytes()) for name in ("PROOF.json", "NAMES.json", "EXITS_PROPOSED.md", "EXITS_PROPOSED.json", "ADOPTION_AND_LINUX_CHECKS.md", "MYPY.json", "static-result.json")}, "source_owner_adoption": "PENDING_PROTECTED_KEYS_OWNER", "exact_list_presentation": "PENDING_EXISTING_EXIT_NAMES_CLOSURE_STEP", "Linux_runtime": "UNRUN", "actual_results_written": False, "phase_accepted": False}
(OUT / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
members = {"source/" + name: (OUT / "source" / name).read_bytes() for name in (KEYS, TEST)}
for name in ("MANIFEST.json", "PROOF.json", "NAMES.json", "EXITS_PROPOSED.md", "EXITS_PROPOSED.json", "ADOPTION_AND_LINUX_CHECKS.md", "MYPY.json", "static-result.json", "PHASE7_EXIT_NAMES.full-index.patch", "PHASE7_EXIT_NAMES.inverse.patch"):
    members[name] = (OUT / name).read_bytes()
archive = OUT / "PHASE7_EXIT_REGISTRATION_STATIC.zip"
with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as saved:
    for name, raw in members.items():
        saved.writestr(name, raw)
with zipfile.ZipFile(archive) as saved:
    assert saved.testzip() is None and set(saved.namelist()) == set(members)
    assert all(saved.read(name) == raw for name, raw in members.items())
final = {"manifest_sha256": sha((OUT / "MANIFEST.json").read_bytes()), "archive_sha256": sha(archive.read_bytes()), "archive_bytes": archive.stat().st_size, "archive_members": len(members), "archive_crc_exactbytes": "PASS", **manifest}
(OUT / "FINAL.json").write_text(json.dumps(final, indent=2) + "\n", encoding="utf-8")
print(json.dumps(final, indent=2))
