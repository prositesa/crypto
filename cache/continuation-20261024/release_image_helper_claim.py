from pathlib import Path
import hashlib,json,subprocess
root=Path("C:/Users/NSDAA/CRYPTO");out=root/".cache/continuation-20261024/p6-image-helper-claim";p=out/"claim.json"
remote=subprocess.check_output(["git","-c","core.fsmonitor=false","ls-remote","origin","refs/heads/sync-state"],cwd=root,text=True).split()[0]
name="cache/continuation-20261024/p6-image-helper-claim/claim.json"
done=subprocess.run(["git","-c","core.fsmonitor=false","show",remote+":"+name],cwd=root,capture_output=True)
if done.returncode:
 print(json.dumps({"status":"PENDING_CLAIM_NOT_IN_LATEST_REMOTE_STATE","remote":remote}),flush=True)
else:
 assert done.stdout==p.read_bytes()
 r={"status":"RELEASED_VERIFIED_REMOTE_SYNC_STATE_BYTEEXACT","sync_state":remote,"claim_sha256":hashlib.sha256(done.stdout).hexdigest(),"source_paths":"IMAGE NEW2 only; server65/149/profiles/slots/boot/manifest unchanged","owner":"KR4cacheauthor/MVpeer/ROOTapply","authority":"GitHubactualsync-state refcontains exactclaim bytes; no lock/process/router action"}
 (out/"source-release.json").write_text(json.dumps(r,indent=2)+"\n",encoding="utf-8");print(json.dumps(r),flush=True)