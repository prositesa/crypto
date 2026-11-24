"""Owned detached source preparation only; never dispatch Docker or read vendor bytes."""

import hashlib
import importlib.util
import json
import os
import sys
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
AREA = Path(__file__).parent.parent
OUT = Path(__file__).parent
HEAD = "4177daafeb8bc5ec4c1b5c1b890641a857508b29"
LABEL = "MATERIALIZE-P7-CLAUDE-4177-20261124"
SOURCE = ROOT / ".cache/integration/p7-brain-cli-source-4177-20261124"
FROZEN = ROOT / ".claude/worktrees/p7-approved-materialize-4177-20261124"
PACKAGE_SHA = "6b54e3e5ffbb5bcd5267c17920cc2ab894e2997c4d1f85e60eed47056587aceb"
spec = importlib.util.spec_from_file_location("_p7_materialization_qualify", ROOT / "_wf/claude-85437152/qualify.py")
assert spec and spec.loader
q = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = q
spec.loader.exec_module(q)
receipt = q.receipt
raw = (AREA / "PACKAGE.json").read_bytes()
assert hashlib.sha256(raw).hexdigest() == PACKAGE_SHA
package = json.loads(raw)
for row in package["files"]:
    data = (AREA / row["path"]).read_bytes()
    assert len(data) == row["bytes"] and hashlib.sha256(data).hexdigest() == row["sha256"], row["path"]
assert not receipt.present(OUT / "CUSTODY.json")
assert not receipt.present(FROZEN) and not FROZEN.is_symlink() and not FROZEN.is_junction()
assert FROZEN.parent.resolve().is_relative_to(ROOT.resolve())
assert FROZEN.parent.resolve() == FROZEN.parent
before = receipt.ident(SOURCE)
assert before["head"] == HEAD and before["detached"] and not before["status_porcelain"]
owner = {"format": "p7.approved-vendor-materialization-custody.v1", "owner": "Root Codex delegated p7_external_disposition", "claim": "5372fa503", "pid": os.getpid(), "label": LABEL, "package_sha256": PACKAGE_SHA, "head": HEAD, "source": str(SOURCE), "source_before": before, "frozen": str(FROZEN), "frozen_parent": str(FROZEN.parent), "lock_reason": "P7 materialization " + LABEL, "state": "PREPARING", "dispatch_authorized": False, "raw_vendor_opened_or_hashed": False}
receipt.write_json(OUT / "CUSTODY.json", owner)
receipt.git(ROOT, "worktree", "add", "--detach", str(FROZEN), HEAD)
frozen_before = receipt.ident(FROZEN)
assert frozen_before["head"] == HEAD and frozen_before["detached"] and not frozen_before["status_porcelain"]
receipt.git(ROOT, "worktree", "lock", "--reason", owner["lock_reason"], str(FROZEN))
owner.update(state="SOURCE_READY_DISPATCH_HELD", frozen_before=frozen_before, package_files_verified=7)
receipt.write_json(OUT / "CUSTODY.json", owner)
print(json.dumps(owner, indent=2))
