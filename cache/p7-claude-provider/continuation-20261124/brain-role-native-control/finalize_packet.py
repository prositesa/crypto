"""Freeze a CACHE proposal and check exact-base apply without a worktree mutation."""

from pathlib import Path
import ast
import difflib
import hashlib
import json
import os
import subprocess

ROOT = Path("C:/Users/NSDAA/CRYPTO")
SOURCE = ROOT / ".claude/worktrees/p6-version-01a20b61"
AREA = Path(__file__).parent
BASE = "81dd5fdb01092ad4d593bc51253680e5f6a1044a"
BINDER = AREA.parent / "brain-role-acceptance/brain-role-cli-only.full-index.patch"
BINDER_SHA = "2b9fe6b6792811b7d0a422df6fa34eefa74a13d70177e8b18e643d6724b4aa20"
assert hashlib.sha256(BINDER.read_bytes()).hexdigest() == BINDER_SHA
checks = []
rows = []
patches = []
paths = sorted(path.relative_to(AREA / "candidate").as_posix() for path in (AREA / "candidate").rglob("*.py"))
for logical in paths:
    candidate = AREA / "candidate" / logical
    before = AREA / "before" / logical
    original = subprocess.run(["git", "show", BASE + ":" + logical], cwd=ROOT, capture_output=True)
    if original.returncode == 0:
        assert before.read_bytes() == original.stdout, logical
        old = original.stdout
    else:
        assert not before.exists(), logical
        assert logical == "tests/unit/scaffold/test_linux_brain_cli_control.py", logical
        old = b""
    formatted = subprocess.run([str(ROOT / ".venv/Scripts/ruff.exe"), "format", "--stdin-filename", logical, "-"], input=candidate.read_bytes(), cwd=ROOT, capture_output=True)
    assert formatted.returncode == 0, formatted.stderr
    candidate.write_bytes(formatted.stdout)
    new = formatted.stdout
    ast.parse(new, filename=logical)
    lint = subprocess.run([str(ROOT / ".venv/Scripts/ruff.exe"), "check", "--stdin-filename", logical, "-", "--output-format", "concise"], input=new, cwd=ROOT, capture_output=True)
    checks.append({"kind": "ast-logical-ruff", "path": logical, "exit": lint.returncode, "stdout": lint.stdout.decode(), "stderr": lint.stderr.decode()})
    assert lint.returncode == 0, lint.stdout.decode()
    blob = lambda content: subprocess.check_output(["git", "hash-object", "--stdin"], input=content, cwd=ROOT).decode().strip()
    old_blob, new_blob = (blob(old) if original.returncode == 0 else "0" * 40), blob(new)
    header = "diff --git a/" + logical + " b/" + logical + "\n"
    header += ("new file mode 100644\n" if original.returncode else "")
    header += "index " + old_blob + ".." + new_blob + ("\n" if original.returncode else " 100644\n")
    diff = "".join(difflib.unified_diff(old.decode().splitlines(keepends=True), new.decode().splitlines(keepends=True), fromfile="a/" + logical if old else "/dev/null", tofile="b/" + logical))
    assert diff, logical
    patches.append(header + diff)
    rows.append({"path": logical, "new_file": original.returncode != 0, "base_blob": old_blob, "target_blob": new_blob, "base_sha256": hashlib.sha256(old).hexdigest(), "target_sha256": hashlib.sha256(new).hexdigest()})

command = [str(ROOT / ".venv/Scripts/mypy.exe"), "--strict", "--no-incremental", "--cache-dir", str(AREA / "mypy-cache")]
for logical in paths:
    if (AREA / "before" / logical).exists():
        command += ["--shadow-file", logical, str(AREA / "candidate" / logical)]
command += [logical if (AREA / "before" / logical).exists() else str(AREA / "candidate" / logical) for logical in paths]
dependency_head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=SOURCE).decode().strip()
mypy = subprocess.run(command, cwd=SOURCE, capture_output=True)
assert dependency_head == subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=SOURCE).decode().strip()
checks.append({"kind": "strict-mypy-shadow", "dependency_checkout_head": dependency_head, "command": command, "exit": mypy.returncode, "stdout": mypy.stdout.decode(), "stderr": mypy.stderr.decode()})
assert mypy.returncode == 0, mypy.stdout.decode() + mypy.stderr.decode()

def segments(data):
    text = data.decode()
    return {node.name: ast.get_source_segment(text, node) for node in ast.parse(text).body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}

control = "scripts/linux_si9_root_control.py"
old_control = segments((AREA / "before" / control).read_bytes())
new_control = segments((AREA / "candidate" / control).read_bytes())
expected_changed = {"_ReleaseTrees", "_release_payload", "_release_recipe"}
changed = {name for name in old_control if old_control[name] != new_control.get(name)}
assert changed == expected_changed, changed
protected = {name: hashlib.sha256(text.encode()).hexdigest() for name, text in old_control.items() if name not in expected_changed}
checks.append({"kind": "original-control-source-segments", "changed_original_segments": sorted(changed), "all_other_original_segment_count": len(protected), "all_other_original_segments_byte_identical": True, "protected_sha256": protected})

patch = "".join(patches).encode()
patch_path = AREA / "brain-role-native-control.full-index.patch"
patch_path.write_bytes(patch)
index = AREA / "apply-check-owned.index"
assert index.resolve().parent == AREA.resolve()
assert not index.exists()
objects = AREA / "apply-check-owned-objects"
objects.mkdir(exist_ok=True)
shared = Path(subprocess.check_output(["git", "rev-parse", "--git-common-dir"], cwd=ROOT).decode().strip())
shared = shared if shared.is_absolute() else ROOT / shared
environment = dict(os.environ, GIT_INDEX_FILE=str(index), GIT_OBJECT_DIRECTORY=str(objects), GIT_ALTERNATE_OBJECT_DIRECTORIES=str(shared.resolve() / "objects"))
apply_checks = []
try:
    subprocess.run(["git", "read-tree", BASE], cwd=ROOT, env=environment, check=True, capture_output=True)
    for name, commands in (
        ("native-on-exact-base", [["git", "apply", "--check", "--cached", str(patch_path)]]),
        ("binder-then-native-on-exact-base", [["git", "apply", "--cached", str(BINDER)], ["git", "apply", "--check", "--cached", str(patch_path)]]),
    ):
        outputs = []
        for command in commands:
            result = subprocess.run(command, cwd=ROOT, env=environment, capture_output=True)
            outputs.append({"command": command, "exit": result.returncode, "stdout": result.stdout.decode(), "stderr": result.stderr.decode()})
            assert result.returncode == 0, result.stderr.decode()
        apply_checks.append({"kind": name, "commands": outputs})
finally:
    if index.exists():
        index.unlink()
checks += apply_checks
checks.append({"kind": "actual-worktree-scope", "tracked_source_changed": False, "normal_git_index_changed": False, "product_imports_or_tests_executed": False, "ssh_or_native_jobs_started": False})

manifest = {"format": "p7.cache-source-proposal.v1", "name": "original-brain-cli-native-channel-component", "base_commit": BASE, "source_owner": "P6 original VERSION/shared IMAGE/linux_gate owner", "external_dependency": {"path": str(BINDER), "sha256": BINDER_SHA, "notice": "55655ca3a5406c16fa869589e3321756f988237f", "immutable": True}, "paths": rows, "patch": patch_path.name, "patch_sha256": hashlib.sha256(patch).hexdigest(), "qualification": "CACHE_STATIC_ONLY_PRODUCT_TESTS_UNRUN", "known_unrepaired_gap": "Actual Dockerfile brain_account_homes.py=0555, while original _release_image_identity requires0644 for all CLI helper files; retain first actual Linux/native refusal before owner repair.", "native_case": "brain-cli-installed", "actual_runtime_accepted": False, "production_release_accepted": False, "phase_accepted": False}
(AREA / "SOURCE_PACKAGE.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
(AREA / "STATIC_PROOF.json").write_text(json.dumps({"format": "p7.cache-static-proof.v1", "patch_sha256": manifest["patch_sha256"], "checks": checks}, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({"paths": len(rows), "patch_sha256": manifest["patch_sha256"], "source_package_sha256": hashlib.sha256((AREA / "SOURCE_PACKAGE.json").read_bytes()).hexdigest(), "static_proof_sha256": hashlib.sha256((AREA / "STATIC_PROOF.json").read_bytes()).hexdigest(), "mypy": mypy.stdout.decode().strip(), "apply_checks": [row["kind"] for row in apply_checks], "control_unchanged_original_segments": len(protected)}, indent=2))
