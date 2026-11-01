from pathlib import Path
import json, subprocess, sys, time, hashlib
ROOT=Path(r"C:/Users/NSDAA/CRYPTO")
target=Path(sys.argv[1]); native=target/sys.argv[2]; x86=target/sys.argv[3]; label=sys.argv[4]
manifest=json.loads((target/"manifest.json").read_text(encoding="utf-8"))
receipt=target/(label+"-preflight.json")
def write(d): receipt.write_text(json.dumps(d,indent=2)+"\n",encoding="utf-8")
record={"state":"WAITING_AFFECTED_NATIVE_AND_X86", "head":manifest["head"], "native":str(native),"x86":str(x86),"full_label":label,"no_source_or_policy_changes":True,"phase_closed":False}
assert not receipt.exists();write(record)
started=time.monotonic()
while True:
    docs=[]
    for path in [native,x86]:
        try:d=json.loads(path.read_text(encoding="utf-8"))
        except (FileNotFoundError,json.JSONDecodeError):break
        if "exit" not in d:break
        assert d["head"]==manifest["head"]
        if d["exit"]!=0 or not d["qualified"] or d.get("after"):
            record.update(state="STOPPED_AFFECTED_RED_OR_UNQUALIFIED",failed=str(path));write(record);raise SystemExit(1)
        docs.append(d)
    if len(docs)==2:break
    if time.monotonic()-started>3600:
        record.update(state="STOPPED_AFFECTED_STILL_INCOMPLETE");write(record);raise SystemExit(2)
    time.sleep(5)
assert docs[0]["pack_exact_frozen_Git_tree"] and docs[0]["summary"]["router"]["removed"]
assert docs[0]["summary"]["machine"]=="aarch64" and docs[1]["summary"]["machine"]=="x86_64"
assert all(d["summary"]["verdict"]=="GREEN" and d["summary"]["python"]=="3.14.8" for d in docs)
record.update(state="AFFECTED_NATIVE_X86_GREEN_START_FINAL_FULL",qualified_receipt_sha256={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in [native,x86]});write(record)
subprocess.run([sys.executable,"-I","-B",str(ROOT/".cache/p6-full-closure/frozen_gate.py"),str(target),label],cwd=ROOT,check=True)
