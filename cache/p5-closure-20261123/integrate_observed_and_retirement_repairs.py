"""Ordinary exact seven-path source union with both complete ledger histories."""
from pathlib import Path
import importlib.util
import json

ROOT=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
CANON=Path('C:/Users/NSDAA/CRYPTO')
BASE='984f1fa54a4bea4e3cca2d83b976cfbcf1527e27'
STORE='7bca3c0ef1638ffb71b65d74cf47890cbe4a803d'
RUNTIME='bd1e8cab190af7b5433e66c1c6612303df1bfde6'
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    value=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value
g=module('current_repairs_union_git',ROOT/'.cache/p5-closure-20261123/checked_git_evidence.py')
c=module('current_repairs_union_commit',CANON/'_wf/codex-01a20b61/checked_commit.py')
def blob(ref,path):
    return g.runner(['git','-C',str(ROOT),'show',ref+':'+path]).stdout
initial=g.git(ROOT,'rev-parse','HEAD')
assert initial=='ef32a68b3dfe222123538398b5a972ba009008a2' and not g.git(ROOT,'status','--porcelain')
assert not g.git(ROOT,'diff','--name-only',BASE,initial,'--','.',':(exclude)docs/**')
out=CANON/'.cache/integration/p5-continuity-20261124/observed-retirement-current-union-20261125'
out.mkdir(exist_ok=False)
expected={}
steps=(
 ('observed-source','3732f7b55155b0759f173cd35edc8727e2199249','a7a3c458598e8e3cfef0959d7b0829e730e85557','codex/p5-observed-source-reuse-20261125',STORE),
 ('retirement','3f6ba524418bb6a9eaff404f9d8bcf45ef5b8d91','d9589a886ed72ed608646f548b5ecccdcfbe53ac','codex/p5-runtime-retirement-test-20261125',RUNTIME),
)
completed=[]
for name,incoming,base,branch,source in steps:
    before=g.git(ROOT,'rev-parse','HEAD')
    assert not g.git(ROOT,'status','--porcelain')
    g.git(ROOT,'fetch','origin',branch)
    assert g.git(ROOT,'rev-parse','origin/'+branch)==incoming
    assert not g.git(ROOT,'diff','--name-only',source,incoming,'--','.',':(exclude)docs/**')
    changed=g.git(ROOT,'diff','--name-only',BASE,source,'--','.',':(exclude)docs/**').splitlines()
    allowed=({'src/trader/store/repos/paper.py','src/trader/store/repos/paper_risk.py','tests/unit/service/test_native_paper_system_journal.py','tests/unit/store/test_primary_observed_source_after_own_full.py'} if name=='observed-source' else {'src/trader/sys/service/paper_runtime.py','tests/unit/service/test_native_paper_initial_state.py','tests/unit/service/test_native_paper_protection.py'})
    assert set(changed)==allowed
    assert not (set(expected)&allowed)
    expected.update({path:source for path in allowed})
    area=out/name
    area.mkdir()
    ours_hf=(ROOT/'docs/HANDOFF.md').read_bytes()
    ours_ledger=(ROOT/'docs/spec/mistakes-ledger.md').read_bytes()
    for side,ref in (('ours',before),('incoming',incoming),('base',base)):
        for path in ('docs/HANDOFF.md','docs/spec/mistakes-ledger.md'):
            (area/(side+'-'+Path(path).name)).write_bytes(blob(ref,path))
    base_ledger=blob(base,'docs/spec/mistakes-ledger.md')
    their_ledger=blob(incoming,'docs/spec/mistakes-ledger.md')
    assert their_ledger.startswith(base_ledger)
    addition=their_ledger[len(base_ledger):]
    assert addition and addition not in ours_ledger
    result=g.runner(['git','-C',str(ROOT),'merge','--no-commit','--no-ff',incoming],check=False)
    (area/'merge.stdout.txt').write_bytes(result.stdout)
    (area/'merge.stderr.txt').write_bytes(result.stderr)
    assert result.returncode in (0,1) and g.git(ROOT,'rev-parse','MERGE_HEAD')==incoming
    assert set(g.git(ROOT,'diff','--name-only','--diff-filter=U').splitlines()) <= {'docs/HANDOFF.md','docs/spec/mistakes-ledger.md'}
    note=('Ordinary Store7bca and Runtimebd1 source union is now complete, exact seven-path equation vs984f; Root owns returned source leases. Real own-FULL JOURNAL guard/source/strict new ledger/cache lifetime and all original FULL checks held; Runtime uses existing physical reap before original error while full Protection/Source join stays; fixture group.message follows actual pytest9.1.1. Old causal cycle proven before cleanup-mask REDb713; first standalone7bca NEW4control run INFRAfe50/no summary and idle threads, cause not inferred. Component full statics001bc7bc/541510de GREEN and cache advisory review0 retained; actual combined review/fullPG and changed causal+4NEW+TRADE/native5s/whole gates required. No old replay; all18/final merge/release/deploy OPEN.' if name=='retirement' else 'Store7bca/release3732 exact four-path source ordinarily integrated; all other product/test inputs984f held. StaticGREEN001bc7bc B16/A22 is not runtime; first four NEW control attempt INFRAfe50/no summary/ownedcleanup, no cause guessed. Next integrate released Runtimebd1 physical join/fixture Group matcher and new d9 causal test before ONE changed controls run. All18/native5s/full qualification/review/release/deploy OPEN.')
    rows=ours_hf.decode('utf-8').splitlines(keepends=True)
    for prefix,value in (
        ('- **Current P5 source:**','- **Current P5 source:** '+note+'\n'),
        ('| Phase5 full closure |','| Phase5 full closure | Root Codex01a20925 / win-naji | DraftPR216 WIP. '+note+' |\n'),
        ('| P5-FILL-PROTECTION-20261124 |','| P5-FILL-PROTECTION-20261124 | Root Codex01a20925 / win-naji | '+note+' |\n'),
    ):
        index,=[i for i,row in enumerate(rows) if row.startswith(prefix)]
        rows[index]=value
    (ROOT/'docs/HANDOFF.md').write_text(''.join(rows),encoding='utf-8',newline='\n')
    (ROOT/'docs/spec/mistakes-ledger.md').write_bytes(ours_ledger+addition)
    g.git(ROOT,'add','--','docs/HANDOFF.md','docs/spec/mistakes-ledger.md')
    assert not g.git(ROOT,'diff','--name-only','--diff-filter=U')
    assert set(g.git(ROOT,'diff','--name-only',BASE,'--','.',':(exclude)docs/**').splitlines())==set(expected)
    assert all((ROOT/path).read_bytes()==blob(ref,path) for path,ref in expected.items())
    files=g.git(ROOT,'diff','--cached','--name-only',before).splitlines()
    assert set(files) <= allowed|{'docs/HANDOFF.md','docs/spec/mistakes-ledger.md'}
    c.pipeline(ROOT,'merge: integrate exact measured P5 '+name+' repair',files,'HEAD:claude/p5-path-merge',g.runner,expected_head=before)
    after=g.git(ROOT,'rev-parse','HEAD')
    assert g.git(ROOT,'rev-list','--parents','-n','1',after).split()==[after,before,incoming]
    proof={'step':name,'head':after,'parents':[before,incoming],'source_equation':dict(expected),'all_source_bytes_verified':True,'complete_incoming_ledger_append_preserved':True,'phase_acceptance':False}
    (area/'source-proof.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
    completed.append(proof)
assert not g.git(ROOT,'status','--porcelain')
head=g.git(ROOT,'rev-parse','HEAD')
final={'head':head,'base':BASE,'steps':completed,'source_equation':dict(expected),'code_paths':7,'phase_acceptance':False}
(out/'complete.json').write_text(json.dumps(final,indent=2)+'\n',encoding='utf-8')
path=CANON/'.cache/integration/p5-continuity-20261124/current-v7.json'
value=json.loads(path.read_text())
value.update(p5_root_head=head,p5_current_root_code_head=head,p5_observed_runtime_combined=final,p5_live_runtime_jobs=0,next='Current combined full static/same actual source review, changed causal+4NEW controls then original delayed-fill x86/test3+load. All18/fullB/A/native/mutations/release/deploy OPEN.')
path.write_text(json.dumps(value,indent=2)+'\n',encoding='utf-8')
(CANON/'.cache/p5-closure-20261123/integrate_observed_and_retirement_repairs.py').write_bytes(Path(__file__).read_bytes())
print(json.dumps({'head':head,'verified_code_paths':7,'equation':dict(expected),'phase_acceptance':False}))
