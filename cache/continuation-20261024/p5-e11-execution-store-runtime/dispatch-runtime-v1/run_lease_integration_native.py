"""First official frozen new/affected dispatcher legs; no gate customization."""
from pathlib import Path
import hashlib,json,re,subprocess,sys,zipfile
Q=Path(__file__).resolve().parent
A=Path("C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/linux-archives/P5-E11-DISPATCH-LEASE-INTEGRATION-SOURCE-20261028")
M=json.loads((A/"manifest.json").read_text(encoding="utf-8"))
SOURCE=A/"source"
SELECT=json.loads((Q/"lease-integration-native-selection.json").read_text(encoding="utf-8"))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def identity():
 assert M["head"]=="e966c55322c24fc9f2ecefe15bb7b0012d3ba152" and len(M["files"])==1598
 assert sha(A/"source.zip")==M["archive_sha256"]=="6f14e5b93fa29d48aae6be95ba03e5c0e979cabf4ee72caafeb37a679dbff691"
 for name,pin in M["files"].items():assert sha(SOURCE/name)==pin,name
 with zipfile.ZipFile(A/"source.zip") as z:
  names=[i.filename for i in z.infolist()if not i.is_dir()]
  assert len(names)==len(set(names))==1598 and set(names)==set(M["files"])
  assert all(hashlib.sha256(z.read(n)).hexdigest()==pin for n,pin in M["files"].items())
 image=subprocess.run(["docker","image","inspect","--format","{{.Id}}","trader-linux-test:c4c2f8cdce5c"],capture_output=True,text=True,check=True).stdout.strip()
 assert image=="sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
 return {"head":M["head"],"files":1598,"ZIP":sha(A/"source.zip"),"manifest":sha(A/"manifest.json"),"all_files_and_ZIP_members_exact":True,"image":image,"helper_sha256":sha(Path(__file__)),"selection_sha256":sha(Q/"lease-integration-native-selection.json")}
def write(p,d):p.write_text(json.dumps(d,indent=2)+"\n",encoding="utf-8")
R={"status":"RUNNING_FIRST_NEW_A_B","source":M["head"],"legs":[],"whole_phase_acceptance":False}
for leg in ["A","B"]:
 out=Q/("lease-integration-native-"+leg);out.mkdir(exist_ok=False);before=identity();write(out/"before.json",before)
 argv=[sys.executable,"-I","-B","-X","utf8",str(SOURCE/"scripts/linux_gate.py"),"pytest","--leg",leg,"--label","P5-DISPATCH-LEASE-"+leg+"-1028","--","-v",*SELECT[leg]]
 with (out/"run.log").open("xb")as log:done=subprocess.run(argv,cwd=SOURCE,stdout=log,stderr=subprocess.STDOUT,check=False)
 after=identity();write(out/"after.json",after);text=(out/"run.log").read_text(encoding="utf-8",errors="replace");markers=[x.removeprefix("LINUX-GATE-RESULT ")for x in text.splitlines()if x.startswith("LINUX-GATE-RESULT ")];native=json.loads(markers[0])if len(markers)==1 else None
 report=None if native is None else native.get("steps",{}).get("pytest-"+leg,{}).get("report")
 good=bool(done.returncode==0 and native and native["python"]=="3.14.8"and native["machine"]=="x86_64"and native["steps"]["snapshot"]["files"]==1598 and native["steps"]["snapshot"]["skipped"]==0 and all(v["exit"]==0 for v in native["steps"].values())and report and report["outcomes"]=={"passed":SELECT["expected"][leg]}and report["exit_status"]==0 and report["deselected"]==0 and report["failures"]==[]and report["skips"]=={}and before==after)
 row={"leg":leg,"process_exit":done.returncode,"native":native,"report":report,"before_after_exact":before==after,"raw_sha256":sha(out/"run.log"),"expected":SELECT["expected"][leg],"qualified":good}
 write(out/"result.json",row);R["legs"].append(row);write(Q/"lease-integration-native-result.json",R);print(json.dumps(row),flush=True)
 if not good:R["status"]="RED_OR_UNQUALIFIED_PRESERVED";write(Q/"lease-integration-native-result.json",R);raise SystemExit(1)
R["status"]="QUALIFIED_LEASE_INTEGRATION_A2_B32_RETAINED_SCOPE_EXPLICIT";write(Q/"lease-integration-native-result.json",R)
