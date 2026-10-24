"""Freeze only original rows367..467 after source/oracle reading; no project execution."""
import ast
from collections import Counter, defaultdict
from copy import deepcopy
import hashlib
import json
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
BASE = ROOT / '.cache/continuation-20261024'
PARENT = BASE / 'h4-execution/packs/r11-reviewed'
OUT = PARENT / 'extension-v5b'
ARCHIVE = BASE / 'linux-archives/P4-H4-041-BOUNDARY'
SOURCE = ARCHIVE / 'source'
HEAD = 'cef0f2a9ab1b2dae56a2bbc97db867409796cc79'

def digest(data):
    return hashlib.sha256(data).hexdigest()

def sha(path):
    return digest(path.read_bytes())

def read(path):
    return json.loads(path.read_bytes())

def write(name, data):
    (OUT/name).write_text(json.dumps(data,indent=2,sort_keys=True)+'\n',encoding='utf-8')

selection = read(OUT/'selection.json')
notes = read(OUT/'manual-notes.json')
manifest = read(ARCHIVE/'manifest.json')
assert manifest['head'] == HEAD and len(manifest['files']) == 1257
assert selection['count'] == 101 and selection['indexes'] == list(range(367,468))
assert (selection['slice_start'],selection['slice_end_exclusive']) == (300,401)
assert all(sha(Path(path)) == pin for path,pin in selection['source_inputs_sha256'].items())
selected = selection['original_rows']
assert set(notes) == {r['origin']['id'] for r in selected} and len(notes) == 101

prior_pins = {}
for folder in ('extension-v2','extension-v3','extension-v4b'):
    final_path = PARENT/folder/'pack-finalization.json'
    final = read(final_path)
    for name,pin in final['files_sha256'].items():
        path = PARENT/folder/name
        assert sha(path) == pin
        prior_pins[str(path)] = pin
    prior_pins[str(final_path)] = sha(final_path)
v2 = read(PARENT/'extension-v2/catalogue.json')
v3 = read(PARENT/'extension-v3/catalogue.json')
covered = {r['origin']['id'] for r in v3['mutations']}
pending = sorted((r for r in v2['mutations'] if r.get('primary_causal_review',{}).get('status') == 'PENDING_NOT_REVIEWED' and r['origin']['id'] not in covered),key=lambda r:r['origin']['row_index'])
assert len(pending) == 401 and pending[300:401] == selected
assert not ({r['origin']['id'] for r in pending[200:300]} & set(notes))
legacy = selected[0]['legacy_table']
assert sha(Path(legacy['path'])) == legacy['sha256']
prior_pins[legacy['path']] = legacy['sha256']
cef_path = BASE/'h4-execution/packs/r11-explicit-fail/catalogue.json'
assert sha(cef_path) == 'a133d10e44d2031dc88a465b936f868e869c259be7757645515ced6d9abe39cd'
cef = read(cef_path)
assert cef['source_head'] == HEAD and cef['source_manifest_sha256'] == sha(ARCHIVE/'manifest.json')

texts,trees,source_pins = {},{},{}

def text(path):
    if path not in texts:
        raw = (SOURCE/path).read_bytes()
        pin = digest(raw)
        assert manifest['files'][path] == pin
        source_pins[path] = pin
        texts[path] = raw.decode('utf-8')
        trees[path] = ast.parse(texts[path],filename=path)
    return texts[path]

def definition(path,qualified):
    text(path)
    node = trees[path]
    for part in qualified.split('.'):
        found = [x for x in node.body if isinstance(x,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and x.name == part]
        if len(found) != 1:
            return None
        node = found[0]
    return node

def ref(path,qualified,selector=None):
    node = definition(path,qualified)
    assert node is not None, (path,qualified)
    contents = text(path)
    first = min([node.lineno,*[d.lineno for d in getattr(node,'decorator_list',[])]])
    segment = ''.join(contents.splitlines(keepends=True)[first-1:node.end_lineno])
    result = {'path':path,'qualified_name':qualified,'selector':selector,'file_sha256':source_pins[path],
              'first_line':first,'last_line':node.end_lineno,'definition_source_sha256':digest(segment.encode()),
              'definition_ast_sha256':digest(ast.dump(node,include_attributes=False).encode()),
              'decorators':[ast.get_source_segment(contents,d) for d in getattr(node,'decorator_list',[])],
              'assertions':[],'raises':[],'pytest_and_wait_calls':[]}
    for item in ast.walk(node):
        if not isinstance(item,(ast.Assert,ast.Raise,ast.Call)):
            continue
        value = {'line':item.lineno,'source':ast.get_source_segment(contents,item)}
        if isinstance(item,ast.Assert): result['assertions'].append(value)
        elif isinstance(item,ast.Raise): result['raises'].append(value)
        elif isinstance(item,ast.Call) and isinstance(item.func,ast.Attribute) and ((isinstance(item.func.value,ast.Name) and item.func.value.id=='pytest') or item.func.attr=='wait_for'):
            result['pytest_and_wait_calls'].append(value)
    return result

RESUME = 'src/trader/risk/resume.py'
STORE = 'src/trader/risk/memory_store.py'
PAPER = 'src/trader/risk/paper_leverage.py'
CTL = 'src/trader/admin/ctl/virtual_account.py'
INPUTS = 'src/trader/risk/inputs.py'
EVALUATE = 'src/trader_domain/risk_evaluate.py'
RESUME_TEST = 'tests/unit/risk/test_resume_app.py'
GUARD_TEST = 'tests/unit/risk/test_paper_guard_source.py'
WIRING = 'tests/unit/ctl/test_risk_engine_wiring.py'
E2E = 'tests/unit/ctl/test_paper_engine_end_to_end.py'
PROP = 'tests/unit/risk/test_engine_gate_properties.py'
GOLD = 'tests/unit/risk/test_engine_mutation_guards.py'
SHARED = {
    RESUME:['ResumeDriver._judge','ResumeDriver.resume','ResumeDriver._notify','ResumeDriver._publish','ResumeDriver._attempt','ResumeDriver._unaudited'],
    STORE:['_state_audit','_states','_trip_events','MemoryRiskRepository._write_tap','MemoryRiskRepository._tap_state_unit','MemoryRiskRepository.commit_state_events'],
    PAPER:['virtual_m_eff','PaperLeverageBound'],
    CTL:['_configured_model','_risk_integer','UnkeyedTerms','build_risk_engine','unkeyed_terms_from_settings','policy_terms_from_settings'],
    INPUTS:['_read_bound','PolicyTerms'],
    EVALUATE:['_EntryCase._guard_inputs','_EntryCase.answer','_EntryCase._protection_answer','_GateRun.run','_GateRun.authority','_GateRun.guard','evaluate','decide','_entry','_evaluate_increasing','GatePolicy','EvaluationPolicy'],
    'src/trader_domain/risk_verify.py':['_Check._authority'],
    'src/trader_domain/risk_inputs.py':['GuardLeverageBound'],
    'src/trader_domain/risk_book.py':['BookTerms'],
    RESUME_TEST:['Following','Conditions','Delay','RefusingSink','RefusingJournal','Rig','_rig','_owned','_at','_run','_act','_stamp','_stored','_held','_start','_observe','_stopped','_trip','_commit_observation','_assert_audited','_released','_engaged','_forged'],
    GUARD_TEST:['_ViewOnly','_LoggedBrackets','_LoggedClock','_ChangingView','_AnyTables','_synthetic','_signed','_source','_with_leverage'],
    WIRING:['_runtime','_settings','_rig','_rig_free_unkeyed','_d13_values'],
    E2E:['_engine','_btc_entry','_evaluate','_live_reservations','_committed','_g7_allows_one'],
    PROP:['Flaw','FlawedEntry','subsets','missing','malformed','one_part','unregistered','expired','scoped','out_of_scope','lab_assumed','flaws','flawed_entries','ai_entry','flawed'],
    GOLD:['_case','_authority_case','_assert_approved','_assert_refused','_scope'],
    'tests/unit/risk/support.py':['make_intent','intent_document'],
    'tests/unit/risk/fakes.py':['TapSpy'],
}
shared = [ref(path,name) for path,names in SHARED.items() for name in names]
rows,decisions,lineages,blockers = [],[],[],[]
primary_refs = {}
edit_aliases = defaultdict(list)
for old in selected:
    row = deepcopy(old)
    identity = row['origin']['id']
    manual = notes[identity]
    assert row['primary_causal_review']['status'] == 'PENDING_NOT_REVIEWED'
    contents = text(row['path'])
    assert source_pins[row['path']] == row['base_sha256']
    app = row['application']
    node = None if app['scope'] is None else definition(row['path'],app['scope'])
    assert app['scope'] is None or node is not None
    lines = contents.splitlines(keepends=True)
    first,last = (1,len(lines)) if node is None else (node.lineno,node.end_lineno)
    body = ''.join(lines[first-1:last])
    assert body.count(app['old']) == 1, identity
    changed_body = body.replace(app['old'],app['new'],1)
    changed = ''.join(lines[:first-1])+changed_body+''.join(lines[last:])
    candidate = digest(changed.encode())
    assert candidate == row['candidate_mutant_sha256'],identity
    assert row['current_static_edit_review']['status'] == 'EXACT_STATIC_EDIT_VALID_NOT_EXECUTED'
    lineages.append({'id':row['id'],'origin':row['origin'],'path':row['path'],'scope':app['scope'],
                     'base_sha256':source_pins[row['path']],'first_line':first,'last_line':last,
                     'physical_full_scope_sha256':digest(body.encode()),'original_old':app['old'],'original_new':app['new'],
                     'exact_current_anchor_matches':1,'mutated_full_scope_sha256':digest(changed_body.encode()),
                     'candidate_complete_target_sha256':candidate,'prior_static_edit_proof':row['current_static_edit_review'],
                     'fresh_compile_or_execution':False,'static_status':'EXACT_CEF_BYTES_PRIOR_COMPILE_PROOF_REUSED'})
    edit_aliases[(row['path'],candidate)].append({'id':row['id'],'origin_id':identity,'row_index':row['origin']['row_index'],'tests':row['tests'],'status':manual['status']})
    refs = []
    for selector in row['tests']:
        assert '::' in selector
        path,name = selector.split('[',1)[0].split('::',1)
        assert definition(path,name) is not None,selector
    for selector in row['primary_nodes']:
        path,name = selector.split('[',1)[0].split('::',1)
        if selector not in primary_refs: primary_refs[selector] = ref(path,name,selector)
        refs.append(primary_refs[selector])
    row['status'] = manual['status']
    row['primary_causal_review'] = {'status':'READ_ONLY_CURRENT_CEF_SOURCE_NAMED_ORACLE_REVIEW','oracle_kind':manual['oracle_kind'],
       'expected_behavior':manual['reason'],'references':refs,'shared_helpers':'reviewed-functions.json','complete_mutant_lineage':'lineages.json',
       'assertion_policy':'READY is eligibility only. Current reviewed driver requires actual designated call AssertionError or exact pytest.fail.Exception, same-source green baseline, zero import/collection/setup errors, source origins/profile and exact restoration. This is a driver rule, not PLAN339-347; named semantic-call exceptions remain explicit review debt for a root-approved per-row expected registry. No arbitrary exception credit, original-test rewrite, native producer transplant or guard relaxation.',
       'fresh_kill_credit':0}
    row['prior_review_trace'] = {'catalogue':str(PARENT/'extension-v2/catalogue.json'),'catalogue_sha256':sha(PARENT/'extension-v2/catalogue.json'),
        'prior_status':'BLOCKED','prior_oracle_review':'PENDING_NOT_REVIEWED','selection_position_in_frozen401':row['origin']['row_index']-67}
    row['current_source_head'] = HEAD
    row['disposition'] = ('Eligibility only; no runtime credit. ' if row['status']=='READY' else 'Temporary semantic-call policy hold; no permanent product-gate exclusion. ')+manual['reason']
    row['original_tests_primaries_and_mutation_preserved'] = True
    assert all(row[key] == old[key] for key in ('id','origin','legacy_table','path','application','tests','primary_nodes','base_sha256','current_static_edit_review'))
    rows.append(row)
    decision = {'id':row['id'],'origin_id':identity,'original_row_index':row['origin']['row_index'],'pending401_position':row['origin']['row_index']-67,**manual,'primary_nodes':row['primary_nodes']}
    decisions.append(decision)
    if row['status']=='BLOCKED': blockers.append({**decision,'not_an_import_or_infrastructure_classification':True,'native_outcomes_claimed':0})

assert Counter(r['status'] for r in rows) == Counter(READY=91,BLOCKED=10)
assert [r['origin']['row_index'] for r in rows] == list(range(367,468))

SEMANTICS = {
 'P415-AUDIT-RAISES':('AuditTapRefused','the audit tap could not write the unit',[(RESUME,'ResumeDriver._publish'),(STORE,'MemoryRiskRepository._tap_state_unit'),('tests/unit/risk/fakes.py','TapSpy.append')], 'Original test enables tap.failing for a valid due resume, then _run must return held; raw AuditTapRefused escapes asyncio.run before its first assertion.'),
 'P415-JOURNAL-RAISES':('RuntimeError','the journal refused the failure',[(RESUME_TEST,'RefusingJournal.append'),(RESUME,'ResumeDriver._unaudited')], 'Original valid failed-tap run injects RefusingJournal; its offered failure must be retained and a held result returned despite the deliberate journal callback failure.'),
 'P415-STORE-TAP':('IndexError','list index out of range',[(RESUME_TEST,'test_each_automatic_resume_happens_exactly_at_its_cool_off_boundary'),(STORE,'MemoryRiskRepository.commit_state_events')], 'Mixed retained selector union: unaudited-run assertion detects skipped tap; automatic-resume case reads rig.tap.records[0] while constructing expected notice before its later assertion. No selector discarded.'),
 'P415-STORE-REFUSE-ENGAGE':('AuditWriteError','every trip that leaves or joins a state has its own audited event',[(STORE,'_trip_events'),(RESUME_TEST,'test_the_state_unit_publishes_an_audited_engagement')], 'Original positive engage and engage-and-release units have one actual joined trip; mutant counter adds2 and rejects the native valid state unit before StateEventsCommitted assertion.'),
 'P415-STORE-PER-SLOT':('ResumeRefusedError',"the store refused the resume unit as inconsistent; nothing was published",[(STORE,'_trip_events'),(RESUME,'ResumeDriver._publish'),(RESUME,'ResumeDriver.resume'),(RESUME_TEST,'test_a_stop_standing_in_two_venue_states_clears_in_both_by_one_audited_act')], 'One valid HUMAN_SAFEBOX release clears the same AGGREGATE id from two venue slots. Collapsing slots produces one left versus two releases, AuditWriteError then UNIT_REFUSED then public ResumeRefusedError before stored-state assertions.'),
 'P415-STORE-STALE':('AuditWriteError','every trip that leaves or joins a state has its own audited event',[(STORE,'MemoryRiskRepository.commit_state_events'),(STORE,'_trip_events'),(RESUME_TEST,'test_the_state_unit_publishes_one_audited_transition_once')], 'Original second exact replay must answer Stale. Without early CAS the current state is already released, but the old unit still carries one release event, so off-lock validation rejects before isinstance(...,Stale).'),
 'G1-W01':('KeyError','RiskBook.SIMULATION or RiskBook.PAPER (parameter-dependent enum key; exact runtime rendering unobserved)',[(CTL,'build_risk_engine'),(E2E,'test_an_entry_of_each_virtual_book_is_approved_and_reserved_by_the_production_defaults')], 'Original direct wiring case has a direct map-keys assertion; retained native E2E also indexes dict(virtual_leverage)[book] before its type/approval assertion. Empty source map can therefore cause a named call-phase KeyError.'),
 'G1-W06':('TypeError',"the bound reads the book's virtual guard, brackets and owned clock",[(CTL,'build_risk_engine'),(PAPER,'PaperLeverageBound.__init__'),(WIRING,'test_a_runtime_without_a_registered_guard_builds_a_closed_engine')], 'Original no-guard native runtime is valid and must build a closed engine. The widened branch passes guard=None to a protocol-checked PaperLeverageBound constructor before any empty-map assertion.'),
 'G1-M20':('pydantic_core.ValidationError','as_of_utc_ns / less_than_equal /9223372036854775807; full runtime rendering unobserved',[(PAPER,'PaperLeverageBound.leverage_bound'),('src/trader_domain/risk_inputs.py','GuardLeverageBound'),(GUARD_TEST,'test_an_underivable_bound_is_unknown_to_the_collector')], 'Original exact time-beyond-int64 negative operand control supplies2**63 and expects GuardUnavailable wrapping. Native TimeNs=Annotated[StrictInt,Field(ge=0,le=MAX_INT64)] raises a ValueError subclass; catching only ZeroDivisionError breaks the declared wrapper before the next assertion.'),
 'G1-W01-E2E':('KeyError','RiskBook.SIMULATION or RiskBook.PAPER (parameter-dependent enum key; exact runtime rendering unobserved)',[(CTL,'build_risk_engine'),(E2E,'test_an_entry_of_each_virtual_book_is_approved_and_reserved_by_the_production_defaults')], 'This original alias has only the native E2E selector, which indexes the missing source map at its original call-phase line. No alternate direct-wiring primary substituted.'),
}
assert set(SEMANTICS) == {r['origin_id'] for r in blockers}
for item in blockers:
    kind,message,trace,fixture = SEMANTICS[item['origin_id']]
    item['semantic_exception_review'] = {'label':'SEMANTIC_EXCEPTION_REVIEW','expected_potential_class':kind,
       'expected_potential_message':message,'producer_trace':[ref(p,q) for p,q in trace],
       'valid_baseline_fixture_and_call':fixture,'actual_exception_observed_here':False,
       'promotion_requires':'Root-reviewed narrow expected semantic registry, fresh same-source green named baseline, actual named call-phase failure and causal trace, zero import/collection/setup errors, native origins/profile and complete restoration. No blanket exception policy or original-test rewrite.'}

parallel_v4a = PARENT/'extension-v4a/catalogue.json'
assert sha(parallel_v4a) == '03115b0747ea3a6c0efb000af5a97d71d2f068516bf0b4e1d783eb6639a9483d'
v4a = read(parallel_v4a)
assert [r['origin']['row_index'] for r in v4a['mutations']] == list(range(67,167))
assert Counter(r['status'] for r in v4a['mutations']) == Counter(READY=76,BLOCKED=24)
prior_pins[str(parallel_v4a)] = sha(parallel_v4a)
acceptance_path = BASE/'h4-execution/acceptance/first302.json'
acceptance = read(acceptance_path)
assert acceptance['status']=='ROOT_ACCEPTED_BOUNDED_H4_FIRST302' and acceptance['total_accepted']==302
assert len([r for r in acceptance['kill_table'] if r['id'] in {'H4-R11-C3-M1','H4-R11-C3-M22'}]) == 2
aliases = [{'path':path,'candidate_complete_target_sha256':candidate,'original_rows':group,'fresh_unique_credit':0}
           for (path,candidate),group in edit_aliases.items() if len(group)>1]
totals = {'original_mutations':468,'historical_exclusion_metadata_only':41,'all_inventory':509,
          'prior267_source_reviews':{'accepted_C3_reused':2,'source_eligible':222,'review_holds':43},
          'this101_delta':{'source_eligible':91,'semantic_policy_holds':10,'fresh_kill_credit':0},
          'prior267_plus_this101':{'reviewed_originals':368,'source_eligible':313,'accepted_C3_reused':2,'review_holds':53,'unreviewed_originals':100,'historical_exclusions':41},
          'parallel_v5a':{'owner':'kr4_review','original_indexes':[267,366],'pending401_positions':[200,300],'not_counted_without_its_frozen_authority':True},
          'runtime_status_caveat':'Source-eligible counts are not unexecuted counts or accepted kills. Latest HANDOFF reports R11-57 terminal54 strict candidates plus3 raw rejected calls awaiting independent review; do not replay that run or old302. This static receipt neither audits nor changes native acceptance.',
          'first302_authority_reused_without_reaudit':{'path':str(acceptance_path),'sha256':sha(acceptance_path)}}
assert sum((313,2,53,100,41))==509
pack = {'schema':'h4-pack-v1','pack_id':'r11-reviewed-extension-v5b-cef','status':'FROZEN_FINAL101_DELTA_91_ELIGIBLE_10_SEMANTIC_HOLDS_NATIVE_PENDING',
        'source_head':HEAD,'source_file_count':1257,'source_manifest_sha256':sha(ARCHIVE/'manifest.json'),
        'source_archive_sha256':cef['source_archive_sha256'],'mutations':rows,'delta_only_not_full509_catalogue':True,
        'exact_original_row_indexes':list(range(367,468)),'frozen401_selection_slice':[300,401],
        'fresh_kill_credit':0,'acceptance_complete':False}
write('catalogue.json',pack)
write('lineages.json',{'schema':'h4-complete-scoped-lineages-v1','source_head':HEAD,'rows':lineages,'new_compile_or_mutant_executions':0})
write('same-edit-aliases.json',{'schema':'h4-physical-edit-aliases-v1','groups':aliases,'preserve_original_rows_and_original_selectors':True,'fresh_unique_credit':0,'policy':'Do not count the same complete target edit twice merely because original table has parameter/E2E aliases. Root must preserve original obligations and independently scope any native de-duplication.'})
write('reviewed-functions.json',{'schema':'h4-current-cef-named-oracle-index-v1','source_head':HEAD,'primary_selectors':list(primary_refs.values()),
                               'shared_helpers_and_fixtures':shared,'fixture_constants_read':{RESUME_TEST:['COOL_OFFS','CLEAR','AUDIT_FAILED','UNIT_REFUSED'],GUARD_TEST:['FAMILY_TABLES','UNKNOWN_SOURCES'],WIRING:['D13_DEFAULTS','D13_ROWS'],GOLD:['NO_AUTHORITY_VERDICT','APPROVED_ENTRY','SCOPE_PARTS'],PROP:['CONDITIONS','AUTHORITY_FIELDS','PREFIX','VALID_UNTIL']},
                               'native_collection_performed':False,'selector_parameter_ids':'Literal parameter ids were read in their existing decorators/dictionaries; native collection remains pending. No selector broadened to a module.'})
write('blockers.json',{'schema':'h4-r11-v5b-semantic-call-holds-v1','source_head':HEAD,'count':10,'rows':blockers,
                     'anchor_or_missing_selector_holds_in_this_slice':0,'semantic_call_holds_are_not_import_infra_or_permanent_exclusions':True,'native_outcomes_claimed':0})
review = {'schema':'h4-r11-extension-v5b-current-cef-review-v1','status':'FROZEN101_NEW_SOURCE_ORACLE_DECISIONS_NO_NATIVE_CREDIT',
          'source_head':HEAD,'source_files':1257,'source_manifest_sha256':sha(ARCHIVE/'manifest.json'),'source_archive_sha256_reused':cef['source_archive_sha256'],
          'catalogue_sha256':sha(OUT/'catalogue.json'),'exact_selected_original_indexes':list(range(367,468)),
          'selection':'Frozen v3 remaining401 sorted original row_index, positions[300:401]; exact367..467. Parent corrected stale routing and confirmed this ownership; kr4 retains disjoint267..366.',
          'board_read':'Latest canonical HANDOFF top Now read; existing root H4 claim and exact cache-only disjoint scopes. No shared docs/source edits.',
          'new_reviewed_originals':101,'new_READY_eligibility_only':91,'new_BLOCKED_semantic_policy_holds':10,'decisions':decisions,'totals':totals,
          'source_and_test_pins':source_pins,'previous_frozen_input_pins_unchanged':prior_pins,
          'all_original_tests_primaries_and_payloads_preserved':True,'exact_current_anchors':101,
          'original_static_compile_proofs_reused':True,'new_compiles':0,
          'complete_lineage_and_named_oracles':'lineages.json and reviewed-functions.json retain original full-scope/candidate hashes and actual current named assertion/control-flow refs. same-edit-aliases.json preserves physical duplicates without extra unique credit.',
          'safety_interpretation':'AMD3 cases demand exact NO_BRAIN_AUTHORITY/golden results and exempt MANUAL approvals. Independent verifier remains active and can safely convert a weakened entry predicate to CALC_FAILURE; source eligibility is not an unsafe-approval claim. Mixed semantic-call holds retain all original selectors.',
          'tests_started':0,'project_imports':0,'pytest_imports':0,'mutant_executions':0,'Docker_calls':0,'Git_actions':0,
          'source_or_Handoff_edits':0,'fresh_kill_credit':0,'acceptance_complete':False,
          'stop':'Assigned final101 source/oracle decisions complete. Freeze this directory; root owns native release/independent actual failure review and union with separate v5a. Do not replay302 or R11-57.'}
assert all(sha(Path(path))==pin for path,pin in prior_pins.items())
assert all(sha(SOURCE/path)==pin for path,pin in source_pins.items())
write('review.json',review)
names = ['selection.json','prepare_selection.py','inspect_static.py','create_notes.py','manual-notes.json','build_review.py','catalogue.json','lineages.json','same-edit-aliases.json','reviewed-functions.json','blockers.json','review.json']
write('pack-finalization.json',{'status':'FROZEN_FINAL101_SOURCE_REVIEW_ONLY','source_head':HEAD,
     'files_sha256':{name:sha(OUT/name) for name in names},'new_original_decisions':101,'READY_eligibility_only':91,'BLOCKED_semantic_policy_holds':10,
     'previous_frozen_inputs_and_reviewed_source_pins_unchanged':True,'new_tests_imports_mutants_Docker_Git':0,'fresh_kill_credit':0,'acceptance_complete':False})
print(json.dumps({'status':review['status'],'new_original_decisions':101,'READY_eligibility_only':91,'BLOCKED_semantic_policy_holds':10,
 'catalogue_sha256':sha(OUT/'catalogue.json'),'review_sha256':sha(OUT/'review.json'),'finalization_sha256':sha(OUT/'pack-finalization.json')}))
