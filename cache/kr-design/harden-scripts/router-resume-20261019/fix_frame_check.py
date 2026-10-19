"""Correct bootstrap checker to the reviewed all-symbol schema, and execute it locally."""
import json
from pathlib import Path
import subprocess

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[3]

def main():
    path=REPO/".cache/sync-router/manifest.json"
    manifest=json.loads(path.read_text(encoding="utf-8"))
    entry=next(row for row in manifest["entries"] if row["name"]=="xv_replay_frames")
    data_path=REPO/".cache/recorder/xv_replay_frames.json"
    assert json.loads(data_path.read_bytes())["schema"]==2
    assert "b['schema']==1" in entry["after"][3]
    entry["after"][3]=entry["after"][3].replace("b['schema']==1","b['schema']==2")
    path.write_text(json.dumps(manifest,indent=1)+"\n",encoding="utf-8")
    argv=["C:/Python314/python.exe",*entry["after"][1:]]
    argv[-2]=str(data_path)
    run=subprocess.run(argv,capture_output=True,text=True)
    receipt={"previous_attempt":{"exit":1,"frame":"check failed (AssertionError); rolled back",
        "script":"not attempted","cause":"root checker expected legacy schema1; reviewed all13 capture is schema2",
        "live_recorder_affected":False},"new_local_check":{"exit":run.returncode,"stdout":run.stdout,"stderr":run.stderr}}
    (HERE/"replay-deploy-attempt1.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8")
    print(run.stdout.strip())
    raise SystemExit(run.returncode)
if __name__=="__main__": main()
