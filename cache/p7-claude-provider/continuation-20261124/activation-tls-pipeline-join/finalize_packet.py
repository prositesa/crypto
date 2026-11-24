"""Cache-only exact-base combined source/patch/archive proof; no product execution."""

import ast
import hashlib
import io
import json
import os
import re
import subprocess
import tarfile
import tomllib
import zipfile
from pathlib import Path

REPO = Path("C:/Users/NSDAA/CRYPTO")
OUT = Path(__file__).parent
BASE = "4177daafeb8bc5ec4c1b5c1b890641a857508b29"
SOURCE = OUT / "source"
CANDIDATE = OUT / "candidate"
DEPENDENCY = OUT / "dependency-source"
HELPER = OUT.parent / "activation-build-web-source"

def digest(data):
    return hashlib.sha256(data).hexdigest()

def write_json(name, value):
    (OUT / name).write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8", newline="\n")

combined = {}
for tree in (DEPENDENCY, SOURCE):
    for path in sorted(tree.rglob("*")):
        if path.is_file():
            assert not path.is_symlink()
            combined[path.relative_to(tree).as_posix()] = path.read_bytes()

# Update every changed SafeBox row against final formatted bytes. Frozen kinds stay fixed.
manifest_name = "src/trader_safebox/data/MANIFEST.toml"
manifest = combined[manifest_name].decode()
manifest_rows = {row["path"]: row for row in tomllib.loads(manifest)["file"]}
for name, data in sorted(combined.items()):
    if name == manifest_name or not name.startswith(("src/trader_safebox/", "tests/safebox/", "tests/invariants/")):
        continue
    if name not in manifest_rows:
        manifest += f'\n[[file]]\npath = "{name}"\nkind = "FILE"\nsha256 = "{digest(data)}"\n'
        manifest_rows[name] = {"path": name, "kind": "FILE", "sha256": digest(data)}
    pattern = '(path = "' + re.escape(name) + '"\nkind = "[^"\\n]+"\nsha256 = ")[0-9a-f]{64}(")'
    manifest, count = re.subn(pattern, lambda match: match[1] + digest(data) + match[2], manifest)
    assert count == 1, name
combined[manifest_name] = manifest.encode()
(SOURCE / manifest_name).write_bytes(combined[manifest_name])
write_json("manifest-delta.json", {"changed_or_new": [{"path": name, "sha256": digest(data)} for name, data in sorted(combined.items()) if name != manifest_name and name.startswith(("src/trader_safebox/", "tests/safebox/", "tests/invariants/"))], "frozen_kinds_changed": False})
write_json("dependency-proof.json", {"predecessor": json.loads((OUT / "predecessor-proof.json").read_bytes()), "tls": json.loads((OUT / "tls-dependency-proof.json").read_bytes()), "shipping_join": json.loads((OUT / "build-join.json").read_bytes())})

# The separate official-runner import adapter remains byte-for-byte immutable.
adapter_raw = (HELPER / "LINUX_GATE_IMPORT_ADAPTER.full-index.patch").read_bytes()
assert digest(adapter_raw) == "a32ad111d5a702796549203ee6daa6fec20cfc9deb1011c945d0b340e6af4b2c"
adapter_file = HELPER / "gate-import-adapter/candidate/scripts/linux_gate.py"
adapter = adapter_file.read_bytes()
(OUT / "LINUX_GATE_IMPORT_ADAPTER.full-index.patch").write_bytes(adapter_raw)

for name, data in combined.items():
    destination = CANDIDATE / name
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(data)

def git(*args, env=None, data=None):
    result = subprocess.run(["git", *args], cwd=REPO, env=env, input=data, capture_output=True)
    assert result.returncode == 0, (args, result.stdout.decode(errors="replace"), result.stderr.decode(errors="replace"))
    return result.stdout

base_tree = git("ls-tree", "-r", BASE).decode().splitlines()
base_nodes = {}
for line in base_tree:
    mode, kind, remainder = line.split(maxsplit=2)
    blob, name = remainder.split("\t", 1)
    assert kind == "blob"
    base_nodes[name] = (mode, blob)
base_inventory = set(base_nodes)
base_data = {}
with tarfile.open(fileobj=io.BytesIO(git("archive", BASE))) as opened:
    for member in opened:
        if member.isfile():
            stream = opened.extractfile(member)
            assert stream is not None
            base_data[member.name] = stream.read()
manifest_rows = {row["path"]: row for row in tomllib.loads(combined[manifest_name].decode())["file"]}
expected = {name for name in base_inventory if name.startswith(("src/trader_safebox/", "tests/safebox/", "tests/invariants/")) or name == "deps/locks/safebox.lock"}
expected |= {name for name in combined if name.startswith(("src/trader_safebox/", "tests/safebox/", "tests/invariants/"))}
expected.discard(manifest_name)
assert set(manifest_rows) == expected, (sorted(expected - set(manifest_rows)), sorted(set(manifest_rows) - expected))
for name, row in manifest_rows.items():
    data = combined.get(name)
    if data is None:
        data = base_data[name]
    assert digest(data) == row["sha256"], name
base_manifest = tomllib.loads(base_data[manifest_name].decode())
for row in base_manifest["file"]:
    actual = manifest_rows[row["path"]]
    assert actual["kind"] == row["kind"] and actual.get("bound") == row.get("bound"), row["path"]

static_rows = []
for name, data in sorted(combined.items()):
    if not name.endswith(".py"):
        continue
    ast.parse(data)
    lint = subprocess.run([str(REPO / ".venv/Scripts/ruff.exe"), "check", "--output-format", "concise", "--stdin-filename", name, "-"], cwd=REPO, input=data, capture_output=True)
    fmt = subprocess.run([str(REPO / ".venv/Scripts/ruff.exe"), "format", "--check", "--stdin-filename", name, "-"], cwd=REPO, input=data, capture_output=True)
    assert lint.returncode == 0, (name, lint.stdout.decode())
    assert fmt.returncode == 0, (name, fmt.stderr.decode())
    static_rows.append({"path": name, "sha256": digest(data), "AST": "PASS", "Ruff": "PASS", "format": "PASS"})
types = json.loads((OUT / "typing-result.json").read_bytes())
assert types["exit"] == 0
assert types["input_sha256"] == {row["path"]: row["sha256"] for row in static_rows}

common = Path(git("rev-parse", "--git-common-dir").decode().strip())
if not common.is_absolute():
    common = (REPO / common).resolve()
objects = OUT / "private-objects"
objects.mkdir(exist_ok=True)
environment = dict(os.environ, GIT_INDEX_FILE=str(OUT / "candidate.index"), GIT_OBJECT_DIRECTORY=str(objects), GIT_ALTERNATE_OBJECT_DIRECTORIES=str(common / "objects"))
git("read-tree", BASE, env=environment)
for path in sorted(DEPENDENCY.rglob("*")):
    if path.is_file():
        name = path.relative_to(DEPENDENCY).as_posix()
        data = path.read_bytes()
        mode = base_nodes.get(name, ("100644", ""))[0]
        blob = git("hash-object", "-w", "--stdin", env=environment, data=data).decode().strip()
        git("update-index", "--add", "--cacheinfo", mode + "," + blob + "," + name, env=environment)
input_tree = git("write-tree", env=environment).decode().strip()
paths = []
for name, data in sorted(combined.items()):
    listed = base_nodes.get(name)
    if listed:
        mode, old_blob = listed
        old_data = base_data[name]
    else:
        mode, old_blob, old_data = "100644", "0" * 40, b""
    new_blob = git("hash-object", "-w", "--stdin", env=environment, data=data).decode().strip()
    git("update-index", "--add", "--cacheinfo", mode + "," + new_blob + "," + name, env=environment)
    paths.append({"path": name, "mode": mode, "new_file": not bool(listed), "base_blob": old_blob, "target_blob": new_blob, "base_sha256": digest(old_data), "target_sha256": digest(data), "bytes": len(data)})
patch = git("diff", "--cached", "--full-index", "--binary", BASE, "--", env=environment)
join_patch = git("diff", "--cached", "--full-index", "--binary", input_tree, "--", env=environment)
(OUT / "ACTIVATION_TLS_PIPELINE_JOIN.full-index.patch").write_bytes(join_patch)
write_json("JOIN_BASE.json", {"base_head": BASE, "private_tree_of_exact_frozen35_plus_exact_TLS4": input_tree, "join_patch_sha256": digest(join_patch), "inputs": json.loads((OUT / "dependency-proof.json").read_bytes()), "meaning": "Static input tree only; no commit/release/activation approval"})
inverse = git("diff", "--cached", "--full-index", "--binary", "-R", BASE, "--", env=environment)
(OUT / "ACTIVATION_PIPELINE_COMBINED.full-index.patch").write_bytes(patch)
(OUT / "ACTIVATION_PIPELINE_COMBINED.inverse.patch").write_bytes(inverse)
git("diff", "--cached", "--check", BASE, "--", env=environment)
checking = dict(environment, GIT_INDEX_FILE=str(OUT / "apply-check.index"))
git("read-tree", BASE, env=checking)
git("apply", "--cached", "--check", "--binary", "-", env=checking, data=patch)
git("apply", "--cached", "--binary", "-", env=checking, data=patch)
for row in paths:
    assert git("rev-parse", ":" + row["path"], env=checking).decode().strip() == row["target_blob"]
git("apply", "--cached", "--check", "--binary", "-", env=checking, data=inverse)
git("apply", "--cached", "--binary", "-", env=checking, data=inverse)
assert not git("diff", "--cached", "--name-only", BASE, "--", env=checking)
# The independent gate adapter must apply on top of this source, and reverse cleanly.
git("apply", "--cached", "--binary", "-", env=checking, data=patch)
git("apply", "--cached", "--check", "--binary", "-", env=checking, data=adapter_raw)
joining = dict(environment, GIT_INDEX_FILE=str(OUT / "join-check.index"))
git("read-tree", input_tree, env=joining)
git("apply", "--cached", "--check", "--binary", "-", env=joining, data=join_patch)
git("apply", "--cached", "--binary", "-", env=joining, data=join_patch)
for row in paths:
    assert git("rev-parse", ":" + row["path"], env=joining).decode().strip() == row["target_blob"]

write_json("FINAL_STATIC_PROOF.json", {"base": BASE, "scope": "AST_RUFF_FORMAT_STRICT_MYPY_ONLY_NO_PRODUCT_IMPORTS_TESTS_OR_RUNTIME", "rows": static_rows, "mypy": {"result": types["stdout"].strip(), "evidence_sha256": digest((OUT / "typing-result.json").read_bytes())}, "manifest_closure": "PASS", "manifest_hashes": "PASS", "frozen_kinds_and_bindings": "UNCHANGED", "private_index_apply": "PASS", "exact_blob_comparison": "PASS", "inverse_restores_base": "PASS", "gate_adapter_applies": "PASS", "normal_git_index_modified": False})
write_json("source-package.json", {"format": "p7.original-safebox-activation-source.v1", "base": BASE, "status": "STATIC_ONLY_RUNTIME_UNRUN", "paths": paths, "patch": "ACTIVATION_PIPELINE_COMBINED.full-index.patch", "patch_sha256": digest(patch), "inverse_sha256": digest(inverse), "gate_adapter_sha256": digest(adapter_raw), "dependency_proof_sha256": digest((OUT / "dependency-proof.json").read_bytes()), "production_timing": "UNQUALIFIED_CONSTANTS_NONE", "external_inputs": {"TLS": "UNKNOWN_UNQUALIFIED", "production_address": "UNKNOWN_UNQUALIFIED", "root_only_bind_844": "UNKNOWN_UNQUALIFIED", "resource_floor": "UNMEASURED", "Claude_pin_and_actual_vendor_release_admission": "ORIGINAL_P6_OWNER_SEPARATE"}, "runtime": "ALL_UNRUN", "source_checkout_or_normal_index_modified": False})

archive = OUT / "ACTIVATION_PIPELINE_STATIC.zip"
members = {"candidate/" + name: data for name, data in combined.items()}
for name in ("source-package.json", "FINAL_STATIC_PROOF.json", "QUALIFICATION.md", "dependency-proof.json", "manifest-delta.json", "typing-result.json", "ACTIVATION_PIPELINE_COMBINED.full-index.patch", "ACTIVATION_PIPELINE_COMBINED.inverse.patch", "LINUX_GATE_IMPORT_ADAPTER.full-index.patch", "JOIN_BASE.json", "ACTIVATION_TLS_PIPELINE_JOIN.full-index.patch", "TLS_NATIVE_JOIN.json", "tls-dependency-proof.json"):
    members[name] = (OUT / name).read_bytes()
with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as opened:
    for name, data in sorted(members.items()):
        opened.writestr(name, data)
with zipfile.ZipFile(archive) as opened:
    assert opened.testzip() is None
    assert set(opened.namelist()) == set(members)
    for name, data in members.items():
        assert opened.read(name) == data

write_json("FINAL_PACKAGE.json", {"format": "p7.original-safebox-activation-final.v1", "base": BASE, "status": "CACHE_STATIC_ONLY_NO_RUNTIME_ACCEPTANCE", "source_files": len(paths), "python_static_files": len(static_rows), "source_package_sha256": digest((OUT / "source-package.json").read_bytes()), "static_proof_sha256": digest((OUT / "FINAL_STATIC_PROOF.json").read_bytes()), "patch_sha256": digest(patch), "inverse_sha256": digest(inverse), "archive": archive.name, "archive_sha256": digest(archive.read_bytes()), "archive_bytes": archive.stat().st_size, "archive_members": len(members), "archive_crc_and_exact_bytes": "PASS", "gate_adapter_sha256": digest(adapter_raw), "runtime": "ALL_UNRUN", "whole_phase": "OPEN", "owned_temporary_cleanup": "NOT_ATTEMPTED_RETAINED_AFTER_PRIOR_POLICY_REFUSAL", "earlier_cleanup_refusal_sha256": "e7ec14b812f2c8efd137d2e842210b4744d065f6172782b6fb2402a9d1504dac"})
print((OUT / "FINAL_PACKAGE.json").read_text())
