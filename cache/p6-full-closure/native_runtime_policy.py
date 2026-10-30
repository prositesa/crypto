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
assert mode in ("image","safebox")
manifest=json.loads((target/"manifest.json").read_text(encoding="utf-8"))
source=target/"source"
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def identities():
    return [name for name,pin in manifest["files"].items() if sha(source/name)!=pin]+([] if sha(target/"frozen.zip")==manifest["archive_sha256"] else ["ZIP"])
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
spec=importlib.util.spec_from_file_location("p6_runtime_policy_gate",source/"scripts/linux_gate.py")
assert spec and spec.loader
gate=importlib.util.module_from_spec(spec)
sys.modules[spec.name]=gate
spec.loader.exec_module(gate)
code='''import runpy,sys,traceback
sys.dont_write_bytecode=True
sys.path.insert(0,'/work')
mode=sys.argv[1]
failed=[]
if mode=='image':
    for case in ('publish','existing','custody','mutation','atomic','nonroot'):
        sys.argv=['tests.unit.deploy.test_brain_runtime_policy','--root-native-runtime-policy',case]
        try:
            runpy.run_module('tests.unit.deploy.test_brain_runtime_policy',run_name='__main__')
        except BaseException:
            failed.append(case)
            traceback.print_exc()
else:
    sys.argv=['tests.safebox.attestd.test_transport_policy','--root-policy']
    try:
        runpy.run_module('tests.safebox.attestd.test_transport_policy',run_name='__main__')
    except BaseException:
        failed.append('safebox')
        traceback.print_exc()
raise SystemExit(1 if failed else 0)
'''
command=(gate.VENV_PYTHON,"-I","-B","-c",code,mode)
container=gate.ContainerSpec(image=image,command=gate.inner_command("run",rest=command),user="0:0",mounts=(gate.source_mount(source),gate.Mount(target=gate.SCRATCH)),labels=((gate.LABEL_KEY,"1"),(gate.LABEL_KEY+".label",label),(gate.LABEL_KEY+".step","root-runtime-policy")))
result={k:v for k,v in manifest.items() if k!="files"}
result.update(label=label,mode=mode,state="RUNNING",before=before,image_before=image_before,runner_sha256=sha(Path(__file__)),scope="SUPPLEMENTAL_NATIVE_X86_ROOT_POLICY_DATA_CUSTODY_ONLY; no genuine runtime ports/ARM/production/wholephase acceptance")
receipt=out/"result.json"
receipt.write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8",newline="\n")
print(json.dumps({"label":label,"state":"RUNNING","mode":mode,"head":manifest["head"]}),flush=True)
started=time.perf_counter()
completed=gate.run_container(container,out/"raw.log",240)
raw=(out/"raw.log").read_text(encoding="utf-8",errors="replace")
reports=[]
for line in raw.splitlines():
    if line.startswith("{"):
        try:
            report=json.loads(line)
        except ValueError:
            continue
        if isinstance(report,dict) and ("controls" in report):
            reports.append(report)
native=completed.result or {}
after=identities()
image_after=image_id()
qualified=(completed.exit_code==0 and not completed.timed_out and not after and image_after==image_before and native.get("machine")=="x86_64" and native.get("python")=="3.14.8" and native.get("steps",{}).get("snapshot",{}).get("files")==manifest["file_count"] and native.get("steps",{}).get("snapshot",{}).get("skipped")==0 and native.get("steps",{}).get("run",{}).get("exit")==0)
if mode=="image":
    counts={"publish":2,"existing":1,"custody":2,"mutation":3,"atomic":3,"nonroot":1}
    qualified=bool(qualified and len(reports)==6 and [r.get("case") for r in reports]==list(counts) and all(r.get("status")=="ROOT_RUNTIME_POLICY_PASS" and r.get("fixture_removed") is True and r.get("production_release_accepted") is False and len(r.get("controls",[]))==counts[r["case"]] for r in reports))
else:
    qualified=bool(qualified and len(reports)==1 and reports[0].get("status")=="PASS" and reports[0].get("scope")=="NATIVE_POLICY_CUSTODY_ONLY" and len(reports[0].get("controls",[]))==21 and len(set(reports[0]["controls"]))==21)
result.update(state="QUALIFIED_SUPPLEMENTAL_POLICY_ROOT_ONLY" if qualified else "RED_OR_UNQUALIFIED",exit=completed.exit_code,timed_out=completed.timed_out,seconds=time.perf_counter()-started,reports=reports,native=native,after=after,image_after=image_after,qualified=qualified,log_sha256=sha(out/"raw.log"))
receipt.write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8",newline="\n")
print(json.dumps({k:result[k] for k in ("label","state","qualified","exit","log_sha256")}),flush=True)
if not qualified:
    print(raw[-6500:])
raise SystemExit(0 if qualified else 1)
