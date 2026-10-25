from pathlib import Path
import hashlib,json,subprocess
root=Path("C:/Users/NSDAA/CRYPTO");tree=Path("C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO");out=root/".cache/continuation-20261024/l6-green-l7-and-p5-source-checkpoint"
r=json.loads((out/"receipt.json").read_text());targets=r["L7_python_targets"];assert len(targets)==17
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
pins={n:sha(tree/n) for n in targets};config=sha(tree/"pyproject.toml");p=out/"actual-l7-mypy.json";assert not p.exists()
cmd=[str(root/".venv/Scripts/python.exe"),"-I","-m","mypy","--platform","linux","--cache-dir",str(out/"mypy-cache-L7"),*targets]
done=subprocess.run(cmd,cwd=tree,capture_output=True);log=out/"actual-l7-mypy.log";log.write_bytes(done.stdout+done.stderr)
assert all(sha(tree/n)==d for n,d in pins.items()) and sha(tree/"pyproject.toml")==config
result={"source":"9a217d709d054a340e9716c34cc3fc32a596b416","targets":pins,"context_config":config,"exit":done.returncode,"actual_worktree_context":True,"source17_unchanged":True,"log_sha256":sha(log)}
p.write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8");print(json.dumps(result),flush=True);print(log.read_text(),flush=True);raise SystemExit(done.returncode)