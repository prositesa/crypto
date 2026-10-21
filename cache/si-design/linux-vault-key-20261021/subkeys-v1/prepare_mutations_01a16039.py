"""Reuse the isolated mutation runner for seven narrow derive-only regressions."""
from pathlib import Path
import json

here = Path(__file__).resolve().parent
prior = here.parent / "file-header-v1/run_mutations_01a16039.py"
code = prior.read_text(encoding="utf-8")
receipt = json.loads((here / "runs/run0003/receipt.json").read_bytes())
oracle = receipt["results"][0]["proof"]["collected"][0].removeprefix("::")
mutants = [
    {"id": "S01-index-domain", "before": '_INDEX_INFO = b"trader-vault/1/index"', "after": '_INDEX_INFO = b"trader-vault/1/entry"', "tests": [oracle]},
    {"id": "S02-key-id-domain", "before": '_KEY_ID_INFO = b"trader-vault/1/key-id"', "after": '_KEY_ID_INFO = b"trader-vault/1/index"', "tests": [oracle]},
    {"id": "S03-nonempty-salt", "before": 'KEY_BYTES, salt=None, info=_INDEX_INFO', "after": 'KEY_BYTES, salt=b"public salt", info=_INDEX_INFO', "tests": [oracle]},
    {"id": "S04-owned-buffer-wipe", "before": "material[offset] = 0", "after": "material[offset] = material[offset]", "tests": ["test_held_derivation_buffers_are_wiped_and_foreign_error_context_is_dropped[None]"]},
    {"id": "S05-real-buffer-size", "before": "if value.nbytes == KEY_BYTES:", "after": "if value.nbytes >= KEY_BYTES:", "tests": ["test_actual_buffer_size_is_rechecked_and_master_remains_caller_owned[64]"]},
    {"id": "S06-foreign-exception-context", "before": "# Raise outside the foreign handler: no arbitrary exception context/text.\n        result = None", "after": '# Unsafe regression: raise while foreign handler is active.\n        raise VaultUnavailableError("vault key derivation refused")', "tests": ["test_held_derivation_buffers_are_wiped_and_foreign_error_context_is_dropped[1]"]},
    {"id": "S07-caller-owned-master", "before": "finally:\n        del key", "after": "finally:\n        key.wipe()\n        del key", "tests": [oracle]},
]
start = code.index("mutants = [\n")
end = code.index("\nbaseline =", start)
code = code[:start] + "mutants = " + repr(mutants) + "\n" + code[end:]
code = code.replace('replace("vaultkey", "fileformat").replace("test_key_intake", "test_file_header")', 'replace("vaultkey", "subkeys").replace("test_key_intake", "test_subkeys")')
code = code.replace("Six causal parser mutants, fresh imports and independent fixed-offset controls.", "Seven causal derive-only mutants, fresh imports and held-reference/oracle controls.")
code = code.replace("si3-header-mutants", "si3-subkeys-mutants")
(here / "run_mutations_01a16039.py").write_bytes(code.encode())
print("prepared seven new causal mutants; no old mutation evidence reused")
