from pathlib import Path
import ast,copy,hashlib,json,os,subprocess
from datetime import datetime,UTC
W=Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-portal-arabic-assets")
R=Path("C:/Users/NSDAA/CRYPTO")
E=Path(__file__).parent;H=E.parent;F=E/"f2"
F.mkdir(exist_ok=False)
sha=lambda raw:hashlib.sha256(raw).hexdigest()
dump=lambda value:ast.dump(value,include_attributes=False)
paths=["src/trader_dash/app.py","src/trader_dash/security.py","tests/unit/dash/test_http_static.py","tests/architecture/test_tripwires.py"]
claim_path=H/"arabic-http-held-lifetime-source4-repair-claim-v1/CLAIM.json"
claim=json.loads(claim_path.read_text(encoding="utf-8"));assert sha(claim_path.read_bytes())=="9dd006ed1e7a48600f3b8773561774641898b11b3b7a0abfbb6bb88dad6442f9"
static=json.loads((E/"static-005/RESULT.json").read_text(encoding="utf-8"));assert all(row["exit"]==0 for row in static["results"])
pins={rel:sha((W/rel).read_bytes()) for rel in paths};assert pins==static["paths"]
assert json.loads((E/"ast2/RESULT.json").read_text(encoding="utf-8"))["source4"]==pins
raws={rel:(W/rel).read_bytes() for rel in paths};oldraws={rel:(E/"original"/rel).read_bytes() for rel in paths}
for rel in paths:
    assert sha(oldraws[rel])==claim["source4_before"][rel]
    target=F/rel;target.parent.mkdir(exist_ok=True,parents=True);target.write_bytes(raws[rel])
    compile(ast.parse(raws[rel].decode("utf-8"),filename=rel),rel,"exec")
changed_allowed={
 paths[0]:set(),
 paths[1]:{"PortalSecurity.__init__","PortalSecurity._static_error_current","PortalSecurity.static"},
 paths[2]:{"test_existing_typed_hold_never_dispatches_a_changed_held_error_constructor","test_existing_typed_hold_never_dispatches_a_changed_held_error_constructor.run","test_native_held_constructor_is_qualified_before_any_new_security_owner_fields","test_native_held_constructor_is_qualified_before_any_new_security_owner_fields.run","test_changed_held_constructor_cannot_block_original_runtime_resource_retirement","test_changed_held_constructor_cannot_block_original_runtime_resource_retirement.run"},
 paths[3]:{"_assert_portal_static_security","_assert_static_native_held_error"},
}
added_allowed={paths[0]:set(),paths[1]:{"ASSIGN:_HTTP_STATIC_GENERATOR"},paths[2]:{"CLASS:HeldErrors","CLASS:RequestLifetimeMarker","CLASS:ScalarRefusals","CLASS:LifetimeWave","original_held_errors","scalar_original_refusals","lifetime_request","lifetime_wave","test_repeated_concurrent_preentry_holds_retire_actual_request_markers_and_tracebacks","test_actual_asgi_importer_rejects_static_guard_and_body_drift_before_foreign_dispatch"},paths[3]:{"_assert_static_import_capture_order","test_static_import_capsules_capture_defined_inputs_before_actual_asgi_guard_use","test_static_capture_cycle_refuses_same_raw_order_and_importer_mutants"}}
def definitions(tree):
    rows={}
    def walk(node,prefix=""):
        for child in ast.iter_child_nodes(node):
            if isinstance(child,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)):
                name=prefix+child.name
                if not isinstance(child,ast.ClassDef):rows[name]=child
                walk(child,name+".")
            else:walk(child,prefix)
    walk(tree);return rows
def raw_def(raw,node):
    start=min([node.lineno,*[value.lineno for value in node.decorator_list]])-1
    return b"".join(raw.splitlines(keepends=True)[start:node.end_lineno])
def key(node):
    if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):return node.name
    if isinstance(node,ast.ClassDef):return "CLASS:"+node.name
    if isinstance(node,ast.AnnAssign) and isinstance(node.target,ast.Name):return "ASSIGN:"+node.target.id
    return None
modules={}
for rel in paths:
    oldtree=ast.parse(oldraws[rel].decode("utf-8"));tree=ast.parse(raws[rel].decode("utf-8"))
    before=definitions(oldtree);after=definitions(tree);changed=[];held={}
    for name,node in before.items():
        assert name in after,(rel,name)
        if dump(node)!=dump(after[name]):changed.append(name)
        else:
            assert raw_def(oldraws[rel],node)==raw_def(raws[rel],after[name]),(rel,name,"raw")
            held[name]=sha(raw_def(raws[rel],after[name]))
    assert set(changed)==changed_allowed[rel],(rel,changed)
    inverse=copy.deepcopy(tree)
    class Restore(ast.NodeTransformer):
        def __init__(self):self.prefix=""
        def visit_ClassDef(self,node):
            prior=self.prefix;self.prefix+=node.name+".";self.generic_visit(node);self.prefix=prior;return node
        def visit_FunctionDef(self,node):
            full=self.prefix+node.name
            if full in changed_allowed[rel]:return copy.deepcopy(before[full])
            prior=self.prefix;self.prefix+=node.name+".";self.generic_visit(node);self.prefix=prior;return node
        visit_AsyncFunctionDef=visit_FunctionDef
    inverse=Restore().visit(inverse)
    original_keys={key(node) for node in oldtree.body if key(node)}
    additions={key(node) for node in inverse.body if key(node) and key(node) not in original_keys}
    assert additions==added_allowed[rel],(rel,additions)
    inverse.body=[node for node in inverse.body if key(node) not in additions]
    if rel==paths[1]:
        original_path=next(node for node in oldtree.body if key(node)=="ASSIGN:_HTTP_STATIC_PATH")
        inverse.body=[copy.deepcopy(original_path) if key(node)=="ASSIGN:_HTTP_STATIC_PATH" else node for node in inverse.body]
        capsule=next(node for node in inverse.body if key(node)=="ASSIGN:_HTTP_STATIC_ERROR_CURRENT")
        inverse.body.remove(capsule)
        inverse.body.insert(next(i for i,node in enumerate(oldtree.body) if key(node)=="ASSIGN:_HTTP_STATIC_ERROR_CURRENT"),capsule)
    if rel==paths[2]:
        allowed_imports={dump(ast.parse(text).body[0]) for text in ["import gc","import weakref","from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS"]}
        inverse.body=[node for node in inverse.body if dump(node) not in allowed_imports]
        oldif=next(node for node in oldtree.body if isinstance(node,ast.If) and ast.unparse(node.test)=="TYPE_CHECKING")
        newif=next(node for node in inverse.body if isinstance(node,ast.If) and ast.unparse(node.test)=="TYPE_CHECKING")
        assert len(newif.body)==len(oldif.body)+1
        expected=[*map(dump,oldif.body[:2]),dump(ast.parse("from typing import Literal").body[0]),*map(dump,oldif.body[2:])]
        assert list(map(dump,newif.body))==expected
        inverse.body[inverse.body.index(newif)]=copy.deepcopy(oldif)
    assert dump(inverse)==dump(oldtree),(rel,"wholeASTinverse")
    modules[rel]={"changed_old":changed,"held_byte_AST":held,"added_declarations":sorted(additions),"whole_module_AST_inverse_exact":True,"old_sha256":sha(oldraws[rel]),"new_sha256":pins[rel]}
assert raws[paths[0]]==oldraws[paths[0]]
prior=H/"arabic-http-serving-open2-repair-author-v1/freeze2"
prior_proof=json.loads((prior/"SOURCE_PROOF.json").read_text(encoding="utf-8"))
old53=prior_proof["old53"];old22=prior_proof["new22"]
for name,rows in [("OLD53",old53),("NEW22",old22)]:
    assert json.loads((prior/(name+"_SELECTORS.json")).read_text(encoding="utf-8"))==[row["selector"] for row in rows]
# Exact selector manifests were saved as arrays by the preceding source freeze.
assert isinstance(old53,list) and isinstance(old22,list)
new_names={"test_repeated_concurrent_preentry_holds_retire_actual_request_markers_and_tracebacks","test_actual_asgi_importer_rejects_static_guard_and_body_drift_before_foreign_dispatch","test_static_import_capsules_capture_defined_inputs_before_actual_asgi_guard_use","test_static_capture_cycle_refuses_same_raw_order_and_importer_mutants"}
reserved=[]
def census(rel,names):
    rows=[];tree=ast.parse(raws[rel].decode("utf-8"))
    for node in tree.body:
        if not isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) or node.name not in names:continue
        cases=1;parameters=[]
        for decorator in node.decorator_list:
            if not isinstance(decorator,ast.Call) or not ast.unparse(decorator.func).endswith("parametrize"):continue
            literal=ast.literal_eval(decorator.args[0]);names_literal=[value.strip() for value in literal.split(",")] if isinstance(literal,str) else list(literal)
            assert all(isinstance(name,str) for name in names_literal)
            if "request" in names_literal:reserved.append(rel+"::"+node.name)
            values=decorator.args[1];assert isinstance(values,(ast.List,ast.Tuple))
            count=len(values.elts);cases*=count;parameters.append({"names":names_literal,"literal_rows":count})
        rows.append({"selector":rel+"::"+node.name,"cases":cases,"parameters":parameters})
    return rows
oldselectors={row["selector"] for row in [*old53,*old22]}
allnames={rel:{value.split("::")[-1] for value in oldselectors if value.startswith(rel+"::")} |new_names for rel in paths[2:]}
allrows=[row for rel in paths[2:] for row in census(rel,allnames[rel])]
assert not reserved
allmap={row["selector"]:row for row in allrows}
for row in [*old53,*old22]:assert allmap[row["selector"]]==row
new10=[row for row in allrows if row["selector"] not in oldselectors]
assert len(old53)==12 and sum(row["cases"] for row in old53)==53
assert len(old22)==7 and sum(row["cases"] for row in old22)==22
assert len(new10)==4 and sum(row["cases"] for row in new10)==10
assert len(allrows)==23 and sum(row["cases"] for row in allrows)==85
for name,rows in [("OLD53",old53),("OLD22",old22),("NEW10",new10),("ALL85",allrows)]:
    (F/(name+"_SELECTORS.json")).write_text(json.dumps([row["selector"] for row in rows],indent=2)+"\n",encoding="utf-8")
(F/"CENSUS.json").write_text(json.dumps({"old53":old53,"old22":old22,"new10":new10,"all85":allrows},indent=2)+"\n",encoding="utf-8")
# Original old53 test functions, decorators, payloads and assertions are byte/AST exact.
for row in old53:
    rel,name=row["selector"].split("::");oldnode=definitions(ast.parse(oldraws[rel].decode("utf-8")))[name];newnode=definitions(ast.parse(raws[rel].decode("utf-8")))[name]
    assert raw_def(oldraws[rel],oldnode)==raw_def(raws[rel],newnode)
# Original22 parameter/decorator payloads remain exact. Only the three declared
# lifetime-observation companions and exact preentry2 handled-response oracle differ.
for row in old22:
    rel,name=row["selector"].split("::");oldnode=definitions(ast.parse(oldraws[rel].decode("utf-8")))[name];newnode=definitions(ast.parse(raws[rel].decode("utf-8")))[name]
    assert list(map(dump,oldnode.decorator_list))==list(map(dump,newnode.decorator_list))
    if name not in changed_allowed[rel]:assert raw_def(oldraws[rel],oldnode)==raw_def(raws[rel],newnode)
patch=subprocess.check_output(["git","diff","--binary","--no-ext-diff",claim["beforehead"],"--",*paths],cwd=W)
(F/"SOURCE4.patch").write_bytes(patch)
inv=F/"inv";inv.mkdir(exist_ok=False)
assert str(inv.resolve()).startswith(str(E.resolve())+os.sep)
for rel in paths:
    target=inv/rel;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(oldraws[rel])
env=os.environ.copy();env["GIT_CEILING_DIRECTORIES"]=str(F.resolve())
checks=[]
for name,flags in [("forward-check",["--check"]),("forward",[]),("reverse-check",["--reverse","--check"]),("reverse",["--reverse"])]:
    command=["git","-c","core.autocrlf=false","apply",*flags,str(F/"SOURCE4.patch")]
    result=subprocess.run(command,cwd=inv,env=env,capture_output=True)
    checks.append({"mode":name,"command":command,"exit":result.returncode,"stdout_sha256":sha(result.stdout),"stderr_sha256":sha(result.stderr)})
    assert result.returncode==0,(name,result.stderr.decode("utf-8"))
    if name=="forward":assert all((inv/rel).read_bytes()==raws[rel] for rel in paths)
    if name=="reverse":assert all((inv/rel).read_bytes()==oldraws[rel] for rel in paths)
names=subprocess.check_output(["git","ls-files","-z"],cwd=W).decode("utf-8").split("\0")[:-1]
assert len(names)==2553 and "deploy/router/bootstrap.toml" not in names
allowed=set(paths)|{"docs/HANDOFF.md"}
delta=subprocess.check_output(["git","diff","--name-only",claim["beforehead"]],cwd=W,text=True,encoding="utf-8").splitlines();assert set(delta)<=allowed
oldproof=json.loads((prior/"SOURCE_PROOF.json").read_text(encoding="utf-8"))
plans={rel:sha(((R if rel.startswith(".cache/") else W)/rel).read_bytes()) for rel in oldproof["effective_plans"]};assert plans==oldproof["effective_plans"]
assert pins=={rel:sha((W/rel).read_bytes()) for rel in paths}
proof={"at":datetime.now(UTC).isoformat(),"status":"LIFETIME_PREENTRY_AND_CAPTURE_REPAIR_SOURCE_ONLY","claim_sha256":sha(claim_path.read_bytes()),"before_carrier":subprocess.check_output(["git","rev-parse","14599b0d68ebc263deb0a8b8bd3c9f6653877d54"],cwd=W,text=True).strip(),"original_source_claim_head":claim["beforehead"],"source4":pins,"modules":modules,"whole_byte_patch_forward_reverse_exact":True,"patch_sha256":sha(patch),"patch_checks":checks,"evidence_only_git_boundary":"process-only core.autocrlf=false; GIT_CEILING_DIRECTORIES pins ignored scratch boundary, no config/index/working source mutation","tracked_count":len(names),"protected_NAME_present":False,"only_git_delta":delta,"effective_plans":plans,"old53":"All12functions53cases raw/AST/decorators/payloads/IDs/assertions held. Existing _assert_portal_static_security exact selector/capture companion explicit; no native evidence transferred.","old22":"All7functions22cases decorators/payloads/IDs held. Exactly3 test bodies have necessary fresh-error original-code observations and exact preentry2 handledResult503 oracles; no body primary claimed in preentry. Other4 functions and all existing causal raw-mutant test bodies exact.","new10":new10,"counts":{"old_functions":12,"old_cases":53,"prior_delta_functions":7,"prior_delta_cases":22,"new_functions":4,"new_cases":10,"all_functions":23,"all_cases":85},"reserved_request_absent":True,"source_capsule_order":"ERRORS→ERROR_CURRENT/typedGENERATOR→PATH→GUARD→completeBODY; only manual wrapped-body binding excludes literal GUARD. Independent original app importer _SOURCES complete-body operation +http_source_check BODY.check authenticate original GUARD before actual STATIC use and after protected awaits. Actual qualified ASGI path only; no standalone guarantee.","finite_error_boundary":"Fresh error-only typed native allocation/initialization after builtin/type/MRO proof and before mutable own ctor lookup; no owner-rooted exception, shared traceback clear, primary suppression, declaring-class identity export/allheap/C-slot reset.","static005_sha256":sha((E/"static-005/RESULT.json").read_bytes()),"pure_AST2_sha256":sha((E/"ast2/RESULT.json").read_bytes()),"runtime":"ALL85UNRUN; no product or test-module imports/pytest/Docker/native/build. Pure selected original AST helpers only, scanner/grants not executed.","remaining":"Independent production/new-control delta review, currentPG/actual ASGI/old affected contexts/native/default/cohort/TLS/gates/main/release/full6 OPEN; Root canonicalHF/shared-memory sync custody."}
(F/"SOURCE_PROOF.json").write_text(json.dumps(proof,indent=2)+"\n",encoding="utf-8")
print(json.dumps({"source4":pins,"proof_sha256":sha((F/"SOURCE_PROOF.json").read_bytes()),"counts":proof["counts"],"changed_old":{rel:modules[rel]["changed_old"] for rel in paths}},indent=2))
