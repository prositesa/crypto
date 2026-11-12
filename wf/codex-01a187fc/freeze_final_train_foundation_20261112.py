from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,os,subprocess
R=Path('C:/Users/NSDAA/CRYPTO'); F=R/'.claude/worktrees/p56-final-integration'; E=R/'.cache/p6-full-closure/final-train-foundation-20261112'
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
def git(*args,cwd=F,raw=False):
    out=subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=cwd,env=env)
    return out if raw else out.decode('utf-8').strip()
def io(p):
    assert p.is_absolute() and p.is_relative_to(R) and '..' not in p.parts
    return Path('\\\\?\\'+str(p))
def metadata(head):
    result={}
    for row in git('ls-tree','-r','-z',head,raw=True).split(b'\0'):
        if not row: continue
        info,path=row.split(b'\t',1);mode,kind,oid=info.decode('ascii').split();name=path.decode('utf-8')
        result[name]={'mode':mode,'type':kind,'oid':oid}
    return result
claim=json.loads((E/'CLAIM.json').read_bytes()); assert git('branch','--show-current')==claim['branch']
assert not git('status','--porcelain')
merged=git('rev-parse','HEAD'); docs={'AGENTS.md','docs/HANDOFF.md','docs/spec/mistakes-ledger.md'}
suppliers={n:json.loads((E/f'merge-{n}/RESULT.json').read_bytes()) for n in [170,171,172]}
sources={name:(n,record['head']) for n,record in suppliers.items() for name in record['source_names']}
base_meta=metadata(claim['main']);merged_meta=metadata(merged)
changed={name for name in set(base_meta)|set(merged_meta) if base_meta.get(name)!=merged_meta.get(name)}
assert changed==set(sources)|docs
assert 'deploy/router/bootstrap.toml' not in merged_meta
assert not git('diff','--name-only','f40793de6c6c00f651ea9d349cb62be04cc7942d','2e7f96937bb7b7a531101912c71a582917eceb63','--',':(exclude)docs/HANDOFF.md')
physical={}
for name,(number,head) in sources.items():
    assert merged_meta[name]==metadata(head)[name]
    raw=(F/name).read_bytes(); blob=git('show',merged+':'+name,raw=True)
    assert raw==blob
    physical[name]={'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),'git':merged_meta[name],'supplier_pr':number,'supplier_head':head}
root=R/'.cache/p6-full-closure'
rows={170:(root/'claude-si9-operating-inventory-20261109/route-b/governed-stage1-transport-v1/sync-deploy-mutex-lifecycle-v1/elapsed-wait-proposal-v1','ROOT_ELAPSED_WAIT_SOURCE_REVIEW.json','PRE-P6-LOCK3A8-A','DIAG-P6-LOCK3A8-ARM-A',1914,20),171:(root/'native-execution-prerequisites-20261107/local-snapshot-name-v1','RECON_LOCAL_SNAPSHOT_NAME_INTEGRATED_SOURCE_REVIEW.json','PRE-P56-SNAPSHOTF407-A','DIAG-P56-SNAPSHOTF407-ARM-A',1923,7),172:(root/'native-execution-prerequisites-20261107/worker-parent-death-current-input-v1/source-current-v1/outer-runner-remedy-v1','ROOT_OUTER_RUNNER_FIXED_SOURCE_REVIEW.json','PRE-P6-PARENTD1B-A','DIAG-P6-PARENTD1B-ARM-A',10,10)}
evidence={}
qualified={170:claim['supplier_heads']['170'],171:'f40793de6c6c00f651ea9d349cb62be04cc7942d',172:claim['supplier_heads']['172']}
for n,(directory,review,local,native,local_count,native_count) in rows.items():
    evidence[n]={}
    for kind,relative in [('review',review),('pregate','current-pregate/RESULT.json'),('local',local+'/ROOT_ACTUAL_RESULT.json'),('native',native+'/ROOT_ACTUAL_RESULT.json')]:
        p=io(directory/relative); raw=p.read_bytes(); value=json.loads(raw)
        assert value['head']==qualified[n]
        if kind=='review': assert value['status']=='CLOSED0_SOURCE_ONLY'
        else: assert value['exit']==0
        if kind in {'local','native'}:
            assert value['identity']=='PROVEN_CLEAN_AND_UNCHANGED' and value['verdict']=='GREEN'
            assert value['outcomes']['passed']==(local_count if kind=='local' else native_count)
            assert value['deselected']==0
        if kind=='native': assert value['scope']=='DIAGNOSTIC_NOT_QUALIFYING'
        evidence[n][kind]={'path':str((directory/relative).relative_to(R)).replace('\\','/'),'sha256':hashlib.sha256(raw).hexdigest(),'qualified_head':value['head'],'status':value.get('status',value.get('verdict')),'outcomes':value.get('outcomes'),'scope':value.get('scope')}
    diff_names=git('diff','--name-only',qualified[n],merged).splitlines()
    assert set(diff_names)<=set(sources)|docs|{'docs/spec/readme-answers.md'}
    evidence[n]['changed_inputs_in_composition']=diff_names
current_main=git('rev-parse','main'); current_meta=metadata(current_main)
main_drift=[n for n in set(base_meta)|set(current_meta) if base_meta.get(n)!=current_meta.get(n)]
assert all(n=='AGENTS.md' or n.startswith('docs/') for n in main_drift)
pending_refs=['codex/p5-quality-copy-baseline','codex/p5-http-cleanup-676','codex/p5-paper-operating-recovery','claude/p5-primary-receiver','claude/p6-si9-init']
pending={name:git('for-each-ref','--format=%(objectname)',f'refs/heads/{name}',cwd=R) or None for name in pending_refs}
p=F/'docs/HANDOFF.md'; old=p.read_text(encoding='utf-8'); text=old
text=text.replace('- **Foundation integration ', '- **Historical foundation step ')
note=f'\n- **CURRENT final-train foundation Root/final_train_prepare / win-naji:** Ordinary source integration is prepared on `{claim["branch"]}` from main `{claim["main"]}` with exact PR170 `{claim["supplier_heads"]["170"]}`, PR171 `{claim["supplier_heads"]["171"]}` and PR172 `{claim["supplier_heads"]["172"]}`. All FIVE non-doc files equal supplier blobs and physical bytes; every other non-doc Git entry stays equal to base main. Docs union preserves current rules/status plus missing supplier lessons/history. Reused supplier reviews closed; local1914/1923+oneapprovedskip/10 and diagnosticARM20/7/10 are recorded as original evidence, NOT current composition acceptance. No tests/gates/native/RouterOS/main merges ran here. Current main `{current_main}` differs from base only in docs. Current qualification/static affected checks, one final combined gate/review, exact-head merges and actual deployment/phase acceptance remain due. Inflight quality/AnyIO/S9/PRIMARY/RouteB are EXCLUDED. Frozen source/evidence/dependency packet: `.cache/p6-full-closure/final-train-foundation-20261112/FOUNDATION.json`. Root takes the next source/review/gate decision.\n\n'
i=text.index('\n',text.index('## Now'))+1;text=text[:i]+note+text[i:]
lines=text.splitlines(); matched=0
for i,line in enumerate(lines):
    if line.startswith('- **ROOT priority merge queue CURRENT'):
        lines[i]='- **ROOT priority merge queue CURRENT (foundation prepared, no merge ACK):** TRAIN6F/TRAIN7 are already on main; old train-20261109a is an ancestor. The new codex/p56-final-integration foundation contains exact PR170/171/172 source only, ordinary merge history, five supplier-identical non-doc files. Remaining quality/AnyIO/S9/PRIMARY/RouteB and all other product/release inputs stay with their current owners; their inclusion/acceptance is not implied. Root qualifies current composition and assembles ONE final complete carrier before final whole x86/router gates, integrated review and verified PR merges. No auto-merge, native slot release or full5/6 claim.'
        matched+=1
assert matched==1
text='\n'.join(lines)+'\n'
row='| P5/6 final-train tool foundation | Root/final_train_prepare / win-naji | PREPARED source-only codex/p56-final-integration: exact PR170/171/172 ordinary merges; five non-doc blobs held, original review/local/diagnosticARM receipts reused. Current composition checks/final complete train/review/verifiedmerge/phase acceptance OPEN. FOUNDATION.json contains exact heads, physical source hashes and remaining dependency boundary. |\n'
i=text.index('| Phase 5 full closure |');text=text[:i]+row+text[i:]
assert p.read_text(encoding='utf-8')==old;p.write_text(text,encoding='utf-8')
l=F/'docs/spec/mistakes-ledger.md'; old=l.read_text(encoding='utf-8')
l.write_text(old+'\nThe first foundation freeze guard also refused the newer docs/spec/readme-answers.md input when comparing the assembled source with its historical suppliers. This stopped before commit or packet publication. Actual diff names were measured: only the five selected source paths and four documentation inputs differ. The guard now names that fourth document explicitly and records every changed input rather than assuming an unchanged test AST implies an unchanged composed environment (existing dependency-integration rule). No source or gate result was relaxed or promoted.\n',encoding='utf-8')
git('add','docs/HANDOFF.md','docs/spec/mistakes-ledger.md');git('commit','-m','docs: freeze exact final-train tool foundation and remaining inputs')
head=git('rev-parse','HEAD'); final_meta=metadata(head)
final_doc_delta={'docs/HANDOFF.md','docs/spec/mistakes-ledger.md'}
assert {n:v for n,v in final_meta.items() if n not in final_doc_delta}=={n:v for n,v in merged_meta.items() if n not in final_doc_delta}
assert not git('status','--porcelain')
data={'status':'PREPARED_SOURCE_ONLY_UNQUALIFIED_COMPOSITION','head':head,'tree':git('rev-parse','HEAD^{tree}'),'branch':claim['branch'],'worktree':str(F),'base_main':claim['main'],'latest_main_observed':current_main,'latest_main_drift_docs_only':main_drift,'supplier_heads':claim['supplier_heads'],'supplier_qualified_heads':qualified,'ordinary_merge_commits':{n:v['merge_commit'] for n,v in suppliers.items()},'source_files':physical,'all_other_non_doc_git_entries_exact_base':True,'tracked_count':len(final_meta),'protected_name':'ABSENT_IN_ALL_ACTUAL_INPUT_TREES; never physical inspected','supplier_evidence':evidence,'pending_refs_observed_not_integrated':pending,'remaining':['Root current-composition pregate and actual affected checks','Inflight quality/AnyIO/S9/PRIMARY/RouteB and remaining owner inputs not accepted by this foundation','ONE final complete carrier x86 and nativeA/B whole gates, integrated review','Exact-head ordinary PR merges verified on GitHub','Required deployment/release/user acceptance and full phase scope'],'tests_or_gates_run_here':False,'no_main_or_router_change':True,'created_utc':datetime.now(timezone.utc).isoformat()}
out=E/'FOUNDATION.json'; assert not out.exists();out.write_text(json.dumps(data,indent=2)+'\n',encoding='utf-8')
(E/'INPUT_DELTA_REFUSAL.json').write_text(json.dumps({'first_freeze':'REFUSED before source/doc changes or packet publication','cause':'Newer readme-answers input outside initially named three-document set','actual_delta':'The five selected source paths and explicitly named four documentation inputs only','repair':'Strict guard names readme-answers and complete input delta is recorded; composition still UNQUALIFIED'},indent=2)+'\n',encoding='utf-8')
(E/'GIT_METADATA.json').write_text(json.dumps(final_meta,indent=2)+'\n',encoding='utf-8')
git('push','origin',claim['branch'])
print(json.dumps({'head':head,'tree':data['tree'],'count':data['tracked_count'],'foundation_sha256':hashlib.sha256(out.read_bytes()).hexdigest(),'source_paths':list(sources),'latest_main_docs_only':main_drift}))
