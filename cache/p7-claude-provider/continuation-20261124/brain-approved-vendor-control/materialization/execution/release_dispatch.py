"""Record the parent's actual capacity release; no Docker or vendor reads."""

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
OUT = Path(__file__).parent
spec = importlib.util.spec_from_file_location("_p7_materialization_qualify_release", ROOT / "_wf/claude-85437152/qualify.py")
assert spec and spec.loader
q = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = q
spec.loader.exec_module(q)
path = OUT / "CUSTODY.json"
record = json.loads(path.read_bytes())
assert record["state"] == "SOURCE_READY_DISPATCH_HELD"
frozen = Path(record["frozen"])
after = q.receipt.ident(frozen)
assert q.receipt.unchanged(record["frozen_before"], after)
gitdir = Path(q.receipt.git(frozen, "rev-parse", "--absolute-git-dir").stdout.strip())
assert (gitdir / "locked").read_text().strip() == record["lock_reason"]
record.update(state="DISPATCH_RELEASED", dispatch_authorized=True, source_at_dispatch=after, release={"normal_sync_session": 15099, "normal_sync_terminal": "exit1_LOCK_HELD_preserved", "qualifier_A_session": 42806, "qualifier_A_terminal": "exit1_RED_45PASS_2FAIL", "qualifier_A_archive_sha256": "77d8f5161a3e5af8b4eccd1d864b0ad7b4c42aa5f4b931e4ab257e08dd5a62d2", "owner": "Parent Root explicit release; materialization only, <=4 own Docker jobs"})
q.receipt.write_json(path, record)
print("EXACT_OWNED_SOURCE_AND_PARENT_CAPACITY_RELEASE_VERIFIED")
