"""Use mirrored plain JSON for the reviewed capture; never relax sync exclusions."""
import hashlib
import json
from pathlib import Path
import shutil
import sys

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[3]

def main():
    script_sha,frame_sha=sys.argv[1:]
    recorder=REPO/".cache/recorder"
    history=HERE/"harness-history/gzip-candidate"
    history.mkdir(parents=True,exist_ok=True)
    for name in ("xv_replay.py","xv_replay_frames.json.gz"):
        original=recorder/name
        if not (history/name).exists(): shutil.copyfile(original,history/name)
    for name,expected in (("xv_replay.py",script_sha),("xv_replay_frames.json",frame_sha)):
        source=HERE/"harness-work"/name
        assert hashlib.sha256(source.read_bytes()).hexdigest()==expected,name
        assert source.stat().st_size<25*1024*1024
        shutil.copyfile(source,recorder/name)
    path=REPO/".cache/sync-router/manifest.json"
    manifest=json.loads(path.read_text(encoding="utf-8"))
    assert manifest["auto_deploy"] is False
    frame=next(row for row in manifest["entries"] if row["name"]=="xv_replay_frames")
    frame.update(src="cache/recorder/xv_replay_frames.json",dst="/data/recorder/xv_replay_frames.json")
    check=("import hashlib,json,sys; from pathlib import Path; p=Path(sys.argv[1]); "
           "assert hashlib.sha256(p.read_bytes()).hexdigest()==sys.argv[2]; "
           "b=json.loads(p.read_bytes()); assert b['schema']==2; "
           "assert set(b['venues'])=={'binance','bybit','okx','kraken'}; "
           "print('SELFTEST: PASS xv_replay_frames SHA256/JSON')")
    frame["after"]=["/data/recorder/venv/bin/python","-I","-c",check,frame["dst"],frame_sha]
    path.write_text(json.dumps(manifest,indent=1)+"\n",encoding="utf-8")
    print("Restaged mirrored plain JSON and revised harness; prior gzip candidate retained")
if __name__=="__main__": main()
