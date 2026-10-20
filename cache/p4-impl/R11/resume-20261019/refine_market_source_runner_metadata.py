"""Refine unexecuted runner labels and retain the explicit known Windows debt."""
import ast
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
scope_path = HERE / "market-source-runner-scope.json"
scope = json.loads(scope_path.read_bytes())
history = HERE / "market-source-runner-history" / "first-prepared-cache-only"
history.mkdir(parents=True)
for name in ("check_market_source_linux.py", "check_market_source_windows.py", scope_path.name):
    with (history / name).open("xb") as stream:
        stream.write((HERE / name).read_bytes())
node = "tests/unit/risk/test_memory_store.py::test_actual_minimal_exit_bypasses_entry_lease_and_nonterminating_hold_projection"
for platform, row in scope["wrappers"].items():
    path = Path(row["path"])
    raw = path.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == row["sha256"]
    text = raw.decode()
    if platform == "linux":
        text = text.replace("Focused R11 actual clock-hook migration only; no phase acceptance.", "Focused R11 native market value/control component only; no phase acceptance.")
        text = text.replace("'clock-hooks-import-packaging-recheck-v1'", "'market-source-values-linux-focused-v1'")
        text = text.replace("ONE unchanged Linux fresh-process import node after observed packaging failure; no original RED relabel or phase acceptance", "Native market value/control focused component, actual producer races and affected consumers; no fullR11 or ENTRY acceptance")
    else:
        text = text.replace("One isolated Windows run of affected native clock-hook modules.", "One isolated Windows run of native market component and affected regressions.")
        tree = ast.parse(text)
        function = next(item for item in tree.body if isinstance(item, ast.FunctionDef) and item.name == "main")
        assignment = next(item for item in function.body if isinstance(item, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "child" for t in item.targets))
        child = ast.literal_eval(assignment.value)
        assert child.count("assert proof['deselected']==[]") == 1
        child = child.replace("assert proof['deselected']==[]", "assert proof['deselected']==" + repr([node]))
        assert child.count("*tests],plugins=[Proof()])") == 1
        child = child.replace("*tests],plugins=[Proof()])", repr("--deselect=" + node) + ",*tests],plugins=[Proof()])")
        assignment.value = ast.Constant(child)
        text = ast.unparse(ast.fix_missing_locations(tree)) + "\n"
        assert text.count("identity['deselected'] == collection['deselected'] == []") == 1
        text = text.replace("identity['deselected'] == collection['deselected'] == []", "identity['deselected'] == collection['deselected'] == " + repr([node]))
        text = text.replace("receipt['expected_deselection'] = None", "receipt['expected_deselection'] = " + repr(node))
        row["expected_deselection"] = [node]
    ast.parse(text)
    path.write_text(text, encoding="utf-8", newline="\n")
    row["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
scope["known_windows_debt"] = {"node": node, "reason": "Existing observed Proactor nontermination, separately Linux covered earlier; new Linux leg includes it, no Windows success credit or product/test/platform workaround."}
scope["actions"] = "Cache generation, AST parsing and metadata only; no imports/tests/runtime. Scope remains pending root/peer review and final source/test freeze."
scope_path.write_text(json.dumps(scope, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({key: value["sha256"] for key, value in scope["wrappers"].items()}))
