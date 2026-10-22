"""Root-granted cache1 oracle correction; preserve all v1 bytes, no product execution."""

import ast
import copy
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
sha = lambda raw: hashlib.sha256(raw).hexdigest()
write = lambda path, value: path.write_bytes((json.dumps(value, indent=2) + "\n").encode())
grant = HERE / "test-expectation-repair-cache1-root-grant-v1.json"
assert sha(grant.read_bytes()) == "9a07cd3ac4ac843bd58175dae91eef323d0c70f2d5a7a09968692c1896c168e8"
pins = json.loads((HERE / "source-pins-final-v1.json").read_bytes())
assert len(pins) == 29
directory = HERE / "source-v2"
assert not directory.exists()
for relative, expected in pins.items():
    raw = (HERE / "source" / relative).read_bytes()
    assert sha(raw) == sha((HERE / "frozen-source-v1" / relative).read_bytes()) == expected
    target = directory / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
relative = "tests/unit/brain/test_prompt_binding.py"
original = (directory / relative).read_bytes()
before_text = original.decode()
old = 'error = refused(lambda: plan_for(bad, pack), "INPUT" if field == "purpose" else "CONTEXT")'
new = 'error = refused(lambda: plan_for(bad, pack), "INPUT")'
assert before_text.count(old) == 1
after_text = before_text.replace(old, new)
anchor = "from trader_domain.brain_grounding import GroundingContractError\n"
assert after_text.count(anchor) == 1
after_text = after_text.replace(anchor, anchor + "from trader_domain.brain_ids import pack_ref_of\n")
after_text += '''\n\ndef test_wire_valid_wrong_pack_pair_reaches_context_refusal_before_rendering(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    request, pack = originals()
    wrong_sha = "0" * 64
    assert wrong_sha != pack.content_sha256()
    tree = request.model_dump(mode="python", warnings="error")
    tree["pack_sha256"] = wrong_sha
    tree["pack_ref"] = pack_ref_of(wrong_sha)
    bad = BrainCallRequest.model_validate(tree, strict=True)
    assert type(bad) is BrainCallRequest
    assert bad.pack_sha256 == wrong_sha
    assert bad.pack_ref == pack_ref_of(wrong_sha)
    assert bad.pack_ref != pack.pack_ref
    rendered: list[EvidencePack] = []

    def forbidden_render(value: EvidencePack) -> bytes:
        rendered.append(value)
        raise AssertionError("a refused context must not reach the core renderer")

    monkeypatch.setattr(prompts, "pack_bytes", forbidden_render)
    refused(lambda: plan_for(bad, pack), "CONTEXT")
    assert rendered == []
'''
draft = after_text.encode()
(directory / relative).write_bytes(draft)
history = HERE / "test-repair-history/draft-v2" / relative
history.parent.mkdir(parents=True, exist_ok=True)
history.write_bytes(draft)
before, after = ast.parse(original), ast.parse(draft)
inverse = copy.deepcopy(after)
new_name = "test_wire_valid_wrong_pack_pair_reaches_context_refusal_before_rendering"
inverse.body = [node for node in inverse.body if not (isinstance(node, ast.FunctionDef) and node.name == new_name)
    and not (isinstance(node, ast.ImportFrom) and node.module == "trader_domain.brain_ids"
        and len(node.names) == 1 and node.names[0].name == "pack_ref_of" and node.names[0].asname is None)]
old_fn = next(node for node in before.body if isinstance(node, ast.FunctionDef) and node.name == "test_bad_template_context_is_not_silently_repaired_by_rendering")
new_fn = next(node for node in inverse.body if isinstance(node, ast.FunctionDef) and node.name == old_fn.name)
old_arg = next(node for node in ast.walk(old_fn) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "refused").args[1]
call = next(node for node in ast.walk(new_fn) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "refused")
assert ast.dump(call.args[1], include_attributes=False) == ast.dump(ast.Constant("INPUT"), include_attributes=False)
call.args[1] = copy.deepcopy(old_arg)
assert ast.dump(inverse, include_attributes=False) == ast.dump(before, include_attributes=False)
assert [ast.dump(node, include_attributes=False) for node in ast.walk(old_fn) if isinstance(node, ast.Assert)] == [ast.dump(node, include_attributes=False) for node in ast.walk(new_fn) if isinstance(node, ast.Assert)]
write(HERE / "test-repair-draft-inverse-proof-v1.json", {"status": "DRAFT_WHOLE_AST_INVERSE_EXACT_NO_RUNTIME",
    "grant_sha256": sha(grant.read_bytes()), "changed_path": relative, "original_sha256": sha(original),
    "draft_sha256": sha(draft), "old_module_inverse_exact": True, "old_assert_AST_exact": True,
    "only_changed_old_call_argument": {"before": ast.dump(old_arg, include_attributes=False), "after": "Constant(value='INPUT')"},
    "only_new_import": "original trader_domain.brain_ids.pack_ref_of", "only_new_function": new_name,
    "new_test_strict_wire_precondition_and_pre_render_refusal": True,
    "all_other28_bytes_exact": all(sha((directory / path).read_bytes()) == expected for path, expected in pins.items() if path != relative),
    "all_v1_source_frozen_runtime_inputs_unmodified": True,
    "test_forecast_only": {"prompt": 22, "output": 44, "total": 66}, "product_imports_collection_functional": 0})
print(json.dumps({"draft_sha256": sha(draft), "other28_exact": True, "whole_AST_inverse": True}))
