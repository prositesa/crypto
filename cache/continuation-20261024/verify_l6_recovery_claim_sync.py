from pathlib import Path
import hashlib,json,subprocess
root=Path(r"C:/Users/NSDAA/CRYPTO");base=root/".cache/continuation-20261024/linux-runtime-reconciliation/l6-recovery-gaps-claim"
path="cache/continuation-20261024/linux-runtime-reconciliation/l6-recovery-gaps-claim/claim.json"
ref=subprocess.check_output(["git","rev-parse","origin/sync-state"],cwd=root,text=True).strip()
stored=subprocess.check_output(["git","show",ref+":"+path],cwd=root)
expected=(base/"claim.json").read_bytes()
assert stored==expected
doc=json.loads(subprocess.check_output(["git","show",ref+":machines/win-naji.json"],cwd=root))
receipt={"status":"RELEASED_AFTER_COMPLETED_WATCH36","head":"06eaba5fc86c34f0aeb236655329498aac10c191","watch_round":36,"up":41,"down":0,"conflicts":0,"sync_state_ref":ref,"claim_blob_sha256":hashlib.sha256(stored).hexdigest(),"claim_exact":True,"manual32946":"LOCK_BUSY, not success; no break","router":"unreachable; auto_deployfalse; deferred","owner_pairs":"MVCLI2/KR4FileVault2 cacheonly first"}
out=base/"release.json";assert not out.exists();out.write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8")
print(json.dumps(receipt),flush=True)