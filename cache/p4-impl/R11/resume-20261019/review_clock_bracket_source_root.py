"""Independent AST/byte readback of the source-only bracket addition; no imports."""
import ast
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
path = "src/trader_domain/clock.py"
baseline = subprocess.check_output(["git", "show", "f7f03ab4:" + path], cwd=ROOT)
current = (ROOT / path).read_bytes()
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert sha(baseline) == "46565821284ea46e7c1120cb992e7a67c23de1698442c8115a1a8210fe818e82"
assert sha(current) == "d08f4f541cc59dd2812d230ed92651a068f72406e24b9e793a40a1fc2883aa73"
old, new = ast.parse(baseline), ast.parse(current)
added = {"OffsetBracketObservation", "_bracket_snapshot", "_offset_ceil_div",
         "_sample_usable_interval", "_interval_covers", "_interval_disjoint",
         "_bracket_selected_index", "_project_offset_bracket"}
removed = {node.name for node in new.body if isinstance(node, (ast.ClassDef, ast.FunctionDef))
           and node.name in added}
assert removed == added
new.body = [node for node in new.body if getattr(node, "name", None) not in added]
snapshots = [node for node in new.body if isinstance(node, ast.ClassDef) and node.name == "ClockOffsetSnapshot"]
assert len(snapshots) == 1
methods = [node for node in snapshots[0].body if getattr(node, "name", None) == "project_bracket"]
assert len(methods) == 1
snapshots[0].body.remove(methods[0])
assert ast.dump(old) == ast.dump(new)

def functions(node, source, prefix=""):
    result = {}
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            name = prefix + child.name
            if not isinstance(child, ast.ClassDef):
                result[name] = ast.get_source_segment(source.decode("utf-8"), child)
            result.update(functions(child, source, name + "."))
    return result

old_functions = functions(ast.parse(baseline), baseline)
new_functions = functions(ast.parse(current), current)
assert all(new_functions[name] == value for name, value in old_functions.items())
result = {
    "utc": datetime.now(UTC).isoformat(), "scope": "Source-only root full delta read and independent AST/byte readback; no product imports or runtime",
    "baseline_sha256": sha(baseline), "source_sha256": sha(current),
    "entire_original_module_ast_unchanged": True,
    "qualified_original_function_count": len(old_functions),
    "qualified_original_functions_byte_identical": sorted(old_functions),
    "review": [
        "New boundary checks complete original declared policy fields and exact scalar types BEFORE rebuilding defaults; strict sample/snapshot reconstruction detaches originals.",
        "Intervals solve both integer halfspaces with signed ceiling; p=Q and p>Q retain allowed policy semantics, inclusive age/skew edges and no invented cap.",
        "Rank includes original slot; stable selection requires full covering interval and all better-ranked competitors disjoint, catching interior-only competitors.",
        "Membership is independently all-cover-or-disjoint. Selected index/bounds/state proof absent unless stable selection, including no-sample and negative-mono cases.",
        "Both public point outputs retain current U+offset and distinct selected-sample copies; snapshot graph and before/after samples do not share caller-owned mutable storage.",
        "Bounds are inclusive endpoint uncertainties for monotone drift; state AND ordered reason equality is required, with unchanged old float thresholds/signing property.",
    ],
    "blockers": [], "runtime_pending": True,
    "limits": "Arithmetic only: source owner/ABA/trusted read order/StageA/complete temporal admission/publication authority and full R11 remain unimplemented",
}
output = HERE / "clock-bracket-root-source-review.json"
with output.open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(result, stream, indent=2)
    stream.write("\n")
print(json.dumps({"path": str(output), "sha256": sha(output.read_bytes()),
                  "old_functions": len(old_functions), "blockers": []}))
