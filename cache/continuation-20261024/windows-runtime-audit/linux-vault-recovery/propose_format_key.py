"""Cache-only A3 L6 ownership/API and literal public KAT reuse proposal; no project imports."""

from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
HERE = Path(__file__).resolve().parent
OUT = HERE / "format-key-proposal"
CANDIDATE = ROOT / ".cache/si-impl/SI3/candidate/tree"
VAULT = CANDIDATE / "src/trader_safebox/vault"
TESTS = CANDIDATE / "tests/safebox/vault"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pin(path: Path) -> dict[str, object]:
    return {"path": str(path.relative_to(ROOT)), "sha256": sha(path), "bytes": path.stat().st_size}


def tree(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"))


def literal(node: ast.AST):
    # Interpret only existing literal public-vector syntax, never arbitrary source.
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return literal(node.left) + literal(node.right)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name) and node.func.value.id == "bytes" and node.func.attr == "fromhex":
        assert len(node.args) == 1 and not node.keywords
        return bytes.fromhex(literal(node.args[0]))
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "bytes" and len(node.args) == 1 and not node.keywords:
        call = node.args[0]
        assert isinstance(call, ast.Call) and isinstance(call.func, ast.Name) and call.func.id == "range" and len(call.args) == 1 and not call.keywords
        size = literal(call.args[0])
        assert size in (12, 32)
        return bytes(range(size))
    raise ValueError(ast.dump(node))


def constant(path: Path, name: str):
    node = next(item for item in tree(path).body if isinstance(item, ast.Assign) and any(isinstance(target, ast.Name) and target.id == name for target in item.targets))
    return literal(node.value)


def main() -> None:
    OUT.mkdir(exist_ok=False)
    parts = ["fileformat.py", "subkeys.py", "envelope.py", "entry_payload.py", "index_codec.py", "composition.py"]
    source_pins = {name: pin(VAULT / name) for name in ["vaultkey.py", *parts]}
    selected_names = {
        "vaultkey.py": ["VaultKey", "KeyMalformedReason", "VaultKeyMalformedError", "VaultKeyWipedError", "IntakeProblem", "KeyIntake", "read_key_intake"],
        "fileformat.py": ["VaultHeader", "read_header"],
        "subkeys.py": ["Subkeys", "derive"],
        "envelope.py": ["seal_payload", "open_payload", "_valid_subkeys"],
        "entry_payload.py": ["SealedValue", "seal_value", "open_value"],
        "index_codec.py": ["_EntryRecord", "_VaultIndex", "make_record", "make_index", "encode_index", "decode_index", "_capture_record", "_capture_index", "_entry_name", "_namespace", "_uint64"],
        "composition.py": ["_held_keys", "_held_index", "_refuse", "seal_index_file", "open_index_file", "seal_entry_record", "open_entry_record"],
    }
    api = {}
    for name, names in selected_names.items():
        module = tree(VAULT / name)
        by_name = {node.name: node for node in module.body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
        assert set(names) <= by_name.keys()
        for symbol in names:
            node = by_name[symbol]
            if isinstance(node, ast.FunctionDef):
                signature = symbol + "(" + ast.unparse(node.args) + ")" + (" -> " + ast.unparse(node.returns) if node.returns is not None else "")
            else:
                signature = "class " + symbol
            api[name + ":" + symbol] = {"signature": signature, "source_line": node.lineno, "source_sha256": source_pins[name]["sha256"], "function_ast_sha256": hashlib.sha256(ast.dump(node, include_attributes=False).encode()).hexdigest()}
    test_map = {
        "test_vault_key.py": "test_vault_key.py",
        "test_key_intake.py": "test_key_intake.py",
        "test_file_header.py": "test_file_header.py",
        "test_subkeys.py": "test_subkeys.py",
        "test_authenticated_payload.py": "test_authenticated_payload.py",
        "test_entry_payload.py": "test_entry_payload.py",
        "test_index_codec.py": "test_index_codec.py",
        "test_file_composition.py": "test_composition.py",
    }
    paths = ["src/trader/admin/vault/vaultkey.py", "src/trader/admin/vault/fileformat.py"] + ["tests/unit/vault/" + name for name in test_map] + ["tests/unit/vault/test_linux_vault_vectors.py", "tests/fixtures/vault/linux_vault_v1.json"]
    assert len(paths) == 12
    existing = {relative: (ROOT / relative).exists() for relative in paths}
    assert not any(existing.values()), existing
    key_test = TESTS / "test_vault_key.py"
    header_test = TESTS / "test_file_header.py"
    envelope_test = TESTS / "test_authenticated_payload.py"
    composition_test = TESTS / "test_composition.py"
    entry_test = TESTS / "test_entry_payload.py"
    public_master = constant(key_test, "_RAW")
    assert public_master == bytes(range(32))
    kat = {
        "schema": "l6-vault-v1-public-kat",
        "classification": "PUBLIC_SYNTHETIC_TEST_VECTORS_ONLY_NEVER_OPERATOR_KEYS",
        "source_literals_only_no_new_crypto_or_producer_execution": True,
        "tvk1": {"master_hex": public_master.hex(), "text": "tvk1." + constant(key_test, "_KEY_BODY") + "." + constant(key_test, "_CHECK_BODY")},
        "structural_header": {"frame_hex": constant(header_test, "_GOLDEN").hex(), "meaning": "Untrusted structural frame with arbitrary body; not authenticated-file proof."},
        "opaque_envelope": {"master_hex": public_master.hex(), "nonce_hex": constant(envelope_test, "PUBLIC_NONCE").hex(), "payload_hex": constant(envelope_test, "PUBLIC_PAYLOAD").hex(), "generation": 7, "written_utc_ns": 9, "file_hex": constant(envelope_test, "PUBLIC_GOLDEN").hex()},
        "empty_index_file": {"master_hex": public_master.hex(), "nonce_hex": constant(composition_test, "NONCE").hex(), "namespace": "trader", "index_ascii": constant(composition_test, "EMPTY").decode("ascii"), "generation": 7, "written_utc_ns": 11, "file_hex": constant(composition_test, "GOLDEN").hex()},
        "entry": {"master_hex": public_master.hex(), "nonce_hex": constant(entry_test, "NONCE").hex(), "namespace": "trader-test", "name": "alpha", "value_hex": constant(entry_test, "PUBLIC").hex(), "sealed_hex": constant(entry_test, "GOLDEN").hex()},
        "retained_sources": [pin(path) for path in [key_test, header_test, envelope_test, composition_test, entry_test]],
    }
    vector = OUT / "linux_vault_v1.json"
    vector.write_text(json.dumps(kat, indent=2, sort_keys=True, ensure_ascii=True) + "\n", encoding="utf-8")
    proposal = {
        "status": "CACHE_ONLY_EXACT_A3_CORE_FORMAT_KEY_OWNERSHIP_AND_ABI_PROPOSAL_ROOT_CLAIM_REQUIRED",
        "author": "/root/kr4_review",
        "recovery_receipt": pin(HERE / "receipt.json"),
        "exact_proposed_owned_paths": paths, "all12_absent_at_proposal": existing,
        "source_reuse_pins": source_pins, "exact_existing_api_signatures": api,
        "public_API_to_FileVault_owner": {
            "key_module": "VaultKey / KeyMalformedReason / VaultKeyMalformedError / VaultKeyWipedError / KeyIntake / IntakeProblem / read_key_intake; original bytes/view/parse/render/wipe semantics, native1KiB FIFO intake and close ownership preserved.",
            "format_types": "VaultHeader, Subkeys, EntryRecord = _EntryRecord, VaultIndex = _VaultIndex, SealedValue; aliases preserve native typed identity, not duplicate class definitions.",
            "format_operations": ["read_header", "derive", "make_record", "make_index", "encode_index", "decode_index", "seal_index_file", "open_index_file", "seal_entry_record", "open_entry_record"],
            "private_owner_compatibility": ["_held_keys", "_held_index", "_capture_record", "_capture_index", "_entry_name", "_namespace", "_uint64", "_refuse"],
            "selected_native_returns": {"open_index_file": "tuple[VaultHeader, VaultIndex, Subkeys] with selected genuine original opaque key owner retained", "open_entry_record": "new caller-owned existing CORE Secret, not a displayable raw string"},
            "proposed_role_preserving_composition_type": {"name": "FileKeys", "fields": {"current": "Subkeys | None", "next": "Subkeys | None", "problems": "tuple[IntakeProblem, ...]"}, "factory": "derive_intake(intake: KeyIntake) -> FileKeys", "meaning": "Exact typed parser result is derived once at trusted composition; role/problemtuple preserved, masters remain caller-owned and are wiped by composition after derivation, never held by FileVault. Current-first candidate order preserves OPEN vs OPEN_UNDER_NEXT_KEY. No KEY_MALFORMED->KEY_MISSING or derive-fault->KEY_WRONG collapse; invalid constructed shape/crypto failure yields fixed VaultUnavailableError. Owner validates/captures opaque holders, no record-as-capability claim.", "status": "ROOT/interface-owner approval pending; handoff_audit received this proposed ABI before implementation."},
        },
        "single_crypto_importer_placement": {
            "destination": "src/trader/admin/vault/fileformat.py",
            "parts": parts,
            "reason": "L6 explicitly permits AEAD/HKDF imports only in fileformat.py. Retain original algorithms in one CORE module rather than adding six product modules or broadening crypto grants.",
            "allowed_source_transformations": ["Retarget trader_safebox.vault dependencies to existing CORE Secret/Masker/errors/vaultkey only; no cross-import or TMP-SB-L6.", "Collision-safe qualification/renaming of each private helper and its original calls; preserve callback-before-read capture, error precedence, wiping and closed-error behavior. Shared helper collapse only with demonstrated AST equivalence and pinned constants.", "Replace original inter-part _codec/_envelope/_entry calls with exact same owned functions in the sole module. No SimpleNamespace/dynamic import/mutable global dispatch table or placeholder modules.", "Expose EntryRecord/VaultIndex aliases only; no dataclass model redesign or format/schema/default/limit change."],
            "required_implementation_proof": "Precise per-part inverse AST/symbol mapping and literal/known-answer byte equality; do not claim raw whole-module AST exact after intentional consolidation.",
        },
        "tests_reuse": {target: {**pin(TESTS / source), "port": "Reuse meaningful leaf assertions, param domains and independent stdlib HKDF/manualheader/literalJSON oracles. Retarget namespace/module bindings and explicitly review affected static import/placement pins; no assertion weakened or historical execution donated."} for target, source in test_map.items()},
        "shared_KAT": {**pin(vector), "proposed_tracked_path": "tests/fixtures/vault/linux_vault_v1.json", "core_test": "tests/unit/vault/test_linux_vault_vectors.py", "safe_box_parity": "Later actual SI3/SI9 suite reads THIS SAME DATA with its own production module. This proposal does not add an absent-module import, skip or placeholder safebox test; original cached SB literals are byte-mapped now without running them.", "crypto_independence": "Existing independent stdlib HMAC/manual byte layout anchors plus pinned AESGCM library; no second independent AES implementation claimed."},
        "meaningful_additional_controls": ["New CORE adoption namespace loads no Windows backend or trader_safebox module; only fileformat imports AEAD/HKDF and no key/environment value is read.", "FileKeys preserves current/next/problemtuple and source snapshot/capture semantics; genuine next-only successful authentication remains OPEN_UNDER_NEXT_KEY while equal current+next prefers CURRENT.", "Shared literal KAT exactly matches retained tvk1/header/entry/opaque envelope/full empty-index ciphertext; production expected ciphertext is never regenerated into the fixture during test.", "Retain385 key/43FIFO/125header/39subkey/73envelope/82entry/171codec/133composition original source-epoch oracles as reuse basis; newly adopted program bindings need their own coherent focused/native checks, not additional old credit.", "Read existing unfinished test-strength additions27 and held/filevault controls only in their appropriate owner scope; do not repeat accepted private53/finite10 campaigns or mask survivors with constructors/import errors."],
        "interfaces_owned_by_others": {"handoff_audit": ["src/trader/admin/vault/filevault.py", "src/trader/admin/vault/errors.py", "new file IO/states/transaction tests"], "ROOT": ["process_guard.py", "CLI and lazy composition roots", "vault.py namespace/documentation", "exact scope/static contracts/ARM gate provisioning", "Git/HANDOFF/user-decision normalization"], "no_concurrent_shared_edits": True},
        "security_constraints": ["No environmental key read anywhere under src; FIFO fd intake only,1KiB, explicit current/next lines, own close and payload wipe.", "Process protection must precede key intake/crypto in actual root composition; no grant or process-guard claim from these pure modules.", "render_text remains solely the human local vault new-key operation plus its explicit tests; no sign/network/router/account/provider/real-key action.", "Original64byteAAD/header/1MiBfile/512entries/64KiBvalue/HKDFdomains/no-salt/tvk155chars retained. No5s clock policy widening.", "A3 preserves native program KeyManager until SI9; no core import of SAFE_BOX, ignore_imports, frozen INVARIANT edit, or secret-returning newbox socket."],
        "acceptance_limits": "12-path foundation is format/key implementation and shared-data parity only; not full FileVault persistence, L6 CLI adoption, SI3 SAFE_BOX acceptance, SI9 migration or completed Windows removal. Root must claim+sync exact paths before source writes and checkpoint coherent dependencies before native.",
        "actions": {"source_edits": 0, "Git_docs_edits": 0, "project_imports": 0, "tests_native_crypto_network_credentials": 0, "cached_literal_public_fixture_only": True},
        "exact_NEXT": "ROOT approve ABI/12pathownership and publish+sync claim. handoff_audit consumes stable exactformat signatures and proposes full owner/error paths. Then selectively implement in designated existing worktree with explicit AST/KAT preservation receipts; no bulkcopy or routine replay.",
    }
    target = OUT / "proposal.json"
    target.write_text(json.dumps(proposal, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    print(json.dumps({"proposal": str(target), "sha256": sha(target), "KAT_sha256": sha(vector), "paths": len(paths)}))


if __name__ == "__main__":
    main()
