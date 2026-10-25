"""Copy the eight exactly claimed preimages into an owned cache proposal."""

import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
WT = Path("C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO")
CLAIM = ROOT / ".cache/continuation-20261024/linux-runtime-reconciliation/supported-fence-and-integration-claims/receipt.json"
claim = json.loads(CLAIM.read_bytes())
for relative in claim["integration8"]:
    raw = (WT / relative).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == claim["task_preimages"][relative], relative
    for name in ("before", "source"):
        target = HERE / name / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        assert not target.exists(), "Refuse overwrite of in-place work"
        target.write_bytes(raw)
(HERE / "preimage-claim.json").write_bytes(CLAIM.read_bytes())
print("Eight claim-pinned preimages copied; no tracked writes")
