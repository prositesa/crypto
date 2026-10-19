"""Read and compare exact destination hashes, including inventory-pruned paths."""
import hashlib
import json
from pathlib import Path
import shlex
import subprocess
import sys

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[3]

def main():
    label=sys.argv[1]
    if not label.replace("-","").isalnum(): raise ValueError("invalid label")
    manifest=json.loads((REPO/".cache/sync-router/manifest.json").read_text(encoding="utf-8"))
    assert manifest["host"]=="trader@172.31.0.2"
    entries=manifest["entries"]
    command=shlex.join(["sha256sum","--",*(row["dst"] for row in entries)])
    argv=["ssh","-i",str(Path.home()/".ssh/trader_vps_ed25519"),"-o","BatchMode=yes",
          "-o","ConnectTimeout=10","-o","StrictHostKeyChecking=yes","--",manifest["host"],command]
    run=subprocess.run(argv,capture_output=True,text=True,timeout=45)
    remote={}
    for line in run.stdout.splitlines():
        digest,_,name=line.partition("  ")
        if len(digest)==64: remote[name]=digest
    rows=[]
    for row in entries:
        src=REPO/".cache"/row["src"].removeprefix("cache/")
        digest=hashlib.sha256(src.read_bytes()).hexdigest()
        rows.append({"name":row["name"],"local_sha256":digest,"remote_sha256":remote.get(row["dst"]),
                     "match":remote.get(row["dst"])==digest})
    result={"ssh_exit":run.returncode,"entries":rows,"all_match":run.returncode==0 and all(r["match"] for r in rows)}
    path=HERE/(label+"-artifact-hashes.json")
    assert not path.exists()
    path.write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(result,indent=2))
    return int(not result["all_match"])
if __name__=="__main__": raise SystemExit(main())
