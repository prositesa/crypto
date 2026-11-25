"""Archive actual source1 evidence without running product/native code."""

import hashlib
import json
from pathlib import Path
import subprocess
import zipfile

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-default-bootstrap-pins-01a20b61"
A = Path(__file__).resolve().parent
HEAD = "c5933442f8b356c61652927e8dc1d6df5204de99"
P = "scripts/linux_default_ca_control.py"


def git(*args):
    return subprocess.check_output(["git", "-C", str(W), *args])


assert git("rev-parse", "HEAD").decode().strip() == HEAD
assert not git("status", "--porcelain")
remote = git("ls-remote", "origin", "refs/heads/codex/p6-default-bootstrap-pins-01a20b61").decode().split()[0]
assert remote == HEAD
tree = git("show", "-s", "--format=%T", "HEAD").decode().strip()
names = git("diff", "--name-only", "f810e5d87ca8e3f14d69872876eb8dbadb3a2df3", "HEAD").decode().splitlines()
assert set(names) == {P, "docs/HANDOFF.md", "docs/spec/lessons.md", "docs/spec/mistakes-ledger.md"}
assert (W / P).read_bytes() == (A / "after.py").read_bytes()
(A / "READONLY-QUERY-REFUSAL.json").write_text(json.dumps({"operation": "PowerShell unquoted HEAD^{tree} metadata query", "result": "read-only git revision refusal; braces were parsed by the shell", "correction": "Use literal Python argv git show -s --format=%T HEAD; no source change or command retry with shell interpolation", "product_runtime": False}, indent=2) + "\n", encoding="utf-8")
members = {p.relative_to(A).as_posix(): p.read_bytes() for p in A.rglob("*") if p.is_file() and "mypy-cache" not in p.parts and p.name not in {"SOURCE_DELIVERY.json", "SOURCE_DELIVERY.zip"}}
archive = A / "SOURCE_DELIVERY.zip"
with zipfile.ZipFile(archive, "x", zipfile.ZIP_DEFLATED) as z:
    for name, raw in sorted(members.items()):
        z.writestr(name, raw)
with zipfile.ZipFile(archive) as z:
    assert len(z.namelist()) == len(set(z.namelist())) == len(members)
    assert z.testzip() is None
    assert all(z.read(name) == raw for name, raw in members.items())
delivery = {"status": "ACTUAL_SOURCE1_STATIC_GREEN_CLEAN_PUSHED_AND_RETURNED_ROOT_P6", "head": HEAD, "tree": tree, "branch": "codex/p6-default-bootstrap-pins-01a20b61", "worktree": str(W), "base": "f810e5d87ca8e3f14d69872876eb8dbadb3a2df3", "source_paths": [P], "docs_paths": [n for n in names if n.startswith("docs/")], "helper_custody": "EXCLUSIVE RETURN Root P6 in source commit; no child writer", "after_sha256": hashlib.sha256((W / P).read_bytes()).hexdigest(), "source_guard_sha256": hashlib.sha256((A / "SOURCE-GUARD.json").read_bytes()).hexdigest(), "actual_static_sha256": hashlib.sha256((A / "ACTUAL-STATIC.json").read_bytes()).hexdigest(), "archive": str(archive), "archive_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(), "CRC_all_members_and_bytes_verified": len(members), "full_normal_f810_static": "Parent reports GREEN on originalf810; never relabelled as c593", "new_B_A_native_phase_deploy": False, "source_review": "SAME reviewer pending new3literal context; retains prior40reads", "no_build_or_wheel_archive_package_source_reread": True, "public_census_metadata_files_read": 2}
(A / "SOURCE_DELIVERY.json").write_text(json.dumps(delivery, indent=2) + "\n", encoding="utf-8")
print(json.dumps(delivery))
