"""Prepare inactive funding release metadata for the unchanged official dispatcher."""
import argparse
import ast
import copy
import hashlib
import json
from pathlib import Path
import subprocess

CANON = Path("C:/Users/NSDAA/CRYPTO")
AREA = CANON / ".cache/integration/okx-funding-batch-20261125"
PREVIOUS = CANON / ".cache/integration/oi-recovery-20261125/qualified-release.json"
NEW_FILE = "deploy/router/venues.py"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(root, *args):
    return subprocess.run(["git", "-C", str(root), *args], check=True,
                          capture_output=True, text=True, timeout=30).stdout.strip()


def write(name, value):
    body = value if isinstance(value, bytes) else (json.dumps(value, indent=2) + "\n").encode()
    path = AREA / name
    with path.open("xb") as stream:
        stream.write(body)
    assert path.read_bytes() == body


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--source", type=Path, required=True)
parser.add_argument("--head", required=True)
parser.add_argument("--prefix", required=True)
parser.add_argument("--review", type=Path, required=True)
args = parser.parse_args()
assert git(args.source, "rev-parse", "HEAD") == args.head
assert not git(args.source, "status", "--porcelain", "--untracked-files=no")
assert len(args.head) == 40 and args.prefix.endswith("-")
previous_body = PREVIOUS.read_bytes()
previous = json.loads(previous_body)
assert previous["status"] == "ALL4_GREEN_SOURCE_REVIEW_CLOSED_AND_MERGED"
payload = [entry["path"] for entry in previous["files"]] + [NEW_FILE]
assert len(payload) == len(set(payload)) == 12
for entry in previous["files"]:
    assert sha(CANON / entry["path"]) == entry["sha256"]

guard_path = CANON / ".cache/sync-router/public_release_receipts.py"
manifest_path = CANON / ".cache/sync-router/manifest.json"
guard_body = guard_path.read_bytes()
guard = guard_body.decode()
tree = ast.parse(guard)
assignment = next(node for node in tree.body if isinstance(node, ast.Assign)
                  and any(isinstance(target, ast.Name) and target.id == "PAYLOAD"
                          for target in node.targets))
assert ast.literal_eval(assignment.value) == set(payload) - {NEW_FILE}
old_config = "'.cache/integration/oi-recovery-20261125/qualified-release.json'"
new_config = "'.cache/integration/okx-funding-batch-20261125/qualified-release.json'"
assert guard.count(old_config) == 1
candidate = guard.replace(old_config, new_config, 1)
lines = candidate.splitlines(keepends=True)
lines[assignment.lineno - 1:assignment.end_lineno] = [
    "PAYLOAD = {" + ", ".join(repr(name) for name in sorted(payload)) + "}\n"]
candidate = "".join(lines)
assert [ast.dump(node) for node in tree.body if isinstance(node, ast.FunctionDef)] == [
    ast.dump(node) for node in ast.parse(candidate).body if isinstance(node, ast.FunctionDef)]

manifest_body = manifest_path.read_bytes()
original = json.loads(manifest_body)
manifest = copy.deepcopy(original)
by_name = {entry["name"]: entry for entry in manifest["entries"]}
assert len(by_name) == len(manifest["entries"]) == 21 and original["auto_deploy"] is False
venue = by_name["venues"]
assert venue["src"] == "cache/venues/venues.py" and venue["dst"] == "/data/archive/venues.py"
assert venue["restart"] == ["sh", "/data/archive/restart-venues.sh"]
assert sha(CANON / ".cache/venues/venues.py") == "cb4dd7297ebaee15c5c2765fb2a86e68ee7a339a23b215262c225fd75d83527e"
venue["src"] = "repo/" + NEW_FILE
venue["test"] = copy.deepcopy(by_name["tape_recorder"]["test"])
assert venue["test"] == {"argv": ["{python}", "-I", "public_release_receipts.py"],
                         "cwd": "cache/sync-router"}
new_sha = sha(args.source / NEW_FILE)
# Read/hash/compile only: no import, product execution, provider request or bytecode file.
venue["after"] = ["/data/recorder/venv/bin/python", "-I", "-c",
                  "import hashlib,pathlib; p=pathlib.Path('/data/archive/venues.py'); "
                  "b=p.read_bytes(); assert hashlib.sha256(b).hexdigest()==" + repr(new_sha)
                  + "; compile(b,str(p),'exec')"]
for entry in original["entries"]:
    if entry["name"] != "venues":
        assert by_name[entry["name"]] == entry
review_path = args.review.resolve(strict=True)
assert review_path.is_relative_to(AREA.resolve())
review = json.loads(review_path.read_bytes())
assert review["head"] == args.head and review["status"] == "CLOSED0_SOURCE_REVIEW_ONLY"
assert review["findings"] == []
files = copy.deepcopy(previous["files"]) + [{"path": NEW_FILE, "sha256": new_sha}]
config = {"format": 1, "status": "PREPARED_ONLY_NOT_DEPLOYABLE_UNTIL_ALL4_GREEN_AND_MERGED",
          "qualified_head": args.head, "merged_commit": None,
          "qualifications": [f".cache/integration/qualifications/{args.prefix}{target}-{leg}/result.json"
                             for target in ("X86", "NATIVE") for leg in ("A", "B")],
          "review": {"path": review_path.relative_to(CANON).as_posix(), "sha256": sha(review_path)},
          "files": files}
assert sha(guard_path) == hashlib.sha256(guard_body).hexdigest()
assert sha(manifest_path) == hashlib.sha256(manifest_body).hexdigest()
assert PREVIOUS.read_bytes() == previous_body
write("public_release_receipts.candidate.py", candidate.encode())
write("manifest.candidate.json", manifest)
write("qualified-release.pending.json", config)
proof = {"head": args.head, "previous_release_sha256": hashlib.sha256(previous_body).hexdigest(),
         "original_guard_sha256": hashlib.sha256(guard_body).hexdigest(),
         "original_manifest_sha256": hashlib.sha256(manifest_body).hexdigest(),
         "candidate_guard_sha256": sha(AREA / "public_release_receipts.candidate.py"),
         "candidate_manifest_sha256": sha(AREA / "manifest.candidate.json"),
         "pending_release_sha256": sha(AREA / "qualified-release.pending.json"),
         "selected_deploy_order": ["venues"], "unchanged_existing_entries": 20,
         "restart": "unchanged original restart-venues.sh; real locks-free join, not pidfd physical join",
         "production_changed": False}
write("metadata-candidate-proof.json", proof)
print(json.dumps(proof))
