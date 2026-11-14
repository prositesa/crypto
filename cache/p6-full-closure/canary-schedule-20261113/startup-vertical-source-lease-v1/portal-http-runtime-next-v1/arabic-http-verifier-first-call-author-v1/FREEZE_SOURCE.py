from pathlib import Path
from datetime import datetime,UTC
import ast,copy,hashlib,json,os,subprocess
W=Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-portal-arabic-assets");R=Path("C:/Users/NSDAA/CRYPTO")
E=Path(__file__).parent;H=E.parent;F=E/"f1";F.mkdir(exist_ok=False)
sha=lambda raw:hashlib.sha256(raw).hexdigest()
dump=lambda node:ast.dump(node,include_attributes=False)
paths=["src/trader_dash/app.py","src/trader_dash/security.py","tests/unit/dash/test_http_static.py","tests/architecture/test_tripwires.py"]
claim_path=H/"arabic-http-verifier-first-call-source4-claim-v1/CLAIM.json";claim=json.loads(claim_path.read_text(encoding="utf-8"));assert sha(claim_path.read_bytes())=="b3a526183d06f0edb6a30d98a155262951036083dd9c10635d88dc405b2755db"
static=json.loads((E/"s4/RESULT.json").read_text(encoding="utf-8"));assert all(row["exit"]==0 for row in static["results"])
raws={rel:(W/rel).read_bytes() for rel in paths};oldraws={rel:(E/"original"/rel).read_bytes() for rel in paths};pins={rel:sha(raws[rel]) for rel in paths};assert pins==static["paths"]
for rel in paths:
    assert sha(oldraws[rel])==claim["source4_before"][rel]
    target=F/rel;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raws[rel]);compile(ast.parse(raws[rel].decode("utf-8")),rel,"exec")
codeproof=json.loads((E/"CODE_ASSIGNMENT_SOURCE_PROOF_FINAL.json").read_text(encoding="utf-8"))
for rel,pin in codeproof["sources"].items():assert pin==pins[rel]
reuse=json.loads((E/"PURE_AST_REUSE_QUALIFICATION.json").read_text(encoding="utf-8"));assert reuse["current_source4"]==pins
changed={paths[0]:set(),paths[1]:{"http_source_check"},paths[2]:{"test_actual_asgi_importer_rejects_static_guard_and_body_drift_before_foreign_dispatch","test_actual_asgi_importer_rejects_static_guard_and_body_drift_before_foreign_dispatch.run"},paths[3]:{"_assert_static_native_held_error"}}
removed={paths[0]:set(),paths[1]:set(),paths[2]:{"test_actual_asgi_importer_rejects_static_guard_and_body_drift_before_foreign_dispatch.run.donor"},paths[3]:set()}
newtop={paths[0]:set(),paths[1]:{"ASSIGN:_HTTP_DEFINITION_ORIGIN"},paths[2]:{"ASSIGN:_HTTP4_SOURCE_CALLS","CLASS:NativeCodeDonors","static_scope_code_donor","compatible_native_code","source_code_data","definition_verifier_drift","original_verifier_errors","test_actual_asgi_checks_selected_definition_verifier_before_its_first_dispatch"},paths[3]:{"_assert_definition_verifier_first_call","test_selected_definition_verifier_has_raw_origin_before_first_asgi_check","test_selected_verifier_guard_refuses_same_raw_pre_dispatch_origin_mutants"}}
def definitions(tree):
    result={}
    def walk(node,prefix=""):
        for child in ast.iter_child_nodes(node):
            if isinstance(child,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)):
                name=prefix+child.name
                if not isinstance(child,ast.ClassDef):result[name]=child
                walk(child,name+".")
            else:walk(child,prefix)
    walk(tree);return result
def rawnode(raw,node):
    start=min([node.lineno,*[value.lineno for value in node.decorator_list]])-1
    return b"".join(raw.splitlines(keepends=True)[start:node.end_lineno])
def key(node):
    if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):return node.name
    if isinstance(node,ast.ClassDef):return "CLASS:"+node.name
    if isinstance(node,ast.AnnAssign) and isinstance(node.target,ast.Name):return "ASSIGN:"+node.target.id
    return None
modules={}
for rel in paths:
    beforetree=ast.parse(oldraws[rel].decode("utf-8"));tree=ast.parse(raws[rel].decode("utf-8"));before=definitions(beforetree);after=definitions(tree)
    assert set(before)-set(after)==removed[rel]
    actual={name for name in before.keys()&after.keys() if dump(before[name])!=dump(after[name])};assert actual==changed[rel],(rel,actual)
    held={}
    for name in before.keys()&after.keys()-actual:
        assert rawnode(oldraws[rel],before[name])==rawnode(raws[rel],after[name]),(rel,name)
        held[name]=sha(rawnode(raws[rel],after[name]))
    class Restore(ast.NodeTransformer):
        def __init__(self):self.prefix=""
        def visit_ClassDef(self,node):
            old=self.prefix;self.prefix+=node.name+".";self.generic_visit(node);self.prefix=old;return node
        def visit_FunctionDef(self,node):
            name=self.prefix+node.name
            if name in changed[rel]:return copy.deepcopy(before[name])
            if rel==paths[2] and name=="HeldErrors.check_handled":return None
            old=self.prefix;self.prefix+=node.name+".";self.generic_visit(node);self.prefix=old;return node
        visit_AsyncFunctionDef=visit_FunctionDef
    inverse=Restore().visit(copy.deepcopy(tree));oldkeys={key(node) for node in beforetree.body if key(node)}
    added={key(node) for node in inverse.body if key(node) and key(node) not in oldkeys};assert added==newtop[rel],(rel,added)
    inverse.body=[node for node in inverse.body if key(node) not in added]
    if rel==paths[2]:
        importnode=ast.parse("from types import FunctionType").body[0];assert sum(dump(node)==dump(importnode) for node in inverse.body)==1
        inverse.body=[node for node in inverse.body if dump(node)!=dump(importnode)]
        oldif=next(node for node in beforetree.body if isinstance(node,ast.If) and ast.unparse(node.test)=="TYPE_CHECKING")
        newif=next(node for node in inverse.body if isinstance(node,ast.If) and ast.unparse(node.test)=="TYPE_CHECKING")
        expected=copy.deepcopy(oldif)
        typesnode=next(node for node in expected.body if isinstance(node,ast.ImportFrom) and node.module=="types")
        typesnode.names.insert(0,ast.alias(name="CodeType"));assert dump(expected)==dump(newif)
        inverse.body[inverse.body.index(newif)]=copy.deepcopy(oldif)
    assert dump(inverse)==dump(beforetree),(rel,"wholeASTinverse")
    modules[rel]={"changed_old":sorted(actual),"removed_old":sorted(removed[rel]),"held_byte_AST":held,"added_top_declarations":sorted(added),"whole_module_AST_inverse_exact":True,"old_sha256":sha(oldraws[rel]),"sha256":pins[rel]}
assert raws[paths[0]]==oldraws[paths[0]]
# Every old metadata table and native lifetime/error method remains original.
for rel,names in {paths[0]:["_SOURCES","_FUNCTIONS","_STATIC_SOURCE"],paths[1]:["_HTTP_METHOD_SOURCES","_HTTP_STATIC_PATH","_HTTP_STATIC_GUARD","_HTTP_STATIC_BODY","_HTTP_STATIC_ERROR_CURRENT","_HTTP_STATIC_ERRORS"]}.items():
    oldtree=ast.parse(oldraws[rel].decode("utf-8"));tree=ast.parse(raws[rel].decode("utf-8"))
    for name in names:
        a=next(node for node in oldtree.body if key(node)=="ASSIGN:"+name);b=next(node for node in tree.body if key(node)=="ASSIGN:"+name);assert dump(a)==dump(b)
prior=H/"arabic-http-held-lifetime-source4-author-v1/f2";oldcensus=json.loads((prior/"CENSUS.json").read_text(encoding="utf-8"));old85=oldcensus["all85"]
assert json.loads((prior/"ALL85_SELECTORS.json").read_text(encoding="utf-8"))==[row["selector"] for row in old85]
newnames={"test_actual_asgi_checks_selected_definition_verifier_before_its_first_dispatch","test_selected_definition_verifier_has_raw_origin_before_first_asgi_check","test_selected_verifier_guard_refuses_same_raw_pre_dispatch_origin_mutants"};oldselectors={row["selector"] for row in old85};rows=[]
for rel in paths[2:]:
    wanted={value.split("::")[-1] for value in oldselectors if value.startswith(rel+"::")} |newnames
    olddefs=definitions(ast.parse(oldraws[rel].decode("utf-8")))
    for node in ast.parse(raws[rel].decode("utf-8")).body:
        if not isinstance(node,ast.FunctionDef) or node.name not in wanted:continue
        cases=1;params=[]
        for decorator in node.decorator_list:
            if not isinstance(decorator,ast.Call) or not ast.unparse(decorator.func).endswith("parametrize"):continue
            literal=ast.literal_eval(decorator.args[0]);names=[part.strip() for part in literal.split(",")] if isinstance(literal,str) else list(literal);assert "request" not in names
            values=decorator.args[1];assert isinstance(values,(ast.List,ast.Tuple));cases*=len(values.elts);params.append({"names":names,"literal_rows":len(values.elts)})
        row={"selector":rel+"::"+node.name,"cases":cases,"parameters":params};rows.append(row)
        if row["selector"] in oldselectors:
            old=olddefs[node.name];assert list(map(dump,old.decorator_list))==list(map(dump,node.decorator_list))
            if node.name not in changed[rel]:assert rawnode(oldraws[rel],old)==rawnode(raws[rel],node)
byselector={row["selector"]:row for row in rows}
for row in old85:assert byselector[row["selector"]]==row
new18=[row for row in rows if row["selector"] not in oldselectors];assert len(new18)==3 and sum(row["cases"] for row in new18)==18;assert len(rows)==26 and sum(row["cases"] for row in rows)==103
for label,group in [("OLD85",old85),("NEW18",new18),("ALL103",rows)]:
    (F/(label+"_SELECTORS.json")).write_text(json.dumps([row["selector"] for row in group],indent=2)+"\n",encoding="utf-8")
(F/"CENSUS.json").write_text(json.dumps({"old85":old85,"new18":new18,"all103":rows},indent=2)+"\n",encoding="utf-8")
patch=subprocess.check_output(["git","diff","--binary","--no-ext-diff",claim["beforehead"],"--",*paths],cwd=W);(F/"SOURCE4.patch").write_bytes(patch)
inv=F/"inv";inv.mkdir(exist_ok=False);assert str(inv.resolve()).startswith(str(E.resolve())+os.sep)
for rel in paths:
    target=inv/rel;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(oldraws[rel])
env=os.environ.copy();env["GIT_CEILING_DIRECTORIES"]=str(F.resolve());checks=[]
for name,flags in [("forward-check",["--check"]),("forward",[]),("reverse-check",["--reverse","--check"]),("reverse",["--reverse"])]:
    cmd=["git","-c","core.autocrlf=false","apply",*flags,str(F/"SOURCE4.patch")];result=subprocess.run(cmd,cwd=inv,env=env,capture_output=True);checks.append({"mode":name,"command":cmd,"exit":result.returncode,"stdout_sha256":sha(result.stdout),"stderr_sha256":sha(result.stderr)});assert result.returncode==0,(name,result.stderr.decode("utf-8"))
    if name=="forward":assert all((inv/rel).read_bytes()==raws[rel] for rel in paths)
    if name=="reverse":assert all((inv/rel).read_bytes()==oldraws[rel] for rel in paths)
names=subprocess.check_output(["git","ls-files","-z"],cwd=W).decode("utf-8").split("\0")[:-1];assert len(names)==2553 and "deploy/router/bootstrap.toml" not in names
changedpaths=subprocess.check_output(["git","diff","--name-only",claim["beforehead"]],cwd=W,text=True).splitlines();assert set(changedpaths)<=set(paths)|{"docs/HANDOFF.md"}
carrier="f16f63e36fcc24c1a8c1d57506f87dc093e8f4be";assert subprocess.check_output(["git","diff","--name-only",claim["beforehead"],carrier],cwd=W,text=True).splitlines()==["docs/HANDOFF.md"]
review=json.loads((H/"integrated-review-v1/ARABIC_HTTP4_HELD_LIFETIME_PRODUCTION_DELTA_REVIEW.json").read_text(encoding="utf-8"));inputs=review["inputs"]
for rel,pin in {**inputs["fixed_product_inputs"],**inputs["fixed_existing_fixtures"]}.items():assert sha((W/rel).read_bytes())==pin,rel
plans={rel:sha(((R if rel.startswith(".cache/") else W)/rel).read_bytes()) for rel in inputs["effective6"]};assert plans==inputs["effective6"]
assert pins=={rel:sha((W/rel).read_bytes()) for rel in paths}
proof={"at":datetime.now(UTC).isoformat(),"status":"AUTHOR_FIRST_VERIFIER_DISPATCH_REPAIR_SOURCE_ONLY","claim_sha256":sha(claim_path.read_bytes()),"before_carrier":carrier,"before_source_head":claim["beforehead"],"carrier_HF_only_delta":True,"source4":pins,"modules":modules,"old_tables_prefix_and_suffix_exact":True,"app_whole_byte_exact":True,"generic_Definition_of_check_byte_exact":True,"whole_byte_patch_forward_reverse_exact":True,"patch_sha256":sha(patch),"patch_checks":checks,"evidence_only_process_git_option":"core.autocrlf=false + GIT_CEILING_DIRECTORIES pins ignored scratch; no index/config/active-source mutation","tracked_count":len(names),"protected_NAME_present":False,"only_git_delta":changedpaths,"effective6":plans,"fixed_product_inputs":inputs["fixed_product_inputs"],"fixed_existing_fixtures":inputs["fixed_existing_fixtures"],"old85_qualification":"All23 function decorators/payloads/IDs/census held. All22 other test bodies byte/AST exact; one4case importer test has minimum native zero-freevar/exact-flag donor+bounded actual globalDATA+actual handled503/original Runtime.error oracle companions. Only old architecture native-held predicate updates entry positions to preserve new before-first-check guard, other old predicates/raw-mutant bodies held.","new18":new18,"counts":{"old_functions":23,"old_cases":85,"new_functions":3,"new_cases":18,"all_functions":26,"all_cases":103},"reserved_request_absent":True,"origin_dependency":"Raw _Definition class/function/code/globals/closure capsule after defining class/before consumer metadata. Original app _SOURCES captures completed http_source_check globals after import; direct raw prelude authenticates selected verifier and finite raw receiver binding before first dynamic .check, and original actual ASGI static checks repeat after awaits. Generic matcher stays byteheld. No verifier executes to attest itself and no first-use source capture.","raw_failure":"Authentic native fresh typedHOLD after exact retained error-class native type/MRO/immutable builtin constructor identity; no changed ctor/header callback or owner-rooted exception. Existing error-only boundary/no standalone/allheap/declaring-export/Cslot guarantee.","s4_sha256":sha((E/"s4/RESULT.json").read_bytes()),"pure_AST_a2_sha256":sha((E/"a2/RESULT.json").read_bytes()),"pure_AST_reuse_qualification_sha256":sha((E/"PURE_AST_REUSE_QUALIFICATION.json").read_bytes()),"code_assignment_source_final_sha256":sha((E/"CODE_ASSIGNMENT_SOURCE_PROOF_FINAL.json").read_bytes()),"retained_refusals":["s1/RESULT.json","a1/RESULT.json","CODE_ASSIGNMENT_SOURCE_REFUSAL.json","WIP3.json clean-assertion refusal (owned formatter WIP only)","PURE_AST_REUSE_QUALIFICATION.json preparation sourcepin refusal"],"runtime":"ALL103UNRUN. No product/test-module imports/pytest/Docker/native/build. Original selected pureAST helpers and source-only CodeType compile only; scanner/grants not executed.","remaining":"Independent production/new-control delta review, currentPG/actualASGI+affected old contexts/native/default/cohort/TLS/whole gates/main/release/full6 OPEN. Root canonicalHF/sharedmemory/cachemirror custody."}
(F/"SOURCE_PROOF.json").write_text(json.dumps(proof,indent=2)+"\n",encoding="utf-8")
print(json.dumps({"source4":pins,"proof_sha256":sha((F/"SOURCE_PROOF.json").read_bytes()),"counts":proof["counts"],"held_counts":{rel:len(modules[rel]["held_byte_AST"]) for rel in paths}},indent=2))
