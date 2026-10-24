"""One strict E0 trial per explicit invocation; never advances or retries."""
from pathlib import Path
import datetime
import hashlib
import json
import subprocess
import sys

ROOT=Path(r"C:/Users/NSDAA/CRYPTO")
HERE=Path(__file__).resolve().parent
ident=sys.argv[1]
assert ident in {f"P5-E0-M{number:02}" for number in range(1,6)}
bundle=HERE/"bundle"
bundle_raw=(bundle/"bundle.json").read_bytes()
bundle_sha=hashlib.sha256(bundle_raw).hexdigest()
metadata=json.loads(bundle_raw)
assert metadata["source_head"]=="e1b4e89e7473f73a7b13d713ff74c683528c0412"
output=HERE/"runs"/ident
launcher=HERE/"launchers"/ident
launcher.mkdir(parents=True,exist_ok=False)
argv=[sys.executable,"-I",str(bundle/"host.py"),"run","--bundle",str(bundle),"--bundle-sha256",bundle_sha,"--run-dir",str(output),"--ids",ident]
def save(name,value):
    with (launcher/name).open("xb") as stream:
        stream.write((json.dumps(value,indent=2,sort_keys=True)+"\n").encode("ascii"))
with (launcher/"launcher.log").open("xb") as stream:
    child=subprocess.Popen(argv,cwd=ROOT,stdout=stream,stderr=subprocess.STDOUT)
    save("process.json",{"argv":argv,"pid":child.pid,"utc_started":datetime.datetime.now(datetime.UTC).isoformat(),"bundle_sha256":bundle_sha,"source_head":metadata["source_head"],"strict_driver_unchanged":True,"selected_ids":[ident],"no_auto_advance":True})
    print(json.dumps({"id":ident,"pid":child.pid,"bundle_sha256":bundle_sha}),flush=True)
    code=child.wait()
save("launcher-result.json",{"id":ident,"exit":code,"utc_finished":datetime.datetime.now(datetime.UTC).isoformat(),"launcher_log_sha256":hashlib.sha256((launcher/"launcher.log").read_bytes()).hexdigest(),"not_accepted":True})
print((launcher/"launcher.log").read_text(encoding="utf-8"),flush=True)
raise SystemExit(code)
