"""Whole-AST conservation and static-evidence packet, without product execution."""
import ast
import copy
import difflib
import hashlib
import json
import shutil
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[5]
sha=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
read=lambda path:json.loads(path.read_bytes())


def write(path,value):
    assert not path.exists(),path
    path.write_bytes((json.dumps(value,indent=2)+"\n").encode("utf-8"))


def dump(node):
    return ast.dump(node,include_attributes=False)


def assigned(tree,name):
    return next(n for n in tree.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id==name)


paths=list(read(HERE/"candidate-pins.json"))
old={p:ast.parse((HERE/"preimages"/p).read_bytes()) for p in paths}
new={p:ast.parse((HERE/"candidate"/p).read_bytes()) for p in paths}
preimages=read(HERE/"preimage-pins.json")
candidate=read(HERE/"candidate-pins.json")
assert all(sha(ROOT/p)==value for p,value in preimages.items())
assert all(sha(HERE/"candidate"/p)==value for p,value in candidate.items())
domain,venue,tests=paths
oldf=next(n for n in old[domain].body if isinstance(n,ast.FunctionDef) and n.name=="_instrument")
newf=next(n for n in new[domain].body if isinstance(n,ast.FunctionDef) and n.name=="_instrument")
assert dump(ast.Module(body=newf.body[4:],type_ignores=[]))==dump(ast.Module(body=oldf.body[2:],type_ignores=[]))
assert isinstance(newf.body[1],ast.If) and ast.unparse(newf.body[1].test)=="type(venue) is not ContractVenue"
guard=newf.body[2]
assert isinstance(guard,ast.Try) and ast.unparse(guard.body[0])=="require_binance_segment(venue)"
assert len(guard.handlers)==1 and ast.unparse(guard.handlers[0].type)=="ValueError"
raised=guard.handlers[0].body[0]
assert isinstance(raised,ast.Raise) and isinstance(raised.cause,ast.Constant) and raised.cause.value is None
assert ast.unparse(raised.exc)=="ValueError('funding history requires COIN-M')"
assert isinstance(newf.body[3],ast.If) and ast.unparse(newf.body[3].test)=="venue is not ContractVenue.COIN_M"
normalized=copy.deepcopy(new[domain])
normalized.body=[n for n in normalized.body if not (isinstance(n,ast.ImportFrom) and n.module=="trader_domain.venues")]
normalized.body=[copy.deepcopy(oldf) if isinstance(n,ast.FunctionDef) and n.name=="_instrument" else n for n in normalized.body]
assert dump(normalized)==dump(old[domain])
guard_old=assigned(old[venue],"GUARDED_BRANCHES").value.args[0]
guard_new=assigned(new[venue],"GUARDED_BRANCHES").value.args[0]
assert isinstance(guard_old,ast.Set) and isinstance(guard_new,ast.Set)
new_site="('src/trader_domain/funding_history.py', '_instrument')"
assert len(guard_old.elts)==14 and len(guard_new.elts)==15
assert [dump(n) for n in guard_new.elts if ast.unparse(n)!=new_site]==[dump(n) for n in guard_old.elts]
assert sum(ast.unparse(n)==new_site for n in guard_new.elts)==1
normalized=copy.deepcopy(new[venue])
site_set=assigned(normalized,"GUARDED_BRANCHES").value.args[0]
site_set.elts=[n for n in site_set.elts if ast.unparse(n)!=new_site]
for name,count in (("VIOLATING",2),("CLEAN",1)):
    original_values=assigned(old[venue],name).value
    final_values=assigned(normalized,name).value
    assert isinstance(original_values,ast.List) and isinstance(final_values,ast.List)
    assert [dump(n) for n in final_values.elts[count:]]==[dump(n) for n in original_values.elts]
    final_values.elts=final_values.elts[count:]
inventory_name="test_every_listed_branch_still_exists_so_that_no_row_can_hide_a_new_one"
inventory=next(n for n in normalized.body if isinstance(n,ast.FunctionDef) and n.name==inventory_name)
comparisons=[n for n in ast.walk(inventory) if isinstance(n,ast.Compare) and ast.unparse(n.left)=="len(GUARDED_BRANCHES)"]
assert len(comparisons)==1 and comparisons[0].comparators[0].value==15
comparisons[0].comparators[0].value=14
assert dump(normalized)==dump(old[venue])
old_functions={n.name:dump(n) for n in old[venue].body if isinstance(n,ast.FunctionDef)}
new_functions={n.name:dump(n) for n in new[venue].body if isinstance(n,ast.FunctionDef)}
assert old_functions.keys()==new_functions.keys()
assert [name for name in old_functions if old_functions[name]!=new_functions[name]]==[inventory_name]
normalized=copy.deepcopy(new[tests])
target=next(n for n in normalized.body if isinstance(n,ast.FunctionDef) and n.name=="test_only_the_explicit_native_coin_m_venue_is_accepted")
assert len(target.decorator_list)==1
values=target.decorator_list[0].args[1]
assert len(values.elts)==6 and [ast.unparse(n) for n in values.elts[1:3]]==["ContractVenue.BYBIT_LINEAR","ContractVenue.OKX_SWAP"]
del values.elts[1:3]
assert dump(normalized)==dump(old[tests])
old_asserts={p:[dump(n) for n in ast.walk(tree) if isinstance(n,ast.Assert)] for p,tree in old.items()}
new_asserts={p:[dump(n) for n in ast.walk(tree) if isinstance(n,ast.Assert)] for p,tree in new.items()}
assert old_asserts[tests]==new_asserts[tests]
assert len(old_asserts[venue])==len(new_asserts[venue])
assert sum(a!=b for a,b in zip(old_asserts[venue],new_asserts[venue],strict=True))==1


def forecast(tree):
    sizes={}
    for name in ("VIOLATING","CLEAN","BINANCE_SCOPED_MAPPINGS"):
        try: value=assigned(tree,name).value
        except StopIteration: continue
        if isinstance(value,ast.Call): value=value.args[0]
        sizes[name]=len(value.elts)
    rows={}
    for function in tree.body:
        if not isinstance(function,ast.FunctionDef) or not function.name.startswith("test_"):continue
        count=1
        for dec in function.decorator_list:
            if not isinstance(dec,ast.Call) or not isinstance(dec.func,ast.Attribute) or dec.func.attr!="parametrize":continue
            value=dec.args[1]
            if isinstance(value,(ast.List,ast.Tuple)):factor=len(value.elts)
            elif isinstance(value,ast.ListComp):factor=sizes[value.generators[0].iter.id]
            elif isinstance(value,ast.Call) and ast.unparse(value.func)=="sorted":factor=sizes[value.args[0].id]
            else:raise AssertionError(ast.unparse(value))
            count*=factor
        rows[function.name]=count
    return {"families":len(rows),"static_cases":sum(rows.values()),"families_counts":rows,"collected_or_executed":0}


proof={
    "status":"SOURCE_AST_CONSERVATION_COMPLETE_NO_FUNCTIONAL_RUN",
    "domain":"WholemoduleAST inverse exact after only _instrument replacement and one guard import removed; all symbol/time/decimal/page/model bodies retained exact.",
    "domain_guards":{"native_type_before_any_venue_protocol":True,"original_guard_exact_operand_before_COIN_M_branch":True,"guard_ValueError_same_fixed_fromNone":True,"USD_M_not_accepted":True},
    "scanner":"Every old function/class/body exact except the one explicitly declared inventory literal14→15. Wholemodule inverse exact after that change plus one guarded row/two VIOLATING/one CLEAN removed. Scanner implementation algorithms unchanged.",
    "GUARDED_BRANCHES":{"original14_rows_preserved_in_order":True,"only_new_site":["src/trader_domain/funding_history.py","_instrument"],"old_count":14,"new_count":15},
    "tests":"Domain wholemoduleAST exact after removing only BYBIT_LINEAR/OKX_SWAP from original venue decorator; all original body/asserts preserved. Architecture original cases/decorators/asserts preserved EXCEPT exact inventory count14→15; lists gain2negative+1clean snippets.",
    "assertion_counts":{"old":{p:len(v) for p,v in old_asserts.items()},"new":{p:len(v) for p,v in new_asserts.items()},"explicit_only_changed_assertion":"len(GUARDED_BRANCHES)==14 becomes15 for exact newly guarded site; no assertion removal"},
    "forecast_only":{"domain_original":forecast(old[tests]),"domain_candidate":forecast(new[tests]),"venue_original":forecast(old[venue]),"venue_candidate":forecast(new[venue])},
    "candidate_pins":candidate,"preimage_pins":preimages,"actual_preimages_still_exact":True,
    "runtime_or_product_imports":0,
}
proof_path=HERE/"whole-source-test-conservation-proof.json"
write(proof_path,proof)
for p in paths:
    dest=HERE/"frozen-candidate3"/p;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(HERE/"candidate"/p,dest)
    assert sha(dest)==candidate[p]
    diff="".join(difflib.unified_diff((HERE/"preimages"/p).read_bytes().decode("utf-8").splitlines(keepends=True),(HERE/"candidate"/p).read_bytes().decode("utf-8").splitlines(keepends=True),fromfile="actual/"+p,tofile="final/"+p))
    (HERE/(Path(p).name+".final.diff")).write_bytes(diff.encode("utf-8"))
statics=HERE/"statics/run-1792647247601779600/receipt.json"
receipt=read(statics)
assert receipt["exit"]==0 and [r["exit"] for r in receipt["proof"]["tools"]]==[0,0,0]
assert receipt["proof"]["original_HYG_scope_findings"]==[]
assert receipt["candidate_pins"]==candidate
evidence={}
for name in ("candidate","preimages","history","statics","frozen-candidate3"):
    for path in sorted((HERE/name).rglob("*")):
        if path.is_file():evidence[path.relative_to(HERE).as_posix()]=sha(path)
for path in sorted(HERE.glob("*")):
    if path.is_file() and path.name not in ("packet.json","evidence-pins.json"):
        evidence[path.name]=sha(path)
evidence_path=HERE/"evidence-pins.json"
write(evidence_path,evidence)
packet={
    "status":"CACHE3_SOURCE_STATIC_PREPARATION_COMPLETE_PENDING_INDEPENDENT_REVIEW_AND_ROOT_RUNTIME_GRANT",
    "candidate_pins":candidate,"preimage_pins":preimages,"frozen_candidate":"frozen-candidate3",
    "conservation_proof":{"path":proof_path.name,"sha256":sha(proof_path)},
    "evidence":{"path":evidence_path.name,"sha256":sha(evidence_path),"entries":len(evidence)},
    "final_statics":{"path":statics.relative_to(HERE).as_posix(),"sha256":sha(statics),"check_format_strict_exits":[0,0,0],"original_HYG_scope":[],"source_closure_files":receipt["closure_files"],"seconds":receipt["seconds"],"image":receipt["image"],"python":receipt["proof"]["python"],"uid":1000,"HOME":"/home/tester","network":"none","product_imports_or_test_collection":0},
    "forecast_only":proof["forecast_only"],
    "history":"First statics d8a00301 strict0/HYG[] but Ruffcheck+format RED only expanded parameter104>100. Saved raw/source/pins. Whitespace-only multiline parameter repair changes test097a→8dcd with wholeAST exact, production0097/arch53bb unchanged. Final statics all0; no functional results donated from prior source.",
    "scope":"One actual native-type first guard plus original require_binance_segment exactoperand before same COIN_M refusal. Same fixed funding-history ValueError for all foreign native/non-native venues, guard ValueError fromNone, USD still refused. Exact original14inventory+new1 and unchanged scanner algorithms; original tests/limits/asserts conserved except explicit inventory14→15.",
    "baseline":"Original counts are source-derived forecasts only, not executed/collected in this cache. No original functional baseline or positive guard scanner runtime is claimed.",
    "functional_tests_test_collection_product_imports":0,"actual_adoption":False,
    "root_claim":"Root reported published d98efcac+SYNC0; helper read current HANDOFF active SAME root claim and does not edit actual/HF/SAME2.",
    "next":"Root+independent source/static review; only later written root grant may authorize affected new/old focused runtime or actual adoption. No waiver/ledger/threshold/API/adapter/budget changes.",
    "actual_source_docs_HF_SAME2_memory_git_sync_router_accounts_models_network_modified":False,
}
write(HERE/"packet.json",packet)
print(json.dumps({"packet":str(HERE/"packet.json"),"sha256":sha(HERE/"packet.json"),"evidence_pins":len(evidence),"forecast":{k:v["static_cases"] for k,v in proof["forecast_only"].items()},"runtime":0}))
