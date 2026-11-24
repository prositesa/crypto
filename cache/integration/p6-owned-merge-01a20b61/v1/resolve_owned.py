"""Resolve the four owned cache proposals without resurrecting cancelled own-code fences."""

import ast
import difflib
import hashlib
import json
from pathlib import Path
import re
import subprocess


CANON = Path("C:/Users/NSDAA/CRYPTO")
ROOT = CANON / ".cache/integration/p6-owned-merge-01a20b61/v1"
inputs = json.loads((ROOT / "input-manifest.json").read_text(encoding="utf-8"))
notes = {}


def capture(group, path, role="merge"):
    return (ROOT / inputs["groups"][group]["files"][path][role]["snapshot"]).read_text(encoding="utf-8")


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise RuntimeError(f"Expected one resolution anchor: {old[:100]}")
    return text.replace(old, new, 1)


def conflict_blocks(text):
    return list(re.finditer(r"^<<<<<<< [^\n]*\n(.*?)^=======\n(.*?)^>>>>>>> [^\n]*\n", text, re.M | re.S))


source_path = "src/trader/sys/service/brain_current_status.py"
source = capture("canary-version", source_path)
blocks = conflict_blocks(source)
if len(blocks) != 4:
    raise RuntimeError("Expected the four actual status-owner conflicts")
replacements = [
    "        runtime, files, contexts, producer, history = self._original\n",
    "        NativeHistory.check_binding(history)\n",
    '        """Check actual resource ownership; no settings/file/Clock IO here."""\n        runtime, _files, contexts, producer, history = self._original\n',
    "",
]
for match, replacement in reversed(list(zip(blocks, replacements, strict=True))):
    source = source[:match.start()] + replacement + source[match.end():]
if any(name in source for name in ("_definitions", "_DEFINITIONS", "_method(", "FunctionType", "MethodType", "getattr_static")):
    raise RuntimeError("Cancelled code-definition fence reappeared")
notes[source_path] = {"group": "canary-version", "reason": "Keep VERSION NativeHistory constructor/actual ownership, qualified transition/consume/check_operation/attempt-key behavior. Keep CANARY removal of defining-code/instance-delegate authentication; no _DEFINITIONS helpers or census. Five-owner tuple retained in actual binding and prune paths.", "resolution": source}

source_path = "src/trader/sys/service/brain_status_current.py"
source = capture("canary-version", source_path)
blocks = conflict_blocks(source)
if len(blocks) != 1:
    raise RuntimeError("Expected one status-producer conflict")
replacement = '        """Require the current native session, selection and version history."""\n        if type(seed) is VersionStatusSeed:\n            self._revalidate_version_seed(seed)\n            return\n        if type(seed) is not StartupStatusSeed:\n'
match = blocks[0]
source = source[:match.start()] + replacement + source[match.end():]
source = replace_once(source, "        seed = self._observe_version(session, history, transition)\n        self._startup_prepared[session.provider_id] = seed\n        return seed\n", "        return self._observe_version(session, history, transition)\n")
source = replace_once(source, "            or self._startup_prepared.get(seed.operation.provider) is not seed\n", "")
if "_startup_prepared" in source:
    raise RuntimeError("Cancelled issued-DATA seed registry reappeared")
notes[source_path] = {"group": "canary-version", "reason": "Keep VersionStatusSeed/history/transition and real native source-transition, stable installation, pending/consumed operation checks. Startup and VERSION seeds revalidate against current observation, not a cancelled issued-seed registry. Keep actual bound intent registry because it owns current exchange/completion lifetime.", "resolution": source}

for source_path, reason in [
    ("tests/architecture/rules/scope_portal.py", "Actual diff shows VERSION has no new grant/behavior to retain: it only removes current Portal grants and reverts prose to its older private-read-only scope. Preserve actual Portal five closed native callsites, ASGI/disable, TLS listener and paired SSE grants with their existing exact contexts; shared tripwire adoption stays separate."),
    ("tests/unit/dash/test_core.py", "Actual VERSION-only test additions exercise cancelled defining-origin/code/module/instance-shadow substitutions. Their helper functions serve only those donor tests; no genuine independent behavior is lost. Portal source already preserves actual owner-binding, native peer/path/FD, stale/cross-scope, correlation/frame, cancellation and cleanup-primary tests. Keep Portal exact bytes and its existing constant control; no donor resurrection."),
]:
    notes[source_path] = {"group": "portal-version", "reason": reason, "resolution": capture("portal-version", source_path, "ours")}

rows = {}
for path, note in notes.items():
    content = note.pop("resolution")
    if re.search(r"^(<<<<<<<|=======|>>>>>>>)", content, re.M):
        raise RuntimeError("Unresolved conflict marker")
    ast.parse(content)
    target = ROOT / "resolved" / path
    if target.exists():
        raise RuntimeError("Preserve prior resolution")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(content.encode())
    rows[path] = {**note, "sha256": hashlib.sha256(target.read_bytes()).hexdigest(), "bytes": target.stat().st_size, "inputs": inputs["groups"][note["group"]]["files"][path], "patches": {}}
    for side in ("ours", "theirs", "merge"):
        old = capture(note["group"], path, side)
        patch = "".join(difflib.unified_diff(old.splitlines(True), content.splitlines(True), fromfile="a/" + path, tofile="b/" + path)).encode()
        destination = ROOT / "patches" / side / (path + ".patch")
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(patch)
        rows[path]["patches"][side] = {"path": str(destination.relative_to(ROOT)).replace("\\", "/"), "sha256": hashlib.sha256(patch).hexdigest(), "bytes": len(patch)}
retired = []
test_path = "tests/unit/dash/test_core.py"
ours = ast.parse(capture("portal-version", test_path, "ours"))
theirs = ast.parse(capture("portal-version", test_path, "theirs"))
ours_names = {node.name for node in ours.body if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)}
for node in theirs.body:
    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef) and node.name not in ours_names:
        retired.append({"name": node.name, "line": node.lineno, "class": "CANCELLED_OWN_CODE_DONOR_TEST" if node.name.startswith("test_") else "HELPER_USED_ONLY_BY_CANCELLED_DONOR_TESTS"})
manifest = {"status": "CACHE_ONLY_RESOLVED_SOURCE_STATIC_PENDING_REVIEW_AND_RUNTIME_UNRUN", "input_manifest_sha256": hashlib.sha256((ROOT / "input-manifest.json").read_bytes()).hexdigest(), "files": rows, "donor_retirement_inventory": retired, "held_remaining": ["Actual ordinary train must retain both branches' docs/history and all user answers; no docs auto-selection supplied", "tests/architecture/test_tripwires.py actual shared delta/conflict remains with Root's released P5 slice; not read or modified here", "P5 source/lease files unchanged", "Full-source union import/static/runtime/gates/native/default integration and independent review remain required"], "windows_product_tests_run": False, "git_branch_or_tracked_files_changed": False}
(ROOT / "resolution-manifest.json").write_bytes((json.dumps(manifest, indent=2) + "\n").encode())
print(json.dumps({"manifest": str(ROOT / "resolution-manifest.json"), "sha256": hashlib.sha256((ROOT / "resolution-manifest.json").read_bytes()).hexdigest(), "source_files": len(rows), "cancelled_only_inventory_rows": len(retired)}))
