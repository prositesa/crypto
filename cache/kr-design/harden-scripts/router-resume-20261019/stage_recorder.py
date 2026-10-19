"""Stage only the previously approved, hash-pinned recorder deployment group."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
RECEIPTS = Path(__file__).resolve().parent
MANIFEST = ROOT / ".cache/sync-router/manifest.json"
PROPOSAL = ROOT / ".cache/kr-design/harden-scripts/deploy-proposal.json"

def main() -> None:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    proposal = json.loads(PROPOSAL.read_text(encoding="utf-8"))
    assert manifest["auto_deploy"] is False, "staging requires automatic deploy held"
    group = proposal["groups"]["recorder_RC-KR3_RC-KR4"]
    names = {row["name"] for row in manifest["entries"]}
    assert not names.intersection(row["name"] for row in group), "recorder already staged"
    for row in group:
        path = ROOT / ".cache" / row["src"].removeprefix("cache/")
        got = hashlib.sha256(path.read_bytes()).hexdigest()
        assert got == proposal["src_sha256_at_proposal"][row["src"]], row["name"]
    (RECEIPTS / "manifest-before-recorder.json").write_bytes(MANIFEST.read_bytes())
    manifest["entries"].extend(group)
    MANIFEST.write_text(json.dumps(manifest, indent=1)+"\n", encoding="utf-8")
    print("staged approved recorder group: " + ", ".join(row["name"] for row in group))

if __name__ == "__main__":
    main()
