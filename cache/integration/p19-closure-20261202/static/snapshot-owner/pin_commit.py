import json
import subprocess
from pathlib import Path

root = Path("C:/Users/NSDAA/.codex/worktrees/phase19-snapshot-owner/CRYPTO")
receipt = Path(__file__).with_name("final-static.json")
data = json.loads(receipt.read_text(encoding="utf-8"))
data["committed_head"] = subprocess.check_output(
    ["git", "rev-parse", "HEAD"], cwd=root, text=True
).strip()
data["branch"] = subprocess.check_output(
    ["git", "branch", "--show-current"], cwd=root, text=True
).strip()
data["worktree_status"] = subprocess.check_output(
    ["git", "status", "--porcelain"], cwd=root, text=True
)
data["original_owner_integration"] = {
    "retirement": "OriginalSnapshotRetirement(database,lock,check,/,*,durability)->None",
    "market_build": "OriginalMarketBuild(settings,budget,/,*,durability)->SchemaFact",
    "actual_absence": [
        "WriterThread.close has neither immutable deadline/check nor shared failure witness",
        "Store.close retires handles but is not proof of joined runtime writer/job lifetimes",
        "MarketSchemaOwner.open has its own relative wait and no P19 shared failure witness",
    ],
    "default": "MissingSnapshotHookError / MissingMarketRecoveryHookError before publication",
    "no_placeholder_hunk": "No applicable runtime hunk is fabricated against frozen owner APIs; original owner must implement the above actual bounded callbacks before wiring them",
}
receipt.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"committed_head": data["committed_head"],
                  "branch": data["branch"], "worktree_status": data["worktree_status"],
                  "receipt": str(receipt)}))
