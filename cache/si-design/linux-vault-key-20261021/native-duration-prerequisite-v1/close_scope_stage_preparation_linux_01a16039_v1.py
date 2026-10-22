"""Complete metadata/inverse closure only; no source981 hash/import/collection/run."""

import ast
import copy
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
sha = lambda raw: hashlib.sha256(raw).hexdigest()
read = lambda path: json.loads(path.read_bytes())
write = lambda path, value: path.write_bytes((json.dumps(value, indent=2) + "\n").encode())
old_host = ast.parse((HERE / "arm_single_host_r11_v1.py").read_bytes())
host = ast.parse((HERE / "scope_stage_host_linux_01a16039_v1.py").read_bytes())
find_loop = lambda tree: next(node for node in tree.body if isinstance(node, ast.For)
    and isinstance(node.target, ast.Name) and node.target.id == "group"
    and isinstance(node.iter, ast.Name) and node.iter.id == "cohorts")
old_loop = find_loop(old_host)
loop = copy.deepcopy(find_loop(host))
position = next(index for index, node in enumerate(loop.body) if isinstance(node, ast.Assign)
    and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) and node.targets[0].id == "fences")
assert isinstance(loop.body[position + 1], ast.Try)
assert ast.dump(loop.body[position].value, include_attributes=False) == ast.dump(ast.List(elts=[], ctx=ast.Load()), include_attributes=False)
del loop.body[position:position + 2]
green = next(node for node in ast.walk(loop) if isinstance(node, ast.Assign)
    and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) and node.targets[0].id == "green"
    and isinstance(node.value, ast.BoolOp))
assert ast.dump(green.value.values[0], include_attributes=False) == ast.dump(ast.parse('len(fences)==len(plan["stage_order"])', mode="eval").body, include_attributes=False)
assert ast.dump(green.value.values[1], include_attributes=False) == ast.dump(ast.parse('fences[1]["pytest_exit"]==0', mode="eval").body, include_attributes=False)
green.value.values = green.value.values[2:]
receipt = next(node for node in ast.walk(loop) if isinstance(node, ast.Assign)
    and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) and node.targets[0].id == "receipt")
assert isinstance(receipt.value, ast.Dict)
extra = {"stage_fences", "last_completed_stage", "fences_are_control_tool_only", "latency_cause_proven"}
assert {key.value for key in receipt.value.keys if isinstance(key, ast.Constant) and key.value in extra} == extra
items = [(key, value) for key, value in zip(receipt.value.keys, receipt.value.values, strict=True)
    if not (isinstance(key, ast.Constant) and key.value in extra)]
receipt.value.keys, receipt.value.values = [pair[0] for pair in items], [pair[1] for pair in items]
assert ast.dump(loop, include_attributes=False) == ast.dump(old_loop, include_attributes=False)
plan = read(HERE / "scope-stage-plan-linux-v1.json")
prep = read(HERE / "scope-stage-harness-preparation-linux-v1.json")
assert len(plan["cohorts"]) == 2 and [(group["leg"], group["cohort"], group["expected_cases"]) for group in plan["cohorts"]] == [("A", "SCOPE", 1), ("B", "SCOPE", 1)]
assert len(plan["stage_order"]) == 13 and len(set(plan["stage_order"])) == 13
assert prep["host_sha256"] == sha((HERE / prep["host"]).read_bytes())
assert prep["inner_sha256"] == sha((HERE / prep["inner"]).read_bytes())
for path, expected in prep["harness_diff_pins"].items():
    assert sha((HERE / path).read_bytes()) == expected
loop_proof = {"status": "HOST_CONTAINER_LOOP_WHOLE_AST_INVERSE_EXACT",
    "inverse": "Remove only fences list/parse try, first two fence-completeness green conjuncts and four new stage receipt keys. Entire original arm-single for-group container loop AST is exact thereafter.",
    "whole_original_container_loop_AST_exact": True,
    "meaning": "No change to resource/mount/security/command, pytest invocation, existing before/after source981 hashes, hard300, kill30/query30, raw retention or stop-RED lifecycle within each cohort.",
    "outer_harness_changes": "Explicit two-SCOPE scope, retained46 artifact reuse and fresh-root-release names/terminal cross-epoch union only; see full exactdiff.",
    "runtime_or_product_source_imports": 0}
write(HERE / "scope-stage-host-loop-inverse-proof-linux-v1.json", loop_proof)
files = ["scope_stage_host_linux_01a16039_v1.py", "scope_stage_inner_linux_01a16039_v1.py",
    "scope-stage-plan-linux-v1.json", "scope-stage-harness-preparation-linux-v1.json",
    "scope-stage-harness-inverse-proof-linux-v1.json", "scope-stage-host-loop-inverse-proof-linux-v1.json",
    "scope-stage-host-vs-arm-single.diff", "scope-stage-inner-vs-arm-single.diff", "scope-stage-plan-vs-arm-single.diff",
    "scope-stage-prior-RED-preservation-pins-v1.json", "scope-stage-release-template-linux-v1.json",
    "prepare_scope_stage_harness_linux_01a16039_v1.py", Path(__file__).name]
files.extend(path.relative_to(HERE).as_posix() for path in (HERE / "scope-stage-history").rglob("*") if path.is_file())
evidence = {name: sha((HERE / name).read_bytes()) for name in sorted(files)}
write(HERE / "scope-stage-preparation-evidence-pins-linux-v1.json", evidence)
packet = {"status": "PREPARED_TWO_ARM_SCOPE_STAGE_FENCES_ONLY_PENDING_ROOT_REVIEW_AND_RUNTIME_RELEASE",
    "preparation": "scope-stage-harness-preparation-linux-v1.json", "preparation_sha256": sha((HERE / "scope-stage-harness-preparation-linux-v1.json").read_bytes()),
    "host_sha256": prep["host_sha256"], "inner_sha256": prep["inner_sha256"], "plan_sha256": prep["plan_sha256"],
    "source981_manifest_sha256": prep["source981_manifest_sha256"], "candidate6_pins": prep["candidate6_pins"],
    "host_loop_inverse_sha256": sha((HERE / "scope-stage-host-loop-inverse-proof-linux-v1.json").read_bytes()),
    "inner_whole_module_inverse_sha256": prep["inverse_proof_sha256"],
    "evidence_pins_sha256": sha((HERE / "scope-stage-preparation-evidence-pins-linux-v1.json").read_bytes()),
    "evidence_pins_count": len(evidence), "scope": "Only exact SCOPE node A/B, 1 each forecast until runtime. Retain old complete46each, no baseline or partial donation.",
    "source_hash_passes": "Unchanged original runtime pass counts and short-circuit order. Preparation reused source981 manifest entries instead of rehashing all981 source files.",
    "metadata_STOP_history": ["metadata-stop-v1: old evidence pointer schema fixed in preservation helper", "metadata-stop-v2: inverse checker adapted to 3.14 AST dump omission using parsed templates"],
    "old3RED_all_registered_pins_preserved": True,
    "actual_guard_HEAD_SAME2_not_read_or_frozen_here": True,
    "cause": "UNPROVEN; fences diagnose last observed reached boundary only, not CPU/teardown/latency causation.",
    "limits": ["No product source/policy/config/images/product5s/hard300 changes", "Control-tool monotonic stamps are not product Clock or probes", "No actual/HF/SAME2/git/sync/router/network/accounts/models/source adoption or functional execution", "B8v2continuation harness/source immutable", "Separate exact root review + fresh guard/runtime release required"]}
out = HERE / "scope-stage-preparation-packet-linux-v1.json"
assert not out.exists()
write(out, packet)
print(json.dumps({"packet_sha256": sha(out.read_bytes()), "preparation_sha256": packet["preparation_sha256"],
    "host_sha256": packet["host_sha256"], "inner_sha256": packet["inner_sha256"], "plan_sha256": packet["plan_sha256"],
    "evidence_count": len(evidence), "runtime": 0}))
