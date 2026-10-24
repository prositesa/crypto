"""Reconcile the original frozen1031 metadata against first1005, no trial replay."""
from __future__ import annotations
from collections import Counter
import hashlib
import json
from pathlib import Path

ROOT=Path('C:/Users/NSDAA/CRYPTO')
CACHE=ROOT/'.cache/continuation-20261024'
HERE=Path(__file__).parent
H4=CACHE/'h4-execution'
def load(path): return json.loads(path.read_text(encoding='utf-8'))
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
overlay_path=H4/'obligations/phase4-closure-proposed/overlay.json'
summary_path=overlay_path.with_name('summary.json')
accepted_path=H4/'acceptance/first1005.json'
r0_path=H4/'packs/r0-r8-205-all-cef/catalogue.json'
old,summary,cur,r0=map(load,(overlay_path,summary_path,accepted_path,r0_path))
assert len(old['original_obligations'])==summary['original_rows_indexed']==1031
assert sha(overlay_path)==summary['overlay_sha256']=='6484966ff2276cd7bc8ae77722bdce1638560ea6a980b6f04242f5287efdaef9'
assert sha(accepted_path)=='08504c291856909b146217f0ed161202fc059021c637bf12c1deb097aebaad7f'
def key(row):
    targets=row.get('targets')
    if targets: return tuple(sorted((t['path'],t['mutant_sha256']) for t in targets))
    return ((row['path'],row['mutant_sha256']),)
byid={r['id']:r for r in cur['kill_table']}
bykey={key(r):r for r in cur['kill_table']}
assert len(byid)==len(bykey)==1005
witnesses={r['id']:r for r in cur['additional_original_witnesses']}
for witness in witnesses.values():
    assert key(witness)==key(byid[witness['same_complete_payload_as']])
aliases={original['id']:alias['canonical'] for alias in r0['aliases'] for original in alias['originals']}
rows=[]
all_task_keys=set()
for index,row in enumerate(old['original_obligations']):
    base={k:row[k] for k in ['task','original_id','original_authority']}
    base['overlay_row_index']=index
    base['historical_overlay_status']=row['status']
    if 'original_row_index' in row: base['original_row_index']=row['original_row_index']
    if row['status']=='PRESERVED_DOCUMENTED_EQUIVALENCE_DISPOSITION':
        base.update({'current_disposition':'PRESERVED_EQUIVALENCE_ZERO_CREDIT','accepted_payloads':[],
          'scope_limit':cur['R9_disposition']['scope_limit'] if row['task']=='R9' else 'Original two documented session equivalences; no native kill credit.'})
    elif row['task']=='KR0' and row['original_id'] in {'K0-10','KR0R-9'}:
        authority=next(r for r in cur['KR0_originals_resolution']['preserved_root_supersessions_zero_credit'] if r['id']=='H4-KR0-'+row['original_id'])
        base.update({'current_disposition':'ROOT_APPROVED_SUPERSEDED_ZERO_CREDIT','accepted_payloads':[],'authority':authority})
    else:
        names=[row.get('acceptance_entry'),row.get('accepted_canonical'),row.get('normalized_id')]
        if row['task']=='KR0': names.append('H4-KR0-'+row['original_id'])
        if row['task']=='KR12': names.append('H4-KR12-'+row['original_id'])
        if row['task'] in {'MV0','MV1'}: names.append('H4-'+row['task']+'-'+row['original_id'])
        hits=[n for n in names if n in byid]
        mapping='EXACT_EXISTING_ACCEPTANCE_OR_NORMALIZED_ID'
        witness=None
        if not hits:
            witness=next((witnesses[n] for n in names if n in witnesses),None)
            if witness:
                hits=[witness['same_complete_payload_as']]
                mapping='ACTUAL_ADDITIONAL_ORIGINAL_WITNESS_SAME_COMPLETE_PAYLOAD_ZERO_EXTRA'
        if not hits:
            alias=next((aliases[n] for n in names if n in aliases),None)
            if alias:
                assert alias in byid
                hits=[alias]
                mapping='EXPLICIT_ORIGINAL_R2_CANONICAL_ALIAS_UNION_WITNESSES_ZERO_EXTRA'
        identity=row.get('target_identity')
        targetkey=tuple(sorted((t[0],t[-1]) for t in identity)) if identity else None
        if not hits and targetkey in bykey:
            hits=[bykey[targetkey]['id']]
            mapping='PINNED_COMPLETE_TARGET_IDENTITY_EXPLICIT_ALIAS_ZERO_EXTRA'
        if row['task']=='MV0' and row['original_id']=='M0-8':
            hits=sorted(n for n in byid if n.startswith('H4-MV0-M0-8-'))
            assert len(hits)==4
            mapping='ONE_ORIGINAL_OBLIGATION_REQUIRES_FOUR_ACTUAL_SPELLING_PAYLOADS'
        assert hits,(row['task'],row['original_id'])
        hits=sorted(set(hits))
        if targetkey is not None:
            assert len(hits)==1 and key(byid[hits[0]])==targetkey,(row['task'],row['original_id'],'identity')
        payloads=[]
        for hit in hits:
            accepted=byid[hit]
            payloads.append({'accepted_id':hit,'complete_target_key':key(accepted),
                'native_log':accepted['native_log'],'peer_review_sha256':accepted['peer_review_sha256'],
                'status':accepted['status'],'scope_limit':accepted.get('scope_limit')})
            all_task_keys.add(key(accepted))
        base.update({'current_disposition':'COVERED_BY_ROOT_ACCEPTED_CAUSAL_PAYLOAD_OR_REQUIRED_NAMED_WITNESS',
          'mapping_authority':mapping,'accepted_payloads':payloads,'new_credit_awarded_by_this_review':0})
        if witness: base['additional_actual_original_witness']=witness
    rows.append(base)

counts=Counter(r['current_disposition'] for r in rows)
assert counts=={
 'COVERED_BY_ROOT_ACCEPTED_CAUSAL_PAYLOAD_OR_REQUIRED_NAMED_WITNESS':1015,
 'PRESERVED_EQUIVALENCE_ZERO_CREDIT':14,
 'ROOT_APPROVED_SUPERSEDED_ZERO_CREDIT':2},counts
own=[r for r in cur['kill_table'] if r['id'].startswith('H4-OWN-')]
indep=[r for r in cur['kill_table'] if r['id'].startswith('H4-INDEP') or r['id'].startswith('INDEP')]
assert len(own)==20 and len(indep)==1,(len(own),len(indep))
assert not all_task_keys.intersection(key(r) for r in own+indep)
assert all_task_keys|{key(r) for r in own+indep}==set(bykey)
assert len(all_task_keys)==984
edges=sum(len(r['accepted_payloads']) for r in rows)
assert edges==1018 and edges-len(all_task_keys)==34
ctx=sorted(r['id'] for r in cur['kill_table'] if r['id'].startswith('H4-KR1-second-CTX-'))
assert len(ctx)==4
per_task={task:dict(Counter(r['current_disposition'] for r in rows if r['task']==task)) for task in sorted({r['task'] for r in rows})}

result={
 'status':'ORIGINAL1031_METADATA_DISPOSITIONS_RECONCILED_FIRST1005_NO_NEW_CREDIT',
 'authority_pins':{str(p.relative_to(CACHE)):sha(p) for p in (overlay_path,summary_path,accepted_path,r0_path)},
 'scope':'Original1031 frozen obligation rows from the lead-authorized overlay, updated only in this new receipt by exact acceptedIDs/complete-target keys/additional actual original-witness provenance. Original overlay/acceptance/raw bytes remain unchanged.',
 'counts':{'original_obligations':1031,'covered_causal_original_obligations':1015,
   'documented_equivalences_zero_credit':14,'approved_superseded_zero_credit':2,
   'original_task_unique_actual_complete_payloads':984,
   'one_M0_8_obligation_actual_spellings':4,'M0_8_extra_payloads_not_extra_obligations':3,
   'original_payload_witness_edges_including_four_spellings':1018,
   'duplicate_alias_edges_zero_extra_credit':34,
   'separate_actual_own20':20,'separate_actual_INDEP02':1,
   'total_unique_accepted_payloads':1005,'unresolved_original_rows':0},
 'equations':[
   '1031 originals =1015 causally covered original obligations +14 documented equivalences +2 root-approved supersessions.',
   '1015 original obligations +3 extra required M0-8 spellings =1018 witness-payload links;34 duplicate/alias links yield984 distinct taskfault payloads.',
   '984 taskfault payloads +20 genuinelynew own faults +1 actual INDEP02 fault =1005 accepted unique complete payloads.',
   'Therefore1005 is not the number of original obligations and1031-1005 is not a meaningful unresolved count.',
 ],
 'per_task_counts':per_task,
 'equivalence_ids':[(r['task'],r['original_id']) for r in rows if r['current_disposition']=='PRESERVED_EQUIVALENCE_ZERO_CREDIT'],
 'superseded_ids':[(r['task'],r['original_id']) for r in rows if r['current_disposition']=='ROOT_APPROVED_SUPERSEDED_ZERO_CREDIT'],
 'stale_CTX_prose_correction':{'inherited_remaining_disposition_preserved':cur['remaining_disposition'],
   'actual_accepted_CTX_ids':ctx,'current_runtime_holds':0,
   'meaning':'These4 were later actually executed/qualified in KR1-CTX4-CEF and added to first753 onward. Inherited prose is historical/stale; no rerun or rawINFRA relabel. Exact narrow semantic qualifications remain root-owned.'},
 'original_rows':rows,
 'boundaries':[
   'No old mutation list/source/oracle review replay, tests or campaigns are performed. Existing actual accepted native causes and manual qualifications are referenced, not reclassified.',
   'The1031 table is the explicitly frozen scope: separate H1/H2/H3 diagnostic controls, laterMV/SI/FV tasks and unverified hypothetical tables are not fabricated as extra obligations or silently declared complete.',
   'All1031 current metadata dispositions are now accounted for, but fullH4/Phase4 acceptance still requires final-source applicability, actual authoritative gates/thorough and report/batch closure. This receipt itself changes no root acceptance flag.',
 ],
 'execution':{'project_imports':0,'tests':0,'mutants':0,'native_processes':0,'git_or_tracked_writes':0,'fresh_credit':0},
 'H4_full_acceptance':False,'phase_acceptance':False}
out=HERE/'original1031-disposition-review.json'
out.write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'path':str(out),'sha256':sha(out),'counts':result['counts']}))
