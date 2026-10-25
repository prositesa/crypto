from pathlib import Path
import hashlib,json,ast,tomllib
root=Path(r"C:/Users/NSDAA/CRYPTO");tree=Path(r"C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO")
cand=root/".cache/continuation-20261024/windows-runtime-audit/linux-vault-recovery/l7-legacy-retirement-candidate"
ready=cand/"proof/source-ready.json"
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(ready)=="5aae815a98d71b2b0ba9a28009480610722acdd06448e298e47e7aca47a631f1"
d=json.loads(ready.read_text());assert len(d["files"])==21
for r in d["files"]:
    if r["before_sha256"] is not None:
        assert sha(Path(r["preimage_source"]))==r["before_sha256"]
        assert sha(tree/r["path"])==r["before_sha256"]
    if r["action"]!="DELETE":assert sha(Path(r["cache_source"]))==r["sha256"]
def functions(data):return {n.name:ast.dump(n,include_attributes=False) for n in ast.parse(data).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
before=cand/"before";src=cand/"source"
a=functions((before/"tests/unit/vault/test_vault_contract.py").read_text());b=functions((src/"tests/unit/vault/test_vault_contract.py").read_text())
for n,v in a.items():
    if n.startswith("test_"):assert b[n]==v,n
a=functions((before/"tests/unit/vault/test_private_half.py").read_text());b=functions((src/"tests/unit/vault/test_private_half.py").read_text())
for n in ["file_pair","_file_operation","test_native_file_public_paths_never_decrypt_the_private_entry","test_native_file_private_operations_decrypt_exactly_once_as_a_positive_control","_same_entry_opener"]:
    assert a[n]==b[n],n
orig=tomllib.loads((before/"pyproject.toml").read_text());current=tomllib.loads((src/"pyproject.toml").read_text())
markers=orig["tool"]["pytest"]["ini_options"]["markers"]
orig["tool"]["pytest"]["ini_options"]["markers"]=[x for x in markers if x.split(":",1)[0] not in {"windows_only","windows_credman"}]
assert orig==current
for name in ["__init__.py","memory.py","vault.py"]:
    a=ast.parse((before/"src/trader/admin/vault"/name).read_text());b=ast.parse((src/"src/trader/admin/vault"/name).read_text())
    class Strip(ast.NodeTransformer):
        def visit_Expr(self,node):
            if isinstance(node.value,ast.Constant) and isinstance(node.value.value,str):return None
            return self.generic_visit(node)
    assert ast.dump(Strip().visit(a),include_attributes=False)==ast.dump(Strip().visit(b),include_attributes=False),name
guard=src/"tests/unit/scaffold/test_no_windows.py"
issues=[
{"id":"L7-GUARD-01","path":"tests/unit/scaffold/test_no_windows.py","code":"_module_is_banned","counterexample":"import win32api\n","reason":"Product roots use exact WINDOWS_API_MODULES without win32api/win32process/win32job family; this new guard misses actual Win32 dependencies. Development mode can keep allowed non-credential tooling.","requested":"Ban product Win32 module family (including aliases/direct/dynamic literal import), retain development credential bans and near-prefix/context controls."},
{"id":"L7-GUARD-02","path":"tests/unit/scaffold/test_no_windows.py","code":"_windows_comparison","counterexample":"import sys\nif sys.platform in ('win32', 'cygwin'):\n    start()\n","reason":"Only direct ast.Constant operands are scanned; tuple/list/set membership branches evade the intended product Windows-runtime guard.","requested":"Recognize literal membership containers without treating unrelated fixture data as executable branches; positive Linux-only controls retained."},
{"id":"L7-GUARD-03","path":"tests/unit/scaffold/test_no_windows.py","code":"WINDOWS_APIS / ImportFrom","counterexample":"from ctypes import WinDLL\nWinDLL('kernel32')\n","reason":"WinDLL missing from both API-origin and from-ctypes check; ordinary Win32 API construction is missed.","requested":"Cover direct/aliased ctypes.WinDLL and from-import variants, with existing Linux ctypes/prctl controls preserved."}
]
record={"status":"BOUNDED_SOURCE_PEER_CHANGES_REQUESTED_GUARD1_ONLY","ready_sha256":sha(ready),"guard_sha256":sha(guard),"reviewer":"ROOT independent of handoff author","verified":{"all21preimages_andcandidatepins":True,"all_contract_test_bodies_exact":True,"existing_native_private7plus2_andhelpers_exact":True,"pyproject_only2markers_removed":True,"doc3_executableAST_exact":True,"manual_private_port_and9commandflow":"inspected; native realFileVault/opener/composition/Masker, no fake replacement or lost portable assertion observed","manual_process_boundary_prefix":"exact/dotprefix deny+near-prefix controls coherent"},"issues":issues,"next":"Author only guard1 V2 overlay and new direct counterexamples; other20 frozen. ROOT continues bounded source review, actual candidate/native/type proof and L6 acceptance still required before apply.","actions":{"imports_native_pytest_mypy":0,"tracked_edits":0}}
p=cand/"proof/root-independent-review-v1.json";assert not p.exists();p.write_text(json.dumps(record,indent=2)+"\n",encoding="utf-8")
print(json.dumps({"path":str(p),"sha256":sha(p),"status":record["status"],"issues":issues}),flush=True)