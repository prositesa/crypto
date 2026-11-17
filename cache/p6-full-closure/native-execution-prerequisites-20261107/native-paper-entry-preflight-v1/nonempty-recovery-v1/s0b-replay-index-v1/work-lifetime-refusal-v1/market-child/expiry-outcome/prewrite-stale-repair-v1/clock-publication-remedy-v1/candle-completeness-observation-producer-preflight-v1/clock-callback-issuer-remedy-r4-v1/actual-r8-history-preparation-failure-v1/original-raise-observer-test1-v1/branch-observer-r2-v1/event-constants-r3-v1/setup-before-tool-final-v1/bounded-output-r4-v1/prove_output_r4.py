"""Only AST/byte proofs for the one-line diagnostic output; no product/test import."""
from pathlib import Path
import ast
import base64
import difflib
import hashlib
import json

R = Path(r"\\?\C:\Users\NSDAA\CRYPTO")
W = R / ".claude/worktrees/wf_716d3a0b-6d1-1"
E = Path(__file__).parent
L = "tests/unit/ctl/test_stage_a_wiring.py"
EXPECTED = "24f5528f42e64967fa2f2acfefd8ecc728342b743bc71a754c75367934ddc89d"
LEASE = "fb415a701bbe86a2284b15865b71ee95872e97ccddf339e135970dfd29e6db03"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def saved(name, value):
    path = E / name
    assert not path.exists(), path
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
    return {"path": str(path), "sha256": sha(path.read_bytes())}


def dump(node):
    return ast.dump(node, include_attributes=False)


def inverse(old, new):
    left, right = old.splitlines(keepends=True), new.splitlines(keepends=True)
    edits = []
    for tag, i, j, k, l in difflib.SequenceMatcher(None, left, right, autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        x, y = sum(map(len, left[:i])), sum(map(len, left[:j]))
        u, v = sum(map(len, right[:k])), sum(map(len, right[:l]))
        edits.append({"old_span": [x, y], "new_span": [u, v],
                      "old_b64": base64.b64encode(old[x:y]).decode(),
                      "new_b64": base64.b64encode(new[u:v]).decode()})
    restored = new
    for edit in reversed(edits):
        u, v = edit["new_span"]
        assert restored[u:v] == base64.b64decode(edit["new_b64"])
        restored = restored[:u] + base64.b64decode(edit["old_b64"]) + restored[v:]
    assert restored == old
    return edits


old = (E / "original" / L).read_bytes()
new = (E / "candidate" / L).read_bytes()
physical = (W / L).read_bytes()
assert sha(old) == sha(physical) == EXPECTED
before = sha(physical)
source = new.decode("utf-8")
import_old = "from contextlib import contextmanager\n"
import_new = "from contextlib import contextmanager, suppress\n"
prefix = "    emit = print\n    represent = repr\n    output_failure = suppress(BaseException)\n"
suffix = '        with output_failure:\n            emit("CANDLE_HISTORY_RAISE_ROWS", represent(rows))\n'
assert source.count(import_new) == source.count(prefix) == source.count(suffix) == 1
restored = source.replace(import_new, import_old).replace(prefix, "").replace(suffix, "")
assert restored.encode("utf-8") == old
assert dump(ast.parse(restored)) == dump(ast.parse(old))
a, b = ast.parse(old), ast.parse(new)
old_functions = {n.name: n for n in a.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
new_functions = {n.name: n for n in b.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
assert old_functions.keys() == new_functions.keys()
assert [n for n in old_functions if dump(old_functions[n]) != dump(new_functions[n])] == ["_original_history_raises"]
observer = new_functions["_original_history_raises"]
original_observer = old_functions["_original_history_raises"]
setup = [n for n in observer.body if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) and n.targets[0].id in {"emit", "represent", "output_failure"}]
assert [n.targets[0].id for n in setup] == ["emit", "represent", "output_failure"]
assert ast.unparse(setup[0].value) == "print"
assert ast.unparse(setup[1].value) == "repr"
assert ast.unparse(setup[2].value) == "suppress(BaseException)"
try_node = next(n for n in observer.body if isinstance(n, ast.Try))
old_try = next(n for n in original_observer.body if isinstance(n, ast.Try))
assert not try_node.handlers and not try_node.orelse
assert [dump(n) for n in try_node.body] == [dump(n) for n in old_try.body]
assert [dump(n) for n in try_node.finalbody[:-1]] == [dump(n) for n in old_try.finalbody]
output = try_node.finalbody[-1]
assert isinstance(output, ast.With) and ast.unparse(output.items[0].context_expr) == "output_failure"
assert len(output.body) == 1 and ast.unparse(output.body[0]) == "emit('CANDLE_HISTORY_RAISE_ROWS', represent(rows))"
assert isinstance(try_node.finalbody[-2], ast.Assert)
assert "monitor.free_tool_id(tool)" in [ast.unparse(n) for n in try_node.finalbody[:-1]]
assert not any(isinstance(n, ast.Await) for n in ast.walk(observer))
assert len([n for n in ast.walk(observer) if isinstance(n, ast.Yield)]) == 1
assert [dump(n) for n in ast.walk(original_observer) if isinstance(n, ast.Assert)] == [dump(n) for n in ast.walk(observer) if isinstance(n, ast.Assert)]
assert "len(rows) < 32" in ast.unparse(observer)
assert "len(local_events) < 8" in ast.unparse(observer)
assert dump(old_functions["_observed_original_history"]) == dump(new_functions["_observed_original_history"])
assert dump(old_functions["_world"]) == dump(new_functions["_world"])
compile(new, L, "exec", dont_inherit=True)
functions, cases = 0, 0
for name, node in old_functions.items():
    if not name.startswith("test_"):
        continue
    assert dump(node) == dump(new_functions[name])
    functions += 1
    count = 1
    for dec in node.decorator_list:
        if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) and dec.func.attr == "parametrize":
            names = ast.literal_eval(dec.args[0])
            names = [x.strip() for x in names.split(",")] if isinstance(names, str) else names
            assert "request" not in names
            count *= len(ast.literal_eval(dec.args[1]))
    cases += count
assert (functions, cases) == (47, 101)
selected = "test_native_stage_a_retains_original_candle_time_across_a_genuine_clock_publication"
assert selected in new_functions and not new_functions[selected].decorator_list
for token in (b"Any", b"cast(", b"noqa", b"type: ignore", b"fmt:"):
    assert old.count(token) == new.count(token)
static = json.loads((E / "STATIC3_RESULT.json").read_text(encoding="utf-8"))
assert len(static["rows"]) == 2 and all(row["exit"] == 0 and row["source_sha256"] == sha(new) for row in static["rows"])
patch = "".join(difflib.unified_diff(old.decode("utf-8").splitlines(True), source.splitlines(True), fromfile="a/" + L, tofile="b/" + L))
patch_path = E / "BOUNDED_OUTPUT_ONLY.patch"
assert not patch_path.exists()
patch_path.write_text(patch, encoding="utf-8", newline="\n")
selectors = saved("SELECTORS_AST_PREFLIGHT.json", {"source_sha256": sha(new), "selectors": [L + "::" + selected], "selected_function_count": 1, "selected_literal_case_count": 1, "reserved_request": 0, "all_47_original_test_AST_exact": True, "all_101_literal_cases_unchanged": True, "runtime": "UNRUN"})
proof = saved("OUTPUT_SCOPE_PROOF.json", {"status": "STATIC_SOURCE_ONLY", "old_R3": sha(old), "new_R4": sha(new), "whole_RAW_and_AST_inverse": True, "inverse_edits": inverse(old, new), "changed_scope": "one import + three pre-yield retained output locals + one post-restoration suppressed print", "all_other_module_AST_exact_after_inverse": True, "all_47_test_AST_and_101_cases": "EXACT", "subject_helper_and_world_AST": "EXACT", "old_observer_body_and_asserts": "EXACT except output setup and terminal emission", "output": {"marker": "CANDLE_HISTORY_RAISE_ROWS", "lines_per_history_await": 1, "max_rows": 32, "representation": "retained builtin repr(list) prints all primitive list rows without pytest truncation; strings escaped by repr", "order": "after original local/global masks, callbacks, free_tool and original restoration assertion", "failure": "suppress(BaseException) applies to emission alone; original subject exception propagates through unchanged contextmanager finally", "no_extra_subject_calls": True, "no_frame_clock_root_getter_reads": True}, "first_occurrence": "None unchanged; later sameCode branch conditional unchanged", "compile_only": True, "Mypy_runtime": "UNRUN", "prior_actual": {"R3_probe": "a1afb668ab9db808faa187a49142606d57db01b7d221266b0fa7f58ecad385c6", "output_limit": "a8c173faff27db9d98bd30afdfad38292f2cc36d64729ad2b50f06fd47e113e1", "18_arm_cause": "UNKNOWN"}})
delivery = E / "delivery" / L
assert not delivery.exists()
delivery.parent.mkdir(parents=True)
delivery.write_bytes(new)
assert (W / L).read_bytes() == physical
freeze = saved("SOURCE_FREEZE.json", {"status": "CACHE_ONLY_R4_OUTPUT_STATIC_PASS_ROOT_TYPE_RUNTIME_PENDING", "lease": LEASE, "base_R3_freeze": "3ed00c2cc254c7a4823e3f813a8fc806873429e621b5a4c280985dab32af07e0", "file": {"logical": L, "path": str(delivery), "sha256": sha(new), "physical_before": before}, "patch": {"path": str(patch_path), "sha256": sha(patch_path.read_bytes())}, "proof": proof, "selectors": selectors, "static": {"path": str(E / "STATIC3_RESULT.json"), "sha256": sha((E / "STATIC3_RESULT.json").read_bytes())}, "failures_preserved": ["STATIC1_RESULT.json", "STATIC2_RESULT.json", "STATIC1_REJECTED_TEST.py", "R3 actual failure and output-limit records"], "remaining": "Root review, one changed-target strict type, then separately authorized one diagnostic. No product repair or runtime qualification."})
print(json.dumps({"freeze": freeze, "source_sha256": sha(new), "patch": sha(patch_path.read_bytes()), "proof": proof, "selectors": selectors}, indent=2))
