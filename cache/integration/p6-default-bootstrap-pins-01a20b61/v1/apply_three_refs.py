"""Bounded source change after the durable claim and terminal normal sync."""

import ast
import difflib
import hashlib
import json
from pathlib import Path
import subprocess

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-default-bootstrap-pins-01a20b61"
A = Path(__file__).resolve().parent
P = "scripts/linux_default_ca_control.py"
CLAIM = "668524e03da69429624980dbed85b4436f4f765d"
CHANGES = (
    ("b7daa040e7ff1c6d630f5a179c746994a29f0553c9f3b2eb5ce3443da94d32d2", "67f54f2ae9f1de191e3022801ac14638cc160de23a8b4c97fbf702edc3281647"),
    ("051fdd2fb02d0c6ee9dc699950deac2acb1d6547468f3e4760be502578f5dfab", "04581cec17006a2312624c2390ec5c0de6e958c9f9c5e28e5455f4da3bc02dbb"),
    ("integration/p6-default-native-control-01a20b61/v1/bootstrap-build-2861", "integration/p6-sbox-build-5f05-01a20b61"),
)


def git(*args):
    return subprocess.check_output(["git", "-C", str(W), *args])


sync = json.loads((A / "CLAIM-SYNC.json").read_bytes())
assert sync["terminal"] is True and sync["normal_sync_only"] is True
assert git("rev-parse", "HEAD").decode().strip() == CLAIM
assert not git("status", "--porcelain")
before = (A / "before.py").read_bytes()
assert (W / P).read_bytes() == before
after = before
for old, new in CHANGES:
    assert after.count(old.encode()) == 1
    after = after.replace(old.encode(), new.encode(), 1)
inverse = after
for old, new in reversed(CHANGES):
    assert inverse.count(new.encode()) == 1
    inverse = inverse.replace(new.encode(), old.encode(), 1)
assert inverse == before
old_tree = ast.parse(before)
new_tree = ast.parse(after)
assert sum(isinstance(n, ast.Assert) for n in ast.walk(old_tree)) == sum(isinstance(n, ast.Assert) for n in ast.walk(new_tree))
old_functions = {n.name: ast.dump(n, include_attributes=False) for n in old_tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
new_functions = {n.name: ast.dump(n, include_attributes=False) for n in new_tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
assert set(old_functions) == set(new_functions)
assert [name for name in old_functions if old_functions[name] != new_functions[name]] == ["fresh_artifacts"]
old_census = json.loads((C / ".cache/integration/p6-default-native-control-01a20b61/v1/bootstrap-build-2861/source.json").read_bytes())
new_census = json.loads((C / ".cache/integration/p6-sbox-build-5f05-01a20b61/source.json").read_bytes())
census_changes = [name for name in old_census["files"] if old_census["files"][name] != new_census["files"].get(name)]
assert len(census_changes) == 4
(W / P).write_bytes(after)
(A / "after.py").write_bytes(after)
patch = git("diff", "--full-index", "--", P)
(A / "BOOTSTRAP_CURRENT3.full-index.patch").write_bytes(patch)
proof = {
    "claim_head": CLAIM,
    "path": P,
    "before_sha256": hashlib.sha256(before).hexdigest(),
    "after_sha256": hashlib.sha256(after).hexdigest(),
    "patch_sha256": hashlib.sha256(patch).hexdigest(),
    "exact_ASCII_literal_substitutions": list(CHANGES),
    "whole_inverse_byte_exact": inverse == before,
    "all_other_function_class_ASTs_held": len(old_functions) - 1,
    "fresh_artifacts_guard_algorithm_inverse_exact": True,
    "assertion_ASTs_held": sum(isinstance(n, ast.Assert) for n in ast.walk(old_tree)),
    "actual_old_vs_current_public_census_changed_paths": census_changes,
    "package_source_wheel_archive_payload_contents_not_read": True,
    "public_census_metadata_files_read": 2,
    "new_build_or_native_runtime": False,
    "normal_strict_static": "PENDING",
    "source_review": "SAME reviewer pending actual clean head",
}
(A / "SOURCE-GUARD.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
hf = W / "docs/HANDOFF.md"
hf.write_bytes(("- **P6 DEFAULT BOOTSTRAP THREE-LITERAL REPAIR, 2026-11-25 / p6_native_courier:** After claim668524e0/push/terminal normal sync, ONLY linux_default_ca_control.py switches wheel67f54/source04581/fixed p6-sbox-build-5f05 directory. Lock3543 and every hash/census/lock/profile/default180/productionNone guard remain; whole inverse is exact. Existing public census metadata proves four changed package files made old2861 references stale. SOURCE-GUARD in p6-default-bootstrap-pins-01a20b61/v1; no rebuild, wheel/archive/package-source reread, product import, runtime/native or acceptance. Actual normal strict static1 and SAME source review follow; custody remains here until explicit RETURN.\n\n").encode() + hf.read_bytes())
lesson = W / "docs/spec/lessons.md"
lesson.write_bytes(lesson.read_bytes() + b"\n- Bind original native artifact consumers to the already-built current distribution (2026-11-25): f810 reused a valid current5f05 build, while default-CA fresh_artifacts still selected old2861 wheel/source pins and its fixed directory. Compare public source-census metadata and declared build receipt before native execution; move the existing fixed references together. Preserve the original artifact hash, full current-source census and lock equality refusals, and reuse the build rather than adding an override or rebuilding unchanged inputs.\n")
ledger = W / "docs/spec/mistakes-ledger.md"
ledger.write_bytes(ledger.read_bytes() + b"\n## 2026-11-25: current bootstrap build left an old fixed consumer\n\nThe original f810 default-CA helper still pinned old2861 wheel/source and fixed directory; two public census records differ in four package files although the current5f05 build174 applicability is proved. The source-provable first refusal is CURRENT_DECLARED_BOOTSTRAP_SOURCE_DIFFERS, not a native run or phase failure. Update exactly the three existing literals to the verified current build; retain its full source/hash/lock checks and every unrelated AST. No wheel rebuild, authority override, native retry or test mirroring constants. Original fresh_artifacts validation remains the automated guard. Proof: .cache/integration/p6-default-bootstrap-pins-01a20b61/v1.\n")
print(json.dumps(proof))
