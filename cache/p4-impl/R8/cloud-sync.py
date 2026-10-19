"""Use the existing project synchronizer/memory in this cloud's writable home selector."""
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "scripts"))
import sync_state

raise SystemExit(sync_state.main(["sync", "--repo", str(REPO)],
    host=sync_state.Host(home=REPO.parent / "shared")))
