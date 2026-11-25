"""Immutable two-product delivery only; unadopted model tests are evidence, not source."""
from __future__ import annotations

import ast
import copy
import hashlib
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PIN = "ccbbcf527bf7faf95067929e08065534214b885a"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dump(node: ast.AST) -> str:
    return ast.dump(node, include_attributes=False)


def functions(tree: ast.AST, prefix: str = "") -> dict[str, ast.AST]:
    result = {}
    for node in getattr(tree, "body", ()):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            name = prefix + node.name
            if not isinstance(node, ast.ClassDef):
                result[name] = node
            result.update(functions(node, name + "."))
    return result


outside = {}
for name, changed, added in (
    ("paper_risk", {"PaperRiskRepository._complete_primary_effects_with_query_pending"}, set()),
    ("paper_protection", {"publish_checkpoint", "completion_proof"}, {"_checkpoint_effect_completion", "_checkpoint_before_query"}),
):
    before = functions(ast.parse((HERE/f"{name}.original.py").read_bytes()))
    after = functions(ast.parse((HERE/f"{name}.candidate.py").read_bytes()))
    held = {key: dump(value) == dump(after[key]) for key, value in before.items() if key not in changed}
    assert all(held.values())
    assert set(after) - set(before) == added
    outside[name] = {"all_other_original_function_asts_held": True, "count": len(held), "changed": sorted(changed), "added_private_helpers": sorted(added)}

test_path = "tests/unit/store/test_paper_protection_checkpoint.py"
test_sha = hashlib.sha256(subprocess.check_output(["git", "show", f"{PIN}:{test_path}"], cwd=ROOT)).hexdigest()
proof = {
    "status": "FROZEN_CACHE_ONLY_NOT_QUALIFICATION",
    "pin": PIN,
    "decision": "P5-CAUSAL-QUERY-CHECKPOINT-PAIR-20261125 / Root f13aa9b6482336ddfbf276f8b1b5208282020f7f; initial claim7995c333",
    "actual_cause": "X86 ccbb: original first4 checkpoints succeeded; fifth derives all effects with queries=() and refuses VERIFY/FREEZE at PAPER_PRIMARY_EFFECT_EXECUTOR_UNAVAILABLE. PROTECT_FILL already has _protection_discharge. Later original QUERY completion also used protection=None. Neither single evidence domain can complete the mixed whole debt. Native current checkpoint-image deadline remains separate; no savings attribution.",
    "checkpoint_first": "Original publisher retains exact Source require/read deadline/check_checkpoint/current predecessor/fingerprint and transaction order. Private helper contains original debt parse/proof construction under the SAME caller FULL/read_budget. It obtains journal.verified_queries(writer, exact closure.origin.dispatch.key). Existing reader rechecks indexed physical Q/payload/audit and original query origin every call. Derive retains every original effect check. ONLY typed VERIFY/FREEZE/ADOPT/TWO_STABLE_READS unavailability returns no completion; malformed/canonical/foreign/parent/coordinate errors propagate, other effect refusals propagate. Actual physical cover checkpoint still publishes; entire debt remains indexed, with no partial completion row or entry-unfreeze claim.",
    "query_later": "Original _complete_primary_effects_with_query_pending retains same _query_full Writer/actual Q/transaction/current/plan checks and finally retirement. For a PROTECT_FILL debt only, existing fixed _protection_completion callback receives original actual query.event plus journal._event debt. PaperRepository._check_protection_completion is already the unchanged direct completion_proof adapter. No new callback registration/type/authority format or service dependency. The same returned proof is passed to derive AND original immediate replay checker; all existing completion/audit/outbox writes remain in this actual QUERY FULL. Existing typed refusal still leaves the whole debt pending.",
    "historical_proof": "completion_proof retains its original completion-row replay branch unchanged below the new original-QUERY branch. _checkpoint_before_query parses strict actual debt/observed origin, selects only latest checkpoint matching debt.event_id AND original event_ordinal, strictly between debt and query outbox sequences. It enforces strict debt<checkpoint<query audit chronology. Latest unsettled/nonterminal returns no proof, never falls back to older cover. _checkpoint_saved derives original Saved before checkpoint from actual chain; check_checkpoint_closure runs unchanged actual checkpoint row+audit/schema/source-prefix/image/settled-Saved/full fill/position/current stop-or-flat checks. Existing _protection_discharge repeats exact primary/ordinal/causal coordinates. Different fill publication/ordinal, absent/future checkpoint or missing native proof never grants completion.",
    "both_order_replay": "Q-before-checkpoint uses physically verified committed Q in original checkpoint FULL. Checkpoint-before-Q stores cover only while unresolved; later original Q joins that exact historical proof and writes a whole completion. Replay still uses _completion_queries + check_primary_effect_completion_v2 historical predecessor/head filtering and original completion_proof exact checkpoint reference. Foreign/rollback/new-Writer/unknown SQL invalidation of actual indices/current prefix unchanged; no DB/authority cache added.",
    "source_lifecycle": "Read actual Source _observe_reception -> await protect_primary -> _delivery_permission and _complete_primary_observed: permission checks actual operation revocation/caller done/cancelling/deadline, not global empty effect debt. Thus held effect debt does not itself prevent this child unwinding to the existing primary receiver. Receiver readiness still requires no remaining debt; no READY fabricated. Exact original checkpoint consumption candidate/terminal-delivery-required error/outbox/audit/Saved and physical barrier conditions remain untouched. No Source/runtime/fixture/5s6s/TTL change.",
    "preserved": "All original strict data/money/quantity/scope/client/dispatch/parent/current/Owner/Task/freshness/FULL/physical deadline checks remain. No history filter/skip, schema tolerance, partial ACK, new registry/grant/epoch/cache/profiler or donor/authentication fences. Existing setting93cc and dispatch404/59dc pure decoders unchanged.",
    "outside_changed_functions": outside,
    "tests": {"unchanged_path": test_path, "unchanged_sha256": test_sha, "new_tests_adopted": False, "unadopted": "UNADOPTED_MODEL_ONLY retains draft pure E2/H1/Core controls plus original WIP3 patch. They only exercised existing derive/check and would not protect new producer routing; do NOT adopt or claim them as changed-logic regression.", "required": "Existing genuine Fill x86/test3 and tool-selected affected controls are Root-owned required regressions. Actual two-producer/same-FULL behavior not RUN/PASS by author. No invented native witness or new large fixture."},
    "static": "static-cache-02: AST/Ruff stdin/format/strict shadow mypy2 GREEN, fresh canonical cache removed. static01 retained original publish complexity Ruff2 and unadopted test re-export mypy1. Helper extraction fixes measured complexity without noqa; no other broad checks.",
    "lesson_packet": "A valid protection checkpoint and a valid later QUERY are distinct durable evidence domains. Join them causally in either arrival order using original physical readers and full replay checks; never pass empty evidence or emit a partial all-effects completion. If Q is absent, retain the entire debt while preserving the valid cover and return to the original QUERY lifecycle. Use changed-producer regression rather than math-only tests that already pass old source.",
    "limits": "No tracked/source/HANDOFF/ledger edits, runtime/tests/native/fullPG by author. Root owns adoption, full frozen static, SAME integrated review and genuine regression. All18 remain OPEN; no 5s closure, savings or native acceptance claim.",
}
(HERE/"source-proof.json").write_text(json.dumps(proof, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")
files = ["paper_risk.original.py", "paper_risk.candidate.py", "paper_protection.original.py", "paper_protection.candidate.py", "checkpoint-query.patch", "checkpoint-query.inverse.patch", "source-proof.json", "build_candidate.py", "format_candidates.py", "static_prepare.py", "freeze_packet.py"]
files += [str(path.relative_to(HERE)).replace("\\", "/") for folder in (HERE/"static-cache-01", HERE/"static-cache-02", HERE/"format-final") for path in sorted(folder.rglob("*")) if path.is_file()]
manifest = {
    "status": "FROZEN_CACHE_PRODUCT_ONLY_SOURCE_LEASE_RELEASED_TO_ROOT",
    "pin": PIN,
    "adoption_files": {
        "src/trader/store/repos/paper_risk.py": {"path": str(HERE/"paper_risk.candidate.py"), "sha256": sha(HERE/"paper_risk.candidate.py")},
        "src/trader/store/repos/paper_protection.py": {"path": str(HERE/"paper_protection.candidate.py"), "sha256": sha(HERE/"paper_protection.candidate.py")},
    },
    "patch_sha256": sha(HERE/"checkpoint-query.patch"),
    "inverse_sha256": sha(HERE/"checkpoint-query.inverse.patch"),
    "source_proof_sha256": sha(HERE/"source-proof.json"),
    "test_source_unchanged": {test_path: test_sha},
    "unadopted_tests": "UNADOPTED_MODEL_ONLY; not in adoption patch; no regression/runtime credit",
    "files": {name: {"sha256": sha(HERE/name), "bytes": (HERE/name).stat().st_size} for name in files},
}
(HERE/"final-delivery.json").write_text(json.dumps(manifest, indent=2)+"\n")
print(json.dumps({"manifest": str(HERE/"final-delivery.json"), "manifest_sha256": sha(HERE/"final-delivery.json"), "proof_sha256": manifest['source_proof_sha256'], "patch_sha256": manifest['patch_sha256']}, indent=2))
