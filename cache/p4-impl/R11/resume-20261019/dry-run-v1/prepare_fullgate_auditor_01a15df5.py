"""Copy/adapt the completed mapped-slice auditor; never change its original file/results."""

import ast
import hashlib
import json
from pathlib import Path

root = Path("C:/Users/NSDAA/CRYPTO")
parent = root / ".cache/p4-impl/R11/resume-20261019"
old = parent / "mapped-economics-v1/audit_fullgate_independent_01a15df5.py"
out = parent / "dry-run-v1/audit_fullgate_independent_01a15df5.py"
assert not out.exists()
original = old.read_bytes()
text = original.decode()
replacements = {
    'HERE = ROOT / ".cache/p4-impl/R11/resume-20261019/mapped-economics-v1"':
        'HERE = ROOT / ".cache/p4-impl/R11/resume-20261019/dry-run-v1"\nMAP_HERE = ROOT / ".cache/p4-impl/R11/resume-20261019/mapped-economics-v1"',
    'RUN = ROOT / ".cache/linux-gate/R11-MAPPED-ECONOMICS/run-0004"':
        'RUN = ROOT / ".cache/linux-gate/R11-DRY-RUN/run-0002"',
    'assert digest(freeze_bytes).startswith("e785e0bf")':
        'assert digest(freeze_bytes) == "e0effcd2080a5245d3446c62a517cf10b88135e221fe825b919b7d40566bfef3"',
    'assert head.startswith("442ea3c9")': 'assert head.startswith("b9cfb943")',
    'assert len(paths) == 961 and paths == set(freeze["pins"])':
        'assert len(paths) == 963 and paths == set(freeze["pins"])',
    'assert summary["label"] == "R11-MAPPED-ECONOMICS" and summary["run"] == "run-0004"':
        'assert summary["label"] == "R11-DRY-RUN" and summary["run"] == "run-0002"',
    '"passed": 23866': '"passed": 23904',
    '"23866 passed"': '"23904 passed"',
    'initial = (HERE / "recovery-initial-10case.py").read_bytes()':
        'initial = (MAP_HERE / "recovery-initial-10case.py").read_bytes()',
    'initial_pin = read_json(HERE / "original-before.json")':
        'initial_pin = read_json(MAP_HERE / "original-before.json")',
    '"schema": "same-r11-independent-fullgate-audit-v1"':
        '"schema": "same-r11-independent-preview-fullgate-audit-v1"',
    '"files": 961': '"files": 963',
    '"all961_worktree_bytes_and_path_set_still_exact"':
        '"all963_worktree_bytes_and_path_set_still_exact"',
    '"prior_red_preserved"': '"prior_mapped_slice_red_preserved"',
    '"acceptance_scope": "Mapped coin identity/index economics and precise verifier fixture completeness only. Full R11/project, actual engine/admission/FeeSource/effective18P, durable orders, Linux vault, mandatory mail and remaining economic evidence are INCOMPLETE."':
        '"acceptance_scope": "Finite historical read-only preview, actual-package imports, H1/private-state coherence, reduction independence and optional historical Stage A association only. Injected provider remains declared read-only, unauthenticated. Native currentness/ENTRY, complete RiskGate/evaluate/recheck/feasibility/admission, lifecycle/durable authority, FeeSource/effective18P, Linux vault, mandatory mail and whole R11/project remain INCOMPLETE."',
    '"conclusion": "CLOSED for this slice: actual full Linux gate GREEN with 23866 passed per leg, zero deselections, unchanged exact known 5 failed/3 collection/115 skipped per leg and six mypy diagnostics; all 961 BEFORE-launch pinned bytes retained."':
        '"conclusion": "CLOSED for the historical preview slice: actual full Linux gate GREEN with 23904 passed per leg, zero deselections, unchanged exact known 5 failed/3 collection/115 skipped per leg and six mypy diagnostics; all 963 BEFORE-launch pinned bytes retained."',
}
for before, after in replacements.items():
    assert before in text, before
    text = text.replace(before, after)

# Preserve the focused actual-package evidence association without rerunning it.
anchor = 'receipt = {\n'
assert text.count(anchor) == 1
extra = '''focused = read_json(HERE / "focused-before.json")
protected = ("src/trader/risk/engine.py", "tests/unit/risk/test_engine_app.py",
             "tests/architecture/rules/scope.py", "tests/architecture/test_tripwires.py")
assert all(freeze["pins"][p] == focused["pins"][p] for p in protected)
focused_summary = read_json(ROOT / ".cache/linux-gate/R11-DRY-RUN/run-0001/summary.json")
assert focused_summary["verdict"] == "GREEN"
assert focused_summary["steps"]["pytest-B"]["report"]["outcomes"] == {"passed": 304}

'''
text = text.replace(anchor, extra + anchor)
text = text.replace('    "baseline_sha256_from_gate": summary["baseline_sha256"],',
    '    "focused_actual_package_source4_exact_same": True,\n'
    '    "prior_preview_focused_green": {"passed": 304, "new_preview_cases": 38, "deselected": 0},\n'
    '    "baseline_sha256_from_gate": summary["baseline_sha256"],')
ast.parse(text)
out.write_text(text)
assert old.read_bytes() == original
print(json.dumps({"path": str(out), "sha256": hashlib.sha256(out.read_bytes()).hexdigest(),
                  "old_auditor_preserved_sha256": hashlib.sha256(original).hexdigest(),
                  "ast_valid": True, "auditor_executed": False}))
