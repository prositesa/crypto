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
old='    quantity: Positive\n',
new='    quantity: Annotated[Decimal, Field(strict=False, gt=0, allow_inf_nan=False)]\n',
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
