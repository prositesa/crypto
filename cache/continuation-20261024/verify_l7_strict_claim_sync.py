from pathlib import Path
import hashlib,json,subprocess
root=Path(r"C:/Users/NSDAA/CRYPTO");base=root/".cache/continuation-20261024/linux-runtime-reconciliation/l6-recovery-type-v2-source-checkpoint"
expected=(base/"l7-strict-claim.json").read_bytes()
ref=subprocess.check_output(["git","rev-parse","origin/sync-state"],cwd=root,text=True).strip()
key="cache/continuation-20261024/linux-runtime-reconciliation/l6-recovery-type-v2-source-checkpoint/l7-strict-claim.json"
done=subprocess.run(["git","show",ref+":"+key],cwd=root,capture_output=True)
if done.returncode:
    print(json.dumps({"published":False,"ref":ref,"claim_sha256":hashlib.sha256(expected).hexdigest()}))
else:
    assert done.stdout==expected
    doc=json.loads(subprocess.check_output(["git","show",ref+":machines/win-naji.json"],cwd=root))
    record={"status":"RELEASED_CACHE_STRICT3_AFTER_VERIFIED_STATE_SYNC","sync_state_ref":ref,"claim_sha256":hashlib.sha256(expected).hexdigest(),"claim_byte_exact":True,"published_code_task":"f713c2c1801b84774ef95332b5ad70c86f00cbcb","canonical":"85d7f236d6a1d284f982fedcfb72e3430cce36ad","machine_document_sha256":hashlib.sha256(json.dumps(doc,sort_keys=True).encode()).hexdigest(),"manual34536":"LOCK_BUSY/no break","product_apply":"AFTER_L6_ACCEPTANCE","owner":"handoff author, ROOT apply; KR4 independentpeer"}
    p=base/"l7-strict-release.json";assert not p.exists();p.write_text(json.dumps(record,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(record))