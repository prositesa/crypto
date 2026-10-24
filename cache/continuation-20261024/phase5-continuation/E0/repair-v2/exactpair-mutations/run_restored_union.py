"""Original requested final primary union only, after all five complete restorations."""
from pathlib import Path
import datetime
import hashlib
import json
import subprocess
import sys

ROOT=Path(r"C:/Users/NSDAA/CRYPTO")
HERE=Path(__file__).resolve().parent
review=json.loads((HERE/"author-runtime-review.json").read_bytes())
assert review["original_E0_faults"]==5 and len(review["rows"])==5
assert all(row["source_private_restore"] for row in review["rows"])
pack=json.loads((HERE/"catalogue.json").read_bytes())
tests=list(dict.fromkeys(test for row in pack["mutations"] for test in row["tests"]))
assert len(tests)==5
argv=[sys.executable,"-I",str(ROOT/".cache/continuation-20261024/run_pinned_linux.py"),str(ROOT/".cache/continuation-20261024/linux-archives/P5-E0-EXACTPAIR"),"P5-E0-RESTORED-PRIMARY-UNION",*tests]
output=HERE/"restored-union"
output.mkdir(exist_ok=False)
def save(name,value):
    with (output/name).open("xb") as stream:
        stream.write((json.dumps(value,indent=2,sort_keys=True)+"\n").encode("ascii"))
with (output/"launcher.log").open("xb") as stream:
    child=subprocess.Popen(argv,cwd=ROOT,stdout=stream,stderr=subprocess.STDOUT)
    save("process.json",{"argv":argv,"pid":child.pid,"utc_started":datetime.datetime.now(datetime.UTC).isoformat(),"reason":"Original E0 release explicitly requires restored primary union after actual5mutants; rechecks add0unique case credit.","source_head":pack["source_head"]})
    print(json.dumps({"pid":child.pid,"selectors":tests}),flush=True)
    code=child.wait()
save("launcher-result.json",{"exit":code,"utc_finished":datetime.datetime.now(datetime.UTC).isoformat(),"log_sha256":hashlib.sha256((output/"launcher.log").read_bytes()).hexdigest(),"new_unique_functional_credit":0})
print((output/"launcher.log").read_text(encoding="utf-8"))
raise SystemExit(code)
