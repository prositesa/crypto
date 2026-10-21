"""Reuse isolated pinned harness, selecting only the new pure header module."""
from pathlib import Path

here = Path(__file__).resolve().parent
previous = here.parent / "vault-contract-v1"
inner = (previous / "run_inner.py").read_text(encoding="utf-8")
old = "'scrub','vaultkey','vault','memory']"
assert inner.count(old) == 1
inner = inner.replace(old, "'scrub','vaultkey','vault','memory','fileformat']")
old = "'tests/safebox/vault/test_vault_contract.py','tests/safebox/vault/test_names.py','tests/safebox/vault/test_portable_contract.py'"
assert inner.count(old) == 1
inner = inner.replace(old, "'tests/safebox/vault/test_file_header.py'")
(here / "run_inner.py").write_bytes(inner.encode("utf-8"))
outer = (previous / "run_linux.py").read_text(encoding="utf-8")
outer = outer.replace("si3-vault-contract", "si3-file-header")
outer = outer.replace("CACHE ONLY portable Vault/validators/InMemoryVault focused tests; no prior125/385/44 rerun or encrypted backend/full SI3 acceptance", "CACHE ONLY new pure64 header test module; no earlier foundation test rerun or cryptography/authentication/storage/full SI3 acceptance")
(here / "run_linux.py").write_bytes(outer.encode("utf-8"))
(here / "pytest.ini").write_bytes((previous / "pytest.ini").read_bytes())
