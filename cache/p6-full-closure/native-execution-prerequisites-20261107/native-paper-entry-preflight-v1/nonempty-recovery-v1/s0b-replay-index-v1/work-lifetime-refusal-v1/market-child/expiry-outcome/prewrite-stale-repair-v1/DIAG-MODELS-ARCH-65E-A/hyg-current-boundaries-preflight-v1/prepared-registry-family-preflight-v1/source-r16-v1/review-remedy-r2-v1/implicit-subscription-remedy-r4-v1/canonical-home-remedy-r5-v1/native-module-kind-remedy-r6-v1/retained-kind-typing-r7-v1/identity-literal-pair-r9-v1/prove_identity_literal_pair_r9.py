from pathlib import Path
import ast
import copy
import hashlib
import json

D = Path(__file__).parent
R7 = D.parent
R8 = R7 / "expected-kind-local-r8-v1/intrinsic-expected-kind-v2"

def dump(node):
    return ast.dump(node, include_attributes=False)

def expression(text):
    return ast.parse(text, mode="eval").body

def sha(data):
    return hashlib.sha256(data).hexdigest()

def save(name, value):
    data = (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    with (D / name).open("xb") as handle:
        handle.write(data)
    return sha(data)

class Undo(ast.NodeTransformer):
    def __init__(self):
        self.counts = {"pair": 0, "scalar": 0, "module_kind": 0, "function_kind": 0, "carrier_kind": 0, "last_call": 0}

    def visit_AnnAssign(self, node):
        if isinstance(node.target, ast.Name) and node.target.id in {"native_kinds", "native_metaclass"}:
            if node.target.id == "native_kinds":
                assert dump(node.annotation) == dump(expression("tuple[object, object]"))
                assert dump(node.value) == dump(expression("(().__class__.__class__, (lambda: None).__class__)"))
                self.counts["pair"] += 1
            else:
                assert dump(node.annotation) == dump(expression("object"))
                assert dump(node.value) == dump(expression("().__class__.__class__"))
                self.counts["scalar"] += 1
            return None
        return self.generic_visit(node)

    def visit_Compare(self, node):
        if dump(node) == dump(expression("native_type(module_kind) is not native_kinds[0]")):
            self.counts["module_kind"] += 1
            return expression("native_type(module_kind) is not native_type(native_type)")
        if dump(node) == dump(expression("kind(surface.cls) is not native_metaclass")):
            self.counts["carrier_kind"] += 1
            return expression("kind(surface.cls) is not kind(kind)")
        return self.generic_visit(node)

    def visit_NamedExpr(self, node):
        if dump(node) == dump(expression("(native_function := native_kinds[1])")):
            self.counts["function_kind"] += 1
            return expression("(native_function := (lambda: None).__class__)")
        return self.generic_visit(node)

    def visit_If(self, node):
        node = self.generic_visit(node)
        if isinstance(node.test, ast.BoolOp) and dump(node.test.values[-1]) == dump(expression("(registry_current(), False)[1]")):
            self.counts["last_call"] += 1
            node.test.values.pop()
            return [node, ast.Expr(value=expression("registry_current()"))]
        return node

def prefix_map(tree):
    parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    grouped = {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.If):
            continue
        module = any(isinstance(item, ast.NamedExpr) and isinstance(item.target, ast.Name) and item.target.id == "module_kind" for item in ast.walk(node.test))
        carrier = any(isinstance(item, ast.Call) and isinstance(item.func, ast.Name) and item.func.id == "kind" and len(item.args) == 1 and ast.unparse(item.args[0]) == "surface.cls" for item in ast.walk(node.test))
        if not (module or carrier):
            continue
        parent = parents[node]
        names = []
        while parent is not None:
            if isinstance(parent, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                names.append(parent.name)
            parent = parents.get(parent)
        key = tuple(reversed(names))
        grouped.setdefault(key, []).append(node)
    return {(key, index): node for key, nodes in grouped.items() for index, node in enumerate(sorted(nodes, key=lambda item: item.lineno))}

def raw_inverse(current, original):
    tree = ast.parse(current)
    old_tree = ast.parse(original)
    lines = current.splitlines(keepends=True)
    old_lines = original.splitlines(keepends=True)
    new_prefixes, old_prefixes = prefix_map(tree), prefix_map(old_tree)
    assert new_prefixes.keys() == old_prefixes.keys()
    edits = []
    for key, node in new_prefixes.items():
        before = old_prefixes[key]
        replacement = old_lines[before.lineno - 1:before.end_lineno]
        if isinstance(node.test, ast.BoolOp) and dump(node.test.values[-1]) == dump(expression("(registry_current(), False)[1]")):
            assert old_lines[before.end_lineno].strip() == "registry_current()"
            replacement += old_lines[before.end_lineno:before.end_lineno + 1]
        edits.append((node.lineno - 1, node.end_lineno, replacement))
    for node in ast.walk(tree):
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id in {"native_kinds", "native_metaclass"}:
            edits.append((node.lineno - 1, node.end_lineno, []))
    for start, end, replacement in sorted(edits, reverse=True):
        lines[start:end] = replacement
    assert "".join(lines) == original, "whole RAW outside exact new prefixes/declarations must match"
    return len(edits)

def call_order_control():
    cases = []
    for mode in ("ordinary", "first_refusal", "verifier_refusal", "verifier_raises", "registry_raises", "ignored_truthful_return"):
        primary = RuntimeError("exact model first cause")
        refusal = RuntimeError("exact model refusal")
        observed = []
        bool_calls = []
        class ReturnData:
            def __bool__(self):
                bool_calls.append(mode)
                raise RuntimeError("MODEL return truth must not be consumed")
        for revised in (False, True):
            trace = []
            def first():
                trace.append("first-auth")
                return mode == "first_refusal"
            def verifier():
                trace.append("last-original-verifier")
                if mode == "verifier_raises":
                    raise primary
                return mode == "verifier_refusal"
            def current():
                trace.append("registry-current")
                if mode == "registry_raises":
                    raise primary
                return ReturnData() if mode == "ignored_truthful_return" else None
            error = None
            try:
                if revised:
                    if first() or verifier() or (current(), False)[1]:
                        raise refusal
                else:
                    if first() or verifier():
                        raise refusal
                    current()
                trace.append("original-body-entry")
            except RuntimeError as caught:
                error = caught
            observed.append((trace, error))
        assert observed[0][0] == observed[1][0]
        assert observed[0][1] is observed[1][1]
        assert not bool_calls
        assert observed[0][0].count("registry-current") == (0 if mode in {"first_refusal", "verifier_refusal", "verifier_raises"} else 1)
        cases.append({"mode": mode, "trace": observed[0][0], "same_primary_object": True, "return_bool_calls": 0, "scope": "PURE stdlib syntactic control only, no Source/custody/runtime authority"})
    return cases

def main():
    freeze_bytes = (R8 / "SOURCE_FREEZE_R8_PRETYPE.json").read_bytes()
    assert sha(freeze_bytes) == "0d9a53a80f00f8c8d3d719b82386fb940013b10401185186cc6068ba28ffa6ba"
    freeze = json.loads(freeze_bytes.decode("utf-8"))
    rows = []
    totals = {key: 0 for key in Undo().counts}
    for row in freeze["files"]:
        logical = row["logical"]
        old_bytes = Path(row["immutable_path"]).read_bytes()
        new_bytes = (D / "candidate" / logical).read_bytes()
        assert sha(old_bytes) == row["sha256"]
        old, current = old_bytes.decode("utf-8"), new_bytes.decode("utf-8")
        undo = Undo()
        inverse = undo.visit(ast.parse(current))
        assert dump(inverse) == dump(ast.parse(old)), (logical, "complete AST inverse")
        changes = raw_inverse(current, old)
        compile(current, logical, "exec")
        for key, count in undo.counts.items():
            totals[key] += count
        rows.append({"logical": logical, "old_sha256": sha(old_bytes), "new_sha256": sha(new_bytes), "complete_RAW_AST_inverse_outside_exact_NEW_sites": True, "new_site_edits": changes, "counts": undo.counts})
    assert totals == {"pair": 9, "scalar": 1, "module_kind": 11, "function_kind": 11, "carrier_kind": 1, "last_call": 1}
    controls = call_order_control()
    control_sha = save("R9_STDLIB_CALL_ORDER_CONTROL.json", {"status": "PASS_PURE_STDLIB_ONLY_NOT_PRODUCT_ACCEPTANCE", "cases": controls, "actual_Source_imported_or_executed": False})
    result = {"status": "PASS_COMPLETE_NEW_SITE_RAW_AST_INVERSE_AND_MODEL_CALL_ORDER", "rows": rows, "totals": totals, "compiler_proof": "85a8b773e0cae001161ec88a36dcfdf9083e093942b35832f4380b22d4ade9e3 exact identity-only object literals/tuple passed no unreachable", "fresh_local_values": "tuple constructed by trusted entryCode from exact literal native type and fresh lambda class; no captured/caller candidate tuple, no foreign getter or callback; native type first IS-auth remains exact", "one_moved_call": "ONLY first standalone registry_current in hot asyncgen moved to LAST OR arm AFTER all previous original auth/verifier checks; once/same error/original body-entry order. Other current calls untouched.", "pure_control_sha256": control_sha, "script_sha256": sha(Path(__file__).read_bytes()), "ABI": "Surface4/row3/EngineMetadata2/callbackfree weakpair2/origin2/Native9-10-4-8 unchanged", "native": "D877/four classifiernames byteexact; ownership recovery_source", "tests": "both testfiles byteexactR8/R7; all62 cases unchanged; runtimeUNRUN", "runtime": "UNRUN_PENDING_LINUX", "typing": "HOLD_ROOT_RELEASE_FAILED2_ONLY_NEXT_ALL5_OVERLAYS", "review": "full integrated source debt retained; no Source/phase acceptance"}
    proof_sha = save("R9_FINAL_SCOPE_PROOF.json", result)
    print(json.dumps({"status": result["status"], "proof_sha256": proof_sha, "control_sha256": control_sha, "totals": totals, "script_sha256": result["script_sha256"]}))

if __name__ == "__main__":
    main()
