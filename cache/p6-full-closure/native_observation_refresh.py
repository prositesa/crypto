from pathlib import Path
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
import time

ROOT=Path("C:/Users/NSDAA/CRYPTO")
target=Path(sys.argv[1]).resolve(strict=True)
label,mode=sys.argv[2:4]
assert target.is_relative_to(ROOT/".cache/p6-full-closure") and re.fullmatch("[A-Za-z0-9-]+",label)
assert mode in ("baseline","repair")
manifest=json.loads((target/"manifest.json").read_text(encoding="utf-8"))
source=target/"source"
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def identities():
    errors=[name for name,pin in manifest["files"].items() if sha(source/name)!=pin]
    return errors+([] if sha(target/"frozen.zip")==manifest["archive_sha256"] else ["ZIP"])
before=identities()
assert not before,before
out=target/label
out.mkdir()
image="trader-linux-test:c4c2f8cdce5c"
def image_id():
    return subprocess.check_output(["docker","image","inspect",image,"--format","{{.Id}}"],encoding="utf-8").strip()
image_before=image_id()
assert image_before=="sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
sys.dont_write_bytecode=True
spec=importlib.util.spec_from_file_location("p6_observation_gate",source/"scripts/linux_gate.py")
assert spec and spec.loader
gate=importlib.util.module_from_spec(spec)
sys.modules[spec.name]=gate
spec.loader.exec_module(gate)
code='''import runpy,sys,traceback
sys.dont_write_bytecode=True
sys.path.insert(0,'/work')
failed=[]
for case in ('read','content','mode','inode','symlink','removed'):
    sys.argv=['tests.unit.deploy.test_brain_startup','--root-native-observation-refresh',case]
    try:
        runpy.run_module('tests.unit.deploy.test_brain_startup',run_name='__main__')
    except BaseException:
        failed.append(case)
        traceback.print_exc()
raise SystemExit(1 if failed else 0)
'''
command=(gate.VENV_PYTHON,"-I","-B","-c",code)
container=gate.ContainerSpec(image=image,command=gate.inner_command("run",rest=command),user="0:0",mounts=(gate.source_mount(source),gate.Mount(target=gate.SCRATCH)),labels=((gate.LABEL_KEY,"1"),(gate.LABEL_KEY+".label",label),(gate.LABEL_KEY+".step","root-observation")))
result={k:v for k,v in manifest.items() if k!="files"}
result.update(label=label,mode=mode,state="RUNNING",before=before,image_before=image_before,runner_sha256=sha(Path(__file__)),scope="Actual native x86 Linux ROOT observation refresh causal controls only; no provider call/production release/ARM acceptance")
receipt=out/"result.json"
receipt.write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8",newline="\n")
print(json.dumps({"state":"RUNNING","label":label,"mode":mode,"head":manifest["head"]}),flush=True)
started=time.perf_counter()
completed=gate.run_container(container,out/"raw.log",180)
raw=(out/"raw.log").read_text(encoding="utf-8",errors="replace")
reports=[]
for line in raw.splitlines():
    if line.startswith("{"):
        try:
            report=json.loads(line)
        except ValueError:
            continue
        if isinstance(report,dict) and report.get("status") in ("ROOT_OBSERVATION_REFRESH_PASS","ROOT_OBSERVATION_REFRESH_FAILED"):
            reports.append(report)
native=completed.result or {}
after=identities()
image_after=image_id()
infrastructure=(not completed.timed_out and not after and image_after==image_before and native.get("machine")=="x86_64" and native.get("python")=="3.14.8" and native.get("steps",{}).get("snapshot",{}).get("files")==manifest["file_count"] and native.get("steps",{}).get("snapshot",{}).get("skipped")==0)
expected_cases=["read","content","mode","inode","symlink","removed"]
shape=len(reports)==6 and [r.get("case") for r in reports]==expected_cases and all(r.get("fixture_removed") is True and r.get("production_release_accepted") is False and r.get("controls")==["actual_root_observation_refresh_"+r["case"]] for r in reports)
statuses=[r.get("status") for r in reports]
baseline_confirmed=bool(infrastructure and shape and completed.exit_code==1 and statuses==["ROOT_OBSERVATION_REFRESH_FAILED"]+["ROOT_OBSERVATION_REFRESH_PASS"]*5)
repair_qualified=bool(infrastructure and shape and completed.exit_code==0 and statuses==["ROOT_OBSERVATION_REFRESH_PASS"]*6)
state="CONFIRMED_NATIVE_DEFECT_BASELINE" if mode=="baseline" and baseline_confirmed else "QUALIFIED_NATIVE_ROOT_REPAIR" if mode=="repair" and repair_qualified else "RED_OR_UNQUALIFIED"
result.update(state=state,exit=completed.exit_code,seconds=time.perf_counter()-started,timed_out=completed.timed_out,native=native,reports=reports,after=after,image_after=image_after,baseline_confirmed=baseline_confirmed,repair_qualified=repair_qualified,qualified=bool(mode=="repair" and repair_qualified),log_sha256=sha(out/"raw.log"))
receipt.write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8",newline="\n")
print(json.dumps({k:result[k] for k in ("state","exit","baseline_confirmed","repair_qualified","qualified","log_sha256")}),flush=True)
if not result["qualified"]:
    print(raw[-6000:])
raise SystemExit(0 if result["qualified"] else 1)
