"""Pin the static-only private frame proof; no product imports or functional execution."""

import ast
import hashlib
import json
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
HERE = Path(__file__).resolve().parent
SOURCE = HERE / "source"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
TARGETS = ["tests/unit/brain/framed_exchange_fixture.py", "tests/unit/brain/test_framed_exchange_boundary.py"]
assert not (HERE / "packet.json").exists()
grant_path = HERE.parent / "canonical-frame-testproof-cache2-root-grant-20261022.json"
assert sha(grant_path.read_bytes()) == "91fec30a62825093eea2a126e517f1ac7b6e97123b0b28d695f1ab08eed9bec9"
receipt = json.loads((HERE / "statics-v3/receipt.json").read_bytes())
assert receipt["status"] == "PASS"
assert len(receipt["tools"]) == 5 and all(r["exit"] == 0 for r in receipt["tools"])
assert receipt["findings"] == []
pins = {p.relative_to(SOURCE).as_posix(): sha(p.read_bytes()) for p in sorted(SOURCE.rglob("*")) if p.is_file()}
assert pins == receipt["source_pins"]
assert len(pins) == 24
originals = {rel: h for rel, h in pins.items() if rel not in TARGETS}
assert len(originals) == 22
for rel, expected in originals.items():
    assert sha((ROOT / rel).read_bytes()) == expected
for rel in TARGETS:
    assert not (ROOT / rel).exists()
assert not (SOURCE / "src/trader").exists()
assert not (SOURCE / "src/trader_harness").exists()
assert not (ROOT / "src/trader/agent/brain").exists()
graph = {}
def resolve(module):
    prefix = "src/" if module.split(".")[0].startswith("trader") else ""
    for suffix in (".py", "/__init__.py"):
        rel = prefix + module.replace(".", "/") + suffix
        if (SOURCE / rel).is_file():
            return rel
    return None
for rel in pins:
    if not rel.endswith(".py"):
        continue
    tree = ast.parse((SOURCE / rel).read_bytes(), filename=rel)
    edges = []
    for node in ast.walk(tree):
        modules = []
        if isinstance(node, ast.Import):
            modules = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0
            modules = [node.module] + [node.module + "." + a.name for a in node.names if resolve(node.module + "." + a.name)]
        for module in modules:
            if module.startswith(("trader", "tests")):
                target = resolve(module)
                assert target is not None, (rel, module)
                assert not module.startswith(("trader.", "trader_harness", "trader_safebox"))
                edges.append({"module": module, "path": target})
    graph[rel] = edges
new_ast = {}
for rel in TARGETS:
    tree = ast.parse((SOURCE / rel).read_bytes(), filename=rel)
    functions = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
            count = 1
            for dec in node.decorator_list:
                if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) and dec.func.attr == "parametrize":
                    assert isinstance(dec.args[1], (ast.List, ast.Tuple))
                    count *= len(dec.args[1].elts)
            functions.append({"name": node.name, "line": node.lineno, "end_line": node.end_lineno, "static_case_count": count,
                              "ast_sha256": sha(ast.dump(node, include_attributes=False).encode()), "assertions": sum(isinstance(n, ast.Assert) for n in ast.walk(node))})
    new_ast[rel] = {"sha256": pins[rel], "whole_AST_sha256": sha(ast.dump(tree, include_attributes=False).encode()), "test_functions": functions,
                    "static_case_count": sum(f["static_case_count"] for f in functions), "assertions": sum(isinstance(n, ast.Assert) for n in ast.walk(tree))}
assert new_ast[TARGETS[1]]["static_case_count"] == 52
assert len(new_ast[TARGETS[1]]["test_functions"]) == 19
assert new_ast[TARGETS[1]]["assertions"] == 74
def top_nodes(raw):
    return {n.name: ast.dump(n, include_attributes=False) for n in ast.parse(raw).body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
delta = {}
for rel in TARGETS:
    old = top_nodes((HERE / "history/source-v2" / rel).read_bytes())
    now = top_nodes((SOURCE / rel).read_bytes())
    delta[rel] = {"changed": [k for k in old if old[k] != now.get(k)], "added": [k for k in now if k not in old], "removed": [k for k in old if k not in now]}
assert delta[TARGETS[0]] == {"changed": ["_exchange_closed"], "added": [], "removed": []}
assert set(delta[TARGETS[1]]["changed"]) == {"test_original_b1_refusals_are_closed_without_a_second_parser", "test_port_exception_is_one_call_fixed_failure_and_context_remains_reusable"}
assert set(delta[TARGETS[1]]["added"]) == {"test_port_cannot_donate_a_canonical_validation_failure", "test_unexpected_canonical_validation_return_is_not_a_checked_output", "test_real_b2_range_failure_is_not_upgraded_to_parsed"}
assert delta[TARGETS[1]]["removed"] == []
for directory in ["statics-v2", "statics-v3"]:
    r = json.loads((HERE / directory / "receipt.json").read_bytes())
    for rel, h in r["source_pins"].items():
        p = SOURCE / rel
        if directory == "statics-v2" and rel in TARGETS:
            p = HERE / "history/source-v2" / rel
        assert sha(p.read_bytes()) == h, (directory, rel)
    for row in r["tools"]:
        if row["tool"] == "strict-mypy":
            stem = "mypy"
        else:
            stem = str(TARGETS.index(row["path"])) + "-" + row["tool"]
        assert sha((HERE / directory / (stem + ".stdout")).read_bytes()) == row["stdout_sha256"]
        assert sha((HERE / directory / (stem + ".stderr")).read_bytes()) == row["stderr_sha256"]
proof = {"unchanged_original_py21_and_config1_raw_exact": originals, "all_project_import_edges_closed": graph, "no_original_product_or_test_function_modified": True,
         "new2_AST": new_ast, "v2_to_v3_top_level_AST_delta": delta, "source_v2_runtime": "NOT RUN", "source_v3_runtime": "NOT RUN"}
(HERE / "source-closure-AST-proof-v3.json").write_bytes((json.dumps(proof, indent=2) + "\n").encode())
external_names = [grant_path, HERE.parent / "canonical-frame-exchange-next-contract-root-20261022.json", HERE.parent / "canonical-frame-exchange-independent-design-review-worker-01a16039-v1.json"]
external = {p.relative_to(ROOT).as_posix(): sha(p.read_bytes()) for p in external_names}
evidence = {}
for path in sorted(HERE.rglob("*")):
    rel = path.relative_to(HERE)
    if not path.is_file() or "mypy-cache" in rel.parts or "__pycache__" in rel.parts:
        continue
    evidence[rel.as_posix()] = sha(path.read_bytes())
future = {
    "status": "PLAN_ONLY_SEPARATE_ROOT_AND_PEER_SOURCE_STATIC_REVIEW_AND_RUNTIME_GRANT_REQUIRED",
    "baseline": "Fresh fake-only 52 actual collected IDs, each A/B on x64 and ARM using existing immutable reviewed images, default HOME, no network/accounts/models/process port. This is a forecast, no collected/executed/PASS count yet.",
    "harness_prerequisite": "A separately pinned harness must use canonical module names and unchanged project config/conftest conventions. No module aliases, reverse harness/core import, scanner omission, package opening, original tests execution credit, or old139 donation. Root must review exact image/source/init/test closure and current freeze before execution.",
    "finite_causal_variants": [
        {"mutation": "request hash omits four-byte header", "oracle": "positive roundtrip explicitly compares full-frame hash and rejects payload-only hash"},
        {"mutation": "send offered DTO or placeholder before canonical encoding", "oracle": "port exact-native-bytes, object-identity with encoder output and original CALL_REQUEST decode assertions"},
        {"mutation": "post-port identity validation bypass", "oracle": "five identity/chronology cases require fixed original refusal and exactly one call"},
        {"mutation": "accept an extra response verb", "oracle": "genuine original CALL_CANCEL frame must be refused; no synthetic parser clone"},
        {"mutation": "convert port failure to fabricated ABSTAIN", "oracle": "foreign RuntimeError case requires a fresh fixed exception, no returned result, exactly one call, reusable original context"},
        {"mutation": "preserve donated port GroundingContractError code", "oracle": "four donated closed codes still require UNAVAILABLE; genuine canonical identity failures remain IDENTITY"},
        {"mutation": "remove exact native response-type or predecode-cap check", "oracle": "hostile bytes subclass has forbidden len and callback count; oversize native frame is refused before the observed original decoder"}
    ],
    "execution_limits": "Only one selected discriminating case per variant after a GREEN fresh baseline; preserve every raw RED and restore exact baseline pins. Not arbitrary mutation score. No variant prepared or executed now."
}
packet = {"status": "STATIC_PREPARATION_ONLY_READY_FOR_ROOT_AND_PEER_REVIEW_NOT_RUNTIME_ACCEPTANCE", "scope": "Exactly NEW private test fixture2; no production owner/module/init/API/phase opening; no actual source/docs/HF/memory/Git/sync/router changes.",
          "source_pins": pins, "original_dependency_count": {"py": 21, "config": 1}, "new2": new_ast, "static_case_count_forecast_only": 52, "functional_tests_executed": 0,
          "static_receipt": {"path": "statics-v3/receipt.json", "sha256": sha((HERE / "statics-v3/receipt.json").read_bytes()), "Ruff_commands": 2, "format_commands": 2, "strict_NEW2_commands": 1, "original_scanner_projection_findings": 0},
          "static_limits": "Host Windows static analysis, original helper7 metadata-only conftest PROJECT_ROOT projection. No pytest collection/product runtime imports; no full lint/mypy/import-linter/actual architecture or Linux gate claim.",
          "epoch_history": ["history/draft1: first unexecuted text before None-identity oracle correction", "history/pre-format2 +statics-draft1: literal Ruff/format RED inputs; all raw preserved", "history/source-v2 +statics-v2: Ruff/format PASS; strict comparison-overlap RED preserved; source-inferred donated-error classification corrected in v3", "format3: AST-exact formatting inputs/outputs", "source +statics-v3: final static PASS only; no functional execution"],
          "semantic_delta_v3": "Canonical code preservation is restricted to original outbound/inspection/validation stages. Port/codec failures map UNAVAILABLE, including donated canonical error objects. Reject unexpected validator return types; retain exact codecs and originals. Added7 static cases and an independent predecoder oversize oracle; no old runtime claim transferred.",
          "CFE_S01": "Actual B8/core ownership remains NONCLEAR under original SCOPE-EMPTY. This private test mechanism creates no production owner or exemption.",
          "privacy_and_authority_limits": "Ordinary own error frames clear offered references after helper return; BaseException identity passes through owned finally cleanup. No caller/foreign frame erasure, immutable-memory erasure, private-introspection or arbitrary same-process callback/module rewrite isolation. Returned DTOs may carry INTERNAL answer/repair text. Frame hashes prove exact fake-port bytes only, not delivery/provider READY/model receipt/journal prompt formula/clock/risk/execution authority.",
          "future_functional_causal_plan": future, "external_pins": external, "evidence_pins": evidence}
raw = (json.dumps(packet, indent=2) + "\n").encode()
(HERE / "packet.json").write_bytes(raw)
print(json.dumps({"path": str(HERE / "packet.json"), "sha256": sha(raw), "evidence_pins": len(evidence), "source_files": len(pins), "forecast_cases": 52, "runtime": False}))
