"""Root exact one-function diagnostic release; CACHE ONLY no product imports."""
from pathlib import Path
import ast
import hashlib
import json

e = Path(__file__).parent
w = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_716d3a0b-6d1-1")
claim_path = e / "ROOT_DIAGNOSTIC_CLAIM_R2.json"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert sha(claim_path.read_bytes()) == "13484edde2fb1931e7562cd0f0ab33c868dde7efef2adeac5027e3dbaca711c9"
claim = json.loads(claim_path.read_text(encoding="utf-8"))
name, function_name = claim["only_file"], claim["only_function"]
raw = (w / name).read_bytes()
assert sha(raw) == claim["original_sha256"]
observer_name = "tests/unit/service/test_native_paper_primary_effect_receiver.py"
observer = (w / observer_name).read_bytes()
assert sha(observer) == "227e9346e476a5df78ae7617752897dadaaea170455904b066f98d5017dcfeba"
d = e / "observer-on-original-intake-v1"
first_preparation = not d.exists()
for base in (("original", "candidate") if first_preparation else ()):
    p = d / base / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(raw)
s = raw.decode("utf-8")
fn = next(node for node in ast.parse(s).body if isinstance(node, ast.AsyncFunctionDef) and node.name == function_name)
assert fn.end_lineno is not None
lines = s.splitlines(keepends=True)
text = "".join(lines[fn.lineno-1:fn.end_lineno])
anchor = "    deadline = case.paper.owner.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000\n"
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + "    from tests.unit.service import test_native_paper_primary_effect_receiver as diagnostics  # noqa: PLC0415 -- Runtime-only reverse test dependency; existing diagnostic only.\n\n", 1)
old = """    intake = await original.intake.evaluate(
        original.intent,
        actor_cases._ActualPaperOccupancy(actual.records).occupied(original.intent),
    )
"""
assert text.count(old) == 1
text = text.replace(old, "    with diagnostics._observe_original_evaluate_fault():\n" + "".join("    " + line for line in old.splitlines(keepends=True)), 1)
changed = "".join(lines[:fn.lineno-1]) + text + "".join(lines[fn.end_lineno:])
compile(ast.parse(changed), name, "exec")
(d / "candidate" / name).write_text(changed, encoding="utf-8", newline="\n")
(d / "AUTHOR_CLAIM.json").write_text(json.dumps({
    "Root_claim": "W2cffd7/mainba4c", "Root_claim_artifact": sha(claim_path.read_bytes()), "owner": "/root/recovery_source",
    "logical": name, "original": sha(raw), "only_function": function_name,
    "observer": {"path": observer_name, "sha256": sha(observer)},
    "scope": "Runtime-local existing observer wraps original intake.evaluate only; every original argument/assert/deadline/setting/return unchanged. No source/Clock/grant/API changes.",
    "import_dependency": "Existing receiver61 imports primary_observed; function-local import avoids adding a top-level reverse cycle. Runtime import failure not probed or claimed; Root explicitly released local import.",
    "runtime": "UNRUN_PENDING_LINUX", "physical_changes": False,
}, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"folder": str(d), "candidate": sha((d / "candidate" / name).read_bytes())}))
