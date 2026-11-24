"""CACHE-only exact-base proposal/static/apply proof; never import candidate code."""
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
builder = json.loads((AREA / "RECORD.json").read_text())
assert hashlib.sha256((AREA / "SOURCE.patch").read_bytes()).hexdigest() == builder["source_patch_sha256"]
paths = [row["path"] for row in builder["files"]] + ["deploy/router/safebox_web.py", "tests/unit/deploy/test_safebox_web.py"]
assert len(paths) == len(set(paths)) == 14
for row in builder["files"]:
    assert hashlib.sha256((AREA / "candidate" / row["path"]).read_bytes()).hexdigest() == row["candidate_sha256"]

snapshot = AREA / "static-source-4177-setup-final"
assert not snapshot.exists()
packed = subprocess.check_output(["git", "archive", "--format=tar", BASE], cwd=ROOT)
snapshot.mkdir()
with tarfile.open(fileobj=io.BytesIO(packed), mode="r:") as archive:
    for member in archive:
        path = Path(member.name)
        assert not path.is_absolute() and not {"..", "."}.intersection(path.parts), member.name
        target = snapshot / path
        if member.isdir():
            target.mkdir(parents=True, exist_ok=True)
        else:
            assert member.isfile(), member.name
            reader = archive.extractfile(member)
            assert reader is not None
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(reader.read())

checks = []
rows = []
def blob(content):
    return subprocess.check_output(["git", "hash-object", "--stdin"], input=content, cwd=ROOT).decode().strip()

def patch(logical, old, new, exists=True):
    before_blob = blob(old) if exists else "0" * 40
    header = "diff --git a/" + logical + " b/" + logical + "\n"
    header += "new file mode 100644\n" if not exists else ""
    header += "index " + before_blob + ".." + blob(new) + (" 100644\n" if exists else "\n")
    body = "".join(difflib.unified_diff(old.decode().splitlines(keepends=True), new.decode().splitlines(keepends=True), fromfile="a/" + logical if exists else "/dev/null", tofile="b/" + logical))
    assert body, logical
    return (header + body).encode()

chunks = []
for logical in paths:
    candidate = AREA / "candidate" / logical
    prior = snapshot / logical
    existed = prior.exists()
    old = prior.read_bytes() if existed else b""
    new = candidate.read_bytes()
    if logical.endswith(".py"):
        ast.parse(new, filename=logical)
        tool = str(ROOT / ".venv/Scripts/ruff.exe")
        result = subprocess.run([tool, "format", "--stdin-filename", logical, "-"], input=new, cwd=snapshot, capture_output=True)
        assert result.returncode == 0, result.stderr
        assert result.stdout == new, (logical, "candidate formatting changed")
        result = subprocess.run([tool, "check", "--stdin-filename", logical, "-", "--output-format", "concise"], input=new, cwd=snapshot, capture_output=True)
        checks.append({"kind": "AST-logical-Ruff", "path": logical, "exit": result.returncode, "stdout": result.stdout.decode(), "stderr": result.stderr.decode()})
        assert result.returncode == 0, result.stdout.decode()
    chunks.append(patch(logical, old, new, existed))
    rows.append({"path": logical, "new_file": not existed, "base_blob": blob(old) if existed else "0" * 40, "target_blob": blob(new), "base_sha256": hashlib.sha256(old).hexdigest(), "target_sha256": hashlib.sha256(new).hexdigest()})
    prior.parent.mkdir(parents=True, exist_ok=True)
    prior.write_bytes(new)

# Separate existing gate import adapter: never overwrite another case's candidate.
delta = json.loads((AREA / "LINUX_GATE_CONSUMER_DELTA.json").read_text())
gate_old = (snapshot / "scripts/linux_gate.py").read_bytes()
gate_new = gate_old.decode()
for edit in delta["edits"]:
    assert gate_new.count(edit["before"]) == edit["match_count"] == 1
    gate_new = gate_new.replace(edit["before"], edit["after"])
gate_new = gate_new.encode()
assert hashlib.sha256(gate_new).hexdigest() == delta["proposed_only_source_sha256"]
adapter = AREA / "gate-import-adapter"
(adapter / "before/scripts").mkdir(parents=True, exist_ok=True)
(adapter / "candidate/scripts").mkdir(parents=True, exist_ok=True)
(adapter / "before/scripts/linux_gate.py").write_bytes(gate_old)
(adapter / "candidate/scripts/linux_gate.py").write_bytes(gate_new)
gate_chunks = [patch("scripts/linux_gate.py", gate_old, gate_new)]
(snapshot / "scripts/linux_gate.py").write_bytes(gate_new)

# Preserve existing source-segment hash consumers if either changed adapter segment is pinned.
def segments(data):
    text = data.decode()
    result = {}
    for node in ast.parse(text).body:
        names = [node.name] if isinstance(node, (ast.FunctionDef, ast.ClassDef)) else [t.id for t in node.targets if isinstance(t, ast.Name)] if isinstance(node, ast.Assign) else [node.target.id] if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) else []
        for name in names:
            result[name] = ast.get_source_segment(text, node)
    return result
old_segments, new_segments = segments(gate_old), segments(gate_new)
consumer_moves = []
for name in old_segments:
    if old_segments[name] == new_segments.get(name):
        continue
    old_sha = hashlib.sha256(old_segments[name].encode()).hexdigest()
    new_sha = hashlib.sha256(new_segments[name].encode()).hexdigest()
    hits = []
    for path in sorted((snapshot / "tests").rglob("*.py")):
        original = path.read_bytes()
        if old_sha.encode() in original:
            revised = original.replace(old_sha.encode(), new_sha.encode())
            logical = path.relative_to(snapshot).as_posix()
            gate_chunks.append(patch(logical, original, revised))
            (adapter / "before" / logical).parent.mkdir(parents=True, exist_ok=True)
            (adapter / "candidate" / logical).parent.mkdir(parents=True, exist_ok=True)
            (adapter / "before" / logical).write_bytes(original)
            (adapter / "candidate" / logical).write_bytes(revised)
            path.write_bytes(revised)
            hits.append({"path": logical, "occurrences": original.count(old_sha.encode())})
    consumer_moves.append({"segment": name, "old_sha256": old_sha, "new_sha256": new_sha, "consumers": hits})
adapter_patch = b"".join(gate_chunks)
(AREA / "LINUX_GATE_IMPORT_ADAPTER.full-index.patch").write_bytes(adapter_patch)
(AREA / "GATE_IMPORT_CONSUMER_PROOF.json").write_text(json.dumps({"base": BASE, "moves": consumer_moves, "patch_sha256": hashlib.sha256(adapter_patch).hexdigest()}, indent=2) + "\n")

python_paths = [path for path in paths if path.endswith(".py")]
command = [str(ROOT / ".venv/Scripts/mypy.exe"), "--strict", "--no-incremental", "--cache-dir", str(AREA / "combined-mypy-cache"), *python_paths, "scripts/linux_gate.py"]
result = subprocess.run(command, cwd=snapshot, capture_output=True)
checks.append({"kind": "strict-mypy-exact-base-applied-cache-projection", "base_archive_sha256": hashlib.sha256(packed).hexdigest(), "command": command, "exit": result.returncode, "stdout": result.stdout.decode(), "stderr": result.stderr.decode()})
assert result.returncode == 0, result.stdout.decode() + result.stderr.decode()
for logical in ["scripts/linux_gate.py", *(hit["path"] for move in consumer_moves for hit in move["consumers"])]:
    content = (snapshot / logical).read_bytes()
    ast.parse(content)
    result = subprocess.run([str(ROOT / ".venv/Scripts/ruff.exe"), "check", "--stdin-filename", logical, "-", "--output-format", "concise"], input=content, cwd=snapshot, capture_output=True)
    assert result.returncode == 0, result.stdout.decode()
    checks.append({"kind": "gate-adapter-logical-Ruff", "path": logical, "exit": 0})

combined = b"".join(chunks)
target = AREA / "ACTIVATION_BUILD_WEB.full-index.patch"
target.write_bytes(combined)
index = AREA / "combined-setup-final-apply-owned.index"
assert not index.exists()
objects = AREA / "combined-apply-owned-objects"
objects.mkdir(exist_ok=True)
shared = Path(subprocess.check_output(["git", "rev-parse", "--git-common-dir"], cwd=ROOT).decode().strip())
shared = shared if shared.is_absolute() else ROOT / shared
environment = dict(os.environ, GIT_INDEX_FILE=str(index), GIT_OBJECT_DIRECTORY=str(objects), GIT_ALTERNATE_OBJECT_DIRECTORIES=str(shared.resolve() / "objects"))
try:
    subprocess.run(["git", "read-tree", BASE], cwd=ROOT, env=environment, capture_output=True, check=True)
    for name, file in (("fourteen-path-main-packet", target), ("separate-original-gate-import-adapter", AREA / "LINUX_GATE_IMPORT_ADAPTER.full-index.patch")):
        result = subprocess.run(["git", "apply", "--check", "--cached", str(file)], cwd=ROOT, env=environment, capture_output=True)
        assert result.returncode == 0, result.stderr.decode()
        checks.append({"kind": "exact-base-isolated-index-apply-check", "packet": name, "exit": 0})
finally:
    # Deliberately retained: no cleanup after the prior automatic-review rejection.
    pass

manifest = {"format": "p7.activation-build-web-combined.v1", "base": BASE, "status": "CACHE_STATIC_ONLY_NO_RUNTIME_TESTS", "paths": rows, "patch": target.name, "patch_sha256": hashlib.sha256(combined).hexdigest(), "gate_adapter_patch": "LINUX_GATE_IMPORT_ADAPTER.full-index.patch", "gate_adapter_sha256": hashlib.sha256(adapter_patch).hexdigest(), "builder_packet_sha256": builder["source_patch_sha256"], "builder_original_bytes_preserved": True, "root_pipeline_packet": "activation-pipeline-source (separate sibling-owned source, not applied or qualified here)", "tls_inputs": "UNKNOWN_UNQUALIFIED_FIXED_ENGINEERING_PATHS", "production_address_verified": False, "actual_root_or_uid1012_verified": False, "source_checkout_modified": False, "normal_index_modified": False, "product_imports_or_tests": False, "ssh_or_router_jobs": False, "cleanup": "NOT_ATTEMPTED_RETAINED_OWNED_STATIC_FILES"}
assert all(hashlib.sha256((AREA / "candidate" / row["path"]).read_bytes()).hexdigest() == row["target_sha256"] for row in rows), "Candidate bytes moved during final static capture"
(AREA / "FINAL_PACKAGE.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
(AREA / "FINAL_STATIC_PROOF.json").write_text(json.dumps({"format": "p7.activation-build-web-static.v1", "patch_sha256": manifest["patch_sha256"], "gate_adapter_sha256": manifest["gate_adapter_sha256"], "source_projection": str(snapshot), "source_rows": rows, "checks": checks}, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({"patch_sha256": manifest["patch_sha256"], "gate_adapter_sha256": manifest["gate_adapter_sha256"], "manifest_sha256": hashlib.sha256((AREA / "FINAL_PACKAGE.json").read_bytes()).hexdigest(), "static_sha256": hashlib.sha256((AREA / "FINAL_STATIC_PROOF.json").read_bytes()).hexdigest(), "mypy": checks[-3:]}, indent=2))
