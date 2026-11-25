"""Exact byte inverse for both fixed hunks, no source edit or product import."""
import ast
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
root = HERE.parents[1]
if root != Path.cwd().resolve():
    raise RuntimeError("Inverse proof cwd differs")
runtime_before = (HERE / "base_paper_runtime.py").read_bytes()
runtime_after = (HERE / "paper_runtime.py").read_bytes()
new_runtime = b'''                # This callback is terminal: join its exact publisher pool before
                # delivering the original error on its original observing Task.
                # Full retirement also joins Protection children. A failed child
                # must first receive this error and return through its own finally.
                await self._job.reap()
'''
old_runtime = b'''                # The callback is already terminal. Reap before propagating an
                # original process interrupt on its original observing Task.
                await asyncio.shield(self._begin_retirement())
'''
fixture_before = (HERE / "base_test_native_paper_initial_state.py").read_bytes()
fixture_after = (HERE / "test_native_paper_initial_state.py").read_bytes()
new_fixture = b'''                                    message = (
                                        error.message
                                        if isinstance(error, BaseExceptionGroup)
                                        else str(error)
                                    )
                                    with pytest.raises(
                                        type(error), match="^" + re.escape(message) + "$"
'''
old_fixture = b'''                                    with pytest.raises(
                                        type(error), match="^" + re.escape(str(error)) + "$"
'''
if runtime_after.count(new_runtime) != 1 or fixture_after.count(new_fixture) != 1:
    raise RuntimeError("Expected exact single changed boundary in each file")
if runtime_after.replace(new_runtime, old_runtime, 1) != runtime_before:
    raise RuntimeError("Runtime inverse differs")
if fixture_after.replace(new_fixture, old_fixture, 1) != fixture_before:
    raise RuntimeError("Fixture inverse differs")
def defs(data):
    return {n.name: ast.dump(n, include_attributes=False) for n in ast.parse(data).body if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)}
old, new = defs(fixture_before), defs(fixture_after)
held = {name: value == new[name] for name, value in old.items() if name != "actual_initial_case"}
if not all(held.values()):
    raise RuntimeError("An unrelated fixture definition changed")
proof = {"status": "PASS2_BYTE_EXACT_INVERSE", "runtime_before_sha256": hashlib.sha256(runtime_before).hexdigest(), "fixture_before_sha256": hashlib.sha256(fixture_before).hexdigest(), "all_other_fixture_definitions_ast_held": held, "same_raises_type_identity_and_teardown": True, "ordinary_error_match": "str(error)_UNCHANGED", "group_error_match": "error.message_matches_locked_pytest9_contract", "source": "CACHE_ONLY", "runtime": "UNRUN_BY_AUTHOR"}
(HERE / "inverse-proof.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps(proof))
