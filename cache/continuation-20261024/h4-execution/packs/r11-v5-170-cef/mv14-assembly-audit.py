"""Independently check assembly/de-duplication only; never run project or tests."""
import ast
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path

BASE=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024')
H4=BASE/'h4-execution'
OUT=H4/'packs/r11-v5-170-cef'
SOURCE=BASE/'linux-archives/P4-H4-041-BOUNDARY/source'
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def digest(raw):return hashlib.sha256(raw).hexdigest()
def matches(a,b):return a==b or a.startswith(b+'[')
pack=read(OUT/'catalogue.json');dedup=read(OUT/'dedup.json');prep=read(OUT/'preparation.json')
manifest_path=BASE/'linux-archives/P4-H4-041-BOUNDARY/manifest.json'
manifest=read(manifest_path)
originals={};input_pins={}
for folder,catalogue_pin,review_pin in pack['source_reviews']:
    p=H4/'packs/r11-reviewed'/folder
    assert sha(p/'catalogue.json')==catalogue_pin and sha(p/'review.json')==review_pin
    input_pins[str(p/'catalogue.json')]=catalogue_pin;input_pins[str(p/'review.json')]=review_pin
    for row in read(p/'catalogue.json')['mutations']:
        assert row['id'] not in originals
        originals[row['id']]=row
assert len(originals)==201 and sorted(x['origin']['row_index'] for x in originals.values())==list(range(267,468))
ready={k:v for k,v in originals.items() if v['status']=='READY'}
held={k:v for k,v in originals.items() if v['status']=='BLOCKED'}
assert len(ready)==180 and len(held)==21
assert len(pack['mutations'])==170 and all(x['status']=='READY' for x in pack['mutations'])
assert pack['ready_original_rows']==180 and pack['held_original_rows']==21 and pack['reviewed_original_rows']==201
assert pack['fresh_credit']==0 and pack['source_head']==manifest['head']=='cef0f2a9ab1b2dae56a2bbc97db867409796cc79'
assert len(manifest['files'])==1257 and pack['source_manifest_sha256']==sha(manifest_path)
assert prep['catalogue_sha256']==sha(OUT/'catalogue.json') and prep['dedup_sha256']==sha(OUT/'dedup.json')
texts={};trees={};source_pins={}
def fault_key(row):
    path=row['path']
    if path not in texts:
        raw=(SOURCE/path).read_bytes();pin=digest(raw)
        assert pin==manifest['files'][path]
        source_pins[path]=pin;texts[path]=raw.decode('utf-8');trees[path]=ast.parse(texts[path],filename=path) if path.endswith('.py') else None
    assert source_pins[path]==row['base_sha256'],row['id']
    app=row['application'];assert app['kind']=='scoped_replace'
    node=trees[path]
    if app.get('scope'):
        for part in app['scope'].split('.'):
            candidates=[x for x in node.body if isinstance(x,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and x.name==part]
            assert len(candidates)==1,(row['id'],part)
            node=candidates[0]
        lo,hi=node.lineno,node.end_lineno
    else:lo,hi=1,len(texts[path].splitlines())
    lines=texts[path].splitlines(keepends=True)
    body=''.join(lines[lo-1:hi]);assert body.count(app['old'])==1,row['id']
    changed=''.join(lines[:lo-1])+body.replace(app['old'],app['new'],1)+''.join(lines[hi:])
    candidate=digest(changed.encode())
    if 'candidate_mutant_sha256' in row:assert candidate==row['candidate_mutant_sha256'],row['id']
    return path,candidate
original_groups=defaultdict(list)
for row in ready.values():original_groups[fault_key(row)].append(row)
assert len(original_groups)==170
actual_keys=set();covered=set();groups=[]
for row in pack['mutations']:
    key=fault_key(row);assert key in original_groups and key not in actual_keys
    actual_keys.add(key);members=original_groups[key]
    assert row['id'] in {x['id'] for x in members}
    origin=ready[row['id']]
    assert all(row[k]==origin[k] for k in ('application','base_sha256','path','origin','legacy_table','expected_assertion'))
    primaries=sorted({p for x in members for p in x['primary_nodes']})
    all_tests=sorted({p for x in members for p in x['tests']})
    tests=[p for p in all_tests if not any(p!=q and matches(p,q) for q in all_tests)]
    assert row['primary_nodes']==primaries and row['tests']==tests,row['id']
    assert all(any(matches(p,q) for q in row['tests']) for p in primaries)
    if len(members)>1:
        saved=row['same_payload_original_aliases']
        assert {x['id'] for x in saved}=={x['id'] for x in members}
        for alias in saved:
            original=ready[alias['id']]
            assert all(alias[k]==original[k] for k in ('origin','tests','primary_nodes'))
    covered.update(x['id'] for x in members)
    groups.append({'canonical':row['id'],'target_key':key,'originals':[x['id'] for x in members],
                   'original_primary_lists':{x['id']:x['primary_nodes'] for x in members},'runtime_tests':tests,'runtime_primary_nodes':primaries,
                   'payload_and_selector_union_exact':True,'runtime_credit':0})
assert covered==set(ready) and not(covered&set(held))
alias_groups=[g for g in groups if len(g['originals'])>1]
assert len(alias_groups)==7 and sum(len(g['originals'])-1 for g in alias_groups)==10
assert len(dedup['same_payload_alias_groups'])==7 and not dedup['pending_original_exact_witness_aliases_skipped']
for d in dedup['same_payload_alias_groups']:
    actual=next(g for g in groups if g['canonical']==d['canonical'])
    assert tuple(d['target_key'])==tuple(actual['target_key'])
    assert {x['id'] for x in d['aliases']}==set(actual['originals']) and d['extra_distinct_credit']==0

prior_runs=('OWN20-0431127','R10-0431127','R9-0431127','REMAINING-0431127','SMALL-CONTRACTS-CEF','R9-041-BOUNDARY','R11-57-CEF','R11-165-CEF','R0-R8-169-CEF')
prior_keys=defaultdict(list)
prior_pins={};prior_unsupported=[]
for run in prior_runs:
    bundle_dir=H4/'bundles'/run
    cat_path=bundle_dir/'catalogue.json';request_path=H4/'runs'/run/'host-request.json'
    cat=read(cat_path);request=read(request_path)
    selected=set(request['selected_ids'])
    result_path=H4/'runs'/run/'results.json'
    result=read(result_path)
    prior_pins[str(cat_path)]=sha(cat_path);prior_pins[str(request_path)]=sha(request_path);prior_pins[str(result_path)]=sha(result_path)
    for old in cat['mutations']:
        if old['id'] not in selected:continue
        try:key=fault_key(old)
        except (AssertionError,KeyError) as error:
            prior_unsupported.append({'run':run,'id':old['id'],'reason':str(error)})
            continue
        trials=[x for x in result['results'] if x['id']==old['id']]
        prior_keys[key].append({'run':run,'id':old['id'],'tests':old['tests'],'primary_nodes':old['primary_nodes'],
                               'native_run_status':result['status'],'actual_mutation_trials':len(trials),
                               'actual_trial_statuses':[x['status'] for x in trials]})
assert not prior_unsupported,prior_unsupported
overlap=actual_keys&set(prior_keys)
witnesses=dedup['new_named_witness_extensions_zero_extra_credit']
assert len(overlap)==len(witnesses)==4
assert {w['id'] for w in witnesses}=={'H4-R11-R8-M51','H4-R11-R8-M54','H4-R11-AMD3-M3','H4-R11-AMD3-M15'}
witness_reviews=[]
for w in witnesses:
    row=next(x for x in pack['mutations'] if x['id']==w['id'])
    key=fault_key(row);assert key==tuple(w['target_key']) and key in overlap and w['extra_distinct_credit']==0
    prior=prior_keys[key]
    assert all(any(p['run']==run and p['id']==identity for p in prior) for run,identity in w['prior'])
    old_primaries={node for p in prior for node in p['primary_nodes']}
    new_primaries=[node for node in row['primary_nodes'] if not any(matches(node,p) for p in old_primaries)]
    assert new_primaries==w['new_primary_witnesses']
    assert all('::' in x for x in row['tests'])
    witness_reviews.append({'id':w['id'],'target_key':key,'new_witnesses':new_primaries,'prior':prior,
                            'selected_for_actual_new_witness_execution':True,'extra_unique_credit':0,
                            'prior_original_witness_still_pending_if_no_trial':any(p['actual_mutation_trials']==0 for p in prior)})
assert len(actual_keys-overlap)==166
assert dedup['selected_payload_trials']==prep['selected_payload_trials']==170
assert dedup['new_unique_faults']==prep['new_unique_faults']==166

bundle_dir=H4/'bundles/R11-V5-170-CEF'
bundle=read(bundle_dir/'bundle.json')
assert sha(bundle_dir/'bundle.json')==prep['bundle_sha256']
assert sha(bundle_dir/'catalogue.json')==sha(OUT/'catalogue.json')==bundle['catalogue_sha256']
assert bundle['source_head']==pack['source_head'] and bundle['source_manifest_sha256']==sha(manifest_path)
assert all(sha(bundle_dir/name)==pin for name,pin in bundle['harness_sha256'].items())
scratch_pins={name:sha(H4/'harness-v2-scratch-only'/name) for name in ('common.py','fresh_pytest.py','host.py','inner.py')}
assert all(sha(bundle_dir/name)==pin for name,pin in scratch_pins.items())
assert all(sha(Path(path))==pin for path,pin in input_pins.items())
assert all(sha(SOURCE/path)==pin for path,pin in source_pins.items())
receipt={'schema':'h4-r11-v5-170-independent-assembly-review-v1','status':'CLOSED_ASSEMBLY_DEDUP_AND_PIN_REVIEW_NO_NATIVE_ACCEPTANCE',
 'source_head':pack['source_head'],'source_files':1257,'catalogue_sha256':sha(OUT/'catalogue.json'),'dedup_sha256':sha(OUT/'dedup.json'),
 'preparation_sha256':sha(OUT/'preparation.json'),'bundle_sha256':sha(bundle_dir/'bundle.json'),
 'counts':{'original_frozen_rows':201,'READY_originals':180,'held_originals_excluded':21,'physical_trials':170,
           'internal_alias_groups':7,'internal_alias_rows_collapsed':10,'new_relative_to_global_planned_payloads':166,'new_named_witness_rows_same_payload':4},
 'exact_source_review_inputs':input_pins,'all_201_originals_still_preserved_at_original_frozen_inputs':True,
 'selected_rows_complete_target_hash_unique':True,'all180_READY_originals_covered_once_by_payload':True,'all_original_primary_lists_preserved':True,
 'selectors':'Only original named tests. Parent function selectors cover their original param children without duplicate pytest selection; runtime primary_nodes preserve the full original union. No producer/oracle re-review or test rewrite.',
 'groups':groups,'new_witness_reviews':witness_reviews,'planned_universe_catalogue_and_raw_pins':prior_pins,
 'planned_overlap_caveat':'166 is relative to the explicit global PLANNED pack universe. Only AMD3-M3 has a prior actual R9 mutant trial among these4. R8-M51/M54 R0-169 and AMD3-M15 R11-165 previously stopped at baselines, so their old kill_switch/verify_independence witness obligations remain pending. This receipt grants zero actual old or new credit; later acceptance must globally de-duplicate completed full payload hashes regardless of run order.',
 'alias_acceptance_caveat':'Future native causal review must confirm actual named failures for retained original aliases/param witnesses before closing their obligations. A canonical parent failure alone does not establish every child primary failed; all raw original primary lists are available for that audit.',
 'reviewed_target_pins':source_pins,'scratch_only_validated_harness_pins':scratch_pins,
 'scratch_runtime_review':{'path':str(H4/'packs/scratch-parent-validation/mv14-runtime-review.json'),'sha256':sha(H4/'packs/scratch-parent-validation/mv14-runtime-review.json')},
 'fresh_kill_credit':0,'native_tests_mutants_imports_Docker_started_by_reviewer':0,'old_catalogues_or_source_edited':False,'acceptance_complete':False}
target=OUT/'mv14-assembly-review.json'
target.write_text(json.dumps(receipt,indent=2,sort_keys=True)+'\n',encoding='utf-8')
print(json.dumps({'status':receipt['status'],'counts':receipt['counts'],'receipt_sha256':sha(target)}))
