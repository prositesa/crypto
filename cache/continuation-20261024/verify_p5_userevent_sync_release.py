from pathlib import Path
import hashlib,json,subprocess
root=Path(r"C:/Users/NSDAA/CRYPTO");base=root/".cache/continuation-20261024/phase5-continuation/E1/userevent-native-source-checkpoint-v2"
p=base/"receipt.json";raw=p.read_bytes();ref=subprocess.check_output(["git","rev-parse","origin/sync-state"],cwd=root,text=True).strip()
key="cache/continuation-20261024/phase5-continuation/E1/userevent-native-source-checkpoint-v2/receipt.json"
stored=subprocess.check_output(["git","show",ref+":"+key],cwd=root);assert stored==raw
record={"status":"FIRST_NATIVE_CHECK_RELEASED_AFTER_VERIFIED_SYNC","sync_state_ref":ref,"checkpoint_receipt_sha256":hashlib.sha256(raw).hexdigest(),"checkpoint_byte_exact":True,"PR15_source":"971245a15804e0d414addecc3d1bdf4bf161debc","owned2_unchanged":True,"only_selector":"tests/unit/execution/test_user_events.py","SCOPE":"RED4occurrences3unique, no phase acceptance"}
out=base/"native-release.json";assert not out.exists();out.write_text(json.dumps(record,indent=2)+"\n",encoding="utf-8");print(json.dumps(record))