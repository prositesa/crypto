"""Finite helper/reader clones only; no product import or test execution."""
import ast
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
PRODUCTION = {"trader.risk.clock_source": "src/trader/risk/clock_source.py", "trader.risk.memory_store": "src/trader/risk/memory_store.py"}
BASE = ("tests/unit/risk/test_owned_clock_source.py", "tests/unit/risk/test_memory_store.py", "tests/unit/risk/test_cash_memory.py", "tests/unit/risk/test_memory_publication_capture.py")
ARCH = (
    "tests/architecture/test_tripwires.py::test_no_host_clock_read_outside_the_clock_module",
    "tests/architecture/test_tripwires.py::test_step_1b_scope_law_holds_in_src",
    "tests/architecture/test_tripwires.py::test_no_import_time_side_effect_and_no_mutable_global_in_src",
)
PINS = {
    "check_source_prerequisite_windows.py": "2ee328558f028bb05429b34437682e342841a8820eff7de44f4251f89a2ec263",
    "check_source_prerequisite_linux.py": "af2343793ae2f76078a8f0201bde03f83c41890d6bbf6642a24edfdc6560fcb4",
    "read_source_prerequisite_proofs.py": "6011cf1f5b26445af98ecde35f1fbf37781bd2e89f77457f5a0e5c04d45f88a6",
}


def sha(value):
    return hashlib.sha256(value).hexdigest()


def once(text, old, new):
    assert text.count(old) == 1, (old, text.count(old))
    return text.replace(old, new)


def assignments(text, values):
    lines = text.splitlines(keepends=True)
    edits = []
    for node in ast.parse(text).body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            if name in values:
                edits.append((node.lineno-1, node.end_lineno, name + " = " + repr(values.pop(name)) + "\n"))
    assert not values
    for start, end, value in reversed(edits):
        lines[start:end] = [value]
    return "".join(lines)


outputs = {}
for name, pin in PINS.items():
    original = (HERE / name).read_bytes()
    assert sha(original) == pin
    text = original.decode()
    if name.startswith("check_"):
        values = {"PRODUCTION": PRODUCTION, "TESTS": BASE}
        if "linux" in name:
            values.update(TEST_MODULES=BASE + ("tests/architecture/test_tripwires.py",), TESTS=BASE + ARCH)
        text = assignments(text, values)
        if "linux" in name:
            lines = text.splitlines(keepends=True)
            node = next(node for node in ast.parse(text).body if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "NEW_FILES" for t in node.targets))
            lines[node.lineno-1:node.end_lineno] = ["NEW_FILES = frozenset(" + repr({"src/trader/risk/clock_source.py", BASE[0]}) + ")\n"]
            text = "".join(lines)
            text = once(text, "if len(tracked - NEW_FILES) != 917:", "if len(tracked - NEW_FILES) != 919:")
            text = once(text, "if len(result) != 919:", "if len(result) != 921:")
            text = text.replace("expected917 canonical", "expected919 canonical").replace("expected919canonical inputs, two new test files", "expected921canonical inputs, new source and test files")
            text = once(text, "for name,path in [('trader_domain.clock', 'src/trader_domain/clock.py'), ('trader.risk.memory_store', 'src/trader/risk/memory_store.py')]:", "for name,path in " + repr(list(PRODUCTION.items())) + ":")
            text = text.replace("2source+4test-module", "2source+5test-module").replace("two-source/four-test-module", "two-source/five-test-module")
            text = text.replace("new probe and capture modules plus actual old memory55 and three architecture controls;919inputs", "owned clock and constructor-affected memory55/cash23/capture18 plus three architecture controls;921inputs")
        else:
            text = text.replace("2actual production origins+3test modules", "2actual production origins+4test modules")
    else:
        text = assignments(text, {"PRODUCTION": PRODUCTION})
        lines = text.splitlines(keepends=True)
        edits = []
        old_tests = {"tests/unit/clock/test_probe_candidates.py", "tests/unit/risk/test_memory_publication_capture.py", "tests/unit/risk/test_memory_store.py"}
        for node in ast.walk(ast.parse(text)):
            if isinstance(node, ast.Set):
                try:
                    value = ast.literal_eval(node)
                except (ValueError, TypeError):
                    continue
                if value == old_tests:
                    assert node.lineno == node.end_lineno
                    segment = ast.get_source_segment(text, node)
                    edits.append((node.lineno-1, node.end_lineno, lines[node.lineno-1].replace(segment, repr(set(BASE)))))
        assert len(edits) == 3
        for start, end, value in sorted(edits, reverse=True):
            lines[start:end] = [value]
        text = "".join(lines)
        text = text.replace("assert len(expected) == 6", "assert len(expected) == 7")
        text = text.replace("== 919", "== 921").replace("all919", "all921").replace("all6_actual", "all7_actual").replace("all5_actual", "all6_actual")
        old = '    assert Counter(node.split("::")[0] for node in wi)["tests/unit/risk/test_memory_store.py"] == 54'
        text = once(text, old, old + '\n    for nodes in (li, wi):\n        counts = Counter(node.split("::")[0] for node in nodes)\n        assert counts["tests/unit/risk/test_cash_memory.py"] == 23\n        assert counts["tests/unit/risk/test_memory_publication_capture.py"] == 18')
    text = text.replace("source-prerequisite", "owned-clock")
    text = text.replace("noninstall probe and locked repository captures", "internal owned clock root/controller").replace("Noninstall probe and locked repository captures", "Internal owned clock root/controller")
    text = text.replace("Actual noninstall probes and short locked root capture", "Actual internal owned clock root and bound controller")
    text = text.replace("Read actual source prerequisite", "Read actual internal owned clock")
    ast.parse(text)
    target_name = name.replace("source_prerequisite", "owned_clock")
    target = HERE / target_name
    with target.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(text)
    outputs[target_name] = sha(target.read_bytes())
receipt = {"inputs": PINS, "outputs": outputs, "scope": "Helper source preparation only. No product/test/runtime. Same exact Windows debt, Linux coverage+3architecture, canonical921 and all7Linux/6Win origins. Native clock sources unchanged; no prior clock/quality/StageA/purecash suite rerun."}
with (HERE / "owned-clock-runner-preparation.json").open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(receipt, stream, indent=2); stream.write("\n")
print(json.dumps(receipt))
