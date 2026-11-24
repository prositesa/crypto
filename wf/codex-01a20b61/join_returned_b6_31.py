"""Ordinary join of the exact returned B6/TTL source cohort; preserve both doc histories."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile


CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-phase-join-01a20b61"
PACKET = CANON / ".cache/p7-claude-provider/continuation-20261124"
DOCS = {"docs/HANDOFF.md", "docs/spec/lessons.md", "docs/spec/mistakes-ledger.md"}
SOURCE29 = "5f0516f2bd49c1e775f061e79847f0d28a5b5899"
BASE = "10c663588a10c8424535e22e306e227dd985e49e"


def git(*arguments: str) -> bytes:
    return subprocess.check_output(["git", "-C", str(REPO), *arguments])


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def pinned_json(relative: str, digest: str) -> dict:
    raw = (PACKET / relative).read_bytes()
    if sha(raw) != digest:
        raise RuntimeError("Changed immutable source input: " + relative)
    return json.loads(raw)


def tree(revision: str) -> dict[str, bytes]:
    result = {}
    for record in git("ls-tree", "-r", "-z", revision).split(b"\0"):
        if record:
            value, path = record.split(b"\t", 1)
            result[path.decode("utf-8")] = value
    return result


def resolve_both(raw: bytes) -> bytes:
    lines = raw.splitlines(keepends=True)
    result = []
    index = 0
    while index < len(lines):
        if not lines[index].startswith(b"<<<<<<< "):
            result.append(lines[index])
            index += 1
            continue
        index += 1
        ours = []
        while index < len(lines) and not lines[index].startswith(b"======="):
            ours.append(lines[index])
            index += 1
        if index == len(lines):
            raise RuntimeError("Incomplete documentation conflict")
        index += 1
        theirs = []
        while index < len(lines) and not lines[index].startswith(b">>>>>>> "):
            theirs.append(lines[index])
            index += 1
        if index == len(lines):
            raise RuntimeError("Incomplete documentation conflict")
        index += 1
        result.extend(ours)
        result.extend(theirs)
    joined = b"".join(result)
    if any(line.startswith((b"<<<<<<< ", b"=======", b">>>>>>> ")) for line in joined.splitlines()):
        raise RuntimeError("Unresolved documentation markers")
    return joined


parser = argparse.ArgumentParser()
parser.add_argument("--prior", required=True)
parser.add_argument("--incoming", required=True)
parser.add_argument("--execute-returned", action="store_true")
args = parser.parse_args()
if git("rev-parse", "HEAD").decode().strip() != args.prior or git("status", "--porcelain"):
    raise RuntimeError("Preserve changed carrier")
index = pinned_json(
    "b6-union-actual-adoption-01a20b62/CODE_INDEX.json",
    "ce9329b9c6dcd8e964331e6a5b7065d6644f2b7d89a0fa9a4e80c30f941cde11",
)
ttl = pinned_json(
    "b6-signin-credential-audit-r5/ttl-proposal/MANIFEST.json",
    "b5f10085ad8e81d5502a201e72d41294445f1053e03c3fecb7c0a511c0966eff",
)
pins = {row["path"]: row["sha256"] for row in index["files"] if row["kind"] == "SOURCE"}
if len(pins) != 29:
    raise RuntimeError("Expected exact source29 input")
pins.update({row["path"]: row["after_sha256"] for row in ttl["source_paths"]})
if len(pins) != 31:
    raise RuntimeError("Expected exact combined31 input")
git("merge-base", "--is-ancestor", SOURCE29, args.incoming)
if git("merge-base", args.prior, args.incoming).decode().strip() != BASE:
    raise RuntimeError("Unexpected source ancestry")
prior_tree = tree(args.prior)
incoming_tree = tree(args.incoming)
outside = (set(prior_tree) | set(incoming_tree)) - set(pins) - DOCS
if any(prior_tree.get(path) != incoming_tree.get(path) for path in outside):
    raise RuntimeError("Incoming source changed outside returned31/docs3")
for path, digest in pins.items():
    if sha(git("show", args.incoming + ":" + path)) != digest:
        raise RuntimeError("Actual returned source differs from declared candidate: " + path)
plan = {
    "status": "EXACT_RETURNED31_READ_ONLY_PREPARATION",
    "prior": args.prior,
    "incoming": args.incoming,
    "source31_pins": pins,
    "all_outside31_docs3_objects_held": True,
    "outside_paths": len(outside),
    "runtime_phase_native_release_deploy": "OPEN",
}
if not args.execute_returned:
    print(json.dumps(plan, sort_keys=True))
    raise SystemExit(0)
area = CANON / ".cache/integration/p6-completion-driver-01a20b61/returned31-join-v1"
area.mkdir(parents=True, exist_ok=False)
(area / "PRE-MERGE-INPUTS.json").write_text(json.dumps(plan, indent=2, sort_keys=True) + "\n", encoding="utf-8")
run = subprocess.run(
    ["git", "-C", str(REPO), "-c", "merge.conflictStyle=merge", "merge", "--no-commit", "--no-ff", args.incoming],
    capture_output=True,
)
(area / "merge.stdout").write_bytes(run.stdout)
(area / "merge.stderr").write_bytes(run.stderr)
if run.returncode not in (0, 1) or git("rev-parse", "MERGE_HEAD").decode().strip() != args.incoming:
    raise RuntimeError("Preserve refused merge and every owned stage")
conflicts = git("diff", "--name-only", "--diff-filter=U").decode().splitlines()
if not set(conflicts) <= DOCS:
    raise RuntimeError("Preserve unexpected source conflicts")
with zipfile.ZipFile(area / "RAW-DOC-CONFLICTS.zip", "x", compression=zipfile.ZIP_DEFLATED) as archive:
    for path in conflicts:
        for stage in (1, 2, 3):
            archive.writestr(path + ".stage" + str(stage), git("show", ":" + str(stage) + ":" + path))
        raw = (REPO / path).read_bytes()
        archive.writestr(path + ".working", raw)
        (REPO / path).write_bytes(resolve_both(raw))
        git("add", "--", path)
if git("ls-files", "-u"):
    raise RuntimeError("Preserve unresolved merge")
staged_tree = tree(git("write-tree").decode().strip())
if any(staged_tree.get(path) != prior_tree.get(path) for path in outside):
    raise RuntimeError("Unexpected outside source change")
for path, digest in pins.items():
    raw = git("show", ":" + path)
    if sha(raw) != digest or (REPO / path).read_bytes() != raw:
        raise RuntimeError("Actual joined source/index mismatch: " + path)
proof = {**plan, "status": "EXACT_RETURNED31_ORDINARY_JOIN_SOURCE_PROVEN", "documentation_conflicts": conflicts}
raw = (json.dumps(proof, indent=2, sort_keys=True) + "\n").encode()
(area / "SOURCE-GUARD.json").write_bytes(raw)
handoff = REPO / "docs/HANDOFF.md"
row = (
    "- **P6-RETURNED31-EXACT-ORDINARY-JOIN-20261125:** Ordinary merge " + args.incoming + " onto " + args.prior
    + "; all31 returned B6/closed-TTL source pins exact, every outside31/docs3 source object held, source guard " + sha(raw)
    + ". Raw documentation conflicts/stages archived and both complete histories retained. SAME actual integrated31/context review remains required; "
    "source29 ordinary Linux243/c048 and status18/b05d stay bounded to their actual inputs. Default180/productTTL900000/idle600000/real OS/Task/IMAGE guards held. "
    "No whole qualifying B/A or native on protectedRED2; protected11/PAPER/recovery/default/all11+17/finaltrain/release/deploy remain OPEN.\n\n"
)
handoff.write_bytes(row.encode() + handoff.read_bytes())
git("add", "--", "docs/HANDOFF.md")
git("diff", "--cached", "--check")
print(json.dumps({"status": proof["status"], "source_guard_sha256": sha(raw), "staged_paths": git("diff", "--cached", "--name-only").decode().splitlines()}))
