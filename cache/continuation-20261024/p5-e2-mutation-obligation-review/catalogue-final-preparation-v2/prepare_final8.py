"""Static cache-only source/oracle binding; never imports product or launches tests."""
from pathlib import Path
import ast
import copy
import difflib
import hashlib
import json

B=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024')
U=B/'p5-e2-mutation-obligation-review'
D=U/'catalogue-final-preparation-v2'
A=B/'linux-archives/P5-E2-F3-ENTRY-BOUNDARY-REPAIRED-SOURCE'
S=A/'source'
h=lambda raw:hashlib.sha256(raw).hexdigest()
sha=lambda p:h(Path(p).read_bytes())
ah=lambda n:h(ast.dump(n,include_attributes=False).encode())
M=json.loads((A/'manifest.json').read_text(encoding='utf-8'))
req=json.loads((U/'requirements-proposal-v2.json').read_text(encoding='utf-8'))
adopt=json.loads((U/'ROOT-adoption.json').read_text(encoding='utf-8'))
cold=json.loads((U/'normal5-preparation/catalogue-proposed5.json').read_text(encoding='utf-8'))
assert M['head']=='d91221130434f7ce676316f9c7da74e4b068b59a' and len(M['files'])==1335
assert sha(A/'source.zip')==M['archive_sha256']=='37089dfd44d0384956a57972f0bf8881463a8bd5e7afcecb0fb33e9e1c06c1ac'
assert all(sha(S/p)==pin for p,pin in M['files'].items())
assert sha(U/'requirements-proposal-v2.json')=='bddb4a5716204c3371282935f2b6bc20587d7ea76c7ed81a2fc9298b27e6c30e'
assert sha(U/'ROOT-adoption.json')=='e533a2cfff7929eb360f2b5e93929f226e7896e61c855ea4a418f35af6c9fe78'
assert sha(U/'normal5-preparation/catalogue-proposed5.json')=='959232ccd58d9134b3883e95867403bb765726bf20e4fbe9e283e18c45c55890'


def save(path,value):
    raw=(json.dumps(value,indent=2,sort_keys=True)+'\n').encode()
    if path.exists():
        assert path.read_bytes()==raw, f'immutable prior output differs: {path}'
    else:
        path.write_bytes(raw)


def defined_name(n):
    if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
        return n.name
    if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name):
        return n.target.id
    if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name):
        return n.targets[0].id
    return None


def node(raw,name):
    found=[n for n in ast.parse(raw).body if defined_name(n)==name]
    assert len(found)==1,(name,len(found))
    return found[0]


def change(raw,scope,old,new):
    text=raw.decode('utf-8')
    assert '\r' not in text
    first,end=0,len(text)
    if scope is not None:
        n=node(text,scope)
        lines=text.splitlines(keepends=True)
        start=min([n.lineno,*[d.lineno for d in getattr(n,'decorator_list',[])]])
        first=sum(map(len,lines[:start-1]))
        end=sum(map(len,lines[:n.end_lineno]))
    part=text[first:end]
    assert part.count(old)==1,(scope,part.count(old))
    position=first+part.index(old)
    changed=(text[:first]+part.replace(old,new,1)+text[end:]).encode()
    # A deletion has no unique textual inverse. Use the exact pinned replacement
    # span for the independent byte inverse; native restoration uses full backups.
    changed_text=changed.decode()
    assert changed_text[position:position+len(new)]==new
    assert (changed_text[:position]+old+changed_text[position+len(new):]).encode()==raw
    return changed,position


machine='src/trader_domain/exec_machine.py'
planner='src/trader_domain/exec_plan.py'
table='tests/unit/execution/test_order_table.py'
intent='tests/unit/execution/test_intent_table.py'
plantest='tests/unit/execution/test_plan.py'
raws={p:(S/p).read_bytes() for p in (machine,planner)}
assert h(raws[machine])=='5c4344154c974ed991bf606c9051d8034b6e81a3e89fc360dd28ee50b4ae1c06'
assert h(raws[planner])=='da4531462ba388cfb07c981339b5371674bedc266eecffc6995e250144ab649e'
assert sha(S/table)=='8e039e6511fc0ce508cb032f01fa36233484f5f7462d5211d1e026bdb30af380'
normal_names=[
    'test_native_zero_fill_terminal_is_not_reopened_by_new_zero_fill',
    'test_fresh_native_partial_query_cannot_lower_cumulative_two_to_one',
    'test_q_r_s_priority_applies_at_equal_native_order_time',
    'test_o15_unknown_native_enum_is_unknown_not_success',
    'test_matching_own_all_orders_row_refutes_an_otherwise_complete_absence',
]
control_names=[
    ['test_o18_late_absent_order_is_adopted_protected_and_incident_marked'],
    ['test_o5_o6_fills_are_cumulative_and_protection_uses_only_the_new_delta'],
    ['test_o4_native_new_acknowledges_but_does_not_fill'],
    ['test_o4_native_new_acknowledges_but_does_not_fill'],
    [],
]
specs=[dict(
    id='E2-KNOWN-GTX-AS-GTD',path=planner,scope='_entry_tif',
    old='            return Tif.GTX, None, facts.now_mono_ns + facts.gtx_ttl_s * _NS\n',
    new='            return Tif.GTD, (facts.now_utc_ns // _NS + facts.gtd_s) * 1000, None\n',
    testfile=plantest,test='test_post_only_is_never_coerced_to_gtd',controls=[],
)]
for i,c in enumerate(cold['rows']):
    t=c['target']
    assert ah(node(raws[machine].decode(),t['node']))==t['before_node_AST_sha256']
    after=t['after_fragment']
    if i==0:
        after=('    if order.state in {OrderState.CANCELED, OrderState.EXPIRED}:\n'
               '        return _remember(order, evidence, native, candidate, quantity), effects\n'
               +t['before_fragment'])
    specs.append(dict(id=c['id'],path=machine,scope=t['node'],old=t['before_fragment'],new=after,
                      testfile=table,test=normal_names[i],controls=[(table,n) for n in control_names[i]]))
specs.extend([
    dict(id='NEW-E2-CF-06-APPROVED-BODY-REWRITE',path=machine,scope='_intent_decision',
         old='    if record.state is not IntentState.RECEIVED:\n',
         new='    if record.state not in {IntentState.RECEIVED, IntentState.APPROVED}:\n',
         testfile=intent,test='test_approved_and_dispatched_never_accept_a_revised_payload',
         controls=[(intent,'test_received_approval_is_native_and_dispatched_once_after_tx1')]),
    dict(id='NEW-E2-CF-07-DUPLICATE-DISPATCH-AUTHORIZATION',path=machine,scope='_intent_dispatch',
         old='        if record.state is IntentState.DISPATCHED or record.state in _INTENT_TERMINAL:\n            return record, (RiskCode.DUPLICATE_INTENT,)\n',
         new='        if record.state is IntentState.DISPATCHED and record.request == evidence.request:\n            return record, (IntentEffectKind.DISPATCH_RECORDED,)\n        if record.state is IntentState.DISPATCHED or record.state in _INTENT_TERMINAL:\n            return record, (RiskCode.DUPLICATE_INTENT,)\n',
         testfile=intent,test='test_received_approval_is_native_and_dispatched_once_after_tx1',
         controls=[(intent,'test_approved_and_dispatched_never_accept_a_revised_payload')]),
])
assert [s['id'] for s in specs]==adopt['current_minimum']==[r['id'] for r in req['proposed_requirements']]
markers=[['GTX'],['ACKED'],['cumulative_quantity',"Decimal('1')"],['ACKED'],['UNKNOWN'],['UNKNOWN','ABSENT'],['approval'],['DUPLICATE_INTENT','DISPATCH_RECORDED']]
assertion_texts=[
    'result.request.tif is Tif.GTX',
    'changed.state.value == expected_terminal',
    'changed.cumulative_quantity == D(2)',
    'changed.state is S.ACKED',
    None,
    'changed.state is S.UNKNOWN',
    'changed == own',
    'effects == (RiskCode.DUPLICATE_INTENT,)',
]
reasoning=[
    'Supported USD-M GTX fixture: post_only_tif GTX, gtd true, gtd_s900, noncrossing quote. Mutant produces native-valid GTD/goodTillDate/no cancel due. Assert135 rejects TIF coercion; same function GTC branch is positive GTD/>600s control. No COIN-M/setup refusal counts.',
    'Newer matching native QUERY NEW,z0 after CANCELED/EXPIRED,z0 is adopted directly through unchanged _remember as ACKED,z0, valid under unchanged OrderRecord. Assert1060 rejects terminal-state regression before any INCIDENT check. ABSENT late adoption and FILLED/REJECTED retention remain unchanged.',
    'Native QUERY PARTIAL2 then fresh QUERY PARTIAL1 remains within settle. Mutated _fills chooses1 and negative PROTECT_FILL data; existing conflict path retains PARTIAL with quantity1, constructor-valid. First state check passes; retained quantity==2 assertion fails directly. Existing2->3 positive delta control remains selected.',
    'Frozen equal-time native pairs include actual QUERY>STREAM with valid identity/time. Comparator inversion stops holding weaker STREAM CANCELED,z0; no quantity/PARTIAL conflict applies, so unchanged _remember adopts CANCELED,z0 and ACKED assertion541 fails. Manual cause audit must include Q>S, without guessed collected parameter IDs.',
    'Actual native UNKNOWN maps to ACKED,z0; unchanged record constructor accepts it. Independent UNKNOWN assertion fails before freeze-effect check. Native known NEW acknowledgement control remains selected.',
    'Literal first proves all-facts native absence gives ABSENT, then changes only all_orders to a strict own VenueOrder with same client/order identity. Removing only allOrders content check leaves all other read/trust/position checks intact and yields valid ABSENT,z0; UNKNOWN assertion rejects exact missing crosscheck.',
    'Already APPROVED record receives later native decision body resealed at quantity0.001. Existing fixtures have step0.001, no take profits and close-position stop; same verdict hash/id/book/key/family, native valid. Widening only RECEIVED guard to APPROVED installs revised body; changed==own assertion86 rejects it. This is late valid decision/no-op input on APPROVED, not a claimed APPROVED->DISPATCHED body transition. ROOT must qualify against adopted immutability law.',
    'First tx1 evidence records one full DispatchKey PRIMARY/attempt0/slice0 and emits DISPATCH_RECORDED. Repeating identical request/key emits a second non-idempotent DISPATCH_RECORDED via faulty branch, while valid record is unchanged. Duplicate==sent still holds; effect==DUPLICATE_INTENT assertion77 rejects it. Pure table effect only, not an observed network send; ROOT must qualify authorization-effect meaning.',
]
(D/'candidates').mkdir(exist_ok=True)
rows=[]
proofrows=[]
for i,s in enumerate(specs):
    raw=raws[s['path']]
    scope=node(raw.decode(),s['scope'])
    apply_scope=None if isinstance(scope,(ast.Assign,ast.AnnAssign)) else s['scope']
    changed,position=change(raw,apply_scope,s['old'],s['new'])
    assert raw!=changed
    candidate_ast=ast.parse(changed)
    compile(changed,s['path'],'exec',dont_inherit=True)
    inverse=copy.deepcopy(candidate_ast)
    for j,n in enumerate(inverse.body):
        if defined_name(n)==s['scope']:
            inverse.body[j]=copy.deepcopy(scope)
    assert ast.dump(inverse,include_attributes=False)==ast.dump(ast.parse(raw),include_attributes=False)
    cp=D/'candidates'/(s['id'].lower()+'.py')
    patch=D/'candidates'/(s['id'].lower()+'.diff')
    diff=''.join(difflib.unified_diff(raw.decode().splitlines(keepends=True),changed.decode().splitlines(keepends=True),fromfile='a/'+s['path'],tofile='b/'+s['path'],n=4)).encode()
    for path,value in ((cp,changed),(patch,diff)):
        if path.exists():
            assert path.read_bytes()==value,'preserved partial preparation differs'
        else:
            path.write_bytes(value)
    bindings=[]
    for file,name in [(s['testfile'],s['test']),*s['controls']]:
        traw=(S/file).read_bytes()
        fn=node(traw.decode(),name)
        assert isinstance(fn,ast.FunctionDef)
        bindings.append(dict(selector=file+'::'+name,file_sha256=h(traw),function_AST_sha256=ah(fn)))
    fn=node((S/s['testfile']).read_text(encoding='utf-8'),s['test'])
    asserts=[n for n in ast.walk(fn) if isinstance(n,ast.Assert) and ((assertion_texts[i] is not None and ast.unparse(n.test)==assertion_texts[i]) or (assertion_texts[i] is None and 'S.UNKNOWN' in ast.unparse(n.test)))]
    assert len(asserts)==1,(s['id'],[ast.unparse(n.test) for n in asserts])
    assertion=asserts[0]
    requirement=req['proposed_requirements'][i]
    row=dict(
        id=s['id'],origin=dict(task='P5-E2',id=s['id'],catalogue=str(U/'requirements-proposal-v2.json'),sha256=sha(U/'requirements-proposal-v2.json'),row_index=i),
        description=requirement['fault'],requirement=requirement['oracle_requirement'],
        disposition='Explicit ROOT-adopted requirement; final-source candidate only. No alias to original UNKNOWN IDs; no source/native acceptance until independent ROOT review and actual causal trial.',
        path=s['path'],base_sha256=h(raw),application=dict(kind='scoped_replace',scope=apply_scope,old=s['old'],new=s['new'],expected_matches=1),
        target_kind='python_module',status='READY',source_scope=s['scope'],source_scope_AST_sha256=ah(scope),candidate_mutant_sha256=h(changed),
        tests=[b['selector'] for b in bindings],primary_nodes=[bindings[0]['selector']],oracle_bindings=bindings,
        expected_assertion=dict(any_message_contains=markers[i]),recheck_restored=True,
        source_qualified_expected_causality_not_observed=reasoning[i],
        designated_assertion=dict(file=s['testfile'],line=assertion.lineno,statement=ast.unparse(assertion.test),manual_source_cause_review_required=True),
        candidate_file=str(cp),candidate_patch=str(patch),candidate_patch_sha256=sha(patch),accepted_or_released=False,native_runs=0,kill_credit=0,
    )
    rows.append(row)
    proofrows.append(dict(id=s['id'],base=h(raw),candidate=h(changed),scope=s['scope'],scope_AST_before=ah(scope),scope_AST_after=ah(node(changed.decode(),s['scope'])),whole_other_AST_exact_by_inverse=True,whole_bytes_restored_by_pinned_replacement_span=True,replacement_character_offset=position,candidate_syntax_compile_only=True,candidate_file_bytes=len(changed),designated_assertion=row['designated_assertion'],oracle_bindings=bindings))
assert len({(r['path'],r['candidate_mutant_sha256']) for r in rows})==8
helpers={}
for name,expected in cold['existing_oracle_helpers_AST_sha256'].items():
    actual=ah(node((S/table).read_text(encoding='utf-8'),name))
    assert actual==expected
    helpers[name]=actual
support=[machine,planner,table,intent,plantest,'tests/unit/risk/support.py','src/trader_domain/exec_ids.py','src/trader_domain/risk_verdict.py','src/trader_domain/venue_models.py','src/trader_domain/outcomes.py','src/trader_domain/user_events.py','requirements.lock','requirements-dev.lock','scripts/linux_gate.py','scripts/linux-runner.Dockerfile']
qualifications=[
    'CF06 is late valid IntentDecisionEvidence on an already APPROVED native record; frozen-body witness, not a claimed legal APPROVED->DISPATCHED payload rewrite.',
    'CF07 repeats DISPATCH_RECORDED intent-table effect for identical request/full DispatchKey. No actual send claim; ROOT must qualify authorization-effect semantics before release.',
    'CF03 actual failed native cases must include QUERY>STREAM; full3-param function selected without guessed collected parameter IDs.',
    'CF01 direct complete-adoption payload reaches ACKED,z0 and first terminal-state assert. Old9592 remains historical, not disproven or relabelled.',
]
cat=dict(schema='e2-final-eight-source-bound-catalogue-v1',source_head=M['head'],source_manifest_sha256=sha(A/'manifest.json'),source_archive_sha256=M['archive_sha256'],archive=str(A),source_file_count=1335,adoption_sha256=sha(U/'ROOT-adoption.json'),adopted_requirements_sha256=sha(U/'requirements-proposal-v2.json'),mutations=rows,historical_original_ID_disposition=req['original_ID_disposition'],historical_opaque_ids_recovered_or_aliased=False,support_source_sha256={p:M['files'][p] for p in support},old8_normal_oracle_helpers_AST_qualified=helpers,ROOT_review_qualifications=qualifications,source_qualification_only=True,independent_catalogue_review_closed=False,native_execution_authorized=False,native_runs=0,accepted_kill_credit=0,full_E2_or_Phase5_accepted=False)
save(D/'catalogue-final8.json',cat)
proof=dict(schema=1,status='FINAL8_SOURCE_PREPARED_ROOT_INDEPENDENT_REVIEW_PENDING',catalogue_sha256=sha(D/'catalogue-final8.json'),source_head=M['head'],source_manifest_sha256=sha(A/'manifest.json'),source_archive_sha256=sha(A/'source.zip'),all1335_source_hashes_verified=True,source_files_touched=0,native_product_imports_Git_docs_tests_runs=0,kill_credit=0,full_candidates=proofrows,eight_distinct_full_producer_candidates=True,old8_normal_oracle_helpers_AST_qualified=helpers,old_cold5_9592_immutable=True,CF01_reasoning_correction='Earlier speculation that old bypass could fail only INCIDENT was incorrect: _conflict is quantity-decrease/PARTIAL->ACKED, not arbitrary state difference. ROOT accepted explicit direct-adoption V2; no defect/native outcome is attributed to9592.',preparation_attempt1='Static inverse check for deletion used empty-string count and stopped before final outputs; five identical partial cache candidates preserved/verified. Fixed span-based data inverse only; source/native edits or runs0.',remaining=['ROOT full8 independent source/oracle/cause review','Actual final-source functional baseline and rebind if source changes','ROOT accepted E0/image/source/review release and unchanged campaign prepare','Only then targeted actual causal trials and manual cause audit'])
save(D/'source-proof.json',proof)
ready=dict(schema=1,status='FINAL8_READY_FOR_ROOT_REVIEW_NOT_CAMPAIGN_RELEASE',source=M['head'],archive=str(A),catalogue=str(D/'catalogue-final8.json'),catalogue_sha256=sha(D/'catalogue-final8.json'),proof_sha256=sha(D/'source-proof.json'),claim_sha256=sha(D/'claim.json'),candidate_count=8,native_runs=0,kill_credit=0,ROOT_review_qualifications=qualifications,source_mutations=0,whole_E2_or_phase_accepted=False)
save(D/'source-ready.json',ready)
print(json.dumps(dict(ready_sha256=sha(D/'source-ready.json'),catalogue_sha256=sha(D/'catalogue-final8.json'),proof_sha256=sha(D/'source-proof.json'),source=M['head'],candidates=8,native_runs=0,kill_credit=0)))
