from pathlib import Path
import ast,hashlib,json
root=Path(r"C:/Users/NSDAA/CRYPTO");base=root/".cache/continuation-20261024/windows-runtime-audit/linux-vault-recovery"
v1=base/"l7-legacy-retirement-candidate";v2=base/"l7-legacy-retirement-candidate-v2";v3=base/"l7-legacy-retirement-candidate-v3"
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
r2=v2/"proof/source-ready.json";r3=v3/"proof/source-ready.json"
assert sha(r2)=="eed4ab2bf25a9be4999277ab78dd40ddcca8bc4ee6fc83dfc25cfef4ed5d8e47"
assert sha(r3)=="b1e70903deb41062d3bc72f9fcb6dd9217bdbac55b508b4858a0a2be41c729b5"
d2=json.loads(r2.read_text());d3=json.loads(r3.read_text());row,=d2["files"]
assert sha(Path(row["cache_source"]))==row["sha256"]=="777a9805ef98dfe20f63b7fa77a46d6a86111c281f90bf2fb28769d2503676d2"
a=ast.parse(Path(row["preimage_source"]).read_text());b=ast.parse(Path(row["cache_source"]).read_text())
defs1={n.name:n for n in a.body if isinstance(n,ast.FunctionDef)};defs2={n.name:n for n in b.body if isinstance(n,ast.FunctionDef)}
changed={"_module_is_banned","_windows_comparison","_product_uses"}
for n in defs1.keys()-changed:assert ast.dump(defs1[n],include_attributes=False)==ast.dump(defs2[n],include_attributes=False),n
assert set(defs2)-set(defs1)=={"_has_windows_literal","test_product_win32_family_is_banned_but_noncredential_development_use_is_not","test_product_windows_literal_membership_branch_is_not_a_platform_escape","test_product_windll_construction_direct_and_alias_forms_are_rejected","test_linux_ctypes_near_prefixes_and_nonexecuted_ban_fixtures_remain_permitted","test_development_mode_keeps_credential_bans_despite_win32_tooling_permission"}
# Check exact narrow module family and WinDLL membership rather than accepting receipt words.
text=Path(row["cache_source"]).read_text();assert 'or (product and top.startswith("win32"))' in text
assert '"WinDLL"' in text and "ast.Tuple, ast.List, ast.Set" in text

for item in list(b.body):
    if isinstance(item,ast.FunctionDef):
        if item.name not in defs1:b.body.remove(item)
        elif item.name in changed:b.body[b.body.index(item)]=defs1[item.name]
oldconstant=next(x for x in a.body if isinstance(x,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="WINDOWS_APIS" for t in x.targets))
for item in b.body:
    if isinstance(item,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="WINDOWS_APIS" for t in item.targets):item.value=oldconstant.value
assert ast.dump(a,include_attributes=False)==ast.dump(b,include_attributes=False)
docfiles=[]
for r in d3["files"]:
    p=Path(r["cache_source"]);before=Path(r["preimage_source"])
    assert sha(p)==r["sha256"] and sha(before)==r["before_sha256"]
    assert sha(v1/"source"/r["path"])==r["before_sha256"]
    a=ast.parse(before.read_text());b=ast.parse(p.read_text())
    assert isinstance(a.body[0],ast.Expr) and isinstance(a.body[0].value,ast.Constant)
    assert isinstance(b.body[0],ast.Expr) and isinstance(b.body[0].value,ast.Constant)
    b.body[0]=a.body[0];assert ast.dump(a,include_attributes=False)==ast.dump(b,include_attributes=False)
    docfiles.append(r["path"])
original=json.loads((v1/"proof/source-ready.json").read_text())
assert sha(v1/"proof/source-ready.json")=="5aae815a98d71b2b0ba9a28009480610722acdd06448e298e47e7aca47a631f1"
for r in original["files"]:
    if r["action"]!="DELETE":assert sha(Path(r["cache_source"]))==r["sha256"]
record={"status":"BOUNDED_L7_SOURCE21_PLUS_V2GUARD_V3DOC_PEER_CLOSED_ACTUAL_CHECKS_PENDING","reviewer":"ROOT independent of handoff author","V1ready":"5aae815a98d71b2b0ba9a28009480610722acdd06448e298e47e7aca47a631f1","V1review":"c5a0cb34c8ee7fa2e34937e709bb54ad477f5f994692afab8350bb49ce6c0a24","V2ready":sha(r2),"V3ready":sha(r3),"V2file":"777a9805ef98dfe20f63b7fa77a46d6a86111c281f90bf2fb28769d2503676d2","V2issues":["L7-GUARD-01 fixed productwin32family/developmentcredential distinction","L7-GUARD-02 fixed literal tuple/list/set membership","L7-GUARD-03 fixed ctypes.WinDLL direct/from/aliases"],"verification":{"V2wholeAST_exact_after_only3helper1constant_and_newcontrols_reversal":True,"allV1controls_unchanged":True,"Linuxctypes_anddevelopment_ban_data_positivecontrols":"inspected","V3only2moduledocstrings_ASTexact":docfiles,"V1allfrozenfilepins":True,"portable_oracle_preservation":"V1review contract/private7plus2/generic keypairs/doc3/pyproject2markers exact plus manualnative port andwhole9commandflow inspected"},"issues":[],"limits":"DirectAST guard for stated forms, not arbitrary dynamic capability proof. No actual native/type/import tests performed. L6 recovery must be accepted before product apply; later legitimateL7strictgate/baseline-retirement/ARM/mutants required. Source21 accepted only withV2andV3 overlays, not rawV1.","actions":{"imports_native_mypy_pytest":0,"tracked_edits":0}}
p=v3/"proof/root-independent-overlay-review.json";assert not p.exists();p.write_text(json.dumps(record,indent=2)+"\n",encoding="utf-8")
print(json.dumps({"path":str(p),"sha256":sha(p),"status":record["status"],"issues":record["issues"]}),flush=True)