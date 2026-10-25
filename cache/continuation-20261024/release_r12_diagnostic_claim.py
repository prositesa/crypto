from pathlib import Path
import hashlib,json,subprocess
root=Path("C:/Users/NSDAA/CRYPTO");out=root/".cache/continuation-20261024/phase5-continuation/E0/r12-diagnostic-claim"
def git(*a):return subprocess.check_output(["git","-c","core.fsmonitor=false",*a],cwd=root)
remote=git("ls-remote","origin","refs/heads/sync-state").decode().split()[0]
p=out/"claim.json";name="cache/continuation-20261024/phase5-continuation/E0/r12-diagnostic-claim/claim.json"
blob=git("show",remote+":"+name);assert blob==p.read_bytes()
r={"status":"RELEASED_AFTER_VERIFIED_ACTUAL_SYNC","sync_state":remote,"claim_sha256":hashlib.sha256(blob).hexdigest(),"watch_receipt":"round67 canonicalf2798407 stateup7 down0 conflicts0; routerdeferred/unreachable","manual52800":"maystillwait; notclaimedassuccess","scope":"existingPR14diagnosticexact1cache/staticthenROOTapply"}
(out/"source-release.json").write_text(json.dumps(r,indent=2)+"\n",encoding="utf-8")
print(json.dumps(r),flush=True)