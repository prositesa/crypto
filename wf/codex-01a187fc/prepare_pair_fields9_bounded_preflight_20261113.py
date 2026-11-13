"""Add only the measured frozen fields9 literal parameter to the host preflight."""
from pathlib import Path
import ast
import hashlib
import json

R = Path("C:/Users/NSDAA/CRYPTO")
E = R / ".cache/p6-full-closure/early-portal-20261113/pairing-author-v1/float-fixture-repair-v1"
preflight = E / "PARAMETER_LITERAL_PREFLIGHT.json"
assert hashlib.sha256(preflight.read_bytes()).hexdigest() == "aa583c629af262d49630509339bf121a5c008a716dfe66ed75e5682797f63f00"
original = R / "_wf/codex-01a187fc/run_image_failed2_bounded_20261113.py"
raw = original.read_bytes()
text = raw.decode("utf-8")
old = """        parameter = re.fullmatch(r'([A-Za-z_][A-Za-z0-9_]*)\\[(schedule)\\]', parts[-1])
        assert parameter is not None and len(parts) == 2
        assert name == 'tests/unit/risk/test_market_source_quality_copy.py'
        assert parameter.group(1) == 'test_actual_owned_fresh_annotations_match_full_hints_and_avoid_repeated_resolution'
        parts[-1], selected_parameter = parameter.group(1), parameter.group(2)
"""
new = """        parameter = re.fullmatch(r'([A-Za-z_][A-Za-z0-9_]*)\\[(schedule|fields9)\\]', parts[-1])
        assert parameter is not None and len(parts) == 2
        if parameter.group(2) == 'fields9':
            assert name == 'tests/unit/domain/test_portal_pairing_wire.py'
            assert parameter.group(1) == 'test_foreign_authority_and_non_native_inputs_are_data_free_refusals'
            assert sha((F / name).read_bytes()) == '4d3a0a1efe682f8c831a400eb98c1748203696d832389546dab1ddabb95bc55a'
        else:
            assert name == 'tests/unit/risk/test_market_source_quality_copy.py'
            assert parameter.group(1) == 'test_actual_owned_fresh_annotations_match_full_hints_and_avoid_repeated_resolution'
        parts[-1], selected_parameter = parameter.group(1), parameter.group(2)
"""
old_validation = """        assert len(args) == 2 and isinstance(args[0], ast.Constant) and args[0].value == 'row'
        assert ast.literal_eval(args[1]) == ['instrument', 'schedule']
        literal_parameter_inputs[selector] = {'parameter': 'row', 'literal_values': ['instrument', 'schedule'], 'selected_id': selected_parameter}
"""
new_validation = """        if selected_parameter == 'fields9':
            assert len(args) == 2 and isinstance(args[0], ast.Constant) and args[0].value == 'fields'
            assert isinstance(args[1], (ast.List, ast.Tuple)) and len(args[1].elts) == 12
            assert sha(ast.dump(args[1], include_attributes=False).encode('utf-8')) == 'a5174ae8ca7710c2ecd2b7d43c7afa732dd1d86b483ec158ec0eac107b94afe7'
            payload = ast.literal_eval(args[1].elts[9])
            assert type(payload) is dict and set(payload) == {'v', 'verb'}
            assert type(payload['v']) is float and payload['v'] == 1.0 and payload['verb'] == 'pair'
            literal_parameter_inputs[selector] = {'parameter': 'fields', 'literal_count': 12, 'index': 9, 'selected_id': 'fields9', 'native_v_type': 'float', 'payload': payload, 'table_AST_sha256': sha(ast.dump(args[1], include_attributes=False).encode('utf-8'))}
        else:
            assert len(args) == 2 and isinstance(args[0], ast.Constant) and args[0].value == 'row'
            assert ast.literal_eval(args[1]) == ['instrument', 'schedule']
            literal_parameter_inputs[selector] = {'parameter': 'row', 'literal_values': ['instrument', 'schedule'], 'selected_id': selected_parameter}
"""
changes = [(old, new), (old_validation, new_validation)]
for before, after in changes:
    assert text.count(before) == 1, "Exact original preflight fragment absent"
    text = text.replace(before, after, 1)
ast.parse(text)
destination = R / "_wf/codex-01a187fc/run_pair_fields9_bounded_20261113.py"
assert not destination.exists()
destination.write_text(text, encoding="utf-8", newline="\n")
inverse = text
for before, after in reversed(changes):
    assert inverse.count(after) == 1
    inverse = inverse.replace(after, before, 1)
assert inverse.encode("utf-8") == raw
(E / "ROOT_FIELDS9_PREFLIGHT_ORCHESTRATION.json").write_text(json.dumps({
    "original_sha256": hashlib.sha256(raw).hexdigest(),
    "current_sha256": hashlib.sha256(destination.read_bytes()).hexdigest(),
    "inverse_byte_exact": True, "canonical845_unchanged": True,
    "changes": "Only exact measured fields9 on frozen4d3 file/12rowASTa517/nativefloatv1.0; original schedule parameter and all archive/source checks retained",
    "scope": "Host selector literal validation only; no gate/tool/decoder/payload waiver",
    "not_executed_here": True
}, indent=2) + "\n", encoding="utf-8", newline="\n")
selector_path = E / "FAILED_FIELDS9_ONLY_SELECTORS.json"
assert not selector_path.exists()
selector_path.write_text(json.dumps([json.loads(preflight.read_bytes())["failed_only_selector"]], indent=2) + "\n",
    encoding="utf-8", newline="\n")
print("PAIR_FIELDS9_LITERAL_ONLY_PREFLIGHT_PREPARED")
