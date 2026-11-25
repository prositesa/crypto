"""Reuse the original reviewed x86 receipt/archive runner with only fixed control bindings."""

import ast
import hashlib
import json
from pathlib import Path

A = Path(__file__).resolve().parent
OLD = A.parent / "v11-namespace-cost-current-geometry/run_baseline.py"
raw = OLD.read_text(encoding="utf-8")
assert hashlib.sha256(OLD.read_bytes()).hexdigest() == "f1ff0c95449b01e6eb4924c85204f04c57760c9ccc617f78329e834f6fd40653"
subject_sha = hashlib.sha256((A / "namespace_mechanics.py").read_bytes()).hexdigest()
for name in ("sync_boundary_selfcheck.py", "namespace_cost_diagnostic.py"):
    p = A / name
    text = p.read_text(encoding="utf-8")
    tree = ast.parse(text)
    node = next(n for n in tree.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "SUBJECT_SHA" for t in n.targets))
    text = text.replace(ast.get_source_segment(text, node), f'SUBJECT_SHA = "{subject_sha}"')
    p.write_text(text, encoding="utf-8", newline="\n")
names = ("namespace_cost_diagnostic.py", "sync_boundary_selfcheck.py", "comparison_entry.py", "ANON-GEOMETRY.json", "ORIGINAL-FAST.json", "namespace_mechanics.py")
pins = {name: hashlib.sha256((A / name).read_bytes()).hexdigest() for name in names}
tree = ast.parse(raw)
bindings = []
for node in tree.body:
    targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, ast.AnnAssign) else []
    if any(isinstance(t, ast.Name) and t.id in {"SUBJECT", "FILES", "CONTROL_SHA", "CONTROL_PINS"} for t in targets):
        bindings.append((node.lineno, node.end_lineno))
lines = raw.splitlines(keepends=True)
for start, end in reversed(bindings):
    assert end is not None
    lines[start - 1:end] = []
text = "".join(lines)
new_bindings = f'FILES = {names!r}\nCONTROL_PINS: dict[str, str] = {pins!r}\n'
text = text.replace('\n\ndef require(', '\n' + new_bindings + '\n\ndef require(', 1)
text = text.replace('"One original x86 diagnostic of the existing namespace baseline on observed anonymous geometry."', '"One original x86 candidate diagnostic and causal mechanics on observed anonymous geometry."')
text = text.replace("DIAG-P6-NAMESPACE-BASELINE-GEOM2457-X86-20261125", "DIAG-P6-NAMESPACE-SYNC-BEFORE-RMDIR-GEOM2457-X86-20261125")
text = text.replace('(SUBJECT if name == "namespace_mechanics.py" else A / name).read_bytes()', '(A / name).read_bytes()')
text = text.replace('"baseline-control"', '"comparison-control"')
text = text.replace('p6-namespace-cost', 'p6-namespace-sync-before-rmdir')
text = text.replace('/namespace_cost_diagnostic.py"', '/comparison_entry.py"')
(A / "run_comparison.py").write_text(text, encoding="utf-8", newline="\n")
print(json.dumps({"files": pins, "runtime": "UNRUN", "runner": str(A / "run_comparison.py")}, sort_keys=True))
