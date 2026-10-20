"""Prepare reviewed-template runners for affected hooks; never execute product/tests."""
import ast
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
def sha(raw):
    return hashlib.sha256(raw).hexdigest()
def literal(tree, name):
    return ast.literal_eval(next(node.value for node in tree.body
                               if isinstance(node, ast.Assign)
                               and any(isinstance(t, ast.Name) and t.id == name for t in node.targets)))
plan_path = HERE / "runtime-clock-hooks-test-migration-plan.json"
assert sha(plan_path.read_bytes()) == "d86334c3c58dca38b4efaf3e3c1992ebd8cd2397922bad65322c5f138a6ca22f"
plan = json.loads(plan_path.read_bytes())
consumers_path = HERE / "runtime-clock-hooks-test-consumers.json"
assert sha(consumers_path.read_bytes()) == "e39be2c95bf54aed0823d1ade0630991b0fd52aea03a3c7c1c57da4bca2f97e2"
consumers = json.loads(consumers_path.read_bytes())
tests = tuple(sorted(set(consumers["helper_test_modules"])
                     | set(plan["execution_plan"]["direct_affected_modules"])
                     | {"tests/unit/ctl/test_clock_hooks.py", "tests/unit/transport/test_signing.py",
                        "tests/unit/transport/test_signing_rsa.py"}))
original_win = (HERE / "check_runtime_clock_windows.py").read_text(encoding="utf-8")
original_lin = (HERE / "check_runtime_clock_linux.py").read_text(encoding="utf-8")
assert sha(original_win.encode()) == "d608d29e2c5b12bed1e2016946e679182ef1aedd3249ffe7715989ba012954d9"
assert sha(original_lin.encode()) == "77aeef47c57123095b9bea1f9c14ac1c7dd5a35b402ec72909d643b206724566"
prod = literal(ast.parse(original_win), "PRODUCTION")
prod.update({"trader.admin.ctl.market_real_wiring": "src/trader/admin/ctl/market_real_wiring.py",
             "trader.admin.ctl.real_wiring": "src/trader/admin/ctl/real_wiring.py"})
arch = literal(ast.parse(original_lin), "TESTS")[1:]
new = frozenset(plan["new_files"])
outputs = {}
def assignments(text, replacements):
    tree = ast.parse(text)
    lines = text.splitlines(keepends=True)
    edits = []
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        for target in node.targets:
            if isinstance(target, ast.Name) and target.id in replacements:
                edits.append((node.lineno - 1, node.end_lineno, target.id + " = " + repr(replacements[target.id]) + "\n"))
    assert len(edits) == len(replacements)
    for start, end, replacement in sorted(edits, reverse=True):
        lines[start:end] = [replacement]
    return "".join(lines)
win = assignments(original_win, {"PRODUCTION": prod, "TESTS": tests})
win = win.replace("Additive native clock-bundle prerequisite;15actual production origins+one NEW test module, no deselection or full runtime hook/ENTRY acceptance", "Actual clock-hook affected modules; native production origins and pinned test modules, no full source-owner/ENTRY acceptance")
win = win.replace("One isolated Windows run of the additive native clock-bundle tests.", "One isolated Windows run of affected native clock-hook modules.")
win = win.replace("runtime-clock-windows-", "runtime-clock-hooks-windows-").replace("runtime-clock-windows-focused-v1", "runtime-clock-hooks-windows-focused-v1")
assert win.count("timeout=240") == 1
win = win.replace("timeout=240", "timeout=1200")
lin = assignments(original_lin, {"PRODUCTION": prod, "TEST_MODULES": tests + tuple(sorted({x.split('::')[0] for x in arch})), "TESTS": tests + arch, "NEW_FILES": new})
old_prod = literal(ast.parse(original_lin), "PRODUCTION")
assert repr(list(old_prod.items())) in lin
lin = lin.replace(repr(list(old_prod.items())), repr(list(prod.items())))
lin = lin.replace("crypto.p4.runtime-clock.owner", "crypto.p4.runtime-clock-hooks.owner")
lin = lin.replace("runtime-clock-linux-", "runtime-clock-hooks-linux-")
lin = lin.replace("runtime-clock-pycache", "runtime-clock-hooks-pycache")
lin = lin.replace("!= 921", "!= 924").replace("expected921 canonical", "expected924 canonical")
# The predecessor now has924 tracked files, with two explicitly new tests.
lin = lin.replace("if len(result) != 924:", "if len(result) != 926:")
lin = lin.replace("expected924canonical inputs", "expected926canonical inputs")
lin = lin.replace("timeout=330", "timeout=1500")
lin = lin.replace("additive native clock-bundle prerequisite", "actual clock-hook migration")
lin = lin.replace("NEW clock-bundle module plus five architecture controls;924inputs", "affected fixture/runtime modules plus five architecture controls;926inputs")
lin = lin.replace("final 15-production/three-test-module external hash freeze", "final actual-source/affected-test external hash freeze")
lin = lin.replace("exactly15production+3test-module", "exact actual-source/affected-test")
lin = lin.replace("exact15production+3test-module", "exact actual-source/affected-test")
for filename, value in (("check_runtime_clock_hooks_windows.py", win), ("check_runtime_clock_hooks_linux.py", lin)):
    ast.parse(value)
    path = HERE / filename
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(value)
    outputs[filename] = {"sha256": sha(path.read_bytes()), "bytes": len(path.read_bytes())}
scope = {"test_modules": tests, "linux_architecture": arch,
         "production": prod, "new_files": sorted(new), "outputs": outputs,
         "selection": "All62 literal fixture consumers plus direct affected modules/new controls and signing boundary units. Broader120 static source closure includes unchanged transport/stream internals; those are not all rerun for additive guards with preserved old bodies. No collected case count or full gate inferred."}
with (HERE / "runtime-clock-hooks-runner-scope.json").open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(scope, stream, indent=2)
    stream.write("\n")
print(json.dumps({"module_count": len(tests), "production_count": len(prod), "outputs": outputs}))
