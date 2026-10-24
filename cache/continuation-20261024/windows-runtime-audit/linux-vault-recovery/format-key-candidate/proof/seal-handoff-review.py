"""Seal the independent source-only review; never imports a producer module."""

import ast
import hashlib
import json
from pathlib import Path

PROOF = Path(__file__).resolve().parent
SOURCE = PROOF.parent / "source"
ROOT = PROOF.parents[5]


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


ready_raw = (PROOF / "source-ready.json").read_bytes()
ready = json.loads(ready_raw)
assert sha(ready_raw) == "356235687054edb6d62a1f62795ad85188b4b8893c811cc17130a1fd33d230f1"
integrity_raw = (PROOF / "handoff-integrity-intermediate.json").read_bytes()
integrity = json.loads(integrity_raw)
assert len(integrity["files"]) == 12
assert integrity["mapped_nodes"] == 94
assert not integrity["mismatches"]
assert integrity["vaultkey_all_AST_except_module_doc_namespace_exact"]
for relative, pin in ready["files"].items():
    assert sha((SOURCE / relative).read_bytes()) == pin["sha256"]
tree = ast.parse((SOURCE / "src/trader/admin/vault/fileformat.py").read_bytes())
nodes = {node.name: node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
new_pins = {name: sha(ast.dump(nodes[name], include_attributes=False).encode()) for name in ("FileKeys", "derive_intake")}
assert {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("trader_safebox")} == set()
kat = json.loads((SOURCE / "tests/fixtures/vault/linux_vault_v1.json").read_bytes())
assert kat["classification"] == "PUBLIC_SYNTHETIC_TEST_VECTORS_ONLY_NEVER_OPERATOR_KEYS"
assert {"tvk1", "structural_header", "opaque_envelope", "empty_index_file", "entry"} <= kat.keys()
errors = ROOT / ".cache/continuation-20261024/windows-runtime-audit/linux-vault-recovery/transaction-owner-candidate/proof/errors-pin-qualification.json"
assert sha(errors.read_bytes()) == "cd64bc00002e1e6733697e28d1643ae1723423d68c0b8ef560acc557af4b2747"
review = {
    "status": "CLOSED_SOURCE_ONLY_ISSUES_EMPTY_NATIVE_PENDING",
    "reviewer": "/root/handoff_audit",
    "author": "/root/kr4_review",
    "issues": [],
    "source_ready": {"path": str(PROOF / "source-ready.json"), "sha256": sha(ready_raw)},
    "all12_before_after_pins_verified": ready["files"],
    "independent_integrity": {"path": str(PROOF / "handoff-integrity-intermediate.json"), "sha256": sha(integrity_raw), "mapped6_parts": 6, "mapped94_AST_nodes_exact_after_declared_names_only": True, "vaultkey_whole_AST_except_module_doc_and_namespace_exact": True, "no_crypto_algorithm_reimplementation": True},
    "new_definitions_AST_pins": new_pins,
    "semantic_review": {
        "FileKeys": "Exactly current/next/problems; native Subkeys opaque holders and exact IntakeProblem tuple validated; invalid consistent shape refuses, redacted repr/str/format; no master fields. It remains data, not signing authority.",
        "derive_intake": "Exact native KeyIntake only; capture current/next/problems before any derive callback; current and next retain explicit role and order including equal IDs. Native parser problems retained, never collapsed into missing or wrong-key. Invalid shape or foreign derivation errors give fixed VaultUnavailableError outside handler.",
        "secret_lifetime": "derive_intake deletes intake and clears all raw master/derived temporaries before outward error. Masters remain explicitly caller-owned and must be wiped by composition; no claim of impossible Python immutable/native-memory erasure. Existing derive buffer zeroing and key/view lifetime bodies independently AST-identical to retained kernel.",
        "selection": "Existing open_payload/open_index_file selection semantics remain exact; new role tests build current-first candidates and assert actual selected native holder identity, including equal current/next key IDs.",
        "composition": "Consolidation symbol collisions resolved by declared part-specific private names; all94 nodes independently match originals after this mapping. No SAFE_BOX cross-import, path/env/time/network/CLI/signing addition in facade. vaultkey FIFO intake remains existing native body with fd ownership/1KiB cap.",
        "test_controls": "Read all new sharedKAT/role/problem/capture/foreign-failure/sole-importer controls: valid synthetic positives, actual current-first identity, no derivation for problems, malformed typed-shape refusals, and callback capture control are causal source assertions. Not executed in this review.",
    },
    "retained_test_authority": {"mapped215_definitions_399_assertions": "Author inverse mapping retained; not rerun or represented as independent runtime credit", "six_layout_controls": "Intentional former split-module closure now selects exact leaf function groups; new full-facade import and sole-AEAD/KDF-importer assertion supplies placement coverage", "shared_public_KAT_sha256": ready["shared_KAT_byte_exact"], "shared_KAT_sections": ["tvk1", "structural_header", "opaque_envelope", "empty_index_file", "entry"], "new25_cases": "Source-enumerated expectation only; actual collection not performed"},
    "errors_dependency": {"original_dcdb_pin_preserved": True, "qualified_current_pin": "86d558afded7f668ec0f49d782692fe92404e755a27187b89aae5d03a96a09fa", "qualification_receipt_sha256": sha(errors.read_bytes()), "meaning": "Only platform-neutral class docstring/blank-line formatting; no error API variance"},
    "actions": {"project_imports": 0, "tests_native_crypto_network": 0, "tracked_writes_Git_docs": 0},
    "acceptance_limits": ["Source review only; actual coherent WT mypy and adopted CORE namespace/native controls pending ROOT apply/checkpoint.", "No donated retained1429 or new collection/pass totals.", "Writer4 independent review is separate; public CLI, processguard, fullCRUD/rotation/restore, real5s/crash, ARM, L6/L7 and SI9 completion not implied."],
}
path = PROOF / "handoff-independent-review.json"
path.write_text(json.dumps(review, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"path": str(path), "sha256": sha(path.read_bytes()), "status": review["status"], "issues": []}))
