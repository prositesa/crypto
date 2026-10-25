from pathlib import Path
import hashlib,json,subprocess,sys
root=Path("C:/Users/NSDAA/CRYPTO");base=root/".cache/continuation-20261024";claim=(base/sys.argv[1]).resolve();assert claim.is_relative_to(base.resolve()) and claim.suffix==".json"
target=claim.parent/(sys.argv[2] if len(sys.argv)>2 else "source-release.json");assert target.parent==claim.parent and target.suffix==".json"
remote=subprocess.check_output(["git","-c","core.fsmonitor=false","ls-remote","origin","refs/heads/sync-state"],cwd=root,text=True).split()[0]
name="cache/"+claim.relative_to(root/".cache").as_posix()
done=subprocess.run(["git","-c","core.fsmonitor=false","show",remote+":"+name],cwd=root,capture_output=True)
if done.returncode:print(json.dumps({"status":"PENDING_CLAIM_NOT_IN_CURRENT_REMOTE_STATE","remote":remote,"claim":str(claim)}),flush=True);raise SystemExit(0)
assert done.stdout==claim.read_bytes()
r={"status":"RELEASED_VERIFIED_REMOTE_SYNC_STATE_BYTEEXACT","sync_state":remote,"claim_path":str(claim),"claim_sha256":hashlib.sha256(done.stdout).hexdigest(),"authority":"GitHubactualrefcontains exactclaim bytes; no lock/process/router action"}
if not target.exists():target.write_text(json.dumps(r,indent=2)+"\n",encoding="utf-8")
else:assert json.loads(target.read_text())["claim_sha256"]==r["claim_sha256"]
print(json.dumps(r),flush=True)