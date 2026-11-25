"""Freeze cache packet and exact-source equation before authorized ordinary adoption."""
from __future__ import annotations

import ast
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import zipfile

AREA = Path(__file__).resolve().parent
REPO = Path("C:/Users/NSDAA/CRYPTO")
CODE_INFO = json.loads((AREA / "SOURCE-RESOLVED-TREE.json").read_text())
ROOT, P5, CODE = (CODE_INFO[k] for k in ("root_head", "p5_head", "code_resolved_tree"))
ENV = dict(os.environ, GIT_OBJECT_DIRECTORY=str(AREA / "objects"), GIT_ALTERNATE_OBJECT_DIRECTORIES=str(REPO / ".git/objects"), GIT_OPTIONAL_LOCKS="0")


def git(*args: str) -> bytes:
    r = subprocess.run(["git", *args], cwd=REPO, env=ENV, capture_output=True)
    assert r.returncode == 0, (args, r.returncode, r.stderr)
    return r.stdout


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write(name: str, value: object) -> None:
    (AREA / name).write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def entries(tree: str) -> dict[str, tuple[str, str]]:
    result = {}
    for record in git("ls-tree", "-r", "-z", tree).split(b"\0"):
        if record:
            meta, path = record.split(b"\t", 1)
            mode, kind, oid = meta.decode().split()
            assert kind == "blob"
            result[path.decode()] = (mode, oid)
    return result


root, p5, candidate = (entries(t) for t in (ROOT, P5, CODE))
paths = sorted(p for p in root.keys() | p5.keys() | candidate.keys() if not p.startswith("docs/"))
deleted = [p for p in root if not p.startswith("docs/") and p not in candidate]
assert not deleted
equation = {}
for path in paths:
    r, o, c = root.get(path), p5.get(path), candidate.get(path)
    kind = "same_both" if c == r == o else "exact_Root" if c == r else "exact_P5" if c == o else "combined"
    equation[path] = {"root": r, "p5": o, "candidate": c, "selection": kind}
combined = [p for p, row in equation.items() if row["selection"] == "combined"]
assert combined == ["tests/unit/service/test_native_paper_order_records.py"]
from_root = [p for p in paths if candidate.get(p) != root.get(p)]
assert len(from_root) == 33 and sum(candidate.get(p) == p5.get(p) for p in from_root) == 32
native_path = combined[0]
native, p5_native = (git("show", f"{t}:{native_path}") for t in (CODE, P5))
pins = b'        assert DispatchPurpose.SETTING_MARGIN.value == "SETTING_MARGIN"\n        assert DispatchPurpose.SETTING_LEVERAGE.value == "SETTING_LEVERAGE"\n'
assert native.count(pins) == 1 and native.replace(pins, b"") == p5_native

protected_prefixes = ("deploy/router/", "src/trader_safebox/", "src/trader_harness/", "src/trader_dash/", "src/trader/agent/brain/", "tests/unit/deploy/", "tests/unit/scaffold/")
protected_explicit = {"scripts/linux_gate.py", "scripts/linux_si9_root_control.py", "src/trader/sys/service/server.py", "src/trader/sys/service/paper_runtime.py", "src/trader/sys/service/retained_job.py", "src/trader/sys/service/kernel_boot.py", "src/trader/sys/service/brain_current_status.py", "src/trader/sys/service/brain_portal_view.py", "src/trader/config/keys.py", "src/trader_domain/trade_display.py", "tests/unit/service/test_admin.py", "tests/unit/service/test_admin_composition.py", "tests/unit/service/test_server.py"}
protected = [p for p in root if p.startswith(protected_prefixes) or p in protected_explicit]
assert all(candidate[p] == root[p] for p in protected)

latest_p5_source = "b2dcca8b125512ed1844d5137e17462aa21d1b25"
latest_paths = [p for p in git("diff-tree", "--no-commit-id", "--name-only", "-r", latest_p5_source).decode().splitlines() if not p.startswith("docs/")]
assert all(candidate[p] == p5[p] for p in latest_paths)

def definitions(data: bytes, prefix: str = "") -> dict[str, str]:
    def visit(body: list[ast.stmt], prefix: str) -> dict[str, str]:
        result = {}
        for node in body:
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                name = prefix + node.name
                result[name] = ast.dump(node, include_attributes=False)
                result.update(visit(node.body, name + "."))
        return result
    return visit(ast.parse(data).body, prefix)

server = "src/trader/sys/service/server.py"
server_root, server_p5 = (definitions(git("show", f"{t}:{server}")) for t in (ROOT, P5))
public = [name for name in server_p5 if not name.startswith("BrainServer")]
assert all(server_root[name] == server_p5[name] for name in public)
assert server_root["CoreServer"] == server_p5["CoreServer"]
assert candidate[server] == root[server]
changed_source_ast = 0
for path in from_root:
    data = git("show", f"{CODE}:{path}")
    if path.endswith(".py"):
        ast.parse(data)
        changed_source_ast += 1
    for label, tree in (("root-before", ROOT), ("p5-input", P5), ("source-candidate", CODE)):
        if path in {"root-before": root, "p5-input": p5, "source-candidate": candidate}[label]:
            target = AREA / label / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(git("show", f"{tree}:{path}"))

guard = {"status": "CACHE_PREPARATION_SOURCE_EQUATION_VERIFIED_NO_TRACKED_ADOPTION",
         "root_head": ROOT, "root_tree": git("rev-parse", f"{ROOT}^{{tree}}").decode().strip(),
         "p5_head": P5, "p5_tree": git("rev-parse", f"{P5}^{{tree}}").decode().strip(),
         "source_candidate_tree": CODE, "ordinary_merge_bases": json.loads((AREA / "INITIAL-MERGE.json").read_text())["merge_bases"],
         "source_changes_from_Root": {"count": 33, "exact_committed_P5": 32, "combined_only_released_enum2": native_path},
         "all_non_doc_files": equation, "all_non_doc_classification": dict(Counter(row["selection"] for row in equation.values())),
         "no_Root_file_deleted": True, "current_Root_protected_paths_exact": protected,
         "latest_P5_b2d_paths_exact": latest_paths, "P5_CoreServer_class_AST_exact": True,
         "public_shared_definitions_AST_exact": len(public), "server_private_Brain_whole_Root_exact": True,
         "source_resolution_paths_equal_Root": ["src/trader/sys/service/server.py", "tests/unit/service/test_admin_composition.py", "tests/unit/service/test_server.py"],
         "changed_python_AST": changed_source_ast, "docs4_left_raw_for_parent": CODE_INFO["unresolved_docs"],
         "protected11_overlay_applied_to_source_candidate": False,
         "tracked_source_WT_ref_sharedindex_runtime_native_source0_grant": False}
write("SOURCE-GUARD.json", guard)
remote = git("ls-remote", "origin", "refs/heads/main", "refs/heads/claude/p5-path-merge", "refs/heads/codex/p6-phase-join-01a20b61").decode()
refs = {line.split()[1]: line.split()[0] for line in remote.splitlines()}
write("REMOTE-HEAD-RECHECK.json", {"recorded_utc": datetime.now(timezone.utc).isoformat(), "refs": refs, "both_pinned_heads_still_current": refs["refs/heads/claude/p5-path-merge"] == P5 and refs["refs/heads/codex/p6-phase-join-01a20b61"] == ROOT, "latest_P5_runtime_or_qualification_green_inferred": False})
assert refs["refs/heads/claude/p5-path-merge"] == P5 and refs["refs/heads/codex/p6-phase-join-01a20b61"] == ROOT
write("MANIFEST.json", {"status": "READY_CACHE_SOURCE_RESOLUTION_AND_SEPARATE_UNADOPTED_OWNER11",
                       "root_head": ROOT, "p5_head": P5, "source_candidate_tree": CODE,
                       "source_guard_sha256": sha((AREA / "SOURCE-GUARD.json").read_bytes()),
                       "source_patch_sha256": sha((AREA / "INTEGRATED-CODE-ONLY.patch").read_bytes()),
                       "owner11": json.loads((AREA / "UNADOPTED-OWNER11-CURRENT-CONTEXT.json").read_text()),
                       "remaining_docs4": CODE_INFO["unresolved_docs"],
                       "source_adoption_runtime_review_source0_or_phase": False})
print(json.dumps({"guard_sha256": sha((AREA / "SOURCE-GUARD.json").read_bytes()), "manifest_sha256": sha((AREA / "MANIFEST.json").read_bytes()), "Root_protected_paths_exact": len(protected), "source_count": len(paths), "changed_python_AST": changed_source_ast, "P5_latest3_paths": latest_paths, "refs_current": True}))
