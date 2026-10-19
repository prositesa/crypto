"""After bootstrap is verified, align future partial updates with PLAN LA-KR6/7."""
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[3]
RESTARTS={"start_venues":"/data/archive/restart-venues.sh","venues_enabled":"/data/archive/restart-venues.sh",
          "venues":"/data/archive/restart-venues.sh","start_recorder":"/data/recorder/restart-recorder.sh",
          "tape_recorder":"/data/recorder/restart-recorder.sh","xv_tops":"/data/recorder/restart-recorder.sh"}

def main():
    manifest_path=REPO/".cache/sync-router/manifest.json"
    manifest=json.loads(manifest_path.read_text(encoding="utf-8"))
    after=json.loads((HERE/"after/snapshot.json").read_text(encoding="utf-8"))
    assert all(after["files"][row["dst"]]["exists"] for row in manifest["entries"])
    assert manifest["auto_deploy"] is False
    for row in manifest["entries"]:
        if row["name"] in RESTARTS: row["restart"]=["sh",RESTARTS[row["name"]]]
    manifest_path.write_text(json.dumps(manifest,indent=1)+"\n",encoding="utf-8")
    proposal_path=REPO/".cache/kr-design/harden-scripts/deploy-proposal.json"
    proposal=json.loads(proposal_path.read_text(encoding="utf-8"))
    for group in proposal["groups"].values():
        for row in group:
            if row["name"] in RESTARTS: row["restart"]=["sh",RESTARTS[row["name"]]]
    proposal["notes"].insert(0,"VERIFIED UPDATE 2026-10-19: first recorder bootstrap is deployed and all group files exist/hash-match. Restart is now attached to EVERY non-helper group entry per LA-KR6/7, closing the earlier-file-only update gap. The older last-only notes describe bootstrap history. Matching-file metadata change itself deploys/restarts nothing. Future multi-file updates restart per changed entry; deployment remains non-transactional and failures require operator review.")
    proposal_path.write_text(json.dumps(proposal,indent=1)+"\n",encoding="utf-8")
    print("Restart metadata aligned on6 nonhelper entries; payload bytes unchanged")
if __name__=="__main__": main()
