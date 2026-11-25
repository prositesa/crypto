"""Fail-fast exact byte/source/document guard before add, merge commit, or push."""
import argparse
import ast
import hashlib
import json
import re
from pathlib import Path
import subprocess

p = argparse.ArgumentParser()
p.add_argument("--repo", type=Path, required=True)
p.add_argument("--head", required=True)
a = p.parse_args()
AREA = Path(__file__).resolve().parent
ORACLE = json.loads((AREA.parent / "v1/SOURCE-GUARD.json").read_text())
DOCS = json.loads((AREA / "ACTUAL-DOCS-RESOLUTION.json").read_text())
assert a.repo.resolve() == Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-p5-final-union-01a20b61").resolve()
assert a.head == "754ba355f3de7146f61ce9d94e975c11874173bd"

def git(*args):
    if args[0] in {"diff", "status"}:
        args = (*args, ":(exclude,glob)**/bootstrap*.toml") if "--" in args else (*args, "--", ".", ":(exclude,glob)**/bootstrap*.toml")
    return subprocess.check_output(["git", "-C", str(a.repo), *args])

assert git("rev-parse", "HEAD").decode().strip() == a.head
assert git("rev-parse", "MERGE_HEAD").decode().strip() == ORACLE["p5_head"]
tracked = set(git("ls-files", "-z").decode().split("\0")) - {""}
expected = set(ORACLE["all_non_doc_files"])
assert {x for x in tracked if not x.startswith("docs/")} == expected
protected_name = re.compile(r"(?:^|/)bootstrap[^/]*\.toml$")
index_metadata = {}
for record in git("ls-files", "--stage", "-z").split(b"\0"):
    if record:
        meta, filename = record.split(b"\t", 1)
        mode, oid, stage = meta.decode().split()
        if stage == "0":
            index_metadata[filename.decode()] = [mode, oid]
for path, row in ORACLE["all_non_doc_files"].items():
    if protected_name.search(path):
        assert index_metadata[path] == row["candidate"], (path, "metadata only")
        continue
    data = (a.repo / path).read_bytes()
    assert row["candidate"] is not None
    blob = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
    assert blob == row["candidate"][1], (path, "actual bytes differ from ordinary source equation")
    if path.endswith(".py") and row["root"] != row["candidate"]:
        ast.parse(data)
for row in DOCS["files"]:
    data = (a.repo / row["path"]).read_bytes()
    assert hashlib.sha256(data).hexdigest() == row["actual_after_sha256"]
    assert not any(line.startswith((b"<<<<<<< ", b"=======", b">>>>>>> ")) for line in data.splitlines())
assert not git("ls-files", "--others", "--exclude-standard").strip()
planned = set(json.loads((AREA / "EXPLICIT-COMMIT-FILES.json").read_text()))
actual = set(git("diff", "--name-only", "HEAD").decode().splitlines())
actual |= set(git("diff", "--cached", "--name-only").decode().splitlines())
assert actual == planned, (sorted(actual - planned), sorted(planned - actual))
assert "docs/HANDOFF.md" in planned and "docs/spec/lessons.md" in planned and "docs/spec/mistakes-ledger.md" in planned
record = {"status": "GREEN_BEFORE_ADD_COMMIT_PUSH", "head": a.head,
          "p5_parent": ORACLE["p5_head"], "actual_source_paths_exact": len(expected),
          "explicit_paths": sorted(planned), "new_owner11_overlay": False,
          "current_Root_source_resolutions_exact": ORACLE["source_resolution_paths_equal_Root"],
          "code_equation": ORACLE["source_changes_from_Root"],
          "runtime_source_review_phase_grant": False}
(AREA / "ACTUAL-PREFLIGHT.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"status": record["status"], "source_exact": len(expected), "explicit_paths": len(planned)}))
