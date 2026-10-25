from pathlib import Path
import hashlib,json,subprocess
root=Path(r"C:/Users/NSDAA/CRYPTO");base=root/".cache/continuation-20261024/linux-runtime-reconciliation/l6-924-followups-source-checkpoint"
p=base/"p5-userevent-scope-claim.json";raw=p.read_bytes();ref=subprocess.check_output(["git","rev-parse","origin/sync-state"],cwd=root,text=True).strip()
key="cache/continuation-20261024/linux-runtime-reconciliation/l6-924-followups-source-checkpoint/p5-userevent-scope-claim.json"
d=subprocess.run(["git","show",ref+":"+key],cwd=root,capture_output=True)
if d.returncode or d.stdout!=raw:print(json.dumps({"released":False,"ref":ref}))
else:
    record={"status":"P5_SCOPE2_CACHE_SOURCE_RELEASED_AFTER_VERIFIED_SYNC","ref":ref,"claim_sha256":hashlib.sha256(raw).hexdigest(),"claim_byte_exact":True,"published_PR15":"6ab6c38c07d01cb2a24af05d9f64b67aeb573e88","ROOT":"59e0dfe0/8fe960cd","owner":"KR4author/MVpeer/ROOTapply","native133_replay":False,"realcredential_permission":False}
    p=base/"p5-scope-release.json";assert not p.exists();p.write_text(json.dumps(record,indent=2)+"\n",encoding="utf-8");print(json.dumps(record))