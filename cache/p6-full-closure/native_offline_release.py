from pathlib import Path
import ast
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
import time
import uuid

ROOT=Path("C:/Users/NSDAA/CRYPTO")
target=Path(sys.argv[1]).resolve(strict=True)
label=sys.argv[2]
assert target.is_relative_to(ROOT/".cache/p6-full-closure") and re.fullmatch("[A-Za-z0-9-]+",label)
manifest=json.loads((target/"manifest.json").read_text(encoding="utf-8"))
source=target/"source"
module="tests.unit.deploy.test_brain_offline_release"
test=source/"tests/unit/deploy/test_brain_offline_release.py"
tree=ast.parse(test.read_text(encoding="utf-8"))
names={n.name for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
assert {"_prepare_export","_root_offline","test_root_offline_command_refuses_nonroot_before_any_fixture_io","test_prepare_export_refuses_nonroot_before_destination_creation"}<=names
wheelbase=ROOT/".cache/p6-full-closure/offline-wheels/x86_64"
wheelhouse=wheelbase/"wheels"
wheelreceipt=json.loads((wheelbase/"result.json").read_text(encoding="utf-8"))
expected_wheels={row["name"]:row["sha256"] for row in wheelreceipt["inventory"]}
assert wheelreceipt["qualified"] and len(expected_wheels)==4
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def identities():
    errors=[n for n,d in manifest["files"].items() if not(source/n).is_file() or sha(source/n)!=d]
    if sha(target/"frozen.zip")!=manifest["archive_sha256"]:
        errors.append("ZIP")
    if {p.name for p in wheelhouse.iterdir()}!=expected_wheels.keys():
        errors.append("WHEELSET")
    errors += ["wheel:"+n for n,d in expected_wheels.items() if sha(wheelhouse/n)!=d]
    return errors
before=identities()
assert not before,before
out=target/label
out.mkdir()
evidence=out/"retained"
evidence.mkdir()
image="trader-linux-test:c4c2f8cdce5c"
def image_id():
    return subprocess.check_output(["docker","image","inspect",image,"--format","{{.Id}}"],encoding="utf-8").strip()
image_before=image_id()
assert image_before=="sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
sys.dont_write_bytecode=True
spec=importlib.util.spec_from_file_location("p6_offline_gate",source/"scripts/linux_gate.py")
assert spec and spec.loader
gate=importlib.util.module_from_spec(spec)
sys.modules[spec.name]=gate
spec.loader.exec_module(gate)
nonce=uuid.uuid4().hex[:12]
volumes={part:f"crypto-p6-offline-{manifest['head'][:8]}-{nonce}-{part}" for part in ("export","wheels")}
result={k:v for k,v in manifest.items() if k!="files"}
result.update(label=label,state="RUNNING",qualified=False,volumes=volumes,before=before,image_before=image_before,runner_sha256=sha(Path(__file__)),scope="Actual native x86 Linux ROOT offline full loader fixture only; no ARM/confirmed SI9/wholephase/deployment acceptance",steps=[])
receipt=out/"result.json"
def save():
    receipt.write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8",newline="\n")
save()
for name in volumes.values():
    done=subprocess.run(["docker","volume","create","--label",gate.LABEL_KEY+"=1","--label",gate.LABEL_KEY+".label="+label,name],text=True,encoding="utf-8",capture_output=True,check=True)
    assert done.stdout.strip()==name
prep_code='''import hashlib,json,os,pathlib,runpy,stat,sys
sys.dont_write_bytecode=True
sys.path.insert(0,'/work')
expected=json.loads(sys.argv[1])
wheelout=pathlib.Path('/wheel-output')
assert not list(wheelout.iterdir())
os.chmod(wheelout,0o755)
for name,pin in sorted(expected.items()):
    source=pathlib.Path('/wheel-data')/name
    info=source.lstat()
    assert stat.S_ISREG(info.st_mode) and info.st_nlink==1
    raw=source.read_bytes()
    assert hashlib.sha256(raw).hexdigest()==pin
    dest=wheelout/name
    with dest.open('xb') as handle:
        handle.write(raw)
        handle.flush()
        os.fsync(handle.fileno())
    dest.chmod(0o444)
    assert hashlib.sha256(dest.read_bytes()).hexdigest()==pin
sys.argv=['tests.unit.deploy.test_brain_offline_release','--prepare-export','/fixture/export']
runpy.run_module('tests.unit.deploy.test_brain_offline_release',run_name='__main__')
'''
root_code='''import pathlib,runpy,sys,tarfile
sys.dont_write_bytecode=True
sys.path.insert(0,'/work')
sys.argv=['tests.unit.deploy.test_brain_offline_release','--root-offline']
try:
    runpy.run_module('tests.unit.deploy.test_brain_offline_release',run_name='__main__')
finally:
    with tarfile.open('/evidence/retained-fixtures.tar','w',format=tarfile.PAX_FORMAT) as archive:
        for root in sorted(pathlib.Path('/run').glob('brain-offline-fixture-*')):
            archive.add(root,arcname=root.name,recursive=True)
'''
def run_step(name,code,mounts,extra=()):
    command=(gate.VENV_PYTHON,"-I","-B","-c",code,*extra)
    container=gate.ContainerSpec(image=image,command=gate.inner_command("run",rest=command),user="0:0",mounts=(gate.source_mount(source),gate.Mount(target=gate.SCRATCH),*mounts),labels=((gate.LABEL_KEY,"1"),(gate.LABEL_KEY+".label",label),(gate.LABEL_KEY+".step",name)))
    started=time.perf_counter()
    outcome=gate.run_container(container,out/(name+".log"),300)
    raw=(out/(name+".log")).read_text(encoding="utf-8",errors="replace")
    reports=[]
    for line in raw.splitlines():
        if line.startswith("{"):
            try:
                data=json.loads(line)
            except ValueError:
                continue
            if isinstance(data,dict) and "status" in data:
                reports.append(data)
    native=outcome.result or {}
    qualified=(outcome.exit_code==0 and not outcome.timed_out and native.get("machine")=="x86_64" and native.get("python")=="3.14.8" and native.get("steps",{}).get("snapshot",{}).get("files")==manifest["file_count"] and native.get("steps",{}).get("snapshot",{}).get("skipped")==0 and native.get("steps",{}).get("run",{}).get("exit")==0 and bool(reports))
    step=dict(name=name,exit=outcome.exit_code,timed_out=outcome.timed_out,seconds=time.perf_counter()-started,native=native,reports=reports,log_sha256=sha(out/(name+".log")),qualified=qualified)
    result["steps"].append(step)
    save()
    return step
try:
    print(json.dumps({"label":label,"state":"RUNNING","head":manifest["head"],"volumes":volumes}),flush=True)
    prep=run_step("prepare",prep_code,(gate.Mount(target="/fixture",source=volumes["export"]),gate.Mount(target="/wheel-output",source=volumes["wheels"]),gate.Mount(target="/wheel-data",source=str(wheelhouse),kind="bind",readonly=True)),(json.dumps(expected_wheels,sort_keys=True),))
    assert prep["qualified"] and prep["reports"][-1]["status"]=="PREPARED_NOT_INSTALLED","preparer failed"
    actual=run_step("root-offline",root_code,(gate.Mount(target="/run/brain-offline-export",source=volumes["export"],readonly=True),gate.Mount(target="/opt/wheels/safebox",source=volumes["wheels"],readonly=True),gate.Mount(target="/evidence",source=str(evidence),kind="bind")))
    report=actual["reports"][-1] if actual["reports"] else {}
    expected_controls=["actual-ro-export-source-wheel-parity","actual-load-offline-venv-install-freeze-record-check","installed-venv-real-uid1120-identity-and-full-package-import-closure","actual-same-generation-restart-revalidates-existing-runtime","actual-installed-entrypoint-missing-producers-held78","actual-installed-code-tamper-refused-original-and-failure-bytes-retained"]
    assert actual["qualified"] and report.get("status")=="PASS" and report.get("count")==6
    assert report.get("controls")==expected_controls
    assert report.get("runtime_build")=="PASS_ACTUAL_FROZEN_LOADER" and report.get("installed_uid1120_identity")=="PASS" and report.get("provider_calls")==0
    assert report.get("full_startup")=="EXPECTED_HELD78_ACTUAL_PRODUCERS_ABSENT_NO_READY"
    result["qualified"]=True
except BaseException as error:
    result.update(error_type=type(error).__name__,error=str(error))
finally:
    result.update(after=identities(),image_after=image_id(),retained={p.name:sha(p) for p in evidence.iterdir() if p.is_file()})
    if result["after"] or result["image_after"]!=image_before:
        result["qualified"]=False
    result["state"]="QUALIFIED_NATIVE_X86_ROOT_ONLY" if result["qualified"] else "RED_OR_UNQUALIFIED"
    save()
print(json.dumps({k:v for k,v in result.items() if k in ("label","state","qualified","error","error_type","after","retained")}),flush=True)
if not result["qualified"] and result["steps"]:
    last=result["steps"][-1]["name"]
    print((out/(last+".log")).read_text(encoding="utf-8",errors="replace")[-6500:])
raise SystemExit(0 if result["qualified"] else 1)
