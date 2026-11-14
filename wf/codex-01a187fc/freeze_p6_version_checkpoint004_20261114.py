"""Finite VERSION29 source freeze; stdlib AST/bytes/Git read-only, no product imports."""
from pathlib import Path
import ast, datetime, difflib, hashlib, json, subprocess, tomllib
R=Path("C:/Users/NSDAA/CRYPTO")
W=R/".claude/worktrees/p6-version-durable-status"
V=R/".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/version-runtime-next-v1"
E=V/"author-v1"
O=E/"checkpoint-004-source28-frozen"
O.mkdir(parents=True,exist_ok=False)
def digest(data):return hashlib.sha256(data).hexdigest()
def raw(p):return p.read_bytes()
def put(name,value):
    p=O/name;p.parent.mkdir(parents=True,exist_ok=True)
    data=(json.dumps(value,ensure_ascii=False,indent=2)+"\n").encode("utf-8")
    with p.open("xb") as f:f.write(data)
    return digest(data)
def git(*args):
    p=subprocess.run(["git",*args],cwd=W,capture_output=True,check=True);return p.stdout
claim=json.loads(raw(V/"productive-durable27-claim-v1/CLAIM.json"))
ext=json.loads(raw(V/"scope-extension29-v1/CLAIM.json"))
rows=claim["paths27"]+ext["new_paths"];assert len(rows)==29
names=[r["path"] for r in rows];assert len(set(names))==29
sources={n:digest(raw(W/n)) for n in names}
static=E/"static-006-all28/RESULT.json";st=json.loads(raw(static))
assert st["status"]=="STATIC_PASS" and st["before"]==st["after"]
assert st["after"]=={n:sources[n] for n in names if n.endswith(".py")}
plans={}
for name,row in claim["effective_plan"].items():
    expected=row["expected_sha256"];assert digest(raw(R/name))==expected
    if not name.startswith(".cache/"):assert digest(raw(W/name))==expected
    plans[name]=expected

def functions(data):
    out={}
    def walk(items,prefix=""):
        for node in items:
            if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):
                out[prefix+node.name]=ast.dump(node,include_attributes=False)
            elif isinstance(node,ast.ClassDef):walk(node.body,prefix+node.name+".")
    walk(ast.parse(data.decode("utf-8")).body);return out
proof=[]
for row in rows:
    name=row["path"];after=raw(W/name);p=O/"SOURCE"/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(after)
    before_path=E/"before/SOURCE"/name
    old=raw(before_path) if before_path.is_file() else None
    expected=row.get("sha256_before",row.get("before_sha256"))
    if expected is not None:assert old is not None and digest(old)==expected
    pr={"path":name,"before":None if old is None else digest(old),"after":digest(after),"bytes":len(after),"changed":old!=after}
    if name.endswith(".py"):
        ast.parse(after.decode("utf-8"));compile(after.decode("utf-8"),name,"exec")
    if old is not None:
        a,b=old.splitlines(keepends=True),after.splitlines(keepends=True)
        codes=difflib.SequenceMatcher(a=a,b=b,autojunk=False).get_opcodes();inverse=b[:];hunks=[]
        for tag,i,j,k,l in reversed(codes):
            if tag!="equal":inverse[k:l]=a[i:j]
        assert b"".join(inverse)==old
        for tag,i,j,k,l in codes:
            if tag!="equal":hunks.append({"tag":tag,"old_lines":[i,j],"new_lines":[k,l],"old_utf8":b"".join(a[i:j]).decode("utf-8"),"new_utf8":b"".join(b[k:l]).decode("utf-8")})
        put("INVERSE/"+name+".json",{"before":digest(old),"after":digest(after),"hunks":hunks,"inverse_exact":True})
        pr["whole_byte_inverse"]=True
        if name.endswith(".py"):
            af,bf=functions(old),functions(after)
            changed=[n for n,value in af.items() if bf.get(n)!=value]
            assert not [n for n in af if n not in bf]
            pr.update(old_functions=len(af),unchanged_old_functions=len(af)-len(changed),only_changed_old_function_AST=changed)
    proof.append(pr)
assert sum(p["changed"] for p in proof)==28
query="src/trader/sys/service/brain_status_query.py";assert sources[query]==digest(raw(E/"before/SOURCE"/query))
# Old completed wire/Root fields, producer constructor, original Core test bodies are fixed.
producer="src/trader/sys/service/brain_status_current.py"
assert functions(raw(E/"before/SOURCE"/producer))["CoreStatusCurrentProducer.__init__"]==functions(raw(W/producer))["CoreStatusCurrentProducer.__init__"]
coretest="tests/unit/service/test_brain_current_status.py"
old_functions,new_functions=functions(raw(E/"before/SOURCE"/coretest)),functions(raw(W/coretest))
old_test_names=[n for n in old_functions if n.split(".")[-1].startswith("test_")]
assert all(old_functions[n]==new_functions[n] for n in old_test_names)
# Entire child native6 and five held record companion sources remain exact.
children={}
for relative,key in [("native-purpose-v1/checkpoint-001-final/CHECKPOINT.json","sources6"),("record-controls-v1/checkpoint-001-final/CHECKPOINT.json","sources6")]:
    cp=E/relative;data=json.loads(raw(cp));held={n:h for n,h in data[key].items() if n!="tests/unit/domain/test_brain_records_installation.py"}
    assert all(sources[n]==h for n,h in held.items());children[relative]={"sha256":digest(raw(cp)),"held":held}
# Same original package/config/grants/locks and consumer methods; this is source qualification only.
inputs={}
for name in ["pyproject.toml","setup.cfg","tests/conftest.py","tests/architecture/test_tripwires.py","tests/architecture/rules/scope.py","tests/architecture/rules/scope_brain.py","tests/architecture/rules/scope_portal.py",*[p.as_posix() for p in Path("deps/locks").glob("*.lock")]]:
    if not (W/name).is_file():continue
    data=raw(W/name);base=git("show",claim["base"]+":"+name);assert data==base
    inputs[name]=digest(data)
# Explicit locks inventory regardless process cwd.
for p in (W/"deps/locks").glob("*.lock"):
    name=p.relative_to(W).as_posix();assert raw(p)==git("show",claim["base"]+":"+name);inputs[name]=digest(raw(p))
manifest="src/trader_safebox/data/MANIFEST.toml"
old=tomllib.loads(raw(E/"before/SOURCE"/manifest).decode("utf-8"));new=tomllib.loads(raw(W/manifest).decode("utf-8"))
oldrows,newrows=old["file"],new["file"];assert len(oldrows)==321 and len(newrows)==322
changed_hashes={"src/trader_safebox/attestd/accounts.py","src/trader_safebox/attestd/status_protocol.py"}
for left,right in zip(oldrows,newrows[:321],strict=True):
    expected=left.copy()
    if left["path"] in changed_hashes:expected["sha256"]=sources[left["path"]]
    assert right==expected
extra="tests/safebox/attestd/test_current_status_version.py"
assert newrows[-1]=={"path":extra,"kind":"FILE","sha256":sources[extra]}
assert {k:v for k,v in old.items() if k!="file"}=={k:v for k,v in new.items() if k!="file"}

def census(data,name):
    tree=ast.parse(data.decode("utf-8"));constants={n.targets[0].id:n.value for n in tree.body if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name)}
    result=[]
    for node in tree.body:
        if not isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) or not node.name.startswith("test_"):continue
        count=1;parameters=[]
        for dec in node.decorator_list:
            if not isinstance(dec,ast.Call) or not isinstance(dec.func,ast.Attribute) or dec.func.attr!="parametrize":continue
            keys=ast.literal_eval(dec.args[0]);keys=keys.split(",") if isinstance(keys,str) else keys
            assert "request" not in [k.strip() for k in keys]
            values=dec.args[1]
            if isinstance(values,ast.Name):values=constants[values.id]
            assert isinstance(values,(ast.Tuple,ast.List)),(name,node.name,ast.dump(values))
            count*=len(values.elts);parameters.append({"names":list(keys),"values_literal_length":len(values.elts)})
        result.append({"selector":name+"::"+node.name,"cases":count,"parameters":parameters})
    return result
new_tests=[r["path"] for r in rows if r["path"].startswith("tests/") and not (E/"before/SOURCE"/r["path"]).exists()]
selectors={n:census(raw(W/n),n) for n in new_tests};assert len(new_tests)==6
old_core_census=census(raw(E/"before/SOURCE"/coretest),coretest);new_core_census=census(raw(W/coretest),coretest);assert old_core_census==new_core_census
selector_sha=put("SELECTORS.json",{"new_files":selectors,"new_functions":sum(map(len,selectors.values())),"new_literal_cases":sum(r["cases"] for rows in selectors.values() for r in rows),"old_core_functions":len(old_core_census),"old_core_cases":sum(r["cases"] for r in old_core_census),"all_UNRUN":True,"reserved_request_absent":True})
proof_sha=put("SOURCE_PROOF.json",{"scope29":proof,"old_Core_test_bodies_AST_exact":len(old_test_names),"old_core_fixture_only_delta":"startup_data full catalog + same original native history setup; selectedP default payload unchanged; new native_history helper is DATA only","producer_constructor_AST_exact":True,"query_bytefixed":True,"children":children,"manifest322_two_existing_hashes_plus_one_append_deep_TOML_exact":True,"other_manifest_tables_locks_PIN_INVARIANT_exact":True,"old_package_grant_config_inputs":inputs,"effective_plan":plans})
source_after={n:digest(raw(W/n)) for n in names};assert source_after==sources
for name,h in plans.items():assert digest(raw(R/name))==h
tracked=set(git("ls-files","-z").decode("utf-8").split("\0"));tracked.discard("")
all_count=len(tracked|set(names));assert all_count==2546
receipt={"utc":datetime.datetime.now(datetime.UTC).isoformat(),"status":"FROZEN_SOURCE28_STATIC28_PASS_RUNTIME_UNRUN_REVIEW_OPEN","scope_paths29":names,"sources29":sources,"changed28":[p["path"] for p in proof if p["changed"]],"snapshot":"SOURCE/<relativepath>","prior_head":git("rev-parse","HEAD").decode().strip(),"prior_tree":git("rev-parse","HEAD^{tree}").decode().strip(),"tracked_count_at_prior_head":len(tracked),"prospective_count_after_seven_newfiles":all_count,"compile_AST28":True,"static":{"path":str(static),"sha256":digest(raw(static)),"commands":st["checks"]},"source_proof_sha256":proof_sha,"selectors_sha256":selector_sha,"new_test_functions":sum(map(len,selectors.values())),"new_literal_cases":sum(r["cases"] for rows in selectors.values() for r in rows),"old_Core_functions_cases":[len(old_core_census),sum(r["cases"] for r in old_core_census)],"author_source_disposition_not_independent":{"early_CP002_OPEN3":"older orphan blocks full chain; latest retired prefix refuses; strict historical native source relations now fixed locally with new causal controls, all UNRUN; Root independent current delta OPEN","semantic_source_closure":"declaring helper+code/global bindings, historical parser/model operations, native original constructor/reader operations pinned before consumption; helper binding/same-function code controls14 and equal-but-distinct Clock identity control UNRUN","journal_barrier":"real Journal.append/fsync precedes unchanged Runtime.admit/outbox/firstsend; HUMAN-after-fsync and physical write/fsync fault controls UNRUN"},"limits":{"Root16_CheckV2_identity20_UID_argv_policy_grants_unchanged":True,"reader8_pairs27_source_only":True,"installed_reader_installer_rollback_release":"STOP_UNQUALIFIED","Runtime_tests_native_gates":"ALL_UNRUN","real_signin_capture_canary_probe":"BLOCKED_P7_P8","Draft196":"OPEN_DRAFT_NO_AUTOMERGE","source_C0":"NOT_SELF_CLAIMED"}}
sha=put("CHECKPOINT.json",receipt);print(str(O/"CHECKPOINT.json"),sha);print("new",receipt["new_test_functions"],receipt["new_literal_cases"],"oldcore",receipt["old_Core_functions_cases"])
