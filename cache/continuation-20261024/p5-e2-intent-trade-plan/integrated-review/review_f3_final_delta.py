import ast, collections, hashlib, json, pathlib, datetime
root=pathlib.Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/codex-p5-e2-order-state');cache=pathlib.Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/p5-e2-intent-trade-plan');packet=cache/'review-findings/f3-entry-boundary/producer-v2';out=cache/'integrated-review'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def norm(n):return ast.dump(n,include_attributes=False)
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
def defs(p):return {n.name:n for n in ast.parse(p.read_bytes()).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
ready=json.loads((packet/'source-ready.json').read_text());actual=root/'src/trader_domain/exec_machine.py';proposal=cache/'review-findings/f3-entry-boundary/producer-proposal/after/src/trader_domain/exec_machine.py';oldbase=cache/'before/src/trader_domain/exec_machine.py'
oldbind,newbind=bindings(oldbase),bindings(actual);olddefs,newdefs=defs(oldbase),defs(actual);proposeddefs=defs(proposal)
table=next(n for n in ast.parse(actual.read_bytes()).body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='_ENTRY_RESTING_TIFS')
actualtable={k.attr:[x.attr for x in v.args[0].elts] if v.args else [] for k,v in zip(table.value.keys,table.value.values)}
expected={'USD_M':{'GTD','GTX'},'COIN_M':set(),'BYBIT_LINEAR':{'GTX'},'OKX_SWAP':{'GTX'},'KRAKEN_PF':{'GTX'}}
venueclass=next(n for n in ast.parse((root/'src/trader_domain/contract_family.py').read_bytes()).body if isinstance(n,ast.ClassDef) and n.name=='ContractVenue')
venues={t.id for n in venueclass.body if isinstance(n,ast.Assign) for t in n.targets if isinstance(t,ast.Name) and not t.id.startswith('_')}
pins={p:{'expected':s,'actual':sha(root/p),'match':s==sha(root/p)} for p,s in ready['all_OWN6_source_sha256'].items()}
proof={'schema':'E2-F3-final-source-delta-independent-review-v2','created_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'reviewer':'Codex /root/e2_integrated_review','status':'SOURCE_DELTA_CLOSED_NATIVE_TERMINAL_PENDING','ready_sha256':sha(packet/'source-ready.json'),'actual_OWN6_pins':pins,'reviewed_source_pin':sha(actual),'prior_review_sha256':sha(out/'f3-entry-boundary-review-r1.json'),'source_delta_from_reviewed_proposal':{'proposal_pin':sha(proposal),'changed_prior_function_ASTs':[k for k,v in proposeddefs.items() if norm(v)!=norm(newdefs[k])],'additional_top_level_names':sorted(set(newbind)-set(bindings(proposal))),'resting_TIF_table':actualtable,'all_five_native_segments_covered':set(actualtable)==venues,'table_matches_explicit_adopted_policy':all(set(actualtable[k])==v for k,v in expected.items()),'GTD_only_USD_M':{k for k,v in actualtable.items() if 'GTD' in v}=={'USD_M'},'COIN_M_resting_refused':actualtable['COIN_M']==[],'binary_segment_fallback':False},'resolution':{'F3_R1_kind_price':'CLOSED source: priced sealedLIMIT approval and nativeLIMIT request required; BUY requestprice<=sealed approvalentryprice, SELL>=sealed approvalentryprice; no invented cap or payload rewrite.','F3_TIF_R1':'CLOSED source: totalfive-native-segment table restrictsGTD toUSD_M, COIN_M has no restingTIF; unchangedIOC/FOK/GTX mapping. ExplicitGTD deadline remains>dispatchUTC+600s.','envelope':'Prior reviewed full14field binding applied exactly: origin/effect/authority/citations/settings equal sealed source. Only TIFhelper AST differs from the reviewed proposal.','scope':'No new grant, price adjustment, runtimeTTL simulation, signing, sender or fakeverified flag.'},'preservation':{'old133_binding_origin_statement_multiplicity_exact':len(oldbind)==133 and all(newbind.get(k)==v for k,v in oldbind.items()),'old87_def_ASTs_exact':len(olddefs)==87 and all(norm(v)==norm(newdefs[k]) for k,v in olddefs.items()),'old_module_docstring_exact':ast.get_docstring(ast.parse(oldbase.read_bytes()))==ast.get_docstring(ast.parse(actual.read_bytes())),'other_five_whole_file_pins_exact':all(v['match'] for k,v in pins.items() if k!='src/trader_domain/exec_machine.py'),'old14_and_new7_witness_assertions':'Preserved through held whole-file c249/71a7/cea549 pins from earlier independent source reviews.','property_whole_c55_exact':sha(root/'tests/unit/execution/test_oms_properties.py')=='c55bdd2275f068b891c23319edb5695a427d84ac2142e2e0f4fe365a2bc57421'},'ROOT_frozen_run_identity_reported':{'source':'d91221130434f7ce676316f9c7da74e4b068b59a','manifest_pin_count':1335,'ZIP_prefix':'37089dfd','label':'P5-E2-F3-ENTRY-BOUNDARY-REPAIRED-SOURCE','qualified_here':'OWN6 actual source pins, not independently claiming fullarchive/native acceptance'},'baseline_retained_ROOT_verified':'3CALLAssertionFAIL+4PASS rawd6d7de2c; original71 not replayed here','native_result':'ROOT affected intentfile currentlyRUNNING session65488; no terminal result supplied to reviewer yet','native_runs_by_reviewer':0,'product_imports':0,'source_Git_docs_changes':0,'F3_full_native_closure':False,'whole_E2_phase_acceptance':False,'findings':[],'next':'ROOT supplies actual same-source terminal intentfile result. Reviewer then records bounded native closure without inventingPASS/replaying71. Requiredproperties/timing/causalcampaign/gate remain separate.'}
assert proof['ready_sha256']=='0cc8d4c4a31676833239797d13b99ac534eba1e4f488c4945e38113d400db7b8'
assert all(v['match'] for v in pins.values()) and proof['reviewed_source_pin'].startswith('5c434415')
assert proof['source_delta_from_reviewed_proposal']['changed_prior_function_ASTs']==['_approved_entry_tif_matches']
assert proof['source_delta_from_reviewed_proposal']['all_five_native_segments_covered'] and proof['source_delta_from_reviewed_proposal']['table_matches_explicit_adopted_policy']
assert proof['preservation']['old133_binding_origin_statement_multiplicity_exact'] and proof['preservation']['old87_def_ASTs_exact']
p=out/'f3-final-source-delta-v2.json';p.write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'review_sha256':sha(p),'status':proof['status'],'ready':proof['ready_sha256'],'actualsource':proof['reviewed_source_pin'],'delta':proof['source_delta_from_reviewed_proposal'],'preservation':proof['preservation']},indent=2))
