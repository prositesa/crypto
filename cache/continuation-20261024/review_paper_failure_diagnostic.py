from pathlib import Path
import ast,hashlib,json
root=Path(r"C:/Users/NSDAA/CRYPTO");base=root/".cache/continuation-20261024/linux-runtime-reconciliation/l6-paper-failure-diagnostic-candidate"
ready=base/"proof/source-ready.json"
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(ready)=="a66d3ffad277b94db435e6e9bf287a56e87d60191e039de5d548783d9e793ed5"
d=json.loads(ready.read_text());row,=d["files"];a=ast.parse(Path(row["preimage_source"]).read_text());b=ast.parse(Path(row["cache_source"]).read_text())
assert sha(Path(row["cache_source"]))==row["sha256"]=="a050bd1dff5ff4fbc67f24268ce6fceb43e171630a61b8927832aecc815f2f91"
extra=[n for n in ast.walk(b) if isinstance(n,ast.Assert) and isinstance(n.msg,ast.Dict) and any(isinstance(k,ast.Constant) and k.value=="diagnostic_scope" for k in n.msg.keys)]
node,=extra;message=node.msg
assert {k.value for k in message.keys}=={"diagnostic_scope","book","decision","reason_codes","binding_constraint","gate_notes","gate_codes","gates_open","fixture_now_utc_ns","intent_created_utc_ns","verdict_valid_until_utc_ns"}
assert all(isinstance(c.func,ast.Name) and c.func.id=="tuple" for c in ast.walk(message) if isinstance(c,ast.Call))
node.msg=None
assert ast.dump(a,include_attributes=False)==ast.dump(b,include_attributes=False)
record={"status":"BOUNDED_FAILURE_ONLY_DIAGNOSTIC1_PEER_CLOSED_NATIVE_PENDING","ready_sha256":sha(ready),"file_sha256":row["sha256"],"all_module_AST_after_assertmsg_removal_exact":True,"old_predicates_and_success_path_exact":True,"message_only_original_verdict_gates_and_fixture_scalars":True,"no_new_clock_provider_snapshot_or_packet_calls":True,"issues":[],"qualifications":"No native/productfix; old CALC_FAILURE cause remainsUNKNOWN. One originalSIMULATIONlegA check afterapply; PASS is nonreproduction only, not causalfix. No secret/fullpacket/config/locals dump."}
p=base/"proof/root-independent-review.json";assert not p.exists();p.write_text(json.dumps(record,indent=2)+"\n",encoding="utf-8")
print(json.dumps({"sha256":sha(p),"path":str(p),"status":record["status"]}))