"""Propose only the three actual shared conflicts; never edit the pending tracked merge."""

import ast
import difflib
import hashlib
import json
from pathlib import Path
import re
import subprocess


CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-phase-join-01a20b61"
PARENT = CANON / ".cache/integration/p6-phase-join-01a20b61/v1/canary/shared-boundary"
OUT = PARENT / "proposal-v1"
if OUT.exists():
    raise RuntimeError("Preserve existing shared proposal")
capture = json.loads((PARENT / "CAPTURE.json").read_text(encoding="utf-8"))
OUT.mkdir()


def stage(number, path):
    return (PARENT / "stages" / str(number) / path).read_text(encoding="utf-8")


def replace(text, old, new):
    if text.count(old) != 1:
        raise RuntimeError(f"Expected one actual source anchor: {old[:90]}")
    return text.replace(old, new, 1)


def top_nodes(text):
    return {node.name: node for node in ast.parse(text).body if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)}


def fragment(text, node):
    lines = text.splitlines(True)
    start = min([node.lineno, *(decorator.lineno for decorator in getattr(node, "decorator_list", []))])
    return "".join(lines[start - 1 : node.end_lineno])


def ast_same(a, b):
    return ast.dump(a, include_attributes=False) == ast.dump(b, include_attributes=False)


rows = {}


def save(path, source, meaning, extra):
    ast.parse(source)
    target = OUT / "candidate" / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(source.encode())
    patches = {}
    for number, label in ((2, "producer"), (3, "canary")):
        before = stage(number, path)
        patch = "".join(difflib.unified_diff(before.splitlines(True), source.splitlines(True), fromfile="a/" + path, tofile="b/" + path)).encode()
        target = OUT / "patches" / label / (path.replace("/", "__") + ".patch")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(patch)
        patches[label] = {"sha256": hashlib.sha256(patch).hexdigest(), "bytes": len(patch)}
    rows[path] = {"candidate_sha256": hashlib.sha256(source.encode()).hexdigest(), "stage_inputs": capture["paths"][path], "meaning": meaning, "patches": patches, **extra}


path = "src/trader/store/runtime.py"
working = (REPO / path).read_text(encoding="utf-8")
conflicts = list(re.finditer(r"^<<<<<<< HEAD\n(.*?)^=======\n(.*?)^>>>>>>> [^\n]*\n", working, re.M | re.S))
if len(conflicts) != 2:
    raise RuntimeError("Expected actual runtime import/legacy-alias conflict only")
candidate = working
for conflict in reversed(conflicts):
    candidate = candidate[:conflict.start()] + conflict[1] + candidate[conflict.end():]
producer = stage(2, path)
incoming = stage(3, path)
if candidate != producer:
    raise RuntimeError("Runtime proposal would modify current P5 beyond the two inherited conflict choices")
before_class = top_nodes(producer)["ExecutionStoreRuntime"]
incoming_class = top_nodes(incoming)["ExecutionStoreRuntime"]
producer_methods = {node.name: node for node in before_class.body if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)}
incoming_methods = {node.name: node for node in incoming_class.body if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)}
metadata_methods = ["open_market_schema", "market_schema_fact"]
if any(name not in producer_methods or name not in incoming_methods or not ast_same(producer_methods[name], incoming_methods[name]) for name in metadata_methods):
    raise RuntimeError("Actual already-adopted metadata methods are not identical across both sides")
save(path, candidate, "Current producer runtime preserved byte-for-byte. Both sides already have identical open_market_schema/market_schema_fact; conflicts are only the retained current SchemaFact/observe_schema import and existing P5 paper aliases. No metadata, financial configuration, lifetime or close behavior is replaced.", {"producer_whole_bytes_held": True, "shared_market_methods_ast_held_both_sides": metadata_methods})

path = "src/trader/sys/service/app.py"
producer = stage(2, path)
incoming = stage(3, path)
producer_nodes, incoming_nodes = top_nodes(producer), top_nodes(incoming)
primary_class = fragment(incoming, incoming_nodes["_ServicePrimary"])
candidate = producer
candidate = replace(candidate, "from pathlib import Path\n", "from pathlib import Path\nfrom types import TracebackType\n")
candidate = replace(candidate, "from typing import TYPE_CHECKING, Final, Literal, Protocol, TextIO\n", "from typing import TYPE_CHECKING, Final, Literal, Protocol, Self, TextIO\n")
run = producer_nodes["run_service"]
body_try = [node for node in run.body if isinstance(node, ast.Try)]
if len(body_try) != 1 or body_try[0].handlers or body_try[0].orelse:
    raise RuntimeError("Current consumed lifetime has no unique outer try/finally")
body_try = body_try[0]
lines = producer.splitlines(True)
finally_lines = [index for index in range(body_try.body[-1].end_lineno, body_try.finalbody[0].lineno - 1) if lines[index] == "    finally:\n"]
if len(finally_lines) != 1:
    raise RuntimeError("Cannot locate actual current outer finally boundary")
finally_index = finally_lines[0]
old_run = fragment(producer, run)
new_run = "".join(lines[run.lineno - 1 : body_try.lineno - 1])
new_run += "    primary = _ServicePrimary()\n    try:\n        with primary:\n"
new_run += "".join("    " + line if line.strip() else line for line in lines[body_try.lineno : finally_index])
new_run += "    finally:\n        with _ServicePrimary(primary):\n"
new_run += "".join("    " + line if line.strip() else line for line in lines[finally_index + 1 : run.end_lineno])
candidate = replace(candidate, old_run, primary_class + "\n\n\n" + new_run)
candidate_nodes = top_nodes(candidate)
if any(not ast_same(node, candidate_nodes[name]) for name, node in producer_nodes.items() if name != "run_service"):
    raise RuntimeError("A current P5 class/function changed outside the actual service-primary wrapper")
if not ast_same(candidate_nodes["_ServicePrimary"], incoming_nodes["_ServicePrimary"]):
    raise RuntimeError("Incoming actual primary-preserving owner class changed")
restored = ast.parse(fragment(candidate, candidate_nodes["run_service"])).body[0]
if not isinstance(restored, ast.AsyncFunctionDef):
    raise RuntimeError("Actual run_service shape changed")
restored.body = [node for node in restored.body if not (isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) and node.targets[0].id == "primary")]
[outer] = [node for node in restored.body if isinstance(node, ast.Try)]
if len(outer.body) != 1 or not isinstance(outer.body[0], ast.With) or len(outer.finalbody) != 1 or not isinstance(outer.finalbody[0], ast.With):
    raise RuntimeError("Wrapper is not exactly two original body/shutdown contexts")
outer.body = outer.body[0].body
outer.finalbody = outer.finalbody[0].body
if not ast_same(restored, run):
    raise RuntimeError("Stripping only new primary contexts does not recover exact current P5 run AST")
save(path, candidate, "Add only CANARY's exact _ServicePrimary class and its body/shutdown primary-error contexts around current producer run_service. Strip those contexts and the one primary assignment to recover the entire P5 function AST. Retain current retained startup task/worker, _AdminLifetime composition, stopping/cancel/close logic, AI-health producer, safety-before-execution and _start_brain return semantics; never use CANARY's old inline startup body.", {"all_other_producer_top_nodes_ast_held": True, "run_service_inverse_ast_exact": True, "canary_primary_class_exact": True})

path = "tests/unit/service/test_app.py"
producer, incoming = stage(2, path), stage(3, path)
producer_nodes, incoming_nodes = top_nodes(producer), top_nodes(incoming)
added = [node for name, node in incoming_nodes.items() if name not in producer_nodes]
expected_added = {"test_actual_s1_opens_and_observes_market_metadata_before_server_and_running", "_observe_s1_market_failure", "_make_original_legacy_market", "test_actual_s1_legacy_market_refusal_preserves_primary_and_retires_core_before_no_running"}
if {node.name for node in added} != expected_added:
    raise RuntimeError("Unexpected incoming direct-test scope")
first_line = min(min([node.lineno, *(decorator.lineno for decorator in getattr(node, "decorator_list", []))]) for node in added)
tail = "".join(incoming.splitlines(True)[first_line - 1 :])
if set(top_nodes(tail)) != expected_added:
    raise RuntimeError("Incoming metadata tail includes additional modified test/control nodes")
candidate = producer.rstrip() + "\n\n\n" + tail
candidate = replace(candidate, "import stat\n", "import stat\nimport sys\n")
candidate = replace(candidate, "from types import SimpleNamespace\n", "from types import FrameType, SimpleNamespace\n")
candidate = replace(candidate, "    SqliteGradeRecord,\n", "    SqliteGradeRecord,\n    Store,\n")
candidate = replace(candidate, "    core_database_settings,\n", "    core_database_settings,\n    market_database_settings,\n")
candidate = replace(candidate, "from trader.store.runtime import ExecutionStoreRuntime\n", "from trader.store.market_schema import MarketSchemaOwner\nfrom trader.store.migrate import MigrationError, SchemaFact\nfrom trader.store.runtime import ExecutionStoreRuntime\n")
candidate = replace(candidate, "if TYPE_CHECKING:\n", "if TYPE_CHECKING:\n    from trader.store.writer_thread import WriterThread\n")
candidate_nodes = top_nodes(candidate)
if any(fragment(candidate, candidate_nodes[name]) != fragment(producer, node) for name, node in producer_nodes.items()):
    raise RuntimeError("A current producer/P5 test or fixture body changed")
if any(fragment(candidate, candidate_nodes[node.name]) != fragment(incoming, node) for node in added):
    raise RuntimeError("Incoming real metadata-control body/decorator changed")
save(path, candidate, "Retain every current producer/P5 test, fixture and financial/safety guard byte-for-byte; append only four incoming real metadata/legacy-refusal observers/controls with original decorators. Union only their actual imports; do not duplicate current runtime MarketHub import under TYPE_CHECKING. Profile frames merely observe actual native open/close/primary instance; no counterfeit-source authentication test added.", {"producer_test_and_fixture_node_bytes_held": len(producer_nodes), "incoming_only_node_bytes_and_decorators_held": sorted(expected_added)})

held = {}
for path in ("src/trader/sys/service/admin_composition.py", "src/trader/sys/service/execution_bootstrap.py", "src/trader/sys/service/admin_reads.py"):
    before = subprocess.run(["git", "-C", str(REPO), "rev-parse", capture["before"] + ":" + path], check=True, capture_output=True).stdout.decode().strip()
    after = subprocess.run(["git", "-C", str(REPO), "rev-parse", ":" + path], check=True, capture_output=True).stdout.decode().strip()
    held[path] = {"before_blob": before, "index_blob": after, "held": before == after}
record = {"status": "CACHE_ONLY_SHARED_UNION_FOR_ROOT_REVIEW_TRACKED_CONFLICTS_UNCHANGED", "capture_sha256": hashlib.sha256((PARENT / "CAPTURE.json").read_bytes()).hexdigest(), "before": capture["before"], "incoming": capture["incoming"], "merge_base": "d9e4644fa7f29c8724fede2acc3dec10de14e74c", "rows": rows, "current_admin_bootstrap_schema_index_blobs": held, "server_auto_merge": capture["server"], "source_resolution_applied": False, "docker_native_jobs": 0, "runtime_and_static": "UNRUN; actual merged service tests/importers still require Root authorization/adoption, static pre-gate and Linux acceptance"}
target = OUT / "PROPOSAL.json"
target.write_bytes((json.dumps(record, indent=2) + "\n").encode())
print(json.dumps({"proposal_sha256": hashlib.sha256(target.read_bytes()).hexdigest(), "rows": {path: {"candidate_sha256": row["candidate_sha256"], "producer_patch_bytes": row["patches"]["producer"]["bytes"]} for path, row in rows.items()}, "admin_bootstrap_holds": held}))
