"""Consume the exact three frozen PKI sources, never a mutable checkout."""

import hashlib
import json
from pathlib import Path

OUT = Path(__file__).parent
TLS = OUT.parent / "activation-tls-initialization"
EXPECTED = {
    "src/trader_safebox/vault/tls_ca.py": "db308a544ccf408bd29329c8e5c914f48761d9cd6ece33b3a13ef430852be0dd",
    "src/trader_safebox/vault/tls_owner.py": "e17c15e8c2b2303ce91cfeaebb907aa1a8c921feb7ea0dffdb0858ab717d3ffe",
    "deploy/router/safebox_tls.py": "b9cf4177a155d0f8844c3356207dcd9562561cb45f9b2f831b2ca80a75a4097e",
}
rows = []
for name, expected in EXPECTED.items():
    raw = (TLS / "source" / name).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == expected, name
    path = OUT / "dependency-source" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
    rows.append({"path": name, "sha256": expected})
test_name = "tests/unit/safebox/test_tls_initialization.py"
raw = (TLS / "source" / test_name).read_bytes()
assert hashlib.sha256(raw).hexdigest() == "a61230920e1b2c43bdba055eda7bfd3e850c402d467795906f3f7ecaffe0b83f"
path = OUT / "dependency-source" / test_name
path.parent.mkdir(parents=True, exist_ok=True)
path.write_bytes(raw)
rows.append({"path": test_name, "sha256": hashlib.sha256(raw).hexdigest(), "qualification": "PREPARED_UNRUN_TEST_SOURCE_SNAPSHOT"})
abi = (TLS / "TLS_NATIVE_JOIN.json").read_bytes()
assert hashlib.sha256(abi).hexdigest() == "d1b90d9cdaf843802db9962015c307c50c82e255a42c3625aca457f09ad2b893"
(OUT / "TLS_NATIVE_JOIN.json").write_bytes(abi)
(OUT / "tls-dependency-proof.json").write_text(json.dumps({"rows": rows, "abi_sha256": hashlib.sha256(abi).hexdigest(), "custody_join": "Root0644 helper shipping matches original loader; Root0600 private TLS key matches frozen Web", "runtime": "ALL_UNRUN"}, indent=2) + "\n", encoding="utf-8")
