from pathlib import Path
import ast,hashlib,json,subprocess
E=Path(__file__).parent
W=Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_716d3a0b-6d1-1")
R=Path("C:/Users/NSDAA/CRYPTO")
logical="src/trader/risk/paper_prepared.py"
p=E/"candidate"/logical
original=p.read_bytes();digest=lambda value:hashlib.sha256(value).hexdigest()
# Binary stdin preserves LF on Windows; exact current configured canonical rules.
ruff=R/".venv/Scripts/ruff.exe"
commands=[[str(ruff),"format","--config",str(W/"pyproject.toml"),"--stdin-filename",logical,"-"],[str(ruff),"check","--config",str(W/"pyproject.toml"),"--stdin-filename",logical,"-"]]
result={"status":"WIP_STATIC_NOT_AUTHENTICATED_SOURCE_ACCEPTANCE","source_before":digest(original),"commands":[]}
for index,argv in enumerate(commands):
 data=original if index==0 else p.read_bytes()
 process=subprocess.run(argv,input=data,cwd=W,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=False)
 (E/f"STATIC1_{index}_stdout.bin").write_bytes(process.stdout)
 (E/f"STATIC1_{index}_stderr.txt").write_bytes(process.stderr)
 row={"argv":argv,"exit_code":process.returncode,"stdout_sha256":digest(process.stdout),"stderr_sha256":digest(process.stderr)}
 result["commands"].append(row)
 if process.returncode!=0:
  result["failed_step"]=index;break
 if index==0:p.write_bytes(process.stdout)
value=p.read_text(encoding="utf-8");ast.parse(value);compile(value,logical,"exec")
result["source_after"]=digest(p.read_bytes());result["ast_compile_only"]=True
(E/"STATIC1_RESULT.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
print(json.dumps(result));raise SystemExit(result["commands"][-1]["exit_code"])
