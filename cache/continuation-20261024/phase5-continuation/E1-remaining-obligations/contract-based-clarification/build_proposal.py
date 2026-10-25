from pathlib import Path
import ast,hashlib,json,re,subprocess,difflib
R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/codex-p5-e1-vocabulary'
O=R/'.cache/continuation-20261024/phase5-continuation/E1-remaining-obligations/contract-based-clarification'
H='15f213507a269dfec345ecf5369aff614fbee84f'
sha=lambda b:hashlib.sha256(b).hexdigest()
def emit(n,v):
 p=O/n;p.parent.mkdir(parents=True,exist_ok=True)
 b=v if isinstance(v,bytes) else v.encode('utf8') if isinstance(v,str) else (json.dumps(v,indent=2,ensure_ascii=True)+'\n').encode('utf8')
 with p.open('xb') as f:f.write(b)
 return {'path':str(p),'sha256':sha(b),'bytes':len(b)}
def node(t,q):
 body=t.body
 for part in q.split('.'):
  ns=[x for x in body if isinstance(x,(ast.ClassDef,ast.FunctionDef)) and x.name==part]
  assert len(ns)==1,q
  n=ns[0];body=n.body
 return n
def d(n):return ast.dump(n,include_attributes=False)
def ref(p,i,q):
 b=(R/p).read_bytes();assert q in b.decode('utf8').splitlines()[i-1],(p,i,q)
 return {'path':p,'line':i,'sha256':sha(b),'quote':q}
assert subprocess.check_output(['git','-c','core.fsmonitor=false','rev-parse','HEAD'],cwd=W,text=True).strip()==H
assert not (O/'source-ready.json').exists()
P='.cache/p5-design/PLAN.md'
pb=(R/P).read_bytes();pt=pb.decode('utf8')
assert sha(pb)=='363d75676d8063403c7a04d1b8a5d174cdca220dcd62580bfb3b86946240cb12'
emit('preimages/P5-PLAN-original.bytes',pb)
paths=['src/trader_domain/exec_ids.py','src/trader_domain/outcomes.py','src/trader_domain/venue_models.py']
sources={p:(W/p).read_bytes() for p in paths}
for p,b in sources.items():
 assert b==subprocess.check_output(['git','-c','core.fsmonitor=false','show',H+':'+p],cwd=W)
 emit('preimages/'+p,b)
N={
 'unknown':ref('docs/spec/master-prompt.md',64,'Never assume an order failed because the API request timed out.'),
 'idempotency':ref('docs/spec/master-prompt.md',67,'Prevent duplicate trades using persistent client order IDs, deterministic trade intent IDs'),
 'phase':ref('docs/spec/master-prompt.md',256,'Do not move to the next phase until the previous phase passes its tests.'),
 'method':ref('docs/spec/master-prompt.md',259,'For every component: Design -> Implement -> Test -> Run -> Validate -> Document -> Continue.'),
 'identity':ref(P,89,'SHA-256(canonical {v:1, ti, revision, purpose, attempt, slice, venue, book}).'),
 'rederive':ref(P,92,'A restart that re-derives a dispatch can never mint a second id.'),
 'no_random':ref(P,447,'no random, no uuid, no os.urandom'),
 'no_float':ref(P,446,'no float money;'),
 'failclosed':ref(P,451,'UNKNOWN is never success, and an unknown enum value is UNKNOWN;'),
 'not_sent':ref(P,754,'NOT_SENT: a transport fault in phase CONNECT, or a local refusal'),
 'write_unknown':ref(P,772,'a transport fault in phase WRITE or READ;'),
 'append':ref(P,1063,'Append only, never inserted mid-list.'),
 'decimal':ref(P,1056,'(frozen, Decimal, explicit STP, never a default price).'),
 'result':ref(P,1057,'VenueResult(outcome: ClassifiedOutcome, exch_code, snapshot | None).'),
 'crossbook':ref(P,1071,'the cross-book collision property'),
 'reads':ref(P,1081,'Must not: change classify_read_outcome or any existing member or value.'),
 'amend4':ref(P,2039,'use ContractVenue (segment) plus VenueId;'),
 'wire':ref(P,2040,'32 characters with no dash;'),
 'amd5':ref(P,2111,'FAULT WRITE or READ | INDETERMINATE'),
 'segment':ref('docs/GLOSSARY.md',485,'One host family of one venue, the segment a contract is listed on:'),
 'money':ref('docs/GLOSSARY.md',73,'Prices, quantities, balances and PnL in currency are decimal strings in JSON'),
}
# Each entry describes a hypothetical source string, never a runtime execution.
specs=[
dict(id='M5-13',legacy='M5-13',path=paths[1],scope='_write_fault',
old='    if isinstance(phase, str) and phase == TransportPhase.CONNECT:\n',
new='    if isinstance(phase, str) and phase in {TransportPhase.CONNECT, TransportPhase.WRITE}:\n',
refs=['unknown','not_sent','write_unknown','amd5'],
test='tests/unit/execution/test_write_outcome.py',fn='test_transport_fault_is_not_a_read_retry',
oracle='Existing native WRITE case requires literal INDETERMINATE; CONNECT remains NOT_SENT.',
kind='CALL_ASSERTION_ERROR',case='WRITE parameter; existing whole three-case function. Actual collected IDs must be pinned by baseline.',
baseline='Native USD_M and native TransportPhase values, no malformed DTO.',
cause='Partly written bytes are wrongly declared definitely unsent.'),
dict(id='M5-88',legacy='M5-88',path=paths[1],scope='OutcomeClass',
old='    INDETERMINATE = "INDETERMINATE"\n    NOT_SENT = "NOT_SENT"\n',
new='    NOT_SENT = "NOT_SENT"\n    INDETERMINATE = "INDETERMINATE"\n',
refs=['append','reads'],test='tests/unit/exchange_core/test_outcomes.py',
fn='test_the_seven_classes_of_the_table_in_order',
oracle='Existing eight-string literal order ends INDETERMINATE, NOT_SENT, independent of producer iteration.',
kind='CALL_ASSERTION_ERROR',case='One existing nonparameterized enum-order assertion.',
baseline='Every existing name/value and old-member relative order stays; no missing-member collection error.',
cause='NOT_SENT is inserted before an existing member rather than appended.'),
dict(id='M5-89',legacy='M5-89',path=paths[1],scope='_write_raw',
old='    return _write_response(segment, status, code, message)\n',
new='    return classify_read_outcome(http_status=status, exchange_code=code, message=message)\n',
refs=['not_sent','write_unknown','reads'],test='tests/unit/execution/test_write_outcome.py',
fn='test_write_mapping_is_immutable_and_never_calls_read_classifier',
oracle='Existing test patches only classify_read_outcome with fixed AssertionError, then calls actual classify_write_outcome HTTP400/-5028.',
kind='CALL_ASSERTION_ERROR',case='Actual forbidden read call raises writes must not use the read classifier.',
baseline='Valid native USD_M HTTP400/-5028. A hypothetical return-type mypy diagnostic is zero kill credit.',
cause='The write response path delegates to the actual read entry point.'),
dict(id='E1-KNOWN-RANDOM-CID',legacy='unnumbered random cid',path=paths[0],scope='client_id',
old='    suffix = crockford_base32(bytes.fromhex(digest))[:CONTENT_ID_CHARS]\n',
new='    suffix = crockford_base32(__import__("os").urandom(32))[:CONTENT_ID_CHARS]\n',
refs=['idempotency','identity','rederive','no_random','wire'],test='tests/unit/execution/test_ids.py',
fn='test_literal_golden_vectors_match_the_independent_codec_and_wire_form',
oracle='Independent codec first matches three literal 32-character goldens, then actual client_id equals the same literals.',
kind='CALL_ASSERTION_ERROR',case='Existing client_id(*args) == golden; never regenerate expected strings.',
baseline='Valid native keys/roles/books/segments. Stdlib os is used only in the proposed fault. Import errors zero credit; no retry of survivors.',
cause='Fresh OS entropy replaces a canonical suffix; sole prescribed random-code fault, never production code.'),
dict(id='E1-CF-01-BOOK-HASH-DOMAIN',legacy=None,path=paths[0],scope='client_id',
old='            "book": book.value,\n',new='            "book": BookLetter.LIVE.value,\n',
refs=['idempotency','identity','crossbook','wire'],test='tests/unit/execution/test_oms_properties.py',
fn='test_cross_book_client_ids_have_distinct_full_ids_and_digest_suffixes',
oracle='Existing property compares literal L/P/S/B with independent full-ID and value[6:] suffix sets, both cardinality four.',
kind='CALL_ASSERTION_ERROR',case='Visible prefixes differ but suffix set is one, including the existing explicit all-zero example.',
baseline='Native DispatchKey/ClientIdRole/ContractVenue/four books; no strategy/settings or expected-set modifications.',
cause='Visible book letters conceal a collapsed LIVE-only CID digest domain.'),
dict(id='E1-CF-02-SCOPE-ACCOUNT-SEGMENT',legacy=None,path=paths[2],scope='VenueScope._account_matches_segment',
old='        if self.venue_id is not venue_of(self.segment):\n',
new='        if False and self.venue_id is not venue_of(self.segment):\n',
refs=['amend4','segment'],test='tests/unit/execution/test_venue_models.py',
fn='test_scope_never_coerces_or_mixes_an_account_with_another_segment',
oracle='Existing negative pairs typed VenueId.KRAKEN with ContractVenue.USD_M and requires native ValidationError.',
kind='CALL_DID_NOT_RAISE',case='Fourth decorator parameter venue_id=VenueId.KRAKEN; actual collected ID must be pinned, not guessed.',
baseline='All individual types are valid native enums; only account/listing relation is deliberately wrong.',
cause='After-validator admits a typed scope attached to another venue account.'),
dict(id='E1-CF-03-STRICT-DECIMAL-QUANTITY',legacy=None,path=paths[2],scope='OrderRequest',
old='    quantity: Positive\n    price: Positive | None\n',
new='    quantity: Annotated[Decimal, Field(strict=False, gt=0, allow_inf_nan=False)]\n    price: Positive | None\n',
refs=['decimal','no_float','money'],test='tests/unit/execution/test_venue_models.py',
fn='test_order_money_never_coerces_a_number_or_accepts_nonfinite_quantity',
oracle='Existing negative gives literal float0.125/text0.125 to complete native order() and requires ValidationError.',
kind='CALL_DID_NOT_RAISE',case='Predicted numeric coercion yields DID NOT RAISE; exact failing parameters remain native-UNOBSERVED.',
baseline='Genuine scope/key/CID/Decimal price/explicit STP/TIF/flags; retain positive/finite quantity bounds. Schema/import errors zero credit.',
cause='One quantity field overrides strict Decimal handling; no global schema/default changes.'),
dict(id='E1-CF-04-UNTRUSTED-SNAPSHOT',legacy=None,path=paths[2],scope='VenueResult.__post_init__',
old='        if not outcome.data_trustworthy and self.snapshot is not None:\n',
new='        if False and not outcome.data_trustworthy and self.snapshot is not None:\n',
refs=['unknown','failclosed','result'],test='tests/unit/execution/test_venue_models.py',
fn='test_only_an_accepted_result_can_carry_native_facts',
oracle='Existing test permits ACCEPTED+native position(); every other OutcomeClass must raise ValueError matching only an ACCEPTED.',
kind='CALL_DID_NOT_RAISE',case='Non-ACCEPTED outcome/native position reaches DID NOT RAISE. Positive ACCEPTED case must stay green.',
baseline='Native valid ClassifiedOutcome/position records; metadata/copy/type/frozen checks intact. No setup/DTO error substitutes for call oracle.',
cause='Untrusted rejection/unknown results can carry native facts.'),
]
rows=[];testpins={};static=[]
for s in specs:
 text=sources[s['path']].decode('utf8');tree=ast.parse(text);n=node(tree,s['scope'])
 scoped=''.join(text.splitlines(True)[n.lineno-1:n.end_lineno])
 assert scoped.count(s['old'])==text.count(s['old'])==1,s['id']
 mutant=text.replace(s['old'],s['new'],1)
 mt=ast.parse(mutant,filename=s['path']);compile(mt,s['path'],'exec')
 assert mutant.replace(s['new'],s['old'],1)==text
 owner=s['scope'].split('.')[0]
 before={x.name:x for x in tree.body if isinstance(x,(ast.ClassDef,ast.FunctionDef))}
 after={x.name:x for x in mt.body if isinstance(x,(ast.ClassDef,ast.FunctionDef))}
 assert set(before)==set(after)
 assert all(d(v)==d(after[k]) for k,v in before.items() if k!=owner)
 tb=(W/s['test']).read_bytes()
 assert tb==subprocess.check_output(['git','-c','core.fsmonitor=false','show',H+':'+s['test']],cwd=W)
 tn=node(ast.parse(tb.decode('utf8')),s['fn'])
 testpins[s['test']]={'sha256':sha(tb),'bytes':len(tb)}
 selector=s['test']+'::'+s['fn']
 payload={'path':s['path'],'base_sha256':sha(sources[s['path']]),'candidate_mutant_sha256':sha(mutant.encode('utf8'))}
 identity=sha((json.dumps(payload,indent=2,sort_keys=True,ensure_ascii=True)+'\n').encode('ascii'))
 row={'id':s['id'],'historical_label':s['legacy'],'definition_status':'NEW_CONTRACT_DEFINITION_NOT_HISTORICAL_ALIAS' if s['legacy'] is None else 'KNOWN_ORIGINAL_MEANING',
 'status':'PROPOSED_NOT_ADOPTED_NO_NATIVE_CREDIT','contract_violation':s['cause'],'normative_authority':[N[k] for k in s['refs']],
 'source':{'head':H,'path':s['path'],'base_sha256':payload['base_sha256'],'scope':s['scope'],
 'scope_start_line':n.lineno,'scope_end_line':n.end_lineno,'scope_AST_sha256':sha(d(n).encode('utf8')),
 'anchor_line':text[:text.index(s['old'])].count('\n')+1,'old':s['old'],'new':s['new'],
 'expected_scope_matches':1,'expected_file_matches':1,'candidate_mutant_sha256':payload['candidate_mutant_sha256']},
 'existing_oracle':{'selector':selector,'primary_nodes':[selector],'test_file_sha256':sha(tb),
 'function_AST_sha256':sha(d(tn).encode('utf8')),'function_start_line':tn.lineno,'function_end_line':tn.end_lineno,
 'independent_literal_or_property_rule':s['oracle'],'predicted_case':s['case'],
 'expected_failure_phase':'call','expected_failure_kind':s['kind'],
 'exact_exception_identity':'builtins.AssertionError' if s['kind']=='CALL_ASSERTION_ERROR' else 'pytest.fail.Exception',
 'native_observation':'UNOBSERVED_FORECAST_ONLY','test_or_strategy_changes':False},
 'valid_baseline_expectation':s['baseline'],'recheck_restored':True,'payload_identity':payload,
 'complete_payload_identity_sha256':identity,'static_proof':{'syntax_compile_only':True,'restored_bytes_exact':True,'all_other_top_level_ASTs_exact':True},
 'native_executions':0,'kill_credit':0}
 rows.append(row);static.append({'id':s['id'],**row['static_proof']})
 emit('candidate-patches/'+s['id']+'.patch',''.join(difflib.unified_diff(text.splitlines(True),mutant.splitlines(True),fromfile='a/'+s['path'],tofile='b/'+s['path'])))
assert len(rows)==len({r['complete_payload_identity_sha256'] for r in rows})==8
cat={'schema':'e1-contract-based-verification-proposal-v1','status':'PROPOSED_NOT_ADOPTED_NOT_EXECUTABLE_RELEASE',
 'source_head':H,'plan_sha256':sha(pb),'known_original_meanings':4,'new_contract_definitions':4,
 'historical_missing_ids_UNKNOWN':['M5-14','M5-15','M5-21','M5-87'],'aliases_or_equivalence_claimed':False,
 'rows':rows,'native_executions':0,'kill_credit':0,'phase_acceptance':False}
cp=emit('catalogue-proposed8.json',cat)
pattern=re.compile(r'(?<![A-Za-z0-9])M0*5[-_\s\u2013\u2014]+0*(?:14|15|21|87)(?![0-9])',re.I)
primary=[]
for rel in ['docs/spec/master-prompt.md','docs/spec/readme-answers.md','docs/spec/RULES-PRECEDENCE.md','AGENTS.md']:
 b=(R/rel).read_bytes()
 hits=[{'line':i,'text':line} for i,line in enumerate(b.decode('utf8').splitlines(),1) if pattern.search(line)]
 assert not hits
 primary.append({'path':rel,'sha256':sha(b),'opaque_ID_occurrences':hits})
authority={'schema':'e1-verification-erratum-authority-v1',
 'status':'CONDITIONALLY_LEGITIMATE_REVIEWABLE_VERIFICATION_PLAN_ERRATUM_NOT_ADOPTED',
 'primary_literal_label_audit':primary,
 'hierarchy':[ref('docs/spec/RULES-PRECEDENCE.md',3,'is the SOLE product specification.'),N['phase'],N['method']],
 'AI_plan_origin':[ref(P,2,'Planner, 2026-10-15'),ref(P,4,'Sources merged: the five investigator reports'),
                   ref(P,1077,'Mutations: M5-13 (WRITE phase classed NOT_SENT), M5-14, M5-15, M5-21, M5-87')],
 'assessment':'Opaque IDs are planner/test-strategy labels, absent from primary user/master/rules. Product laws, mutation causality and phase gates remain binding. ROOT plus independent requirement/oracle review may adopt an explicit verification-only erratum within authorized implementation/validation work, retaining known4, at least8 and all product/gate requirements. This is not historical recovery, equivalence, waiver or adoption.',
 'adoption_conditions':['ROOT explicitly adopts exact amendment/catalogue and records source/evidence/status.',
 'Independent reviewer assesses product coverage, all known4, distinct meaningful faults and actual existing oracle flow.',
 'Before native release freeze committed archive and bind producer/test/AST/runtime/image/gate/locks/profile/inventory.',
 'Each trial needs baseline GREEN, exact complete fault, designated call AssertionError or exact pytest.fail.Exception/DID NOT RAISE, exact restore and fresh GREEN recheck.',
 'Syntax/import/collection/setup/type/timeout/unexpected-runtime/INFRA outcomes get zero kill credit; survivors/errors stay open.',
 'Original four labels remain UNKNOWN with immutable receipts; no aliases, equivalence, recovery or killed claims.',
 'E1 final source gate follows actual accepted E0. Other H5/fullP5/fullP6/router/LIVE requirements unchanged.'],
 'new_user_product_permission_required_for_this_verification_only_proposal':False,
 'qualification':'If review finds any changed product requirement, weakened gate or coverage shortfall, this proposal supplies no waiver: obtain concrete normative clarification. This author asks no user permission question.',
 'history_search_repeated':False,
 'history_receipt':{'path':str(R/'.cache/continuation-20261024/phase5-continuation/E1-remaining-obligations/history-recovery/report.json'),
 'sha256':'75efd810ab423344aac0d619024a7a915df6e1b74d2678cf2e6935d3630b3fe9'},
 'prior_current_lookup':'b3ba2443 unchanged/not repeated',
 'plan_pin_correction':{'P5_PLAN':sha(pb),'separate_linux_PLAN':'e6e503bad214e0a9ef69984a7ab83d5e0b631719f5b97d20308ca73fd033ddd1'}}
ap=emit('authority-assessment.json',authority)
amendment="""
E1 VERIFICATION-PLAN CLARIFICATION (proposed 2026-10-25; NOT ADOPTED until ROOT
records its disposition and the independent requirement/oracle review).

The preceding original line stays verbatim as historical provenance. M5-14,
M5-15, M5-21 and M5-87 remain UNRECOVERED/UNKNOWN after retained-plan and bounded
original-path/workflow history recovery. NEW rows below are not their recovered
definitions, aliases, equivalents or prior kills. Receipts b3ba2443/75efd810 stay.

For this E1 source-fault campaign retain the four defined original faults and require
at least eight DISTINCT complete producer faults:
"""
amendment+='\n| Required fault ID | Contract violation | Existing designated rejecting oracle |\n|---|---|---|\n'
for s in specs:
 label=('NEW ' if s['legacy'] is None else '')+s['id']
 amendment+='| '+label+' | '+s['cause'].replace('|','/')+' | '+s['test']+'::'+s['fn']+' |\n'
amendment+="""

Exact scopes, before/after fragments, source/candidate/test/function hashes and
normative references are in the adopted catalogue, initially proposed at
.cache/continuation-20261024/phase5-continuation/E1-remaining-obligations/contract-based-clarification/catalogue-proposed8.json.
After explicit adoption the four NEW IDs replace the four undocumented E1 verification
slots only; historical traceability loss remains. For the E1 part of H5 cite these NEW
adopted IDs/results explicitly, never unknown old IDs as recovered/equivalent/killed.
Other H5 requirements/rows are unchanged. This clarification alone completes neither
H5, E1, Phase5 nor any runtime integration.

Each fault needs valid GREEN baseline, complete actual source mutation, named call
AssertionError or exact pytest.fail.Exception/DID NOT RAISE from the existing oracle,
byte/full-inventory restoration and fresh GREEN restored recheck with identical actual
runtime/profile/collection settings. Syntax, import, collection, setup, type-check,
timeout, unexpected runtime and infrastructure errors get ZERO kill credit. No arbitrary
semantic-exception whitelist, custom Hypothesis settings, replacement generated goldens,
budget/clock/risk-limit/oracle/grant changes or whole gate per fault. Keep actual errors
and survivors, without retrying unfavorable results away.

Count is not reduced: four defined original faults plus four explicit NEW contract
faults, at least eight distinct complete payloads with actual native causality.
All C-01/5.6/E1/AMEND4/5 product requirements, unchanged read-classifier tests, official
E1 source gate after accepted E0 and later phase gates stay binding. Retained cross-book
100-valid property, old OP4x2 actual10k, IDs94, writes426, models148, UserEvent133,
scope56/scanner1 and VenueEvents2 retain exact source/setting qualifications; no new
execution/pass/kill credit is created by this proposal.
"""
needle='Mutations: M5-13 (WRITE phase classed NOT_SENT), M5-14, M5-15, M5-21, M5-87, M5-88 (NOT_SENT inserted mid-enum), M5-89 (classify_read_outcome reused for writes), and a random cid.\n'
assert pt.count(needle)==1
proposed=pt.replace(needle,needle+amendment,1)
assert proposed.replace(amendment,'',1)==pt
patch=''.join(difflib.unified_diff(pt.splitlines(True),proposed.splitlines(True),fromfile='a/.cache/p5-design/PLAN.md',tofile='b/.cache/p5-design/PLAN.md'))
emit('PLAN-amendment-text.md',amendment)
pp=emit('PLAN-amendment-proposed.diff',patch)
pproof=emit('PLAN-amendment-proof.json',{'original_path':str(R/P),'original_sha256':sha(pb),
 'proposed_whole_plan_sha256':sha(proposed.encode('utf8')),'single_insertion_after_line':1077,
 'original_mutation_line_verbatim_retained':True,'remove_inserted_block_restores_all_bytes':True,
 'actual_plan_written':False,'adopted':False})
selectors=[r['existing_oracle']['selector'] for r in rows]
assert len(set(selectors))==8
runner={'schema':'e1-proposed8-native-plan-v1','status':'PROPOSAL_ONLY_NO_NATIVE_RELEASE','source_head':H,
 'producer_pins':{p:sha(b) for p,b in sources.items()},'oracle_file_pins':testpins,
 'row_order':[r['id'] for r in rows],'selectors':selectors,
 'driver':'Existing qualified strict single-target h4-execution/harness-v2-scratch-only/{host.py,common.py,inner.py,fresh_pytest.py}; preserve strict actual assertion/explicit pytest.fail.Exception classification. Existing h4 enum is legacy transport only; task E1, no Phase4 reapplication/new H4 credit.',
 'preconditions':['ROOT+independent adoption of exact proposal','Actual accepted E0 dependency','ROOT immutable archive/runtime/image/gate/locks/profile/full-inventory pins'],
 'per_row':['Fresh same-settings baseline collects intended actual IDs and passes with zero errors/skips.',
 'Apply one exact scoped replacement; pin whole candidate and actual imported producer origin/hash.',
 'Run same named function; review genuine designated call AssertionError/DID NOT RAISE.',
 'Restore exact bytes/full private inventory and fresh original recheck; retain raw logs/XML/requests/collection/profile/PIDs/import proofs.'],
 'scope':'Eight new E1 fault trials only; no prior whole cohort replay and no whole official gate per fault.',
 'profile_policy':'Use unchanged official/qualified driver settings, same profile across phases and unchanged strategies/examples. No custom settings; old100-valid property is not relabeled fresh10k.',
 'retained':['100-valid property1d211602','OP4x2 actual10k','IDs94','writes426','models148','UserEvent133','scope56','scanner1','VenueEvents2'],
 'native_executions':0,'kill_credit':0,'phase_acceptance':False}
rp=emit('native-runner-plan-proposed.json',runner)
sp=emit('static-source-mapping-proof.json',{'head':H,'producer_pins':{p:sha(b) for p,b in sources.items()},
 'oracle_file_pins':testpins,'rows':static,'distinct_complete_payloads':8,'product_imports':0,
 'runtime_tests':0,'native_mutant_trials':0,'classify_read_outcome_body_changed_by_any_payload':False,
 'actual_producer_test_plan_edits':0})
report={'schema':'e1-contract-clarification-report-v1','status':'FROZEN_CACHE_PROPOSAL_PENDING_ROOT_INDEPENDENT_DISPOSITION',
 'head':H,'authority':ap,'catalogue':cp,'amendment_patch':pp,'amendment_proof':pproof,
 'runner_proposal':rp,'static_proof':sp,'unknown_historical_ids':['M5-14','M5-15','M5-21','M5-87'],
 'known_original_faults_retained':4,'new_clear_contract_faults':4,'distinct_payloads':8,
 'native_executions':0,'kill_credit':0,'product_plan_test_edits':0,'history_search_repeated':False,
 'summary':'A reviewed verification-only erratum can replace opaque AI test labels while preserving every product law, known4, count>=8, causality and gates. It neither recovers meanings nor asserts equivalence. Explicit ROOT+independent adoption is still pending.',
 'next':'ROOT+independent assess/adopt exact proposal or identify concrete gaps. Only after release/E0 acceptance freeze source, execute eight genuine focused causal trials/restored checks and required final E1 gate/review.'}
rep=emit('report.json',report)
ready={'schema':'e1-contract-clarification-ready-v1','status':report['status'],
 'claim_sha256':'797f4df5708b6aa2f85fd14bf67179288c3eb77a4dda2c295abf41f3820b3cca',
 'source_head':H,'report':rep,'catalogue':cp,'authority':ap,'amendment_patch':pp,'static_proof':sp,
 'native_proposal':rp,'files':{},'native_executions':0,'actual_plan_written':False}
for p in sorted(O.rglob('*')):
 if p.is_file():ready['files'][p.relative_to(O).as_posix()]={'sha256':sha(p.read_bytes()),'bytes':p.stat().st_size}
assert (R/P).read_bytes()==pb
for p,b in sources.items():assert (W/p).read_bytes()==b
assert subprocess.check_output(['git','-c','core.fsmonitor=false','rev-parse','HEAD'],cwd=W,text=True).strip()==H
r=emit('source-ready.json',ready)
print('READY',json.dumps(r));print('CATALOGUE',json.dumps(cp));print('REPORT',json.dumps(rep))
for x in rows:print(x['id'],x['source']['scope'],x['source']['anchor_line'],x['source']['candidate_mutant_sha256'])
