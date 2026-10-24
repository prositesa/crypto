"""Independent cache-only KR0 exact-payload/consumer review, no project imports or runs."""
import ast
import copy
import hashlib
import json
from pathlib import Path
import tomllib

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[4]
ARCHIVE = ROOT / '.cache/continuation-20261024/linux-archives/P4-H4-041-BOUNDARY'
SOURCE = ARCHIVE/'source'
CAT = OUT/'catalogue.json'
AUTHOR = OUT/'review.json'


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def pin(path):
    return {'path':str(path),'sha256':sha(path.read_bytes())}


def load(path):
    return json.loads(path.read_bytes())


def save(name,value):
    with (OUT/name).open('xb') as stream:
        stream.write((json.dumps(value,indent=2,sort_keys=True,ensure_ascii=True)+'\n').encode('ascii'))


def defs(text):
    found = {}
    def visit(body,prefix=''):
        for node in body:
            if isinstance(node,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)):
                name = prefix+node.name
                found[name]=node
                visit(node.body,name+'.')
    visit(ast.parse(text).body)
    return found


cat_pin,author_pin = pin(CAT),pin(AUTHOR)
assert cat_pin['sha256'] == '487226c3ddd0504cd2ec8328d59582d7c2f19b1b023dd974c40bcc74011a841f'
pack,author,manifest = load(CAT),load(AUTHOR),load(ARCHIVE/'manifest.json')
rows = pack['mutations']
assert len(rows)==20 and pack['source_head']==manifest['head']
original_path=Path(rows[0]['origin']['catalogue'])
originals=load(original_path)
assert len(originals)==20 and sha(original_path.read_bytes())==rows[0]['origin']['sha256']
assert original_path.suffix == '.json'  # Original data only, never execute a retained runner.
author_proofs={item['id']:item for item in author['mapping_proofs']}


def src(path):
    raw=(SOURCE/path).read_bytes()
    assert sha(raw)==manifest['files'][path],path
    return raw.decode('utf-8')


def witness(selector):
    path,name=selector.split('::',1)
    name=name.split('[',1)[0]
    text=src(path)
    found=defs(text)
    if name not in found:
        return {'selector':selector,'current_named_function_exists':False}
    node=found[name]
    asserts=[ast.get_source_segment(text,item) for item in ast.walk(node) if isinstance(item,ast.Assert)]
    raises=[ast.get_source_segment(text,item) for item in ast.walk(node) if isinstance(item,ast.Call) and isinstance(item.func,ast.Attribute) and item.func.attr=='raises']
    helper=[]
    if path=='tests/unit/venues/test_segment_guards.py' and name=='test_the_host_of_a_segment':
        helper=[ast.get_source_segment(text,found['refused'])]
        assert 'pytest.raises(ValueError, match=REFUSED)' in helper[0]
    assert asserts or raises or helper,selector
    return {'selector':selector,'current_named_function_exists':True,'path_sha256':manifest['files'][path],
        'line':node.lineno,'end_line':node.end_lineno,'function_ast_sha256':sha(ast.dump(node,include_attributes=False).encode()),
        'assertions':asserts,'raises_contracts':raises,'called_helper_contracts':helper,
        'source':ast.get_source_segment(text,node),'decorators':[ast.get_source_segment(text,item) for item in node.decorator_list]}


causes={
 'K0-1':'Literal venue_of(KRAKEN_PF)==KRAKEN, same account InstrumentKey and inverse SEGMENTS_OF tests reject mapping to Binance.',
 'K0-2':'Literal BASE unit and independently pinned size-fields table disagree with CONTRACT_LINEAR before the Kraken notional arithmetic is reached.',
 'K0-3':'Actual provider-host rule loses Kraken domains; HOSTS includes futures/api/demo and websocket forms, and a permitted-read URL still requires SCOPE-URL.',
 'K0-4':'Actual read-table insertion admits sendorder; pinned exact read set and native path/refusal cases independently reject it.',
 'K0-5':'TOML stays valid and only AR-MV-INDEP.modules loses Kraken. Pinned four-adapter set and import-linter fixtures demand exactly those four.',
 'K0-6':'Native descriptor literal requires only HMAC_SHA512 and explicitly excludes HMAC (SHA256); wrong credential-kind tuple is a direct assertion.',
 'K0-7':'Complete original edit deletes the guard and changes branch polarity; foreign segments no longer raise in _host_of, while native AST guard test also detects it.',
 'K0-8':'Narrowing the captured path regex to derivatives v3 drops the default-deny obligation for unlisted versions; native v4 path fixtures and generated unlisted versions demand findings.',
 'K0-9':'The auth read-group is intentionally empty, with only exact api-keys/v3/check admitted. api-keys group opens unauthorized children; literal group pin and create-path refusal assert independently.',
 'KR0R-1':'PYTHON_FRAMES contains standalone originalChallenge/name, original_challenge attribute and signed_challenge argument; deleting identifier tokens loses these exact private-frame findings.',
 'KR0R-2':'PRIVATE_STREAM includes real JSON whitespace after separators; putting the Kraken frame check under whitespace gate drops these inputs without an unrelated constructor/import failure.',
 'KR0R-3':'PYTHON_FRAMES covers AST dict/call/subscript frames whose leaf values alone are harmless (event=challenge, feed=fills/account_log); removing _kraken_frame_keys loses structural private-frame findings.',
 'KR0R-4':'The native generated path includes an illegal odd character below a permitted group; segment-character refusal must remain active even where the group itself is allowlisted.',
 'KR0R-5':'Original named signing-form test explicitly includes api//v3/tickers, expected denied. Removing duplicate-separator rejection admits that exact native case.',
 'KR0R-6':'The captured fixture table contains /funding/v1/withdrawals and other classic funding paths as DENY; deleting the service base removes their SCOPE-STREAM findings.',
 'KR0R-7':'Exact package-specific /api/v3 signing forms are denied only inside the Kraken package; disabling the label fence loses native path and f-string findings, while elsewhere must stay clean.',
 'KR0R-8':'Native test pins the exact six L0 glob names and plants settlement.py with xbt. Deleting only settlement.py violates the literal set and actual scanned file list.',
 'KR0R-10':'PRIVATE_STREAM and PYTHON_FRAMES explicitly include feed=fills. Removing fills from the private-feed table loses those structural findings while naked fills remains a legitimate clean lookalike.',
}
records=[]
all_witnesses={}
for row in rows:
    original=originals[row['origin']['row_index']]
    assert row['original_row']==original and row['origin']['id']==original['id']
    assert row['path']==original['path'] and row['tests']==original['tests'] and row['primary_nodes']==original['tests']
    assert row['application']['old']==original['old'] and row['application']['new']==original['new']
    text=src(row['path'])
    assert row['base_sha256']==manifest['files'][row['path']]
    expected_kind='python_module' if row['path'].endswith('.py') else 'metadata'
    assert row['target_kind']==expected_kind,(row['id'],row['target_kind'])
    scope=row['application']['scope']
    region=text
    if scope is not None:
        node=defs(text)[scope]
        region=''.join(text.splitlines(keepends=True)[node.lineno-1:node.end_lineno])
    count=region.count(original['old'])
    witnesses=[witness(item) for item in row['primary_nodes']]
    all_witnesses.update({item['selector']:item for item in witnesses})
    record={'id':row['id'],'origin_id':original['id'],'origin_index':row['origin']['row_index'],
        'path':row['path'],'base_sha256':row['base_sha256'],'target_kind':row['target_kind'],
        'application_exact_original_old_new':True,'original_named_selectors_preserved':True,
        'scope':scope,'current_anchor_count':count,'witness_selectors':[item['selector'] for item in witnesses]}
    if row['status']=='READY':
        assert count==1 and all(item['current_named_function_exists'] for item in witnesses)
        assert text.count(original['old'])==1
        candidate=text.replace(original['old'],original['new'],1)
        candidate_sha=sha(candidate.encode())
        assert candidate_sha==author_proofs[row['id']]['candidate_mutant_sha256']
        if row['path'].endswith('.py'):
            ast.parse(candidate,filename=row['path'])
        else:
            before,after=tomllib.loads(text),tomllib.loads(candidate)
            expected=copy.deepcopy(before)
            contract,=[item for item in expected['tool']['importlinter']['contracts'] if item['id']=='AR-MV-INDEP']
            contract['modules'].remove('trader.adapters.kraken')
            assert after==expected
        record.update(status='SOURCE_REVIEW_CLOSED_ELIGIBLE_PENDING_NATIVE',candidate_mutant_sha256=candidate_sha,
            causal_named_assertion_rationale=causes[original['id']],syntax_or_toml_valid_without_execution=True)
    else:
        assert row['status']=='BLOCKED' and original['id'] in {'K0-10','KR0R-9'} and count==0
        record['status']='STAGE_SUPERSESSION_RECOMMENDED_ROOT_EXPLICIT_ZERO_CREDIT_DISPOSITION_PENDING'
    records.append(record)

plan=ROOT/'.cache/kr-design/PLAN.md'
lines=plan.read_text(encoding='utf-8').splitlines()
plan_evidence={**pin(plan),'excerpts':[{'first':first,'last':last,'lines':lines[first-1:last]} for first,last in [(932,937),(1024,1026),(1077,1080),(1090,1113),(432,446)]]}
kraken_rule_text=src('src/trader_domain/risk_inputs.py')
current_family_test=witness('tests/unit/domain/test_venues.py::test_the_kraken_instrument_rule_admits_crypto_perpetuals_only')
current_line_test=witness('tests/unit/domain/test_venues.py::test_the_kraken_row_is_a_venue_row_with_its_line_since_kr1')
current_name_test=witness('tests/architecture/test_venue_static.py::test_every_allowed_kraken_kernel_name_still_exists_so_that_no_row_can_hide_a_new_one')
line_text=src('src/trader_domain/venue_liquidation.py')
line_node=defs(line_text)['kraken_isolated_line']
line_source=ast.get_source_segment(line_text,line_node)
assert 'Fraction(terms.taker_fee_rate)' in line_source
assert 'MarginModel.KRAKEN_PF: kraken_isolated_line,' in line_text
assert 'families=frozenset({ContractFamily.CRYPTO_PERPETUAL, ContractFamily.UNKNOWN})' in kraken_rule_text
assert 'Kraken plan task KR1, which replaced the KR0 placeholder' in kraken_rule_text
assert '(_VENUE_LIQUIDATION, "kraken_isolated_line")' in src('tests/architecture/test_venue_static.py')
superseded=[
 {'id':'H4-KR0-K0-10','original_obligation':'Before KR1, UNKNOWN-only fail-closed placeholder must not admit crypto entries.',
  'authority':'KR0 PLAN1026 explicitly until KR1; KR1 PLAN1100-1101 explicitly replaces with {CRYPTO_PERPETUAL,UNKNOWN}; KC31 PLAN932-937 explicitly says KR twin replaces placeholder.',
  'current_source':{'path':'src/trader_domain/risk_inputs.py','sha256':manifest['files']['src/trader_domain/risk_inputs.py'],'lines':[461,483],
    'native_rule':'KRAKEN_PF families={CRYPTO_PERPETUAL,UNKNOWN}; no size fields/min_notional, min_qty_is_step,usd_settled.'},
  'current_tests':[current_family_test],
  'original_missing_selector_is_not_waived':'Original placeholder-named test is replaced by explicit KR1 positive/negative family contract; do not recreate the obsolete placeholder or claim a current kill.',
  'proposed_status':'SUPERSEDED','H4_credit':0,'runtime_needed_for_this_original_obsolete_fault':False},
 {'id':'H4-KR0-KR0R-9','original_obligation':'At KR0, an allow-pair for a not-yet-defined kraken_isolated_line must not be added as a scanner escape.',
  'authority':'KR1 PLAN1111 names this exact producer, PLAN436ff defines its financial line; current native allowlist comment explicitly says KR1 added the pair and pinned test.',
  'current_source':{'path':'src/trader_domain/venue_liquidation.py','sha256':manifest['files']['src/trader_domain/venue_liquidation.py'],
     'function_line':line_node.lineno,'function_end_line':line_node.end_lineno,'function_ast_sha256':sha(ast.dump(line_node,include_attributes=False).encode()),'function_source':line_source,
     'consumer':'_LINES[MarginModel.KRAKEN_PF] = kraken_isolated_line; existing native liquidation test requires PRICE65860 and isolated-only refusal.'},
  'current_tests':[current_name_test,current_line_test],
  'original_anchor_change_is_not_waived':'The exact originally unauthorized pair is now required and backed by the named actual function and two native assertions; removing it or transplanting old producer/test would violate current KR1.',
  'proposed_status':'SUPERSEDED','H4_credit':0,'runtime_needed_for_this_original_obsolete_fault':False},
]
assert pin(CAT)==cat_pin and pin(AUTHOR)==author_pin
overlay={'schema':'h4-disposition-overlay-v1','original_catalogue':cat_pin,
    'source_head':manifest['head'],'requires_root_explicit_disposition':True,
    'changes':[{'id':item['id'],'old_status':'BLOCKED','proposed_status':'SUPERSEDED','H4_credit':0,
               'basis':'Explicit KR1-stage authority/current producer/native tests; see kr4-source-review.json, not a generic stale-anchor exception.'} for item in superseded],
    'all_ready_payloads_selectors_target_kinds_unchanged':True,'runtime_credit':0}
save('kr4-supersession-metadata-overlay.json',overlay)
save('kr4-source-review.json',{
    'status':'INDEPENDENT_KR0_SOURCE_REVIEW_CLOSED_18_EXACT_ELIGIBLE_2_EXPLICIT_KR1_SUPERSESSIONS_PROPOSED',
    'issues':[],'original_catalogue':cat_pin,'author_review':author_pin,'original_retained_table':pin(original_path),
    'source_manifest':pin(ARCHIVE/'manifest.json'),'source_head':manifest['head'],'source_file_count':len(manifest['files']),
    'original_rows':20,'exact_source_eligible':18,'root_superseeded_zero_credit_proposals':2,
    'runtime_helper_kinds':'Every Python helper/test target is python_module (including scope.py and test_venue_static.py); pyproject.toml is metadata. No weakening or repair overlay necessary for existing target-kind declarations.',
    'rows':records,'current_original_named_witnesses':list(all_witnesses.values()),
    'stage_supersession_authority':plan_evidence,'supersessions':superseded,
    'metadata_overlay':pin(OUT/'kr4-supersession-metadata-overlay.json'),
    'native_policy':'18 source-eligible rows are not guaranteed kills or accepted. Root must deduplicate complete payloads against accepted current faults, then fresh native baseline/mutant/restore + independent raw causal review. No old kill donation; incidental import/setup/name errors receive no automatic credit.',
    'frozen_author_artifacts_unchanged':True,'source_tests_shared_docs_Git_edits':0,
    'project_imports':0,'native_or_pytest_or_mutant_runs':0,'H4_credit':0,'phase_acceptance':False,
    'generator_sha256':sha(Path(__file__).read_bytes())})
print(json.dumps({'status':'CLOSED_SOURCE_REVIEW','review_sha256':sha((OUT/'kr4-source-review.json').read_bytes()),'overlay_sha256':sha((OUT/'kr4-supersession-metadata-overlay.json').read_bytes())}))
