from pathlib import Path
import hashlib,importlib.util,json,subprocess,sys
R=Path("C:/Users/NSDAA/CRYPTO")
P=R/".cache/p6-full-closure/sbox-role-installed-cohort-20261106/fd3-exec-probe-v2"
A=R/".cache/continuation-20261024/linux-archives/P6-SBOX-ROLE-ARCH-FAILED24-20261106"
IMAGE="trader-linux-test:c4c2f8cdce5c"
ID="sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
LABEL="P6-FD3-EXEC-UID1000-DIAG-V2"
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert sys.argv[1:]==[]
assert sha(A/"manifest.json")=="d302279e6b268a738f839bba989a58a435bbd613a29caf246e6cb8d806aa14dd"
m=json.loads((A/"manifest.json").read_text(encoding="utf-8"));assert m["head"]=="9d6c2484cb98eb67ac12de05b250352c95a39416"
assert len(m["files"])==2354 and m["archive_sha256"]=="9e521705f8456a65e4903593f15d83ef18d1ffc4742df2b095619e4ae31c10c3"
assert sha(P/"fd3_probe.py")=="c37083d3a189925cb3ca95ebaf4da08fb26f4c0ca3ad250d99bc6cf493e713db"
def identities():
    return [n for n,h in m["files"].items() if not (A/"source"/n).is_file() or sha(A/"source"/n)!=h]+([] if sha(A/"source.zip")==m["archive_sha256"] else ["ZIP"])+([] if sha(P/"fd3_probe.py")=="c37083d3a189925cb3ca95ebaf4da08fb26f4c0ca3ad250d99bc6cf493e713db" else ["PROBE"])
def docker(*args):return subprocess.check_output(["docker",*args],encoding="utf-8").strip()
before=identities();assert not before
assert docker("image","inspect",IMAGE,"--format","{{.Id}}")==ID
filter="label=trader.linux-gate.label="+LABEL
assert not docker("ps","-aq","--filter",filter)
sys.dont_write_bytecode=True
spec=importlib.util.spec_from_file_location("fd_probe_original_gate",A/"source/scripts/linux_gate.py");assert spec and spec.loader
gate=importlib.util.module_from_spec(spec);sys.modules[spec.name]=gate;spec.loader.exec_module(gate)
code=(P/"fd3_probe.py").read_text(encoding="utf-8")
container=gate.ContainerSpec(image=IMAGE,command=gate.inner_command("run",rest=(gate.VENV_PYTHON,"-I","-B","-c",code)),user="1000:1000",mounts=(gate.source_mount(A/"source"),gate.Mount(target=gate.SCRATCH)),labels=((gate.LABEL_KEY,"1"),(gate.LABEL_KEY+".label",LABEL),(gate.LABEL_KEY+".step","fd3-ordinary-probe")))
out=P/LABEL;out.mkdir();result={"state":"RUNNING_DIAGNOSTIC_ONLY","head":m["head"],"source_files":2354,"source_zip":m["archive_sha256"],"before":before,"image_before":ID,"probe_sha256":"c37083d3a189925cb3ca95ebaf4da08fb26f4c0ca3ad250d99bc6cf493e713db"};(out/"result.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8");print(json.dumps(result),flush=True)
done=gate.run_container(container,out/"raw.log",180)
after=identities();image_after=docker("image","inspect",IMAGE,"--format","{{.Id}}");left=docker("ps","-aq","--filter",filter)
text=(out/"raw.log").read_text(encoding="utf-8");reports=[]
for line in text.splitlines():
    if line.startswith("{"):
        try:v=json.loads(line)
        except ValueError:continue
        if isinstance(v,dict) and v.get("status")=="FD3_EXEC_STDLIB_DIAGNOSTIC_ONLY":reports.append(v)
native=done.result or {};observed=reports[0] if len(reports)==1 else {}
qualified=(type(done.exit_code) is int and done.exit_code==0 and not done.timed_out and not after and image_after==ID and not left
    and set(native)=={"started_utc","machine","python","max_rss_kib","steps"} and native["machine"]=="x86_64" and native["python"]=="3.14.8"
    and set(native["steps"])=={"snapshot","install","run"} and all(type(v.get("exit")) is int and v["exit"]==0 for v in native["steps"].values())
    and native["steps"]["snapshot"].get("files")==2354 and native["steps"]["snapshot"].get("skipped")==0
    and set(observed)=={"status","uid","python","observations","actual_role_reader_observed"}
    and observed.get("uid")==[1000,1000,1000] and observed.get("python")=="3.14.8" and observed.get("actual_role_reader_observed") is False
    and len(observed.get("observations",[]))==3)
result.update(state="QUALIFIED_STDLIB_FD_DIAGNOSTIC_ONLY" if qualified else "RED_OR_UNQUALIFIED",exit=done.exit_code,timed_out=done.timed_out,after=after,image_after=image_after,owned_containers_after=left,native=native,observation=observed,qualified=qualified,raw_sha256=sha(out/"raw.log"),actual_role_cause="UNKNOWN_NO_READER_OBSERVATION")
(out/"result.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8");print(json.dumps(result),flush=True)
raise SystemExit(0 if qualified else 1)
