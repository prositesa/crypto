from pathlib import Path
import hashlib,json,subprocess
root=Path("C:/Users/NSDAA/CRYPTO");out=root/".cache/continuation-20261024/phase5-continuation/userevent-scope-results-venue-claim";p=out/"venue-claim.json"
remote=subprocess.check_output(["git","-c","core.fsmonitor=false","ls-remote","origin","refs/heads/sync-state"],cwd=root,text=True).split()[0]
done=subprocess.run(["git","-c","core.fsmonitor=false","show",remote+":cache/continuation-20261024/phase5-continuation/userevent-scope-results-venue-claim/venue-claim.json"],cwd=root,capture_output=True)
if done.returncode:print(json.dumps({"status":"PENDING_CLAIM_REMOTE_SYNC","remote":remote}),flush=True)
else:
 assert done.stdout==p.read_bytes()
 r={"status":"RELEASED_ACTUAL_REMOTE_SYNC_STATE_BYTEEXACT","sync_state":remote,"claim_sha256":hashlib.sha256(done.stdout).hexdigest(),"paths":"venue_ports.py7827/test_venue_portsb2c5 SAMEPR15 exact2","ROOTindependentpeer":"5657bd7db40ba08df5c6ae459939e9484d55ae2c8ad01a21b005dad62166bf78","native133and56":"RETAINED/no replay"}
 (out/"venue-source-release.json").write_text(json.dumps(r,indent=2)+"\n",encoding="utf-8");print(json.dumps(r),flush=True)