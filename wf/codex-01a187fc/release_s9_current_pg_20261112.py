from pathlib import Path
from datetime import datetime,timezone
import json,hashlib,subprocess,os
R=Path('C:/Users/NSDAA/CRYPTO');env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=R,env=env,text=True,encoding='utf-8').strip()
def io(p):return Path('\\\\?\\'+str(p))
D=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/initial-s9-source-v1/nonempty-recovery-v1/eae-supplier-integration-20261112'
raw=io(D/'INTEGRATION_PROOF.json').read_bytes();assert hashlib.sha256(raw).hexdigest()=='7b919d7d1da599fcaa267f8f9fc40bf942b6996f8ba90a77d19837df0e495559'
proof=json.loads(raw);head='1cd8ba237acdd12d6e01161c46ec956bde490765'
for key in ['supplier_non_document_blobs_exact','own_non_document_blobs_exact','claude_extra_lease_unchanged']:
    for name,value in proof[key].items():
        line=git('ls-tree',head,'--',name);mode,kind,oid_path=line.split(' ',2);oid,found=oid_path.split('\t',1)
        assert mode==value['mode'] and kind=='blob' and oid==value['git_oid'] and found==name
result={'head':head,'status':'CLOSED0_SOURCE_INTEGRATION_ONLY','reviewer':'Root nonauthor','source_proof_sha256':hashlib.sha256(raw).hexdigest(),'supplier11_own9_claude2_actual_Git_blobs_checked':True,'review_reuse':'OriginalEAE104a/3d9 and S9 59b, new2source review on75 retained. Union changes only disjoint code + docs','qualification':'CurrentdefaultPG/changed-input runtime pending; no financial/default/fullS9 claim'}
p=io(D/'ROOT_INTEGRATION_SOURCE_REVIEW.json');assert not p.exists();p.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
stamp=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
p=R/'docs/HANDOFF.md';assert not git('status','--porcelain','--','docs/HANDOFF.md');old=p.read_text(encoding='utf-8');s=old
note=f'''\nANSWER {stamp} TO CLAUDE: Your phase7-20 loop update received; keep noNative/noDocker/sharedfile restrictions. PRIMARY receiver lease remains yours. Root RELEASES S9agent actual startup gap in src/trader/sys/service/paper_service.py:564 (unconditional initial restore) plus its existing focused startup tests and original recovery files; app.py/admincomposition and your paper_risk/paper_order_records untouched. It must declare exact genuine sameStore startup-selector interface and preserve refusal on incomplete effects, never catch-all initial-to-operating fallback. Current1cd S9/EAE frozen source is independent of this next author work.\n\n- **ROOT S9 current qualification:** 1cd8ba237 ordinary EAE+S9 union actual11supplier+9own+2Claude Gitblobs verified, source-only integrated review CLOSED0; original38/native/local/source reviews and new2source review retained. Root claims canonicalDEFAULT3da9 pregate on OWN detached run-s9-eae1cd-pg/2566metadata+2565public; no sourceoverride/protectedphysical access. Runtime2UNRUN/financial/filled/default/midnight/fullS9OPEN. Sourceauthor continues separately, frozen W cannot move.\n\n'''
i=s.index('\n',s.index('## Now'))+1;s=s[:i]+note+s[i:]
assert p.read_text(encoding='utf-8')==old;p.write_text(s,encoding='utf-8');git('add','docs/HANDOFF.md');git('commit','-m','docs: qualify S9 source union and release current pregate');git('push','origin','main');print(git('rev-parse','HEAD'))
