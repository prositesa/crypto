import ast, collections, hashlib, json, pathlib, datetime
root=pathlib.Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/codex-p5-e2-order-state');cache=pathlib.Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/p5-e2-intent-trade-plan');packet=cache/'review-findings/f3-entry-boundary';out=cache/'integrated-review'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def norm(n):return ast.dump(n,include_attributes=False)
def defs(p):return {n.name:n for n in ast.parse(p.read_bytes()).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
def names(t):
    if isinstance(t,ast.Name):return [t.id]
    if isinstance(t,(ast.Tuple,ast.List)):return [x for n in t.elts for x in names(n)]
    return []
def bindings(p):
    result=collections.defaultdict(list)
    for n in ast.parse(p.read_bytes()).body:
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
actualready=packet/'test-only/actual-source-ready.json';pr=packet/'producer-proposal/source-ready.json';prop=packet/'producer-proposal/after/src/trader_domain/exec_machine.py'
ar=json.loads(actualready.read_text());pready=json.loads(pr.read_text());mapping=json.loads((packet/'primary-conversion.json').read_text());oldtest=defs(packet/'before/tests/unit/execution/test_intent_table.py');newtest=defs(root/ar['test_path'])
newcases={}
for name,n in newtest.items():
    if name in oldtest or not name.startswith('test_'):continue
    count=1
    for d in n.decorator_list:
        if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize':count*=len(d.args[1].elts)
    newcases[name]=count
oldbase=cache/'before/src/trader_domain/exec_machine.py';oldbind=bindings(oldbase);newbind=bindings(prop);olddefs=defs(oldbase);propdefs=defs(prop);currentdefs=defs(root/'src/trader_domain/exec_machine.py')
actualpins={ar['test_path']:{'expected':ar['actual_test_sha256'],'actual':sha(root/ar['test_path'])}}
actualpins.update({p:{'expected':s,'actual':sha(root/p)} for p,s in ar['held_other5_sha256'].items()})
primarypins={p:{'expected':s,'actual':sha((root/p) if not p.startswith('.cache/') else pathlib.Path('C:/Users/NSDAA/CRYPTO')/p)} for p,s in mapping['primary_sha256'].items()}
proof={'schema':'E2-F3-entry-boundary-independent-review-r1','created_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'reviewer':'Codex /root/e2_integrated_review','status':'TEST_ONLY_SOURCE_CLOSED_PROPOSAL_CHANGES_REQUIRED_F3_OPEN','actual_test_source_ready_sha256':sha(actualready),'producer_proposal_ready_sha256':sha(pr),'producer_proposal_sha256':sha(prop),'primary_mapping_sha256':sha(packet/'primary-conversion.json'),'actual_pins':actualpins,'primary_pins':primarypins,'test_preservation':{'all_old_functions_AST_exact':all(norm(v)==norm(newtest[k]) for k,v in oldtest.items()),'all_old_assert_AST_sequences_exact':all([norm(x) for x in ast.walk(v) if isinstance(x,ast.Assert)]==[norm(x) for x in ast.walk(newtest[k]) if isinstance(x,ast.Assert)] for k,v in oldtest.items()),'old_top_level_def_count':len(oldtest),'new_functions':sorted(set(newtest)-set(oldtest)),'source_new_case_counts':newcases,'actual_native_runs_by_reviewer':0,'old71_replayed':False},'native_fixture_disposition':'CLOSED source only: three negative requests start from actual plan_dispatch then strict native OrderRequest validation; MARKET drops price/TIF/GTD legally, worse BUY/SELL moves one native tick in the wrong direction. Sealed side/stop/provenance/liquidation, approval/verdict identities and dispatch UTC are coherent. Four native planner TIF positives use actual IOC/FOK/GTC->GTD/GTX output, noncrossing GTX input and same valid approval UTC. No fake verifier or sender.','primary_conversion_disposition':'Confirmed actual P4 risk_evaluate2987-3005 and3856-3869 emits sealed pricedLIMIT and absent original TIF->IOC, including original MARKET; risk_verify2051-2069 independently requiresLIMIT and checks original MARKET lot/cap. Legacy unpriced MARKET cannot carry guard provenance and the proposal refuses it; no invented cap/authority.','proposal_source_closures':{'kind_price':'The proposal requires actual approval/request LIMIT, nonnull approved/request price and one-sided price no worse than approved. Approved provenance itself binds worst price.','envelope':'All14 GateEnvelope fields are compared against sealed provenance/settings: origin/effect/reference/authority ref+kind/declaredstop/worstprice/leverage/margintype/ceiling/guardhash/seq/markevent/bracket. No caller-verified authority flag.','GTD_time':'Checks native goodTillDate strictly beyond supplied dispatch UTC+600s; no wallclock invented.','GTX_COINM':'GTX retains nativeGTX, COIN_M refuses both resting mappings, IOC/FOK retain themselves. GuardTTL execution remains later runtime scope.'},'proposal_namespace':{'old_binding_count':len(oldbind),'old133_semantic_binding_and_multiplicity_exact':all(newbind.get(k)==v for k,v in oldbind.items()),'old_definition_count':len(olddefs),'old87_defs_AST_exact':all(norm(v)==norm(propdefs[k]) for k,v in olddefs.items()),'changed_current_existing_handlers':[k for k,v in currentdefs.items() if norm(v)!=norm(propdefs[k])],'added_helpers':sorted(set(propdefs)-set(currentdefs))},'proposal_blocker':{'id':'F3-TIF-R1','priority':'P1','file':'producer-proposal/after/src/trader_domain/exec_machine.py','line':2044,'title':'GTC-to-GTD mapping escapes the documented USD-M scope','details':'_approved_entry_tif_matches maps every GTC approval toGTD and excludes onlyCOIN_M. A native BYBIT/OKX/KRAKEN approvalGTC with futureGTD request passes this TIF branch without an adopted venue mapping. P5PlanC13line173 namesUSD_M only; ROOT task explicitly requiresUSD_M-only mapping.','required':'Refuse expectedGTD unless approval.venue isContractVenue.USD_M, or consume a precise separately adopted venue mapping; do not invent genericGTD. PreserveIOC/FOK, nativeGTX andCOIN_M refusal.','native_run':False},'source_edits':0,'Git_docs_edits':0,'native_product_imports':0,'producer_proposal_applied':False,'F3_closed':False,'whole_E2_acceptance':False,'next':'ROOT runs frozen actual7 baseline; author fixes proposalTIF scope; independently qualify revised proposal; ROOT release/apply exact producer and run native current regressions before any F3closure. Preserveold71/no replay.'}
assert proof['actual_test_source_ready_sha256'].startswith('dd8ed75f')
assert proof['producer_proposal_ready_sha256'].startswith('10153049') and proof['producer_proposal_sha256'].startswith('f4c1e49b')
assert all(p['expected']==p['actual'] for p in actualpins.values()) and all(p['expected']==p['actual'] for p in primarypins.values())
assert proof['test_preservation']['all_old_functions_AST_exact'] and sum(newcases.values())==7
assert proof['proposal_namespace']['old133_semantic_binding_and_multiplicity_exact'] and proof['proposal_namespace']['old87_defs_AST_exact']
p=out/'f3-entry-boundary-review-r1.json';p.write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'review_sha256':sha(p),'status':proof['status'],'new7':newcases,'namespace':proof['proposal_namespace'],'all_actual_primary_pins_match':True},indent=2))
