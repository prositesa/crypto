"""Frozen Git/JSON/AST scope only; never import project tests or start a gate."""
import ast
from collections import Counter
import hashlib
import json
import subprocess
from pathlib import Path

r = Path("C:/Users/NSDAA/CRYPTO")
q = r / ".cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/economic-operation-v1/system-leverage-producer-v1/primary-observed-v1/coherent-union-v1"
q = Path(chr(92) * 2 + "?" + chr(92) + str(q))
o = q / "default-consumer-v1"
copy_q = r / ".cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/loop-profile-v1/typed-kind-v1/strict-copy-v1"
copy_q = Path(chr(92) * 2 + "?" + chr(92) + str(copy_q))
fixture = "0119b8728d605e38764809b06e5990db9d2028c1"
field = "e831bfb09f7c972175248a42b801c1190737d9a3"
funding = "0b1e52c83b8632650b39f8a0130c0127c912d741"


def git(*args):
    return subprocess.check_output(["git", *args], cwd=r)


def blob(head, path):
    return git("show", head + ":" + path)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def packet(path):
    raw = path.read_bytes()
    return json.loads(raw), {"path": str(path), "sha256": digest(raw)}


field_packet, field_pin = packet(copy_q / "FIELD_FIXED_FROZEN.json")
fund_packet, fund_pin = packet(q / "funding-cut-currentness-v1/COUNTERPART_SOURCE_PACKET.json")
failed_packet, failed_pin = packet(o / "ROOT_E4_ACTUAL_NATIVE41_RESULT.json")
positive_packet, positive_pin = packet(q / "SERVICE_NATIVE6_ACTUAL_RESULT.json")
assert field_packet["head"] == field and fund_packet["frozen"]["head"] == funding
assert failed_packet["outcomes"] == {"failed": 15, "passed": 26}
assert positive_packet["actual_outcomes"] == {"failed": 1, "passed": 5}
# Use the saved actual failed result line, not a guessed source spelling.
positive = [line.removeprefix("  - failed: ") for line in positive_packet["receipt"]["result_lines"]
            if line.startswith("  - failed: ")]
assert len(positive) == 1
positive = positive[0]
assert positive in positive_packet["receipt"]["command"]
assert positive_packet["head"] == "6905c1d2d87f5230e298580f84f6715db4dd7c49"
field_file = "tests/unit/domain/test_checked_market_copy.py"
fund_file = "tests/unit/service/test_paper_funding_cut_currentness.py"
default_file = "tests/unit/service/test_default_paper_bootstrap.py"
service_file = positive.split("::")[0]
snapshots = {}


def inspect(head, path):
    raw = blob(head, path)
    tree = ast.parse(raw.decode("utf-8-sig"))
    tests = {}
    programs = []
    imported_tests = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "parametrize":
            names = ast.literal_eval(node.args[0])
            names = names.split(",") if isinstance(names, str) else names
            assert "request" not in [n.strip() for n in names]
        if isinstance(node, ast.ImportFrom):
            imported_tests.extend((a.asname or a.name) for a in node.names if (a.asname or a.name).startswith("test_"))
        if isinstance(node, ast.ClassDef):
            assert not node.name.startswith("Test"), "Unexpected test class requires explicit selector"
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            text = node.value.value
            if "import " in text and "sys.path" in text:
                compile(text, "<frozen-cold-payload>", "exec")
                programs.append({"line": node.lineno, "sha256": digest(text.encode()), "AST_compiled_only": True})
    assert not imported_tests, imported_tests
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
            count, parameters = 1, []
            for deco in node.decorator_list:
                if isinstance(deco, ast.Call) and isinstance(deco.func, ast.Attribute) and deco.func.attr == "parametrize":
                    names = ast.literal_eval(deco.args[0])
                    assert isinstance(deco.args[1], (ast.List, ast.Tuple))
                    values = [ast.literal_eval(n) for n in deco.args[1].elts]
                    assert not any(k.arg == "ids" for k in deco.keywords)
                    count *= len(values)
                    parameters.append({"names": names, "values": values, "explicit_ids": False})
            tests[node.name] = {"selector": path + "::" + node.name, "cases": count, "parameters": parameters}
    snapshots[head + ":" + path] = {"git_source_sha256": digest(raw), "git_blob": git("rev-parse", head + ":" + path).decode().strip(),
                                  "tests": list(tests.values()), "cold_programs": programs, "reserved_request": False}
    return tree, tests


field_tree, field_tests = inspect(field, field_file)
fund_tree, fund_tests = inspect(funding, fund_file)
default_tree, default_tests = inspect(fixture, default_file)
service_tree, service_tests = inspect(fixture, service_file)
assert sum(t["cases"] for t in field_tests.values()) == 37
assert sum(t["cases"] for t in fund_tests.values()) == 40
assert blob(fixture, fund_file) == blob(funding, fund_file)
# Record honestly that the Field supplier is not yet part of the frozen fixture base.
field_in_fixture = subprocess.run(["git", "cat-file", "-e", fixture + ":" + field_file], cwd=r,
                                  capture_output=True).returncode == 0
if field_in_fixture:
    assert blob(fixture, field_file) == blob(field, field_file)
failed = failed_packet["failed_selectors"]
assert len(failed) == len(set(failed)) == 15
for selector in failed:
    path, name = selector.split("::")
    assert path == default_file
    function, separator, parameter_id = name.partition("[")
    assert function in default_tests
    parameters = default_tests[function]["parameters"]
    if separator:
        assert parameter_id.endswith("]") and len(parameters) == 1
        assert parameter_id[:-1] in parameters[0]["values"]
        assert all(type(x) is str for x in parameters[0]["values"])
    else:
        assert default_tests[function]["cases"] == 1
positive_name = positive.split("::")[1]
assert positive_name in service_tests and service_tests[positive_name]["cases"] == 1
old_service = ast.parse(blob(positive_packet["head"], service_file).decode("utf-8-sig"))
def named(tree, name):
    return next(n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name)
assert ast.dump(named(old_service, positive_name), include_attributes=False) == ast.dump(named(service_tree, positive_name), include_attributes=False)
old_body = ast.get_source_segment(blob(positive_packet["head"], service_file).decode("utf-8-sig"), named(old_service, positive_name))
new_body = ast.get_source_segment(blob(fixture, service_file).decode("utf-8-sig"), named(service_tree, positive_name))
assert old_body == new_body
# All original assertion nodes remain in the repaired default test/program bodies.
old_default = ast.parse(blob(failed_packet["head"], default_file).decode("utf-8-sig"))
old_assertions = Counter(ast.dump(n, include_attributes=False) for n in ast.walk(old_default) if isinstance(n, ast.Assert))
new_assertions = Counter(ast.dump(n, include_attributes=False) for n in ast.walk(default_tree) if isinstance(n, ast.Assert))
assert not (old_assertions - new_assertions)
old_strings = {n.targets[0].id: n.value.value for n in old_default.body if isinstance(n, ast.Assign)
               and isinstance(n.targets[0], ast.Name) and isinstance(n.value, ast.Constant) and isinstance(n.value.value, str)}
new_strings = {n.targets[0].id: n.value.value for n in default_tree.body if isinstance(n, ast.Assign)
               and isinstance(n.targets[0], ast.Name) and isinstance(n.value, ast.Constant) and isinstance(n.value.value, str)}
for name in ["_COLD_CONSUMER", "_MODULE_CONSUMER"]:
    old_ast, new_ast = ast.parse(old_strings[name]), ast.parse(new_strings[name])
    before_assertions = Counter(ast.dump(n, include_attributes=False) for n in ast.walk(old_ast) if isinstance(n, ast.Assert))
    after_assertions = Counter(ast.dump(n, include_attributes=False) for n in ast.walk(new_ast) if isinstance(n, ast.Assert))
    assert not (before_assertions - after_assertions), name
selectors = [t["selector"] for t in field_tests.values()] + [t["selector"] for t in fund_tests.values()] + failed + [positive]
assert len(selectors) == len(set(selectors))
total = 37 + 40 + len(failed) + 1
assert total == 93
result = {
    "grade": "READONLY_LITERAL_NATIVE_SCOPE_PREFLIGHT_NOT_FINAL_INPUT_OR_TEST_ACCEPTANCE",
    "fixture_head": fixture, "Field_supplier": field, "Funding_supplier": funding,
    "Field_present_at_fixture": field_in_fixture,
    "final_cohort_source": "E11 ordinary integration packet REQUIRED; no mutable author worktree was read",
    "packets": {"Field": field_pin, "Funding": fund_pin, "actual_failed15": failed_pin, "actual_failed_positive": positive_pin},
    "sources": snapshots,
    "scope_groups": [{"group": "Field", "cases": 37, "why": "New guarded Field successor whole37 never native-run"},
                     {"group": "Funding", "cases": 40, "why": "Sealed cut/body/counterpart successor whole40 never native-run"},
                     {"group": "Default_failed_only", "cases": 15, "why": "Actual e4 failed14cold premature-import +1plaintext fixture; frozen0119 fixture-only repair, assertions retained"},
                     {"group": "Genuine_Service_positive", "cases": 1, "selector": positive,
                      "why": "Actual6905 remaining1RED after5PASS; genuine initial setup affected by accepted funding-cut remedy, original function/body/oracles exact"}],
    "literal_expected_cases": total, "selectors": selectors,
    "preserved_passes_excluded": {"e4": 26, "6905_failed6_run": 5, "prior0012": 29},
    "original_positive_body_bytes_and_AST_exact": True, "default_original_assertions_held": True,
    "default_assertion_counts": {"before": sum(old_assertions.values()), "after": sum(new_assertions.values()), "lost": 0, "strengtheners": 4},
    "preparation_stops": ["Long script path opened only with extended/short alias; no source effect", "Import alias classification corrected to actual binding peer (module, not imported test function)", "Whole assertion-list equality overstrict: actual original58 allheld plus4 fixture-strengthening assertions; no waiver/drop"],
    "command_template": ["C:/Python314/python.exe", "-I", "scripts/linux_gate.py", "router-pytest",
                         "--leg", "A", "--label", "<ROOT_COHORT_LABEL>", "--", *selectors],
    "native_target": "Original router .3/root/int22 ONLY under existing Root official wrapper; no -x/no substitute runner",
    "excluded": ["New17 MARKET hook/supplier not included", "No replay original26 e4 passes or original6905 five passes"],
    "limits": ["No tests imported/executed, no Docker/native/PG/source/HF/branch changes",
               "Parameter values/IDs are literal AST-qualified; actual pytest collection/runtime still authoritative",
               "Final source/config/package/census/physical identity must be qualified against E11 frozen coherent packet before dispatch",
               "PostFULL original ClockSnapshot refusal/updater remains UNKNOWN; this scope is not a claimed fix",
               "No performance/readiness/default/fullphase credit"]
}
p = o / "NATIVE_COHORT_SCOPE_PREFLIGHT.json"
p.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(p)
print(digest(p.read_bytes()))
print("37+40+15+1=93; selectors", len(selectors), "; Field alreadyin0119", field_in_fixture)
print("Actual saved positive:", positive)
