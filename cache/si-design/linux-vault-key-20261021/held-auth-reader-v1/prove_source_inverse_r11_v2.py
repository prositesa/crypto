"""Finite source extraction proof; parse only, never import the offered product."""
import ast
import copy
import difflib
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
REL = "src/trader_safebox/vault/filevault.py"
TEST = "tests/safebox/vault/test_held_index_auth.py"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
dump = lambda node: [dump(v) for v in node] if isinstance(node, list) else ast.dump(node, include_attributes=False)
write = lambda path, value: path.write_bytes((json.dumps(value, indent=2) + "\n").encode())
oldraw = (HERE / "baseline-source21" / REL).read_bytes()
newraw = (HERE / "source" / REL).read_bytes()
assert sha(oldraw) == "ecaa37a9387399d533733e5d88c644c36144858f0f87b45c146f5adc9874cca1"
old = ast.parse(oldraw, filename=REL)
new = ast.parse(newraw, filename=REL)
functions = lambda tree: {v.name: v for v in tree.body if isinstance(v, (ast.FunctionDef, ast.AsyncFunctionDef))}
of, nf = functions(old), functions(new)
assert set(nf) - set(of) == {"_read_authenticated_fd", "_open_authenticated_at"}
assert not set(of) - set(nf)
same = sorted(name for name in of if name != "_perform")
assert all(dump(of[name]) == dump(nf[name]) for name in same)
op, np = of["_perform"], nf["_perform"]
rh, oh = nf["_read_authenticated_fd"], nf["_open_authenticated_at"]
assert len(op.body) == 2 and len(np.body) == 4
ot, nt = op.body[1], np.body[1]
assert isinstance(ot, ast.Try) and isinstance(nt, ast.Try)
assert len(ot.body) == 15 and len(nt.body) == 3
assert dump(np.body[0]) == dump(op.body[0])
assert dump(nt.handlers) == dump(ot.handlers)
assert dump(nt.orelse) == dump(ot.orelse) and dump(nt.finalbody) == dump(ot.finalbody)
assert dump(nt.body) == dump(ot.body[:3])
assert dump(rh.body[1:]) == dump(ot.body[6:])
assert isinstance(rh.body[0], ast.Expr) and isinstance(rh.body[0].value, ast.Constant)
assert isinstance(oh.body[0], ast.Expr) and isinstance(oh.body[0].value, ast.Constant)
assert dump(oh.body[1]) == dump(ast.parse("fd: int | None = None").body[0])
assert dump(oh.body[2]) == dump(ot.body[3])
ht = oh.body[3]
assert isinstance(ht, ast.Try) and len(oh.body) == 4 and len(ht.body) == 3

class ParentOnly(ast.NodeTransformer):
    def visit_Name(self, node):
        if node.id == "parent_fd":
            return ast.copy_location(ast.Name(id="parent", ctx=node.ctx), node)
        return node

acquire = ParentOnly().visit(copy.deepcopy(ht.body[0]))
assert dump(acquire) == dump(ot.body[4])
assert dump(ht.body[1]) == dump(ot.body[5])
expected_call = ast.parse("reason, answer = _read_authenticated_fd(fd, uid, keys, namespace)\nreturn reason, answer, fd").body
assert dump(ht.body[2:]) == dump(expected_call[:1])
assert dump(ht.orelse) == dump(expected_call[1:])
handlers = copy.deepcopy(ht.handlers)
for handler in handlers:
    assert len(handler.body) == 1 and isinstance(handler.body[0], ast.Return)
    result = handler.body[0].value
    assert isinstance(result, ast.Tuple) and len(result.elts) == 3
    assert isinstance(result.elts[-1], ast.Name) and result.elts[-1].id == "fd"
    result.elts.pop()
assert dump(handlers) == dump(ot.handlers)
assert not ht.finalbody
expected_delegate = ast.parse("reason, answer, _ = _open_authenticated_at(parent, uid, keys, namespace, fds)\nreturn reason, answer").body
assert dump(np.body[2:]) == dump(expected_delegate)

# Reconstruct the original whole function from matching extraction subtrees.
inverse = copy.deepcopy(new)
inverse.body = [node for node in inverse.body if not (isinstance(node, ast.FunctionDef) and node.name in {rh.name, oh.name})]
reconstructed = next(node for node in inverse.body if isinstance(node, ast.FunctionDef) and node.name == "_perform")
reconstructed.body = reconstructed.body[:2]
reconstructed.body[1].body.extend([copy.deepcopy(oh.body[2]), acquire, copy.deepcopy(ht.body[1]), *copy.deepcopy(rh.body[1:])])
assert dump(reconstructed) == dump(op)
assert dump(inverse) == dump(old)

pins = json.loads((HERE / "baseline21-pins.json").read_bytes())
assert len(pins) == 21
for relative, expected in pins.items():
    assert sha((HERE / "baseline-source21" / relative).read_bytes()) == expected
    if relative != REL:
        assert sha((HERE / "source" / relative).read_bytes()) == expected
files = {p.relative_to(HERE / "source").as_posix(): sha(p.read_bytes()) for p in (HERE / "source").rglob("*") if p.is_file()}
assert set(files) - set(pins) == {TEST} and set(pins) <= set(files)
testtree = ast.parse((HERE / "source" / TEST).read_bytes(), filename=TEST)
testfunctions = [node for node in testtree.body if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")]
count = 0
families = {}
for function in testfunctions:
    cases = 1
    for decorator in function.decorator_list:
        if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == "parametrize":
            assert isinstance(decorator.args[1], (ast.List, ast.Tuple))
            cases *= len(decorator.args[1].elts)
    families[function.name] = cases
    count += cases
diff = "".join(difflib.unified_diff(oldraw.decode().splitlines(keepends=True), newraw.decode().splitlines(keepends=True), fromfile="baseline/" + REL, tofile="candidate/" + REL))
(HERE / "filevault-extraction.diff").write_bytes(diff.encode())
write(HERE / "source22-pins.json", files)
proof = {
    "status": "AUTHOR_WHOLE_MODULE_INVERSE_AST_EXACT_SOURCE_ONLY",
    "original_sha256": sha(oldraw), "candidate_sha256": sha(newraw), "new_test_sha256": files[TEST],
    "baseline21_rawexact": True, "source22": len(files),
    "original_other_functions_whole_AST_exact": same, "original_other_functions_count": len(same),
    "public_read_index_whole_AST_exact": True, "all_kernel_declarations_whole_AST_exact": True,
    "read_tail_exact_original_subtrees": True, "open_acquire_primary_and_handlers_exact_with_declared_return_FD_extension": True,
    "perform_path_handlers_exact_delegate_outside_handlers": True, "whole_function_and_module_reconstructed_exact": True,
    "inverse_steps": ["Remove exactly two new private functions", "Match original pathwalk/ordinary handlers exactly", "Match original tail to new borrowed read body excluding its documentation", "Match fixed primary acquire + primary flag to open body with only parent_fd name rename", "Remove only returned fd extension in new original handlers", "Inline matched original open/read subtrees into path try and remove delegate"],
    "ordinary_handler_once_boundary": "Delegate outside the path try prevents reclassification of an error raised inside _fs_reason; existing public outer fixed closure remains exact.",
    "original_reader70_and_kernel53_test_bytes_unchanged": True,
    "new_test_families_static": families, "static_case_forecast_not_collected": count,
    "new_test_assert_nodes": sum(isinstance(n, ast.Assert) for n in ast.walk(testtree)),
    "no_product_imports_collection_or_runtime": True,
    "private_facts_not_auth_flock_or_mutation_authority": True,
}
proof["new_helper_else"] = "Only the no-callback tuple return moves to an else suite for Ruff TRY300; primary acquire/read stays under exactly one original ordinary handler. No original function changes beyond extraction."
write(HERE / "source-conservation-proof-r11-v2.json", proof)
print(json.dumps({"proof_sha256":sha((HERE / "source-conservation-proof-r11-v2.json").read_bytes()),"candidate":sha(newraw),"test":files[TEST],"original_other_functions":len(same),"new_families":len(families),"forecast":count}))
