"""Exact-source owned manual freeze then ONE official light x86 diagnostic."""
import argparse,subprocess,json,sys,datetime,re
from pathlib import Path
a=argparse.ArgumentParser();a.add_argument("head");a.add_argument("label");a.add_argument("--branch",required=True);a.add_argument("--tests",nargs="+");o=a.parse_args()
r=Path("C:/Users/NSDAA/CRYPTO");f=r/".cache/integration/frozen"/o.label;meta=r/".cache/integration/diagnostics"/o.label
def g(*v):return subprocess.run(["git","-C",str(r),*v],check=True,stdout=subprocess.PIPE).stdout
assert re.fullmatch(r"(?:DIAG|MUT)-P6-[A-Za-z0-9-]+",o.label) and re.fullmatch(r"[0-9a-f]{40}",o.head)
assert f.parent.resolve()==(r/".cache/integration/frozen").resolve()
assert not f.exists() and not meta.exists()
assert g("rev-parse","refs/remotes/origin/"+o.branch).decode().strip()==o.head
g("worktree","add","--detach",str(f),o.head);g("worktree","lock","--reason","Codex01a20b61 owned "+o.label,str(f))
assert not subprocess.run(["git","-C",str(f),"status","--porcelain=v1","--untracked-files=all"],check=True,stdout=subprocess.PIPE).stdout
argv=[sys.executable,"-I",str(r/"_wf/claude-85437152/qualify.py"),str(f),o.label,"--leg","B","--diagnostic","--",*(o.tests or ["tests/unit/service/test_default_ca_native_controls.py"])]
start=datetime.datetime.now(datetime.UTC).isoformat();child=subprocess.Popen(argv,cwd=r)
process_home=Path(__file__).parent/"process-records";process_home.mkdir(exist_ok=True);p=process_home/(o.label+".json");p.write_text(json.dumps({"terminal":False,"pid":child.pid,"head":o.head,"label":o.label,"argv":argv,"started_utc":start,"freeze_owned_locked":str(f)},indent=2)+"\n",encoding="utf-8")
print(json.dumps({"label":o.label,"head":o.head,"pid":child.pid,"frozen":str(f),"diagnostic_only":True}),flush=True)
status=child.wait();p=meta/"diagnostic.process.json";assert meta.is_dir();p.write_text(json.dumps({"terminal":True,"exit":status,"pid":child.pid,"head":o.head,"label":o.label,"argv":argv,"started_utc":start,"finished_utc":datetime.datetime.now(datetime.UTC).isoformat(),"freeze_owned_locked":str(f)},indent=2)+"\n",encoding="utf-8");raise SystemExit(status)
