from pathlib import Path
import hashlib,json,subprocess
root=Path(r"C:/Users/NSDAA/CRYPTO");tree=Path(r"C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO")
base=root/".cache/continuation-20261024/linux-runtime-reconciliation";out=base/"l6-924-followups-source-checkpoint"
pins={}
for folder in ["core16-source-checkpoint","process-guard-checkpoint","cli15-v4-and-opaque-source-checkpoint","metadata8-and-cli-alias-checkpoint","focused-l6-integration-source-checkpoint-v2","integration-v5-source-checkpoint","integration-v6-type-source-checkpoint","l6-ledger-source-checkpoint","l6-arm64-source-checkpoint","l6-recovery-source-checkpoint","l6-recovery-type-v2-source-checkpoint","l6-924-followups-source-checkpoint"]:
    pins.update(json.loads((base/folder/"receipt.json").read_text())["files"])
pins={n:d for n,d in pins.items() if n.endswith(".py")};assert len(pins)==51,len(pins)
def intact():return all(hashlib.sha256((tree/n).read_bytes()).hexdigest()==d for n,d in pins.items())
assert intact() and not (out/"actual-worktree-mypy.json").exists()
done=subprocess.run([str(root/".venv/Scripts/python.exe"),"-I","-m","mypy","--platform","linux","--cache-dir",str(out/"mypy-cache"),*pins],cwd=tree,capture_output=True,text=True,encoding="utf-8")
log=out/"actual-worktree-mypy.log";log.write_text(done.stdout+done.stderr,encoding="utf-8",newline="\n");assert intact()
record={"source":"59e0dfe0ae1bb0bc02d0f6a7feab10701839d8ef","targets":list(pins),"exit":done.returncode,"source51_unchanged":True,"log_sha256":hashlib.sha256(log.read_bytes()).hexdigest()}
(out/"actual-worktree-mypy.json").write_text(json.dumps(record,indent=2)+"\n",encoding="utf-8");print(json.dumps(record),flush=True);print(log.read_text(),flush=True);raise SystemExit(done.returncode)