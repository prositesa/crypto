"""Preserve PREP2 inputs and a nonexecuted source countermodel; import no project code."""

from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path


ROOT = Path.cwd()
HERE = Path(__file__).resolve().parent
DURATION = HERE.parent
LOGICAL = (
    "tests/architecture/rules/scope.py",
    "tests/unit/boundary/test_scope_rule.py",
)


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def pin(path: Path) -> dict[str, object]:
    raw = path.read_bytes()
    return {
        "path": path.relative_to(ROOT).as_posix(),
        "sha256": digest(raw),
        "bytes": len(raw),
    }


def save(path: Path, raw: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(raw)


COUNTERMODEL = '''# METADATA ONLY: this text was parsed, never imported or executed.
# Preconditions: scope was imported canonically before this later AST-alias donation.
# Both original helpers and their original _IDENTIFIER_FIELDS remain unchanged.
original_name = ast.Name
original_attribute = ast.Attribute
original_function = ast.FunctionDef

class AliasedName(original_name):
    @property
    def __class__(self):
        return self.reported_class

first = AliasedName(id="plain_a", ctx=ast.Load())
first.reported_class = original_attribute
first.attr = "listen_key"
first.name = "plain_name_a"
first.body = []
first.lineno = 1

second = AliasedName(id="plain_b", ctx=ast.Load())
second.reported_class = original_function
second.attr = "listen_key"
second.name = "user_data_stream"
second.body = []
second.lineno = 2

# A whitelist assembled from current ast aliases now mistakes this custom type for stock.
ast.Name = AliasedName

# The unchanged reference helper is the future oracle, not a duplicated implementation.
# Its ordered identifier results follow from its frozen isinstance loop:
# scope._identifiers(first)  == ["plain_a", "listen_key"]
# scope._identifiers(second) == ["user_data_stream", "plain_b"]
# A cache of matching field groups keyed only by type(first) stores ("id", "attr").
# Reusing it for second instead yields ["plain_b", "listen_key"].
# All read fields exist: this is a changed finding/origin/order, not an incidental exception.
# A future negative test must restore ast.Name in finally/monkeypatch teardown.
'''


def main() -> None:
    inputs: list[dict[str, object]] = []
    for logical in LOGICAL:
        current = ROOT / logical
        private = DURATION / "runtime-source" / logical
        current_raw, private_raw = current.read_bytes(), private.read_bytes()
        if current_raw != private_raw:
            raise RuntimeError("declared current/private input drift")
        tree = ast.parse(current_raw, filename=logical)
        current_copy = HERE / "preimages/current" / logical
        private_copy = HERE / "preimages/private-duration" / logical
        save(current_copy, current_raw)
        save(private_copy, private_raw)
        inputs.append({
            "logical_path": logical,
            "role": "architecture SCOPE rule" if logical == LOGICAL[0] else "existing boundary scope-rule test module",
            "current": pin(current),
            "private_duration": pin(private),
            "preimages": [pin(current_copy), pin(private_copy)],
            "raw_exact": True,
            "whole_AST_including_locations_exact": True,
            "whole_AST_including_locations_sha256": digest(ast.dump(tree, include_attributes=True).encode()),
            "test_function_definitions_not_collected": sum(isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef) and n.name.startswith("test_") for n in ast.walk(tree)),
            "assert_nodes_not_executed": sum(isinstance(n, ast.Assert) for n in ast.walk(tree)),
        })

    rule_tree = ast.parse((ROOT / LOGICAL[0]).read_bytes())
    anchors: list[dict[str, object]] = []
    for node in rule_tree.body:
        names = []
        if isinstance(node, ast.FunctionDef):
            names = [node.name]
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names = [node.target.id]
        if any(name in {"_IDENTIFIER_FIELDS", "_identifiers", "_stream_findings", "_docstring_ids", "scan_scope_law"} for name in names):
            anchors.append({
                "name": names[0], "line": node.lineno, "end_line": node.end_lineno,
                "AST_including_locations_sha256": digest(ast.dump(node, include_attributes=True).encode()),
            })

    model_tree = ast.parse(COUNTERMODEL, filename="SOURCE_ONLY_COUNTERMODEL_NOT_EXECUTED")
    basis_paths = [
        DURATION / "scope-stream-source-complexity-diagnosis-worker-v1.json",
        DURATION / "scope-stage-runtime-completed-independent-execution-peer-r11-v1.json",
    ]
    report = {
        "status": "STOP_UNACCEPTED_SOURCE_COUNTERMODEL_NO_CANDIDATE_OR_EXECUTION",
        "author": "worker_failure_review / SAME R11 /01a16039",
        "scope": {"logical_source_paths_exact2": list(LOGICAL), "new_production_or_test_candidate_paths": [], "actual_files_modified": False},
        "authorization": "Parent bounded CACHE PREP2; preserve subclass/custom __class__/alias-donation semantics or stop with countermodel. No import, scanner, runtime, benchmark or static jobs.",
        "basis": [pin(path) for path in basis_paths],
        "inputs": inputs,
        "anchors": anchors,
        "countermodel": {
            "evidence_class": "SOURCE_INFERRED_NOT_EXECUTED",
            "text": COUNTERMODEL,
            "text_sha256": digest(COUNTERMODEL.encode()),
            "syntax_AST_sha256": digest(ast.dump(model_tree, include_attributes=True).encode()),
            "syntax_parse_only": True,
            "affected_candidate_direction": "A per-scan type cache whose eligibility/original-stock whitelist comes from current ast aliases, or which reuses a first node's isinstance matches for the same actual type.",
            "original_mechanism": "The frozen _IDENTIFIER_FIELDS retains original class objects. isinstance may additionally consult an instance's custom __class__. Thus the Name-subclass is always an actual Name, and can also report Attribute or FunctionDef per instance. FunctionDef precedes Name, while Attribute follows Name in the original loop.",
            "source_expected_first_identifiers": ["plain_a", "listen_key"],
            "source_expected_second_identifiers": ["user_data_stream", "plain_b"],
            "naive_cached_second_identifiers": ["plain_b", "listen_key"],
            "expected_semantic_difference": "The second identifier stream finding changes from user_data_stream to listen_key. No missing attribute or TypeError is needed.",
            "not_a_universal_impossibility_proof": True,
            "safer_variant_not_implemented_or_proven": "An independently retained defining-stock anchor could reject this custom class and fall back to the unchanged helper. This receipt does not claim that a current module alias, type name or __module__ string supplies that anchor, nor prove callback-safe invalidation if live node fields or class metadata mutate while extraction runs.",
            "future_negative_oracle": "Using the unchanged original helper as reference, construct both nodes, donate ast.Name only after defining the helper, then require exact ordered identifier and SCOPE-STREAM Violation equality. Restore aliases afterward. Do not infer equivalence from two implementations sharing the same current-alias whitelist.",
        },
        "preservation": {
            "source_and_test_changes": 0,
            "existing_test_bytes_assertions_decorators": "Exact preserved preimages; no candidate test edit.",
            "one_bounded_AST_patch_inverse": "NOT_CREATED: stopped before the first source/test patch; there is no claimed optimization/inverse or append-only control execution.",
            "folded_children_grants_regex_live_values_finding_details_order_laws": "Untouched.",
            "old_RED_evidence": "Immutable basis pins only; no old outcome relabeling or rerun.",
        },
        "claim_limits": {
            "project_imports": 0, "scanner_invocations": 0, "functional_jobs": 0, "static_jobs": 0,
            "benchmarks": 0, "Clock_probes": 0, "performance_or_timeout_cause_claim": False,
            "ROOT_or_peer_acceptance": False,
            "next_step": "Root may close this optimization direction as unproven, or separately approve a concrete minimal stock-origin and callback-safe fallback contract before any candidate. Existing scope law and budgets stay unchanged.",
        },
    }
    report_path = HERE / "source-countermodel-and-preimage-review-worker-v1.json"
    save(report_path, (json.dumps(report, indent=2, ensure_ascii=False) + "\n").encode())
    evidence = [pin(path) for path in sorted((HERE / "preimages").rglob("*.py"))]
    evidence += [pin(report_path), pin(Path(__file__).resolve())]
    manifest_path = HERE / "preparation-evidence-pins-worker-v1.json"
    save(manifest_path, (json.dumps({"pins": evidence}, indent=2) + "\n").encode())
    packet = {
        "status": report["status"], "report": pin(report_path), "evidence_manifest": pin(manifest_path),
        "evidence_count": len(evidence), "countermodel_executed": False,
        "candidate_source_or_test_files_created": 0, "statics_executed": False,
        "actual_source_docs_memory_git_sync_router_touched": False,
    }
    packet_path = HERE / "source-static-PREP-packet-worker-v1.json"
    save(packet_path, (json.dumps(packet, indent=2) + "\n").encode())
    print(json.dumps({"packet": pin(packet_path), "report": pin(report_path), "status": packet["status"]}))


if __name__ == "__main__":
    main()
