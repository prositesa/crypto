"""Prepare only cache helpers from the previously reviewed quality helpers; run no tests."""
import ast
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
PRODUCTION = {"trader_domain.clock": "src/trader_domain/clock.py", "trader.risk.memory_store": "src/trader/risk/memory_store.py"}
BASE = ("tests/unit/clock/test_probe_candidates.py", "tests/unit/risk/test_memory_publication_capture.py", "tests/unit/risk/test_memory_store.py")
ARCH = (
    "tests/architecture/test_tripwires.py::test_no_host_clock_read_outside_the_clock_module",
    "tests/architecture/test_tripwires.py::test_step_1b_scope_law_holds_in_src",
    "tests/architecture/test_tripwires.py::test_no_import_time_side_effect_and_no_mutable_global_in_src",
)
EXCLUDED = "tests/unit/risk/test_memory_store.py::test_actual_minimal_exit_bypasses_entry_lease_and_nonterminating_hold_projection"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def replace_once(raw, old, new):
    assert raw.count(old) == 1, (old, raw.count(old))
    return raw.replace(old, new)


def assignments(raw, values):
    tree = ast.parse(raw)
    lines = raw.splitlines(keepends=True)
    edits = []
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            if name in values:
                edits.append((node.lineno - 1, node.end_lineno, name + " = " + repr(values.pop(name)) + "\n"))
    assert not values, values
    for start, end, value in reversed(edits):
        lines[start:end] = [value]
    return "".join(lines)


originals = {}
outputs = {}
for platform in ("windows", "linux"):
    source = HERE / ("check_quality_publication_" + platform + ".py")
    raw = source.read_bytes()
    originals[source.name] = sha(raw)
    text = raw.decode()
    if platform == "windows":
        text = assignments(text, {"PRODUCTION": PRODUCTION, "TESTS": BASE})
        tree = ast.parse(text)
        child_node = next(node for node in ast.walk(tree) if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "child" for t in node.targets))
        child = ast.literal_eval(child_node.value)
        child = replace_once(child, "'collected':[],'test_modules':{}", "'collected':[],'deselected':[],'test_modules':{}")
        child = replace_once(child, "class Proof:\n", "class Proof:\n    def pytest_deselected(self,items):\n        proof['deselected'].extend(item.nodeid for item in items)\n")
        child = replace_once(child, "        assert proof['collected']\n", "        assert proof['collected']\n        assert proof['deselected']==[" + repr(EXCLUDED) + "]\n")
        child = replace_once(child, "                     *tests],plugins=[Proof()])", "                     '--deselect=" + EXCLUDED + "',*tests],plugins=[Proof()])")
        lines = text.splitlines(keepends=True)
        indent = " " * child_node.col_offset
        lines[child_node.lineno-1:child_node.end_lineno] = [indent + "child = " + repr(child) + "\n"]
        text = "".join(lines)
        text = replace_once(text, 'and identity["pytest_exit"] == 0)', 'and identity["pytest_exit"] == 0\n                      and identity["deselected"] == collection["deselected"] == [' + repr(EXCLUDED) + '])')
        text = replace_once(text, 'receipt["counts"] = counts', 'receipt["expected_deselection"] = ' + repr(EXCLUDED) + '\n    receipt["counts"] = counts')
        text = text.replace("3actual production origins+8test modules", "2actual production origins+3test modules, exact1known Proactor infra deselection recorded")
    else:
        text = assignments(text, {"PRODUCTION": PRODUCTION, "TEST_MODULES": BASE + ("tests/architecture/test_tripwires.py",), "TESTS": BASE + ARCH})
        tree = ast.parse(text)
        old_new = next(node for node in tree.body if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "NEW_FILES" for t in node.targets))
        lines = text.splitlines(keepends=True)
        lines[old_new.lineno-1:old_new.end_lineno] = ["NEW_FILES = frozenset(" + repr(set(BASE[:2])) + ")\n"]
        text = "".join(lines)
        text = text.replace("!= 915", "!= 917").replace("expected915", "expected917").replace("!= 917:", "!= 919:", 1) if False else text
        text = replace_once(text, "if len(tracked - NEW_FILES) != 915:", "if len(tracked - NEW_FILES) != 917:")
        text = text.replace("expected915", "expected917")
        text = replace_once(text, "if len(result) != 917:", "if len(result) != 919:")
        text = text.replace("expected917canonical inputs, two new source/test files", "expected919canonical inputs, two new test files")
        text = replace_once(text, "for name,path in [('trader_domain.quality_publication', 'src/trader_domain/quality_publication.py'), ('trader.marketdata.publisher', 'src/trader/marketdata/publisher.py'), ('trader.marketdata.state', 'src/trader/marketdata/state.py')]:", "for name,path in " + repr(list(PRODUCTION.items())) + ":")
        text = replace_once(text, "'collected':[],'test_modules':{}", "'collected':[],'deselected':[],'test_modules':{}")
        text = replace_once(text, "class Proof:\n", "class Proof:\n    def pytest_deselected(self,items):\n        proof['deselected'].extend(item.nodeid for item in items)\n")
        text = replace_once(text, "        assert set(proof['test_modules'])==test_modules and proof['collected']", "        assert set(proof['test_modules'])==test_modules and proof['collected']\n        assert proof['deselected']==[]")
        text = text.replace("3source+9test-module", "2source+4test-module").replace("three-source/nine-test-module", "two-source/four-test-module")
        text = text.replace("new quality publication plus affected publisher/view/all five state test modules and architecture controls;917inputs", "new probe and capture modules plus actual old memory55 and three architecture controls;919inputs")
    text = text.replace("quality-publication", "source-prerequisite").replace("actual quality publication and affected producer/state", "noninstall probe and locked capture").replace("actual legacy quality producer publication", "noninstall probe and locked repository captures").replace("Actual legacy quality producer publication", "Noninstall probe and locked repository captures")
    ast.parse(text)
    target = HERE / ("check_source_prerequisite_" + platform + ".py")
    with target.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(text)
    outputs[target.name] = sha(target.read_bytes())
receipt = {"scope": "Helper preparation only; no imports/product/tests executed", "inputs": originals, "outputs": outputs, "windows_exact_deselection": EXCLUDED, "linux_all_memory_and_exact3_architecture": True}
with (HERE / "source-prerequisite-runner-preparation.json").open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(receipt, stream, indent=2); stream.write("\n")
print(json.dumps(receipt))
