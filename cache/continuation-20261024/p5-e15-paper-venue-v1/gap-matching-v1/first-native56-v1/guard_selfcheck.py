from pathlib import Path
import copy, hashlib, importlib.util, json, stat
D=Path(__file__).resolve().parent
s=importlib.util.spec_from_file_location("gap56_host_controls",D/"run_gap56.py"); g=importlib.util.module_from_spec(s); s.loader.exec_module(g)
rows=[]
def record(name,fn,ok):
 try:r=fn()
 except (AssertionError,KeyError,StopIteration,FileNotFoundError):
  assert not ok,name
 else:assert ok and r is not False,name
 rows.append({"name":name,"expected_accept":ok,"PASS":True})
record("actual_complete_frozen_preflight",g.preflight,True)
expected=g.release_expected(); good={**expected,"review_sha256":"a"*64}; review={"status":"CLOSED0",**{k:expected[k] for k in ("prepared_sha256","bundle_sha256","source_head","source_zip_sha256")}}
record("modeled_exact_release_schema",lambda:g.validate_release_object(good,expected,review,"a"*64),True)
for key in expected:
 bad=copy.deepcopy(good); bad[key]="WRONG"
 record("refuse_release_field_"+key,lambda bad=bad:g.validate_release_object(bad,expected,review,"a"*64),False)
record("refuse_wrong_review_hash",lambda:g.validate_release_object(good,expected,review,"b"*64),False)
for key in review:
 bad=copy.deepcopy(review);bad[key]="WRONG"
 record("refuse_review_field_"+key,lambda bad=bad:g.validate_release_object(good,expected,bad,"a"*64),False)
original_read=g.read
q=json.loads(original_read(D/"effective-input-qualification.json")); canonical=next(Path(p) for p in q["effective_current_inputs"] if p.replace("\\","/").endswith("/docs/spec/readme-answers.md"))
for name,target in [("canonical_append_drift",canonical),("claimed_prefix_drift",D/"claimed-canonical-answers-e148.bin"),("frozen_branch_answers_drift",g.A/"source/docs/spec/readme-answers.md")]:
 def altered(p,target=target):return original_read(p)+b"UNCLAIMED_APPEND" if p==target else original_read(p)
 g.read=altered
 record("refuse_"+name,g.verify_inputs,False)
 g.read=original_read
record("actual_directory_root",lambda:g.regular_directory(D) is None,True)
record("actual_file_root_refused",lambda:g.regular_directory(D/"run_gap56.py"),False)
# No OS symlink is created. This is a pure explicit lstat type model of the same entry guard.
class RootModel:
 def lstat(self):return type("L",(),{"st_mode":stat.S_IFLNK|0o777})()
 def is_symlink(self):return True
 def is_junction(self):return False
record("modeled_lstat_symlink_root_refused",lambda:g.regular_directory(RootModel()),False)
assert g.preflight()["Docker_calls"]==0
result={"status":"PURE_HOST_GUARDS_GREEN","positive":sum(r["expected_accept"] for r in rows),"negative":sum(not r["expected_accept"] for r in rows),"rows":rows,"actual_frozen_preflight":g.preflight(),"modeled_release_is_not_Root_authorization":True,"root_symlink_control":"Modeled lstat S_IFLNK only; actual directory/file roots checked. No OS symlink/native/privilege operation.","native_runs":0,"Docker_calls":0,"source_or_test_imports":0}
p=D/"guard-selfcheck.json";assert not p.exists();p.write_bytes((json.dumps(result,indent=2)+"\n").encode("utf-8"));print(json.dumps(result),flush=True)
