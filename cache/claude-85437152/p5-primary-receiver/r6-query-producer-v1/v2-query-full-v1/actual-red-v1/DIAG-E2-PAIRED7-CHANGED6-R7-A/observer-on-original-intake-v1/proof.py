"""Exact one-function diagnostic inverse/projection. No product imports/run."""
from pathlib import Path
from collections import Counter
import ast
import copy
import difflib
import hashlib
import json

e = Path(__file__).parent
w = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_716d3a0b-6d1-1")
name = "tests/unit/service/test_native_paper_primary_observed.py"
subject = "_prepare_original_primary_for_source_error"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
dump = lambda node: ast.dump(node, include_attributes=False)
old_raw, new_raw = (e / "original" / name).read_bytes(), (e / "candidate" / name).read_bytes()
assert sha(old_raw) == "8a3d3963e5c795f8381dac3cd33e2ccdb67a6d429b3f6247384bbf30ee018755"
assert (w / name).read_bytes() == old_raw
old, new = old_raw.decode("utf-8"), new_raw.decode("utf-8")
a, b = ast.parse(old), ast.parse(new)
compile(b, name, "exec")
af = next(node for node in a.body if isinstance(node, ast.AsyncFunctionDef) and node.name == subject)
bf = next(node for node in b.body if isinstance(node, ast.AsyncFunctionDef) and node.name == subject)
assert af.end_lineno is not None and bf.end_lineno is not None
al, bl = old.splitlines(keepends=True), new.splitlines(keepends=True)
assert al[:af.lineno-1] == bl[:bf.lineno-1] and al[af.end_lineno:] == bl[bf.end_lineno:]
restored = "".join(bl[:bf.lineno-1] + al[af.lineno-1:af.end_lineno] + bl[bf.end_lineno:]).encode("utf-8")
assert restored == old_raw
aa = ast.Module(body=[node for node in a.body if node is not af], type_ignores=[])
bb = ast.Module(body=[node for node in b.body if node is not bf], type_ignores=[])
assert dump(aa) == dump(bb)
projected = copy.deepcopy(bf)
imports = [node for node in projected.body if isinstance(node, ast.ImportFrom)]
assert len(imports) == 1 and imports[0].module == "tests.unit.service"
assert [(item.name, item.asname) for item in imports[0].names] == [("test_native_paper_primary_effect_receiver", "diagnostics")]
assert projected.body.index(imports[0]) == 3  # Original/Case/Deadline happen first, unchanged.
assert [dump(node) for node in projected.body[:3]] == [dump(node) for node in af.body[:3]]
projected.body.remove(imports[0])
wrappers = [node for node in projected.body if isinstance(node, ast.With)]
assert len(wrappers) == 1 and len(wrappers[0].body) == 1
wrapper = wrappers[0]
assert dump(wrapper.items[0].context_expr) == dump(ast.parse("diagnostics._observe_original_evaluate_fault()", mode="eval").body)
assert len(wrapper.items) == 1 and wrapper.items[0].optional_vars is None
index = projected.body.index(wrapper)
projected.body[index:index+1] = wrapper.body
assert dump(projected) == dump(af)
assert Counter(dump(node) for node in ast.walk(af) if isinstance(node, ast.Assert)) == Counter(dump(node) for node in ast.walk(bf) if isinstance(node, ast.Assert))
observer_name = "tests/unit/service/test_native_paper_primary_effect_receiver.py"
observer_raw = (w / observer_name).read_bytes()
assert sha(observer_raw) == "227e9346e476a5df78ae7617752897dadaaea170455904b066f98d5017dcfeba"
observer_fn = next(node for node in ast.parse(observer_raw.decode("utf-8")).body if isinstance(node, ast.FunctionDef) and node.name == "_observe_original_evaluate_fault")
proof = {
    "owner": "/root/recovery_source", "logical": name, "only_function": subject,
    "original_sha256": sha(old_raw), "candidate_sha256": sha(new_raw),
    "whole_module_byte_inverse": sha(restored), "outside_function_RAW_and_AST_exact": True,
    "projection_exact_original_entire_function_AST": True,
    "projection_removed_only": "One runtime-local import AFTER original deadline sample; one existing diagnostic with-wrapper around unchanged original intake.evaluate assignment.",
    "all_original_arguments_assertions_deadline_settings_and_return_exact": True,
    "no_added_clock_reads_or_new_deadline": True,
    "observer": {"path": observer_name, "sha256": sha(observer_raw), "AST_sha256": sha(dump(observer_fn).encode())},
    "monitoring_reuse": "Existing PY_START original fixedRisk._evaluate_fault code, current sys.exception + bounded trace8x16 and original funding scalar predicates, source error rethrow/mask/tool retirement unchanged; no new monitoring helper or API.",
    "literal_target": "tests/unit/store/test_paper_primary_effect_completion_v2_full.py::test_actual_query_v2_same_full_visibility_rollback_and_retirement[commit]",
    "runtime": "UNRUN_PENDING_LINUX", "diagnostic_is_not_acceptance": True,
}
(e / "PROOF.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
(e / "DIAGNOSTIC.patch").write_text("".join(difflib.unified_diff(al, bl, fromfile="a/"+name, tofile="b/"+name, n=8)), encoding="utf-8", newline="\n")
print(json.dumps({"candidate": sha(new_raw), "proof": sha((e / "PROOF.json").read_bytes()), "patch": sha((e / "DIAGNOSTIC.patch").read_bytes())}))
