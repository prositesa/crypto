"""Prepare inactive OI release metadata; the official engine performs deployment."""
import argparse
import ast
import copy
import hashlib
import json
from pathlib import Path
import re
import subprocess

CANON = Path("C:/Users/NSDAA/CRYPTO")
AREA = CANON / ".cache/integration/oi-recovery-20261125"
OLD_AREA = CANON / ".cache/integration/okx-margin-reload-20261125"
NEW_FILES = ["deploy/router/tape_recorder.py", "deploy/router/restart_tape_recorder.py"]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(name, value):
    body = value if isinstance(value, bytes) else (json.dumps(value, indent=2) + "\n").encode()
    path = AREA / name
    if path.exists():
        assert path.read_bytes() == body, "existing prepared evidence differs: " + name
    else:
        with path.open("xb") as stream:
            stream.write(body)


def git(root, *args):
    return subprocess.run(["git", "-C", str(root), *args], check=True,
                          capture_output=True, text=True, timeout=30).stdout.strip()


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--source", type=Path, required=True)
parser.add_argument("--head", required=True)
parser.add_argument("--prefix", required=True)
parser.add_argument("--review", type=Path, required=True)
args = parser.parse_args()
assert re.fullmatch("[0-9a-f]{40}", args.head)
assert re.fullmatch("[A-Z0-9-]+-", args.prefix)
assert git(args.source, "rev-parse", "HEAD") == args.head
assert not git(args.source, "status", "--porcelain", "--untracked-files=no")
old = json.loads((OLD_AREA / "qualified-release.json").read_bytes())
payload = [item["path"] for item in old["files"]] + NEW_FILES
assert len(payload) == len(set(payload)) == 11
guard_path = CANON / ".cache/sync-router/public_release_receipts.py"
guard_body = guard_path.read_bytes()
guard = guard_body.decode()
tree = ast.parse(guard)
old_payload = next(ast.literal_eval(node.value) for node in tree.body
                   if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name)
                   and target.id == "PAYLOAD" for target in node.targets))
assert old_payload == set(payload) - set(NEW_FILES)
old_config = "'.cache/integration/okx-margin-reload-20261125/qualified-release.json'"
new_config = "'.cache/integration/oi-recovery-20261125/qualified-release.json'"
assert guard.count(old_config) == 1
candidate = guard.replace(old_config, new_config, 1)
assignment = next(node for node in ast.parse(candidate).body if isinstance(node, ast.Assign)
                  and any(isinstance(target, ast.Name) and target.id == "PAYLOAD"
                          for target in node.targets))
lines = candidate.splitlines(keepends=True)
lines[assignment.lineno - 1:assignment.end_lineno] = [
    "PAYLOAD = {" + ", ".join(repr(name) for name in sorted(payload)) + "}\n"]
candidate = "".join(lines)
assert [ast.dump(node) for node in tree.body if isinstance(node, ast.FunctionDef)] == [
    ast.dump(node) for node in ast.parse(candidate).body if isinstance(node, ast.FunctionDef)]

manifest_path = CANON / ".cache/sync-router/manifest.json"
manifest_body = manifest_path.read_bytes()
original = json.loads(manifest_body)
manifest = copy.deepcopy(original)
entries = manifest["entries"]
by_name = {entry["name"]: entry for entry in entries}
assert len(by_name) == len(entries) == 20 and original["auto_deploy"] is False
test = copy.deepcopy(by_name["public_liquidation_recorder"]["test"])
assert test == {"argv": ["{python}", "-I", "public_release_receipts.py"], "cwd": "cache/sync-router"}
helper = {"name": "restart_tape_recorder", "src": "repo/" + NEW_FILES[1],
          "dst": "/data/recorder/restart_tape_recorder.py", "mode": "0644", "test": test,
          "after": ["/data/recorder/venv/bin/python", "-I",
                    "/data/recorder/restart_tape_recorder.py", "--help"], "restart": None}
tape = by_name["tape_recorder"]
assert tape["src"] == "cache/recorder/tape_recorder.py"
tape["src"] = "repo/" + NEW_FILES[0]
tape["test"] = copy.deepcopy(test)
tape["after"] = ["/data/recorder/venv/bin/python", "-I", tape["dst"], "--help"]
tape["restart"] = ["/data/recorder/venv/bin/python", "-I", helper["dst"],
                   "FRESH_TAPE_PID_REQUIRED"]
entries.insert(entries.index(tape), helper)
assert all(entry == by_name[entry["name"]] for entry in entries
           if entry["name"] != "restart_tape_recorder")
for before in original["entries"]:
    if before["name"] != "tape_recorder":
        assert by_name[before["name"]] == before
assert len(entries) == 21 and manifest["auto_deploy"] is False
review_path = args.review.resolve()
assert review_path.is_relative_to(AREA.resolve())
review = json.loads(review_path.read_bytes())
assert review["head"] == args.head and review["status"] == "CLOSED0_SOURCE_REVIEW_ONLY"
assert review["findings"] == []
files = []
for relative in payload:
    source_root = CANON if relative.startswith(".cache/") else args.source
    files.append({"path": relative, "sha256": sha(source_root / relative)})
old_hashes = {item["path"]: item["sha256"] for item in old["files"]}
assert all(item["sha256"] == old_hashes[item["path"]]
           for item in files if item["path"] in old_hashes), "previously qualified public payload changed"
config = {"format": 1, "status": "PREPARED_ONLY_NOT_DEPLOYABLE_UNTIL_ALL4_GREEN_AND_MERGED",
          "qualified_head": args.head, "merged_commit": None,
          "qualifications": [f".cache/integration/qualifications/{args.prefix}{target}-{leg}/result.json"
                             for target in ("X86", "NATIVE") for leg in ("A", "B")],
          "review": {"path": review_path.relative_to(CANON).as_posix(), "sha256": sha(review_path)},
          "files": files}
assert sha(guard_path) == hashlib.sha256(guard_body).hexdigest()
assert sha(manifest_path) == hashlib.sha256(manifest_body).hexdigest()
write("public_release_receipts.candidate.py", candidate.encode())
write("manifest.candidate.json", manifest)
write("qualified-release.pending.json", config)
proof = {"head": args.head, "original_guard_sha256": hashlib.sha256(guard_body).hexdigest(),
         "original_manifest_sha256": hashlib.sha256(manifest_body).hexdigest(),
         "candidate_guard_sha256": sha(AREA / "public_release_receipts.candidate.py"),
         "candidate_manifest_sha256": sha(AREA / "manifest.candidate.json"),
         "pending_release_sha256": sha(AREA / "qualified-release.pending.json"),
         "selected_deploy_order": ["restart_tape_recorder", "tape_recorder"],
         "unchanged_existing_entries": 19, "production_changed": False}
write("metadata-candidate-proof.json", proof)
print(json.dumps(proof))
