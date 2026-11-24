"""Static exact-base/dependency source projection and patch proof; never execute product code."""
from pathlib import Path
import ast
import difflib
import hashlib
import io
import json
import os
import subprocess
import tarfile

ROOT = Path("C:/Users/NSDAA/CRYPTO")
AREA = Path(__file__).parent
BASE = "4177daafeb8bc5ec4c1b5c1b890641a857508b29"
PRIOR = AREA.parent / "brain-role-native-control"
DEPENDENCY = PRIOR / "brain-role-native-control.full-index.patch"
DEP_SHA = "d79c31a752ca7d1cd2f481a3720891277f5bdf7d9488b942d4166c98a396687e"
assert hashlib.sha256(DEPENDENCY.read_bytes()).hexdigest() == DEP_SHA
prior = json.loads((PRIOR / "SOURCE_PACKAGE.json").read_text())
gate = json.loads((AREA / "GATE_REGISTRATION_RECORD.json").read_text())
assert hashlib.sha256((AREA / gate["patch"]).read_bytes()).hexdigest() == gate["patch_sha256"]
paths = sorted([row["path"] for row in gate["files"]] + ["scripts/linux_si9_root_control.py", "tests/unit/scaffold/test_linux_brain_approved_control.py"])
assert len(paths) == len(set(paths)) == 6
snapshot = AREA / "static-source-4177-approved-final"
assert not snapshot.exists()
packed = subprocess.check_output(["git", "archive", "--format=tar", BASE], cwd=ROOT)
snapshot.mkdir()
with tarfile.open(fileobj=io.BytesIO(packed), mode="r:") as archive:
    for member in archive:
        path = Path(member.name)
        assert not path.is_absolute() and not {"..", "."}.intersection(path.parts)
        target = snapshot / path
        if member.isdir():
            target.mkdir(parents=True, exist_ok=True)
        else:
            assert member.isfile(), member.name
            reader = archive.extractfile(member)
            assert reader is not None
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(reader.read())
for row in prior["paths"]:
    source = PRIOR / "candidate" / row["path"]
    assert hashlib.sha256(source.read_bytes()).hexdigest() == row["target_sha256"]
    target = snapshot / row["path"]
    if not row.get("new_file"):
        assert hashlib.sha256(target.read_bytes()).hexdigest() == row["base_sha256"]
    else:
        assert not target.exists()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(source.read_bytes())

def blob(content):
    return subprocess.check_output(["git", "hash-object", "--stdin"], input=content, cwd=ROOT).decode().strip()

rows, chunks, checks = [], [], []
for logical in paths:
    target = snapshot / logical
    existed = target.exists()
    old = target.read_bytes() if existed else b""
    if existed:
        assert (AREA / "before" / logical).read_bytes() == old, logical
    else:
        assert logical == "tests/unit/scaffold/test_linux_brain_approved_control.py"
    new = (AREA / "candidate" / logical).read_bytes()
    ast.parse(new, filename=logical)
    tool = str(ROOT / ".venv/Scripts/ruff.exe")
    result = subprocess.run([tool, "format", "--stdin-filename", logical, "-"], input=new, cwd=snapshot, capture_output=True)
    assert result.returncode == 0 and result.stdout == new, (logical, result.stderr)
    result = subprocess.run([tool, "check", "--stdin-filename", logical, "-", "--output-format", "concise"], input=new, cwd=snapshot, capture_output=True)
    checks.append({"kind": "AST-logical-Ruff", "path": logical, "exit": result.returncode, "stdout": result.stdout.decode(), "stderr": result.stderr.decode()})
    assert result.returncode == 0, result.stdout.decode()
    header = "diff --git a/" + logical + " b/" + logical + "\n"
    header += "new file mode 100644\n" if not existed else ""
    old_blob, new_blob = blob(old) if existed else "0" * 40, blob(new)
    header += "index " + old_blob + ".." + new_blob + (" 100644\n" if existed else "\n")
    diff = "".join(difflib.unified_diff(old.decode().splitlines(keepends=True), new.decode().splitlines(keepends=True), fromfile="a/" + logical if existed else "/dev/null", tofile="b/" + logical))
    assert diff, logical
    chunks.append((header + diff).encode())
    rows.append({"path": logical, "new_file": not existed, "base_blob": old_blob, "target_blob": new_blob, "base_sha256": hashlib.sha256(old).hexdigest(), "target_sha256": hashlib.sha256(new).hexdigest()})
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(new)

command = [str(ROOT / ".venv/Scripts/mypy.exe"), "--strict", "--no-incremental", "--cache-dir", str(AREA / "final-mypy-cache"), *paths]
result = subprocess.run(command, cwd=snapshot, capture_output=True)
checks.append({"kind": "strict-mypy-exact-4177-native-dependency-projection", "exit": result.returncode, "stdout": result.stdout.decode(), "stderr": result.stderr.decode(), "command": command})
assert result.returncode == 0, result.stdout.decode() + result.stderr.decode()
patch = b"".join(chunks)
output = AREA / "BRAIN_APPROVED_VENDOR.full-index.patch"
output.write_bytes(patch)
index = AREA / "final-apply-owned.index"
assert not index.exists()
objects = AREA / "final-apply-owned-objects"
objects.mkdir(exist_ok=True)
shared = Path(subprocess.check_output(["git", "rev-parse", "--git-common-dir"], cwd=ROOT).decode().strip())
shared = shared if shared.is_absolute() else ROOT / shared
environment = dict(os.environ, GIT_INDEX_FILE=str(index), GIT_OBJECT_DIRECTORY=str(objects), GIT_ALTERNATE_OBJECT_DIRECTORIES=str(shared.resolve() / "objects"))
subprocess.run(["git", "read-tree", BASE], cwd=ROOT, env=environment, capture_output=True, check=True)
for label, argv in (("apply-immutable-original-native-packet", ["git", "apply", "--cached", str(DEPENDENCY)]), ("check-additive-approved-vendor-packet", ["git", "apply", "--check", "--cached", str(output)])):
    result = subprocess.run(argv, cwd=ROOT, env=environment, capture_output=True)
    assert result.returncode == 0, result.stderr.decode()
    checks.append({"kind": "isolated-CACHE-index", "operation": label, "exit": 0})
assert all(hashlib.sha256((AREA / "candidate" / row["path"]).read_bytes()).hexdigest() == row["target_sha256"] for row in rows)
assert all(hashlib.sha256((snapshot / row["path"]).read_bytes()).hexdigest() == row["target_sha256"] for row in rows)

def segments(data):
    text = data.decode()
    return {node.name: ast.get_source_segment(text, node) for node in ast.parse(text).body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
old = segments((AREA / "before/scripts/linux_si9_root_control.py").read_bytes())
new = segments((AREA / "candidate/scripts/linux_si9_root_control.py").read_bytes())
changed = {name for name in old if old[name] != new.get(name)}
expected = {"_ReleasePrefix", "_ReleaseTrees", "_release_payload", "_release_recipe", "run_brain_cli_install"}
assert changed == expected, changed
checks.append({"kind": "original-controller-source-reuse", "changed_original_segments": sorted(changed), "all_other_original_segments_byte_identical": True, "unchanged_count": len(old) - len(changed), "legacy_run_body": "Moved to _run_brain_cli with only explicit case/payload/context/physical-hash/proof variant deltas; original child/auth/deadline/reap methods byte-identical."})
manifest = {"format": "p7.brain-approved-vendor.source-package.v1", "status": "FROZEN_CACHE_STATIC_ONLY_RUNTIME_UNRUN", "base_commit": BASE, "dependency_patch": {"path": str(DEPENDENCY), "sha256": DEP_SHA}, "runtime_prerequisites": {"original_cli_only_binder_sha256": "2b9fe6b6792811b7d0a422df6fa34eefa74a13d70177e8b18e643d6724b4aa20", "measured_IMAGE_mode_repair_sha256": "e381e7e1f8c312b101b38a90f52a54743f87029f6aae2a7f46d79de550c72697", "actual_source_owner": "P6", "native_target": "test2, only after official existing incident disposition"}, "patch": output.name, "patch_sha256": hashlib.sha256(patch).hexdigest(), "paths": rows, "artifact_audit_sha256": hashlib.sha256((AREA / "ARTIFACT_CONTRACT_AUDIT.json").read_bytes()).hexdigest(), "gate_subpacket_sha256": gate["patch_sha256"], "materialization_package_sha256": hashlib.sha256((AREA / "materialization/PACKAGE.json").read_bytes()).hexdigest(), "vendor_artifact_content_read": False, "product_imports_or_tests": False, "artifact_materialization_executed": False, "ssh_or_native_jobs": False, "actual_source_checkout_or_normal_index_modified": False, "production_release_accepted": False, "phase_accepted": False}
(AREA / "FINAL_PACKAGE.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
proof = {"format": "p7.brain-approved-vendor.static-proof.v1", "base_archive_sha256": hashlib.sha256(packed).hexdigest(), "source_projection": str(snapshot), "patch_sha256": manifest["patch_sha256"], "dependency_sha256": DEP_SHA, "source_rows": rows, "checks": checks, "owned_static_files": "Retained; no cleanup attempted after prior automatic-review refusal."}
(AREA / "FINAL_STATIC_PROOF.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({"patch_sha256": manifest["patch_sha256"], "manifest_sha256": hashlib.sha256((AREA / "FINAL_PACKAGE.json").read_bytes()).hexdigest(), "static_sha256": hashlib.sha256((AREA / "FINAL_STATIC_PROOF.json").read_bytes()).hexdigest(), "paths": len(rows), "mypy": next(check["stdout"] for check in checks if check["kind"].startswith("strict-mypy")), "unchanged_original_control_segments": len(old) - len(changed)}, indent=2))
