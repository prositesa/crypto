from pathlib import Path
import ast
import hashlib
import json

D = Path(__file__).parent
R7 = D.parent.parent

def sha(data):
    return hashlib.sha256(data).hexdigest()

def main():
    freeze_bytes = (R7 / "SOURCE_FREEZE_R7_PRETYPE.json").read_bytes()
    assert sha(freeze_bytes) == "4db36eb243ad6da8b63afd40e5d4a04988fdd4365f05e35beb67444c9b65e824"
    original = json.loads(freeze_bytes.decode("utf-8"))
    rows = []
    sites = []
    for row in original["files"]:
        logical = row["logical"]
        old_bytes = Path(row["immutable_path"]).read_bytes()
        current_bytes = (D / "candidate" / logical).read_bytes()
        assert sha(old_bytes) == row["sha256"]
        old = old_bytes.decode("utf-8")
        current = current_bytes.decode("utf-8")
        inverse = current.replace("native_type(module_kind) is not native_type(native_type)", "native_type(module_kind) is not ().__class__.__class__").replace("kind(surface.cls) is not kind(kind)", "kind(surface.cls) is not ().__class__.__class__")
        new_carrier = '        or "_prepared_original_carrier" not in surface.cls.__dict__\n        or surface.cls.__dict__["_prepared_original_carrier"] is not carrier\n'
        old_carrier = '        or surface.cls.__dict__.get("_prepared_original_carrier") is not carrier\n'
        if logical.endswith("paper_prepared.py"):
            assert inverse.count(new_carrier) == 1
            inverse = inverse.replace(new_carrier, old_carrier)
        assert inverse == old, (logical, "whole RAW inverse")
        assert ast.dump(ast.parse(inverse), include_attributes=False) == ast.dump(ast.parse(old), include_attributes=False)
        tree = ast.parse(current)
        compile(current, logical, "exec")
        parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
        for node in ast.walk(tree):
            if isinstance(node, ast.Compare) and ast.unparse(node.left) == "native_type(module_kind)" and len(node.comparators) == 1 and ast.unparse(node.comparators[0]) == "native_type(native_type)":
                parent = parents[node]
                while not isinstance(parent, ast.If):
                    parent = parents[parent]
                first = parent.test.values[0]
                assert isinstance(first, ast.Compare) and isinstance(first.left, ast.NamedExpr) and first.left.target.id == "native_type"
                assert isinstance(first.ops[0], ast.IsNot)
                assert ast.unparse(first.left.value) == "_PREPARED_NATIVE_TYPE"
                assert ast.unparse(first.comparators[0]) == "().__class__.__class__"
                sites.append({"logical": logical, "line": node.lineno, "same_retained_local_exact_literal_identity_before_any_native_call": True, "expected_operand_only_builtin_type_on_itself": True})
        if logical.endswith("paper_prepared.py"):
            carrier = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "_prepared_engine_carrier_current")
            kind = next(node for node in carrier.body if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == "kind")
            assert ast.unparse(kind.value) == "().__class__.__class__"
            assert current.count("kind(surface.cls) is not kind(kind)") == 1
            guard = next(node for node in carrier.body if isinstance(node, ast.If) and isinstance(node.test, ast.BoolOp) and ast.unparse(node.test.values[0]) == "not _prepared_is_method(carrier)")
            assert ast.unparse(guard.test.values[1]) == "'_prepared_original_carrier' not in surface.cls.__dict__"
            assert ast.unparse(guard.test.values[2]) == "surface.cls.__dict__['_prepared_original_carrier'] is not carrier"
        rows.append({"logical": logical, "old_sha256": row["sha256"], "new_sha256": sha(current_bytes), "changed": old_bytes != current_bytes, "whole_RAW_and_AST_inverse": True})
    assert len(sites) == 11
    assert sum(row["changed"] for row in rows) == 2
    native = next(row for row in rows if row["logical"].endswith("/native_paper.py"))
    assert native["new_sha256"] == native["old_sha256"] == "d8770d6a7096fdf53cc9b7996602a65bdc865718e88ff802c5ca26e9d8e56beb"
    static = json.loads((D / "R8_STATIC2_RESULT.json").read_text(encoding="utf-8"))
    assert static["status"] == "PASS" and static["source_identity"] is True
    result = {"status": "PASS_BOUNDED_SOURCE_STATIC_PROOF_ONLY", "rows": rows, "same_retained_local_intrinsic_sites11": sites, "carrier_native_kind": "fresh local literal native type; kind(kind) only native builtin itself", "carrier_keypresence": "same native classdict/same key identity; absent orNone still original refusal before attrs; retained original MethodType check first", "semantic_basis": "one-argument builtin type(type) IS type; only exact literal-identity-authenticated native_type local is consumed. No foreign callback/getter/captured expected-kind nomination.", "all_other_RAW_and_AST": "exact R7 after only enumerated expected-kind expression and native classdict presence refinement", "guard_tails_native_module_kind_and_canonical_root": "unchanged R7; no predicate/removal/reorder/ABI/debt/lifetime/timeout or grant", "ABI": "Surface4/row3/EngineMetadata2/callbackfree weakpair2/origin2/Native9-10-4-8 unchanged", "classifier4_names": "byteexact Native d877; sourceownership transferred to recovery_source", "R7_scope_proof_reused": "9096a40b9d50fd0ef0353c8005967aa78fb3bcb6cb2eccec197a37ccbc481b94", "R7_RED30_retained": "62c6b953baba086e6a36b6d701af5e3e82df8ded203dbed3fa605a5f74fa5009", "R8_static1_RED1_retained": "0969409866111e813b1007e8075d76f42c6dc83f13e567cff6e5882e27df4243", "static2_sha256": sha((D / "R8_STATIC2_RESULT.json").read_bytes()), "script_sha256": sha(Path(__file__).read_bytes()), "runtime": "UNRUN_PENDING_LINUX", "typing": "HOLD_ROOT_RELEASE_FAILED2_ONLY_NEXT_ALL5_OVERLAY", "review": "full batch debt retained; no fullSource/phase acceptance"}
    output = D / "R8_FINAL_SCOPE_AND_INTRINSIC_PROOF.json"
    with output.open("xb") as handle:
        handle.write((json.dumps(result, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    print(json.dumps({"status": result["status"], "proof_sha256": sha(output.read_bytes()), "script_sha256": result["script_sha256"], "sites": len(sites)}))

if __name__ == "__main__":
    main()
