import ast, collections, hashlib, json, pathlib, re, datetime
root=pathlib.Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/codex-p5-e2-order-state')
cache=pathlib.Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/p5-e2-intent-trade-plan');packet=cache/'review-findings/producer-repair';out=cache/'integrated-review'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
ready=json.loads((packet/'source-ready.json').read_text())
def norm(n):return ast.dump(n,include_attributes=False)
def names(t):
    if isinstance(t,ast.Name):return [t.id]
    if isinstance(t,(ast.List,ast.Tuple)):return [k for e in t.elts for k in names(e)]
    return []
def bindings(b):
    result=collections.defaultdict(list)
    for n in ast.parse(b).body:
        if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):result[n.name].append(('definition',norm(n)))
        elif isinstance(n,ast.ImportFrom):
            for a in n.names:result[a.asname or a.name].append(('from',n.level,n.module,a.name))
        elif isinstance(n,ast.Import):
            for a in n.names:result[a.asname or a.name.split('.')[0]].append(('import',a.name,a.asname))
        elif isinstance(n,ast.Assign):
            for t in n.targets:
                for k in names(t):result[k].append(('assignment',norm(n)))
        elif isinstance(n,ast.AnnAssign):
            for k in names(n.target):result[k].append(('assignment',norm(n)))
        elif isinstance(n,ast.TypeAlias):result[n.name.id].append(('typealias',norm(n)))
    return result
def funcs(b):return {n.name:n for n in ast.parse(b).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
def assertions(n):return [norm(a) for a in ast.walk(n) if isinstance(a,ast.Assert)]
def apply_section(base,p,path):
    marker='--- a/'+path+'\n+++ b/'+path+'\n'
    section=p.split(marker,1)[1].split('--- a/',1)[0]
    lines=base.decode().splitlines(keepends=True);outlines=[];pos=0
    parts=section.splitlines(keepends=True);i=0
    while i<len(parts):
        header=parts[i];match=re.match(r'@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@',header)
        if not match:raise ValueError(('bad header',header))
        start=int(match[1])-1;outlines.extend(lines[pos:start]);pos=start;i+=1
        while i<len(parts) and not parts[i].startswith('@@'):
            line=parts[i];i+=1
            if line.startswith('\\'):continue
            if line[0] in ' -':
                assert lines[pos]==line[1:],(path,pos,lines[pos],line)
                if line[0]==' ':outlines.append(lines[pos])
                pos+=1
            elif line.startswith('+'):outlines.append(line[1:])
            else:raise ValueError(('bad patch line',line))
    outlines.extend(lines[pos:]);return ''.join(outlines).encode()
old_machine=(cache/'before/src/trader_domain/exec_machine.py').read_bytes();new_machine=(root/'src/trader_domain/exec_machine.py').read_bytes()
old_bindings=bindings(old_machine);new_bindings=bindings(new_machine);olddefs=funcs(old_machine);newdefs=funcs(new_machine)
patch=(cache/'review-findings/test-only/test-only.patch').read_text();testready=json.loads((cache/'review-findings/test-only/source-ready.json').read_text());preservation={}
for path in ['tests/unit/execution/test_intent_table.py','tests/unit/execution/test_trade_table.py','tests/unit/execution/test_plan.py']:
    before=apply_section((cache/'after'/path).read_bytes(),patch,path)
    assert hashlib.sha256(before).hexdigest()==testready['all_OWN6_current_sha256'][path],(path,hashlib.sha256(before).hexdigest())
    old=funcs(before);new=funcs((root/path).read_bytes())
    preservation[path]={'all_prior_definitions_exist':set(old)<=set(new),'all_prior_assert_ASTs_and_order_exact':all(assertions(v)==assertions(new[k]) for k,v in old.items()),'changed_prior_functions':[k for k,v in old.items() if norm(v)!=norm(new[k])],'new_functions':sorted(set(new)-set(old)),'entire_byte_exact':before==(root/path).read_bytes(),'prior_assert_count':sum(len(assertions(n)) for n in old.values())}
oldprops=(cache/'before/tests/unit/execution/test_oms_properties.py').read_bytes();props=(root/'tests/unit/execution/test_oms_properties.py').read_bytes()
pins={p:{'expected':s,'actual':sha(root/p),'match':sha(root/p)==s} for p,s in ready['all_OWN6_current_sha256'].items()}
proof={'schema':'E2-producer-repair-independent-resolution-r1','created_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'reviewer':'Codex /root/e2_integrated_review','status':'CHANGES_REQUIRED_NEW_F3_ENTRY_BINDING_RESIDUAL','source_ready_sha256':sha(packet/'source-ready.json'),'owned6_actual_pins':pins,'old_namespace':{'baseline_sha256':hashlib.sha256(old_machine).hexdigest(),'old_binding_count':len(old_bindings),'all_old_binding_origin_statement_and_multiplicity_exact':all(new_bindings.get(k)==v for k,v in old_bindings.items()),'old_definition_count':len(olddefs),'all_old_definition_ASTs_exact':all(norm(v)==norm(newdefs[k]) for k,v in olddefs.items()),'old_docstring_exact':ast.get_docstring(ast.parse(old_machine))==ast.get_docstring(ast.parse(new_machine))},'test_preservation_from_reconstructed_testonly_e8d':preservation,'old_properties':{'whole_frozen_c55_exact':hashlib.sha256(props).hexdigest()=='c55bdd2275f068b891c23319edb5695a427d84ac2142e2e0f4fe365a2bc57421','old12137_prefix_exact':props[:len(oldprops)]==oldprops,'prefix_sha256':hashlib.sha256(oldprops).hexdigest()},'original_five_source_resolution':{'F1':'CLOSED source: exact identity repeats count once; conflicting by-id/by-client rows fail query join to UNKNOWN; distinct real stops retain summed cover.','F2':'CLOSED source: nonflat join direction checked against immutable entry_side; opposite becomesUNKNOWN. Planner independently rejects opposite/flat and opposite-side fills.','F3_original_algo_witness':'CLOSED source: reducing verdict authorizes only _safety_request, and effect/management kind cannot change at recheck. However see newly discovered entry-binding residual.','F4':'CLOSED source: executable quote only for MARKET/IOC/FOK; GTC waits; GTX strictly noncrossing both sides/equality refused; no approved price mutation.','F5':'CLOSED source: UNKNOWN/UNCERTAIN/ADJUST branches clear old verification and retain deadline; fresh native join alone writes current proof.'},'new_blocker':{'id':'F3-R1','priority':'P1','file':'src/trader_domain/exec_machine.py','line':2015,'summary':'The new entry-approval authorization branch accepts unbounded native MARKET or worse-priced LIMIT requests under a sealed approved LIMIT.','source_path':'_intent_request_authorized checks OrderRequest, management None, reduce_onlyFalse, side and quantity only; it never binds actualorder_type/price to approval/provenance.','native_DTO_witness_not_run':'Take tx.request; model_copy(order_type=OrderKind.MARKET,price=None,tif=None,good_till_date_ms=None), then strict OrderRequest.model_validate. Same intent/scope/key/side/qty/envelope/recheck still passes this helper and DISPATCH_RECORDED. A BUY LIMIT price>approval.entry_price or SELL price<approval.entry_price similarly passes.','authority':'P5PlanE2/P5-04/AMEND4E2 LIMIT-priced risk-increasing plans at approved worst price or better; immutable approval cannot be bypassed after planning.','required':'Bind entry request kind/capped LIMIT and one-sided approved price/provenance before dispatch. Preserve the sealed approved body. Add native MARKET and worse-price negative controls with ordinary/better-price positive controls. ROOT native only.'},'approved_GTX_fixture_review':'Only BUY best_opposite moves one native tick farther for GTX; same sealed approved price/side/qty and same assertions, GTC input untouched. New four equality/crossing BUY/SELL native controls have valid sealed side/stop/provenance/liquidation and literal refusal oracle.','baseline21':'ROOT actual622fe921:10PASS+11CALLAssertionFAIL0errorSkip; retained, not rerun here','native':0,'product_imports':0,'source_Git_docs_changes':0,'old201_replayed':False,'phase_acceptance':False,'next':'ROOT/author resolve newly found entry request-shape/price binding; re-freeze and run affected3 native tests then required4properties/timing/8fault/gate. No acceptance from source review.'}
assert all(x['match'] for x in pins.values())
assert proof['old_namespace']['all_old_binding_origin_statement_and_multiplicity_exact'] and proof['old_namespace']['all_old_definition_ASTs_exact']
assert all(p['all_prior_assert_ASTs_and_order_exact'] for p in preservation.values())
assert preservation['tests/unit/execution/test_plan.py']['changed_prior_functions']==['test_post_only_is_never_coerced_to_gtd']
p=out/'producer-repair-review-r1.json';p.write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'source_ready_sha256':proof['source_ready_sha256'],'review_sha256':sha(p),'status':proof['status'],'old_namespace':proof['old_namespace'],'test_preservation':preservation},indent=2))
