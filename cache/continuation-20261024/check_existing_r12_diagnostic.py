from pathlib import Path
import hashlib,json,subprocess
root=Path("C:/Users/NSDAA/CRYPTO");pr=root/".claude/worktrees/codex-p5-e0-guardrails";base=root/".cache/continuation-20261024";out=base/"phase5-continuation/E0/r12-diagnostic-static";assert not out.exists();out.mkdir()
claim=base/"phase5-continuation/E0/r12-diagnostic-claim";release=json.loads((claim/"source-release.json").read_text());assert release["claim_sha256"]=="d6384730d0903c4f0d00d2b2c08e25838d76d4fe6b243eab3a02e58de29a4602"
n="tests/unit/ctl/test_risk_command.py";candidate=base/"phase5-continuation/E0/r12-diagnostic-proposal/v2/candidate-test_risk_command.py"
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(candidate)=="441fe334d62e368ef33a8fb5939f498b5dd6cd5d271d7dcb14de2414857df8c4"
ctx=[n,"pyproject.toml","tests/conftest.py","tests/support/risk_scenario.py","src/trader/admin/risk/production.py"]
# Resolve onlyactual trackedcontextfiles; pathforecasts cannot become evidence.
ctx=[x for x in ctx if (pr/x).is_file()];pins={x:sha(pr/x) for x in ctx};assert pins[n]=="68c11c3535a9d990726bb0ee5c6187cb88163874398d099ac0b3c6915a7430ad"
checks=[]
for label,args in [("ruff",["ruff","check","--no-cache","--stdin-filename",n,"-"]),("format",["ruff","format","--check","--stdin-filename",n,"-"])]:
 done=subprocess.run([str(root/".venv/Scripts/python.exe"),"-I","-m",*args],cwd=pr,input=candidate.read_bytes(),capture_output=True)
 p=out/(label+".log");p.write_bytes(done.stdout+done.stderr);checks.append({"label":label,"exit":done.returncode,"log_sha256":sha(p)})
args=[str(root/".venv/Scripts/python.exe"),"-I","-m","mypy","--platform","linux","--config-file",str(pr/"pyproject.toml"),"--cache-dir",str(out/"mypy-cache"),"--shadow-file",str(pr/n),str(candidate),str(pr/n)]
(out/"mypy-request.json").write_text(json.dumps({"argv":args,"cwd":str(pr),"before":pins},indent=2)+"\n",encoding="utf-8")
done=subprocess.run(args,cwd=pr,capture_output=True);p=out/"mypy.log";p.write_bytes(done.stdout+done.stderr);checks.append({"label":"coherentactualPR14shadowmypy1","exit":done.returncode,"log_sha256":sha(p)})
assert all(sha(pr/x)==d for x,d in pins.items());assert sha(candidate)=="441fe334d62e368ef33a8fb5939f498b5dd6cd5d271d7dcb14de2414857df8c4"
r={"candidate":sha(candidate),"checks":checks,"context_unchanged":pins,"native":0,"sourceapply":0,"sourceclaim_release":release}
(out/"result.json").write_text(json.dumps(r,indent=2)+"\n",encoding="utf-8");print(json.dumps(r),flush=True)
for x in checks:print(x["label"]+": "+(out/("mypy.log" if x["label"].endswith("mypy1") else x["label"]+".log")).read_text(),flush=True)
raise SystemExit(1 if any(x["exit"] for x in checks) else 0)