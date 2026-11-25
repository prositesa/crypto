"""Ordinary returned-R8 join, retaining exact source and both documentation streams."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile

C = Path("C:/Users/NSDAA/CRYPTO")
R = C / ".claude/worktrees/p6-phase-join-01a20b61"
P = C / ".cache/p7-claude-provider/continuation-20261124"
BASE = "6f05ccb8b612b98b40109adeb04947950340b7d7"
INCOMING = "250a170b7a0cc6070fc25602a61ce3d07f78de47"
DOCS = {"docs/HANDOFF.md", "docs/spec/lessons.md", "docs/spec/mistakes-ledger.md"}

def git(*args):
    return subprocess.check_output(["git", "-C", str(R), *args])

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def pinned(name, digest):
    raw = (P / name).read_bytes()
    if sha(raw) != digest:
        raise RuntimeError("Changed delivery input: " + name)
    return json.loads(raw)

def tree(rev):
    answer = {}
    for row in git("ls-tree", "-r", "-z", rev).split(b"\0"):
        if row:
            obj, name = row.split(b"\t", 1)
            answer[name.decode()] = obj
    return answer

def both(raw):
    lines = raw.splitlines(keepends=True)
    result, i = [], 0
    while i < len(lines):
        if not lines[i].startswith(b"<<<<<<< "):
            result.append(lines[i]); i += 1; continue
        i += 1
        ours, theirs = [], []
        while i < len(lines) and not lines[i].startswith(b"======="):
            ours.append(lines[i]); i += 1
        if i == len(lines):
            raise RuntimeError("Incomplete documentation stage")
        i += 1
        while i < len(lines) and not lines[i].startswith(b">>>>>>> "):
            theirs.append(lines[i]); i += 1
        if i == len(lines):
            raise RuntimeError("Incomplete documentation stage")
        i += 1
        result.extend(ours); result.extend(theirs)
    out = b"".join(result)
    if any(x.startswith((b"<<<<<<< ", b"=======", b">>>>>>> ")) for x in out.splitlines()):
        raise RuntimeError("Unresolved documentation marker")
    return out

parser = argparse.ArgumentParser()
parser.add_argument("--prior", required=True)
parser.add_argument("--execute-returned", action="store_true")
a = parser.parse_args()
if git("rev-parse", "HEAD").decode().strip() != a.prior or git("status", "--porcelain"):
    raise RuntimeError("Preserve changed carrier")
delivery = pinned("b6-r8-actual-adoption-01a20b62/SOURCE_DELIVERY.json", "335de0caaac1bb6ada5b9fa8b11b77d76de52231dceeff8f4d7fe995ea3ecf43")
index = pinned("b6-r8-actual-adoption-01a20b62/CODE_INDEX.json", "b7701dd401de71490d5573cc864ffb73409202ef412e61f1314e1e2cc07f1f44")
old = pinned("b6-union-actual-adoption-01a20b62/CODE_INDEX.json", "ce9329b9c6dcd8e964331e6a5b7065d6644f2b7d89a0fa9a4e80c30f941cde11")
ttl = pinned("b6-signin-credential-audit-r5/ttl-proposal/MANIFEST.json", "b5f10085ad8e81d5502a201e72d41294445f1053e03c3fecb7c0a511c0966eff")
r8 = pinned("b6-process-controls-r8-current31/MANIFEST.json", "d0fb1b8d6c89e31da77af4426c5734e07e8a26f8d3d58510f8e76dfaec20732d")
expected = {x["path"] for x in old["files"] if x["kind"] == "SOURCE"}
expected |= {x["path"] for x in ttl["source_paths"]}
expected |= {x["path"] for x in r8["source_paths"]}
pins = {x["path"]: x["sha256"] for x in index["files"] if x["kind"] == "SOURCE"}
if len(pins) != 32 or set(pins) != expected or delivery["head"] != INCOMING or delivery["P7_active_writer"]:
    raise RuntimeError("Unexpected returned-source set or ownership")
if git("merge-base", a.prior, INCOMING).decode().strip() != BASE:
    raise RuntimeError("Unexpected ancestry")
before, incoming = tree(a.prior), tree(INCOMING)
outside = (set(before) | set(incoming)) - expected - DOCS
if any(before.get(p) != incoming.get(p) for p in outside):
    raise RuntimeError("Changed outside-source input; preserve without merging")
for name, digest in pins.items():
    if sha(git("show", INCOMING + ":" + name)) != digest:
        raise RuntimeError("Actual source/index mismatch: " + name)
plan = {"prior": a.prior, "incoming": INCOMING, "base": BASE, "source32_pins": pins,
        "outside_paths_held": len(outside), "P2_PRIMARY": "OPEN_REPAIR_PREPARED_SEPARATELY",
        "source_review_runtime_native_phase_deploy": "OPEN"}
if not a.execute_returned:
    print(json.dumps({"status": "RETURNED32_INPUTS_VERIFIED", **plan})); raise SystemExit(0)
out = C / ".cache/integration/p6-phase-join-01a20b61/returned32-join-v1"
out.mkdir(parents=True, exist_ok=False)
(out / "PRE-MERGE.json").write_text(json.dumps(plan, indent=2, sort_keys=True) + "\n")
run = subprocess.run(["git", "-C", str(R), "-c", "merge.conflictStyle=merge", "merge", "--no-commit", "--no-ff", INCOMING], capture_output=True)
(out / "merge.stdout").write_bytes(run.stdout); (out / "merge.stderr").write_bytes(run.stderr)
if run.returncode not in (0, 1) or git("rev-parse", "MERGE_HEAD").decode().strip() != INCOMING:
    raise RuntimeError("Preserve refused merge")
conflicts = git("diff", "--name-only", "--diff-filter=U").decode().splitlines()
if not set(conflicts) <= DOCS:
    raise RuntimeError("Preserve unexpected source conflicts")
with zipfile.ZipFile(out / "RAW-DOC-STAGES.zip", "x", compression=zipfile.ZIP_DEFLATED) as z:
    for name in conflicts:
        for stage in (1, 2, 3):
            z.writestr(name + ".stage" + str(stage), git("show", ":" + str(stage) + ":" + name))
        raw = (R / name).read_bytes(); z.writestr(name + ".working", raw)
        (R / name).write_bytes(both(raw)); git("add", "--", name)
if git("ls-files", "-u"):
    raise RuntimeError("Preserve unresolved stages")
joined = tree(git("write-tree").decode().strip())
if any(joined.get(p) != before.get(p) for p in outside):
    raise RuntimeError("Outside-source change after merge")
for name, digest in pins.items():
    raw = git("show", ":" + name)
    if sha(raw) != digest or (R / name).read_bytes() != raw:
        raise RuntimeError("Joined source mismatch: " + name)
proof = {"status": "EXACT32_ORDINARY_JOIN_STAGED", **plan, "doc_conflicts": conflicts}
raw = (json.dumps(proof, indent=2, sort_keys=True) + "\n").encode()
(out / "SOURCE-GUARD.json").write_bytes(raw)
row = ("- **P6-RETURNED32-ORDINARY-JOIN-20261125:** Actual250a170b ordinarily joined onto " + a.prior
       + "; all32 source pins exact and every outside32/docs3 object held; sourceguard " + sha(raw)
       + ". Both documentation streams/raw stages retained. Existing Source31 review31bd remains bounded; actualRSS/R8/P2 repair and current Runtime extension need SAME final review. P2_PRIMARY remains OPEN with Root CACHE repair prepared, no Source0/runtime/native/phase grant. Source6 returned; Root now owns actual repair.\n\n")
hf = R / "docs/HANDOFF.md"; hf.write_bytes(row.encode() + hf.read_bytes()); git("add", "--", "docs/HANDOFF.md")
git("diff", "--cached", "--check")
print(json.dumps({"status": proof["status"], "source_guard_sha256": sha(raw), "staged": git("diff", "--cached", "--name-only").decode().splitlines()}))
