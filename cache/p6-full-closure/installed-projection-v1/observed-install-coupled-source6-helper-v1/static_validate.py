"""Cache-only scoped static/AST proof. No test imports or native test runs."""
from __future__ import annotations

import ast
import difflib
import hashlib
import json
import subprocess
from pathlib import Path

BASE = Path("C:/Users/NSDAA/CRYPTO")
WT = BASE / ".claude/worktrees/wf_9d669769-6a3-9"
OUT = Path(__file__).resolve().parent
FILES = (
    "deploy/router/brain_startup_coordinator.py",
    "deploy/router/supervisor.py",
    "tests/unit/deploy/test_brain_version_cold_start.py",
)
CLAIM = OUT.parent / "observed-install-coupled-ownership-v1.json"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def save(name: str, value: object) -> None:
    (OUT / name).write_text(json.dumps(value, sort_keys=True, indent=2, ensure_ascii=True) + "\n",
        encoding="utf-8", newline="\n")


def dump(node: ast.AST) -> str:
    return ast.dump(node, include_attributes=False)


def functions(tree: ast.Module) -> dict[str, ast.FunctionDef | ast.AsyncFunctionDef]:
    result = {}
    for value in tree.body:
        if isinstance(value, (ast.FunctionDef, ast.AsyncFunctionDef)):
            result[value.name] = value
        elif isinstance(value, ast.ClassDef):
            for member in value.body:
                if isinstance(member, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    result[value.name + "." + member.name] = member
    return result


def literal_parameters(function: ast.FunctionDef | ast.AsyncFunctionDef) -> tuple[int, list[object]]:
    count, result = 1, []
    for dec in function.decorator_list:
        if not (isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) and dec.func.attr == "parametrize"):
            continue
        names = ast.literal_eval(dec.args[0])
        names = names.split(",") if isinstance(names, str) else names
        assert "request" not in {name.strip() for name in names}, function.name
        values = dec.args[1]
        assert isinstance(values, (ast.List, ast.Tuple)), function.name
        count *= len(values.elts)
        result.append({"names": names, "literal_cases": len(values.elts)})
    return count, result


assert sha(CLAIM.read_bytes()) == "201d74fb11d088ef17200efc4fb755e1dc423ae44a1a317fa0f1cd8d943f9ed0"
before = json.loads((OUT / "source-before.json").read_text(encoding="utf-8"))
source = {name:sha((WT/name).read_bytes()) for name in FILES}
proof = {}
for name in FILES:
    data = (WT/name).read_bytes()
    assert b"\r" not in data and data.endswith(b"\n"), name
    tree = ast.parse(data.decode("utf-8"))
    current = functions(tree)
    for function in current.values():
        literal_parameters(function)
    if name not in before:
        proof[name] = {"new_file":True,"sha256":sha(data),"utf8_lf":True}
        continue
    old_data = (OUT/"preimages"/name).read_bytes()
    assert sha(old_data) == before[name]
    old_tree = ast.parse(old_data.decode("utf-8"))
    previous = functions(old_tree)
    assert previous.keys() <= current.keys(), name
    changed = sorted(key for key in previous if dump(previous[key]) != dump(current[key]))
    added = sorted(current.keys() - previous.keys())
    if name.endswith("brain_startup_coordinator.py"):
        assert changed == [], changed
        assert dump(previous["coordinate"]) == dump(current["coordinate"])
    constants_old = {n.target.id:dump(n.value) for n in old_tree.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name)}
    constants_new = {n.target.id:dump(n.value) for n in tree.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name)}
    assert constants_old.items() <= constants_new.items(), name
    (OUT/(Path(name).stem+".diff")).write_text("".join(difflib.unified_diff(
        old_data.decode("utf-8").splitlines(keepends=True),data.decode("utf-8").splitlines(keepends=True),
        fromfile="before/"+name,tofile="source6/"+name)),encoding="utf-8",newline="\n")
    proof[name] = {"before_sha256":sha(old_data),"after_sha256":sha(data),
        "changed_existing_functions":changed,"added_functions":added,
        "unchanged_existing_functions":sorted(previous.keys()-set(changed)),
        "all_old_annotated_constants_ast_unchanged":True,"utf8_lf":True}

# Readonly old tests are held exactly. ROOT source/glue/literal companion files
# are separate concurrent claimed work and are NOT represented as worker edits.
old_tests = {name:expected for name,expected in before.items() if name.startswith("tests/")}
for name, expected in old_tests.items():
    assert sha((WT/name).read_bytes()) == expected, (name,"READONLY old test drift")

test_path = FILES[2]
test_tree = ast.parse((WT/test_path).read_text(encoding="utf-8"))
selectors = []
for function in test_tree.body:
    if isinstance(function, ast.FunctionDef) and function.name.startswith("test_"):
        cases, params = literal_parameters(function)
        selectors.append({"selector":test_path+"::"+function.name,"line":function.lineno,
            "cases":cases,"parametrize":params,"ast_sha256":sha(dump(function).encode("utf-8"))})

# Static syntax-check only the pure embedded-program builder with literal DATA.
# No pytest/test-module import, fixture invocation or generated program execution.
builder = next(n for n in test_tree.body if isinstance(n,ast.FunctionDef) and n.name=="_observer_program")
namespace = {"Path":Path}
exec(compile(ast.Module(body=[builder],type_ignores=[]),"<pure-fixture-string-builder>","exec"),namespace)
script_syntax = []
for mode in ("success","exit-only","empty","bad-marker","stubborn","descendant"):
    text = namespace["_observer_program"](b"static-DATA",Path("/unit/static-only"),mode)
    ast.parse(text)
    script_syntax.append({"mode":mode,"sha256":sha(text.encode("utf-8")),"parsed_not_executed":True})

affected = [
    "tests/unit/deploy/test_brain_startup_coordinator.py::test_all_requested_actual_observation_calls_precede_one_projection_publication",
    "tests/unit/deploy/test_brain_startup_coordinator.py::test_partial_old_mismatched_or_changed_release_never_publishes_success",
    "tests/unit/deploy/test_brain_startup_coordinator.py::test_human_model_selection_is_required_without_default_or_unknown_provider",
    "tests/unit/deploy/test_brain_helper_barrier.py::test_supervisor_holds_consumers_until_owned_helper_generation_ready",
    "tests/unit/deploy/test_brain_helper_barrier.py::test_helper_death_reaps_old_consumers_before_new_generation",
    "tests/unit/deploy/test_brain_helper_barrier.py::test_cleanup_timeout_latches_held_after_real_ready_and_actual_kill_reap",
    "tests/unit/deploy/test_brain_helper_barrier.py::test_actual_exec_grants_only_fd4_and_never_fd3_or_other_parent_fds",
    "tests/unit/deploy/test_brain_helper_barrier.py::test_control_socket_stays_responsive_during_pending_and_timeout",
    "tests/unit/deploy/test_brain_image.py::test_attestd_start_preserves_root_listener_and_never_takes_vault_pipe",
]
affected_proof = []
for selector in affected:
    file, name = selector.split("::")
    value = functions(ast.parse((WT/file).read_text(encoding="utf-8")))[name]
    cases, params = literal_parameters(value)
    affected_proof.append({"selector":selector,"line":value.lineno,"cases":cases,"parametrize":params,
        "ast_sha256":sha(dump(value).encode("utf-8")),"not_run":True})

save("source-proof-selectors.json",{"state":"STATIC_SOURCE_PROOF_ONLY","owned_source":source,
    "claim_sha256":sha(CLAIM.read_bytes()),"proof":proof,"old_test_bytes_held":old_tests,
    "legacy_coordinate_and_all_old_coordinator_functions_ast_exact":True,
    "actual_clock_predicate_functions_ast_exact":True,"all_old_constants_and_public_schema_ast_exact":True,
    "new_selectors":selectors,"new_function_count":len(selectors),"new_literal_case_count":sum(n["cases"] for n in selectors),
    "generated_fixture_syntax":script_syntax,"affected_existing_selectors_ast_verified_not_run":affected_proof,
    "known_input_debt":"Old FD3 positive constructed Supervisor has no installation_owner. Actual new start now properly refuses it. No old test change authorized/performed; ROOT must retain actual failure then claim genuine new protected-observation fixture input. Do not bypass the gate or weaken its assertions.",
    "native_claim":"None. Actual process/FD controls authored but NOT executed. Ordinary tester file/profile adapters explicitly DATA, not Root0/1120/RO mount/P0/real provider proof."})

commands = [
    [str(BASE/".venv/Scripts/ruff.exe"),"check","--cache-dir",str(OUT/"ruff"),*FILES],
    [str(BASE/".venv/Scripts/ruff.exe"),"format","--check","--cache-dir",str(OUT/"ruff"),*FILES],
    [str(BASE/".venv/Scripts/python.exe"),"-I","-m","mypy","--strict","--follow-imports=silent","--cache-dir",str(OUT/"mypy"),*FILES],
]
results = []
for index, command in enumerate(commands):
    result = subprocess.run(command,cwd=WT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,check=False)
    name = f"static-{index+1}.log"
    (OUT/name).write_bytes(result.stdout)
    results.append({"command":command,"exit_code":result.returncode,"raw":name,"raw_sha256":sha(result.stdout)})
    save("static-results.json",results)
    if result.returncode:
        raise SystemExit(result.returncode)
assert source == {name:sha((WT/name).read_bytes()) for name in FILES},"owned source changed during validation"
inputs = {name:sha((WT/name).read_bytes()) for name in before}
save("current-input-pins.json",inputs)
save("READY.json",{"state":"FROZEN_HELPER_SOURCE3_READY_FOR_ROOT_GLUE_PIN_CLOSURE_AND_FIRST_NATIVE",
    "source":source,"source_proof_sha256":sha((OUT/"source-proof-selectors.json").read_bytes()),
    "static_results_sha256":sha((OUT/"static-results.json").read_bytes()),"api_sha256":sha((OUT/"api-frozen-v1.json").read_bytes()),
    "validator_sha256":sha(Path(__file__).read_bytes()),"new_function_count":len(selectors),
    "new_literal_cases":sum(n["cases"] for n in selectors),"new_selectors":[n["selector"] for n in selectors],
    "remaining":"ROOT Image/startup concrete glue + coor/probe/policy/KERNEL_SHA literal closure + current artifact/MF/build/architecture; first meaningful frozen native and exact old fixture debt after actual failure; ONE integrated review/fullphase/Root/Core1001/1120/P0/target/release/deploy remain OPEN.",
    "actions":{"source_edits":list(FILES),"old_test_edits":0,"Git":0,"native_tests":0,"Docker":0,"network":0,"provider_or_credential_operations":0}})
print(json.dumps({"state":"READY","READY_sha256":sha((OUT/"READY.json").read_bytes()),"source":source,
    "new_functions":len(selectors),"new_cases":sum(n["cases"] for n in selectors)},sort_keys=True))
