"""Static fixture-only proof. Never imports tests or product modules."""

from pathlib import Path
import ast
import copy
import hashlib
import json

ROOT = Path(r"C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_9d669769-6a3-9")
CACHE = Path(r"C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/account-custody-v1/old-input-fixture-repair")
BEFORE = CACHE / "preimages"
PREFIX = "tests/safebox/attestd/"
OWNED = [PREFIX + "test_execution.py", PREFIX + "test_runtime.py"]


def dump(value):
    return ast.dump(value, include_attributes=False)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def functions(tree):
    result = {}

    def walk(node, prefix=""):
        for value in ast.iter_child_nodes(node):
            if isinstance(value, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                name = prefix + value.name
                if not isinstance(value, ast.ClassDef):
                    result[name] = value
                walk(value, name + ".")
            else:
                walk(value, prefix)

    walk(tree)
    return result


class FixtureOnly(ast.NodeTransformer):
    def visit_Name(self, node):
        if node.id == "ACCOUNT":
            return ast.Constant(value="account-one")
        return node

    def visit_Constant(self, node):
        if node.value == "authenticated account context refused":
            return ast.Constant(value="account binding refused")
        return node

    def visit_Call(self, node):
        self.generic_visit(node)
        if isinstance(node.func, ast.Attribute) and node.func.attr == "HelperExecution":
            assert isinstance(node.func.value, ast.Name) and node.func.value.id == "owner"
            extra = [value for value in node.keywords if value.arg == "accounts"]
            assert len(extra) == 1 and dump(extra[0].value) == dump(ast.parse("Accounts()", mode="eval").body)
            node.keywords = [value for value in node.keywords if value.arg != "accounts"]
        if dump(node.func) == dump(ast.parse("port.start", mode="eval").body):
            if isinstance(node.args[0], ast.Name) and node.args[0].id == "profile":
                node.args[0] = ast.parse("profiles().for_peer(1131)", mode="eval").body
        return node


baseline = json.loads((CACHE / "preimage-receipt.json").read_text(encoding="utf-8"))
proof = {"format": "brain.account-old-fixture-ast-proof.v1", "owned": {}, "held_inputs": {}, "scope": "TESTFIXTUREONLY; static AST/DATA, never native or authority acceptance"}
trees = {}
for name in OWNED:
    old = (BEFORE / name).read_bytes()
    raw = (ROOT / name).read_bytes()
    assert sha(old) == baseline["sources"][name]
    assert b"\r" not in raw and raw.endswith(b"\n")
    trees[name] = (ast.parse(old.decode("utf-8")), ast.parse(raw.decode("utf-8")))

for name, expected in baseline["sources"].items():
    if name not in OWNED:
        actual = sha((ROOT / name).read_bytes())
        assert actual == expected, name
        proof["held_inputs"][name] = actual

for name, (old_tree, new_tree) in trees.items():
    old_functions, new_functions = functions(old_tree), functions(new_tree)
    assert set(old_functions) <= set(new_functions)
    held = [key for key in old_functions if dump(old_functions[key]) == dump(new_functions[key])]
    changed = sorted(set(old_functions) - set(held))
    new = sorted(set(new_functions) - set(old_functions))
    old_tests = {key: value for key, value in old_functions.items() if key.startswith("test_") and "." not in key}
    for key, old in old_tests.items():
        node = copy.deepcopy(new_functions[key])
        assert [dump(value) for value in old.decorator_list] == [dump(value) for value in node.decorator_list], key
        if key == "test_account_label_and_actual_selected_home_cannot_be_ignored":
            assert dump(node.body[0]) == dump(ast.parse("profile = profiles().for_peer(1131)").body[0])
            assert dump(node.body[1]) == dump(ast.parse("binding = synthetic_binding(profile)").body[0])
            assert dump(node.body[2]) == dump(ast.parse("transport.validate_account_binding(binding, profile)").body[0])
            node.body[:3] = [copy.deepcopy(old.body[0])]
        if key == "test_only_typed_complete_admission_refusal_becomes_prespawn_code":
            assert dump(node.body[0].body[-1]) == dump(old.body[0].body[-1])
            node.body[0] = copy.deepcopy(old.body[0])
        if key == "test_bound_signin_owns_pty_and_wait_requires_normal_raw_exit":
            assert dump(node.body[2].body[0]) == dump(old.body[2].body[0])
            assert dump(node.body[2].body[-1]) == dump(old.body[2].body[-1])
            node.body[2] = copy.deepcopy(old.body[2])
            assert dump(node.body[4].value) == dump(ast.parse("Accounts(synthetic_binding(profiles().for_peer(1131)))", mode="eval").body)
            node.body[4] = copy.deepcopy(old.body[4])
        normalized = FixtureOnly().visit(node)
        assert dump(normalized) == dump(old), (name, key)
    proof["owned"][name] = {"before_sha256": sha((BEFORE / name).read_bytes()), "after_sha256": sha((ROOT / name).read_bytes()), "unchanged_function_ast": sorted(held), "fixture_changed_function_ast": changed, "new_fixture_functions": new, "old_top_level_tests_normalized_exact": sorted(old_tests), "all_old_decorators_and_parameter_rows_exact": True, "normalized_changes": "Only explicit account-owner keyword, canonical account label/base, pre-mutation typed guard, typed-context regex and local grant signatures/DATA assertions"}

old_exec, new_exec = [functions(value) for value in trees[OWNED[0]]]
body = copy.deepcopy(new_exec["bound"])
for value in ast.walk(body):
    if isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id == "CallRun":
        assert [dump(item) for item in value.args[:2]] == [dump(ast.Name(id="CALL", ctx=ast.Load())), dump(ast.Name(id="EPISODE", ctx=ast.Load()))]
        value.args[:2] = [ast.Constant(value="call1"), ast.Constant(value="episode1")]
assert dump(body) == dump(old_exec["bound"])
for key in ("Pipes.__init__", "Pipes.read_input", "Pipes.peer", "Pipes.close", "pipes", "Charter.charter_core"):
    assert dump(new_exec[key]) == dump(old_exec[key]), key

grant = new_exec["Pipes.grant"]
fields = [value for value in ast.walk(grant) if isinstance(value, ast.Set)]
assert len(fields) == 1
new_fields = {ast.literal_eval(value) for value in fields[0].elts}
old_fields = {ast.literal_eval(item) for value in ast.walk(old_exec["Pipes.grant"]) if isinstance(value, ast.Set) for item in value.elts}
assert new_fields == old_fields | {"helper_version", "account_id", "context_ref", "context_sha256"}
assert len(old_fields) == 8 and len(new_fields) == 12
for function, positional in ((grant, ["self", "call", "rendered", "binding"]), (new_exec["test_only_typed_complete_admission_refusal_becomes_prespawn_code.refuse"], ["call", "rendered", "binding"]), (new_exec["test_bound_signin_owns_pty_and_wait_requires_normal_raw_exit.login"], ["profile", "binding"])):
    assert [value.arg for value in function.args.args] == positional
    assert [value.arg for value in function.args.kwonlyargs] == ["accounts"]
fixture = new_exec["synthetic_binding"]
dicts = [value for value in ast.walk(fixture) if isinstance(value, ast.Dict)]
keys = [{ast.literal_eval(key) for key in value.keys} for value in dicts]
assert len(keys) == 3 and sorted(map(len, keys)) == [3, 8, 9]
assert len(keys[0] | keys[1]) == 12 and len(keys[0] | keys[2]) == 17
assert dump(new_exec["Accounts.for_call"].body[0].value.orelse) == dump(ast.parse("synthetic_binding(call.profile, call=call)", mode="eval").body)
digest = next(value for value in ast.walk(fixture) if isinstance(value, ast.Assign) and any(isinstance(target, ast.Name) and target.id == "digest" for target in value.targets))
assert dump(digest.value) == dump(ast.parse("hashlib.sha256(encode_call(call.request)).hexdigest()", mode="eval").body)

runtime_functions = functions(trees[OWNED[1]][1])
for key, deleted in (("MissingProducers.for_call", ["call"]), ("MissingProducers.revalidate", ["binding", "profile", "call"])):
    value = runtime_functions[key]
    assert len(value.body) == 2 and isinstance(value.body[0], ast.Delete)
    assert [item.id for item in value.body[0].targets] == deleted
    assert dump(value.body[1]) == dump(ast.parse("raise owner.StartupHeldError(owner.StartupCode.INPUTS)").body[0])

old_packet = Path(r"C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/account-custody-v1/old-input-preflight/selectors.json")
assert sha(old_packet.read_bytes()) == "35421bc5677333b1c76917d24bb4b686bf2a577f6110ec71506ccbe4c1956ea0"
packet = json.loads(old_packet.read_text(encoding="utf-8"))
selectors = [value["selector"] for group in ("changed_input", "narrow_changed_helper_lifecycle_regression") for value in packet[group]]
selected = []
for selector in selectors:
    name, key = selector.split("::")
    raw = (ROOT / name).read_bytes()
    nodes = functions(ast.parse(raw.decode("utf-8")))
    assert key in nodes
    node = nodes[key]
    for value in ast.walk(node):
        if isinstance(value, ast.Call) and isinstance(value.func, ast.Attribute) and value.func.attr == "parametrize":
            names = ast.literal_eval(value.args[0])
            names = [part.strip() for part in names.split(",")] if isinstance(names, str) else list(names)
            assert "request" not in names
    selected.append({"selector": selector, "file_sha256": sha(raw), "function_ast_sha256": sha(dump(node).encode("utf-8"))})
assert len(selectors) == len(set(selectors)) == 14
selector_packet = {"format": "brain.account-old-fixture-selectors.v1", "argv": selectors, "nodes": selected, "literal_reserved_request": "PASS", "execution": "NOT RUN; no collected case count claimed", "old_selector_packet_sha256": sha(old_packet.read_bytes())}
(CACHE / "selectors.json").write_text(json.dumps(selector_packet, sort_keys=True, indent=2) + "\n", encoding="utf-8", newline="\n")
proof["literal_selectors"] = selectors
proof["semantic_controls_held"] = ["real OS pipes and PTY", "terminal receipt v1 payloads and raw wait status", "all stdout/stderr assertions", "cancel and EOF/cleanup ownership", "4096-byte pipe and final 96KiB mutation", "all five early-close parameter rows", "all original top-level test assertions after declared fixture-only normalization", "no production or old helper/account/production-input tests changed"]
proof["synthetic_limit"] = "Fixture DATA/shims bypass native authentication and protected Core context. No Root/UID1120/RO mount/current clock/journal/HOME/official credential/approval/target or whole-phase acceptance."
(CACHE / "ast-proof.json").write_text(json.dumps(proof, sort_keys=True, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({"result": "PASS", "selectors": len(selectors), "ast_proof_sha256": sha((CACHE / "ast-proof.json").read_bytes()), "selectors_sha256": sha((CACHE / "selectors.json").read_bytes()), "files": {name: value["after_sha256"] for name, value in proof["owned"].items()}}, sort_keys=True))
