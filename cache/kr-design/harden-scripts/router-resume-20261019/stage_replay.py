"""Stage exactly reviewed replay artifacts; original recorder payload remains unchanged."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
import shutil
import sys

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[3]

def main():
    expected_script,expected_frames=sys.argv[1:]
    candidates={"xv_replay.py":expected_script,"xv_replay_frames.json.gz":expected_frames}
    for name,expected in candidates.items():
        source=HERE/"harness-work"/name
        assert hashlib.sha256(source.read_bytes()).hexdigest()==expected,name
        dest=REPO/".cache/recorder"/name
        assert not dest.exists(),f"already exists: {name}"
    wrapper=REPO/".cache/sync-router/docker_replay_unittest.py"
    assert wrapper.is_file(),"dedicated meaningful test wrapper missing"
    manifest_path=REPO/".cache/sync-router/manifest.json"
    manifest=json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["auto_deploy"] is False
    assert not {"xv_replay","xv_replay_frames"}.intersection(row["name"] for row in manifest["entries"])
    for name in candidates:
        shutil.copyfile(HERE/"harness-work"/name,REPO/".cache/recorder"/name)
    (HERE/"manifest-before-replay.json").write_bytes(manifest_path.read_bytes())
    test={"argv":["{python}","-I","../sync-router/docker_replay_unittest.py"],"cwd":"cache/recorder"}
    frame_check=("import gzip,hashlib,json,sys; from pathlib import Path; p=Path(sys.argv[1]); "
                 "assert hashlib.sha256(p.read_bytes()).hexdigest()==sys.argv[2]; "
                 "b=json.loads(gzip.decompress(p.read_bytes())); assert b['schema']==1; "
                 "assert set(b['venues'])=={'binance','bybit','okx','kraken'}; "
                 "print('SELFTEST: PASS xv_replay_frames SHA256/gzip/JSON')")
    entries=[
        {"name":"xv_replay_frames","src":"cache/recorder/xv_replay_frames.json.gz",
         "dst":"/data/recorder/xv_replay_frames.json.gz","mode":"0644","test":test,
         "after":["/data/recorder/venv/bin/python","-I","-c",frame_check,
                  "/data/recorder/xv_replay_frames.json.gz",expected_frames],"restart":None},
        {"name":"xv_replay","src":"cache/recorder/xv_replay.py",
         "dst":"/data/recorder/xv_replay.py","mode":"0644","test":test,
         "after":["/data/recorder/venv/bin/python","-I","/data/recorder/xv_replay.py","--selftest"],"restart":None},
    ]
    manifest["entries"].extend(entries)
    manifest_path.write_text(json.dumps(manifest,indent=1)+"\n",encoding="utf-8")
    print("Staged frame then replay harness, meaningful checks, no service restart")
if __name__=="__main__": main()
