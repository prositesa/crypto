from pathlib import Path
from datetime import datetime,UTC
import ast,copy,hashlib,json,os,subprocess
W=Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-portal-arabic-assets");R=Path("C:/Users/NSDAA/CRYPTO");E=Path(__file__).parent;H=E.parent;F=E/"f1";F.mkdir(exist_ok=False)
sha=lambda raw:hashlib.sha256(raw).hexdigest();dump=lambda node:ast.dump(node,include_attributes=False)
paths=["src/trader_dash/app.py","tests/architecture/test_tripwires.py"];docs=["AGENTS.md","docs/spec/mistakes-ledger.md"]
claim_path=H/"arabic-http-actual1-operation-order-source2-claim-v1/CLAIM.json";claim=json.loads(claim_path.read_text(encoding="utf-8"));assert sha(claim_path.read_bytes())=="f1ed00648adee3a651d54301e51d843fb64e4ef268cf2f7b5442fb689be09abe"
static=json.loads((E/"s1/RESULT.json").read_text(encoding="utf-8"));assert all(row["exit"]==0 for row in static["results"])
pins={p:sha((W/p).read_bytes()) for p in paths};assert pins==static["paths"];pure=json.loads((E/"PURE_CAPTURE_GRAPH.json").read_text(encoding="utf-8"));assert pure["source2"]==pins and pure["status"].startswith("PASS")
raws={p:(W/p).read_bytes() for p in paths};oldraws={p:(E/"original"/p).read_bytes() for p in paths}
for rel in [*paths,*docs]:
    assert sha((E/"original"/rel).read_bytes())==claim["before"][rel]
    target=F/rel;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes((W/rel).read_bytes())
def cap(node):return isinstance(node,ast.AnnAssign) and isinstance(node.target,ast.Name) and isinstance(node.value,ast.Call) and ast.unparse(node.value.func)=="_Operation.of"
def definitions(tree):
    result={}
    def visit(node,prefix=""):
        for child in ast.iter_child_nodes(node):
            if isinstance(child,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)):
                name=prefix+child.name
                if not isinstance(child,ast.ClassDef):result[name]=child
                visit(child,name+".")
            else:visit(child,prefix)
    visit(tree);return result
def rawdef(raw,node):return b"".join(raw.splitlines(keepends=True)[min([node.lineno,*[d.lineno for d in node.decorator_list]])-1:node.end_lineno])
modules={}
for rel in paths:
    old=ast.parse(oldraws[rel].decode("utf-8"));current=ast.parse(raws[rel].decode("utf-8"));before=definitions(old);after=definitions(current);assert set(before)<=set(after);held={}
    for name,node in before.items():
        assert dump(node)==dump(after[name]) and rawdef(oldraws[rel],node)==rawdef(raws[rel],after[name]),(rel,name)
        held[name]=sha(rawdef(raws[rel],after[name]))
    if rel==paths[0]:
        a={node.target.id:node for node in old.body if cap(node)};b={node.target.id:node for node in current.body if cap(node)};assert a.keys()==b.keys() and len(a)==22
        for name in a:
            assert dump(a[name])==dump(b[name]);assert b"".join(oldraws[rel].splitlines(keepends=True)[a[name].lineno-1:a[name].end_lineno])==b"".join(raws[rel].splitlines(keepends=True)[b[name].lineno-1:b[name].end_lineno])
        nonold=[node for node in old.body if not cap(node)];nonnew=[node for node in current.body if not cap(node)];assert list(map(dump,nonold))==list(map(dump,nonnew))
        remaining=iter(nonnew);inverse=copy.deepcopy(current);inverse.body=[copy.deepcopy(b[node.target.id]) if cap(node) else copy.deepcopy(next(remaining)) for node in old.body];assert dump(inverse)==dump(old)
        multiset={name:ast.unparse(a[name].value) for name in a}
        order_before=[node.target.id for node in old.body if cap(node)];order_after=[node.target.id for node in current.body if cap(node)]
        modules[rel]={"all_original_functions_byte_AST_held":held,"all22_capsules_name_owner_member_value_AST_and_raw_statements_exact":True,"capsule_value_expressions":multiset,"capsule_order_before":order_before,"capsule_order_after":order_after,"all_other_top_level_statements_AST_exact":True,"whole_module_AST_inverse_exact":True}
    else:
        additions={"_http_compiled_names","_http_module_binding_lines","_http_operation_nodes","_http_operation_capture_graph","test_http_operation_capsules_capture_only_initialized_module_bindings","test_http_operation_graph_refuses_same_raw_forward_capture_mutants"};assert set(after)-set(before)==additions
        inverse=copy.deepcopy(current);inverse.body=[node for node in inverse.body if not (isinstance(node,ast.FunctionDef) and node.name in additions) and not (isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="_HTTP_OPERATION_CAPSULES" for t in node.targets)) and dump(node)!=dump(ast.parse("from types import CodeType").body[0])];assert dump(inverse)==dump(old)
        stripped=raws[rel].replace(b"from types import CodeType\n",b"",1);assert stripped.startswith(oldraws[rel])
        modules[rel]={"all_old_functions_byte_AST_held":held,"new_functions":sorted(additions),"new_declarations":["_HTTP_OPERATION_CAPSULES exact22rowfinitecatalog","stdlibCodeType runtime import"],"old_whole_prefix_byte_inverse_exact":True,"whole_module_AST_inverse_exact":True}
held_inputs=json.loads((E/"HELD_INPUTS.json").read_text(encoding="utf-8"))
assert held_inputs=={"src/trader_dash/security.py":"93993f5079159f229291a4d7dfa78ad3103370a9a4c7b0c796a7f0606a5db883","tests/unit/dash/test_http_static.py":"04bbcae905040699426ae415ad714d47de0a14045e28d19eecabb06aeba627c8"}
for rel,pin in held_inputs.items():assert sha((W/rel).read_bytes())==pin
insert=(E/"AGENTS_INSERT.txt").read_bytes();append=(E/"LEDGER_APPEND.txt").read_bytes();new_agents=(W/docs[0]).read_bytes();new_ledger=(W/docs[1]).read_bytes();assert new_agents.count(insert)==1 and new_agents.replace(insert,b"",1)==(E/"original"/docs[0]).read_bytes();assert new_ledger==(E/"original"/docs[1]).read_bytes()+append
prior=H/"arabic-http-verifier-first-call-author-v1/f1";oldrows=json.loads((prior/"CENSUS.json").read_text(encoding="utf-8"))["all103"];assert json.loads((prior/"ALL103_SELECTORS.json").read_text(encoding="utf-8"))==[row["selector"] for row in oldrows]
newnames={"test_http_operation_capsules_capture_only_initialized_module_bindings","test_http_operation_graph_refuses_same_raw_forward_capture_mutants"};oldselectors={row["selector"] for row in oldrows};rows=[]
for rel in ["tests/unit/dash/test_http_static.py",paths[1]]:
    wanted={s.split("::")[-1] for s in oldselectors if s.startswith(rel+"::")} |newnames
    for node in ast.parse((W/rel).read_text(encoding="utf-8")).body:
        if not isinstance(node,ast.FunctionDef) or node.name not in wanted:continue
        cases=1;parameters=[]
        for decorator in node.decorator_list:
            if not isinstance(decorator,ast.Call) or not ast.unparse(decorator.func).endswith("parametrize"):continue
            value=ast.literal_eval(decorator.args[0]);names=[name.strip() for name in value.split(",")] if isinstance(value,str) else list(value);assert "request" not in names;values=decorator.args[1];assert isinstance(values,(ast.List,ast.Tuple));cases*=len(values.elts);parameters.append({"names":names,"literal_rows":len(values.elts)})
        rows.append({"selector":rel+"::"+node.name,"cases":cases,"parameters":parameters})
byselector={row["selector"]:row for row in rows}
for row in oldrows:assert byselector[row["selector"]]==row
new6=[row for row in rows if row["selector"] not in oldselectors];assert len(new6)==2 and sum(row["cases"] for row in new6)==6 and len(rows)==28 and sum(row["cases"] for row in rows)==109
failed="tests/unit/dash/test_http_static.py::test_static_stays_local_after_original_core_client_is_closed";assert byselector[failed]["cases"]==1
remaining=[row for row in oldrows if row["selector"]!=failed];assert sum(row["cases"] for row in remaining)==102
for label,group in [("OLD103",oldrows),("NEW_ARCH6",new6),("ALL109",rows),("FAILED1",[byselector[failed]]),("REMAINING102",remaining)]:
    (F/(label+"_SELECTORS.json")).write_text(json.dumps([row["selector"] for row in group],indent=2)+"\n",encoding="utf-8")
(F/"CENSUS.json").write_text(json.dumps({"old103":oldrows,"newARCH6":new6,"all109":rows,"failed1":[byselector[failed]],"remaining102":remaining},indent=2)+"\n",encoding="utf-8")
patch=subprocess.check_output(["git","diff","--binary","--no-ext-diff",claim["beforehead"],"--",*paths],cwd=W);(F/"SOURCE2.patch").write_bytes(patch);inv=F/"inv";inv.mkdir(exist_ok=False);assert str(inv.resolve()).startswith(str(E.resolve())+os.sep)
for rel in paths:
    target=inv/rel;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(oldraws[rel])
env=os.environ.copy();env["GIT_CEILING_DIRECTORIES"]=str(F.resolve());checks=[]
for mode,flags in [("forward-check",["--check"]),("forward",[]),("reverse-check",["--reverse","--check"]),("reverse",["--reverse"])]:
    cmd=["git","-c","core.autocrlf=false","apply",*flags,str(F/"SOURCE2.patch")];r=subprocess.run(cmd,cwd=inv,env=env,capture_output=True);checks.append({"mode":mode,"command":cmd,"exit":r.returncode,"stderr_sha256":sha(r.stderr)});assert r.returncode==0,(mode,r.stderr.decode("utf-8"))
    if mode=="forward":assert all((inv/rel).read_bytes()==raws[rel] for rel in paths)
    if mode=="reverse":assert all((inv/rel).read_bytes()==oldraws[rel] for rel in paths)
fixed=json.loads((prior/"SOURCE_PROOF.json").read_text(encoding="utf-8"))
for rel,pin in {**fixed["fixed_product_inputs"],**fixed["fixed_existing_fixtures"]}.items():assert sha((W/rel).read_bytes())==pin
plans={rel:sha(((R if rel.startswith(".cache/") else W)/rel).read_bytes()) for rel in claim["effective6"]};assert plans==claim["effective6"]
names=subprocess.check_output(["git","ls-files","-z"],cwd=W).decode("utf-8").split("\0")[:-1];assert len(names)==2553 and "deploy/router/bootstrap.toml" not in names
allowed=set(paths+docs+["docs/HANDOFF.md"]);delta=subprocess.check_output(["git","diff","--name-only",claim["beforehead"]],cwd=W,text=True).splitlines();assert set(delta)<=allowed
assert subprocess.check_output(["git","diff","--name-only",claim["beforehead"],"e1111ef8823f82b8884b145ad31afc16c83b39bd"],cwd=W,text=True).splitlines()==["docs/HANDOFF.md"]
assert pins=={rel:sha((W/rel).read_bytes()) for rel in paths}
proof={"at":datetime.now(UTC).isoformat(),"status":"AUTHOR_SOURCE2_FINITE_OPERATION_TOPOLOGICAL_REORDER_ONLY","claim_sha256":sha(claim_path.read_bytes()),"claim_beforehead":claim["beforehead"],"before_edit_claim_carrier":"e1111ef8823f82b8884b145ad31afc16c83b39bd","carrier_HF_only_proven":True,"source2":pins,"held_source2":held_inputs,"docs2_after":{rel:sha((W/rel).read_bytes()) for rel in docs},"same_fix_AGENTS_insert_inverse":True,"same_fix_ledger_original_prefix_exact":True,"modules":modules,"patch_sha256":sha(patch),"whole_byte_patch_forward_reverse_exact":True,"patch_checks":checks,"evidence_only_git_boundary":"process-only core.autocrlf=false/GIT_CEILING_DIRECTORIES; ignoredscratchonly/noindex-config-active-source-mutation","fixed_product_inputs":fixed["fixed_product_inputs"],"fixed_existing_fixtures":fixed["fixed_existing_fixtures"],"effective6":plans,"tracked_count":len(names),"protected_NAME_present":False,"only_git_delta":delta,"census":{"old_functions":26,"old_cases":103,"new_functions":2,"new_cases":6,"all_functions":28,"all_cases":109},"reserved_request_absent":True,"old103_payload_decorator_ID_oracle_and_old_ARCH_body_held":True,"all_product_function_class_body_held":True,"all22_capsule_multiset_exact":True,"native_CodeType_co_names_graph_all15local_checked":True,"static_s1_sha256":sha((E/"s1/RESULT.json").read_bytes()),"pure_graph_sha256":sha((E/"PURE_CAPTURE_GRAPH.json").read_bytes()),"original_actual_FIRST1_RED_sha256":claim["actual_RED_FIRST1_sha256"],"original_source_diagnosis_sha256":claim["diagnosis_sha256"],"runtime":"Prior actualfailed1=0P1F/CLEAN retained; remaining102UNRUN/newARCH6UNRUN. No freshcombined109 result or runtimecure. No productimports/pytest/Docker/build/SSH/native.","next":"Independent source2/ordergraph review, originalcurrentpregate, failed1 first underRootwindow. Onlyafter its genuinepass qualify remaining102/newARCH6 and concretelyaffected legacy importer contexts from originalpregate. No previouspassed gate replay without newsourcecause; whole/native/default/TLS/cohort/gates/main/release/full6OPEN."}
(F/"SOURCE_PROOF.json").write_text(json.dumps(proof,indent=2)+"\n",encoding="utf-8");print(json.dumps({"source2":pins,"held2":held_inputs,"docs2_after":proof["docs2_after"],"proof_sha256":sha((F/"SOURCE_PROOF.json").read_bytes()),"census":proof["census"],"held_function_counts":{p:len(modules[p].get("all_original_functions_byte_AST_held",modules[p].get("all_old_functions_byte_AST_held",{}))) for p in paths}},indent=2))
