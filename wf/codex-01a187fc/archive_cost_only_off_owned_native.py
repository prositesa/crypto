from pathlib import Path
import ast,hashlib,json,subprocess,sys,datetime
sys.stdout.reconfigure(encoding="utf-8")
R=Path("C:/Users/NSDAA/CRYPTO");HEAD="748c1b2e65d766e2bfc430f0338cf8c9346f3976";LABEL="DIAG-COSTONLY-OFF-748C1B2E-ARM-A"
Q=R/".cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/economic-operation-v1/system-leverage-producer-v1/primary-observed-v1/coherent-union-v1/first-primary-market-union-v1/cost-only-off-v1/owned-cleanup-v1";Q=Path("\\\\?\\"+str(Q.resolve()))
F=R/".claude/worktrees/run-cost-owned-off-748c1b2e-arm";A=R/".cache/integration/receipts";N=F/".cache/linux-gate"/LABEL/"run-0001"
sha=lambda b:hashlib.sha256(b).hexdigest()
outer=json.loads((Q/"COSTONLY_OFF_NATIVE_OUTER_RESULT.json").read_text(encoding="utf-8"));receipt_path=A/(LABEL+".json");receipt_raw=receipt_path.read_bytes();receipt=json.loads(receipt_raw);summary=json.loads((N/"summary.json").read_bytes());native=json.loads((N/"router-result.json").read_bytes());frozen=json.loads((Q/"FROZEN.json").read_bytes())
assert outer["head"]==HEAD and receipt["before"]["head"]==HEAD and receipt["exit"]==outer["exit"]
archive={}
for origin,dest in [(N/"router-pytest-A.log",".raw.log"),(N/"router-result.json",".native-result.json"),(N/"summary.json",".summary.json"),(N/"failures.json",".failures.json"),(N/"observed-results.json",".observed-results.json"),(Q/"COSTONLY_OFF_NATIVE_OUTER.stdout.log",".outer.stdout.log"),(Q/"COSTONLY_OFF_NATIVE_OUTER.stderr.log",".outer.stderr.log")]:
 b=origin.read_bytes();target=A/(LABEL+dest);assert not target.exists();target.write_bytes(b);assert target.read_bytes()==b;archive[origin.name]={"path":str(target),"bytes":len(b),"sha256":sha(b)}
assert receipt_path.read_bytes()==receipt_raw
report=summary["steps"]["pytest-A"]["report"];outcomes=report["outcomes"];before=receipt["before"];after=receipt["after"]
identity=receipt["identity"]=="PROVEN_CLEAN_AND_UNCHANGED" and {k:v for k,v in before.items() if k!="utc"}=={k:v for k,v in after.items() if k!="utc"} and not before["status_porcelain"] and outer["source_clean_after"] and outer["inputs_held_after"]
raw=(N/"router-pytest-A.log").read_text(encoding="utf-8");parsed=[];decoder=json.JSONDecoder();marker="original_http_trace=";offset=0
while True:
 pos=raw.find(marker,offset)
 if pos<0:break
 offset=pos+len(marker)
 try:v,end=decoder.raw_decode(raw[offset:])
 except json.JSONDecodeError:continue
 if isinstance(v,dict) and v not in parsed:parsed.append(v)
trace=[]
for t in parsed:
 trace.append({k:v for k,v in t.items() if k in {"observe_cost","cost_observation","cost_count_total_max_ns","cost_open","cost_overlap","monitoring_masks","overflow","count","phase"}})
fields={"parsed_unique_trace_count":len(parsed),"trace_snapshots":trace,"limit":"Printed failure-prefix snapshots may precede final context retirement. Missing data remains UNKNOWN; do not infer zero cost or native cleanup solely from absent fields."}
(Q/"ACTUAL_OFF_FIELDS.json").write_text(json.dumps(fields,indent=2)+"\n",encoding="utf-8")
oldpack_path=Q.parent.parent/"type-cofactor-v1/ACTUAL18_PACK_PROOF.json";old=json.loads(oldpack_path.read_text(encoding="utf-8"));gate=F/"scripts/linux_gate.py";assert sha(gate.read_bytes())==old["gate_source_sha256"]
old_tree=subprocess.check_output(["git","ls-tree","-r","--name-only",old["head"]],cwd=R).decode("utf-8").splitlines();now_tree=list(frozen["all_tracked_git_blobs"]);assert sorted(old_tree)==sorted(now_tree)
pack={"format":"recon.costoff.pack_proof.v1","head":HEAD,"tracked_count":len(now_tree),"same_exact_pathset_and_gate_policy_as_qualified_previous":True,"previous_proof_path":str(oldpack_path),"previous_proof_sha256":sha(oldpack_path.read_bytes()),"refused_name_only":old["refused_name_only"],"native_pack":summary["pack"],"native_snapshot":summary["steps"]["snapshot"],"native_tree_A":summary["steps"]["tree-A"],"gate_source_sha256":sha(gate.read_bytes()),"method":"Reuse unchanged original snapshot_refusal AST/constants + exact same git NAME set; no refused-file contents opened, no pack/native replay."}
pack_ok=summary["pack"]["files"]==2563 and summary["pack"]["skipped"]==0 and summary["pack"]["refused"]=={"secret name":1} and summary["steps"]["snapshot"]["files"]==2563 and summary["steps"]["tree-A"]["files"]==2563
pack["actual_pack_matches_expected_governed_exclusion"]=pack_ok;(Q/"ACTUAL_PACK_PROOF.json").write_text(json.dumps(pack,indent=2)+"\n",encoding="utf-8")
result={"format":"recon.costoff.actual_native.v1","time_utc":datetime.datetime.now(datetime.UTC).isoformat(),"label":LABEL,"head":HEAD,"tree":frozen["tree"],"outcomes":outcomes,"selected_cases":1,"native_phase_seconds":summary["steps"]["pytest-A"]["seconds"],"pytest_exit":report["exit_status"],"outer_exit":outer["exit"],"source_identity":receipt["identity"],"source_identity_qualified":identity,"source_before":before,"source_after":after,"wrapper_scope":receipt["scope"],"complete":summary["complete"],"namespace_removed":summary["router"]["removed"],"actual_target":summary["router"]["host"],"embedded_native_head":summary["head"],"receipt":{"path":str(receipt_path),"sha256":sha(receipt_raw)},"archive":archive,"pack_proof_sha256":sha((Q/"ACTUAL_PACK_PROOF.json").read_bytes()),"pack_qualified":pack_ok,"actual_OFF_fields_sha256":sha((Q/"ACTUAL_OFF_FIELDS.json").read_bytes()),"failures":[{"id":x["id"],"kind":x["kind"],"fingerprint":x.get("fingerprint")} for x in report.get("failures",[])],"interpretation":"Actual original failed positive only. Read complete raw/masks/frontier next; no performance/Clock/TCP/Source/fullphase acceptance inferred from diagnostic.","preserved":"befdc18 strictRED4coldP14setupF+12teardownEvents; e6sourceOPEN1/PG0; no14/4cold/3/19/firstPRIMARY replay","first_PRIMARY1":"NOT_DISPATCHED"}
for p in [A/(LABEL+".RESULT.json"),Q/"ACTUAL_NATIVE_RESULT.json"]:
 assert not p.exists();p.write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
print("ACTUAL_COSTOFF_RESULT",json.dumps({k:result[k] for k in ["label","outcomes","native_phase_seconds","outer_exit","source_identity","source_identity_qualified","complete","namespace_removed","pack_qualified"]}),flush=True);print("RESULT_SHA",sha((Q/"ACTUAL_NATIVE_RESULT.json").read_bytes()));print("RAW_SHA",archive["router-pytest-A.log"]["sha256"]);print("TRACE_FIELDS",json.dumps(fields)[:6500]);assert identity and pack_ok and summary["complete"] and summary["router"]["removed"]
