"""Preserve claimed preimages and make the cache-only 15-path implementation workspace."""
import hashlib
import json
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
BASE = Path(__file__).resolve().parent
proposal = json.loads((BASE.parent / "cli-integration-proposal/proposal.json").read_bytes())
for row in proposal["proposed_ROOT_cli_claim_exact_15_paths"]:
    name = row["path"]
    p = ROOT / name
    if row["preimage"]["exists"]:
        data = p.read_bytes()
        assert hashlib.sha256(data).hexdigest() == row["preimage"]["sha256"], name
        old = BASE / "originals" / name
        old.parent.mkdir(parents=True, exist_ok=True)
        if old.exists():
            assert old.read_bytes() == data
        else:
            old.write_bytes(data)
        target = BASE / "source" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            target.write_bytes(data)
    else:
        assert not p.exists(), name
print("15 claimed preimages checked; original bytes preserved; source cache prepared")
