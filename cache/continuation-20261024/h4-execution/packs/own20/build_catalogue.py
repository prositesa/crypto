"""Build cache-only H4 candidate metadata; never import or execute project code."""

import ast
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
CONTINUATION = ROOT / ".cache/continuation-20261024"
ASSEMBLY = CONTINUATION / "linux-archives/P4-H4-ASSEMBLED"
PACK = Path(__file__).resolve().parent
PROPOSAL = CONTINUATION / "h4-inventory/own20-proposal.json"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def save(name: str, data: object) -> None:
    (PACK / name).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def scopes(tree: ast.AST, prefix: str = "") -> dict[str, ast.AST]:
    result: dict[str, ast.AST] = {}
    for node in getattr(tree, "body", []):
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            name = prefix + node.name
            result[name] = node
            result.update(scopes(node, name + "."))
    return result


def main() -> None:
    proposal_bytes = PROPOSAL.read_bytes()
    proposal = json.loads(proposal_bytes)
    manifest_bytes = (ASSEMBLY / "manifest.json").read_bytes()
    manifest = json.loads(manifest_bytes)
    assert manifest["head"] == "b9096e80e6332ed7c37cd08ca5c6979001ea9a80"
    assert len(manifest["files"]) == 1256
    assert manifest["archive_sha256"] == sha((ASSEMBLY / "source.zip").read_bytes())
    original = PACK / "original-proposal.json"
    if original.exists():
        assert original.read_bytes() == proposal_bytes
    else:
        original.write_bytes(proposal_bytes)

    legacy_checks = {
        path: sha(Path(path).read_bytes()) == expected
        for path, expected in proposal["legacy_tables_read_sha256"].items()
    }
    assert all(legacy_checks.values())
    mutations = []
    checks = []
    pins = {}
    for index, candidate in enumerate(proposal["candidates"]):
        relative = candidate["path"]
        source_bytes = (ASSEMBLY / "source" / relative).read_bytes()
        actual_sha = sha(source_bytes)
        assert actual_sha == manifest["files"][relative] == candidate["file_sha256"]
        pins[relative] = actual_sha
        source = source_bytes.decode("utf-8")
        lines = source.splitlines(keepends=True)
        node = scopes(ast.parse(source))[candidate["scope"]]
        scoped = "".join(lines[node.lineno - 1 : node.end_lineno])
        old = candidate["one_scoped_patch"]["old"]
        new = candidate["one_scoped_patch"]["new"]
        assert scoped.count(old) == 1
        mutated = (
            "".join(lines[: node.lineno - 1])
            + scoped.replace(old, new, 1)
            + "".join(lines[node.end_lineno :])
        )
        ast.parse(mutated)
        selector = candidate["expected_failure_testnode"]
        test_file, test_name = selector.split("::", 1)
        test_name = test_name.split("[", 1)[0]
        test_bytes = (ASSEMBLY / "source" / test_file).read_bytes()
        test_sha = sha(test_bytes)
        assert test_sha == manifest["files"][test_file]
        pins[test_file] = test_sha
        test_scopes = scopes(ast.parse(test_bytes))
        blocked = candidate["id"] == "H4-OWN-08"
        if blocked:
            assert test_name not in test_scopes
            test_location = None
        else:
            assert test_sha == candidate["baseline_test_source_sha256"]
            test_node = test_scopes[test_name]
            test_location = {
                "path": test_file,
                "first_line": test_node.lineno,
                "last_line": test_node.end_lineno,
                "sha256": test_sha,
            }

        ordinal = int(candidate["id"].rsplit("-", 1)[1])
        if ordinal <= 9:
            requirement = (
                "H1: same-InstrumentKey sole-pending ADD/replacement admission; "
                "evaluator and independent verifier enforce their own boundary. "
                "H4: >=20 new risk-critical mutants, not repeated old-task credit."
            )
        elif ordinal <= 22:
            requirement = (
                "H2: native whole-order collateral rounding, exact fee/index, maximum "
                "feasible native quantity step and actual cash/count utilization; "
                "independent approval cash primitive stays independent. H4 new-own credit."
            )
        else:
            requirement = (
                "H2 independent approval cash primitive: validate the exact original "
                "captured Fraction before copying/normalizing away malformed fields."
            )
        evaluator_conflict = ordinal in {1, 2, 5, 7, 9}
        failure = candidate["independent_expected_failure"]
        if ordinal == 1:
            failure = (
                "The selected test's exact POSITION_CONFLICT assertion must fail. "
                "The independent verifier may retain safe refusal as CALC_FAILURE; "
                "that is an evaluator admission-contract kill, not unsafe approval."
            )
        mutations.append(
            {
                "id": candidate["id"],
                "origin": {
                    "task": "H4 newly introduced H1/H2 recovery boundaries",
                    "id": candidate["id"],
                    "catalogue": str(PROPOSAL),
                    "sha256": sha(proposal_bytes),
                    "row_index": index,
                },
                "description": failure,
                "requirement": requirement,
                "path": relative,
                "base_sha256": actual_sha,
                "application": {
                    "kind": "scoped_replace",
                    "scope": candidate["scope"],
                    "old": old,
                    "new": new,
                    "expected_matches": 1,
                },
                "tests": [] if blocked else [selector],
                "primary_nodes": [] if blocked else [selector],
                "target_kind": "python_module",
                "status": "BLOCKED" if blocked else "READY",
                "disposition": (
                    "Missing standalone independent verifier assertion. No execution "
                    "or credit until root separately claims/adds/pins that control."
                    if blocked
                    else "Static candidate only. Fresh same-source baseline and real "
                    "designated assertion failure plus independent causal review required."
                ),
                "expected_assertion": {
                    "any_message_contains": ["POSITION_CONFLICT"] if evaluator_conflict else [],
                },
                "primary_causal_review": {
                    "required": True,
                    "expected_failure": failure,
                    "test_source": test_location,
                    "valid_failure_kinds": ["call-phase AssertionError", "DID NOT RAISE"],
                    "not_credit": [
                        "syntax/application failure",
                        "import/collection/setup error",
                        "timeout",
                        "unrelated assertion",
                        "masked survivor",
                        "semantic duplicate or equivalent",
                    ],
                },
                "novelty": {
                    "reason": candidate["why_new"],
                    "related_but_distinct_legacy": candidate["related_but_distinct_legacy"],
                    "exact_legacy_payload_duplicates": candidate["exact_legacy_payload_duplicates"],
                    "semantic_dedup_disposition": candidate["semantic_dedup_disposition"],
                },
                "additional_context_not_selected": candidate["additional_context_nodes"],
                "planned_primary_node_not_executable": selector if blocked else None,
            }
        )
        checks.append(
            {
                "id": candidate["id"],
                "source_manifest_match": True,
                "scope": candidate["scope"],
                "scope_first_line": node.lineno,
                "scope_last_line": node.end_lineno,
                "old_matches_within_scope": 1,
                "hypothetical_patch_parses_in_memory": True,
                "test_function_present": not blocked,
                "parameterized_suffix": selector.partition("[")[2].removesuffix("]") or None,
                "parameter_suffix_validation": "STATIC_SOURCE_READ_ONLY_NOT_PYTEST_COLLECTION",
            }
        )
    catalogue = {
        "schema": "h4-pack-v1",
        "pack_id": "own20",
        "source_head": manifest["head"],
        "source_manifest_sha256": sha(manifest_bytes),
        "source_archive_sha256": manifest["archive_sha256"],
        "source_file_count": len(manifest["files"]),
        "mutations": mutations,
        "pre_execution_only": True,
        "ready_count": sum(row["status"] == "READY" for row in mutations),
        "blocked_count": sum(row["status"] == "BLOCKED" for row in mutations),
        "actual_baseline_tests": 0,
        "actual_mutant_executions": 0,
        "actual_kills": 0,
        "own20_acceptance_complete": False,
    }
    save("catalogue.json", catalogue)
    save("assembly-scope-checks.json", checks)
    save("selected-source-pins.json", pins)
    save(
        "semantic-dedup.json",
        {
            "status": "BOUNDED_STATIC_DEDUP_NO_EXECUTION_NO_CREDIT",
            "proposal_sha256": sha(proposal_bytes),
            "inventory_sha256": proposal["inventory_sha256"],
            "legacy_payload_rows_compared": proposal["legacy_payload_rows_compared"],
            "legacy_catalogue_bytepins_rechecked": legacy_checks,
            "KR1_AST_comparison": proposal.get("KR1_Cases_readonly_AST_comparison"),
            "new_recovery_target_scope": sorted({row["application"]["scope"] for row in mutations}),
            "peer_bounded_semantic_review": {
                "reviewer": "/root/mv14c_review",
                "result": "No obvious old semantic duplicate in sole-pending or new whole-cash kernels; E/V consumers independently executable.",
                "caveats": "All candidates unexecuted; OWN08 blocked; exact POSITION_CONFLICT/refusal assertions required, not unsafe-approval inference.",
            },
            "excluded_or_not_own_credit": proposal["excluded_or_not_own_credit"],
        },
    )
    save(
        "receipt.json",
        {
            "status": "CACHE_ONLY_CATALOGUE_READY_FOR_ROOT_REVIEW_NO_EXECUTION",
            "root_claim_integration_head": manifest["head"],
            "root_claim_canonical_short": "f9518",
            "source_manifest_sha256": sha(manifest_bytes),
            "source_archive_sha256": manifest["archive_sha256"],
            "original_proposal_sha256": sha(proposal_bytes),
            "catalogue_sha256": sha((PACK / "catalogue.json").read_bytes()),
            "source_pins_sha256": pins,
            "counts": {"candidates": 24, "READY": 23, "BLOCKED": 1, "baseline_tests": 0, "mutant_executions": 0, "kills": 0},
            "static_checks": "24 exact scoped anchors, 24 hypothetical in-memory AST parses, 23 existing named test functions, 1 deliberately missing standalone control.",
            "scope": "Only this cache pack written. No product/test source, Git, HANDOFF, profile or gate execution.",
            "next_step": "Root reviews catalogue/harness and owns any new test assertion and immutable source refresh before releasing execution.",
        },
    )
    print(json.dumps({"catalogue": str(PACK / "catalogue.json"), "sha256": sha((PACK / "catalogue.json").read_bytes()), "receipt_sha256": sha((PACK / "receipt.json").read_bytes()), "READY": 23, "BLOCKED": 1, "executions": 0}))


if __name__ == "__main__":
    main()
