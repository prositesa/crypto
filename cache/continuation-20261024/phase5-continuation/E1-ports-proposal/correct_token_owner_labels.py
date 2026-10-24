"""Apply the authorized one-test filepath-API correction; no project imports or tests."""

from __future__ import annotations

import ast
import difflib
import hashlib
import json
from pathlib import Path


ROOT = Path("C:/Users/NSDAA/CRYPTO")
WT = ROOT / ".claude/worktrees/codex-p5-e1-vocabulary"
HERE = Path(__file__).resolve().parent
OUT = HERE / "token-owner-correction"
REL = "tests/unit/execution/test_venue_ports.py"
FILES = ["src/trader_domain/venue_models.py", "src/trader_domain/venue_ports.py", "tests/unit/execution/test_venue_models.py", REL]


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> None:
    OUT.mkdir(exist_ok=False)
    previous = json.loads((HERE / "final-v2/source-ready.json").read_text(encoding="utf-8"))
    before_pins = {relative: digest((WT / relative).read_bytes()) for relative in FILES}
    before_bytes = (WT / REL).read_bytes()
    assert digest(before_bytes) == "2a8725d41d5835b34561e3eea3d2ed561107b731ea3a253dfd024a5760be1384"
    for relative in FILES:
        (OUT / "before" / relative).parent.mkdir(parents=True, exist_ok=True)
        (OUT / "before" / relative).write_bytes((WT / relative).read_bytes())
    before = before_bytes.decode("utf-8")
    labels = {
        "trader.execution.dispatch": "src/trader/execution/dispatch.py",
        "trader.execution.engine": "src/trader/execution/engine.py",
        "trader_domain.venue_models": "src/trader_domain/venue_models.py",
        "trader.adapters.binance.trade_face": "src/trader/adapters/binance/trade_face.py",
        "trader.sys.service": "src/trader/sys/service/__init__.py",
    }
    after = before
    for old, new in labels.items():
        # Only these test parameter/branch literals and the exact existing native message.
        assert after.count('"' + old + '"') == (2 if old == "trader.execution.dispatch" else 1)
        after = after.replace('"' + old + '"', '"' + new + '"')
    old_message = '"DispatchToken belongs to trader.execution.dispatch"'
    assert after.count(old_message) == 1
    after = after.replace(old_message, '"DispatchToken belongs to src/trader/execution/dispatch.py"')
    original_tree, changed_tree = ast.parse(before), ast.parse(after)
    original_assertions = [ast.dump(n.test, include_attributes=False) for n in ast.walk(original_tree) if isinstance(n, ast.Assert)]
    new_assertions = [ast.dump(n.test, include_attributes=False) for n in ast.walk(changed_tree) if isinstance(n, ast.Assert)]
    assert original_assertions == new_assertions
    old_defs = {n.name: ast.dump(n, include_attributes=False) for n in original_tree.body if isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))}
    new_defs = {n.name: ast.dump(n, include_attributes=False) for n in changed_tree.body if isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))}
    changed_defs = [name for name in old_defs if old_defs[name] != new_defs[name]]
    assert changed_defs == ["test_only_the_real_dispatcher_home_may_construct_a_dispatch_token"]
    scanner = WT / "tests/architecture/rules/exec_static.py"
    scanner_text = scanner.read_text(encoding="utf-8")
    assert 'DISPATCH = "src/trader/execution/dispatch.py"' in scanner_text
    assert 'elif name == "DispatchToken" and label != DISPATCH:' in scanner_text
    assert 'detail = f"DispatchToken belongs to {DISPATCH}"' in scanner_text
    raw = ROOT / ".cache/continuation-20261024/linux-archives/P5-E1-MODELS-SCOPE-V2/P5-E1-MODELS-SCOPE-NATIVE"
    result = json.loads((raw / "result.json").read_text(encoding="utf-8"))
    assert result["exit"] == 1 and result["source_unchanged"] is True
    assert digest((raw / "run.log").read_bytes()) == result["log_sha256"] == "9dfddd79a9d78a37ddc9af3c13568cfc253b963222ac54d94709411abd2a2d75"
    log = (raw / "run.log").read_text(encoding="utf-8")
    assert "5 failed, 143 passed" in log
    (WT / REL).write_bytes(after.encode("utf-8"))
    after_pins = {relative: digest((WT / relative).read_bytes()) for relative in FILES}
    assert all(before_pins[p] == after_pins[p] for p in FILES if p != REL)
    patch = OUT / "test-filepath-api.patch"
    patch.write_text("".join(difflib.unified_diff(before.splitlines(keepends=True), after.splitlines(keepends=True), fromfile="a/" + REL, tofile="b/" + REL)), encoding="utf-8")
    (OUT / "source" / REL).parent.mkdir(parents=True, exist_ok=True)
    (OUT / "source" / REL).write_bytes((WT / REL).read_bytes())
    receipt = {
        "status": "AUTHORIZED_TEST_ONLY_FILEPATH_API_CORRECTION_APPLIED_AWAITING_SCOPED_STATIC",
        "native_red": {"head": result["head"], "result": str(raw / "result.json"), "log": str(raw / "run.log"), "log_sha256": result["log_sha256"], "passed": 143, "failed": 5, "source_unchanged": True},
        "diagnosis": "scan_exec_boundaries consumes repository-relative .py filepath labels. Test used Python module names and a nonnative expected message. Actual five failures exactly match this input/message mismatch.",
        "scanner_sha256": digest(scanner.read_bytes()),
        "source_before": before_pins, "source_after": after_pins,
        "changed_existing_definitions": changed_defs,
        "all_assertion_conditions_ast_exact": True,
        "label_mapping": labels,
        "expected_native_message": "DispatchToken belongs to src/trader/execution/dispatch.py",
        "positive_home": "src/trader/execution/dispatch.py",
        "forbidden_homes": list(labels.values())[1:],
        "patch_sha256": digest(patch.read_bytes()),
        "scope": "Only owned test_venue_ports.py changed; other three owned files byte-exact. No production, scanner, scope, grant, policy, Git or docs changes.",
        "native_selection_for_root": [REL + "::test_only_the_real_dispatcher_home_may_construct_a_dispatch_token"],
        "reuse": "Retain original143 successful native cases; no rerun by author. Full five failed parametrizations require root's new immutable native checkpoint.",
        "project_imports": 0, "tests": 0, "native_runs": 0,
        "prior_v2_source_ready_loaded": bool(previous),
    }
    target = OUT / "applied.json"
    target.write_text(json.dumps(receipt, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    print(json.dumps({"receipt": str(target), "sha256": digest(target.read_bytes()), "test_sha256": after_pins[REL], "patch_sha256": receipt["patch_sha256"]}))


if __name__ == "__main__":
    main()
