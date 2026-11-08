"""Four released fixture corrections +original public-case exception observer."""
import ast
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-private-vault-migration-source"
Q = Path(__file__).resolve().parent
BASE = "770e660ba25854d874dc14fa327d490c4fa19147"
LOOP = "tests/integration/brain/test_core_runner_loopback.py"
INVOKE = "tests/unit/brain/test_invocation_runtime.py"
ADMIN = "tests/unit/brain/test_admin.py"
STATUS = "tests/unit/service/test_brain_account_status.py"
PATHS = (LOOP, INVOKE, ADMIN, STATUS)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def git(*args):
    return subprocess.run(["git", *args], cwd=W, check=True, capture_output=True).stdout


def dump(n):
    return ast.dump(n, include_attributes=False)


def nodes(tree):
    result = {}
    def walk(items, prefix=""):
        for n in items:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                name = prefix + n.name
                result[name] = n
                walk(n.body, name + ".")
            else:
                walk(list(ast.iter_child_nodes(n)), prefix)
    walk(tree.body)
    return result


before = {p: ast.parse(git("show", BASE + ":" + p).decode("utf-8")) for p in PATHS}
after = {p: ast.parse((W / p).read_text(encoding="utf-8")) for p in PATHS}
original, current = {p: nodes(t) for p, t in before.items()}, {p: nodes(t) for p, t in after.items()}
comparison = {}
for p in PATHS:
    old, new = original[p], current[p]
    assert not set(old) - set(new)
    comparison[p] = {"old_nodes": len(old), "exact": sum(dump(n) == dump(new[k]) for k, n in old.items()),
                     "changed": sorted(k for k, n in old.items() if dump(n) != dump(new[k])), "new": sorted(set(new) - set(old))}

loop = deepcopy(current[LOOP]["core"])
class RestoreLegacyHistory(ast.NodeTransformer):
    def visit_If(self, n):
        if dump(n.test) == dump(ast.parse("status_root is None", mode="eval").body):
            assert len(n.body) == 2
            assert dump(n.body[0]) == dump(ast.parse("enabled(journal, clock)").body[0])
            history = n.body.pop(0)
            return [history, n]
        return self.generic_visit(n)
loop = RestoreLegacyHistory().visit(loop)
assert dump(loop) == dump(original[LOOP]["core"])
assert comparison[LOOP]["changed"] == ["core"]

inv_names = ("test_production_context_is_fsynced_before_send_and_keeps_budget_rules", "test_bound_runtime_refuses_missing_explicit_intent_before_any_debit")
class RestoreOriginalJournalLocation(ast.NodeTransformer):
    def visit_AsyncFunctionDef(self, n):
        n.body = [s for s in n.body if not (isinstance(s, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "directory" for t in s.targets))
                  and not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Call) and dump(s.value.func) == dump(ast.parse("directory.mkdir", mode="eval").body))]
        return self.generic_visit(n)
    def visit_Call(self, n):
        if dump(n.func) == dump(ast.parse("BrainJournal.open", mode="eval").body) and isinstance(n.args[0], ast.Name) and n.args[0].id == "directory":
            n.args[0].id = "tmp_path"
        return self.generic_visit(n)
    def visit_With(self, n):
        if any(isinstance(item.context_expr, ast.Call) and dump(item.context_expr.func) == dump(ast.parse("BrainJournal.open", mode="eval").body) for item in n.items):
            assert not any(isinstance(s, ast.Expr) and isinstance(s.value, ast.Call) and isinstance(s.value.func, ast.Name) and s.value.func.id == "enabled" for s in n.body)
            n.body.insert(0, ast.parse("enabled(journal, clock)").body[0])
        return self.generic_visit(n)
for name in inv_names:
    assert dump(RestoreOriginalJournalLocation().visit(deepcopy(current[INVOKE][name]))) == dump(original[INVOKE][name])
assert set(comparison[INVOKE]["changed"]) == {name + suffix for name in inv_names for suffix in ("", ".run")}

disable_name = "test_disable_after_real_synthetic_loopback_probe_prevents_next_dispatch_without_refund"
disable = deepcopy(current[ADMIN][disable_name])
inner = next(n for n in ast.walk(disable) if isinstance(n, ast.AsyncFunctionDef) and n.name == "run")
old_inner = original[ADMIN][disable_name + ".run"]
changed_try = next(n for n in ast.walk(inner) if isinstance(n, ast.Try))
old_try = next(n for n in ast.walk(old_inner) if isinstance(n, ast.Try))
state_index = next(i for i, n in enumerate(changed_try.body) if isinstance(n, ast.Assert) and dump(n.test) == dump(ast.parse('reply.state == "APPLIED"', mode="eval").body))
refused_index = next(i for i, n in enumerate(changed_try.body) if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "refused" for t in n.targets))
strengthened = deepcopy(changed_try.body[state_index + 1:refused_index])
assert strengthened and all(isinstance(n, (ast.Assert, ast.Assign)) for n in strengthened)
changed_try.body = changed_try.body[:state_index + 1] + changed_try.body[refused_index:]
new_raise = next(n for n in changed_try.body if isinstance(n, ast.With))
old_raise = next(n for n in old_try.body if isinstance(n, ast.With))
assert dump(new_raise.items[0].context_expr) == dump(ast.parse("pytest.raises(RuntimeRefusedError)", mode="eval").body)
assert new_raise.items[0].optional_vars.id == "raised"
new_raise.items = deepcopy(old_raise.items)
removed = []
for n in list(changed_try.body):
    if isinstance(n, ast.Assert) and any(isinstance(v, ast.Name) and v.id in {"raised", "before_refusal", "after_disable"} for v in ast.walk(n.test)):
        removed.append(n)
        changed_try.body.remove(n)
assert len(removed) == 3
assert dump(disable) == dump(original[ADMIN][disable_name])
assert set(comparison[ADMIN]["changed"]) == {disable_name, disable_name + ".run"}

assert comparison[STATUS]["changed"] == []
diagnostic_name = "test_diagnostic_actual_signout_pending_refusal_origin"
assert set(comparison[STATUS]["new"]) == {diagnostic_name, diagnostic_name + ".observe"}
diagnostic = current[STATUS][diagnostic_name]
assert not any(isinstance(n, ast.Attribute) and n.attr in {"f_locals", "args", "f_globals", "f_builtins", "co_filename"} for n in ast.walk(diagnostic))
target_calls = [n for n in ast.walk(diagnostic) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "test_actual_lifecycle_retires_only_its_pending_status_intent"]
assert len(target_calls) == 1 and ast.literal_eval(target_calls[0].args[-1]) == "signout"
code_dict = next(n.value for n in diagnostic.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "code_map" for t in n.targets))
assert isinstance(code_dict, ast.Dict) and len(code_dict.keys) == 13
assert all(isinstance(n, ast.Attribute) and n.attr == "__code__" for n in code_dict.keys)

source_map = {
    "admin.handle": ("src/trader/sys/service/brain_admin.py", "BrainAdmin.handle"),
    "admin.action": ("src/trader/sys/service/brain_admin.py", "BrainAdmin._action"),
    "settings.check": ("src/trader/sys/service/brain_admin.py", "SettingsFile.check"),
    "operation.preflight": ("src/trader/sys/service/brain_account_operation.py", "AccountOperationOwner.preflight"),
    "operation.prepare": ("src/trader/sys/service/brain_account_operation.py", "AccountOperationOwner.prepare"),
    "operation.publish": ("src/trader/sys/service/brain_account_operation.py", "AccountOperationOwner.publish"),
    "operation.need": ("src/trader/sys/service/brain_account_operation.py", "_need"),
    "runtime.revoke": ("src/trader/agent/brain/runtime.py", "BrainRuntime.revoke_account_controls"),
    "runtime.finish_signin": ("src/trader/agent/brain/runtime.py", "BrainRuntime._finish_signin"),
    "runtime.set_state": ("src/trader/agent/brain/runtime.py", "BrainRuntime._set_state"),
    "runtime.context_retirement": ("src/trader/agent/brain/runtime.py", "BrainRuntime.check_context_retirement"),
    "installation.check": ("src/trader/sys/service/brain.py", "_InstallationOwner.check"),
    "context.current": ("src/trader/sys/service/brain_account_context.py", "AccountContextPublisher.read_operation_current"),
}
assert {ast.literal_eval(n) for n in code_dict.values} == set(source_map)
map_proof = {}
for label, (path, name) in source_map.items():
    data = (W / path).read_bytes()
    assert data == git("show", BASE + ":" + path)
    n = nodes(ast.parse(data.decode("utf-8")))[name]
    map_proof[label] = {"path": path, "function": name, "first_line": n.lineno, "end_line": n.end_lineno, "file_sha256": sha(data), "ast_sha256": sha(dump(n).encode("utf-8"))}
(Q / "DIAGNOSTIC_FIXED_CODE_SOURCE_MAP_E11.json").write_bytes((json.dumps(map_proof, indent=2) + "\n").encode("utf-8"))

changed_files = git("diff", "--name-only", BASE).decode("utf-8").splitlines()
assert set(changed_files) <= {*PATHS, "docs/HANDOFF.md"}, changed_files
assert not git("diff", BASE, "--", "src").strip()
helper = "tests/unit/service/brain_status_fixture.py"
assert (W / helper).read_bytes() == git("show", BASE + ":" + helper)
for tree in after.values():
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "parametrize" and n.args:
            names = ast.literal_eval(n.args[0])
            assert "request" not in ([x.strip() for x in names.split(",")] if isinstance(names, str) else names)

result = {"status": "SOURCE_PREPARATION_ONLY_NATIVE_UNRUN_ROOT_REVIEW_REQUIRED", "before": BASE,
          "source_files": {p: sha((W / p).read_bytes()) for p in PATHS}, "comparisons": comparison,
          "inverse_qualified": {"core_whole_function_with_legacy_history_restored": True, "two_invocation_whole_functions_after_location_and_synthetic_history_inverse": True,
                                "disable_whole_function_after_declared_earlier_refusal_and_strengthening_inverse": True, "old_status_all_nodes_exact": True},
          "disable_new_strengthening_ast_sha256": [sha(dump(n).encode("utf-8")) for n in strengthened + removed],
          "actual_product_src_tree_unchanged": True, "shared_status_helper_bytes_unchanged": True,
          "original_fifth_case_unchanged": True, "diagnostic_original_case_invocations": 1,
          "diagnostic_fixed_source_map_sha256": sha((Q / "DIAGNOSTIC_FIXED_CODE_SOURCE_MAP_E11.json").read_bytes()),
          "diagnostic_safety": "Only fixed originalCodeObjects, bounded512 labels/events/lines +exceptionCLASS; no exceptioninstance/messages/args/frame locals/path/bytes; originalfailure propagates; priortrace restored finally; overflow UNKNOWN, no phase approval.",
          "goal_changes": "Current real disable invalidates STATUS before downstream disabled guard. Exact SIGNED_IN_CONTEXT_REQUIRED refusal and durable disabled HUMAN/current settings/status-retirement/no-wire/no-extra-debit/no-refund asserted; historical downstream DISABLED-message goal is not falsely claimed reached.",
          "fifth_masked_cause": "OPEN; Runtime ACCOUNT_CONTEXT_UNAVAILABLE also maps PENDING_OR_BROKEN. Actual revoke->state journal before prepare-HUMAN-tip is candidate only, observer must measure before any product fix.",
          "preserved_evidence": "OriginalRouter84 +currenta2 Native78 RED5/73PASS/raw73208; prior385 qualifiedscope not replayed. OriginalARMControl500RED retained despite currentx86PASS.",
          "superseded_25be": "PG GREEN188 and exactidentity retained STATIC_ONLY. No25be native; two additional same-helper fake HUMAN calls caught in sourcepreflight before dispatch. Old proof/freeze bytes retained as HISTORICAL_25BE files.",
          "rule": "Existing lesson47 upstream DATA prerequisites/subject reach applies; no globalAGENTS/number edits."}
p = Q / "SOURCE_PROOF_E11.json"
p.write_bytes((json.dumps(result, indent=2) + "\n").encode("utf-8"))
print("PROOF", sha(p.read_bytes()))
print("MAP", result["diagnostic_fixed_source_map_sha256"])
print(json.dumps({p: {"old": x["old_nodes"], "exact": x["exact"], "changed": x["changed"]} for p, x in comparison.items()}))
