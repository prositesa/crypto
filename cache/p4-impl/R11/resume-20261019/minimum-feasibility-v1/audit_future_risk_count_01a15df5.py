"""Read/hash/AST/git-show only; no pytest collection or product import/runtime."""

import ast
import hashlib
import json
from pathlib import Path
import subprocess


ROOT = Path("C:/Users/NSDAA/CRYPTO")
BASE = ROOT / ".cache/p4-impl/R11/resume-20261019"
HERE = BASE / "minimum-feasibility-v1"
GATE = ROOT / ".cache/linux-gate"
ANCHOR = "442ea3c98b2bd1d611af1dd9e35a7868c0a25e79"
RISK = "tests/unit/risk/"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def read_json(path):
    raw = path.read_bytes()
    return json.loads(raw), {"path": str(path.relative_to(ROOT)).replace("\\", "/"), "sha256": sha(raw)}


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def tests(text):
    tree = ast.parse(text)
    return [node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_")]


def shape(node):
    return {
        "args": ast.dump(node.args, include_attributes=False),
        "decorators": [ast.dump(item, include_attributes=False) for item in node.decorator_list],
        "async": isinstance(node, ast.AsyncFunctionDef),
    }


def finite_count(text):
    rows = {}
    for node in tests(text):
        count = 1
        for decorator in node.decorator_list:
            if not isinstance(decorator, ast.Call) or not isinstance(decorator.func, ast.Attribute):
                continue
            if decorator.func.attr != "parametrize":
                continue
            assert isinstance(decorator.args[1], (ast.List, ast.Tuple)), node.name
            count *= len(decorator.args[1].elts)
        rows[node.name] = count
    return {"test_definitions": len(rows), "literal_parametrized_cases": sum(rows.values()), "cases": rows}


def freeze_delta(before, after, prefix):
    old = {name: value for name, value in before["pins"].items() if name.startswith(prefix)}
    new = {name: value for name, value in after["pins"].items() if name.startswith(prefix)}
    return {
        "before_files": len(old), "after_files": len(new),
        "added": sorted(set(new) - set(old)),
        "removed": sorted(set(old) - set(new)),
        "changed": sorted(name for name in old.keys() & new.keys() if old[name] != new[name]),
        "unchanged_count": sum(old[name] == new[name] for name in old.keys() & new.keys()),
    }


def main():
    original, original_pin = read_json(BASE / "mapped-economics-v1/focused-before.json")
    anchor, anchor_pin = read_json(BASE / "mapped-economics-v1/fullgate-before.json")
    current, current_pin = read_json(BASE / "stage-a-configured-risk-v1/fullgate-before.json")
    assert anchor["head"] == ANCHOR
    assert len(original["pins"]) == len(anchor["pins"]) == 961
    assert len(current["pins"]) == 966
    risk_pins = {name: value for name, value in current["pins"].items() if name.startswith(RISK)}
    assert all(sha((ROOT / name).read_bytes()) == value for name, value in risk_pins.items())
    risk_delta = freeze_delta(anchor, current, RISK)
    assert risk_delta["added"] == ["tests/unit/risk/test_engine_app.py", "tests/unit/risk/test_paper_fee_model.py"]
    assert risk_delta["removed"] == []
    assert risk_delta["changed"] == ["tests/unit/risk/test_owned_account_source.py", "tests/unit/risk/test_r10_replay_context.py"]
    original_fixture_delta = freeze_delta(original, anchor, RISK)
    assert original_fixture_delta["added"] == original_fixture_delta["removed"] == []
    assert original_fixture_delta["changed"] == ["tests/unit/risk/test_verify_independence.py"]

    old_summary, old_summary_pin = read_json(GATE / "R11-MAPPED-ECONOMICS/run-0002/summary.json")
    old_log = GATE / "R11-MAPPED-ECONOMICS/run-0002/pytest-B.log"
    old_command = next(line for line in old_log.read_text(encoding="utf-8").splitlines() if line.startswith("===== pytest-B:"))
    assert old_command.endswith(" -q tests/unit/risk")
    old_report = old_summary["steps"]["pytest-B"]["report"]
    assert old_summary["head"] == original["head"]
    assert old_report["outcomes"] == {"failed": 1, "passed": 2980}
    assert old_report["deselected"] == 0 and old_report["skips"] == {}
    assert len(old_report["failures"]) == 1
    assert old_report["failures"][0]["id"].endswith("test_coin_wallet_k_consumes_account_headroom_without_reducing_trade_budget")
    assert not any(key in old_report["outcomes"] for key in ("error", "collect", "skipped", "xfailed", "xpassed"))

    changed_shapes = {}
    rename = {
        "test_genuine_entry_uses_actual_genesis_states_and_does_not_double_debit_h1":
        "test_genuine_genesis_without_configuration_refuses_executable_entry"
    }
    for name in risk_delta["changed"]:
        old_text = git("show", f"{ANCHOR}:{name}").decode("utf-8")
        new_text = (ROOT / name).read_text(encoding="utf-8")
        old_nodes = {rename.get(node.name, node.name): shape(node) for node in tests(old_text)}
        new_nodes = {node.name: shape(node) for node in tests(new_text)}
        assert old_nodes == new_nodes
        changed_shapes[name] = {
            "old_test_definitions": len(old_nodes), "new_test_definitions": len(new_nodes),
            "all_test_argument_and_decorator_AST_exact_after_one_documented_rename": True,
            "old_and_new_literal_count": finite_count(new_text)["literal_parametrized_cases"],
            "git_epoch_blob_used_for_AST_only": ANCHOR,
        }

    collection_paths = [
        name for name in anchor["pins"]
        if name == "pyproject.toml" or name == "scripts/linux_gate.py"
        or name == "conftest.py" or name.endswith("/conftest.py")
        or name in {"tests/__init__.py", "tests/unit/__init__.py", "tests/unit/risk/__init__.py"}
    ]
    assert all(anchor["pins"][name] == current["pins"][name] for name in collection_paths)
    assert all(sha((ROOT / name).read_bytes()) == current["pins"][name] for name in collection_paths)
    collection_added = [name for name in current["pins"] if name.endswith("/conftest.py") and name not in anchor["pins"]]
    assert collection_added == []

    added = {name: finite_count((ROOT / name).read_text(encoding="utf-8")) for name in risk_delta["added"]}
    assert added["tests/unit/risk/test_engine_app.py"]["literal_parametrized_cases"] == 38
    assert added["tests/unit/risk/test_paper_fee_model.py"]["literal_parametrized_cases"] == 25
    candidate_path = HERE / "test-candidates-v3/tests/unit/risk/test_engine_feasibility.py"
    candidate_bytes = candidate_path.read_bytes()
    assert sha(candidate_bytes) == "08305dcfc94f62788286e1555b45e1444c9bbbf4be1a7a62f6556771b2e453e1"
    candidate = finite_count(candidate_bytes.decode("utf-8"))
    assert candidate["literal_parametrized_cases"] == 56
    assert "tests/unit/risk/test_engine_feasibility.py" not in current["pins"]
    assert not (ROOT / "tests/unit/risk/test_engine_feasibility.py").exists()

    completed = {}
    for label, number in (("R11-MAPPED-ECONOMICS", "0004"), ("R11-DRY-RUN", "0002"), ("R11-MODEL-FEES", "0004")):
        doc, evidence = read_json(GATE / label / f"run-{number}/summary.json")
        completed[label] = {**evidence, "head": doc["head"], "counts": doc["counts"], "verdict": doc["verdict"], "findings": doc["findings"]}
    assert completed["R11-MAPPED-ECONOMICS"]["verdict"] == "GREEN"
    assert completed["R11-DRY-RUN"]["verdict"] == "GREEN"
    assert completed["R11-MODEL-FEES"]["verdict"] == "RED"
    assert completed["R11-MAPPED-ECONOMICS"]["counts"]["pytest-A"]["passed"] == 23866
    assert completed["R11-DRY-RUN"]["counts"]["pytest-A"]["passed"] == 23904
    assert completed["R11-MODEL-FEES"]["counts"]["pytest-A"]["passed"] == 23956
    assert completed["R11-MODEL-FEES"]["counts"]["pytest-A"]["failed"] == 6
    assert completed["R11-DRY-RUN"]["counts"]["pytest-A"]["passed"] - completed["R11-MAPPED-ECONOMICS"]["counts"]["pytest-A"]["passed"] == 38
    for leg in ("pytest-A", "pytest-B"):
        fee = completed["R11-MODEL-FEES"]["counts"][leg]
        dry = completed["R11-DRY-RUN"]["counts"][leg]
        assert fee["passed"] + fee["failed"] - dry["passed"] - dry["failed"] == 25 + 28

    # Inspect expressions statically without evaluating a single decorator.
    nonliteral = []
    for name in sorted(risk_pins):
        if not name.endswith(".py") or not Path(name).name.startswith("test_"):
            continue
        for node in tests((ROOT / name).read_text(encoding="utf-8")):
            for dec in node.decorator_list:
                if not isinstance(dec, ast.Call) or not isinstance(dec.func, ast.Attribute) or dec.func.attr != "parametrize":
                    continue
                value = dec.args[1]
                if not isinstance(value, (ast.List, ast.Tuple)):
                    nonliteral.append({"file": name, "test": node.name, "expression": ast.unparse(value)})
    nonliteral_dependencies = (
        "src/trader_domain/risk_inputs.py", "src/trader_domain/risk_codes.py",
        "src/trader_domain/risk_intent.py", "src/trader_domain/risk_limits.py",
        "src/trader_domain/contract_family.py", "src/trader_domain/venues.py",
        "src/trader_domain/market_source.py", "src/trader_domain/risk_money.py",
        "src/trader/config/keys.py", "tests/unit/brain/test_ids.py",
    )
    assert all(anchor["pins"][name] == current["pins"][name] for name in nonliteral_dependencies)
    assert all(sha((ROOT / name).read_bytes()) == current["pins"][name] for name in nonliteral_dependencies)
    assert all(anchor["pins"][item["file"]] == current["pins"][item["file"]] for item in nonliteral)
    assert not any("EvaluationPolicy" in item["expression"] for item in nonliteral)

    expected_current = old_report["outcomes"]["passed"] + old_report["outcomes"]["failed"] + sum(row["literal_parametrized_cases"] for row in added.values())
    expected_future = expected_current + candidate["literal_parametrized_cases"]
    assert expected_current == 3044 and expected_future == 3100
    assert all(sha((ROOT / name).read_bytes()) == value for name, value in risk_pins.items())
    report = {
        "schema": "same-r11-future-whole-risk-count-read-only-v1",
        "scope": "Read/hash/AST and read-only git-show/diff only; no pytest collection/import/product runtime/sourcecopy/tracked edits; no live StageA output inspected",
        "frozen_epochs": {"original_whole_risk_run": original_pin, "map_fixture_repaired_published_anchor": anchor_pin, "current_live_frozen_source_metadata_only": current_pin},
        "baseline_whole_risk_raw": {**old_summary_pin, "raw_sha256": sha(old_log.read_bytes()), "command": old_command, "head": old_summary["head"], "outcomes": old_report["outcomes"], "deselected": 0, "skips": {}, "total_executed_cases": 2981, "status": "Actual RED retained, 2980PASS+1FAIL; not relabeled whole-risk GREEN"},
        "baseline_to_repaired_fixture_delta": original_fixture_delta,
        "fixture_count_proof": "Existing independent 12-line mapping-only AST/assertion audit preserves all original definitions and decorators; subsequent closed verifier run0003 was14PASS only, not a new whole-risk run.",
        "repaired_map_to_current_risk_path_delta": risk_delta,
        "changed_existing_test_collection_shapes": changed_shapes,
        "unchanged_collection_infrastructure": {name: current["pins"][name] for name in collection_paths},
        "new_actual_risk_modules": added,
        "candidate_minimum": {"path": str(candidate_path.relative_to(ROOT)).replace("\\", "/"), "sha256": sha(candidate_bytes), **candidate, "not_adopted": True},
        "completed_global_summaries_crosscheck": completed,
        "existing_nonliteral_parametrize_expressions_static_only": nonliteral,
        "nonliteral_count_dependency_pins_unchanged": {name: current["pins"][name] for name in nonliteral_dependencies},
        "nonliteral_review": "All45 expressions are in byte-unchanged risk test modules. Local tuple/dict/golden domains stay identical; enum/registry domains come from the listed byte-unchanged sources. The only dataclass field enumeration is MarketSourceFrame, whose defining domain source is unchanged. No EvaluationPolicy field enumeration appears in a parametrization expression. External brain golden constants defining fixed tuple members are also pinned unchanged.",
        "derivation": "2980 passed +1 known failed =2981 old whole-risk cases; +38 engine_app +25 paper_fee_model =3044 current expected; +56 exact frozen minimum candidate =3100 future expected.",
        "expected_current_whole_risk_cases": expected_current,
        "expected_future_whole_risk_cases_after_exact_minimum56_adoption": expected_future,
        "expected_is_not_observed_run": True,
        "qualifications": [
            "3100 is the independently derived expected whole-risk count after adopting exact56 candidate, with successful collection and no further case/fixture/config edits; future pass outcome is not claimed.",
            "Current source epoch is pinned80d20e1/all966; actual minimum file absent. New getter/fee-wiring/StageA cases under tests/unit/ctl do not enter tests/unit/risk selector.",
            "Old existing risk files changed bodies only with unchanged collection shapes (one honest rename); no extra risk count delta found.",
            "Git show supplies AST only and is not asserted raw-byte-equal across Git LF/local CRLF boundary; hash comparisons use retained local source freezes and actual current raw files.",
            "Whole-tree prior completed summaries are ancillary count crosschecks. Historical fee run0004 is honestly RED23956PASS/6FAIL (extra R10 fields assertion), not GREEN23957PASS/5FAIL; sum passed+failed proves +53 cases. That later R10 repair changes no collection shape. Neither live StageA gate nor a new risk run was read or executed.",
        ],
    }
    destination = HERE / "future-whole-risk-count-independent-01a15df5-v1.json"
    destination.write_text(json.dumps(report, indent=2) + "\n", encoding="ascii")
    print(json.dumps({"receipt": str(destination), "sha256": sha(destination.read_bytes()), "risk_paths_delta": risk_delta, "expected_current": expected_current, "expected_future": expected_future, "nonliteral_expression_count": len(nonliteral)}))


if __name__ == "__main__":
    main()
