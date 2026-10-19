"""Create a finite cache proof-reader delta; run no product or tests."""
import ast
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "read_quality_publication_proofs.py"
before = SOURCE.read_bytes()
text = before.decode()
production = {"trader_domain.clock": "src/trader_domain/clock.py", "trader.risk.memory_store": "src/trader/risk/memory_store.py"}
base = {"tests/unit/clock/test_probe_candidates.py", "tests/unit/risk/test_memory_publication_capture.py", "tests/unit/risk/test_memory_store.py"}
debt = "tests/unit/risk/test_memory_store.py::test_actual_minimal_exit_bypasses_entry_lease_and_nonterminating_hold_projection"
tree = ast.parse(text)
lines = text.splitlines(keepends=True)
edits = []
for node in ast.walk(tree):
    if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "PRODUCTION" for t in node.targets):
        edits.append((node.lineno-1, node.end_lineno, "PRODUCTION = " + repr(production) + "\n"))
    elif isinstance(node, ast.Set):
        try:
            values = ast.literal_eval(node)
        except (ValueError, TypeError):
            continue
        if len(values) == 8 and all(str(value).startswith("tests/unit/marketdata/") for value in values):
            original = ast.get_source_segment(text, node)
            assert original is not None
            # These old test sets are all single-line literal expressions.
            assert node.lineno == node.end_lineno
            replacement = lines[node.lineno-1].replace(original, repr(base))
            edits.append((node.lineno-1, node.end_lineno, replacement))
assert len(edits) == 4, len(edits)
for start, end, value in sorted(edits, reverse=True):
    lines[start:end] = [value]
text = "".join(lines)
text = text.replace("quality-publication", "source-prerequisite")
text = text.replace("assert len(expected) == 12", "assert len(expected) == 6")
text = text.replace("== 917", "== 919").replace("all917", "all919").replace("all12_actual", "all6_actual").replace("all11_actual", "all5_actual")
old = '    assert li == wi | architecture and wi.isdisjoint(architecture)'
new = '    debt = ' + repr(debt) + '\n    assert wp["deselected"] == wc["deselected"] == [debt]\n    assert lp["deselected"] == []\n    assert wr["expected_deselection"] == debt\n    assert debt not in wi and debt in li\n    assert li == wi | {debt} | architecture and wi.isdisjoint(architecture)\n    assert Counter(node.split("::")[0] for node in li)["tests/unit/risk/test_memory_store.py"] == 55\n    assert Counter(node.split("::")[0] for node in wi)["tests/unit/risk/test_memory_store.py"] == 54'
assert text.count(old) == 1
text = text.replace(old, new)
text = text.replace('"no_deselection": True', '"exact_known_infrastructure_deselection": debt')
text = text.replace('"linux_equals_complete_windows_plus_exact3_architecture": True', '"linux_equals_windows_selected_plus_exact_known_debt_and3_architecture": True')
text = text.replace("Actual legacy quality whole-pass producer publication, not full R11 acceptance", "Actual noninstall probes and short locked root capture; no source owner, ENTRY or full R11 acceptance")
text = text.replace("Read actual quality publication focused XML", "Read actual source prerequisite focused XML")
ast.parse(text)
target = HERE / "read_source_prerequisite_proofs.py"
with target.open("x", encoding="utf-8", newline="\n") as stream:
    stream.write(text)
sha = lambda raw: hashlib.sha256(raw).hexdigest()
print(json.dumps({"input": sha(before), "output": str(target), "sha256": sha(target.read_bytes()), "runtime": 0}))
