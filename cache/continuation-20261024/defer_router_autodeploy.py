from pathlib import Path
import json, hashlib, datetime
root=Path(r"C:/Users/NSDAA/CRYPTO")
p=root/".cache/sync-router/manifest.json"
raw=p.read_bytes(); doc=json.loads(raw)
out=root/".cache/continuation-20261024/router-deferral-20261025"
out.mkdir(parents=True,exist_ok=True)
backup=out/"manifest-before.json"
if not backup.exists(): backup.write_bytes(raw)
elif backup.read_bytes()!=raw and doc.get("auto_deploy") is not False: raise SystemExit("different preserved manifest")
if doc.get("auto_deploy") is True:
    old=b'"auto_deploy": true'
    assert raw.count(old)==1
    updated=raw.replace(old,b'"auto_deploy": false',1)
    check=json.loads(updated)
    expected=dict(doc); expected["auto_deploy"]=False
    assert check==expected
    p.write_bytes(updated)
else:
    assert doc.get("auto_deploy") is False
    updated=raw
receipt={"user_decision":"Defer every router sync/deploy until later; continue local Linux checks and GitHub","supported_setting":"auto_deploy=false","sha256_before":hashlib.sha256(backup.read_bytes()).hexdigest(),"sha256_after":hashlib.sha256(updated).hexdigest(),"other_fields_unchanged":True,"router_operations":0,"remaining":"Existing sync still probes inventory; explicit supported all-router deferral needs a claimed source change."}
(out/"auto-deploy-disabled.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8")
print(json.dumps(receipt))