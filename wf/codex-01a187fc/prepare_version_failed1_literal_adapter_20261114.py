"""Derive only a literal failed-parameter guard; original test runner unchanged."""
import ast
import hashlib
import json
from pathlib import Path

R = Path("C:/Users/NSDAA/CRYPTO")
V = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/version-runtime-next-v1"
E = V / "actual-failed1-literal-adapter-v1"
E.mkdir(parents=True, exist_ok=False)
base = R / "_wf/codex-01a187fc/run_image_failed2_bounded_20261113.py"
target = R / "_wf/codex-01a187fc/run_version_actual_failed1_bounded_20261114.py"
assert not target.exists()
sha = lambda raw: hashlib.sha256(raw).hexdigest()
raw = base.read_bytes()
assert sha(raw) == "4ce1e3f0cf929456486fb5bff15c664ef193184faede25755cdb9308655b63c2"
text = raw.decode("utf-8")
old1 = """        parameter = re.fullmatch(r'([A-Za-z_][A-Za-z0-9_]*)\\[(schedule)\\]', parts[-1])
        assert parameter is not None and len(parts) == 2
        assert name == 'tests/unit/risk/test_market_source_quality_copy.py'
        assert parameter.group(1) == 'test_actual_owned_fresh_annotations_match_full_hints_and_avoid_repeated_resolution'
        parts[-1], selected_parameter = parameter.group(1), parameter.group(2)
"""
new1 = """        if name == 'tests/unit/domain/test_brain_records_installation.py':
            assert len(parts) == 2
            assert parts[-1] == 'test_retained_source_rechecks_strict_native_structure_and_relations[row-measured_mono_ns-1001]'
            parts[-1], selected_parameter = 'test_retained_source_rechecks_strict_native_structure_and_relations', 'row-measured_mono_ns-1001'
        else:
            parameter = re.fullmatch(r'([A-Za-z_][A-Za-z0-9_]*)\\[(schedule)\\]', parts[-1])
            assert parameter is not None and len(parts) == 2
            assert name == 'tests/unit/risk/test_market_source_quality_copy.py'
            assert parameter.group(1) == 'test_actual_owned_fresh_annotations_match_full_hints_and_avoid_repeated_resolution'
            parts[-1], selected_parameter = parameter.group(1), parameter.group(2)
"""
old2 = """        assert len(args) == 2 and isinstance(args[0], ast.Constant) and args[0].value == 'row'
        assert ast.literal_eval(args[1]) == ['instrument', 'schedule']
        literal_parameter_inputs[selector] = {'parameter': 'row', 'literal_values': ['instrument', 'schedule'], 'selected_id': selected_parameter}
"""
new2 = """        if selected_parameter == 'row-measured_mono_ns-1001':
            assert len(args) == 2 and ast.literal_eval(args[0]) == ('section', 'field', 'value')
            assert sha(ast.dump(decorators[0]).encode('utf-8')) == 'b9045e427e97a18e93e8dd321d73c7cfb8fafd8a0b76d2c95faf6db03459d541'
            rows = ast.literal_eval(args[1])
            assert len(rows) == 16 and sum(type(row) is tuple and row == ('row', 'measured_mono_ns', 1001) and type(row[2]) is int for row in rows) == 1
            failed = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/version-runtime-next-v1/remaining153-affected-preparation-v1/DIAG-P6-VERSION-REMAINING153-A/ROOT_ACTUAL_RESULT.json'
            assert sha(failed.read_bytes()) == 'e7f468d028465d5156a70f5a7f57b1873e616a046768f9b1b88d6ce3be2cab54'
            literal_parameter_inputs[selector] = {'parameters': ['section', 'field', 'value'], 'literal_rows': 16, 'selected_tuple': ['row', 'measured_mono_ns', 1001], 'selected_id': selected_parameter, 'original_failed_result_sha256': sha(failed.read_bytes())}
        else:
            assert len(args) == 2 and isinstance(args[0], ast.Constant) and args[0].value == 'row'
            assert ast.literal_eval(args[1]) == ['instrument', 'schedule']
            literal_parameter_inputs[selector] = {'parameter': 'row', 'literal_values': ['instrument', 'schedule'], 'selected_id': selected_parameter}
"""
assert text.count(old1) == text.count(old2) == 1
derived = text.replace(old1, new1, 1).replace(old2, new2, 1)
assert derived.replace(new1, old1, 1).replace(new2, old2, 1).encode("utf-8") == raw
compile(derived, str(target), "exec")
target.write_text(derived, encoding="utf-8", newline="\n")
for path, pin in ((R / "_wf/claude-85437152/pregate.py", "3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7"), (R / "_wf/claude-85437152/run_with_receipt.py", "845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db")):
    assert sha(path.read_bytes()) == pin
(E / "DERIVATION.json").write_text(json.dumps({"status": "GUARD_ONLY_COMPILED_NOT_RUN", "base_sha256": sha(raw), "derived_sha256": sha(target.read_bytes()), "inverse_guard2_exact": True, "only_new_parameter": "row-measured_mono_ns-1001", "strict_original_decorator_AST": "b9045e427e97a18e93e8dd321d73c7cfb8fafd8a0b76d2c95faf6db03459d541", "original_actual_failure": "e7f468d028465d5156a70f5a7f57b1873e616a046768f9b1b88d6ce3be2cab54", "original_tools_scope_base_timeouts_command_unchanged": True, "requires_current_fixed_source_and_original_PG_before_execution": True, "runtime_credit": False}, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({"adapter": str(target), "sha256": sha(target.read_bytes()), "status": "GUARD_ONLY_NOT_RUN"}))
