from pathlib import Path
import ast,hashlib,json
root=Path(r"C:/Users/NSDAA/CRYPTO");tree=Path(r"C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO")
base=root/".cache/continuation-20261024/linux-runtime-reconciliation/l6-recovery-cli-candidate/v1"
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
ready=base/"source-ready.json";assert sha(ready)=="8c3e0f5ff388f00d535105d8f50078685532abf99b7aa051be8125a871d991f5"
d=json.loads(ready.read_text())
for row in d["files"]:
    assert sha(Path(row["before"]["path"]))==row["before"]["sha256"]==sha(tree/row["relative_path"])
    assert sha(Path(row["candidate"]["path"]))==row["candidate"]["sha256"]
api=Path(d["authority"]["native_API"]["path"]);assert sha(api)=="2f0ccf68809208815ccd4bf0eb13429353591f0c2b98fbf90b54157e9dd73b82"
def definitions(text):return {n.name:n for n in ast.parse(text).body if isinstance(n,ast.FunctionDef)}
producer=d["files"][0];old=definitions(Path(producer["before"]["path"]).read_text());new=definitions(Path(producer["candidate"]["path"]).read_text())
for name in old.keys()-{"_init","_restore","vault_commands"}:assert ast.dump(old[name],include_attributes=False)==ast.dump(new[name],include_attributes=False),name
assert old.keys()==new.keys()
init=new["_init"];restore=new["_restore"]
def calls(fn,name):return [n for n in ast.walk(fn) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr==name]
assert len(calls(init,"require_interactive"))==len(calls(init,"read_visible"))==1
assert len(calls(restore,"require_interactive"))==len(calls(restore,"read_visible"))==1
assert calls(restore,"read_visible")[0].lineno<calls(restore,"restore")[0].lineno
assert calls(init,"read_visible")[0].lineno<next(x.lineno for x in ast.walk(init) if isinstance(x,ast.Call) and isinstance(x.func,ast.Name) and x.func.id=="initialize")
tests=d["files"][1];oa=ast.parse(Path(tests["before"]["path"]).read_text());nb=ast.parse(Path(tests["candidate"]["path"]).read_text())
oldf={x.name:x for x in oa.body if isinstance(x,ast.FunctionDef)};newf={x.name:x for x in nb.body if isinstance(x,ast.FunctionDef)}
old_asserts=[ast.dump(x,include_attributes=False) for f in oldf.values() for x in ast.walk(f) if isinstance(x,ast.Assert)]
assert len(old_asserts)==70
class Normalize(ast.NodeTransformer):
    def visit_Constant(self,n):
        if n.value=="--replace-unknown":n.value="--replace"
        return n
for name,f in oldf.items():
    g=newf[name]
    g=Normalize().visit(g)
    if name in {"test_backup_is_exact_ciphertext_and_restore_uses_managed_generation","test_unsupported_unsafe_current_restore_is_a_real_refusal_not_a_success"}:
        g.body=[x for x in g.body if not (isinstance(x,ast.Assign) and any(isinstance(t,ast.Attribute) and t.attr=="context" for t in x.targets))]
    assert ast.dump(f,include_attributes=False)==ast.dump(g,include_attributes=False),name
record={"status":"BOUNDED_CLI2_SOURCE_PEER_CLOSED_NATIVE_OWNER_PEER_AND_ACTUAL_CHECKS_REQUIRED","ready_sha256":sha(ready),"reviewer":"ROOT independent of MVauthor","files":{r["relative_path"]:r["candidate"]["sha256"] for r in d["files"]},"native_API_sha256":sha(api),"checks":{"8unchangedproducerfunctions_AST_exact":True,"old17testfunctions_AST_exact_after_declared_confirm_context_and_unsupportedliteral_reversal":True,"all70oldassertions_preserved":True,"requireinteractive_exactRESTORE_REPLACE_before_native_calls":True,"no_filesystem_crypto_or_secret_echo_added_toCLI":True,"validCurrent_wrongkey_archive_and_closed_missing_nextonly_native_controls":"inspected","postpublication_error_controls_one_call_no_retry_no_success":"inspected"},"issues":[],"qualifications":"No actual native/mypy acceptance from static or planned27cases; require KR4 nativeowner peer closure and coherent source application plus actual focusedCLI/IO/type/gates. Existing1278ARM924 is prerecovery and cannot prove new owner. No test/import/production execution here."}
p=base/"root-independent-review.json";assert not p.exists();p.write_text(json.dumps(record,indent=2)+"\n",encoding="utf-8")
print(json.dumps({"path":str(p),"sha256":sha(p),**record}),flush=True)