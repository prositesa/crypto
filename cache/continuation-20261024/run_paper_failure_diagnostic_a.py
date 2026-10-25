from pathlib import Path
import hashlib,json,subprocess,sys
root=Path(r"C:/Users/NSDAA/CRYPTO");base=root/".cache/continuation-20261024"
archive=base/"linux-archives/L6-924-FOLLOWUP-SOURCE";manifest=json.loads((archive/"manifest.json").read_text());source=archive/"source"
def intact():return all(hashlib.sha256((source/n).read_bytes()).hexdigest()==d for n,d in manifest["files"].items())
assert intact()
plan=base/"linux-runtime-reconciliation/l6-paper-failure-diagnostic-candidate/proof/native-selection.json"
assert hashlib.sha256(plan.read_bytes()).hexdigest()=="deb08b0c1a3b5e136eeeebc4eb6eb33d1d593bbc03c1117472316c7c40ddc2b8"
d=json.loads(plan.read_text());assert d["leg"]=="A"
out=archive/"L6-PAPER-DIAGNOSTIC-A";assert not out.exists();out.mkdir()
command=[sys.executable,"-I",str(source/"scripts/linux_gate.py"),"pytest","--leg","A","--label","L6-PAPER-DIAGNOSTIC-A","--",d["node"]]
(out/"selection.json").write_text(json.dumps({"source":manifest["head"],"command":command,"scope":"ONE originalfailedSIMULATIONA; PASSmeansnonreproductiononly/noautoretry/noBcohort"},indent=2)+"\n",encoding="utf-8")
print("One original paper SIMULATION/A diagnostic on "+manifest["head"],flush=True)
with (out/"run.log").open("w",encoding="utf-8") as log:done=subprocess.run(command,cwd=source,stdout=log,stderr=subprocess.STDOUT)
assert intact()
record={"head":manifest["head"],"exit":done.returncode,"source_unchanged":True,"log_sha256":hashlib.sha256((out/"run.log").read_bytes()).hexdigest(),"no_autoretry":True,"PASS_interpretation":"nonreproduction only, not originalcause/productfix proof"}
(out/"result.json").write_text(json.dumps(record,indent=2)+"\n",encoding="utf-8")
print(json.dumps(record),flush=True);print((out/"run.log").read_text()[-14000:],flush=True);raise SystemExit(done.returncode)