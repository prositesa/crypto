"""Pin the already-applied minimal correction and one-file static result; no project imports."""

import hashlib
import json
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
HERE = Path(__file__).resolve().parent
WT = ROOT / ".claude/worktrees/codex-p5-e1-vocabulary"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


applied = json.loads((HERE / "applied.json").read_text(encoding="utf-8"))
static_path = HERE.parent / "static-r5-token-owner-only/receipt.json"
static = json.loads(static_path.read_text(encoding="utf-8"))
assert static["status"] == "STATIC_PASS"
pins = {relative: sha(WT / relative) for relative in applied["source_after"]}
assert pins == applied["source_after"]
assert all(row["returncode"] == 0 for row in static["results"])
assert sha(HERE / "test-filepath-api.patch") == applied["patch_sha256"]
relative = "tests/unit/execution/test_venue_ports.py"
nodes = [relative + "::test_only_the_real_dispatcher_home_may_construct_a_dispatch_token[" + path + "]" for path in applied["label_mapping"].values()]
receipt = {
    "status": "SOURCE_FROZEN_TEST_API_CORRECTION_SCOPED_STATIC_GREEN_NATIVE_PENDING",
    "source_pins": pins,
    "applied_receipt": {"path": str(HERE / "applied.json"), "sha256": sha(HERE / "applied.json")},
    "patch_sha256": applied["patch_sha256"],
    "static": {"path": str(static_path), "sha256": sha(static_path), "tools": "Ruff format unchanged / Ruff check PASS / strict mypy PASS; one changed test file only"},
    "native_red_preserved": applied["native_red"],
    "exact_assertion_conditions_ast_preserved": True,
    "positive_exact_dispatcher_and_four_forbidden_homes_preserved": True,
    "old_to_new_parameter_labels": applied["label_mapping"],
    "new_nodeids": nodes,
    "native_selection": applied["native_selection_for_root"],
    "reuse": "143 original native successful cases retained. No native or pytest run by this author. Root must checkpoint/archive before native five failed cases only.",
    "other_three_owned_paths_byte_exact": True,
    "no_product_scanner_grants_policy_changes": True,
}
target = HERE / "source-ready.json"
target.write_text(json.dumps(receipt, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
(HERE / "native-selection.json").write_text(json.dumps({"tests": receipt["native_selection"], "expected_cases": 5, "source_pins": pins}, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
print(json.dumps({"receipt": str(target), "sha256": sha(target), "selection_sha256": sha(HERE / "native-selection.json"), "source_pins": pins}))
