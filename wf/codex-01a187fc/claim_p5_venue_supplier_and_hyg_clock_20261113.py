"""Record exact supplier dependency and disjoint clock HYG repair before coding."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO'); W=R/'.claude/worktrees/wf_716d3a0b-6d1-1'
PE=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1'
E=Path('\\\\?\\'+str(PE.resolve()))
TA=R/'.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113'
sha=lambda b:hashlib.sha256(b).hexdigest();env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
def git(root,*args):
    return subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=root,env=env,check=True,capture_output=True,text=True,encoding='utf-8').stdout.strip()
hyg=E/'DIAG-MODELS-ARCH-65E-A/hyg-current-boundaries-preflight-v1/HYG_CAUSAL_PREFLIGHT.json'
assert sha(hyg.read_bytes())=='743f7692717d36a30077cfaf32e92d26d6214f45d389af579063d86db43a20b2'
assert sha((R/'.cache/p5-design/PLAN.md').read_bytes())=='d89bdc11cbe75db335600f370718db711addc1f9de7547673d20bbfba7db30b2'
files=['src/trader_domain/venues.py','tests/unit/domain/test_venues.py','tests/unit/recon/test_account_reader.py','src/trader/admin/ctl/paper_clock_binding.py','tests/unit/service/test_native_paper_market_clock.py']
pins={name:sha((W/name).read_bytes()) for name in files}
at=datetime.now(timezone.utc).isoformat()
claim={'at':at,'owner':'RootCodex01a1d35d/win-naji/PR181','mode':'CACHE_CANDIDATES_ONLY_ROOT_INTEGRATION_GIT_RUNTIME',
 'parent_claim':'e1e579fc1116ba0db14801c695964156851d8e969183db6028c001afde1cbb8d',
 'effective_scope':'Original remaining VEN1/HYG1-2 causes in same PR181; P5 d89/MV0/MV20-21/FV no capability expansion',
 'VEN_supplier_dependency':{'author':'recovery_source','files':files[:3],
 'allowed':'Only narrow defining original metadata/closed completion for existing require_binance_segment, margin_model_of and consumed _segment/table/enum operands. Preserve exact original guard/model bodies, signatures, public ABI/tables, error/type/source order. Use consumed defining custody before guard in native owners; actual same-read/foreignvenue recon tests in existing file.',
 'forbidden':['new generalized provenance framework','new public authorization/role/receipt','whole module factory wrap','capturing current potentially donated supplier at consumer import as original','scanner algorithm relaxation','other venue rejection']},
 'HYG_clock':{'author':'postcommit_controls','files':files[3:],
 'allowed':'One shared issued-port list in existing defining declaration closure; consumed same-signature canonical+declare exports and same _canonical/_CANONICAL identity; seal factory after original creation; preserve exact downstream _make_paper_service_declaration and original Code/cell/namespace custody. Existing redeclaration/copiedport refusal and actual healthy restore controls.',
 'forbidden':['fresh registry by repeat constructor','weakening strong lifecycle debt','unused assignment alias','dropping deletes only to quiet rule','class/module qualname fabrication','whole module factory wrap','other HYG source fixes']},
 'source_head':git(W,'rev-parse','HEAD'),'before_sha256':pins,'phase5':'OPEN'}
out=TA/'P5_R12_VEN_SUPPLIER_HYG_CLOCK_LEASE.json';assert not out.exists()
out.write_text(json.dumps(claim,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');pin=sha(out.read_bytes())
commits={}
for root in [W,R]:
 assert not git(root,'status','--porcelain'),str(root)
 f=root/'docs/HANDOFF.md';old=f.read_bytes();lines=old.decode('utf-8').splitlines()
 hi=next(i for i,line in enumerate(lines) if line.startswith('| P5 import hygiene current closed boundaries |'))
 lines[hi]='| P5 import hygiene current closed boundaries | RootCodex01a1d35d / postcommit_controls / win-naji; PR181 | CACHE SOURCE LEASE '+pin[:12]+': HYG preflight743f exact73 censusf385; only paper_clock_binding.py defining declaration shared-issued-list closure + existing market_clock test. Same canonical/declare ABI and defining Code/cells/namespace/seal preserved; no unused aliases/weak debt reset. Remaining runtime7 maps/static_FUNDING source UNLEASED; no wholeHYG acceptance. |'
 vi=next(i for i,line in enumerate(lines) if line.startswith('| P5 venue branch confinement |'))
 lines[vi]+=' R12supplier dependency lease'+pin[:12]+' adds only venues.py closed original guard/model metadata and existingvenues/account_reader controls; original ABI/body/maps fixed, no generalized framework.'
 ni=next(i for i,line in enumerate(lines) if line.startswith('ANSWER ') and 'Phase5 OPEN, same draftPR181, RootCodex01a1d35d' in line)
 lines[ni]+=' UPDATE '+at+': cachelease'+pin[:12]+' adds narrow consumed definingguard/model custody in venues.py+existingtests for VEN; disjoint HYG clock declaration repair in paper_clock_binding.py+existingmarket_clocktest to postcommit. R12E2timeline remains exact2testfiles. Allphysical/source integration/review/runtime remainRoot; no overlappingwrites.'
 assert f.read_bytes()==old;f.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
 git(root,'add','--','docs/HANDOFF.md');git(root,'commit','-m','docs(p5): claim venue supplier custody and clock declaration repair')
 git(root,'push','origin','HEAD:'+git(root,'branch','--show-current'));commits[str(root)]=git(root,'rev-parse','HEAD')
with (TA/'ACTIONS_01A1D35D.jsonl').open('a',encoding='utf-8') as stream:
 stream.write(json.dumps({'at':at,'action':'R12narrowVENsupplier_HYGclock_sourceclaims','claim':pin,'commits':commits,'next':'Authorcache candidates; Root qualification/integration/review; E2measurement first actualRED.'})+'\n')
print(json.dumps({'claim':str(out),'sha256':pin,'commits':commits},ensure_ascii=False))
