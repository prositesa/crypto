"""One released official gate; no retries, source writes or parameter overrides."""
from pathlib import Path
import datetime
import hashlib
import json
import subprocess
import sys

ROOT=Path(r"C:/Users/NSDAA/CRYPTO")
HERE=Path(__file__).resolve().parent
ARCHIVE=ROOT/".cache/continuation-20261024/linux-archives/KR6-FOUNDATION-INTEGRATED"
def sha(raw):
    return hashlib.sha256(raw).hexdigest()
def save(name,value):
    with (HERE/name).open("xb") as stream:
        stream.write((json.dumps(value,indent=2,sort_keys=True)+"\n").encode("ascii"))
manifest=json.loads((ARCHIVE/"manifest.json").read_bytes())
assert manifest["head"]=="b3dd4a80aba49f4da64a8138f1d7149b4fb779fa" and len(manifest["files"])==1291
archive_sha=sha((ARCHIVE/"source.zip").read_bytes())
assert archive_sha==manifest["archive_sha256"]=="43126c43ecd87dbb7d28249557bdf954b3bf62ff2243bb5fe6262bcce15aa6f3"
helper=ROOT/".cache/continuation-20261024/run_pinned_gate.py"
argv=[sys.executable,"-I",str(helper),str(ARCHIVE),"gate","KR6-FOUNDATION-FINAL"]
with (HERE/"launcher.log").open("xb") as stream:
    child=subprocess.Popen(argv,cwd=ROOT,stdout=stream,stderr=subprocess.STDOUT)
    save("process.json",{"argv":argv,"pid":child.pid,"utc_started":datetime.datetime.now(datetime.UTC).isoformat(),"helper_sha256":sha(helper.read_bytes()),"source_head":manifest["head"],"source_files":1291,"manifest_sha256":sha((ARCHIVE/"manifest.json").read_bytes()),"archive_sha256":archive_sha,"released_runs":1,"standalone117_replay":False,"full_KR6_runtime_claim":False})
    print(json.dumps({"pid":child.pid,"source_head":manifest["head"],"source_files":1291,"label":"KR6-FOUNDATION-FINAL"}),flush=True)
    code=child.wait()
save("launcher-result.json",{"exit":code,"utc_finished":datetime.datetime.now(datetime.UTC).isoformat(),"log_sha256":sha((HERE/"launcher.log").read_bytes()),"full_KR6_runtime_claim":False})
print((HERE/"launcher.log").read_text(encoding="utf-8"),flush=True)
raise SystemExit(code)
