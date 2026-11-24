"""Verify an intended causal kill, archive its exact code/logs and remove only owned work."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import zipfile

C = Path("C:/Users/NSDAA/CRYPTO")
ROOT = C / ".cache/integration/p6-activation-pipeline-01a20b61/mutants-v1"
ENV = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
EXPECTED = {"tls": (1, 1), "web": (2, 1), "fd": (3, 1), "foreign": (1, 1), "census": (4, 2), "retain": (1, 1)}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("kind", choices=EXPECTED)
    args = parser.parse_args()
    kind, out = args.kind, ROOT / args.kind
    data = json.loads((out / "committed.json").read_bytes())
    work, head = Path(data["worktree"]), data["mutant_head"]
    label = "MUT-P6-ACT-" + kind.upper() + "-B"
    meta = C / ".cache/integration/diagnostics" / label
    record = json.loads((meta / "diagnostic.json").read_bytes())
    process = json.loads((meta / "diagnostic.process.json").read_bytes())
    if not process.get("terminal") or process.get("exit") != 1 or record.get("exit") != 1 or record.get("head") != head or record.get("head_after") != head or record.get("status_before") or record.get("status_after"):
        raise RuntimeError("Terminal exact clean mutant RED not proven")
    lines = (meta / "diagnostic.stdout.txt").read_text(encoding="utf-8").splitlines()
    summary = json.loads(next(line.removeprefix("LINUX-GATE-RESULT ") for line in lines if line.startswith("LINUX-GATE-RESULT ")))
    report = summary["steps"]["pytest-B"]["report"]
    counts = report["outcomes"]
    if counts != {"failed": EXPECTED[kind][0], "passed": EXPECTED[kind][1]} or report["deselected"] or report["skips"]:
        raise RuntimeError("Unexpected failures or lost positive controls; inspect before cleanup")
    if any(not any(f["id"].startswith(p) for p in data["selectors"]) for f in report["failures"]):
        raise RuntimeError("Unexpected causal failure outside chosen nodes")
    frozen = C / ".cache/integration/frozen" / label
    subprocess.run([sys.executable, "-I", str(C / "_wf/codex-01a20b61/finish_diagnostic.py"), label, str(frozen), head, "refs/remotes/origin/" + data["branch"], "p6-activation-pipeline-01a20b61", "--exit", "1", "--remove"], cwd=C, env=ENV, check=True)
    proof = json.loads((meta / "archive-proof.json").read_bytes())
    def git(*args):
        return subprocess.run(["git", "-C", str(work), *args], check=True, capture_output=True, env=ENV).stdout
    if work.resolve() != (C / ".claude/worktrees" / ("p6-mut-act-" + kind + "-01a20b61")).resolve():
        raise RuntimeError("Unexpected explicit owned source cleanup target")
    if git("rev-parse", "HEAD").decode().strip() != head or git("status", "--porcelain", "--", ".", ":(exclude,glob)**/bootstrap*.toml"):
        raise RuntimeError("Preserve source changes")
    if sha((work / data["subject"]).read_bytes()) != data["mutant_sha256"]:
        raise RuntimeError("Mutant code moved")
    hf = work / "docs/HANDOFF.md"
    text = hf.read_text(encoding="utf-8")
    row = f"- **P6-ACT-MUTANT-{kind.upper()}-KILLED-20261124:** exactmutant{head} causalRED{EXPECTED[kind][0]}/positivePASS{EXPECTED[kind][1]}, no deselect/skip; logarchive{proof['archive_sha256']} byteCRCverified/frozenremoved. Actual corresponding repaired3a185 boundary wasGREEN; genuine sourceguard disabled, no donor/Code/DATA-counterfeit test. NEVER MERGE/DEPLOY/native0; ownedsourcearchive+normalcleanup next.\n\n"
    hf.write_text(text.replace("# HANDOFF: current work\n\n", "# HANDOFF: current work\n\n" + row, 1), encoding="utf-8", newline="\n")
    subprocess.run([sys.executable, "-I", str(C / "_wf/codex-01a20b61/checked_commit.py"), "--repo", str(work), "--expected-head", head, "--message", "docs: retain exact activation " + kind + " causal mutation kill", "--push", data["branch"], "docs/HANDOFF.md"], cwd=C, env=ENV, check=True)
    docs_head = git("rev-parse", "HEAD").decode().strip()
    source_patch = git("diff", "--full-index", data["base"], head, "--", *data["changed_files"])
    result = {"kind": kind, "status": "GENUINE_MUTANT_KILLED", "mutant_head": head, "docs_head": docs_head,
              "failed": EXPECTED[kind][0], "passed": EXPECTED[kind][1], "failures": report["failures"],
              "log_archive_sha256": proof["archive_sha256"], "frozen_removed": proof["worktree_removed"],
              "source_patch_sha256": sha(source_patch), "never_merge": True, "native_jobs": 0}
    (out / "source.full-index.patch").write_bytes(source_patch)
    (out / "KILL-RESULT.json").write_bytes((json.dumps(result, indent=2) + "\n").encode())
    members = {"source/" + p: git("show", head + ":" + p) for p in data["changed_files"]}
    for p in out.iterdir():
        if p.is_file():
            members["evidence/" + p.name] = p.read_bytes()
    archive = out / "SOURCE-AND-KILL.zip"
    with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_DEFLATED) as z:
        for name, raw in members.items():
            z.writestr(name, raw)
    with zipfile.ZipFile(archive) as z:
        if z.testzip() is not None or set(z.namelist()) != set(members) or any(z.read(name) != raw for name, raw in members.items()):
            raise RuntimeError("Mutant source/kill byte archive verification refused")
    registered = [Path(line[9:]).resolve() for line in git("worktree", "list", "--porcelain").decode().splitlines() if line.startswith("worktree ")]
    if any(path != work.resolve() and work.resolve() in path.parents for path in registered) or any(p.parent != work for p in work.rglob(".git")):
        raise RuntimeError("Preserve nested work")
    if git("status", "--porcelain", "--", ".", ":(exclude,glob)**/bootstrap*.toml") or git("rev-parse", "refs/remotes/origin/" + data["branch"]).decode().strip() != docs_head:
        raise RuntimeError("Owned source not clean/saved at cleanup")
    subprocess.run(["git", "-C", str(C), "worktree", "remove", str(work)], cwd=C, env=ENV, check=True, capture_output=True)
    if work.exists():
        raise RuntimeError("Owned mutant source removal unproven")
    final = {**result, "source_archive_sha256": sha(archive.read_bytes()), "source_archive_members": len(members), "source_worktree_removed": True}
    (out / "TERMINAL-OWNED-CLEANUP.json").write_bytes((json.dumps(final, indent=2) + "\n").encode())
    print(json.dumps(final))


if __name__ == "__main__":
    main()
