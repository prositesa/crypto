"""Root claimed one-function fixture repair; CACHE only and no product imports."""
from pathlib import Path
import ast
import hashlib
import json

e = Path(__file__).parent
w = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_716d3a0b-6d1-1")
sha = lambda raw: hashlib.sha256(raw).hexdigest()
claim_path = e / "ROOT_CLAIM.json"
assert sha(claim_path.read_bytes()) == "3502e2e6b4ac3cd26f1cea6db07a7478facf93d08f6225ca8b5fb36f2d0db24c"
claim = json.loads(claim_path.read_text(encoding="utf-8"))
name, subject = claim["only_file"], claim["only_function"]
raw = (w / name).read_bytes()
assert sha(raw) == claim["original_sha256"]
observer_name = "tests/unit/service/test_native_paper_primary_effect_receiver.py"
assert sha((w / observer_name).read_bytes()) == "227e9346e476a5df78ae7617752897dadaaea170455904b066f98d5017dcfeba"
original = e / "original" / name
assert not original.exists()
original.parent.mkdir(parents=True, exist_ok=True)
original.write_bytes(raw)
s = raw.decode("utf-8")
fn = next(node for node in ast.parse(s).body if isinstance(node, ast.AsyncFunctionDef) and node.name == subject)
assert fn.end_lineno is not None
lines = s.splitlines(keepends=True)
body = "".join(lines[fn.lineno-1:fn.end_lineno])
anchor = "    with diagnostics._observe_original_evaluate_fault():\n"
assert body.count(anchor) == 1
addition = '''    from tests.unit.service.test_native_paper_initial_state import physical_census  # noqa: PLC0415 -- Exact one-function fixture lease; original read-only helper.

    assert not case.owner._works
    assert await case.paper.owner.run(lambda writer: not writer.transaction_active)
    before = await physical_census(case)
    financial_before = case.owner._capture_root()
    await diagnostics._fresh_actual_manual_funding(actual, case)
    assert not case.owner._works
    assert await case.paper.owner.run(lambda writer: not writer.transaction_active)
    assert await physical_census(case) == before
    financial_after = case.owner._capture_root()
    assert (
        financial_after.head, financial_after.books, financial_after.receipts,
        financial_after.contexts, financial_after.records,
    ) == (
        financial_before.head, financial_before.books, financial_before.receipts,
        financial_before.contexts, financial_before.records,
    )
'''
body = body.replace(anchor, addition + anchor, 1)
candidate = "".join(lines[:fn.lineno-1]) + body + "".join(lines[fn.end_lineno:])
compile(ast.parse(candidate), name, "exec")
p = e / "candidate" / name
p.parent.mkdir(parents=True, exist_ok=True)
p.write_text(candidate, encoding="utf-8", newline="\n")
(e / "AUTHOR_CLAIM.json").write_text(json.dumps({
    "owner": "/root/recovery_source", "Root_claim": "W0d6615/main4564",
    "Root_artifact": sha(claim_path.read_bytes()), "original": sha(raw), "candidate_before_format": sha(p.read_bytes()),
    "scope": "One existing helper, no source/Clock/grant/API changes; before original intake and before any selected Work/FULL only.",
    "reuse": "Existing227e actual same collector/hub/source/owner + real new MARK + native funding refresh; original3s capture/validate/quiescence/work-empty unchanged.",
    "financial_proof": "Before/after same original physical census (audit/outbox/order/fill) and actual Root head/books/receipts/contexts/records equal; only clock+market metadata may change before Work; actual Writer transaction inactive snapshots under original owner.run.",
    "deadline": "Original first3 statements/sole sample remain first before all existing diagnostic imports and refresh; helper consumes original caller horizon; no deadline renewal or age increase.",
    "runtime": "UNRUN_PENDING_LINUX", "physical_changes": False,
}, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"candidate": sha(p.read_bytes()), "original": sha(raw)}))
