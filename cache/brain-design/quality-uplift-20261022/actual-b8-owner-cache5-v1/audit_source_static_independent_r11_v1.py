"""Read/hash/AST source-static audit of frozen private NEW5. No product execution."""
import ast
import hashlib
import json
from pathlib import Path

H = Path(__file__).resolve().parent
ROOT = Path("C:/Users/NSDAA/CRYPTO")
Q = H.parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
read = lambda p: json.loads(p.read_bytes())
dump = lambda n: ast.dump(n, include_attributes=False)


def inventory(base):
    return {p.relative_to(base).as_posix(): sha(p) for p in sorted(base.rglob("*")) if p.is_file()}


def main():
    packet_path = H / "source-static-preparation-packet-linux-01a16039-v1.json"
    assert sha(packet_path) == "4a7cdd8e08b859bfda4a69b0accb3ee1945fd475de31d4b15beaf1c4f098800f"
    packet = read(packet_path)
    assert packet["status"] == "CACHE_NEW5_SOURCE_STATIC_ONLY_PENDING_INDEPENDENT_REVIEW_AND_RUNTIME_GRANT"
    targets = ["src/trader/agent/brain/__init__.py", "src/trader/agent/brain/prompts.py", "src/trader/agent/brain/check.py", "tests/unit/brain/test_prompt_binding.py", "tests/unit/brain/test_output_check_owner.py"]
    basis = {
        "actual-b8-owner-cache5-root-grant-v1.json": "4c3a9153a64805ab817fe7fe72d900b2d3b5cd15bbca4e0dd2d7d071400595e2",
        "actual-b8-owner-cache5-root-grant-type-addendum-v1.json": "6c53ba740a1258de2df152ab5c88be49f4b3fc7c955c8a535c4dfed47a044f7f",
        "actual-b8-owner-integration-contract-linux-01a16039-v1.json": "8c7e13c31b4745b9dd7d13479b058db679d329ddbe47e76d960ac98f1b8c73ab",
        "actual-b8-owner-contract-root-review-v1.json": "40a2a3a5db060566ff9c8104cda63df693c229c4bcba166557d457c071bdcfd8",
    }
    assert all(sha(Q / p) == value for p, value in basis.items())
    assert packet["basis"] == {p: basis[p] for p in packet["basis"]}
    assert read(Q / "actual-b8-owner-cache5-root-grant-v1.json")["exact_NEW5"] == targets
    evidence_path = H / packet["evidence_pins_file"]
    assert sha(evidence_path) == packet["evidence_pins_sha256"]
    evidence = read(evidence_path)
    assert len(evidence) == packet["evidence_files"] == 268
    for relative, value in evidence.items():
        path = H / relative
        assert path.resolve().is_relative_to(H)
        assert sha(path) == value, relative
    source_pins = packet["source_pins"]
    originals = packet["original_raw_dependencies"]
    assert len(source_pins) == 29 and len(originals) == 24
    assert set(source_pins) - set(originals) == set(targets)
    assert inventory(H / "source") == inventory(H / packet["frozen_snapshot"]) == source_pins
    assert all(sha(ROOT / p) == value for p, value in originals.items())
    assert all(not (ROOT / p).exists() for p in targets)
    assert read(H / "source-pins-final-v1.json") == source_pins
    assert read(H / "original-raw-dependency-pins-v1.json") == originals
    trees = {p: ast.parse((H / "source" / p).read_bytes(), filename=p) for p in targets}
    init = trees[targets[0]]
    assert len(init.body) == 1 and isinstance(init.body[0], ast.Expr) and isinstance(init.body[0].value, ast.Constant) and type(init.body[0].value.value) is str
    for path in targets[:3]:
        for node in ast.walk(trees[path]):
            if isinstance(node, ast.Import):
                imports = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                assert node.level == 0
                imports = [node.module]
            else:
                continue
            assert all(name and (name.split(".")[0] in {"hashlib", "collections", "dataclasses", "typing", "trader_domain"} or name == "trader.agent.brain.prompts") for name in imports), (path, imports)
        assert not any(isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in {"__import__", "eval", "exec", "compile", "open"} for node in ast.walk(trees[path]))
    forecasts, anchors, asserts = {}, {}, {}
    for path, tree in trees.items():
        anchors[path] = [{"name": node.name, "line": node.lineno, "end_line": node.end_lineno, "whole_AST_sha256": hashlib.sha256(dump(node).encode()).hexdigest(), "assert_atoms": sum(isinstance(child, ast.Assert) for child in ast.walk(node))} for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]
        asserts[path] = sum(isinstance(node, ast.Assert) for node in ast.walk(tree))
        if path.startswith("tests/"):
            group = []
            for function in tree.body:
                if not isinstance(function, ast.FunctionDef) or not function.name.startswith("test_"):
                    continue
                count = 1
                for decorator in function.decorator_list:
                    assert isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == "parametrize"
                    assert isinstance(decorator.args[1], (ast.List, ast.Tuple))
                    count *= len(decorator.args[1].elts)
                group.append({"function": function.name, "AST_forecast_only": count})
            forecasts[path] = group
    assert anchors == read(H / "source-AST-anchors-v1.json")
    assert forecasts == packet["test_forecast"]
    forecast_counts = {p: sum(row["AST_forecast_only"] for row in rows) for p, rows in forecasts.items()}
    assert forecast_counts == {targets[3]: 21, targets[4]: 44}
    assert sum(forecast_counts.values()) == packet["forecast_cases_not_collected"] == 65
    static_path = H / packet["statics_receipt"]
    assert sha(static_path) == packet["statics_receipt_sha256"] == "892119ac9308759e4a26d0cdaaa125f0c79963ea6cad42c7ad7f6acce75433d7"
    static = read(static_path)
    assert static["status"] == "GREEN_SOURCE_STATIC_ONLY" and static["new_files"] == targets
    assert static["source_files"] == len(static["source_pins"]) == 28
    assert static["config_sha256"] == source_pins["pyproject.toml"] == originals["pyproject.toml"]
    assert {p: row["sha256"] for p, row in static["source_pins"].items()} == {p: value for p, value in source_pins.items() if p != "pyproject.toml"}
    assert read(H / "statics-v5/source-pins-before.json") == static["source_pins"]
    for p, row in static["source_pins"].items():
        assert row["new"] == (p in targets)
        assert row["actual_preimage_sha256"] == (None if p in targets else originals[p])
    assert len(static["rows"]) == 16
    for row in static["rows"]:
        assert row["exit"] == 0
        for stream in ("stdout", "stderr"):
            assert sha(H / "statics-v5" / (row["label"] + "." + stream)) == row[stream + "_sha256"]
        assert (H / "statics-v5" / (row["label"] + ".stderr")).read_bytes() == b""
    for index, path in enumerate(targets):
        for label in (str(index) + "-format-preparation", str(index) + "-ruff", str(index) + "-format"):
            row = next(r for r in static["rows"] if r["label"] == label)
            assert row["stdin_sha256"] == source_pins[path]
            assert row["argv"][row["argv"].index("--stdin-filename") + 1] == path
            assert "--config" in row["argv"]
        assert (H / "statics-v5" / (str(index) + "-ruff.stdout")).read_text().strip() == "[]"
        assert (H / "statics-v5" / (str(index) + "-format.stdout")).read_bytes() == b""
        assert (H / "statics-v5" / (str(index) + "-format-preparation.stdout")).read_bytes() == (H / "source" / path).read_bytes()
    mypy = next(r for r in static["rows"] if r["label"] == "strict-mypy")
    assert "--strict" in mypy["argv"] and "--no-incremental" in mypy["argv"] and "--follow-imports=silent" in mypy["argv"]
    assert mypy["argv"][-5:] == targets
    assert (H / "statics-v5/strict-mypy.stdout").read_text().strip() == "Success: no issues found in 5 source files"
    assert sha(H / "prepare_source_statics_linux_01a16039_v1.py") == static["helper_sha256"]
    assert static["product_imports_collection_functional"] == 0 and packet["runtime"]["functional_runs"] == 0
    scanners = read(H / "original-architecture-scanner-pins-v1.json")
    assert len(scanners) == 7
    assert all(sha(ROOT / p) == sha(H / "original-architecture-helpers" / p) == value for p, value in scanners.items())
    projection = read(H / "original-HYG-scope-projection-v1.json")
    assert projection["source_findings"] == packet["source_scanner_findings"] == []
    assert projection["new_package_content_findings"] == packet["expected_nonclear_package_findings"]
    assert len(projection["new_package_content_findings"]) == 2 and {r["rule"] for r in projection["new_package_content_findings"]} == {"SCOPE-EMPTY"}
    assert {r["path"] for r in projection["new_package_content_findings"]} == set(targets[1:3])
    assert projection["metadata_only_conftest"] is True and projection["product_imports_collection_functional"] == 0
    assert not list((H / "source").rglob("*.pyc"))
    assert inventory(H / "source") == inventory(H / packet["frozen_snapshot"]) == source_pins
    assert all(sha(ROOT / p) == value for p, value in originals.items())
    out = {
        "status": "CLEAR_FROZEN_CACHE_NEW5_SOURCE_STATIC_ONLY_RUNTIME_AND_ACTUAL_OPENING_PENDING",
        "reviewer": "/root/r11_feasibility; independent of source author linux",
        "packet_sha256": sha(packet_path), "evidence_pins_recomputed": 268, "basis_pins_recomputed": basis,
        "source29_frozen29_exact": True, "original24_dependencies_current_raw_exact": True,
        "actual_NEW5_still_absent": True, "NEW5_source_pins": {p: source_pins[p] for p in targets},
        "reviewed_full_NEW5_source_and_all_tests": True, "production_imports_core_owned_child_and_L0_stdlib_only": True,
        "new_case_AST_forecast_by_module": forecast_counts, "new_cases_AST_forecast_not_collection_or_runtime": 65,
        "new_test_family_count": sum(len(v) for v in forecasts.values()), "source_assert_nodes_by_module": asserts,
        "static_raw_rows_all_exit0": len(static["rows"]), "strict_mypy_targets": 5,
        "static_platform_limit": "Existing locked Windows venv; canonical original config/stdin and private source29. No Linux functional result, test collection or runtime implied.",
        "original_scanner7_raw_exact_and_projection_pins_checked": True,
        "source_scanner_findings": [], "expected_package_findings": projection["new_package_content_findings"],
        "source_review_conclusions": [
            "Factory snapshots original exact request/pack, validates original template before rendering, embeds exact canonical full pack and holds context/request-frame bytes before ports. SelfReview-only fixture separates original market hash from full-pack/text/frame hashes.",
            "Frame/canonical validator are captured before BEGIN; unchanged exact native bytes offered once. Same-owner pending reservation prevents distinct-ID synchronous reentry. Seen IDs persist through ambiguous attempts; no automatic request retry/reselection.",
            "Supplied C9 arithmetic is recalculated after BEGIN. Trusted synchronous link must enforce the passed timeout. No default timeout/readiness/model selection or native Clock/UTC/deadline ownership is inferred here.",
            "Original strict B1 CALL_RESULT decoding and canonical B2 validation preserve transportABSTAIN, OK+parserAbstain and Parsed NO_TRADE distinctions. No AI_CALL/CYCLE_SKIPPED/ABSTAIN is fabricated on local refusal.",
            "Terminal fake sink accepts immutable correlation facts before result release; ordinary sink/cleanup failures withhold output. Active BaseException identity and first cleanup control precedence survive subsequent owned cleanup faults; owned aliases are cleared before fresh fixed ordinary refusal."
        ],
        "limits": [
            "Trusted composition/private Python ownership conventions only; no hostile heap/class/global mutation, concurrency, durable replay or memory-erasure isolation claim.",
            "Supplied role-card version/hash/text and C9 values require the future original owners. This prototype does not enforce provider READY/STRONG, approved card-book activation, settings-range ownership, original clock coordinates, durable journal or real bounded process transport.",
            "Synthetic request UTC samples and fake remaining durations test supplied consistency only. They do not establish same native clock or physical timeout enforcement.",
            "Expected SCOPE-EMPTY2 is retained NONCLEAR CFE-S01. No actual child/AR-B-10/phase/pyproject/architecture opening, B6/B7/L8/attestd activation, B8 full acceptance, financial authority or measured quality gain."
        ],
        "findings": [], "functional_import_collection_tool_reruns_by_peer": 0,
        "actual_source_HF_memory_git_sync_or_candidate_edits_by_peer": False,
        "runtime_or_actual_adoption_granted_by_this_review": False,
        "peer_helper_sha256": sha(Path(__file__)),
    }
    target = H / "source-static-independent-peer-r11-v1.json"
    assert not target.exists()
    target.write_bytes((json.dumps(out, indent=2) + "\n").encode())
    print(json.dumps({"receipt": str(target), "sha256": sha(target), "status": out["status"], "forecast_only": 65, "actual_CFE_S01_clear": False}))


if __name__ == "__main__":
    main()
