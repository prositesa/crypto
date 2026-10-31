from pathlib import Path
import ast
import hashlib
import json
import subprocess
import sys
import tomllib

sys.stdout.reconfigure(encoding="utf-8")
root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
def git(*args):
    return subprocess.check_output(["git", *args], cwd=repo)
incoming = git("rev-parse", "MERGE_HEAD").decode().strip()
ours = git("rev-parse", "HEAD").decode().strip()
assert ours == "cd79b2f96e2474de81e8515f1534ce53fc9afe2a"
assert incoming == "cb938ff4f463ef38464678e49b5e2fc9e52f521d"
assert subprocess.run(["git", "merge-base", "--is-ancestor", "58f5bcec0fd67a0c96463b803474e097c99f2a01", incoming], cwd=repo, check=False).returncode == 0
evidence = root / ".cache/p6-full-closure/SI5-verified-main-merge-20261031"
evidence.mkdir(exist_ok=False)
conflicts = git("diff", "--name-only", "--diff-filter=U").decode().splitlines()
assert conflicts == ["docs/HANDOFF.md", "tests/architecture/test_tripwires.py"]
for name in conflicts:
    for label, raw in (("ours", git("show", "HEAD:" + name)), ("incoming", git("show", "MERGE_HEAD:" + name)), ("conflict", (repo / name).read_bytes())):
        (evidence / (label + "-" + name.replace("/", "--"))).write_bytes(raw)
trip = repo / "tests/architecture/test_tripwires.py"
lines = trip.read_text(encoding="utf-8").splitlines(True)
kept = []
state = "outside"
blocks = 0
for line in lines:
    if line.startswith("<<<<<<< "):
        assert state == "outside"
        state = "ours"
        blocks += 1
    elif line.startswith("======="):
        assert state == "ours"
        state = "incoming"
    elif line.startswith(">>>>>>> "):
        assert state == "incoming"
        state = "outside"
    elif state == "incoming":
        assert not line.strip(), "Unexpected nonempty incoming conflict; preserve/review it"
    else:
        kept.append(line)
assert state == "outside" and blocks == 2
trip.write_text("".join(kept), encoding="utf-8", newline="\n")
old_tree = ast.parse(git("show", "HEAD:tests/architecture/test_tripwires.py").decode("utf-8"))
new_tree = ast.parse(trip.read_text(encoding="utf-8"))
names = {"_assert_si4_signing_vocabulary_occurrences", "test_si4_signing_vocabulary_has_exact_identity_and_occurrences", "test_si4_signing_vocabulary_rejects_grant_and_occurrence_expansion"}
for name in names:
    before = next(n for n in old_tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
    after = next(n for n in new_tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
    assert ast.dump(before) == ast.dump(after)
source = git("show", "HEAD:docs/HANDOFF.md").decode("utf-8").splitlines()
main_handoff = git("show", "MERGE_HEAD:docs/HANDOFF.md").decode("utf-8").splitlines()
values = {
    "- **Phase 6 CURRENT FULL CLOSURE": next(x for x in source if x.startswith("- **P6 integrated startup CURRENT CLAIM")),
}
for prefix in ("- 2026-10-30 (ROOT الحالي", "| P6 CLOCK ephemeral observer lifetime |", "| P6 R12 protected Core STATUS intent |", "| P6 Phase5 authority producer dependencies |", "| Phase 6 full closure ("):
    values[prefix] = next(x for x in source if x.startswith(prefix))
for prefix, value in values.items():
    indexes = [i for i, x in enumerate(main_handoff) if x.startswith(prefix)]
    assert len(indexes) == 1, prefix
    main_handoff[indexes[0]] = value
index = next(i for i, x in enumerate(main_handoff) if x.startswith("- **P6 integrated startup CURRENT CLAIM"))
main_handoff[index] += " THIS ordinary dependency merge imports verifiedSI5/maincb938 (PR49head4ea/merge58f5). Both conflict versions preserved in SI5-verified-main-merge-20261031; no RootSI4 tripwire deleted, three functions exactHEAD/all assertions held. Latest canonical foreign HANDOFF entries preserved, no old history reintroduced. Gate and SI5 journal/decoder/conn/websocket/manifest inputs now changed; architecture and affected composition must qualify before expensive gates. No focused/wholeGREEN upgrade from merge. IR22 kernel code edit remains next under a narrow claim."
(repo / "docs/HANDOFF.md").write_text("\n".join(main_handoff) + "\n", encoding="utf-8", newline="\n")
assert hashlib.sha256((repo / "deploy/router/supervisor.py").read_bytes()).hexdigest() == "ed092982bec018a29bde526e90c1447018a54c1fdc6293b54466951ed648c74d"
assert hashlib.sha256((repo / "tests/unit/deploy/test_brain_native_census_diagnostic.py").read_bytes()).hexdigest() == "ab493f45eb211667b3d9ac5b91080c427817debf18d66bb1a9966b51263ab3a0"
manifest = repo / "src/trader_safebox/data/MANIFEST.toml"
parsed = tomllib.loads(manifest.read_text(encoding="utf-8"))
(evidence / "resolution.json").write_text(json.dumps({
    "ours": ours, "incoming": incoming, "PR49_merged_commit_ancestor_verified": True,
    "tripwire_resolution": "only two empty-incoming conflict blocks keep original three exact signing-vocabulary controls; no assertions/decorators deleted",
    "HANDOFF": "current canonical foreign lines retained, ROOT current state replaces outdated pointer",
    "manifest_parse_only": "PASS, authoritative file/hash/composition checks still required",
    "Kernel_and_native_diagnostic_bytes_unchanged": True,
    "merge_is_not_gate_or_phase_acceptance": True,
}, indent=2) + "\n", encoding="utf-8")
for command in (
    ["git", "add", "docs/HANDOFF.md", "tests/architecture/test_tripwires.py"],
    ["git", "diff", "--check", "--cached"],
    ["git", "commit", "-m", "merge main: integrate verified SI5 while preserving exact Phase6 tripwires"],
    ["git", "push", "origin", "claude/p6-attestd-runkinds"],
):
    subprocess.run(command, cwd=repo, check=True)
print(git("rev-parse", "HEAD").decode().strip())
