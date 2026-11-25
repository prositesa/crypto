"""Claim and ordinarily integrate only the returned P7 worker diagnostic source3."""

import argparse
import ast
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import zipfile

C = Path("C:/Users/NSDAA/CRYPTO")
R = C / ".claude/worktrees/p6-phase-join-01a20b61"
A = Path(__file__).parent
P = C / ".cache/p7-claude-provider/continuation-20261124/p7-b6-startup-diagnostic-proposal-20261125"
BASE = "73768959738008a3ae79e310128c6d67f3198fbf"
INCOMING = "5db8185d1d8c6878578c60db7db053f3e17c8235"
CODE = "f61aef160395fed4664d93942af875241104dca2"
BRANCH = "codex/p6-phase-join-01a20b61"
DOCS = {"docs/HANDOFF.md", "docs/spec/lessons.md", "docs/spec/mistakes-ledger.md"}
PINS = {
    "tests/unit/deploy/test_brain_spawn_helper.py": "3c29d843d83d5e1c83fd9e933c2c21f139e863c0f77c17ea811b8e5834d19a66",
    "scripts/linux_si9_root_control.py": "0c831813e80164bc5ba0a127c0c1d6ba6ec6011d3721660c366ce28a2149b566",
    "tests/unit/deploy/test_brain_b6_worker_failure_report.py": "ecaa678e4cef744f53542d74cb2ef4ff930d5cb5aa5ec3296fecdfb6cc277da7",
}

def git(*args):
    return subprocess.check_output(["git", "-C", str(R), *args])

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def tree(rev):
    answer = {}
    for row in git("ls-tree", "-r", "-z", rev).split(b"\0"):
        if row:
            obj, name = row.split(b"\t", 1)
            answer[name.decode()] = obj.decode()
    return answer

def save(name, value):
    raw = (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()
    (A / name).write_bytes(raw)
    return sha(raw)

def proven_inputs():
    before, after = tree(BASE), tree(INCOMING)
    outside = (set(before) | set(after)) - set(PINS) - DOCS
    assert all(before.get(name) == after.get(name) for name in outside)
    assert set(git("diff", "--name-only", CODE, INCOMING).decode().splitlines()) <= DOCS
    assert git("merge-base", BASE, INCOMING).decode().strip() == BASE
    assert all(sha(git("show", INCOMING + ":" + name)) == pin for name, pin in PINS.items())
    review_raw = (P / "independent-source-review.json").read_bytes()
    review = json.loads(review_raw)
    assert review["head"] == CODE and review["base"] == BASE and not review["findings"]
    assert review["reviewed_source_sha256"] == PINS
    association_raw = (P / "independent-return-association-5db8185d.json").read_bytes()
    assert sha(association_raw) == "739f2720277137e3ec4088c9eee81329a232eb137bf513ef186b406ba1c6f83f"
    return {"base": BASE, "incoming": INCOMING, "reviewed_code": CODE, "source3": PINS,
            "before_source3_objects_modes": {name: before.get(name) for name in PINS},
            "incoming_source3_objects_modes": {name: after.get(name) for name in PINS},
            "outside3docs3_paths_held": len(outside), "outside_objects_modes_equal": True,
            "same_review_sha256": sha(review_raw), "same_review_path": str(P / "independent-source-review.json"),
            "return_association_sha256": sha(association_raw), "new_ecaa_custody": "EXPLICIT_ROOT_P7_RELEASE_VIA_ROOT_TASK_AND_MAIN1206194", "no_replayed_runtime": True}

parser = argparse.ArgumentParser()
parser.add_argument("phase", choices=("claim", "merge"))
args = parser.parse_args()
if args.phase == "claim":
    assert git("rev-parse", "HEAD").decode().strip() == BASE and not git("status", "--porcelain")
    assert git("branch", "--show-current").decode().strip() == BRANCH
    plan = proven_inputs()
    digest = save("INPUT-PROOF.json", plan)
    row = f"- **P6 RETURNED B6 WORKER DIAGNOSTIC SOURCE3 CLAIM, 2026-11-25 / Codex01a20b61 / session01a20b61-2815-7c51-a5d5-1665b95fbec3 / p6_default_ca_failure_repair / win-naji:** Root grants exclusive integration custody on this current carrier from clean73768959738008a3ae79e310128c6d67f3198fbf for ONLY returned P7 fixture3c29d843, linux_si9_root_control.py B6 fixture SHA literal0c831813, and NEW test_brain_b6_worker_failure_report.py/ecaa678e now explicitly released by RootP7 (main1206194 plus direct Root task). Ordinary merge5db8185d/sourcef61 follows exact input-proof{digest}; all outside3/docs3 Git objects/modes equal, source3 exact existing SAME review6485 and return association739f2720, no new review or replay. Claim commit/push plus ONE terminal normal sync attempt precedes source merge; preserve LOCK_HELD and continue without another owner's ACK. Preserve every raw doc conflict stage and both histories via original both(raw). Original full bounded preGate vs737 follows clean source; known HYG architecture/full qualifying B/native remain unrun. Reuse original P7 actual Linux2/ae4 and selected B12/A4 at their stated inputs only; no source17/Kernel/Journal/financial/tool/runtime/native/source331-v7 cache edits. Main coordination stays Root-owned. Explicit clean carrier RETURN3 after results. Evidence .cache/integration/p6-b6-startup-diagnostic-adoption-01a20b61/v1.\n\n"
    hf = R / "docs/HANDOFF.md"
    hf.write_bytes(row.encode() + hf.read_bytes())
    subprocess.run([sys.executable, "-I", str(C / "_wf/codex-01a20b61/checked_commit.py"), "--repo", str(R), "--expected-head", BASE, "--message", "docs: claim returned bounded B6 worker diagnostic integration", "--push", "HEAD:" + BRANCH, "docs/HANDOFF.md"], check=True, capture_output=True)
    head = git("rev-parse", "HEAD").decode().strip()
    save("CLAIM.json", {"head": head, "base": BASE, "branch": BRANCH, "clean": not bool(git("status", "--porcelain"))})
    command = ["C:/Python314/python.exe", "-I", "scripts/sync_state.py", "sync"]
    with (A / "CLAIM-SYNC.stdout.txt").open("xb") as out, (A / "CLAIM-SYNC.stderr.txt").open("xb") as err:
        child = subprocess.Popen(command, cwd=C, stdout=out, stderr=err)
        code = child.wait()
    save("CLAIM-SYNC.json", {"terminal": True, "pid": child.pid, "exit": code, "command": command, "claim": head,
                             "stdout_tail": (A / "CLAIM-SYNC.stdout.txt").read_text(encoding="utf-8", errors="replace")[-4000:]})
    print(json.dumps({"claim": head, "sync_pid": child.pid, "sync_exit": code, "terminal": True}))
else:
    claim = json.loads((A / "CLAIM.json").read_bytes())
    sync = json.loads((A / "CLAIM-SYNC.json").read_bytes())
    assert sync["terminal"] and sync["claim"] == claim["head"]
    assert git("rev-parse", "HEAD").decode().strip() == claim["head"] and not git("status", "--porcelain")
    plan = proven_inputs()
    merge = subprocess.run(["git", "-C", str(R), "-c", "merge.conflictStyle=merge", "merge", "--no-commit", "--no-ff", INCOMING], capture_output=True)
    (A / "merge.stdout.txt").write_bytes(merge.stdout)
    (A / "merge.stderr.txt").write_bytes(merge.stderr)
    assert merge.returncode in (0, 1) and git("rev-parse", "MERGE_HEAD").decode().strip() == INCOMING
    conflicts = git("diff", "--name-only", "--diff-filter=U").decode().splitlines()
    assert set(conflicts) <= DOCS
    # Reuse ONLY the original both(raw) definition, never execute its old join.
    helper_tree = ast.parse((C / "_wf/codex-01a20b61/join_returned_b6_32.py").read_bytes())
    both_node = [n for n in helper_tree.body if isinstance(n, ast.FunctionDef) and n.name == "both"]
    assert len(both_node) == 1
    scope = {}
    exec(compile(ast.Module(body=both_node, type_ignores=[]), "original-both-only", "exec"), scope)
    both = scope["both"]
    raw_stages = {}
    working = {}
    for name in conflicts:
        for stage in (1, 2, 3):
            raw_stages[name + ".stage" + str(stage)] = git("show", ":" + str(stage) + ":" + name)
        working[name] = (R / name).read_bytes()
        raw_stages[name + ".working"] = working[name]
    with zipfile.ZipFile(A / "RAW-DOC-STAGES.zip", "x", compression=zipfile.ZIP_DEFLATED) as saved:
        for name, raw in raw_stages.items():
            saved.writestr(name, raw)
    with zipfile.ZipFile(A / "RAW-DOC-STAGES.zip") as saved:
        assert saved.testzip() is None and set(saved.namelist()) == set(raw_stages)
        assert all(saved.read(name) == raw for name, raw in raw_stages.items())
    for name in conflicts:
        (R / name).write_bytes(both(working[name]))
        git("add", "--", name)
    assert not git("ls-files", "-u")
    staged = tree(git("write-tree").decode().strip())
    before = tree(claim["head"])
    outside = (set(before) | set(staged)) - set(PINS) - DOCS
    assert all(before.get(name) == staged.get(name) for name in outside)
    assert all(sha(git("show", ":" + name)) == pin and (R / name).read_bytes() == git("show", ":" + name) for name, pin in PINS.items())
    proof = {"status": "ACTUAL_SOURCE3_ORDINARY_MERGE_STAGED", **plan, "claim": claim["head"], "terminal_sync_exit": sync["exit"],
             "docs_conflicts": conflicts, "raw_doc_stages_archive_sha256": sha((A / "RAW-DOC-STAGES.zip").read_bytes()),
             "all_outside3docs3_carrier_objects_modes_held": True}
    digest = save("SOURCE-GUARD.json", proof)
    row = f"- **P6 RETURNED WORKER DIAGNOSTIC SOURCE3 ORDINARY JOIN, 2026-11-25 / p6_default_ca_failure_repair:** Ordinary merge5db8185d/sourcef61 onto current claim{claim['head']} (codebase737/33136). Exact3 source pins3c29d843/0c831813/ecaa678e and every outside3/docs3 Git object/mode held, guard{digest}; raw conflict stages/archive and both complete documentation histories preserved through original both(raw). Actual claim and terminal normal sync{sync['pid']}/exit{sync['exit']} preceded source. Fixture/controller and NEW ecaa now exclusively P6 under actual RootP7 release; no foreign writer. SAME source review6485 + docs-only return association739f apply to exact unchanged bodies; actual P7 Linux2/ae4 and original PGB12/A4 remain bounded, no duplicate runtime or native. One original full current bounded preGate vs737 follows; no known HYG broadB/phase/default/release/deploy claim. Source331 Defaultsetup/Journal/Source17/Kernel/financial boundaries held; native incidents stay unchanged/HELD. Canonical p6-b6-startup-diagnostic-adoption-01a20b61/v1.\n\n"
    hf = R / "docs/HANDOFF.md"
    hf.write_bytes(row.encode() + hf.read_bytes())
    subprocess.run([sys.executable, "-I", str(C / "_wf/codex-01a20b61/checked_commit.py"), "--repo", str(R), "--expected-head", claim["head"], "--message", "Merge returned bounded B6 worker diagnostic source3", "--push", "HEAD:" + BRANCH, *sorted(DOCS), *PINS], check=True, capture_output=True)
    head = git("rev-parse", "HEAD").decode().strip()
    assert not git("status", "--porcelain")
    assert git("rev-list", "--parents", "-n", "1", head).decode().split()[1:] == [claim["head"], INCOMING]
    proof.update(status="ACTUAL_SOURCE3_ORDINARY_MERGE_CLEAN_PUSHED", head=head, tree=git("rev-parse", "HEAD^{tree}").decode().strip())
    save("ACTUAL-MERGE.json", proof)
    print(json.dumps({"head": head, "tree": proof["tree"], "source_guard_sha256": digest, "outside_source3_held": len(outside), "conflicts": conflicts}))
