"""Ordinary merge of an explicitly returned repair with exact bounded source pins."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile

C = Path("C:/Users/NSDAA/CRYPTO")
R = C / ".claude/worktrees/p6-phase-join-01a20b61"
DOCS = {"docs/HANDOFF.md", "docs/spec/lessons.md", "docs/spec/mistakes-ledger.md"}


def git(*arguments):
    return subprocess.check_output(["git", "-C", str(R), *arguments])


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


parser = argparse.ArgumentParser()
parser.add_argument("--plan", type=Path, required=True)
parser.add_argument("--plan-sha256", required=True)
args = parser.parse_args()
raw_plan = args.plan.read_bytes()
assert digest(raw_plan) == args.plan_sha256
plan = json.loads(raw_plan)
prior, incoming, pins = plan["prior"], plan["incoming"], plan["source_pins"]
assert len(prior) == len(incoming) == 40 and pins
assert plan["custody_returned"] is True and plan["same_source_review_closed"] is True
assert git("rev-parse", "HEAD").decode().strip() == prior
assert not git("status", "--porcelain")
assert git("merge-base", "--is-ancestor", plan["base"], incoming) == b""
incoming_changed = set(git("diff", "--name-only", plan["base"], incoming).decode().splitlines())
assert incoming_changed <= set(pins) | DOCS
for name, pin in pins.items():
    assert name.startswith(("src/", "scripts/", "tests/", "deploy/"))
    if pin is None:
        assert not git("ls-tree", "--name-only", incoming, "--", name)
    else:
        assert digest(git("show", incoming + ":" + name)) == pin
area = C / ".cache/integration/p6-phase-join-01a20b61" / plan["evidence_directory"]
assert not area.exists()
area.mkdir()
(area / "PLAN.json").write_bytes(raw_plan)
merged = subprocess.run(["git", "-C", str(R), "merge", "--no-commit", "--no-ff", incoming], capture_output=True)
(area / "merge.stdout").write_bytes(merged.stdout)
(area / "merge.stderr").write_bytes(merged.stderr)
assert merged.returncode in (0, 1)
assert git("rev-parse", "HEAD").decode().strip() == prior
assert git("rev-parse", "MERGE_HEAD").decode().strip() == incoming
conflicts = git("diff", "--name-only", "--diff-filter=U").decode().splitlines()
assert set(conflicts) <= DOCS
with zipfile.ZipFile(area / "CONFLICT-STAGES.zip", "x", compression=zipfile.ZIP_DEFLATED) as bundle:
    for name in conflicts:
        for stage in (1, 2, 3):
            bundle.writestr(name + ".stage" + str(stage), git("show", f":{stage}:" + name))
        raw = (R / name).read_bytes()
        bundle.writestr(name + ".working", raw)
        lines = raw.decode("utf-8").splitlines(keepends=True)
        resolved, index = [], 0
        while index < len(lines):
            if lines[index].startswith("<<<<<<< "):
                ours, theirs = [], []
                index += 1
                while index < len(lines) and not lines[index].startswith("======="):
                    ours.append(lines[index])
                    index += 1
                assert index < len(lines)
                index += 1
                while index < len(lines) and not lines[index].startswith(">>>>>>> "):
                    theirs.append(lines[index])
                    index += 1
                assert index < len(lines)
                index += 1
                resolved.extend(ours)
                resolved.extend(theirs)
            else:
                resolved.append(lines[index])
                index += 1
        new = "".join(resolved)
        assert not any(line.startswith(("<<<<<<< ", "=======", ">>>>>>> ")) for line in new.splitlines())
        (R / name).write_bytes(new.encode("utf-8"))
        git("add", "--", name)
assert not git("diff", "--name-only", "--diff-filter=U")
changed = set(git("diff", "--cached", "--name-only", prior).decode().splitlines())
assert changed <= set(pins) | DOCS
for name, pin in pins.items():
    if pin is None:
        assert not (R / name).exists() and not git("ls-files", "--stage", "--", name)
    else:
        assert digest((R / name).read_bytes()) == pin
        assert (R / name).read_bytes() == git("show", ":" + name) == git("show", incoming + ":" + name)
proof = {
    "status": "BOUNDED_RETURNED_REPAIR_ORDINARY_MERGE_PREPARED",
    "prior": prior, "incoming": incoming, "source_pins": pins,
    "all_other_product_test_bytes_held": True, "conflict_stages_preserved": conflicts,
    "plan_sha256": args.plan_sha256, "evidence": plan["evidence"],
    "runtime_native_phase_release_deploy": "OPEN; no acceptance inferred from this join",
}
proof_raw = (json.dumps(proof, indent=2, sort_keys=True) + "\n").encode()
(area / "SOURCE-GUARD.json").write_bytes(proof_raw)
handoff = R / "docs/HANDOFF.md"
row = f"- **P6-MEASURED-{plan['kind'].upper()}-RETURNED-JOIN-20261124:** Ordinaryjoin {incoming} onto {prior}; exact{len(pins)} returned code paths pinned, ALLother product/test bytes held; proof{digest(proof_raw)} under {plan['evidence_directory']}. Both documentation histories and all3conflictstages preserved. {plan['evidence']} Runtime/native/whole11+17/finaltrain/release/deploy remain OPEN; no knownRED samehead replay.\n\n"
handoff.write_bytes(row.encode() + handoff.read_bytes())
git("add", "--", "docs/HANDOFF.md")
git("diff", "--cached", "--check")
print(json.dumps({"incoming": incoming, "source_guard_sha256": digest(proof_raw),
                  "staged": git("diff", "--cached", "--name-only").decode().splitlines()}))
