"""Prepare only the exact four failed selectors and one finite native parameter adapter."""
from pathlib import Path
import ast
import hashlib
import json

R = Path("C:/Users/NSDAA/CRYPTO")
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
E = B / "root-failed4-preparation-v1"
F = B / "core-runner-author-v1/checkpoint-007-final-current10/actual-core4-fixture-repair-v1/final-source-v1"
source = R / "_wf/codex-01a187fc/run_image_failed2_bounded_20261113.py"
target = R / "_wf/codex-01a187fc/run_startup_failed4_exact_param_20261113.py"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
raw = source.read_bytes()
assert sha(raw) == "4ce1e3f0cf929456486fb5bff15c664ef193184faede25755cdb9308655b63c2"
name = "tests/unit/service/test_brain_current_status.py"
function = "test_changed_actual_owner_refuses_before_substituted_operation_then_restores_healthy"
exact = name + "::" + function + "[producer_method]"
selectors = [name + "::test_no_effective_human_activation_never_publishes_or_constructs_signin", exact,
             name + "::test_genuine_current_receipt_is_held_by_old_timer_then_real_signin_gets_one_probe",
             name + "::test_unpublished_hold_reconnects_retain_only_latest_notification_per_provider"]
baseline = B / "root-core4-functions6-v1/DIAG-P6-STARTUP-CORE4-FUNCTIONS6-A/ROOT_ACTUAL_RESULT.json"
baseline_raw = baseline.read_bytes()
assert sha(baseline_raw) == "9e25ada969409d3dc10189fac97caaae4a9757f7d64206d2fc9638ca53fb2954"
actual = json.loads(baseline_raw)
assert actual["outcomes"] == {"failed": 4, "passed": 2} and [row["id"] for row in actual["failures"]] == selectors
cp_raw = (F / "CHECKPOINT.json").read_bytes()
assert sha(cp_raw) == "d6a88cc921533384206b9c9f842dd56e3ec8bedd9d88a158aefa02468c511fed"
repaired = (F / "SOURCE" / name).read_bytes()
assert sha(repaired) == "3a11d113259fb264501e48ca9c3b82ac7145b9dee97bb2c6b0e4203dc47b312b"
tree = ast.parse(repaired.decode("utf-8"))
nodes = {node.name: node for node in tree.body if isinstance(node, ast.FunctionDef)}
for selector in selectors:
    literal = selector.split("::")[1].split("[")[0]
    node = nodes[literal]
    if literal == function:
        assert len(node.decorator_list) == 1
        call = node.decorator_list[0]
        assert isinstance(call, ast.Call) and not call.keywords and len(call.args) == 2
        assert ast.literal_eval(call.args[0]) == "target"
        assert ast.literal_eval(call.args[1]) == ["runtime_method", "producer_method", "owner_pointer"]
    else:
        assert not node.decorator_list
newline = "\r\n" if b"\r\n" in raw else "\n"
text = raw.decode("utf-8")
start = text.index("    if '[' in parts[-1]:")
end = text.index("    assert name.startswith('tests/')", start)
old1 = text[start:end]
original_body = newline.join("    " + line for line in old1.splitlines()[1:]) + newline
new1 = (
    "    if '[' in parts[-1]:\n"
    f"        if selector == {exact!r}:\n"
    "            assert len(parts) == 2\n"
    f"            assert before['files'][name]['sha256'] == {sha(repaired)!r}\n"
    f"            parts[-1], selected_parameter = {function!r}, 'producer_method'\n"
    "        else:\n"
).replace("\n", newline) + original_body
start2 = text.index("    if selected_parameter is not None:")
end2 = text.index("for tree in seen.values():", start2)
old2 = text[start2:end2]
split = old2.index("        assert len(args) == 2")
prefix = old2[:split]
risk_tail = newline.join("    " + line for line in old2[split:].splitlines()) + newline
new2 = prefix + (
    "        if selected_parameter == 'producer_method':\n"
    f"            assert name == {name!r} and parts[-1] == {function!r}\n"
    "            assert len(args) == 2 and isinstance(args[0], ast.Constant) and args[0].value == 'target'\n"
    "            assert ast.literal_eval(args[1]) == ['runtime_method', 'producer_method', 'owner_pointer']\n"
    "            literal_parameter_inputs[selector] = {'parameter': 'target', 'literal_values': ['runtime_method', 'producer_method', 'owner_pointer'], 'selected_id': 'producer_method'}\n"
    "        else:\n"
).replace("\n", newline) + risk_tail
assert text.count(old1) == text.count(old2) == 1
current = text.replace(old1, new1, 1).replace(old2, new2, 1)
compile(ast.parse(current), str(target), "exec")
inverse = current.replace(new2, old2, 1).replace(new1, old1, 1)
assert inverse.encode("utf-8") == raw and source.read_bytes() == raw
assert not E.exists() and not target.exists()
E.mkdir()
target.write_bytes(current.encode("utf-8"))
(E / "ORIGINAL_ADAPTER.py").write_bytes(raw)
(E / "SELECTORS.json").write_bytes((json.dumps(selectors, indent=2) + "\n").encode("utf-8"))
proof = {"status": "PREPARED_AST_COMPILE_ONLY_NO_EXECUTION_OR_HEAD_PG_READINESS", "original_adapter_sha256": sha(raw),
         "adapter_sha256": sha(target.read_bytes()), "whole_byte_inverse_exact": True,
         "changes": "Two exact parameter-dispatch/validation blocks only; extra exception exactly producer_method nativecase and repaired3a11 source; original risk[schedule] guard remains unchanged",
         "canonical3da_845_unchanged": True, "case_count": 4, "failed2_passed_not_selected": True,
         "baseline_actual_result_sha256": sha(baseline_raw), "repaired_checkpoint_sha256": sha(cp_raw),
         "repaired_source_sha256": sha(repaired), "selected_parameter": "producer_method", "param_name": "target",
         "literal_parameter_values": ["runtime_method", "producer_method", "owner_pointer"], "custom_ids": False,
         "selectors_sha256": sha((E / "SELECTORS.json").read_bytes()),
         "execution_barrier": "Root exact repaired source H/T and GREEN matching original pre-gate required; no run by preparation"}
(E / "PREPARATION.json").write_bytes((json.dumps(proof, indent=2) + "\n").encode("utf-8"))
print(json.dumps({"adapter_sha256": proof["adapter_sha256"], "selectors_sha256": proof["selectors_sha256"],
                  "preparation_sha256": sha((E / "PREPARATION.json").read_bytes()), "cases": 4}))
