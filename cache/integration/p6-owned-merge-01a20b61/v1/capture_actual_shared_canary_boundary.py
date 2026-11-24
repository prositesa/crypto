"""Capture only the newly authorized three shared conflicts and private STATUS auto-merge delta."""

import ast
import difflib
import hashlib
import json
from pathlib import Path
import subprocess


CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-phase-join-01a20b61"
OUT = CANON / ".cache/integration/p6-phase-join-01a20b61/v1/canary/shared-boundary"
if OUT.exists():
    raise RuntimeError("Preserve prior actual shared-boundary capture")
OUT.mkdir()


def git(*args):
    return subprocess.run(["git", "-C", str(REPO), *args], check=True, capture_output=True, timeout=60).stdout


paths = ["src/trader/store/runtime.py", "src/trader/sys/service/app.py", "tests/unit/service/test_app.py"]
record = {"status": "READONLY_ACTUAL_SHARED_CONFLICT_CAPTURE_SOURCE_RESOLUTION_HELD", "before": "332881845fe0ed69e93b2c1ce06f9c9b5101d180", "incoming": "b7f996ed01e01db708905755690ba29aa445e77b", "merge_head": git("rev-parse", "MERGE_HEAD").decode().strip(), "paths": {}, "source_writes": False}
for path in paths:
    staged = git("ls-files", "--unmerged", "--", path).decode().splitlines()
    rows = {}
    for line in staged:
        left, name = line.split("\t", 1)
        _mode, blob, stage = left.split()
        if name != path:
            raise RuntimeError("Unexpected actual conflict path")
        content = git("cat-file", "blob", blob)
        target = OUT / "stages" / stage / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        rows[stage] = {"blob": blob, "sha256": hashlib.sha256(content).hexdigest(), "bytes": len(content)}
    if set(rows) != {"1", "2", "3"}:
        raise RuntimeError("Actual shared path lacks all three stages")
    combined = git("diff", "--cc", "--", path)
    target = OUT / "combined" / (path.replace("/", "__") + ".diff")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(combined)
    record["paths"][path] = rows
server = "src/trader/sys/service/server.py"
before = git("show", record["before"] + ":" + server)
after = git("show", ":" + server)
(OUT / "server-auto.diff").write_bytes(git("diff", "--cached", "--", server))
members = {}
for role, data in (("before", before), ("after", after)):
    text = data.decode()
    nodes = {node.name: node for node in ast.parse(text).body if isinstance(node, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef)}
    members[role] = {name: hashlib.sha256(ast.get_source_segment(text, nodes[name]).encode()).hexdigest() for name in ("CoreServer", "PublicMarketHub", "AdminHandler", "PeerSocket", "PeerIdentity", "peer_identity", "peer_allowed")}
    (OUT / f"server-{role}.py.txt").write_bytes(data)
record["server"] = {"before_blob": git("rev-parse", record["before"] + ":" + server).decode().strip(), "index_blob": git("rev-parse", ":" + server).decode().strip(), "whole_bytes_equal": before == after, "public_members": members, "all_public_member_bytes_held": members["before"] == members["after"], "delta": "One private CurrentStatusOwner import plus BrainServer current-owner binding, V2 status dispatch and post-HELLO notification; no trade/public request or stream implementation change.", "private_suffix_change_explicit": True}
target = OUT / "CAPTURE.json"
target.write_bytes((json.dumps(record, indent=2) + "\n").encode())
print(json.dumps({"capture_sha256": hashlib.sha256(target.read_bytes()).hexdigest(), "public_members_all_held": record["server"]["all_public_member_bytes_held"], "paths": record["paths"]}))
