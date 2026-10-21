"""Prepare eight causal opaque-envelope mutants; no old mutation evidence transfer."""
from pathlib import Path

here = Path(__file__).resolve().parent
code = (here.parent / "file-header-v1/run_mutations_01a16039.py").read_text(encoding="utf-8")
golden = "test_independent_fixed_offset_header_and_ciphertext_golden"
nonce = "test_success_calls_nonce_once_and_callback_error_loses_text_and_context"
mutants = [
    {"id": "E01-seal-AAD", "before": "subkeys.index.encrypt(nonce, payload, header)", "after": 'subkeys.index.encrypt(nonce, payload, b"")', "tests": [golden]},
    {"id": "E02-open-AAD", "before": "aad, body = data[:HEADER_BYTES], data[HEADER_BYTES:]", "after": "aad, body = data[:HEADER_BYTES - 1], data[HEADER_BYTES:]", "tests": [golden]},
    {"id": "E03-authentication-bypass", "before": "plaintext = candidate.index.decrypt(header.nonce, body, aad)", "after": "plaintext = body[:-_TAG_BYTES]", "tests": ["test_all_bits_of_generation_time_nonce_body_authenticate[32-40]"]},
    {"id": "E04-physical-tag-cap", "before": "len(payload) <= MAX_FILE_BYTES - HEADER_BYTES - _TAG_BYTES", "after": "len(payload) <= MAX_FILE_BYTES - HEADER_BYTES", "tests": ["test_documented_physical_mib_limit_includes_header_and_tag_before_nonce"]},
    {"id": "E05-header-nonce", "before": "now_ns,\n                    nonce,\n                    body_len,", "after": "now_ns,\n                    bytes(_NONCE_BYTES),\n                    body_len,", "tests": [golden]},
    {"id": "E06-key-id-routing", "before": "if candidate.key_id == header.key_id:", "after": "if True:", "tests": ["test_empty_candidates_missing_unmatched_id_wrong_and_neither_authenticates_a_cause"]},
    {"id": "E07-foreign-context", "before": "except Exception:  # noqa: BLE001 -- Refuse foreign callback/crypto text without context.\n        result = None", "after": 'except Exception:  # Unsafe regression: raise inside foreign handler.\n        raise VaultUnavailableError("vault payload seal refused")', "tests": [nonce]},
    {"id": "E08-nonce-source-once", "before": "nonce = nonce_source(_NONCE_BYTES)", "after": "nonce = nonce_source(_NONCE_BYTES)\n            nonce = nonce_source(_NONCE_BYTES)", "tests": [nonce]},
]
start = code.index("mutants = [\n")
end = code.index("\nbaseline =", start)
code = code[:start] + "mutants = " + repr(mutants) + "\n" + code[end:]
code = code.replace('replace("vaultkey", "fileformat").replace("test_key_intake", "test_file_header")', 'replace("vaultkey", "envelope").replace("test_key_intake", "test_authenticated_payload")')
code = code.replace("Six causal parser mutants, fresh imports and independent fixed-offset controls.", "Eight causal opaque-envelope mutants, fresh imports and independent controls.")
code = code.replace("si3-header-mutants", "si3-opaque-envelope-mutants")
(here / "run_mutations_01a16039.py").write_bytes(code.encode())
print("prepared8 causal mutants")
